"""The question page while a job runs: the stage for all, the thinking for whom the server sends it.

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
    text = page.locator("#grade-thinking-text")
    expect(text).to_have_text(THOUGHT, timeout=WAIT)
    # In the feedback panel, in place of the last feedback.
    expect(text).to_be_visible()
    expect(page.locator("#feedback-box")).to_be_hidden()
    expect(page.locator("#grade-thinking summary")).to_have_text("Claude's thinking (only admins see this)")

    # It stays to be read after the grade, closed, and goes when the next job starts.
    reply.update(status="done", result="pass", points=1, max_points=1, feedback="Well done.")
    expect(page.locator("#feedback-box")).to_contain_text("Well done.", timeout=WAIT)
    expect(page.locator("#feedback-box")).to_be_visible()
    expect(text).to_have_text(THOUGHT)
    expect(text).to_be_hidden()
    page.locator("#grade-thinking summary").click()
    expect(text).to_be_visible()
    assert "Compare with" not in page.evaluate("JSON.stringify({...localStorage, ...sessionStorage})")

    del reply["thinking"]
    gp.submit_answer("5")
    expect(page.locator("#grade-thinking")).to_be_hidden(timeout=WAIT)


def test_a_question_that_shows_it_to_students_does_not_say_admins_only(job):
    gp, page, reply = job
    page.evaluate("currentUnitItems[document.getElementById('question-number').value].show_thinking = true")
    reply["thinking"] = THOUGHT
    gp.submit_answer("4")
    label = page.locator("#grade-thinking summary")
    expect(label).to_have_text("Claude's thinking", timeout=WAIT)
    reply.update(status="done", result="pass", points=1, max_points=1, feedback="Well done.")
    expect(label).to_have_text("Show thinking", timeout=WAIT)


def test_the_last_feedback_comes_back_if_grading_fails(job):
    gp, page, reply = job
    page.on("dialog", lambda d: d.accept())
    reply["thinking"] = THOUGHT
    gp.submit_answer("4")
    expect(page.locator("#feedback-box")).to_be_hidden(timeout=WAIT)
    reply.update(status="error", error="Broken.")
    expect(page.locator("#feedback-box")).to_be_visible(timeout=WAIT)
    expect(page.locator("#grade-thinking-text")).to_be_hidden()


def test_a_phone_shows_it_in_the_feedback_tab(job):
    gp, page, reply = job
    page.set_viewport_size({"width": 375, "height": 812})
    page.reload()
    page.locator('.mobile-tabs button[data-panel="solution"]').click(timeout=WAIT)
    reply["thinking"] = THOUGHT
    gp.submit_answer("4")
    page.locator('.mobile-tabs button[data-panel="feedback"]').click()
    expect(page.locator("#mobile-feedback #grade-thinking-text")).to_be_visible(timeout=WAIT)
    expect(page.locator("#mobile-feedback-box")).to_be_hidden()
    reply.update(status="done", result="pass", points=1, max_points=1, feedback="Well done.")
    expect(page.locator("#mobile-feedback-box")).to_contain_text("Well done.", timeout=WAIT)
    expect(page.locator("#grade-thinking-text")).to_be_hidden()


@pytest.mark.parametrize("size", [(1400, 1000), (1280, 640), (375, 812)])
@pytest.mark.parametrize("dragged", [False, True])
def test_nothing_is_drawn_over_the_answer(job, size, dragged):
    """A long question squeezed the answer box until it covered what is below it."""
    gp, page, reply = job
    page.set_viewport_size({"width": size[0], "height": size[1]})
    gp.wait_for_grade_view()
    page.evaluate("""() => { for (const id of ["question-text", "mobile-question-text"])
        document.getElementById(id).innerHTML = "<p>A long question.</p>".repeat(60); }""")
    divider = page.locator("#grade-view .divider")
    if dragged:
        if not divider.is_visible():
            pytest.skip("a phone has no divider")
        box = divider.bounding_box()
        page.mouse.move(box["x"] + 20, box["y"] + 2)
        page.mouse.down()
        page.mouse.move(box["x"] + 20, size[1] - 140, steps=4)
        page.mouse.up()
    gp.submit_answer("4")
    expect(page.locator("#grade-live-status")).to_contain_text("s elapsed", timeout=WAIT)

    boxes = [page.locator(s).bounding_box() for s in
             ("#student-solution", "#grade-button", "#grade-live-status")]
    for above, below in zip(boxes, boxes[1:]):
        assert above["y"] + above["height"] <= below["y"] + 1, boxes
    assert boxes[0]["height"] >= 80
    if not dragged:
        panel = "#mobile-solution" if size[0] < 768 else "#grade-solution-panel"
        outer = page.locator(panel).bounding_box()
        assert boxes[-1]["y"] + boxes[-1]["height"] <= outer["y"] + outer["height"] + 1
