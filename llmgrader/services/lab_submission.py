"""The files of a lab, read from a student's public repository or sent by their browser.

plans/lab_documents.md, "The student's files".  The lab lists the files, so
the portal fetches those and nothing else, at one commit, before any paid call.

Nothing here uses GitHub's API: it allows 60 requests an hour from one address,
and a whole class shares the portal's.  The branches come from the listing that
``git ls-remote`` reads, and the files from the raw host by commit, where a file
never changes, so a push is seen at once.

Every address is built here from the parts of a checked link, and no redirect
is followed.

An upload (plans/file_submissions.md) comes through the same ``read_files``. The
browser takes the files out of a folder or a zip, so no zip is opened here. The
files are never saved or run, and are gone once they have been graded. (Werkzeug
holds a file of more than 500 KB in a temporary file, while the request is read.)
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable
from urllib.parse import quote

import requests

from llmgrader.services import lab_rules
from llmgrader.services.lab_documents import model_image
from llmgrader.services.lab_rules import CheckResult, RuleError

REFS_URL = "https://github.com/{owner}/{repo}.git/info/refs?service=git-upload-pack"
RAW_URL = "https://raw.githubusercontent.com/{owner}/{repo}/{commit}/{path}"

#: For the whole of one submission.  The grading job allows this much more time.
FETCH_SECONDS = 30.0
MAX_REFS_BYTES = 5_000_000

CACHE_BYTES = 40_000_000
CACHE_SECONDS = 3600.0

#: What is left to do after a change, at the end of a message.
_THEN = {"folder": "choose the folder again", "zip": "make the zip again and choose it"}
_THEN_GITHUB = "push"


def _then(source: str) -> str:
    return _THEN.get(source, _THEN_GITHUB)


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
    hash: str | None = None     # to tell whether the checks ran on this file
    size: int = 0
    sha256: str = ""            # of the bytes, so that anyone can compare a copy

    @property
    def label(self) -> str:
        return f"[student file: {self.id}]"


#: How many of the student's own modules are compared with those that the checks ran on.
MAX_MODULES = 10

RUN_AGAIN = "Run check and copy_results again, and"


@dataclass
class CheckReport:
    """What the lab's checks found on the student's computer (plans/lab_checks.md).

    It is the student's file, and they can edit it: evidence, never proof.
    """
    record: str                                 # results_final/<part>.json
    state: str = "missing"                      # current | stale | missing
    problem: str | None = None                  # why it cannot be used, for the student
    results: list[tuple[CheckResult, str]] = field(default_factory=list)    # each with its description
    notes: list[str] = field(default_factory=list)


@dataclass
class Submission:
    files: list[SubmittedFile] = field(default_factory=list)
    commit: str | None = None       # None for a folder on disk
    url: str | None = None          # the folder at that commit
    checks: CheckReport | None = None   # None for a question with no checks
    part: str = ""                  # the part of the question that these are for, if only one
    source: str = ""                # one of lab_rules.SOURCES, or "" for a folder of a grading test

    @property
    def problems(self) -> list[str]:
        problems = [f"{f.wanted if f.missing else f.path} {f.problem}" for f in self.files if f.problem]
        return problems + ([self.checks.problem] if self.checks and self.checks.problem else [])

    @property
    def uploaded(self) -> bool:
        return self.source in lab_rules.UPLOADS

    def answer(self) -> str:
        """An upload as the student's answer, in place of a link: which files, and their hashes."""
        files = ", ".join(f"{f.path} (sha256 {f.sha256})" for f in self.files if not f.missing)
        return f"Uploaded from a {'zip file' if self.source == 'zip' else self.source}: {files}"

    def record(self) -> list[dict]:
        """The files, as the database keeps them."""
        return [{"path": f.path, "size": f.size, "sha256": f.sha256} for f in self.files if not f.missing]

    def without_contents(self) -> Submission:
        """The same files with nothing of what is in them, for the prompt that the database keeps."""
        checks = self.checks and replace(
            self.checks, results=[(replace(r, note=""), about) for r, about in self.checks.results], notes=[])
        return replace(self, checks=checks, files=[
            f if f.text is None else replace(f, text=f"(Not kept: {f.size} bytes, sha256 {f.sha256})")
            for f in self.files])

    def summary(self) -> str:
        """What was graded, as a line of Markdown for the feedback."""
        graded = ", ".join(f"`{f.path}`" + (f" (sha256 `{f.sha256[:12]}`)" if self.uploaded else "")
                           for f in self.files if not f.problem)
        source = (f", from commit [`{self.commit[:7]}`]({self.url})" if self.commit
                  else ", uploaded" if self.uploaded else "")
        text = f"Files graded{source}: {graded}."
        if self.problems:
            text += " Not graded: " + "; ".join(self.problems) + "."
        if self.checks and self.checks.state == "current":
            passed = sum(result.passed for result, _ in self.checks.results)
            whose = f"part {self.part}'s" if self.part else "the lab's"
            text += f" Your own run of {whose} checks passed {passed} of {len(self.checks.results)}."
        return text


def read_files(files: list[dict], read: Callable[[str], bytes | None], source: str = "") -> list[SubmittedFile]:
    """The files that a lab lists, through *read*, which gives None for one that is not there.

    A repository, an upload and a folder on disk all come through here, so that they are
    graded alike, and a grading test sees what the portal would.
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
                                  f"Make them smaller, and {_then(source)}.")
        entry.size, entry.sha256 = len(data), hashlib.sha256(data).hexdigest()
        entry.hash = lab_rules.file_hash(entry.path, data)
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
        if source in lab_rules.UPLOADS:
            raise SubmissionError(f"None of the files are in that {source}. It should have: "
                                  + ", ".join(f.wanted for f in found) + ".")
        raise SubmissionError("None of the lab's files are in that folder. Check that the link opens the "
                              "lab's folder, and that your work is pushed.")
    return found


def _hashes_now(results: lab_rules.Results, files: list[SubmittedFile],
                read: Callable[[str], bytes | None]) -> dict[str, str]:
    """The hashes to compare, for the listed files and for the modules that the code imported."""
    now = {f.path: f.hash for f in files if f.hash}
    listed = {path for f in files for path in f.wanted.split(" or ")}
    now.update({path: "missing" for path in listed - set(now)
                if path in results.files and lab_rules.is_result(path)})
    modules = [path for path in sorted(results.files) if path not in listed and path.endswith(".py")]
    for path in modules[:MAX_MODULES]:
        try:
            data = read(path) if lab_rules.clean_path(path) == path else None
        except RuleError:
            data = None
        now[path] = lab_rules.file_hash(path, data) if data is not None else "missing"
    return now


def read_results(checks: dict | None, files: list[SubmittedFile],
                 read: Callable[[str], bytes | None], source: str = "") -> CheckReport | None:
    """What a question's checks found, if they ran on *files* as they are now."""
    if not checks:
        return None
    part = lab_rules.Part(checks["part"], "", (), lab_rules.CheckSpec(
        checks["src"], checks["function"], tuple(lab_rules.Check(c["id"], c["description"]) for c in checks["items"])))
    report = CheckReport(part.record)
    data = read(part.record)
    if data is None:
        report.problem = (f"{part.record} was not found. It has the results of the lab's checks: run check and "
                          f"copy_results, and {_then(source)}")
        return report
    try:
        results = lab_rules.parse_results(data[:lab_rules.MAX_FILE_BYTES].decode("utf-8", "replace"), part)
    except RuleError as exc:
        report.state, report.problem = "stale", f"{part.record} {exc}, and {_then(source)}"
        return report
    changed = results.out_of_date(results.checks, _hashes_now(results, files, read))
    if changed:
        report.state = "stale"
        report.problem = (f"{part.record} is out of date: {', '.join(changed)} changed after the checks ran. "
                          f"{RUN_AGAIN} {_then(source)}")
    elif results.checks != checks["hash"]:
        report.state = "stale"
        report.problem = (f"{part.record} is from another version of the lab's checks. Get the new one with "
                          f"'llmgrader_lab start'. {RUN_AGAIN} {_then(source)}")
    else:
        about = {c.id: c.description for c in part.checks.items}
        report.state = "current"
        report.results = [(r, about[r.id]) for r in results.results]
        report.notes = list(results.notes)
    return report


# --------------------------------------------------------------------- a folder

def read_folder(folder: str | os.PathLike, files: list[dict], checks: dict | None = None) -> Submission:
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

    found = read_files(files, read)
    return Submission(found, checks=read_results(checks, found, read))


# --------------------------------------------------------------------- an upload

def check_paths(paths: list, question: dict) -> list[str]:
    """The paths of an upload, or a SubmissionError unless every one is a file that *question* can use:
    one that it lists, the results of its checks, or a module that the student's code may import."""
    listed = {p for f in question["submission"]["files"] for p in (f["path"], f.get("alt")) if p}
    checks = question.get("checks")
    if checks:
        listed.add(f"{lab_rules.FINAL}/{checks['part']}.json")
    modules = 0
    for path in paths:
        try:
            clean = isinstance(path, str) and lab_rules.clean_path(path) == path
        except RuleError:
            clean = False
        if not clean:
            raise SubmissionError("The upload has a path that is not allowed. Nothing was graded.")
        if path not in listed:
            modules += 1
            if not checks or not path.endswith(".py") or modules > MAX_MODULES:
                raise SubmissionError(f"The upload has a file that this question does not ask for: {path[:200]}. "
                                      "Nothing was graded.")
    if len(set(paths)) != len(paths):
        raise SubmissionError("The upload has the same file twice. Nothing was graded.")
    return paths


def read_upload(uploaded: dict[str, bytes], files: list[dict], checks: dict | None, source: str) -> Submission:
    """The files that a student's browser sent, ``{path: bytes}``, once ``check_paths`` has passed them."""
    found = read_files(files, uploaded.get, source)
    return Submission(found, checks=read_results(checks, found, uploaded.get, source), source=source)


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


def fetch(url: str, files: list[dict], checks: dict | None = None) -> Submission:
    """The files of the folder that *url* links to, at its latest commit, and what
    the question's *checks* found on the student's computer."""
    # One session, so that the files share a connection.
    with requests.Session() as session:
        return _fetch(session, url, files, checks)


def _fetch(session: requests.Session, url: str, files: list[dict], checks: dict | None) -> Submission:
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

    found = read_files(files, read)
    return Submission(found, commit, lab_rules.folder_link(link, commit, folder), read_results(checks, found, read),
                      source=lab_rules.GITHUB)
