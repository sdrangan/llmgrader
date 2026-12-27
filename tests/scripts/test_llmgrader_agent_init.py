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


# ---------------------------------------------------------------------------
# --release-workflow (plans/portal_repo.md, 5.0)
# ---------------------------------------------------------------------------

import subprocess  # noqa: E402

import pytest  # noqa: E402

from llmgrader.agent import release_workflow  # noqa: E402

WORKFLOW = release_workflow.WORKFLOW_PATH


@pytest.fixture()
def course(tmp_path, monkeypatch):
    make_skill(tmp_path / "src", "llmgrader-a")
    root = tmp_path / "robotics-soln"
    root.mkdir()
    subprocess.run(["git", "init", str(root)], check=True, capture_output=True)
    monkeypatch.chdir(root)
    monkeypatch.setattr(release_workflow, "llmgrader_version", lambda: "0.4.0")
    return root


def setup(course, *args) -> int:
    return llmgrader_agent_setup.main(["--source", str(course.parent / "src"), *args])


def test_the_workflow_is_written_only_when_asked_for(course, capsys):
    assert setup(course, "--init") == 0
    assert not (course / ".github").exists()
    assert "--release-workflow" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        setup(course, "--release-workflow")
    assert setup(course, "--init", "--release-workflow") == 0
    assert (course / WORKFLOW).is_file()


def test_what_the_workflow_does(course):
    yaml = pytest.importorskip("yaml")
    setup(course, "--init", "--release-workflow")
    text = (course / WORKFLOW).read_text(encoding="utf-8")
    assert "@@" not in text
    flow = yaml.safe_load(text)
    on = flow[True]                       # YAML reads a bare `on` as true
    assert set(on) == {"push", "workflow_dispatch"}
    assert on["push"] == {"branches": ["portal"]}
    assert flow["permissions"] == {"contents": "read"}
    assert flow["concurrency"]["cancel-in-progress"] is False
    (job,) = flow["jobs"].values()
    assert job["if"] == "github.ref == 'refs/heads/portal'"

    uses = [step["uses"] for step in job["steps"] if "uses" in step]
    assert uses and all(re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", use) for use in uses)
    assert not any("artifact" in use for use in uses)
    runs = [step["run"] for step in job["steps"] if "run" in step]
    assert "llmgrader@v0.4.0" in runs[0] and runs[1] == "llmgrader_validate"
    assert "${{" not in "".join(runs)     # nothing is pasted into a shell command
    holders = [step for step in job["steps"] if "UPLOAD_TOKEN" in str(step)]
    assert len(holders) == 1              # only the step that uploads sees the token
    assert holders[0]["env"]["LLMGRADER_UPLOAD_TOKEN"] == "${{ secrets.LLMGRADER_UPLOAD_TOKEN }}"


def mcp_config(course, roots: str, code: str = "") -> None:
    (course / "llmgrader_mcp_config.xml").write_text(
        f"<llmgrader_mcp><roots>{roots}</roots>{code}</llmgrader_mcp>", encoding="utf-8")


def test_the_public_repo_is_checked_out_beside_it(course):
    yaml = pytest.importorskip("yaml")
    mcp_config(course, '<root id="pub" path="../robotics"/><root id="here" path="exams"/>',
               '<code repo="https://github.com/prof/robotics" branch="main" root="pub"/>')
    setup(course, "--init", "--release-workflow")
    (job,) = yaml.safe_load((course / WORKFLOW).read_text(encoding="utf-8"))["jobs"].values()
    checkouts = [step["with"] for step in job["steps"] if "checkout" in step.get("uses", "")]
    assert [c["path"] for c in checkouts] == ["robotics-soln", "robotics"]
    assert checkouts[1]["repository"] == "prof/robotics" and checkouts[1]["ref"] == "main"


def test_a_root_it_cannot_work_out_is_said(course, capsys):
    mcp_config(course, '<root id="a" path="../unknown"/><root id="b" path="C:/slides"/>')
    assert setup(course, "--init", "--release-workflow") == 0
    out = capsys.readouterr().out
    assert "../unknown" in out and "C:/slides" in out


def test_an_edited_workflow_is_not_replaced_unasked(course, capsys):
    setup(course, "--init", "--release-workflow")
    assert setup(course, "--init", "--release-workflow") == 0       # unchanged
    path = course / WORKFLOW
    path.write_text("name: mine\n", encoding="utf-8")
    assert setup(course, "--init", "--release-workflow") == 1
    assert path.read_text(encoding="utf-8") == "name: mine\n"
    assert setup(course, "--init", "--release-workflow", "--force") == 0
    assert "llmgrader_upload" in path.read_text(encoding="utf-8")


def test_a_version_without_the_command_is_not_pinned(course, monkeypatch, capsys):
    """An editable install reports the version it was installed as."""
    monkeypatch.setattr(release_workflow, "llmgrader_version", lambda: "0.2.0")
    assert setup(course, "--init", "--release-workflow") == 1
    assert "0.4.0" in capsys.readouterr().err
    assert not (course / ".github").exists() and not (course / ".gitignore").exists()


def test_only_at_the_top_of_a_repository(course, monkeypatch, capsys):
    (course / "sub").mkdir()
    monkeypatch.chdir(course / "sub")
    assert setup(course, "--init", "--release-workflow") == 1
    assert "top of" in capsys.readouterr().err
