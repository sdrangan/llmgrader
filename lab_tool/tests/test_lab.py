"""Real git repositories, with a local bare one standing in for GitHub."""
import json
import os
import subprocess
import sys

import pytest

from llmgrader_lab import cli, rules
from llmgrader_lab.cli import main

LAB = {"format": 1, "lab": "kde", "title": "Lab: Density Estimation",
       "files": [{"id": "readme", "path": "README.md"}, {"id": "code", "path": "lab.py", "alt": "lab.ipynb"},
                 {"id": "scatter", "path": "plots/scatter.png"}]}

PNG = b"\x89PNG\r\n\x1a\n"


def git(cwd, *a):
    subprocess.run(["git", "-c", "user.name=s", "-c", "user.email=s@x", *a], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """course/ (a repository with one lab), work/ (the student's), and its GitHub."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setattr(cli, "is_public", lambda url: True)
    lab = tmp_path / "course" / "labs" / "kde"
    (lab / "plots").mkdir(parents=True)
    (lab / "lab.json").write_text(json.dumps(LAB))
    (lab / "RUBRIC.md").write_text("v1")
    (lab / "lab.py").write_text("# TODO\n")
    (lab / "__pycache__").mkdir()
    (lab / "__pycache__" / "x.pyc").write_text("x")
    git(tmp_path / "course", "init", "-b", "main")
    git(tmp_path, "init", "--bare", "-b", "main", "hub.git")
    git(tmp_path, "config", "--global", f"url.{(tmp_path / 'hub.git').as_uri()}.insteadOf",
        "https://github.com/stu/works.git")
    git(tmp_path, "clone", "https://github.com/stu/works.git", "work")
    git(tmp_path / "work", "checkout", "-B", "main")
    monkeypatch.chdir(tmp_path / "work")
    return tmp_path


def finish(world, push=True):
    """Start the lab and complete it."""
    assert main(["start", "../course/labs/kde"]) == 0
    d = world / "work" / "labs" / "kde"
    (d / "README.md").write_text("answer")
    (d / "plots").mkdir(exist_ok=True)
    (d / "plots" / "scatter.png").write_bytes(PNG)
    git(d, "add", ".")
    git(d, "commit", "-m", "lab")
    if push:
        git(d, "push", "-u", "origin", "main")
    return d


def test_start_copies_and_never_overwrites(world, capsys):
    assert main(["start", "../course/labs/kde"]) == 0
    d = world / "work" / "labs" / "kde"
    assert not (d / "__pycache__").exists()
    (d / "lab.py").write_text("my work")
    (world / "course/labs/kde/RUBRIC.md").write_text("v2")
    assert main(["start", "../course/labs/kde"]) == 0
    assert (d / "lab.py").read_text() == "my work"
    assert (d / "RUBRIC.md").read_text() == "v2"
    assert "left alone:\n  lab.py" in capsys.readouterr().out


def test_start_in_the_root_of_a_repository(world):
    assert main(["start", "../course/labs/kde", "."]) == 0
    assert (world / "work" / "lab.py").exists()


def test_start_refuses_the_course_repository(world, monkeypatch, capsys):
    monkeypatch.chdir(world / "course")
    assert main(["start", "labs/kde", "mine"]) == 2
    assert "your own repository" in capsys.readouterr().err
    assert not (world / "course" / "mine").exists()


def test_start_needs_a_lab(world, capsys):
    assert main(["start", "../course"]) == 2
    assert "is not a lab" in capsys.readouterr().err


def test_ready(world, capsys):
    finish(world)
    assert main(["check", "labs/kde"]) == 0
    out = capsys.readouterr().out
    assert "Ready to submit" in out and "https://github.com/stu/works/tree/main/labs/kde\n" in out


def test_ready_when_other_work_is_not_pushed(world, capsys):
    finish(world)
    (world / "work" / "other.txt").write_text("x")
    git(world / "work", "add", ".")
    git(world / "work", "commit", "-m", "other")
    assert main(["check", "labs/kde"]) == 0


def test_alternative_path(world):
    d = finish(world)
    git(d, "mv", "lab.py", "lab.ipynb")
    (d / "lab.ipynb").write_text(json.dumps({"cells": [{"cell_type": "code", "source": ["x = 1"]}]}))
    git(d, "commit", "-am", "notebook")
    git(d, "push")
    assert main(["check", "labs/kde"]) == 0


def change(d, what):
    if what == "missing":
        (d / "plots/scatter.png").unlink()
    elif what == "elsewhere":
        (d / "plots/scatter.png").rename(d / "scatter.png")
    elif what == "capitals":
        (d / "plots").rename(d / "tmp")
        (d / "tmp").rename(d / "Plots")
    elif what == "empty":
        (d / "README.md").write_text("")
    elif what == "changed":
        (d / "lab.py").write_text("new")
    elif what == "not an image":
        (d / "plots/scatter.png").write_text("version https://git-lfs.github.com/spec/v1")


@pytest.mark.parametrize("what, says", [
    ("missing", "plots/scatter.png: not found"), ("elsewhere", "Is it scatter.png?"),
    ("capitals", "Is it Plots/scatter.png?"), ("empty", "README.md: is empty"),
    ("changed", "Not committed: lab.py (changed)"),
    ("not an image", "scatter.png: is not a PNG")])
def test_problems_in_files(world, capsys, what, says):
    change(finish(world), what)
    assert main(["check", "labs/kde"]) == 1
    out = capsys.readouterr().out
    assert says in out and "Paste this link" not in out


def test_git_keeps_the_old_capitals(world, capsys):
    """Renaming Plots to plots on Windows or a Mac does not rename it in git, nor on GitHub."""
    d = finish(world)
    git(d, "mv", "plots/scatter.png", "plots/Scatter.png")
    git(d, "commit", "-m", "capitals")
    git(d, "push")
    (d / "plots/Scatter.png").rename(d / "plots/scatter.png")
    assert main(["check", "labs/kde"]) == 1
    out = capsys.readouterr().out
    fix = 'git mv "plots/Scatter.png" "plots/scatter.png"'
    if (d / "PLOTS").exists():      # a disk that ignores capitals, where the advice has to work
        assert fix in out and "never added" not in out
        git(d, "mv", "plots/Scatter.png", "plots/scatter.png")
        git(d, "commit", "-m", "fixed")
        git(d, "push")
        assert main(["check", "labs/kde"]) == 0


def test_the_link_has_the_folders_name_as_git_has_it(world, monkeypatch, capsys):
    finish(world)
    if not (world / "work" / "LABS").exists():
        pytest.skip("this disk tells capitals apart")
    (world / "work" / "labs").rename(world / "work" / "tmp")
    (world / "work" / "tmp").rename(world / "work" / "Labs")
    assert main(["check", "LABS/KDE"]) == 0
    assert "/tree/main/labs/kde\n" in capsys.readouterr().out


def test_not_pushed_in_a_folder_with_odd_characters(world, capsys):
    d = world / "work" / "lab [1] caf\u00e9"
    assert main(["start", "../course/labs/kde", d.name]) == 0
    (d / "README.md").write_text("answer")
    (d / "plots").mkdir(exist_ok=True)
    (d / "plots/scatter.png").write_bytes(PNG)
    git(d, "add", ".")
    git(d, "commit", "-m", "lab")
    git(d, "push", "-u", "origin", "main")
    assert main(["check", d.name]) == 0
    assert "/tree/main/lab%20%5B1%5D%20caf%C3%A9\n" in capsys.readouterr().out
    (d / "lab.py").write_text("better")
    git(d, "commit", "-am", "better")
    assert main(["check", d.name]) == 1
    assert "latest commits are not on GitHub" in capsys.readouterr().out


def test_a_terminal_without_the_titles_letters(world):
    lab = world / "course/labs/kde/lab.json"
    lab.write_text(json.dumps({**LAB, "title": "\u0141ab \u03c3\u00b2"}))
    env = {**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"}
    done = subprocess.run([sys.executable, "-m", "llmgrader_lab", "start", str(lab.parent)], env=env, capture_output=True)
    assert done.returncode == 0, done.stderr


def test_too_big(world, monkeypatch, capsys):
    finish(world)
    monkeypatch.setattr(rules, "MAX_FILE_BYTES", 2)
    assert main(["check", "labs/kde"]) == 1
    assert "the limit is" in capsys.readouterr().out


def test_never_added_and_ignored(world, capsys):
    d = finish(world)
    git(d, "rm", "--cached", "README.md", "plots/scatter.png")
    (world / "work" / ".gitignore").write_text("*.png\n")
    assert main(["check", "labs/kde"]) == 1
    out = capsys.readouterr().out
    assert "README.md (never added)" in out and "scatter.png (skipped by .gitignore" in out


def test_not_pushed(world, capsys):
    d = finish(world, push=False)
    assert main(["check", "labs/kde"]) == 1
    assert "git push -u origin main" in capsys.readouterr().out
    git(d, "push", "-u", "origin", "main")
    (d / "lab.py").write_text("better")
    git(d, "commit", "-am", "better")
    assert main(["check", "labs/kde"]) == 1
    assert "latest commits are not on GitHub" in capsys.readouterr().out


def test_github_is_ahead(world, capsys):
    finish(world)
    git(world, "clone", "https://github.com/stu/works.git", "laptop")
    (world / "laptop/labs/kde/lab.py").write_text("from the laptop")
    git(world / "laptop", "commit", "-am", "laptop")
    git(world / "laptop", "push")
    assert main(["check", "labs/kde"]) == 1
    assert "git pull" in capsys.readouterr().out


@pytest.mark.parametrize("public, code, says", [(False, 1, "is private"), (None, 0, "not everything could be checked")])
def test_private_or_offline(world, monkeypatch, capsys, public, code, says):
    finish(world)
    monkeypatch.setattr(cli, "is_public", lambda url: public)
    assert main(["check", "labs/kde"]) == code
    assert says in capsys.readouterr().out


def test_nothing_is_said_of_commits_when_no_file_is_there(world, capsys):
    d = finish(world)
    git(d, "rm", "README.md", "lab.py", "plots/scatter.png")
    assert main(["check", "labs/kde"]) == 1
    assert "is committed" not in capsys.readouterr().out


def test_not_on_github(world, capsys):
    d = finish(world)
    git(d, "remote", "set-url", "origin", "https://gitlab.com/stu/works.git")
    assert main(["check", "labs/kde"]) == 1
    assert "not on github.com" in capsys.readouterr().out


def test_not_a_repository(world, capsys, monkeypatch):
    monkeypatch.chdir(world)
    assert main(["start", "course/labs/kde", "loose"]) == 0
    assert "not in a git repository yet" in capsys.readouterr().out
    assert main(["check", "loose"]) == 1
    assert "not in a git repository" in capsys.readouterr().out


@pytest.mark.parametrize("url", [
    "http://github.com/a/b", "https://evil.com/a/b", "https://github.com.evil.com/a/b", "https://github.com/a",
    "https://user@github.com/a/b", "https://github.com:8443/a/b", "https://github.com/a/..",
    "https://github.com/a/b/blob/main/x.py", "https://github.com/a/b/tree/main/../../c",
    "https://github.com/a/b/tree/main/%2e%2e/c", "https://github.com/a/b/tree/main/x%2f..%2fy", "file:///etc/passwd"])
def test_links_refused(url):
    with pytest.raises(rules.RuleError):
        rules.parse_link(url)


def test_links_accepted():
    a = rules.parse_link("https://github.com/stu/works/tree/feature/x/my%20labs/kde/ ")
    assert (a.owner, a.repo) == ("stu", "works")
    assert a.split_tree(["main", "feature", "feature/x"]) == ("feature/x", "my labs/kde")
    assert rules.parse_link("https://github.com/stu/works.git").repo_url == "https://github.com/stu/works"
    back = rules.parse_link(rules.folder_link(a, "feature/x", "my labs/kde"))
    assert back == a


@pytest.mark.parametrize("url", ["git@github.com:stu/works.git", "https://github.com/stu/works",
                                 "https://token@github.com/stu/works.git", "ssh://git@github.com/stu/works.git"])
def test_remotes(url):
    assert rules.parse_remote(url).repo_url == "https://github.com/stu/works"


@pytest.mark.parametrize("path", ["../x", "/etc/passwd", "a/../../b", "C:/x", "a\\b", "", "."])
def test_lab_paths_stay_inside(path):
    with pytest.raises(rules.RuleError):
        rules.parse_lab(json.dumps({**LAB, "files": [{"id": "x", "path": path}]}))


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"format": 2}', '{"format":1,"lab":"x","files":[]}'])
def test_bad_lab_file(text):
    with pytest.raises(rules.RuleError):
        rules.parse_lab(text)


def test_what_a_file_is_read_as():
    book = json.dumps({"cells": [
        {"cell_type": "markdown", "source": "Why"},
        {"cell_type": "code", "source": ["a = 1\n", "b = 2"], "outputs": [{"text": "SECRET OUTPUT"}]}]})
    text = rules.read_text("lab.ipynb", book.encode())
    assert "a = 1\nb = 2" in text and "Why" in text and "SECRET" not in text
    assert rules.read_text("README.md", "h\u00e9".encode("utf-16")) == "h\u00e9"
    assert rules.file_kind("a/B.PNG") == "image" and rules.file_kind("Makefile") == "text"
    assert rules.file_kind("report.pdf") is None


@pytest.mark.parametrize("path, data, says", [
    ("a.py", b"", "is empty"), ("a.py", b"\0\1", "not a text file"), ("a.ipynb", b"[]", "not a notebook"),
    ("a.py", b"x" * (rules.MAX_TEXT_CHARS + 1), "characters"), ("a.png", b"hello", "is not a PNG")])
def test_files_that_cannot_be_graded(path, data, says):
    assert says in rules.file_problem(path, data)


def test_the_two_version_numbers_agree():
    import re
    from pathlib import Path

    from llmgrader_lab import __version__
    text = (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "(.+)"$', text, re.M).group(1) == __version__
