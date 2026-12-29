"""What a poll says while Claude grades, and who is told what it is thinking.

The real app, grader and SDK, against a local fake of Claude (fake_claude.py).
"""

import json
import sqlite3
import time

import pytest

from course_urls import course_path
from fake_claude import FakeClaude, grade_reply
from llmgrader.app import create_app
from llmgrader.services.grader import Grader

ADMIN, STUDENT = "admin@example.com", "student@example.com"
SECRET = "The reference solution says 42."
QUESTION = {
    "question_text": "Question",
    "solution": SECRET,
    "grading_notes": "Notes",
    "partial_credit": True,
    "parts": [{"part_label": "a", "points": 2}, {"part_label": "b", "points": 3}],
    "rubrics": {
        "setup": {"part": "a", "point_adjustment": 2, "display_text": "Setup", "condition": "c"},
        "final": {"part": "b", "point_adjustment": 3, "display_text": "Final", "condition": "c"},
    },
    "rubric_total": "sum_positive",
}


@pytest.fixture()
def claude(monkeypatch):
    fake = FakeClaude()
    fake.thinking = [SECRET]
    fake.text = json.dumps(grade_reply(point_parts=[2, 1]))
    fake.hold_at = '"final"'
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
    yield fake
    fake.close()


@pytest.fixture()
def app(tmp_path, monkeypatch, claude):
    def load(self):
        self.units = {"unit1": {"q1": QUESTION, "shown": {**QUESTION, "show_thinking": True}}}
        self.units_order = []

    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setenv("LLMGRADER_SECRET_KEY", "test-secret-key")
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "normal")
    monkeypatch.setenv("LLMGRADER_INITIAL_ADMIN_EMAIL", ADMIN)
    monkeypatch.setattr(Grader, "load_unit_pkg", load)
    app = create_app(scratch_dir=str(tmp_path / "scratch"), soln_pkg=None)
    app.config["TESTING"] = True
    return app


def client_for(app, email):
    client = app.test_client()
    if email:
        with client.session_transaction() as sess:
            sess["user_email"] = email
    return client


def start(client, part="all", qtag="q1", **extra) -> str:
    reply = client.post(course_path(client, "/grade/jobs"), json={
        "unit": "unit1", "qtag": qtag, "student_solution": "My answer", "part_label": part,
        "model": "claude-haiku-5-5", "api_key": "k", **extra})
    assert reply.status_code == 202, reply.get_json()
    return course_path(client, f"/grade/jobs/{reply.get_json()['job_id']}")


def poll_until(client, url, wanted, replies=None) -> dict:
    deadline = time.time() + 60   # the first call imports the SDK, slowly on a busy computer
    while time.time() < deadline:
        body = client.get(url).get_json()
        if replies is not None:
            replies.append(body)
        if wanted(body):
            return body
        time.sleep(0.01)
    raise AssertionError(f"last poll: {body}")


def is_done(body):
    return body["status"] == "done"


@pytest.mark.parametrize("email", [None, STUDENT])
def test_a_student_is_told_the_stage_and_never_the_thinking(app, claude, tmp_path, email):
    client = client_for(app, email)
    replies = []
    # Asking for it changes nothing: the server decides.
    url = start(client, show_thinking=True, include_thinking=True)

    body = poll_until(client, url, lambda b: b.get("progress", {}).get("item"), replies)
    assert body["progress"] == {"stage": "rubric", "item": 1, "items": 2}
    again = client.post(course_path(client, "/grade/jobs"), json={
        "unit": "unit1", "qtag": "q1", "student_solution": "x"})
    assert again.status_code == 409
    replies.append(again.get_json())
    claude.go.set()
    done = poll_until(client, url, is_done, replies)

    assert "progress" not in done
    assert "thinking" not in claude.requests[0][1], "it was not even asked for"
    for reply in replies:
        assert "thinking" not in reply and SECRET not in json.dumps(reply)


def test_an_admin_sees_the_thinking_and_nobody_else_can_read_it(app, claude, tmp_path):
    admin = client_for(app, ADMIN)
    url = start(admin)

    assert poll_until(admin, url, lambda b: b.get("thinking"))["thinking"] == SECRET
    for other in (None, STUDENT):
        assert SECRET not in client_for(app, other).get(url).get_data(as_text=True)
    claude.go.set()
    assert poll_until(admin, url, is_done)["thinking"] == SECRET
    assert SECRET not in client_for(app, STUDENT).get(url).get_data(as_text=True)


@pytest.mark.parametrize("email", [None, STUDENT])
def test_show_thinking_shows_a_student_their_own_job_only(app, claude, email):
    client = client_for(app, email)
    url = start(client, qtag="shown")

    assert poll_until(client, url, lambda b: b.get("thinking"))["thinking"] == SECRET
    # The same account in another browser is another session too.
    for other in (None, STUDENT, "other@example.com"):
        reply = client_for(app, other).get(url)
        assert reply.status_code == 200 and SECRET not in reply.get_data(as_text=True)
    assert client_for(app, ADMIN).get(url).get_json()["thinking"] == SECRET
    claude.go.set()
    assert poll_until(client, url, is_done)["thinking"] == SECRET


def test_the_page_is_told_which_questions_show_it(app):
    client = client_for(app, STUDENT)
    items = client.get(course_path(client, "/unit/unit1")).get_json()["items"]
    assert items["shown"]["show_thinking"] is True
    assert "show_thinking" not in items["q1"]


@pytest.mark.parametrize("email, qtag", [(ADMIN, "q1"), (STUDENT, "shown")])
def test_the_thinking_is_never_stored(app, claude, tmp_path, email, qtag):
    claude.thinking = ["ZEBRA_THOUGHT"]
    claude.go.set()
    client = client_for(app, email)
    done = poll_until(client, start(client, qtag=qtag), is_done)
    assert done["thinking"] == "ZEBRA_THOUGHT"

    conn = sqlite3.connect(app.registry.default_grader().storage.db_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM submissions").fetchone() == (1,)
    finally:
        conn.close()
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert files and not [p for p in files if b"ZEBRA_THOUGHT" in p.read_bytes()]


def test_items_are_counted_for_the_part_being_graded(app, claude):
    claude.hold_at = '"evidence"'
    client = client_for(app, STUDENT)
    url = start(client, part="a")
    body = poll_until(client, url, lambda b: b.get("progress", {}).get("item"))
    assert body["progress"] == {"stage": "rubric", "item": 1, "items": 1}


def test_a_poll_never_waits_for_the_model(app, claude):
    client = client_for(app, STUDENT)
    url = start(client)
    assert claude.holding.wait(timeout=5)
    started = time.monotonic()
    assert client.get(url).get_json()["status"] == "running"
    assert time.monotonic() - started < 1.0


def test_a_job_that_timed_out_takes_no_more_progress(app, claude, monkeypatch):
    from llmgrader.routes.api import APIController

    monkeypatch.setattr(APIController, "GRADE_JOB_TIMEOUT_GRACE_SECONDS", -19.0)
    admin = client_for(app, ADMIN)
    url = start(admin, timeout=20)
    before = poll_until(admin, url, lambda b: b["status"] == "timed_out")
    claude.go.set()
    time.sleep(0.3)
    assert admin.get(url).get_json() == before
