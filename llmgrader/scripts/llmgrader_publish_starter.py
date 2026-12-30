#!/usr/bin/env python3
"""Write the starter repository that students copy, to do the course in their own files.

    llmgrader_publish_starter ../mycourse-work-template --dry-run
    llmgrader_publish_starter ../mycourse-work-template
    llmgrader_publish_starter ../mycourse-work-template --check   # exit 1 if it is out of date

Run it in the private solutions repository. The folder is your clone of an empty public repository.
It gets a README for students, the skill and settings for their Claude, and the address of the course.
It has no question, solution or rubric. README.md and CLAUDE.md are yours after the first time: they are
not written again. Nothing is committed or pushed. Free. See docs/admin/buildcourse/starter.md.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from llmgrader.coursemcp.materials import MaterialsError, read_code
from llmgrader.scripts.llmgrader_mcp_build import DEFAULT_CONFIG, parse_roots
from llmgrader.services.starter import StarterError, make_plan, read_course, write_plan


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="your clone of the starter repository")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--dry-run", action="store_true", help="write nothing; list what would be written")
    how.add_argument("--check", action="store_true", help="write nothing; exit 1 if the starter is out of date")
    parser.add_argument("--repo", default="", metavar="URL", help="the course's public repository on GitHub (default: the one "
                        "that the MCP config names)")
    parser.add_argument("--no-connector", action="store_true", help="leave out the course connector (.mcp.json)")
    parser.add_argument("--config", type=Path, default=Path("llmgrader_config.xml"),
                        help="the course config (default: llmgrader_config.xml)")
    parser.add_argument("--mcp-config", type=Path, default=Path(DEFAULT_CONFIG),
                        help=f"the MCP config. Without one, there is no connector (default: {DEFAULT_CONFIG})")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        has_mcp = args.mcp_config.is_file()
        code = read_code(args.mcp_config, parse_roots([])) if has_mcp and not args.repo else None
        course = read_course(args.config, args.repo or (code.config["repo"] if code else ""), has_mcp and not args.no_connector)
        plan = make_plan(course, args.folder)
        if not (args.check or args.dry_run):
            write_plan(plan)
    except (StarterError, MaterialsError, OSError) as exc:
        print(f"Error: {exc}\nNothing was written." if isinstance(exc, StarterError) else f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"{course.name} -> {plan.target}\n")
    for f in plan.files:
        print(f"  {'yours, kept' if f.status == 'yours' else f.status:<12} {f.path}")
    for note in plan.notes:
        print(f"\nNote: {note}")
    if args.check:
        print(f"\n{len(plan.stale)} file(s) out of date. Run llmgrader_publish_starter {args.folder}." if plan.stale else "\nUp to date.")
        return 1 if plan.stale else 0
    if args.dry_run:
        print("\nNothing was written (--dry-run).")
        return 0
    print(f"\nWrote {len(plan.stale)} file(s). Nothing is committed or pushed.")
    if course.connector:
        print("If your course MCP uses a token, students add it themselves: never put it in this public repository.")
    print("On GitHub, turn on Settings > General > Template repository, so that students get the button Use this template.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
