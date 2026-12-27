"""The LLM exam grader: grade each question's pages against the unit's rubric.

For every anonymous student in ``split/`` and every question, it calls the
portal's own ``Grader.grade`` with the question's page images as the student's
images, and a short note as the student's text saying what the images are.
That is the path a portal student who attaches photos of their work takes, so
the prompt, the rubric handling and the scoring are the portal's, unchanged.

The grader never sees a name: it reads ``split/`` and nothing else.

Grades are written per student to ``grades/<id>.json`` as they finish, so a
re-run grades only what is missing (``regrade=True`` to redo them), and a
crash or a stopped run loses nothing already paid for.

Each grade records ``prompt_sha``, a fingerprint of the text prompt it was
graded with -- question, solution, grading notes and rubric.  Editing the
rubric changes it, so ``stale=True`` regrades exactly the grades the edit
affects.  A grade from before the fingerprint counts as stale.

Set-up follows ``llmgrader_test run``: storage is redirected to a temporary
tree (``RunEnvironment``) so no portal submission rows are written, and a
package is synthesized around a loose unit file.
"""

from __future__ import annotations

import base64
import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .split import SplitResult
from .workdir import WorkDir

#: What the student's "text" says.  The rubric is applied to the images.
SCAN_NOTE = (
    "[This answer was handwritten on paper and scanned. The attached images are the "
    "student's pages for this problem, in order. The printed problem statement and the "
    "page headers on them are part of the exam paper, not the student's answer: grade only "
    "what the student wrote. Where you quote the student as evidence, transcribe what they "
    "wrote. If the handwriting cannot be read, say so in the evidence rather than guessing.]"
)

#: Added to the student text when a page of the answer was not found in the
#: scan, so the feedback says the answer may be incomplete rather than wrong.
INCOMPLETE_NOTE = (
    "[A page of this answer may be missing from the scan. If the work seems to continue on a "
    "page you do not have, say so in the feedback, and do not count the missing part as wrong.]"
)

#: Rough input tokens per page image, for --dry-run's cost estimate only: a
#: Letter page at 110 dpi is about 935 x 1210 pixels.
IMAGE_TOKENS_ESTIMATE = 1400       # measured: a Letter page at 110 dpi, gpt-5.6-luna
OUTPUT_TOKENS_ESTIMATE = 900


class ExamGradeError(Exception):
    pass


@dataclass
class GradeTask:
    anon_id: str
    number: int
    qtag: str
    images: list[Path]
    model: str
    note: str = ""            # split's grader_note: a page shared with another problem
    scan_status: str = "ok"   # split's: ok, check, missing or blank
    scan_flags: list[str] = field(default_factory=list)
    prompt_sha: str = ""

    @property
    def student_text(self) -> str:
        notes = [SCAN_NOTE] + ([self.note] if self.note else []) + \
            ([INCOMPLETE_NOTE] if self.scan_status == "missing" else [])
        return "\n".join(notes)


@dataclass
class GradeRun:
    tasks: list[GradeTask] = field(default_factory=list)
    skipped: int = 0
    stale: int = 0            # of the skipped, graded with a prompt that has since changed
    errors: list[str] = field(default_factory=list)
    estimate_usd: float | None = None
    #: What the calls of this run cost: (model, tokens in, tokens out), one per call.
    spent: list[tuple[str, int, int]] = field(default_factory=list)


def read_grades(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"anon_id": path.stem, "questions": {}}


def is_ungraded(entry: dict | None) -> bool:
    """A grade that never happened: a call that failed, as gradetests defines it."""
    if not entry:
        return True
    g = entry.get("grade") or {}
    return g.get("result") == "error" and not g.get("rubric_eval")


def is_stale(entry: dict | None, prompt_sha: str) -> bool:
    """A grade made with a different prompt than the unit gives now."""
    return bool(entry) and entry.get("prompt_sha") != prompt_sha


def _data_uri(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


class UnitQuestions:
    """The unit's questions, loaded by the portal's own parser, and a Grader."""

    def __init__(self, unit_path: str | Path, env):
        from llmgrader.services.gradetests import synthesize_package
        from llmgrader.services.grader import Grader

        package_dir, self.unit_name = synthesize_package(str(unit_path), env.package_dir(0))
        self.grader = Grader(scratch_dir=env.scratch_for(0), soln_pkg=package_dir)
        if self.grader.unit_validation_errors:
            raise ExamGradeError("the unit failed validation:\n  " +
                                 "\n  ".join(self.grader.unit_validation_errors))
        self.questions = self.grader.units.get(self.unit_name) or {}
        if not self.questions:
            raise ExamGradeError(f"unit '{self.unit_name}' loaded no questions")
        self._shas: dict[str, str] = {}

    def question(self, qtag: str) -> dict:
        try:
            return self.questions[qtag]
        except KeyError:
            raise ExamGradeError(f"qtag '{qtag}' is in the page map but not in the unit") from None

    def prompt_sha(self, qtag: str) -> str:
        """Fingerprint of the text prompt *qtag* is graded with: changes with the rubric."""
        if qtag not in self._shas:
            prompt, _ = self.grader.build_task_prompt(self.question(qtag), SCAN_NOTE)
            self._shas[qtag] = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]
        return self._shas[qtag]


def plan(work: WorkDir, unit: UnitQuestions, *, model: str | None = None, regrade: bool = False,
         stale: bool = False, only: list[str] | None = None,
         questions: list[int] | None = None) -> GradeRun:
    """What to grade: what is ungraded, plus every grade with *regrade*, or
    the grades made with an older prompt with *stale*."""
    from llmgrader.services.grader import preferred_model_for
    from llmgrader.services.models import DEFAULT_MODEL_SIMPLE

    run = GradeRun()
    ids = work.split_ids()
    if not ids:
        raise ExamGradeError(f"{work.split} has no split exams: run split first")
    for anon_id in ids:
        if only and anon_id not in only:
            continue
        split = SplitResult.read(work.split / anon_id / "split.json")
        done = read_grades(work.grades / f"{anon_id}.json")["questions"]
        for q in split.questions:
            if questions and q.number not in questions:
                continue
            entry = done.get(str(q.number))
            sha = unit.prompt_sha(q.qtag)
            if not regrade and not is_ungraded(entry):
                old = is_stale(entry, sha)
                if not (stale and old):
                    run.skipped += 1
                    run.stale += old
                    continue
            question_dict = unit.question(q.qtag)
            chosen = model or preferred_model_for(question_dict, q.qtag) or DEFAULT_MODEL_SIMPLE
            run.tasks.append(GradeTask(anon_id, q.number, q.qtag,
                                       [work.split / anon_id / name for name in q.images], chosen,
                                       q.grader_note, q.status, list(q.flags), sha))
    # One problem at a time, every student: consecutive calls then share the
    # whole text prompt (instructions, rubric, question, solution, notes; the
    # student's part is only the images, at the end), which the provider's
    # prompt cache bills at a discount.  Student by student, no two
    # neighbouring calls would share it.
    run.tasks.sort(key=lambda task: (task.number, task.anon_id))
    return run


def estimate_cost(run: GradeRun, unit: UnitQuestions) -> float | None:
    from llmgrader.services.gradetests import price_call
    from llmgrader.services.models import get_spec

    total = 0.0
    for task in run.tasks:
        spec = get_spec(task.model)
        if spec is None:
            return None
        prompt, _ = unit.grader.build_task_prompt(unit.question(task.qtag), SCAN_NOTE)
        tokens_in = len(prompt) // 4 + IMAGE_TOKENS_ESTIMATE * len(task.images)
        usd, _long = price_call(spec, tokens_in, OUTPUT_TOKENS_ESTIMATE)
        total += usd
    return total


def session_id(task: GradeTask) -> str:
    """The key the grader's submission row is stored under, to read its tokens back."""
    return f"exam:{task.anon_id}:{task.number}"


def spent_usd(run: GradeRun) -> float | None:
    """What this run's calls cost, from their token counts; None if any model is unpriced."""
    from llmgrader.services.gradetests import price_call
    from llmgrader.services.models import get_spec

    total = 0.0
    for model, tokens_in, tokens_out in run.spent:
        spec = get_spec(model)
        if spec is None:
            return None
        total += price_call(spec, tokens_in, tokens_out)[0]
    return total


def execute(run: GradeRun, work: WorkDir, unit: UnitQuestions, *, api_key: str | None = None,
            timeout: float = 120.0, jobs: int = 4, grade_fn=None, usage_fn=None, progress=None) -> None:
    """Grade every planned task.  *grade_fn* replaces the model call in tests:
    ``grade_fn(question_dict, student_text, images, model) -> grade dict``.
    *usage_fn(session_id) -> dict* reads a call's token counts; by default
    from the submission row the grader wrote in the run's own database.
    Without *api_key*, each model's provider key comes from the environment."""
    from llmgrader.services.gradetests import submission_usage
    from llmgrader.services.models import ApiKeyError, api_keys_for, provider_for

    keys: dict[str, str] = {}
    if grade_fn is None:
        try:
            keys = api_keys_for((task.model for task in run.tasks), api_key)
        except ApiKeyError as exc:
            raise ExamGradeError(str(exc)) from exc

    work.grades.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()
    if usage_fn is None:
        usage_fn = (lambda sid: {}) if grade_fn is not None else \
            (lambda sid: submission_usage(unit.grader.db_path, sid))

    def call(task: GradeTask) -> dict:
        question_dict = unit.question(task.qtag)
        images = [_data_uri(p) for p in task.images]
        if grade_fn is not None:
            return grade_fn(question_dict, task.student_text, images, task.model)
        return unit.grader.grade(
            question_dict, task.student_text, part_label="all", unit_name=unit.unit_name, qtag=task.qtag,
            model=task.model, api_key=keys[provider_for(task.model)], timeout=timeout, solution_images=images or None,
            session_id=session_id(task),
        )

    def one(task: GradeTask) -> None:
        t0 = time.time()
        try:
            grade = call(task)
        except Exception as exc:          # a failed call is a result to report
            grade = {"result": "error", "feedback": f"{type(exc).__name__}: {exc}",
                     "full_explanation": "", "rubric_eval": None}
        entry = {"qtag": task.qtag, "model": task.model, "pages": len(task.images),
                 "seconds": round(time.time() - t0, 1), "scan_status": task.scan_status,
                 "scan_flags": task.scan_flags, "prompt_sha": task.prompt_sha, "grade": grade}
        usage = usage_fn(session_id(task)) or {}
        if usage.get("tokens_in") is not None:
            entry["tokens_in"], entry["tokens_out"] = usage["tokens_in"], usage.get("tokens_out") or 0
        with lock:
            if "tokens_in" in entry:
                run.spent.append((usage.get("model") or task.model, entry["tokens_in"], entry["tokens_out"]))
            path = work.grades / f"{task.anon_id}.json"
            data = read_grades(path)
            data["questions"][str(task.number)] = entry
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            if is_ungraded(entry):
                run.errors.append(f"{task.anon_id} problem {task.number}: {grade.get('feedback')}")
            if progress:
                progress(task, entry)

    if jobs <= 1:
        for task in run.tasks:
            one(task)
        return
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(one, run.tasks))
