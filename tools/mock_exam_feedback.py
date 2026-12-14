"""Build mock feedback submissions for a GS exam feedback assignment.

Stage 1 of plans/scanned_exam_grading.md: before any pipeline code exists,
see what a student sees when LLM Grader's exam feedback comes back through a
Gradescope *programming* assignment, and settle the Gradescope behaviour the
rest of the plan assumes.

Every grade here is invented.  The pages are cut from the blank duplex
template that ``create_qfile --print exam --duplex`` writes, so no student
work is involved.  The feedback is placeholder text built from the unit's own
rubric, which is the shape a real grade would have.

Writes, under ``--out-dir``:

- ``mock_A.zip`` -- one test card per question, Markdown.
- ``mock_B.zip`` -- one test card per rubric item.
- ``mock_C.zip`` -- one test card per question, HTML with a rubric table.
- ``autograder.zip`` -- the stock autograder (``build_autograder``), which
  passes ``results.json`` through unchanged when the unit is unsigned.
- ``CHECKLIST.md`` -- what to look at on Gradescope, and why.

Each mock zip is a feedback submission: ``results.json`` in Gradescope's
format, ``feedback.md`` (to see how a Markdown file in a submission shows),
and ``pages/q<n>.pdf`` (to see whether a PDF in a submission shows in the page).

Usage::

    python tools/mock_exam_feedback.py \\
        --unit example_repo/exams/calc_exam.xml \\
        --template example_repo/exams/calc_exam_exam_duplex.pdf
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

MOCK_NOTE = (
    "**This is a mock.** Every score and comment below is invented, to show how "
    "exam feedback will look. It is not your grade."
)

# The top block every student sees first.  The real one will say the same
# things: how the exam was graded, where the pages are, how to appeal.
INTRO_MD = """\
{mock}

Your exam was graded against the course rubric by LLM Grader, and the grades
were reviewed by the instructor. Each problem below shows your score, a short
summary, and each rubric item with the evidence the grader found on your pages.

- Your scanned pages for each problem are under **Code** in this submission
  (`pages/q1.pdf` for Problem 1, and so on), and in the *{exam}* assignment.
- If you think a problem was graded wrongly, file a regrade request on the
  **Adjustment** question of this assignment, naming the problem and rubric item.
"""


@dataclass
class RubricItem:
    id: str
    display_text: str
    points: float
    part: str = ""


@dataclass
class Question:
    number: int
    qtag: str
    max_points: float
    items: list[RubricItem] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)        # 0-based, duplex template
    printed_pages: list[str] = field(default_factory=list)  # "2", "3", ... as footed


# ---------------------------------------------------------------- the unit


def _float(text: str | None) -> float:
    try:
        return float((text or "0").strip().lstrip("+"))
    except ValueError:
        return 0.0


def load_questions(unit_path: Path, print_id: str) -> tuple[str, list[Question]]:
    root = ET.parse(unit_path).getroot()
    by_qtag = {q.get("qtag", "").strip(): q for q in root.findall("question")}

    block = next((b for b in root.findall("print") if b.get("id") == print_id), None)
    if block is None:
        sys.exit(f"{unit_path}: no <print id=\"{print_id}\"> block")
    order = [e.get("qtag", "").strip() for e in block.findall("question")] or list(by_qtag)

    questions = []
    for number, qtag in enumerate(order, start=1):
        q = by_qtag[qtag]
        max_points = sum(_float(p.findtext("points")) for p in q.findall("parts/part"))
        items = [
            RubricItem(
                id=item.get("id", ""),
                display_text=(item.findtext("display_text") or item.get("id", "")).strip(),
                points=_float(item.get("point_adjustment")),
                part=item.get("part", ""),
            )
            for item in q.findall("rubrics/item")
        ]
        questions.append(Question(number, qtag, max_points, items))
    return root.get("title", unit_path.stem), questions


# ---------------------------------------------------------------- the pages


def locate_pages(template: Path, questions: list[Question]) -> None:
    """Give each question its template pages: from its "Problem n." page up to
    the next problem or the extra pages, blank backs included."""
    import pymupdf

    doc = pymupdf.open(template)
    starts: dict[int, int] = {}
    stop = doc.page_count
    footers: dict[int, str] = {}
    for i, page in enumerate(doc):
        text = page.get_text()
        m = re.search(r"^Problem (\d+)\.", text, re.M)
        if m and int(m.group(1)) not in starts:
            starts[int(m.group(1))] = i
        if text.lstrip().startswith("Extra page.") and stop == doc.page_count:
            stop = i
        footer = re.search(r"Page (\d+) of \d+", text)
        if footer:
            footers[i] = footer.group(1)

    for q in questions:
        if q.number not in starts:
            sys.exit(f"{template}: no page headed 'Problem {q.number}.'")
    bounds = sorted(starts.values()) + [stop]
    for q in questions:
        first = starts[q.number]
        last = bounds[bounds.index(first) + 1]
        q.pages = list(range(first, last))
        q.printed_pages = [footers[i] for i in q.pages if i in footers]


def write_page_pdfs(template: Path, questions: list[Question], dest: Path) -> None:
    import pymupdf

    src = pymupdf.open(template)
    dest.mkdir(parents=True, exist_ok=True)
    for q in questions:
        out = pymupdf.open()
        for i in q.pages:
            out.insert_pdf(src, from_page=i, to_page=i)
        out.save(dest / f"q{q.number}.pdf")


PNG_DPI = 80


def write_page_pngs(template: Path, questions: list[Question], dest: Path) -> None:
    """One grayscale PNG per page with ink, blank backs skipped: Gradescope
    shows a PDF in a submission only as a download, so test whether images
    display in the Code view instead."""
    import pymupdf

    src = pymupdf.open(template)
    dest.mkdir(parents=True, exist_ok=True)
    for q in questions:
        k = 0
        for i in q.pages:
            page = src[i]
            if not page.get_text().strip():
                continue
            k += 1
            pix = page.get_pixmap(dpi=PNG_DPI, colorspace=pymupdf.csGRAY)
            pix.save(dest / f"q{q.number}_p{k}.png")


# ---------------------------------------------------------------- mock grades


def mock_grade(q: Question) -> dict:
    """A GradeResult-shaped grade: every item met except the last, and the one
    before that only half met, so the cards show full, partial and zero."""
    rubric_eval = {}
    n = len(q.items)
    for k, item in enumerate(q.items):
        if k == n - 1:
            awarded = 0.0
            evidence = (
                f"[Mock] What the grader read on the page, quoted as the student wrote it, "
                f"and why that does not meet \"{item.display_text}\": the step that is "
                f"missing or wrong, and what a correct answer would have shown at that point."
            )
        elif k == n - 2:
            awarded = item.points / 2
            evidence = (
                "[Mock] Partly met. The setup on the second page is right, but the factor "
                "carried into the next line was dropped, so the result is off by that factor; "
                "half credit as the rubric allows for a consistent slip."
            )
        else:
            awarded = item.points
            evidence = (
                "[Mock] Found on the first answer page, third line of work, where the "
                "student writes the step out explicitly before simplifying."
            )
        rubric_eval[item.id] = {
            "evidence": evidence,
            "point_awarded": awarded,
            "result": "pass" if awarded == item.points else "fail",
        }
    points = sum(e["point_awarded"] for e in rubric_eval.values())
    return {
        "points": points,
        "max_points": q.max_points,
        "feedback": (
            "[Mock] A one-paragraph summary: what the answer got right, the main "
            "mistake, and what a full-credit answer would have shown."
        ),
        "rubric_eval": rubric_eval,
    }


def _pts(x: float) -> str:
    return f"{x:g}"


def _pages_label(q: Question) -> str:
    p = q.printed_pages
    if not p:
        return ""
    return f"page {p[0]}" if len(p) == 1 else f"pages {p[0]}-{p[-1]}"


def _where(q: Question) -> str:
    """Where the student finds the pages a card is about."""
    return f"Your answer: **Code → pages/q{q.number}.pdf**"


def _title(q: Question) -> str:
    pages = _pages_label(q)
    return f"Problem {q.number}. {q.qtag}" + (f" ({pages})" if pages else "")


# ---------------------------------------------------------------- the layouts


def _test(name, score, max_score, output, fmt) -> dict:
    return {
        "name": name,
        "score": score,
        "max_score": max_score,
        "output": output,
        "output_format": fmt,
        "visibility": "after_published",
    }


def layout_a(questions, grades) -> list[dict]:
    """One card per question, Markdown."""
    tests = []
    for q, g in zip(questions, grades):
        lines = [_where(q), "", g["feedback"], "",
                 "| Rubric item | Points | Evidence |", "| --- | --- | --- |"]
        for item in q.items:
            e = g["rubric_eval"][item.id]
            label = f"({item.part}) {item.display_text}" if item.part else item.display_text
            lines.append(
                f"| {label} | {_pts(e['point_awarded'])} / {_pts(item.points)} | {e['evidence']} |"
            )
        tests.append(_test(_title(q), g["points"], g["max_points"], "\n".join(lines), "md"))
    return tests


def layout_b(questions, grades) -> list[dict]:
    """One card per rubric item.  Gradescope sums the cards, so the item
    points must add up to the question's points for the total to be right."""
    tests = []
    for q, g in zip(questions, grades):
        for item in q.items:
            e = g["rubric_eval"][item.id]
            part = f"({item.part}) " if item.part else ""
            tests.append(_test(
                f"P{q.number} {q.qtag}: {part}{item.display_text}",
                e["point_awarded"], item.points, f"{_where(q)}\n\n{e['evidence']}", "md",
            ))
    return tests


def layout_c(questions, grades) -> list[dict]:
    """One card per question, HTML."""
    tests = []
    for q, g in zip(questions, grades):
        rows = []
        for item in q.items:
            e = g["rubric_eval"][item.id]
            label = f"({item.part}) {item.display_text}" if item.part else item.display_text
            mark = "&#10003;" if e["point_awarded"] == item.points else "&#10007;"
            rows.append(
                f"<tr><td>{mark}</td><td>{html.escape(label)}</td>"
                f"<td>{_pts(e['point_awarded'])} / {_pts(item.points)}</td>"
                f"<td>{html.escape(e['evidence'])}</td></tr>"
            )
        body = (
            f"<p>Your answer: <strong>Code &rarr; pages/q{q.number}.pdf</strong></p>"
            f"<p>{html.escape(g['feedback'])}</p>"
            "<table><thead><tr><th></th><th>Rubric item</th><th>Points</th><th>Evidence</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>"
        )
        tests.append(_test(_title(q), g["points"], g["max_points"], body, "html"))
    return tests


WRAP = 80


def _wrapped(text: str, indent: str = "") -> str:
    """Escape and hard-wrap at WRAP characters.  Gradescope shows a <table>
    in HTML output as unwrapped monospace text, so nothing here relies on the
    browser to wrap."""
    import textwrap

    lines = textwrap.wrap(text, WRAP, initial_indent=indent, subsequent_indent=indent)
    return "<br>".join(html.escape(line).replace("  ", "&nbsp;&nbsp;") for line in lines)


def layout_d(questions, grades, pages_dir: Path) -> list[dict]:
    """One card per question, HTML: the summary, then each rubric item as a
    short block (item and points, the evidence wrapped below it), then every
    page of the answer with ink on it, embedded as an image."""
    import base64

    tests = []
    for q, g in zip(questions, grades):
        parts = [f"<p>{_wrapped(g['feedback'])}</p>"]
        for item in q.items:
            e = g["rubric_eval"][item.id]
            label = f"({item.part}) {item.display_text}" if item.part else item.display_text
            mark = "&#10003;" if e["point_awarded"] == item.points else "&#10007;"
            parts.append(
                f"<p>{mark} <strong>{html.escape(label)}</strong>: "
                f"{_pts(e['point_awarded'])} / {_pts(item.points)}<br>"
                f"{_wrapped(e['evidence'], indent='    ')}</p>"
            )

        pngs = sorted(pages_dir.glob(f"q{q.number}_p*.png"), key=lambda p: int(p.stem.split("_p")[1]))
        parts.append(
            f"<p><strong>Your answer</strong> ({len(pngs)} page{'s' if len(pngs) != 1 else ''}; "
            f"also under Code &rarr; pages/q{q.number}.pdf)</p>"
        )
        for k, png in enumerate(pngs, start=1):
            b64 = base64.b64encode(png.read_bytes()).decode("ascii")
            parts.append(
                f"<p>Page {k} of {len(pngs)}<br>"
                f'<img src="data:image/png;base64,{b64}" alt="Problem {q.number}, page {k}" '
                f'style="max-width:100%;border:1px solid #ccc"></p>'
            )
        tests.append(_test(_title(q), g["points"], g["max_points"], "".join(parts), "html"))
    return tests


LAYOUTS = {"A": layout_a, "B": layout_b, "C": layout_c, "D": layout_d}


def feedback_md(title: str, questions, grades) -> str:
    out = [f"# {title}: feedback", "", MOCK_NOTE, ""]
    for q, g in zip(questions, grades):
        out += [f"## {_title(q)}: {_pts(g['points'])} / {_pts(g['max_points'])}", "", g["feedback"], ""]
        for item in q.items:
            e = g["rubric_eval"][item.id]
            out.append(f"- **{item.display_text}** ({_pts(e['point_awarded'])} / {_pts(item.points)}): {e['evidence']}")
        out.append("")
    return "\n".join(out)


def results_json(layout: str, title: str, exam_assignment: str, questions, grades,
                 pages_dir: Path) -> dict:
    fn = LAYOUTS[layout]
    tests = fn(questions, grades, pages_dir) if fn is layout_d else fn(questions, grades)
    return {
        "score": sum(t["score"] for t in tests),
        "output": INTRO_MD.format(mock=MOCK_NOTE, exam=exam_assignment)
        + f"\n*Mock layout {layout}.*\n",
        "output_format": "md",
        "visibility": "after_published",
        "stdout_visibility": "hidden",
        "tests": tests,
    }


# ---------------------------------------------------------------- output


def write_submission(path: Path, results: dict, feedback: str, pages_dir: Path) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("results.json", json.dumps(results, indent=2))
        z.writestr("feedback.md", feedback)
        for f in sorted(pages_dir.iterdir()):
            if f.suffix in (".pdf", ".png"):
                z.write(f, f"pages/{f.name}")


def build_autograder(unit: Path, out_dir: Path) -> None:
    """The stock autograder; with no <digitalsign> in the unit it copies
    results.json through unchanged, which is all the mock needs."""
    exe = shutil.which("build_autograder")
    if exe is None:
        sys.exit("build_autograder not found; pip install -e . first, or pass --no-autograder")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([exe, "--schema", str(unit.resolve())], cwd=tmp, check=True, capture_output=True)
        shutil.copy(Path(tmp) / "autograder.zip", out_dir / "autograder.zip")


CHECKLIST = """\
# Stage 1 checklist: the mock GS exam feedback assignment

Built from `{unit}` by `tools/mock_exam_feedback.py`.  Every grade is invented.

## Set up

1. Create a **programming assignment** named e.g. *Exam feedback (mock)*.
   Total points: {total:g}.  Upload `autograder.zip` as its autograder.
2. Turn on **manual grading**, and add a question **Adjustment** worth 0
   points.  Open its rubric settings and turn off the score floor and ceiling.
3. Make sure a test student is enrolled (yourself with a second address).
4. On *Manage Submissions*, upload `mock_A.zip` for the test student.  Then
   `mock_B.zip` and `mock_C.zip`; switch between them in the submission history.

## Check (answers go into plans/scanned_exam_grading.md, Stage 1)

| # | Question |
| --- | --- |
| 1 | ~~Does `pages/q1.pdf` show inside Gradescope?~~ No, only as a download.  Do `pages/q1_p1.png` and `feedback.md` show under Code?  Does layout D's card show its embedded page image? |
| 2 | How do the Markdown table (A), the cards (B) and the HTML table (C) render?  Math? |
| 3 | Which of A, B, C reads best? |
| 4 | As the test student, before publishing: is anything visible?  After publishing: everything? |
| 5 | Give the test student +3 on Adjustment.  Does it take, and is the total {total:g} max + 3? |
| 6 | Re-upload `mock_A.zip` for the test student.  Is the +3 still there? |
| 7 | As the test student, can you file a regrade request on Adjustment?  On an autograder card? |
| 8 | Answered: the export's `submission_metadata.yml` gives each PDF's `:name`, `:email`, `:sid`. |

## Pages per question

{pages}
"""


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--unit", required=True, type=Path, help="the exam's unit XML")
    ap.add_argument("--template", required=True, type=Path,
                    help="the ..._duplex.pdf that create_qfile --print exam --duplex wrote")
    ap.add_argument("--print-id", default="exam", help="the <print> block (default: exam)")
    ap.add_argument("--exam-assignment", default="Exam (scans)",
                    help="what the Gradescope exam assignment is called, for the intro text")
    ap.add_argument("--out-dir", type=Path, default=None,
                    help="default: local_data/mock_exam_feedback/<unit file stem>")
    ap.add_argument("--no-autograder", action="store_true", help="skip building autograder.zip")
    args = ap.parse_args(argv)

    out_dir = args.out_dir or Path("local_data/mock_exam_feedback") / args.unit.stem
    out_dir.mkdir(parents=True, exist_ok=True)

    title, questions = load_questions(args.unit, args.print_id)
    locate_pages(args.template, questions)
    pages_dir = out_dir / "pages"
    if pages_dir.exists():
        shutil.rmtree(pages_dir)
    write_page_pdfs(args.template, questions, pages_dir)
    write_page_pngs(args.template, questions, pages_dir)
    grades = [mock_grade(q) for q in questions]

    feedback = feedback_md(title, questions, grades)
    for layout in LAYOUTS:
        results = results_json(layout, title, args.exam_assignment, questions, grades, pages_dir)
        write_submission(out_dir / f"mock_{layout}.zip", results, feedback, pages_dir)

    if not args.no_autograder:
        build_autograder(args.unit, out_dir)

    total = sum(q.max_points for q in questions)
    pages = "\n".join(
        f"- Problem {q.number}, {q.qtag}: {_pages_label(q)} "
        f"(template pages {q.pages[0] + 1}-{q.pages[-1] + 1})"
        for q in questions
    )
    (out_dir / "CHECKLIST.md").write_text(
        CHECKLIST.format(unit=args.unit.as_posix(), total=total, pages=pages), encoding="utf-8"
    )

    print(f"{len(questions)} questions, {total:g} points; wrote to {out_dir}")
    for f in sorted(out_dir.iterdir()):
        print(f"  {f.name}")


if __name__ == "__main__":
    main()
