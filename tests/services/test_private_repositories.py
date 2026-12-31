"""Files from a private GitHub repository, read with the student's token (plans/file_submissions.md).

A stand-in for GitHub answers as it does: 404 for a private file asked for without a
token that opens it. No test reaches GitHub. The raw host took a real fine-grained
token on 2026-12-31, but GitHub does not document it, so both answers are tried.
"""

import base64
import json
import logging
import sys
import time
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

from llmgrader.services import lab_submission  # noqa: E402
from llmgrader.services.lab_submission import SubmissionError, fetch  # noqa: E402

from test_file_submissions import JOBS, _controllers, rows, signed_in, upload  # noqa: E402,F401
from test_labs import (  # noqa: E402,F401
    COMMIT, FILES, LINK, UNIT, app, client, course, grade, grader, model, package, png, refs, tool)

TOKEN = "github_pat_TOKENSENTINEL0123456789"
MINE = {"repository": "Ada/Work", "token": TOKEN}
CODE = b"x = 1  # STUDENT_SENTINEL\n"
REFS = "https://github.com/ada/work.git/info/refs?service=git-upload-pack"
RAW = f"https://raw.githubusercontent.com/ada/work/{COMMIT}/labs/kde/"
API = "https://api.github.com/repos/ada/work/contents/labs/kde/"


@pytest.fixture()
def unit_xml():
    return UNIT.replace('type="github"', 'sources="private-github, github"')


class Reply:
    def __init__(self, status, body=b""):
        self.status_code, self.body = status, body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def iter_content(self, size):
        yield self.body


class GitHub:
    """Below ``http_get``, so that the real headers are looked at."""

    def __init__(self):
        self.files = {"lab.py": CODE, "plots/p.png": png()}
        self.raw_takes_tokens = True
        self.status = None          # for the listing, in place of 200
        self.asked = []

    def get(self, session, url, headers=None, allow_redirects=True, **kwargs):
        assert allow_redirects is False
        self.asked.append((url, headers))
        sent = headers.get("Authorization", "")
        basic = "Basic " + base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
        if url.lower() == REFS:
            return Reply(self.status or (200 if sent == basic else 401), refs(main=COMMIT))
        path = url.removeprefix(RAW).removeprefix(API).split("?")[0]
        if url.startswith(RAW):
            opens = self.raw_takes_tokens and sent == f"token {TOKEN}"
        else:
            assert url == f"{API}{path}?ref={COMMIT}", url
            opens = sent == f"Bearer {TOKEN}" and headers["Accept"] == "application/vnd.github.raw+json"
        return Reply(200, self.files[path]) if opens and path in self.files else Reply(404)


@pytest.fixture()
def hub(monkeypatch):
    hub = GitHub()
    monkeypatch.setattr(requests.Session, "get", lambda session, url, **kw: hub.get(session, url, **kw))
    lab_submission._cache.clear()
    yield hub
    lab_submission._cache.clear()


def private(client, **extra):  # noqa: F811
    return grade(client, **{"source": "private-github", "github_token": MINE, **extra})


@pytest.mark.parametrize("raw", [True, False])
def test_a_private_repository_is_graded_like_any_other(client, grader, hub, model, raw):  # noqa: F811
    hub.raw_takes_tokens = raw
    _, body = private(client)
    assert body["status"] == "done" and "`aaaaaaa`" in body["feedback"], body
    prompt = model[0]
    assert "STUDENT_SENTINEL" in prompt
    hosts = [url.split("/")[2] for url, _ in hub.asked]
    assert hosts == (["github.com"] + ["raw.githubusercontent.com"] * 2 if raw else
                     ["github.com", "raw.githubusercontent.com", "api.github.com", "api.github.com"])

    row, = rows(grader)
    assert row["submission_source"] == "private-github" and row["submission_commit"] == COMMIT
    assert row["student_soln"] == LINK and "STUDENT_SENTINEL" not in str(row)
    assert json.loads(row["submission_files"])[0]["path"] == "lab.py"

    upload(client, {"lab.py": CODE, "plots/p.png": png()}, source="folder")
    assert model[1] == prompt


@pytest.mark.parametrize("raw", [True, False])
def test_a_missing_file_is_missing(client, hub, model, raw):  # noqa: F811
    hub.raw_takes_tokens = raw
    del hub.files["plots/p.png"]
    _, body = private(client)
    assert body["status"] == "incomplete" and body["file_problems"] == ["plots/p.png was not found"] and not model


def test_the_token_is_nowhere_afterwards(client, grader, hub, model, tmp_path, caplog, capfd):  # noqa: F811
    caplog.set_level(logging.DEBUG)
    said = []
    said.append(private(client))
    hub.status = 401
    said.append(private(client))
    hub.status = 302
    said.append(private(client))
    said.append(private(client, github_token={**MINE, "repository": "ada/other"}))
    said.append(private(client, github_token={**MINE, "token": TOKEN + " x\r\n"}))
    said.append(private(client, student_solution="https://example.com/ada/work"))
    said.append(private(client, source="github"))
    out = capfd.readouterr()
    everything = [str(said), str(model), str(rows(grader)), caplog.text, out.out, out.err,
                  str([c.grade_jobs for c in _controllers()])]
    assert not [text for text in everything if "TOKENSENTINEL" in text]
    encoded = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    assert not [text for text in everything if encoded in text]
    kept = [p for p in tmp_path.rglob("*") if p.is_file() and (b"TOKENSENTINEL" in (data := p.read_bytes()) or b"STUDENT_SENTINEL" in data)]
    assert kept == []


def test_a_private_file_never_reaches_a_request_without_the_token(client, hub, model):  # noqa: F811
    assert private(client)[1]["status"] == "done"
    assert lab_submission._cache._items == {}
    with pytest.raises(SubmissionError, match="is private, or does not exist"):
        fetch(LINK, FILES)
    # Even if the listing could be read, as when the repository was public for a moment.
    hub.status = 200
    with pytest.raises(SubmissionError, match="None of the lab's files"):
        fetch(LINK, FILES)


def test_nor_does_a_public_copy_answer_for_a_private_one(hub):
    lab_submission._cache.put(("ada", "work", COMMIT, "labs/kde/lab.py"), b"old")
    assert "STUDENT_SENTINEL" in fetch(LINK, FILES, token=TOKEN).files[0].text


@pytest.mark.parametrize("repository", ["ada/work-soln", "ada/wor", "ada", "eve/work", "ada/work/", "xada/work", "", None])
def test_only_the_whole_name_matches(client, hub, model, repository):  # noqa: F811
    status, body = private(client, github_token={"repository": repository, "token": TOKEN})
    assert status == 400 and "another repository than ada/work" in body["error"]
    assert not hub.asked and not model


def test_a_longer_repository_is_not_given_the_token(client, hub, model):  # noqa: F811
    link = LINK.replace("ada/work", "ada/work-soln")
    status, body = private(client, student_solution=link)
    assert status == 400 and "ada/work-soln" in body["error"] and not hub.asked


def test_a_token_goes_only_with_its_own_source(client, hub, model):  # noqa: F811
    for source in ("github", None):
        status, body = grade(client, github_token=MINE, **({"source": source} if source else {}))
        assert status == 400 and "does not use one" in body["error"]
    assert upload(client, github_token=MINE)[0] == 400
    assert grade(client, qtag="Typed", student_solution="4", github_token=MINE)[0] == 400
    assert not hub.asked and not model


@pytest.mark.parametrize("sent", [None, {}, "x", {"repository": "ada/work"}, {"repository": "ada/work", "token": ""}])
def test_no_token(client, hub, model, sent):  # noqa: F811
    status, body = private(client, github_token=sent)
    assert status == 400 and "There is no token for ada/work" in body["error"] and "Private repositories" in body["error"]


@pytest.mark.parametrize("token", ["short", TOKEN + "\n", TOKEN + "é", "a b" * 10, ["x"], 7])
def test_text_that_is_no_token(client, hub, model, token):  # noqa: F811
    status, body = private(client, github_token={**MINE, "token": token})
    assert status == 400 and "did not accept" in body["error"] and not hub.asked


@pytest.mark.parametrize("status, says", [
    (401, "expired"), (403, "Contents: Read-only"), (404, "made for this repository"), (301, "has moved"),
    (500, "did not answer")])
def test_what_github_refuses(client, hub, model, status, says):  # noqa: F811
    hub.status = status
    _, body = private(client)
    assert body["status"] == "error" and says in body["error"] and not model
    assert len(hub.asked) == 1, "a redirect is not followed"


def test_the_token_has_three_addresses():
    for url in ("https://example.com/x", "http://github.com/x", "https://github.com.evil.com/x",
                "https://github.com@evil.com/x", "https://github.com:444/x"):
        with pytest.raises(SubmissionError):
            lab_submission._token_headers(url, TOKEN)


def test_a_source_that_the_question_does_not_take(signed_in, grader, hub, model):  # noqa: F811
    grader.units["Lab"]["Lab one"]["submission"]["sources"] = ["github"]
    status, body = private(signed_in("student@example.com"))
    assert status == 403 and body["error"] == ("This question does not take a link to a private repository. "
                                               "It takes a link to a public repository.")
    assert not hub.asked
    assert private(signed_in("admin@example.com"))[1]["status"] == "done"
    assert [r["is_test"] for r in rows(grader)] == [1]


# ------------------------------------------------------------ testing a token

def try_it(client, **sent):  # noqa: F811
    reply = client.post("/api/github-tokens/test", json={**MINE, **sent})
    if reply.status_code != 202:
        return reply.status_code, reply.get_json()["error"]
    where = "/api/github-tokens/test/" + reply.get_json()["test_id"]
    for _ in range(100):
        body = client.get(where).get_json()
        assert "TOKENSENTINEL" not in str(body)
        if body["status"] != "running":
            return body["status"], body["message"]
        time.sleep(0.02)
    raise AssertionError("the test did not end")


def test_a_token_can_be_tested(client, hub):  # noqa: F811
    assert try_it(client) == ("ok", "The token can read Ada/Work.")
    hub.status = 401
    assert try_it(client)[0] == "failed"
    assert try_it(client, repository="nonsense")[0] == 400
    assert try_it(client, token="x")[0] == 400
    assert client.post("/api/github-tokens/test", data="x").status_code == 400
    assert client.get("/api/github-tokens/test/none").status_code == 404
    assert "TOKENSENTINEL" not in str([c.token_tests for c in _controllers()])


def test_a_test_waits_for_nobody(client, hub, monkeypatch):  # noqa: F811
    monkeypatch.setattr(lab_submission, "try_token", lambda *a: time.sleep(1))
    began = time.monotonic()
    replies = [client.post("/api/github-tokens/test", json=MINE).status_code for _ in range(11)]
    assert replies == [202] * 10 + [429] and time.monotonic() - began < 0.9


def test_an_assistant_is_told_to_keep_away_from_the_token(client):  # noqa: F811
    said = tool(client, "get_question", unit="Lab", qtag="Lab one")[0]["submission"]["how_to_submit"]
    assert "private GitHub repository" in said and "never ask for it" in said


@pytest.mark.parametrize("source, stored", [("private-github", False), ("folder", False), ("github", None)])
def test_openai_is_asked_not_to_keep_files_that_are_not_published(client, hub, monkeypatch, source, stored):  # noqa: F811
    from fake_openai import FakeOpenAI

    fake = FakeOpenAI(json.dumps({"full_explanation": "w", "feedback": "f", "points": 1}))
    monkeypatch.setenv("OPENAI_BASE_URL", fake.url)
    try:
        if source == "folder":
            upload(client, {"lab.py": CODE, "plots/p.png": png()}, source=source)
        elif source == "private-github":
            private(client)
        else:
            monkeypatch.setattr(lab_submission, "fetch", lambda *a: lab_submission.Submission(source="github", commit=COMMIT))
            grade(client)
        request, = fake.requests
        assert request.get("store") is stored
    finally:
        fake.close()
