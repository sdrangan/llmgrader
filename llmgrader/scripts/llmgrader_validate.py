#!/usr/bin/env python3
"""Check unit XML files and a course config, free and fast.

    llmgrader_validate units/unit02_fsm/fsm.xml    # one unit, against the course config above it
    llmgrader_validate labs/kde                    # the unit in a folder
    llmgrader_validate llmgrader_config.xml        # the config and every unit it lists
    llmgrader_validate                             # ./llmgrader_config.xml

Runs the same schema and semantic checks as the portal and ``create_soln_pkg``,
plus image paths and whether the unit is in the package. Calls no model and
writes nothing. Exit 0 when there are no errors (``--strict``: no warnings
either), 1 otherwise. See docs/admin/buildcourse/unitxml.md.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from llmgrader.services.authoring_check import check_path, default_targets, relpath
from llmgrader.services.lab_publish import PublishError, find_unit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Check unit XML files and a course config. Free: calls no model, writes nothing."
    )
    parser.add_argument(
        "paths", nargs="*", type=Path,
        help="unit XML files, a folder with one, or llmgrader_config.xml (default: ./llmgrader_config.xml)",
    )
    parser.add_argument("--strict", action="store_true", help="fail on warnings too")
    parser.add_argument("--quiet", action="store_true", help="print only problems")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cwd = Path.cwd()
    paths = args.paths or default_targets(cwd)
    if not paths:
        print("No llmgrader_config.xml here; name a unit file or a config.", file=sys.stderr)
        return 2

    failed = False
    for path in paths:
        if not path.exists():
            print(f"{path}: does not exist", file=sys.stderr)
            failed = True
            continue
        if path.is_dir():
            try:
                path = (default_targets(path) or [find_unit(path)])[0]
            except PublishError as exc:
                print(exc, file=sys.stderr)
                failed = True
                continue
        report = check_path(path)
        name = relpath(report.path, cwd)
        if report.errors:
            status = "ERRORS"
        elif report.warnings:
            status = "ok, with warnings"
        else:
            status = "ok"
        if not args.quiet or report.errors or report.warnings:
            against = f" (against {relpath(report.config, cwd)})" if report.config else ""
            print(f"{name}: {report.kind} {status}{against}")
        for e in report.errors:
            print(f"  ERROR   {e}")
        for w in report.warnings:
            print(f"  WARNING {w}")
        if report.errors or (args.strict and report.warnings):
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
