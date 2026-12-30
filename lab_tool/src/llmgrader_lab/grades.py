"""The grades that this tool got, kept beside the student's work, and the zip for Gradescope made from them.

``grades/`` has the last grade of each question, and Git ignores it. ``grades_final/`` has the grades that count.
Only ``copy_grades`` and ``submit`` write there, so that a new grade never replaces one that the student chose.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .common import Stop, shown
from .rules import RuleError, image_type

LAST, KEPT = "grades", "grades_final"
OLD = ".llmgrader"          # where they were before 0.7
FEEDBACK, ZIP = "feedback.html", "submission.zip"
IGNORE = "*\n"
FORMAT = 1


def make_home(folder: Path) -> None:
    """The folder of the last grades, in the student's. Git ignores it."""
    home = folder / LAST
    ignore = home / ".gitignore"
    if home.exists() and not ignore.is_file() and (not home.is_dir() or any(home.iterdir())):
        raise Stop(f"{shown(home)} has files that are not from this command, which keeps its grades in a folder of that "
                   "name. Rename yours")
    home.mkdir(exist_ok=True)
    if not ignore.is_file():
        ignore.write_text(IGNORE, encoding="utf-8")
    adopt(folder)


def adopt(folder: Path) -> None:
    """Move the grades that an older version kept, so that nobody pays for them again."""
    old, home = folder / OLD, folder / LAST
    if not old.is_dir():
        return
    # The grades go last: until they are there, this starts again.
    for source, name in ((old, "files"), (old, "unit.json"), (folder, FEEDBACK), (old, "grades.json")):
        if (source / name).exists() and not (home / name).exists():
            os.replace(source / name, home / name)
    if not any((old / name).exists() for name in ("grades.json", "files")):
        shutil.rmtree(old, ignore_errors=True)


def make_final(folder: Path) -> None:
    """The folder of the grades that count. Git keeps all of it, byte for byte, whatever the folders above ignore."""
    home = folder / KEPT
    home.mkdir(exist_ok=True)
    for name, text in ((".gitignore", "!*\n"), (".gitattributes", "* -text\n")):
        if not (home / name).is_file():
            (home / name).write_bytes(text.encode())


@dataclass
class Question:
    """What is saved for one question."""
    parts: dict[str, dict] = field(default_factory=dict)    # part label, or "all": the grade
    jobs: dict[str, dict] = field(default_factory=dict)     # the same: a grade that was not waited for


class Grades:
    """One unit's grades in the student's folder: the last ones, or with *final*, those that count."""

    def __init__(self, folder: Path, course_url: str, unit: str, final: bool = False):
        self.make = make_final if final else make_home
        self.home = folder / (KEPT if final else LAST)
        self.path = self.home / "grades.json"
        self.all: dict = {"format": FORMAT, "courses": {}}
        if self.path.is_file():
            try:
                d = json.loads(self.path.read_text(encoding="utf-8"))
                if d["format"] != FORMAT:
                    raise ValueError("another format")
                saved = d["courses"].get(course_url, {}).get(unit, {})
                self.questions = {q: Question(dict(v["parts"]), dict(v["jobs"])) for q, v in saved.items()}
                self.all = d
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                raise RuleError(f"{self.path} has your saved grades, and cannot be read. "
                                + ("Get it back from Git, or delete it and run copy_grades again" if final else "Delete it to start "
                                   "again: each question is then graded, and paid for, once more")) from e
        else:
            self.questions = {}
        self._mine = (course_url, unit)

    def of(self, qtag: str) -> Question:
        return self.questions.setdefault(qtag, Question())

    def save(self) -> None:
        course, unit = self._mine
        self.all["courses"].setdefault(course, {})[unit] = {
            q: {"parts": v.parts, "jobs": v.jobs} for q, v in self.questions.items() if v.parts or v.jobs}
        self.make(self.home.parent)
        new = self.path.with_suffix(".new")
        new.write_text(json.dumps(self.all, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(new, self.path)

    # The files of an upload, as they were graded: a person who opens the zip should see those.

    def keep(self, files: dict[str, bytes]) -> dict[str, str]:
        """Keep a copy of *files*, and return ``{path: hash}``."""
        self.make(self.home.parent)
        store = self.home / "files"
        store.mkdir(exist_ok=True)
        hashes = {}
        for path, data in files.items():
            hashes[path] = hashlib.sha256(data).hexdigest()
            if not (store / hashes[path]).is_file():
                (store / hashes[path]).write_bytes(data)
        return hashes

    def kept(self, hashes: dict[str, str]) -> dict[str, bytes] | None:
        """The files that ``keep`` kept, or None if one is gone."""
        found = {}
        for path, sha in hashes.items():
            at = self.home / "files" / sha
            if not re.fullmatch(r"[0-9a-f]{64}", sha) or not at.is_file():
                return None
            found[path] = at.read_bytes()
        return found

    def tidy(self) -> None:
        """Delete the kept files that no grade names."""
        used = {sha for units in self.all["courses"].values() for unit in units.values() for q in unit.values()
                for grade in (*q["parts"].values(), *q["jobs"].values()) for name in ("uploaded", "images") for sha in (grade.get(name) or {}).values()}
        for at in (self.home / "files").glob("*"):
            if at.is_file() and at.name not in used:
                at.unlink()


def number(value) -> float | int:
    """A score as it is read: 2 and not 2.0."""
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        return 0
    return int(value) if value.is_integer() else value


# -------------------------------------------------------------------- the zip

def component(name: str) -> str:
    """A qtag as the name of a folder, on any computer."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "_"


def submission(made: dict, images: dict[str, dict[str, bytes]], files: dict[str, dict[str, bytes]]) -> bytes:
    """The zip that Gradescope takes. *made* is what the portal made of the grades, and *images* and *files* are
    ``{qtag: {path: bytes}}``: those of the typed answers, and those of the uploads."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("results.json", made["results_json"].encode("utf-8"))
        z.writestr("results.txt", made["results_txt"].encode("utf-8"))
        if made.get("signature"):
            z.writestr("signature.txt", made["signature"])
        for qtag, some in images.items():
            for n, data in enumerate(some.values()):
                z.writestr(f"images/{component(qtag)}/{n}.{image_type(data).rsplit('/', 1)[-1]}", data)
        for qtag, some in files.items():
            for path, data in some.items():
                z.writestr(f"files/{component(qtag)}/{path}", data)
    return out.getvalue()
