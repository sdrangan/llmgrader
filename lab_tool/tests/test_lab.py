"""Labs that the portal reads from GitHub. Real git repositories, with a local bare one standing in for GitHub."""
import json

import pytest

from conftest import PNG, git, lab, ready
from llmgrader_lab import repo, rules

FILES = [{"id": "readme", "path": "README.md"}, {"id": "code", "path": "lab.py", "alt": "lab.ipynb"},
         {"id": "scatter", "path": "plots/scatter.png"}]


def finish(world, pushed=True, folder=None, **more):
    """Start the lab and complete it."""
    from llmgrader_lab.cli import main
    world.publish("labs/kde", {"KDE": lab({"id": "kde", "files": FILES}, **more)}, {"lab.py": "# TODO\n", "RUBRIC.md": "v1"})
    assert main(["start", "../course/labs/kde", *([folder] if folder else [])]) == 0
    d = world.work / (folder or "labs/kde")
    (d / "README.md").write_text("answer")
    (d / "plots").mkdir(exist_ok=True)
    (d / "plots" / "scatter.png").write_bytes(PNG)
    git(d, "add", ".")
    git(d, "commit", "-m", "lab")
    if pushed:
        git(d, "push", "-u", "origin", "main")
    return d


def test_ready(world, capsys):
    finish(world)
    assert ready("labs/kde") == 0
    out = capsys.readouterr().out
    assert "To grade on" in out and "https://github.com/stu/works/tree/main/labs/kde\n" in out


def test_ready_when_other_work_is_not_pushed(world, capsys):
    finish(world)
    (world.work / "other.txt").write_text("x")
    git(world.work, "add", ".")
    git(world.work, "commit", "-m", "other")
    assert ready("labs/kde") == 0


def test_alternative_path(world):
    d = finish(world)
    git(d, "mv", "lab.py", "lab.ipynb")
    (d / "lab.ipynb").write_text(json.dumps({"cells": [{"cell_type": "code", "source": ["x = 1"]}]}))
    git(d, "commit", "-am", "notebook")
    git(d, "push")
    assert ready("labs/kde") == 0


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
    assert ready("labs/kde") == 1
    out = capsys.readouterr().out
    assert says in out and "To grade on" not in out


def test_git_keeps_the_old_capitals(world, capsys):
    """Renaming Plots to plots on Windows or a Mac does not rename it in git, nor on GitHub."""
    d = finish(world)
    git(d, "mv", "plots/scatter.png", "plots/Scatter.png")
    git(d, "commit", "-m", "capitals")
    git(d, "push")
    (d / "plots/Scatter.png").rename(d / "plots/scatter.png")
    assert ready("labs/kde") == 1
    out = capsys.readouterr().out
    fix = 'git mv "plots/Scatter.png" "plots/scatter.png"'
    if (d / "PLOTS").exists():      # a disk that ignores capitals, where the advice has to work
        assert fix in out and "never added" not in out
        git(d, "mv", "plots/Scatter.png", "plots/scatter.png")
        git(d, "commit", "-m", "fixed")
        git(d, "push")
        assert ready("labs/kde") == 0


def test_not_pushed_in_a_folder_with_odd_characters(world, capsys):
    d = finish(world, folder="lab [1] caf\u00e9")
    assert ready(d.name) == 0
    assert "/tree/main/lab%20%5B1%5D%20caf%C3%A9\n" in capsys.readouterr().out
    (d / "lab.py").write_text("better")
    git(d, "commit", "-am", "better")
    assert ready(d.name) == 1
    assert "latest commits are not on GitHub" in capsys.readouterr().out


def test_too_big(world, monkeypatch, capsys):
    finish(world)
    monkeypatch.setattr(rules, "MAX_FILE_BYTES", 2)
    assert ready("labs/kde") == 1
    assert "the limit is" in capsys.readouterr().out


def test_never_added_and_ignored(world, capsys):
    d = finish(world)
    git(d, "rm", "--cached", "README.md", "plots/scatter.png")
    (world.work / ".gitignore").write_text("*.png\n")
    assert ready("labs/kde") == 1
    out = capsys.readouterr().out
    assert "README.md (never added)" in out and "scatter.png (skipped by .gitignore" in out


def test_not_pushed(world, capsys):
    d = finish(world, pushed=False)
    assert ready("labs/kde") == 1
    assert "git push -u origin main" in capsys.readouterr().out
    git(d, "push", "-u", "origin", "main")
    (d / "lab.py").write_text("better")
    git(d, "commit", "-am", "better")
    assert ready("labs/kde") == 1
    assert "latest commits are not on GitHub" in capsys.readouterr().out


def test_github_is_ahead(world, capsys):
    finish(world)
    git(world.root, "clone", "https://github.com/stu/works.git", "laptop")
    (world.root / "laptop/labs/kde/lab.py").write_text("from the laptop")
    git(world.root / "laptop", "commit", "-am", "laptop")
    git(world.root / "laptop", "push")
    assert ready("labs/kde") == 1
    assert "git pull" in capsys.readouterr().out


def test_nothing_is_said_of_commits_when_no_file_is_there(world, capsys):
    d = finish(world)
    git(d, "rm", "README.md", "lab.py", "plots/scatter.png")
    assert ready("labs/kde") == 1
    assert "is committed" not in capsys.readouterr().out


def test_not_on_github(world, capsys):
    d = finish(world)
    git(d, "remote", "set-url", "origin", "https://gitlab.com/stu/works.git")
    assert ready("labs/kde") == 1
    assert "not on github.com" in capsys.readouterr().out


@pytest.mark.parametrize("sources, public, code, says", [
    (("github",), False, 1, "is private"), (("github",), None, 0, "Could not tell"),
    (("private-github", "github"), True, 0, "The repository is public")])
def test_private_or_offline(world, monkeypatch, capsys, sources, public, code, says):
    finish(world, sources=sources)
    monkeypatch.setattr(repo, "is_public", lambda url: public)
    assert ready("labs/kde") == code
    assert says in capsys.readouterr().out


def test_not_a_repository(loose, capsys):
    from llmgrader_lab.cli import main
    loose.start("labs/kde", {"KDE": lab({"id": "kde", "files": FILES[1:2]})}, {"lab.py": "x = 1"})
    assert main(["check", "labs/kde"]) == 1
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
        rules.read_parts([{"id": "x", "files": [{"id": "x", "path": path}]}])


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
