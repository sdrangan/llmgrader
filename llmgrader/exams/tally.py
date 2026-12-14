"""How a problem's grades fall across its rubric items, as counts.

``llmgrader_exam tally`` is for tuning a rubric: which items cost points, on
how many exams, and on which.  It reads only ``grades/*.json`` and the unit,
and prints no evidence, so what it shows identifies no student and quotes
none.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .feedback import rubric_rows
from .grade import is_stale, is_ungraded, read_grades
from .split import SplitResult
from .workdir import WorkDir


@dataclass
class ItemTally:
    label: str
    possible: float | None          # None for a pass/fail item
    lost_by: list[str] = field(default_factory=list)    # anonymous ids
    lost: float = 0.0               # points, summed over those exams


@dataclass
class ProblemTally:
    number: int
    qtag: str
    graded: list[str] = field(default_factory=list)
    ungraded: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)
    points: float = 0.0
    max_points: float = 0.0
    items: list[ItemTally] = field(default_factory=list)


def tally(work: WorkDir, unit, *, exams: list[str] | None = None,
          questions: list[int] | None = None) -> list[ProblemTally]:
    ids = [i for i in work.split_ids() if exams is None or i in exams]
    if not ids:
        raise FileNotFoundError(f"{work.split}: no split exams match")
    first = SplitResult.read(work.split / ids[0] / "split.json")
    grades = {i: read_grades(work.grades / f"{i}.json")["questions"] for i in ids}
    out = []
    for q in first.questions:
        if questions and q.number not in questions:
            continue
        question_dict = unit.question(q.qtag)
        sha = unit.prompt_sha(q.qtag)
        t = ProblemTally(q.number, q.qtag)
        items: dict[str, ItemTally] = {}
        for anon_id in ids:
            entry = grades[anon_id].get(str(q.number))
            if is_ungraded(entry):
                t.ungraded.append(anon_id)
                continue
            t.graded.append(anon_id)
            if is_stale(entry, sha):
                t.stale.append(anon_id)
            g = entry["grade"]
            t.points += float(g.get("points") or 0)
            t.max_points = max(t.max_points, float(g.get("max_points") or 0))
            for row in rubric_rows(question_dict, g):
                if row.met is None:
                    continue                      # a feedback-only note
                item = items.setdefault(row.label, ItemTally(row.label, row.possible))
                if row.lost > 0 or row.met is False:
                    item.lost_by.append(anon_id)
                    item.lost += row.lost
        t.items = list(items.values())
        out.append(t)
    return out


def _num(x: float) -> str:
    return f"{x:g}"


def format_tally(tallies: list[ProblemTally]) -> list[str]:
    lines = []
    for t in tallies:
        n = len(t.graded)
        head = f"Problem {t.number} ({t.qtag}): {n} graded"
        if n:
            head += f", mean {_num(round(t.points / n, 1))} / {_num(t.max_points)}"
        if t.ungraded:
            head += f", {len(t.ungraded)} not graded"
        if t.stale:
            head += f", {len(t.stale)} from an older rubric (grade --stale)"
        lines.append(head)
        for item in sorted(t.items, key=lambda i: (-len(i.lost_by), i.label)):
            worth = f"{_num(item.possible)} pts" if item.possible is not None else "pass/fail"
            line = f"  {len(item.lost_by)} of {n} lost  {item.label} [{worth}]"
            if item.lost_by and item.possible is not None:
                line += f", {_num(round(item.lost, 2))} pts in all"
            if item.lost_by:
                line += ": " + " ".join(item.lost_by)
            lines.append(line)
    return lines
