"""The files of a lab, read from a student's public repository.

plans/lab_documents.md, "The student's files".  The lab lists the files, so
the portal fetches those and nothing else, at one commit, before any paid call.

Nothing here uses GitHub's API: it allows 60 requests an hour from one address,
and a whole class shares the portal's.  The branches come from the listing that
``git ls-remote`` reads, and the files from the raw host by commit, where a file
never changes, so a push is seen at once.

Every address is built here from the parts of a checked link, and no redirect
is followed.
"""

from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import quote

import requests

from llmgrader.services import lab_rules
from llmgrader.services.lab_documents import model_image
from llmgrader.services.lab_rules import RuleError

REFS_URL = "https://github.com/{owner}/{repo}.git/info/refs?service=git-upload-pack"
RAW_URL = "https://raw.githubusercontent.com/{owner}/{repo}/{commit}/{path}"

#: For the whole of one submission.  The grading job allows this much more time.
FETCH_SECONDS = 30.0
MAX_REFS_BYTES = 5_000_000

CACHE_BYTES = 40_000_000
CACHE_SECONDS = 3600.0

GITHUB_BUSY = "GitHub did not answer. Nothing was graded. Try again in a minute."


class SubmissionError(Exception):
    """Why nothing can be graded, as a message for the student."""


@dataclass
class SubmittedFile:
    id: str
    path: str                   # where it was found, or the path asked for
    wanted: str                 # "lab.py or lab.ipynb"
    description: str = ""
    text: str | None = None
    image: str | None = None    # a data URI
    problem: str | None = None  # "was not found", or what is wrong with the file
    missing: bool = False

    @property
    def label(self) -> str:
        return f"[student file: {self.id}]"


@dataclass
class Submission:
    files: list[SubmittedFile] = field(default_factory=list)
    commit: str | None = None       # None for a folder on disk
    url: str | None = None          # the folder at that commit

    @property
    def problems(self) -> list[str]:
        return [f"{f.wanted if f.missing else f.path} {f.problem}" for f in self.files if f.problem]

    def summary(self) -> str:
        """What was graded, as a line of Markdown for the feedback."""
        graded = ", ".join(f"`{f.path}`" for f in self.files if not f.problem)
        source = f", from commit [`{self.commit[:7]}`]({self.url})" if self.commit else ""
        text = f"Files graded{source}: {graded}."
        if self.problems:
            text += " Not graded: " + "; ".join(self.problems) + "."
        return text


def read_files(files: list[dict], read: Callable[[str], bytes | None]) -> list[SubmittedFile]:
    """The files that a lab lists, through *read*, which gives None for one that is not there.

    A repository and a folder on disk both come through here, so that a grading
    test sees what the portal would.
    """
    found, total = [], 0
    for f in files:
        paths = [p for p in (f["path"], f.get("alt")) if p]
        entry = SubmittedFile(f["id"], paths[0], " or ".join(paths), f.get("description", ""))
        found.append(entry)
        data = None
        for path in paths:
            data = read(path)
            if data is not None:
                entry.path = path
                break
        if data is None:
            entry.problem, entry.missing = "was not found", True
            continue
        total += len(data)
        if total > lab_rules.MAX_TOTAL_BYTES:
            raise SubmissionError(f"The files add up to more than {lab_rules.MAX_TOTAL_BYTES/1e6:.0f} MB. "
                                  "Make them smaller, and push again.")
        entry.problem = lab_rules.file_problem(entry.path, data)
        if entry.problem:
            continue
        try:
            if lab_rules.file_kind(entry.path) == "image":
                entry.image = model_image(data)
            else:
                entry.text = lab_rules.read_text(entry.path, data)
        except RuleError as exc:
            entry.problem = str(exc)
    if all(f.missing for f in found):
        raise SubmissionError("None of the lab's files are in that folder. Check that the link opens the "
                              "lab's folder, and that your work is pushed.")
    return found


# --------------------------------------------------------------------- a folder

def read_folder(folder: str | os.PathLike, files: list[dict]) -> Submission:
    """A folder laid out as a student's would be, for a grading test."""
    root = Path(folder)

    def read(path: str) -> bytes | None:
        here = root
        for part in path.split("/"):
            # By exact name, as on GitHub; Windows and Macs ignore capitals.
            if not here.is_dir() or part not in os.listdir(here):
                return None
            here = here / part
        return here.read_bytes() if here.is_file() else None

    return Submission(read_files(files, read))


# --------------------------------------------------------------------- GitHub

class _Cache:
    """Recent files by (repository, commit, path), so that grading twice fetches once."""

    def __init__(self):
        self._items: OrderedDict[tuple, tuple[float, bytes]] = OrderedDict()
        self._size = 0
        self._lock = threading.Lock()

    def get(self, key: tuple) -> bytes | None:
        with self._lock:
            hit = self._items.get(key)
            if hit is None or time.monotonic() - hit[0] > CACHE_SECONDS:
                return None
            self._items.move_to_end(key)
            return hit[1]

    def put(self, key: tuple, data: bytes) -> None:
        with self._lock:
            old = self._items.pop(key, None)
            self._size += len(data) - (len(old[1]) if old else 0)
            self._items[key] = (time.monotonic(), data)
            while self._size > CACHE_BYTES:
                _, (_, dropped) = self._items.popitem(last=False)
                self._size -= len(dropped)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._size = 0


_cache = _Cache()


def http_get(session: requests.Session, url: str, limit: int, deadline: float) -> tuple[int, bytes]:
    """``(status, body)``, the body cut just past *limit* bytes."""
    try:
        # auth: a function that adds nothing, or requests would send the
        # credentials that a .netrc file has for github.com.
        with session.get(url, headers={"User-Agent": "llmgrader"}, timeout=(5, 10), stream=True,
                         allow_redirects=False, auth=lambda request: request) as response:
            body = bytearray()
            if response.status_code == 200:
                for chunk in response.iter_content(65536):
                    body += chunk
                    if len(body) > limit:
                        break
                    if time.monotonic() > deadline:
                        raise SubmissionError(GITHUB_BUSY)
            return response.status_code, bytes(body)
    except requests.RequestException as exc:
        raise SubmissionError(GITHUB_BUSY) from exc


def parse_refs(body: bytes) -> tuple[str | None, dict[str, str]]:
    """``(default branch, {branch: commit})`` from git's listing of a repository."""
    default, branches, position = None, {}, 0
    while position + 4 <= len(body):
        try:
            size = int(body[position:position + 4], 16)
        except ValueError:
            break
        line = body[position + 4:position + size].decode("utf-8", "replace").rstrip("\n")
        position += max(size, 4)
        line, _, capabilities = line.partition("\0")
        for capability in capabilities.split():
            if capability.startswith("symref=HEAD:refs/heads/"):
                default = capability.removeprefix("symref=HEAD:refs/heads/")
        commit, _, name = line.partition(" ")
        if name.startswith("refs/heads/"):
            branches[name.removeprefix("refs/heads/")] = commit
    return default, branches


def fetch(url: str, files: list[dict]) -> Submission:
    """The files of the folder that *url* links to, at its latest commit."""
    # One session, so that the files share a connection.
    with requests.Session() as session:
        return _fetch(session, url, files)


def _fetch(session: requests.Session, url: str, files: list[dict]) -> Submission:
    deadline = time.monotonic() + FETCH_SECONDS
    try:
        link = lab_rules.parse_link(url)
        owner, repo = link.owner, link.repo
        status, body = http_get(session, REFS_URL.format(owner=quote(owner), repo=quote(repo)),
                                MAX_REFS_BYTES, deadline)
        if status in (401, 403, 404):
            raise SubmissionError(f"{link.repo_url} is private, or does not exist. The portal can only read a "
                                  "public repository.")
        if 300 <= status < 400:
            raise SubmissionError(f"{link.repo_url} has moved. Give the link to its new address.")
        if status != 200:
            raise SubmissionError(GITHUB_BUSY)
        default, branches = parse_refs(body)
        if not branches:
            raise SubmissionError(f"{link.repo_url} is empty. Push your work first.")
        if link.tree:
            branch, folder = link.split_tree(branches)
        else:
            branch, folder = default, ""
        commit = branches.get(branch)
        if commit is None:
            raise SubmissionError(f"{link.repo_url} has no default branch. Give the link to the lab's folder.")
    except RuleError as exc:
        raise SubmissionError(f"{exc}.") from exc

    def read(path: str) -> bytes | None:
        full = f"{folder}/{path}" if folder else path
        key = (owner.lower(), repo.lower(), commit, full)
        data = _cache.get(key)
        if data is not None:
            return data
        if time.monotonic() > deadline:
            raise SubmissionError(GITHUB_BUSY)
        status, data = http_get(session, RAW_URL.format(owner=quote(owner), repo=quote(repo), commit=commit,
                                                         path=quote(full)),
                                lab_rules.MAX_FILE_BYTES, deadline)
        if status == 404:
            return None
        if status != 200:
            raise SubmissionError(GITHUB_BUSY)
        _cache.put(key, data)
        return data

    return Submission(read_files(files, read), commit, lab_rules.folder_link(link, commit, folder))
