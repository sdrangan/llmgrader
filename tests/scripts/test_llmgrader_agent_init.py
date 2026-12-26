"""``llmgrader_agent_setup --init``: the course-independent parts of a course
repository, safe to re-run, merged into what is already there."""

import json
import re
from pathlib import Path

from llmgrader.agent.init_course import FREE_COMMANDS, GITIGNORE_LINES, allow_rules
from llmgrader.scripts import llmgrader_agent_setup

REPO = Path(__file__).resolve().parents[2]


def make_skill(source: Path, name: str) -> None:
    d = source / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: test\n---\nbody\n", encoding="utf-8")


def init(tmp_path: Path, monkeypatch) -> int:
    source = tmp_path / "src"
    if not source.exists():
        make_skill(source, "llmgrader-a")
    course = tmp_path / "course"
    course.mkdir(exist_ok=True)
    monkeypatch.chdir(course)
    return llmgrader_agent_setup.main(["--source", str(source), "--init"])


def test_a_fresh_folder_gets_skills_gitignore_and_permissions(tmp_path, monkeypatch):
    assert init(tmp_path, monkeypatch) == 0
    course = tmp_path / "course"
    assert (course / ".claude" / "skills" / "llmgrader-a" / "SKILL.md").is_file()
    assert (course / ".gitignore").read_text(encoding="utf-8").splitlines() == GITIGNORE_LINES
    allow = json.loads((course / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]["allow"]
    assert allow == allow_rules()
    assert "Bash(llmgrader_validate *)" in allow and "PowerShell(llmgrader_validate *)" in allow


def test_paid_commands_are_never_pre_allowed():
    rules = " ".join(allow_rules())
    assert "create_soln_pkg" not in rules  # free, but it replaces soln_package/
    for cmd in FREE_COMMANDS:
        if cmd.startswith(("llmgrader_exam grade", "llmgrader_exam split", "llmgrader_test run", "llmgrader_answer")):
            assert cmd.endswith(" --dry-run"), cmd
        assert not cmd.startswith("llmgrader_test *"), cmd


def test_rerunning_changes_nothing(tmp_path, monkeypatch, capsys):
    init(tmp_path, monkeypatch)
    course = tmp_path / "course"
    before = {p: p.read_bytes() for p in course.rglob("*") if p.is_file()}
    capsys.readouterr()

    assert init(tmp_path, monkeypatch) == 0
    assert {p: p.read_bytes() for p in course.rglob("*") if p.is_file()} == before
    assert "Done: 0 changed" in capsys.readouterr().out


def test_existing_files_are_merged_into(tmp_path, monkeypatch):
    course = tmp_path / "course"
    (course / ".claude").mkdir(parents=True)
    (course / ".gitignore").write_text("*.pyc\nsoln_package/", encoding="utf-8")   # no final newline
    (course / ".claude" / "settings.json").write_text(
        json.dumps({"model": "opus", "permissions": {"allow": ["Bash(git status)"], "deny": ["Bash(rm *)"]}}),
        encoding="utf-8",
    )

    assert init(tmp_path, monkeypatch) == 0
    assert (course / ".gitignore").read_text(encoding="utf-8") == "*.pyc\n" + "".join(f"{line}\n" for line in GITIGNORE_LINES)
    settings = json.loads((course / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert settings["model"] == "opus"
    assert settings["permissions"]["deny"] == ["Bash(rm *)"]
    assert settings["permissions"]["allow"][0] == "Bash(git status)"
    assert set(allow_rules()) <= set(settings["permissions"]["allow"])


def test_settings_that_do_not_parse_are_refused_and_nothing_is_written(tmp_path, monkeypatch, capsys):
    course = tmp_path / "course"
    (course / ".claude").mkdir(parents=True)
    (course / ".claude" / "settings.json").write_text("{not json", encoding="utf-8")

    assert init(tmp_path, monkeypatch) == 1
    assert "not valid JSON" in capsys.readouterr().err
    assert not (course / ".claude" / "skills").exists()
    assert not (course / ".gitignore").exists()


def test_the_setup_page_lists_exactly_what_init_allows():
    """docs/admin/gettingstarted/agent.md shows the permissions; they must not drift from the code."""
    page = (REPO / "docs" / "admin" / "gettingstarted" / "agent.md").read_text(encoding="utf-8")
    block = re.search(r"```json\n(.*?)```", page, re.S)
    assert block, "agent.md has no ```json block"
    assert json.loads(block.group(1))["permissions"]["allow"] == allow_rules()
