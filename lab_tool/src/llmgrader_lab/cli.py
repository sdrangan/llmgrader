"""llmgrader_work units | start | check | copy_results | grade | copy_grades | submit | set_key | agent_setup"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, answers, grade, keys, lab, start
from .common import Stop, show, shown
from .grades import FEEDBACK, KEPT, LAST, ZIP
from .responses import LINK
from .rules import FINAL, RuleError
from .work import LAB, TYPED, open_work


def check(names: list[str], part: str | None) -> int:
    """What is answered, and what is wrong with it. Runs a lab's checks."""
    work, chosen, named = open_work(names, part=part)
    grades, final = grade.both(work)
    print(work.said.unit)
    fine, answered = True, 0
    for q in chosen:
        print(f"\n{q.number}. {q.title}" + ("" if q.required else " (optional)"))
        folder = q.kind == LAB and q.entry and q.entry.kind != LINK and q.entry.value
        if folder and lab.runs(q.needs) and work.path(q.entry).is_dir():
            fine = lab.run_checks(work, q) and fine
            answered += 1
            continue
        ready = answers.look(work, q)
        show(ready.rows)
        fine = fine and not ready.bad and not (named and ready.empty)
        answered += not ready.empty
        last, kept = (g.of(q.qtag).parts.get(q.label or "all") for g in (grades, final))
        for said, saved in (("Graded", last), (f"In {KEPT}", kept)):
            if not saved:
                continue
            print(f"        {said}: {grade.points(saved)}" + (
                "" if grade.same(saved, ready) else ", and your answer changed since"
                if not ready.mark.startswith(answers.UNKNOWN) else ""))
    start.warn_if_public(work.folder, [q for q in work.questions if q.kind == TYPED])
    if answered:
        print("\n" + ("" if fine else "Fix these, and run this again. ") + "To have it graded, run:\n  "
              + (lab.command("grade", work, chosen[0]) if len(chosen) == 1 else f"llmgrader_work grade {shown(work.folder)}"))
    print("This is a first look. It does not say whether the answers are right.")
    return 0 if fine else 1


def copy_results(names: list[str], part: str | None = None) -> int:
    work, chosen, named = open_work(names, part=part)
    chosen = [q for q in chosen if q.part and q.entry and q.entry.kind != LINK and (lab.runs(q.part) or named)]
    if not chosen:
        raise Stop(f"No question here uses {FINAL}. Run: llmgrader_work check {shown(work.folder)}")
    return lab.copy_results(work, chosen)


class Parser(argparse.ArgumentParser):
    """Takes no shortened options, so that a rule about --yes, such as an agent's, also sees each of them."""

    def __init__(self, **kw):
        super().__init__(**{"allow_abbrev": False, **kw})


def parser() -> argparse.ArgumentParser:
    ap = Parser(prog="llmgrader_work", description="Answer a course's questions, labs and projects in "
                                 "your own editor, have the course portal grade them, and make the zip for Gradescope.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", required=True)
    what = dict(nargs="*", metavar="folder question", help="the folder with responses.xml (default: this one), and then the "
                "questions, by name or number (default: all)")

    p = sub.add_parser("units", help="list the units in a copy of the course repository, and where each one is")
    p.add_argument("course", type=Path, nargs="?", default=Path("."), help="such as ../course (default: this folder)")
    p = sub.add_parser("start", help="make your folder for a unit, or bring it up to date. Never overwrites your work")
    p.add_argument("unit", type=Path, help="the unit's folder in the course repository, such as ../course/units/one/problems")
    p.add_argument("folder", type=Path, nargs="?", help="where to put it (default: the same path, under this folder)")
    p = sub.add_parser("check", help="say what is answered, missing or changed, and run a lab's checks. Free")
    p.add_argument("names", **what)
    p.add_argument("--part", help="one part of the question that you name")
    p = sub.add_parser("copy_results", help=f"for a lab: copy your last results to {FINAL}, to be graded")
    p.add_argument("names", **what)
    p.add_argument("--part", help="one part of the question that you name. The whole run is copied either way")
    p = sub.add_parser("grade", help="have the course portal grade your answers, and show its feedback. Paid",
                       description="Checks your answers, has the course portal grade them, and shows the feedback. Grading "
                       "uses your API key, which set_key saves, or from OPENAI_API_KEY or ANTHROPIC_API_KEY. An answer that has not changed since its "
                       f"last grade is not graded again. The feedback is also in {LAST}/{FEEDBACK}.")
    p.add_argument("names", **what)
    p.add_argument("--part", help="one part of the question that you name (default: all)")
    p.add_argument("--model", help="simple, standard or complex, or a model's id (default: what responses.xml says, or the "
                   "question's own)")
    p.add_argument("--timeout", type=float, help="seconds that one grade may take (default: 120, or 300 for a project)")
    p.add_argument("--regrade", action="store_true", help="grade again, and pay again, even if nothing changed")
    p.add_argument("--dry-run", action="store_true", help="say what would be graded, with which model, and stop")
    p.add_argument("--yes", action="store_true", help="do not ask before a paid grade")
    p = sub.add_parser("copy_grades", help=f"copy your last grades to {KEPT}, as the ones that count. Free")
    p.add_argument("names", **what)
    p.add_argument("--yes", action="store_true", help="also replace a higher grade with a lower one, without asking")
    p = sub.add_parser("submit", help=f"write {KEPT}/{ZIP} from the grades there, to upload to Gradescope. Free")
    p.add_argument("names", nargs="*", metavar="folder", help="the folder with responses.xml (default: this one)")
    p.add_argument("--yes", action="store_true", help=f"go on without the grades that are not in {KEPT}")
    p = sub.add_parser("set_key", help="save your API key on this computer, once. You paste it in a window that opens")
    p.add_argument("--remove", action="store_true", help="delete the keys that are saved")
    p.add_argument("--terminal", action="store_true", help="ask in this terminal, and open no window")
    p.add_argument("--window", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--console", action="store_true", help=argparse.SUPPRESS)
    p = sub.add_parser("agent_setup", help="copy the skill for your AI agent into a folder")
    p.add_argument("folder", type=Path, nargs="?", default=Path("."), help="where you open your agent (default: this one)")
    return ap


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    # A Windows terminal may not have every letter of a title or a file's name.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        if a.command == "units":
            return start.units(a.course)
        if a.command == "start":
            return start.start(a.unit, a.folder)
        if a.command == "agent_setup":
            return start.agent_setup(a.folder)
        if a.command == "copy_results":
            return copy_results(a.names, a.part)
        if a.command == "grade":
            return grade.main(a)
        if a.command == "submit":
            return grade.submit(a.names, a.yes)
        if a.command == "copy_grades":
            return grade.copy_grades(a.names, a.yes)
        if a.command == "set_key":
            return keys.set_key(a.remove, a.terminal, a.window, a.console)
        return check(a.names, a.part)
    except (Stop, RuleError) as e:
        print(e, file=sys.stderr)
        return 2
    except OSError as e:
        print(f"{e.filename or ''}: {e.strerror or e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
