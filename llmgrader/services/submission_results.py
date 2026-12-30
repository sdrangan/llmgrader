"""Signed grades, and the results that Gradescope reads (plans/local_answers.md).

The portal signs each grade as it gives it. The page and the student's tool keep the grades, and send
them back to make a submission: here they are checked, scored and written as ``results.json``. So a
signature on ``results.json`` says that this portal gave every grade in it.

It does not say who wrote the answers: the portal does not know who is asking.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass

from llmgrader.services.signing import public_key_of, sign_data, verify_signature

OUTPUT_SUMMARY = "See detailed feedback for individual questions"
RULE = "-" * 40

#: The first line of what is signed for one grade. ``results.json`` is signed with the same key and
#: starts with "{", so neither can pass for the other.
GRADE_HEADER = "LLM Grader grade, version 1\n"


class SubmissionResultError(ValueError):
    """Grades that no submission can be made from. The message is for the student."""


def number(value) -> float | int:
    """A score as JavaScript writes it: 10 and not 10.0."""
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(value):
        return 0
    return int(value) if value.is_integer() else value


# ------------------------------------------------------------ signing a grade

def answer_hash(answer: str, images: list[str] | None = None, files: list[dict] | None = None) -> str:
    """Stands for what was graded. For an answer that is only text, it is the text's own sha256."""
    if not images and not files:
        return hashlib.sha256(answer.encode("utf-8", "replace")).hexdigest()
    facts = [answer, [hashlib.sha256(i.encode("utf-8", "replace")).hexdigest() for i in images or []],
             [[f["path"], f["sha256"]] for f in files or []]]
    return hashlib.sha256(json.dumps(facts).encode("utf-8")).hexdigest()


def _record(course: str, unit: str, qtag: str, part: str, grade: dict, stamp: dict) -> bytes:
    """The bytes that are signed for one grade. The same grade gives the same bytes after a trip through
    a browser, which writes 2.0 as 2, and may keep "" for something that is missing."""
    def points(name):
        return None if grade.get(name) is None else number(grade[name])

    def text(value):
        return str(value or "")

    facts = {"course": course, "unit": unit, "question": qtag, "part": part,
             "points": points("points"), "max_points": points("max_points"),
             **{k: text(grade.get(k)) for k in ("result", "feedback", "full_explanation")},
             **{k: text(stamp.get(k)) for k in ("model", "graded_at", "answer")}}
    return (GRADE_HEADER + json.dumps(facts, sort_keys=True)).encode("utf-8")


def sign_grade(private_key: str, *, course: str, unit: str, qtag: str, part: str, grade: dict,
               model: str, graded_at: str, answer: str) -> dict:
    """What goes out with a grade, as ``signed``. The grade's own fields are signed too, and not repeated."""
    stamp = {"model": model, "graded_at": graded_at, "answer": answer}
    return {**stamp, "signature": sign_data(_record(course, unit, qtag, part, grade, stamp), private_key)}


# ------------------------------------------------------------------ the score

@dataclass
class QuestionResult:
    """One question of a submission."""
    qtag: str
    score: float | int
    max_score: float | int
    output: str = ""
    feedback: str = ""
    explanation: str = ""
    selected: str = "all"


def question_result(qtag: str, question: dict, parts: dict[str, dict]) -> QuestionResult:
    """The better of the grade of the whole question, and the sum of the grades of its parts.

    ``buildQuestionResult`` in dashboard.js works out the same for the page's table.
    """
    listed = {p["part_label"]: number(p.get("points")) for p in question.get("parts") or []}
    labels = [label for label in listed if label != "all"]
    whole = parts.get("all")

    def most(label: str):
        found = (parts.get(label) or {}).get("max_points")
        return number(found if found is not None else listed.get(label))

    max_score = (number((whole or {}).get("max_points") or listed.get("all") or sum(listed.values()))
                 or number(sum(map(most, labels))))
    if not parts:
        return QuestionResult(qtag, 0, max_score)

    def said(label: str) -> tuple[str, str]:
        grade = parts.get(label) or {}
        return str(grade.get("feedback") or ""), str(grade.get("full_explanation") or "")

    by_part = number(sum(number((parts.get(label) or {}).get("points")) for label in labels))
    if whole and number(whole.get("points")) >= by_part:
        feedback, why = said("all")
        return QuestionResult(qtag, number(whole.get("points")), max_score,
                              f"[all] Feedback: {feedback}\n[all] Explanation: {why}", feedback, why)
    texts = [(label, *said(label)) for label in labels]
    return QuestionResult(
        qtag, by_part, max_score,
        "\n".join(f"[{p}] Feedback: {f}\n[{p}] Explanation: {e}" for p, f, e in texts),
        "\n".join(f"[{p}] {f}" for p, f, _ in texts), "\n".join(f"[{p}] {e}" for p, _, e in texts),
        ", ".join(labels) or "all")


# -------------------------------------------------------------- what is written

def results_json(questions: list, course_id: str = "") -> str:
    """``results.json``. The autograder checks a signature over these exact bytes."""
    return json.dumps({
        "score": number(sum(q.score for q in questions)),
        "output": OUTPUT_SUMMARY,
        "course_id": course_id,
        "tests": [{"name": q.qtag, "score": number(q.score), "max_score": number(q.max_score), "output": q.output}
                  for q in questions],
    }, indent=2)


def results_txt(unit_name: str, questions: list) -> str:
    """The same for a person to read."""
    return "\n".join([f"Unit: {unit_name}", "", "\n\n".join("\n".join([
        f"Question {q.qtag} (selected part: {q.selected})", f"Score: {number(q.score)} / {number(q.max_score)}", "",
        "Feedback:", q.feedback, "", "Explanation:", q.explanation, "", RULE]) for q in questions)])


def build(course: str, unit: str, questions: dict[str, dict], grades: dict, private_key: str | None) -> dict:
    """``{results_json, results_txt, signature, questions}`` from the grades of one unit.

    *grades* is ``{qtag: {part: grade}}``, from a client, so nothing in it is trusted. With a *private_key*,
    every grade that counts must be one that this portal signed. Without one, the unit is not signed.
    """
    if not isinstance(grades, dict):
        raise SubmissionResultError("The request has no grades.")
    public_key = public_key_of(private_key) if private_key else None
    results, unsigned, changed, graded = [], [], [], False
    for qtag, question in questions.items():
        if question.get("required") is False:
            continue
        known = {"all", *(p["part_label"] for p in question.get("parts") or [])}
        mine = grades.get(qtag) or {}
        if not isinstance(mine, dict) or not all(isinstance(g, dict) for g in mine.values()):
            raise SubmissionResultError(f"The grade of '{qtag}' cannot be read.")
        mine = {label: grade for label, grade in mine.items() if label in known}
        for label, grade in mine.items():
            signed = grade.get("signed")
            if public_key is None:
                continue
            if not isinstance(signed, dict) or not signed.get("signature"):
                unsigned.append(qtag)
            elif not verify_signature(_record(course, unit, qtag, label, grade, signed),
                                      str(signed["signature"]), public_key):
                changed.append(qtag)
        graded = graded or bool(mine)
        results.append(question_result(qtag, question, mine))
    if changed:
        raise SubmissionResultError(f"The grade of {_names(changed)} is not as the portal gave it. Grade it again.")
    if unsigned:
        raise SubmissionResultError(f"The grade of {_names(unsigned)} has no signature. It was given before this unit "
                                    "was signed. Grade it again.")
    if not graded:
        raise SubmissionResultError("None of the questions that count has a grade.")
    text = results_json(results, course)
    return {"results_json": text, "results_txt": results_txt(unit, results),
            "signature": sign_data(text.encode("utf-8"), private_key) if private_key else None,
            "questions": [{"qtag": q.qtag, "score": q.score, "max_score": q.max_score} for q in results]}


def _names(qtags: list[str]) -> str:
    return ", ".join(f"'{q}'" for q in dict.fromkeys(qtags))
