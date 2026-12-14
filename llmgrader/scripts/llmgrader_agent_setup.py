#!/usr/bin/env python3
"""Install llmgrader's agent skills where a coding agent will find them.

    llmgrader_agent_setup                 # into ~/.claude/skills, for every workspace
    llmgrader_agent_setup --list          # what ships, and what is installed
    llmgrader_agent_setup --target DIR    # another skills directory

See docs/admin/agent/skills.md and plans/agent_guides.md.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from llmgrader.agent.install import (
    CURRENT,
    RefusedError,
    apply_plan,
    default_target,
    llmgrader_version,
    plan_install,
    read_manifest,
    shipped_skills_dir,
)

ACTION = {
    "new": "install",
    "current": "up to date",
    "update": "update",
    "modified": "REFUSED: edited since it was installed",
    "foreign": "REFUSED: not installed by llmgrader",
    "retired": "remove (no longer shipped)",
    "retired-modified": "REFUSED: no longer shipped, and edited since it was installed",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Install llmgrader's agent skills into a skills directory."
    )
    parser.add_argument(
        "--target",
        type=Path,
        default=None,
        help="Skills directory to install into. Default: ~/.claude/skills (every workspace).",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help=argparse.SUPPRESS,  # tests and development only
    )
    parser.add_argument("--list", action="store_true", help="Show what would change; write nothing.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace or remove skills that were edited in place or not installed by llmgrader.",
    )
    return parser


def _tracked_by_git(path: Path) -> bool:
    try:
        done = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, check=False,
        )
    except OSError:
        return False
    return done.returncode == 0 and done.stdout.strip() == "true"


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    source = (args.source or shipped_skills_dir()).resolve()
    target = (args.target or default_target()).expanduser().resolve()

    plan = plan_install(source, target)
    installed_from = read_manifest(target).get("llmgrader_version")

    print(f"llmgrader {llmgrader_version()} skills -> {target}")
    if installed_from:
        print(f"(last installed by llmgrader {installed_from})")
    if not plan.states:
        print("No skills ship with this version of llmgrader yet.")
        return 0
    for s in plan.states:
        line = f"  {s.name:32s} {ACTION[s.status]}"
        if s.detail:
            line += f" ({s.detail})"
        print(line)

    if args.list:
        return 1 if plan.refused else 0

    try:
        apply_plan(plan, force=args.force)
    except RefusedError as exc:
        print(exc, file=sys.stderr)
        return 1

    changed = sum(1 for s in plan.states if s.status != CURRENT)
    print(
        f"Done: {changed} changed. Claude Code picks the skills up in open sessions; "
        "if one doesn't appear, run /reload-skills."
    )
    if target.exists() and _tracked_by_git(target):
        print(
            f"Note: {target} is inside a git repository. The skills are llmgrader's, "
            "not the course's; usually they are not committed there."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
