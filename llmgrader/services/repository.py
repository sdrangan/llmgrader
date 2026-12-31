"""A student's whole repository, for a project whose files nobody can name in advance.

plans/private_projects.md.  The student's answer has a link, with or without notes.  This
finds it, picks one commit, lists that commit's files, and reads those that the grading
model asks for.  All of it is on the grade job's thread, and everything up to the list
comes before any paid call.

It adds no way to reach GitHub: the addresses, the token's rules and the fixed messages
are those of ``lab_submission``.  A path is read only if it is in the list, so nothing
that the model writes becomes part of an address.

A public repository is listed with git, since GitHub's API allows 60 requests an hour
from one address, which a whole class would share.  A private one is listed through the
API, where the limit is the student's own: so git never gets the token.
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import re
import tempfile
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from urllib.parse import quote, unquote

import requests

from llmgrader.services import lab_rules, lab_submission
from llmgrader.services.lab_documents import model_image
from llmgrader.services.lab_rules import GitHubLink, RuleError
from llmgrader.services.lab_submission import GITHUB_BUSY, Submission, SubmissionError, SubmittedFile

TREE_URL = "https://api.github.com/repos/{owner}/{repo}/git/trees/{commit}?recursive=1"

#: Finding the commit and listing its files.
OPEN_SECONDS = 60.0
#: For one file, whatever is left of the grade.
READ_SECONDS = 30.0
MAX_TREE_BYTES = 20_000_000

#: What the model may use.  First guesses, to be set after the paid trials.
MAX_LISTED = 1_500          # lines in one list
MAX_IN_FOLDER = 100         # a folder with more files is only counted, until it is asked for
MAX_FILES = 40
MAX_IMAGES = 10
MAX_TOTAL_CHARS = 400_000

NO_LINK = ("There is no link to a GitHub repository in your answer. Add one, such as https://github.com/you/project, "
           "and grade again.")
SEVERAL = ("Your answer links to more than one repository: {names}. Start a line with 'Repository:' and the link to the "
           "one to grade.")
CLOSED = ("{url} is private, or does not exist. If it is private, add a token for it in "
          + lab_submission.WHERE_TOKENS_ARE + ".")
TOKEN_IN_TEXT = ("Your answer seems to contain a GitHub token. Nothing was graded or saved. Take it out, and delete that "
                 "token on GitHub, since it may have been seen. A token belongs in " + lab_submission.WHERE_TOKENS_ARE + ".")

_LINK = re.compile(r"(?<![\w.@/-])(?:https?://)?(?:www\.)?github\.com/([^\s<>()\[\]\"'`|\\]+)", re.I)
_CHOICE = re.compile(r"^[\s>*_#-]*repository[\s*_]*:(.*)$", re.I | re.M)
_TOKEN = re.compile(r"github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}")
_LFS = b"version https://git-lfs.github.com/"


#: Pages of GitHub's own that look like a repository.
_NOT_OWNERS = {"apps", "features", "marketplace", "orgs", "settings", "sponsors", "topics", "users"}


def has_token(text: str) -> bool:
    """Whether *text* seems to hold a GitHub token.  An answer is saved, so it must not."""
    return bool(_TOKEN.search(text))


def _links(text: str) -> list[GitHubLink]:
    """The repositories that *text* links to, each with the branch and path of the link if it has one."""
    found = []
    for match in _LINK.finditer(text):
        path = re.split(r"[?#]", match[1])[0].rstrip(".,;:!*_~")
        owner, _, rest = path.partition("/")
        name, *more = [unquote(p) for p in rest.split("/") if p] or [""]
        if owner.lower() in _NOT_OWNERS:
            continue
        try:
            link = lab_rules.parse_link(f"https://github.com/{owner}/{name}")
        except RuleError:
            continue            # github.com/ada, say, which is no repository
        # A link to an issue or a commit still says which repository.
        if len(more) > 1 and more[0] in ("tree", "blob") and not any(p == ".." or "/" in p or "\\" in p for p in more):
            link = GitHubLink(link.owner, link.repo, "/".join(more[1:]))
        found.append(link)
    return found


def _name(link: GitHubLink) -> str:
    return f"{link.owner}/{link.repo}"


def find_link(text: str) -> GitHubLink:
    """The one repository that an answer is about, or a SubmissionError that says what to write."""
    chosen = [link for line in _CHOICE.findall(text) for link in _links(line)]
    links = chosen or _links(text)
    if not links:
        raise SubmissionError(NO_LINK)
    names = {_name(link).lower(): _name(link) for link in links}
    if len(names) > 1:
        raise SubmissionError(SEVERAL.format(names=", ".join(names.values())))
    # The choice may be the bare repository, and the notes link to a folder in it.
    same = [link for link in (*links, *_links(text)) if _name(link).lower() in names]
    return next((link for link in same if link.tree), links[0])


# ---------------------------------------------------------------- the list of files

@dataclass(frozen=True)
class Tree:
    """Every file of one commit."""
    files: dict[str, int | None]        # its size, where GitHub says it
    cut: bool = False                   # GitHub left some out


def _plain(path: str) -> bool:
    """Whether a path can stand on one line of a list, as itself."""
    return path.isprintable()


def _list_public(link: GitHubLink, commit: str, deadline: float) -> Tree:
    from llmgrader.coursemcp.code import GitError, run_git

    # Bare, with no checkout and no file contents: only the names reach the disk.
    with tempfile.TemporaryDirectory(prefix="llmgrader-tree-", ignore_cleanup_errors=True) as folder:
        def git(*args: str) -> str:
            return run_git(["-c", "http.followRedirects=false", *args], cwd=folder,
                           timeout=max(1.0, deadline - time.monotonic()))
        try:
            git("init", "-q", "--bare")
            git("remote", "add", "origin", link.repo_url + ".git")
            git("fetch", "-q", "--depth", "1", "--no-tags", "--filter=blob:none", "origin", commit)
            listing = git("ls-tree", "-r", "-z", "--full-tree", commit)
        except GitError as exc:
            raise SubmissionError(GITHUB_BUSY) from exc
    files = {}
    for entry in listing.split("\0"):
        about, _, path = entry.partition("\t")
        if about.startswith("100") and _plain(path):       # no links and no submodules
            files[path] = None
    return Tree(files)


def _list_private(session: requests.Session, link: GitHubLink, commit: str, deadline: float, token: str) -> Tree:
    status, body = lab_submission.http_get(
        session, TREE_URL.format(owner=quote(link.owner), repo=quote(link.repo), commit=commit),
        MAX_TREE_BYTES, deadline, token)
    if status in (401, 403, 404):
        raise SubmissionError(lab_submission.REFUSED_TOKEN.format(repo=_name(link)))
    try:
        if status != 200:
            raise ValueError(status)
        reply = json.loads(body)
        files = {e["path"]: e.get("size") for e in reply["tree"]
                 if e["type"] == "blob" and e["mode"].startswith("100") and _plain(e["path"])}
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SubmissionError(GITHUB_BUSY) from exc
    return Tree(files, bool(reply.get("truncated")))


def _count(n: int, what: str = "file") -> str:
    return f"{n:,} {what}{'' if n == 1 else 's'}"


# -------------------------------------------------------------------- the repository

class Repository:
    """One commit of a student's repository, for one grade.

    It holds the token, so it is never put in the job, the question or a log.
    """

    def __init__(self, session: requests.Session, link: GitHubLink, commit: str, start: str, tree: Tree,
                 token: str | None, deadline: float):
        self.link, self.commit, self.tree, self.deadline = link, commit, tree, deadline
        self.private = token is not None
        self.read: list[SubmittedFile] = []     # what the model was given, in order
        self._seen: set[str] = set()
        self._asked = self._images = self._chars = 0
        self._session = session
        self._bytes = lab_submission.file_reader(
            session, link, commit, token, lambda: min(deadline, time.monotonic() + READ_SECONDS))
        self._folders: dict[str, set[str]] = defaultdict(set)
        self._direct: dict[str, list[str]] = defaultdict(list)
        self._total: dict[str, int] = defaultdict(int)
        for path in sorted(tree.files):
            folder = posixpath.dirname(path)
            self._direct[folder].append(path)
            self._total[folder] += 1
            while folder:
                parent = posixpath.dirname(folder)
                self._folders[parent].add(folder)
                self._total[parent] += 1
                folder = parent
        self.start = start                      # the folder or file of the link, or ""

    def __enter__(self) -> Repository:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def close(self) -> None:
        self._session.close()

    # ------------------------------------------------------------- what the model sees

    def overview(self) -> str:
        """The files, for the prompt.  A large folder is only counted.

        If the link leads to a folder, so are those outside it: the list is sent again in every round.
        """
        text = f"{_count(len(self.tree.files))} in {self.link.repo_url} at commit {self.commit}."
        if self.start:
            text += f"\nThe student's link leads to: {self.start}"
        if self.tree.cut:
            text += "\nThe repository is very large, and GitHub left some of its files out of this list."
        if self.start in self._total:
            folders = [self.start]
            while folders[-1]:
                folders.append(posixpath.dirname(folders[-1]))
            return f"{text}\n\n{self._lines(folders, within=self.start)}"
        return f"{text}\n\n{self._lines([posixpath.dirname(self.start), ''])}"

    def list_files(self, folder: str) -> str:
        """What is in one folder, large or not."""
        folder = self._clean(folder)
        if folder not in self._total:
            return f"There is no folder '{lab_rules.one_line(folder)}' in the repository."
        return self._lines([folder], whole=True)

    def _lines(self, folders: list[str], whole: bool = False, within: str = "") -> str:
        """Opens *folders* first, then the folders in them, level by level while there is room.

        With *within*, only the folders inside that one are opened by themselves.
        """
        lines: dict[str, str] = {}              # by path, so that a folder opened later replaces its count
        waiting, opened = deque(folders), set()
        while waiting:
            folder = waiting.popleft()
            if folder in opened:
                continue
            files, inside = self._direct.get(folder, []), sorted(self._folders.get(folder, ()))
            asked = not opened and (whole or folder)        # the folder of the link, or of list_files
            if not asked and (len(files) > MAX_IN_FOLDER or len(lines) + len(files) + len(inside) > MAX_LISTED):
                if folder:
                    continue                        # its count is there already
                files = files[:MAX_IN_FOLDER]       # the top of the repository is always shown
            opened.add(folder)
            lines.pop(folder, None)
            for path in files[:MAX_LISTED]:
                size = self.tree.files[path]
                lines[path] = path if size is None else f"{path}  ({size:,} bytes)"
            for sub in inside[:MAX_LISTED]:
                if sub not in opened:
                    lines[sub] = f"{sub}/  ({_count(self._total[sub])}, not listed)"
                    if not within or sub.startswith(within + "/"):
                        waiting.append(sub)
            left = [_count(n, what) for n, what in (
                (len(self._direct.get(folder, [])) - len(files[:MAX_LISTED]), "more file"),
                (len(inside) - len(inside[:MAX_LISTED]), "more folder")) if n]
            if left:        # after all that is in the folder
                lines[f"{folder}/\U0010ffff"] = f"{folder or 'The top folder'}: {' and '.join(left)}, not listed"
        return "\n".join(lines[key] for key in sorted(lines)) or "The repository has no files."

    def read_file(self, path: str) -> tuple[str, str | None]:
        """``(text, image)`` for the model: a file's text, or an image as a data URI with its name as the text.

        A file that cannot be read is a sentence that says why, and never an error, so that the model
        goes on.  Only GitHub itself failing ends the grade: a guess would be unfair to the student.
        """
        path = self._clean(path)
        if path in self._total:
            return f"'{path}' is a folder. Use list_files.", None
        if path not in self.tree.files:
            return f"There is no file '{lab_rules.one_line(path)}' in the repository. Give a path from the list.", None
        if path in self._seen:
            return f"You have already read {path}.", None
        image = lab_rules.file_kind(path) == "image"
        if self._asked >= MAX_FILES or self._chars >= MAX_TOTAL_CHARS or image and self._images >= MAX_IMAGES:
            what = "images" if image and self._asked < MAX_FILES and self._chars < MAX_TOTAL_CHARS else "files"
            return f"The limit is reached: no more {what} can be read. Grade from what you have read, and say what you could not.", None
        self._asked += 1
        self._seen.add(path)

        if (self.tree.files[path] or 0) > lab_rules.MAX_FILE_BYTES:
            return self._refused(path, f"is too large: the limit is {lab_rules.MAX_FILE_BYTES/1e6:.0f} MB")
        data = self._get(path)
        entry = SubmittedFile(path, path, path, size=len(data), sha256=hashlib.sha256(data).hexdigest())
        try:
            if not data:
                raise RuleError("is empty")
            if len(data) > lab_rules.MAX_FILE_BYTES:
                raise RuleError(f"is too large: the limit is {lab_rules.MAX_FILE_BYTES/1e6:.0f} MB")
            if data.startswith(_LFS):
                raise RuleError("is kept in Git LFS, which cannot be read here")
            if image:
                if not lab_rules.image_type(data):
                    raise RuleError("is not a PNG, JPEG, GIF or WebP image, whatever its name says")
                uri = model_image(data)
                self._images += 1
                self.read.append(entry)
                return f"{path}, an image:", uri
            text = _text(path, data)
        except RuleError as exc:
            return self._refused(path, str(exc))
        room = min(lab_rules.MAX_TEXT_CHARS, MAX_TOTAL_CHARS - self._chars)
        cut = f"\n\n(Cut here. {path} has {len(text):,} characters, and {room:,} are shown.)" if len(text) > room else ""
        text = text[:room]
        self._chars += len(text)
        self.read.append(entry)
        return text + cut, None

    @staticmethod
    def _refused(path: str, why: str) -> tuple[str, None]:
        return f"{path} {why}.", None

    def _get(self, path: str) -> bytes:
        for attempt in (1, 2):
            try:
                data = self._bytes(path)
            except SubmissionError:
                if attempt == 2:
                    raise
                continue
            if data is not None:
                return data
        # It is in the list, so this is GitHub and not the student.
        raise SubmissionError(GITHUB_BUSY)

    @staticmethod
    def _clean(path: str) -> str:
        path = str(path).strip().removeprefix("./").strip("/")
        return "" if path == "." else path

    # ------------------------------------------------------------------ what is kept

    def submission(self) -> Submission:
        """What was read, for the feedback and the database: the names, sizes and hashes, and no contents."""
        return Submission(list(self.read), self.commit, lab_rules.folder_link(self.link, self.commit, ""),
                          source=lab_rules.PRIVATE_GITHUB if self.private else lab_rules.GITHUB)


def _text(path: str, data: bytes) -> str:
    """A file's text.  Unlike a lab's, it can be of any type, such as a tool's .rpt or .log."""
    if path.lower().endswith(".pdf"):
        raise RuleError("is a PDF, which cannot be read here")
    utf16 = data[:2] in (b"\xff\xfe", b"\xfe\xff")      # PowerShell's > writes it
    known = lab_rules.file_kind(path) == "text"
    try:
        text = data.decode("utf-16" if utf16 else "utf-8-sig", errors="replace" if known else "strict")
    except UnicodeDecodeError as exc:
        raise RuleError("is not a text file or an image, so it cannot be read here") from exc
    if "\0" in text:
        raise RuleError("is not a text file or an image, so it cannot be read here")
    text = text.replace("\r\n", "\n")
    return lab_rules.notebook_text(text) if path.lower().endswith(".ipynb") else text


def open_repository(answer: str, sent_token, deadline: float) -> Repository:
    """The repository that *answer* links to, at its latest commit, with its files listed.

    *sent_token* is ``{"repository": "owner/repo", "token": ...}`` from the request, or None for a
    public repository.  *deadline*, in ``time.monotonic()``, is when the whole grade has to be done.
    A SubmissionError has a message for the student, and nothing has been paid for.
    """
    if has_token(answer):
        raise SubmissionError(TOKEN_IN_TEXT)
    link = find_link(answer)
    token = lab_submission.token_for(link.repo_url, sent_token) if sent_token is not None else None
    until = min(deadline, time.monotonic() + OPEN_SECONDS)
    session = requests.Session()
    try:
        default, branches = lab_submission._branches(session, link, until, token, CLOSED)
        try:
            branch, start = link.split_tree(branches) if link.tree else (default, "")
        except RuleError as exc:
            raise SubmissionError(f"{exc}.") from exc
        commit = branches.get(branch)
        if commit is None:
            raise SubmissionError(f"{link.repo_url} has no default branch. Give the link to a folder in it.")
        tree = _list_private(session, link, commit, until, token) if token else _list_public(link, commit, until)
        if not tree.files:
            raise SubmissionError(f"{link.repo_url} has no files. Push your work first.")
        start = start.strip("/")
        if start and not tree.cut and not any(p == start or p.startswith(start + "/") for p in tree.files):
            raise SubmissionError(f"Your link leads to '{lab_rules.one_line(start)}', which is not in the repository's latest "
                                  "commit. Check the link, and that your work is pushed.")
        return Repository(session, link, commit, start, tree, token, deadline)
    except BaseException:
        session.close()
        raise
