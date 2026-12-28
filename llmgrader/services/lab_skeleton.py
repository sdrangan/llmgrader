"""Turn a lab's annotated solution into the file that students start from.

plans/lab_documents.md, "Skeletons".  The markers and their rules come from
``labkit`` in the hwdesign course::

    # TODO:  Split the points into halves for training and test
    # BEGIN SOLUTION
    Xtr, Xts = train_test_split(X, test_size=0.5, random_state=seed)
    # BEGIN TODO
    # Xtr, Xts = train_test_split(...)
    # END SOLUTION

The annotated file is the working solution, and only the student's version is
generated.  Lines from BEGIN SOLUTION to the next marker are removed.  Two
optional sections hold what the solution must not contain: BEGIN TODO lines go to
the student as they are, and BEGIN STUB lines are written commented and go to the
student uncommented, for a function that would otherwise have no body.

A malformed marker is an error, never a guess: a marker that is guessed at is one
that might not remove what it was meant to.

In a notebook, markers work inside a cell, and a cell tagged ``solution`` is
removed whole.  Saved outputs never leave: they hold the answer's plots.
"""

from __future__ import annotations

import ast
import json
import re
import warnings
from dataclasses import dataclass, field
from pathlib import PurePosixPath

BEGIN_SOLUTION = "BEGIN SOLUTION"
BEGIN_TODO = "BEGIN TODO"
BEGIN_STUB = "BEGIN STUB"
END_SOLUTION = "END SOLUTION"
MARKERS = (BEGIN_SOLUTION, BEGIN_TODO, BEGIN_STUB, END_SOLUTION)

#: The tag of a notebook cell that students do not get.
SOLUTION_TAG = "solution"

#: Extension -> (what opens a comment line, what closes it).
_SYNTAX: dict[str, tuple[str, str]] = {
    **dict.fromkeys((".sv", ".svh", ".v", ".vh", ".c", ".h", ".cpp", ".hpp", ".cc", ".cs",
                     ".java", ".js", ".ts", ".go", ".rs", ".swift", ".kt"), ("//", "")),
    **dict.fromkeys((".py", ".tcl", ".xdc", ".sh", ".toml", ".cfg", ".yml", ".yaml", ".jl",
                     ".r", ".mk", ".cmake", ".ps1"), ("#", "")),
    **dict.fromkeys((".m", ".tex"), ("%", "")),
    **dict.fromkeys((".vhd", ".vhdl", ".sql"), ("--", "")),
    **dict.fromkeys((".md", ".html", ".xml"), ("<!--", "-->")),
}

#: A notebook's language, as the extension whose comments its cells use.
_CELL_SYNTAX = {"python": ".py", "julia": ".jl", "r": ".r", "matlab": ".m", "octave": ".m"}

#: A comment that is nearly a marker, such as "BEGIN SOLUTION:" or "End solution".
_NEARLY = re.compile(r"\W*(begin|end)[\s_-]*(solution|todo|stub)\W*", re.I)


class SkeletonError(ValueError):
    """An annotation that cannot be used, with a message for the lab's author."""


@dataclass(frozen=True)
class Block:
    """One BEGIN SOLUTION ... END SOLUTION, by line numbers from 1."""

    source_line: int
    line: int           # the line of the student's file that follows it
    where: str = ""     # "cell 3, ", in a notebook


@dataclass
class Skeleton:
    text: str
    #: Lines removed, and lines kept, without their blanks at either end.
    dropped: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)


def _suffix(path: str) -> str:
    return PurePosixPath(path).suffix.lower()


def is_notebook(path: str) -> bool:
    return _suffix(path) == ".ipynb"


def can_mark(path: str) -> bool:
    """Whether a file of this type can hold markers."""
    return is_notebook(path) or _suffix(path) in _SYNTAX


def make_skeleton(path: str, text: str) -> Skeleton:
    """The student's version of an annotated file. *path* gives its type."""
    if not can_mark(path):
        raise SkeletonError(f"{path}: this type of file has no comments to put markers in. "
                            "Give it to students whole, with student=\"full\", or not at all.")
    text = text.replace("\r\n", "\n")
    skeleton = _redact_notebook(path, text) if is_notebook(path) else _redact(path, text, _SYNTAX[_suffix(path)])
    if not skeleton.blocks:
        # Forgotten annotations are the likeliest way to publish a whole solution.
        raise SkeletonError(f"{path}: has no {BEGIN_SOLUTION}, so students would get the whole solution. "
                            "Mark the parts to take out, or use student=\"full\".")
    return skeleton


def whole_file(path: str, text: str) -> str:
    """A file that students get whole: as it is, but a notebook without its outputs."""
    text = text.replace("\r\n", "\n")
    if not is_notebook(path):
        return text
    notebook = _load_notebook(path, text)
    if any(SOLUTION_TAG in _tags(cell) for cell in notebook["cells"]):
        raise SkeletonError(f"{path}: has a cell tagged '{SOLUTION_TAG}', and would go to students whole. "
                            "Use student=\"skeleton\".")
    return _dump_notebook(notebook, notebook["cells"])


def visible_text(path: str, text: str) -> str:
    """What a reader sees of a file, for searching: a notebook's cells, not its JSON."""
    if not is_notebook(path):
        return text
    return "\n".join(_source(cell) for cell in _load_notebook(path, text)["cells"])


# --------------------------------------------------------------- the markers

def _marker_of(line: str, opener: str, closer: str) -> tuple[str | None, str]:
    """``(marker, comment)`` for a line. A marker must be the whole comment line."""
    stripped = line.strip()
    if not stripped.startswith(opener):
        return None, ""
    body = stripped[len(opener):]
    if closer and body.endswith(closer):
        body = body[:-len(closer)]
    body = body.strip()
    return (body if body in MARKERS else None), body


def _uncomment(line: str, opener: str, closer: str) -> str | None:
    """A STUB line without its comment mark and one space, or None if it has none."""
    rest = line.lstrip()
    indent = line[:len(line) - len(rest)]
    if not rest.startswith(opener):
        return None
    rest = rest[len(opener):].removeprefix(" ")
    if closer:
        rest = rest.rstrip().removesuffix(closer).rstrip()
    return indent + rest


def _redact(path: str, text: str, syntax: tuple[str, str], where: str = "") -> Skeleton:
    opener, closer = syntax
    out: list[str] = []
    result = Skeleton("")
    state = "out"       # out | solution | todo | stub
    opened = 0

    for number, line in enumerate(text.split("\n"), start=1):
        def fail(message: str):
            raise SkeletonError(f"{path}: {where}line {number}: {message}")

        marker, comment = _marker_of(line, opener, closer)
        if marker is None:
            if _NEARLY.fullmatch(comment):
                fail(f"'{comment}' is nearly a marker. Write exactly one of: {', '.join(MARKERS)}.")
            if state == "solution":
                if line.strip():
                    result.dropped.append(line.strip())
                continue
            if state == "stub" and line.strip():
                line = _uncomment(line, opener, closer)
                if line is None:
                    fail(f"a line after {BEGIN_STUB} must be a comment, or the solution would run it too.")
            out.append(line)
            # TODO and STUB lines were written for students, so they are no secret,
            # even where a stub repeats a line of the solution.
            if line.strip():
                result.kept.append(line.strip())
        elif marker == BEGIN_SOLUTION:
            if state != "out":
                fail(f"{BEGIN_SOLUTION} inside another block. End that one first.")
            state, opened = "solution", number
            result.blocks.append(Block(number, len(out) + 1, where))
        elif marker == BEGIN_TODO:
            if state != "solution":
                fail(f"{BEGIN_TODO} must follow {BEGIN_SOLUTION}, before any {BEGIN_STUB}.")
            state = "todo"
        elif marker == BEGIN_STUB:
            if state not in ("solution", "todo"):
                fail(f"{BEGIN_STUB} must be inside a {BEGIN_SOLUTION} block.")
            state = "stub"
        else:
            if state == "out":
                fail(f"{END_SOLUTION} without a {BEGIN_SOLUTION}.")
            state = "out"

    if state != "out":
        raise SkeletonError(f"{path}: {where}line {opened}: {BEGIN_SOLUTION} is never ended.")
    result.text = "\n".join(out)
    return result


# ----------------------------------------------------------------- notebooks

def _source(cell: dict) -> str:
    source = cell.get("source", "")
    return "".join(source) if isinstance(source, list) else source


def _tags(cell: dict) -> list:
    return (cell.get("metadata") or {}).get("tags") or []


def _load_notebook(path: str, text: str) -> dict:
    try:
        notebook = json.loads(text)
        for cell in notebook["cells"]:
            _source(cell) + "", _tags(cell)
        return notebook
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SkeletonError(f"{path}: is not a notebook that can be read.") from exc


def _language(notebook: dict) -> str:
    metadata = notebook.get("metadata") or {}
    return ((metadata.get("kernelspec") or {}).get("language")
            or (metadata.get("language_info") or {}).get("name") or "python").lower()


def _clean_cell(cell: dict, source: str) -> dict:
    """A cell with this source, and nothing that a run or an editor saved in it."""
    clean = {"cell_type": cell.get("cell_type", "code")}
    if "id" in cell:
        clean["id"] = cell["id"]
    tags = _tags(cell)
    clean["metadata"] = {"tags": tags} if tags else {}
    if clean["cell_type"] == "code":
        clean |= {"execution_count": None, "outputs": []}
    # An image pasted into a text cell stays only if the text still shows it.
    attachments = {name: data for name, data in (cell.get("attachments") or {}).items()
                   if f"attachment:{name}" in source}
    if attachments:
        clean["attachments"] = attachments
    clean["source"] = [line + "\n" for line in source.split("\n")[:-1]] + [source.split("\n")[-1]]
    return clean


def _dump_notebook(notebook: dict, cells: list[dict]) -> str:
    # Of the metadata, only what opens it: "widgets", for one, holds saved outputs.
    metadata = {k: v for k, v in (notebook.get("metadata") or {}).items() if k in ("kernelspec", "language_info")}
    return json.dumps({"cells": [_clean_cell(cell, _source(cell)) for cell in cells], "metadata": metadata,
                       "nbformat": notebook.get("nbformat", 4), "nbformat_minor": notebook.get("nbformat_minor", 5)},
                      indent=1, ensure_ascii=False) + "\n"


def _redact_notebook(path: str, text: str) -> Skeleton:
    notebook = _load_notebook(path, text)
    language = _language(notebook)
    result = Skeleton("")
    cells = []
    for number, cell in enumerate(notebook["cells"], start=1):
        source, where = _source(cell).replace("\r\n", "\n"), f"cell {number}, "
        if SOLUTION_TAG in _tags(cell):
            result.blocks.append(Block(1, 1, where))
            result.dropped += [line.strip() for line in source.split("\n") if line.strip()]
            continue
        kind = cell.get("cell_type", "code")
        if kind == "raw":
            part = Skeleton(source)
        elif kind == "code" and language not in _CELL_SYNTAX:
            raise SkeletonError(f"{path}: a notebook in '{language}' cannot be made into a skeleton.")
        else:
            part = _redact(path, source, _SYNTAX[_CELL_SYNTAX[language] if kind == "code" else ".md"], where)
        result.dropped += part.dropped
        result.kept += part.kept
        result.blocks += part.blocks
        cells.append({**cell, "source": part.text})
    result.text = _dump_notebook(notebook, cells)
    return result


# ------------------------------------------------------------ does it parse?

def check_parses(path: str, text: str) -> None:
    """Raise if the student's version of a Python file or notebook would not parse.

    *text* is the annotated file.  The message names the block that needs a stub.
    """
    text = text.replace("\r\n", "\n")
    if _suffix(path) == ".py":
        _check_python(path, text, _redact(path, text, _SYNTAX[".py"]), notebook=False)
    elif is_notebook(path):
        notebook = _load_notebook(path, text)
        if _language(notebook) != "python":
            return
        for number, cell in enumerate(notebook["cells"], start=1):
            if cell.get("cell_type", "code") == "code" and SOLUTION_TAG not in _tags(cell):
                source = _source(cell).replace("\r\n", "\n")
                _check_python(path, source, _redact(path, source, _SYNTAX[".py"], f"cell {number}, "), notebook=True)


def _check_python(path: str, text: str, skeleton: Skeleton, *, notebook: bool) -> None:
    original = _syntax_error(text, notebook)
    if original is not None:
        if notebook:
            return      # IPython accepts more than Python does, so this cannot be judged
        raise SkeletonError(f"{path}: line {original.lineno}: the solution itself does not parse: {original.msg}.")
    error = _syntax_error(skeleton.text, notebook)
    if error is None:
        return
    before = [b for b in skeleton.blocks if b.line <= (error.lineno or 1)] or skeleton.blocks
    block = before[-1]
    raise SkeletonError(
        f"{path}: {block.where}line {block.source_line}: without this block, the students' version does not parse "
        f"({error.msg}). Add a {BEGIN_STUB} to the block, such as '#     return None'.")


def _syntax_error(text: str, notebook: bool) -> SyntaxError | None:
    if notebook:
        if text.lstrip().startswith("%%"):
            return None
        text = re.sub(r"(?m)^([ \t]*)[%!].*$", r"\1pass", text)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(text, "skeleton", "exec",
                    ast.PyCF_ONLY_AST | (ast.PyCF_ALLOW_TOP_LEVEL_AWAIT if notebook else 0), dont_inherit=True)
    except SyntaxError as exc:
        return exc
    except ValueError as exc:       # a null byte
        return SyntaxError(str(exc))
    return None
