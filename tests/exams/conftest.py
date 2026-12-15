"""Fixtures for the scanned-exam pipeline (llmgrader/exams).

The exam they draw, and the helpers a test may import, are in exam_pages.py:
never import from this file, whose module name every conftest shares.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pymupdf")
pytest.importorskip("numpy")
pytest.importorskip("PIL")
pytest.importorskip("yaml")

from exam_pages import UNIT, draw_template  # noqa: E402


@pytest.fixture(scope="session")
def unit() -> Path:
    return UNIT


@pytest.fixture(scope="session")
def template(tmp_path_factory) -> Path:
    return draw_template(tmp_path_factory.mktemp("template") / "calc_exam_exam_duplex.pdf")


@pytest.fixture(scope="session")
def page_map(template):
    from llmgrader.exams.pagemap import page_map_for_unit

    return page_map_for_unit(UNIT, template, print_id="exam", duplex_input=True)


@pytest.fixture(scope="session")
def stripped(export, template, page_map, tmp_path_factory):
    from llmgrader.exams.strip import strip_export
    from llmgrader.exams.workdir import WorkDir

    work = WorkDir(tmp_path_factory.mktemp("work"))
    return work, strip_export(export, template, page_map, work)


@pytest.fixture(scope="session")
def split(stripped, template, page_map):
    """(work, {anon_id: SplitResult}, {name: anon_id})"""
    from llmgrader.exams.split import split_all

    work, _ = stripped
    results = {r.anon_id: r for r in split_all(work, template, page_map)}
    return work, results, {e.name: e.anon_id for e in work.read_roster()}


@pytest.fixture(scope="session")
def export(template, page_map, tmp_path_factory) -> Path:
    """The four default synthetic students; Ada leaves Problem 2 blank."""
    from llmgrader.exams.pagemap import ANSWER
    from llmgrader.exams.synthetic import build_export, default_students

    students = default_students()
    students[0].write_on = [5]
    answer_pages = [p.index for p in page_map.pages if p.role == ANSWER]
    return build_export(template, tmp_path_factory.mktemp("export"), students=students,
                        answer_pages=answer_pages)
