"""The instructor's corrections to the split, and the scan report.

**Overrides** (``<work>/overrides.csv``): where the split put a page wrong,
say where it goes::

    exam,scan_page,problems,note
    x3f8810,23,5,P5 statement page
    456438621,29,2 3,extra page has 2(b) and 3(a)
    x00736e,31,none,scratch work

``exam`` is an anonymous id or a submission id (the export's file name), or
any part of one that names a single exam.  ``scan_page`` is the page of the
anonymous scan, as the review page and the flags number it.  ``problems`` is
a list of problem numbers, or ``none`` to leave the page out of grading.  An
override replaces wherever the split put that page, and clears the flags
about it: the instructor has looked.  It is applied when ``split`` assembles,
so it needs no new model call; ``split --exam <id>`` re-applies it quickly.

**The scan report** (``<work>/scan_report.csv``): one row per exam and
problem, and one per exam for flags about the whole exam, with a status:

- ``missing`` -- a page of the problem was not found in the scan;
- ``check``   -- the split flagged something about it: look before grading;
- ``blank``   -- nothing written, and nothing else flagged;
- ``ok``.

``split`` rewrites the rows of the exams it ran and keeps the others.
``grade`` reads the status from ``split.json`` and records it with the grade.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from .workdir import ExamSelectError, WorkDir

OVERRIDE_FIELDS = ["exam", "scan_page", "problems", "note"]
REPORT_FIELDS = ["exam", "submission", "problem", "qtag", "status", "scan_pages", "flags"]

MISSING, CHECK, BLANK, OK = "missing", "check", "blank", "ok"
BLANK_FLAG = "nothing written: blank answer"


class OverrideError(Exception):
    pass


@dataclass
class Override:
    anon_id: str
    scan_page: int
    problems: list[int]
    note: str
    line: int

    def describe(self) -> str:
        where = ", ".join(f"Problem {n}" for n in self.problems) or "no problem"
        return f"scan page {self.scan_page} -> {where} by override (line {self.line})" + \
            (f": {self.note}" if self.note else "")


def read_overrides(work: WorkDir, problem_numbers: set[int]) -> dict[str, list[Override]]:
    """``{anon_id: [Override]}``.  Every mistake in the file is reported, by
    line, before anything is applied."""
    path = work.overrides_path
    if not path.exists():
        return {}
    out: dict[str, list[Override]] = {}
    errors: list[str] = []
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in ("exam", "scan_page", "problems") if c not in (reader.fieldnames or [])]
        if missing:
            raise OverrideError(f"{path}: the header must have columns {', '.join(OVERRIDE_FIELDS)} "
                                f"(missing {', '.join(missing)})")
        for row in reader:
            line = reader.line_num
            exam = (row.get("exam") or "").strip()
            if not exam or exam.startswith("#"):
                continue
            try:
                ids = work.select([exam])
                if len(ids) != 1:
                    raise OverrideError(f"'{exam}' names {len(ids)} exams ({', '.join(ids)}); give more of it")
                page = int((row.get("scan_page") or "").strip())
                if page < 1:
                    raise ValueError
                problems = parse_problems(row.get("problems") or "", problem_numbers)
            except ExamSelectError:
                errors.append(f"line {line}: no exam is called '{exam}'")
                continue
            except OverrideError as exc:
                errors.append(f"line {line}: {exc}")
                continue
            except ValueError:
                errors.append(f"line {line}: scan_page must be a page number, not '{row.get('scan_page')}'")
                continue
            out.setdefault(ids[0], []).append(Override(ids[0], page, problems, (row.get("note") or "").strip(), line))
    if errors:
        raise OverrideError(f"{path}:\n  " + "\n  ".join(errors))
    return out


def parse_problems(text: str, problem_numbers: set[int]) -> list[int]:
    text = text.strip()
    if text.lower() in ("", "none", "-"):
        return []
    out = []
    for part in re.split(r"[\s,;+]+", text):
        part = part.strip().lstrip("Pp")
        if not part:
            continue
        if not part.isdigit() or int(part) not in problem_numbers:
            raise OverrideError(f"'{text}' is not a list of this exam's problems "
                                f"({', '.join(str(n) for n in sorted(problem_numbers))}) or 'none'")
        if int(part) not in out:
            out.append(int(part))
    return out


def mentions_page(flag: str, scan_page: int) -> bool:
    return re.search(rf"\bscan page {scan_page}\b", flag) is not None


# ----------------------------------------------------------------- status


def question_status(flags: list[str], scan_pages: list[int]) -> str:
    if not scan_pages or any("not found in the scan" in f or "is blank where printed page" in f
                             or "missing from the scan" in f for f in flags):
        return MISSING
    others = [f for f in flags if f != BLANK_FLAG]
    if others:
        return CHECK
    return BLANK if BLANK_FLAG in flags else OK


def write_report(work: WorkDir, results) -> Path:
    """Rewrite the rows of *results*' exams in the scan report, keep the rest."""
    path = work.report_path
    done = {r.anon_id for r in results}
    rows = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            rows = [row for row in csv.DictReader(f) if row.get("exam") not in done]
    index = work.read_index()
    for r in results:
        sub = index.get(r.anon_id, "")
        rows.append({"exam": r.anon_id, "submission": sub, "problem": "exam", "qtag": "",
                     "status": CHECK if r.flags else OK, "scan_pages": "", "flags": " | ".join(r.flags)})
        for q in r.questions:
            rows.append({"exam": r.anon_id, "submission": sub, "problem": str(q.number), "qtag": q.qtag,
                         "status": q.status, "scan_pages": " ".join(str(s) for s in q.scan_pages),
                         "flags": " | ".join(q.flags)})
    rows.sort(key=lambda row: (row["exam"], row["problem"] != "exam", row["problem"].zfill(4)))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def write_overrides_template(work: WorkDir) -> Path | None:
    """An empty overrides.csv with its header and an example, if there is none."""
    path = work.overrides_path
    if path.exists():
        return None
    path.write_text("exam,scan_page,problems,note\n"
                    "# x3f8810,23,5,example: scan page 23 of exam x3f8810 goes to Problem 5 only\n",
                    encoding="utf-8")
    return path
