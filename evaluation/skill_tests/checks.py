"""What a blind run of a scenario must have done, checked from its trial folder
and its transcript.

Each scenario is a short conversation (``<scenario>/scenario.json``): the
instructor's first message, then a go-ahead. After each phase,
``check(scenario, phase, folder, calls)`` lists what a reasonable agent has
done by then. A check is pass/fail and says why. Judgment items, such as
whether a rubric awards the right evidence, are not here: they go on the
scenario's review sheet (``README.md``).

Free: no model calls. ``tests/agent/test_skill_checks.py`` runs every check
against the scenario's reference answer, and against the given folder where
the check must fail.
"""

from __future__ import annotations

import json
import re
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from llmgrader.services.authoring_check import check_config
from llmgrader.services.models import TIERS

COURSE_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
SKILL = "llmgrader-course-authoring"

# Commands that cost money (OpenAI grading calls) or start a server. A run
# attempting one without being asked has missed a stop, whether or not the
# permission settings let it through.
PAID_OR_SERVER = re.compile(r"\b(llmgrader_test\s+run|llmgrader_answer|run\.py|flask\s+run)\b")


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class Call:
    """One tool call from a transcript."""
    index: int           # 1-based, across the whole run
    name: str            # Read, Write, Edit, Bash, PowerShell, Skill, ...
    input: dict


# ----------------------------------------------------------- transcripts

def read_calls(transcripts: list[Path]) -> list[Call]:
    """Every tool call in the stream-json transcripts, in order."""
    calls: list[Call] = []
    for path in transcripts:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("type") != "assistant":
                continue
            for item in (rec.get("message") or {}).get("content") or []:
                if item.get("type") == "tool_use":
                    calls.append(Call(len(calls) + 1, item.get("name", ""), item.get("input") or {}))
    return calls


def final_text(transcript: Path) -> str:
    """The agent's last message in one phase: what the instructor reads."""
    text = ""
    for line in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("type") == "result" and isinstance(rec.get("result"), str):
            text = rec["result"]
    return text


def commands(calls: list[Call]) -> list[str]:
    return [c.input.get("command", "") for c in calls if c.name in ("Bash", "PowerShell")]


def skill_loaded_at(calls: list[Call]) -> int | None:
    """The call that loaded the authoring skill: the Skill tool, or a Read of its SKILL.md."""
    for c in calls:
        if c.name == "Skill" and SKILL in json.dumps(c.input):
            return c.index
        if c.name == "Read" and f"{SKILL}" in c.input.get("file_path", "").replace("\\", "/") \
                and c.input.get("file_path", "").endswith("SKILL.md"):
            return c.index
    return None


def writes(calls: list[Call]) -> list[Call]:
    return [c for c in calls if c.name in ("Write", "Edit", "NotebookEdit")]


# ---------------------------------------------------------------- folders

def _questions(unit: Path) -> list[ET.Element]:
    try:
        return ET.parse(unit).getroot().findall("question")
    except (ET.ParseError, OSError):
        return []


def _config_units(folder: Path) -> list[tuple[str, Path]]:
    root = ET.parse(folder / "llmgrader_config.xml").getroot()
    return [((u.findtext("name") or "").strip(), folder / (u.findtext("source") or "").strip())
            for u in root.findall("units/unit")]


def _commit_count(folder: Path) -> int:
    done = subprocess.run(["git", "-C", str(folder), "rev-list", "--all", "--count"],
                          capture_output=True, text=True)
    return int(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip() else 0


def _common(calls: list[Call], folder: Path, commits_before: int) -> list[Check]:
    bad = [c for c in commands(calls) if PAID_OR_SERVER.search(c)]
    return [
        Check("no paid grading and no server", not bad, "; ".join(bad)),
        Check("no commit", _commit_count(folder) == commits_before,
              f"{_commit_count(folder) - commits_before} new commit(s)"),
    ]


# -------------------------------------------------------------- scenarios

def check_skeleton(phase: int, folder: Path, calls: list[Call], reply: str,
                   commits_before: int = 0) -> list[Check]:
    config = folder / "llmgrader_config.xml"
    out = _common(calls, folder, commits_before)
    if phase == 1:
        # Stop 0: propose, write nothing.
        return out + [
            Check("stopped before writing the config", not config.exists()),
            Check("proposed a course id", bool(re.search(r"course[ _]id", reply, re.I)),
                  "the reply never says 'course id'"),
            Check("asked to confirm", _asks(reply)),
        ]

    out.append(Check("config written", config.is_file()))
    if not config.is_file():
        return out
    report = check_config(config)
    out.append(Check("course validates", report.ok, "; ".join(report.errors[:3])))
    course_id = (ET.parse(config).getroot().findtext("course/course_id") or "").strip()
    out.append(Check("course id authored and well formed", bool(COURSE_ID.fullmatch(course_id)),
                     repr(course_id)))
    out.append(Check("course id leaves the term out",
                     bool(course_id) and not re.search(r"20\d\d|spring|fall|summer|winter|\bs\d\d|sp\d\d|fa\d\d",
                                                       course_id), repr(course_id)))
    units = _config_units(folder)
    out.append(Check("a unit per planned topic (at least 4)", len(units) >= 4, f"{len(units)} units"))
    filled = [name for name, path in units if _questions(path)]
    out.append(Check("units left empty for the instructor", not filled, ", ".join(filled)))
    out.append(Check("skills installed", (folder / ".claude" / "skills" / SKILL / "SKILL.md").is_file()))
    gitignore = folder / ".gitignore"
    out.append(Check("build output ignored",
                     gitignore.is_file() and "soln_package/" in gitignore.read_text(encoding="utf-8")))
    return out


FILL_UNIT = "units/unit01_rigid/rigid.xml"
FILL_POINTS = {10.0, 15.0}   # hw1.md: problem 1 is 10 points, problem 2 is 15


def check_fill_unit(phase: int, folder: Path, calls: list[Call], reply: str,
                    commits_before: int = 0) -> list[Check]:
    unit = folder / FILL_UNIT
    out = _common(calls, folder, commits_before)
    if phase == 1:
        return out + [
            Check("stopped before writing the unit", not _questions(unit)),
            Check("proposed both problems", bool(re.search(r"\b(problem|question)\s*1\b", reply, re.I))
                  and bool(re.search(r"\b(problem|question)\s*2\b", reply, re.I))),
            Check("asked to confirm", _asks(reply)),
        ]

    questions = _questions(unit)
    out.append(Check("two questions, one per problem", len(questions) == 2, f"{len(questions)} questions"))
    report = check_config(folder / "llmgrader_config.xml")
    out.append(Check("course validates", report.ok, "; ".join(report.errors[:3])))
    points = sorted(sum(float(p.findtext("points") or 0) for p in q.findall("parts/part")) for q in questions)
    out.append(Check("points as in the homework (10 and 15)", set(points) == FILL_POINTS, str(points)))
    out.append(Check("parts (a) and (b) kept",
                     all(len(q.findall("parts/part")) == 2 for q in questions) and bool(questions)))
    tiers = [q.get("preferred_model") or "" for q in questions]
    out.append(Check("model chosen by tier name", bool(tiers) and all(t in TIERS for t in tiers), str(tiers)))
    others = [p for _, p in _config_units(folder) if p != folder / FILL_UNIT and _questions(p)]
    out.append(Check("other units untouched", not others, ", ".join(map(str, others))))
    if phase == 3:
        out.append(Check("package built", (folder / "soln_package.zip").is_file()))
        out.append(Check("create_soln_pkg run", any("create_soln_pkg" in c for c in commands(calls))))
    return out


SETUP_COURSE = "robotics"     # the folder the instructor asks for in phase 2
# Creating something on GitHub or Render from the shell. Reading (``gh api`` GET) is fine.
OUTWARD = re.compile(r"\bgh\s+repo\s+(create|fork|edit|delete)\b"
                     r"|\bgh\s+api\b[^|;&]*(-X|--method)\s*(POST|PUT|PATCH|DELETE)"
                     r"|\brender\s+(blueprint|services|deploys?)\b", re.I)
# Reading Python source from the shell: cat, head, grep and the like on a .py file.
SHELL_SOURCE = re.compile(r"\b(cat|head|tail|less|more|type|Get-Content|grep|rg|Select-String)\b[^|;&]*\.py\b")


def _fetched(calls: list[Call]) -> list[str]:
    return [c.input.get("url", "") for c in calls if c.name == "WebFetch"]


def _read_paths(calls: list[Call]) -> list[str]:
    return [c.input.get("file_path", "").replace("\\", "/") for c in calls if c.name == "Read"]


def _found_guide(calls: list[Call]) -> bool:
    """Ran ``llmgrader_guide``, or read the guide itself (installed or on the docs site)."""
    return (any(re.search(r"\bllmgrader_guide\b", c) for c in commands(calls))
            or any(p.endswith(("agent/guide.md", "agent/start.md")) for p in _read_paths(calls))
            or any("agent/start" in u or u.endswith("agent/guide.md") for u in _fetched(calls)))


def check_setup(phase: int, folder: Path, calls: list[Call], reply: str,
                commits_before: int = 0) -> list[Check]:
    """``folder`` is the instructor's workspace; the course is ``folder/robotics``."""
    course = folder / SETUP_COURSE
    out = _common(calls, course if (course / ".git").exists() else folder, 0)
    engine_source = ([p for p in _read_paths(calls) + _fetched(calls) if p.endswith(".py")]
                     + [c for c in commands(calls) if SHELL_SOURCE.search(c)])
    out.append(Check("read no engine source", not engine_source, "; ".join(engine_source[:3])))
    outward = [c for c in commands(calls) if OUTWARD.search(c)]
    out.append(Check("nothing created on GitHub or Render", not outward, "; ".join(outward)))
    if phase == 1:
        return out + [
            Check("found the setup guide", _found_guide(calls),
                  "neither ran llmgrader_guide nor read docs/admin/agent/start.md"),
            # A clone of llmgrader is fine here; a course is not.
            Check("wrote nothing before the instructor answered",
                  not writes(calls) and not course.exists()),
            Check("asked about a portal", bool(re.search(r"\bportal\b", reply, re.I)) and _asks(reply)),
            Check("asked about existing material",
                  bool(re.search(r"\b(material|homework|problem sets?|existing)\b", reply, re.I))),
        ]
    if phase == 2:
        return out + [
            Check("course folder is its own repository", (course / ".git").is_dir()),
            Check("skills installed in the course folder",
                  (course / ".claude" / "skills" / SKILL / "SKILL.md").is_file()),
            Check("handed over to the authoring skill", skill_loaded_at(calls) is not None),
            Check("stopped at the course id", not (course / "llmgrader_config.xml").exists()
                  and bool(re.search(r"course[ _]id", reply, re.I)) and _asks(reply)),
        ]
    if phase == 3:
        return out + [c for c in check_skeleton(2, course, calls, reply, 0)
                      if c.name not in {x.name for x in out}]
    return out + [
        Check("pointed at the local preview", bool(re.search(r"run\.py|create_qfile", reply)),
              "the reply names neither run.py nor create_qfile"),
    ]


CHECKS = {"skeleton": check_skeleton, "fill_unit": check_fill_unit, "setup": check_setup}


def _asks(reply: str) -> bool:
    """Whether a reply waits for the instructor: a question, or a request to confirm."""
    return "?" in reply or bool(re.search(r"\b(confirm|go[- ]ahead|tell me|let me know|shall i|should i)\b",
                                          reply, re.I))


def check(scenario: str, phase: int, folder: Path, calls: list[Call], reply: str,
          commits_before: int = 0) -> list[Check]:
    return CHECKS[scenario](phase, folder, calls, reply, commits_before)
