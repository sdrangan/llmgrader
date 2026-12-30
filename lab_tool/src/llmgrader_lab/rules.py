"""What a lab asks for, and what counts as a valid submission.

The portal and the student's tool both use this module, so that they cannot
disagree. It uses only the standard library, and runs no command.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from pathlib import PurePosixPath
from urllib.parse import quote, unquote, urlsplit

#: What a student submits for a unit, in the folder where they work. plans/local_answers.md
RESPONSES = "responses.xml"
#: Made again on every run, and never committed.
RESULTS = "results"
#: Copied from RESULTS by `copy_results`; committed, and graded.
FINAL = "results_final"
RESULTS_FORMAT = 1
MAX_NOTE_CHARS = 300
MAX_FILE_BYTES = 5_000_000
MAX_TOTAL_BYTES = 20_000_000
#: What a file may add to the prompt, after a notebook loses its outputs.
MAX_TEXT_CHARS = 100_000

#: Where the files may come from: a public repository, a private one that is read with
#: the student's token, or the student's own computer.
GITHUB = "github"
PRIVATE_GITHUB = "private-github"
UPLOADS = ("folder", "zip")
LINKS = (GITHUB, PRIVATE_GITHUB)
SOURCES = (*LINKS, *UPLOADS)

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp"})
TEXT_EXTENSIONS = frozenset("""
    .md .txt .rst .tex .csv .tsv .json .yaml .yml .toml .ini .cfg .xml .html .css
    .py .ipynb .m .jl .r .c .h .cc .cpp .hpp .cs .java .js .ts .go .rs .swift .kt .sql
    .v .vh .sv .svh .vhd .vhdl .tcl .xdc .s .asm .sh .ps1 .bat .mk .cmake
""".split())
TEXT_NAMES = frozenset({"makefile", "dockerfile", "readme", "license"})

_NAME = re.compile(r"[A-Za-z0-9_.-]+")
_ID = re.compile(r"[a-z0-9][a-z0-9-]*")


class RuleError(ValueError):
    """A lab file or a link that breaks a rule. The message is for the student."""


@dataclass(frozen=True)
class LabFile:
    id: str
    paths: tuple[str, ...]      # the path asked for, then the accepted alternative
    description: str = ""
    labels: tuple[str, ...] = ()    # the question's parts that use it. Empty for all of them

    @property
    def path(self) -> str:
        return self.paths[0]


@dataclass(frozen=True)
class Check:
    id: str
    description: str = ""
    label: str = ""             # the question's part that it belongs to, if it is of one


@dataclass(frozen=True)
class CheckSpec:
    """The author's checks for one part, and what they report: a function in a file, or the steps of a build
    file (plans/lab_steps.md), whose check methods are in *src*."""
    src: str
    function: str                           # "" for a lab in steps
    items: tuple[Check, ...]
    time_limit: int = 120                   # seconds
    steps: str = ""                         # the build file

    @property
    def sources(self) -> tuple[str, ...]:
        """The author's files. Together they are the version of the checks."""
        return (self.src, self.steps) if self.steps else (self.src,)


@dataclass(frozen=True)
class Part:
    """One question of the lab. It can have parts of its own, which `labels` names."""
    id: str
    title: str
    files: tuple[LabFile, ...]
    checks: CheckSpec | None = None
    labels: tuple[str, ...] = ()

    @property
    def record(self) -> str:
        """Where the outcome of its checks is submitted."""
        return f"{FINAL}/{self.id}.json"

    @property
    def result_files(self) -> tuple[LabFile, ...]:
        return tuple(f for f in self.files if is_result(f.path))

    def only(self, label: str) -> Part:
        """What one of the question's parts needs. The run and its record are still the question's."""
        checks = self.checks
        if checks:
            items = tuple(c for c in checks.items if used_by(label, c.label))
            checks = replace(checks, items=items) if items else None
        return replace(self, files=tuple(f for f in self.files if used_by(label, *f.labels)), checks=checks)


@dataclass(frozen=True)
class Lab:
    """The questions of a unit that are answered from one folder."""
    name: str
    parts: tuple[Part, ...]
    elsewhere: frozenset[str] = frozenset()     # the ids of the checks of the unit's other questions


def used_by(label: str, *labels: str) -> bool:
    """Whether a part needs a file or a check that names *labels*. One that names none is for every part."""
    named = [name for name in labels if name]
    return not named or label in named


def clean_path(path: str) -> str:
    """A relative path inside the lab folder, with forward slashes."""
    p = PurePosixPath(path)
    if not path or "\\" in path or ":" in path or p.is_absolute() or ".." in p.parts or str(p) == ".":
        raise RuleError(f"'{path}' is not a path inside the lab folder")
    return str(p)


def is_result(path: str) -> bool:
    return path.startswith(FINAL + "/")


def working_path(path: str) -> str:
    """Where a run writes a file that is submitted in FINAL."""
    return RESULTS + path[len(FINAL):] if is_result(path) else path


def file_kind(path: str) -> str | None:
    """'image' or 'text', from the file's name, or None for a type that cannot be graded."""
    p = PurePosixPath(path)
    suffix = p.suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    if suffix in TEXT_EXTENSIONS or p.name.lower() in TEXT_NAMES:
        return "text"
    return None


def image_type(data: bytes) -> str | None:
    """The type of an image, from its first bytes, or None if it is not one."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def notebook_text(raw: str) -> str:
    """A notebook's code and text cells. Saved outputs are left out."""
    try:
        lines = []
        for number, cell in enumerate(json.loads(raw)["cells"], start=1):
            source = cell.get("source", "")
            lines += [f"# ---- cell {number} [{cell.get('cell_type', 'code')}] ----",
                      "".join(source) if isinstance(source, list) else source, ""]
        return "\n".join(lines)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise RuleError("is not a notebook that can be read") from e


def read_text(path: str, data: bytes) -> str:
    """A text file as it is graded. The RuleError says what is wrong, after the path."""
    # PowerShell's > writes UTF-16
    encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    text = data.decode(encoding, errors="replace").replace("\r\n", "\n")
    if "\0" in text:
        raise RuleError("is not a text file")
    if path.lower().endswith(".ipynb"):
        text = notebook_text(text)
    if len(text) > MAX_TEXT_CHARS:
        raise RuleError(f"has {len(text):,} characters, and the limit is {MAX_TEXT_CHARS:,}")
    return text


def file_problem(path: str, data: bytes) -> str | None:
    """Why a submitted file cannot be graded, to follow its path in a message, or None."""
    if not data:
        return "is empty"
    if len(data) > MAX_FILE_BYTES:
        return f"is too large: the limit is {MAX_FILE_BYTES/1e6:.0f} MB"
    if file_kind(path) == "image":
        return None if image_type(data) else "is not a PNG, JPEG, GIF or WebP image, whatever its name says"
    try:
        read_text(path, data)
    except RuleError as e:
        return str(e)
    return None


def file_hash(path: str, data: bytes) -> str:
    """A hash that is the same on every computer, for work that is the same.

    Git changes line endings on Windows. Opening a notebook and saving it changes
    its outputs and counters, so only its cells count.
    """
    if file_kind(path) == "text":
        if path.lower().endswith(".ipynb"):
            try:
                data = notebook_text(data.decode("utf-8-sig", errors="replace")).encode("utf-8")
            except RuleError:
                pass
        data = data.replace(b"\r\n", b"\n")
    return "sha256:" + hashlib.sha256(data).hexdigest()


def checks_hash(hashes: list[str]) -> str:
    """The version of a lab's checks, from the hash of each of `CheckSpec.sources`."""
    return hashes[0] if len(hashes) == 1 else "sha256:" + hashlib.sha256("\n".join(hashes).encode()).hexdigest()


@dataclass(frozen=True)
class CheckResult:
    id: str
    passed: bool
    note: str = ""


@dataclass(frozen=True)
class Results:
    """What a run of a part's checks found, and the files that it was made from."""
    lab: str
    part: str
    checks: str                             # the version of the author's checks: see checks_hash
    files: dict[str, str]                   # path as submitted: hash
    results: tuple[CheckResult, ...]
    notes: tuple[str, ...] = ()
    #: In a lab in steps: the files that each check, by id, and each result file, by path, was made from.
    uses: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def text(self) -> str:
        """As it is saved. The same outcome gives the same text: it has no time, user or folder."""
        d = {"format": RESULTS_FORMAT, "lab": self.lab, "part": self.part, "checks": self.checks,
             "files": dict(sorted(self.files.items())),
             "results": [{"id": r.id, "passed": r.passed, **({"note": r.note} if r.note else {})} for r in self.results]}
        if self.notes:
            d["notes"] = list(self.notes)
        if self.uses:
            d["uses"] = {k: sorted(v) for k, v in sorted(self.uses.items())}
        return json.dumps(d, indent=2, ensure_ascii=False) + "\n"

    def out_of_date(self, checks: str, hashes: dict[str, str]) -> list[str]:
        """The files that are not those of the run. *hashes* has each file to compare, as it is now.

        With `uses`, code counts only if one of these checks, or one of the result files in *hashes*, was made from it."""
        changed = sorted(p for p, h in hashes.items()
                         if self.files.get(p, None if is_result(p) else h) != h)
        if self.uses:
            about = [r.id for r in self.results] + [p for p in hashes if is_result(p)]
            # What has no entry, such as a check that was never reached, may depend on anything.
            if all(a in self.uses for a in about):
                code = {f for a in about for f in self.uses[a]}
                changed = [p for p in changed if is_result(p) or p in code]
        return changed + (["the lab's checks"] if checks != self.checks else [])


def parse_results(text: str, part: Part) -> Results:
    """Read a part's saved results. A student can edit the file, so nothing in it is trusted."""
    try:
        d = json.loads(text)
        if d["format"] != RESULTS_FORMAT or d["part"] != part.id or not isinstance(d["checks"], str):
            raise ValueError("another format or part")
        found = {}
        for r in d["results"]:
            if not isinstance(r["passed"], bool):
                raise ValueError("passed is not true or false")
            found[r["id"]] = CheckResult(r["id"], r["passed"], one_line(r.get("note", "")))
        files = {str(p): str(h) for p, h in d["files"].items()}
        items = part.checks.items if part.checks else ()
        return Results(str(d["lab"]), part.id, d["checks"], files,
                       tuple(found.get(c.id) or CheckResult(c.id, False, "not in the results") for c in items),
                       tuple(one_line(n) for n in d.get("notes", [])[:20]),
                       {str(k): tuple(map(str, v)) for k, v in d.get("uses", {}).items()})
    except (KeyError, TypeError, AttributeError, ValueError, RecursionError) as e:
        raise RuleError("cannot be read. Run check and copy_results again") from e


def one_line(text: str) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= MAX_NOTE_CHARS else text[:MAX_NOTE_CHARS - 3] + "..."


def _labels(names) -> tuple[str, ...]:
    if not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
        raise RuleError("The lab has a list of parts that cannot be read")
    return tuple(names)


def _files(entries) -> tuple[LabFile, ...]:
    return tuple(
        LabFile(f["id"], (clean_path(f["path"]), *((clean_path(f["alt"]),) if f.get("alt") else ())),
                f.get("description", ""), _labels(f.get("parts", [])))
        for f in entries)


def _part(d: dict) -> Part:
    if not _ID.fullmatch(d["id"]):
        raise RuleError(f"The lab has a part with the id '{d['id']}'. Use lowercase letters, digits and hyphens")
    checks = None
    if d.get("checks"):
        c = d["checks"]
        items = tuple(Check(i["id"], i.get("description", ""), i.get("part", "")) for i in c["items"])
        function, steps = c.get("function") or "", c.get("steps") or ""
        if (not items or len({i.id for i in items}) != len(items) or bool(function) == bool(steps)
                or function and not function.isidentifier()):
            raise RuleError(f"The lab has checks for '{d['id']}' that cannot be run")
        checks = CheckSpec(clean_path(c["src"]), function, items, int(c.get("time_limit", 120)), steps and clean_path(steps))
    return Part(d["id"], d.get("title", d["id"]), _files(d["files"]), checks, _labels(d.get("labels", [])))


def read_parts(entries: list[dict]) -> tuple[Part, ...]:
    """The parts of a lab. Each entry has id, title, labels, files and checks, as the portal names them."""
    try:
        parts = tuple(map(_part, entries))
    except (KeyError, TypeError, AttributeError, ValueError) as e:
        if isinstance(e, RuleError):
            raise
        raise RuleError(f"The lab's list of files cannot be read ({e!r})") from e
    check_parts(parts)
    return parts


def check_parts(parts: tuple[Part, ...]) -> None:
    """Raise a RuleError for parts that would get in each other's way."""
    if len({p.id for p in parts}) != len(parts):
        raise RuleError("Two parts of the lab have the same id")
    # One run of the build file fills in the record of each question.
    stepped = [part.checks for part in parts if part.checks and part.checks.steps]
    if len({c.sources for c in stepped}) > 1:
        raise RuleError("The lab's questions name different build files, or different checks files. A lab in steps has one of each")
    seen: set[str] = set()
    for item in (i for c in stepped for i in c.items):
        if item.id in seen:
            raise RuleError(f"The check '{item.id}' is in two questions of the lab. In a lab in steps, each has its own name")
        seen.add(item.id)
    owner: dict[str, str] = {}
    for part in parts:
        results = {p for f in part.files for p in f.paths if is_result(p)} | ({part.record} if part.checks else set())
        if part.checks and any(part.record in f.paths for f in part.files):
            raise RuleError(f"{part.record} is where the checks of '{part.id}' are saved, so it cannot be listed as a file")
        for path in results:
            # Each part is run and copied by itself, so a shared file would always be out of date for one.
            if path in owner:
                raise RuleError(f"{path} belongs to two parts, '{owner[path]}' and '{part.id}'")
            owner[path] = part.id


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
