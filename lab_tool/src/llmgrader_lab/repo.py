"""Git and GitHub, as far as a submission needs them. Nothing here changes a repository."""
from __future__ import annotations

import os
import re
import subprocess
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

from . import rules
from .common import Stop, shown
from .grades import KEPT
from .rules import RuleError

#: Everything in a repository but the grades that the student keeps there.
WORK = (".", f":(exclude,glob)**/{KEPT}/**")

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


def public_home(folder: Path) -> str:
    """The address on GitHub of the repository that *folder* is in, if anyone can read it, or ""."""
    try:
        root = top(folder)
        link = root and rules.parse_remote(git("config", "--get", "remote.origin.url", cwd=root) or "")
        return link.repo_url if link and is_public(link.repo_url) else ""
    except (Stop, RuleError):
        return ""           # no Git, or not on GitHub


def heads(repo_url: str, cwd: Path) -> dict[str, str] | None:
    """``{branch: commit}`` of a repository on GitHub, with its default branch under "". None if it cannot be read."""
    out = git("ls-remote", "--symref", repo_url, "HEAD", "refs/heads/*", cwd=cwd)
    if out is None:
        return None
    found = {name.removeprefix("refs/heads/"): sha for sha, name in re.findall(r"^([0-9a-f]{40,})\s+(\S+)$", out, re.M)}
    if "HEAD" in found:
        found[""] = found.pop("HEAD")
    return found


def key(path: str) -> str:
    """Equal for two paths that differ only in capitals, or in how accents are stored."""
    return unicodedata.normalize("NFC", path).casefold()


def check_git(folder: Path, found: list[str], sources: tuple[str, ...]) -> tuple[list[tuple[bool | None, str]], str | None]:
    """What to print for the repository, and the link to the folder on GitHub if there is one."""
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
    if rules.PRIVATE_GITHUB in sources and (not public or rules.GITHUB not in sources):
        # Git reached it, or a line above says that it could not.
        out.append((True, {True: "The repository is public, so anyone can read your work. This lab also works with a private one",
                           False: "The repository is private",
                           None: "The repository can be private"}[public] + "."))
    else:
        out.append((public, {
            True: "The repository is public",
            False: f"{link.repo_url} is private, or does not exist. The portal cannot read it. Make it public in "
                   "Settings, under Danger Zone",
            None: "Could not tell whether the repository is public"}[public]))
    return out, rules.folder_link(link, branch, rel_folder)


def look_at_project(link: rules.GitHubLink, near: Path) -> tuple[list[tuple[bool | None, str]], str]:
    """What to print for a project's repository, and the commit that the link leads to, or "" if that cannot be told.

    A project can be anywhere. Only if *near* is in the same repository can this say what is not pushed."""
    found = heads(link.repo_url, near)
    try:
        branch = link.split_tree([b for b in found or {} if b])[0] if link.tree else ""
    except RuleError as e:
        return [(False, str(e))], ""
    public = is_public(link.repo_url)
    rows: list[tuple[bool | None, str]] = [(public, {
        True: f"{link.repo_url} is public",
        False: f"{link.repo_url} is private, or does not exist. A project has to be public to be graded",
        None: f"Could not tell whether {link.repo_url} is public"}[public])]
    commit = (found or {}).get(branch, "")
    if public and not commit:
        rows.append((None, "Could not ask GitHub for its latest commit"))
    root = top(near)
    try:
        here = root and rules.parse_remote(git("config", "--get", "remote.origin.url", cwd=root) or "")
    except RuleError:
        here = None
    if not root or not here or here.repo_url.lower() != link.repo_url.lower():
        return rows, commit

    status = [line for line in (git("status", "--porcelain", "--", *WORK, cwd=root) or "").split("\n") if line]
    changed = [line[3:] for line in status if not line.startswith("??")]
    new = [line[3:] for line in status if line.startswith("??")]
    rows.append((not changed, "Not committed: " + some(changed) if changed else "Every change is committed"))
    if commit:
        rows.append((True, "Everything is pushed") if git("rev-parse", "HEAD", cwd=root) == commit else
                    (False, f"The branch that is graded{f', {branch},' if branch else ''} is not at your latest commit. Run: git push"))
    if new:
        rows.append((True, f"Not in Git, so the grader does not see: {some(new)}"))
    # Committing a grade does not change the work that was graded.
    return rows, commit and (git("log", "-1", "--format=%H", commit, "--", *WORK, cwd=root) or commit)


def some(names: list[str]) -> str:
    return ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")


def pushed_ago(root: Path) -> float | None:
    """Seconds since this computer last pushed the branch, or None if it did not."""
    branch = git("symbolic-ref", "--short", "-q", "HEAD", cwd=root)
    last = git("reflog", "show", "-1", "--date=unix", "--format=%gd %gs", f"refs/remotes/origin/{branch}", "--", cwd=root)
    m = re.search(r"@\{(\d+)\} update by push", last or "")
    return max(0.0, time.time() - int(m[1])) if m else None
