"""A student's API key in a header, which is how a cloud session sends one (plans/student_starter.md)."""

import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from llmgrader.services.models import DEFAULT_MODEL_SIMPLE, tier_defaults  # noqa: E402

from test_labs import app, client, course, github, grader, package, png  # noqa: E402,F401
from test_labs import unit_xml  # noqa: E402,F401

OPENAI = {"X-LLMGrader-OpenAI-Key": "sk-OPENAI_HEADER"}
CLAUDE = {"X-LLMGrader-Anthropic-Key": "sk-ant-CLAUDE_HEADER"}


@pytest.fixture()
def used(app, monkeypatch):  # noqa: F811
    """The key of each grade that starts."""
    found = []

    def fake_grade(self, *args, **kwargs):
        found.append(kwargs.get("api_key"))
        return {"result": "pass", "full_explanation": "", "feedback": "", "points": 1}

    monkeypatch.setattr("llmgrader.services.grader.Grader.grade", fake_grade)
    return found


def start(client, headers, **fields):  # noqa: F811
    got = client.post("/c/alpha/grade", headers=headers, json={
        "unit": "Lab", "qtag": "Typed", "student_solution": "z = 1", "model": DEFAULT_MODEL_SIMPLE, **fields})
    assert got.status_code == 202, got.get_json()
    for _ in range(200):
        time.sleep(0.02)
        job = client.get(f"/c/alpha/grade/jobs/{got.get_json()['job_id']}")
        if job.get_json()["status"] not in ("queued", "running"):
            break
    return got.get_data(as_text=True) + job.get_data(as_text=True)


@pytest.mark.parametrize("headers, fields, expected", [
    (OPENAI, {}, "sk-OPENAI_HEADER"),
    (OPENAI, {"api_key": ""}, "sk-OPENAI_HEADER"),
    (OPENAI, {"api_key": "  "}, "sk-OPENAI_HEADER"),
    (OPENAI, {"api_key": "sk-BODY"}, "sk-BODY"),
    (CLAUDE, {}, None),                                                      # never to the other company
    ({**OPENAI, **CLAUDE}, {"model": tier_defaults()["anthropic"]["simple"]}, "sk-ant-CLAUDE_HEADER"),
    ({"X-LLMGrader-OpenAI-Key": "  "}, {}, None),
])
def test_which_key_a_grade_uses(client, used, headers, fields, expected):  # noqa: F811
    said = start(client, headers, **fields)
    assert used == [expected]
    assert "HEADER" not in said


def test_the_models_say_whose_key_came_and_never_the_key(client):  # noqa: F811
    for headers, expected in (({}, []), (OPENAI, ["openai"]), ({**OPENAI, **CLAUDE}, ["openai", "anthropic"])):
        got = client.get("/api/models", headers=headers)
        assert got.get_json()["header_keys"] == expected and b"_HEADER" not in got.data
