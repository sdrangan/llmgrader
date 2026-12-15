"""A grade, rendered as a card in a Gradescope programming assignment's results.

This is layout D from Stage 1 of plans/scanned_exam_grading.md, chosen after
seeing it in Gradescope:

- one card (Gradescope "test") per question, HTML;
- the grader's summary, then each rubric item as a short block -- a mark, the
  item in bold and its points, with the evidence wrapped below it;
- then every page of the student's answer, embedded as a PNG.

What Gradescope did with the alternatives decides the details: a PDF in a
submission only downloads, so the pages are embedded; an HTML ``<table>``
renders as unwrapped monospace text, so there is none, and the text is
wrapped here at ``WRAP`` characters rather than left to the browser.
"""

from __future__ import annotations

import base64
import html
import json
import re
import textwrap
from dataclasses import dataclass

WRAP = 80

#: The block every student sees above the cards.
INTRO_HTML = """\
<p>Your exam was graded against the course rubric by LLM Grader, and the grades
were reviewed by the instructor.  Each problem below shows your score, a short
summary, and each rubric item with the evidence the grader found on your pages.
Your pages for each problem are shown at the end of its card, and are also under
<strong>Code</strong> (<code>pages/q1.pdf</code> for Problem 1, and so on).</p>
<p>If you think a problem was graded wrongly, file a regrade request on the
<strong>Adjustment</strong> question of this assignment, naming the problem and
the rubric item.</p>
"""

CHECK, CROSS, NOTE = "&#10003;", "&#10007;", "&#8226;"

#: How the pages are encoded in the card.  Gradescope shows a data-URI image
#: when results.json is small (340 KB with blank pages, Stage 1) and a broken
#: image when it is not (1.2-2.4 MB with the Final F2026 scans as grayscale
#: PNG).  1-bit black and white brought that exam's largest to 262 KB; the
#: full-quality pages stay in pages/q<n>.pdf under Code.
PAGE_MODES = ("bilevel", "gray4", "png")
DEFAULT_PAGE_MODE = "bilevel"
BILEVEL_THRESHOLD = 170


def page_for_card(png: bytes, mode: str = DEFAULT_PAGE_MODE) -> bytes:
    """A page re-encoded as a small PNG: *bilevel* is 1-bit black and white,
    *gray4* four gray levels, *png* the page as split wrote it."""
    if mode == "png":
        return png
    if mode not in PAGE_MODES:
        raise ValueError(f"page mode {mode!r}: expected one of {', '.join(PAGE_MODES)}")
    import io
    from PIL import Image

    img = Image.open(io.BytesIO(png)).convert("L")
    if mode == "bilevel":
        out_img = img.point(lambda v: 255 if v > BILEVEL_THRESHOLD else 0).convert("1")
    else:
        out_img = img.quantize(colors=4, method=Image.Quantize.MEDIANCUT)
    out = io.BytesIO()
    out_img.save(out, "PNG", optimize=True)
    return out.getvalue()


def wrapped(text: str, indent: str = "") -> str:
    """Escape *text* and hard-wrap it at WRAP characters, joined with <br>."""
    out = []
    for paragraph in str(text or "").split("\n"):
        lines = textwrap.wrap(paragraph, WRAP, initial_indent=indent, subsequent_indent=indent) or [""]
        out.extend(html.escape(line).replace("  ", "&nbsp;&nbsp;") for line in lines)
    while out and not out[-1].strip():
        out.pop()
    return "<br>".join(out)


def _num(x) -> str:
    return f"{float(x):g}"


#: Where the grader's own tables start in ``feedback``.  ``Grader.grade``
#: appends a part table and a rubric table to the summary as Markdown; every
#: page here builds those from the structured grade instead, so they are cut.
_TABLES = re.compile(r"\s*^(?:\| Part \||Rubric evaluation:)", re.M)


def summary_text(feedback_text) -> str:
    """The grader's summary, without the Markdown tables appended to it."""
    text = str(feedback_text or "")
    m = _TABLES.search(text)
    return (text[:m.start()] if m else text).strip()


@dataclass
class RubricRow:
    label: str
    mark: str
    score: str          # "2 / 2", "met", "not met" or ""
    evidence: str
    part: str = "all"
    awarded: float | None = None
    possible: float | None = None    # the item's point_adjustment; negative for a penalty
    met: bool | None = None          # None for a feedback-only item

    @property
    def lost(self) -> float:
        """Points this item cost the student: 0 when met in full."""
        if self.awarded is None or self.possible is None:
            return 0.0
        return max(0.0, self.possible - self.awarded) if self.possible >= 0 else max(0.0, -self.awarded)


def rubric_rows(question_dict: dict, grade: dict) -> list[RubricRow]:
    """One row per rubric item, in the unit's order, from the grade's rubric_eval."""
    rubrics = question_dict.get("rubrics") or {}
    evals = grade.get("rubric_eval") or {}
    rows = []
    for item_id, item in rubrics.items():
        e = evals.get(item_id) or {}
        if hasattr(e, "model_dump"):
            e = e.model_dump()
        part = (item.get("part") or "all")
        label = item.get("display_text") or item_id
        if part != "all":
            label = f"({part}) {label}"
        evidence = str(e.get("evidence") or "")
        if item.get("scored", True) is False:
            rows.append(RubricRow(label, NOTE, "", evidence, part=part))
            continue
        points = item.get("point_adjustment")
        awarded = e.get("point_awarded")
        if points is not None and awarded is not None:
            full = float(awarded) >= float(points) if float(points) >= 0 else float(awarded) == 0
            rows.append(RubricRow(label, CHECK if full else CROSS,
                                  f"{_num(awarded)} / {_num(points)}", evidence, part=part,
                                  awarded=float(awarded), possible=float(points), met=full))
        else:
            met = e.get("result") == "pass"
            rows.append(RubricRow(label, CHECK if met else CROSS, "met" if met else "not met", evidence,
                                  part=part, met=met))
    return rows


def card_html(summary: str, rows: list[RubricRow], page_images: list[bytes], *, pdf_name: str = "",
              notes: list[str] | None = None) -> str:
    parts = [f"<p>{wrapped(summary)}</p>"] if summary else []
    for note in notes or []:
        parts.append(f"<p><em>{wrapped(note)}</em></p>")
    for row in rows:
        score = f": {row.score}" if row.score else ""
        parts.append(
            f"<p>{row.mark} <strong>{html.escape(row.label)}</strong>{score}"
            + (f"<br>{wrapped(row.evidence, indent='    ')}" if row.evidence else "")
            + "</p>"
        )
    n = len(page_images)
    where = f"; also under Code &rarr; {html.escape(pdf_name)}" if pdf_name else ""
    parts.append(f"<p><strong>Your answer</strong> ({n} page{'s' if n != 1 else ''}{where})</p>")
    for k, png in enumerate(page_images, start=1):
        b64 = base64.b64encode(png).decode("ascii")
        parts.append(
            f"<p>Page {k} of {n}<br>"
            f'<img src="data:image/png;base64,{b64}" alt="Page {k}" '
            f'style="max-width:100%;border:1px solid #ccc"></p>'
        )
    return "".join(parts)


def test_entry(title: str, score: float, max_score: float, output: str) -> dict:
    return {
        "name": title,
        "score": score,
        "max_score": max_score,
        "output": output,
        "output_format": "html",
        "visibility": "after_published",
    }


def results_json(tests: list[dict], *, student: dict | None = None, intro: str = INTRO_HTML,
                 exam: dict | None = None) -> str:
    """The results.json text.  Signed as these exact bytes, so built once and
    written as bytes (see gradetests' note on newline translation)."""
    payload = {
        "score": sum(float(t["score"]) for t in tests),
        "output": intro,
        "output_format": "html",
        "visibility": "after_published",
        "stdout_visibility": "hidden",
    }
    if exam:
        payload["exam"] = exam
    if student:
        payload["student"] = student
    payload["tests"] = tests
    return json.dumps(payload, indent=2)
