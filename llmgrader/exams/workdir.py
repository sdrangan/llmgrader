"""Where each step of the pipeline reads and writes.

One work directory per exam::

    <work>/
      private/roster_map.csv   anonymous id -> student; read only by strip and release
      anon/<id>.pdf            the scan without its cover: no name on it
      split/<id>/              one exam's pages per question, and split.json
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
