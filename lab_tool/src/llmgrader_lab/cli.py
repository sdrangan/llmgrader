"""llmgrader_lab start | check | copy_results | grade | agent_setup"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import __version__, parts, rules, skill
from .rules import FINAL, LAB_FILE, RESULTS, Lab, Part, RuleError

#: Written by the instructor, so `start` refreshes them. All else is the student's.
OWNED = (LAB_FILE, "RUBRIC.md")
SKIP = {RESULTS, "__pycache__", ".ipynb_checkpoints", ".git", ".DS_Store", ".llmgrader", ".claude"}


#: What a private repository needs on the portal.
PRIVATE_NEXT = ("On the portal, choose Private GitHub. It needs a token for this repository, saved once in "
                "File > Preferences: " + "https://sdrangan.github.io/llmgrader/docs/student/private.html")


class Stop(Exception):
    """End with this message."""


# --------------------------------------------------------------------------- git

def git(*args: str, cwd: Path) -> str | None:
    """The output of a git command, or None if it failed."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
    try:
        p = subprocess.run(["git", *args], cwd=cwd, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
    except FileNotFoundError:
        raise Stop("Git is not installed, or not on your PATH. Get it from https://git-scm.com/")
    except subprocess.TimeoutExpired:
        return None
    return p.stdout.rstrip("\n") if p.returncode == 0 else None


def top(folder: Path) -> Path | None:
    out = git("rev-parse", "--show-toplevel", cwd=folder)
    return Path(out).resolve() if out else None


def is_public(repo_url: str) -> bool | None:
    """Whether anyone can open the repository. None if that cannot be told."""
    req = urllib.request.Request(repo_url, method="HEAD", headers={"User-Agent": "llmgrader-lab"})
    try:
        with urllib.request.urlopen(req, timeout=15):
            return True
    except urllib.error.HTTPError as e:
        return False if e.code == 404 else None
    except OSError:
        return None


def by_git(folder: Path, lab: Lab) -> bool:
    """Whether the work is submitted as a link to GitHub, and not uploaded.

    Where a lab takes both, a folder in a repository on GitHub means a link."""
    if not lab.links:
        return False
    if not lab.uploads:
        return True
    try:
        rules.parse_remote(git("config", "--get", "remote.origin.url", cwd=nearest(folder)) or "")
        return True
    except (Stop, RuleError):       # a student who uploads needs no Git
        return False


# ------------------------------------------------------------------------- start

def nearest(folder: Path) -> Path:
    while not folder.exists():
        folder = folder.parent
    return folder


def start(source: Path, dest: Path | None) -> int:
    source = source.expanduser().resolve()
    if not (source / LAB_FILE).is_file():
        raise Stop(f"{source} is not a lab: it has no {LAB_FILE}. Give the lab's folder in your copy of the "
                   "course repository, such as ../course/labs/kde")
    lab = rules.parse_lab((source / LAB_FILE).read_text(encoding="utf-8"))
    dest = (dest or Path("labs") / source.name).expanduser().resolve()
    try:
        here, course = top(nearest(dest)), top(source)
    except Stop:
        if not lab.uploads:
            raise
        here = course = None        # no Git, and no need of it
    if here is not None and here == course:
        raise Stop("This is the course repository. Go to your own repository first, then run the command again.")
    if source == dest or source in dest.parents:
        raise Stop("The lab cannot be copied into itself.")

    owned = {*OWNED, *(p.checks.src for p in lab.parts if p.checks)}
    copied, kept = [], []
    for f in sorted(source.rglob("*")):
        rel = f.relative_to(source)
        if SKIP & set(rel.parts) or f.is_symlink() or not f.is_file():
            continue
        target = dest / rel
        if target.exists() and rel.as_posix() not in owned:
            kept.append(rel.as_posix())
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)
        copied.append(rel.as_posix())

    ignore = dest / ".gitignore"
    if any(runs(p) for p in lab.parts) and not ignore.exists():
        ignore.write_text(f"{RESULTS}/\n", encoding="utf-8")
        copied.append(".gitignore")

    print(f"{lab.title}\n\nCopied into {dest}:")
    for c in copied:
        print(f"  {c}")
    if kept:
        print("\nAlready there, and left alone:")
        for k in kept:
            print(f"  {k}")
    print()
    add_skill(here or dest)
    if here is None and not lab.uploads:
        print("\nNote: this folder is not in a git repository yet. It has to be in one, on GitHub, to submit.")
    if any(runs(p) for p in lab.parts):
        print(f"\nAs you work, run:\n  llmgrader_lab check {shown(dest)}{first_part(lab)}")
    else:
        print(f"\nWhen you are done, {'commit, push, and run' if by_git(dest, lab) else 'run'}:\n"
              f"  llmgrader_lab check {shown(dest)}")
    return 0


def add_skill(root: Path) -> None:
    """Copy the skill for the student's AI agent. A lab can be done without it, so nothing here stops one."""
    try:
        path, state = skill.install(root)
    except OSError as e:
        print(f"The skill for your AI agent could not be copied: {e}")
        return
    print({"new": f"Added a skill for your AI agent, in {shown(path)}. You can ask it: \"Submit this for grading and give "
                  "me the feedback.\"",
           "updated": f"Updated the skill for your AI agent, in {shown(path)}",
           "same": f"The skill for your AI agent is up to date, in {shown(path)}",
           "edited": f"Left alone, since it was edited: {shown(path)}. To get the new one, delete it and run this again"}[state])


def agent_setup(folder: Path) -> int:
    folder = folder.expanduser().resolve()
    if not folder.is_dir():
        raise Stop(f"{folder} is not a folder")
    try:
        root = top(folder)
    except Stop:
        root = None         # no Git, and no need of it
    add_skill(root or folder)
    return 0


def first_part(lab: Lab) -> str:
    """How to check the first part by itself, or "" in a lab with no parts."""
    if len(lab.parts) > 1:
        return " --part 1"
    label = lab.parts[0].labels[0] if lab.parts[0].labels else ""
    return f' --part "{label}"' if " " in label else f" --part {label}" if label else ""


def shown(p: Path) -> str:
    try:
        s = str(p.relative_to(Path.cwd()))
    except ValueError:
        s = str(p)
    return f'"{s}"' if " " in s else s


# ------------------------------------------------------------------------- check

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


def key(path: str) -> str:
    """Equal for two paths that differ only in capitals, or in how accents are stored."""
    return unicodedata.normalize("NFC", path).casefold()


def check_git(folder: Path, found: list[str], lab: Lab) -> tuple[list[tuple[bool | None, str]], str | None]:
    """What to print for the repository, and the link to paste if there is one."""
    root = top(folder)
    if root is None:
        return [(False, "This folder is not in a git repository")], None
    out: list[tuple[bool | None, str]] = []
    rel_folder = folder.relative_to(root).as_posix()
    rel_folder = "" if rel_folder == "." else rel_folder

    # The names that git has, and not the ones on the disk: GitHub shows git's. On
    # Windows and a Mac, a file renamed from Plots to plots is still Plots to git.
    tracked = [p for p in (git("ls-files", "-z", cwd=root) or "").split("\0") if p]
    names = {key(p): p for p in tracked}
    names.update({p: p for p in tracked})
    waiting, renamed = [], []
    for rel in found:
        full = f"{rel_folder}/{rel}" if rel_folder else rel
        name = names.get(full) or names.get(key(full))
        if name is None:
            ignored = git("check-ignore", "-q", "--", rel, cwd=folder) is not None
            waiting.append(f"{rel} (skipped by .gitignore: use git add -f)" if ignored else f"{rel} (never added)")
        elif not unicodedata.normalize("NFC", name).endswith(unicodedata.normalize("NFC", rel)):
            renamed.append((False, f"Git has {rel} as {name[-len(rel):]}, and GitHub tells capitals apart. In {shown(folder)}, "
                                   f'run: git mv "{name[-len(rel):]}" "{rel}", then commit'))
        else:
            rel_folder = name[:-len(rel)].rstrip("/")       # the folder's own capitals, for the link
            if git("--literal-pathspecs", "status", "--porcelain", "--", name, cwd=root):
                waiting.append(f"{rel} (changed)")
    out += renamed
    if waiting or (found and not renamed):
        out.append((not waiting, "Not committed: " + ", ".join(waiting) if waiting else "Everything is committed"))

    url = git("remote", "get-url", "origin", cwd=folder)
    # Undo a local url.<x>.insteadOf, which changes what get-url prints
    url = git("config", "--get", "remote.origin.url", cwd=folder) or url
    if not url:
        return [*out, (False, "The repository is not connected to GitHub: it has no 'origin'")], None
    try:
        link = rules.parse_remote(url)
    except RuleError as e:
        return [*out, (False, str(e))], None
    branch = git("symbolic-ref", "--short", "-q", "HEAD", cwd=folder)
    if not branch:
        return [*out, (False, "No branch is checked out. Run: git switch main")], None

    remote = git("ls-remote", "origin", f"refs/heads/{branch}", cwd=folder)
    head = git("rev-parse", "HEAD", cwd=folder)
    if remote is None:
        out.append((None, "Could not reach GitHub, so could not tell whether your work is pushed"))
    elif not remote:
        out.append((False, f"Branch '{branch}' is not on GitHub yet. Run: git push -u origin {branch}"))
    else:
        sha = remote.split()[0]
        if sha == head or git("--literal-pathspecs", "diff", "--quiet", sha, "HEAD", "--",
                              rel_folder or ".", cwd=root) is not None:
            out.append((True, "Everything is pushed"))
        elif git("cat-file", "-e", sha, cwd=folder) is None:
            out.append((False, "GitHub has commits that you do not. Run: git pull, then git push"))
        else:
            out.append((False, "Your latest commits are not on GitHub. Run: git push"))

    public = is_public(link.repo_url)
    if rules.PRIVATE_GITHUB in lab.sources and (not public or rules.GITHUB not in lab.sources):
        # Git reached it, or a line above says that it could not.
        out.append((True, {True: "The repository is public, so anyone can read your work. This lab also works with a private one",
                           False: "The repository is private",
                           None: "The repository can be private"}[public] + f". {PRIVATE_NEXT}"))
    else:
        out.append((public, {
            True: "The repository is public",
            False: f"{link.repo_url} is private, or does not exist. The portal cannot read it. Make it public in "
                   "Settings, under Danger Zone"
                   + (". Or upload your folder: run this again with --upload" if lab.uploads else ""),
            None: "Could not tell whether the repository is public"}[public]))
    return out, rules.folder_link(link, branch, rel_folder)


def read_lab(folder: Path) -> tuple[Path, Lab]:
    folder = folder.expanduser().resolve()
    if not (folder / LAB_FILE).is_file():
        raise Stop(f"{folder} has no {LAB_FILE}. Give the folder of your lab, such as labs/kde")
    return folder, rules.parse_lab((folder / LAB_FILE).read_text(encoding="utf-8"))


def runs(part: Part) -> bool:
    """Whether the part has something to do before it is submitted."""
    return bool(part.checks or part.result_files)


def choose(lab: Lab, name: str | None) -> tuple[list[tuple[int, Part]], str]:
    """The questions that --part names, by number or id, each with its number.

    In a lab that is one question, --part names a part of that question. Then this
    also returns its label, which is "" otherwise."""
    numbered = list(enumerate(lab.parts, start=1))
    if name is None:
        return numbered, ""
    if not numbered:
        raise Stop("This lab has no parts. Run the command again without --part")
    labels = lab.parts[0].labels if len(numbered) == 1 else ()
    for label in labels:
        if name.lower() == label.lower():
            return numbered, label
    for number, part in numbered:
        if name.lower() in (*(() if labels else (str(number),)), part.id, part.title.lower()):
            return [(number, part)], ""
    raise Stop(f"There is no part '{name}'. The parts are:\n" + "\n".join(
        [f"  {label}" for label in labels] or [f"  {n}  {p.title}" for n, p in numbered]))


def show(rows) -> None:
    for ok, msg in rows:
        print(f"  {'[ok]  ' if ok else '[??]  ' if ok is None else '[FIX] '}{msg}")


def command(verb: str, folder: Path, lab: Lab, number: int, more: str = "", label: str = "") -> str:
    part = f'"{label}"' if " " in label else label or (number if len(lab.parts) > 1 else "")
    return f"llmgrader_lab {verb} {shown(folder)}{f' --part {part}' if part else ''}{more}"


def by_label(rows: list[tuple[str, tuple[bool, str]]], part: Part) -> list[tuple[str, list[tuple[bool, str]]]]:
    """Rows in the order of the question's parts. Those of no single part come first, under ""."""
    order = ["", *part.labels]
    grouped = {label: [] for label in order}
    for label, row in rows:
        grouped[label if label in grouped else ""].append(row)
    return [(label, found) for label, found in grouped.items() if found]


def check_part(folder: Path, lab: Lab, number: int, whole: Part, label: str = "") -> bool:
    """Run one question's checks, and say what they found: all of it, or for its part *label*.

    All of the checks run either way. The program runs once, and one record covers it."""
    print(f"\nPart {number}: {whole.title}" if len(lab.parts) > 1 else f"\nPart {label}" if label else "\nChecks")
    part = whole.only(label) if label else whole
    rows, printed = [], ""          # a row is (the part it belongs to, (whether it is fine, the text))
    if whole.checks:
        ran = parts.run(folder, lab, whole)
        if ran.problem:
            show([(False, ran.problem)])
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
                c.description or "passed" if r.passed else r.note or c.description or "failed"))))
    if label:
        show(row for _, row in rows)
    else:
        for heading, some in by_label(rows, whole):
            if heading:
                print(f"\nPart {heading}" if len(lab.parts) == 1 else f"\nPart {number}, {heading}")
            show(some)
    for note in ran.results.notes if whole.checks else ():
        print(f"        {note}")
    if printed.strip() and not (label and all(r.passed for r in results)):
        print("\n  The last lines that the code printed:")
        for line in printed.strip().splitlines()[-8:]:
            print(f"    {line}")
    if part.checks and any("No module named" in r.note or "is not installed" in r.note for r in results):
        print(f"\n  The code runs with {sys.executable}. Install the package there.")

    if parts.same(folder, whole):
        print(f"  {FINAL} has these results.")
    else:
        print(f"  {FINAL} does not have these results. To submit them, run:\n"
              f"    {command('copy_results', folder, lab, number, label=label)}")
    return all(ok for _, (ok, _) in rows)


def check(folder: Path, name: str | None = None, submit: bool = False, upload: bool = False) -> int:
    folder, lab = read_lab(folder)
    if upload and not lab.uploads:
        raise Stop("This lab takes a link to GitHub, and not an upload. Run the command again without --upload")
    chosen, label = choose(lab, name)
    if submit or upload or not any(runs(p.only(label) if label else p) for _, p in chosen):
        return check_submission(folder, lab, chosen, whole=name is None, label=label, upload=upload)

    print(lab.title)
    # A list, so that every part runs
    passed = [check_part(folder, lab, n, p, label) for n, p in chosen if runs(p)]
    n = chosen[0][0]
    ready = " --submit" if name else ""
    print("\n" + ((f"Every check of part {label} passed." if label else "Every check passed.") if all(passed) else "Fix these, and run this again. You can also submit what you have."))
    print(("After you commit and push, run:" if by_git(folder, lab) else "When you are ready to submit, run:") + "\n  " + (command("check", folder, lab, n, ready, label) if name
                                                   else f"llmgrader_lab check {shown(folder)} --submit"))
    print("These checks are a first look. The grader reads your work itself.")
    return 0 if all(passed) else 1


def check_results(folder: Path, lab: Lab, number: int, part: Part, label: str = "") -> tuple[bool, str]:
    """Whether the part's results in FINAL are those of the code as it is now."""
    again = f"Run {command('check', folder, lab, number, label=label)}, and then copy_results"
    label = f"Part {number}: " if len(lab.parts) > 1 else f"Part {label}: " if label else ""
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


@dataclass
class Ready:
    """What stands in the way of submitting, and how it would be submitted."""
    bad: int                # things to fix
    sure: bool              # False if something could not be checked
    upload: bool
    link: str | None


def look(folder: Path, lab: Lab, chosen: list[tuple[int, Part]], whole: bool,
         label: str = "", upload: bool = False) -> Ready:
    """Look at the files, and at git unless they are uploaded. Print what was found, and run nothing."""
    if label:
        chosen = [(n, p.only(label)) for n, p in chosen]
    wanted = lab.files if whole else chosen[0][1].files
    files, found = check_files(folder, wanted)
    checked = [(n, p) for n, p in chosen if p.checks]
    results = [check_results(folder, lab, n, p, label) for n, p in checked]
    found += [p.record for _, p in checked if exact(folder, p.record)]
    upload = upload or not by_git(folder, lab)
    repo, link = ([], None) if upload else check_git(folder, found, lab)
    print(lab.title)
    for heading, rows in (("Files", files), ("Results", results), ("Repository", repo)):
        if rows:
            print(f"\n{heading}")
            show(rows)
    if any(not ok and FINAL in msg for ok, msg in files):
        print(f"\nThe files in {FINAL} are copied there by: llmgrader_lab copy_results {shown(folder)}")
    rows = [ok for ok, _ in (*files, *results, *repo)]
    return Ready(rows.count(False), None not in rows, upload, link)


def check_submission(folder: Path, lab: Lab, chosen: list[tuple[int, Part]], whole: bool,
                     label: str = "", upload: bool = False) -> int:
    ready = look(folder, lab, chosen, whole, label, upload)
    if ready.bad:
        print(f"\n{ready.bad} thing{'s' * (ready.bad > 1)} to fix. Then run this again.")
        return 1
    print("\nReady to submit." if ready.sure else "\nNothing to fix, but not everything could be checked.")
    if ready.upload:
        folders, zips = (s in lab.sources for s in rules.UPLOADS)
        print(f"On the portal, {'choose this folder' if folders else 'choose a zip of this folder'}:\n\n  {folder}\n")
        if folders and zips:
            print("You can also make a zip of it, and choose that.")
        print("The portal takes only the files that it needs. After any change, choose it again there.")
    else:
        print(f"Paste this link into the portal:\n\n  {ready.link}\n")
    if len(lab.parts) == 1 and lab.parts[0].labels:
        print(f"There, choose Part = {label} for feedback on this part, or All for the final grade." if label
              else "There, choose Part = All for the final grade.")
    if lab.portal_url:
        part = (f'"{label}"' if " " in label else label) or (chosen[0][0] if not whole and len(lab.parts) > 1 else "")
        print(f"The portal: {lab.portal_url}\nOr have it graded from here: llmgrader_lab grade {shown(folder)}"
              + (f" --part {part}" if part else "") + (" --upload" if upload else ""))
    print("This checks that the files are there. It does not check that the answers are right.")
    return 0


# ------------------------------------------------------------------ copy_results

def copy_results(folder: Path, name: str | None = None) -> int:
    folder, lab = read_lab(folder)
    chosen, label = choose(lab, name)
    chosen = [(n, p) for n, p in chosen if runs(p) or name]
    if not chosen:
        raise Stop(f"This lab does not use {FINAL}. Run: llmgrader_lab check {shown(folder)}")
    print(lab.title)
    problems = copied = 0
    for number, part in chosen:
        done = parts.copy(folder, part, command("check", folder, lab, number, label=label))
        print(f"\nPart {number}: {part.title}" if len(lab.parts) > 1 else "")
        if done.problem:
            problems += 1
            show([(False, done.problem)])
            continue
        copied += 1
        print(f"  Copied to {FINAL}: {', '.join(done.copied)}")
        if done.removed:
            print(f"  Removed from {FINAL}, since this run did not make it: {', '.join(done.removed)}")
        if label:
            print("  This is the whole run. One record covers every part.")
            part = part.only(label)
        failed = [i for i in done.failed if i in {c.id for c in part.checks.items}] if part.checks else []
        if failed:
            print(f"  Some checks failed in this run: {', '.join(failed)}. You can still submit it.")
    if copied:
        print((f"\nNow commit and push:\n  git add {shown(folder)}\n  git commit -m \"{lab.name}\"\n  git push\n"
               "\nThen get the link to submit:\n  " if by_git(folder, lab)
               else "\nThen see whether all is ready to submit:\n  ")
              + (command("check", folder, lab, chosen[0][0], " --submit", label) if name
                 else f"llmgrader_lab check {shown(folder)} --submit"))
    return 1 if problems else 0


# -------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="llmgrader_lab", description="Start a course lab, and check that it is "
                                 "ready to submit.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("start", help="copy a lab's starting files into your repository")
    p.add_argument("lab", type=Path, help="the lab's folder in the course repository, such as ../course/labs/kde")
    p.add_argument("folder", type=Path, nargs="?", help="where to put it (default: labs/<name> here)")
    p = sub.add_parser("check", help="run the lab's checks, if it has any, or check that it is ready to submit")
    p.add_argument("folder", type=Path, nargs="?", default=Path("."), help="your lab's folder (default: this one)")
    p.add_argument("--part", help="one part of the lab, by its number or name (default: all)")
    p.add_argument("--submit", action="store_true",
                   help="run nothing: check that the files are there, and say how to submit them. For a link to "
                        "GitHub, also check that they are committed and pushed, and print the link")
    p.add_argument("--upload", action="store_true",
                   help="like --submit, for a folder that you will upload: leave out Git and GitHub")
    p = sub.add_parser("copy_results", help=f"copy your last results to {FINAL}, to be submitted")
    p.add_argument("folder", type=Path, nargs="?", default=Path("."), help="your lab's folder (default: this one)")
    p.add_argument("--part", help="one part of the lab, by its number or name (default: all)")
    p = sub.add_parser("grade", help="have the course portal grade your work, and show its feedback",
                       description="Checks that your work is ready, has the course portal grade it, and shows the "
                       "feedback. Grading uses your API key, from OPENAI_API_KEY or ANTHROPIC_API_KEY. Work that has "
                       "not changed since its last grade is not graded again.")
    p.add_argument("folder", type=Path, nargs="?", help="your lab's folder, or your project's (default: this one)")
    p.add_argument("--question", metavar="URL", help="for a project: the question's address on the portal. Your "
                   "repository's link is sent as the answer")
    p.add_argument("--message", default="", help="for a project: text to send with the link")
    p.add_argument("--part", help="one part, by its number or name (default: all)")
    p.add_argument("--model", help="simple, standard or complex, or a model's id (default: the question's own)")
    p.add_argument("--timeout", type=float, help="seconds that one grade may take (default: 120, or 300 for a project)")
    p.add_argument("--feedback", type=Path, metavar="FILE", help="also write the feedback as a page, such as feedback.html")
    p.add_argument("--create_submission", "--create-submission", type=Path, nargs="?", metavar="FILE",
                   const=Path("submission.zip"), help="also write the zip to upload to Gradescope (default: submission.zip)")
    p.add_argument("--upload", action="store_true", help="for a lab that takes uploads: send the files, and not a link")
    p.add_argument("--regrade", action="store_true", help="grade again, and pay again, even if nothing changed")
    p.add_argument("--dry-run", action="store_true", help="say what would be graded, with which model, and stop")
    p.add_argument("--yes", action="store_true", help="do not ask before a paid grade")
    p = sub.add_parser("agent_setup", help="copy the skill for your AI agent into this repository")
    p.add_argument("folder", type=Path, nargs="?", default=Path("."), help="a folder of your repository (default: this one)")
    a = ap.parse_args(argv)
    # A Windows terminal may not have every letter of a title or a file's name.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        if a.command == "start":
            return start(a.lab, a.folder)
        if a.command == "copy_results":
            return copy_results(a.folder, a.part)
        if a.command == "agent_setup":
            return agent_setup(a.folder)
        if a.command == "grade":
            from . import grade         # here, since it uses this module
            return grade.main(a)
        return check(a.folder, a.part, a.submit, a.upload)
    except (Stop, RuleError) as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
