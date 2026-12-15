import sqlite3
import threading
import time
from pathlib import Path

import pytest

from course_urls import course_path

from llmgrader.app import create_app
from llmgrader.routes.api import APIController
from llmgrader.services.grader import Grader


@pytest.fixture()
def app_factory(tmp_path: Path, monkeypatch):
    storage_path = tmp_path / "storage"
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(storage_path))
    monkeypatch.setenv("LLMGRADER_SECRET_KEY", "test-secret-key")
    monkeypatch.setenv("LLMGRADER_GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("LLMGRADER_GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("LLMGRADER_GOOGLE_REDIRECT_URI", "http://localhost/auth/callback")

    def _create(**env):
        for key, value in env.items():
            if value is None:
                monkeypatch.delenv(key, raising=False)
            else:
                monkeypatch.setenv(key, value)
        app = create_app(scratch_dir=str(scratch), soln_pkg=None)
        app.config["TESTING"] = True
        return app

    return _create, storage_path / "db" / "llmgrader.db"


def _mock_google_login(monkeypatch, email: str):
    class _Resp:
        def __init__(self, payload):
            self._payload = payload
            self.ok = True

        def json(self):
            return self._payload

    monkeypatch.setattr(
        "llmgrader.routes.api.requests.post",
        lambda *args, **kwargs: _Resp({"access_token": "token-123"}),
    )
    monkeypatch.setattr(
        "llmgrader.routes.api.requests.get",
        lambda *args, **kwargs: _Resp(
            {
                "email": email,
                "email_verified": True,
                "sub": "google-sub-123",
                "name": "Test User",
                "picture": "https://example.com/pic.png",
            }
        ),
    )


def test_admin_route_requires_admin_role(app_factory):
    create, _ = app_factory
    app = create(LLMGRADER_AUTH_MODE="normal", LLMGRADER_INITIAL_ADMIN_EMAIL=None)

    with app.test_client() as client:
        resp = client.get("/admin")
        assert resp.status_code == 403


def test_mcp_usage_routes_require_admin_role(app_factory):
    """Usage counts are the instructor's, and trimming them is irreversible."""
    create, _ = app_factory
    app = create(LLMGRADER_AUTH_MODE="normal", LLMGRADER_INITIAL_ADMIN_EMAIL=None)

    with app.test_client() as client:
        assert client.post("/admin/dbviewer", json={
            "sql_query": "SELECT * FROM mcp_calls", "db": "mcp"}).status_code == 403
        assert client.get("/admin/dbviewer/schema?db=mcp").status_code == 403
        assert client.get("/admin/dbviewer/download?db=mcp").status_code == 403
        assert client.post("/admin/dbviewer/mcp/delete_before",
                           json={"before": "2030-01-01"}).status_code == 403


def test_dev_open_mode_allows_admin_routes_without_login(app_factory):
    create, _ = app_factory
    app = create(LLMGRADER_AUTH_MODE="dev-open", LLMGRADER_INITIAL_ADMIN_EMAIL=None)

    with app.test_client() as client:
        resp = client.get("/admin")
        assert resp.status_code == 200


def test_google_callback_persists_user_and_non_admin_role(app_factory, monkeypatch):
    create, db_path = app_factory
    app = create(LLMGRADER_AUTH_MODE="normal", LLMGRADER_INITIAL_ADMIN_EMAIL=None)
    _mock_google_login(monkeypatch, email="student@example.com")

    with app.test_client() as client:
        with client.session_transaction() as sess:
            sess["oauth_state"] = "state-1"

        callback = client.get("/auth/callback?state=state-1&code=abc", follow_redirects=False)
        assert callback.status_code == 302

        auth = client.get("/api/auth/session")
        payload = auth.get_json()
        assert payload["authenticated"] is True
        assert payload["is_admin"] is False
        assert payload["user"]["email"] == "student@example.com"

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT email, name FROM users WHERE email = ?",
            ("student@example.com",),
        ).fetchone()
    finally:
        conn.close()
    assert row == ("student@example.com", "Test User")


def test_admin_can_manage_admin_users(app_factory, monkeypatch):
    create, _ = app_factory
    app = create(
        LLMGRADER_AUTH_MODE="normal",
        LLMGRADER_INITIAL_ADMIN_EMAIL="admin@example.com",
    )
    _mock_google_login(monkeypatch, email="admin@example.com")

    with app.test_client() as client:
        with client.session_transaction() as sess:
            sess["oauth_state"] = "state-2"

        callback = client.get("/auth/callback?state=state-2&code=abc", follow_redirects=False)
        assert callback.status_code == 302

        add_resp = client.post("/api/admin/users", json={"email": "ta@example.com"})
        assert add_resp.status_code == 200

        list_resp = client.get("/api/admin/users")
        admins = list_resp.get_json()["admins"]
        emails = {item["email"] for item in admins}
        assert "admin@example.com" in emails
        assert "ta@example.com" in emails

        delete_resp = client.delete("/api/admin/users/ta@example.com")
        assert delete_resp.status_code == 200

        last_admin_delete = client.delete("/api/admin/users/admin@example.com")
        assert last_admin_delete.status_code == 400


def test_dbviewer_rejects_non_readonly_sql(app_factory):
    create, _ = app_factory
    app = create(LLMGRADER_AUTH_MODE="dev-open", LLMGRADER_INITIAL_ADMIN_EMAIL=None)

    with app.test_client() as client:
        blocked = client.post("/admin/dbviewer", json={"sql_query": "DROP TABLE submissions"})
        assert blocked.status_code == 200
        assert blocked.get_json()["error"] == "Only read-only SELECT queries are allowed"

        allowed = client.post(
            "/admin/dbviewer",
            json={"sql_query": "SELECT id FROM submissions LIMIT 1"},
        )
        assert allowed.status_code == 200
        assert allowed.get_json()["error"] is None


@pytest.mark.parametrize("signed_in_email", ["student@example.com", None])
def test_grade_route_passes_session_id(app_factory, monkeypatch, signed_in_email):
    create, _ = app_factory
    captured = {}

    def fake_load_unit_pkg(self):
        self.units = {
            "unit1": {
                "q1": {
                    "question_text": "Question",
                    "solution": "Solution",
                    "grading_notes": "Notes",
                }
            }
        }
        self.units_order = []

    def fake_grade(self, **kwargs):
        captured["session_id"] = kwargs.get("session_id")
        return {"result": "pass", "full_explanation": "ok", "feedback": "ok"}

    monkeypatch.setattr(Grader, "load_unit_pkg", fake_load_unit_pkg)
    monkeypatch.setattr(Grader, "grade", fake_grade)

    app = create(LLMGRADER_AUTH_MODE="normal", LLMGRADER_INITIAL_ADMIN_EMAIL=None)

    with app.test_client() as client:
        if signed_in_email is not None:
            with client.session_transaction() as sess:
                sess["user_email"] = signed_in_email
                sess["user_name"] = "Student"

        start_resp = client.post(
            course_path(client, "/grade/jobs"),
            json={
                "unit": "unit1",
                "qtag": "q1",
                "student_solution": "My answer",
                "provider": "openai",
                "api_key": "test-key",
            },
        )

        assert start_resp.status_code == 202
        job_id = start_resp.get_json()["job_id"]

        deadline = time.time() + 2.0
        final_payload = None
        while time.time() < deadline:
            status_resp = client.get(course_path(client, f"/grade/jobs/{job_id}"))
            assert status_resp.status_code == 200
            status_payload = status_resp.get_json()
            if status_payload["status"] == "done":
                final_payload = status_payload
                break
            time.sleep(0.01)

    assert final_payload is not None
    assert final_payload["result"] == "pass"
    sid = captured.get("session_id")
    assert sid is not None and len(sid) == 8 and sid.isalnum()


def test_grade_job_start_rejects_concurrent_runs(app_factory, monkeypatch):
    create, _ = app_factory
    release_first_job = threading.Event()
    first_job_started = threading.Event()

    def fake_load_unit_pkg(self):
        self.units = {
            "unit1": {
                "q1": {
                    "question_text": "Question",
                    "solution": "Solution",
                    "grading_notes": "Notes",
                }
            }
        }
        self.units_order = []

    def fake_grade(self, **kwargs):
        first_job_started.set()
        release_first_job.wait(timeout=2)
        return {"result": "pass", "full_explanation": "ok", "feedback": "ok"}

    monkeypatch.setattr(Grader, "load_unit_pkg", fake_load_unit_pkg)
    monkeypatch.setattr(Grader, "grade", fake_grade)

    app = create(LLMGRADER_AUTH_MODE="dev-open", LLMGRADER_INITIAL_ADMIN_EMAIL=None)

    with app.test_client() as client:
        first_resp = client.post(
            course_path(client, "/grade/jobs"),
            json={
                "unit": "unit1",
                "qtag": "q1",
                "student_solution": "My answer",
                "provider": "openai",
                "api_key": "test-key",
            },
        )
        assert first_resp.status_code == 202
        assert first_job_started.wait(timeout=1.0)

        second_resp = client.post(
            course_path(client, "/grade/jobs"),
            json={
                "unit": "unit1",
                "qtag": "q1",
                "student_solution": "My answer (retry)",
                "provider": "openai",
                "api_key": "test-key",
            },
        )
        assert second_resp.status_code == 409
        second_payload = second_resp.get_json()
        assert second_payload["status"] == "already_running"
        assert "already in progress" in second_payload["message"]

        release_first_job.set()


def test_grade_job_status_marks_stale_running_job_timed_out(app_factory, monkeypatch):
    create, _ = app_factory
    release_job = threading.Event()
    job_started = threading.Event()
    monkeypatch.setattr(APIController, "GRADE_JOB_TIMEOUT_GRACE_SECONDS", 0.0)

    def fake_load_unit_pkg(self):
        self.units = {
            "unit1": {
                "q1": {
                    "question_text": "Question",
                    "solution": "Solution",
                    "grading_notes": "Notes",
                }
            }
        }
        self.units_order = []

    def fake_grade(self, **kwargs):
        job_started.set()
        release_job.wait(timeout=2)
        return {"result": "pass", "full_explanation": "ok", "feedback": "ok"}

    monkeypatch.setattr(Grader, "load_unit_pkg", fake_load_unit_pkg)
    monkeypatch.setattr(Grader, "grade", fake_grade)

    app = create(LLMGRADER_AUTH_MODE="dev-open", LLMGRADER_INITIAL_ADMIN_EMAIL=None)

    with app.test_client() as client:
        start_resp = client.post(
            course_path(client, "/grade/jobs"),
            json={
                "unit": "unit1",
                "qtag": "q1",
                "student_solution": "My answer",
                "provider": "openai",
                "api_key": "test-key",
                "timeout": 1,
            },
        )
        assert start_resp.status_code == 202
        job_id = start_resp.get_json()["job_id"]
        assert job_started.wait(timeout=1.0)

        time.sleep(1.1)
        status_resp = client.get(course_path(client, f"/grade/jobs/{job_id}"))
        assert status_resp.status_code == 200
        status_payload = status_resp.get_json()
        assert status_payload["status"] == "timed_out"
        assert "timed out" in status_payload["error"]

        release_job.set()


def test_dev_open_mode_reports_admin_to_the_client(monkeypatch, app_factory):
    """The client must not disable what the server will serve.

    require_admin short-circuits on dev-open, so every /admin route is open in
    that mode.  Reporting is_admin false anyway left the front end holding the
    Admin menu aria-disabled -- and a dialog reachable only through that menu
    unusable -- in the one mode that exists for working without OAuth.
    """
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "dev-open")
    create, _db_path = app_factory
    client = create().test_client()

    status = client.get("/api/auth/session").get_json()

    assert status["auth_mode"] == "dev-open"
    assert status["is_admin"] is True
    # Nobody is signed in: dev-open grants the capability, not an identity.
    assert status["authenticated"] is False
    assert status["user"] is None
