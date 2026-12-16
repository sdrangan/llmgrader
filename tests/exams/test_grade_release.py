"""The LLM exam grader, the review page, release, and the exam feedback autograder.

No model is called: grading goes through a stand-in for the model call that
returns a grade in the portal's shape.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import zipfile
from pathlib import Path

import pytest

from llmgrader.exams import feedback
from llmgrader.exams.grade import SCAN_NOTE, UnitQuestions, execute, plan, read_grades
from llmgrader.exams.release import release_all, zip_name
from llmgrader.exams.review import write_review
from llmgrader.services.signing import generate_key_pair, verify_signature

AUTOGRADE_PY = Path(__file__).resolve().parents[2] / "llmgrader" / "gradescope" / "autograde.py"


@pytest.fixture(scope="module")
def unit_questions(unit):
    from llmgrader.services.gradetests import RunEnvironment

    env = RunEnvironment()
    try:
        yield UnitQuestions(unit, env)
    finally:
        env.close()


def fake_grade(question_dict, student_text, images, model):
    """Every positive item met but the last; a call per question."""
    fake_grade.calls.append((question_dict["qtag"] if "qtag" in question_dict else "", student_text, len(images)))
    rubrics = question_dict["rubrics"]
    ids = list(rubrics)
    evals = {}
    for k, item_id in enumerate(ids):
        pts = float(rubrics[item_id].get("point_adjustment") or 0)
        evals[item_id] = {"evidence": f"Seen on page 1, line {k + 1}.",
                          "point_awarded": 0.0 if k == len(ids) - 1 else pts}
    points = sum(e["point_awarded"] for e in evals.values())
    max_points = sum(float(p.get("points") or 0) for p in question_dict["parts"])
    return {"points": points, "max_points": max_points, "result": "partial",
            "feedback": "Mostly right; the last step is missing.", "full_explanation": "",
            "rubric_eval": evals}


fake_grade.calls = []


@pytest.fixture(scope="module")
def graded(split, unit_questions, tmp_path_factory):
    """The split work dir, copied, then graded with the stand-in."""
    work, results, ids = split
    from llmgrader.exams.workdir import WorkDir

    copy = WorkDir(tmp_path_factory.mktemp("graded"))
    shutil.copytree(work.root, copy.root, dirs_exist_ok=True)
    run = plan(copy, unit_questions)
    fake_grade.calls.clear()
    execute(run, copy, unit_questions, grade_fn=fake_grade, jobs=2)
    return copy, run, ids


def test_every_question_is_graded_once_from_the_scan_note_and_its_pages(graded, split) -> None:
    work, run, ids = graded
    _, results, _ = split
    assert len(run.tasks) == 8 and not run.errors
    assert {text for _, text, _ in fake_grade.calls} == {SCAN_NOTE}
    cy = results[ids["Cy Example"]]
    task = next(t for t in run.tasks if t.anon_id == cy.anon_id and t.number == 1)
    assert len(task.images) == 4                    # two printed pages and the added sheet
    grades = read_grades(work.grades / f"{cy.anon_id}.json")["questions"]
    assert grades["1"]["grade"]["points"] == 8.0 and grades["2"]["grade"]["points"] == 8.0


def test_the_grader_is_given_nothing_with_a_name_on_it(graded) -> None:
    work, run, _ = graded
    for task in run.tasks:
        assert all(work.split in p.parents for p in task.images)
    assert SCAN_NOTE.count("Example") == 0


def test_a_rerun_grades_only_what_is_missing(graded, unit_questions) -> None:
    work, _, _ = graded
    assert plan(work, unit_questions).tasks == []
    assert len(plan(work, unit_questions, regrade=True).tasks) == 8


def test_a_failed_call_is_recorded_and_retried(graded, unit_questions, tmp_path) -> None:
    work, _, _ = graded
    from llmgrader.exams.workdir import WorkDir

    copy = WorkDir(tmp_path / "w")
    shutil.copytree(work.root, copy.root)
    run = plan(copy, unit_questions, regrade=True, questions=[2])

    def boom(*_args):
        raise RuntimeError("401 Unauthorized")

    execute(run, copy, unit_questions, grade_fn=boom, jobs=1)
    assert len(run.errors) == 4 and "401" in run.errors[0]
    assert len(plan(copy, unit_questions).tasks) == 4


def test_the_review_page_lists_every_grade_by_anonymous_id(graded, unit_questions) -> None:
    work, _, ids = graded
    page = write_review(work, unit_questions).read_text(encoding="utf-8")
    for anon_id in ids.values():
        assert anon_id in page
    assert "Example" not in page
    assert "risk-blank" in page and "risk-flag" in page      # Ada's blank P2, Cy's added sheet


def test_rubric_rows_cover_points_pass_fail_and_feedback_only() -> None:
    question = {"rubrics": {
        "a": {"display_text": "Scored", "part": "all", "point_adjustment": 2.0},
        "b": {"display_text": "Binary", "part": "b"},
        "c": {"display_text": "Note", "part": "all", "scored": False},
    }}
    grade = {"rubric_eval": {"a": {"evidence": "e1", "point_awarded": 1.0},
                             "b": {"evidence": "e2", "result": "pass"},
                             "c": {"evidence": "e3"}}}
    rows = feedback.rubric_rows(question, grade)
    assert [(r.label, r.mark, r.score) for r in rows] == [
        ("Scored", feedback.CROSS, "1 / 2"), ("(b) Binary", feedback.CHECK, "met"), ("Note", feedback.NOTE, "")]


def test_feedback_text_is_wrapped_at_80_characters() -> None:
    text = "word " * 60
    for line in feedback.wrapped(text, indent="    ").split("<br>"):
        assert len(line.replace("&nbsp;", " ")) <= feedback.WRAP


@pytest.fixture(scope="module")
def keys():
    return generate_key_pair()


@pytest.fixture(scope="module")
def released(graded, unit_questions, page_map, keys):
    work, _, _ = graded
    private, _public = keys
    return work, release_all(work, unit_questions, page_map, private_key=private)


def test_release_writes_one_signed_submission_per_student(released, keys) -> None:
    work, out = released
    assert all(r.zip_path and not r.problems for r in out)
    ada = next(r for r in out if r.name == "Ada Example")
    assert ada.zip_path.name == zip_name("Ada Example", "N10000001", "ada@example.edu") == "ada_example_ada_submission.zip"
    with zipfile.ZipFile(ada.zip_path) as z:
        names = set(z.namelist())
        data = z.read("results.json")
        signature = z.read("signature.txt").decode()
    assert {"results.json", "signature.txt", "pages/q1.pdf", "pages/q2.pdf"} <= names
    assert verify_signature(data, signature, keys[1])
    payload = json.loads(data)
    assert payload["student"] == {"sid": "N10000001", "email": "ada@example.edu"}
    assert payload["exam"] == {"unit_id": "calc_exam", "print_id": "exam"}
    assert [t["name"] for t in payload["tests"]] == ["Problem 1. Chain rule (pages 2-3)",
                                                     "Problem 2. Integration by parts (pages 4-5)"]
    assert payload["score"] == 16.0
    assert payload["tests"][0]["output"].count("<img") == 2
    assert (work.feedback / "scores.csv").read_text(encoding="utf-8").count("\n") == 5


def _scores(work) -> list[dict]:
    import csv

    with (work.feedback / "scores.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_releasing_one_exam_keeps_every_other_students_score(released, unit_questions, page_map,
                                                             tmp_path) -> None:
    """A rerelease after a regrade or a rescan: ``upload --verify`` checks every
    student against scores.csv, so the others' rows must stay."""
    work, _ = released
    from llmgrader.exams.workdir import WorkDir

    copy = WorkDir(tmp_path / "w")
    shutil.copytree(work.root, copy.root)
    before = _scores(copy)
    assert len(before) == len(copy.read_roster()) == 4

    one = copy.read_roster()[1]
    path = copy.grades / f"{one.anon_id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["questions"]["1"]["grade"]["points"] = 3.0
    path.write_text(json.dumps(data), encoding="utf-8")

    out = release_all(copy, unit_questions, page_map, private_key=None, only=[one.anon_id])
    assert [r.anon_id for r in out] == [one.anon_id]
    after = _scores(copy)
    assert [r["sid"] for r in after] == [r["sid"] for r in before]          # same rows, same order
    changed = [(b, a) for b, a in zip(before, after) if b != a]
    assert len(changed) == 1 and changed[0][1]["sid"] == one.sid
    expected = sum(float(q["grade"]["points"]) for q in data["questions"].values())
    assert float(changed[0][1]["total"]) == expected != float(changed[0][0]["total"])


def test_zip_name_is_first_last_netid() -> None:
    assert zip_name("Jane Doe", "N123", "jd1234@nyu.edu") == "jane_doe_jd1234_submission.zip"
    assert zip_name("Mary-Ann O'Neil", "N123", "MO99@NYU.EDU") == "mary_ann_o_neil_mo99_submission.zip"
    # No email: the SID stands in for the netid.
    assert zip_name("Jane Doe", "N123") == "jane_doe_n123_submission.zip"


def test_a_student_with_an_ungraded_question_is_not_released(released, unit_questions, page_map, tmp_path) -> None:
    work, _ = released
    from llmgrader.exams.workdir import WorkDir

    copy = WorkDir(tmp_path / "w")
    shutil.copytree(work.root, copy.root)
    victim = copy.read_roster()[0]
    path = copy.grades / f"{victim.anon_id}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["questions"]["2"]["grade"] = {"result": "error", "feedback": "timeout", "rubric_eval": None}
    path.write_text(json.dumps(data), encoding="utf-8")
    out = release_all(copy, unit_questions, page_map, private_key=None)
    refused = next(r for r in out if r.anon_id == victim.anon_id)
    assert refused.zip_path is None and "not graded" in refused.problems[0]


# ----------------------------------------------------------------- the autograder


@pytest.fixture()
def autograder(tmp_path, keys):
    spec = importlib.util.spec_from_file_location("autograde_exam_under_test", AUTOGRADE_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.SUBMISSION_DIR = tmp_path / "submission"
    module.SUBMISSION_DIR.mkdir()
    module.RESULTS_PATH = tmp_path / "results" / "results.json"
    module.SUBMISSION_METADATA_PATH = tmp_path / "submission_metadata.json"
    module.SIGNING_KEY_PATH = tmp_path / "signing_public_key.txt"
    module.SIGNING_KEY_PATH.write_text(keys[1], encoding="utf-8")
    module.EXAM_FEEDBACK_PATH = tmp_path / "exam_feedback.txt"
    module.EXAM_FEEDBACK_PATH.write_text("calc_exam", encoding="utf-8")
    module.EXPECTED_COURSE_PATH = tmp_path / "expected_course.txt"
    return module


def submit(module, zip_path: Path, *, sid="N10000001", email="ada@example.edu") -> dict:
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(module.SUBMISSION_DIR)
    module.SUBMISSION_METADATA_PATH.write_text(
        json.dumps({"users": [{"name": "Someone", "sid": sid, "email": email}]}), encoding="utf-8")
    module.main()
    return json.loads(module.RESULTS_PATH.read_text(encoding="utf-8"))


def _ada(released) -> Path:
    return next(r.zip_path for r in released[1] if r.name == "Ada Example")


def test_the_autograder_shows_feedback_for_its_student(autograder, released) -> None:
    result = submit(autograder, _ada(released))
    assert result["score"] == 16.0 and len(result["tests"]) == 2
    assert "student" not in result and "exam" not in result


def test_the_autograder_matches_by_email_too(autograder, released) -> None:
    result = submit(autograder, _ada(released), sid="", email="ADA@example.edu")
    assert result["score"] == 16.0


def test_the_autograder_refuses_another_students_feedback(autograder, released) -> None:
    result = submit(autograder, _ada(released), sid="N10000002", email="ben@example.edu")
    assert result["score"] == 0 and "different student" in result["output"]


def test_the_autograder_refuses_edited_feedback(autograder, released) -> None:
    with zipfile.ZipFile(_ada(released)) as z:
        z.extractall(autograder.SUBMISSION_DIR)
    path = autograder.SUBMISSION_DIR / "results.json"
    path.write_bytes(path.read_bytes().replace(b'"score": 16.0', b'"score": 20.0'))
    autograder.SUBMISSION_METADATA_PATH.write_text(
        json.dumps({"users": [{"sid": "N10000001", "email": "ada@example.edu"}]}), encoding="utf-8")
    autograder.main()
    result = json.loads(autograder.RESULTS_PATH.read_text(encoding="utf-8"))
    assert result["score"] == 0 and "signature" in result["output"]


def test_the_autograder_refuses_another_exams_feedback(autograder, released) -> None:
    autograder.EXAM_FEEDBACK_PATH.write_text("final_f2026", encoding="utf-8")
    result = submit(autograder, _ada(released))
    assert result["score"] == 0 and "calc_exam" in result["output"]


def test_the_autograder_refuses_unsigned_feedback(autograder, released) -> None:
    with zipfile.ZipFile(_ada(released)) as z:
        z.extract("results.json", autograder.SUBMISSION_DIR)
    autograder.main()
    result = json.loads(autograder.RESULTS_PATH.read_text(encoding="utf-8"))
    assert result["score"] == 0


def test_build_autograder_exam_feedback(tmp_path, monkeypatch, keys) -> None:
    from llmgrader.scripts import build_autograder

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LLMGRADER_PUBLIC_KEY", keys[1])
    monkeypatch.setattr("sys.argv", ["build_autograder", "--exam-feedback", "--exam-id", "calc_exam"])
    assert build_autograder.main() == 0
    with zipfile.ZipFile(tmp_path / "autograder.zip") as z:
        assert z.read("exam_feedback.txt") == b"calc_exam"
        assert z.read("signing_public_key.txt").decode() == keys[1]
        assert "grade_schema.xml" not in z.namelist()


def test_build_autograder_exam_feedback_needs_the_key(tmp_path, monkeypatch) -> None:
    from llmgrader.scripts import build_autograder

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("LLMGRADER_PUBLIC_KEY", raising=False)
    monkeypatch.setattr("sys.argv", ["build_autograder", "--exam-feedback"])
    with pytest.raises(SystemExit):
        build_autograder.main()


# ------------------------------------------------------------- grade cards

GRADER_FEEDBACK = """Mostly right; label the wires.

| Part | points | max_points | result |
| --- | --- | --- | --- |
| a | 6.0 | 8.0 | partial |

Rubric evaluation:
| Criteria | Points | Evaluation |
| --- | --- | --- |
| Part a: Structure | 3.0 / 5.0 | Wires missing. |"""


def test_summary_text_drops_the_graders_markdown_tables() -> None:
    assert feedback.summary_text(GRADER_FEEDBACK) == "Mostly right; label the wires."
    assert feedback.summary_text("Just a summary.") == "Just a summary."
    assert feedback.summary_text(None) == ""


def test_a_rubric_row_knows_what_it_cost() -> None:
    question = {"rubrics": {
        "a": {"display_text": "Scored", "part": "a", "point_adjustment": 5.0},
        "p": {"display_text": "Penalty", "part": "all", "point_adjustment": -2.0},
        "b": {"display_text": "Binary", "part": "b"},
    }}
    grade = {"rubric_eval": {"a": {"point_awarded": 3.0}, "p": {"point_awarded": -2.0},
                             "b": {"result": "fail"}}}
    rows = feedback.rubric_rows(question, grade)
    assert [(r.part, r.met, r.lost) for r in rows] == [("a", False, 2.0), ("all", False, 2.0), ("b", False, 0.0)]


def test_cards_lead_with_the_points_lost_and_embed_the_pages(graded, unit_questions, tmp_path) -> None:
    from llmgrader.exams.card import write_cards

    work, _, ids = graded
    one = sorted(ids.values())[0]
    path, n = write_cards(work, unit_questions, exams=[one], questions=[1], out=tmp_path / "c.html")
    page = path.read_text(encoding="utf-8")
    assert n == 1 and one in page and "Example" not in page
    assert "Points lost" in page and "&minus;" in page          # the stand-in misses the last item
    assert page.index("Points lost") < page.index("Every rubric item") < page.index("data:image/")
    assert "<table" not in page and "| Part |" not in page


def test_released_feedback_carries_no_markdown_tables(graded, unit_questions, page_map) -> None:
    from llmgrader.exams.release import build_results
    from llmgrader.exams.split import SplitResult

    work, _, ids = graded
    anon_id = sorted(ids.values())[0]
    grades = read_grades(work.grades / f"{anon_id}.json")["questions"]
    for entry in grades.values():
        entry["grade"]["feedback"] = GRADER_FEEDBACK
    split = SplitResult.read(work.split / anon_id / "split.json")
    text, _, _ = build_results(split, work.split / anon_id, grades, unit_questions, page_map,
                               student={"name": "x", "email": "x@x", "sid": "1"})
    assert "Mostly right" in text and "| Part |" not in text and "Rubric evaluation" not in text


# ------------------------------------------------- stale grades and samples

def test_a_rubric_edit_makes_only_that_questions_grades_stale(graded, unit_questions, monkeypatch) -> None:
    work, _, _ = graded
    assert plan(work, unit_questions).stale == 0
    assert not plan(work, unit_questions, stale=True).tasks          # nothing changed: nothing to redo

    qtag = next(iter(unit_questions.questions))
    question = dict(unit_questions.questions[qtag])
    question["grading_notes"] = str(question.get("grading_notes") or "") + " Be lenient on units."
    monkeypatch.setitem(unit_questions.questions, qtag, question)
    unit_questions._shas.clear()

    run = plan(work, unit_questions)
    assert not run.tasks and run.stale > 0                          # reported, not regraded
    redo = plan(work, unit_questions, stale=True)
    assert redo.tasks and {t.qtag for t in redo.tasks} == {qtag}
    assert len(redo.tasks) == run.stale
    unit_questions._shas.clear()


def test_a_larger_sample_holds_every_smaller_one() -> None:
    from llmgrader.exams.workdir import ExamSelectError, WorkDir

    ids = [f"x{k:06x}" for k in range(26)]
    small, half, every = WorkDir.sample("3", ids), WorkDir.sample("50%", ids), WorkDir.sample("100%", ids)
    assert len(small) == 3 and len(half) == 13 and every == ids
    assert set(small) <= set(half) <= set(every)
    assert WorkDir.sample("3", ids) == small                           # fixed, not random per run
    with pytest.raises(ExamSelectError):
        WorkDir.sample("half", ids)


def test_a_run_reports_what_its_calls_actually_cost(split, unit_questions, tmp_path) -> None:
    """Each grade keeps the call's token counts, read back from the run's own
    database by session id, and the run adds up what it spent."""
    from llmgrader.exams.grade import session_id, spent_usd
    from llmgrader.exams.workdir import WorkDir
    from llmgrader.services.gradetests import price_call
    from llmgrader.services.models import get_spec

    work, _, _ = split
    copy = WorkDir(tmp_path / "work")
    shutil.copytree(work.root, copy.root, dirs_exist_ok=True)
    one = copy.split_ids()[0]
    run = plan(copy, unit_questions, only=[one], questions=[1])
    asked = []

    def usage(sid):
        asked.append(sid)
        return {"model": "gpt-5.6-luna", "tokens_in": 5000, "tokens_out": 700}

    execute(run, copy, unit_questions, grade_fn=fake_grade, usage_fn=usage, jobs=1)
    [task] = run.tasks
    assert asked == [session_id(task)]
    entry = read_grades(copy.grades / f"{one}.json")["questions"]["1"]
    assert (entry["tokens_in"], entry["tokens_out"]) == (5000, 700)
    assert run.spent == [("gpt-5.6-luna", 5000, 700)]
    assert spent_usd(run) == pytest.approx(price_call(get_spec("gpt-5.6-luna"), 5000, 700)[0])


def test_tally_counts_who_lost_each_rubric_item_and_quotes_no_one(graded, unit_questions) -> None:
    from llmgrader.exams.tally import format_tally, tally

    work, run, ids = graded
    [t] = tally(work, unit_questions, questions=[1])
    assert len(t.graded) == len(work.split_ids()) and not t.ungraded and not t.stale
    scored = [i for i in t.items if i.possible is not None]
    assert scored and all(len(i.lost_by) <= len(t.graded) for i in t.items)
    # the stand-in misses the last item every time, and nothing else
    assert [len(i.lost_by) for i in t.items].count(len(t.graded)) == 1
    lines = format_tally([t])
    assert lines[0].startswith(f"Problem 1 ({t.qtag}): {len(t.graded)} graded, mean ")
    evidence = {str(e.get("evidence") or "")
                for i in work.split_ids()
                for e in (read_grades(work.grades / f"{i}.json")["questions"]["1"]["grade"]
                          .get("rubric_eval") or {}).values()} - {""}
    assert not any(ev in line for ev in evidence for line in lines)


def test_release_output_names_no_student(split, template, page_map, unit, tmp_path, capsys) -> None:
    """An agent reads this output: refusals come by anonymous id only."""
    from llmgrader.exams.workdir import WorkDir
    from llmgrader.scripts.llmgrader_exam import Exam, main

    work, _, by_name = split
    copy = WorkDir(tmp_path / "work")
    shutil.copytree(work.root, copy.root, dirs_exist_ok=True)
    Exam.record(copy.root, unit, template, page_map)
    assert main(["release", "--work", str(copy.root), "--unsigned"]) == 1     # nothing graded
    out = capsys.readouterr().out
    assert out.count("NOT RELEASED") == len(by_name)
    for name, anon_id in by_name.items():
        assert f"NOT RELEASED {anon_id}:" in out
        assert not any(part in out for part in name.split()), name


def test_pages_are_embedded_small_by_default() -> None:
    import io
    from PIL import Image
    from llmgrader.exams import feedback

    # A scanned page: off-white paper with noise, and a line of dark ink.
    img = Image.blend(Image.new("L", (400, 500), 235), Image.effect_noise((400, 500), 40), 0.15)
    for x in range(50, 350):
        img.putpixel((x, 250), 30)
    buf = io.BytesIO(); img.save(buf, "PNG"); png = buf.getvalue()

    small = feedback.page_for_card(png)
    out = Image.open(io.BytesIO(small))
    assert out.mode == "1" and out.size == (400, 500)
    assert len(small) < len(png) / 3
    assert feedback.page_for_card(png, "png") == png
    assert Image.open(io.BytesIO(feedback.page_for_card(png, "gray4"))).mode == "P"
    with pytest.raises(ValueError):
        feedback.page_for_card(png, "jpeg")
