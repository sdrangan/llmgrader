"""llmgrader_fill_questions: write a course's questions into its HTML slide decks.

    llmgrader_fill_questions                  # questions in every deck
    llmgrader_fill_questions free-space       # one deck, by its folder's name
    llmgrader_fill_questions free-space --solution free-space/two-port-power
    llmgrader_fill_questions free-space --remove-solution free-space/two-port-power
    llmgrader_fill_questions --check          # writes nothing, fails if out of date
    llmgrader_fill_questions --dry-run        # says what would change

Run it from the course's solutions repo.  It finds the unit XML through
llmgrader_config.xml and the public repo's decks through llmgrader_mcp_config.xml.

Each <div data-question="unit/question"> on a data-kind="question" slide gets
the question's text, points and figures.  A solution is written only when
--solution names it, on a slide of its own after the question's.  Text goes
between two comment markers, and everything outside them is left as it is.

It calls no model, uses no network, and never commits or pushes.
Guide: docs/admin/buildcourse/slides.md
"""

from __future__ import annotations

import argparse
import sys

from llmgrader.coursemcp.materials import MaterialsError
from llmgrader.scripts.llmgrader_mcp_build import DEFAULT_CONFIG, parse_roots
from llmgrader.services.fill_questions import (
    PUBLIC_WARNING, REMOVED_WARNING, Course, FillError, Options, apply_plan, make_plan)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("deck", nargs="?", help="only this deck, by its folder's name")
    parser.add_argument("--solution", action="append", default=[], metavar="UNIT/QUESTION",
                        help="add or refresh the solution to this question; may be repeated")
    parser.add_argument("--remove-solution", action="append", default=[], metavar="UNIT/QUESTION",
                        help="take the solution to this question out again; may be repeated")
    parser.add_argument("--allow-required", action="store_true",
                        help="allow the solution to a required question")
    parser.add_argument("--force", action="store_true",
                        help="replace or remove text that was edited by hand")
    parser.add_argument("--check", action="store_true",
                        help="write nothing; exit 1 if a deck is out of date")
    parser.add_argument("--dry-run", action="store_true", help="write nothing; say what would change")
    parser.add_argument("--config", default=DEFAULT_CONFIG,
                        help=f"the MCP config, beside llmgrader_config.xml (default: {DEFAULT_CONFIG})")
    parser.add_argument("--root", action="append", default=[], metavar="ID=PATH",
                        help="override a <root> path; may be repeated")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.check and (args.solution or args.remove_solution or args.force):
        parser.error("--check only compares; it does not go with --solution, "
                     "--remove-solution or --force")
    for stream in (sys.stdout, sys.stderr):     # titles may be in any script
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    try:
        course = Course.load(args.config, parse_roots(args.root))
        plan = make_plan(course, args.deck, Options(
            solutions=args.solution, removals=args.remove_solution,
            allow_required=args.allow_required, force=args.force))
    except (FillError, MaterialsError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    write = not (args.check or args.dry_run)
    deleted = apply_plan(plan) if write else []
    for deck in plan.decks:
        if not (deck.changes or deck.problems or deck.notes):
            continue
        print(course.show(deck.path))
        for line in deck.changes:
            print(f"  {line}")
        for line in deck.notes:
            print(f"  Note: {line}")
        for line in deck.problems:
            print(f"  Problem: {line}")
        if deck.blocked:
            print("  This deck was not written." if write else "  This deck would not be written.")
    for path in deleted:
        print(f"Deleted {path}: nothing uses it now.")

    if not plan.changes and not plan.problems:
        print(f"{len(plan.decks)} deck(s) up to date.")
    elif args.check and plan.changes:
        print("\nOut of date. Run llmgrader_fill_questions to update the slides.")
    elif args.dry_run:
        print("\nNothing was written (--dry-run).")
    if plan.added:
        print(f"\n{PUBLIC_WARNING}")
    if plan.removed:
        print(f"\n{REMOVED_WARNING}")
    return 1 if plan.problems or (args.check and plan.changes) else 0


if __name__ == "__main__":
    raise SystemExit(main())
