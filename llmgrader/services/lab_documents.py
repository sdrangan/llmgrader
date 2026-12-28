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
import json
import os
import re
import shutil
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from llmgrader.services import lab_rules, lab_skeleton
from llmgrader.services.question_refs import slugify

DOCUMENTS_DIR = "unit_documents"
DEFAULT_LEVEL = "private"
#: Under a unit's documents in the package. No document id starts with "_".
CHECKS_DIR = "_checks"

#: Written by llmgrader_publish_lab in the student's folder, so no document may be.
RUBRIC_FILE = "RUBRIC.md"
PUBLISH_OWN = (lab_rules.LAB_FILE, RUBRIC_FILE)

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

    @property
    def given_path(self) -> str | None:
        """Where students find it in the lab's folder, or None if they get nothing."""
        return None if self.student == "none" else self.to or self.src

    @property
    def kind(self) -> str | None:
        return lab_rules.file_kind(self.src)

    @property
    def package_name(self) -> str:
        return self.id + PurePosixPath(self.src).suffix.lower()


# ------------------------------------------------------------- reading the XML

def _text(elem: ET.Element | None) -> str:
    from llmgrader.services.unit_parser import element_text
    return element_text(elem)


def _line(elem: ET.Element) -> str:
    return " ".join("".join(elem.itertext()).split())


def read_documents(root: ET.Element) -> list[Document]:
    return [Document((d.get("id") or "").strip(), (d.get("src") or "").strip(),
                     (d.get("mcp") or DEFAULT_LEVEL).strip(), _line(d),
                     (d.get("student") or "none").strip(), (d.get("to") or "").strip())
            for d in root.findall("documents/document")]


def read_submission(question: ET.Element) -> dict | None:
    """What a question asks to be submitted, or None for one that is typed in."""
    elem = question.find("submission")
    if elem is None:
        return None
    return {"type": elem.get("type") or "github",
            "files": [{"id": (f.get("id") or "").strip(), "path": (f.get("path") or "").strip(),
                       "alt": (f.get("alt") or "").strip(), "description": _line(f)}
                      for f in elem.findall("file")]}


def read_checks(question: ET.Element) -> dict | None:
    """A question's ``<checks>``, as lab.json has them, or None."""
    elem = question.find("checks")
    if elem is None:
        return None
    limit = (elem.get("time_limit") or "").strip()
    return {"src": (elem.get("src") or "").strip(), "function": (elem.get("function") or "").strip(),
            **({"time_limit": int(limit)} if limit.isdigit() else {}),
            "items": [{"id": (c.get("id") or "").strip(), "description": _line(c)} for c in elem.findall("check")]}


def part_id(question: ET.Element) -> str:
    """The name of a question in ``--part`` and in ``results_final/<part>.json``."""
    return slugify(question.get("qtag") or "")


def lab_parts(root: ET.Element) -> list[dict]:
    """The parts of a lab, as lab.json lists them. Empty for a lab that has no use for
    them: one with no checks, and no files in ``results_final``."""
    parts, used = [], False
    for question in root.findall("question"):
        submission = read_submission(question)
        if submission is None:
            continue
        checks = read_checks(question)
        used = used or bool(checks) or any(lab_rules.is_result(p) for p in submitted_paths(question))
        parts.append({"id": part_id(question), "title": (question.get("qtag") or "").strip(),
                      "files": [{k: v for k, v in f.items() if v} for f in submission["files"]],
                      **({"checks": checks} if checks else {})})
    return parts if used else []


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
        problem = _src_problem(d.src)
        if problem:
            errors.append(f"{where}: {problem}")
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
        if submission and question.find("tool") is not None:
            warnings.append(f"{path}: <tool> is not needed with <submission>: the portal fetches the files.")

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
        lab_rules.parse_lab(json.dumps({"format": lab_rules.PARTS_FORMAT, "lab": "lab", "parts": parts}))
    except lab_rules.RuleError as exc:
        return [f"{exc}."]
    return []


def _checks_problems(checks: dict, question: ET.Element) -> list[str]:
    problems = []
    if question.find("submission") is None:
        problems.append("needs a <submission>: the checks run on the files that a student submits.")
    try:
        if lab_rules.clean_path(checks["src"]) != checks["src"] or not checks["src"].endswith(".py"):
            problems.append(f"src '{checks['src']}' must be a Python file in the lab's folder.")
    except lab_rules.RuleError as exc:
        problems.append(f"src: {exc}.")
    problems += [f"<check id=\"{c['id']}\"> needs a description, which students and the grader see."
                 for c in checks["items"] if not c["description"]]
    problems += [f"'{p}' is in {lab_rules.RESULTS}/, which is made again on every run and never committed. "
                 f"Ask for it in {lab_rules.FINAL}/."
                 for p in sorted(submitted_paths(question)) if p.startswith(lab_rules.RESULTS + "/")]
    return problems


def checks_source(checks: dict, unit_path: Path) -> Path:
    """The file that holds a question's checks, once it is known to have them."""
    source = Path(unit_path).resolve().parent / checks["src"]
    if not source.is_file():
        raise DocumentError(f"<checks>: src '{checks['src']}' does not exist.")
    try:
        tree = ast.parse(source.read_bytes())
    except (SyntaxError, ValueError) as exc:
        raise DocumentError(f"<checks>: '{checks['src']}' is not a Python program that can be read: {exc}.") from exc
    if checks["function"] not in {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}:
        raise DocumentError(f"<checks>: '{checks['src']}' has no function named '{checks['function']}'.")
    return source


def _all_checks(root: ET.Element) -> dict[str, dict]:
    """``{src: checks}``, each file once."""
    found = [c for c in map(read_checks, root.findall("question")) if c]
    return {c["src"]: c for c in found}


def _submission_problems(submission: dict | None) -> list[str]:
    problems = []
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


def document_source(document: Document, unit_path: Path, root: Path) -> Path:
    problem = _src_problem(document.src)
    if problem:
        raise DocumentError(problem)
    source = (unit_path.resolve().parent / document.src).resolve()
    if not source.is_relative_to(root):
        raise DocumentError(f"src '{document.src}' is outside the repository.")
    if not source.is_file():
        raise DocumentError(f"src '{document.src}' does not exist.")
    return source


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
            source = document_source(d, unit_path, repository)
            given_bytes(d, source)
            if d.id not in graded:
                continue
            loaded = load_document(d, source)
        except DocumentError as exc:
            errors.append(f"{unit_path}: /unit/documents/document[@id='{d.id}']: {exc}")
            continue
        tokens[d.id] = IMAGE_TOKENS if d.kind == "image" else len(loaded["text"]) // 4
    for question in root.findall("question"):
        checks = read_checks(question)
        if checks:
            try:
                checks_source(checks, unit_path)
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

def published_folder(unit_source: str) -> str | None:
    """Where a lab is in the public course repository, from where its unit is in the
    private one. None for a unit file that is in no folder of its own."""
    name = PurePosixPath((unit_source or "").strip().replace("\\", "/")).parent.name
    return f"labs/{name}" if name else None


def student_commands(folder: str, repo: str = "", part: str | None = None, results: bool = False) -> dict[str, str]:
    """The commands of llmgrader-lab for a lab, run in the student's own repository,
    with the course's repository (its GitHub address) cloned beside it.

    With *results*, the lab has checks to run or results to copy, and *part* is
    the part that the commands are for."""
    course = repo.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") or "COURSE_REPOSITORY"

    def quoted(path: str) -> str:
        return f'"{path}"' if " " in path else path

    where = quoted(folder) + (f" --part {part}" if part else "")
    return {"install": "pip install llmgrader-lab",
            "start": f"llmgrader_lab start {quoted(f'../{course}/{folder}')}",
            "check": f"llmgrader_lab check {where}",
            **({"copy_results": f"llmgrader_lab copy_results {where}",
                "submit": f"llmgrader_lab check {where} --submit"} if results else {})}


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
            source = document_source(d, unit_path, repository)
        except DocumentError as exc:
            raise DocumentError(f"{unit_path}: document '{d.id}': {exc}") from exc
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, folder / d.package_name)
        sources.append(source)
    for src, checks in _all_checks(root).items():
        try:
            source = checks_source(checks, unit_path)
        except DocumentError as exc:
            raise DocumentError(f"{unit_path}: {exc}") from exc
        target = folder / CHECKS_DIR / src
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        sources.append(source)
    return sources


def document_sources(unit_path: Path, default_root: Path) -> list[Path]:
    """The files a unit's documents are copied from: what a package version hashes."""
    repository = repository_root(Path(unit_path), default_root)
    root = ET.parse(unit_path).getroot()
    return ([document_source(d, Path(unit_path), repository) for d in _graded_documents(root)]
            + [checks_source(c, Path(unit_path)) for c in _all_checks(root).values()])


def load_checks(root: ET.Element, xml_path: str, package: str) -> dict[str, dict]:
    """``{qtag: checks}`` for a unit of a built package. ``hash`` is of the author's
    file, to tell whether a student ran the checks as they are now."""
    folder = Path(package) / _package_folder(os.path.relpath(xml_path, package)) / CHECKS_DIR
    loaded = {}
    for question in root.findall("question"):
        checks = read_checks(question)
        if not checks:
            continue
        path = folder / checks["src"]
        if not path.is_file():
            raise DocumentError(f"the checks '{checks['src']}' are not in the package. Build it with create_soln_pkg.")
        loaded[question.get("qtag")] = {**checks, "part": part_id(question),
                                        "hash": lab_rules.file_hash(checks["src"], path.read_bytes())}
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
            loaded[d.id] = load_document(d, path)
        except DocumentError as exc:
            raise DocumentError(f"document '{d.id}': {exc}") from exc
    return loaded


def load_document(document: Document, path: Path) -> dict:
    """A document as a question carries it: ``text`` or ``image`` holds its content."""
    data = path.read_bytes()
    problem = lab_rules.file_problem(document.src, data)
    if problem:
        raise DocumentError(f"{document.src} {problem}.")
    loaded = {"id": document.id, "name": PurePosixPath(document.src).name, "kind": document.kind,
              "mcp": document.mcp, "description": document.description}
    if document.kind == "image":
        try:
            loaded["image"] = model_image(data)
        except lab_rules.RuleError as exc:
            raise DocumentError(f"{document.src} {exc}.") from exc
    else:
        loaded["text"] = lab_rules.read_text(document.src, data)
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
