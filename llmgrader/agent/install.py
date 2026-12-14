"""Install llmgrader's agent skills into a skills directory.

The skills are part of llmgrader, not of a course: their source is
``llmgrader/agent/skills/<name>/``. They are copied into the course
repository's ``.claude/skills`` (the current directory by default) and
committed with it, so only course repos carry them, a TA or a cloud session
gets them with a clone, and an update shows up as a diff. The copy is
generated. A manifest in
the target records what was installed and a hash of every file, so a rerun
updates a copy nobody touched, refuses one that was edited by hand or that
llmgrader did not install, and removes a skill llmgrader no longer ships.

Every refusal is found before anything is written: an install either
completes or changes nothing.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, field
from importlib import metadata, resources
from pathlib import Path

MANIFEST_NAME = ".llmgrader-installed.json"
SKILL_FILE = "SKILL.md"
SKIP_PARTS = {"__pycache__"}

# Status of one skill, comparing what llmgrader ships with what the target holds.
NEW = "new"              # shipped, not installed
CURRENT = "current"      # installed and identical to what ships
UPDATE = "update"        # installed, untouched since, and what ships has changed
MODIFIED = "modified"    # installed, then edited in the target
FOREIGN = "foreign"      # a directory of that name llmgrader did not install
RETIRED = "retired"      # installed earlier, no longer shipped, untouched
RETIRED_MODIFIED = "retired-modified"  # no longer shipped, edited in the target

REFUSED = {MODIFIED, FOREIGN, RETIRED_MODIFIED}


def shipped_skills_dir() -> Path:
    return Path(str(resources.files("llmgrader").joinpath("agent", "skills")))


def default_target() -> Path:
    """The current workspace's project skills: only course repos carry them."""
    return Path.cwd() / ".claude" / "skills"


def llmgrader_version() -> str:
    try:
        return metadata.version("llmgrader")
    except metadata.PackageNotFoundError:
        return "unknown"


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hash_tree(root: Path) -> dict[str, str]:
    """Every file under ``root``, by POSIX relative path, to its sha256."""
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if path.is_file() and not SKIP_PARTS.intersection(rel.parts):
            out[rel.as_posix()] = _hash(path)
    return out


def find_skills(source: Path) -> dict[str, Path]:
    """Skill directories under ``source``: those holding a SKILL.md."""
    if not source.is_dir():
        return {}
    return {
        d.name: d
        for d in sorted(source.iterdir())
        if d.is_dir() and (d / SKILL_FILE).is_file()
    }


def read_manifest(target: Path) -> dict:
    path = target / MANIFEST_NAME
    if not path.is_file():
        return {"skills": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("skills", {})
    return data


@dataclass
class SkillState:
    name: str
    status: str
    detail: str = ""


@dataclass
class Plan:
    source: Path
    target: Path
    states: list[SkillState] = field(default_factory=list)

    @property
    def refused(self) -> list[SkillState]:
        return [s for s in self.states if s.status in REFUSED]


def _changed_files(installed: Path, recorded: dict[str, str]) -> list[str]:
    actual = hash_tree(installed) if installed.is_dir() else {}
    names = sorted(set(actual) | set(recorded))
    return [n for n in names if actual.get(n) != recorded.get(n)]


def plan_install(source: Path, target: Path) -> Plan:
    shipped = find_skills(source)
    recorded = read_manifest(target)["skills"]
    plan = Plan(source=source, target=target)

    for name in sorted(set(shipped) | set(recorded)):
        installed = target / name
        if name not in shipped:
            if not installed.exists():
                continue  # retired and already gone; the manifest entry is dropped
            changed = _changed_files(installed, recorded[name]["files"])
            if changed:
                plan.states.append(SkillState(name, RETIRED_MODIFIED, ", ".join(changed)))
            else:
                plan.states.append(SkillState(name, RETIRED))
            continue

        if not installed.exists():
            plan.states.append(SkillState(name, NEW))
            continue
        if name not in recorded:
            plan.states.append(SkillState(name, FOREIGN))
            continue
        changed = _changed_files(installed, recorded[name]["files"])
        if changed:
            plan.states.append(SkillState(name, MODIFIED, ", ".join(changed)))
        elif hash_tree(shipped[name]) == recorded[name]["files"]:
            plan.states.append(SkillState(name, CURRENT))
        else:
            plan.states.append(SkillState(name, UPDATE))
    return plan


def apply_plan(plan: Plan, *, force: bool = False) -> None:
    """Carry out ``plan``. Raises before writing anything if a skill is refused."""
    if plan.refused and not force:
        lines = [f"  {s.name}: {s.status}" + (f" ({s.detail})" if s.detail else "") for s in plan.refused]
        raise RefusedError(
            "Refusing to install; nothing was changed:\n" + "\n".join(lines) +
            "\nEdit skills in llmgrader/agent/skills/, not the installed copy. "
            "Use --force to replace or remove these anyway."
        )

    shipped = find_skills(plan.source)
    plan.target.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(plan.target)
    skills = manifest["skills"]

    for state in plan.states:
        dest = plan.target / state.name
        if state.status in (RETIRED, RETIRED_MODIFIED):
            shutil.rmtree(dest, ignore_errors=True)
            skills.pop(state.name, None)
            continue
        if state.status != CURRENT:
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(
                shipped[state.name], dest,
                ignore=shutil.ignore_patterns(*SKIP_PARTS),
            )
        skills[state.name] = {"files": hash_tree(dest)}

    for name in [n for n in skills if n not in shipped]:
        skills.pop(name)  # retired skills whose directory was already gone

    manifest["llmgrader_version"] = llmgrader_version()
    # No source path: the manifest is committed with the course, and a path on
    # the installing machine means nothing to anyone else.
    manifest.pop("source", None)
    (plan.target / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


class RefusedError(RuntimeError):
    pass
