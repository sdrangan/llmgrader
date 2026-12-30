"""Copies the agent skill for students into their repository."""
from __future__ import annotations

import hashlib
from importlib import resources
from pathlib import Path

NAME = "llmgrader-work"
#: Beside the copy: the hash of what was copied, to tell a copy that somebody edited.
MARK = ".installed"


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()     # read as text, so line endings do not count


def shipped() -> str:
    return resources.files("llmgrader_lab").joinpath("skills", NAME, "SKILL.md").read_text(encoding="utf-8")


def files() -> dict[str, bytes]:
    """The skill as ``install`` leaves it in ``.claude/skills/``, for a course's starter repository."""
    text = shipped()
    return {f"{NAME}/SKILL.md": text.encode("utf-8"), f"{NAME}/{MARK}": (_hash(text) + "\n").encode()}


def install(root: Path) -> tuple[Path, str]:
    """Copy the skill into *root*. Returns the file, and "new", "updated", "same" or "edited", which is left alone."""
    folder = root / ".claude" / "skills" / NAME
    target, mark = folder / "SKILL.md", folder / MARK
    text = shipped()
    state = "new"
    if target.is_file():
        there = target.read_text(encoding="utf-8", errors="replace")
        if there == text:
            state = "same"
        elif mark.is_file() and mark.read_text(encoding="utf-8").strip() == _hash(there):
            state = "updated"
        else:
            return target, "edited"
    folder.mkdir(parents=True, exist_ok=True)
    if state != "same":
        target.write_text(text, encoding="utf-8")
    mark.write_text(_hash(text) + "\n", encoding="utf-8")
    return target, state
