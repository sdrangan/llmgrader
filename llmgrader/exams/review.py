"""``review.html``: every grade, riskiest first, for the instructor.

One section per question.  In each, one entry per anonymous student, with the
score, the grader's summary, every rubric item with its evidence, the parser's
flags, and the student's pages as thumbnails linking to the full images.  The
riskiest come first: a call that failed, then pages the parser flagged, then
blank answers, then the rest by score.  Names never appear: the page is keyed
by anonymous id, like everything outside ``private/``.
"""

from __future__ import annotations

import html
from pathlib import Path

from . import feedback
from .grade import is_ungraded, read_grades
from .split import SplitResult
from .workdir import WorkDir

STYLE = """
body { font-family: system-ui, sans-serif; margin: 2em; max-width: 70em; }
h2 { border-bottom: 2px solid #444; margin-top: 2em; }
.entry { border: 1px solid #ccc; border-radius: 6px; padding: 0.8em 1em; margin: 1em 0; }
.risk-error { border-left: 6px solid #c00; }
.risk-flag { border-left: 6px solid #e80; }
.risk-blank { border-left: 6px solid #888; }
.head { font-weight: 600; }
.flags { color: #a40; }
.thumbs figure { display: inline-block; margin: 4px; text-align: center; }
.thumbs img { height: 220px; border: 1px solid #bbb; }
.thumbs figcaption { font-size: 0.8em; color: #555; }
.notes { color: #264; }
.status { font-size: 0.85em; padding: 1px 6px; border-radius: 4px; background: #eee; }
table.summary td, table.summary th { padding: 2px 10px; text-align: right; }
"""


def _risk(entry: dict | None, q) -> tuple[int, str]:
    if is_ungraded(entry):
        return 3, "risk-error"
    if [f for f in q.flags if not f.startswith("nothing written")]:
        return 2, "risk-flag"
    if q.blank:
        return 1, "risk-blank"
    return 0, ""


def write_review(work: WorkDir, unit) -> Path:
    splits = {i: SplitResult.read(work.split / i / "split.json") for i in work.split_ids()}
    grades = {i: read_grades(work.grades / f"{i}.json")["questions"] for i in splits}
    if not splits:
        raise FileNotFoundError(f"{work.split}: nothing split yet")
    numbers = [(q.number, q.qtag) for q in next(iter(splits.values())).questions]

    out = ["<!DOCTYPE html><html><head><meta charset='utf-8'><title>Exam review</title>",
           f"<style>{STYLE}</style></head><body>",
           "<h1>Exam review</h1>",
           "<p>Grades by anonymous id, riskiest first in each problem: "
           "<span style='color:#c00'>failed call</span>, "
           "<span style='color:#e80'>flagged pages</span>, "
           "<span style='color:#888'>blank answer</span>. "
           "To move a page, add a line to overrides.csv (exam, scan page, problems) and run "
           "<code>split --exam &lt;id&gt;</code> again.</p>"]

    # -- the summary table
    out.append("<table class='summary'><tr><th>id</th>" +
               "".join(f"<th>P{n}</th>" for n, _ in numbers) + "<th>total</th></tr>")
    for anon_id in sorted(splits):
        cells, total = [], 0.0
        for n, _ in numbers:
            entry = grades[anon_id].get(str(n))
            if is_ungraded(entry):
                cells.append("<td>&mdash;</td>")
                continue
            pts = float(entry["grade"].get("points") or 0)
            total += pts
            cells.append(f"<td>{pts:g}</td>")
        out.append(f"<tr><td>{anon_id}</td>{''.join(cells)}<td>{total:g}</td></tr>")
    out.append("</table>")

    # -- one section per problem
    for n, qtag in numbers:
        out.append(f"<h2>Problem {n}. {html.escape(qtag)}</h2>")
        question_dict = unit.question(qtag)
        items = []
        for anon_id, split in splits.items():
            q = split.question(n)
            entry = grades[anon_id].get(str(n))
            rank, cls = _risk(entry, q)
            score = float((entry or {}).get("grade", {}).get("points") or 0)
            items.append((-rank, score, anon_id, q, entry, cls))
        for _rank, _score, anon_id, q, entry, cls in sorted(items):
            g = (entry or {}).get("grade") or {}
            head = f"{anon_id}: " + ("not graded" if is_ungraded(entry)
                                     else f"{float(g.get('points') or 0):g} / {float(g.get('max_points') or 0):g}")
            model = f" &middot; {html.escape(entry.get('model', ''))}" if entry else ""
            status = f" <span class='status'>scan: {html.escape(q.status)}</span>" if q.status != "ok" else ""
            out.append(f"<div class='entry {cls}'><div class='head'>{head}{model}{status}</div>")
            if q.notes:
                out.append("<ul class='notes'>" + "".join(f"<li>{html.escape(f)}</li>" for f in q.notes) + "</ul>")
            if q.flags:
                out.append("<ul class='flags'>" + "".join(f"<li>{html.escape(f)}</li>" for f in q.flags) + "</ul>")
            if g.get("feedback"):
                out.append(f"<p>{html.escape(feedback.summary_text(g['feedback']))}</p>")
            if not is_ungraded(entry):
                for row in feedback.rubric_rows(question_dict, g):
                    score_text = f": {row.score}" if row.score else ""
                    out.append(f"<div>{row.mark} <b>{html.escape(row.label)}</b>{score_text}"
                               f"<br><small>{html.escape(row.evidence)}</small></div>")
            # Each page captioned with its scan page number: what overrides.csv names.
            out.append("<div class='thumbs'>" + "".join(
                f"<figure><a href='split/{anon_id}/{name}'><img src='split/{anon_id}/{name}'></a>"
                f"<figcaption>scan page {s}</figcaption></figure>"
                for name, s in zip(q.images, q.scan_pages)
            ) + "</div></div>")

    out.append("</body></html>")
    work.review_path.write_text("\n".join(out), encoding="utf-8")
    return work.review_path
