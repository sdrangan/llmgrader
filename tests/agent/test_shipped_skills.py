"""The shipped agent skills (``llmgrader/agent/skills``) against the code and
docs they describe.

A skill names commands, flags, guide pages and sections, and its own phase
files. All of those go stale when the code or the docs change, and nothing
else would notice: the agent would just run a flag that no longer exists, or
open a section that was renamed. So every one of them is checked here. This
is the free half of the skill tests. The other half, whether an agent does
something reasonable with the skill, is a paid blind run
(``evaluation/skill_tests/``).
"""

from __future__ import annotations

import contextlib
import importlib
import io
import re
import tomllib
from functools import lru_cache
from pathlib import Path

import pytest

from llmgrader.agent.install import find_skills, shipped_skills_dir

REPO = Path(__file__).resolve().parents[2]
SKILLS = find_skills(shipped_skills_dir())
SKILL_FILES = sorted(p for d in SKILLS.values() for p in d.rglob("*.md"))
FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _ids(paths):
    return [p.relative_to(shipped_skills_dir()).as_posix() for p in paths]


# ------------------------------------------------------------- front matter

@pytest.mark.parametrize("name", sorted(SKILLS))
def test_front_matter_parses_as_yaml(name):
    """An agent's loader parses the front matter as YAML. A value it can't
    parse loses the skill its description, the text that decides when it
    loads."""
    yaml = pytest.importorskip("yaml")
    m = FRONT.match(_text(SKILLS[name] / "SKILL.md"))
    assert m, f"{name}: no front matter"
    front = yaml.safe_load(m.group(1))
    assert front["name"] == name
    assert len(front["description"]) > 80, "the description is the trigger: say when to use it"
    assert len(front["description"]) <= 1024, "loaders truncate long descriptions"


def test_the_authoring_skill_triggers_on_starting_a_course():
    """The getting-started guide's first prompt is "create a skeleton course":
    the description has to say the skill covers that."""
    desc = FRONT.match(_text(SKILLS["llmgrader-course-authoring"] / "SKILL.md")).group(1).lower()
    for phrase in ("new llm grader course", "skeleton", "homework and solutions"):
        assert phrase in desc, phrase


def test_the_grading_tests_skill_triggers_on_its_guide_prompts():
    desc = FRONT.match(_text(SKILLS["llmgrader-grading-tests"] / "SKILL.md")).group(1).lower()
    for phrase in ("grading tests", "run the tests", "misbehave", "blind", "test submission", "autograder"):
        assert phrase in desc, phrase


# ------------------------------------------------------- links inside skills

@pytest.mark.parametrize("path", SKILL_FILES, ids=_ids(SKILL_FILES))
def test_relative_links_resolve(path):
    """``[course.md](course.md)`` and ``question.md#some-section`` point at a
    file in the skill, and a section that exists in it."""
    for target in re.findall(r"\]\(([^)\s]+)\)", _text(path)):
        if target.startswith(("http://", "https://")):
            continue
        file, _, anchor = target.partition("#")
        dest = (path.parent / file).resolve()
        assert dest.is_file(), f"{path.name} links to {target}"
        if anchor and dest.suffix == ".md":
            assert anchor in _anchors(dest), f"{path.name} links to {target}: no such section"


# ------------------------------------------------------ the docs they cite

def _slug(heading: str) -> str:
    """GitHub's heading id: lowercase, punctuation dropped, spaces to hyphens."""
    heading = re.sub(r"[`*_]", "", heading.strip().lower())
    heading = re.sub(r"[^\w\- ]", "", heading)
    return heading.replace(" ", "-")


@lru_cache(maxsize=None)
def _anchors(path: Path) -> frozenset[str]:
    ids, in_code = set(), False
    for line in _text(path).splitlines():
        if line.startswith("```"):
            in_code = not in_code
        elif not in_code and (m := re.match(r"#{1,6}\s+(.*)", line)):
            ids.add(_slug(m.group(1)))
    return frozenset(ids)


def _doc_refs(text: str) -> list[tuple[str, str]]:
    """Every ``docs/....md#anchor`` a skill file cites, with bare ``page.md#anchor``
    resolved through a ``docs/`` path of the same page cited in the same file."""
    full = re.findall(r"`(docs/[\w/.-]+\.md)(?:#([\w-]+))?`", text)
    by_name = {Path(p).name: p for p, _ in full}
    refs = list(full)
    for name, anchor in re.findall(r"`([\w-]+\.md)#([\w-]+)`", text):
        if name in by_name:
            refs.append((by_name[name], anchor))
        else:
            refs.append((name, anchor))   # reported below as unresolved
    return refs


@pytest.mark.parametrize("path", SKILL_FILES, ids=_ids(SKILL_FILES))
def test_every_cited_guide_page_and_section_exists(path):
    sibling_files = {p.name for p in path.parent.glob("*.md")}
    for page, anchor in _doc_refs(_text(path)):
        if not page.startswith("docs/"):
            assert page in sibling_files, (
                f"{path.name} cites {page}#{anchor}, but no docs/ path for {page} is cited "
                "in the same file to say which page it is")
            continue
        doc = REPO / page
        assert doc.is_file(), f"{path.name} cites {page}"
        if anchor:
            assert anchor in _anchors(doc), f"{path.name} cites {page}#{anchor}: no such section"


# ------------------------------------------------ the commands they run

def _scripts() -> dict[str, str]:
    data = tomllib.loads(_text(REPO / "pyproject.toml"))
    return data["project"]["scripts"]


SCRIPTS = _scripts()
COMMAND = re.compile(r"(?<![\w/.])(" + "|".join(map(re.escape, sorted(SCRIPTS, key=len, reverse=True))) + r")\b(?!\.)")
# Words in skills that look like a command but name a file or a concept.
NOT_COMMANDS = re.compile(r"\b(llmgrader_config|llmgrader_mcp_config|llmgrader_materials)\b")


def _invocations(text: str) -> list[tuple[str, str]]:
    """(command, the rest of its line) for each command a skill names, in a
    code span or a code block. The rest stops at a closing backtick."""
    out = []
    for m in COMMAND.finditer(text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        in_span = m.start() > 0 and text[m.start() - 1] == "`"
        starts_code_line = not text[line_start:m.start()].strip()
        if not (in_span or starts_code_line):
            continue   # prose: "the llmgrader_exam pipeline"
        rest = text[m.end():].split("\n", 1)[0].split("`", 1)[0]
        out.append((m.group(1), rest))
    return out


@lru_cache(maxsize=None)
def _help(command: str, sub: str | None = None) -> str:
    module, _, func = SCRIPTS[command].partition(":")
    main = getattr(importlib.import_module(module), func)
    argv = ([sub] if sub else []) + ["--help"]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        with pytest.raises(SystemExit):
            # Some mains read sys.argv rather than taking argv.
            import sys
            saved = sys.argv
            sys.argv = [command, *argv]
            try:
                main(argv) if _takes_argv(main) else main()
            finally:
                sys.argv = saved
    return buf.getvalue()


def _takes_argv(func) -> bool:
    import inspect
    return bool(inspect.signature(func).parameters)


@pytest.mark.parametrize("path", SKILL_FILES, ids=_ids(SKILL_FILES))
def test_every_command_and_flag_a_skill_names_exists(path):
    text = NOT_COMMANDS.sub("", _text(path))
    for command, rest in _invocations(text):
        sub = None
        if command in ("llmgrader_exam", "llmgrader_test"):
            m = re.match(r"\s+([a-z]+)\b", rest)
            if m:
                sub = m.group(1)
                choices = re.search(r"\{([\w,]+)\}", _help(command)).group(1).split(",")
                assert sub in choices, f"{path.name}: {command} has no subcommand {sub}"
        help_text = _help(command, sub)
        for flag in re.findall(r"(?<![\w-])(--[a-z][\w-]*)", rest):
            assert flag in help_text, f"{path.name}: `{command}{' ' + sub if sub else ''}` has no {flag}"


def test_the_flag_check_would_catch_a_made_up_flag():
    assert "--init" in _help("llmgrader_agent_setup")
    assert "--no-such-flag" not in _help("llmgrader_agent_setup")
    # Each subcommand is checked against its own help, not its parent's.
    assert "--max-calls" in _help("llmgrader_test", "run")
    assert "--max-calls" not in _help("llmgrader_test", "check")
    assert _invocations("run `llmgrader_validate --strict` then") == [("llmgrader_validate", " --strict")]


# ------------------------------------------------------------ the examples

EXAMPLES = sorted((shipped_skills_dir() / "llmgrader-course-authoring/examples").glob("*.xml"))


@pytest.mark.parametrize("path", EXAMPLES, ids=[p.name for p in EXAMPLES])
def test_every_example_validates(path):
    from llmgrader.services.authoring_check import check_unit
    errors = [e for e in check_unit(path).errors if "image '" not in e]     # an example has no course around it
    assert not errors, errors


def test_the_examples_cover_the_response_types_and_the_sources():
    from xml.etree import ElementTree as ET
    from llmgrader.services.lab_documents import read_submission
    from llmgrader.services.lab_rules import SOURCES
    questions = [q for p in EXAMPLES for q in ET.parse(p).getroot().findall("question")]
    files = [read_submission(q)["sources"] for q in questions if q.find("submission") is not None]
    assert set(SOURCES) in map(set, files) and len(files) >= 3
    assert any(q.findtext("tool") == "web_search" for q in questions)
    assert any(q.find("submission") is None and q.find("tool") is None for q in questions)
