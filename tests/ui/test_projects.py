"""A project in a private repository, from the answer box to the feedback.

The page, the portal and OpenAI's SDK are real.  GitHub and the model are local fakes.
"""

import json
import sys
from pathlib import Path

import openai
import pytest
from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services"))

from fake_openai import FakeOpenAI  # noqa: E402
from fake_github import TOKEN, hub  # noqa: E402, F401

WAIT = 8_000
ANSWER = "My project is at https://github.com/Ada/work. Look in sim/ first."
REPLY = json.dumps({"full_explanation": "why", "feedback": "good", "points": 1, "result": "pass"})


@pytest.fixture()
def model(live_server, monkeypatch):
    fake = FakeOpenAI(REPLY)
    monkeypatch.setattr("llmgrader.services.grader.OpenAI", openai.OpenAI)
    monkeypatch.setenv("OPENAI_BASE_URL", fake.url)
    yield fake
    fake.close()


@pytest.fixture()
def view(page, live_server, model, hub):  # noqa: F811
    """The page of a question that is a project."""
    import gc
    from llmgrader.services.course_registry import CourseRegistry
    from pages.grader_page import GraderPage
    registry = [o for o in gc.get_objects() if type(o) is CourseRegistry][-1]
    questions = [q for unit in registry.grader_for("ui_test_course").units.values() for q in unit.values()]
    before = [q.get("tools") for q in questions]
    for q in questions:
        q["tools"] = ["repository"]
    gp = GraderPage(page)
    gp.navigate(live_server)
    gp.set_api_key("test-key-ui")
    gp.wait_for_questions_loaded()
    yield gp, page
    for q, tools in zip(questions, before):
        q["tools"] = tools


def save(page, *repositories):
    page.evaluate("list => localStorage.setItem('github_tokens', JSON.stringify(list))",
                  [{"repository": r, "token": TOKEN} for r in repositories])


def sent(page):
    got = []
    page.on("request", lambda r: got.append(r.post_data_json) if r.url.endswith("/grade/jobs") else None)
    return got


def test_a_private_project_from_the_answer_to_the_feedback(view, model):
    gp, page = view
    requests = sent(page)
    page.on("dialog", lambda d: d.accept())
    model.delay = 1.5
    model.tool_rounds = [[("read_file", {"path": "README.md"})], [("list_files", {"folder": "sim"})]]
    expect(gp.student_solution).to_be_visible()
    gp.student_solution.fill(ANSWER)

    # Without a token, the message says where to add one, and no model is asked.
    gp.grade_button.click()
    expect(gp.grade_live_status).to_contain_text("is private, or does not exist", timeout=WAIT)
    assert not model.requests and "github_token" not in requests[0]

    page.locator("#file-submission").get_by_role("button", name="Private repositories…").click()
    page.locator("#github-token-add").click()
    page.locator(".github-token-repository").fill("ada/work")
    page.locator(".github-token-value").fill(TOKEN)
    page.locator("#preferences-save-btn").click()
    expect(page.locator("#preferences-modal")).to_be_hidden()

    gp.grade_button.click()
    expect(gp.grade_live_status).to_contain_text("Reading your repository, 1 file so far", timeout=WAIT)
    expect(gp.feedback_box).to_contain_text("README.md", timeout=WAIT)
    assert requests[1]["github_token"] == {"repository": "ada/work", "token": TOKEN}
    assert len(model.requests) == 3 and TOKEN not in json.dumps(model.requests)
    assert TOKEN not in page.evaluate("JSON.stringify(Object.entries(localStorage).filter(([k]) => k !== 'github_tokens'))")


def test_only_the_token_of_the_repository_in_the_answer_is_sent(view):
    """The page and the server have to read an answer alike."""
    from llmgrader.services.lab_submission import SubmissionError
    from llmgrader.services.repository import find_link
    _, page = view
    save(page, "ada/work", "ada/work-soln", "bob/x")
    for text in [
        ANSWER, "github.com/ada/work", "See [it](https://github.com/ada/work/tree/main/a%20b), please.",
        "**https://www.github.com/ADA/Work.git**", "https://github.com/ada/work-soln/blob/main/x.md#top",
        "github.com/ada/work and github.com/ada/work/issues/3", "github.com/ada/work and github.com/bob/x",
        "We used github.com/bob/x\n- **Repository:** github.com/ada/work", "github.com/ada", "ada/work", "",
        "https://notgithub.com/ada/work", "https://evil.com/github.com/ada/work", "me@github.com/ada/work",
        "https://github.com/ada/wor", "https://github.com/settings/tokens github.com/ada/work",
        "Repository: none\ngithub.com/bob/x?tab=readme",
    ]:
        entry = page.evaluate("text => GithubTokens.inAnswer(text)", text)
        try:
            link = find_link(text)
            server = f"{link.owner}/{link.repo}".lower()
        except SubmissionError:
            server = None
        expected = server if server in ("ada/work", "ada/work-soln", "bob/x") else None
        assert (entry and entry["repository"]) == expected, text


def test_a_typed_question_never_sends_a_token(view):
    gp, page = view
    save(page, "ada/work")
    requests = sent(page)
    page.evaluate("Object.values(currentUnitItems).forEach(q => { q.tools = []; })")
    page.on("dialog", lambda d: d.accept())
    gp.student_solution.fill(ANSWER)
    gp.grade_button.click()
    page.wait_for_timeout(1000)
    assert len(requests) == 1 and "github_token" not in requests[0]
