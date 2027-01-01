"""The starter repository that students copy (services/starter.py)."""

import fnmatch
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
    assert set(made) == {"README.md", "AGENTS.md", "CLAUDE.md", ".gitignore", ".claude/settings.json",
                         ".vscode/launch.json", ".vscode/extensions.json",
                         *(f"{folder}/skills/llmgrader-work/{name}" for folder in (".claude", ".agents")
                           for name in ("SKILL.md", ".installed"))}
    assert main([*run, "--check"]) == 0 and main(run) == 0 and files(soln / "template") == made
    assert not any(b"SECRET" in data or b"\r" in data for data in made.values())
    assert made["CLAUDE.md"] == b"@AGENTS.md\n"
    for name in ("README.md", "AGENTS.md"):
        assert REPO in made[name].decode() and "https://portal.example.com/c/mycourse" in made[name].decode()
    # `start` can update this skill later, and does not take it for one that somebody edited.
    assert [state for _, state in skill.install(soln / "template")] == ["same", "same"]


def test_what_the_instructor_wrote_stays(soln, capsys):
    target = soln / "template"
    (target / "README.md").write_text("# mycourse-work-template\nA starter.\n", encoding="utf-8")     # as GitHub makes it
    run = ["../template", "--repo", REPO]
    assert main(run) == 0 and "Make your work repo" in (target / "README.md").read_text(encoding="utf-8")
    ours = (target / "AGENTS.md").read_text(encoding="utf-8") + "\nOur rules on AI.\n"
    (target / "AGENTS.md").write_text(ours, encoding="utf-8")
    (target / ".gitignore").write_text("old", encoding="utf-8")
    (target / ".vscode/launch.json").write_text("{}", encoding="utf-8")
    capsys.readouterr()
    assert main(run) == 0
    assert (target / "AGENTS.md").read_text(encoding="utf-8") == ours and "Note:" not in capsys.readouterr().out
    assert (target / ".gitignore").read_text(encoding="utf-8") != "old"
    assert (target / ".vscode/launch.json").read_text(encoding="utf-8") == "{}", "the course may have its own"
    assert main(["../template", "--repo", REPO + "2"]) == 0 and "does not have https://github.com/ada/mycourse2" in capsys.readouterr().out


def test_rules_in_an_older_claude_md_are_to_be_moved(soln, capsys):
    (soln / "template/CLAUDE.md").write_text("# My course\n\nOur rules on AI.\n", encoding="utf-8")
    assert main(["../template", "--repo", REPO]) == 0
    assert "Our rules" in (soln / "template/CLAUDE.md").read_text(encoding="utf-8")
    assert "Move what is yours in it" in capsys.readouterr().out


@pytest.mark.parametrize("at", ["", "../.venv/Scripts/", "../.venv/bin/"])
def test_what_claude_asks_about(soln, at):
    """With Claude Code's rules: what is in `ask` counts before what is in `allow`, and * is any text."""
    assert main(["../template", "--repo", REPO]) == 0
    rules = json.loads((soln / "template/.claude/settings.json").read_text())["permissions"]

    def said(command):
        return next((kind for kind in ("ask", "allow") for rule in rules[kind] if rule.startswith("Bash(")
                     and fnmatch.fnmatchcase(command, rule[5:-1])), "no rule")

    for free in ("llmgrader_work check labs/one", "llmgrader_work grade labs/one --dry-run", "llmgrader_work submit labs/one",
                 "python labs/one/lab_build.py", "python labs/one/lab_build.py --through points_check"):
        assert said(at + free) == "allow", free
    for asks in ("llmgrader_work grade labs/one --yes", "llmgrader_work grade labs/one", "llmgrader_work submit --yes",
                 "llmgrader_work submit --yes labs/one", "llmgrader_work copy_grades labs/one --yes",
                 "python labs/one/lab_build.py --grade a --yes", "python labs/one/lab_build.py --grade=a",
                 "python -m pip install x", "python other.py"):
        assert said(at + asks) != "allow", asks


def test_the_connector_comes_from_the_mcp_config(soln):
    Path("llmgrader_mcp_config.xml").write_text("<any/>", encoding="utf-8")
    assert main(["../template", "--repo", REPO, "--no-connector"]) == 0
    assert not {".mcp.json", ".vscode/mcp.json", ".codex/config.toml"} & set(files(soln / "template"))
    assert main(["../template", "--repo", REPO]) == 0
    assert json.loads((soln / "template/.mcp.json").read_text()) == {
        "mcpServers": {"mycourse": {"type": "http", "url": "https://portal.example.com/mcp"}}}
    assert json.loads((soln / "template/.vscode/mcp.json").read_text()) == {
        "servers": {"mycourse": {"type": "http", "url": "https://portal.example.com/mcp"}}}
    assert (soln / "template/.codex/config.toml").read_text() == (
        '[mcp_servers."mycourse"]\nurl = "https://portal.example.com/mcp"\n')
    assert "mcp__mycourse" in json.loads((soln / "template/.claude/settings.json").read_text())["permissions"]["allow"]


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
    assert main(["../template", "--repo", REPO]) == 1 and "llmgrader-lab>=0.12.0" in capsys.readouterr().err


def test_the_settings_never_allow_a_paid_grade():
    permissions = json.loads(starter.settings(starter.Course("c", "C", "https://p.example.com", "https://github.com/a/c", True)))["permissions"]
    assert not any("--regrade" in rule or re.search(r"llmgrader_work grade (?!\* --dry-run\))", rule) for rule in permissions["allow"])
    commands = set(next(a.choices for a in work_parser()._actions if a.choices and "grade" in a.choices))
    assert {c.split()[0] for c in starter.FREE + starter.ASK} <= commands
