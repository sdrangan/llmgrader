"""Tools holding only an OpenAI key refuse a Claude model before any call."""

import sys
from pathlib import Path

import pytest

from llmgrader.services.grader import Grader

REPO = Path(__file__).resolve().parents[2]
CLAUDE = "claude-haiku-5-5"
REFUSAL = "works only with OpenAI models"


@pytest.fixture(autouse=True)
def no_calls(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("a model call was made")
    monkeypatch.setattr(Grader, "_make_llm_caller", fail)


def test_gradetests() -> None:
    from llmgrader.services.gradetests import GradeTestError, RunOptions, run_test_files

    path = str(REPO / "example_repo/unit1/tests/calculus_tests.xml")
    with pytest.raises(GradeTestError, match=REFUSAL):
        run_test_files([path], RunOptions(model=CLAUDE, api_key="openai-key"))
    assert run_test_files([path], RunOptions(model=CLAUDE, dry_run=True)).planned_calls


def test_answers(tmp_path) -> None:
    from llmgrader.services.answers import AnswerError, AnswerOptions, run_answers

    options = AnswerOptions(model=CLAUDE, api_key="openai-key", out=str(tmp_path / "a.xml"))
    with pytest.raises(AnswerError, match=REFUSAL):
        run_answers([str(REPO / "example_repo/unit1/calculus.xml")], options)


def test_exam_grading() -> None:
    from llmgrader.exams.grade import ExamGradeError, GradeRun, GradeTask, execute

    run = GradeRun()
    run.tasks.append(GradeTask("x1", 1, "q", [], CLAUDE, "", "ok", [], "sha"))
    with pytest.raises(ExamGradeError, match=REFUSAL):
        execute(run, None, None, api_key="openai-key")


def test_exam_splitting(tmp_path) -> None:
    from types import SimpleNamespace

    from llmgrader.scripts.llmgrader_exam import cmd_split

    with pytest.raises(SystemExit, match=REFUSAL):
        cmd_split(SimpleNamespace(model=CLAUDE, no_llm=False, work=str(tmp_path)))


def test_slide_descriptions() -> None:
    from llmgrader.coursemcp.materials import MaterialsError
    from llmgrader.scripts.llmgrader_mcp_build import resolve_model

    with pytest.raises(MaterialsError, match=REFUSAL):
        resolve_model(CLAUDE)


def test_replaying_student_submissions(monkeypatch, capsys) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("replay", REPO / "tools/replay_submissions.py")
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "replay", module)
    spec.loader.exec_module(module)
    monkeypatch.setattr(sys, "argv", ["replay", "--model", CLAUDE])

    with pytest.raises(SystemExit):
        module.main()
    assert REFUSAL in capsys.readouterr().err
