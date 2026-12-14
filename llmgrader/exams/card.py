"""Grade cards: one self-contained HTML page for the instructor to read on any screen.

``llmgrader_exam card`` writes the grades of a few chosen exams and problems
into one file -- the pages embedded as data URIs, so it can be sent to a phone,
shown in a chat panel or opened from disk, and still be whole.  It is the page
for tuning a rubric: grade a handful of exams, read the cards, change the
rubric, ``grade --regrade`` the same handful, read them again.

Each card leads with where the points went.  The score, a chip per part, the
grader's summary, then **points lost** -- only the items that cost something,
each with what it cost and the evidence -- then every rubric item as
awarded / possible, the scan notes, the student's pages, and the grader's full
explanation folded away.  Nothing here is a ``<table>``: tables do not fit a
phone, and the grader's own Markdown tables are rebuilt from the structured
grade rather than shown as text.

Cards are grouped by problem, so the same problem can be compared across
exams.  Like everything outside ``private/``, they are keyed by anonymous id.
"""

from __future__ import annotations

import base64
import html
import re
from pathlib import Path

from . import feedback
from .grade import is_stale, is_ungraded, read_grades
from .split import SplitResult
from .workdir import WorkDir

STYLE = """
* { box-sizing: border-box; }
body { font-family: system-ui, -apple-system, sans-serif; margin: 0 auto; padding: 12px;
       max-width: 46em; line-height: 1.45; color: #222; }
h1 { font-size: 1.25em; margin: 0.2em 0 0.6em; }
h2 { font-size: 1.1em; border-bottom: 2px solid #444; margin: 1.6em 0 0.6em; padding-bottom: 2px; }
h3 { font-size: 0.95em; margin: 1.1em 0 0.4em; text-transform: uppercase; letter-spacing: 0.04em;
     color: #555; }
.index a { display: inline-block; margin: 2px 6px 2px 0; padding: 3px 8px; border-radius: 12px;
           background: #eef; text-decoration: none; color: #224; font-size: 0.9em; }
.card { border: 1px solid #ccc; border-radius: 8px; padding: 10px 12px; margin: 14px 0; }
.top { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.who { font-weight: 600; }
.meta { color: #666; font-size: 0.85em; }
.score { font-size: 1.5em; font-weight: 700; white-space: nowrap; }
.score .lost { font-size: 0.6em; color: #b00; font-weight: 600; margin-left: 4px; }
.chips { margin: 6px 0; }
.chip { display: inline-block; margin: 2px 4px 2px 0; padding: 2px 9px; border-radius: 12px;
        font-size: 0.9em; white-space: nowrap; }
.full { background: #e3f4e3; color: #135213; }
.part { background: #fff1d6; color: #7a4b00; }
.zero { background: #fde2e2; color: #8a1010; }
.item { border-left: 4px solid #ccc; padding: 3px 0 3px 9px; margin: 8px 0; }
.item.full { border-color: #4a4; background: none; }
.item.miss { border-color: #c33; }
.item.note { border-color: #88a; }
.row { display: flex; justify-content: space-between; gap: 10px; }
.row .pts { white-space: nowrap; font-weight: 600; }
.ev { color: #444; font-size: 0.9em; }
.cost { color: #b00; font-weight: 700; white-space: nowrap; }
.notes { color: #264; font-size: 0.9em; }
.flags { color: #a40; font-size: 0.9em; }
.status { font-size: 0.8em; padding: 1px 6px; border-radius: 4px; background: #fde2e2; color: #8a1010; }
figure { margin: 8px 0; }
figure img { width: 100%; border: 1px solid #bbb; }
figcaption { font-size: 0.8em; color: #555; }
details { margin-top: 8px; }
summary { cursor: pointer; color: #335; }
pre { white-space: pre-wrap; font-family: inherit; font-size: 0.9em; }
code { font-size: 0.92em; background: #f2f2f2; padding: 0 3px; border-radius: 3px; }
"""


def _num(x) -> str:
    return f"{float(x):g}"


def inline_markdown(text: str) -> str:
    """Escape *text*; keep the little Markdown a grader writes: paragraphs, **bold**, `code`."""
    out = []
    for para in re.split(r"\n\s*\n", str(text or "").strip()):
        t = html.escape(para)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
        out.append("<p>" + t.replace("\n", "<br>") + "</p>")
    return "".join(out)


def _explanation(text: str) -> str:
    """The grader's explanation without the tool trailer ``append_tool_summary`` adds."""
    return re.split(r"\n\s*\nTools: ", str(text or ""), maxsplit=1)[0].strip()


def _tone(points: float, possible: float) -> str:
    if possible <= 0 or points >= possible:
        return "full"
    return "zero" if points <= 0 else "part"


def part_chips(question_dict: dict, grade: dict) -> str:
    """One chip per part, ``(a) 6 / 8``, coloured by how much of it was earned."""
    parts = question_dict.get("parts") or []
    got, of = grade.get("point_parts"), grade.get("max_point_parts")
    if not (isinstance(got, list) and isinstance(of, list) and len(got) == len(of) > 1):
        return ""
    labels = [str(p.get("part_label") or k + 1) for k, p in enumerate(parts)]
    if len(labels) != len(got):
        labels = [str(k + 1) for k in range(len(got))]
    chips = "".join(
        f"<span class='chip {_tone(float(g), float(m))}'>({html.escape(lab)}) {_num(g)} / {_num(m)}</span>"
        for lab, g, m in zip(labels, got, of))
    return f"<div class='chips'>{chips}</div>"


#: Pages are embedded as JPEG at this quality: a scanned page is a third to a
#: quarter of its PNG size, which keeps a file of many cards whole on a phone.
JPEG_QUALITY = 70


def page_data_uri(path: Path) -> str:
    """*path* (a page PNG) as a data URI, re-encoded as grayscale JPEG when Pillow is there."""
    try:
        import io

        from PIL import Image

        with Image.open(path) as im:
            buf = io.BytesIO()
            im.convert("L").save(buf, "JPEG", quality=JPEG_QUALITY, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except ImportError:
        return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _item(row: feedback.RubricRow, *, cost: bool = False, evidence: bool = True) -> str:
    if row.met is None:
        cls, right = "note", ""
    elif row.met:
        cls, right = "full", html.escape(row.score)
    else:
        cls, right = "miss", html.escape(row.score)
    if cost:
        right = (f"<span class='cost'>&minus;{_num(row.lost)}</span>&nbsp; {right}" if row.lost
                 else f"<span class='cost'>not met</span>")
    ev = f"<div class='ev'>{html.escape(row.evidence)}</div>" if row.evidence and evidence else ""
    return (f"<div class='item {cls}'><div class='row'><span>{html.escape(row.label)}</span>"
            f"<span class='pts'>{right}</span></div>{ev}</div>")


def card(anon_id: str, number: int, q, entry: dict | None, question_dict: dict, split_dir: Path,
         *, stale: bool = False) -> str:
    """One problem of one exam.  *stale*: graded before the rubric last changed."""
    g = (entry or {}).get("grade") or {}
    anchor = f"{anon_id}-p{number}"
    status = f" <span class='status'>scan: {html.escape(q.status)}</span>" if q.status != "ok" else ""
    if stale and not is_ungraded(entry):
        status += " <span class='status'>older rubric: grade --stale</span>"
    model = html.escape((entry or {}).get("model", ""))
    out = [f"<div class='card' id='{anchor}'>"]

    if is_ungraded(entry):
        why = html.escape(str(g.get("feedback") or "")) if g else ""
        out.append(f"<div class='top'><span class='who'>{anon_id} &middot; P{number}{status}</span>"
                   f"<span class='score'>not graded</span></div>")
        if why:
            out.append(f"<p class='flags'>{why}</p>")
    else:
        points, possible = float(g.get("points") or 0), float(g.get("max_points") or 0)
        lost = possible - points
        lost_txt = f"<span class='lost'>&minus;{_num(lost)}</span>" if lost > 0 else ""
        out.append(f"<div class='top'><span><span class='who'>{anon_id} &middot; P{number}</span>{status}"
                   f"<br><span class='meta'>{model}</span></span>"
                   f"<span class='score'>{_num(points)} / {_num(possible)}{lost_txt}</span></div>")
        out.append(part_chips(question_dict, g))
        summary = feedback.summary_text(g.get("feedback"))
        if summary:
            out.append(inline_markdown(summary))

        rows = feedback.rubric_rows(question_dict, g)
        missed = sorted((r for r in rows if r.met is False), key=lambda r: -r.lost)
        if missed:
            out.append("<h3>Points lost</h3>" + "".join(_item(r, cost=True) for r in missed))
        if rows:
            # A missed item's evidence is under Points lost already.
            out.append("<h3>Every rubric item</h3>" + "".join(_item(r, evidence=r.met is not False)
                                                              for r in rows))

    if q.notes:
        out.append("<ul class='notes'>" + "".join(f"<li>{html.escape(n)}</li>" for n in q.notes) + "</ul>")
    if q.flags:
        out.append("<ul class='flags'>" + "".join(f"<li>{html.escape(f)}</li>" for f in q.flags) + "</ul>")

    n = len(q.images)
    out.append(f"<h3>The student's pages ({n})</h3>" if n else "<h3>No pages</h3>")
    for name, scan in zip(q.images, q.scan_pages):
        out.append(f"<figure><img src='{page_data_uri(split_dir / name)}' alt='scan page {scan}'>"
                   f"<figcaption>scan page {scan}</figcaption></figure>")

    explanation = _explanation(g.get("full_explanation", "")) if g else ""
    if explanation:
        out.append(f"<details><summary>The grader's full explanation</summary>"
                   f"{inline_markdown(explanation)}</details>")
    out.append("</div>")
    return "".join(out)


def write_cards(work: WorkDir, unit, *, exams: list[str] | None = None,
                questions: list[int] | None = None, out: Path | None = None) -> tuple[Path, int]:
    """Write the cards for *exams* x *questions* (default: all of each).  Returns (path, cards)."""
    ids = [i for i in work.split_ids() if exams is None or i in exams]
    if not ids:
        raise FileNotFoundError(f"{work.split}: no split exams match")
    splits = {i: SplitResult.read(work.split / i / "split.json") for i in ids}
    grades = {i: read_grades(work.grades / f"{i}.json")["questions"] for i in ids}
    numbers = [(q.number, q.qtag) for q in next(iter(splits.values())).questions
               if questions is None or q.number in questions]

    index, body, count = [], [], 0
    for number, qtag in numbers:
        question_dict = unit.question(qtag)
        body.append(f"<h2>Problem {number}. {html.escape(qtag)}</h2>")
        for anon_id in ids:
            q = splits[anon_id].question(number)
            entry = grades[anon_id].get(str(number))
            g = (entry or {}).get("grade") or {}
            score = ("&mdash;" if is_ungraded(entry)
                     else f"{_num(g.get('points') or 0)}/{_num(g.get('max_points') or 0)}")
            index.append(f"<a href='#{anon_id}-p{number}'>{anon_id} P{number} &middot; {score}</a>")
            body.append(card(anon_id, number, q, entry, question_dict, work.split / anon_id,
                             stale=is_stale(entry, unit.prompt_sha(qtag))))
            count += 1

    path = out or (work.root / "cards.html")
    path.write_text(
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>Grade cards</title><style>{STYLE}</style></head><body>"
        f"<h1>Grade cards</h1><div class='index'>{''.join(index)}</div>"
        + "".join(body) + "</body></html>",
        encoding="utf-8")
    return path, count
