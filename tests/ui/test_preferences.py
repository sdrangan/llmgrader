"""Two providers in the browser: keys, the model menu, defaults and the wizard."""

import json
import re

import pytest
from playwright.sync_api import expect

from conftest import COURSE1_ID
from pages.grader_page import GraderPage

OPENAI = {"simple": "gpt-5.6-luna", "complex": "gpt-5.6-sol"}
CLAUDE = {"simple": "claude-haiku-5-5", "complex": "claude-opus-5-6"}
CLAUDE_KEY = "sk-ant-student-0123456789"
OPENAI_KEY = "sk-proj-student-0123456789"


@pytest.fixture()
def grader(page, live_server):
    """The first course, with questions that pin no model."""
    return open_course(page, live_server, {})


def open_course(page, live_server, question: dict) -> GraderPage:
    """Open course one, with its question's payload changed by *question*."""
    fields = {"preferred_model_resolved": None, "preferred_tier": None, "tools": [], **question}

    def alter(route):
        response = route.fetch()
        payload = response.json()
        for item in payload["items"].values():
            item.update(fields)
        route.fulfill(response=response, json=payload)

    page.route("**/unit/*", alter)
    page.goto(f"{live_server}/c/{COURSE1_ID}/")
    gp = GraderPage(page)
    gp.wait_for_grade_view()
    gp.wait_for_questions_loaded()
    page.wait_for_function("document.getElementById('model-select').value !== ''")
    return gp


def open_preferences(page) -> None:
    page.locator("#settings-gear-btn").click()
    expect(page.locator("#preferences-modal")).to_be_visible()


def save(page) -> None:
    page.locator("#preferences-save-btn").click()
    expect(page.locator("#preferences-modal")).to_be_hidden()


def stored(page, name: str, where: str = "localStorage"):
    return page.evaluate(f"{where}.getItem({json.dumps(name)})")


def test_both_keys_are_saved_and_masked(page, grader) -> None:
    open_preferences(page)
    page.locator("#openai-key-input").fill(OPENAI_KEY)
    page.locator("#anthropic-key-input").fill(f"  {CLAUDE_KEY}\n")
    save(page)
    page.reload()
    grader.wait_for_grade_view()
    open_preferences(page)

    assert stored(page, "openai_api_key") == OPENAI_KEY
    assert stored(page, "anthropic_api_key") == CLAUDE_KEY
    assert "***" in page.locator("#anthropic-key-input").input_value()
    page.locator("#anthropic-key-toggle").click()
    assert page.locator("#anthropic-key-textarea").input_value() == CLAUDE_KEY

    # Saving again without touching the fields keeps both.
    save(page)
    assert stored(page, "openai_api_key") == OPENAI_KEY
    assert stored(page, "anthropic_api_key") == CLAUDE_KEY


def test_hiding_a_key_keeps_what_was_typed(page, grader) -> None:
    open_preferences(page)
    page.locator("#anthropic-key-toggle").click()
    page.locator("#anthropic-key-textarea").fill(CLAUDE_KEY)
    page.locator("#anthropic-key-toggle").click()
    save(page)

    assert stored(page, "anthropic_api_key") == CLAUDE_KEY


def test_a_key_in_the_wrong_field_is_pointed_out(page, grader) -> None:
    open_preferences(page)
    page.locator("#openai-key-input").fill(CLAUDE_KEY)
    expect(page.locator("#openai-key-warning")).to_contain_text("Claude key")
    page.locator("#openai-key-input").fill(OPENAI_KEY)
    expect(page.locator("#openai-key-warning")).to_be_empty()
    page.locator("#anthropic-key-input").fill(OPENAI_KEY)
    expect(page.locator("#anthropic-key-warning")).to_contain_text("sk-ant-")


def test_the_menu_groups_models_by_provider(page, grader) -> None:
    groups = page.evaluate(
        """() => Object.fromEntries([...document.querySelectorAll('#model-select optgroup')]
                 .map(g => [g.label, [...g.children].map(o => o.value)]))"""
    )
    assert list(groups) == ["OpenAI", "Claude"]
    assert groups["Claude"] == ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"]
    assert all(m.startswith("gpt-") for m in groups["OpenAI"])


@pytest.mark.parametrize("tier", [None, "complex"])
def test_a_claude_key_alone_switches_the_defaults(page, live_server, tier) -> None:
    question = {"preferred_tier": tier, "preferred_model_resolved": OPENAI.get(tier)}
    gp = open_course(page, live_server, question)
    select = page.locator("#model-select")
    expect(select).to_have_value(OPENAI[tier or "simple"])

    open_preferences(page)
    page.locator("#anthropic-key-input").fill(CLAUDE_KEY)
    # Visible before saving.
    expect(page.locator("#preferred-provider-select")).to_have_value("anthropic")
    expect(select).to_have_value(CLAUDE[tier or "simple"])
    save(page)
    # Worked out from the keys, so not stored as a choice.
    assert stored(page, "preferredProvider") is None

    page.reload()
    gp.wait_for_grade_view()
    expect(select).to_have_value(CLAUDE[tier or "simple"])


def test_a_chosen_provider_outranks_the_keys(page, live_server) -> None:
    gp = open_course(page, live_server, {"preferred_tier": "complex",
                                         "preferred_model_resolved": OPENAI["complex"]})
    open_preferences(page)
    page.locator("#openai-key-input").fill(OPENAI_KEY)
    page.locator("#anthropic-key-input").fill(CLAUDE_KEY)
    expect(page.locator("#preferred-provider-select")).to_have_value("openai")
    page.locator("#preferred-provider-select").select_option("anthropic")
    save(page)
    page.reload()
    gp.wait_for_grade_view()

    expect(page.locator("#model-select")).to_have_value(CLAUDE["complex"])


def test_a_model_the_course_names_is_never_swapped(page, live_server) -> None:
    page.add_init_script("localStorage.setItem('preferredProvider', 'anthropic')")
    open_course(page, live_server, {"preferred_model_resolved": "gpt-5.6-terra"})

    expect(page.locator("#model-select")).to_have_value("gpt-5.6-terra")


def test_a_web_search_question_keeps_an_openai_default(page, live_server) -> None:
    page.add_init_script("localStorage.setItem('preferredProvider', 'anthropic')")
    open_course(page, live_server, {"preferred_tier": "complex", "tools": ["web_search"],
                                    "preferred_model_resolved": OPENAI["complex"]})

    expect(page.locator("#model-select")).to_have_value(OPENAI["complex"])


def test_opening_preferences_does_not_change_the_model(page, live_server) -> None:
    """It used to put back the last saved model over the course's choice."""
    page.add_init_script("sessionStorage.setItem('selectedModel', 'gpt-5.6-luna')")
    open_course(page, live_server, {"preferred_tier": "complex",
                                    "preferred_model_resolved": OPENAI["complex"]})
    open_preferences(page)

    expect(page.locator("#model-select")).to_have_value(OPENAI["complex"])


def test_cancel_undoes_everything(page, grader) -> None:
    open_preferences(page)
    page.locator("#anthropic-key-input").fill(CLAUDE_KEY)
    page.locator("#model-select").select_option("gpt-6-astra")
    page.locator("#preferences-cancel-btn").click()

    expect(page.locator("#model-select")).to_have_value(OPENAI["simple"])
    assert stored(page, "anthropic_api_key") is None
    assert stored(page, "selectedModel", "sessionStorage") is None
    open_preferences(page)
    assert page.locator("#anthropic-key-input").input_value() == ""


def test_a_picked_model_is_kept_when_the_provider_changes(page, grader) -> None:
    open_preferences(page)
    page.locator("#model-select").select_option("gpt-6-astra")
    page.locator("#anthropic-key-input").fill(CLAUDE_KEY)
    save(page)

    expect(page.locator("#model-select")).to_have_value("gpt-6-astra")
    assert stored(page, "selectedModel", "sessionStorage") == "gpt-6-astra"


def test_each_provider_is_sent_its_own_key(page, grader) -> None:
    open_preferences(page)
    page.locator("#openai-key-input").fill(OPENAI_KEY)
    page.locator("#anthropic-key-input").fill(CLAUDE_KEY)
    save(page)

    for model, key in [("claude-haiku-5-5", CLAUDE_KEY), ("gpt-5.6-luna", OPENAI_KEY)]:
        open_preferences(page)
        page.locator("#model-select").select_option(model)
        save(page)
        with page.expect_request("**/grade/jobs") as sent:
            grader.submit_answer("4")
        body = sent.value.post_data_json
        assert (body["model"], body["api_key"]) == (model, key)
        grader.wait_for_result()
        assert "Correct" in grader.get_feedback_text()


@pytest.mark.parametrize("model, name, site", [
    ("claude-haiku-5-5", "Claude", "platform.claude.com"),
    ("gpt-5.6-luna", "OpenAI", "platform.openai.com"),
])
def test_the_wizard_explains_the_missing_key(page, grader, model, name, site) -> None:
    open_preferences(page)
    page.locator("#model-select").select_option(model)
    save(page)
    grader.submit_answer("4")

    body = page.locator("#wizard-body")
    expect(page.locator("#api-key-wizard-modal")).to_be_visible(timeout=10_000)
    expect(body).to_contain_text(f"{name} API key")
    expect(body).not_to_contain_text("never")  # it is sent, just not kept
    page.locator("#wizard-next-btn").click()
    expect(body.locator("a")).to_have_attribute("href", re.compile(site))


def test_admin_preferences_hold_both_shared_keys(page, grader) -> None:
    def open_admin():
        page.evaluate("document.getElementById('admin-preferences-menu-item').click()")
        expect(page.locator("#admin-preferences-modal")).to_be_visible()

    before = page.evaluate(
        "fetch('/api/admin/preferences').then(r => r.json())")
    try:
        open_admin()
        note = page.locator("#admin-anthropic-no-key")
        expect(note).to_contain_text("No shared key")
        assert page.locator("#admin-token-period").input_value() == "unlimited"
        page.locator("#admin-anthropic-token").fill(CLAUDE_KEY)
        expect(note).to_be_empty()
        page.get_by_label("Claude Haiku 5.5").check()
        page.locator("#admin-preferences-save-btn").click()
        expect(page.locator("#admin-preferences-modal")).to_be_hidden()

        open_admin()
        assert page.locator("#admin-anthropic-token").input_value() == CLAUDE_KEY
        assert page.locator("#admin-openai-token").input_value() == ""
        assert page.get_by_label("Claude Haiku 5.5").is_checked()
        assert not page.get_by_label("Claude Opus 5.6").is_checked()
    finally:
        page.evaluate(
            """prefs => fetch('/api/admin/preferences', {method: 'POST',
                 headers: {'Content-Type': 'application/json'}, body: JSON.stringify(prefs)})""",
            before,
        )
