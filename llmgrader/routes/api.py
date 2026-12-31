print("LOADING api.py FROM:", __file__)

import os
import json
import secrets
import re
import threading
import time
import uuid
from functools import wraps
from urllib.parse import urlencode, urlsplit
from flask import Blueprint, request, jsonify, g, has_request_context
from flask import render_template, session, Response, send_from_directory, redirect, url_for
import sqlite3
import csv
import io
from datetime import datetime, timezone
import requests
from werkzeug.exceptions import RequestEntityTooLarge

import shutil
from pathlib import Path

from llmgrader.services.course_registry import CoursePackageError, ID_SOURCE_FALLBACK
from llmgrader.services import repository_tools
from llmgrader.services.grader import GRADE_STAGES, preferred_model_for
from llmgrader.services.repository import TOKEN_IN_TEXT, find_link, has_token, open_repository
from llmgrader.services.mcp_usage import McpUsageStore, usage_db_path
from llmgrader.services.lab_documents import for_part
from llmgrader.services.lab_rules import GITHUB, PRIVATE_GITHUB, MAX_TOTAL_BYTES, SOURCES, UPLOADS, RuleError, parse_link
from llmgrader.services import lab_submission, submission_results
from llmgrader.services.pkg_assets import is_servable
from llmgrader.services.prompt import rubric_hidden
from llmgrader.services.signing import private_key_from_env
from llmgrader.services.question_refs import QuestionRefError, QuestionRefs
from llmgrader.services.package_archive import MAX_ARCHIVE_BYTES
from llmgrader.services.package_info import content_sha256, read_package_info
from llmgrader.services.upload_tokens import UploadTokens, last_load, record_load, token_matches
from llmgrader.services.models import (
    DEFAULT_MODEL_COMPLEX,
    DEFAULT_MODEL_SIMPLE,
    DEFAULT_MODEL_STANDARD,
    DEFAULT_PROVIDER,
    PROVIDER_KEYS,
    is_supported,
    migrate_allowed_models,
    preferred_tier,
    provider_for,
    sorted_specs,
    tier_defaults,
)


def get_default_admin_prefs():
    return {
        **{key.pref: "" for key in PROVIDER_KEYS.values()},
        # None means "never configured", which migrate_allowed_models seeds
        # from the registry. [] here would read as a deliberate "community key
        # disabled" and leave a fresh install with no usable model.
        "allowedModels": None,
        "tokenLimit": {
            "limit": 0,
            "period": "unlimited"
        }
    }


def safe_next_path(target: str | None) -> str:
    """Where to go after sign-in: *target* if it is a path on this portal,
    else "/".

    It arrives in a link, so anyone can write one.  A browser reads "//host",
    "/\\host" and either with a tab or newline inside as another site, and a
    sign-in that ends there is a phishing page's best friend.
    """
    target = target or ""
    if (not target.startswith("/") or target.startswith("//") or "\\" in target
            or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in target)):
        return "/"
    parts = urlsplit(target)
    return "/" if parts.scheme or parts.netloc else target


def portal_origin() -> str:
    """This portal's public address, for a link used on another site.

    LLMGRADER_PUBLIC_URL if set.  Otherwise from the request, where a hosting
    proxy such as Render's says in X-Forwarded-Proto that the visitor used
    https; the request itself arrives here as http.
    """
    override = os.environ.get("LLMGRADER_PUBLIC_URL", "").rstrip("/")
    if override:
        return override
    scheme = (request.headers.get("X-Forwarded-Proto") or request.scheme).split(",")[0].strip()
    return f"{scheme}://{request.host}"


# Read by other sites' pages, cached, and the same for everyone.  So it must
# not start or touch a visitor's session: a Set-Cookie on a cached response
# would hand one visitor's session to the next.
SESSIONLESS_ENDPOINTS = {"course.public_question"}
PUBLIC_QUESTION_MAX_AGE_S = 300

#: The grades of one unit, sent back to make a submission. They are text.
MAX_SUBMISSION_BYTES = 5_000_000


#: An upload's files, and room for the form around them and what the checks found.
MAX_UPLOAD_BYTES = MAX_TOTAL_BYTES + 2_000_000
#: Tests of a GitHub token that may run at once.
MAX_TOKEN_TESTS = 10


def header_key(provider: str) -> str | None:
    """The student's key for *provider* from a header of this request, or None.

    Never put one in a message, a log or a file, as with a key in the body.
    """
    return request.headers.get(PROVIDER_KEYS[provider].header, "").strip() or None


def read_grade_request() -> tuple[dict, dict[str, bytes] | None]:
    """``(fields, files)`` of a request to grade.  *files* is None unless it is an upload.

    An upload is a form: ``payload`` has the fields as JSON, with the ``paths`` of
    the files in the order that they are sent.  A path is not taken from a file's
    own name, which browsers and servers clean up in different ways.
    """
    if request.mimetype != "multipart/form-data":
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}, None
    request.max_content_length = MAX_UPLOAD_BYTES
    try:
        data = json.loads(request.form.get("payload", ""))
        paths, files = data["paths"], request.files.getlist("file")
        if not isinstance(paths, list) or len(paths) != len(files):
            raise ValueError("a path for each file")
    except (ValueError, KeyError, TypeError) as exc:
        raise lab_submission.SubmissionError("The upload cannot be read. Nothing was graded.") from exc
    # Checked before anything is read, so that a path is always a string.
    if not all(isinstance(path, str) for path in paths) or len(set(paths)) != len(paths):
        raise lab_submission.SubmissionError("The upload has the same file twice. Nothing was graded.")
    return data, {path: file.read() for path, file in zip(paths, files)}


class APIController:
    GRADE_JOB_TIMEOUT_GRACE_SECONDS = 15.0
    GRADE_JOB_RETENTION_SECONDS = 3600.0
    ACTIVE_GRADE_JOB_STATES = {"queued", "running"}

    # A request with no session cookie cannot be told apart from any other, so
    # those share a single slot -- the conservative choice.  In practice
    # unreachable: ensure_session_id is a before_request on every blueprint
    # that owns a /grade route.
    ANONYMOUS_SESSION_KEY = "__no_session__"

    def __init__(self, registry):
        """
        Parameters
        ----------
        registry: CourseRegistry
            The courses this portal serves.  The controller holds the registry
            rather than a single Grader because which course a request is for
            comes from its URL (plans/multicourse.md, decision 5).
        """
        self.registry = registry
        self.grade_job_lock = threading.Lock()
        self.grade_jobs = {}
        # session key -> job_id of that session's in-flight grading job.
        #
        # This was a single active_grade_job_id for the whole app instance, so
        # one student grading blocked every other student with a 409.  That was
        # already tight for one course and is the binding constraint once a
        # portal serves several (plans/multicourse.md, phase 4).  One slot per
        # session keeps the property that actually matters -- a student cannot
        # start two jobs at once, so a double-click or an impatient retry does
        # not pay for two gradings -- and drops the one that never did.
        self.active_job_by_session = {}
        # Tests of a GitHub token: {id: (when, state, message)}, and never the token.
        self.token_tests = {}

    @classmethod
    def grade_job_session_key(cls, session_id) -> str:
        return session_id or cls.ANONYMOUS_SESSION_KEY

    def release_active_job_locked(self, job: dict) -> None:
        """Free the slot *job* holds for its session, if it still holds it.

        Guarded on the job id because a session whose job timed out may already
        have started another one; releasing then would hand that session a
        second concurrent slot.
        """
        key = self.grade_job_session_key(job.get("session_id"))
        if self.active_job_by_session.get(key) == job["job_id"]:
            del self.active_job_by_session[key]

    def active_job_ids_locked(self) -> set:
        return set(self.active_job_by_session.values())

    @property
    def grader(self):
        """The Grader for the course this request is for.

        Bound by course_bp.before_request from the ``/c/<course_id>/`` path
        segment, which is the only authority on which course a request means.
        Off a course route -- the admin pages, analytics, OAuth -- there is no
        course in the URL and this falls back to the registry default; those
        routes use the grader only to reach portal-wide storage (the database,
        the admin preferences file, the image store), which every course
        shares.

        The exception is /admin/upload, which does load a package into this
        course.  With one registered course that is the same thing; targeting
        an admin-chosen course is phase 6.
        """
        bound = getattr(g, "grader", None) if has_request_context() else None
        return bound if bound is not None else self.registry.default_grader()

    @property
    def course_id(self) -> str | None:
        """The course id from the request path, or the registry default."""
        bound = getattr(g, "course_id", None) if has_request_context() else None
        return bound if bound is not None else self.registry.default_course_id

    def remembered_course_id(self) -> str | None:
        """Which course to send a bare / to.

        session["course_id"] is a *memory* of the last course this browser
        visited, used for this redirect and nothing else.  It is never
        consulted to decide what a request means -- that always comes from the
        path -- so a stale or tampered value can only land someone on a course
        listing page, never grade them against the wrong course.
        """
        remembered = session.get("course_id")
        if remembered and self.registry.get(remembered) is not None:
            return remembered
        return self.registry.default_course_id

    @staticmethod
    def normalize_email(email: str | None) -> str:
        return (email or "").strip().lower()

    @staticmethod
    def utc_now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def banner_context(self) -> dict:
        """Banner title/instructors for the loaded course package.

        Falls back to the built-in title when no package is loaded yet, so a
        fresh install still renders a sensible banner.

        ``course_id`` rides along so index.html can hand the served course's id
        to the front end without a second round trip; the Analytics view needs
        it synchronously to build its default query.  It is not a course
        *list* -- the picker in phase 5 builds its own payload from the
        registry rather than stretching this helper.
        """
        course = getattr(self.grader, "course_info", None) or {}
        return {
            "title": (course.get("title") or "").strip() or "LLM Grader",
            "instructors": (course.get("instructors") or "").strip(),
            "course_id": (getattr(self.grader, "course_id", None) or "").strip(),
            # Whether this is the course a single-course portal was serving.
            # The pre-namespacing localStorage key can only hold work for that
            # course, so only that course may adopt it -- see
            # migrateLegacyStorage in static/js/app.js.
            "is_default_course": (
                (getattr(self.grader, "course_id", None) or "")
                == (self.registry.default_course_id or "")
            ),
        }

    def auth_mode(self) -> str:
        return (os.environ.get("LLMGRADER_AUTH_MODE") or "normal").strip().lower()

    def is_dev_open_mode(self) -> bool:
        return self.auth_mode() == "dev-open"

    def ensure_auth_tables(self) -> None:
        conn = sqlite3.connect(self.grader.db_path)
        try:
            cur = conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    email TEXT PRIMARY KEY,
                    google_sub TEXT,
                    name TEXT,
                    picture_url TEXT,
                    created_at TEXT NOT NULL,
                    last_login_at TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS admin_users (
                    email TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    created_by TEXT
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

        self.bootstrap_initial_admin()

    def bootstrap_initial_admin(self) -> None:
        initial_admin_email = self.normalize_email(
            os.environ.get("LLMGRADER_INITIAL_ADMIN_EMAIL")
        )
        if not initial_admin_email:
            return

        conn = sqlite3.connect(self.grader.db_path)
        try:
            conn.execute(
                """
                INSERT OR IGNORE INTO admin_users (email, created_at, created_by)
                VALUES (?, ?, ?)
                """,
                (initial_admin_email, self.utc_now(), "bootstrap"),
            )
            conn.commit()
        finally:
            conn.close()

    def is_admin_email(self, email: str | None) -> bool:
        if self.is_dev_open_mode():
            return True

        normalized = self.normalize_email(email)
        if not normalized:
            return False

        conn = sqlite3.connect(self.grader.db_path)
        try:
            row = conn.execute(
                "SELECT 1 FROM admin_users WHERE email = ?",
                (normalized,),
            ).fetchone()
            return bool(row)
        finally:
            conn.close()

    def current_user(self) -> dict | None:
        email = self.normalize_email(session.get("user_email"))
        if not email:
            return None
        return {
            "email": email,
            "name": session.get("user_name"),
            "picture": session.get("user_picture"),
            "is_admin": self.is_admin_email(email),
        }

    def oauth_config(self) -> dict | None:
        client_id = (os.environ.get("LLMGRADER_GOOGLE_CLIENT_ID") or "").strip()
        client_secret = (os.environ.get("LLMGRADER_GOOGLE_CLIENT_SECRET") or "").strip()
        if not client_id or not client_secret:
            return None
        return {"client_id": client_id, "client_secret": client_secret}

    def oauth_redirect_uri(self) -> str:
        configured = (os.environ.get("LLMGRADER_GOOGLE_REDIRECT_URI") or "").strip()
        if configured:
            return configured
        return url_for("google_auth_callback", _external=True)

    def upsert_user(self, email: str, google_sub: str, name: str, picture_url: str | None) -> None:
        now = self.utc_now()
        conn = sqlite3.connect(self.grader.db_path)
        try:
            conn.execute(
                """
                INSERT INTO users (email, google_sub, name, picture_url, created_at, last_login_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(email) DO UPDATE SET
                    google_sub=excluded.google_sub,
                    name=excluded.name,
                    picture_url=excluded.picture_url,
                    last_login_at=excluded.last_login_at
                """,
                (email, google_sub, name, picture_url, now, now),
            )
            conn.commit()
        finally:
            conn.close()

    def get_auth_status(self) -> dict:
        user = self.current_user()
        oauth_ready = self.oauth_config() is not None
        # dev-open means "no auth": require_admin lets every /admin route
        # through regardless of who is asking.  Reporting is_admin false here
        # anyway left the client disabling menu items the server would have
        # served -- so the Admin menu, and everything only reachable through
        # it, was unusable in the one mode meant for working without OAuth.
        return {
            "authenticated": user is not None,
            "is_admin": self.is_admin_request(),
            "user": {
                "email": user.get("email"),
                "name": user.get("name"),
                "picture": user.get("picture"),
            } if user else None,
            "auth_mode": self.auth_mode(),
            "oauth_enabled": oauth_ready,
        }

    # (table, column) pairs left out of the Analytics column reference.
    # submissions.user_email is a dead column from an older schema: it is
    # scrubbed to NULL by Grader.temp_modify_db and never written again, so
    # listing it would imply we still hold student emails.
    SCHEMA_HIDDEN_COLUMNS = {
        ("submissions", "user_email"),
    }

    # The databases the Analytics view can query, by the name its `db`
    # parameter uses (plans/mcp_usage.md, decision 8).  Nothing else is
    # accepted: an unknown value is refused, never mapped to a default.
    ANALYTICS_DATABASES = ("grade", "mcp")

    def analytics_db_path(self, db: str | None) -> str | None:
        """The file behind an Analytics `db` value; None when it names none.

        Absent means `grade`, so every caller from before the MCP database
        keeps working unchanged.
        """
        db = "grade" if db in (None, "") else db
        if db == "grade":
            return self.grader.db_path
        if db == "mcp":
            path = usage_db_path(self.registry.storage.get_storage_path())
            if not os.path.exists(path):
                # A portal with the MCP off, or not yet called, still gets an
                # empty table to look at rather than a missing-file error.
                McpUsageStore(path)
            return path
        return None

    @staticmethod
    def connect_analytics_db(path: str) -> sqlite3.Connection:
        """Open *path* read-only: a second guard behind is_safe_analytics_sql."""
        return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)

    @staticmethod
    def is_safe_analytics_sql(sql_query: str) -> bool:
        sql = (sql_query or "").strip()
        if not sql:
            return False

        if ";" in sql.rstrip(";"):
            return False

        lowered = sql.lower()
        if not lowered.startswith("select") and not lowered.startswith("with"):
            return False

        forbidden = re.compile(
            r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|vacuum|reindex|pragma|begin|commit|rollback)\b"
        )
        return forbidden.search(lowered) is None

    @staticmethod
    def sanitize_filename_component(value: str) -> str:
        return re.sub(r"[^A-Za-z0-9_.-]", "_", value or "")

    @staticmethod
    def parse_timeout_seconds(raw_timeout) -> float:
        try:
            timeout_value = float(raw_timeout)
        except (TypeError, ValueError):
            timeout_value = 20.0
        return max(1.0, timeout_value)

    def write_grade_input_debug(self, *, scratch_dir: str, unit: str, qtag: str, question_dict: dict, student_soln: str,
                                part_label: str, model: str, tools: list, solution_images: list) -> None:
        safe_unit = self.sanitize_filename_component(unit)
        safe_qtag = self.sanitize_filename_component(qtag)
        fn = os.path.join(
            scratch_dir,
            f"grade_input_{safe_unit}_{safe_qtag}.txt"
        )

        with open(fn, "w", encoding="utf-8") as f:
            f.write(f"Unit: {unit}\n")
            f.write(f"Qtag: {qtag}\n\n")

            f.write("=== Reference Problem (HTML) ===\n")
            f.write(question_dict.get("question_text", "") + "\n\n")

            f.write("=== Reference Solution (HTML) ===\n")
            f.write(question_dict.get("solution", "") + "\n\n")

            f.write("=== Grading Notes ===\n")
            f.write(question_dict.get("grading_notes", "") + "\n\n")

            f.write("=== Student Solution ===\n")
            f.write(student_soln + "\n")

            f.write("\n=== Grading Part Label ===\n")
            f.write(part_label + "\n")

            f.write("\n=== Model ===\n")
            f.write(model + "\n")

            f.write("\n=== Tools ===\n")
            f.write(json.dumps(tools) + "\n")

            f.write("\n=== Solution Images ===\n")
            f.write(f"{len(solution_images)} image(s) attached\n")

        print(f"Sent grader input {fn}")

    def is_admin_request(self) -> bool:
        """Whether whoever is asking may see what only an admin may."""
        user = self.current_user()
        return bool(user and user["is_admin"]) or self.is_dev_open_mode()

    @staticmethod
    def students_see_thinking(question: dict) -> bool:
        """``<show_thinking>``, except where the rubric is hidden: the thinking can quote it."""
        return bool(question.get("show_thinking")) and not rubric_hidden(question)

    @staticmethod
    def may_see_thinking(job: dict, *, is_admin: bool, session_id: str | None) -> bool:
        """Whether whoever is polling *job* may read Claude's thinking.

        An admin always may.  A student may only if the question has
        ``<show_thinking>`` on, and only for a job that their own session
        started: a job id alone is not enough.
        """
        if is_admin:
            return True
        return bool(APIController.students_see_thinking(job["question_dict"])
                    and session_id and job.get("session_id") == session_id)

    @staticmethod
    def count_rubric_items(question_dict: dict, part_label: str) -> int:
        """How many rubric items the prompt lists for *part_label*."""
        return sum(
            part_label == "all" or rubric.get("part", "all") in ("all", part_label)
            for rubric in (question_dict.get("rubrics") or {}).values()
        )

    def note_grade_progress(self, job_id: str, **fields) -> None:
        """Record what a running job is doing, for the next poll.

        In memory only.  A job that has ended is left alone: a timed-out
        request's stream can still be arriving.
        """
        with self.grade_job_lock:
            job = self.grade_jobs.get(job_id)
            if job and job["status"] == "running":
                job.update(fields)

    def serialize_grade_job(self, job: dict, *, include_result: bool = False,
                            include_thinking: bool = False) -> dict:
        """A job as the browser sees it.

        ``include_thinking`` is what ``may_see_thinking`` said: the thinking can
        quote the solution, the rubric and a lab's private documents.
        """
        payload = {
            "job_id": job["job_id"],
            "status": job["status"],
            "created_at": job.get("created_at"),
            "started_at": job.get("started_at"),
            "finished_at": job.get("finished_at"),
            "unit": job.get("unit"),
            "qtag": job.get("qtag"),
            "part_label": job.get("part_label"),
        }
        if job.get("message"):
            payload["message"] = job["message"]
        if job["status"] in self.ACTIVE_GRADE_JOB_STATES:
            started_ts = job.get("started_at_ts") or job.get("created_at_ts")
            if started_ts is not None:
                payload["elapsed_seconds"] = max(0, int(time.time() - started_ts))
            stage, item = job.get("progress") or (None, 0)
            if stage in GRADE_STAGES:
                payload["progress"] = {"stage": stage}
                if stage == "reading":
                    payload["progress"]["files"] = int(item)
                elif item:
                    items = self.count_rubric_items(job["question_dict"], job["part_label"])
                    payload["progress"].update(item=int(item), items=max(int(item), items))
        if job.get("error"):
            payload["error"] = job["error"]
        if job.get("file_problems"):
            payload["file_problems"] = job["file_problems"]
        if include_result and job.get("result"):
            payload.update(job["result"])
        if include_thinking and job.get("thinking"):
            payload["thinking"] = job["thinking"]
        return payload

    def mark_job_timed_out_locked(self, job: dict, *, message: str) -> None:
        job["status"] = "timed_out"
        job["message"] = message
        job["error"] = message
        job["finished_at"] = self.utc_now()
        job["finished_at_ts"] = time.time()
        self.release_active_job_locked(job)

    def expire_stale_active_jobs_locked(self) -> None:
        """Time out every session's active job that has blown its deadline.

        A sweep rather than a single check, because there is no longer one
        "the" active job.  A student who closes the tab mid-grade must not hold
        their own slot for good, and a slot pointing at a job that finished or
        was pruned away is simply dropped.  The dict holds one entry per
        currently-grading student, so this stays cheap.
        """
        for key, job_id in list(self.active_job_by_session.items()):
            job = self.grade_jobs.get(job_id)
            if job is None or job["status"] not in self.ACTIVE_GRADE_JOB_STATES:
                self.active_job_by_session.pop(key, None)
                continue

            deadline_ts = job.get("deadline_ts")
            if deadline_ts is not None and time.time() > deadline_ts:
                self.mark_job_timed_out_locked(job, message="Grading job timed out before completion.")

    def prune_old_grade_jobs_locked(self) -> None:
        cutoff_ts = time.time() - self.GRADE_JOB_RETENTION_SECONDS
        active_job_ids = self.active_job_ids_locked()
        removable_job_ids = []
        for job_id, job in self.grade_jobs.items():
            if job_id in active_job_ids:
                continue
            if job["status"] in self.ACTIVE_GRADE_JOB_STATES:
                continue
            finished_ts = job.get("finished_at_ts")
            if finished_ts is None or finished_ts < cutoff_ts:
                removable_job_ids.append(job_id)

        for job_id in removable_job_ids:
            self.grade_jobs.pop(job_id, None)

    def stop_grade_job(self, job_id: str, status: str, message: str, **fields) -> None:
        """End a running job without a grade."""
        with self.grade_job_lock:
            job = self.grade_jobs.get(job_id)
            if not job or job["status"] == "timed_out":
                return
            job.update(status=status, message=message, finished_at=self.utc_now(),
                       finished_at_ts=time.time(), **fields)
            self.release_active_job_locked(job)

    def source_problem(self, question: dict, source, uploaded: bool) -> str | None:
        """Why *source* cannot be used for a file submission, or None.  An admin may use any, to try it."""
        if source not in SOURCES or uploaded != (source in UPLOADS):
            return "The request does not say where the files come from."
        allowed = question["submission"]["sources"]
        if source in allowed or self.is_admin_request():
            return None
        names = {"github": "a link to a public repository", "private-github": "a link to a private repository",
                 "folder": "a folder", "zip": "a zip file"}
        return f"This question does not take {names[source]}. It takes {' or '.join(names[s] for s in allowed)}."

    def fetch_lab_files(self, job_id: str, job: dict, uploaded: dict[str, bytes] | None = None,
                        github_token: str | None = None):
        """A lab's files, or None if the job was stopped here, before any paid call.

        On the job's own thread: the portal has one worker, and a request that
        waited for GitHub would hold up everyone.
        """
        try:
            # Only what the part being graded needs, so that nobody is asked for a later part's files.
            files, checks = for_part(job["question_dict"], job["part_label"])
            if uploaded is not None:
                submission = lab_submission.read_upload(uploaded, files, checks, job["source"])
                job["student_soln"] = submission.answer()
            else:
                submission = lab_submission.fetch(job["student_soln"], files, checks, github_token)
        except lab_submission.SubmissionError as exc:
            self.stop_grade_job(job_id, "error", str(exc), error=str(exc))
            return None
        whole_files, whole_checks = for_part(job["question_dict"], "all")
        if files != whole_files or checks != whole_checks:
            submission.part = job["part_label"]
        if submission.problems and not job["allow_missing"]:
            self.stop_grade_job(job_id, "incomplete", "Some of the lab's files are not ready.",
                                file_problems=submission.problems)
            return None
        return submission

    def run_grade_job(self, job_id: str) -> None:
        with self.grade_job_lock:
            job = self.grade_jobs.get(job_id)
            # The job is kept for an hour after it ends. An upload and a token are not.
            uploaded = job.pop("uploaded", None) if job else None
            github_token = job.pop("github_token", None) if job else None
            if not job or job["status"] != "queued":
                return
            job["status"] = "running"
            job["message"] = "Grading in progress."
            job["started_at"] = self.utc_now()
            job["started_at_ts"] = time.time()

        # Not self.grader: this thread has no request, so that would be the
        # default course's, and the grade would be filed under it.
        grader = job["grader"]
        lab = {}
        repository = None
        watch = {"on_progress": lambda stage, item:
                 self.note_grade_progress(job_id, progress=(stage, item))}
        if job["show_thinking"]:
            watch["on_thinking"] = lambda text: self.note_grade_progress(job_id, thinking=text)
        try:
            if job["question_dict"].get("submission"):
                self.note_grade_progress(job_id, progress=("files", 0))
                lab["submission"] = self.fetch_lab_files(job_id, job, uploaded, github_token)
                uploaded = github_token = None
                lab["is_test"] = job["is_test"]
                self.note_grade_progress(job_id, progress=None)
                with self.grade_job_lock:
                    expired = self.grade_jobs.get(job_id, {}).get("status") != "running"
                if lab["submission"] is None or expired:
                    return
            elif repository_tools.TOOL in job["tools"]:
                self.note_grade_progress(job_id, progress=("files", 0))
                try:
                    repository = open_repository(
                        str(job["student_soln"]), github_token, time.monotonic() + repository_tools.GRADE_SECONDS)
                except lab_submission.SubmissionError as exc:
                    self.stop_grade_job(job_id, "error", str(exc), error=str(exc))
                    return
                github_token = None
                lab["repository"] = repository
                self.note_grade_progress(job_id, progress=None)
            self.write_grade_input_debug(
                scratch_dir=grader.scratch_dir,
                unit=job["unit"],
                qtag=job["qtag"],
                question_dict=job["question_dict"],
                student_soln=job["student_soln"],
                part_label=job["part_label"],
                model=job["model"],
                tools=job["tools"],
                solution_images=job["solution_images"],
            )

            grade_result = grader.grade(
                question_dict=job["question_dict"],
                student_soln=job["student_soln"],
                part_label=job["part_label"],
                unit_name=job["unit"],
                qtag=job["qtag"],
                model=job["model"],
                api_key=job["api_key"],
                timeout=job["timeout"],
                solution_images=job["solution_images"],
                session_id=job["session_id"],
                **lab,
                **watch,
            )
        except Exception as exc:
            self.stop_grade_job(job_id, "error", "Grading job failed.", error=str(exc))
            return
        finally:
            if repository is not None:
                repository.close()

        with self.grade_job_lock:
            current = self.grade_jobs.get(job_id)
            if not current:
                return
            if current["status"] == "timed_out":
                return
            if time.time() > current.get("deadline_ts", float("inf")):
                self.mark_job_timed_out_locked(current, message="Grading job timed out before completion.")
                return
            current["status"] = "done"
            current["message"] = "Grading complete."
            current["result"] = grade_result
            if job["source"] in UPLOADS:
                # The answer to save and to submit: what was graded, in place of a link.
                current["result"] = {**grade_result, "submitted": job["student_soln"]}
            current["finished_at"] = self.utc_now()
            signed = self.sign_grade(current, lab.get("submission"))
            if signed:
                current["result"] = {**current["result"], "signed": signed}
            current["finished_at_ts"] = time.time()
            self.release_active_job_locked(current)

    def sign_grade(self, job: dict, submission) -> dict | None:
        """The signature of a job's grade, which its submission will need. None if the unit is not signed."""
        grader = job["grader"]
        private_key = private_key_from_env()
        if not private_key or not grader.unit_metadata.get(job["unit"], {}).get("digitalsign"):
            return None
        try:
            return submission_results.sign_grade(
                private_key, course=grader.course_id or "", unit=job["unit"], qtag=job["qtag"], part=job["part_label"],
                grade=job["result"], model=job["model"], graded_at=job["finished_at"],
                answer=submission_results.answer_hash(job["student_soln"], job["solution_images"],
                                                      submission.record() if submission else None))
        except Exception as exc:        # a key that cannot be read. The grade itself is fine
            print(f"A grade could not be signed: {type(exc).__name__}. Check LLMGRADER_PRIVATE_KEY.")
            return None

    def require_authenticated_user(self, f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if self.current_user() is None and not self.is_dev_open_mode():
                return jsonify({"error": "authentication required"}), 401
            return f(*args, **kwargs)
        return decorated_function
    
    def require_admin(self, f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if self.is_dev_open_mode():
                return f(*args, **kwargs)

            user = self.current_user()
            if not user or not self.is_admin_email(user.get("email")):
                return jsonify({"error": "admin access required"}), 403

            return f(*args, **kwargs)
        return decorated_function

    def register(self, app):
        self.ensure_auth_tables()

        # Two blueprints, split by whether a route is about *a course* or about
        # *the portal*.  Course content is served only under /c/<course_id>/,
        # so there is no unprefixed /units or /pkg_assets left to fall back to
        # the default course -- which is the whole point: serving another
        # course's content is a silent failure (a wrong figure, a wrong
        # question), not an error anyone would notice.
        #
        # Admin, analytics and OAuth stay global and unprefixed: the admin
        # list, the preferences file and the database are portal-wide.
        bp = Blueprint("api", __name__)
        course_bp = Blueprint("course", __name__, url_prefix="/c/<course_id>")

        def ensure_session_id():
            if request.endpoint in SESSIONLESS_ENDPOINTS:
                return
            if "session_id" not in session:
                session["session_id"] = uuid.uuid4().hex[:8]

        bp.before_request(ensure_session_id)
        course_bp.before_request(ensure_session_id)

        @course_bp.url_value_preprocessor
        def pull_course_id(endpoint, values):
            """Take course_id out of the view arguments and onto g.

            Every view under this blueprint would otherwise have to accept and
            ignore a course_id parameter.
            """
            g.course_id = values.pop("course_id", None)

        @course_bp.url_defaults
        def add_course_id(endpoint, values):
            """Let url_for("course.units") work without repeating the course."""
            if "course_id" not in values and getattr(g, "course_id", None):
                values["course_id"] = g.course_id

        @course_bp.before_request
        def bind_course():
            """Resolve the path's course to a Grader, or 404.

            An unknown id is an error, never a fall back to the default:
            grading someone against the wrong course silently is worse than an
            error page.
            """
            course_id = getattr(g, "course_id", None)
            if not course_id or self.registry.get(course_id) is None:
                return jsonify({"error": f"Unknown course '{course_id}'"}), 404

            g.grader = self.registry.grader_for(course_id)
            # Remembered for the bare "/" redirect only.  See
            # remembered_course_id.
            if request.endpoint not in SESSIONLESS_ENDPOINTS:
                session["course_id"] = course_id

        @bp.get("/")
        def home():
            return redirect(url_for("course.course_home", course_id=self.remembered_course_id()))

        @bp.get("/dashboard")
        def dashboard():
            return redirect(url_for("course.course_dashboard", course_id=self.remembered_course_id()))

        @course_bp.get("/")
        def course_home():
            return render_template("index.html", banner=self.banner_context())

        @course_bp.get("/q/<unit>/<path:question>")
        def open_question(unit, question):
            """The portal with one question open: what a slide or a QR code
            links to (plans/html_materials.md, section 7).

            Resolved here, not in the page, so that every link goes through
            services/question_refs.py.  A reference that matches nothing still
            opens the course, with a message: showing some other question
            would look like the right one.
            """
            status = 200
            try:
                unit_name, qtag = QuestionRefs.for_grader(self.grader).resolve(unit, question)
                target = {"unit": unit_name, "qtag": qtag}
            except QuestionRefError as exc:
                target, status = {"error": str(exc)}, 404
            return render_template("index.html", banner=self.banner_context(),
                                   open_question=target), status

        @course_bp.get("/api/question/<unit>/<path:question>")
        def public_question(unit, question):
            """One question's text, for a page on the course's own site
            (static/js/llmgrader-question.js; plans/html_materials.md,
            section 8).

            The only route another site may read.  Its fields are listed here
            one by one, never copied from the question and filtered, so a
            field added to questions later cannot leak a solution.
            """
            refs = QuestionRefs.for_grader(self.grader)
            try:
                unit_name, qtag = refs.resolve(unit, question)
            except QuestionRefError as exc:
                response = jsonify({"error": str(exc)})
                response.status_code = 404
            else:
                item = self.grader.units[unit_name][qtag]
                ref_unit, ref_question = refs.parts_for(unit_name, qtag)
                origin = portal_origin()
                # Figures are written for this portal's own pages.  Not when a
                # host already precedes the path.
                assets = re.escape(url_for("course.pkg_assets", filename=""))
                html = re.sub(rf"(?<![\w.:\]-]){assets}", lambda m: origin + m.group(0),
                              item.get("question_text") or "")
                response = jsonify({
                    "unit": unit_name,
                    "qtag": qtag,
                    "question_html": html,
                    "parts": [{"label": part["part_label"], "points": part["points"]}
                              for part in item.get("parts") or []],
                    "url": origin + url_for("course.open_question",
                                            unit=ref_unit, question=ref_question),
                })
                response.headers["Cache-Control"] = f"public, max-age={PUBLIC_QUESTION_MAX_AGE_S}"
            response.headers["Access-Control-Allow-Origin"] = "*"
            return response

        @course_bp.get("/dashboard")
        def course_dashboard():
            return render_template("index.html", banner=self.banner_context())

        @bp.get("/api/courses")
        def list_courses():
            """The courses this portal serves, for the File > Select Course picker.

            Built here rather than from banner_context, which returns the two
            fields the banner needs and is deliberately not a course record.
            "loaded" distinguishes a registered course whose package has been
            uploaded from one that is still an empty shell -- a fresh portal
            registers a course so that an upload has somewhere to land.
            """
            entries = []
            for entry in self.registry.courses():
                grader = self.registry.grader_for(entry.id)
                entries.append({
                    "id": entry.id,
                    "name": entry.name or entry.id,
                    "semester": entry.semester or "",
                    "loaded": bool(getattr(grader, "units", None)),
                })
            return jsonify({
                "courses": entries,
                "default": self.registry.default_course_id,
                "current": self.course_id,
            })

        @app.get("/auth/login")
        def google_auth_login():
            cfg = self.oauth_config()
            if cfg is None:
                return jsonify({"error": "Google OAuth is not configured"}), 503

            state = secrets.token_urlsafe(24)
            session["oauth_state"] = state
            session["oauth_next"] = safe_next_path(request.args.get("next"))
            params = {
                "client_id": cfg["client_id"],
                "redirect_uri": self.oauth_redirect_uri(),
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "access_type": "offline",
                "prompt": "select_account",
            }
            return redirect(
                "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)
            )

        @app.get("/auth/callback")
        def google_auth_callback():
            cfg = self.oauth_config()
            if cfg is None:
                return jsonify({"error": "Google OAuth is not configured"}), 503

            expected_state = session.pop("oauth_state", None)
            actual_state = request.args.get("state")
            code = request.args.get("code")
            if not expected_state or expected_state != actual_state or not code:
                return jsonify({"error": "Invalid OAuth callback"}), 400

            token_resp = requests.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": cfg["client_id"],
                    "client_secret": cfg["client_secret"],
                    "redirect_uri": self.oauth_redirect_uri(),
                    "grant_type": "authorization_code",
                },
                timeout=10,
            )
            if not token_resp.ok:
                return jsonify({"error": "Failed to exchange OAuth code"}), 400

            token_data = token_resp.json()
            access_token = token_data.get("access_token")
            if not access_token:
                return jsonify({"error": "Missing access token"}), 400

            userinfo_resp = requests.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10,
            )
            if not userinfo_resp.ok:
                return jsonify({"error": "Failed to fetch user profile"}), 400

            profile = userinfo_resp.json()
            email = self.normalize_email(profile.get("email"))
            email_verified = bool(profile.get("email_verified"))
            google_sub = (profile.get("sub") or "").strip()
            name = (profile.get("name") or "").strip()
            picture = (profile.get("picture") or "").strip() or None

            if not email or not email_verified or not google_sub:
                return jsonify({"error": "Google account email must be verified"}), 403

            self.upsert_user(
                email=email,
                google_sub=google_sub,
                name=name,
                picture_url=picture,
            )

            session["user_email"] = email
            session["user_name"] = name
            session["user_picture"] = picture

            return redirect(session.pop("oauth_next", "/"))

        @app.get("/auth/logout")
        def auth_logout():
            session.pop("user_email", None)
            session.pop("user_name", None)
            session.pop("user_picture", None)
            session.pop("oauth_state", None)
            session.pop("oauth_next", None)
            return redirect("/")

        @bp.get("/api/auth/session")
        def auth_session():
            return jsonify(self.get_auth_status())

        @course_bp.post("/chat")
        def chat():
            data = request.json
            msg = data.get("message", "")
            reply = self.llm_client.chat(msg)
            return jsonify({"reply": reply})

        @course_bp.post("/load_file")
        def load_file():
            file = request.files.get("file")
            if not file:
                return jsonify({"error": "No file uploaded"}), 400

            text = file.read().decode("utf-8")
            parsed = self.grader.load_solution_file(text)
            return jsonify(parsed)

        @course_bp.get("/units")
        def units():
            units_order = getattr(self.grader, 'units_order', None)
            payload = units_order if units_order else [{"type": "unit", "name": k} for k in self.grader.units.keys()]
            return jsonify({
                "items": payload,
                "validation_alert": getattr(self.grader, 'unit_validation_alert', None),
                "course": self.banner_context(),
            })

        # variation_guidance is for an AI generating practice variants, served
        # by the course MCP; the portal page has no use for it.
        # UnitParser never loads slide_solution; it is here in case it ever does.
        STUDENT_EXCLUDED_FIELDS = {"solution", "solution_images", "slide_solution",
                                   "grading_notes", "variation_guidance",
                                   # A lab's reference files, contents and all.
                                   "documents", "given_files"}

        # Left out as well where the question has <rubrics student="after_grading">.
        # Not for an admin, whose view of a question shows them.
        RUBRIC_FIELDS = {"rubrics", "rubric_groups", "rubric_total"}

        def _strip_solution_fields(question: dict) -> dict:
            return {k: v for k, v in question.items() if k not in STUDENT_EXCLUDED_FIELDS}

        def _for_student(qtag: str, question: dict) -> dict:
            payload = _strip_solution_fields(question)
            if rubric_hidden(question) and not self.is_admin_request():
                payload = {k: v for k, v in payload.items() if k not in RUBRIC_FIELDS}
            # The raw attribute may be symbolic ("complex") or retired, so
            # resolve it here rather than teaching the front end the aliases.
            # A tier also goes out as one: it follows the student's provider.
            payload["preferred_model_resolved"] = preferred_model_for(question, qtag)
            payload["preferred_tier"] = preferred_tier(question.get("preferred_model"))
            if question.get("submission") and self.is_admin_request():
                # What an admin may use as well, to try the question.
                payload["submission"] = {**question["submission"], "admin_sources": [
                    s for s in SOURCES if s not in question["submission"]["sources"]]}
            return payload

        @course_bp.get("/unit/<unit_name>")
        def unit(unit_name):
            units = self.grader.units

            if unit_name not in units:
                return jsonify({"error": "Unknown unit"}), 404

            u = units[unit_name]   # dict keyed by qtag
            sanitized = {qtag: _for_student(qtag, q) for qtag, q in u.items()}

            meta = self.grader.unit_metadata.get(unit_name, {})
            refs = QuestionRefs.for_grader(self.grader)
            links = {}
            for qtag in u:
                ref_unit, ref_question = refs.parts_for(unit_name, qtag)
                links[qtag] = url_for("course.open_question", unit=ref_unit, question=ref_question)
            return jsonify({
                "unit": unit_name,
                "links": links,
                "qtags": list(u.keys()),
                "items": sanitized,
                "digitalsign": meta.get("digitalsign", False),
            })

        @course_bp.get("/unit/<unit_name>/<qtag>/solution")
        @self.require_admin
        def unit_solution(unit_name, qtag):
            units = self.grader.units
            if unit_name not in units:
                return jsonify({"error": "Unknown unit"}), 404
            u = units[unit_name]
            if qtag not in u:
                return jsonify({"error": "Unknown qtag"}), 404
            q = u[qtag]
            return jsonify({
                "solution": q.get("solution", ""),
                "solution_images": q.get("solution_images", []),
                "grading_notes": q.get("grading_notes", ""),
            })

        @bp.post("/api/github-tokens/test")
        def start_token_test():
            """Whether a student's token can read their repository.  On a thread, since no
            request may wait for GitHub."""
            data = request.get_json(silent=True)
            data = data if isinstance(data, dict) else {}
            repository = str(data.get("repository") or "")
            try:
                token = lab_submission.check_token(repository, data)
            except lab_submission.SubmissionError as exc:
                return jsonify({"error": str(exc)}), 400
            with self.grade_job_lock:
                now = time.time()
                self.token_tests = {k: v for k, v in self.token_tests.items() if now - v[0] < 300}
                if sum(state == "running" for _, state, _ in self.token_tests.values()) >= MAX_TOKEN_TESTS:
                    return jsonify({"error": "Many tokens are being tested. Try again in a minute."}), 429
                test_id = secrets.token_hex(12)
                self.token_tests[test_id] = (now, "running", "")

            def run():
                try:
                    lab_submission.try_token(repository, token)
                    outcome = "ok", f"The token can read {repository}."
                except lab_submission.SubmissionError as exc:
                    outcome = "failed", str(exc)
                except Exception:
                    outcome = "failed", "The test did not finish. Try again."
                with self.grade_job_lock:
                    self.token_tests[test_id] = (time.time(), *outcome)

            threading.Thread(target=run, daemon=True).start()
            return jsonify({"test_id": test_id}), 202

        @bp.get("/api/github-tokens/test/<test_id>")
        def token_test_status(test_id):
            with self.grade_job_lock:
                found = self.token_tests.get(test_id)
            if not found:
                return jsonify({"error": "That test is not known. Try again."}), 404
            return jsonify({"status": found[1], "message": found[2]})

        @bp.get("/api/models")
        def list_models():
            """The supported model slate, ordered simple -> standard -> complex.

            Public and free of secrets: this is the front end's only source of
            model ids, so `static/js/app.js` no longer duplicates the list.
            """
            return jsonify({
                "models": [
                    {
                        "id": spec.id,
                        "label": spec.label,
                        "provider": spec.provider,
                        "tier": spec.tier,
                        "context_tokens": spec.context_tokens,
                        "notes": spec.notes,
                        "supports_web_search": spec.supports_web_search,
                    }
                    for spec in sorted_specs()
                ],
                # Keys mirror the registry constants: one vocabulary for
                # the tiers, server side and client side.
                "default_model_simple": DEFAULT_MODEL_SIMPLE,
                "default_model_standard": DEFAULT_MODEL_STANDARD,
                "default_model_complex": DEFAULT_MODEL_COMPLEX,
                # What a tier means for each provider.  Only the browser knows
                # which keys a student has saved, so it makes the choice.
                "default_provider": DEFAULT_PROVIDER,
                "tier_defaults": tier_defaults(),
                # Whose keys came in this request's headers, for a client that cannot see them.
                "header_keys": [p for p in PROVIDER_KEYS if header_key(p)],
            })

        @course_bp.post("/grade")
        @course_bp.post("/grade/jobs")
        def start_grade_job():
            try:
                data, uploaded = read_grade_request()
            except lab_submission.SubmissionError as exc:
                return jsonify({"error": str(exc)}), 400
            except RequestEntityTooLarge:
                return jsonify({"error": f"The files add up to more than {MAX_TOTAL_BYTES/1e6:.0f} MB. "
                                         "Nothing was graded."}), 413
            session_id = session.get("session_id")

            unit = data.get("unit")
            qtag = data.get("qtag")
            student_soln = data.get("student_solution")
            if not unit or not qtag or student_soln is None:
                return jsonify({"error": "unit, qtag and student_solution are required"}), 400

            part_label = data.get("part_label", "all")
            requested_model = data.get("model")
            if requested_model is not None and not is_supported(requested_model):
                offered = ", ".join(spec.id for spec in sorted_specs())
                return jsonify({
                    "error": f"Unknown model '{requested_model}'. Choose one of: {offered}."
                }), 400

            api_key = data.get("api_key", None)
            timeout_seconds = self.parse_timeout_seconds(data.get("timeout", 20))
            solution_images = data.get("solution_images", []) or []

            # Retrieve the question data
            u = self.grader.units.get(unit)
            if u is None:
                return jsonify({"error": f"Unknown unit '{unit}'"}), 400

            if qtag not in u:
                return jsonify({"error": f"Unknown qtag '{qtag}'"}), 400

            qdata = u[qtag]
            tools = qdata.get("tools", [])
            fetch_seconds = 0.0
            source, is_test, github_token = None, False, None
            if qdata.get("submission"):
                source = data.get("source", GITHUB)
                problem = self.source_problem(qdata, source, uploaded is not None)
                if problem:
                    return jsonify({"error": problem}), 403
                try:
                    if uploaded is None:
                        parse_link(str(student_soln))
                        if source == PRIVATE_GITHUB:
                            github_token = lab_submission.token_for(student_soln, data.get("github_token"))
                        fetch_seconds = lab_submission.FETCH_SECONDS
                    else:
                        lab_submission.check_paths(list(uploaded), qdata)
                        student_soln = ""
                except RuleError as exc:
                    return jsonify({"error": f"{exc}."}), 400
                except lab_submission.SubmissionError as exc:
                    return jsonify({"error": str(exc)}), 400
                solution_images = []
                # Signed in as an admin: in dev-open everyone is one, and nobody is a student.
                user = self.current_user()
                is_test = bool(user and user["is_admin"])
            elif uploaded is not None:
                return jsonify({"error": "This question does not take files."}), 400
            elif repository_tools.TOOL in tools:
                # Before a job exists, so that a token pasted into the answer is not kept anywhere.
                student_soln = str(student_soln)
                try:
                    if has_token(student_soln):
                        raise lab_submission.SubmissionError(TOKEN_IN_TEXT)
                    link = find_link(student_soln)
                    if data.get("github_token") is not None:
                        lab_submission.token_for(link.repo_url, data["github_token"])
                        github_token = data["github_token"]     # open_repository checks it again
                except lab_submission.SubmissionError as exc:
                    return jsonify({"error": str(exc)}), 400
                timeout_seconds = repository_tools.GRADE_SECONDS    # whatever the page's setting is
            if data.get("github_token") is not None and github_token is None:
                # The page sends one only for a private repository, so this is some other program's mistake.
                return jsonify({"error": "A GitHub token was sent for a request that does not use one. "
                                         "Nothing was graded."}), 400

            # An explicitly chosen model always wins; preferred_model only sets
            # the default for a client that sent none.
            model = requested_model or preferred_model_for(qdata, qtag) or DEFAULT_MODEL_SIMPLE
            if not (isinstance(api_key, str) and api_key.strip()):
                api_key = header_key(provider_for(model)) or api_key
            show_thinking = self.is_admin_request() or self.students_see_thinking(qdata)
            session_key = self.grade_job_session_key(session_id)
            with self.grade_job_lock:
                self.expire_stale_active_jobs_locked()
                self.prune_old_grade_jobs_locked()

                # Scoped to this session: another student grading at the same
                # moment is none of this request's business.
                active_job_id = self.active_job_by_session.get(session_key)
                active_job = self.grade_jobs.get(active_job_id) if active_job_id else None
                if active_job and active_job["status"] in self.ACTIVE_GRADE_JOB_STATES:
                    payload = self.serialize_grade_job(active_job, include_result=False)
                    payload["status"] = "already_running"
                    payload["message"] = "A grading job is already in progress for this session."
                    return jsonify(payload), 409

                now_ts = time.time()
                job_id = secrets.token_hex(12)
                job = {
                    "job_id": job_id,
                    "status": "queued",
                    "message": "Grading job queued.",
                    "created_at": self.utc_now(),
                    "created_at_ts": now_ts,
                    "started_at": None,
                    "started_at_ts": None,
                    "finished_at": None,
                    "finished_at_ts": None,
                    "deadline_ts": (now_ts + timeout_seconds + fetch_seconds
                                    + self.GRADE_JOB_TIMEOUT_GRACE_SECONDS),
                    "error": None,
                    "result": None,
                    "grader": self.grader,
                    "unit": unit,
                    "qtag": qtag,
                    "part_label": part_label,
                    "student_soln": student_soln,
                    "source": source,
                    "uploaded": uploaded,
                    "github_token": github_token,
                    "is_test": is_test,
                    "question_dict": qdata,
                    "model": model,
                    "api_key": api_key,
                    "timeout": timeout_seconds,
                    "solution_images": solution_images,
                    # The student has seen which files are missing, and said go on.
                    "allow_missing": data.get("allow_missing") is True,
                    "session_id": session_id,
                    "tools": tools,
                    # Decided once, here: otherwise the thinking is never
                    # requested, so the portal does not have it to leak.
                    "show_thinking": show_thinking,
                }
                self.grade_jobs[job_id] = job
                self.active_job_by_session[session_key] = job_id

            worker = threading.Thread(target=self.run_grade_job, args=(job_id,), daemon=True)
            worker.start()

            return jsonify(self.serialize_grade_job(job, include_result=False)), 202

        @course_bp.get("/grade/jobs/<job_id>")
        def grade_job_status(job_id):
            # Asked again at every poll: a job id is all it takes to read one.
            is_admin = self.is_admin_request()
            with self.grade_job_lock:
                self.expire_stale_active_jobs_locked()
                self.prune_old_grade_jobs_locked()
                job = self.grade_jobs.get(job_id)
                if not job:
                    return jsonify({"error": f"Unknown grading job '{job_id}'"}), 404

                if job["status"] in self.ACTIVE_GRADE_JOB_STATES:
                    deadline_ts = job.get("deadline_ts")
                    if deadline_ts is not None and time.time() > deadline_ts:
                        self.mark_job_timed_out_locked(job, message="Grading job timed out before completion.")

                payload = self.serialize_grade_job(job, include_result=(job["status"] == "done"),
                                                   include_thinking=self.may_see_thinking(
                                                       job, is_admin=is_admin,
                                                       session_id=session.get("session_id")))

            return jsonify(payload)

        @course_bp.post("/reload")
        def reload_units():
            print("In /reload endpoint")
            self.grader.load_unit_pkg()
            return jsonify({
                "status": "ok",
                "validation_alert": getattr(self.grader, 'unit_validation_alert', None),
            })

        @course_bp.get("/pkg_assets/<path:filename>")
        def pkg_assets(filename):
            """Serve a declared asset (e.g. a figure) from the solution package.

            Only what ``services/pkg_assets.py`` allows: ``<assets>``
            destinations and ``<stem>_images/`` folders.  The package also
            holds every unit XML -- solutions, rubrics, grading notes -- and
            this route is public, like the question text it illustrates, so
            anything else is a 404 rather than a file.
            ``send_from_directory`` still guards against traversal.
            """
            soln_pkg = self.grader.soln_pkg
            if not soln_pkg:
                return jsonify({"error": "No solution package has been loaded"}), 404
            if not is_servable(soln_pkg, filename):
                return jsonify({"error": "Not found"}), 404
            return send_from_directory(soln_pkg, filename)

        @course_bp.get("/slides/<deck>/<int:number>")
        def slide_image(deck, number):
            """One lecture slide's image, for the link the course MCP's
            get_slide hands a student's assistant.

            An image an MCP tool returns goes to the model, not into the
            student's chat, so the assistant can describe a slide but not show
            it; a link the student opens can.  Slides are lecture material, as
            public as the course's own repository.
            """
            from llmgrader.coursemcp.materials import load_materials

            materials = load_materials(self.grader.soln_pkg)
            found = materials.deck(deck) if materials else None
            if found is None or not 1 <= number <= len(found["slides"]):
                return jsonify({"error": "No such slide"}), 404
            image = found["slides"][number - 1].get("image")
            path = materials.image_path(deck, image) if image else None
            if path is None:
                return jsonify({"error": "This slide has no image"}), 404
            return send_from_directory(path.parent, path.name, mimetype="image/jpeg",
                                       max_age=3600)

        @bp.get("/api/admin/preferences")
        @self.require_admin
        def get_admin_preferences():
            pref_path = self.grader.get_admin_pref_path()
            defaults = get_default_admin_prefs()
            # Seed before the early returns, so a fresh or unreadable config
            # reports the same effective list the grader will enforce.
            defaults["allowedModels"] = migrate_allowed_models(defaults.get("allowedModels"))

            if not os.path.exists(pref_path):
                return jsonify(defaults)

            try:
                with open(pref_path, "r", encoding="utf-8") as f:
                    config = json.load(f)
            except (OSError, json.JSONDecodeError):
                return jsonify(defaults)

            merged = {**defaults, **config}
            # Show the admin the list the grader will actually enforce, so
            # saving the modal cannot silently narrow it.
            merged["allowedModels"] = migrate_allowed_models(merged.get("allowedModels"))
            return jsonify(merged)

        @bp.post("/api/admin/preferences")
        @self.require_admin
        def set_admin_preferences():
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return jsonify({"error": "invalid request body"}), 400

            defaults = get_default_admin_prefs()
            merged = {**defaults, **data}

            pref_path = self.grader.get_admin_pref_path()

            # A page that does not know about a provider's key says nothing
            # about it, and must not erase it.  Clearing a key sends "".
            try:
                with open(pref_path, "r", encoding="utf-8") as f:
                    stored = json.load(f)
            except (OSError, json.JSONDecodeError):
                stored = {}
            if not isinstance(stored, dict):
                stored = {}
            for key in PROVIDER_KEYS.values():
                if key.pref not in data and key.pref in stored:
                    merged[key.pref] = stored[key.pref]

            try:
                with open(pref_path, "w", encoding="utf-8") as f:
                    json.dump(merged, f, indent=2)
            except OSError as e:
                return jsonify({"error": str(e)}), 500

            return jsonify({"status": "ok"})

        @bp.get("/api/admin/users")
        @self.require_admin
        def list_admin_users():
            conn = sqlite3.connect(self.grader.db_path)
            try:
                rows = conn.execute(
                    """
                    SELECT a.email, a.created_at, a.created_by, u.name
                    FROM admin_users a
                    LEFT JOIN users u ON u.email = a.email
                    ORDER BY a.email
                    """
                ).fetchall()
            finally:
                conn.close()

            admins = [
                {
                    "email": r[0],
                    "created_at": r[1],
                    "created_by": r[2],
                    "name": r[3],
                }
                for r in rows
            ]
            return jsonify({"admins": admins})

        @bp.post("/api/admin/users")
        @self.require_admin
        def add_admin_user():
            data = request.get_json(silent=True) or {}
            email = self.normalize_email(data.get("email"))
            if not email:
                return jsonify({"error": "email is required"}), 400

            actor = self.current_user()
            actor_email = self.normalize_email(actor.get("email")) if actor else "admin"
            conn = sqlite3.connect(self.grader.db_path)
            try:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO admin_users (email, created_at, created_by)
                    VALUES (?, ?, ?)
                    """,
                    (email, self.utc_now(), actor_email),
                )
                conn.commit()
            finally:
                conn.close()

            return jsonify({"status": "ok"})

        @bp.delete("/api/admin/users/<path:email>")
        @self.require_admin
        def remove_admin_user(email):
            target_email = self.normalize_email(email)
            if not target_email:
                return jsonify({"error": "invalid email"}), 400

            conn = sqlite3.connect(self.grader.db_path)
            try:
                cur = conn.cursor()
                count_row = cur.execute("SELECT COUNT(*) FROM admin_users").fetchone()
                admin_count = count_row[0] if count_row else 0
                exists_row = cur.execute(
                    "SELECT 1 FROM admin_users WHERE email = ?",
                    (target_email,),
                ).fetchone()

                if not exists_row:
                    return jsonify({"error": "admin user not found"}), 404
                if admin_count <= 1:
                    return jsonify({"error": "cannot remove the last admin"}), 400

                cur.execute("DELETE FROM admin_users WHERE email = ?", (target_email,))
                conn.commit()
            finally:
                conn.close()

            return jsonify({"status": "ok"})

        @app.route("/admin")
        @self.require_admin
        def admin_page():
            return render_template("index.html", banner=self.banner_context())

        # -- Demo code (plans/demo_code_admin.md) -----------------------------
        #
        # No route here waits on GitHub or on git: Render runs one sync
        # worker, and a request that stays open freezes grading for every
        # student.  The code object is read from the files a sync and a remote
        # check leave behind; checking and updating start a thread and return.

        def _code_library():
            """The portal's CodeLibrary, or None when demo code is off."""
            runner = getattr(app, "course_mcp", None)
            return getattr(runner, "code", None)

        def _code_sync(course_id):
            """``(library, sync)``; sync is None when the package has no <code>.
            Builds a CodeSync if need be, which starts nothing."""
            library = _code_library()
            if library is None:
                return None, None
            return library, library.sync_for(course_id)

        def _course_code(course_id):
            """The ``code`` object of a live course: ``{"enabled": false}``
            when demo code is off, None when the course publishes none."""
            try:
                library, sync = _code_sync(course_id)
            except Exception as exc:     # an unreadable package must not break the list
                print(f"[CourseCode] {course_id}: {exc!r}")
                return {"enabled": True, "status": "error",
                        "last_error": f"could not read the course's <code>: {exc}"}
            if library is None:
                return {"enabled": False}
            return sync.overview() if sync is not None else None

        def _code_target(course_id):
            """The CodeSync a check or an update acts on, or an error response."""
            if self.registry.get(course_id) is None:
                return None, (jsonify({"error": f"no course {course_id!r}"}), 404)
            library, sync = _code_sync(course_id)
            if library is None:
                return None, (jsonify({"error": "demo code is off on this portal "
                                                "(LLMGRADER_MCP_CODE)"}), 409)
            if sync is None:
                return None, (jsonify({"error": f"{course_id} publishes no demo code"}), 404)
            return sync, None

        @app.get("/api/admin/courses/<course_id>/code")
        @self.require_admin
        def admin_course_code(course_id):
            """The code object alone, for the dialog to poll."""
            if self.registry.get(course_id) is None:
                return jsonify({"error": f"no course {course_id!r}"}), 404
            return jsonify({"code": _course_code(course_id)})

        @app.post("/api/admin/courses/<course_id>/code/check")
        @self.require_admin
        def admin_course_code_check(course_id):
            """Read the branch head from GitHub, on a thread."""
            sync, error = _code_target(course_id)
            if error:
                return error
            return jsonify({"started": sync.check_remote_in_background()}), 202

        @app.post("/api/admin/courses/<course_id>/code/update")
        @self.require_admin
        def admin_course_code_update(course_id):
            """Update now: a sync on a thread.  ``started: false`` means one
            was already running here."""
            sync, error = _code_target(course_id)
            if error:
                return error
            return jsonify({"started": sync.refresh_in_background()}), 202

        def _admin_course_payload(entry) -> dict:
            grader = None
            if not entry.deleted:
                grader = self.registry.grader_for(entry.id)
            extra = {} if entry.deleted else {"code": _course_code(entry.id)}
            return {
                "id": entry.id,
                "name": entry.name or entry.id,
                "semester": entry.semester or "",
                "id_source": entry.id_source,
                "created_at": entry.created_at,
                "deleted_at": entry.deleted_at,
                "is_default": entry.id == self.registry.default_course_id,
                "loaded": bool(getattr(grader, "units", None)) if grader else False,
                "package_version": getattr(grader, "package_version", None) if grader else None,
                "submissions": self.registry.storage.count_submissions_for_course(entry.id),
                "last_load": last_load(self.registry.course_dir(entry.id)),
                "upload_token": UploadTokens(self.registry.course_dir(entry.id)).status(),
                "upload_token_available": _can_have_token(entry),
                **extra,
            }

        # -- Releasing a course with its upload token (plans/portal_repo.md, 5.0)

        def _can_have_token(entry) -> bool:
            """Not without a registry to keep it in, and not for the placeholder
            course of an empty portal, whose id is about to change."""
            return (self.registry.uses_registry_file and not entry.deleted
                    and entry.id_source != ID_SOURCE_FALLBACK)

        def _log_load(course_id, grader, result, via):
            if self.registry.uses_registry_file:
                record_load(self.registry.course_dir(course_id),
                            version=grader.package_version,
                            replaced=result.get("replaced_version"), via=via,
                            sources=read_package_info(grader.soln_pkg).get("sources"))

        @app.post("/api/admin/courses/<course_id>/upload-token")
        @self.require_admin
        def admin_create_upload_token(course_id):
            """Create the course's token, or replace it.  Shown this once."""
            entry = self.registry.get(course_id)
            if entry is None:
                return jsonify({"error": f"no course {course_id!r}"}), 404
            if not _can_have_token(entry):
                return jsonify({"error": "This course cannot have an upload token yet. "
                                         "Add it with Manage Courses first."}), 409
            tokens = UploadTokens(self.registry.course_dir(course_id))
            token = tokens.create()
            response = jsonify({"token": token, "upload_token": tokens.status()})
            response.headers["Cache-Control"] = "no-store"
            return response, 201

        @app.delete("/api/admin/courses/<course_id>/upload-token")
        @self.require_admin
        def admin_revoke_upload_token(course_id):
            if self.registry.get(course_id) is None:
                return jsonify({"error": f"no course {course_id!r}"}), 404
            revoked = UploadTokens(self.registry.course_dir(course_id)).revoke()
            return jsonify({"status": "ok", "revoked": revoked, "upload_token": None})

        def _token_course(course_id):
            """The course the request's token opens, or None.

            The header alone counts: not the session, not the URL, and not
            dev-open mode.  An unknown course goes through the same steps as a
            wrong token.
            """
            entry = self.registry.get(course_id)
            if entry is not None and not _can_have_token(entry):
                entry = None
            scheme, _, given = request.headers.get("Authorization", "").partition(" ")
            course_dir = self.registry.course_dir(course_id) if entry is not None else None
            matches = token_matches(course_dir, given.strip())
            return entry if matches and scheme.lower() == "bearer" else None

        def _served(course_id, grader) -> dict:
            info = read_package_info(grader.soln_pkg)
            return {
                "course_id": course_id,
                # What this process serves, not only what is on its disk.
                "version": grader.package_version,
                "content_sha256": info.get("content_sha256") or content_sha256(grader.soln_pkg),
                "units": grader.served_contents(),
            }

        # On the app, not a blueprint: no before_request starts a session here.
        @app.route("/api/courses/<course_id>/package", methods=["GET", "PUT"])
        def course_package(course_id):
            """What a course serves, and replacing it, for the course's token."""
            entry = _token_course(course_id)
            if entry is None:
                response = jsonify({"error": "The upload token was not accepted for this course."})
                response.headers["WWW-Authenticate"] = "Bearer"
                return response, 401
            UploadTokens(self.registry.course_dir(course_id)).note_use()
            grader = self.registry.grader_for(course_id)
            if request.method == "GET":
                return jsonify(_served(course_id, grader))

            length = request.content_length
            if length is None:
                return jsonify({"error": "The request must say the package's size "
                                         "(Content-Length)."}), 411
            if length > MAX_ARCHIVE_BYTES:
                return jsonify({"error": "The package is larger than "
                                         f"{MAX_ARCHIVE_BYTES // (1024 * 1024)} MB."}), 413

            archive_path = grader.new_archive_path("soln_package.zip")
            received = 0
            try:
                with open(archive_path, "wb") as out:
                    while chunk := request.stream.read(1 << 20):
                        received += len(chunk)
                        out.write(chunk)
            except BaseException:
                Path(archive_path).unlink(missing_ok=True)
                raise
            if received != length:
                Path(archive_path).unlink(missing_ok=True)
                return jsonify({"error": "The package did not arrive whole. "
                                         "Nothing was changed."}), 400

            result = grader.load_package_archive(
                archive_path, expected_course_id=course_id,
                allow_removed=request.args.get("allow_removed") == "1")
            if isinstance(result, tuple):
                payload, status_code = result
                return jsonify(payload), status_code
            self.registry.refresh_display(course_id)
            _log_load(course_id, grader, result, "token")
            return jsonify({**_served(course_id, grader), "status": "ok",
                            "replaced_version": result["replaced_version"],
                            "removed": result["removed"]})

        @app.get("/api/admin/courses")
        @self.require_admin
        def admin_list_courses():
            """Every course including archived ones, for Manage Courses.

            The student-facing /api/courses deliberately omits archived courses;
            this one shows them, with their submission counts, because the
            point of archiving rather than deleting is that the grades are
            still there.
            """
            return jsonify({
                "courses": [
                    _admin_course_payload(entry)
                    for entry in self.registry.courses(include_deleted=True)
                ],
                "default": self.registry.default_course_id,
            })

        @app.post("/api/admin/courses")
        @self.require_admin
        def admin_add_course():
            """Add Course: upload a package, the server reads its identity.

            No name is typed anywhere.  The package carries <name>, <semester>
            and usually <course_id>, so there is only ever one candidate
            identity for the course being created (plans/multicourse.md,
            decisions 3 and 10).
            """
            if "file" not in request.files:
                return jsonify({"error": "no file"}), 400

            uploaded = request.files["file"]
            staging_root = self.registry.staging_dir("archive")
            archive_path = os.path.join(
                staging_root, os.path.basename(uploaded.filename or "soln_package.zip")
            )
            uploaded.save(archive_path)

            try:
                entry = self.registry.add_course_from_archive(archive_path)
            except CoursePackageError as exc:
                return jsonify(exc.payload()), exc.status
            finally:
                shutil.rmtree(staging_root, ignore_errors=True)

            _log_load(entry.id, self.registry.grader_for(entry.id), {}, "admin")
            return jsonify({"status": "ok", "course": _admin_course_payload(entry)}), 201

        @app.delete("/api/admin/courses/<course_id>")
        @self.require_admin
        def admin_archive_course(course_id):
            """Archive a course.  Its files and every grade stay where they are.

            Not a hard delete, and not a switch that can become one: grades are
            the one thing on this portal that cannot be reconstructed, so
            removing them is a separate, explicitly-worded action that does not
            exist yet.
            """
            try:
                entry = self.registry.archive_course(course_id)
            except CoursePackageError as exc:
                return jsonify(exc.payload()), exc.status

            return jsonify({
                "status": "ok",
                "course": _admin_course_payload(entry),
                "default": self.registry.default_course_id,
            })

        @app.route("/admin/upload", methods=["POST"])
        @self.require_admin
        def upload():
            """Load Course Package, into a course the admin selects.

            Two independent guards, because they catch different mistakes
            (decision 10): the selector catches the admin who picked the wrong
            course, and the id check inside save_uploaded_file catches the one
            who picked the wrong *file* for the right course -- the likelier
            slip, since every archive on disk is called soln_package.zip.
            """
            if "file" not in request.files:
                return {"error": "no file"}, 400

            f = request.files["file"]

            requested = (request.form.get("course_id") or "").strip()
            target_id = requested or self.registry.default_course_id
            entry = self.registry.get(target_id) if target_id else None
            if target_id and entry is None:
                return jsonify({"error": f"Unknown course '{target_id}'."}), 404

            # A placeholder course has never served a package, so its fallback
            # id is not yet load-bearing.  Adopting the package's own id here
            # is what stops "default" from becoming permanent for the first
            # real course on a fresh portal.
            if entry is not None and entry.id_source == ID_SOURCE_FALLBACK:
                staging_root = self.registry.staging_dir("adopt")
                archive_path = os.path.join(
                    staging_root, os.path.basename(f.filename or "soln_package.zip")
                )
                f.save(archive_path)
                f.stream.seek(0)
                try:
                    adopted = self.registry.adopt_authored_id(entry.id, archive_path)
                except CoursePackageError as exc:
                    return jsonify(exc.payload()), exc.status
                finally:
                    shutil.rmtree(staging_root, ignore_errors=True)
                if adopted is not None:
                    entry = adopted
                    target_id = adopted.id

            grader = self.registry.grader_for(target_id) if target_id else self.grader
            result = grader.save_uploaded_file(f, expected_course_id=target_id)

            if isinstance(result, tuple):
                payload, status_code = result
                return jsonify(payload), status_code

            if target_id:
                # The package may have renamed the course (a new course number,
                # a new semester); the id is unchanged, only what it is called.
                self.registry.refresh_display(target_id)
                _log_load(target_id, grader, result, "admin")

            if isinstance(result, dict):
                result = dict(result)
                result["course_id"] = target_id
                result["package_version"] = grader.package_version
            return jsonify(result)
        
        @app.route("/admin/dbviewer", methods=["POST"])
        @self.require_admin
        def dbviewer_api():
            """
            JSON API for Analytics view.
            Accepts: { "sql_query": "SELECT ...", "db": "grade" | "mcp" }
            (db defaults to grade, and may also be given as ?db=).
            Returns: { "columns": [...], "rows": [...], "error": null }
            """

            data = request.get_json(silent=True) or {}
            sql_query = (data.get("sql_query") or "").strip()
            db = data.get("db") or request.args.get("db") or "grade"
            db_path = self.analytics_db_path(db)

            if db_path is None:
                return jsonify({
                    "columns": [],
                    "rows": [],
                    "error": f"Unknown database '{db}'"
                }), 400
            if not sql_query:
                return jsonify({
                    "columns": [],
                    "rows": [],
                    "error": "Please enter a SQL query"
                })
            if not self.is_safe_analytics_sql(sql_query):
                return jsonify({
                    "columns": [],
                    "rows": [],
                    "error": "Only read-only SELECT queries are allowed"
                })

            try:
                conn = self.connect_analytics_db(db_path)
                cursor = conn.cursor()
                cursor.execute(sql_query)

                # Column names
                columns = [desc[0] for desc in cursor.description] if cursor.description else []

                # First 20 rows
                rows = cursor.fetchmany(20)
                conn.close()

                # Timestamp formatting
                if "timestamp" in columns:
                    ts_idx = columns.index("timestamp")
                    formatted = []
                    for row in rows:
                        row = list(row)
                        try:
                            if row[ts_idx]:
                                row[ts_idx] = datetime.fromisoformat(row[ts_idx]).strftime("%Y-%m-%d %H:%M")
                        except Exception:
                            pass
                        formatted.append(tuple(row))
                    rows = formatted

                # Store last query for CSV download, one per database, so a
                # download always comes from the database it was run against.
                session["last_sql" if db == "grade" else f"last_sql_{db}"] = sql_query

                return jsonify({
                    "columns": columns,
                    "rows": rows,
                    "error": None
                })

            except Exception as e:
                return jsonify({
                    "columns": [],
                    "rows": [],
                    "error": f"SQL Error: {str(e)}"
                })

        

        @app.route("/admin/dbviewer/schema")
        @self.require_admin
        def dbviewer_schema():
            """
            Column reference for the Analytics query box.

            Read live from the database rather than from Grader.DB_SCHEMA: older
            databases are patched column-by-column by temp_modify_db, so the
            class attribute is the target schema, not necessarily what this
            particular file holds.

            Takes ?db=grade (the default) or ?db=mcp.

            Returns: { "tables": [ { "name": ..., "columns": [...] }, ... ] }
            """
            db = request.args.get("db") or "grade"
            db_path = self.analytics_db_path(db)
            if db_path is None:
                return jsonify({"tables": [], "error": f"Unknown database '{db}'"}), 400
            try:
                conn = self.connect_analytics_db(db_path)
                cursor = conn.cursor()

                cursor.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
                    "ORDER BY name"
                )
                table_names = [row[0] for row in cursor.fetchall()]

                tables = []
                for name in table_names:
                    # Table names come from sqlite_master, so they cannot be
                    # injected, but PRAGMA takes no bound parameters anyway.
                    cursor.execute(f"PRAGMA table_info('{name}')")
                    columns = [
                        row[1] for row in cursor.fetchall()
                        if (name, row[1]) not in self.SCHEMA_HIDDEN_COLUMNS
                    ]
                    tables.append({"name": name, "columns": columns})

                conn.close()
                return jsonify({"tables": tables, "error": None})

            except Exception as e:
                return jsonify({"tables": [], "error": f"Schema Error: {str(e)}"})

        @app.route("/admin/dbviewer/download")
        @self.require_admin
        def dbviewer_download():
            """
            Download CSV of the last SQL query results, from ?db=grade (the
            default) or ?db=mcp.
            """
            db = request.args.get("db") or "grade"
            db_path = self.analytics_db_path(db)
            if db_path is None:
                return {"error": f"Unknown database '{db}'"}, 400
            sql_query = session.get("last_sql" if db == "grade" else f"last_sql_{db}")

            if not sql_query:
                return {"error": "No query in session"}, 400
            if not self.is_safe_analytics_sql(sql_query):
                return {"error": "Only read-only SELECT queries are allowed"}, 400

            try:
                conn = self.connect_analytics_db(db_path)
                cursor = conn.cursor()
                cursor.execute(sql_query)
                
                # Get column names
                columns = [desc[0] for desc in cursor.description] if cursor.description else []
                
                # Get all rows
                rows = cursor.fetchall()
                conn.close()
                
                # Generate CSV
                output = io.StringIO()
                writer = csv.writer(output)
                
                # Write header
                writer.writerow(columns)
                
                # Write data rows
                writer.writerows(rows)
                
                # Create response
                csv_data = output.getvalue()
                output.close()
                
                response = Response(csv_data, mimetype="text/csv")
                filename = "submissions.csv" if db == "grade" else "mcp_usage.csv"
                response.headers["Content-Disposition"] = f"attachment; filename={filename}"
                return response

            except Exception as e:
                return {"error": f"Download Error: {str(e)}"}, 500

        @app.route("/admin/dbviewer/mcp/delete_before", methods=["POST"])
        @self.require_admin
        def mcp_usage_delete_before():
            """Delete MCP usage rows recorded before a date (decision 9).

            The MCP database only: usage is disposable telemetry, grades are
            not, and no route deletes a submission.  Accepts
            { "before": "YYYY-MM-DD" }; rows strictly before that day, UTC, go.
            """
            data = request.get_json(silent=True) or {}
            before = (data.get("before") or "").strip()
            try:
                day = datetime.strptime(before, "%Y-%m-%d").date()
            except ValueError:
                return jsonify({"error": "Give the date as YYYY-MM-DD."}), 400
            store = McpUsageStore(self.analytics_db_path("mcp"))
            deleted = store.delete_before(day.isoformat())
            print(f"[McpUsage] Deleted {deleted} row(s) recorded before {day.isoformat()}")
            return jsonify({"status": "ok", "deleted": deleted, "before": day.isoformat()})

        @app.route("/admin/submission/<int:sub_id>")
        @self.require_admin
        def submission_detail(sub_id):
            """
            Display detailed view of a single submission.
            """
            try:
                conn = sqlite3.connect(self.grader.db_path)
                conn.row_factory = sqlite3.Row  # Enable column access by name
                cursor = conn.cursor()
                
                cursor.execute("SELECT * FROM submissions WHERE id = ?", (sub_id,))
                row = cursor.fetchone()
                conn.close()
                
                if not row:
                    return {"error": f"Submission {sub_id} not found"}, 404
                
                # Convert row to dictionary
                row_dict = dict(row)

                # Parse solution image paths before formatting
                raw_image_paths_json = row_dict.get("solution_image_paths_json")
                try:
                    solution_image_paths = json.loads(raw_image_paths_json) if raw_image_paths_json else []
                except (json.JSONDecodeError, TypeError):
                    solution_image_paths = []
                
                # Format the row using grader's formatting rules
                formatted_row = self.grader.format_db_entry(row_dict)
                
                return render_template(
                    "admin_submission_detail.html",
                    row=formatted_row,
                    sub_id=sub_id,
                    solution_image_paths=solution_image_paths,
                )
                
            except Exception as e:
                return {"error": f"Error loading submission: {str(e)}"}, 500

        @app.route("/admin/soln_images/<path:filename>")
        @self.require_admin
        def serve_soln_image(filename):
            """
            Serve a student solution image stored in storage_path/soln_images/.
            Only plain filenames are accepted; path separators are rejected.
            """
            import posixpath
            # Reject any attempt to traverse directories
            if posixpath.sep in filename or (os.sep != posixpath.sep and os.sep in filename):
                return {"error": "Invalid filename"}, 400
            images_dir = self.grader.get_soln_images_path()
            return send_from_directory(images_dir, filename)

        @course_bp.post("/api/submission/<unit_name>")
        def make_submission(unit_name):
            """``results.json`` for Gradescope, from the grades that a page or the student's tool kept.

            The scores are worked out here. In a signed unit, only grades that this portal signed are
            taken, and nothing else is ever signed. Nothing is stored.
            """
            request.max_content_length = MAX_SUBMISSION_BYTES
            if unit_name not in self.grader.units:
                return jsonify({"error": "Unknown unit"}), 404
            private_key = None
            if self.grader.unit_metadata.get(unit_name, {}).get("digitalsign"):
                private_key = private_key_from_env()
                if not private_key:
                    return jsonify({"error": "This unit is signed, and the portal has no signing key "
                                             "(LLMGRADER_PRIVATE_KEY is not set). Please tell your instructor."}), 503
            data = request.get_json(silent=True)
            try:
                return jsonify(submission_results.build(
                    self.grader.course_id or "", unit_name, self.grader.units[unit_name],
                    data.get("grades") if isinstance(data, dict) else None, private_key))
            except submission_results.SubmissionResultError as exc:
                return jsonify({"error": str(exc)}), 400

        app.register_blueprint(bp)
        app.register_blueprint(course_bp)
