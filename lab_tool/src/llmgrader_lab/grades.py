"""The grades that this tool got, kept beside the student's work, and the zip for Gradescope made from them."""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .rules import RuleError

FOLDER = ".llmgrader"
FORMAT = 1
RULE = "-" * 40
SUMMARY = "See detailed feedback for individual questions"


@dataclass
class Question:
    """What is saved for one question."""
    parts: dict[str, dict] = field(default_factory=dict)    # part label, or "all": the grade
    jobs: dict[str, dict] = field(default_factory=dict)     # the same: a grade that was not waited for


class Grades:
    """One unit's grades, in ``.llmgrader/`` of the student's folder. Git ignores it, and it is never submitted."""

    def __init__(self, folder: Path, course_url: str, unit: str):
        self.home = folder / FOLDER
        self.path = self.home / "grades.json"
        self.all: dict = {"format": FORMAT, "courses": {}}
        if self.path.is_file():
            try:
                d = json.loads(self.path.read_text(encoding="utf-8"))
                if d["format"] != FORMAT:
                    raise ValueError("another format")
                saved = d["courses"].get(course_url, {}).get(unit, {})
                self.questions = {q: Question(dict(v["parts"]), dict(v["jobs"])) for q, v in saved.items()}
                self.all = d
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                raise RuleError(f"{self.path} has your saved grades, and cannot be read. Delete it to start again: "
                                "each question is then graded, and paid for, once more") from e
        else:
            self.questions = {}
        self._mine = (course_url, unit)

    def of(self, qtag: str) -> Question:
        return self.questions.setdefault(qtag, Question())

    def save(self) -> None:
        course, unit = self._mine
        self.all["courses"].setdefault(course, {})[unit] = {
            q: {"parts": v.parts, "jobs": v.jobs} for q, v in self.questions.items() if v.parts or v.jobs}
        self._make()
        new = self.path.with_suffix(".new")
        new.write_text(json.dumps(self.all, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(new, self.path)

    def _make(self) -> None:
        self.home.mkdir(exist_ok=True)
        (self.home / ".gitignore").write_text("*\n", encoding="utf-8")

    # The files of an upload, as they were graded: a person who opens the zip should see those.

    def keep(self, files: dict[str, bytes]) -> dict[str, str]:
        """Keep a copy of *files*, and return ``{path: hash}``."""
        self._make()
        store = self.home / "files"
        store.mkdir(exist_ok=True)
        hashes = {}
        for path, data in files.items():
            hashes[path] = hashlib.sha256(data).hexdigest()
            if not (store / hashes[path]).is_file():
                (store / hashes[path]).write_bytes(data)
        return hashes

    def kept(self, hashes: dict[str, str]) -> dict[str, bytes] | None:
        """The files that ``keep`` kept, or None if one is gone."""
        found = {}
        for path, sha in hashes.items():
            at = self.home / "files" / sha
            if not re.fullmatch(r"[0-9a-f]{64}", sha) or not at.is_file():
                return None
            found[path] = at.read_bytes()
        return found

    def tidy(self) -> None:
        """Delete the kept files that no grade names."""
        used = {sha for units in self.all["courses"].values() for unit in units.values() for q in unit.values()
                for grade in (*q["parts"].values(), *q["jobs"].values()) for sha in (grade.get("uploaded") or {}).values()}
        for at in (self.home / "files").glob("*"):
            if at.is_file() and at.name not in used:
                at.unlink()


# ------------------------------------------------------------------ the score

def number(value) -> float | int:
    """A score as JavaScript writes it: 2 and not 2.0."""
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        return 0
    return int(value) if value.is_integer() else value


def required(item: dict) -> bool:
    return item.get("required") is not False


@dataclass
class Score:
    """A question's score, as the portal's dashboard works it out (buildQuestionResult in dashboard.js)."""
    points: float | int
    out_of: float | int
    selected: str = "all"
    output: str = ""
    feedback: str = ""
    explanation: str = ""


def score(item: dict, parts: dict[str, dict]) -> Score:
    """The better of the grade of the whole question, and the sum of the grades of its parts."""
    points = {p["part_label"]: number(p.get("points")) for p in item.get("parts") or []}
    labels = [p for p in points if p != "all"]
    whole = parts.get("all")

    def most(label: str):
        found = (parts.get(label) or {}).get("max_points")
        return number(found if found is not None else points.get(label))

    out_of = (number((whole or {}).get("max_points") or points.get("all") or sum(points.values()))
              or number(sum(map(most, labels))))
    if not parts:
        return Score(0, out_of)
    by_part = number(sum(number((parts.get(p) or {}).get("points")) for p in labels))
    if whole and number(whole.get("points")) >= by_part:
        feedback, why = whole.get("feedback") or "", whole.get("full_explanation") or ""
        return Score(number(whole.get("points")), out_of, "all",
                     f"[all] Feedback: {feedback}\n[all] Explanation: {why}", feedback, why)
    said = [(p, (parts.get(p) or {}).get("feedback") or "", (parts.get(p) or {}).get("full_explanation") or "")
            for p in labels]
    return Score(by_part, out_of, ", ".join(labels) or "all",
                 "\n".join(f"[{p}] Feedback: {f}\n[{p}] Explanation: {e}" for p, f, e in said),
                 "\n".join(f"[{p}] {f}" for p, f, _ in said), "\n".join(f"[{p}] {e}" for p, _, e in said))


# -------------------------------------------------------------------- the zip

def results_json(scores: dict[str, Score], course: str) -> str:
    """``results.json``, with the keys of buildResultsJson, in its order. The signature is of this text."""
    return json.dumps({
        "score": number(sum(s.points for s in scores.values())), "output": SUMMARY, "course_id": course,
        "tests": [{"name": qtag, "score": s.points, "max_score": s.out_of, "output": s.output}
                  for qtag, s in scores.items()]}, indent=2, ensure_ascii=False)


def results_txt(unit: str, scores: dict[str, Score]) -> str:
    return "\n".join([f"Unit: {unit}", "", "\n\n".join("\n".join([
        f"Question {qtag} (selected part: {s.selected})", f"Score: {s.points} / {s.out_of}", "",
        "Feedback:", s.feedback, "", "Explanation:", s.explanation, "", RULE]) for qtag, s in scores.items())])


def component(name: str) -> str:
    """A qtag as the name of a folder, on any computer."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "_"


def submission(results: str, text: str, signature: str | None, files: dict[str, dict[str, bytes]]) -> bytes:
    """The zip that Gradescope takes. *files* are ``{qtag: {path: bytes}}``, of the uploads."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("results.json", results.encode("utf-8"))
        z.writestr("results.txt", text.encode("utf-8"))
        if signature is not None:
            z.writestr("signature.txt", signature)
        for qtag, some in files.items():
            for path, data in some.items():
                z.writestr(f"files/{component(qtag)}/{path}", data)
    return out.getvalue()
