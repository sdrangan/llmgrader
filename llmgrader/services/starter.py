"""The starter repository that students copy, to do a course in their own files (plans/student_starter.md).

A student's copy never gets a later change, so nothing in it may go out of date: it says which course it is, and
brings the students' skill. The questions come from the course repository and the portal.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

GUIDE = "https://sdrangan.github.io/llmgrader/docs/student/claude.html"
NEEDS = (0, 11, 1)
#: The instructor's once they are there: a course adds its own rules on AI, for example.
OWN = ("README.md", "AGENTS.md", "CLAUDE.md", ".vscode/launch.json", ".vscode/extensions.json")

#: What Claude may do without asking. None of it costs money, or replaces the student's work.
FREE = ["units", "units *", "start *", "check *", "grade * --dry-run", "copy_grades *", "submit *", "set_key"]
#: Of those, what to ask about after all.
ASK = ["copy_grades *--yes*", "submit *--yes*"]
#: The one form of each command that the skill uses: in the cloud, on Windows, and on Mac and Linux.
PLACES = {"Bash": ("", "../.venv/Scripts/", "../.venv/bin/"), "PowerShell": ("", "../.venv/Scripts/")}
#: A lab in steps. `check` runs the same code. No other use of Python is allowed.
LAB = "python labs/*/lab_build.py"

GITIGNORE = """\
# Python
__pycache__/
*.py[cod]
.venv/
.ipynb_checkpoints/

# Never put a key in this repository. Save it with: llmgrader_work set_key
.env

.claude/settings.local.json
.DS_Store
"""


class StarterError(Exception):
    """The starter cannot be made. Nothing has been written."""


@dataclass(frozen=True)
class Course:
    id: str
    name: str
    portal: str
    repo: str           # https://github.com/owner/name
    connector: bool     # whether the course has a course MCP

    @property
    def folder(self) -> str:
        return self.repo.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class File:
    path: str
    data: bytes
    status: str         # new | changed | unchanged | yours


@dataclass
class Plan:
    target: Path
    files: list[File] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def stale(self) -> list[File]:
        return [f for f in self.files if f.status in ("new", "changed")]


def read_course(config: Path, repo: str, connector: bool) -> Course:
    """The course that ``llmgrader_config.xml`` describes, with the address of its public repository."""
    try:
        root = ET.parse(config).getroot()
    except (OSError, ET.ParseError) as exc:
        raise StarterError(f"{config} cannot be read: {exc}") from exc
    found = {tag: " ".join((root.findtext(f"course/{tag}") or "").split()) for tag in ("course_id", "name", "portal")}
    missing = [f"<{tag}>" for tag, text in found.items() if not text]
    if missing:
        raise StarterError(f"{config.name} needs {' and '.join(missing)} in <course>.")
    portal = found["portal"].rstrip("/")
    if not re.fullmatch(r"https://[^\s/]+(/\S*)?", portal):
        raise StarterError(f"<portal> has to be an https:// address, and not '{portal}'.")
    repo = repo.rstrip("/").removesuffix(".git")
    if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+", repo):
        raise StarterError("Where is the course's public repository on GitHub? Name it in the <code repo=...> of the MCP config, or "
                           "pass --repo https://github.com/you/course.")
    return Course(found["course_id"], found["name"], portal, repo, connector)


def tool_files() -> dict[str, bytes]:
    """The students' skill and the settings for VS Code's debugger, which ship in their tool."""
    try:
        from llmgrader_lab import __version__, skill, vscode
    except ImportError:
        __version__ = "0"
    if tuple(map(int, re.findall(r"\d+", __version__)[:3])) < NEEDS:
        raise StarterError("The students' skill comes from their tool. Install it first: pip install --upgrade "
                           f"\"llmgrader-lab>={'.'.join(map(str, NEEDS))}\"")
    return {**skill.files(), **vscode.files()}


CLAUDE_MD = "@AGENTS.md\n"      # so that every agent reads the same file


def agents_md(c: Course) -> str:
    connector = (f"- **Course connector:** `{c.id}`. It is set up for Claude Code, GitHub Copilot and Codex. It has the course's materials, and the grading prompt for a "
                 "practice estimate.\n") if c.connector else ""
    return f"""\
# {c.name}: a student's work

A student answers this course's questions, labs and projects in this repository, their **work repo**, and the course portal grades them.

- **Course repo:** {c.repo}. Keep a clone of it beside this folder, in `../{c.folder}`. Read it, and never change it.
- **Course portal:** {c.portal}/c/{c.id}
{connector}- **Python packages:** if the course lists any, they are in `../{c.folder}/requirements.txt`. The skill says which Python to install them in.

**Use the skill `llmgrader-work`** for everything here: starting a unit, helping with a question, grading and submitting. It says
how to get the course repo and the command `llmgrader_work`. If you don't load skills, read `.agents/skills/llmgrader-work/SKILL.md`.

This repository has the student's answers and grades, so it has to be private.
"""


def readme(c: Course) -> str:
    return f"""\
# {c.name}: your work

Start here to do the course's questions and labs in your own files, with an AI agent or with any editor. The portal grades them, as it
does on [its page]({c.portal}/c/{c.id}).

## 1. Make your work repo

1. Select **Use this template → Create a new repository**, at the top of this page on GitHub.
2. Name it `{c.folder}-work`, and choose **Private**. Your answers will be in it. This copy is your **work repo**.

**Don't fork it.** A fork of a public repository can't be private. Without a GitHub account, select **Code → Download ZIP** instead,
and work in that folder.

## 2. Open it in your agent

- **On your computer:** clone your copy into a folder for this course, and open the copy's folder in VS Code with Claude Code, GitHub Copilot or Codex.
- **In the cloud:** open [claude.ai/code](https://claude.ai/code), and choose your copy.

Then say, for example:

> I would like to start the unit 1 problems.

> Which is the first required problem?

> Before we grade it, what do you think of my answer?

> OK, grade it.

> We are done. Make the submission.

You need your own API key from OpenAI or Anthropic for the grades, also if you pay for ChatGPT, Claude or Copilot. The agent asks for it when it is needed. **Never paste a key into the
chat.** The [guide]({GUIDE}) has the details, and how to do the same without an agent.

**Follow the course's rules on using AI.** The course's materials are in [{c.folder}]({c.repo}).
"""


def settings(c: Course) -> str:
    """What Claude Code asks about. Of the connector's tools, none changes anything or costs money."""
    def rules(commands: list[str], lab: list[str]) -> list[str]:
        return [f"{shell}({at}{command})" for shell, places in PLACES.items() for at in places
                for command in [*(f"llmgrader_work {x}" for x in commands), *lab]]
    allow = rules(FREE, [LAB, f"{LAB} *"]) + ([f"mcp__{c.id}"] if c.connector else [])
    return json.dumps({"permissions": {"allow": allow, "ask": rules(ASK, [f"{LAB} *--grade*"]),
                                       "deny": ["Read(~/.llmgrader/**)"]}}, indent=2) + "\n"


def connectors(c: Course) -> dict[str, str]:
    """The course connector, in the file and the form that each agent reads: Claude Code, Copilot in VS Code, and Codex."""
    url = f"{c.portal}/mcp"
    server = {c.id: {"type": "http", "url": url}}
    return {".mcp.json": json.dumps({"mcpServers": server}, indent=2) + "\n",
            ".vscode/mcp.json": json.dumps({"servers": server}, indent=2) + "\n",
            ".codex/config.toml": f"[mcp_servers.{json.dumps(c.id)}]\nurl = {json.dumps(url)}\n"}


def make_plan(course: Course, target: Path) -> Plan:
    """What the starter in *target* should have. Writes nothing."""
    target = target.resolve()
    if not target.is_dir():
        raise StarterError(f"{target} is not a folder. Create the repository on GitHub, and clone it there first.")
    if any((target / name).exists() for name in ("llmgrader_config.xml", "llmgrader_mcp_config.xml", "units")):
        raise StarterError(f"{target} looks like a course repository. The starter is a repository of its own.")
    wanted = {"README.md": readme(course), "AGENTS.md": agents_md(course), "CLAUDE.md": CLAUDE_MD, ".gitignore": GITIGNORE,
              ".claude/settings.json": settings(course)}
    if course.connector:
        wanted |= connectors(course)
    files = {**{path: text.encode("utf-8") for path, text in wanted.items()},
             **tool_files()}
    plan = Plan(target)
    for path, data in files.items():
        at = target / path
        there = at.read_bytes().replace(b"\r\n", b"\n") if at.is_file() else None
        # GitHub makes a README with the repository's name, and nothing else in it.
        stub = path == "README.md" and there is not None and len(there.split(b"\n\n")) <= 2 and len(there) < 300
        status = ("new" if there is None else "unchanged" if there == data
                  else "yours" if path in OWN and not stub else "changed")
        plan.files.append(File(path, data, status))
        if status == "yours":
            text = there.decode("utf-8", "replace")
            if path == "CLAUDE.md":
                if "@AGENTS.md" not in text:
                    plan.notes.append("CLAUDE.md is left alone, but only Claude is sure to read it. Move what is yours in it, such as your rules on AI, to "
                                      "AGENTS.md, and leave only the line @AGENTS.md in it.")
                continue
            if path.startswith(".vscode/"):
                continue
            old = [fact for fact in (course.repo, urlsplit(course.portal).netloc) if fact not in text]
            if old:
                plan.notes.append(f"{path} was edited, so it is left alone, but it does not have {' and '.join(old)}.")
    return plan


def write_plan(plan: Plan) -> None:
    for f in plan.stale:
        at = plan.target / f.path
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_bytes(f.data)
