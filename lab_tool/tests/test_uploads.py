"""Labs whose files are sent from the folder, with and without Git."""
import pytest

from conftest import PNG, lab
from llmgrader_lab import repo
from llmgrader_lab.cli import main
from llmgrader_lab.common import Stop
from conftest import ready as is_ready
from test_lab import FILES, finish
from test_parts import CHECKS, CODE, items


@pytest.fixture
def mine(loose, capsys):
    """A finished lab in a folder that is in no repository."""
    d = loose.start("labs/kde", {"KDE": lab({"id": "kde", "files": FILES}, sources=("github", "folder", "zip"))},
                    {"lab.py": "# TODO\n"})
    (d / "README.md").write_text("answer")
    (d / "plots").mkdir()
    (d / "plots/scatter.png").write_bytes(PNG)
    capsys.readouterr()
    return d


def test_no_repository_is_needed(mine, capsys):
    assert main(["check", "labs/kde"]) == 0 == is_ready("labs/kde")
    assert "git" not in capsys.readouterr().out.lower()
    (mine / "README.md").unlink()
    assert main(["check", "labs/kde"]) == 1
    assert "README.md: not found" in capsys.readouterr().out


def test_nor_is_git(mine, monkeypatch, loose):
    def no_git(*a, **k):
        raise Stop("Git was not found")
    monkeypatch.setattr(repo, "git", no_git)
    assert main(["start", "../course/labs/kde", "again"]) == 0
    assert main(["check", "labs/kde"]) == 0 == is_ready("labs/kde")


def test_what_is_not_pushed_does_not_matter_to_an_upload(world, capsys):
    d = finish(world, pushed=False, sources=("folder", "github"))
    (d / "lab.py").write_text("changed")
    assert is_ready("labs/kde") == 0
    assert "Not committed" not in capsys.readouterr().out


def test_checks_then_copy_then_ready(loose, capsys):
    d = loose.start("labs/kde", items(sources=("zip",)), {"checks.py": CHECKS})
    (d / "lab.py").write_text(CODE)
    (d / "README.md").write_text("Why")
    assert main(["check", "labs/kde"]) == 0 and is_ready("labs/kde") == 1
    capsys.readouterr()
    assert main(["copy_results", "labs/kde"]) == 0
    assert "ommit" not in capsys.readouterr().out
    assert is_ready("labs/kde") == 0


def test_checks_of_an_older_course_repository(loose, capsys):
    loose.start("labs/kde", items(sources=("zip",)), {"checks.py": CHECKS + "# older\n"})
    assert is_ready("labs/kde", "points") == 1
    assert "checks.py is not the course's current one" in capsys.readouterr().out


def test_a_lab_in_another_repository(world, capsys, monkeypatch):
    finish(world)
    asked = {"KDE": lab({"id": "kde", "files": FILES}, sources=("github",))}
    d = world.start("labs/two", asked, KDE=("link", "https://github.com/stu/works/tree/main/labs/kde"))
    assert is_ready("labs/two") == 0
    assert "The portal does, before a grade is paid for" in capsys.readouterr().out
    (d / "responses.xml").write_text((d / "responses.xml").read_text().replace("tree/main", "tree/gone"))
    assert is_ready("labs/two") == 1
    asked["KDE"]["submission"]["sources"] = ["zip"]
    assert is_ready("labs/two") == 1
    assert "takes its files, and not a link" in capsys.readouterr().out
