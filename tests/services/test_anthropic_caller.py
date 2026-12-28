"""Grading through Claude, with the real SDK talking to a local fake server."""

import json
import sqlite3
import time
from pathlib import Path

import pytest

from fake_claude import FakeClaude
from fake_claude import grade_reply as reply
from fake_claude import rubric_entry as entry
from llmgrader.services.grader import (
    API_KEY_WALKTHROUGH_TOKEN,
    CLAUDE_REPLY_SCHEMA,
    GRADE_STAGES,
    Grader,
    GraderRawResult,
    _build_message_content,
    fold_claude_reply,
)
from llmgrader.services.models import MODEL_REGISTRY

HAIKU = "claude-haiku-5-5"
CLAUDE_IDS = [s.id for s in MODEL_REGISTRY.values() if s.provider == "anthropic"]
PNG = "data:image/png;base64,cmVm"
JPEG = "data:image/jpeg;base64,c3R1ZGVudA=="
QUESTION = {
    "question_text": "Question",
    "solution": "Solution",
    "grading_notes": "Notes",
    "partial_credit": True,
    "parts": [{"part_label": "all", "points": 5}],
    "rubrics": {
        "setup": {"part": "all", "point_adjustment": 2, "display_text": "Setup", "condition": "c"},
        "final": {"part": "all", "point_adjustment": 3, "display_text": "Final", "condition": "c"},
    },
    "rubric_total": "sum_positive",
}


@pytest.fixture()
def claude(monkeypatch):
    fake = FakeClaude()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "server-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "server-token")
    yield fake
    fake.close()


@pytest.fixture()
def grader(tmp_path: Path, monkeypatch) -> Grader:
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setattr(Grader, "load_unit_pkg", lambda self: None)
    return Grader(scratch_dir=str(tmp_path / "scratch"), soln_pkg=str(tmp_path / "pkg"))


def last_row(grader: Grader) -> dict:
    conn = sqlite3.connect(grader.storage.db_path)
    conn.row_factory = sqlite3.Row
    try:
        return dict(conn.execute("SELECT * FROM submissions ORDER BY rowid DESC LIMIT 1").fetchone())
    finally:
        conn.close()


@pytest.mark.parametrize("model", CLAUDE_IDS)
def test_a_grade_comes_back_scored_from_the_rubric(claude, grader, model) -> None:
    grade = grader.grade(QUESTION, "answer", model=model, api_key="student-key")

    assert (grade["points"], grade["max_points"], grade["result"]) == (3, 5, "partial")
    assert grade["rubric_eval"]["final"] == {"evidence": "seen", "point_awarded": 1}
    assert (grade["tokens_in"], grade["tokens_out"]) == (100, 40)
    row = last_row(grader)
    assert (row["model"], row["tokens_in"], row["tokens_out"]) == (model, 100, 40)

    _, body = claude.requests[0]
    assert body["model"] == model
    assert body["output_config"] == {
        "format": {"type": "json_schema", "schema": CLAUDE_REPLY_SCHEMA}, "effort": "medium",
    }
    assert set(body) == {"model", "max_tokens", "messages", "output_config", "stream"}


def test_the_prompt_and_images_are_the_shared_builders(claude, grader) -> None:
    question = {**QUESTION, "solution_images": [PNG]}
    grader.grade(question, "answer", model=HAIKU, api_key="k", solution_images=[JPEG])

    task, _ = grader.build_task_prompt(question, "answer")
    text, _ = _build_message_content(task, [PNG], [JPEG])
    _, body = claude.requests[0]
    assert body["messages"] == [{"role": "user", "content": [
        {"type": "text", "text": text},
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "cmVm"}},
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "c3R1ZGVudA=="}},
    ]}]


def test_only_the_given_key_is_sent(claude, grader) -> None:
    grader.grade(QUESTION, "answer", model=HAIKU, api_key="student-key")

    headers = json.dumps(claude.requests[0][0])
    assert "student-key" in headers
    assert "server-" not in headers


def test_no_key_makes_no_call(claude, grader) -> None:
    grade = grader.grade(QUESTION, "answer", model=HAIKU)

    assert claude.requests == []
    assert grade["full_explanation"] == API_KEY_WALKTHROUGH_TOKEN


@pytest.mark.parametrize("reason, words", [
    ("max_tokens", "cut off"),
    ("refusal", "declined"),
    ("schema_enforcement_failed", "grading format"),
    ("something_new", "something_new"),
])
def test_an_unfinished_reply_is_an_error_not_a_zero(claude, grader, reason, words) -> None:
    claude.stop_reason = reason

    grade = grader.grade(QUESTION, "answer", model=HAIKU, api_key="k")

    assert (grade["result"], grade["points"]) == ("error", None)
    assert words in grade["feedback"]
    assert len(claude.requests) == 1


def test_a_reply_that_is_not_json_is_an_error(claude, grader) -> None:
    claude.text = "I would give this 5 points."

    grade = grader.grade(QUESTION, "answer", model=HAIKU, api_key="k")

    assert (grade["result"], grade["points"]) == ("error", None)


def test_a_timeout_is_recorded_as_one(claude, grader) -> None:
    claude.delay = 1.0

    grade = grader.grade(QUESTION, "answer", model=HAIKU, api_key="k", timeout=0.2)

    assert grade["result"] == "error"
    assert "too long" in grade["feedback"]
    assert last_row(grader)["timed_out"] == 1
    assert len(claude.requests) == 2  # one retry, not the SDK's default of two


def test_the_timeout_is_for_the_whole_reply(claude, grader) -> None:
    """Events that keep arriving must not extend it, as they do the SDK's."""
    claude.think_seconds = 3.0

    started = time.monotonic()
    grade = grader.grade(QUESTION, "answer", model=HAIKU, api_key="k", timeout=0.3)

    assert time.monotonic() - started < 2.0
    assert "too long" in grade["feedback"]
    assert last_row(grader)["timed_out"] == 1
    assert len(claude.requests) == 2


@pytest.mark.parametrize("errors, calls, result", [
    (["overloaded_error"], 2, "partial"),
    (["overloaded_error", "overloaded_error"], 2, "error"),
    (["invalid_request_error"], 1, "error"),
])
def test_an_error_inside_the_stream_is_retried_once_if_it_can_help(
        claude, grader, errors, calls, result) -> None:
    claude.stream_errors = errors

    grade = grader.grade(QUESTION, "answer", model=HAIKU, api_key="k")

    assert (grade["result"], len(claude.requests)) == (result, calls)


# -- following the reply -----------------------------------------------------


def test_progress_is_a_stage_and_a_rubric_item(claude, grader) -> None:
    claude.text = json.dumps(reply(
        full_explanation='It says "feedback": and "id": "final" here.',
        rubric_eval=[entry("setup", 2), entry("made_up", 1), entry("final", 1)]))
    seen = []

    grader.grade(QUESTION, "answer", model=HAIKU, api_key="k",
                 on_progress=lambda *step: seen.append(step))

    assert seen == [("thinking", 0), ("explanation", 0), ("feedback", 0),
                    ("rubric", 1), ("rubric", 2)]
    assert {stage for stage, _ in seen} <= set(GRADE_STAGES)


def test_thinking_is_requested_only_for_someone_who_may_see_it(claude, grader) -> None:
    claude.thinking = ["first", "second"]
    seen = []

    plain = grader.grade(QUESTION, "answer", model=HAIKU, api_key="k")
    watched = grader.grade(QUESTION, "answer", model=HAIKU, api_key="k", on_thinking=seen.append)

    (_, first), (_, second) = claude.requests
    assert "thinking" not in first
    assert second.pop("thinking") == {"type": "adaptive", "display": "summarized"}
    assert first == second, "watching must not change what is graded"
    assert plain == watched
    assert seen[-1] == "first\n\nsecond"
    assert "second" not in json.dumps(last_row(grader))


def test_a_retry_starts_the_thinking_again(claude, grader) -> None:
    claude.thinking = ["first", "second"]
    claude.stream_errors = ["overloaded_error"]
    seen = []

    grader.grade(QUESTION, "answer", model=HAIKU, api_key="k", on_thinking=seen.append)

    assert seen[-1] == "first\n\nsecond" and seen.count("") == 2


@pytest.mark.parametrize("api_key", [None, "k"])
def test_a_web_search_question_is_refused_before_any_call(claude, grader, api_key) -> None:
    question = {**QUESTION, "tools": ["web_search"]}

    grade = grader.grade(question, "answer", model=HAIKU, api_key=api_key)

    assert claude.requests == []
    assert (grade["result"], grade["points"]) == ("error", None)
    assert "Choose an OpenAI model" in grade["feedback"]


def test_the_caller_never_drops_a_tool(grader) -> None:
    with pytest.raises(ValueError, match="uses tools"):
        grader._make_llm_caller("anthropic", HAIKU, "k", "task", 20, tools=["web_search"])


def test_invented_rubric_ids_do_not_score(claude, grader) -> None:
    claude.text = json.dumps(reply(rubric_eval=[entry("setup", 2), entry("made_up", 3)]))

    grade = grader.grade(QUESTION, "answer", model=HAIKU, api_key="k")

    assert grade["points"] == 2
    assert set(grade["rubric_eval"]) == {"setup"}


def test_a_repeated_rubric_id_fails_the_grade() -> None:
    with pytest.raises(ValueError, match="twice"):
        fold_claude_reply(reply(rubric_eval=[entry("setup", 2), entry("setup", 0)]), {"setup"})


def test_the_schema_covers_every_field_the_grader_reads() -> None:
    assert set(CLAUDE_REPLY_SCHEMA["properties"]) == set(GraderRawResult.model_fields)


# -- answering a unit blind (llmgrader_answer) -----------------------------


def answer(images=None):
    from llmgrader.services.answers import make_anthropic_answer_caller

    return make_anthropic_answer_caller(
        model=HAIKU, api_key="k", prompt="What is 2 + 2?", timeout=10, images=images
    )()


def test_an_answer_is_free_text_with_no_schema(claude) -> None:
    claude.text = "It is 4."

    assert answer([PNG]) == ("It is 4.", 100, 40)
    _, body = claude.requests[0]
    assert body["output_config"] == {"effort": "medium"}
    assert [part["type"] for part in body["messages"][0]["content"]] == ["text", "image"]
    assert "timeout" not in body


def test_an_empty_answer_is_a_result(claude) -> None:
    claude.text = ""
    assert answer()[0] == ""


@pytest.mark.parametrize("reason", ["refusal", "max_tokens"])
def test_an_unfinished_answer_is_a_failed_call(claude, reason) -> None:
    claude.stop_reason = reason
    with pytest.raises(ValueError, match=reason):
        answer()
