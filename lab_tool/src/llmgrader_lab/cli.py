"""llmgrader_lab start | check"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__, rules
from .rules import LAB_FILE, RuleError

#: Written by the instructor, so `start` refreshes them. All else is the student's.
OWNED = (LAB_FILE, "RUBRIC.md")
SKIP = {"__pycache__", ".ipynb_checkpoints", ".git", ".DS_Store"}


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
    here = top(nearest(dest))
    if here is not None and here == top(source):
        raise Stop("This is the course repository. Go to your own repository first, then run the command again.")
    if source == dest or source in dest.parents:
        raise Stop("The lab cannot be copied into itself.")

    copied, kept = [], []
    for f in sorted(source.rglob("*")):
        rel = f.relative_to(source)
        if SKIP & set(rel.parts) or f.is_symlink() or not f.is_file():
            continue
        target = dest / rel
        if target.exists() and rel.as_posix() not in OWNED:
            kept.append(rel.as_posix())
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)
        copied.append(rel.as_posix())

    print(f"{lab.title}\n\nCopied into {dest}:")
    for c in copied:
        print(f"  {c}")
    if kept:
        print("\nAlready there, and left alone:")
        for k in kept:
            print(f"  {k}")
    if here is None:
        print("\nNote: this folder is not in a git repository yet. It has to be in one, on GitHub, to submit.")
    print(f"\nWhen you are done, commit, push, and run:\n  llmgrader_lab check {shown(dest)}")
    return 0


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


def check_files(folder: Path, lab: rules.Lab) -> tuple[list[tuple[bool, str]], list[str]]:
    """What to print for each file, and the paths that were found."""
    report, found, total = [], [], 0
    for f in lab.files:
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


def check_git(folder: Path, found: list[str]) -> tuple[list[tuple[bool | None, str]], str | None]:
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
    out.append((public, {
        True: "The repository is public",
        False: f"{link.repo_url} is private, or does not exist. The portal cannot read it. Make it public in "
               "Settings, under Danger Zone",
        None: "Could not tell whether the repository is public"}[public]))
    return out, rules.folder_link(link, branch, rel_folder)


def check(folder: Path) -> int:
    folder = folder.expanduser().resolve()
    if not (folder / LAB_FILE).is_file():
        raise Stop(f"{folder} has no {LAB_FILE}. Give the folder of your lab, such as labs/kde")
    lab = rules.parse_lab((folder / LAB_FILE).read_text(encoding="utf-8"))

    files, found = check_files(folder, lab)
    repo, link = check_git(folder, found)
    print(lab.title)
    for heading, rows in (("Files", files), ("Repository", repo)):
        print(f"\n{heading}")
        for ok, msg in rows:
            print(f"  {'[ok]  ' if ok else '[??]  ' if ok is None else '[FIX] '}{msg}")

    results = [ok for ok, _ in (*files, *repo)]
    bad = results.count(False)
    if bad:
        print(f"\n{bad} thing{'s' * (bad > 1)} to fix. Then run this again.")
        return 1
    print("\nReady to submit." if None not in results else "\nNothing to fix, but not everything could be checked.")
    print(f"Paste this link into the portal:\n\n  {link}\n")
    if lab.portal_url:
        print(f"The portal: {lab.portal_url}")
    print("This checks that the files are there. It does not check that the answers are right.")
    return 0


# -------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="llmgrader_lab", description="Start a course lab, and check that it is "
                                 "ready to submit.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("start", help="copy a lab's starting files into your repository")
    p.add_argument("lab", type=Path, help="the lab's folder in the course repository, such as ../course/labs/kde")
    p.add_argument("folder", type=Path, nargs="?", help="where to put it (default: labs/<name> here)")
    p = sub.add_parser("check", help="check that the files are there, committed and pushed")
    p.add_argument("folder", type=Path, nargs="?", default=Path("."), help="your lab's folder (default: this one)")
    a = ap.parse_args(argv)
    # A Windows terminal may not have every letter of a title or a file's name.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        return start(a.lab, a.folder) if a.command == "start" else check(a.folder)
    except (Stop, RuleError) as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
