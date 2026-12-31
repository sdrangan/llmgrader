"""A student's whole repository, for a project (plans/private_projects.md, step 1).

A stand-in for GitHub answers as it does, below ``http_get``. A public repository is listed by
the real git, from a repository on this disk. No test reaches GitHub.
"""

import base64
import json
import logging
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

from llmgrader.coursemcp import code  # noqa: E402
from llmgrader.services import lab_submission, repository  # noqa: E402
from llmgrader.services.lab_submission import SubmissionError  # noqa: E402
from llmgrader.services.repository import Repository, Tree, find_link, open_repository  # noqa: E402

from fake_github import COMMIT, FILES, MINE, TOKEN, GitHub, Reply, hub, png, refs  # noqa: E402, F401


def opened(answer="https://github.com/ada/work", token=MINE, seconds=60):
    return open_repository(answer, token, time.monotonic() + seconds)


def made(files, start="", **kwargs) -> Repository:
    """A repository that is only listed."""
    link = find_link("github.com/ada/work")
    return Repository(requests.Session(), link, COMMIT, start, Tree(dict.fromkeys(files), **kwargs), None, time.monotonic() + 60)


# ---------------------------------------------------------------- the link

@pytest.mark.parametrize("text, repo, tree", [
    ("https://github.com/ada/work", "ada/work", ""),
    ("Check github.com/ada/work. Look in sim/", "ada/work", ""),
    ("My work ([here](https://github.com/ada/work/tree/main/sim)).", "ada/work", "main/sim"),
    ("http://www.github.com/ada/work.git", "ada/work", ""),
    ("<https://github.com/ada/work/blob/main/docs/my%20plan.md?plain=1#L3>", "ada/work", "main/docs/my plan.md"),
    ("https://github.com/ada/work/issues/3", "ada/work", ""),
    ("github.com/ada/work and github.com/Ada/Work/tree/dev/a", "ada/work", "dev/a"),
    ("I used github.com/numpy/numpy.\n**Repository:** github.com/ada/work", "ada/work", ""),
    ("Repository: github.com/ada/work\nLook in github.com/ada/work/tree/main/sim, not github.com/a/b", "ada/work", "main/sim"),
    ("See https://github.com/settings/tokens, https://github.com/ada and https://gist.github.com/x/y. https://github.com/ada/work",
     "ada/work", ""),
    ("https://github.com/ada/work/tree/main/../../x", "ada/work", ""),
])
def test_the_link_is_found_in_the_text(text, repo, tree):
    link = find_link(text)
    assert (f"{link.owner}/{link.repo}".lower(), link.tree) == (repo, tree)


@pytest.mark.parametrize("text", ["", "It is on my computer", "https://gitlab.com/ada/work", "https://notgithub.com/ada/work",
                                  "https://github.com/ada", "https://raw.githubusercontent.com/ada/work/main/a.md"])
def test_no_link(text):
    with pytest.raises(SubmissionError, match="no link"):
        find_link(text)


def test_two_repositories_are_a_question_for_the_student(hub):
    with pytest.raises(SubmissionError, match=r"ada/work, a/b.*'Repository:'"):
        opened("github.com/ada/work github.com/a/b")
    assert not hub.asked


@pytest.mark.parametrize("token", [TOKEN, "ghp_" + "a1B2" * 9])
def test_a_token_in_the_answer_is_refused_and_not_repeated(hub, token):
    with pytest.raises(SubmissionError) as e:
        opened(f"github.com/ada/work, my token is {token}")
    assert token not in str(e.value) and "delete" in str(e.value) and not hub.asked


# --------------------------------------------------------------- a private one

@pytest.mark.parametrize("raw", [True, False])
def test_a_private_repository(hub, raw):
    hub.raw_takes_tokens = raw
    with opened("github.com/ada/work/tree/main/sim. Skip old/") as repo:
        text = repo.overview()
        assert text.startswith(f"6 files in https://github.com/ada/work at commit {COMMIT}.") and "leads to: sim\n" in text
        assert "sim/out/power.rpt  (7 bytes)" in text and "alias" not in text and "b.md" not in text and "sub/" not in text
        assert repo.read_file("README.md") == ("# Plan\n", None)
        assert repo.read_file("./sim/out/power.rpt") == ("LUT 12\n", None)
        label, image = repo.read_file("plots/p.png")
        assert "plots/p.png" in label and image.startswith("data:image/png;base64,")
        kept = repo.submission()
    assert [f["path"] for f in kept.record()] == ["README.md", "sim/out/power.rpt", "plots/p.png"]
    assert kept.private and COMMIT[:7] in kept.summary() and "LUT" not in str(kept)
    assert lab_submission._cache._items == {}


def test_the_token_is_only_for_its_own_repository(hub):
    with pytest.raises(SubmissionError, match="another repository"):
        opened("github.com/ada/work-solutions")
    assert not hub.asked


def test_the_token_is_in_no_message_or_log(hub, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    said = []
    for part, statuses in (("info/refs", [401]), ("info/refs", [404]), ("info/refs", [302]), ("git/trees", [403]), ("git/trees", [500])):
        hub.fail = {part: list(statuses)}
        with pytest.raises(SubmissionError) as e:
            opened()
        said.append(str(e.value))
    with opened() as repo:
        said += [repo.overview(), repr(repo), str(repo.submission()), *[str(repo.read_file(p)) for p in FILES]]
    out = capfd.readouterr()
    assert "TOKENSENTINEL" not in "".join([*said, caplog.text, out.out, out.err])


def test_a_private_repository_without_a_token_says_where_to_add_one(hub):
    with pytest.raises(SubmissionError, match="private, or does not exist.*Preferences"):
        opened(token=None)


@pytest.mark.parametrize("answer, message", [
    ("github.com/ada/work/tree/gone/sim", "branch"), ("github.com/ada/work/tree/main/gone", "'gone'")])
def test_a_link_to_nowhere_stops_before_the_grade(hub, answer, message):
    with pytest.raises(SubmissionError, match=message):
        opened(answer)


# ----------------------------------------------------------------- what can be read

@pytest.mark.parametrize("path", ["../secret", "/etc/passwd", "https://example.com/x", "README.md?ref=other", "sub", "alias",
                                  "sim/../README.md", "", "readme.md"])
def test_only_a_path_in_the_list_is_read(hub, path):
    with opened() as repo:
        before = len(hub.asked)
        text, image = repo.read_file(path)
        assert image is None and ("no file" in text or "is a folder" in text) or path == ""
        assert len(hub.asked) == before and not repo.read


def test_what_cannot_be_read_is_said_to_the_model(hub):
    hub.files |= {"empty.md": b"", "fake.png": b"hello", "big.csv": b"1" * 5_000_001,
                  "data.csv": b"version https://git-lfs.github.com/spec/v1\n"}
    with opened() as repo:
        said = {p: repo.read_file(p)[0] for p in ("report.pdf", "tool.bin", "empty.md", "fake.png", "big.csv", "data.csv", "sim")}
        assert not repo.read
    assert "PDF" in said["report.pdf"] and "not a text file" in said["tool.bin"] and "is empty" in said["empty.md"]
    assert "whatever its name" in said["fake.png"] and "too large" in said["big.csv"] and "LFS" in said["data.csv"]
    assert "list_files" in said["sim"] and not [u for u in hub.asked if "big.csv" in u]


def test_a_notebook_has_no_outputs_and_a_file_is_sent_once(hub):
    hub.files["a.ipynb"] = json.dumps({"cells": [{"cell_type": "code", "source": ["y = 2"], "outputs": ["SAVED"]}]}).encode()
    with opened() as repo:
        text, _ = repo.read_file("a.ipynb")
        assert "y = 2" in text and "SAVED" not in text
        assert "already read" in repo.read_file("a.ipynb")[0]


def test_the_limits(hub, monkeypatch):
    monkeypatch.setattr(repository, "MAX_FILES", 4)
    monkeypatch.setattr(repository, "MAX_IMAGES", 1)
    monkeypatch.setattr(repository, "MAX_TOTAL_CHARS", 10)
    hub.files |= {"q.png": png(), "z.md": b"zzz"}
    with opened() as repo:
        assert repo.read_file("plots/p.png")[1]
        assert "no more images" in repo.read_file("q.png")[0]
        assert repo.read_file("README.md")[0] == "# Plan\n"
        assert repo.read_file("sim/out/power.rpt")[0].startswith("LUT\n\n(Cut here.")
        assert "no more files" in repo.read_file("z.md")[0]


def test_github_failing_ends_the_grade_and_is_never_a_missing_file(hub):
    with opened() as repo:
        hub.fail = {"README.md": [503]}
        assert repo.read_file("README.md")[0] == "# Plan\n"
        del hub.files["sim/run.py"]
        with pytest.raises(SubmissionError, match="did not answer"):
            repo.read_file("sim/run.py")


def test_nothing_is_read_after_the_deadline(hub, monkeypatch):
    with opened() as repo:
        now = time.monotonic()
        monkeypatch.setattr(time, "monotonic", lambda: now + 61)
        before = len(hub.asked)
        with pytest.raises(SubmissionError):
            repo.read_file("README.md")
        assert len(hub.asked) == before


# ------------------------------------------------------------------ the list

def test_a_large_folder_is_counted_until_it_is_asked_for():
    repo = made(["README.md", *[f"data/{i:04}.csv" for i in range(300)], "data/notes/a.md", "sim/a.py"])
    lines = repo.overview().split("\n")
    assert "data/  (301 files, not listed)" in lines and "sim/a.py" in lines and "README.md" in lines
    assert not [line for line in lines if line.startswith("data/0")]
    listed = repo.list_files("data/").split("\n")
    assert "data/0299.csv" in listed and "data/notes/a.md" in listed and "sim/a.py" not in listed
    assert "no folder" in repo.list_files("nowhere") and "sim/a.py" in repo.list_files("")


def test_the_folder_of_the_link_is_always_listed():
    repo = made([f"data/{i:04}.csv" for i in range(300)], start="data")
    assert "data/0299.csv" in repo.overview()


def test_a_huge_repository_gives_a_list_with_a_limit():
    repo = made([f"f{i}/{j}.py" for i in range(2_000) for j in range(3)] + [f"{i}.md" for i in range(3_000)])
    text = repo.overview()
    assert len(text.split("\n")) < 2 * repository.MAX_LISTED + 10
    assert "The top folder: 2,900 more files and 500 more folders, not listed" in text
    assert "left some of its files out" in made(["a.md"], cut=True).overview()


# ----------------------------------------------------------------- a public one

def test_a_public_repository_is_listed_by_git_without_the_api(tmp_path, monkeypatch, hub):
    def git(*args):
        return subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *args], cwd=tmp_path, check=True,
                              capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "main")
    for path, data in {**FILES, "å b.md": b"y"}.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_bytes(data)
    git("add", "-A")
    git("commit", "-qm", "one")
    commit = git("rev-parse", "HEAD")
    git("config", "uploadpack.allowFilter", "true")
    git("config", "uploadpack.allowAnySHA1InWant", "true")

    monkeypatch.undo()
    seen = []
    real = code.run_git

    def run_git(args, **kwargs):
        seen.append(args)
        return real([tmp_path.as_uri() if a == "https://github.com/ada/work.git" else a for a in args], **kwargs)
    monkeypatch.setattr(code, "run_git", run_git)
    monkeypatch.setattr(requests.Session, "get", lambda session, url, **kw: hub.get(session, url, **kw))
    hub.private, hub.branches = False, {"main": commit}
    monkeypatch.setattr("fake_github.COMMIT", commit)
    with opened(token=None) as repo:
        assert set(repo.tree.files) == {*FILES, "å b.md"}
        assert repo.read_file("README.md") == ("# Plan\n", None)
        assert not repo.submission().private
    assert seen and not [u for u in hub.asked if "api.github.com" in u]


def test_git_failing_is_a_plain_message(hub, monkeypatch):
    hub.private = False

    def fail(*a, **k):
        raise code.GitError("git fetch failed: C:/secret/path")
    monkeypatch.setattr(code, "run_git", fail)
    with pytest.raises(SubmissionError) as e:
        opened(token=None)
    assert str(e.value) == lab_submission.GITHUB_BUSY


def test_a_link_to_a_folder_lists_that_folder_and_only_counts_the_others():
    text = made(["README.md", "old/a.py", "old/deep/b.py", "proj/one/x.py", "proj/one/sub/y.py", "proj/two/z.py"], start="proj/one").overview()
    assert text.split("\n\n")[1].split("\n") == [
        "README.md", "old/  (2 files, not listed)", "proj/one/sub/y.py", "proj/one/x.py", "proj/two/  (1 file, not listed)"]
