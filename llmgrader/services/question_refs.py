"""References to one question: ``multipath/two-path-resolution``.

One way to name a question from outside its unit file, used by the portal's
``/c/<course>/q/<unit>/<question>`` links (``plans/html_materials.md``,
section 6).  Unit names are long and carry double spaces, and qtags are
written to be read in a menu, so neither can be typed as it stands:

* the **unit** is its ``<id>`` in llmgrader_config.xml or, without one, its
  name as a slug;
* the **question** is its qtag as a slug.

Names as written are accepted too.  A reference that could mean two things is
an error, never a guess: the wrong question looks like the right one.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

_NOT_SLUG = re.compile(r"[^a-z0-9]+")


class QuestionRefError(Exception):
    """A reference that names no question, or more than one, worded for a reader."""


def slugify(text: str) -> str:
    """Lower case, each run of anything but a-z and 0-9 as one hyphen.

    Empty for a name with none of those, such as one not in Latin letters.
    """
    return _NOT_SLUG.sub("-", (text or "").lower()).strip("-")


def _loose(text: str) -> str:
    return " ".join((text or "").lower().split())


def _pick(wanted: str, names: Iterable[str]) -> list[str]:
    """The names *wanted* refers to, by the strictest reading any name meets:
    as written, then in any case and spacing, then as a slug."""
    names = list(names)
    if wanted in names:
        return [wanted]
    for reading in (_loose, slugify):
        key = reading(wanted)
        found = [n for n in names if key and reading(n) == key]
        if found:
            return found
    return []


def slug_clashes(names: Iterable[str]) -> list[list[str]]:
    """Groups of names that share a slug, so that none has a short reference."""
    groups: dict[str, list[str]] = {}
    for name in names:
        if slugify(name):
            groups.setdefault(slugify(name), []).append(name)
    return [group for group in groups.values() if len(group) > 1]


class QuestionRefs:
    """*questions* maps each unit name to its qtags; *unit_ids* maps the names
    of the units that have an ``<id>`` to it."""

    def __init__(self, questions: Mapping[str, Iterable[str]],
                 unit_ids: Mapping[str, str] | None = None):
        self.questions = {name: list(qtags) for name, qtags in questions.items()}
        self.unit_ids = {n: i for n, i in (unit_ids or {}).items() if i and n in self.questions}

    @classmethod
    def for_grader(cls, grader) -> "QuestionRefs":
        """The questions a loaded course serves on the portal."""
        units = getattr(grader, "units", None) or {}
        metadata = getattr(grader, "unit_metadata", None) or {}
        return cls(units, {name: metadata.get(name, {}).get("id", "") for name in units})

    def resolve_unit(self, unit: str) -> str:
        by_id = {i.lower(): name for name, i in self.unit_ids.items()}
        wanted = (unit or "").strip()
        if wanted.lower() in by_id:
            return by_id[wanted.lower()]
        found = _pick(wanted, self.questions)
        if not found:
            raise QuestionRefError(f"This course has no unit \u201c{unit}\u201d.")
        if len(found) > 1:
            raise QuestionRefError(f"\u201c{unit}\u201d could be more than one unit: "
                                   + ", ".join(found) + ".")
        return found[0]

    def resolve(self, unit: str, question: str) -> tuple[str, str]:
        """``(unit name, qtag)``, or a :class:`QuestionRefError`."""
        name = self.resolve_unit(unit)
        found = _pick((question or "").strip(), self.questions[name])
        if not found:
            raise QuestionRefError(f"{name} has no question \u201c{question}\u201d.")
        if len(found) > 1:
            raise QuestionRefError(f"\u201c{question}\u201d could be more than one question in "
                                   f"{name}: " + ", ".join(found) + ".")
        return name, found[0]

    def resolve_reference(self, reference: str) -> tuple[str, str]:
        """:meth:`resolve` for a reference written whole, as a slide has it."""
        unit, slash, question = (reference or "").partition("/")
        if not slash or not unit or not question:
            raise QuestionRefError(f"\u201c{reference}\u201d is not a unit and a question, "
                                   "such as multipath/two-path-resolution.")
        return self.resolve(unit, question)

    def parts_for(self, unit_name: str, qtag: str) -> tuple[str, str]:
        """The shortest ``(unit, question)`` that resolves back to this one.

        Falls back to the name as written where a slug would be empty or
        shared, so every question has a link that opens it.
        """
        def unit_ok(ref: str) -> bool:
            try:
                return bool(ref) and self.resolve_unit(ref) == unit_name
            except QuestionRefError:
                return False

        unit = next((r for r in (self.unit_ids.get(unit_name, ""), slugify(unit_name))
                     if unit_ok(r)), unit_name)
        slug = slugify(qtag)
        question = slug if slug and _pick(slug, self.questions[unit_name]) == [qtag] else qtag
        return unit, question
