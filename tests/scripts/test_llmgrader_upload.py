"""``llmgrader_upload`` against a real portal on localhost, and against servers
that misbehave.  See ``plans/portal_repo.md``, 5.0."""

import io
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from llmgrader.app import create_app
from llmgrader.scripts import llmgrader_upload as upload
from llmgrader.scripts.llmgrader_env_vars import build_report

FAKE = "llmgup_" + "A" * 43
QUESTION = """  <question qtag="{qtag}">
    <question_text><![CDATA[<p>{text}</p>]]></question_text>
    <solution><![CDATA[<p>SECRET-SOLUTION</p>]]></solution>
    <grading_notes>SECRET-NOTES</grading_notes>
    <parts><part><part_label>all</part_label><points>1</points></part></parts>
  </question>
"""


def write_course(root: Path, questions: dict[str, str], *, portal="", course_id="alpha") -> None:
    (root / "units").mkdir(parents=True, exist_ok=True)
    element = f"<portal>{portal}</portal>" if portal else ""
    (root / "llmgrader_config.xml").write_text(
        f"<llmgrader><course><course_id>{course_id}</course_id><name>Alpha</name>"
        f"<semester>S</semester>{element}</course><units><unit><name>Unit 1</name>"
        "<source>units/u.xml</source><destination>u.xml</destination></unit></units></llmgrader>",
        encoding="utf-8")
    (root / "units" / "u.xml").write_text(
        '<unit id="u" title="t" version="1.0">\n'
        + "".join(QUESTION.format(qtag=q, text=t) for q, t in questions.items()) + "</unit>\n",
        encoding="utf-8")


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(root),
                    *args], check=True, capture_output=True)


def commit(root: Path) -> None:
    git(root, "add", "-A")
    git(root, "commit", "-m", "x")


@pytest.fixture()
def course(tmp_path, monkeypatch):
    """A committed solutions repo, and the working directory."""
    root = tmp_path / "alpha-soln"
    write_course(root, {"q1": "one", "q2": "two"})
    (root / ".gitignore").write_text("soln_package/\nsoln_package.zip\n", encoding="utf-8")
    git(root, "init")
    commit(root)
    monkeypatch.chdir(root)
    monkeypatch.setenv(upload.TOKEN_ENV, FAKE)
    monkeypatch.setattr(upload, "WAKE_LIMIT_S", 0.5)
    monkeypatch.setattr(upload.Portal.served, "__defaults__", (0.5,))
    monkeypatch.setattr(upload, "RETRY_EVERY_S", 0.05)
    return root


class PortalUnderTest:
    def __init__(self, app, url):
        self.app, self.url = app, url

    def token(self, course_id="alpha") -> str:
        return self.app.test_client().post(
            f"/api/admin/courses/{course_id}/upload-token").get_json()["token"]

    def text(self, qtag="q1") -> str:
        return self.app.registry.grader_for("alpha").units["Unit 1"][qtag]["question_text"]

    def version(self) -> str:
        return self.app.registry.grader_for("alpha").package_version


@pytest.fixture()
def portal(tmp_path, monkeypatch, course):
    storage = tmp_path / "storage"
    for course_id in ("alpha", "beta"):
        package = storage / "courses" / course_id / "soln_pkg"
        package.mkdir(parents=True)
        write_course(package, {"q1": "one", "q2": "two"}, course_id=course_id)
        (package / "u.xml").write_bytes((package / "units" / "u.xml").read_bytes())
    (storage / "courses" / "courses.json").write_text(json.dumps({"default": "alpha", "courses": [
        {"id": c, "name": c, "semester": "S", "created_at": "2026-01-01", "id_source": "authored"}
        for c in ("alpha", "beta")]}), encoding="utf-8")
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(storage))
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "dev-open")
    app = create_app(scratch_dir=str(tmp_path / "scratch"), soln_pkg=None)
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    under_test = PortalUnderTest(app, f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv(upload.TOKEN_ENV, under_test.token())
    yield under_test
    server.shutdown()
    server.server_close()


@pytest.fixture()
def serve():
    """Start a server that answers with *handler(method, path) -> (status, headers, body)*."""
    servers = []

    def start(handler):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def answer(self):
                length = int(self.headers.get("Content-Length") or 0)
                self.rfile.read(length)
                seen.append((self.command, self.path, self.headers.get("Authorization")))
                answer = handler(self.command, self.path)
                if answer is None:            # drop the connection
                    self.close_connection = True
                    return
                status, headers, body = answer
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            do_GET = do_PUT = answer

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{server.server_port}", seen

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def served(units=None, version="2026-01-01.0000000", sha="0") -> bytes:
    return json.dumps({"version": version, "content_sha256": sha, "units": units or {}}).encode()


# ---------------------------------------------------------------------------
# Against a portal
# ---------------------------------------------------------------------------


def test_a_release_is_served_and_read_back(course, portal, capsys, tmp_path):
    write_course(course, {"q1": "ONE", "q2": "two", "q3": "new"})
    commit(course)
    summary = tmp_path / "summary.md"

    assert upload.main(["--portal", portal.url, "--summary", str(summary)]) == upload.OK

    out, err = capsys.readouterr()
    assert portal.text() == "<p>ONE</p>"
    assert f"now serves {portal.version()}" in out
    assert "changed: Unit 1: q1" in out and "added: Unit 1: q3" in out
    text = summary.read_text(encoding="utf-8")
    assert portal.version() in text and "Unit 1: q1" in text
    for shown in (out, err, text):
        assert "SECRET" not in shown and "llmgup_" not in shown

    # Again: the portal has it already.
    assert upload.main(["--portal", portal.url]) == upload.OK
    assert "already serves this content" in capsys.readouterr().out


def test_a_console_that_cannot_show_a_name(course, portal, monkeypatch):
    write_course(course, {"q1": "ONE", "q2": "two", "\u0394-\u03a9": "new"})
    commit(course)
    console = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", console)
    assert upload.main(["--portal", portal.url]) == upload.OK
    assert portal.text() == "<p>ONE</p>"


def test_the_address_can_be_in_the_config(course, portal):
    write_course(course, {"q1": "ONE", "q2": "two"}, portal=portal.url)
    commit(course)
    assert upload.main([]) == upload.OK
    assert portal.text() == "<p>ONE</p>"


def test_a_dry_run_sends_nothing(course, portal, capsys):
    write_course(course, {"q1": "ONE", "q2": "two"})
    commit(course)
    before = portal.version()
    assert upload.main(["--portal", portal.url, "--dry-run"]) == upload.OK
    assert "changed: Unit 1: q1" in capsys.readouterr().out
    assert portal.version() == before and portal.text() == "<p>one</p>"


def test_a_dropped_question_needs_the_option(course, portal, capsys):
    write_course(course, {"q1": "ONE"})
    commit(course)
    assert upload.main(["--portal", portal.url]) == upload.REFUSED
    assert "Unit 1: q2" in capsys.readouterr().err
    assert upload.main(["--portal", portal.url, "--dry-run"]) == upload.REFUSED
    assert portal.text() == "<p>one</p>"
    assert upload.main(["--portal", portal.url, "--allow-removed"]) == upload.OK
    assert portal.text() == "<p>ONE</p>"


def test_the_portal_refuses_a_question_dropped_since_the_check(course, portal, capsys, monkeypatch):
    """The command's own check is for a clear message; the portal decides."""
    write_course(course, {"q1": "ONE"})
    commit(course)
    real = upload.compare_contents

    def misses_it(old, new):
        changes = real(old, new)
        changes.removed.clear()
        return changes
    monkeypatch.setattr(upload, "compare_contents", misses_it)
    assert upload.main(["--portal", portal.url]) == upload.REFUSED
    assert "--allow-removed" in capsys.readouterr().err


def test_uncommitted_changes_are_refused(course, portal, capsys):
    write_course(course, {"q1": "ONE", "q2": "two"})
    assert upload.main(["--portal", portal.url]) == upload.COURSE
    assert "alpha-soln" in capsys.readouterr().err
    assert portal.text() == "<p>one</p>"
    assert upload.main(["--portal", portal.url, "--allow-dirty"]) == upload.OK


def test_a_stray_file_is_not_an_uncommitted_change(course, portal):
    write_course(course, {"q1": "ONE", "q2": "two"})
    commit(course)
    (course / "notes.txt").write_text("todo", encoding="utf-8")
    assert upload.main(["--portal", portal.url]) == upload.OK


def test_sources_outside_git_count_as_uncommitted():
    assert upload.uncommitted({"sources": {"a": "123 (clean)"}}) == []
    assert upload.uncommitted({"sources": {"a": "123 (clean)"}, "inputs_outside_git": 2})
    assert upload.uncommitted({"sources": {"a": "123 (clean)", "b": "4 (1 uncommitted change)"}})


def test_an_invalid_course_is_not_built(course, portal, capsys):
    (course / "units" / "u.xml").write_text("<unit><bogus/></unit>", encoding="utf-8")
    commit(course)
    assert upload.main(["--portal", portal.url]) == upload.COURSE
    assert "u.xml" in capsys.readouterr().err
    assert not (course / "soln_package").exists()


@pytest.mark.parametrize("which", ["wrong", "another course's", "revoked"])
def test_a_refused_token_stops_before_a_build(course, portal, capsys, monkeypatch, which):
    token = {"wrong": lambda: FAKE, "another course's": lambda: portal.token("beta"),
             "revoked": portal.token}[which]()
    if which == "revoked":
        portal.app.test_client().delete("/api/admin/courses/alpha/upload-token")
    monkeypatch.setenv(upload.TOKEN_ENV, token)
    assert upload.main(["--portal", portal.url]) == upload.TOKEN
    out, err = capsys.readouterr()
    assert token not in out + err
    assert not (course / "soln_package").exists()


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("address", [
    "http://portal.example.com", "http://localhost.example.com", "ftp://localhost", "portal.example.com",
    "https://user:pw@portal.example.com", "https://portal.example.com/c/alpha", "https://", "",
])
def test_addresses_refused_before_anything_is_sent(course, address, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("a request was made")
    monkeypatch.setattr(upload.requests, "get", no_network)
    assert upload.main(["--portal", address]) == upload.USAGE


def test_addresses_accepted():
    assert upload.check_portal("https://portal.example.com/") == "https://portal.example.com"
    assert upload.check_portal("http://localhost:5000") == "http://localhost:5000"
    assert upload.check_portal("http://[::1]:5000") == "http://[::1]:5000"


@pytest.mark.parametrize("value", [None, "", "some-mcp-token", FAKE + "\nX: y", FAKE[:-1]])
def test_a_missing_or_malformed_token_is_not_repeated(course, capsys, monkeypatch, value):
    if value is None:
        monkeypatch.delenv(upload.TOKEN_ENV)
    else:
        monkeypatch.setenv(upload.TOKEN_ENV, value)
    assert upload.main(["--portal", "https://portal.example.com"]) == upload.USAGE
    out, err = capsys.readouterr()
    if value:
        assert value not in out + err


def test_there_is_no_option_for_the_token():
    options = {o for action in upload.build_parser()._actions for o in action.option_strings}
    assert not any("token" in option for option in options)


def test_the_token_is_listed_as_sensitive(monkeypatch):
    monkeypatch.setenv(upload.TOKEN_ENV, FAKE)
    assert "LLMGRADER_UPLOAD_TOKEN=llmg" in build_report()
    assert FAKE not in build_report()


def test_outside_a_course(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert upload.main([]) == upload.USAGE
    assert "solutions repo" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Servers that misbehave
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("when", ["GET", "PUT"])
def test_a_redirect_is_not_followed(course, serve, capsys, when):
    other, other_seen = serve(lambda method, path: (200, {}, served()))
    url, seen = serve(lambda method, path: (302, {"Location": other + path}, b"")
                      if method == when else (200, {}, served()))
    assert upload.main(["--portal", url]) == upload.USAGE
    assert other_seen == []
    assert [method for method, _, _ in seen][-1] == when
    assert FAKE not in "".join(capsys.readouterr())


def test_a_netrc_entry_does_not_replace_the_token(course, serve, tmp_path, monkeypatch):
    netrc = tmp_path / "netrc"
    netrc.write_text("machine 127.0.0.1 login someone password else\n", encoding="utf-8")
    monkeypatch.setenv("NETRC", str(netrc))
    url, seen = serve(lambda method, path: (401, {}, b"{}"))
    assert upload.main(["--portal", url]) == upload.TOKEN
    assert seen[0][2] == f"Bearer {FAKE}"


def test_a_sleeping_portal_is_waited_for(course, serve, capsys):
    answers = iter([(503, {}, b""), None])
    url, seen = serve(lambda method, path: next(answers, (200, {}, served())))
    assert upload.main(["--portal", url, "--dry-run"]) == upload.OK
    assert len(seen) == 3
    assert "Waiting for the portal" in capsys.readouterr().out


def test_a_portal_that_never_answers(course, serve, capsys):
    url, _ = serve(lambda method, path: (503, {}, b""))
    assert upload.main(["--portal", url]) == upload.UNCONFIRMED
    assert "did not answer" in capsys.readouterr().err


def test_a_portal_without_the_address(course, serve, capsys):
    url, _ = serve(lambda method, path: (404, {}, b""))
    assert upload.main(["--portal", url]) == upload.USAGE
    assert "0.4.0" in capsys.readouterr().err


def test_success_is_not_reported_without_reading_it_back(course, serve, capsys):
    """The portal says yes and goes on serving the old package."""
    url, seen = serve(lambda method, path: (200, {}, served()))
    assert upload.main(["--portal", url]) == upload.UNCONFIRMED
    out, err = capsys.readouterr()
    assert "now serves" not in out and "did not take effect" in err
    assert [method for method, _, _ in seen] == ["GET", "PUT", "GET"]


def test_a_lost_answer_is_settled_by_reading_back(course, serve, capsys):
    taken = []

    def handler(method, path):
        if method == "PUT":
            taken.append(path)
            return None
        if not taken:
            return 200, {}, served()
        info = json.loads(Path("soln_package/package_info.json").read_text(encoding="utf-8"))
        return 200, {}, served(version=info["version"], sha=info["content_sha256"])

    url, seen = serve(handler)
    assert upload.main(["--portal", url]) == upload.OK
    assert "answer was lost" in capsys.readouterr().out
    assert len(taken) == 1                       # sent once, never again
