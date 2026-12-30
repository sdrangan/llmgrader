"""Write a unit's public files from the private solutions repository.

plans/local_answers.md and plans/lab_documents.md.  From ``labs/kde`` this writes,
in the public course repository:

* ``labs/kde/responses.xml``: which file, folder or link answers each question,
  which the student's tool reads.  A unit with only typed questions has nothing else;

and for a lab:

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
   check of every part fails on the students' starting files;
7. a lab in steps (plans/lab_steps.md) runs to its end on both, and every step
   works on the solution.
"""

from __future__ import annotations

import inspect
import re
import sys
import tempfile
import textwrap
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from xml.sax.saxutils import escape, quoteattr

from llmgrader.services import lab_documents, lab_rules, lab_skeleton
from llmgrader.services.authoring_check import check_unit, root_tag
from llmgrader.services.gradetests import find_course_config
from llmgrader.services.lab_documents import RUBRIC_FILE, Document, DocumentError
from llmgrader.services.prompt import rubric_hidden_in
from llmgrader.services.question_refs import QuestionRefs, slugify
from llmgrader.services.unit_parser import element_text

#: What running a lab leaves behind, which no lab should have to list.
DEFAULT_IGNORE = ("__pycache__/", ".ipynb_checkpoints/", ".pytest_cache/", ".git/", ".vscode/", ".venv/",
                  "*.pyc", "*.log", ".DS_Store", "Thumbs.db", ".gitignore")

#: What running a lab in parts leaves behind.
RESULT_FOLDERS = (f"{lab_rules.RESULTS}/", f"{lab_rules.FINAL}/")

#: For the students' agent, which reads it in the public repository. `start` does not copy it.
GUIDELINES = "agent_guidelines.md"

TOOL = "llmgrader-lab>=0.7"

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
    #: Files in the unit's public folders that this does not write.
    others: list[str] = field(default_factory=list)
    #: Those of them that `llmgrader_work start` copies to students, such as a file of an earlier version.
    copied: list[str] = field(default_factory=list)
    #: What the lab's checks found on the solution and the starting files.
    checked: list[str] = field(default_factory=list)

    @property
    def stale(self) -> list[PublishedFile]:
        return [f for f in self.files if f.status != "unchanged"]


# ----------------------------------------------------------- finding the unit

def _is_lab(path: Path) -> bool:
    try:
        return ET.parse(path).getroot().find("question/submission") is not None
    except (ET.ParseError, OSError):
        return False


def _units(files: Iterable[Path]) -> list[Path]:
    return [p for p in sorted(files) if root_tag(p) == "unit"]


def find_unit(unit: Path) -> Path:
    """The unit file in a folder, or the unit file itself. In a folder with several, the only lab."""
    unit = unit.resolve()
    if unit.is_file():
        if root_tag(unit) == "unit":
            return unit
        raise PublishError(f"{unit} is not a <unit>.")
    if not unit.is_dir():
        raise PublishError(f"{unit} does not exist.")
    found = _units(unit.glob("*.xml"))
    if len(found) > 1:
        labs = [p for p in found if _is_lab(p)]
        found = labs if len(labs) == 1 else found
    if len(found) == 1:
        return found[0]
    if found:
        raise PublishError(f"{unit} has more than one unit: {', '.join(p.name for p in found)}. Name the file.")
    inside = [p.relative_to(unit).as_posix() for p in _units(unit.glob("*/*.xml"))]
    hint = f" The units in its folders are: {', '.join(inside)}." if inside else ""
    if (unit / lab_rules.RESPONSES).is_file():
        hint = " It looks like the published copy. Run this on the unit in the solutions repository."
    raise PublishError(f"{unit} has no unit XML.{hint}")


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
    checks = [f for c in map(lab_documents.read_checks, root.findall("question")) if c for f in lab_documents.checks_files(c)]
    listed = {unit, *((folder / d.src).resolve() for d in documents if not d.repo), *((folder / f).resolve() for f in checks)}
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


def _check_files(questions: list[ET.Element]) -> None:
    """The student has one folder for all of a lab's questions, so their files have to agree."""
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


HOW_TO_ANSWER = """\
  Which file, folder or link answers each question. Your tool fills in the rest:
  https://sdrangan.github.io/llmgrader/docs/student/local.html
"""


def _responses(course: Course, questions: list[ET.Element], taken: Iterable[str]) -> str:
    """The unit's responses.xml, with a file of its own for every typed answer."""
    used = {RUBRIC_FILE.lower(), *(t.lower() for t in taken)}
    out = ['<?xml version="1.0" encoding="UTF-8"?>', f"<!--\n{HOW_TO_ANSWER}-->",
           f"<responses portal={quoteattr(course.portal)} course={quoteattr(course.id)} unit={quoteattr(course.unit)}>"]
    for n, q in enumerate(questions, start=1):
        qtag = (q.get("qtag") or "").strip()
        if q.find("submission") is not None:
            tag, value = "folder", "."
        elif any((t.text or "").strip() == "web_search" for t in q.iter("tool")):
            tag, value = "link", ""
        else:
            tag, value = "response_file", f"{slugify(qtag) or f'question-{n}'}.md"
            if value in used:
                value = f"question-{n}.md"
            used.add(value)
        optional = (q.findtext("required") or "true").strip().lower() in ("false", "0")
        out += [f"  <question qtag={quoteattr(qtag)}>" + ("   <!-- optional -->" if optional else ""),
                f"    <{tag}>{escape(value)}</{tag}>", "  </question>"]
    return "\n".join([*out, "</responses>", ""])


def _check_not_anothers(path: Path, unit: str) -> None:
    """A renamed or copied unit must not take over another one's file."""
    if not path.is_file():
        return
    try:
        there = ET.parse(path).getroot().get("unit")
    except ET.ParseError:
        return
    if there != unit:
        raise PublishError(f"{path} is of another unit, '{there}', and not of '{unit}'. If you renamed the unit, delete that "
                           "file first.")


ESTIMATE = """\
> This file was made from the lab's rubric, so that your own AI assistant can check
> your work and estimate your score. **An estimate is not a grade.** Only the
> score from the course portal counts."""


HIDDEN = """\
> This file says what to submit, and the points of each part. Your own AI assistant can
> use it to help you. The instructor shows the rubric only with a grade."""


def _of_parts(names: list[str]) -> str:
    """Which of a question's parts something is for, as in "The points (part 1)". """
    return f" (part{'s' * (len(names) > 1)} {', '.join(names)})" if names else ""


def _how_to(portal_url: str, files: list[dict], commands: dict[str, str], parts: list[dict],
            labels: list[str], sources: list[str]) -> str:
    """*labels* are the parts of a lab that is one question."""
    where = f"[the portal]({portal_url})"
    uploads = any(s in lab_rules.UPLOADS for s in sources)
    private = "private-github" in sources
    repository = "public or private" if private and "github" in sources else "private" if private else "public"
    steps = [f"In {'your work repo' if uploads else 'a folder of your own'}, beside your copy of the course repo, "
             f"`{commands['start']}` copies this folder into yours. Copying it by hand is fine too."
             + ("" if uploads else f" Yours has to be in a **{repository} GitHub repository of your own**."),
             "Do the work there. These files must be at these paths, capitals included:"]
    if "steps" in commands:
        steps.append(f"In the lab's folder, `{commands['steps']}` runs the lab in steps, and says how each one went. Add `--list` to "
                     "see the steps, or `--through STEP` to stop after one.")
    if parts:
        steps += [f"Your code writes its files to `{lab_rules.RESULTS}/`. `{commands['check']}` runs the lab's checks on "
                  "your code, and says what to fix.",
                  f"`{commands['copy_results']}` copies that run to `{lab_rules.FINAL}/`, which is graded. Do it again "
                  "after any change to your code."]
    else:
        steps.append(f"`{commands['check']}` says what is missing.")
    if not uploads:
        steps.append("Commit and push.")
    steps += [f"`{commands['grade']}` has the portal grade it, and shows the feedback. It uses your own API key, and asks "
              "before it does.",
              f"`{commands['copy_grades']}` keeps that grade as the one that counts. The next grade does not replace it.",
              f"`{commands['submit']}` writes the zip that you upload to Gradescope."]
    out = ["## How to do this lab, and submit it", ""]
    for n, step in enumerate(steps, start=1):
        out.append(f"{n}. {step}")
        if n == 2:
            out += [f"   - `{f['path']}`{' or `' + f['alt'] + '`' if f['alt'] else ''} (`{f['id']}`): {f['description']}"
                    f"{_of_parts(f.get('parts', []))}" for f in files]
    out += ["", f"Get the commands with `{commands['install']}`. You can also ask your AI agent: \"Grade this and give me the "
            "feedback.\"", ""]
    if private:
        out += ["For a private repository, the portal needs a token: see [Private Repositories]"
                "(https://sdrangan.github.io/llmgrader/docs/student/private.html). Never put it in a file, or give it to an AI "
                "assistant.", ""]
    ways = {"folder": "choose this folder", "zip": "choose a zip of this folder",
            "github": "paste the link to the folder on GitHub", "private-github": "paste the link to the private folder on GitHub"}
    out += [f"**Or submit it on {where}:** {', or '.join(ways[s] for s in sources)}, and press Grade. Do that again after any "
            "change.", ""]
    if len(parts) > 1:
        out += ["**You can do one question at a time.** Add its number or name to a command:", "",
                *(f"- `{n}`, or `{p['id']}`: {p['title']}" for n, p in enumerate(parts, start=1)), ""]
    elif labels:
        out += [f"**You can check one part at a time.** Add `{lab_documents.part_option(labels[0])}` to a command. The parts "
                f"are {', '.join(labels)}. Have all of them graded together at the end.", ""]
    if "steps" not in commands:         # a lab in steps takes no notebook
        out.append("A notebook is graded without its saved outputs, so save its plots as the files listed.")
    return "\n".join(out).rstrip()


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
    out = [f"# {title}", "", HIDDEN if all(map(rubric_hidden_in, questions)) else ESTIMATE, "",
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
        hidden = rubric_hidden_in(question)
        if checks:
            out += ["", "### Checks", "",
                    f"These run on your computer, from `{checks.get('steps') or checks['src']}`. They are evidence for the grader, and give no "
                    "points by themselves." + ("" if hidden else " `[check: name]` in the rubric is one of them."), "",
                    *(f"- `{c['id']}`: {c['description']}{_of_parts([c['part']] if 'part' in c else [])}"
                      for c in checks["items"])]
        if hidden:
            # Its items, their labels, and which documents they refer to.
            out += ["", "### Rubric", "", "The instructor shows this question's rubric only with a grade."]
            continue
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


def _run_checks(lab_parts: list[dict], files: dict[str, bytes], python: str):
    """Run a lab's checks as a student would. Returns ``{part: (what is wrong, the checks that passed, how many there
    are)}``, and of a lab in steps the tool's `Run`."""
    needs = next((lab_documents.STEPS_TOOL for p in lab_parts if p.get("checks", {}).get("steps")), None)
    try:
        from llmgrader_lab import parts as tool, rules
        if needs:
            from llmgrader_lab.steps import InstructionStep  # noqa: F401
    except ImportError as exc:
        raise PublishError("This lab has checks, and running them needs the student's tool: "
                           f"pip install \"{needs or TOOL}\"") from exc
    found = {}
    # On Windows, a file that the code left open cannot be deleted at once.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp, "lab")
        for path, data in files.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_bytes(data)
        lab = rules.Lab("lab", rules.read_parts(lab_parts))
        once = tool.run_steps(folder, lab, python) if needs else {}     # one run is of every question
        run = None
        for part in filter(lambda p: p.checks, lab.parts):
            run = once.get(part.id) or tool.run(folder, lab, part, python)
            if run.problem:
                raise PublishError(f"The checks of '{part.title}' cannot be run. {run.problem}.")
            wrong = [f"{r.id}: {r.note or 'failed'}" for r in run.results.results if not r.passed]
            if not run.ran and not needs:       # the code stopped, and the notes say where
                wrong += run.results.notes
            wrong += [f"{rules.working_path(f.path)}: the code did not make it" for f in part.result_files
                      if not any((folder / rules.working_path(p)).is_file() for p in f.paths)]
            found[part.title] = wrong, {r.id for r in run.results.results if r.passed}, len(run.results.results)
    return found, run if needs else None


def _wrong_steps(run) -> list[str]:
    """The steps that do not work, and why. A failed check is not repeated here, and neither is what waits for another."""
    bad = {name: (state, why) for name, (state, why) in run.steps.items() if state not in ("ok", "saved", "skip")}
    first = {name: x for name, x in bad.items() if x[0] != "wait"} or bad
    return [f"the step '{name}': {why}" for name, (_, why) in first.items() if why]


def _check_grade_steps(run, questions: list[ET.Element]) -> None:
    """A wrong name in the build file would be found by a student, on the last evening."""
    parts = {slugify(q.get("qtag") or ""): {(p.findtext("part_label") or p.get("id") or "all").strip().lower()
                                            for p in q.findall("parts/part")} for q in questions}
    for name, question, part in run.grades:
        if question is not None and slugify(question) not in parts:
            raise PublishError(f"The grade step '{name}' is for the question '{question}', which this lab does not have. It has: "
                               f"{', '.join(q.get('qtag') or '' for q in questions)}.")
        if part is not None and (len(labels := parts[slugify(question)]) < 2 or part.lower() not in labels):
            raise PublishError(f"The grade step '{name}' is for part {part} of '{question}', which has no such part.")


def _check_the_checks(lab_parts: list[dict], questions: list[ET.Element], given: dict[str, bytes],
                      solution: dict[str, bytes], python: str) -> list[str]:
    """A check that fails a right answer costs every student an evening, and one that
    passes on an empty file says nothing."""
    right, steps = _run_checks(lab_parts, {**given, **solution}, python)
    wrong = [f"{part}: {w}" for part, (problems, *_) in right.items() for w in problems]
    if steps:
        _check_grade_steps(steps, questions)
        wrong = [*_wrong_steps(steps), *([steps.stopped] if steps.stopped else []), *wrong]
    if wrong:
        hint = (f"\nThey ran with {python}. Choose another Python with --python."
                if any("No module named" in w or "is not installed" in w for w in wrong) else "")
        raise PublishError(f"The lab's {'steps and ' if steps else ''}checks do not pass on your own solution:\n  " + "\n  ".join(wrong) + hint)
    start, begun = _run_checks(lab_parts, given, python)
    if begun and begun.stopped:         # so a student could not get to the later steps
        raise PublishError("The lab does not run to its end on the files that students start from: "
                           f"{begun.stopped}.")
    empty = []
    for part in filter(lambda p: p["title"] in start, lab_parts):
        items, passed = part["checks"]["items"], start[part["title"]][1]
        # The checks of each part of a question have to say something too.
        groups = {label: {i["id"] for i in items if i.get("part", "") == label} for label in ("", *part.get("labels", []))}
        if all(i["id"] in passed for i in items):
            empty.append(part["title"])
        empty += [f"{part['title']}, part {label}" for label, ids in groups.items() if label and ids and ids <= passed]
    if empty:
        raise PublishError(f"Every check of '{empty[0]}' passes on the files that students start from, before they write "
                           "anything. Add a check that fails until the part is done.")
    ran = [f"all {len(steps.steps) - len(steps.grades)} steps work on the solution"] if steps else []
    return ran + [f"{part}: all {len(passed)} check(s) pass on the solution, and {len(start[part][1])} on the starting files"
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

@dataclass(frozen=True)
class Course:
    """What the course's config says of a unit."""
    portal: str
    id: str
    unit: str           # its name there
    folder: str         # in the public repository
    question: str       # the address of its first question


def _course(config: Path | None, unit: Path, qtag: str) -> Course:
    if config is None:
        raise PublishError(f"No llmgrader_config.xml was found above {unit}. Students' files name the portal and the unit, "
                           "which come from it.")
    root = ET.parse(config).getroot()
    names, ids, files, name = {}, {}, {}, ""
    for u in root.findall("units/unit"):
        this = (u.findtext("name") or "").strip()
        names[this], ids[this] = [], (u.findtext("id") or "").strip()
        files[this] = (u.findtext("source") or "").strip()
        if files[this] and (config.parent / files[this]).resolve() == unit:
            name = this
            names[this] = [q.get("qtag") or "" for q in ET.parse(unit).getroot().findall("question")]
    portal = (root.findtext("course/portal") or "").strip().rstrip("/")
    course_id = (root.findtext("course/course_id") or "").strip()
    missing = [what for what, there in ((f"a <unit> with the source {unit.name}", name), ("<portal> in <course>", portal),
                                        ("<course_id> in <course>", course_id)) if not there]
    if missing:
        raise PublishError(f"Students' files name the portal and the unit, so {config.name} needs {' and '.join(missing)}.")
    parts = QuestionRefs(names, ids).parts_for(name, qtag)
    return Course(portal, course_id, name, lab_documents.published_folder(files[name], files.values()),
                  f"{portal}/c/{course_id}/q/" + "/".join(quote(p, safe="") for p in parts))


def _status(target: Path, data: bytes) -> str:
    if not target.is_file():
        return "new"
    # Git on Windows may have checked it out with CRLF.
    same = target.read_bytes().replace(b"\r\n", b"\n") == data.replace(b"\r\n", b"\n")
    return "unchanged" if same else "changed"


def make_plan(lab: Path, public: Path, *, repo: str = "", run_checks: bool = True,
              python: str = sys.executable) -> Plan:
    """Everything that publishing this unit would write. Raises PublishError.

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
        raise PublishError(f"{public} is in the same repository as the unit. It is published into the "
                           "public course repository, which has to be another one.")

    report = check_unit(unit, config_path=config)
    if report.errors:
        raise PublishError("The unit has errors:\n  " + "\n  ".join(report.errors))
    root = ET.parse(unit).getroot()
    documents = lab_documents.read_documents(root)
    questions = [q for q in root.findall("question") if q.find("submission") is not None]
    if questions:
        _check_all_settled(unit, root, documents)
    everything = root.findall("question")
    if not everything:
        raise PublishError("The unit has no questions yet.")
    course = _course(config, unit, (questions or everything)[0].get("qtag") or "")
    title = (root.get("title") or "").strip() or _line(course.unit)
    folder, image_folder = course.folder, f"docs/{course.folder}/images"
    _check_not_anothers(public / folder / lab_rules.RESPONSES, course.unit)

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
                path = f"{folder}/{d.given_path}"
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
    plan.withheld += ["the solution and the grading notes"] if len(questions) == len(everything) else [
        "the text, the solution, the rubric and the grading notes of the questions" + (" that are not a lab" if questions else "")]

    hidden = [q.get("qtag") for q in questions if rubric_hidden_in(q)]
    if hidden:
        plan.withheld.append(f"the rubric of {', '.join(hidden)}, which students see only with a grade")

    if questions:
        try:
            lab_sources = lab_documents.lab_sources(root)
            _check_files(questions)
        except (DocumentError, lab_rules.RuleError) as exc:
            raise PublishError(str(exc)) from exc
        rubric = _rubric(title, questions, documents, public_paths, open_texts, course.question, repo,
                         lab_documents.student_commands(folder, repo or public.name, results=bool(parts),
                                                        steps=next((c["steps"] for p in parts if (c := p.get("checks", {})).get("steps")), "")), parts,
                         lab_sources)
        for src in sorted({f for q in questions if (c := lab_documents.read_checks(q)) for f in lab_documents.checks_files(c)}):
            text = (unit.parent / src).read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
            build = any(src == (lab_documents.read_checks(q) or {}).get("steps") for q in questions)
            add(f"{folder}/{src}", text.encode("utf-8"), f"the lab's {'steps' if build else 'checks'}, as they are")
            texts[f"{folder}/{src}"] = text
        add(f"{folder}/{RUBRIC_FILE}", rubric.encode("utf-8"), "the question and the points" if len(hidden) == len(questions)
            else "the question, the rubric and the points")
        texts[f"{folder}/{RUBRIC_FILE}"] = rubric
    responses = _responses(course, everything, [path.removeprefix(f"{folder}/") for path in outputs])
    add(f"{folder}/{lab_rules.RESPONSES}", responses.encode("utf-8"), "which file answers each question")
    texts[f"{folder}/{lab_rules.RESPONSES}"] = responses

    shared = {(e.text or "").strip() for e in root.findall("documents/allow_shared")}
    _check_no_leak(texts, skeletons, shared)

    if run_checks and any("checks" in p for p in parts):
        given = {path.removeprefix(folder + "/"): data for path, (data, _) in outputs.items()
                 if path.startswith(folder + "/")}
        plan.checked = _check_the_checks(parts, questions, given, _solution_files(root, documents, sources), python)

    for path, (data, what) in sorted(outputs.items()):
        target = public / path
        if not target.resolve().is_relative_to(public):
            raise PublishError(f"{path} leads out of the public repository.")
        if target.is_dir():
            raise PublishError(f"{target} is a folder, and a file has to go there.")
        plan.files.append(PublishedFile(path, data, what, _status(target, data)))
    plan.others = [rel for at in (folder, image_folder) for p in sorted((public / at).rglob("*"))
                   if p.is_file() and (rel := p.relative_to(public).as_posix()) not in outputs
                   and not _ignored(rel, list(DEFAULT_IGNORE))]
    plan.copied = [rel for rel in plan.others if rel.startswith(f"{folder}/") and PurePosixPath(rel).name.lower() != GUIDELINES
                   and not rel.removeprefix(f"{folder}/").startswith((*RESULT_FOLDERS, "grades/", "grades_final/"))]
    plan.others = [rel for rel in plan.others if rel not in plan.copied]
    return plan


def write_plan(plan: Plan) -> None:
    for f in plan.stale:
        target = plan.public / f.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(f.data)
