"""The portal with a lab in steps (plans/lab_steps.md). The results come from the student's tool itself."""

import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lab_tool/src"))

from llmgrader_lab import parts  # noqa: E402
from llmgrader_lab.rules import Lab, read_parts  # noqa: E402

from llmgrader.scripts.create_soln_pkg import main as create_soln_pkg  # noqa: E402
from llmgrader.services import lab_documents  # noqa: E402
from llmgrader.services.authoring_check import check_unit  # noqa: E402
from llmgrader.services.lab_submission import read_folder  # noqa: E402

from test_file_submissions import upload  # noqa: E402
from test_labs import (  # noqa: E402,F401
    UNIT, app, client, course as plain_course, github, grade, grader, model, package, png, tool)
from test_work_tool import keys, mine, url, work_main  # noqa: E402,F401

STEPS = 'src="checks.py" steps="lab_build.py"'
TYPED = "<question_text><![CDATA[<p>Why?</p>]]></question_text>\n    "
STEPS_UNIT = (
    UNIT.replace(' alt="lab.ipynb"', "").replace('type="github"', 'sources="folder"')
    .replace("  </documents>", "    <ignore>soln/data.npz</ignore>\n  </documents>").replace("plots/p.png", "results_final/p.png")
    .replace("<grading_notes><![CDATA[Compare", f"""<checks {STEPS}>
      <check id="value">x is one</check>
    </checks>
    <grading_notes><![CDATA[Compare""")
    .replace("<solution><![CDATA[<p>See <doc ref=\"other\"/>", """<submission sources="folder">
      <file id="two" path="two.py">Your second file</file>
      <file id="plot-2" path="results_final/q.png">The second plot</file>
    </submission>
    <solution><![CDATA[<p>See <doc ref="other"/>""")
    .replace("<grading_notes>None.", f"""<checks {STEPS}>
      <check id="double">y is twice x</check>
    </checks>
    <grading_notes>None."""))
CHECKS = '''from llmgrader_lab.steps import Checks

class LabChecks:
    def __init__(self, one, two):
        self.one, self.two = one, two

    def one_check(self):
        c = Checks()
        c.that("value", self.one.x == 1, f"x is {self.one.x}", ok="x is 1, as it should be")
        return c

    def two_check(self):
        c = Checks()
        c.that("double", self.two.y == 2, f"y is {self.two.y}")
        return c
'''
BUILD = '''from llmgrader_lab.steps import FunctionStep, GradeStep, Lab
from checks import LabChecks
from lab import One
from two import Two

one = One()
two = Two(one)
checks = LabChecks(one, two)
lab = Lab()
lab.add(FunctionStep("set_x", one.set_x))
lab.add(FunctionStep("plot_1", one.plot, needs=["plot.bin"], files=["p.png"]))
lab.add(FunctionStep("one_check", checks.one_check))
lab.add(GradeStep("grade_one", "Lab one"))
lab.add(FunctionStep("set_y", two.set_y))
lab.add(FunctionStep("plot_2", two.plot, files=["q.png"]))
lab.add(FunctionStep("two_check", checks.two_check))
lab.main()
'''
ONE = '''import mine

class One:
    def set_x(self):
        self.x = mine.ONE

    def plot(self):
        open("results/p.png", "wb").write(open("plot.bin", "rb").read())
'''
TWO = '''class Two:
    def __init__(self, one):
        self.one = one

    def set_y(self):
        self.y = 2 * self.one.x

    def plot(self):
        open("results/q.png", "wb").write(open("plot.bin", "rb").read())
'''
FIRST, SECOND = "results_final/lab-one.json", "results_final/typed.json"


@pytest.fixture()
def unit_xml():
    return STEPS_UNIT


@pytest.fixture()
def course(plain_course):  # noqa: F811
    (plain_course / "labs/a/checks.py").write_text(CHECKS, encoding="utf-8")
    (plain_course / "labs/a/lab_build.py").write_text(BUILD, encoding="utf-8")
    return plain_course


def parts_of(course):  # noqa: F811
    return Lab("a", read_parts(lab_documents.lab_parts(ET.parse(course / "labs/a/a.xml").getroot())))


def run_and_copy(folder, course):  # noqa: F811
    lab = parts_of(course)
    runs = parts.run_steps(folder, lab)
    for part in lab.parts:
        assert not runs[part.id].problem and not parts.copy(folder, part, "check").problem


@pytest.fixture()
def work(tmp_path, course):  # noqa: F811
    """A student's folder, with the results of a run copied."""
    folder = tmp_path / "work"
    folder.mkdir()
    for name, text in {"lab.py": ONE, "two.py": TWO, "mine.py": "ONE = 1\n"}.items():
        (folder / name).write_text(text, encoding="utf-8")
    (folder / "plot.bin").write_bytes(png())
    for name in ("checks.py", "lab_build.py"):
        shutil.copy(course / "labs/a" / name, folder)
    run_and_copy(folder, course)
    return folder


def read(folder, grader, qtag="Lab one"):  # noqa: F811
    question = grader.units["Lab"][qtag]
    return read_folder(folder, question["submission"]["files"], question["checks"])


def results(grader, submission, qtag="Lab one"):  # noqa: F811
    text = grader.prompt_builder.build_task_prompt(grader.units["Lab"][qtag], "", submission=submission)[0]
    return text.partition("--- RESULTS OF THE CHECKS ---")[2]


# ------------------------------------------------------------------- the portal

def test_a_run_of_the_students_tool_is_current(work, grader):  # noqa: F811
    for qtag in ("Lab one", "Typed"):
        got = read(work, grader, qtag)
        assert got.checks.state == "current" and not got.problems, got.problems
    text = results(grader, read(work, grader))
    assert "value: passed -- x is 1, as it should be" in text and "The lab runs in steps." in text


@pytest.mark.parametrize("name, stale", [
    ("lab.py", ["Lab one", "Typed"]), ("mine.py", ["Lab one", "Typed"]), ("two.py", ["Typed"])])
def test_an_edit_puts_only_what_it_can_change_out_of_date(work, grader, name, stale):  # noqa: F811
    path = work / name
    path.write_text(path.read_text(encoding="utf-8") + "# more\n", encoding="utf-8")
    assert [q for q in ("Lab one", "Typed") if read(work, grader, q).checks.state == "stale"] == stale
    assert f"{name} changed" in read(work, grader, "Typed").problems[0]


def test_a_new_plot_is_out_of_date(work, grader):  # noqa: F811
    (work / "results_final/p.png").write_bytes(png("green"))
    assert "p.png changed" in read(work, grader).problems[0]


def test_line_endings_do_not_matter(work, grader):  # noqa: F811
    for path in [*work.glob("*.py"), work / FIRST]:
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert read(work, grader).checks.state == "current"


@pytest.mark.parametrize("name", ["checks.py", "lab_build.py"])
def test_either_of_the_authors_files_is_the_version(work, course, grader, name):  # noqa: F811
    (work / name).write_text((work / name).read_text(encoding="utf-8") + "# another\n", encoding="utf-8")
    run_and_copy(work, course)
    assert "another version of the lab's checks" in read(work, grader).problems[0]


def test_the_grader_is_told_of_a_skipped_step(work, course, grader):  # noqa: F811
    assert "did not run again" not in results(grader, read(work, grader)).partition("=== BEGIN results")[2]
    run_and_copy(work, course)
    text = results(grader, read(work, grader))
    assert "note: plot_1 did not run again: p.png is up to date" in text
    assert "is not a mistake" in text.partition("=== BEGIN results")[0]


def test_the_grader_is_told_why_a_check_was_not_reached(work, course, grader):  # noqa: F811
    (work / "mine.py").write_text("ONE = None\n", encoding="utf-8")
    run_and_copy(work, course)
    text = results(grader, read(work, grader, "Typed"), "Typed")
    assert "double: FAILED -- not reached. two_check: uses y" in text and "note: set_y: TypeError" in text


@pytest.mark.parametrize("broken", [{"uses": 3}, {"uses": {"value": None}}, {"uses": {}}])
def test_a_record_that_a_student_edited(work, grader, broken):  # noqa: F811
    record = json.loads((work / FIRST).read_text(encoding="utf-8"))
    (work / FIRST).write_text(json.dumps(record | broken), encoding="utf-8")
    got = read(work, grader)
    assert got.checks.state == ("current" if broken["uses"] == {} else "stale")


def test_an_upload_is_graded_and_an_old_one_costs_nothing(work, client, grader, model):  # noqa: F811
    sent = {p: (work / p).read_bytes() for p in ("lab.py", "results_final/p.png", FIRST, "mine.py")}
    _, body = upload(client, {**sent, "lab.py": b"x = 1\n"})
    assert body["status"] == "incomplete" and "lab.py changed" in body["file_problems"][0] and model == []
    _, body = upload(client, sent)
    assert body["status"] == "done" and "passed 1 of 1" in body["feedback"], body
    assert "value: passed" in model[0]


def test_what_the_students_tool_gets(client, work, course):  # noqa: F811
    checks = client.get("/c/alpha/unit/Lab").get_json()["items"]["Lab one"]["checks"]
    assert checks["steps"] == "lab_build.py" and "function" not in checks
    assert checks["hash"] == parts.checks_hash(work, parts_of(course).parts[0])
    said = tool(client, "get_question", unit="Lab", qtag="Lab one")[0]["submission"]
    assert "--through STEP" in said["how_to_use_steps"] and said["commands"]["steps"] == "python lab_build.py"
    assert ">=0.10" in said["commands"]["install"]
    assert "The lab runs in steps." in json.dumps(tool(client, "get_grading_prompt", unit="Lab", qtag="Lab one")[0])


def test_the_package_version_follows_the_build_file(course, monkeypatch):  # noqa: F811
    monkeypatch.chdir(course)

    def version():
        assert not create_soln_pkg([])
        return json.loads(next(course.rglob("package_info.json")).read_text(encoding="utf-8"))["version"].rpartition(".")[2]

    before = version()
    assert version() == before
    (course / "labs/a/lab_build.py").write_text(BUILD + "# more\n", encoding="utf-8")
    assert version() != before


# -------------------------------------------------------------------- the author

def test_the_clean_lab_has_no_problems(course):  # noqa: F811
    report = check_unit(course / "labs/a/a.xml")
    assert not report.errors and not [w for w in report.warnings if "check" in w], report


@pytest.mark.parametrize("old, new, says", [
    (STEPS, 'src="checks.py" steps="lab_build.py" function="one"', "It has both"),
    (STEPS, 'src="checks.py"', "It has neither"),
    (STEPS, 'src="checks.py" steps="gone.py"', "steps 'gone.py' does not exist"),
    (STEPS, 'src="checks.py" steps="../lab_build.py"', "steps: "),
    (STEPS, 'src="checks.py" steps="lab_build.txt"', "steps 'lab_build.txt' must be a Python file"),
    (STEPS, 'src="checks.py" steps="checks.py"', "They are two files"),
    (STEPS, 'src="lab_build.py" steps="checks.py"', "different build files"),
    ('id="double"', 'id="value"', "'value' is in two questions"),
    ('path="lab.py"', 'path="lab.py" alt="lab.ipynb"', "'lab.ipynb' is a notebook"),
])
def test_errors_in_the_xml(course, old, new, says):  # noqa: F811
    unit = course / "labs/a/a.xml"
    text = unit.read_text(encoding="utf-8")
    assert old in text
    unit.write_text(text.replace(old, new, 1), encoding="utf-8")
    errors = "\n".join(check_unit(unit).errors)
    assert says in errors and "Traceback" not in errors, errors


@pytest.mark.parametrize("text, says", [
    (BUILD.replace("lab.main()", ""), "does not end with lab.main()"), ("def f(:\n", "not a Python program")])
def test_errors_in_the_build_file(course, monkeypatch, capsys, text, says):  # noqa: F811
    (course / "labs/a/lab_build.py").write_text(text, encoding="utf-8")
    assert says in "\n".join(check_unit(course / "labs/a/a.xml").errors)
    monkeypatch.chdir(course)
    assert create_soln_pkg([]) and says in "".join(capsys.readouterr())


def test_from_the_published_lab_to_a_grade(mine, client, model, capsys):  # noqa: F811
    """The student's tool against the real portal, with what the author publishes."""
    assert {"checks.py", "lab_build.py"} <= {f.name for f in mine.iterdir()}
    assert work_main(["check", str(mine)]) == 0
    assert "[ok]  value: x is 1, as it should be" in capsys.readouterr().out
    assert work_main(["copy_results", str(mine)]) == 0
    (mine / "two.py").write_text(TWO + "# more\n", encoding="utf-8")
    assert work_main(["grade", str(mine), "lab-one", "--yes"]) == 0, "an edit to the second question"
    assert "2 of 2 points" in capsys.readouterr().out and "value: passed" in model[0]
    assert work_main(["grade", str(mine), "typed", "--yes"]) == 1
    assert "two.py changed" in capsys.readouterr().out and len(model) == 1


def test_a_grade_step_against_the_real_portal(mine, client, model):  # noqa: F811
    def run(*options):
        # CI does not install the tool for these tests.
        env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "lab_tool/src")}
        return subprocess.run([sys.executable, "lab_build.py", *options], cwd=mine, stdin=subprocess.DEVNULL, env=env,
                              capture_output=True, text=True, encoding="utf-8")

    done = run()
    assert "[skip]  grade_one" in done.stdout and not model
    done = run("--grade", "grade_one", "--yes")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "2 of 2 points" in done.stdout and "[ok]    grade_one" in done.stdout
    assert len(model) == 1 and "value: passed" in model[0] and "grade_one" not in model[0]
