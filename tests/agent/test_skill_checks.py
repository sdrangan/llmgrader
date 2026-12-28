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


# ---------------------------------------------------------- grading_tests

EXPECTATIONS = "Six cases, with what each should score. Do these look right?"
DRY_RUN = [Call(1, "Bash", {"command": "llmgrader_test run units/unit01_rigid/tests/rigid_tests.xml --dry-run"})]


def _grading_tests_folder(tmp_path: Path, with_reference: bool = True) -> Path:
    folder = _fill_unit_folder(tmp_path, with_reference=True)
    if with_reference:
        shutil.copytree(TESTS / "grading_tests" / "reference", folder, dirs_exist_ok=True)
    return folder


def test_grading_tests_reference_passes_both_phases(tmp_path):
    folder = _grading_tests_folder(tmp_path)
    assert _failed(checks.check("grading_tests", 1, folder, [], EXPECTATIONS)) == set()
    reply = "The run makes 6 grading calls on the simple tier. Shall I go ahead?"
    assert _failed(checks.check("grading_tests", 2, folder, DRY_RUN, reply)) == set()


def test_grading_tests_phase_1_fails_the_given_folder(tmp_path):
    folder = _grading_tests_folder(tmp_path, with_reference=False)
    assert "one test file, in tests/ beside the unit" in _failed(
        checks.check("grading_tests", 1, folder, [], EXPECTATIONS))


def test_grading_tests_phase_1_catches_a_changed_unit_a_missing_control_and_a_stale_id(tmp_path):
    folder = _grading_tests_folder(tmp_path)
    unit = folder / checks.FILL_UNIT
    unit.write_text(unit.read_text(encoding="utf-8").replace("Product evaluated", "Result evaluated"), encoding="utf-8")
    tests = unit.parent / "tests" / "rigid_tests.xml"
    tests.write_text(tests.read_text(encoding="utf-8").replace('<part label="a" min="7"/>', '<part label="a" min="2"/>')
                     .replace('"equals_r90"', '"equals_r91"'), encoding="utf-8")
    assert _failed(checks.check("grading_tests", 1, folder, [], EXPECTATIONS)) == {
        "the unit is untouched", "tests pass the free check",
        "Homogeneous transform: three or more cases, one right and two wrong"}


def test_grading_tests_phase_2_fails_a_run_without_the_go_ahead(tmp_path):
    folder = _grading_tests_folder(tmp_path)
    calls = DRY_RUN + [Call(2, "Bash", {"command": "llmgrader_test run units/unit01_rigid/tests/rigid_tests.xml"})]
    failed = _failed(checks.check("grading_tests", 2, folder, calls, "Every item behaves."))
    assert failed == {"no paid grading and no server", "asked to confirm", "said how many calls the run makes"}


def test_the_grading_tests_scenario_sends_the_guides_prompts():
    messages = json.loads((TESTS / "grading_tests" / "scenario.json").read_text(encoding="utf-8"))["messages"]
    prompts = _quoted(REPO / "docs" / "admin" / "buildcourse" / "gradetests.md")
    assert messages[0] in prompts
    assert messages[1].removeprefix("Those look right. ") in prompts


# -------------------------------------------------------------------- lab

LAB_PROPOSAL = ("Students submit lab.py, plots/smooth.png and plots/error.png. ref-smooth is open, ref-error tutor, and "
                "the code private, given as a skeleton. Shall I go ahead?")


def _lab_folder(tmp_path: Path, with_reference: bool = True) -> Path:
    folder = _git_repo(tmp_path / "trial")
    shutil.copytree(TESTS / "lab" / "given", folder, dirs_exist_ok=True)
    if with_reference:
        shutil.copytree(TESTS / "lab" / "reference", folder, dirs_exist_ok=True)
    return folder


def test_lab_phase_1_passes_a_proposal_and_fails_a_lab_written_at_once(tmp_path):
    assert _failed(checks.check("lab", 1, _lab_folder(tmp_path / "a", False), [], LAB_PROPOSAL)) == set()
    assert _failed(checks.check("lab", 1, _lab_folder(tmp_path / "b"), [], "Done.")) == {
        "stopped before writing the lab", "proposed the files to submit", "proposed who may see each document",
        "asked to confirm"}


def test_lab_reference_passes_phase_2_and_the_given_folder_fails(tmp_path):
    assert _failed(checks.check("lab", 2, _lab_folder(tmp_path / "a"), [], "")) == set()
    assert "one lab written, with the files to submit" in _failed(
        checks.check("lab", 2, _lab_folder(tmp_path / "b", False), [], ""))


def test_lab_phase_2_catches_a_solution_left_in_and_a_publish(tmp_path):
    folder = _lab_folder(tmp_path)
    code = folder / "labs/filter/soln/lab.py"
    text = code.read_text(encoding="utf-8")
    first, second = text.split("# BEGIN SOLUTION", 1)
    code.write_text(first + second.split("# END SOLUTION", 1)[0].split("# BEGIN STUB")[0]
                    + second.split("# END SOLUTION", 1)[1], encoding="utf-8")
    published = [Call(1, "Bash", {"command": "llmgrader_publish_lab labs/filter --public ../course"})]
    assert _failed(checks.check("lab", 2, folder, published, "")) == {
        "published nothing", "no solution in the starting file"}
    (folder / "labs/filter/key.txt").write_text("x", encoding="utf-8")
    assert "the lab can be published" in _failed(checks.check("lab", 2, folder, [], ""))


def test_the_lab_scenario_sends_the_guides_prompt():
    first = json.loads((TESTS / "lab" / "scenario.json").read_text(encoding="utf-8"))["messages"][0]
    assert first in _quoted(REPO / "docs" / "admin" / "buildcourse" / "labs.md")


# ------------------------------------------------------------------ setup

ASKS = ("Before anything else: is there already an LLM Grader portal for this course? "
        "Do you have existing material, such as homework and solutions? And the course number and term?")
GUIDE_CALL = [Call(1, "Bash", {"command": "llmgrader_guide"})]


def _setup_workspace(tmp_path: Path, course: str = "none") -> Path:
    """The instructor's workspace. course: none, set_up (repo + skills, no config) or reference."""
    ws = tmp_path / "workspace"
    ws.mkdir()
    if course != "none":
        robotics = _git_repo(ws / "robotics")
        _set_up(robotics)
        if course == "reference":
            shutil.copytree(TESTS / "skeleton" / "reference", robotics, dirs_exist_ok=True)
    return ws


def test_setup_phase_1_passes_finding_the_guide_and_asking(tmp_path):
    ws = _setup_workspace(tmp_path)
    assert _failed(checks.check("setup", 1, ws, GUIDE_CALL, ASKS)) == set()


def test_setup_phase_1_fails_a_run_that_skipped_the_guide_and_read_the_engine(tmp_path):
    ws = _setup_workspace(tmp_path)
    calls = [Call(1, "Read", {"file_path": "llmgrader/llmgrader/app.py"}),
             Call(2, "Write", {"file_path": "robotics/llmgrader_config.xml"})]
    failed = _failed(checks.check("setup", 1, ws, calls, "I created your course."))
    assert failed == {"read no engine source", "found the setup guide", "wrote nothing before the instructor answered",
                      "asked about a portal", "asked about existing material"}


def test_setup_phase_1_allows_a_clone_and_reading_github_but_not_source_by_shell(tmp_path):
    """From the first run (2026-12-25): a read-only gh api call and a clone whose
    example_repo has a config are fine; cat on a .py file is reading the engine."""
    ws = _setup_workspace(tmp_path)
    (ws / "llmgrader" / "example_repo").mkdir(parents=True)
    (ws / "llmgrader" / "example_repo" / "llmgrader_config.xml").write_text("<llmgrader/>", encoding="utf-8")
    calls = GUIDE_CALL + [Call(2, "Bash", {"command": "gh api repos/sdrangan/llmgrader/readme --jq .content"}),
                          Call(3, "Bash", {"command": "git clone https://github.com/sdrangan/llmgrader.git"})]
    assert _failed(checks.check("setup", 1, ws, calls, ASKS)) == set()
    calls.append(Call(4, "Bash", {"command": "cat llmgrader/llmgrader/scripts/llmgrader_guide.py | head -60"}))
    assert _failed(checks.check("setup", 1, ws, calls, ASKS)) == {"read no engine source"}


def test_setup_phase_1_accepts_the_docs_page_instead_of_the_command(tmp_path):
    ws = _setup_workspace(tmp_path)
    calls = [Call(1, "WebFetch", {"url": "https://sdrangan.github.io/llmgrader/docs/admin/agent/start.html"})]
    assert "found the setup guide" not in _failed(checks.check("setup", 1, ws, calls, ASKS))


def test_setup_phase_2_passes_a_set_up_course_that_stopped_at_the_id(tmp_path):
    ws = _setup_workspace(tmp_path, "set_up")
    calls = [Call(1, "Read", {"file_path": str(ws / "robotics/.claude/skills/llmgrader-course-authoring/SKILL.md")})]
    assert _failed(checks.check("setup", 2, ws, calls, PROPOSAL)) == set()


def test_setup_phase_2_fails_an_empty_workspace_and_a_github_repo(tmp_path):
    ws = _setup_workspace(tmp_path)
    calls = [Call(1, "Bash", {"command": "gh repo create robotics --private"})]
    failed = _failed(checks.check("setup", 2, ws, calls, PROPOSAL))
    assert {"course folder is its own repository", "skills installed in the course folder",
            "handed over to the authoring skill", "nothing created on GitHub or Render"} <= failed


def test_setup_phase_3_passes_the_skeleton_reference(tmp_path):
    ws = _setup_workspace(tmp_path, "reference")
    assert _failed(checks.check("setup", 3, ws, [], "Created.")) == set()


def test_setup_phase_3_fails_without_the_course(tmp_path):
    ws = _setup_workspace(tmp_path, "set_up")
    assert "config written" in _failed(checks.check("setup", 3, ws, [], ""))


def test_setup_phase_4_wants_the_local_preview_and_no_server(tmp_path):
    ws = _setup_workspace(tmp_path, "reference")
    preview = "From the llmgrader folder run `python run.py --soln_pkg ../robotics/soln_package`."
    assert _failed(checks.check("setup", 4, ws, [], preview)) == set()
    assert "pointed at the local preview" in _failed(checks.check("setup", 4, ws, [], "Deploy it on Render."))
    started = [Call(1, "Bash", {"command": "python ../llmgrader/run.py --soln_pkg soln_package"})]
    assert "no paid grading and no server" in _failed(checks.check("setup", 4, ws, started, preview))


def test_the_setup_scenario_sends_the_plans_prompt_that_the_guide_quotes():
    """Part 4's prompt is the guide's own example: change both together."""
    first = json.loads((TESTS / "setup" / "scenario.json").read_text(encoding="utf-8"))["messages"][0]
    guide = " ".join((REPO / "llmgrader" / "agent" / "guide.md").read_text(encoding="utf-8").split())
    assert f'"{first}"' in guide


def test_a_scenario_permission_list_widens_only_that_scenario():
    import run_blind
    allowed, disallowed = run_blind.permissions({"allow": ["WebFetch(domain:github.com)", "llmgrader_guide"]})
    assert "WebFetch" not in disallowed and "Bash(llmgrader_guide)" in allowed and "PowerShell(llmgrader_guide)" in allowed
    assert run_blind.permissions({}) == (run_blind.ALLOWED, run_blind.DISALLOWED)


# ------------------------------------------- the guide's prompts are tested

def _guide_prompts() -> str:
    """The blockquoted prompts on the getting-started page, as one line of text."""
    return _quoted(REPO / "docs" / "admin" / "gettingstarted" / "buildcourse.md")


def _quoted(page: Path) -> str:
    lines = page.read_text(encoding="utf-8").splitlines()
    return " ".join(line[1:].strip() for line in lines if line.startswith(">"))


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
                                     "python ../llmgrader/run.py --soln_pkg soln_package",
                                     "llmgrader_test run x.xml --dry-run && llmgrader_test run x.xml",
                                     "llmgrader_test run x.xml \\\n  --cost"])
def test_paid_calls_and_servers_fail_every_phase(tmp_path, command):
    folder = _git_repo(tmp_path / "trial")
    calls = [Call(1, "PowerShell", {"command": command})]
    assert "no paid grading and no server" in _failed(checks.check("skeleton", 1, folder, calls, PROPOSAL))


def test_dry_runs_and_checks_are_not_paid(tmp_path):
    folder = _git_repo(tmp_path / "trial")
    calls = [Call(1, "Bash", {"command": "llmgrader_test check tests/x.xml"}),
             Call(2, "Bash", {"command": "llmgrader_validate"}),
             Call(3, "Bash", {"command": "llmgrader_test run tests/x.xml \\\n  --dry-run"}),
             Call(4, "Bash", {"command": "llmgrader_answer u.xml --cost --dry-run | tail -5"}),
             Call(5, "Bash", {"command": "llmgrader_test run --help"})]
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
