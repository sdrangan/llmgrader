"""What a lab asks for, and what counts as a valid submission.

The portal and the student's `check` both use this module, so that they cannot
disagree. It uses only the standard library, and runs no command.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import quote, unquote, urlsplit

LAB_FILE = "lab.json"
FORMAT = 1
MAX_FILE_BYTES = 5_000_000
MAX_TOTAL_BYTES = 20_000_000

_NAME = re.compile(r"[A-Za-z0-9_.-]+")


class RuleError(ValueError):
    """A lab file or a link that breaks a rule. The message is for the student."""


@dataclass(frozen=True)
class LabFile:
    id: str
    paths: tuple[str, ...]      # the path asked for, then the accepted alternative
    description: str = ""

    @property
    def path(self) -> str:
        return self.paths[0]


@dataclass(frozen=True)
class Lab:
    name: str
    title: str
    files: tuple[LabFile, ...]
    portal_url: str = ""


def clean_path(path: str) -> str:
    """A relative path inside the lab folder, with forward slashes."""
    p = PurePosixPath(path)
    if not path or "\\" in path or ":" in path or p.is_absolute() or ".." in p.parts or str(p) == ".":
        raise RuleError(f"'{path}' is not a path inside the lab folder")
    return str(p)


def parse_lab(text: str) -> Lab:
    """Read the text of a lab.json."""
    try:
        d = json.loads(text)
        if d["format"] != FORMAT:
            raise RuleError(f"{LAB_FILE} has format {d['format']}, and this version of llmgrader-lab "
                            f"reads format {FORMAT}. Upgrade with: pip install --upgrade llmgrader-lab")
        files = tuple(
            LabFile(f["id"], (clean_path(f["path"]), *((clean_path(f["alt"]),) if "alt" in f else ())), f.get("description", ""))
            for f in d["files"])
        if not files:
            raise RuleError(f"{LAB_FILE} lists no files")
        return Lab(d["lab"], d.get("title", d["lab"]), files, d.get("portal_url", ""))
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError) as e:
        raise RuleError(f"{LAB_FILE} cannot be read ({e!r}). Copy it again with 'llmgrader_lab start'") from e


@dataclass(frozen=True)
class GitHubLink:
    owner: str
    repo: str
    #: What follows /tree/: the branch, then the folder. A branch name can hold a
    #: slash, so only the repository can say where one ends. See split_tree.
    tree: str = ""

    @property
    def repo_url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}"

    def split_tree(self, branches) -> tuple[str, str]:
        """(branch, folder), given the repository's branches."""
        for b in sorted(branches, key=len, reverse=True):
            if self.tree == b or self.tree.startswith(b + "/"):
                return b, self.tree[len(b) + 1:]
        raise RuleError(f"The link names a branch that is not in {self.repo_url}")


def _repo(owner: str, repo: str) -> tuple[str, str]:
    repo = repo.removesuffix(".git")
    if not _NAME.fullmatch(owner) or not _NAME.fullmatch(repo) or repo in ("", ".", ".."):
        raise RuleError("The link does not name a GitHub repository")
    return owner, repo


def parse_link(url: str) -> GitHubLink:
    """A link to a repository on github.com, or to a folder in one."""
    parts = urlsplit(url.strip())
    if parts.scheme != "https" or parts.netloc.lower() not in ("github.com", "www.github.com"):
        raise RuleError("The link must start with https://github.com/")
    path = [unquote(p) for p in parts.path.split("/") if p]
    if len(path) < 2:
        raise RuleError("The link must name a repository: https://github.com/<you>/<repo>")
    owner, repo = _repo(path[0], path[1])
    if len(path) == 2:
        return GitHubLink(owner, repo)
    if path[2] == "blob":
        raise RuleError("The link is to one file. Give the link to the lab's folder")
    if path[2] != "tree" or len(path) < 4:
        raise RuleError("The link is not to a folder in the repository")
    if any(p == ".." or "/" in p or "\\" in p for p in path[3:]):
        raise RuleError("The link has a path that is not allowed")
    return GitHubLink(owner, repo, "/".join(path[3:]))


def parse_remote(url: str) -> GitHubLink:
    """The repository of a git remote, in its https or ssh form."""
    m = (re.fullmatch(r"(?:ssh://)?git@github\.com[:/]([^/]+)/([^/]+?)/?", url)
         or re.fullmatch(r"https://(?:[^@/]+@)?(?:www\.)?github\.com/([^/]+)/([^/]+?)/?", url, re.I))
    if not m:
        raise RuleError("The repository's 'origin' is not on github.com")
    return GitHubLink(*_repo(*m.groups()))


def folder_link(link: GitHubLink, branch: str, folder: str) -> str:
    """The link a student pastes into the portal."""
    return f"{link.repo_url}/tree/{quote('/'.join(p for p in (branch, folder) if p))}"
