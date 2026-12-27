"""Which API key each command-line tool sends, and to whom.

The tools that grade or answer pick a key by the model's provider.  The rest
call OpenAI only and refuse a Claude model before any call.
"""

import sys
from pathlib import Path

import pytest

from llmgrader.services import answers as answers_module
from llmgrader.services import grader as grader_module
from llmgrader.services import models
from llmgrader.services.grader import GraderRawResult

REPO = Path(__file__).resolve().parents[2]
UNIT = str(REPO / "example_repo/unit1/calculus.xml")
CASES = str(REPO / "example_repo/unit1/tests/calculus_tests.xml")
CLAUDE = "claude-haiku-5-5"
OPENAI = models.DEFAULT_MODEL_SIMPLE
REFUSAL = "works only with OpenAI models"


@pytest.fixture(autouse=True)
def calls(monkeypatch) -> list[tuple[str, str]]:
    """Record (provider, key) for every call either kind of tool makes."""
    made: list[tuple[str, str]] = []

    def grading(provider):
        def factory(**kwargs):
            made.append((provider, kwargs["api_key"]))
            reply = GraderRawResult(result="pass", points=1, full_explanation="ok", feedback="ok")
            return lambda: (reply, 1, 1, "")
        return factory

    def answering(provider):
        def factory(**kwargs):
            made.append((provider, kwargs["api_key"]))
            return lambda: ("an answer", 1, 1)
        return factory

    for provider in ("openai", "anthropic"):
        monkeypatch.setitem(grader_module.PROVIDER_CALLERS, provider, grading(provider))
        monkeypatch.setitem(answers_module.PROVIDER_CALLERS, provider, answering(provider))
    monkeypatch.setenv("OPENAI_API_KEY", "env-openai")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-anthropic")
    return made


# -- choosing the keys -----------------------------------------------------


def test_each_provider_gets_its_own_variable() -> None:
    assert models.api_keys_for([OPENAI, CLAUDE, "gpt-5.6-sol"]) == {
        "openai": "env-openai", "anthropic": "env-anthropic",
    }
    assert models.api_keys_for([CLAUDE]) == {"anthropic": "env-anthropic"}


def test_an_explicit_key_wins_for_a_single_provider() -> None:
    assert models.api_keys_for([CLAUDE], "given") == {"anthropic": "given"}
    with pytest.raises(models.ApiKeyError, match="OPENAI_API_KEY and ANTHROPIC_API_KEY"):
        models.api_keys_for([OPENAI, CLAUDE], "given")


def test_every_missing_key_is_named(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "  ")
    with pytest.raises(models.ApiKeyError) as error:
        models.api_keys_for([OPENAI, CLAUDE])
    assert "OPENAI_API_KEY" in str(error.value) and "ANTHROPIC_API_KEY" in str(error.value)


def test_only_the_missing_key_is_named(monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(models.ApiKeyError) as error:
        models.api_keys_for([OPENAI, CLAUDE])
    assert "ANTHROPIC_API_KEY" in str(error.value) and "OPENAI_API_KEY" not in str(error.value)


# -- the tools that take either provider -----------------------------------


def mix_providers(monkeypatch) -> None:
    """Make the questions' own models alternate between the two providers."""
    turn = iter(range(1000))
    monkeypatch.setattr(grader_module, "preferred_model_for",
                        lambda question, qtag=None: [OPENAI, CLAUDE][next(turn) % 2])


def grade_cases(model=None, **options):
    from llmgrader.services.gradetests import RunOptions, run_test_files

    return run_test_files([CASES], RunOptions(model=model, out=None, jobs=1, **options))


def answer_unit(tmp_path, model=None, **options):
    from llmgrader.services.answers import AnswerOptions, run_answers

    return run_answers([UNIT], AnswerOptions(
        model=model, out=str(tmp_path / "a.xml"), jobs=1, **options))


@pytest.mark.parametrize("model, sent", [
    (CLAUDE, ("anthropic", "env-anthropic")), (OPENAI, ("openai", "env-openai")),
])
def test_a_run_uses_the_models_key(calls, tmp_path, model, sent) -> None:
    grade_cases(model)
    graded = len(calls)
    answer_unit(tmp_path, model)

    assert graded and len(calls) > graded
    assert set(calls) == {sent}


def test_a_mixed_run_sends_each_provider_its_own(calls, tmp_path, monkeypatch) -> None:
    mix_providers(monkeypatch)
    grade_cases()
    answer_unit(tmp_path)

    assert set(calls) == {("openai", "env-openai"), ("anthropic", "env-anthropic")}


def test_a_missing_key_stops_a_mixed_run_before_any_call(calls, tmp_path, monkeypatch) -> None:
    from llmgrader.services.answers import AnswerError
    from llmgrader.services.gradetests import GradeTestError

    mix_providers(monkeypatch)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(GradeTestError, match="ANTHROPIC_API_KEY"):
        grade_cases()
    with pytest.raises(AnswerError, match="ANTHROPIC_API_KEY"):
        answer_unit(tmp_path)

    assert calls == []
    assert not (tmp_path / "a.xml").exists()


def test_a_dry_run_needs_no_key(calls, tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert grade_cases(CLAUDE, dry_run=True).planned_calls
    assert answer_unit(tmp_path, CLAUDE, dry_run=True).planned_calls
    assert calls == []


def test_the_command_line_passes_the_key_through(calls, tmp_path, monkeypatch, capsys) -> None:
    from llmgrader.scripts.llmgrader_answer import main as answer
    from llmgrader.scripts.llmgrader_test import main as test

    monkeypatch.chdir(tmp_path)
    test(["run", CASES, "--model", CLAUDE, "--api-key", "given"])
    answer([UNIT, "--model", CLAUDE, "--api-key", "given", "--out", "a.xml"])
    assert set(calls) == {("anthropic", "given")}

    calls.clear()
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert test(["run", CASES, "--model", CLAUDE]) == 2
    assert answer([UNIT, "--model", CLAUDE, "--out", "b.xml"]) == 2
    assert capsys.readouterr().err.count("set ANTHROPIC_API_KEY") == 2
    assert calls == []


class FakeExamUnit:
    """Just enough of UnitQuestions for execute(); records the keys it is given."""

    unit_name = "exam"

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.grader = self

    def question(self, qtag):
        return {}

    def grade(self, *args, model, api_key, **kwargs):
        self.sent.append((model, api_key))
        return {"result": "pass", "points": 1, "max_points": 1, "feedback": "", "rubric_eval": None}


def exam_run():
    from llmgrader.exams.grade import GradeRun, GradeTask

    run = GradeRun()
    for number, model in enumerate([OPENAI, CLAUDE], start=1):
        run.tasks.append(GradeTask("x1", number, "q", [], model, "", "ok", [], "sha"))
    return run


def test_exam_grading(tmp_path, monkeypatch) -> None:
    from types import SimpleNamespace

    from llmgrader.exams.grade import ExamGradeError, execute

    unit, work = FakeExamUnit(), SimpleNamespace(grades=tmp_path / "grades")
    execute(exam_run(), work, unit, jobs=1, usage_fn=lambda sid: {})
    assert unit.sent == [(OPENAI, "env-openai"), (CLAUDE, "env-anthropic")]

    unit.sent.clear()
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(ExamGradeError, match="ANTHROPIC_API_KEY"):
        execute(exam_run(), work, unit, jobs=1, usage_fn=lambda sid: {})
    assert unit.sent == []


# -- the tools that stay on OpenAI -----------------------------------------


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
