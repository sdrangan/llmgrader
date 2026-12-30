"""A lab's reference documents, and the references to them in its rubric.

plans/lab_documents.md.  A unit's ``<documents>`` lists files -- expected plots,
expected numbers, reference code -- and ``<doc ref="id"/>`` in a solution,
rubric condition or grading note points to one.  The reference is also what
sends the document: a question's grading call carries the documents it refers
to, and no others.  ``<file ref="id"/>`` points to a file the student submits.

The build copies the documents to ``DOCUMENTS_DIR`` in the package, under the
unit's own path there, and the parser reads them back.  No route serves that
folder: ``services/pkg_assets.py`` refuses it.

A question of a lab with ``<checks>`` is a *part* of it (plans/lab_checks.md):
llmgrader-lab runs the author's checks on the student's computer, and
``<check ref="id"/>`` points to what one found.

A document's ``student`` attribute is about the published lab folder
(``lab_publish.py``): students get the whole file, a skeleton of it, or nothing.
The grader gets what they were given, so that nobody earns points for it.
"""

from __future__ import annotations

import ast
import base64
import io
import os
import re
import shutil
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from llmgrader.services import lab_rules, lab_skeleton
from llmgrader.services.question_refs import slugify

DOCUMENTS_DIR = "unit_documents"
DEFAULT_LEVEL = "private"
#: <document repo="course">: its files are in the public course repository.
COURSE = "course"
MCP_CONFIG = "llmgrader_mcp_config.xml"
#: Under a unit's documents in the package. No document id starts with "_".
CHECKS_DIR = "_checks"

#: Written by llmgrader_publish_lab in the student's folder, so no document may be.
RUBRIC_FILE = "RUBRIC.md"
PUBLISH_OWN = (lab_rules.RESPONSES, RUBRIC_FILE)

#: The student's tool, from the version that can run a lab in steps (plans/lab_steps.md).
STEPS_TOOL = "llmgrader-lab>=0.10"

#: The longest side of an image sent to a model, and its largest size.
MAX_IMAGE_SIDE = 2000
MAX_IMAGE_BYTES = 3_500_000
MAX_IMAGE_PIXELS = 50_000_000

#: A rough price of one question's documents, in tokens, above which the checks warn.
WARN_TOKENS = 30_000
IMAGE_TOKENS = 1_500

_REF_RE = re.compile(r"""<(doc|file|check)\s+ref\s*=\s*(["'])(.*?)\2\s*(?:/>|>\s*</\1\s*>)""", re.S)
_TAG_RE = re.compile(r"<(doc|file|check)\b[^>]*>")
_LABELS = {"doc": "document", "file": "student file", "check": "check"}

#: The parts of a question that may hold references, and those that students see.
_REF_FIELDS = ("solution", "grading_notes")
_ITEM_REF_FIELDS = ("condition", "notes")


class DocumentError(ValueError):
    """A document that cannot be used, with a message for the lab's author."""


@dataclass(frozen=True)
class Document:
    id: str
    src: str
    mcp: str
    description: str
    student: str = "none"       # none | skeleton | full
    to: str = ""
    repo: str = ""              # "" for the unit's own, or COURSE

    @property
    def paths(self) -> list[str]:
        """The files it is made from. Only one in the course repository can have several."""
        return [p.strip() for p in self.src.split(",") if p.strip()] if self.repo else [self.src]

    @property
    def name(self) -> str:
        return ", ".join(PurePosixPath(p).name for p in self.paths)

    @property
    def given_path(self) -> str | None:
        """Where students find it in the lab's folder, or None if they get nothing."""
        return None if self.student == "none" else self.to or self.src

    @property
    def kind(self) -> str | None:
        kinds = {lab_rules.file_kind(p) for p in self.paths}
        return kinds.pop() if len(kinds) == 1 else None

    @property
    def package_name(self) -> str:
        return self.id + (".md" if self.repo and self.kind != "image" else PurePosixPath(self.src).suffix.lower())


# ------------------------------------------------------------- reading the XML

def _text(elem: ET.Element | None) -> str:
    from llmgrader.services.unit_parser import element_text
    return element_text(elem)


def _line(elem: ET.Element) -> str:
    return " ".join("".join(elem.itertext()).split())


def read_documents(root: ET.Element) -> list[Document]:
    return [Document((d.get("id") or "").strip(), (d.get("src") or "").strip(),
                     (d.get("mcp") or ("open" if d.get("repo") else DEFAULT_LEVEL)).strip(), _line(d),
                     (d.get("student") or "none").strip(), (d.get("to") or "").strip(),
                     (d.get("repo") or "").strip())
            for d in root.findall("documents/document")]


def part_labels(question: ET.Element) -> list[str]:
    """The labels of a question's own parts, or [] for one that has only one."""
    labels = [(p.findtext("part_label") or p.get("id") or "all").strip() for p in question.findall("parts/part")]
    return labels if len(labels) > 1 else []


def _named_parts(elem: ET.Element) -> list[str]:
    """The parts that a <file> or a <check> names. Empty means all of them."""
    names = [name.strip() for name in (elem.get("part") or "").split(",")]
    return [] if "all" in names else [name for name in names if name]


def read_submission(question: ET.Element) -> dict | None:
    """What a question asks to be submitted, or None for one that is typed in.

    ``parts`` is only in a file that names the parts of the question that use it.
    """
    elem = question.find("submission")
    if elem is None:
        return None
    sources = elem.get("sources")
    return {"sources": [lab_rules.GITHUB] if sources is None else [s.strip() for s in sources.split(",") if s.strip()],
            "files": [{"id": (f.get("id") or "").strip(), "path": (f.get("path") or "").strip(),
                       "alt": (f.get("alt") or "").strip(), "description": _line(f),
                       **({"parts": parts} if (parts := _named_parts(f)) else {})}
                      for f in elem.findall("file")]}


def read_checks(question: ET.Element) -> dict | None:
    """A question's ``<checks>``, or None. It has ``function``, or ``steps`` for a lab in steps."""
    elem = question.find("checks")
    if elem is None:
        return None
    limit = (elem.get("time_limit") or "").strip()
    return {"src": (elem.get("src") or "").strip(),
            **{k: elem.get(k).strip() for k in ("function", "steps") if (elem.get(k) or "").strip()},
            **({"time_limit": int(limit)} if limit.isdigit() else {}),
            "items": [{"id": (c.get("id") or "").strip(), "description": _line(c),
                       **({"part": ", ".join(parts)} if (parts := _named_parts(c)) else {})}
                      for c in elem.findall("check")]}


def part_option(label: str) -> str:
    """How a command of the student's tool names one part of a question."""
    return f'--part "{label}"' if " " in label else f"--part {label}"


def used_labels(question: ET.Element) -> list[str]:
    """A question's parts, if a file or a check names one. Only then does --part name them."""
    named = [*question.findall("submission/file"), *question.findall("checks/check")]
    return part_labels(question) if any(map(_named_parts, named)) else []


def for_part(question: dict, label: str) -> tuple[list[dict], dict | None]:
    """``(files, checks)`` that grading one part of a loaded question needs, or "all" of it."""
    files, checks = question["submission"]["files"], question.get("checks")
    if label == "all":
        return files, checks
    if checks:
        items = [c for c in checks["items"] if lab_rules.used_by(label, c.get("part", ""))]
        checks = {**checks, "items": items} if items else None
    return [f for f in files if lab_rules.used_by(label, *f.get("parts", []))], checks


def part_id(question: ET.Element) -> str:
    """The name of a question in ``--part`` and in ``results_final/<part>.json``."""
    return slugify(question.get("qtag") or "")


def lab_parts(root: ET.Element) -> list[dict]:
    """The parts of a lab, as ``lab_rules.read_parts`` takes them. Empty for a lab that has no use for
    them: one with no checks, and no files in ``results_final``."""
    parts, used = [], False
    for question in root.findall("question"):
        submission = read_submission(question)
        if submission is None:
            continue
        checks = read_checks(question)
        used = used or bool(checks) or any(lab_rules.is_result(p) for p in submitted_paths(question))
        parts.append({"id": part_id(question), "title": (question.get("qtag") or "").strip(),
                      **({"labels": labels} if (labels := used_labels(question)) else {}),
                      "files": [{k: v for k, v in f.items() if v} for f in submission["files"]],
                      **({"checks": checks} if checks else {})})
    return parts if used else []


def lab_sources(root: ET.Element) -> list[str]:
    """Where a lab's files may come from. Its questions share one folder, so they must agree."""
    found = [s["sources"] for s in map(read_submission, root.findall("question")) if s]
    if any(sources != found[0] for sources in found):
        raise DocumentError("the lab's questions allow different sources. Give every <submission> the same sources=.")
    return found[0]


def refs_in(text: str) -> set[tuple[str, str]]:
    """``{("doc" | "file" | "check", id)}`` for every well-formed reference in *text*."""
    return {(m.group(1), m.group(3).strip()) for m in _REF_RE.finditer(text or "")}


def replace_refs(text: str) -> str:
    """References as the labels that the prompt gives the files."""
    return _REF_RE.sub(lambda m: f"[{_LABELS[m.group(1)]}: {m.group(3).strip()}]", text or "")


def _ref_texts(question: ET.Element) -> list[tuple[str, str]]:
    """``(where, text)`` for each place that a question may hold references."""
    texts = [(f"<{name}>", _text(question.find(name))) for name in _REF_FIELDS]
    for item in question.findall("rubrics/item"):
        texts += [(f"rubric item '{item.get('id')}' <{name}>", _text(item.find(name)))
                  for name in _ITEM_REF_FIELDS]
    return texts


def question_refs(question: ET.Element) -> set[tuple[str, str]]:
    return set().union(*(refs_in(text) for _, text in _ref_texts(question)))


def submitted_paths(question: ET.Element) -> set[str]:
    submission = read_submission(question)
    return {path for f in (submission["files"] if submission else [])
            for path in (f["path"], f["alt"]) if path}


def _graded_documents(root: ET.Element) -> list[Document]:
    """The documents that a grader may need. The rest are only given to students,
    and may be of any type and size, such as data."""
    questions = root.findall("question")
    refs = set().union(*(question_refs(q) for q in questions))
    submitted = set().union(*(submitted_paths(q) for q in questions))
    return [d for d in read_documents(root)
            if d.student == "none" or ("doc", d.id) in refs or (d.given_path in submitted and d.kind == "text")]


# ------------------------------------------------------------------ the checks

#: A warning here, so that a portal still loads such a unit, and an error in ``llmgrader_validate``.
FILES_AND_TOOL = (
    "has both <submission> and <tool>web_search</tool>. A question is a file submission, where the model reads the "
    "listed files, or an open project, where it browses a public link. Remove <tool> to have the files graded, or "
    "remove <submission> if the files cannot be named in advance.")


def unit_problems(root: ET.Element) -> tuple[list[str], list[str]]:
    """``(errors, warnings)`` that the unit file shows by itself.

    The schema checks the ids, the levels and what is required.
    """
    errors: list[str] = []
    warnings: list[str] = []
    documents = read_documents(root)
    known = {d.id for d in documents}
    used: set[str] = set()
    graded = {d.id for d in _graded_documents(root)}
    submitted = set().union(*(submitted_paths(q) for q in root.findall("question")))
    given: dict[str, str] = {}

    for d in documents:
        where = f"/unit/documents/document[@id='{d.id}']"
        if not d.description:
            errors.append(f"{where}: Needs a description. It tells the grader what the file is.")
        if d.kind is None and d.id in graded:
            errors.append(f"{where}: '{d.src}' is not a type that can be sent to a grader. "
                          "Use an image (PNG, JPEG, GIF, WebP), Markdown, text, code or a notebook.")
        errors += [f"{where}: {problem}" for problem in filter(None, map(_src_problem, d.paths))]
        errors += [f"{where}: {problem}" for problem in _course_problems(d)]
        errors += [f"{where}: {e}" for e in _student_problems(d)]
        if d.given_path:
            other = given.setdefault(d.given_path.lower(), d.id)
            if other != d.id:
                errors.append(f"{where}: students would get '{d.given_path}' from '{other}' too.")
        if d.student == "skeleton" and submitted and d.given_path not in submitted:
            warnings.append(f"{where}: students fill in '{d.given_path}', and no question asks them to submit it.")

    errors += [f"/unit: {e}" for e in _part_problems(lab_parts(root))]

    for question in root.findall("question"):
        path = f"/unit/question[@qtag='{(question.get('qtag') or '').strip()}']"
        submission = read_submission(question)
        file_ids = {f["id"] for f in submission["files"]} if submission else set()
        errors += [f"{path}: {e}" for e in _submission_problems(submission)]
        checks = read_checks(question)
        check_ids = {c["id"] for c in checks["items"]} if checks else set()
        if checks:
            errors += [f"{path}: <checks>: {e}" for e in _checks_problems(checks, question)]
        errors += [f"{path}: {e}" for e in _label_problems(question)]
        if submission and question.find("tool") is not None:
            warnings.append(f"{path}: {FILES_AND_TOOL}")

        for where, text in _ref_texts(question):
            for kind, ref in sorted(refs_in(text)):
                if kind == "doc" and ref not in known:
                    errors.append(f"{path}: {where}: <doc ref=\"{ref}\"/> names no <document> of this unit.")
                if kind == "file" and ref not in file_ids:
                    errors.append(f"{path}: {where}: <file ref=\"{ref}\"/> names no <file> of this "
                                  "question's <submission>.")
                if kind == "check" and ref not in check_ids:
                    errors.append(f"{path}: {where}: <check ref=\"{ref}\"/> names no <check> of this "
                                  "question's <checks>.")
            if where.endswith("<condition>") and {k for k, _ in refs_in(text)} & {"check", "file"} == {"check"}:
                warnings.append(f"{path}: {where}: points to a check and to no file. A student can edit what a "
                                "check found, so name the file to read as well.")
            for tag in _TAG_RE.finditer(_REF_RE.sub("", text)):
                if (tag.group(1) == "doc" and documents) or re.search(r"\bref\b", tag.group(0)):
                    errors.append(f"{path}: {where}: {tag.group(0)} is not a reference. "
                                  f"Write <{tag.group(1)} ref=\"...\"/>.")
        used |= {ref for kind, ref in question_refs(question) if kind == "doc"}

        shown = [("<question_text>", _text(question.find("question_text")))]
        shown += [(f"rubric item '{i.get('id')}' <display_text>", _text(i.find("display_text")))
                  for i in question.findall("rubrics/item")]
        errors += [f"{path}: {where}: a reference cannot go here, where students read it. Put it in "
                   "<condition>, <notes>, <grading_notes> or <solution>."
                   for where, text in shown if refs_in(text)]

    warnings += [f"/unit/documents/document[@id='{d.id}']: No question refers to it, so it is never sent."
                 for d in documents if d.id not in used and d.student == "none"]
    return errors, warnings


def _label_problems(question: ET.Element) -> list[str]:
    """What is wrong with the parts that files and checks name.

    A part can be graded by itself, with only its own files and checks. So an item
    cannot point to a file that its part does not use.
    """
    problems, labels = [], part_labels(question)
    uses: dict[tuple[str, str], list[str]] = {}
    for kind, elems in (("file", question.findall("submission/file")), ("check", question.findall("checks/check"))):
        for elem in elems:
            named, name = _named_parts(elem), f'<{kind} id="{elem.get("id")}">'
            uses[kind, (elem.get("id") or "").strip()] = named
            unknown = [p for p in named if p not in labels]
            if unknown:
                problems.append(f"{name}: part '{unknown[0]}' is not a part of this question. " + (
                    f"Its parts are: {', '.join(labels)}. Put commas between several." if labels else
                    "It has only one, so leave out part=."))
            if kind == "check" and len(named) > 1:
                problems.append(f"{name}: names {len(named)} parts. A check belongs to one part, or to all of them "
                                "if it has no part=.")
    files = [named for (kind, _), named in uses.items() if kind == "file"]
    problems += [f"<submission>: no <file> is for part {label}, so it cannot be graded by itself."
                 for label in labels if files and not any(not named or label in named for named in files)]
    for item in question.findall("rubrics/item"):
        part = (item.get("part") or item.findtext("part") or "").strip() or "all"
        judged = labels if part == "all" else [part]
        for name in _ITEM_REF_FIELDS:
            for kind, ref in sorted(refs_in(_text(item.find(name)))):
                named = uses.get((kind, ref))
                missing = [p for p in judged if named and p not in named]
                if missing:
                    problems.append(
                        f"rubric item '{item.get('id')}' <{name}>: <{kind} ref=\"{ref}\"/> is not there when part "
                        f"{missing[0]} is graded by itself. Add {missing[0]} to its part=, or leave its part= out.")
    return problems


def _course_problems(d: Document) -> list[str]:
    """What is wrong with a document whose files are in the course repository."""
    if not d.repo:
        return []
    problems = [f"write '{p}' as '{clean}'." for p in d.paths if (clean := str(PurePosixPath(p))) != p]
    if not d.paths:
        problems.append("src names no file.")
    if d.kind == "image" and len(d.paths) > 1:
        problems.append("several files are joined into one text, so each image needs a <document> of its own.")
    if d.student != "none":
        problems.append(f"student=\"{d.student}\" is for your own files. This one is public already.")
    return problems


def _student_problems(d: Document) -> list[str]:
    """What is wrong with what a document gives to students."""
    if d.student == "none":
        return ["to= says where students find it, so it needs student=\"skeleton\" or \"full\"."] if d.to else []
    problems = []
    try:
        if lab_rules.clean_path(d.given_path) != d.given_path:
            problems.append(f"write '{d.given_path}' as '{lab_rules.clean_path(d.given_path)}'.")
    except lab_rules.RuleError as exc:
        problems.append(f"{exc}. Say where students find it with to=\"...\".")
    if d.given_path.lower() in {name.lower() for name in PUBLISH_OWN}:
        problems.append(f"'{d.given_path}' is written by llmgrader_publish_lab. Choose another name.")
    if PurePosixPath(d.given_path).suffix.lower() != PurePosixPath(d.src).suffix.lower():
        problems.append(f"'{d.given_path}' must keep the extension of '{d.src}'.")
    if d.student == "full" and d.mcp != "open":
        problems.append(f"student=\"full\" gives the whole file to every student, so it cannot be "
                        f"mcp=\"{d.mcp}\". Write mcp=\"open\", or give them a skeleton.")
    if d.student == "skeleton":
        if d.mcp == "open":
            problems.append("mcp=\"open\" shows an assistant the whole file, with the parts that the skeleton "
                            "leaves out. Write mcp=\"private\" or \"tutor\".")
        if not lab_skeleton.can_mark(d.src):
            problems.append(f"'{d.src}' is not a type that can hold markers, so it cannot be a skeleton.")
    return problems


def _part_problems(parts: list[dict]) -> list[str]:
    """What stops the student's tool from reading the lab's parts."""
    if not parts:
        return []
    nameless = [p["title"] for p in parts if not p["id"]]
    if nameless:
        return [f"The question '{nameless[0]}' is a part of the lab, which is named by its letters a-z and digits. "
                "Give it a qtag that has some."]
    try:
        lab_rules.read_parts(parts)
    except lab_rules.RuleError as exc:
        return [f"{exc}."]
    return []


def _checks_problems(checks: dict, question: ET.Element) -> list[str]:
    problems = []
    if ("function" in checks) == ("steps" in checks):
        problems.append("needs function=, a function in src, or steps=, the build file of a lab in steps. "
                        + ("It has both." if "steps" in checks else "It has neither."))
    if question.find("submission") is None:
        problems.append("needs a <submission>: the checks run on the files that a student submits.")
    for name in ("src", "steps"):
        path = checks.get(name)
        if path is None:
            continue
        try:
            if lab_rules.clean_path(path) != path or not path.endswith(".py"):
                problems.append(f"{name} '{path}' must be a Python file in the lab's folder.")
        except lab_rules.RuleError as exc:
            problems.append(f"{name}: {exc}.")
    if "steps" in checks:
        if checks["steps"] == checks["src"]:
            problems.append("steps= is the build file, and src= the file with the check methods. They are two files.")
        problems += [f"'{p}' is a notebook, and a lab in steps imports the student's code. Ask for .py files."
                     for p in sorted(submitted_paths(question)) if p.lower().endswith(".ipynb")]
    problems += [f"<check id=\"{c['id']}\"> needs a description, which students and the grader see."
                 for c in checks["items"] if not c["description"]]
    problems += [f"'{p}' is in {lab_rules.RESULTS}/, which is made again on every run and never committed. "
                 f"Ask for it in {lab_rules.FINAL}/."
                 for p in sorted(submitted_paths(question)) if p.startswith(lab_rules.RESULTS + "/")]
    return problems


def checks_files(checks: dict) -> list[str]:
    """The author's files. Their hashes together are the version of the checks: see ``CheckSpec.sources``."""
    return [checks[k] for k in ("src", "steps") if k in checks]


def checks_sources(checks: dict, unit_path: Path) -> dict[str, Path]:
    """The files that hold a question's checks, once they are known to have them."""
    sources, trees = {}, {}
    for key in ("src", "steps"):
        if key not in checks:
            continue
        name = checks[key]
        sources[name] = Path(unit_path).resolve().parent / name
        if not sources[name].is_file():
            raise DocumentError(f"<checks>: {key} '{name}' does not exist.")
        try:
            trees[key] = ast.parse(sources[name].read_bytes())
        except (SyntaxError, ValueError) as exc:
            raise DocumentError(f"<checks>: '{name}' is not a Python program that can be read: {exc}.") from exc
    if "steps" in checks:
        # The tool finds the lab by this call.
        if not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "main"
                   for n in ast.walk(trees["steps"])):
            raise DocumentError(f"<checks>: '{checks['steps']}' does not end with lab.main().")
    elif checks.get("function") not in {n.name for n in trees["src"].body if isinstance(n, ast.FunctionDef)}:
        raise DocumentError(f"<checks>: '{checks['src']}' has no function named '{checks.get('function')}'.")
    return sources


def all_checks_sources(root: ET.Element, unit_path: Path) -> dict[str, Path]:
    """The files of all of a unit's checks, each once."""
    found = {}
    for checks in filter(None, map(read_checks, root.findall("question"))):
        found |= checks_sources(checks, unit_path)
    return found


def _source_problems(sources: list[str]) -> list[str]:
    known = "Write one or more of: " + ", ".join(lab_rules.SOURCES) + ", with commas between them."
    if not sources:
        return [f"<submission>: sources= is empty. {known}"]
    problems = []
    for name in dict.fromkeys(sources):
        if name not in lab_rules.SOURCES:
            problems.append(f"<submission>: '{name}' is not a source of files. {known}")
        elif sources.count(name) > 1:
            problems.append(f"<submission>: sources= lists '{name}' twice.")
    return problems


def _submission_problems(submission: dict | None) -> list[str]:
    problems = _source_problems(submission["sources"]) if submission else []
    seen: set[str] = set()
    for f in submission["files"] if submission else []:
        kinds = set()
        for path in filter(None, (f["path"], f["alt"])):
            try:
                if lab_rules.clean_path(path) != path:
                    raise lab_rules.RuleError(f"write '{path}' as '{lab_rules.clean_path(path)}'")
            except lab_rules.RuleError as exc:
                problems.append(f"<file id=\"{f['id']}\">: {exc}.")
                continue
            if path in seen:
                problems.append(f"<file id=\"{f['id']}\">: '{path}' is listed twice.")
            seen.add(path)
            kinds.add(lab_rules.file_kind(path))
        if None in kinds:
            problems.append(f"<file id=\"{f['id']}\">: not a type that can be graded. Ask for an image "
                            "(PNG, JPEG, GIF, WebP), Markdown, text, code or a notebook.")
        elif len(kinds) > 1:
            problems.append(f"<file id=\"{f['id']}\">: path and alt must both be images, or both text.")
        if not f["description"]:
            problems.append(f"<file id=\"{f['id']}\">: Needs a description, which students see.")
    return problems


def _src_problem(src: str) -> str | None:
    if not src or "\\" in src or ":" in src or src.startswith("/"):
        return f"src '{src}' must be a path relative to the unit file, with forward slashes."
    return None


def repository_root(path: Path, default: Path) -> Path:
    """The repository that holds *path*, or *default* outside one."""
    return next((p for p in path.resolve().parents if (p / ".git").exists()), default.resolve())


def course_folder(unit_path: Path) -> Path:
    """The clone of the public course repository, which the MCP config above a unit names."""
    from llmgrader.coursemcp.materials import MaterialsError, course_clone     # it imports this module

    config = next((p / MCP_CONFIG for p in Path(unit_path).resolve().parents if (p / MCP_CONFIG).is_file()), None)
    if config is None:
        raise DocumentError(f"repo=\"course\" needs a {MCP_CONFIG} that names the course repository, "
                            "in <code repo=\"...\" root=\"...\">.")
    try:
        folder = course_clone(config)
    except MaterialsError as exc:
        raise DocumentError(f"repo=\"course\": {exc}") from exc
    if folder is None:
        raise DocumentError(f"repo=\"course\" needs <code repo=\"...\" root=\"...\"> in {config.name}, "
                            "where root is your clone of the course repository.")
    if not folder.is_dir():
        raise DocumentError(f"the course repository is not at {folder}. Clone it there.")
    return folder


def document_files(document: Document, unit_path: Path, root: Path, course: Path | None = None) -> list[Path]:
    """The files that a document is made from. *root* is the unit's repository, and *course*
    the clone of the course repository, if it is not the one that the MCP config names."""
    base = Path(unit_path).resolve().parent
    if document.repo:
        base = root = (course or course_folder(unit_path)).resolve()
    files = []
    for path in document.paths:
        problem = _src_problem(path)
        if problem:
            raise DocumentError(problem)
        source = (base / path).resolve()
        if not source.is_relative_to(root):
            raise DocumentError(f"src '{path}' is outside the {'course ' if document.repo else ''}repository.")
        if not source.is_file():
            raise DocumentError(f"src '{path}' does not exist" + (f" in {base}." if document.repo else "."))
        files.append(source)
    return files


def without_front_matter(text: str) -> str:
    """A page of a website without the settings between two lines of ``---`` at its top."""
    return re.sub(r"\A---[ \t]*\n(?:.*\n)*?---[ \t]*(?:\n|\Z)\s*", "", text)


def document_bytes(document: Document, files: list[Path]) -> bytes:
    """A document as the package holds it: the file itself, or the course's pages as one text."""
    if not document.repo or document.kind == "image":
        return files[0].read_bytes()
    texts = []
    for path, file in zip(document.paths, files):
        try:
            text = lab_rules.read_text(path, file.read_bytes())
        except lab_rules.RuleError as exc:
            raise DocumentError(f"{path} {exc}.") from exc
        if PurePosixPath(path).suffix.lower() in (".md", ".html"):
            text = without_front_matter(text)
        texts.append((f"[From {path}]\n\n" if len(files) > 1 else "") + text.strip())
    return ("\n\n".join(texts) + "\n").encode("utf-8")


def file_problems(unit_path: Path, *, default_root: Path) -> tuple[list[str], list[str]]:
    """``(errors, warnings)`` about the documents' files, read from disk."""
    errors, warnings = [], []
    try:
        root = ET.parse(unit_path).getroot()
    except (ET.ParseError, OSError):
        return errors, warnings     # reported already
    repository = repository_root(unit_path, default_root)
    tokens: dict[str, int] = {}
    graded = {d.id for d in _graded_documents(root)}
    for d in read_documents(root):
        try:
            files = document_files(d, unit_path, repository)
            given_bytes(d, files[0])
            if d.id not in graded:
                continue
            loaded = load_document(d, document_bytes(d, files))
        except DocumentError as exc:
            errors.append(f"{unit_path}: /unit/documents/document[@id='{d.id}']: {exc}")
            continue
        tokens[d.id] = IMAGE_TOKENS if d.kind == "image" else len(loaded["text"]) // 4
    for question in root.findall("question"):
        checks = read_checks(question)
        if checks:
            try:
                checks_sources(checks, unit_path)
            except DocumentError as exc:
                errors.append(f"{unit_path}: /unit/question[@qtag='{question.get('qtag')}']: {exc}")
        total = sum(tokens.get(ref, 0) for kind, ref in question_refs(question) if kind == "doc")
        if total > WARN_TOKENS:
            warnings.append(f"{unit_path}: /unit/question[@qtag='{question.get('qtag')}']: its documents add about "
                            f"{total:,} tokens to every grading call. Refer to fewer, or shorten them.")
    return errors, warnings


# ------------------------------------------------------- what students are given

def given_bytes(document: Document, source: Path) -> tuple[bytes, lab_skeleton.Skeleton | None]:
    """``(content, skeleton)`` that students get of a file, once it is known to be usable."""
    data = source.read_bytes()
    if document.student == "none":
        return b"", None
    try:
        text = _decode(document, data)
        if document.student == "skeleton":
            skeleton = lab_skeleton.make_skeleton(document.src, text)
            lab_skeleton.check_parses(document.src, text)
            return skeleton.text.encode("utf-8"), skeleton
        if text is not None and document.kind == "text":
            data = lab_skeleton.whole_file(document.src, text).encode("utf-8")
        return data, None
    except lab_skeleton.SkeletonError as exc:
        raise DocumentError(str(exc)) from exc


def _decode(document: Document, data: bytes) -> str | None:
    """A file's text, or None for one that is not text, which only student="full" allows."""
    try:
        text = data.decode("utf-8-sig")
        if "\0" not in text:
            return text
    except UnicodeDecodeError:
        pass
    if document.student == "skeleton" or lab_skeleton.is_notebook(document.src):
        raise DocumentError(f"src '{document.src}' must be a text file in UTF-8.")
    return None


# ------------------------------------------------------- the student's commands

def published_folder(unit_source: str, others: Iterable[str]) -> str:
    """Where a unit is in the public course repository: at its own path in the private one.

    Its folder, or a folder named after its file if another unit is in the same one, or it is
    in none. *others* are the sources of all of the course's units."""
    def parts(source: str) -> tuple[str, ...]:
        path = PurePosixPath((source or "").strip().replace("\\", "/"))
        return tuple(p for p in path.with_suffix("").parts if p not in ("..", "/"))

    mine = parts(unit_source)
    shared = any(parts(o) != mine and parts(o)[:-1] == mine[:-1] for o in others)
    return "/".join(mine if shared or len(mine) < 2 else mine[:-1])


def student_commands(folder: str, repo: str = "", part: str | None = None, results: bool = False,
                     steps: str = "") -> dict[str, str]:
    """The commands of the student's tool for a lab, run in the student's own folder,
    with the course's repository (its GitHub address) beside it.

    With *results*, the lab has checks to run or results to copy, and *part* is
    the question that the commands are for. *steps* is the build file of a lab in steps."""
    course = repo.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") or "COURSE_REPOSITORY"

    def quoted(path: str) -> str:
        return f'"{path}"' if " " in path else path

    where = quoted(folder) + (f" {part}" if part else "")
    return {"install": f'pip install "{STEPS_TOOL}"' if steps else "pip install llmgrader-lab",
            "start": f"llmgrader_work start {quoted(f'../{course}/{folder}')}",
            **({"steps": f"python {quoted(steps)}"} if steps else {}),
            "check": f"llmgrader_work check {where}",
            **({"copy_results": f"llmgrader_work copy_results {where}"} if results else {}),
            "grade": f"llmgrader_work grade {where}",
            "copy_grades": f"llmgrader_work copy_grades {where}",
            "submit": f"llmgrader_work submit {quoted(folder)}"}


# ------------------------------------------------------------- in the package

def _package_folder(unit_file: str) -> Path:
    """Where a unit's documents are, from the unit's own path in the package."""
    return Path(DOCUMENTS_DIR, *PurePosixPath(unit_file.replace("\\", "/")).with_suffix("").parts)


def copy_documents(unit_path: Path, unit_file: str, package: Path, *, default_root: Path) -> list[Path]:
    """Copy a unit's documents into *package*. Returns the files copied from."""
    unit_path = Path(unit_path)
    root = ET.parse(unit_path).getroot()
    repository = repository_root(unit_path, default_root)
    folder = Path(package) / _package_folder(unit_file)
    sources = []
    for d in _graded_documents(root):
        try:
            files = document_files(d, unit_path, repository)
            data = document_bytes(d, files)
        except DocumentError as exc:
            raise DocumentError(f"{unit_path}: document '{d.id}': {exc}") from exc
        folder.mkdir(parents=True, exist_ok=True)
        (folder / d.package_name).write_bytes(data)
        sources += files
    try:
        of_checks = all_checks_sources(root, unit_path)
    except DocumentError as exc:
        raise DocumentError(f"{unit_path}: {exc}") from exc
    for src, source in of_checks.items():
        target = folder / CHECKS_DIR / src
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        sources.append(source)
    return sources


def document_sources(unit_path: Path, default_root: Path) -> list[Path]:
    """The files a unit's documents are copied from: what a package version hashes."""
    repository = repository_root(Path(unit_path), default_root)
    root = ET.parse(unit_path).getroot()
    return ([f for d in _graded_documents(root) for f in document_files(d, Path(unit_path), repository)]
            + list(all_checks_sources(root, Path(unit_path)).values()))


def load_checks(root: ET.Element, xml_path: str, package: str) -> dict[str, dict]:
    """``{qtag: checks}`` for a unit of a built package. ``hash`` is of the author's
    files, to tell whether a student ran the checks as they are now."""
    folder = Path(package) / _package_folder(os.path.relpath(xml_path, package)) / CHECKS_DIR
    loaded = {}
    for question in root.findall("question"):
        checks = read_checks(question)
        if not checks:
            continue
        hashes = []
        for name in checks_files(checks):
            if not (folder / name).is_file():
                raise DocumentError(f"the checks '{name}' are not in the package. Build it with create_soln_pkg.")
            hashes.append(lab_rules.file_hash(name, (folder / name).read_bytes()))
        loaded[question.get("qtag")] = {**checks, "part": part_id(question),
                                        "hash": lab_rules.checks_hash(hashes)}
    return loaded


def load_package_documents(root: ET.Element, xml_path: str, package: str) -> dict[str, dict]:
    """``{id: document}`` for a unit of a built package, contents included."""
    documents = _graded_documents(root)
    if not documents:
        return {}
    folder = Path(package) / _package_folder(os.path.relpath(xml_path, package))
    loaded = {}
    for d in documents:
        path = folder / d.package_name
        if not path.is_file():
            raise DocumentError(f"document '{d.id}' is not in the package. Build it with create_soln_pkg.")
        try:
            loaded[d.id] = load_document(d, path.read_bytes())
        except DocumentError as exc:
            raise DocumentError(f"document '{d.id}': {exc}") from exc
    return loaded


def load_document(document: Document, data: bytes) -> dict:
    """A document as a question carries it: ``text`` or ``image`` holds its content.

    *data* is what ``document_bytes`` gives, and the package holds.
    """
    name = document.package_name if document.repo else document.src     # its type is what counts
    problem = lab_rules.file_problem(name, data)
    if problem:
        raise DocumentError(f"{document.src} {problem}.")
    loaded = {"id": document.id, "name": document.name, "kind": document.kind,
              "mcp": document.mcp, "description": document.description}
    if document.kind == "image":
        try:
            loaded["image"] = model_image(data)
        except lab_rules.RuleError as exc:
            raise DocumentError(f"{document.src} {exc}.") from exc
    else:
        loaded["text"] = lab_rules.read_text(name, data)
        if document.student != "none":
            loaded["given"] = {"path": document.given_path, "text": _given_text(document, data)}
    return loaded


def _given_text(document: Document, data: bytes) -> str:
    """What students start from, as the grader reads it."""
    try:
        text = _decode(document, data) or ""
        if document.student == "skeleton":
            text = lab_skeleton.make_skeleton(document.src, text).text
        return lab_rules.read_text(document.src, text.encode("utf-8"))
    except lab_skeleton.SkeletonError as exc:
        raise DocumentError(str(exc)) from exc


def question_documents(question: ET.Element, loaded: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """``(documents, given files)`` for one question: the documents that it refers to,
    and what its students started from, for each file that it asks them to submit."""
    refs, submitted = question_refs(question), submitted_paths(question)
    documents = [{k: v for k, v in d.items() if k != "given"}
                 for doc_id, d in loaded.items() if ("doc", doc_id) in refs]
    given = [d["given"] for d in loaded.values() if d.get("given") and d["given"]["path"] in submitted]
    return documents, given


# --------------------------------------------------------------------- images

def model_image(data: bytes) -> str:
    """An image as a data URI that both providers accept, scaled down if it is large.

    The type comes from the bytes, not the file's name.  A RuleError says what is
    wrong, after the path.
    """
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            if width * height > MAX_IMAGE_PIXELS:
                raise lab_rules.RuleError(f"is {width} x {height} pixels, which is too large")
            image.load()
            animated = getattr(image, "is_animated", False)
            if max(width, height) <= MAX_IMAGE_SIDE and len(data) <= MAX_IMAGE_BYTES and not animated:
                return _data_uri(lab_rules.image_type(data), data)
            image = image.convert("RGBA")
    except lab_rules.RuleError:
        raise
    except Exception as exc:    # Pillow raises many kinds for a damaged file
        raise lab_rules.RuleError("is an image that cannot be opened") from exc

    image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    out = io.BytesIO()
    image.save(out, "PNG")
    if out.tell() <= MAX_IMAGE_BYTES:
        return _data_uri("image/png", out.getvalue())
    # On white, since JPEG has no transparency.
    flat = Image.new("RGB", image.size, "white")
    flat.paste(image, mask=image.getchannel("A"))
    out = io.BytesIO()
    flat.save(out, "JPEG", quality=85)
    return _data_uri("image/jpeg", out.getvalue())


def _data_uri(mime: str | None, data: bytes) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
