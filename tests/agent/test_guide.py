"""The agent's entry point: ``llmgrader_guide``, its docs copy, and the two
places an agent that starts from the repository reads first (plans/portal_repo.md,
3.1-3.3).

The guide names commands, flags and guide pages the way a skill does, so it
gets the same checks as the shipped skills.
"""

from __future__ import annotations

import contextlib
import io
import re
from pathlib import Path

import pytest

from llmgrader.scripts import llmgrader_guide
from test_shipped_skills import _anchors, _doc_refs, _help, _invocations, NOT_COMMANDS

REPO = Path(__file__).resolve().parents[2]
GUIDE = REPO / "llmgrader" / "agent" / "guide.md"
DOCS_COPY = REPO / "docs" / "admin" / "agent" / "start.md"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _run(*argv: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert llmgrader_guide.main(list(argv)) == 0
    return buf.getvalue()


def test_the_command_prints_the_installed_guide():
    assert _run() == _text(GUIDE)
    assert Path(_run("--path").strip()) == GUIDE.resolve()


def test_the_docs_page_is_the_same_text():
    """docs/admin/agent/start.md is the guide for the docs site: the same
    text after its front matter and the generated-from comment."""
    page = _text(DOCS_COPY)
    assert "llmgrader/agent/guide.md" in page.split("# ", 1)[0], "say where it is generated from"
    assert page[page.index("# Setting up"):] == _text(GUIDE)


def test_every_cited_guide_page_and_section_exists():
    for page, anchor in _doc_refs(_text(GUIDE)):
        doc = REPO / page
        assert doc.is_file(), f"the guide cites {page}"
        if anchor:
            assert anchor in _anchors(doc), f"the guide cites {page}#{anchor}: no such section"


def test_every_command_and_flag_the_guide_names_exists():
    named = set()
    for command, rest in _invocations(NOT_COMMANDS.sub("", _text(GUIDE))):
        named.add(command)
        help_text = _help(command)
        for flag in re.findall(r"(?<![\w-])(--[a-z][\w-]*)", rest):
            assert flag in help_text, f"the guide: `{command}` has no {flag}"
    assert {"llmgrader_agent_setup", "llmgrader_validate", "create_soln_pkg"} <= named


def test_the_guide_hands_the_course_to_the_authoring_skill():
    text = _text(GUIDE)
    skill = REPO / "llmgrader" / "agent" / "skills" / "llmgrader-course-authoring" / "SKILL.md"
    assert skill.is_file()
    assert ".claude/skills/llmgrader-course-authoring/SKILL.md" in text
    assert "llmgrader-portal-template" in text


@pytest.mark.parametrize("name", ["README.md", "CLAUDE.md"])
def test_the_repository_points_an_agent_at_the_guide(name):
    """An agent sent to github.com/sdrangan/llmgrader reads the README first,
    and one that opens the repo loads CLAUDE.md, which is for developing the
    engine. Both must send an instructor's agent to the guide, near the top."""
    top = _text(REPO / name)[:1500]
    assert "llmgrader_guide" in top, f"{name}: no llmgrader_guide near the top"
    # The raw guide.md link survives a fetch tool that summarizes pages; the docs page may not.
    assert "agent/guide.md" in top or "docs/admin/agent/start" in top, f"{name}: no link to the guide near the top"
