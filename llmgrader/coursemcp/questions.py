"""The questions a slide can refer to: ``plans/html_materials.md``, section 6.

A slide's ``data-question`` names questions as ``<unit>/<question>``, and
``services/question_refs.py`` resolves it, as for the portal's links.  Here
the questions are every one the MCP serves, past exams included, which the
portal does not have.

Built on the portal from the loaded units (``content.course_questions``), and
at build time from the unit XML (:func:`questions_from_source`), so the build
reports what the portal will leave out.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Mapping
from pathlib import Path

from llmgrader.coursemcp.html_deck import html_text
from llmgrader.services.question_refs import QuestionRefs


class CourseQuestions:
    """*units* maps each unit name to its questions by qtag, as ``Grader.units``
    does; only ``question_text`` is ever read from one."""

    def __init__(self, units: Mapping[str, Mapping[str, dict]],
                 unit_ids: Mapping[str, str] | None = None):
        self.units = units
        self.refs = QuestionRefs(units, unit_ids)
        # What a catalog built from these is cached by.  The questions are
        # replaced, never edited, when a package loads.
        self.key = (tuple((name, qtag, id(question)) for name, questions in units.items()
                          for qtag, question in questions.items()),
                    tuple(self.refs.unit_ids.items()))

    def resolve(self, reference: str) -> tuple[str, str]:
        """``(unit name, qtag)``, or a ``QuestionRefError``."""
        return self.refs.resolve_reference(reference)

    def text(self, unit: str, qtag: str) -> str:
        return html_text(self.units[unit][qtag].get("question_text") or "")


def questions_from_source(units: list[tuple[str, Path]],
                          unit_ids: Mapping[str, str] | None = None) -> CourseQuestions:
    """The same from ``(name, unit XML)`` pairs.  A file that cannot be read
    has no questions here; the validator and the package build say why."""
    from llmgrader.services.unit_parser import element_text

    found: dict[str, dict[str, dict]] = {}
    for name, path in units:
        questions = found.setdefault(name, {})
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError):
            continue
        for question in root.findall("question"):
            qtag = question.get("qtag")
            if qtag:
                questions[qtag] = {"question_text": element_text(question.find("question_text"))}
    return CourseQuestions(found, unit_ids)
