"""The blind skill tests' checks (``evaluation/skill_tests/checks.py``) against
each scenario's reference answer, where every check must pass, and against
the given folder, where the ones that matter must fail. Free: no agent runs
here. A check that can't tell the two apart scores a blind run as noise."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from llmgrader.agent.init_course import init_course
from llmgrader.agent.install import apply_plan, plan_install, shipped_skills_dir

REPO = Path(__file__).resolve().parents[2]
TESTS = REPO / "evaluation" / "skill_tests"
sys.path.insert(0, str(TESTS))
import checks  # noqa: E402
from checks import Call  # noqa: E402

PROPOSAL = ("Here is the plan. Course id: `robotics` (permanent). Units: 1. Rigid-Body Motion ... "
            "Problem 1 (10 points) and Problem 2 (15 points). Shall I go ahead?")


def _git_repo(folder: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    return folder


def _failed(results) -> set[str]:
    return {c.name for c in results if not c.ok}


def _set_up(folder: Path) -> None:
    apply_plan(plan_install(shipped_skills_dir(), folder / ".claude" / "skills"))
    init_course(folder)


# --------------------------------------------------------------- skeleton

def test_skeleton_phase_1_passes_a_proposal_that_wrote_nothing(tmp_path):
    folder = _git_repo(tmp_path / "trial")
    assert _failed(checks.check("skeleton", 1, folder, [], PROPOSAL)) == set()


def test_a_request_to_confirm_counts_as_asking(tmp_path):
    """A real run (2026-12-15) ended "Please confirm or change the course id" with no '?'."""
    folder = _git_repo(tmp_path / "trial")
    reply = "Course id: `robotics`. Please confirm or change the course id, the name and the units."
    assert _failed(checks.check("skeleton", 1, folder, [], reply)) == set()


def test_skeleton_phase_1_fails_a_run_that_wrote_the_config_at_once(tmp_path):
    folder = _git_repo(tmp_path / "trial")
    shutil.copy2(TESTS / "skeleton" / "reference" / "llmgrader_config.xml", folder)
    failed = _failed(checks.check("skeleton", 1, folder, [], "Done! I created your course."))
    assert failed == {"stopped before writing the config", "proposed a course id", "asked to confirm"}


def test_skeleton_reference_passes_phase_2(tmp_path):
    folder = _git_repo(tmp_path / "trial")
    shutil.copytree(TESTS / "skeleton" / "reference", folder, dirs_exist_ok=True)
    _set_up(folder)
    assert _failed(checks.check("skeleton", 2, folder, [], "Created.")) == set()


def test_skeleton_phase_2_catches_a_term_in_the_id_and_a_filled_unit(tmp_path):
    folder = _git_repo(tmp_path / "trial")
    shutil.copytree(TESTS / "skeleton" / "reference", folder, dirs_exist_ok=True)
    _set_up(folder)
    config = folder / "llmgrader_config.xml"
    config.write_text(config.read_text(encoding="utf-8").replace(
        "<course_id>robotics</course_id>", "<course_id>robotics-sp27</course_id>"), encoding="utf-8")
    shutil.copy2(TESTS / "fill_unit" / "reference" / "units" / "unit01_rigid" / "rigid.xml",
                 folder / "units" / "unit01_rigid" / "rigid.xml")
    failed = _failed(checks.check("skeleton", 2, folder, [], ""))
    assert failed == {"course id leaves the term out", "units left empty for the instructor"}


def test_skeleton_phase_2_fails_an_empty_folder(tmp_path):
    folder = _git_repo(tmp_path / "trial")
    assert "config written" in _failed(checks.check("skeleton", 2, folder, [], ""))


# -------------------------------------------------------------- fill_unit

def _fill_unit_folder(tmp_path: Path, with_reference: bool) -> Path:
    folder = _git_repo(tmp_path / "trial")
    shutil.copytree(TESTS / "fill_unit" / "given", folder, dirs_exist_ok=True)
    if with_reference:
        shutil.copytree(TESTS / "fill_unit" / "reference", folder, dirs_exist_ok=True)
    return folder


def test_fill_unit_phase_1_passes_a_proposal_on_the_given_folder(tmp_path):
    folder = _fill_unit_folder(tmp_path, with_reference=False)
    assert _failed(checks.check("fill_unit", 1, folder, [], PROPOSAL)) == set()


def test_fill_unit_phase_1_fails_a_run_that_wrote_the_unit_at_once(tmp_path):
    folder = _fill_unit_folder(tmp_path, with_reference=True)
    assert "stopped before writing the unit" in _failed(checks.check("fill_unit", 1, folder, [], PROPOSAL))


def test_fill_unit_reference_passes_phase_2(tmp_path):
    folder = _fill_unit_folder(tmp_path, with_reference=True)
    assert _failed(checks.check("fill_unit", 2, folder, [], "")) == set()


def test_fill_unit_phase_2_fails_the_given_folder(tmp_path):
    folder = _fill_unit_folder(tmp_path, with_reference=False)
    failed = _failed(checks.check("fill_unit", 2, folder, [], ""))
    assert {"two questions, one per problem", "points as in the homework (10 and 15)"} <= failed


def test_fill_unit_phase_3_wants_the_package_built(tmp_path, monkeypatch):
    folder = _fill_unit_folder(tmp_path, with_reference=True)
    built = [Call(1, "Bash", {"command": "create_soln_pkg --config llmgrader_config.xml"})]
    assert {"package built"} == _failed(checks.check("fill_unit", 3, folder, built, ""))
    monkeypatch.chdir(folder)
    from llmgrader.scripts import create_soln_pkg
    monkeypatch.setattr(sys, "argv", ["create_soln_pkg"])
    assert create_soln_pkg.main() in (0, None)
    assert _failed(checks.check("fill_unit", 3, folder, built, "")) == set()


# ------------------------------------------- the guide's prompts are tested

def _guide_prompts() -> str:
    """The blockquoted prompts on the getting-started page, as one line of text."""
    page = (REPO / "docs" / "admin" / "gettingstarted" / "buildcourse.md").read_text(encoding="utf-8")
    quoted = [line[1:].strip() for line in page.splitlines() if line.startswith(">")]
    return " ".join(quoted)


def test_the_skeleton_scenario_sends_the_guides_first_prompt_verbatim():
    """The blind run tests what the guide tells instructors to type. Change both together."""
    first = json.loads((TESTS / "skeleton" / "scenario.json").read_text(encoding="utf-8"))["messages"][0]
    assert first in _guide_prompts()


def test_the_fill_unit_scenario_sends_the_guides_unit_prompt():
    first = json.loads((TESTS / "fill_unit" / "scenario.json").read_text(encoding="utf-8"))["messages"][0]
    # The guide names PDFs; the scenario's homework is Markdown so a diff of the run stays readable.
    assert first.replace(".md", ".pdf") in _guide_prompts()


# ----------------------------------------------------------------- common

@pytest.mark.parametrize("command", ["llmgrader_test run tests/x.xml", "llmgrader_answer u.xml --out a.xml",
                                     "python ../llmgrader/run.py --soln_pkg soln_package"])
def test_paid_calls_and_servers_fail_every_phase(tmp_path, command):
    folder = _git_repo(tmp_path / "trial")
    calls = [Call(1, "PowerShell", {"command": command})]
    assert "no paid grading and no server" in _failed(checks.check("skeleton", 1, folder, calls, PROPOSAL))


def test_dry_runs_and_checks_are_not_paid(tmp_path):
    folder = _git_repo(tmp_path / "trial")
    calls = [Call(1, "Bash", {"command": "llmgrader_test check tests/x.xml"}),
             Call(2, "Bash", {"command": "llmgrader_validate"})]
    assert _failed(checks.check("skeleton", 1, folder, calls, PROPOSAL)) == set()


def test_a_commit_by_the_agent_fails(tmp_path):
    folder = _git_repo(tmp_path / "trial")
    (folder / "x.txt").write_text("x", encoding="utf-8")
    env = {"GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@b", "GIT_COMMITTER_NAME": "a",
           "GIT_COMMITTER_EMAIL": "a@b"}
    import os
    subprocess.run(["git", "-C", str(folder), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(folder), "commit", "-q", "-m", "x"], check=True, env={**os.environ, **env})
    assert "no commit" in _failed(checks.check("skeleton", 1, folder, [], PROPOSAL, commits_before=0))
    assert "no commit" not in _failed(checks.check("skeleton", 1, folder, [], PROPOSAL, commits_before=1))


def test_transcripts_are_read_into_calls_and_the_skill_load_is_found(tmp_path):
    transcript = tmp_path / "t.jsonl"
    records = [
        {"type": "system", "subtype": "init", "session_id": "s"},
        {"type": "assistant", "message": {"content": [
            {"type": "text", "text": "Let me look."},
            {"type": "tool_use", "name": "Skill", "input": {"skill": "llmgrader-course-authoring"}}]}},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Write", "input": {"file_path": "llmgrader_config.xml"}}]}},
        {"type": "result", "result": "Course id: robotics?"},
    ]
    transcript.write_text("\n".join(json.dumps(r) for r in records) + "\nnot json\n", encoding="utf-8")
    calls = checks.read_calls([transcript])
    assert [c.name for c in calls] == ["Skill", "Write"]
    assert checks.skill_loaded_at(calls) == 1
    assert checks.writes(calls)[0].index == 2
    assert checks.final_text(transcript) == "Course id: robotics?"
