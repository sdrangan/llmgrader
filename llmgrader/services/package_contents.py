"""What questions a course package holds, and how two packages differ.

Shared by the portal and ``llmgrader_upload``, so that "what would change" is
worked out one way (``plans/portal_repo.md``, 5.0).  A question is its unit's
name and its qtag, because students' saved answers are kept under both.
"""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

Contents = dict[str, dict[str, str]]     # unit name -> qtag -> hash


def package_contents(pkg_dir: str | Path) -> Contents:
    """Every unit of the extracted package in *pkg_dir* with its questions.

    A question's hash covers its whole XML element, so an edited rubric or
    solution shows as a change and a comment does not.  A unit that cannot be
    read, or has no question yet, is left out: the portal does not show it.
    """
    pkg_dir = Path(pkg_dir)
    contents: Contents = {}
    try:
        config = ET.parse(pkg_dir / "llmgrader_config.xml").getroot()
    except (OSError, ET.ParseError):
        return contents
    for unit in config.findall("units/unit"):
        name = unit.findtext("name")      # as UnitParser keys it
        destination = (unit.findtext("destination") or "").strip()
        try:
            root = ET.parse(pkg_dir / destination).getroot()
        except (OSError, ET.ParseError):
            continue
        questions = {}
        for question in root.findall("question"):
            question.tail = None
            text = ET.canonicalize(ET.tostring(question, encoding="unicode"))
            questions[question.get("qtag") or ""] = hashlib.sha256(text.encode()).hexdigest()[:12]
        if name and questions:
            contents[name] = questions
    return contents


@dataclass
class Changes:
    added: list[tuple[str, str]] = field(default_factory=list)       # (unit, qtag)
    changed: list[tuple[str, str]] = field(default_factory=list)
    removed: list[tuple[str, str]] = field(default_factory=list)
    renamed_units: dict[str, str] = field(default_factory=dict)      # old name -> likely new one

    def __bool__(self) -> bool:
        return bool(self.added or self.changed or self.removed)


def compare_contents(old: Contents, new: Contents) -> Changes:
    changes = Changes()
    for unit, questions in new.items():
        before = old.get(unit, {})
        for qtag, digest in questions.items():
            if qtag not in before:
                changes.added.append((unit, qtag))
            elif before[qtag] != digest:
                changes.changed.append((unit, qtag))
    for unit, questions in old.items():
        now = new.get(unit, {})
        changes.removed += [(unit, qtag) for qtag in questions if qtag not in now]
        if unit not in new:
            # A unit with other names for the same questions: a rename.
            for other in new:
                shared = set(questions) & set(new[other])
                if other not in old and len(shared) * 2 >= len(questions):
                    changes.renamed_units[unit] = other
                    break
    return changes


def describe_removed(changes: Changes) -> str:
    """The questions a package drops, by name, for a refusal or a notice."""
    by_unit: dict[str, list[str]] = {}
    for unit, qtag in changes.removed:
        by_unit.setdefault(unit, []).append(qtag)
    lines = []
    for unit, qtags in by_unit.items():
        line = f"{unit}: {', '.join(qtags)}"
        if unit in changes.renamed_units:
            line += (f" (it looks as if the unit was renamed to '{changes.renamed_units[unit]}'; "
                     "students' saved answers stay under the old name)")
        lines.append(line)
    return "; ".join(lines)
