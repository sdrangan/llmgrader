"""Skeletons and llmgrader_publish_lab (plans/lab_documents.md, step 3).

The guards get as much attention as the rest: this writes into a public git
repository, and a solution in its history cannot be taken back.
"""

import ast
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from llmgrader.scripts.llmgrader_publish_lab import main
from llmgrader.services import lab_documents, lab_rules
from llmgrader.services.authoring_check import check_unit
from llmgrader.services.lab_publish import PublishError, make_plan, write_plan
from llmgrader.services.lab_skeleton import MARKERS, SkeletonError, check_parses, make_skeleton

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "lab_tool" / "src"))
KDE = REPO / "example_repo/labs/kde"
sys.path.insert(0, str(REPO / "tests" / "services"))
from llmgrader_lab import responses  # noqa: E402
from test_labs import png  # noqa: E402

PY = '''import numpy as np

def divide(a, b, bits=16):
    # TODO: conditional subtraction
# BEGIN SOLUTION
    z = np.uint32(SOLUTION_SENTINEL)
    return z
# BEGIN STUB
#     return np.uint32(0)
# END SOLUTION
'''


# --------------------------------------------------------------- the markers

def test_a_block_goes_and_its_todo_and_stub_stay():
    text = make_skeleton("a.py", PY + "# BEGIN SOLUTION\nx = 1\n# BEGIN TODO\n# x = ...\n# END SOLUTION\n").text
    assert "SENTINEL" not in text and "x = 1" not in text
    assert "    # TODO: conditional subtraction\n    return np.uint32(0)\n# x = ...\n" in text


@pytest.mark.parametrize("path, begin, end", [
    ("a.sv", "// BEGIN SOLUTION", "// END SOLUTION"), ("a.m", "% BEGIN SOLUTION", "% END SOLUTION"),
    ("a.md", "<!-- BEGIN SOLUTION -->", "<!-- END SOLUTION -->"), ("a.vhd", "-- BEGIN SOLUTION", "-- END SOLUTION"),
    ("a.py", "    # BEGIN SOLUTION\r", "    # END SOLUTION\r")])
def test_each_language_has_its_comments(path, begin, end):
    assert make_skeleton(path, f"keep\n{begin}\nsecret\n{end}\nkeep too\n").text == "keep\nkeep too\n"


@pytest.mark.parametrize("text, says", [
    ("# END SOLUTION\n", "line 1: END SOLUTION without"),
    ("# BEGIN SOLUTION\n# BEGIN SOLUTION\n# END SOLUTION\n", "inside another block"),
    ("x\n# BEGIN SOLUTION\nx\n", "line 2: BEGIN SOLUTION is never ended"),
    ("# BEGIN TODO\n# END SOLUTION\n", "must follow BEGIN SOLUTION"),
    ("# BEGIN SOLUTION\n# BEGIN STUB\n# BEGIN TODO\n# END SOLUTION\n", "must follow BEGIN SOLUTION"),
    ("# BEGIN SOLUTION\n# BEGIN STUB\nx = 1\n# END SOLUTION\n", "must be a comment"),
    ("# BEGIN SOLUTION:\nx = 1\n", "nearly a marker"),
    ("# BEGIN SOLUTION\nx = 1\n# End solution\n", "nearly a marker"),
    ("## BEGIN SOLUTION\nx = 1\n## END SOLUTION\n", "nearly a marker"),
    ("x = 1  # BEGIN SOLUTION\n", "has no BEGIN SOLUTION"),
])
def test_a_malformed_marker_is_an_error(text, says):
    with pytest.raises(SkeletonError, match=re.escape(says)):
        make_skeleton("a.py", text)


def test_an_unknown_type_is_refused():
    with pytest.raises(SkeletonError, match="no comments to put markers in"):
        make_skeleton("a.csv", "# BEGIN SOLUTION\n1\n# END SOLUTION\n")


def test_a_skeleton_that_does_not_parse_names_the_block():
    check_parses("a.py", PY)
    with pytest.raises(SkeletonError, match=r"line 5: without this block.*BEGIN STUB"):
        check_parses("a.py", PY.replace("# BEGIN STUB\n#     return np.uint32(0)\n", "") + "\nx = 2\n")
    with pytest.raises(SkeletonError, match="the solution itself does not parse"):
        check_parses("a.py", "def f(:\n# BEGIN SOLUTION\n# END SOLUTION\n")


# ----------------------------------------------------------------- notebooks

def notebook(*cells, **metadata) -> str:
    return json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": metadata, "cells": [
        {"id": f"c{n}", "metadata": {}, **cell} for n, cell in enumerate(cells)]})


OUTPUT = [{"output_type": "display_data", "data": {"image/png": "OUTPUT_SENTINEL"}, "metadata": {}}]
NOTEBOOK = notebook(
    {"cell_type": "code", "source": ["%matplotlib inline\n", "x = 1\n", "# BEGIN SOLUTION\n", "y = SOLUTION_SENTINEL\n",
                                     "# END SOLUTION"], "outputs": OUTPUT, "execution_count": 7},
    {"cell_type": "code", "source": "z = SOLUTION_SENTINEL_2", "metadata": {"tags": ["solution"]}, "outputs": OUTPUT},
    {"cell_type": "markdown", "source": "Why?\n<!-- BEGIN SOLUTION -->\n![](attachment:a.png)\n<!-- END SOLUTION -->",
     "attachments": {"a.png": {"image/png": "ATTACHMENT_SENTINEL"}}},
    {"cell_type": "code", "source": "%%bash\nls", "outputs": []},
    widgets={"state": "OUTPUT_SENTINEL"}, kernelspec={"name": "python3", "language": "python"})


def test_a_notebook_loses_its_solutions_and_every_output():
    check_parses("a.ipynb", NOTEBOOK)
    result = make_skeleton("a.ipynb", NOTEBOOK)
    assert "SENTINEL" not in result.text
    made = json.loads(result.text)
    assert [("".join(c["source"])) for c in made["cells"]] == ["%matplotlib inline\nx = 1", "Why?", "%%bash\nls"]
    assert made["cells"][0]["outputs"] == [] and made["cells"][0]["execution_count"] is None
    assert made["metadata"] == {"kernelspec": {"name": "python3", "language": "python"}}
    assert "y = SOLUTION_SENTINEL" in result.dropped and "z = SOLUTION_SENTINEL_2" in result.dropped


def test_a_block_cannot_cross_cells_and_a_cell_must_still_parse():
    begin = {"cell_type": "code", "source": "# BEGIN SOLUTION\nx = 1"}
    with pytest.raises(SkeletonError, match="cell 1, line 1: BEGIN SOLUTION is never ended"):
        make_skeleton("a.ipynb", notebook(begin, {"cell_type": "code", "source": "# END SOLUTION"}))
    empty = {"cell_type": "code", "source": "def f():\n    # BEGIN SOLUTION\n    return 1\n    # END SOLUTION"}
    with pytest.raises(SkeletonError, match=r"cell 1, line 2: without this block"):
        check_parses("a.ipynb", notebook(empty))


# ---------------------------------------------------------------- publishing

CONFIG = """<llmgrader>
  <course><course_id>alpha</course_id><name>Alpha</name><semester>Fall 2026</semester>
    <portal>https://portal.example.com</portal></course>
  <units>
    <unit><id>one</id><name>Lab  1</name><source>labs/a/a.xml</source><destination>a.xml</destination></unit>
  </units>
</llmgrader>"""

UNIT = """<unit id="a" title="Lab One" version="1.0">
  <documents>
    <document id="plot" src="plots/ref.png" mcp="open">The right plot.</document>
    <document id="hints" src="hints.md" mcp="open">Hints for everyone.</document>
    <document id="numbers" src="numbers.md" mcp="tutor">The expected numbers.</document>
    <document id="code" src="soln/lab.py" student="skeleton" to="lab.py">The reference program.</document>
    <document id="book" src="soln/more.ipynb" student="skeleton" to="more.ipynb">A notebook.</document>
    <document id="helper" src="helper.py" mcp="open" student="full">Reads the data.</document>
    <document id="data" src="data.npz" mcp="open" student="full">The data.</document>
    <ignore>tests/</ignore>
    <ignore>notes.*</ignore>
  </documents>
  <question qtag="Lab one">
    <question_text><![CDATA[<p>Make a plot. <img src="plots/ref.png"/></p>]]></question_text>
    <solution><![CDATA[<p>XML_SENTINEL <doc ref="plot"/>.</p>]]></solution>
    <submission type="github">
      <file id="code" path="lab.py" alt="more.ipynb">The code</file>
      <file id="plot" path="plots/p.png">The plot</file>
    </submission>
    <grading_notes><![CDATA[XML_SENTINEL <doc ref="code"/>.]]></grading_notes>
    <partial_credit>true</partial_credit>
    <parts><part><part_label>all</part_label><points>2</points></part></parts>
    <rubrics>
      <item id="shape" point_adjustment="+2">
        <display_text>Right shape</display_text>
        <condition><file ref="plot"/> is like <doc ref="plot"/>, <doc ref="hints"/> and <doc ref="numbers"/>.</condition>
        <notes>XML_SENTINEL</notes>
      </item>
    </rubrics>
    <rubric_total>sum_positive</rubric_total>
  </question>
</unit>"""


@pytest.fixture()
def lab(tmp_path) -> Path:
    root = tmp_path / "soln"
    folder = root / "labs/a"
    for name, content in {
            "a.xml": UNIT, "hints.md": "Look at the axes.\n```\ncode\n```\n", "numbers.md": "TUTOR_SENTINEL\n",
            "soln/lab.py": PY, "soln/more.ipynb": NOTEBOOK, "helper.py": "def load():\n    return 1\n",
            "notes.txt": "NOTES_SENTINEL", "tests/t.xml": "TEST_SENTINEL"}.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8", newline="\n")
    (folder / "plots").mkdir()
    (folder / "plots/ref.png").write_bytes(png())
    (folder / "data.npz").write_bytes(b"PK\0\r\n\xff")
    (root / ".git").mkdir()
    (root / "llmgrader_config.xml").write_text(CONFIG, encoding="utf-8")
    return folder


@pytest.fixture()
def public(tmp_path) -> Path:
    folder = tmp_path / "public"
    (folder / ".git").mkdir(parents=True)
    return folder


def change(lab: Path, old: str, new: str, name: str = "a.xml") -> None:
    text = (lab / name).read_text(encoding="utf-8")
    assert old in text
    (lab / name).write_text(text.replace(old, new), encoding="utf-8")


def published(public: Path) -> dict[str, bytes]:
    return {p.relative_to(public).as_posix(): p.read_bytes()
            for p in public.rglob("*") if p.is_file() and ".git" not in p.relative_to(public).parts}


def test_the_fixture_validates(lab):
    report = check_unit(lab / "a.xml")
    assert report.errors == [] and report.warnings == []


def test_what_is_published(lab, public):
    write_plan(make_plan(lab, public, repo="https://github.com/ada/course"))
    files = published(public)
    assert set(files) == {"docs/labs/a/images/ref.png", *(f"labs/a/{name}" for name in (
        "RUBRIC.md", "responses.xml", "lab.py", "more.ipynb", "helper.py", "data.npz"))}
    assert files["labs/a/data.npz"] == b"PK\0\r\n\xff"

    said = responses.parse(files["labs/a/responses.xml"])
    assert (said.portal, said.course, said.unit) == ("https://portal.example.com", "alpha", "Lab  1")
    assert [(e.qtag, e.kind, e.value) for e in said.entries] == [("Lab one", "folder", ".")]

    rubric = files["labs/a/RUBRIC.md"].decode()
    assert "An estimate is not a grade" in rubric and "Right shape" in rubric and "+2 points" in rubric
    assert "https://github.com/ada/course/blob/HEAD/docs/labs/a/images/ref.png" in rubric
    assert "`llmgrader_work start ../course/labs/a`" in rubric and "`llmgrader_work check labs/a`" in rubric
    assert "Look at the axes." in rubric and "The expected numbers." in rubric
    assert "<img" not in rubric and "(https://portal.example.com/c/alpha/q/one/lab-one)" in rubric
    assert "`code`" not in rubric.partition("## The instructor's files")[2]     # only the grading notes name it


def test_a_condition_of_several_lines_stays_a_list():
    from llmgrader.services.lab_publish import _block
    assert _block("Judge the plot.\n        - 1 point: it is round.\n          Or nearly.\n    ") == (
        "Judge the plot.\n- 1 point: it is round.\n  Or nearly.")


def test_nothing_private_is_published(lab, public):
    """The leak test. Sentinels are in the solutions, both kinds of notes, the
    tutor and private documents, a notebook's outputs and the ignored files."""
    write_plan(make_plan(lab, public))
    assert f"start ../{public.name}/labs/a`" in published(public)["labs/a/RUBRIC.md"].decode()
    for path, data in published(public).items():
        assert b"SENTINEL" not in data, path
        assert not any(marker.encode() in data for marker in MARKERS), path


def test_a_file_that_nobody_listed_stops_everything(lab, public):
    (lab / "answers").mkdir()
    (lab / "answers/key.txt").write_text("42")
    (lab / "__pycache__").mkdir()
    (lab / "__pycache__/x.pyc").write_bytes(b"x")
    with pytest.raises(PublishError, match=r"not in its XML:\n  answers/key.txt\n"):
        make_plan(lab, public)
    assert published(public) == {}


def test_a_solution_line_in_a_helper_is_caught_unless_it_is_allowed(lab, public):
    change(lab, "return 1", "z = np.uint32(SOLUTION_SENTINEL)", "helper.py")
    with pytest.raises(PublishError, match=r"labs/a/helper.py, line 2, has a line from inside"):
        make_plan(lab, public)
    change(lab, "</ignore>\n  </documents>",
           "</ignore><allow_shared>z = np.uint32(SOLUTION_SENTINEL)</allow_shared>\n  </documents>")
    make_plan(lab, public)


def test_a_solution_line_in_an_open_document_is_caught(lab, public):
    (lab / "hints.md").write_text("Try:\n\n    z = np.uint32(SOLUTION_SENTINEL)\n", encoding="utf-8")
    with pytest.raises(PublishError, match="labs/a/RUBRIC.md, line .* has a line from inside"):
        make_plan(lab, public)


def test_an_annotated_file_given_whole_is_caught(lab, public):
    change(lab, "def load", "# BEGIN SOLUTION\ndef load", "helper.py")
    with pytest.raises(PublishError, match="would be published with 'BEGIN SOLUTION' in it"):
        make_plan(lab, public)


@pytest.mark.parametrize("old, new, says", [
    ('mcp="open" student="full">Reads', 'student="full">Reads', 'cannot be mcp="private"'),
    ('mcp="open" student="full">Reads', 'mcp="tutor" student="full">Reads', 'cannot be mcp="tutor"'),
    ('src="soln/lab.py" student', 'src="soln/lab.py" mcp="open" student', "shows an assistant the whole file"),
    ('src="helper.py" mcp="open" student="full"', 'src="helper.py" student="skeleton"', "has no BEGIN SOLUTION"),
    ('src="helper.py" mcp="open" student="full"', 'src="helper.py" to="x.py"', "so it needs student="),
    ('to="lab.py"', 'to="../lab.py"', "not a path inside the lab folder"),
    ('to="lab.py"', 'to="lab.ipynb"', "must keep the extension"),
    ('to="lab.py"', 'to="Helper.py"', "from 'code' too"),
    ('src="hints.md" mcp="open"', 'src="hints.md" mcp="open" student="full" to="rubric.md"', "Choose another name"),
    ('src="data.npz" mcp="open" student="full"', 'src="data.npz" mcp="open"', "not a type that can be sent"),
])
def test_validation_refuses(lab, public, old, new, says):
    change(lab, old, new)
    assert any(says in e for e in check_unit(lab / "a.xml").errors), check_unit(lab / "a.xml").errors
    with pytest.raises(PublishError, match="The unit has errors"):
        make_plan(lab, public)


def test_validation_finds_a_skeleton_that_does_not_parse(lab):
    change(lab, "# BEGIN STUB\n#     return np.uint32(0)\n", "", "soln/lab.py")
    assert any("Add a BEGIN STUB" in e for e in check_unit(lab / "a.xml").errors)


def test_a_skeleton_that_is_never_submitted_is_a_warning(lab):
    change(lab, 'path="lab.py"', 'path="main.py"')
    assert any("no question asks them to submit it" in w for w in check_unit(lab / "a.xml").warnings)


def test_it_is_published_only_into_another_repository(lab, public, tmp_path):
    for place in (tmp_path / "soln", lab, tmp_path):
        with pytest.raises(PublishError, match="in the same repository"):
            make_plan(lab, place)
    with pytest.raises(PublishError, match="is not at"):
        make_plan(lab, tmp_path / "gone")


def test_the_unit_is_found_or_explained(lab, public):
    assert make_plan(lab / "a.xml", public).unit == make_plan(lab, public).unit
    with pytest.raises(PublishError, match="The units in its folders are: a/a.xml"):
        make_plan(lab.parent, public)
    write_plan(make_plan(lab, public))
    with pytest.raises(PublishError, match="looks like the published copy"):
        make_plan(public / "labs/a", public)


def test_the_command_lists_checks_and_writes(lab, public, capsys, monkeypatch):
    monkeypatch.chdir(lab.parents[1])
    args = ["labs/a", "--public", str(public)]
    assert main([*args, "--dry-run"]) == 0 and published(public) == {}
    out = capsys.readouterr().out
    assert "new        labs/a/lab.py  (skeleton of soln/lab.py, 1 part(s) taken out)" in out
    assert "numbers (tutor): numbers.md" in out
    assert main([*args, "--check"]) == 1
    assert main(args) == 0
    assert main([*args, "--check"]) == 0

    # What git does to a checkout on Windows is not a change, and an edit is.
    skeleton = public / "labs/a/lab.py"
    skeleton.write_bytes(skeleton.read_bytes().replace(b"\n", b"\r\n"))
    (public / "labs/a/old.py").write_text("x")
    (public / "labs/a/agent_guidelines.md").write_text("x")
    assert main([*args, "--check"]) == 0
    left, _, warned = capsys.readouterr().out.partition("WARNING: these files")
    assert "labs/a/old.py" in warned and "agent_guidelines.md" in left and "agent_guidelines.md" not in warned
    skeleton.write_text("edited")
    assert main([*args, "--check"]) == 1
    assert "changed    labs/a/lab.py" in capsys.readouterr().out


def test_the_public_repository_comes_from_the_mcp_config(lab, public, capsys, monkeypatch):
    monkeypatch.chdir(lab.parents[1])
    assert main(["labs/a"]) == 1
    assert "Pass --public" in capsys.readouterr().err
    Path("llmgrader_mcp_config.xml").write_text(
        '<llmgrader_mcp><roots><root id="pub" path="../public"/></roots>'
        '<code repo="https://github.com/ada/course" root="pub"/></llmgrader_mcp>', encoding="utf-8")
    assert main(["labs/a"]) == 0
    assert b"github.com/ada/course/blob/HEAD" in published(public)["labs/a/RUBRIC.md"]


# ------------------------------------------------------- a lab with checks

CHECKED = """<checks src="checks.py" function="one">
      <check id="value">x is one</check>
    </checks>
    <grading_notes>"""
CHECKS_PY = """def one(checks):
    v = checks.run("lab.py")
    checks.that("value", v["x"] == 1, f"x is {v['x']}")
"""
CODE = """x = 0
# BEGIN SOLUTION
x = 1 * 1
open("results/p.png", "w").write("a plot of x")
# END SOLUTION
"""


@pytest.fixture()
def checked(lab):
    """The lab, with one check, whose solution makes its plot in results/."""
    change(lab, "<grading_notes>", CHECKED)
    change(lab, "plots/p.png", "results_final/p.png")
    (lab / "checks.py").write_text(CHECKS_PY, encoding="utf-8")
    (lab / "soln/lab.py").write_text(CODE, encoding="utf-8")
    return lab


def test_a_lab_with_checks_is_published_in_parts(checked, public):
    (checked / "results").mkdir()
    (checked / "results/p.png").write_bytes(png())      # left by a run, and in no list
    plan = make_plan(checked, public, repo="https://github.com/ada/course")
    write_plan(plan)
    assert plan.checked == ["Lab one: all 1 check(s) pass on the solution, and 0 on the starting files"]
    files = published(public)
    assert files["labs/a/checks.py"].decode() == CHECKS_PY
    assert not any("p.png" in name for name in files)
    part, = lab_rules.read_parts(lab_documents.lab_parts(ET.parse(checked / "a.xml").getroot()))
    assert (part.id, part.record, part.checks.function) == ("lab-one", "results_final/lab-one.json", "one")
    rubric = files["labs/a/RUBRIC.md"].decode()
    assert "`llmgrader_work copy_results labs/a`" in rubric and "--part" not in rubric and "- `value`: x is one" in rubric


@pytest.mark.parametrize("name, old, new, says", [
    ("soln/lab.py", "x = 1 * 1", "x = 2 * 2", "do not pass on your own solution:\n  Lab one: value: x is 4"),
    ("soln/lab.py", 'open("results/p.png"', 'open("results/q.png"', "results/p.png: the code did not make it"),
    ("soln/lab.py", "x = 1 * 1", "x = 1\nimport no_such_package", "Choose another Python with --python"),
    ("checks.py", 'checks.that("value"', 'checks.that("other"', "which is not in the lab's list of checks"),
    ("checks.py", "def one(checks):\n", "def one(checks):\n    open(\"results/p.png\", \"w\").write(\"a plot of x\")\n", "has a line from inside"),
])
def test_checks_that_are_wrong_stop_the_publishing(checked, public, name, old, new, says):
    change(checked, old, new, name)
    with pytest.raises(PublishError) as stopped:
        make_plan(checked, public)
    assert says in str(stopped.value) and published(public) == {}


def test_checks_that_prove_nothing_stop_the_publishing(checked, public):
    change(checked, "x = 0\n", 'x = 1\nopen("results/p.png", "w").write("given")\n', "soln/lab.py")
    with pytest.raises(PublishError, match="Every check of 'Lab one' passes on the files that students start from"):
        make_plan(checked, public)


def test_a_solution_that_students_get_nothing_of_is_still_checked(checked, public):
    change(checked, ' student="skeleton" to="lab.py"', "")
    change(checked, ' alt="more.ipynb"', "")
    assert "all 1 check(s) pass" in make_plan(checked, public).checked[0]


def test_only_publishing_and_run_checks_run_code(checked, public, capsys, monkeypatch):
    """--dry-run and --check are commands that an agent may run without asking."""
    from llmgrader.services import lab_publish
    ran = []
    monkeypatch.setattr(lab_publish, "_run_checks", lambda *args: ran.append(args) or ({}, None))
    monkeypatch.chdir(checked.parents[1])
    args = ["labs/a", "--public", str(public)]
    assert main([*args, "--dry-run", "--python", "x"]) == 0 and main([*args, "--check"]) == 1 and not ran
    assert "The lab's checks were not run" in capsys.readouterr().out
    assert main([*args, "--run-checks"]) == 0 and ran and published(public) == {}
    ran.clear()
    assert main(args) == 0 and ran


# --------------------------------------------------------------- the example

def test_the_example_lab_publishes(public):
    """Its students' lab.py parses, and has no line that only the solution has."""
    unit = KDE / "kde.xml"
    assert check_unit(unit).errors == []
    plan = make_plan(KDE, public, run_checks=False)     # they need scikit-learn, which tests do without
    write_plan(plan)
    files = published(public)
    assert set(files) == {"labs/kde/responses.xml", "labs/kde/RUBRIC.md", "labs/kde/lab.py", "labs/kde/checks.py",
                          "docs/labs/kde/images/scatter.png", "docs/labs/kde/images/kde.png"}
    student = files["labs/kde/lab.py"].decode()
    ast.parse(student)
    solution = (KDE / "soln/lab.py").read_text(encoding="utf-8")
    blocks = re.findall(r"# BEGIN SOLUTION\n(.*?)\n *# (?:BEGIN TODO|END SOLUTION)", solution, re.S)
    assert len(blocks) == 6
    for line in "\n".join(blocks).splitlines():
        assert line.strip() not in student


# ------------------------------------------------------- where the files come from

def test_a_lab_that_is_uploaded(lab, public):
    write_plan(make_plan(lab / "a.xml", public))
    before = published(public)
    assert "Commit and push" in before["labs/a/RUBRIC.md"].decode()

    change(lab, 'type="github"', 'sources="folder,zip"')
    write_plan(make_plan(lab / "a.xml", public))
    after = published(public)
    rubric = after["labs/a/RUBRIC.md"].decode()
    assert "choose this folder" in rubric and "choose a zip of this folder" in rubric and "GitHub" not in rubric.partition("## Lab one")[0]
    assert "`lab.py` or `more.ipynb` (`code`): The code" in rubric
    assert {k for k in before if before[k] != after[k]} == {"labs/a/RUBRIC.md"}

    change(lab, 'sources="folder,zip"', 'sources="folder,github"')
    write_plan(make_plan(lab / "a.xml", public))
    assert "paste the link to the folder on GitHub" in published(public)["labs/a/RUBRIC.md"].decode()


def test_the_questions_of_a_lab_have_one_folder(lab, public):
    text = (lab / "a.xml").read_text(encoding="utf-8")
    question = text[text.index("<question "):text.index("</question>") + 11]
    second = question.replace("Lab one", "Lab two").replace('type="github"', 'sources="zip"')
    (lab / "a.xml").write_text(text.replace(question, question + second), encoding="utf-8")
    with pytest.raises(PublishError, match="allow different sources"):
        make_plan(lab / "a.xml", public)


# ------------------------------------------------- any unit, and responses.xml

SMALL = """<unit id="u"><question qtag="{0}"><question_text>TEXT_SENTINEL</question_text><solution>XML_SENTINEL</solution>
  <grading_notes>XML_SENTINEL</grading_notes>{1}<partial_credit>false</partial_credit>
  <parts><part><part_label>all</part_label><points>2</points></part></parts></question>{2}</unit>"""
SECOND = SMALL.partition(">")[2].removesuffix("{2}</unit>")


def test_a_unit_of_typed_questions_is_one_small_file(lab, public, capsys, monkeypatch):
    root = lab.parents[1]
    (root / "units/one").mkdir(parents=True)
    more = "".join(SECOND.format(*q) for q in (
        ("Rubric", ""), ("\u03c3 &amp; \u03bc", "<required>false</required>"), ("What is z = x?", ""),
        ("Project", "TOOL")))
    more = re.sub(r"TOOL(.*?)</question>", r"\1<tool>web_search</tool></question>", more, flags=re.S)
    (root / "units/one/u.xml").write_text(SMALL.format("What is z(x)", "", more), encoding="utf-8")
    config = root / "llmgrader_config.xml"
    config.write_text(CONFIG.replace("  </units>", "<unit><name>One &amp; \"two\"</name><source>units/one/u.xml</source>"
                                     "<destination>u.xml</destination></unit></units>"), encoding="utf-8")
    assert check_unit(root / "units/one/u.xml").errors == []
    monkeypatch.chdir(root)
    assert main(["units/one", "--public", str(public)]) == 0
    assert "the text, the solution, the rubric" in capsys.readouterr().out
    files = published(public)
    assert set(files) == {"units/one/responses.xml"}
    data = files["units/one/responses.xml"]
    assert b"SENTINEL" not in data and data.count(b"<!-- optional -->") == 1
    said = responses.parse(data)
    assert said.unit == 'One & "two"'
    assert [(e.qtag, e.kind, e.value) for e in said.entries] == [
        ("What is z(x)", "response_file", "what-is-z-x.md"), ("Rubric", "response_file", "question-2.md"),
        ("\u03c3 & \u03bc", "response_file", "question-3.md"), ("What is z = x?", "response_file", "question-4.md"),
        ("Project", "link", "")]

    # A unit under another name does not take the file over.
    config.write_text(config.read_text(encoding="utf-8").replace("One &amp;", "Uno &amp;"), encoding="utf-8")
    with pytest.raises(PublishError, match="is of another unit, 'One & \"two\"'"):
        make_plan(root / "units/one", public)


@pytest.mark.parametrize("old, new, says", [
    ("<portal>https://portal.example.com</portal>", "", "needs <portal> in <course>"),
    ("<course_id>alpha</course_id>", "", "needs <course_id> in <course>"),
    ("labs/a/a.xml", "labs/b/a.xml", "a <unit> with the source a.xml")])
def test_what_the_config_has_to_say(lab, public, old, new, says):
    change(lab.parents[1], old, new, "llmgrader_config.xml")
    with pytest.raises(PublishError, match=says):
        make_plan(lab, public)


def test_where_a_unit_goes():
    at = lab_documents.published_folder
    both = ["units/one.xml", "units/two.xml", "labs/my lab/kde.xml", "../soln/x/x.xml", "top.xml"]
    assert [at(s, both) for s in both] == ["units/one", "units/two", "labs/my lab", "soln/x", "top"]
