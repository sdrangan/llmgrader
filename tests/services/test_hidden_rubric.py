"""``<rubrics student="after_grading">``: students get the rubric's labels, points and results with a grade, and
nothing of it before.

Sentinel text stands in every field of the rubric, and is looked for in all that a student, a student's assistant
or the public repository gets.
"""

import contextlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lab_tool/src"))

from llmgrader_lab.cli import main as work_main  # noqa: E402

from llmgrader.services import lab_documents  # noqa: E402
from llmgrader.services.authoring_check import check_unit  # noqa: E402
from llmgrader.services.lab_publish import make_plan, write_plan  # noqa: E402
from llmgrader.services.prompt import HIDDEN_RUBRIC_RULES, PromptBuilder  # noqa: E402

from fake_claude import FakeClaude, grade_reply  # noqa: E402
from test_file_submissions import upload  # noqa: E402
from test_lab_checks import PARTS_UNIT, work  # noqa: E402,F401
from test_labs import HEADERS, app, client, course, github, grader, model, package, tool  # noqa: E402,F401
from test_work_tool import KEY, keys, mine, openai, url  # noqa: E402,F401

QUESTION = {"unit": "Lab", "qtag": "Lab one"}
RUBRIC = """<rubrics student="after_grading">
      <item id="shape" point_adjustment="+2">
        <display_text>LABEL_SECRET</display_text>
        <condition><file ref="plot"/> has CONDITION_SECRET, as in <doc ref="code"/>.</condition>
        <notes>NOTES_SECRET</notes>
      </item>
      <item id="extra_secret" scored="false">
        <display_text>LABEL_SECRET too</display_text>
        <condition>INSTRUCTION_SECRET</condition>
      </item>
      <item id="other_secret" point_adjustment="+2"><display_text>LABEL_SECRET three</display_text>
        <condition>CONDITION_SECRET three</condition></item>
      <group type="one_of"><id>shape</id><id>other_secret</id></group>
    </rubrics>"""


def hide(unit: str) -> str:
    """The unit with the first rubric replaced, and its grading notes marked."""
    start, end = unit.index("<rubrics>"), unit.index("</rubrics>") + len("</rubrics>")
    unit = unit[:start] + RUBRIC + unit[end:]
    assert "<grading_notes><![CDATA[" in unit
    return unit.replace("<grading_notes><![CDATA[", "<grading_notes><![CDATA[GRADINGNOTES_SECRET ", 1)


@pytest.fixture()
def unit_xml():
    return hide(PARTS_UNIT.replace('type="github"', 'sources="folder,github"')
                .replace("  </documents>", "    <ignore>soln/data.npz</ignore>\n  </documents>"))


@pytest.fixture(autouse=True)
def as_a_student(app, monkeypatch):  # noqa: F811
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "normal")     # in dev-open, everybody is an admin


def clean(text) -> None:
    text = text if isinstance(text, str) else json.dumps(text)
    assert "_secret" not in text.lower() and "one_of" not in text and "sum_positive" not in text


def test_the_unit_is_valid(course, unit_xml):  # noqa: F811
    unit = course / "labs/a/a.xml"
    report = check_unit(unit)
    assert not report.errors
    unit.write_text(unit_xml.replace("<partial_credit>", "<show_thinking>true</show_thinking><partial_credit>", 1),
                    encoding="utf-8")
    assert any("has no effect on students" in w for w in check_unit(unit).warnings)
    unit.write_text(unit_xml.replace("after_grading", "never"), encoding="utf-8")
    assert check_unit(unit).errors


#: Every address of a course: how a student asks for it, or why it cannot have the rubric.
ROUTES = {
    "/": "", "/dashboard": "/dashboard", "/units": "/units", "/unit/<unit_name>": "/unit/Lab",
    "/unit/<unit_name>/<qtag>/solution": "/unit/Lab/Lab one/solution",
    "/q/<unit>/<path:question>": "/q/a/lab-one", "/api/question/<unit>/<path:question>": "/api/question/a/lab-one",
    "/pkg_assets/<path:filename>": "/pkg_assets/units/a.xml", "/slides/<deck>/<int:number>": "/slides/a/1",
    "/chat": None, "/load_file": None, "/reload": None,         # what the caller sent, or nothing
    "/grade": None, "/grade/jobs": None, "/grade/jobs/<job_id>": None, "/api/submission/<unit_name>": None,  # below
}


def test_no_route_sends_it_to_a_student(app, client, grader, monkeypatch):  # noqa: F811
    prefix = "/c/<course_id>"
    assert {r.rule.removeprefix(prefix) for r in app.url_map.iter_rules() if r.rule.startswith(prefix)} == set(ROUTES), \
        "a new route needs an entry here"
    for path in filter(None, ROUTES.values()):
        clean(client.get(f"/c/alpha{path}", follow_redirects=True).get_data(as_text=True))
    clean(client.post("/c/alpha/reload").get_data(as_text=True))

    items = client.get("/c/alpha/unit/Lab").get_json()["items"]
    assert not {"rubrics", "rubric_groups", "rubric_total"} & set(items["Lab one"])
    assert items["Lab one"]["parts"] and items["Lab one"]["submission"] and "rubrics" in items["Typed"], \
        "only this question's rubric is hidden"
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "dev-open")
    assert "CONDITION_SECRET" in json.dumps(client.get("/c/alpha/unit/Lab").get_json()["items"]["Lab one"]["rubrics"])


def call(client, name, **args):  # noqa: F811
    return client.post("/mcp", headers=HEADERS, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}).get_json()["result"]


GRADE = {"full_explanation": "x", "feedback": "x", "point_parts": [2],
         "rubric_eval": {"shape": {"evidence": "x", "point_awarded": 2}}}
TOOLS = {"list_courses": None, "list_units": {}, "list_unit_types": {}, "list_questions": {}, "get_question": QUESTION,
         "get_rubric": QUESTION, "get_solution": QUESTION, "get_grading_prompt": QUESTION,
         "score_grade": {**QUESTION, "grade": GRADE}, "list_materials": {}, "get_material": {"id": "code"},
         "read_material": {"id": "code"}, "search_materials": {"query": "reference program"}}


def test_no_mcp_tool_gives_it(client):  # noqa: F811
    listed = client.post("/mcp", headers=HEADERS, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert {t["name"] for t in listed.get_json()["result"]["tools"]} == set(TOOLS), "a new tool needs a call here"
    for name, args in TOOLS.items():
        clean(call(client, name, **({} if args is None else {"course_id": "alpha", **args})))

    rubric, _ = tool(client, "get_rubric", **QUESTION)
    assert "only with a grade" in rubric["rubric_private"] and rubric["parts"]
    assert not {"rubric", "scoring", "grading_notes", "documents"} & set(rubric)
    for name in ("get_grading_prompt", "score_grade"):
        refused = call(client, name, course_id="alpha", **TOOLS[name])
        assert refused["isError"] and "only with a grade" in refused["content"][0]["text"]
    submission = tool(client, "get_question", **QUESTION)[0]["submission"]
    assert "not this question's rubric" in submission["commands"]["how_to_use"]
    assert "rubric" in tool(client, "get_rubric", unit="Lab", qtag="Typed")[0], "another question's is there"


def test_nothing_of_it_is_published(course, tmp_path):  # noqa: F811
    public = tmp_path / "public"
    (public / ".git").mkdir(parents=True)
    config = course / "llmgrader_config.xml"
    config.write_text(config.read_text(encoding="utf-8").replace("</course>", "<portal>https://p.example.com</portal></course>"),
                      encoding="utf-8")
    (course / ".git").mkdir()
    plan = make_plan(course / "labs/a", public, run_checks=False)
    write_plan(plan)
    files = [p for p in public.rglob("*") if p.is_file()]
    assert {"RUBRIC.md", "responses.xml", "checks.py"} <= {p.name for p in files}
    for path in files:
        clean(path.read_bytes().decode("utf-8", "replace"))
    text = (public / "labs/a" / lab_documents.RUBRIC_FILE).read_text(encoding="utf-8")
    assert "### Points\n\n- All: 2" in text and "only with a grade" in text and "results_final/p.png" in text
    assert "[document:" not in text and "The reference program" not in text and "estimate your score" not in text
    assert any("the rubric of Lab one" in w for w in plan.withheld)


def test_the_prompt_is_the_same_but_for_one_rule(grader):  # noqa: F811
    question = grader.units["Lab"]["Lab one"]
    shown = {k: v for k, v in question.items() if k != "rubric_student"}
    build = PromptBuilder().build_task_prompt
    hidden, points = build(question, "x")
    assert hidden.count(HIDDEN_RUBRIC_RULES) == 1 and "CONDITION_SECRET" in hidden and "NOTES_SECRET" in hidden
    assert (hidden.replace("\n\n" + HIDDEN_RUBRIC_RULES, ""), points) == build(shown, "x")


def test_the_grade_shows_labels_points_and_results(client, model):  # noqa: F811
    _, body = upload(client, {"lab.py": b"x = 1\n", "results_final/p.png": (b"\x89PNG\r\n\x1a\n")}, allow_missing=True)
    assert body["status"] == "done", body
    assert "LABEL_SECRET" in body["feedback"] and "| 2" in body["feedback"]
    assert "CONDITION_SECRET" in model[0], "the model has the rubric"
    for secret in ("CONDITION_SECRET", "NOTES_SECRET", "INSTRUCTION_SECRET"):
        assert secret not in json.dumps(body)


def test_the_students_tool_works_and_keeps_none_of_it(mine, grader, monkeypatch, capsys):  # noqa: F811
    """Also with <show_thinking> on: the thinking can quote the rubric."""
    def files():
        return [p for p in mine.rglob("*") if p.is_file()]

    assert any(p.name == "unit.json" for p in files())
    for path in files():
        clean(path.read_bytes().decode("utf-8", "replace"))
    clean(capsys.readouterr().out)

    grader.units["Lab"]["Lab one"]["show_thinking"] = True
    with contextlib.closing(FakeClaude()) as claude:
        claude.text = json.dumps(grade_reply(point_parts=[2], rubric_eval=[
            {"id": "shape", "evidence": "seen", "point_awarded": 2, "result": "pass"}]))
        monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
        monkeypatch.delenv("OPENAI_API_KEY")
        monkeypatch.setenv("ANTHROPIC_BASE_URL", claude.url)
        assert work_main(["grade", str(mine), "Lab one", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "2 of 2 points" in out and "LABEL_SECRET" in out and "secret thought" not in out
    kept = out + "".join(p.read_bytes().decode("utf-8", "replace") for p in files())
    assert "CONDITION_SECRET" not in kept and "NOTES_SECRET" not in kept and "INSTRUCTION_SECRET" not in kept
    assert work_main(["check", str(mine)]) in (0, 1)
    clean(capsys.readouterr().out)
