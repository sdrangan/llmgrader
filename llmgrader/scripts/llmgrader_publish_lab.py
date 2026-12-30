#!/usr/bin/env python3
"""Write a unit's public files into the course's public repository.

    llmgrader_publish_lab units/one/problems   # a unit that students answer in files
    llmgrader_publish_lab labs/kde --dry-run   # list what would be written
    llmgrader_publish_lab labs/kde
    llmgrader_publish_lab labs/kde --check     # exit 1 if the public copy is out of date
    llmgrader_publish_lab labs/kde --run-checks   # only try the lab's own checks

Run it in the private solutions repository. It writes responses.xml, which says
which file answers each question. Students start from it with llmgrader_work. For a
lab it also writes the rubric, the files that the lab gives to students, and the open
images. The solution, the grading notes and the other documents stay private.

The public repository is the one that llmgrader_mcp_config.xml names in
<code repo=... root=...>, or --public. Nothing is committed or pushed. Free: it
calls no model. See docs/admin/buildcourse/labs.md.

A lab with <checks> is published only if they all pass on your solution, and not
all on the students' starting files. That runs your code, so --dry-run and --check
leave it out, and say so.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from llmgrader.coursemcp.materials import MaterialsError, read_code
from llmgrader.scripts.llmgrader_mcp_build import DEFAULT_CONFIG, parse_roots
from llmgrader.services.lab_publish import PublishError, make_plan, write_plan


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("lab", type=Path, help="the unit's folder, or its XML")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--dry-run", action="store_true", help="write nothing; list what would be written")
    how.add_argument("--check", action="store_true", help="write nothing; exit 1 if the public copy is out of date")
    how.add_argument("--run-checks", action="store_true",
                     help="write nothing; run the lab's own checks on your solution and on the starting files")
    parser.add_argument("--python", default=sys.executable, metavar="PATH",
                        help="the Python that has the lab's packages (default: this one)")
    parser.add_argument("--public", type=Path, metavar="PATH", help="your clone of the public course repository")
    parser.add_argument("--config", type=Path, default=Path(DEFAULT_CONFIG),
                        help=f"the MCP config that names the public repository (default: {DEFAULT_CONFIG})")
    parser.add_argument("--root", action="append", default=[], metavar="ID=PATH",
                        help="override a <root> path of that config; may be repeated")
    return parser


def _public(args: argparse.Namespace) -> tuple[Path, str]:
    """``(the clone, its address on GitHub or "")``"""
    code = read_code(args.config, parse_roots(args.root)) if args.config.is_file() else None
    repo = code.config["repo"] if code else ""
    repo = repo if repo.startswith("https://github.com/") else ""
    if args.public:
        return args.public, repo
    if code is None or code.local_root is None:
        raise PublishError(f"Where is the public repository? {args.config} does not say. Pass --public ../course, "
                           "or add <code repo=... root=...> to it.")
    return code.local_root, repo


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        public, repo = _public(args)
        write = not (args.check or args.dry_run or args.run_checks)
        plan = make_plan(args.lab, public, repo=repo, run_checks=write or args.run_checks, python=args.python)
        if write:
            write_plan(plan)
    except (PublishError, MaterialsError, OSError) as exc:
        print(f"Error: {exc}\nNothing was published." if isinstance(exc, PublishError) else f"Error: {exc}",
              file=sys.stderr)
        return 1

    if plan.checked:
        print("The lab's checks:")
        for line in plan.checked:
            print(f"  {line}")
        print()
    if args.run_checks:
        print("Nothing was written (--run-checks)." if plan.checked else "This lab has no checks.")
        return 0
    print(f"{plan.unit.name} -> {plan.public}\n")
    for f in plan.files:
        print(f"  {f.status:<10} {f.path}  ({f.what})")
    print("\nStays private:")
    for line in plan.withheld:
        print(f"  {line}")
    if plan.others:
        print("\nAlso in the public folders, not from this unit, and left alone:")
        for line in plan.others:
            print(f"  {line}")
    if plan.copied:
        print("\nWARNING: these files are in the lab's public folder, and this lab does not publish them. Students get a copy of "
              "each one.\nIf an earlier version of the lab made a file, delete it:")
        for line in plan.copied:
            print(f"  {line}")
    if args.check:
        print(f"\n{len(plan.stale)} file(s) out of date. Run llmgrader_publish_lab {args.lab}." if plan.stale
              else "\nUp to date.")
        return 1 if plan.stale else 0
    if args.dry_run:
        print("\nNothing was written (--dry-run).")
        if any(f.what.startswith("the lab's checks") for f in plan.files):
            print("The lab's checks were not run. Publishing runs them first, and --run-checks only tries them.")
    else:
        print(f"\nWrote {len(plan.stale)} file(s). Nothing is committed or pushed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
