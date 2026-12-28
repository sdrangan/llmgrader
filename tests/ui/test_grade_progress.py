"""The question page while a job runs: the stage for all, the thinking for an admin.

The polls are canned; tests/services/test_grade_progress.py covers the server,
which is what decides who gets a ``thinking`` field at all.
"""

import pytest
from playwright.sync_api import expect

WAIT = 8_000
THOUGHT = "Compare with <b>42</b>."


@pytest.fixture()
def job(grader_page):
    """The page, and the reply its next polls get."""
    page = grader_page._page
    reply = {"status": "running"}
    page.route("**/grade/jobs", lambda r: r.fulfill(status=202, json={"job_id": "j"}))
    page.route("**/grade/jobs/j", lambda r: r.fulfill(json=reply))
    return grader_page, page, reply


def test_a_student_sees_each_stage_and_no_thinking(job):
    gp, page, reply = job
    status = page.locator("#grade-live-status")
    gp.submit_answer("4")
    expect(status).to_contain_text("Thinking...", timeout=WAIT)
    for progress, words in [
        ({"stage": "files"}, "Reading your files..."),
        ({"stage": "explanation"}, "Writing the explanation..."),
        ({"stage": "feedback"}, "Writing the feedback..."),
        ({"stage": "rubric", "item": 2, "items": 5}, "Checking rubric item 2 of 5..."),
    ]:
        reply["progress"] = progress
        expect(status).to_contain_text(words, timeout=WAIT)
        expect(status).to_contain_text("s elapsed")
    expect(page.locator("#grade-thinking")).to_be_hidden()

    reply.clear()
    reply.update(status="done", result="pass", points=1, max_points=1, feedback="Well done.")
    expect(page.locator("#feedback-box")).to_contain_text("Well done.", timeout=WAIT)
    expect(page.locator("#grade-thinking")).to_be_hidden()


def test_an_admin_sees_the_thinking_as_text_and_it_is_not_saved(job):
    gp, page, reply = job
    reply["thinking"] = THOUGHT
    gp.submit_answer("4")
    expect(page.locator("#grade-thinking-text")).to_have_text(THOUGHT, timeout=WAIT)
    expect(page.locator("#grade-thinking")).to_be_visible()

    # It stays to be read after the grade, and goes when the next job starts.
    reply.update(status="done", result="pass", points=1, max_points=1, feedback="Well done.")
    expect(page.locator("#feedback-box")).to_contain_text("Well done.", timeout=WAIT)
    expect(page.locator("#grade-thinking-text")).to_have_text(THOUGHT)
    assert "Compare with" not in page.evaluate("JSON.stringify({...localStorage, ...sessionStorage})")

    del reply["thinking"]
    gp.submit_answer("5")
    expect(page.locator("#grade-thinking")).to_be_hidden(timeout=WAIT)
