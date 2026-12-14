import json
from pathlib import Path

import pytest

from llmgrader.agent import install
from llmgrader.agent.install import MANIFEST_NAME, plan_install, apply_plan, RefusedError
from llmgrader.scripts import llmgrader_agent_setup


def make_skill(source: Path, name: str, body: str = "body", extra: dict | None = None) -> Path:
    d = source / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: test\n---\n{body}\n", encoding="utf-8")
    for rel, text in (extra or {}).items():
        (d / rel).write_text(text, encoding="utf-8")
    return d


def statuses(source: Path, target: Path) -> dict[str, str]:
    return {s.name: s.status for s in plan_install(source, target).states}


def run(source: Path, target: Path, *extra: str) -> int:
    return llmgrader_agent_setup.main(["--source", str(source), "--target", str(target), *extra])


@pytest.fixture
def dirs(tmp_path):
    source, target = tmp_path / "src", tmp_path / "home" / ".claude" / "skills"
    source.mkdir()
    return source, target


def test_install_copies_skills_and_records_hashes(dirs):
    source, target = dirs
    make_skill(source, "llmgrader-a", extra={"parse.md": "phase"})
    (source / "README.md").write_text("not a skill", encoding="utf-8")

    assert run(source, target) == 0

    assert (target / "llmgrader-a" / "SKILL.md").is_file()
    assert (target / "llmgrader-a" / "parse.md").read_text(encoding="utf-8") == "phase"
    assert not (target / "README.md").exists()
    manifest = json.loads((target / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert set(manifest["skills"]["llmgrader-a"]["files"]) == {"SKILL.md", "parse.md"}
    assert str(source) not in (target / MANIFEST_NAME).read_text(encoding="utf-8")


def test_an_older_manifests_source_path_is_dropped(dirs):
    source, target = dirs
    make_skill(source, "llmgrader-a")
    run(source, target)
    path = target / MANIFEST_NAME
    old = json.loads(path.read_text(encoding="utf-8"))
    old["source"] = "C:\\Users\\someone\\llmgrader\\agent\\skills"
    path.write_text(json.dumps(old), encoding="utf-8")

    run(source, target)
    assert "source" not in json.loads(path.read_text(encoding="utf-8"))


def test_rerun_is_a_noop(dirs):
    source, target = dirs
    make_skill(source, "llmgrader-a")
    run(source, target)
    assert statuses(source, target) == {"llmgrader-a": "current"}


def test_changed_source_updates_an_untouched_copy(dirs):
    source, target = dirs
    make_skill(source, "llmgrader-a", body="v1")
    run(source, target)
    make_skill(source, "llmgrader-a", body="v2", extra={"grade.md": "new phase"})

    assert statuses(source, target) == {"llmgrader-a": "update"}
    assert run(source, target) == 0
    assert "v2" in (target / "llmgrader-a" / "SKILL.md").read_text(encoding="utf-8")
    assert (target / "llmgrader-a" / "grade.md").is_file()
    assert statuses(source, target) == {"llmgrader-a": "current"}


def test_file_dropped_from_source_is_removed(dirs):
    source, target = dirs
    skill = make_skill(source, "llmgrader-a", extra={"old.md": "x"})
    run(source, target)
    (skill / "old.md").unlink()
    run(source, target)
    assert not (target / "llmgrader-a" / "old.md").exists()


def test_local_edit_is_refused_and_nothing_changes(dirs):
    source, target = dirs
    make_skill(source, "llmgrader-a", body="v1")
    make_skill(source, "llmgrader-b", body="v1")
    run(source, target)
    (target / "llmgrader-a" / "SKILL.md").write_text("edited by hand", encoding="utf-8")
    make_skill(source, "llmgrader-b", body="v2")

    assert run(source, target) == 1
    # refused as a whole: b was not updated either
    assert "v1" in (target / "llmgrader-b" / "SKILL.md").read_text(encoding="utf-8")
    assert (target / "llmgrader-a" / "SKILL.md").read_text(encoding="utf-8") == "edited by hand"


def test_added_file_in_copy_counts_as_an_edit(dirs):
    source, target = dirs
    make_skill(source, "llmgrader-a")
    run(source, target)
    (target / "llmgrader-a" / "notes.md").write_text("mine", encoding="utf-8")
    assert statuses(source, target) == {"llmgrader-a": "modified"}


def test_force_replaces_an_edited_copy(dirs):
    source, target = dirs
    make_skill(source, "llmgrader-a", body="v1")
    run(source, target)
    (target / "llmgrader-a" / "SKILL.md").write_text("edited", encoding="utf-8")

    assert run(source, target, "--force") == 0
    assert "v1" in (target / "llmgrader-a" / "SKILL.md").read_text(encoding="utf-8")


def test_same_name_not_installed_by_llmgrader_is_refused(dirs):
    source, target = dirs
    make_skill(source, "llmgrader-a")
    (target / "llmgrader-a").mkdir(parents=True)
    (target / "llmgrader-a" / "SKILL.md").write_text("someone else's", encoding="utf-8")

    assert statuses(source, target) == {"llmgrader-a": "foreign"}
    with pytest.raises(RefusedError):
        apply_plan(plan_install(source, target))


def test_retired_skill_is_removed(dirs):
    source, target = dirs
    skill = make_skill(source, "llmgrader-old")
    make_skill(source, "llmgrader-a")
    run(source, target)
    import shutil
    shutil.rmtree(skill)

    assert statuses(source, target)["llmgrader-old"] == "retired"
    run(source, target)
    assert not (target / "llmgrader-old").exists()
    manifest = json.loads((target / MANIFEST_NAME).read_text(encoding="utf-8"))
    assert set(manifest["skills"]) == {"llmgrader-a"}


def test_other_skills_in_the_target_are_left_alone(dirs):
    source, target = dirs
    make_skill(source, "llmgrader-a")
    mine = target / "my-own-skill"
    mine.mkdir(parents=True)
    (mine / "SKILL.md").write_text("mine", encoding="utf-8")

    run(source, target)
    assert (mine / "SKILL.md").read_text(encoding="utf-8") == "mine"
    assert "my-own-skill" not in statuses(source, target)


def test_list_writes_nothing(dirs):
    source, target = dirs
    make_skill(source, "llmgrader-a")
    assert run(source, target, "--list") == 0
    assert not target.exists()


def test_no_skills_shipped_is_not_an_error(dirs, capsys):
    source, target = dirs
    assert run(source, target) == 0
    assert "No skills ship" in capsys.readouterr().out


def test_default_target_is_the_current_workspace(dirs, tmp_path, monkeypatch):
    source, _ = dirs
    make_skill(source, "llmgrader-a")
    course = tmp_path / "course"
    course.mkdir()
    monkeypatch.chdir(course)

    assert llmgrader_agent_setup.main(["--source", str(source)]) == 0
    assert (course / ".claude" / "skills" / "llmgrader-a" / "SKILL.md").is_file()


def test_shipped_skills_follow_the_naming_convention():
    for name, path in install.find_skills(install.shipped_skills_dir()).items():
        assert name.startswith("llmgrader-"), name
        head = (path / "SKILL.md").read_text(encoding="utf-8").split("---")[1]
        assert f"name: {name}" in head
        assert "description:" in head
