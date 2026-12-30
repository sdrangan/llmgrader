"""`grade`, with a small stand-in for the portal. tests/services/test_lab_grade_cli.py in the repository uses the real one."""
import io
import json
import re
import subprocess
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

import pytest

from llmgrader_lab import cli, feedback, grade, grades, portal, skill
from llmgrader_lab.cli import main
from test_lab import LAB, PNG, finish, git, world  # noqa: F401

KEY = "sk-KEY_SENTINEL"
TOKEN = "ghp_TOKEN_SENTINEL"
MODELS = {"default_provider": "openai", "models": [
    {"id": "g-small", "label": "G Small", "provider": "openai", "supports_web_search": True},
    {"id": "g-big", "label": "G Big", "provider": "openai", "supports_web_search": True},
    {"id": "c-small", "label": "C Small", "provider": "anthropic", "supports_web_search": False},
    {"id": "c-big", "label": "C Big", "provider": "anthropic", "supports_web_search": False}],
    "tier_defaults": {"openai": {"simple": "g-small", "standard": "g-small", "complex": "g-big"},
                      "anthropic": {"simple": "c-small", "standard": "c-small", "complex": "c-big"}}}


def lab_item(**more):
    return {"required": True, "tools": [], "preferred_tier": None, "preferred_model_resolved": None,
            "parts": [{"part_label": "all", "points": 10}],
            "submission": {"sources": ["github", "folder"], "files": [
                {"id": f["id"], "path": f["path"], "alt": f.get("alt", "")} for f in LAB["files"]]}, **more}


class FakePortal:
    def __init__(self):
        self.items = {"KDE lab": lab_item()}
        self.digitalsign = False
        self.started, self.asked, self.signed = [], [], []
        self.replies = {}           # job id: the answers to come. The last one stays
        self.next = [{"status": "queued"}, {"status": "running", "progress": {"stage": "thinking"}}, self.done()]
        self.start_answer = None    # (status, body), in place of a job
        self.redirect = None
        self.drop = 0               # start this many jobs without answering
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, status, body):
                data = json.dumps(body).encode()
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
                    return self.answer(200, MODELS)
                if path == "/c/alpha/api/question/lab/one":
                    return self.answer(200, {"unit": "Unit 1", "qtag": next(iter(fake.items))})
                if path == "/c/alpha/unit/Unit 1":
                    return self.answer(200, {"items": fake.items, "digitalsign": fake.digitalsign})
                job = path.rsplit("/", 1)[-1]
                left = fake.replies.get(job)
                if not left:
                    return self.answer(404, {"error": "Unknown grading job"})
                self.answer(200, left.pop(0) if len(left) > 1 else left[0])

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                if self.path.endswith("/api/sign/Unit%201"):
                    fake.signed.append(json.loads(raw)["results_json"])
                    return self.answer(200, {"signature": "SIGNED"})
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
        self.question = f"{self.url}/c/alpha/q/lab/one"

    @staticmethod
    def done(points=8, **more):
        return {"status": "done", "result": "partial", "points": points, "max_points": 10, "feedback": "Label the axes.",
                "full_explanation": "The plot has no labels.", "finished_at": "2026-12-30T12:00:00+00:00", **more}


@pytest.fixture
def fake(monkeypatch):
    p = FakePortal()
    monkeypatch.setattr(grade, "POLL", 0.01)
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    for name in ("ANTHROPIC_API_KEY", grade.GITHUB_TOKEN, "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    yield p
    p.server.shutdown()
    p.server.server_close()


def publish(world, fake, **more):  # noqa: F811
    (world / "course/labs/kde/lab.json").write_text(json.dumps({**LAB, "portal_url": fake.question, **more}))


@pytest.fixture
def ready(world, fake, capsys):  # noqa: F811
    """A finished and pushed lab, on the portal."""
    publish(world, fake)
    d = finish(world)
    capsys.readouterr()
    return d


def test_a_lab_is_graded_from_its_link(ready, fake, world, capsys):  # noqa: F811
    assert main(["grade", "labs/kde", "--yes", "--feedback", "feedback.html"]) == 0
    out = capsys.readouterr().out
    (fields, files), = fake.started
    assert files is None and fields == {
        "unit": "Unit 1", "qtag": "KDE lab", "part_label": "all", "model": "g-small", "provider": "openai",
        "student_solution": "https://github.com/stu/works/tree/main/labs/kde", "api_key": KEY, "timeout": 120,
        "source": "github"}
    assert "8 of 10 points" in out and "Label the axes." in out and "The plot has no labels." in out
    assert "Thinking" in out and "\x1b" not in out
    page = (world / "work/feedback.html").read_text(encoding="utf-8")
    assert "8 of 10 points" in page and "Label the axes." in page and "<script" not in page
    # The key is only in the request.
    kept = [p for p in world.rglob("*") if p.is_file() and b"KEY_SENTINEL" in p.read_bytes()]
    assert kept == [] and "KEY_SENTINEL" not in out
    status = subprocess.run(["git", "status", "--porcelain"], cwd=ready, capture_output=True, text=True).stdout
    assert ".llmgrader" not in status


def test_nothing_is_paid_for_twice(ready, fake, capsys):
    run = ["grade", "labs/kde", "--yes"]
    assert main(run) == 0 and main(run) == 0
    assert len(fake.started) == 1 and "not graded again" in capsys.readouterr().out
    assert main([*run, "--model", "g-small"]) == 0
    assert len(fake.started) == 1
    assert main([*run, "--model", "complex"]) == 0
    assert fake.started[-1][0]["model"] == "g-big"
    assert main([*run, "--regrade"]) == 0
    assert len(fake.started) == 3
    (ready / "lab.py").write_text("y = 2\n")
    assert main(run) == 1, "it is not committed"
    assert "Nothing was graded" in capsys.readouterr().out and len(fake.started) == 3
    git(ready, "commit", "-am", "more")
    git(ready, "push")
    assert main(run) == 0
    assert len(fake.started) == 4


def test_it_asks_first(ready, fake, capsys, monkeypatch):
    assert main(["grade", "labs/kde"]) == 2, "nobody is there to ask"
    assert "--yes" in capsys.readouterr().err
    monkeypatch.setattr("sys.stdin", type("In", (io.StringIO,), {"isatty": lambda self: True})("\n"))
    assert main(["grade", "labs/kde"]) == 1
    assert "1 paid grade." in capsys.readouterr().out
    assert main(["grade", "labs/kde", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "G Small" in out and "OPENAI_API_KEY" in out and "127.0.0.1" in out
    assert fake.started == [] and not (ready / ".llmgrader").exists()


def test_a_failed_check_costs_nothing(ready, fake, capsys):
    (ready / "plots/scatter.png").unlink()
    assert main(["grade", "labs/kde", "--yes"]) == 1
    assert "plots/scatter.png: not found" in capsys.readouterr().out
    assert fake.started == [] == fake.asked


def test_a_stopped_run_is_picked_up(ready, fake, capsys, monkeypatch):
    def stop(self):
        raise KeyboardInterrupt
    with monkeypatch.context() as m:
        m.setattr(feedback.Live, "tick", stop)
        assert main(["grade", "labs/kde", "--yes"]) == 130
    assert "not paid for again" in capsys.readouterr().out
    assert main(["grade", "labs/kde", "--yes"]) == 0
    assert len(fake.started) == 1 and "8 of 10 points" in capsys.readouterr().out
    assert main(["grade", "labs/kde", "--yes"]) == 0 and len(fake.started) == 1


def test_a_stopped_run_of_older_work_is_left(ready, fake, capsys, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(feedback.Live, "tick", lambda self: (_ for _ in ()).throw(KeyboardInterrupt))
        main(["grade", "labs/kde", "--yes"])
    (ready / "lab.py").write_text("y = 2\n")
    git(ready, "commit", "-am", "more")
    git(ready, "push")
    fake.next = [fake.done(9)]
    assert main(["grade", "labs/kde", "--yes"]) == 0
    assert len(fake.started) == 2 and "9 of 10 points" in capsys.readouterr().out


def test_a_job_that_the_portal_forgot_is_graded_again(ready, fake, capsys, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(feedback.Live, "tick", lambda self: (_ for _ in ()).throw(KeyboardInterrupt))
        main(["grade", "labs/kde", "--yes"])
    fake.replies.clear()
    assert main(["grade", "labs/kde"]) == 2, "it is a new paid grade, so it asks"
    assert main(["grade", "labs/kde", "--yes"]) == 0 and len(fake.started) == 2


def test_a_lost_answer_does_not_start_a_second_job(ready, fake):
    fake.drop = 1
    assert main(["grade", "labs/kde", "--yes"]) == 0
    assert len(fake.started) == 1


@pytest.mark.parametrize("end, says", [
    ({"status": "incomplete", "file_problems": ["lab.py was not found"]}, "lab.py was not found"),
    ({"status": "timed_out"}, "--timeout 240"),
    ({"status": "error", "error": "It broke"}, "It broke"),
    ({"status": "done", "result": "error", "full_explanation": f"Incorrect API key: {KEY}"}, "restart it after a change"),
    ({"status": "done", "full_explanation": portal.NO_KEY, "feedback": "A key is needed"}, "Set OPENAI_API_KEY"),
])
def test_what_is_not_a_grade_is_not_saved_as_one(ready, fake, capsys, end, says):
    fake.next = [end]
    assert main(["grade", "labs/kde", "--yes", "--create_submission"]) == 1
    out = capsys.readouterr().out
    assert says in " ".join(out.split()) and "KEY_SENTINEL" not in out and "No zip was made" in out
    assert "KEY_SENTINEL" not in (ready / ".llmgrader/grades.json").read_text()
    fake.next = [fake.done()]
    assert main(["grade", "labs/kde", "--yes"]) == 0 and len(fake.started) == 2


def test_a_refusal_by_the_portal(ready, fake, capsys):
    fake.start_answer = (403, {"error": "This question does not take a link."})
    assert main(["grade", "labs/kde", "--yes"]) == 1
    assert "does not take a link" in capsys.readouterr().out


def test_no_key(ready, fake, capsys, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    assert main(["grade", "labs/kde", "--dry-run"]) == 0
    assert "OPENAI_API_KEY is not set" in capsys.readouterr().out
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant")
    assert main(["grade", "labs/kde", "--yes"]) == 0
    assert (fake.started[0][0]["model"], fake.started[0][0]["api_key"]) == ("c-small", "sk-ant")
    # A model of the other provider never gets this key.
    assert main(["grade", "labs/kde", "--yes", "--model", "g-big"]) == 0
    assert fake.started[1][0]["api_key"] == ""


def test_the_courses_own_model(ready, fake):
    fake.items["KDE lab"].update(preferred_model_resolved="c-big")
    assert main(["grade", "labs/kde", "--yes"]) == 0
    fake.items["KDE lab"].update(preferred_tier="complex")
    assert main(["grade", "labs/kde", "--yes", "--regrade"]) == 0
    assert [f["model"] for f, _ in fake.started] == ["c-big", "g-big"]
    assert main(["grade", "labs/kde", "--yes", "--model", "nope"]) == 2


# ----------------------------------------------------------------- the address

@pytest.mark.parametrize("url", ["http://portal.example/c/a/q/u/q", "https://portal.example/c/a", "ftp://x/c/a/q/u/q", "",
                                 "https://me:pw@portal.example/c/a/q/u/q", "https://[x/c/a/q/u/q"])
def test_an_address_that_gets_no_key(url):
    with pytest.raises(portal.PortalError):
        portal.parse_address(url)


def test_an_address():
    a = portal.parse_address("https://p.example/x/c/alpha/q/unit%201/two-path/")
    assert (a.course_url, a.unit, a.question, a.host) == ("https://p.example/x/c/alpha", "unit 1", "two-path", "p.example")


def test_a_redirect_is_not_followed(ready, fake, capsys):
    other = FakePortal()
    fake.redirect = other.question
    assert main(["grade", "labs/kde", "--yes"]) == 2
    assert other.asked == [] and other.started == []
    other.server.shutdown()


def test_a_lab_with_no_address(world, fake, capsys):  # noqa: F811
    finish(world)
    assert main(["grade", "labs/kde", "--yes"]) == 2
    assert "does not say where the portal is" in capsys.readouterr().err


# ------------------------------------------------------------ parts and uploads

TWO = {"format": 2, "lab": "kde", "title": "KDE", "sources": ["folder"], "parts": [
    {"id": "points", "title": "Points", "files": [{"id": "a", "path": "a.py"}]},
    {"id": "width-2", "title": "Width", "files": [{"id": "b", "path": "b.py"}]}]}


def two_questions(fake):
    def item(path):
        return lab_item(submission={"sources": ["folder"], "files": [{"id": "x", "path": path, "alt": ""}]})
    fake.items = {"Points": item("a.py"), "Width (2)": item("b.py")}


@pytest.fixture
def loose(tmp_path, fake, monkeypatch, capsys):
    """A lab of two questions, uploaded from a folder that is in no repository."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    d = tmp_path / "lab"
    d.mkdir()
    (d / "lab.json").write_text(json.dumps({**TWO, "portal_url": fake.question}))
    (d / "a.py").write_bytes(b"a = 1\r\n")
    (d / "b.py").write_bytes(b"b = 1\n")
    (d / "private.txt").write_text("not asked for")
    two_questions(fake)
    monkeypatch.chdir(d)
    return d


def test_an_upload_sends_only_what_is_asked_for(loose, fake, capsys):
    assert main(["grade", "--yes"]) == 0
    assert [(f["qtag"], f["source"], f["student_solution"], files) for f, files in fake.started] == [
        ("Points", "folder", "", {"a.py": b"a = 1\r\n"}), ("Width (2)", "folder", "", {"b.py": b"b = 1\n"})]
    (loose / "b.py").write_text("b = 2\n")
    assert main(["grade", "--yes"]) == 0
    assert [f["qtag"] for f, _ in fake.started] == ["Points", "Width (2)", "Width (2)"]


def test_the_zip(loose, fake, capsys):
    fake.digitalsign = True
    assert main(["grade", "--part", "1", "--yes", "--create_submission"]) == 0
    out = capsys.readouterr().out
    assert "no grade for Width (2)" in out and "Nothing is handed in yet" in out
    (loose / "a.py").write_text("a = 3\n")          # after the grade: the zip has what was graded
    assert main(["grade", "--part", "width-2", "--yes", "--create_submission", "hand in.zip"]) == 0
    assert "From an earlier run" in capsys.readouterr().out
    z = zipfile.ZipFile(loose / "hand in.zip")
    assert z.namelist() == ["results.json", "results.txt", "signature.txt", "files/Points/a.py", "files/Width (2)/b.py"]
    assert z.read("files/Points/a.py") == b"a = 1\r\n" and z.read("results.json").decode() == fake.signed[-1]
    results = json.loads(z.read("results.json"))
    assert list(results) == ["score", "output", "course_id", "tests"]
    assert (results["score"], results["course_id"]) == (16, "alpha")
    assert results["tests"][0] == {"name": "Points", "score": 8, "max_score": 10, "output":
                                   "[all] Feedback: Label the axes.\n[all] Explanation: The plot has no labels."}
    assert len(fake.started) == 2


def test_no_zip_for_a_unit_with_other_questions(loose, fake, capsys):
    fake.items["Homework"] = lab_item(submission=None)
    assert main(["grade", "--yes", "--create_submission"]) == 2
    assert "Homework" in capsys.readouterr().err and fake.started == []
    fake.items["Homework"]["required"] = False
    assert main(["grade", "--yes", "--create_submission"]) == 0


def test_a_part_of_one_question(loose, fake):
    (loose / "lab.json").write_text(json.dumps({
        "format": 2, "lab": "kde", "sources": ["folder"], "portal_url": fake.question, "parts": [
            {"id": "one", "title": "One", "labels": ["1", "2"], "files": [
                {"id": "a", "path": "a.py", "parts": ["1"]}, {"id": "b", "path": "b.py", "parts": ["2"]}]}]}))
    fake.items = {"One": lab_item(parts=[{"part_label": "1", "points": 4}, {"part_label": "2", "points": 6}], submission={
        "sources": ["folder"], "files": [{"id": "a", "path": "a.py", "alt": "", "parts": ["1"]},
                                         {"id": "b", "path": "b.py", "alt": "", "parts": ["2"]}]})}
    (loose / "b.py").unlink()
    assert main(["grade", "--yes"]) == 1
    assert main(["grade", "--part", "1", "--yes"]) == 0
    fields, files = fake.started[0]
    assert fields["part_label"] == "1" and list(files) == ["a.py"]


def test_a_private_repository(ready, world, fake, capsys, monkeypatch):  # noqa: F811
    publish(world, fake, sources=["private-github"])
    fake.items["KDE lab"]["submission"]["sources"] = ["private-github"]
    main(["start", "../course/labs/kde"])
    git(world / "work", "add", ".")
    git(world / "work", "commit", "-m", "new")
    git(world / "work", "push")
    monkeypatch.setattr(cli, "is_public", lambda url: False)
    assert main(["grade", "labs/kde", "--yes"]) == 2
    assert grade.GITHUB_TOKEN in capsys.readouterr().err and fake.started == []
    monkeypatch.setenv(grade.GITHUB_TOKEN, TOKEN)
    fake.next = [fake.done(feedback=f"I saw {TOKEN}")]
    assert main(["grade", "labs/kde", "--yes", "--feedback", "f.html"]) == 0
    fields, _ = fake.started[0]
    assert fields["source"] == "private-github" and fields["github_token"] == {"repository": "stu/works", "token": TOKEN}
    assert "SENTINEL" not in capsys.readouterr().out
    assert [p for p in world.rglob("*") if p.is_file() and b"_SENTINEL" in p.read_bytes()] == []


# -------------------------------------------------------------------- projects

@pytest.fixture
def repo(ready, world, fake):  # noqa: F811
    fake.items = {"Proposal": {"required": True, "tools": ["web_search"], "parts": [{"part_label": "all", "points": 10}],
                               "preferred_tier": "complex"}}
    git(world / "work", "add", ".")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=world / "work").returncode:
        git(world / "work", "commit", "-m", "all")
        git(world / "work", "push")
    return world / "work"


def test_a_project_sends_its_link(repo, fake, capsys, monkeypatch):
    (repo / "huge.bin").write_text("not in Git")
    monkeypatch.chdir(repo / "labs")
    run = ["grade", "--question", fake.question, "--yes"]
    assert main(run) == 0
    out = capsys.readouterr().out
    (fields, files), = fake.started
    assert files is None and "source" not in fields and "github_token" not in fields
    assert fields["student_solution"] == "https://github.com/stu/works" and fields["model"] == "g-big"
    assert fields["timeout"] == 300
    assert "huge.bin" in out and "you pushed 0 min ago" in out
    assert main(run) == 0 and len(fake.started) == 1
    assert main([*run, "--message", "See docs/"]) == 0
    assert fake.started[1][0]["student_solution"] == "See docs/\n\nhttps://github.com/stu/works"
    assert (repo / ".llmgrader/grades.json").is_file()


def test_a_project_has_to_be_on_github(repo, fake, capsys, monkeypatch):
    run = ["grade", "--question", fake.question, "--yes"]
    (repo / "labs/kde/lab.py").write_text("changed")
    assert main(run) == 1 and "Not committed: labs/kde/lab.py" in capsys.readouterr().out
    git(repo, "commit", "-am", "x")
    assert main(run) == 1 and "git push" in capsys.readouterr().out
    git(repo, "push")
    monkeypatch.setattr(cli, "is_public", lambda url: False)
    assert main(run) == 1 and "has to be public" in capsys.readouterr().out
    assert fake.started == []


def test_another_branch_or_a_folder_is_in_the_link(repo, fake):
    assert main(["grade", "labs", "--question", fake.question, "--yes"]) == 0
    git(repo, "switch", "-c", "draft")
    git(repo, "push", "-u", "origin", "draft")
    assert main(["grade", "--question", fake.question, "--yes"]) == 0
    assert [f["student_solution"] for f, _ in fake.started] == [
        "https://github.com/stu/works/tree/main/labs", "https://github.com/stu/works/tree/draft"]


def test_claude_cannot_read_a_project_yet(repo, fake, capsys, monkeypatch):
    run = ["grade", "--question", fake.question, "--dry-run"]
    assert main([*run, "--model", "c-big"]) == 2
    assert "g-small, g-big" in capsys.readouterr().err
    monkeypatch.delenv("OPENAI_API_KEY")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant")
    assert main(run) == 0
    assert "G Big, with no key of yours: OPENAI_API_KEY is not set" in capsys.readouterr().out


def test_a_question_of_another_kind(repo, fake, capsys):
    fake.items["Proposal"]["tools"] = []
    assert main(["grade", "--question", fake.question, "--yes"]) == 2
    assert "Answer it on the portal" in capsys.readouterr().err


# ------------------------------------------------------------ what is written

@pytest.mark.parametrize("option", [["--feedback", "lab.py"], ["--create_submission", "lab.py"], ["--feedback", "no/f.html"]])
def test_an_option_cannot_overwrite_the_work(ready, fake, option):
    assert main(["grade", "labs/kde", "--yes", *option]) == 2
    assert fake.asked == []


def test_saved_grades_that_cannot_be_read(ready, fake, capsys):
    (ready / ".llmgrader").mkdir()
    (ready / ".llmgrader/grades.json").write_text("{")
    assert main(["grade", "labs/kde", "--yes"]) == 2
    assert "cannot be read" in capsys.readouterr().err and fake.started == []


def test_the_score_is_the_better_of_all_and_the_parts():
    item = {"parts": [{"part_label": "a", "points": 4}, {"part_label": "b", "points": 6}]}
    g = lambda p, m, f: {"points": p, "max_points": m, "feedback": f, "full_explanation": ""}  # noqa: E731
    assert (grades.score(item, {}).points, grades.score(item, {}).out_of) == (0, 10)
    parts = {"a": g(4.0, 4, "A"), "b": g(3.5, 6, "B")}
    s = grades.score(item, parts)
    assert (s.points, s.out_of, s.feedback) == (7.5, 10, "[a] A\n[b] B")
    s = grades.score(item, {**parts, "all": g(8, 10, "All")})
    assert (s.points, s.feedback, s.output) == (8, "All", "[all] Feedback: All\n[all] Explanation: ")
    assert repr(grades.score(item, {"a": g(4.0, 4, "A")}).points) == "4"


# -------------------------------------------------------------- what is shown

class Screen(io.StringIO):
    tty = False

    def isatty(self):
        return self.tty


def test_it_never_looks_hung():
    now = [0.0]
    out = Screen()
    live = feedback.Live("Points", out, lambda: now[0])
    for _ in range(25):
        live.update({"status": "running"})
        now[0] += 1
    live.update({"status": "running", "progress": {"stage": "rubric", "item": 3, "items": 8}})
    lines = out.getvalue().splitlines()
    assert lines == ["  0:00  Grading", "  0:10  Grading", "  0:20  Grading", "  0:25  Checking rubric item 3 of 8"]
    out = Screen()
    out.tty = True
    live = feedback.Live("Points", out, lambda: now[0])
    live.update({"status": "queued"})
    now[0] += 65
    live.tick()
    live.close()
    assert "Waiting to start" in out.getvalue() and "1:05" in out.getvalue() and out.getvalue().endswith("\r\x1b[K")


def test_thinking_is_shown_once_and_cannot_move_the_cursor():
    out = Screen()
    live = feedback.Live("Points", out)
    live.update({"status": "running", "thinking": "First. Sec"})
    live.update({"status": "running", "thinking": "First. Second\x1b[2J one. Third"})
    live.finish({"thinking": "First. Second\x1b[2J one. Third"})
    said = [line for line in out.getvalue().splitlines() if "|" in line]
    assert said == ["  | First.", "  | Second[2J one.", "  | Third"]


def test_the_page_has_no_html_of_the_model():
    page = feedback.page("A <b>", [{"heading": "Q", "score": "1 of 2", "about": ["x"], "explanation": "", "feedback":
        "**Bold** and `a<b` <img src=x onerror=alert(1)>\n\n- one\n  - two\n- three\n\n```\n<script>\n```\n"
        "[ok](https://a.b/c) [bad](javascript:alert(1)) 2*3*4\n\n3. third"}])
    assert "<strong>Bold</strong>" in page and "<code>a&lt;b</code>" in page and "&lt;img" in page
    assert "<img" not in page and "<script" not in page and 'href="javascript' not in page
    assert '<a href="https://a.b/c"' in page and "2*3*4" in page and '<ol start="3">' in page
    for tag in ("ul", "li", "ol", "p"):
        assert len(re.findall(rf"<{tag}[ >]", page)) == page.count(f"</{tag}>"), tag
    math = feedback.page("A", [{"heading": "Q", "score": "", "about": [], "explanation": "", "feedback": r"So \(a*b*c < d\)."}])
    assert r"\(a*b*c &lt; d\)" in math and math.count("<script") == 1


# ------------------------------------------------------------------- the skill

def test_start_brings_the_skill(world, capsys):  # noqa: F811
    main(["start", "../course/labs/kde"])
    at = world / "work/.claude/skills/llmgrader-submit/SKILL.md"
    assert at.read_text(encoding="utf-8") == skill.shipped() and "Submit this for grading" in capsys.readouterr().out
    # An older copy that nobody edited is replaced, and an edited one is left alone.
    at.write_text("old", encoding="utf-8")
    (at.parent / skill.MARK).write_text(skill._hash("old"))
    assert main(["agent_setup", "."]) == 0 and at.read_text(encoding="utf-8") == skill.shipped()
    at.write_text("mine", encoding="utf-8")
    assert main(["agent_setup"]) == 0 and at.read_text(encoding="utf-8") == "mine"
    assert "Left alone" in capsys.readouterr().out


def test_the_skill_names_only_options_that_exist(capsys):
    text = skill.shipped()
    for command in set(re.findall(r"llmgrader_lab (\w+)", text)) - {"is"}:
        with pytest.raises(SystemExit) as e:
            main([command, "--help"])
        assert e.value.code == 0
    capsys.readouterr()
    with pytest.raises(SystemExit):
        main(["grade", "--help"])
    has = capsys.readouterr().out
    for option in set(re.findall(r"--[a-z][a-z_-]+", text)):
        assert option in has, option
    for name in (*grade.KEYS.values(), grade.GITHUB_TOKEN):
        assert name in text


def test_check_says_how_to_grade_from_here(ready, capsys):
    assert main(["check", "labs/kde"]) == 0
    assert "llmgrader_lab grade labs/kde\n" in capsys.readouterr().out.replace("\\", "/")
