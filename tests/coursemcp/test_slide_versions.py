"""``<slide_question>`` and ``<slide_solution>`` reach a slide and nothing else.

``plans/html_materials.md``, section 8: UnitParser never loads them, so no
student route, MCP tool or prompt can carry either.  Sentinel text in both is
looked for in each of those places; the ordinary question text is the control
that shows the place was really read.
"""

import json

import pytest

from llmgrader.app import create_app

UNIT = """<unit id="u" title="U" version="1.0">
  <question qtag="Q one">
    <question_text><![CDATA[<p>CONTROL-QUESTION</p>]]></question_text>
    <solution><![CDATA[<p>CONTROL-SOLUTION</p>]]></solution>
    <slide_question><![CDATA[<p>SENTINEL-SLIDE-Q</p>]]></slide_question>
    <slide_solution><![CDATA[<p>SENTINEL-SLIDE-S</p>]]></slide_solution>
    <required>false</required>
    <parts><part><part_label>all</part_label><points>4</points></part></parts>
    <rubrics><item id="r" condition_type="positive" action="fail">
      <display_text>D</display_text><condition>C</condition></item></rubrics>
  </question>
</unit>
"""
CONFIG = """<llmgrader>
  <course><course_id>w</course_id><name>W</name><semester>S</semester></course>
  <units><unit><id>u</id><name>Unit U</name>
    <source>u.xml</source><destination>u.xml</destination></unit></units>
</llmgrader>
"""


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setenv("LLMGRADER_SECRET_KEY", "k")
    monkeypatch.setenv("LLMGRADER_MCP_ENABLED", "1")
    monkeypatch.delenv("LLMGRADER_MCP_TOKEN", raising=False)
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "u.xml").write_text(UNIT, encoding="utf-8")
    (pkg / "llmgrader_config.xml").write_text(CONFIG, encoding="utf-8")
    (tmp_path / "scratch").mkdir()
    app = create_app(scratch_dir=str(tmp_path / "scratch"), soln_pkg=str(pkg))
    app.config["TESTING"] = True
    return app


@pytest.mark.parametrize("path", ["/c/w/unit/Unit U", "/c/w/api/question/u/q-one"])
def test_not_in_what_the_portal_serves(app, path):
    body = app.test_client().get(path).get_data(as_text=True)
    assert "CONTROL-QUESTION" in body
    assert "SENTINEL" not in body and "slide_solution" not in body


@pytest.mark.parametrize("tool, control", [
    ("get_question", "CONTROL-QUESTION"), ("get_solution", "CONTROL-SOLUTION"),
    ("get_grading_prompt", "CONTROL-SOLUTION"), ("get_rubric", "display_text"),
    ("list_questions", "Q one")])
def test_not_in_what_the_mcp_serves(app, tool, control):
    arguments = {"course_id": "w", "unit": "Unit U"}
    if tool != "list_questions":
        arguments["qtag"] = "Q one"
    response = app.test_client().post("/mcp", headers={
        "Accept": "application/json, text/event-stream", "Content-Type": "application/json"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
              "params": {"name": tool, "arguments": arguments}})
    body = json.dumps(response.get_json())
    assert control in body, body[:500]
    assert "SENTINEL" not in body


def test_not_in_a_loaded_question(app):
    """So no prompt, admin route or later feature gets them by accident."""
    [entry] = app.registry.courses()
    units = app.registry.grader_for(entry.id).units
    assert "CONTROL-SOLUTION" in repr(units)
    assert "SENTINEL" not in repr(units)
