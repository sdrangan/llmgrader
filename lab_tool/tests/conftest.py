"""A student's folder beside a course repository, with a local Git "GitHub" and a small stand-in for the portal.

tests/services/test_work_tool.py in the repository uses the real portal.
"""
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote
from xml.sax.saxutils import escape, quoteattr

import pytest

from llmgrader_lab import grade, keys, repo, rules
from llmgrader_lab.answers import GITHUB_TOKEN
from llmgrader_lab.cli import main

PNG = b"\x89PNG\r\n\x1a\n"
KEY = "sk-KEY_SENTINEL"
TOKEN = "ghp_TOKEN_SENTINEL"
MODELS = {"default_provider": "openai", "models": [
    {"id": "g-small", "label": "G Small", "provider": "openai", "supports_web_search": True},
    {"id": "g-big", "label": "G Big", "provider": "openai", "supports_web_search": True},
    {"id": "c-small", "label": "C Small", "provider": "anthropic", "supports_web_search": False},
    {"id": "c-big", "label": "C Big", "provider": "anthropic", "supports_web_search": False}],
    "tier_defaults": {"openai": {"simple": "g-small", "standard": "g-small", "complex": "g-big"},
                      "anthropic": {"simple": "c-small", "standard": "c-small", "complex": "c-big"}}}


class FakePortal:
    def __init__(self):
        self.items = {}
        self.unit = "Unit 1"
        self.started, self.asked, self.submitted = [], [], []
        self.replies = {}           # job id: the answers to come. The last one stays
        self.next = [{"status": "queued"}, {"status": "running", "progress": {"stage": "thinking"}}, self.done()]
        self.start_answer = None    # (status, body), in place of a job
        self.redirect = None
        self.header_keys = []       # the companies whose key a cloud session added
        self.refusal = ""         # what it says of the grades that are sent back
        self.drop = 0               # start this many jobs without answering
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, status, body):
                data = json.dumps(body, sort_keys=True).encode()        # as Flask does
                self.send_response(status)
                if fake.redirect:
                    self.send_header("Location", fake.redirect)
                self.send_header("Set-Cookie", "session=s1; Path=/")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                fake.asked.append((self.path, dict(self.headers)))
                path = unquote(self.path)
                if fake.redirect:
                    return self.answer(302, {})
                if path == "/api/models":
                    return self.answer(200, {**MODELS, "header_keys": fake.header_keys})
                if path == f"/c/alpha/unit/{fake.unit}":
                    links = {q: f"/c/alpha/q/one/{n}" for n, q in enumerate(fake.items)}
                    return self.answer(200, {"items": fake.items, "qtags": list(fake.items), "links": links})
                job = path.rsplit("/", 1)[-1]
                left = fake.replies.get(job)
                if not left:
                    return self.answer(404, {"error": "Unknown grading job"})
                self.answer(200, left.pop(0) if len(left) > 1 else left[0])

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                if unquote(self.path) == f"/c/alpha/api/submission/{fake.unit}":
                    fake.submitted.append(json.loads(raw)["grades"])
                    if fake.refusal:
                        return self.answer(400, {"error": fake.refusal})
                    return self.answer(200, {"results_json": "{}", "results_txt": "text", "signature": "SIGNED", "questions": [
                        {"qtag": q, "score": 8 if q in fake.submitted[-1] else 0, "max_score": 10} for q in fake.items]})
                files = None
                if self.headers["Content-Type"].startswith("multipart/"):
                    edge = self.headers["Content-Type"].split("boundary=")[1].encode()
                    pieces = [p.split(b"\r\n\r\n", 1)[1][:-2] for p in raw.split(b"--" + edge)[1:-1]]
                    fields = json.loads(pieces[0])
                    files = dict(zip(fields.pop("paths"), pieces[1:]))
                else:
                    fields = json.loads(raw)
                if fake.start_answer:
                    return self.answer(*fake.start_answer)
                running = [j for j, f, c in fake.jobs if c == self.headers.get("Cookie") and c]
                if fake.lost and running:
                    return self.answer(409, {"status": "already_running", "job_id": running[-1], **fields})
                job = f"j{len(fake.started) + 1}"
                fake.started.append((fields, files))
                fake.jobs.append((job, fields, self.headers.get("Cookie")))
                fake.replies[job] = [dict(r) for r in fake.next]
                if fake.drop:
                    fake.drop, fake.lost = 0, True
                    self.close_connection = True
                    return None
                self.answer(202, {"job_id": job, "status": "queued"})

        self.jobs, self.lost = [], False
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    @staticmethod
    def done(points=8, **more):
        return {"status": "done", "result": "partial", "points": points, "max_points": 10, "feedback": "Label the axes.",
                "full_explanation": "The plot has no labels.", "finished_at": "2026-12-30T12:00:00+00:00", "signed": {"signature": "S"}, **more}


def git(cwd, *a):
    subprocess.run(["git", "-c", "user.name=s", "-c", "user.email=s@x", *a], cwd=cwd, check=True, capture_output=True)


def push(d, message="work"):
    git(d, "add", ".")
    git(d, "commit", "-m", message)
    git(d, "push", "-u", "origin", "main")


def ready(*names):
    """0 if the answers are ready to be graded, as `grade` says it before anything is paid for."""
    return main(["grade", *names, "--dry-run"])


def typed(**more):
    return {"required": True, "tools": [], "question_text": "<p>Why?</p>", "parts": [{"part_label": "all", "points": 10}],
            "preferred_tier": None, "preferred_model_resolved": None, **more}


def lab(part, checks_file=None, sources=("github",), **more):
    """A lab question as the portal sends it, from {id, files, checks, labels}."""
    labels = part.get("labels") or ["all"]
    found = typed(parts=[{"part_label": p, "points": 10 // len(labels)} for p in labels], submission={
        "sources": list(sources), "part": part["id"], "files": [{"alt": "", "description": "", **f} for f in part["files"]]}, **more)
    if part.get("checks"):
        found["checks"] = {**part["checks"], "part": part["id"],
                           "hash": rules.checks_hash([rules.file_hash("checks.py", text.encode()) for text in
                                                      ([checks_file] if isinstance(checks_file, str) else checks_file)])}
    return found


def project(**more):
    return typed(tools=["web_search"], preferred_tier="complex", **more)


class World:
    """course/ is the course repository, work/ the student's, and hub.git what is on GitHub."""

    def __init__(self, root, portal):
        self.root, self.portal = root, portal
        self.course, self.work = root / "course", root / "work"

    def publish(self, folder, items, files=None, **answers):
        """Put a unit in the course repository, and on the portal. *answers* are entries, by qtag."""
        self.portal.items = items
        at = self.course / folder
        at.mkdir(parents=True, exist_ok=True)
        entries = ""
        for qtag, item in items.items():
            kind = "folder" if item.get("submission") else "link" if item["tools"] else "response_file"
            value = {"folder": ".", "link": "", "response_file": f"{qtag.lower().replace(' ', '-')}.md"}[kind]
            kind, value = answers.get(qtag, (kind, value))
            entries += f"  <question qtag={quoteattr(qtag)}>\n    <{kind}>{escape(value)}</{kind}>\n  </question>\n"
        (at / "responses.xml").write_text(
            f'<responses portal="{self.portal.url}" course="alpha" unit={quoteattr(self.portal.unit)}>\n{entries}</responses>\n', encoding="utf-8")
        for name, data in (files or {}).items():
            (at / name).parent.mkdir(parents=True, exist_ok=True)
            (at / name).write_bytes(data if isinstance(data, bytes) else data.encode())
        return self.work / folder

    def start(self, folder, items, files=None, **answers):
        at = self.publish(folder, items, files, **answers)
        assert main(["start", f"../course/{folder}"]) == 0
        return at


@pytest.fixture
def fake(monkeypatch, tmp_path_factory):
    p = FakePortal()
    for name in ("HOME", "USERPROFILE"):        # no test reads or writes the keys of the person who runs it
        monkeypatch.setenv(name, str(tmp_path_factory.mktemp("home")))
    monkeypatch.delenv("CLAUDE_CODE_REMOTE", raising=False)
    monkeypatch.setattr(keys, "in_windows", dict)
    monkeypatch.setattr(keys, "has_screen", lambda: False)      # no test opens a real window
    monkeypatch.setattr(grade, "POLL", 0.01)
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    for name in ("ANTHROPIC_API_KEY", GITHUB_TOKEN, "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    yield p
    p.server.shutdown()
    p.server.server_close()


@pytest.fixture
def world(tmp_path, monkeypatch, fake):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setattr(repo, "is_public", lambda url: True)
    (tmp_path / "course").mkdir()
    git(tmp_path / "course", "init", "-b", "main")
    git(tmp_path, "init", "--bare", "-b", "main", "hub.git")
    hub = (tmp_path / "hub.git").as_uri()
    for url in ("https://github.com/stu/works", "https://github.com/stu/works.git"):
        git(tmp_path, "config", "--global", "--add", f"url.{hub}.insteadOf", url)
    git(tmp_path, "clone", "https://github.com/stu/works", "work")
    git(tmp_path / "work", "remote", "set-url", "origin", "https://github.com/stu/works.git")
    git(tmp_path / "work", "checkout", "-B", "main")
    monkeypatch.chdir(tmp_path / "work")
    return World(tmp_path, fake)


@pytest.fixture
def loose(world, monkeypatch):
    """The same student without Git."""
    (world.root / "mine").mkdir()
    monkeypatch.chdir(world.root / "mine")
    world.work = world.root / "mine"
    return world
