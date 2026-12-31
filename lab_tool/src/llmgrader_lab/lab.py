"""A lab's files, checks and results, on the student's computer."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from . import parts, rules
from .common import Stop, show, shown
from .rules import FINAL, RESULTS, Part, RuleError
from .work import UPGRADE, Question, Work

SKIP = {RESULTS, "__pycache__", ".ipynb_checkpoints", ".git", ".DS_Store", ".llmgrader", ".claude", ".agents"}      # .llmgrader: before 0.7
MAX_MODULES = 10            # as the portal


def command(verb: str, work: Work, q: Question) -> str:
    """The command for one question, to copy."""
    return (f"llmgrader_work {verb} {shown(work.folder)}" + (f" {q.name}" if len(work.questions) > 1 else "")
            + (f' --part "{q.label}"' if " " in q.label else f" --part {q.label}" if q.label else ""))


def runs(part: Part) -> bool:
    """Whether the question has something to do before it is graded."""
    return bool(part.checks or part.result_files)


# ------------------------------------------------------------------------ files

def exact(folder: Path, rel: str) -> bool:
    """Whether the file exists with these capitals. GitHub tells Plots from plots;
    Windows and Macs do not."""
    here = folder
    for part in rel.split("/"):
        if not here.is_dir() or part not in os.listdir(here):
            return False
        here = here / part
    return here.is_file()


def lookalikes(folder: Path, rel: str) -> list[str]:
    name = rel.rsplit("/", 1)[-1].lower()
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*")
                  if p.is_file() and p.name.lower() == name and not SKIP & set(p.relative_to(folder).parts))


def check_files(folder: Path, files: tuple[rules.LabFile, ...]) -> tuple[list[tuple[bool, str]], list[str]]:
    """What to print for each file, and the paths that were found."""
    report, found, total = [], [], 0
    for f in files:
        rel = next((p for p in f.paths if exact(folder, p)), None)
        if rel is None:
            msg = f"{' or '.join(f.paths)}: not found"
            near = [n for p in f.paths for n in lookalikes(folder, p)]
            if near:
                msg += f". Is it {near[0]}? Move or rename it"
            report.append((False, msg))
            continue
        size = (folder / rel).stat().st_size
        total += size
        problem = rules.file_problem(rel, (folder / rel).read_bytes())
        if problem:
            report.append((False, f"{rel}: {problem}"))
        else:
            report.append((True, rel))
            found.append(rel)
    if total > rules.MAX_TOTAL_BYTES:
        report.append((False, f"The files add up to {total/1e6:.0f} MB, and the limit is "
                              f"{rules.MAX_TOTAL_BYTES/1e6:.0f} MB"))
    return report, found


def used(folder: Path, item: dict, label: str) -> dict[str, bytes]:
    """The files that the portal uses for a question, as the page picks them out of a folder. *label* can be "all"."""
    listed, found = set(), {}
    try:
        for f in item["submission"]["files"]:
            paths = [rules.clean_path(p) for p in (f["path"], f.get("alt")) if p]
            if label != "all" and not rules.used_by(label, *f.get("parts", [])):
                continue        # if the checks ran on it, it is sent with the modules below
            listed.update(paths)
            path = next((p for p in paths if exact(folder, p)), None)
            if path:
                found[path] = (folder / path).read_bytes()
        checks = item.get("checks")
        if checks:
            record = rules.clean_path(f"{rules.FINAL}/{checks['part']}.json")
            if exact(folder, record):
                found[record] = (folder / record).read_bytes()
                # The student's own modules that the checks ran with, to tell whether the results are current.
                ran = json.loads(found[record])["files"]
                for path in sorted(p for p in ran if p.endswith(".py") and p not in listed)[:MAX_MODULES]:
                    if exact(folder, rules.clean_path(path)):
                        found[path] = (folder / path).read_bytes()
    except (KeyError, TypeError, AttributeError, ValueError) as e:
        if isinstance(e, rules.RuleError):
            raise
        raise Stop(f"The portal's list of files for this lab cannot be read. {UPGRADE}") from e
    if sum(map(len, found.values())) > rules.MAX_TOTAL_BYTES:
        raise Stop(f"The files add up to more than {rules.MAX_TOTAL_BYTES/1e6:.0f} MB. Make them smaller")
    return found


# ----------------------------------------------------------------------- checks

def by_label(rows: list[tuple[str, tuple[bool, str]]], part: Part) -> list[tuple[str, list[tuple[bool, str]]]]:
    """Rows in the order of the question's parts. Those of no single part come first, under ""."""
    order = ["", *part.labels]
    grouped = {label: [] for label in order}
    for label, row in rows:
        grouped[label if label in grouped else ""].append(row)
    return [(label, found) for label, found in grouped.items() if found]


def run_checks(work: Work, q: Question, then: bool = True) -> bool:
    """Run a lab question's checks, and say what they found: all of it, or for the part that was asked for.

    All of the checks run either way. The program runs once, and one record covers it. *then* also says what to run next."""
    folder, whole, part, label = work.path(q.entry), q.part, q.needs, q.label
    rows, printed = [], ""          # a row is (the part it belongs to, (whether it is fine, the text))
    if whole.checks:
        if whole.checks.steps:
            if folder not in work.runs:
                work.runs[folder] = parts.run_steps(folder, work.lab_with(q))
            ran = work.runs[folder][whole.id]
        else:
            ran = parts.run(folder, work.lab_with(q), whole)
        if ran.problem:
            problem, now = ran.problem, (q.item.get("checks") or {}).get("hash")
            if ran.mistake and now and parts.checks_hash(folder, whole) != now:
                # What to run comes from the portal, so with other files here it need not be anybody's mistake.
                problem = (f"{' or '.join(whole.checks.sources)} is not the version that the portal has, so the checks could not run. "
                           "If your copy of the course repository is old, update it and run start again. If the lab has just changed, the "
                           f"portal may not have the change yet. ({ran.problem})")
            show([(False, problem)])
            return False
        printed = ran.printed
        rows += [("", (True, f"{name} ran in {seconds:.1f} s")) for name, seconds in ran.ran]
    for f in part.result_files:
        owner = f.labels[0] if len(f.labels) == 1 else ""
        there = next((p for p in map(rules.working_path, f.paths) if exact(folder, p)), None)
        if there:
            problem = rules.file_problem(there, (folder / there).read_bytes())
            rows.append((owner, (not problem, f"{there}: {problem}" if problem else there)))
            continue
        wanted = rules.working_path(f.path)
        near = [n for n in lookalikes(folder, wanted) if not n.startswith(FINAL + "/")]
        rows.append((owner, (False, f"{wanted}: " + ("not found" if not whole.checks else "the code did not make it")
                             + (f". Is it {near[0]}? The code should write it to {wanted}" if near else ""))))
    results = []
    if part.checks:
        found = {r.id: r for r in ran.results.results}
        for c in part.checks.items:
            r = found[c.id]
            results.append(r)
            rows.append((c.label, (r.passed, f"{r.id}: " + (
                r.note or c.description or "passed" if r.passed else r.note or c.description or "failed"))))
    if label:
        show(row for _, row in rows)
    else:
        for heading, some in by_label(rows, whole):
            if heading:
                print(f"\nPart {heading}")
            show(some)
    for note in ran.results.notes if whole.checks else ():
        print(f"        {note}")
    if printed.strip() and not (label and all(r.passed for r in results)):
        print("\n  The last lines that the code printed:")
        for line in printed.strip().splitlines()[-8:]:
            print(f"    {line}")
    if part.checks and any("No module named" in r.note or "is not installed" in r.note for r in results):
        print(f"\n  The code runs with {sys.executable}. Install the package there.")

    if not then:
        pass
    elif parts.same(folder, whole):
        print(f"  {FINAL} has these results.")
    else:
        print(f"  {FINAL} does not have these results. To submit them, run:\n"
              f"    {command('copy_results', work, q)}")
    return all(ok for _, (ok, _) in rows)


def check_results(work: Work, q: Question) -> tuple[bool, str]:
    """Whether the question's results in FINAL are those of the code as it is now."""
    folder, part = work.path(q.entry), q.needs
    sources, now = part.checks.sources, (q.item.get("checks") or {}).get("hash")
    if now and parts.checks_hash(folder, part) not in (now, "missing"):
        return False, f"{' or '.join(sources)} is not the course's current one. Update your copy of the course repository, and run start again"
    again = f"Run {command('check', work, q)}, and then copy_results"
    label = f"Part {q.label}: " if q.label else ""
    try:
        results = parts.saved(folder, part, final=True)
    except RuleError as e:
        return False, f"{label}{e}"
    if results is None:
        return False, f"{label}{part.record} is not there. {again}"
    changed = parts.out_of_date(folder, part, results, final=True)
    if changed:
        return False, f"{label}{FINAL} is out of date: {', '.join(changed)} changed since. {again}"
    passed = sum(r.passed for r in results.results)
    return True, f"{label}{FINAL} is up to date, with {passed} of {len(results.results)} checks passed"


# ------------------------------------------------------------------ copy_results

def copy_results(work: Work, chosen: list[Question], then: bool = True) -> int:
    if then:
        print(work.said.unit)
    problems = 0
    for q in chosen:
        part = q.needs
        print(f"\n{q.title}")
        done = parts.copy(work.path(q.entry), q.part, command("check", work, q))
        if done.problem:
            problems += 1
            show([(False, done.problem)])
            continue
        print(f"  Copied to {FINAL}: {', '.join(done.copied)}")
        if done.removed:
            print(f"  Removed from {FINAL}, since this run did not make it: {', '.join(done.removed)}")
        if q.label:
            print("  This is the whole run. One record covers every part.")
        failed = [i for i in done.failed if i in {c.id for c in part.checks.items}] if part.checks else []
        if failed:
            print(f"  Some checks failed in this run: {', '.join(failed)}. You can still have it graded.")
        if not then:
            continue
        if not takes_folder(q):
            print("  Commit and push it before you have it graded")
        print(f"  To have it graded: {command('grade', work, q)}")
    return 1 if problems else 0


def takes_folder(q: Question) -> bool:
    """Whether the files themselves can be sent. Otherwise the portal reads them from GitHub."""
    return any(s in rules.UPLOADS for s in q.item["submission"].get("sources", []))
