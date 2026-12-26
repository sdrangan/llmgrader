"""``llmgrader_agent_setup --init``: the parts of a course repository that are
the same in every course.

The skills are installed by ``install.py``. This module adds the rest that
needs no judgment: ``.gitignore`` lines for the build output, and the
permissions that let an agent run the free commands without a prompt. The
course itself -- its name, its id, its units -- is the authoring skill's
``course.md`` phase, because the id is permanent and the instructor chooses
it.

Re-running changes nothing. Existing files are merged into, never replaced,
and a ``settings.json`` that does not parse is refused before anything is
written.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

# Build output: rebuilt on every create_soln_pkg, never committed.
# create_qfile --soln writes <unit>_soln.html (and .pdf) beside the unit: a
# page of solutions that must never be committed to a repository by accident.
GITIGNORE_LINES = [
    "soln_package/", "soln_package.zip",
    "*_soln.html", "*_soln.pdf", "*_soln_duplex.pdf",
    "local_data/",   # llmgrader_test's reports
]

# Commands that are free and only read or report. The ones that cost money
# (llmgrader_test run, llmgrader_answer, llmgrader_exam grade and split,
# without --dry-run) stay off, so the permission prompt is a second check
# behind the skills' stops. A --dry-run rule matches only with --dry-run last.
FREE_COMMANDS = [
    "llmgrader_validate *",
    "llmgrader_validate",
    "llmgrader_test check *",
    "llmgrader_test run * --dry-run",
    "llmgrader_answer * --dry-run",
    "llmgrader_agent_setup --list",
    "create_qfile *",
    "llmgrader_exam status *",
    "llmgrader_exam review *",
    "llmgrader_exam card *",
    "llmgrader_exam tally *",
    "llmgrader_exam split * --dry-run",
    "llmgrader_exam grade * --dry-run",
]

# On Windows an agent may run a command through either shell, and a rule for
# one does not cover the other.
SHELLS = ["Bash", "PowerShell"]


def allow_rules() -> list[str]:
    return [f"{shell}({cmd})" for shell in SHELLS for cmd in FREE_COMMANDS]


class InitError(RuntimeError):
    pass


@dataclass
class InitResult:
    files: dict[str, str] = field(default_factory=dict)   # relative path -> created|updated|unchanged


def _merge_gitignore(path: Path) -> str:
    existing = path.read_text(encoding="utf-8") if path.is_file() else None
    lines = (existing or "").splitlines()
    missing = [line for line in GITIGNORE_LINES if line not in (s.strip() for s in lines)]
    if not missing:
        return "unchanged"
    text = existing or ""
    if text and not text.endswith("\n"):
        text += "\n"
    text += "".join(f"{line}\n" for line in missing)
    path.write_text(text, encoding="utf-8")
    return "created" if existing is None else "updated"


def _read_settings(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise InitError(f"{path} is not valid JSON ({exc}); fix it and run again. Nothing was changed.")
    if not isinstance(data, dict):
        raise InitError(f"{path} is not a JSON object; fix it and run again. Nothing was changed.")
    return data


def _merge_settings(path: Path, existing: dict | None) -> str:
    data = dict(existing or {})
    permissions = data.setdefault("permissions", {})
    allow = permissions.setdefault("allow", [])
    missing = [rule for rule in allow_rules() if rule not in allow]
    if not missing:
        return "unchanged"
    allow.extend(missing)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return "created" if existing is None else "updated"


def check_init(root: Path) -> None:
    """Raise ``InitError`` if ``init_course(root)`` would refuse. Writes nothing,
    so the caller can check before installing the skills too."""
    _read_settings(root / ".claude" / "settings.json")


def init_course(root: Path) -> InitResult:
    """Add the course-independent files to the repository at ``root``.

    Raises ``InitError`` before writing anything if an existing file cannot
    be merged into.
    """
    settings_path = root / ".claude" / "settings.json"
    settings = _read_settings(settings_path)   # refuse first: all or nothing

    result = InitResult()
    result.files[".gitignore"] = _merge_gitignore(root / ".gitignore")
    result.files[".claude/settings.json"] = _merge_settings(settings_path, settings)
    return result
