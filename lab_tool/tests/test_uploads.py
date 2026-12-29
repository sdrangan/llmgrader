"""Labs whose files can be uploaded, with and without Git."""
import json

import pytest

from llmgrader_lab import cli, rules
from llmgrader_lab.cli import main
from test_lab import LAB, PNG, finish, git, world  # noqa: F401
from test_parts import LAB as PARTS, CHECKS, CODE


def allow(world, *sources, lab=LAB):  # noqa: F811
    (world / "course/labs/kde/lab.json").write_text(json.dumps({**lab, "sources": sources}))


@pytest.fixture
def loose(world, monkeypatch, capsys):  # noqa: F811
    """A finished lab in a folder that is in no repository."""
    allow(world, "folder", "zip", "github")
    monkeypatch.chdir(world)
    assert main(["start", "course/labs/kde", "loose"]) == 0
    out = capsys.readouterr().out
    assert "not in a git repository" not in out and "When you are done, run:" in out
    d = world / "loose"
    (d / "README.md").write_text("answer")
    (d / "plots").mkdir()
    (d / "plots/scatter.png").write_bytes(PNG)
    return d


def test_no_repository_is_needed(loose, capsys):
    assert main(["check", "loose"]) == 0
    out = capsys.readouterr().out
    assert "choose this folder" in out and str(loose) in out and "make a zip" in out and "Paste this link" not in out
    (loose / "README.md").unlink()
    assert main(["check", "loose"]) == 1
    assert "README.md: not found" in capsys.readouterr().out


def test_nor_is_git(loose, monkeypatch, world, capsys):  # noqa: F811
    def no_git(*a, **k):
        raise cli.Stop("Git was not found")
    monkeypatch.setattr(cli, "git", no_git)
    assert main(["start", "course/labs/kde", "again"]) == 0
    assert main(["check", "loose"]) == 0
    allow(world, "github")
    assert main(["start", "course/labs/kde", "third"]) == 2


def test_a_folder_on_github_gets_its_link(world, capsys):  # noqa: F811
    allow(world, "folder", "github")
    finish(world)
    capsys.readouterr()
    assert main(["check", "labs/kde"]) == 0
    assert "Paste this link" in capsys.readouterr().out
    # The same folder, uploaded: what is not pushed does not matter.
    (world / "work/labs/kde/lab.py").write_text("changed")
    assert main(["check", "labs/kde"]) == 1
    capsys.readouterr()
    assert main(["check", "labs/kde", "--upload"]) == 0
    out = capsys.readouterr().out
    assert "choose this folder" in out and "Paste this link" not in out


def test_where_github_is_not_allowed_git_is_left_out(world, capsys):  # noqa: F811
    allow(world, "zip")
    finish(world, push=False)
    assert main(["check", "labs/kde"]) == 0
    assert "choose a zip of this folder" in capsys.readouterr().out


def test_a_private_repository_can_be_uploaded_instead(world, monkeypatch, capsys):  # noqa: F811
    allow(world, "github", "folder")
    finish(world)
    monkeypatch.setattr(cli, "is_public", lambda url: False)
    assert main(["check", "labs/kde"]) == 1
    assert "--upload" in capsys.readouterr().out


@pytest.mark.parametrize("sources, public, says", [
    (("private-github",), False, "The repository is private"), (("private-github",), True, "anyone can read your work"),
    (("private-github",), None, "can be private"), (("github", "private-github"), False, "The repository is private")])
def test_a_private_repository_that_the_lab_allows(world, monkeypatch, capsys, sources, public, says):  # noqa: F811
    allow(world, *sources)
    finish(world)
    monkeypatch.setattr(cli, "is_public", lambda url: public)
    assert main(["check", "labs/kde"]) == 0
    out = capsys.readouterr().out
    assert says in out and "choose Private GitHub" in out and "token" in out and "Paste this link" in out


def test_a_public_one_needs_no_token_where_both_are_allowed(world, capsys):  # noqa: F811
    allow(world, "github", "private-github")
    finish(world)
    assert main(["check", "labs/kde"]) == 0
    assert "token" not in capsys.readouterr().out


def test_a_lab_for_github_takes_no_upload(world, capsys):  # noqa: F811
    finish(world)
    assert main(["check", "labs/kde", "--upload"]) == 2
    assert "not an upload" in capsys.readouterr().err


def test_checks_then_copy_then_upload(world, monkeypatch, capsys):  # noqa: F811
    allow(world, "folder", lab=PARTS)
    (world / "course/labs/kde/checks.py").write_text(CHECKS)
    monkeypatch.chdir(world)
    assert main(["start", "course/labs/kde", "loose"]) == 0
    (world / "loose/lab.py").write_text(CODE)
    (world / "loose/README.md").write_text("Why")
    assert main(["check", "loose"]) == 0
    capsys.readouterr()
    assert main(["copy_results", "loose"]) == 0
    out = capsys.readouterr().out
    assert "commit" not in out and "push" not in out and "--submit" in out
    assert main(["check", "loose", "--submit"]) == 0
    assert "choose this folder" in capsys.readouterr().out


def test_sources_in_a_lab_file():
    def read(**more):
        return rules.parse_lab(json.dumps({**LAB, **more}))
    assert read().sources == ("github",) and not read().uploads
    assert read(sources=["zip", "carrier-pigeon"]).sources == ("zip",), "a newer lab still works"
    assert read(sources=["zip"]).uploads
