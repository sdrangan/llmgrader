"""A lab on the question page: the file list, the link field, and missing files.

The unit's reply is given a <submission> here, and the grading job's replies are
canned; tests/services/test_labs.py covers the server.
"""

import json

import pytest
from playwright.sync_api import expect

WAIT = 8_000
LINK = "https://github.com/ada/work/tree/main/labs/kde"
SUBMISSION = {"sources": ["github"], "files": [
    {"id": "code", "path": "lab.py", "alt": "lab.ipynb", "description": "The <b>code</b>"},
    {"id": "plot", "path": "plots/p.png", "alt": "", "description": "The plot"}]}

CHECKS = {"src": "checks.py", "function": "points", "part": "points", "hash": "sha256:0",
          "items": [{"id": "n", "description": "There are <b>500</b> points"}]}


@pytest.fixture()
def lab(page, live_server):
    """The grade view with every question a lab, and the grading requests it sends."""
    from pages.grader_page import GraderPage
    sent = []

    def unit(route):
        body = route.fetch().json()
        for question in body["items"].values():
            question["submission"] = SUBMISSION
            question["checks"] = CHECKS
        route.fulfill(json=body)

    def start(route):
        sent.append(json.loads(route.request.post_data))
        route.fulfill(status=202, json={"job_id": "missing" if not sent[-1]["allow_missing"] else "done"})

    page.route("**/unit/*", unit)
    page.route("**/grade/jobs", start)
    page.route("**/grade/jobs/missing", lambda r: r.fulfill(json={
        "status": "incomplete", "file_problems": ["plots/p.png was not found"]}))
    page.route("**/grade/jobs/done", lambda r: r.fulfill(json={
        "status": "done", "result": "partial", "points": 1, "max_points": 2, "feedback": "Graded without it."}))
    gp = GraderPage(page)
    gp.navigate(live_server)
    gp.set_api_key("test-key-ui")
    gp.wait_for_questions_loaded()
    expect(page.locator("#question-text .lab-files")).to_be_visible(timeout=WAIT)
    return gp, page, sent


def test_the_page_lists_the_files_and_asks_for_a_link(lab):
    _, page, _ = lab
    files = page.locator("#question-text .lab-files ul").first.locator("li")
    expect(files).to_have_text(["lab.py or lab.ipynb: The <b>code</b>", "plots/p.png: The plot"])
    box = page.locator("#question-text .lab-files")
    expect(box).to_contain_text("There are <b>500</b> points")
    expect(box).to_contain_text("results_final/points.json")
    expect(page.locator("#solution-attach-btn")).to_be_hidden()
    assert "github.com" in page.locator("#student-solution").get_attribute("placeholder")


@pytest.mark.parametrize("go_on", [False, True])
def test_missing_files_are_shown_before_grading(lab, go_on):
    gp, page, sent = lab
    asked = []

    def answer(dialog):
        asked.append(dialog.message)
        dialog.accept() if go_on else dialog.dismiss()

    page.on("dialog", answer)
    gp.submit_answer(LINK)
    if go_on:
        expect(page.locator("#feedback-box")).to_contain_text("Graded without it.", timeout=WAIT)
    else:
        expect(page.locator("#grade-live-status")).to_contain_text("Not graded", timeout=WAIT)
    expect(page.locator("#grade-button")).to_be_enabled(timeout=WAIT)
    assert len(asked) == 1 and "plots/p.png was not found" in asked[0]
    assert [s["allow_missing"] for s in sent] == ([False, True] if go_on else [False])
    assert sent[0]["student_solution"] == LINK


def test_the_page_says_which_part_a_file_and_a_check_are_for(lab, monkeypatch):
    _, page, _ = lab
    monkeypatch.setitem(SUBMISSION["files"][1], "parts", ["1", "2"])
    monkeypatch.setitem(CHECKS["items"][0], "part", "1")
    page.reload()
    box = page.locator("#question-text .lab-files")
    expect(box).to_contain_text("plots/p.png: The plot (parts 1, 2)", timeout=WAIT)
    expect(box).to_contain_text("points (part 1)")
    expect(box).not_to_contain_text("code</b> (part")
