"""Write a lab's public files from the private solutions repository.

plans/lab_documents.md, "Publishing a lab".  From ``labs/kde`` this writes, in
the public course repository:

* ``labs/kde/lab.json``: the files to submit, which the student's tool reads;
* ``labs/kde/RUBRIC.md``: the question and rubric, for the student's own agent;
* ``labs/kde/...``: what each document's ``student`` attribute gives them;
* ``docs/labs/kde/images/``: the ``open`` images, for the docs page.

The public repository keeps its history, so a solution published once cannot be
taken back.  Everything is therefore worked out and checked before anything is
written, and whatever looks wrong is an error, not a warning.  The checks are
labkit's, from the hwdesign course:

1. every file in the lab's folder is a document or ignored, or the publish stops;
2. a document that breaks a rule of ``lab_documents.unit_problems`` stops it;
3. no marker may be left in a published file;
4. no line taken out of a skeleton may be in any published file;
5. the public repository is not the private one, or inside it;
6. a lab's own checks (plans/lab_checks.md) all pass on the solution, and some
   check of every part fails on the students' starting files.
"""

from __future__ import annotations

import inspect
import json
import re
import sys
import tempfile
import textwrap
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from llmgrader.services import lab_documents, lab_rules, lab_skeleton
from llmgrader.services.authoring_check import check_unit, root_tag
from llmgrader.services.gradetests import find_course_config
from llmgrader.services.lab_documents import RUBRIC_FILE, Document, DocumentError
from llmgrader.services.question_refs import QuestionRefs
from llmgrader.services.unit_parser import element_text

#: What running a lab leaves behind, which no lab should have to list.
DEFAULT_IGNORE = ("__pycache__/", ".ipynb_checkpoints/", ".pytest_cache/", ".git/", ".vscode/", ".venv/",
                  "*.pyc", "*.log", ".DS_Store", "Thumbs.db", ".gitignore")

#: What running a lab in parts leaves behind.
RESULT_FOLDERS = (f"{lab_rules.RESULTS}/", f"{lab_rules.FINAL}/")

TOOL = "llmgrader-lab>=0.2"

#: A line shorter than this is too common to show a leak: "end", "else:", ");".
LEAK_MIN_CHARS = 10

_IMG_RE = re.compile(r"<img\b[^>]*>", re.I | re.S)


class PublishError(Exception):
    """A publish that must not go on. Nothing has been written."""


@dataclass(frozen=True)
class PublishedFile:
    path: str           # in the public repository
    data: bytes
    what: str
    status: str         # new | changed | unchanged


@dataclass
class Plan:
    unit: Path
    public: Path
    files: list[PublishedFile] = field(default_factory=list)
    #: What stays private, in words, for the instructor to look over.
    withheld: list[str] = field(default_factory=list)
    #: Files in the public lab folder that this lab does not write.
    others: list[str] = field(default_factory=list)
    #: What the lab's checks found on the solution and the starting files.
    checked: list[str] = field(default_factory=list)

    @property
    def stale(self) -> list[PublishedFile]:
        return [f for f in self.files if f.status != "unchanged"]


# ------------------------------------------------------------ finding the lab

def _is_lab(path: Path) -> bool:
    if root_tag(path) != "unit":
        return False
    try:
        return ET.parse(path).getroot().find("question/submission") is not None
    except (ET.ParseError, OSError):
        return False


def find_unit(lab: Path) -> Path:
    """The unit file of the lab in a folder, or the unit file itself."""
    lab = lab.resolve()
    if lab.is_file():
        if _is_lab(lab):
            return lab
        raise PublishError(f"{lab} is not a lab: it needs a <unit> with a <submission>.")
    if not lab.is_dir():
        raise PublishError(f"{lab} does not exist.")
    found = [p for p in sorted(lab.glob("*.xml")) if _is_lab(p)]
    if len(found) == 1:
        return found[0]
    if found:
        raise PublishError(f"{lab} has more than one lab: {', '.join(p.name for p in found)}. "
                           "Give each a folder of its own.")
    inside = sorted({p.parent.name for p in lab.glob("*/*.xml") if _is_lab(p)})
    hint = f" The labs in it are: {', '.join(inside)}." if inside else ""
    if (lab / lab_rules.LAB_FILE).is_file():
        hint = " It looks like the published copy. Run this on the lab in the solutions repository."
    raise PublishError(f"{lab} has no lab: no unit XML with a <submission>.{hint}")


def _overlap(a: Path, b: Path) -> bool:
    return a == b or a in b.parents or b in a.parents


# ------------------------------------------------------ every file is settled

def _ignored(rel: str, patterns: list[str]) -> bool:
    parts = rel.split("/")
    for pattern in patterns:
        if pattern.endswith("/"):
            folder = pattern.strip("/")
            if rel.startswith(folder + "/") or ("/" not in folder and folder in parts[:-1]):
                return True
        elif fnmatchcase(rel, pattern) or ("/" not in pattern and fnmatchcase(parts[-1], pattern)):
            return True
    return False


def _check_all_settled(unit: Path, root: ET.Element, documents: list[Document]) -> None:
    """Both silent defaults are found out too late: a helper that students never
    got, or an answer that they did.  So the author has to say."""
    folder = unit.parent
    patterns = [*DEFAULT_IGNORE, *filter(None, ((e.text or "").strip() for e in root.findall("documents/ignore")))]
    if lab_documents.lab_parts(root):
        patterns += RESULT_FOLDERS
    checks = filter(None, map(lab_documents.read_checks, root.findall("question")))
    listed = {unit, *((folder / d.src).resolve() for d in documents if not d.repo), *((folder / c["src"]).resolve() for c in checks)}
    unlisted = [rel for p in sorted(folder.rglob("*")) if p.is_file() and p.resolve() not in listed
                and not _ignored(rel := p.relative_to(folder).as_posix(), patterns)]
    if unlisted:
        raise PublishError(
            "These files in the lab's folder are not in its XML:\n  " + "\n  ".join(unlisted)
            + "\nMake each a <document>, or name it in an <ignore>, such as <ignore>tests/</ignore>. "
              "An ignored file stays private.")


# --------------------------------------------------------------- what is made

def _line(text: str) -> str:
    return " ".join(text.split())


def _block(text: str) -> str:
    # The first line may follow its tag directly, and then has no indent to compare with.
    return inspect.cleandoc(text.replace("\r\n", "\n")).strip()


def _lab_json(name: str, title: str, questions: list[ET.Element], portal_url: str, parts: list[dict],
              sources: list[str]) -> str:
    files: dict[str, dict] = {}
    for question in questions:
        for f in lab_documents.read_submission(question)["files"]:
            # Which parts of its own question use a file does not make it another file.
            entry = {k: v for k, v in f.items() if v and k != "parts"}
            if files.setdefault(f["id"], entry) != entry:
                raise PublishError(f"Two questions ask for different files with the id '{f['id']}'. "
                                   "The student has one folder, so give them different ids.")
    paths = [p.lower() for f in files.values() for p in (f["path"], f.get("alt")) if p]
    if len(paths) != len(set(paths)):
        raise PublishError("Two questions ask for the same file under different ids. Use one id.")
    labels = lab_documents.used_labels(questions[0]) if len(questions) == 1 and not parts else []
    if labels:
        for f in lab_documents.read_submission(questions[0])["files"]:
            files[f["id"]] |= {"parts": f["parts"]} if "parts" in f else {}
    lab = {"format": lab_rules.PARTS_FORMAT if parts else lab_rules.FORMAT, "lab": name, "title": title,
           **({"portal_url": portal_url} if portal_url else {}),
           **({"sources": sources} if sources != [lab_rules.GITHUB] else {}),
           **({"parts": parts} if parts else {**({"labels": labels} if labels else {}), "files": list(files.values())})}
    text = json.dumps(lab, indent=2, ensure_ascii=False) + "\n"
    lab_rules.parse_lab(text)       # what the student's tool will do with it
    return text


ESTIMATE = """\
> This file was made from the lab's rubric, so that your own AI assistant can check
> your work and estimate your score. **An estimate is not a grade.** Only the
> score from the course portal counts."""


def _of_parts(names: list[str]) -> str:
    """Which of a question's parts something is for, as in "The points (part 1)". """
    return f" (part{'s' * (len(names) > 1)} {', '.join(names)})" if names else ""


def _from_the_terminal(portal_url: str, commands: dict[str, str]) -> list[str]:
    """How to have the lab graded without the page. The tool finds the portal by its address in lab.json."""
    return [f"**Or stay in the terminal.** `{commands['grade']}` has the portal grade it and shows the feedback. It uses your "
            "own API key, and asks before it does. `--create_submission` also writes the zip for Gradescope. Or ask your AI "
            "agent: \"Submit this for grading and give me the feedback.\"", ""] if portal_url else []


def _how_to(portal_url: str, files: list[dict], commands: dict[str, str], parts: list[dict],
            labels: list[str], sources: list[str]) -> str:
    """*labels* are the parts of a lab that is one question."""
    if sources != [lab_rules.GITHUB]:
        return _how_to_upload(portal_url, files, commands, parts, labels, sources)
    where = f"[the portal]({portal_url})" if portal_url else "the course portal"
    by_label = [
        f"**You can check one part at a time.** Add `{lab_documents.part_option(labels[0])}` to a command. The parts are {', '.join(labels)}. On "
        "the portal, the link is the same for all of them: choose one part in the Part menu for early feedback, "
        "and All for the final grade.", ""] if labels else []
    if parts:
        page = "part" if len(parts) > 1 else "lab"
        steps = [
            f"3. Your code writes its files to `{lab_rules.RESULTS}/`, which Git ignores. `{commands['check']}` runs the lab's "
            "checks on your code, and says what to fix.",
            f"4. `{commands['copy_results']}` copies that run to `{lab_rules.FINAL}/`, which is graded. Do it again after "
            "any change to your code.",
            f"5. Commit and push. Then `{commands['submit']}` says whether all is there, and prints the link to your folder.",
            f"6. Paste the link to your folder on GitHub into the {page}'s page on {where}, and press Grade.", "",
            *_from_the_terminal(portal_url, commands),
            *(["**You can do one part at a time.** Add its number or name to a command:", "",
               *(f"- `--part {n}`, or `--part {p['id']}`: {p['title']}" for n, p in enumerate(parts, start=1)), ""]
              if len(parts) > 1 else by_label),
            f"Get the commands with `{commands['install']}`. They expect the course repository to be cloned beside yours."]
    else:
        steps = [
            f"3. Commit and push. Then `{commands['check']}` says what is missing, and prints the link to your folder.",
            f"4. Paste the link to your folder on GitHub into the lab's page on {where}, and press Grade.",
            "",
            *_from_the_terminal(portal_url, commands),
            *by_label,
            f"The commands are optional. Get them with `{commands['install']}`. They expect the course repository to "
            "be cloned beside yours."]
    return "\n".join([
        "## How to do this lab, and submit it", "",
        "1. Copy this folder into a **public GitHub repository of your own**. In that repository, "
        f"`{commands['start']}` does it.",
        "2. Do the work there. These files must be at these paths, capitals included:",
        *(f"   - `{f['path']}`{' or `' + f['alt'] + '`' if f['alt'] else ''} (`{f['id']}`): {f['description']}"
            f"{_of_parts(f.get('parts', []))}"
          for f in files),
        *steps,
        "",
        "A notebook is graded without its saved outputs, so save its plots as the files listed."])


def _how_to_upload(portal_url: str, files: list[dict], commands: dict[str, str], parts: list[dict],
                   labels: list[str], sources: list[str]) -> str:
    """The same, for a lab whose files can be uploaded."""
    where = f"[the portal]({portal_url})" if portal_url else "the course portal"
    ways = {"folder": "**Folder:** choose this folder. Only the files that the portal needs are sent.",
            "zip": "**Zip file:** make a zip of this folder, and choose it.",
            "github": "**GitHub link:** commit and push to a **public GitHub repository of your own**, and paste the link "
                      "to the folder there.",
            "private-github": "**Private GitHub:** commit and push to a **private GitHub repository of your own**, and paste "
                              "the link to the folder there. The portal needs a token for that repository, which you save "
                              "once in File > Preferences: see [Private Repositories]"
                              "(https://sdrangan.github.io/llmgrader/docs/student/private.html). Never put the token in a "
                              "file, or give it to an AI assistant."}
    steps = [f"`{commands['start']}` copies this folder into yours. Copying it by hand is fine too.",
             "Do the work there. These files must be at these paths, capitals included:"]
    if parts:
        steps += [f"Your code writes its files to `{lab_rules.RESULTS}/`. `{commands['check']}` runs the lab's checks on "
                  "your code, and says what to fix.",
                  f"`{commands['copy_results']}` copies that run to `{lab_rules.FINAL}/`, which is graded. Do it again "
                  "after any change to your code."]
    steps += [f"`{commands['submit'] if parts else commands['check']}` says whether all is there, and how to submit it.",
              f"Submit it on {where}, " + ("in the way that you choose there:" if len(sources) > 1 else "like this:")]
    out = ["## How to do this lab, and submit it", ""]
    for n, step in enumerate(steps, start=1):
        out.append(f"{n}. {step}")
        if n == 2:
            out += [f"   - `{f['path']}`{' or `' + f['alt'] + '`' if f['alt'] else ''} (`{f['id']}`): {f['description']}"
                    f"{_of_parts(f.get('parts', []))}" for f in files]
    out += [f"   - {ways[s]}" for s in sources]
    out += ["", "Then press Grade. **After any change, submit it again:** "
            + ", or ".join((["choose the folder or the zip again"] if any(s in lab_rules.UPLOADS for s in sources) else [])
                           + (["push, and press Grade again"] if any(s in lab_rules.LINKS for s in sources) else [])) + ".", "",
            *_from_the_terminal(portal_url, commands)]
    if len(parts) > 1:
        out += ["**You can do one part at a time.** Add its number or name to a command:", "",
                *(f"- `--part {n}`, or `--part {p['id']}`: {p['title']}" for n, p in enumerate(parts, start=1)), ""]
    elif labels:
        out += [f"**You can check one part at a time.** Add `{lab_documents.part_option(labels[0])}` to a command. The parts "
                f"are {', '.join(labels)}. On the portal, choose one part in the Part menu for early feedback, and All for "
                "the final grade.", ""]
    return "\n".join(out + [
        f"Get the commands with `{commands['install']}`. They expect the course repository to be beside your folder.", "",
        "A notebook is graded without its saved outputs, so save its plots as the files listed."])


def _document_note(d: Document, public_paths: dict[str, list[str]], repo: str) -> str:
    if d.id in public_paths:
        links = [f"[{path}]({repo}/blob/HEAD/{path})" if repo else f"`{path}`" for path in public_paths[d.id]]
        return f"See {', '.join(links)}{'' if repo else ' in the course repository'}."
    if d.mcp == "open":
        return "It is at the end of this file."
    return "Only the portal's grader has it."


def _fence(text: str) -> str:
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    mark = "`" * max(3, longest + 1)
    return f"{mark}\n{text.strip()}\n{mark}"


def _rubric(title: str, questions: list[ET.Element], documents: list[Document], public_paths: dict[str, list[str]],
            texts: dict[str, str], portal_url: str, repo: str, commands: dict[str, str], parts: list[dict],
            sources: list[str]) -> str:
    """The question, the rubric and the points.  The solution, the grading notes
    and the items' own notes to the grader are left out."""
    files = {f["id"]: f for q in questions for f in lab_documents.read_submission(q)["files"]}
    labels = lab_documents.used_labels(questions[0]) if len(questions) == 1 else []
    if len(questions) > 1:          # "part 1" would not say of which question
        files = {i: {k: v for k, v in f.items() if k != "parts"} for i, f in files.items()}
    out = [f"# {title}", "", ESTIMATE, "",
           _how_to(portal_url, list(files.values()), commands, parts, labels, sources)]
    refs = set()
    for question in questions:
        text = _IMG_RE.sub("(A figure: see the lab's page on the portal.)", element_text(question.find("question_text")))
        out += ["", f"## {(question.get('qtag') or '').strip()}", "", _block(text), "", "### Points", ""]
        for part in question.findall("parts/part"):
            label = (part.findtext("part_label") or part.get("id") or "all").strip()
            points = (part.findtext("points") or part.get("points") or "0").strip()
            out.append(f"- {'All' if label == 'all' else f'Part ({label})'}: {points}")
        checks = lab_documents.read_checks(question)
        if checks:
            out += ["", "### Checks", "",
                    f"These run on your computer, from `{checks['src']}`. They are evidence for the grader, and give no "
                    "points by themselves. `[check: name]` in the rubric is one of them.", "",
                    *(f"- `{c['id']}`: {c['description']}{_of_parts([c['part']] if 'part' in c else [])}"
                      for c in checks["items"])]
        items = question.findall("rubrics/item")
        if items:
            out += ["", "### Rubric", "",
                    "`[student file: name]` is the file with that name in the list above. `[document: name]` is one of the "
                    "instructor's, listed below."]
        for item in items:
            part = (item.get("part") or item.findtext("part") or "").strip()
            scored = (item.get("scored") or "true").strip() in ("true", "1")
            facts = [f"part ({part})"] if part and part != "all" else []
            points = item.get("point_adjustment") or "0"
            facts.append(f"{points} point{'' if points.strip('+-') == '1' else 's'}" if scored else "feedback only")
            condition = lab_documents.replace_refs(element_text(item.find("condition")))
            out += ["", f"- **{_line(element_text(item.find('display_text')))}** ({', '.join(facts)})"]
            if condition.strip():
                out += ["", textwrap.indent(_block(condition), "  ")]
            refs |= lab_documents.refs_in(element_text(item.find("condition")))
    used = [d for d in documents if ("doc", d.id) in refs]
    if used:
        out += ["", "## The instructor's files", ""]
        out += [f"- `{d.id}`: {d.description} {_document_note(d, public_paths, repo)}" for d in used]
    for d in used:
        if d.id in texts:
            out += ["", f"### {d.id}", "", _fence(texts[d.id])]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ the guards

def _check_no_leak(texts: dict[str, str], skeletons: list[lab_skeleton.Skeleton], shared: set[str]) -> None:
    """Finds what reading a diff does not: a solution's line in a helper, or in
    an open document."""
    for path, text in texts.items():
        for number, line in enumerate(text.split("\n"), start=1):
            for marker in lab_skeleton.MARKERS:
                if marker in line:
                    raise PublishError(f"{path}, line {number}, would be published with '{marker}' in it. "
                                       "Is it a solution that should be student=\"skeleton\"?")
    kept = shared.union(*(s.kept for s in skeletons))
    secret = {line for s in skeletons for line in s.dropped if len(line) >= LEAK_MIN_CHARS} - kept
    for path, text in texts.items():
        for number, line in enumerate(text.split("\n"), start=1):
            if line.strip() in secret:
                raise PublishError(
                    f"{path}, line {number}, has a line from inside a {lab_skeleton.BEGIN_SOLUTION} block:\n"
                    f"    {line.strip()}\nIf it gives nothing away, add it to <documents> as "
                    "<allow_shared>...</allow_shared>.")


def _run_checks(lab_json: str, files: dict[str, bytes], python: str) -> dict[str, tuple[list[str], set[str], int]]:
    """Run a lab's checks as a student would. ``{part: (what is wrong, the checks that passed, how many there are)}``."""
    try:
        from llmgrader_lab import parts as tool, rules
    except ImportError as exc:
        raise PublishError(f"This lab has checks, and running them needs the student's tool: pip install \"{TOOL}\"") from exc
    found = {}
    # On Windows, a file that the code left open cannot be deleted at once.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp, "lab")
        for path, data in files.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_bytes(data)
        lab = rules.parse_lab(lab_json)
        for part in filter(lambda p: p.checks, lab.parts):
            run = tool.run(folder, lab, part, python)
            if run.problem:
                raise PublishError(f"The checks of '{part.title}' cannot be run. {run.problem}.")
            wrong = [f"{r.id}: {r.note or 'failed'}" for r in run.results.results if not r.passed]
            if not run.ran:         # the code stopped, and the notes say where
                wrong += run.results.notes
            wrong += [f"{rules.working_path(f.path)}: the code did not make it" for f in part.result_files
                      if not any((folder / rules.working_path(p)).is_file() for p in f.paths)]
            found[part.title] = wrong, {r.id for r in run.results.results if r.passed}, len(run.results.results)
    return found


def _check_the_checks(lab_json: str, given: dict[str, bytes], solution: dict[str, bytes], python: str) -> list[str]:
    """A check that fails a right answer costs every student an evening, and one that
    passes on an empty file says nothing."""
    right = _run_checks(lab_json, {**given, **solution}, python)
    wrong = [f"{part}: {w}" for part, (problems, *_) in right.items() for w in problems]
    if wrong:
        hint = (f"\nThey ran with {python}. Choose another Python with --python."
                if any("No module named" in w or "is not installed" in w for w in wrong) else "")
        raise PublishError("The lab's checks do not pass on your own solution:\n  " + "\n  ".join(wrong) + hint)
    start = _run_checks(lab_json, given, python)
    empty = []
    for part in filter(lambda p: p["title"] in start, json.loads(lab_json)["parts"]):
        items, passed = part["checks"]["items"], start[part["title"]][1]
        # The checks of each part of a question have to say something too.
        groups = {label: {i["id"] for i in items if i.get("part", "") == label} for label in ("", *part.get("labels", []))}
        if all(i["id"] in passed for i in items):
            empty.append(part["title"])
        empty += [f"{part['title']}, part {label}" for label, ids in groups.items() if label and ids and ids <= passed]
    if empty:
        raise PublishError(f"Every check of '{empty[0]}' passes on the files that students start from, before they write "
                           "anything. Add a check that fails until the part is done.")
    return [f"{part}: all {len(passed)} check(s) pass on the solution, and {len(start[part][1])} on the starting files"
            for part, (_, passed, _) in right.items()]


def _solution_files(root: ET.Element, documents: list[Document], sources: dict[str, Path]) -> dict[str, bytes]:
    """The solution's files, where a student's would be."""
    files = {d.given_path: sources[d.id].read_bytes() for d in documents if d.given_path}
    # A lab that gives students nothing still has a solution among its documents.
    for path in set().union(*map(lab_documents.submitted_paths, root.findall("question"))) - set(files):
        same = [d for d in documents if not d.given_path and not d.repo and d.kind == "text"
                and PurePosixPath(d.src).name == PurePosixPath(path).name]
        if len(same) == 1:
            files[path] = sources[same[0].id].read_bytes()
    return files


# -------------------------------------------------------------------- the plan

def _course(config: Path | None, unit: Path, qtag: str) -> tuple[str, str]:
    """``(the unit's name in the course, the question's address)``, each "" if unknown."""
    if config is None:
        return "", ""
    root = ET.parse(config).getroot()
    names, ids, name = {}, {}, ""
    for u in root.findall("units/unit"):
        this = (u.findtext("name") or "").strip()
        names[this], ids[this] = [], (u.findtext("id") or "").strip()
        source = (u.findtext("source") or "").strip()
        if source and (config.parent / source).resolve() == unit:
            name = this
            names[this] = [q.get("qtag") or "" for q in ET.parse(unit).getroot().findall("question")]
    portal = (root.findtext("course/portal") or "").strip().rstrip("/")
    course_id = (root.findtext("course/course_id") or "").strip()
    if not (name and portal and course_id):
        return name, ""
    parts = QuestionRefs(names, ids).parts_for(name, qtag)
    return name, f"{portal}/c/{course_id}/q/" + "/".join(quote(p, safe="") for p in parts)


def _status(target: Path, data: bytes) -> str:
    if not target.is_file():
        return "new"
    # Git on Windows may have checked it out with CRLF.
    same = target.read_bytes().replace(b"\r\n", b"\n") == data.replace(b"\r\n", b"\n")
    return "unchanged" if same else "changed"


def make_plan(lab: Path, public: Path, *, repo: str = "", run_checks: bool = True,
              python: str = sys.executable) -> Plan:
    """Everything that publishing this lab would write. Raises PublishError.

    *run_checks* runs the author's code: the solution and the lab's checks, with *python*.
    """
    unit = find_unit(lab)
    public = public.resolve()
    if not public.is_dir():
        raise PublishError(f"The public repository is not at {public}. Clone it there, or pass --public.")
    config = find_course_config(str(unit))
    config = Path(config) if config else None
    repository = lab_documents.repository_root(unit, config.parent if config else unit.parent)
    if _overlap(repository, public):
        raise PublishError(f"{public} is in the same repository as the lab. A lab is published into the "
                           "public course repository, which has to be another one.")

    report = check_unit(unit, config_path=config)
    if report.errors:
        raise PublishError("The lab has errors:\n  " + "\n  ".join(report.errors))
    root = ET.parse(unit).getroot()
    documents = lab_documents.read_documents(root)
    _check_all_settled(unit, root, documents)

    name = unit.parent.name
    questions = [q for q in root.findall("question") if q.find("submission") is not None]
    course_name, portal_url = _course(config, unit, questions[0].get("qtag") or "")
    title = (root.get("title") or "").strip() or _line(course_name) or name
    lab_folder, image_folder = f"labs/{name}", f"docs/labs/{name}/images"

    plan = Plan(unit, public)
    outputs: dict[str, tuple[bytes, str]] = {}
    texts: dict[str, str] = {}          # what to look for leaks in
    skeletons: list[lab_skeleton.Skeleton] = []
    parts = lab_documents.lab_parts(root)
    sources: dict[str, Path] = {}

    def add(path: str, data: bytes, what: str) -> None:
        if path.lower() in {p.lower() for p in outputs}:
            raise PublishError(f"Two files would be published as {path}. Rename one.")
        outputs[path] = (data, what)

    public_paths: dict[str, list[str]] = {}
    open_texts: dict[str, str] = {}
    for d in documents:
        try:
            found = lab_documents.document_files(d, unit, repository, public)
            if d.repo:                  # public already, so there is nothing to write
                public_paths[d.id] = d.paths
                continue
            source = sources[d.id] = found[0]
            data, skeleton = lab_documents.given_bytes(d, source)
            if d.given_path:
                path = f"{lab_folder}/{d.given_path}"
                add(path, data, f"skeleton of {d.src}, {len(skeleton.blocks)} part(s) taken out" if skeleton
                    else f"all of {d.src}")
                try:
                    texts[path] = lab_skeleton.visible_text(d.src, data.decode("utf-8"))
                except UnicodeDecodeError:
                    pass
            if skeleton:
                skeletons.append(skeleton)
            if d.mcp == "open" and d.kind == "image":
                path = f"{image_folder}/{PurePosixPath(d.src).name}"
                public_paths[d.id] = [path]
                add(path, source.read_bytes(), f"document {d.id}")
            elif d.mcp == "open" and d.kind == "text":
                open_texts[d.id] = lab_documents.load_document(d, source.read_bytes())["text"]
        except DocumentError as exc:
            raise PublishError(f"Document '{d.id}': {exc}") from exc
        if d.mcp != "open":
            plan.withheld.append(f"{d.id} ({d.mcp}): {d.src}" + (", except its skeleton" if skeleton else ""))
    plan.withheld += ["the solution and the grading notes"]

    try:
        lab_sources = lab_documents.lab_sources(root)
        lab_json = _lab_json(name, title, questions, portal_url, parts, lab_sources)
    except DocumentError as exc:
        raise PublishError(str(exc)) from exc
    except lab_rules.RuleError as exc:
        raise PublishError(str(exc)) from exc
    rubric = _rubric(title, questions, documents, public_paths, open_texts, portal_url, repo,
                     lab_documents.student_commands(lab_folder, repo or public.name, results=bool(parts)), parts,
                     lab_sources)
    for src in sorted({c["src"] for q in questions if (c := lab_documents.read_checks(q))}):
        text = (unit.parent / src).read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
        add(f"{lab_folder}/{src}", text.encode("utf-8"), "the lab's checks, as they are")
        texts[f"{lab_folder}/{src}"] = text
    if parts:
        add(f"{lab_folder}/.gitignore", f"{lab_rules.RESULTS}/\n".encode(), "keeps each run out of Git")
    add(f"{lab_folder}/{lab_rules.LAB_FILE}", lab_json.encode("utf-8"), "the files to submit")
    add(f"{lab_folder}/{RUBRIC_FILE}", rubric.encode("utf-8"), "the question, the rubric and the points")
    texts[f"{lab_folder}/{lab_rules.LAB_FILE}"], texts[f"{lab_folder}/{RUBRIC_FILE}"] = lab_json, rubric

    shared = {(e.text or "").strip() for e in root.findall("documents/allow_shared")}
    _check_no_leak(texts, skeletons, shared)

    if run_checks and any("checks" in p for p in parts):
        given = {path.removeprefix(lab_folder + "/"): data for path, (data, _) in outputs.items()
                 if path.startswith(lab_folder + "/")}
        plan.checked = _check_the_checks(lab_json, given, _solution_files(root, documents, sources), python)

    for path, (data, what) in sorted(outputs.items()):
        target = public / path
        if not target.resolve().is_relative_to(public):
            raise PublishError(f"{path} leads out of the public repository.")
        if target.is_dir():
            raise PublishError(f"{target} is a folder, and a file has to go there.")
        plan.files.append(PublishedFile(path, data, what, _status(target, data)))
    plan.others = [rel for folder in (lab_folder, image_folder) for p in sorted((public / folder).rglob("*"))
                   if p.is_file() and (rel := p.relative_to(public).as_posix()) not in outputs
                   and not _ignored(rel, list(DEFAULT_IGNORE))]
    return plan


def write_plan(plan: Plan) -> None:
    for f in plan.stale:
        target = plan.public / f.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(f.data)
