"""Where each step of the pipeline reads and writes.

One work directory per exam::

    <work>/
      private/roster_map.csv   anonymous id -> student; read only by strip and release
      anon/<id>.pdf            the scan without its cover: no name on it
      anon/exam_index.csv      submission id (the export's file name) -> anonymous id
      split/<id>/              one exam's pages per question, and split.json
      scan_report.csv          per exam and problem: ok, check, missing or blank
      overrides.csv            the instructor's corrections to the split (optional)
      grades/<id>.json         the LLM exam grader's grades, per question
      review.html              every grade, riskiest first, for the instructor
      feedback/                the feedback submissions, one zip per student

Everything outside ``private/`` and ``feedback/`` is keyed by anonymous id
only.  The grader is given ``split/`` and nothing else.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

ROSTER_FIELDS = ["anon_id", "submission", "name", "sid", "email"]


class ExamSelectError(Exception):
    pass


def matches_file(name: str, tokens: list[str] | None) -> bool:
    """For ``strip``, before there are anonymous ids: the export's file name."""
    return not tokens or [t.lower() for t in tokens] == ["all"] or any(t in name for t in tokens)


@dataclass
class RosterEntry:
    anon_id: str
    submission: str
    name: str
    sid: str
    email: str


class WorkDir:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    @property
    def private(self) -> Path:
        return self.root / "private"

    @property
    def roster_path(self) -> Path:
        return self.private / "roster_map.csv"

    @property
    def anon(self) -> Path:
        return self.root / "anon"

    @property
    def split(self) -> Path:
        return self.root / "split"

    @property
    def grades(self) -> Path:
        return self.root / "grades"

    @property
    def feedback(self) -> Path:
        return self.root / "feedback"

    @property
    def review_path(self) -> Path:
        return self.root / "review.html"

    @property
    def report_path(self) -> Path:
        return self.root / "scan_report.csv"

    @property
    def overrides_path(self) -> Path:
        return self.root / "overrides.csv"

    @property
    def index_path(self) -> Path:
        return self.anon / "exam_index.csv"

    # ------------------------------------------------------------ exams

    def read_index(self) -> dict[str, str]:
        """anonymous id -> submission id.  Not private: a Gradescope
        submission id names no one, and the export's files are called by it."""
        if not self.index_path.exists():
            return {}
        with self.index_path.open(newline="", encoding="utf-8") as f:
            return {row["anon_id"]: row["submission"] for row in csv.DictReader(f)}

    def write_index(self, index: dict[str, str]) -> None:
        self.anon.mkdir(parents=True, exist_ok=True)
        with self.index_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["anon_id", "submission"])
            for anon_id in sorted(index):
                writer.writerow([anon_id, index[anon_id]])

    def select(self, tokens: list[str] | None, ids: list[str] | None = None) -> list[str]:
        """The anonymous ids ``--exam`` names: every one for none or ``all``,
        else each whose id or submission id (the export's file name) contains
        a token.  A token that matches nothing is an error, not a silent skip."""
        ids = self.anon_ids() if ids is None else ids
        if not tokens or [t.lower() for t in tokens] == ["all"]:
            return ids
        index = self.read_index()
        chosen, unmatched = [], []
        for token in tokens:
            hits = [i for i in ids if token in i or token in index.get(i, "")]
            if not hits:
                unmatched.append(token)
            chosen += [h for h in hits if h not in chosen]
        if unmatched:
            raise ExamSelectError(f"--exam {' '.join(unmatched)}: no exam's file name or anonymous id contains "
                                  f"{'it' if len(unmatched) == 1 else 'them'}")
        return sorted(chosen)

    @staticmethod
    def sample(spec: str, ids: list[str]) -> list[str]:
        """``--sample``: *spec* exams (``3``) or a share of them (``50%``), in a
        fixed pseudo-random order by anonymous id -- so a larger sample always
        holds a smaller one, and growing it grades only the exams it adds."""
        import hashlib
        import math

        spec = str(spec).strip()
        try:
            n = math.ceil(len(ids) * float(spec[:-1]) / 100) if spec.endswith("%") else int(spec)
        except ValueError:
            raise ExamSelectError(f"--sample {spec}: give a count (3) or a share (50%)") from None
        if n < 1:
            raise ExamSelectError(f"--sample {spec}: selects no exams")
        order = sorted(ids, key=lambda i: hashlib.sha256(i.encode("utf-8")).hexdigest())
        return sorted(order[:n])

    def anon_ids(self) -> list[str]:
        return sorted(p.stem for p in self.anon.glob("*.pdf"))

    def split_ids(self) -> list[str]:
        return sorted(p.name for p in self.split.iterdir() if (p / "split.json").exists()) \
            if self.split.exists() else []

    # ------------------------------------------------------------ roster

    def read_roster(self) -> list[RosterEntry]:
        if not self.roster_path.exists():
            return []
        with self.roster_path.open(newline="", encoding="utf-8") as f:
            return [RosterEntry(**{k: row.get(k, "") for k in ROSTER_FIELDS}) for row in csv.DictReader(f)]

    def write_roster(self, entries: list[RosterEntry]) -> None:
        self.private.mkdir(parents=True, exist_ok=True)
        with self.roster_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=ROSTER_FIELDS)
            writer.writeheader()
            for e in sorted(entries, key=lambda e: e.anon_id):
                writer.writerow(e.__dict__)


# ------------------------------------------------------------------ scan scales

#: Each anonymous scan's scale against the template, fitted by ``strip`` and
#: reused by ``split`` so the slow fit runs once.  Not private: it holds
#: anonymous ids and numbers.
SCALES_FILE = "scan_scale.json"


def read_scales(work: "WorkDir") -> dict[str, float]:
    import json

    path = work.anon / SCALES_FILE
    if not path.exists():
        return {}
    return {k: float(v) for k, v in json.loads(path.read_text(encoding="utf-8")).items()}


def write_scales(work: "WorkDir", scales: dict[str, float]) -> None:
    import json

    work.anon.mkdir(parents=True, exist_ok=True)
    (work.anon / SCALES_FILE).write_text(json.dumps(scales, indent=2, sort_keys=True), encoding="utf-8")
