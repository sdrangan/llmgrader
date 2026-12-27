"""Which provider serves a model, and whose key pays for it.

What these tests guard is the gap a second provider opens: a request with no key must go
through the shared-key checks whatever its provider, because an SDK given no
key quietly uses the one in the server's environment.
"""

import dataclasses
import json
import time
from pathlib import Path

import pytest

from llmgrader.app import create_app
from llmgrader.services import grader as grader_module
from llmgrader.services import models
from llmgrader.services.grader import (
    API_KEY_WALKTHROUGH_TOKEN,
    Grader,
    GraderRawResult,
)

CLAUDE = "claude-haiku-5-5"
OPENAI = models.DEFAULT_MODEL_SIMPLE
QUESTION = {
    "question_text": "Question",
    "solution": "Solution",
    "grading_notes": "Notes",
    "parts": [{"part_label": "all", "points": 1}],
}


@pytest.fixture()
def calls(monkeypatch) -> list[dict]:
    """Record every call a provider receives."""
    made: list[dict] = []

    def recorder(provider):
        def factory(**kwargs):
            made.append({"provider": provider, **kwargs})
            reply = GraderRawResult(result="pass", full_explanation="ok", feedback="ok")
            return lambda: (reply, 1, 1, None)
        return factory

    for provider in ("openai", "anthropic"):
        monkeypatch.setitem(grader_module.PROVIDER_CALLERS, provider, recorder(provider))
    # The server's own keys: nothing here may ever spend them.
    monkeypatch.setenv("OPENAI_API_KEY", "server-openai")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "server-anthropic")
    return made


@pytest.fixture()
def grader(tmp_path: Path, monkeypatch) -> Grader:
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setattr(Grader, "load_unit_pkg", lambda self: None)
    return Grader(scratch_dir=str(tmp_path / "scratch"), soln_pkg=str(tmp_path / "pkg"))


def write_prefs(grader: Grader, **overrides) -> None:
    prefs = {
        "openaiApiKey": "shared-openai",
        "anthropicApiKey": "shared-anthropic",
        "allowedModels": [OPENAI, CLAUDE],
        "tokenLimit": {"limit": 0, "period": "unlimited"},
        **overrides,
    }
    Path(grader.get_admin_pref_path()).write_text(json.dumps(prefs), encoding="utf-8")


def test_the_model_names_its_provider(calls) -> None:
    assert models.provider_for(CLAUDE) == "anthropic"
    assert models.provider_for(OPENAI) == "openai"
    assert models.provider_for("no-such-model") == models.DEFAULT_PROVIDER


@pytest.mark.parametrize("model, label", [(OPENAI, "OpenAI"), (CLAUDE, "Claude (Anthropic)")])
@pytest.mark.parametrize("api_key", [None, "", "   "])
def test_no_key_anywhere_opens_the_wizard_and_calls_nobody(
    calls, grader, model, label, api_key
) -> None:
    grade = grader.grade(QUESTION, "answer", model=model, api_key=api_key)

    assert calls == []
    assert grade["full_explanation"] == API_KEY_WALKTHROUGH_TOKEN
    assert label in grade["feedback"]
    assert grade["provider"] == models.provider_for(model)


@pytest.mark.parametrize("model, key", [(OPENAI, "shared-openai"), (CLAUDE, "shared-anthropic")])
def test_the_shared_key_is_the_models_own_providers(
    calls, grader, model, key
) -> None:
    write_prefs(grader)

    grader.grade(QUESTION, "answer", model=model)

    assert [(c["provider"], c["api_key"]) for c in calls] == [(models.provider_for(model), key)]


def test_one_providers_shared_key_never_pays_for_another(calls, grader) -> None:
    write_prefs(grader, anthropicApiKey="")

    grade = grader.grade(QUESTION, "answer", model=CLAUDE)

    assert calls == []
    assert grade["full_explanation"] == API_KEY_WALKTHROUGH_TOKEN


def test_the_allow_list_covers_every_provider(calls, grader) -> None:
    write_prefs(grader, allowedModels=[OPENAI])

    grade = grader.grade(QUESTION, "answer", model=CLAUDE)

    assert calls == []
    assert "Claude (Anthropic)" in grade["feedback"]


def test_the_token_limit_covers_every_provider(calls, grader) -> None:
    """One total: tokens spent on one provider count against the other."""
    write_prefs(grader, tokenLimit={"limit": 2, "period": "per_day"})

    grader.grade(QUESTION, "answer", model=OPENAI)
    grade = grader.grade(QUESTION, "answer", model=CLAUDE)

    assert [c["provider"] for c in calls] == ["openai"]
    assert "limit" in grade["feedback"]


def test_a_students_key_goes_to_the_models_provider(calls, grader) -> None:
    grader.grade(QUESTION, "answer", model=CLAUDE, api_key="student-key")

    assert [(c["provider"], c["api_key"]) for c in calls] == [("anthropic", "student-key")]


def test_a_contradicting_provider_is_refused(calls, grader) -> None:
    with pytest.raises(ValueError, match="served by 'anthropic'"):
        grader.grade(QUESTION, "answer", model=CLAUDE, provider="openai", api_key="k")

    assert calls == []


@pytest.mark.parametrize("api_key", [None, "", "  "])
def test_dispatch_refuses_a_missing_key(calls, grader, api_key) -> None:
    """The last line of defense, for a caller that skips grade()."""
    with pytest.raises(ValueError, match="No API key"):
        grader._make_llm_caller("anthropic", CLAUDE, api_key, "task", 20)

    assert calls == []


def test_a_provider_without_a_key_entry_does_not_import(monkeypatch) -> None:
    spec = dataclasses.replace(models.MODEL_REGISTRY[OPENAI], id="x", provider="unlisted")
    monkeypatch.setitem(models.MODEL_REGISTRY, "x", spec)

    with pytest.raises(ValueError, match="PROVIDER_KEYS"):
        models._validate_provider_keys()


# -- over HTTP -------------------------------------------------------------


@pytest.fixture()
def app(tmp_path: Path, monkeypatch):
    def fake_load(self):
        self.units = {"unit1": {"q1": QUESTION}}
        self.units_order = []

    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setenv("LLMGRADER_SECRET_KEY", "test-secret-key")
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "dev-open")
    monkeypatch.setattr(Grader, "load_unit_pkg", fake_load)
    return create_app(scratch_dir=str(scratch), soln_pkg=None)


def test_grade_route_ignores_the_providers_name_the_browser_sends(calls, app) -> None:
    client = app.test_client()
    prefix = f"/c/{app.registry.default_course_id}"
    body = {
        "unit": "unit1", "qtag": "q1", "student_solution": "answer",
        "model": CLAUDE, "provider": "openai", "api_key": "student-key",
    }

    job = client.post(f"{prefix}/grade", json=body).get_json()
    deadline = time.time() + 10
    while time.time() < deadline:
        status = client.get(f"{prefix}/grade/jobs/{job['job_id']}").get_json()
        if status["status"] not in ("queued", "running"):
            break
        time.sleep(0.02)

    assert status["status"] == "done", status
    assert [c["provider"] for c in calls] == ["anthropic"]


def test_saving_preferences_keeps_a_key_the_page_did_not_send(app) -> None:
    client = app.test_client()
    url = "/api/admin/preferences"

    assert client.post(url, json={"anthropicApiKey": "claude", "openaiApiKey": "a"}).status_code == 200
    client.post(url, json={"openaiApiKey": "b"})
    prefs = client.get(url).get_json()
    assert (prefs["anthropicApiKey"], prefs["openaiApiKey"]) == ("claude", "b")

    # An explicit blank still clears it.
    client.post(url, json={"openaiApiKey": "b", "anthropicApiKey": ""})
    assert client.get(url).get_json()["anthropicApiKey"] == ""


def test_a_new_portals_token_limit_period_is_one_the_grader_knows(app) -> None:
    """It used to be "hour", which the menu showed blank and the grader ignored."""
    prefs = app.test_client().get("/api/admin/preferences").get_json()

    assert prefs["tokenLimit"] == {"limit": 0, "period": "unlimited"}
