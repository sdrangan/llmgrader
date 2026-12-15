"""The example exam as drawn for the scanned-exam tests.

Helpers live here rather than in ``conftest.py`` so that a test can import
them: every ``conftest.py`` loads as a module named ``conftest``, so
``from conftest import ...`` gets whichever directory's conftest loaded
last, which on a full run is not this one.

The example exam's rendered PDFs are not in the repo (create_qfile makes them
with Playwright), so the template here is drawn directly with PyMuPDF, with
the headings create_qfile prints: that is all the page map and the alignment
read.  Its qtags are those of example_repo/exams/calc_exam.xml, which the
grading and release tests load as the unit.
"""

from __future__ import annotations

from pathlib import Path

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
    import pymupdf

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
