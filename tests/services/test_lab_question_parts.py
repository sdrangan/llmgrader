"""A lab that is one question with several parts, and documents from the course repository.

A <file> or <check> names the parts that use it. Grading one part then needs, and
sends, only what that part uses.
"""

import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lab_tool/src"))

from llmgrader_lab import parts as tool_parts  # noqa: E402
from llmgrader_lab import rules  # noqa: E402

from llmgrader.scripts.create_soln_pkg import main as create_soln_pkg  # noqa: E402
from llmgrader.services import lab_documents  # noqa: E402
from llmgrader.services.authoring_check import check_unit  # noqa: E402
from llmgrader.services.lab_documents import for_part, part_option, without_front_matter  # noqa: E402
from llmgrader.services.lab_publish import PublishError, make_plan, write_plan  # noqa: E402
from llmgrader.services.lab_submission import read_folder  # noqa: E402

import test_labs  # noqa: E402
from test_labs import (  # noqa: E402,F401
    CHECKS_PY, UNIT, app, client, course, github, grade, grader, model, package, png, tool)

PARTS_UNIT = (
    UNIT.replace('<file id="plot" path="plots/p.png">The plot</file>',
                 '<file id="plot" path="results_final/p.png" part="1">The plot</file>'
                 '<file id="more" path="results_final/q.png" part="2, 3">Another plot</file>'
                 '<file id="readme" path="README.md" part="3">The report</file>')
    .replace("<grading_notes><![CDATA[Compare", """<checks src="checks.py" function="one">
      <check id="value" part="1">x is one</check>
      <check id="shape" part="2">The shape is right</check>
      <check id="names">The names are kept</check>
    </checks>
    <grading_notes><![CDATA[Compare""")
    .replace("<parts><part><part_label>all</part_label><points>2</points></part></parts>", """<parts>
      <part><part_label>1</part_label><points>2</points></part>
      <part><part_label>2</part_label><points>1</points></part>
      <part><part_label>3</part_label><points>1</points></part>
    </parts>""", 1)
    .replace('<item id="shape" point_adjustment="+2">', '<item id="shape" part="1" point_adjustment="+2">')
    .replace("""    </rubrics>
    <rubric_total>sum_positive</rubric_total>""", """      <item id="second" part="2" point_adjustment="+1">
        <display_text>Second plot</display_text>
        <condition><file ref="more"/> is right. <check ref="shape"/> is evidence.</condition>
      </item>
      <item id="third" part="3" point_adjustment="+1">
        <display_text>Report</display_text>
        <condition><file ref="readme"/> says why.</condition>
      </item>
    </rubrics>
    <rubric_total>sum_positive</rubric_total>""", 1))
CHECKS = CHECKS_PY + '    checks.that("names", True)\n'
RECORD = "results_final/lab-one.json"


@pytest.fixture()
def unit_xml(monkeypatch):
    monkeypatch.setattr(test_labs, "CHECKS_PY", CHECKS)     # what `course` writes
    return PARTS_UNIT


@pytest.fixture()
def question(grader):  # noqa: F811
    return grader.units["Lab"]["Lab one"]


@pytest.fixture()
def work(tmp_path, course):  # noqa: F811
    """A student who finished everything, with one run copied."""
    import xml.etree.ElementTree as ET
    folder = tmp_path / "work"
    folder.mkdir()
    (folder / "plot.bin").write_bytes(png())
    (folder / "lab.py").write_text(
        "x = 1\nfor n in 'pq':\n    open(f'results/{n}.png', 'wb').write(open('plot.bin', 'rb').read())\n", encoding="utf-8")
    (folder / "README.md").write_text("Because.\n", encoding="utf-8")
    shutil.copy(course / "labs/a/checks.py", folder)
    (folder / "results").mkdir()
    root = ET.parse(course / "labs/a/a.xml").getroot()
    lab = rules.Lab("a", rules.read_parts(lab_documents.lab_parts(root)))
    assert not tool_parts.run(folder, lab, lab.parts[0]).problem
    assert not tool_parts.copy(folder, lab.parts[0], "check").problem
    return folder


def publish(work, github):  # noqa: F811
    pages, _, raw = github
    pages.pop(raw + "plots/p.png")
    for path in [work / "lab.py", work / "README.md", work / "checks.py", *work.glob("results_final/*")]:
        pages[raw + path.relative_to(work).as_posix()] = (200, path.read_bytes())
    return pages, raw


def prompt(grader, question, work, label):  # noqa: F811
    got = read_folder(work, *for_part(question, label))
    return grader.prompt_builder.build_task_prompt(question, "", part_label=label, submission=got)[0]


# ----------------------------------------------------------- what a part needs

@pytest.mark.parametrize("label, files, checks", [
    ("all", ["code", "plot", "more", "readme"], ["value", "shape", "names"]),
    ("1", ["code", "plot"], ["value", "names"]),
    ("2", ["code", "more"], ["shape", "names"]),
    ("3", ["code", "more", "readme"], ["names"]),
])
def test_what_each_part_needs(question, label, files, checks):
    got_files, got_checks = for_part(question, label)
    assert [f["id"] for f in got_files] == files and [c["id"] for c in got_checks["items"]] == checks
    assert len(question["checks"]["items"]) == 3, "the question itself is unchanged"


def test_part_1_is_graded_before_the_others_are_done(client, github, model, work):  # noqa: F811
    pages, raw = publish(work, github)
    del pages[raw + "README.md"], pages[raw + "results_final/q.png"]
    _, body = grade(client, part_label="1")
    assert body["status"] == "done", body
    assert "part 1's checks passed 2 of 2" in body["feedback"] and "not found" not in body["feedback"]
    text = model[0]
    assert "Only part 1 is graded now" in text and "[student file: more], [student file: readme], [check: shape]" in text
    assert "shape" not in text.partition("=== BEGIN results")[2]


@pytest.mark.parametrize("label, missing", [("all", ["README.md", "q.png"]), ("2", ["q.png"]), ("3", ["README.md", "q.png"])])
def test_the_parts_that_need_a_file_ask_for_it(client, github, model, work, label, missing):  # noqa: F811
    pages, raw = publish(work, github)
    del pages[raw + "README.md"], pages[raw + "results_final/q.png"]
    _, body = grade(client, part_label=label)
    said = " ".join(body["file_problems"])
    assert body["status"] == "incomplete" and not model
    assert all(f"{name} was not found" in said for name in missing) and ("README.md" in said) == ("README.md" in missing)


def test_the_prompt_says_which_part_a_result_is_of(grader, question, work):  # noqa: F811
    text = prompt(grader, question, work, "all")
    assert "[check: value] (part 1) x is one" in text and "value (part 1): passed" in text
    assert "shape (part 2): passed" in text and "\nnames: passed" in text
    assert "is graded now. These are for other parts" not in text


def test_an_old_plot_of_another_part_does_not_make_this_part_old(question, work):
    (work / "results_final/q.png").write_bytes(png("green"))
    assert read_folder(work, *for_part(question, "1")).checks.state == "current"
    assert read_folder(work, *for_part(question, "2")).checks.state == "stale"
    (work / "lab.py").write_text("x = 1\n", encoding="utf-8")
    assert read_folder(work, *for_part(question, "1")).checks.state == "stale"


def test_the_assistant_gets_short_commands_and_the_parts(client):  # noqa: F811
    got = tool(client, "get_question", unit="Lab", qtag="Lab one")[0]["submission"]
    assert "--part" not in " ".join(got["commands"].values())
    assert "parts 1, 2, 3" in got["how_to_use_parts"] and "--part 1" in got["how_to_use_parts"]
    assert "one part of the lab" not in got["how_to_use_results"]


def test_part_option():
    assert part_option("1") == "--part 1" and part_option("Task A") == '--part "Task A"'


class TestTwoQuestions:
    """A question for each part is as it was: the commands name the question."""

    @pytest.fixture()
    def unit_xml(self):
        typed = '<question_text><![CDATA[<p>Why?</p>]]></question_text>'
        return UNIT.replace("plots/p.png", "results_final/p.png").replace(
            typed, typed + '<submission type="github"><file id="q" path="results_final/q.png">Q</file></submission>').replace(
            "<p>See <doc", "<p><file ref=\"q\"/> <doc")

    def test_the_commands_name_the_part(self, client):  # noqa: F811
        got = tool(client, "get_question", unit="Lab", qtag="Typed")[0]["submission"]
        assert "check labs/a typed" in got["commands"]["check"] and "how_to_use_parts" not in got


# ------------------------------------------------------------------ the author

def errors(course, old, new):  # noqa: F811
    unit = course / "labs/a/a.xml"
    text = unit.read_text(encoding="utf-8")
    assert old in text
    unit.write_text(text.replace(old, new, 1), encoding="utf-8")
    return "\n".join(check_unit(unit).errors)


def test_the_lab_validates(course):  # noqa: F811
    assert check_unit(course / "labs/a/a.xml").errors == []


@pytest.mark.parametrize("old, new, says", [
    ('path="README.md" part="3"', 'path="README.md" part="4"', "part '4' is not a part of this question. Its parts are: 1, 2, 3"),
    ('id="value" part="1"', 'id="value" part="1, 2"', "A check belongs to one part"),
    ('part="2, 3"', 'part="3"', "<file ref=\"more\"/> is not there when part 2 is graded by itself"),
    ('id="shape" part="2"', 'id="shape" part="1"', "<check ref=\"shape\"/> is not there when part 2"),
    ('alt="lab.ipynb"', 'alt="lab.ipynb" part="1, 2"', None),
    ('alt="lab.ipynb">', 'alt="lab.ipynb" part="1">', None),
])
def test_errors(course, old, new, says):  # noqa: F811
    found = errors(course, old, new)
    assert (says in found) if says else not found, found


def test_a_part_with_no_file(course):  # noqa: F811
    errors(course, 'alt="lab.ipynb"', 'alt="lab.ipynb" part="1"')
    found = errors(course, 'part="2, 3"', 'part="3"')
    assert "no <file> is for part 2" in found


class TestOnePart:
    @pytest.fixture()
    def unit_xml(self):
        return UNIT

    def test_part_needs_parts(self, course):  # noqa: F811
        assert "It has only one, so leave out part=" in errors(course, 'path="plots/p.png"', 'path="plots/p.png" part="1"')


# ------------------------------------------------------------------ publishing

@pytest.fixture()
def lab(course, tmp_path):  # noqa: F811
    folder = course / "labs/a"
    (course / ".git").mkdir()
    config = course / "llmgrader_config.xml"
    config.write_text(config.read_text(encoding="utf-8").replace("</course>", "<portal>https://p.example</portal></course>"),
                      encoding="utf-8")
    (tmp_path / "public/.git").mkdir(parents=True)
    (folder / "soln/ref.py").write_text(
        "x = 0\n# BEGIN SOLUTION\nx = 1 * 1\nfor n in 'pq': open(f'results/{n}.png', 'w').write('plot')\n# END SOLUTION\n",
        encoding="utf-8")
    text = (folder / "a.xml").read_text(encoding="utf-8")
    text = text.replace('src="soln/ref.py"', 'src="soln/ref.py" student="skeleton" to="lab.py"').replace(
        "  </documents>", "  <ignore>soln/data.npz</ignore></documents>")
    (folder / "a.xml").write_text(text, encoding="utf-8")
    (folder / "checks.py").write_text(CHECKS.replace('"shape", True', '"shape", v["x"] > 0'), encoding="utf-8")
    return folder


def test_what_is_published(lab, tmp_path):
    public = tmp_path / "public"
    write_plan(make_plan(lab, public))
    part, = rules.read_parts(lab_documents.lab_parts(ET.parse(lab / "a.xml").getroot()))
    assert part.labels == ("1", "2", "3") and part.files[2].labels == ("2", "3") and part.checks.items[0].label == "1"
    rubric = (public / "labs/a/RUBRIC.md").read_text(encoding="utf-8")
    assert "Add `--part 1` to a command. The parts are 1, 2, 3." in rubric
    assert "Another plot (parts 2, 3)" in rubric and "- `value`: x is one (part 1)" in rubric


def test_the_checks_of_each_part_must_say_something(lab, tmp_path):
    (lab / "checks.py").write_text(CHECKS, encoding="utf-8")        # part 2's always passes
    with pytest.raises(PublishError, match="Every check of 'Lab one, part 2' passes"):
        make_plan(lab, tmp_path / "public")


# --------------------------------------------- documents of the course repository

def git(folder, *args):
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@x", *args], cwd=folder, check=True,
                          capture_output=True, text=True)
    return done.stdout.strip()


DOC = '<document id="{id}" repo="course" src="{src}"{more}>The instructions.</document>'
PAGE = "---\ntitle: Lab\nnav_order: 1\n---\n\n# Part {n}\n\nUse a=2.\n\n---\n\nMore.\n"


@pytest.fixture()
def website(tmp_path):
    folder = tmp_path / "public"
    (folder / "docs").mkdir(parents=True)
    for n in (1, 2):
        (folder / f"docs/p{n}.md").write_text(PAGE.format(n=n), encoding="utf-8")
    (folder / "docs/fig.png").write_bytes(png())
    git(folder, "init", "-q", "-b", "main")
    git(folder, "add", ".")
    git(folder, "commit", "-qm", "docs")
    return folder


MCP_CONFIG = ('<llmgrader_mcp><roots><root id="pub" path="../public"/></roots>'
              '<code repo="https://github.com/ada/course" root="pub"/></llmgrader_mcp>')


@pytest.fixture()
def with_doc(course, website):  # noqa: F811
    """Add a course document to the lab, and refer to it."""
    (course / "llmgrader_mcp_config.xml").write_text(MCP_CONFIG, encoding="utf-8")

    def add(src="docs/p1.md, docs/p2.md", more="", id="guide"):
        unit = course / "labs/a/a.xml"
        text = unit.read_text(encoding="utf-8").replace(
            "  <documents>", "  <documents>" + DOC.format(id=id, src=src, more=more), 1).replace(
            "[CDATA[Compare", f'[CDATA[As <doc ref="{id}"/> says. Compare', 1)
        unit.write_text(text, encoding="utf-8")
        return unit
    return add


def build(course, monkeypatch):  # noqa: F811
    monkeypatch.chdir(course)
    code = create_soln_pkg([])
    found = list(course.rglob("package_info.json"))
    return code, found[0].parent if found else None


def test_pages_are_read_when_the_package_is_built(course, website, with_doc, monkeypatch):  # noqa: F811
    unit = with_doc()
    assert check_unit(unit).errors == []
    code, package = build(course, monkeypatch)  # noqa: F811
    assert not code
    text, = [p.read_text(encoding="utf-8") for p in package.rglob("guide.md")]
    assert text == ("[From docs/p1.md]\n\n# Part 1\n\nUse a=2.\n\n---\n\nMore.\n\n"
                    "[From docs/p2.md]\n\n# Part 2\n\nUse a=2.\n\n---\n\nMore.\n")
    sources = json.loads((package / "package_info.json").read_text(encoding="utf-8"))["sources"]
    head = git(website, "rev-parse", "HEAD")
    assert re.match(rf"{sources['public'].split()[0]}", head) and "clean" in sources["public"]


def test_the_grader_and_the_assistant_get_them(with_doc, request):
    with_doc()
    grader, client = request.getfixturevalue("grader"), request.getfixturevalue("client")  # noqa: F811
    question = grader.units["Lab"]["Lab one"]
    doc = next(d for d in question["documents"] if d["id"] == "guide")
    assert doc["mcp"] == "open" and doc["name"] == "p1.md, p2.md" and "nav_order" not in doc["text"]
    assert "# Part 2" in grader.prompt_builder.build_task_prompt(question, "x")[0]
    assert "# Part 2" in json.dumps(tool(client, "get_question", unit="Lab", qtag="Lab one")[0])


def test_a_figure(course, with_doc, monkeypatch):  # noqa: F811
    with_doc("docs/fig.png")
    code, package = build(course, monkeypatch)  # noqa: F811
    assert not code and [p.read_bytes() for p in package.rglob("guide.png")] == [png()]


@pytest.mark.parametrize("src, more, says", [
    ("docs/gone.md", "", "does not exist"),
    ("../course/labs/a/soln/ref.py", "", ".."),
    ("docs/fig.png, docs/p1.md", "", "not a type"),
    ("docs/fig.png, docs/fig.png", "", "each image needs a <document> of its own"),
    ("docs/p1.md", ' student="full"', "is public already"),
    ("./docs/p1.md", "", "write './docs/p1.md' as 'docs/p1.md'"),
])
def test_course_document_errors(with_doc, src, more, says):
    assert says in "\n".join(check_unit(with_doc(src, more)).errors)


@pytest.mark.parametrize("config, says", [
    (None, "needs a llmgrader_mcp_config.xml"),
    ("<llmgrader_mcp/>", "root is your clone"),
    (MCP_CONFIG.replace("../public", "../elsewhere"), "elsewhere"),
])
def test_without_the_course_repository(course, with_doc, monkeypatch, config, says):  # noqa: F811
    unit = with_doc()
    path = course / "llmgrader_mcp_config.xml"
    path.unlink() if config is None else path.write_text(config, encoding="utf-8")
    assert says in "\n".join(check_unit(unit).errors)
    assert build(course, monkeypatch)[0], "a build never goes on without a document"


def test_publishing_links_to_the_page_and_copies_nothing(lab, with_doc, website):
    with_doc()
    before = {p for p in (website / "docs").rglob("*")}
    write_plan(make_plan(lab, website, repo="https://github.com/ada/course"))
    assert before <= {p for p in (website / "docs").rglob("*")} and not list(website.rglob("guide.md"))
    # Only the grading notes name it, so the rubric does not.
    unit = lab / "a.xml"
    unit.write_text(unit.read_text(encoding="utf-8").replace(
        '<file ref="readme"/> says why', '<file ref="readme"/> follows <doc ref="guide"/>'), encoding="utf-8")
    write_plan(make_plan(lab, website, repo="https://github.com/ada/course"))
    rubric = (website / "labs/a/RUBRIC.md").read_text(encoding="utf-8")
    assert "https://github.com/ada/course/blob/HEAD/docs/p2.md" in rubric


@pytest.mark.parametrize("text, left", [
    ("---\na: 1\n---\n\n# T\n", "# T\n"), ("# T\n\n---\nx\n---\n", "# T\n\n---\nx\n---\n"),
    ("---\nnever closed\n", "---\nnever closed\n"), ("---\n---\nx", "x")])
def test_front_matter(text, left):
    assert without_front_matter(text) == left
