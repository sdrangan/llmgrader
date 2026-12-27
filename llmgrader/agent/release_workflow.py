"""The GitHub workflow that releases a course (``plans/portal_repo.md``, 5.0).

``llmgrader_agent_setup --init --release-workflow`` writes it, and only when
asked: once it is there, a push to ``portal`` reaches students.
"""

from __future__ import annotations

import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath, PureWindowsPath

from llmgrader.agent.install import llmgrader_version

WORKFLOW_PATH = ".github/workflows/release-to-portal.yml"
TEMPLATE = Path(__file__).resolve().parent / "workflows" / "release-to-portal.yml"

_CHECKOUT = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1  # v7.0.1"
_GITHUB = re.compile(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                     r"([A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+?)(?:\.git)?/?")
# The first release with llmgrader_upload.
_FIRST_VERSION = (0, 4, 0)
_PLAIN = re.compile(r"[A-Za-z0-9_.\-]+")


def _git(cwd: Path, *args: str) -> str:
    try:
        done = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    except OSError:
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def github_repo(address: str) -> str | None:
    match = _GITHUB.fullmatch(address.strip())
    return match.group(1) if match else None


def is_repo_root(root: Path) -> bool:
    top = _git(root, "rev-parse", "--show-toplevel")
    return bool(top) and Path(top).resolve() == root.resolve()


def beside(root: Path) -> tuple[dict[str, tuple[str, str | None]], list[str]]:
    """The repositories the build reads next to this one, from
    ``llmgrader_mcp_config.xml``: ``({folder: (owner/name, branch)}, notes)``.
    A root that cannot be worked out is a note for the instructor."""
    config = root / "llmgrader_mcp_config.xml"
    repos: dict[str, tuple[str, str | None]] = {}
    notes: list[str] = []
    if not config.is_file():
        return repos, notes
    try:
        tree = ET.parse(config).getroot()
    except ET.ParseError as exc:
        return repos, [f"{config.name} is not valid XML ({exc}), so no other repository was added."]
    code = tree.find("code")
    for elem in tree.findall("roots/root"):
        path = (elem.get("path") or "").replace("\\", "/")
        # C:/slides is a relative path to Linux, but never a folder of this repo.
        inside = (root / path).resolve().is_relative_to(root.resolve())
        if inside and not PureWindowsPath(path).drive:
            continue
        parts = PurePosixPath(path).parts
        if len(parts) < 2 or parts[0] != ".." or not all(_PLAIN.fullmatch(p) for p in parts[1:]) \
                or ".." in parts[1:]:
            notes.append(f"<root path=\"{path}\"> is not a folder beside this repository, so the "
                         "workflow does not check it out and the build there will fail.")
            continue
        folder, branch = parts[1], None
        if code is not None and code.get("root") == elem.get("id"):
            repo, branch = github_repo(code.get("repo") or ""), code.get("branch") or "main"
        else:
            repo = github_repo(_git(root / ".." / folder, "remote", "get-url", "origin"))
        if branch and not re.fullmatch(r"[A-Za-z0-9_./\-]+", branch):
            repo = None
        if repo is None:
            notes.append(f"Could not tell which GitHub repository ../{folder} is, so the workflow "
                         "does not check it out. Add a checkout step for it.")
        else:
            repos.setdefault(folder, (repo, branch))
            if code is None or code.get("root") != elem.get("id"):
                notes.append(f"The workflow checks out {repo} beside this repository. That works "
                             "only if it is public.")
    return repos, notes


def pinned_version() -> str:
    """The installed version, for the workflow to install.  Raises ``ValueError``
    when it has no ``llmgrader_upload``: an editable install keeps the version
    it was made with, whatever the checkout holds now."""
    version = llmgrader_version()
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
    if not match or tuple(map(int, match.groups())) < _FIRST_VERSION:
        raise ValueError(
            f"This llmgrader is installed as version {version}, and the workflow needs 0.4.0 or "
            "later. Install a newer release (from a checkout: pip install -e . again).")
    return version


def render(root: Path) -> tuple[str, list[str]]:
    repos, notes = beside(root)
    course_dir = root.resolve().name
    if not _PLAIN.fullmatch(course_dir) or course_dir in repos:
        course_dir = "solutions" if "solutions" not in repos else "course-solutions"
    steps = ""
    for folder, (repo, branch) in repos.items():
        steps += (f"\n      - name: Check out {repo} beside it\n"
                  f"        uses: {_CHECKOUT}\n"
                  "        with:\n"
                  f"          repository: {repo}\n"
                  + (f"          ref: \"{branch}\"\n" if branch else "")
                  + f"          path: \"{folder}\"\n"
                  "          persist-credentials: false\n")
    text = TEMPLATE.read_text(encoding="utf-8")
    text = (text.replace("@@COURSE_DIR@@", course_dir).replace("@@VERSION@@", pinned_version())
            .replace("@@BESIDE@@\n", steps + "\n"))
    return text, notes
