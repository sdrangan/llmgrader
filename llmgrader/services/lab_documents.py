"""A lab's reference documents, and the references to them in its rubric.

plans/lab_documents.md.  A unit's ``<documents>`` lists files -- expected plots,
expected numbers, reference code -- and ``<doc ref="id"/>`` in a solution,
rubric condition or grading note points to one.  The reference is also what
sends the document: a question's grading call carries the documents it refers
to, and no others.  ``<file ref="id"/>`` points to a file the student submits.

The build copies the documents to ``DOCUMENTS_DIR`` in the package, under the
unit's own path there, and the parser reads them back.  No route serves that
folder: ``services/pkg_assets.py`` refuses it.
"""

from __future__ import annotations

import base64
import io
import os
import re
import shutil
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from llmgrader.services import lab_rules

DOCUMENTS_DIR = "unit_documents"
DEFAULT_LEVEL = "private"

#: The longest side of an image sent to a model, and its largest size.
MAX_IMAGE_SIDE = 2000
MAX_IMAGE_BYTES = 3_500_000
MAX_IMAGE_PIXELS = 50_000_000

#: A rough price of one question's documents, in tokens, above which the checks warn.
WARN_TOKENS = 30_000
IMAGE_TOKENS = 1_500

_REF_RE = re.compile(r"""<(doc|file)\s+ref\s*=\s*(["'])(.*?)\2\s*(?:/>|>\s*</\1\s*>)""", re.S)
_TAG_RE = re.compile(r"<(doc|file)\b[^>]*>")
_LABELS = {"doc": "document", "file": "student file"}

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
                     (d.get("mcp") or DEFAULT_LEVEL).strip(), _line(d))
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


def refs_in(text: str) -> set[tuple[str, str]]:
    """``{("doc" | "file", id)}`` for every well-formed reference in *text*."""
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

    for d in documents:
        where = f"/unit/documents/document[@id='{d.id}']"
        if not d.description:
            errors.append(f"{where}: Needs a description. It tells the grader what the file is.")
        if d.kind is None:
            errors.append(f"{where}: '{d.src}' is not a type that can be sent to a grader. "
                          "Use an image (PNG, JPEG, GIF, WebP), Markdown, text, code or a notebook.")
        problem = _src_problem(d.src)
        if problem:
            errors.append(f"{where}: {problem}")

    for question in root.findall("question"):
        path = f"/unit/question[@qtag='{(question.get('qtag') or '').strip()}']"
        submission = read_submission(question)
        file_ids = {f["id"] for f in submission["files"]} if submission else set()
        errors += [f"{path}: {e}" for e in _submission_problems(submission)]
        if submission and question.find("tool") is not None:
            warnings.append(f"{path}: <tool> is not needed with <submission>: the portal fetches the files.")

        for where, text in _ref_texts(question):
            for kind, ref in sorted(refs_in(text)):
                if kind == "doc" and ref not in known:
                    errors.append(f"{path}: {where}: <doc ref=\"{ref}\"/> names no <document> of this unit.")
                if kind == "file" and ref not in file_ids:
                    errors.append(f"{path}: {where}: <file ref=\"{ref}\"/> names no <file> of this "
                                  "question's <submission>.")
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
                 for d in documents if d.id not in used]
    return errors, warnings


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


def _source(document: Document, unit_path: Path, root: Path) -> Path:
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
    for d in read_documents(root):
        try:
            loaded = load_document(d, _source(d, unit_path, repository))
        except DocumentError as exc:
            errors.append(f"{unit_path}: /unit/documents/document[@id='{d.id}']: {exc}")
            continue
        tokens[d.id] = IMAGE_TOKENS if d.kind == "image" else len(loaded["text"]) // 4
    for question in root.findall("question"):
        total = sum(tokens.get(ref, 0) for kind, ref in question_refs(question) if kind == "doc")
        if total > WARN_TOKENS:
            warnings.append(f"{unit_path}: /unit/question[@qtag='{question.get('qtag')}']: its documents add about "
                            f"{total:,} tokens to every grading call. Refer to fewer, or shorten them.")
    return errors, warnings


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
    for d in read_documents(root):
        try:
            source = _source(d, unit_path, repository)
        except DocumentError as exc:
            raise DocumentError(f"{unit_path}: document '{d.id}': {exc}") from exc
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, folder / d.package_name)
        sources.append(source)
    return sources


def document_sources(unit_path: Path, default_root: Path) -> list[Path]:
    """The files a unit's documents are copied from: what a package version hashes."""
    repository = repository_root(Path(unit_path), default_root)
    return [_source(d, Path(unit_path), repository) for d in read_documents(ET.parse(unit_path).getroot())]


def load_package_documents(root: ET.Element, xml_path: str, package: str) -> dict[str, dict]:
    """``{id: document}`` for a unit of a built package, contents included."""
    documents = read_documents(root)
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
    return loaded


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
