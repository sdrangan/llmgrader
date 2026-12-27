#!/usr/bin/env python3
"""Install llmgrader's agent skills where a coding agent will find them.

    cd <course repo>
    llmgrader_agent_setup                 # into ./.claude/skills; commit it with the course
    llmgrader_agent_setup --init          # the same, plus .gitignore and agent permissions
    llmgrader_agent_setup --init --release-workflow   # and the workflow that releases to the portal
    llmgrader_agent_setup --list          # what ships, and what is installed
    llmgrader_agent_setup --target DIR    # another skills directory

See docs/admin/gettingstarted/agent.md and plans/agent_guides.md.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from llmgrader.agent.init_course import InitError, check_init, init_course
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
from llmgrader.agent.release_workflow import WORKFLOW_PATH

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
        help="Skills directory to install into. Default: ./.claude/skills -- run it in the course repo.",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help=argparse.SUPPRESS,  # tests and development only
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Also set up the course repository in the current directory: add the build "
             "output to .gitignore and let the agent run the free commands without asking "
             "(.claude/settings.json). Safe to re-run; existing files are merged into.",
    )
    parser.add_argument(
        "--release-workflow",
        action="store_true",
        help="With --init: also write .github/workflows/release-to-portal.yml, which releases "
             "the course to its portal on a push to the branch `portal`. Only when the "
             "instructor asks for it.",
    )
    parser.add_argument("--list", action="store_true", help="Show what would change; write nothing.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Replace or remove skills that were edited in place or not installed by llmgrader, "
             "and replace a release workflow that differs.",
    )
    return parser


def _inside_git(path: Path) -> bool:
    try:
        done = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, check=False,
        )
    except OSError:
        return False
    return done.returncode == 0 and done.stdout.strip() == "true"


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.release_workflow and not args.init:
        parser.error("--release-workflow goes with --init")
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

    course_root = Path.cwd().resolve()
    try:
        if args.init:
            check_init(course_root, release_workflow=args.release_workflow, force=args.force)   # before the skills, so a refusal changes nothing
        apply_plan(plan, force=args.force)
    except (RefusedError, InitError) as exc:
        print(exc, file=sys.stderr)
        return 1

    changed = sum(1 for s in plan.states if s.status != CURRENT)
    if args.init:
        result = init_course(course_root, release_workflow=args.release_workflow, force=args.force)
        for rel, status in result.files.items():
            print(f"  {rel:32s} {status}")
        changed += sum(1 for status in result.files.values() if status != "unchanged")
        for note in result.notes:
            print(f"Note: {note}")
        if not args.release_workflow and not (course_root / WORKFLOW_PATH).is_file():
            print("To release the course by pushing to a branch, see "
                  "docs/admin/buildcourse/release.md (--release-workflow).")
    print(
        f"Done: {changed} changed. Claude Code picks the skills up in open sessions; "
        "if one doesn't appear, run /reload-skills."
    )
    if changed:
        if _inside_git(target):
            print(f"Review and commit {target} with the course.")
        else:
            print(f"Note: {target} is not in a git repository. Run this in your course repo "
                  "so the skills are committed with it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
