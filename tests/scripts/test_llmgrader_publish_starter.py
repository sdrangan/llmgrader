"""The starter repository that students copy (services/starter.py)."""

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lab_tool/src"))

from llmgrader_lab import skill  # noqa: E402
from llmgrader_lab.cli import parser as work_parser  # noqa: E402

from llmgrader.scripts.llmgrader_publish_starter import main  # noqa: E402
from llmgrader.services import starter  # noqa: E402

REPO = "https://github.com/ada/mycourse"
CONFIG = """<llmgrader><course><course_id>mycourse</course_id><name>My Course</name><semester>Fall</semester>
<portal>https://portal.example.com/</portal></course><units><unit><name>SECRET</name></unit></units></llmgrader>"""


@pytest.fixture()
def soln(tmp_path, monkeypatch):
    folder = tmp_path / "soln"
    folder.mkdir()
    (folder / "llmgrader_config.xml").write_text(CONFIG, encoding="utf-8")
    (tmp_path / "template").mkdir()
    monkeypatch.chdir(folder)
    return tmp_path


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_it_is_written_once_and_then_up_to_date(soln, capsys):
    run = ["../template", "--repo", REPO]
    assert main([*run, "--dry-run"]) == 0 and files(soln / "template") == {}
    assert main([*run, "--check"]) == 1 and files(soln / "template") == {}
    assert main(run) == 0
    made = files(soln / "template")
    assert set(made) == {"README.md", "CLAUDE.md", ".gitignore", ".claude/settings.json",
                         ".claude/skills/llmgrader-work/SKILL.md", ".claude/skills/llmgrader-work/.installed"}
    assert main([*run, "--check"]) == 0 and main(run) == 0 and files(soln / "template") == made
    assert not any(b"SECRET" in data or b"\r" in data for data in made.values())
    for name in ("README.md", "CLAUDE.md"):
        assert REPO in made[name].decode() and "https://portal.example.com/c/mycourse" in made[name].decode()
    # `start` can update this skill later, and does not take it for one that somebody edited.
    assert skill.install(soln / "template")[1] == "same"


def test_what_the_instructor_wrote_stays(soln, capsys):
    target = soln / "template"
    (target / "README.md").write_text("# mycourse-work-template\nA starter.\n", encoding="utf-8")     # as GitHub makes it
    run = ["../template", "--repo", REPO]
    assert main(run) == 0 and "Make your own private copy" in (target / "README.md").read_text(encoding="utf-8")
    ours = (target / "CLAUDE.md").read_text(encoding="utf-8") + "\nOur rules on AI.\n"
    (target / "CLAUDE.md").write_text(ours, encoding="utf-8")
    (target / ".gitignore").write_text("old", encoding="utf-8")
    capsys.readouterr()
    assert main(run) == 0
    assert (target / "CLAUDE.md").read_text(encoding="utf-8") == ours and "Note:" not in capsys.readouterr().out
    assert (target / ".gitignore").read_text(encoding="utf-8") != "old"
    assert main(["../template", "--repo", REPO + "2"]) == 0 and "does not have https://github.com/ada/mycourse2" in capsys.readouterr().out


def test_the_connector_comes_from_the_mcp_config(soln):
    Path("llmgrader_mcp_config.xml").write_text("<any/>", encoding="utf-8")
    assert main(["../template", "--repo", REPO, "--no-connector"]) == 0 and not (soln / "template/.mcp.json").exists()
    assert main(["../template", "--repo", REPO]) == 0
    assert json.loads((soln / "template/.mcp.json").read_text()) == {
        "mcpServers": {"mycourse": {"type": "http", "url": "https://portal.example.com/mcp"}}}


@pytest.mark.parametrize("change, says", [
    (lambda root: (root / "template/units").mkdir(), "looks like a course repository"),
    (lambda root: (root / "template").rmdir(), "is not a folder"),
    (lambda root: Path("llmgrader_config.xml").write_text(CONFIG.replace("https://portal", "http://portal")), "https://"),
    (lambda root: Path("llmgrader_config.xml").write_text("<llmgrader><course/></llmgrader>"), "<course_id> and <name> and <portal>"),
    (lambda root: Path("llmgrader_config.xml").unlink(), "cannot be read"),
])
def test_a_refusal_writes_nothing(soln, capsys, change, says):
    change(soln)
    assert main(["../template", "--repo", REPO]) == 1
    assert says in capsys.readouterr().err and files(soln / "template") == {}


@pytest.mark.parametrize("repo", ["", "https://example.com/a/b", "https://github.com/a"])
def test_it_needs_the_course_repository(soln, capsys, repo):
    assert main(["../template", "--repo", repo]) == 1 and "public repository" in capsys.readouterr().err


def test_an_old_tool_is_refused(soln, capsys, monkeypatch):
    monkeypatch.setattr("llmgrader_lab.__version__", "0.7.0")
    assert main(["../template", "--repo", REPO]) == 1 and "llmgrader-lab>=0.8" in capsys.readouterr().err


def test_the_settings_never_allow_a_paid_grade():
    permissions = json.loads(starter.settings())["permissions"]
    assert not any("--regrade" in rule or re.search(r"llmgrader_work grade (?!\* --dry-run\))", rule) for rule in permissions["allow"])
    commands = set(next(a.choices for a in work_parser()._actions if a.choices and "grade" in a.choices))
    assert {c.split()[0] for c in starter.FREE + starter.ASK} <= commands
