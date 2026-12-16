"""Release: join the grades to the roster, and write one feedback submission per student.

The only step after the cover stripper that reads a name, and it calls no
model.  For each row of ``private/roster_map.csv`` it writes
``feedback/<first>_<last>_<netid>_submission.zip`` -- the name is only there
so the instructor uploads it to the right student; the netid is the email's
local part, or the SID when there is no email -- holding:

- ``results.json``: Gradescope's format, one card per question
  (``feedback``), plus a ``student`` block (SID and email) and an ``exam``
  block (unit and print id);
- ``signature.txt``: an Ed25519 signature over those exact bytes, with
  ``LLMGRADER_PRIVATE_KEY``;
- ``pages/q<n>.pdf``: the student's pages for each question.

The autograder built by ``build_autograder --exam-feedback`` checks the
signature, then that ``student`` is the student Gradescope says submitted, and
that ``exam`` is the exam the assignment is for.  Students can submit to that
assignment too, so without the signature anyone could upload a score of their
choosing, and without the student check a signed file could be uploaded to a
classmate's account.

A student with a question not graded, or not split, is refused, by anonymous
id in the command's output (names appear only in the files written here):
releasing part of an exam would show a score that is not the student's.
``feedback/scores.csv`` lists every released total for the gradebook.  A
release of some exams only (``--exam``) updates those students' rows in it
and keeps the rest.
"""

from __future__ import annotations

import csv
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from . import feedback
from .grade import is_ungraded, read_grades
from .pagemap import PageMap
from .split import SplitResult
from .workdir import WorkDir


class ReleaseError(Exception):
    pass


@dataclass
class Released:
    anon_id: str
    name: str
    sid: str
    netid: str = ""
    zip_path: Path | None = None
    total: float = 0.0
    max_total: float = 0.0
    problems: list[str] = field(default_factory=list)


def _safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_") or "student"


def netid(email: str, sid: str) -> str:
    """The student's login: the local part of the email, else the SID."""
    local = email.strip().split("@", 1)[0]
    return local or sid


def zip_name(name: str, sid: str, email: str = "") -> str:
    """``jane_doe_jd1234_submission.zip``: the name in the order the roster
    gives it, lower case, then the netid."""
    return f"{_safe(name).lower()}_{_safe(netid(email, sid)).lower()}_submission.zip"


def build_results(split: SplitResult, split_dir: Path, grades: dict, unit, page_map: PageMap, *,
                  student: dict, page_mode: str = feedback.DEFAULT_PAGE_MODE) -> tuple[str, float, float]:
    tests = []
    for q in split.questions:
        entry = grades[str(q.number)]
        g = entry["grade"]
        question_dict = unit.question(q.qtag)
        rows = feedback.rubric_rows(question_dict, g)
        images = [feedback.page_for_card((split_dir / name).read_bytes(), page_mode) for name in q.images]
        body = feedback.card_html(feedback.summary_text(g.get("feedback")), rows, images,
                                  pdf_name=f"pages/q{q.number}.pdf" if q.pdf else "")
        label = page_map.printed_label(q.number)
        title = f"Problem {q.number}. {q.qtag}" + (f" ({label})" if label else "")
        points = float(g.get("points") or 0)
        max_points = float(g.get("max_points") or (page_map.question(q.number).points or 0))
        tests.append(feedback.test_entry(title, points, max_points, body))
    text = feedback.results_json(
        tests, student=student, exam={"unit_id": page_map.unit_id, "print_id": page_map.print_id})
    return text, sum(t["score"] for t in tests), sum(t["max_score"] for t in tests)


def release_all(work: WorkDir, unit, page_map: PageMap, *, private_key: str | None,
                only: list[str] | None = None,
                page_mode: str = feedback.DEFAULT_PAGE_MODE) -> list[Released]:
    """Write every student's feedback submission.  *private_key* None writes
    them unsigned, which only an autograder without a key accepts."""
    from llmgrader.services.signing import sign_data

    roster = work.read_roster()
    if not roster:
        raise ReleaseError(f"{work.roster_path} is empty or missing: run strip first")
    work.feedback.mkdir(parents=True, exist_ok=True)

    released = []
    for entry in roster:
        if only and entry.anon_id not in only and entry.sid not in only:
            continue
        r = Released(entry.anon_id, entry.name, entry.sid, netid(entry.email, entry.sid))
        released.append(r)
        split_path = work.split / entry.anon_id / "split.json"
        if not split_path.exists():
            r.problems.append("not split")
            continue
        split = SplitResult.read(split_path)
        grades = read_grades(work.grades / f"{entry.anon_id}.json")["questions"]
        missing = [q.number for q in split.questions if is_ungraded(grades.get(str(q.number)))]
        if missing:
            r.problems.append(f"problem(s) {missing} not graded")
            continue

        student = {"sid": entry.sid, "email": entry.email}
        text, r.total, r.max_total = build_results(split, split_path.parent, grades, unit, page_map,
                                                   student=student, page_mode=page_mode)
        data = text.encode("utf-8")
        r.zip_path = work.feedback / zip_name(entry.name, entry.sid, entry.email)
        with zipfile.ZipFile(r.zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("results.json", data)
            if private_key:
                z.writestr("signature.txt", sign_data(data, private_key).encode("utf-8"))
            for q in split.questions:
                if q.pdf:
                    z.write(split_path.parent / q.pdf, f"pages/{q.pdf}")

    write_scores(work.feedback / "scores.csv", released, merge=bool(only))
    return released


SCORES_COLUMNS = ["name", "sid", "netid", "total", "max", "zip", "problems"]


def _score_row(r: Released) -> list[str]:
    return [r.name, r.sid, r.netid, f"{r.total:g}" if r.zip_path else "",
            f"{r.max_total:g}" if r.zip_path else "",
            r.zip_path.name if r.zip_path else "", "; ".join(r.problems)]


def write_scores(path: Path, released: list[Released], *, merge: bool) -> None:
    """Write ``scores.csv``.  With *merge* (a release of some exams only), the
    released students' rows replace theirs in the file already there, in
    place, and every other row is kept: ``upload --verify`` checks every
    student against this file, so a one-student rerelease must not drop the
    rest.  A student new to the file is appended."""
    rows: dict[str, list[str]] = {}
    if merge and path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                rows[row["sid"]] = [row.get(c) or "" for c in SCORES_COLUMNS]
    for r in released:
        rows[r.sid] = _score_row(r)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(SCORES_COLUMNS)
        writer.writerows(rows.values())
