"""Fixtures for the scanned-exam pipeline (llmgrader/exams).

The example exam's rendered PDFs are not in the repo (create_qfile makes them
with Playwright), so the template here is drawn directly with PyMuPDF, with
the headings create_qfile prints: that is all the page map and the alignment
read.  Its qtags are those of example_repo/exams/calc_exam.xml, which the
grading and release tests load as the unit.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pymupdf = pytest.importorskip("pymupdf")
pytest.importorskip("numpy")
pytest.importorskip("PIL")
pytest.importorskip("yaml")

REPO = Path(__file__).resolve().parents[2]
UNIT = REPO / "example_repo" / "exams" / "calc_exam.xml"

PAGES = [
    ["Example Exam: Calculus", "Demo Class", "Prof. Example", "Spring 2026, 30 minutes",
     "Name: ______________________", "NetID: _____________________",
     "Instructions:", "  Closed book; no calculators.", "  Write your answers on the pages provided.",
     "  Do not write any solutions on this cover page.",
     "Problem   Points   Score", "1         10", "2         10", "Total     20"],
    ["Problem 1. Chain rule (10 points)",
     "Compute the derivative with respect to x of each function. Show your work.",
     "a. f(x) = sin(x^2)", "b. g(x) = ln(1 + e^(2x))"],
    ["Use this page for Problem 1."],
    ["Problem 2. Integration by parts (10 points)",
     "Compute the integral from 0 to pi of x sin x dx.", "Show your work."],
    ["Use this page for Problem 2."],
    ["Extra page. Use it for any problem, and label each answer with its problem number."],
]


def draw_template(path: Path, pages: list[list[str]] = PAGES) -> Path:
    from llmgrader.scripts.create_qfile import write_duplex_pdf

    one_sided = path.with_name(path.stem + "_onesided.pdf")
    doc = pymupdf.open()
    n = len(pages)
    for k, lines in enumerate(pages, start=1):
        page = doc.new_page(width=612, height=792)
        y = 90
        for line in lines:
            page.insert_text((72, y), line, fontsize=14 if y == 90 else 12)
            y += 26 if k == 1 else 22
        page.insert_text((270, 760), f"Page {k} of {n}", fontsize=10)
    doc.save(one_sided)
    doc.close()
    write_duplex_pdf(str(one_sided), str(path))
    return path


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
