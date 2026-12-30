"""Publishing a lab in steps (plans/lab_steps.md), and the example lab in steps."""
import ast
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "lab_tool/src"))
from llmgrader_lab import parts  # noqa: E402
from llmgrader_lab.rules import Lab, read_parts  # noqa: E402

from llmgrader.scripts.llmgrader_publish_lab import main  # noqa: E402
from llmgrader.services import lab_documents  # noqa: E402
from llmgrader.services.authoring_check import check_unit  # noqa: E402
from llmgrader.services.gradetests import check_path  # noqa: E402
from llmgrader.services.lab_publish import PublishError, make_plan, write_plan  # noqa: E402

EXAMPLE = REPO / "example_repo/labs/kde_steps"

CONFIG = """<llmgrader>
  <course><course_id>alpha</course_id><name>Alpha</name><semester>Fall</semester><portal>https://p.example</portal></course>
  <units><unit><name>Lab</name><source>labs/a/a.xml</source><destination>a.xml</destination></unit></units>
</llmgrader>"""
QUESTION = """
  <question qtag="{qtag}">
    <question_text><![CDATA[<p>Do it.</p>]]></question_text>
    <submission sources="folder"><file id="{id}" path="{id}.py">Your code</file></submission>
    <checks src="checks.py" steps="lab_build.py">{checks}</checks>
    <solution><![CDATA[<p>See <doc ref="ref-{id}"/>.</p>]]></solution>
    <grading_notes>None.</grading_notes>
    <partial_credit>true</partial_credit>
    <parts>{parts}</parts>
    <rubrics>{items}</rubrics>
    <rubric_total>sum_positive</rubric_total>
  </question>"""
ITEM = """<item id="{0}_{1}" point_adjustment="+1" part="{1}"><display_text>It works</display_text>
      <condition>Judge <file ref="{0}"/>.</condition></item>"""
PART = "<part><part_label>{}</part_label><points>1</points></part>"
UNIT = """<unit id="a" title="A Lab" version="1.0">
  <documents>
    <document id="ref-one" src="soln/one.py" student="skeleton" to="one.py">Part one.</document>
    <document id="ref-two" src="soln/two.py" student="skeleton" to="two.py">Part two.</document>
  </documents>""" + QUESTION.format(qtag="Part one", id="one", items=ITEM.format("one", "all"), parts=PART.format("all"),
                                     checks='<check id="x">x is right</check>') + QUESTION.format(
    qtag="Part two", id="two", items=ITEM.format("two", "1") + ITEM.format("two", "2"), parts=PART.format("1") + PART.format("2"),
    checks='<check id="y" part="1">y is right</check><check id="z" part="2">z is right</check>') + "\n</unit>\n"
ONE = """class One:
    def set_x(self):
        # BEGIN SOLUTION
        self.x = 41 + 1
        # BEGIN STUB
        # self.x = ...
        # END SOLUTION
"""
TWO = """class Two:
    def __init__(self, one):
        self.one = one

    def set_y(self):
        \"\"\"Set y and z\"\"\"
        # BEGIN SOLUTION
        self.y = 2*self.one.x
        self.z = self.y + 100
        # END SOLUTION

    def write(self):
        \"\"\"Write a file\"\"\"
        # BEGIN SOLUTION
        open("results/out.txt", "w").write("some text")
        # END SOLUTION
"""
CHECKS = """from llmgrader_lab.steps import Checks

class LabChecks:
    def __init__(self, one, two):
        self.one, self.two = one, two

    def one_check(self):
        c = Checks()
        c.that("x", self.one.x % 2 == 0, f"x is {self.one.x}")
        return c

    def two_check(self):
        c = Checks()
        c.that("y", self.two.y == 2*self.one.x, f"y is {self.two.y}")
        c.that("z", self.two.z > 0, f"z is {self.two.z}")
        return c
"""
BUILD = """from llmgrader_lab.steps import FunctionStep, GradeStep, Lab
from checks import LabChecks
from one import One
from two import Two

one = One()
two = Two(one)
checks = LabChecks(one, two)
lab = Lab()
lab.add(FunctionStep("set_x", one.set_x))
lab.add(FunctionStep("one_check", checks.one_check))
lab.add(GradeStep("grade_one", "part one"))
lab.add(FunctionStep("set_y", two.set_y))
lab.add(FunctionStep("two_check", checks.two_check))
lab.add(FunctionStep("write", two.write, needs=["two.py"], files=["out.txt"]))
lab.add(GradeStep("grade_two", "Part two", part="2"))
lab.add(GradeStep("grade_all"))
lab.main()
"""


@pytest.fixture()
def lab(tmp_path):
    folder = tmp_path / "soln/labs/a"
    (folder / "soln").mkdir(parents=True)
    (tmp_path / "soln/.git").mkdir()
    (tmp_path / "public/.git").mkdir(parents=True)
    (tmp_path / "soln/llmgrader_config.xml").write_text(CONFIG, encoding="utf-8")
    for name, text in {"a.xml": UNIT, "checks.py": CHECKS, "lab_build.py": BUILD, "soln/one.py": ONE, "soln/two.py": TWO}.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def plan(lab, **options):
    return make_plan(lab, lab.parents[2] / "public", **options)


def change(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_what_is_published(lab):
    found = plan(lab)
    assert found.checked == ["all 5 steps work on the solution"] + [
        f"{q}: all {n} check(s) pass on the solution, and 0 on the starting files" for q, n in (("Part one", 1), ("Part two", 2))]
    files = {f.path: f.data.decode() for f in found.files}
    assert set(files) == {f"labs/a/{f}" for f in ("one.py", "two.py", "checks.py", "lab_build.py", "RUBRIC.md", "responses.xml")}
    assert files["labs/a/lab_build.py"] == BUILD and files["labs/a/checks.py"] == CHECKS
    assert "self.x = ...\n" in files["labs/a/one.py"] and "41" not in files["labs/a/one.py"]
    rubric = files["labs/a/RUBRIC.md"]
    assert "`python lab_build.py` runs the lab in steps" in rubric and 'pip install "llmgrader-lab>=0.10"' in rubric
    assert "notebook" not in rubric


def test_the_lab_runs_once_on_each_version(lab, monkeypatch):
    ran, real = [], parts.run_steps
    monkeypatch.setattr(parts, "run_steps", lambda *a: ran.append(1) or real(*a))
    plan(lab)
    assert len(ran) == 2


@pytest.mark.parametrize("name, old, new, says", [
    ("soln/two.py", '        open("results/out.txt", "w").write("some text")\n', "", r"the step 'write': it has not made out.txt yet"),
    ("soln/one.py", "self.x = 41 + 1", "self.x = [][1]", r"the step 'set_x': IndexError: list index out of range \(one.py, line 4\)"),
    ("soln/two.py", '.write("some text")\n', '.write("some text")\n        self.w = 1\n', r"the step 'write': it sets self\.w, which"),
    ("checks.py", "% 2 == 0", "== 0", r"Part one: x: x is 42"),
    ("lab_build.py", '"part one"', '"Part won"', r"grade step 'grade_one' is for the question 'Part won', which this lab does not have"),
    ("lab_build.py", 'part="2"', 'part="3"', r"grade step 'grade_two' is for part 3 of 'Part two'"),
    ("lab_build.py", '"part one"', '"part one", part="1"', r"for part 1 of 'part one', which has no such part"),
    ("soln/one.py", "        self.x = 41 + 1\n        # BEGIN STUB\n        # self.x = ...\n", "        self.x = 41 + 1\n",
     r"does not parse"),
    # After the last check, so every check has passed.
    ("soln/two.py", '.write("some text")\n', '.write("some text")\n        import os; os._exit(1)\n', "crashed while running the code, in the step write"),
    # The solution runs, and the students' version cannot even start.
    ("soln/one.py", "class One:\n", "# BEGIN SOLUTION\nSIZE = 3\n# END SOLUTION\nLIMIT = SIZE\nclass One:\n",
     r"does not run to its end on the files that students start from: .*NameError"),
])
def test_what_stops_it(lab, name, old, new, says):
    change(lab / name, old, new)
    with pytest.raises(PublishError, match=says):
        plan(lab)


def test_only_the_step_to_fix_is_named(lab):
    change(lab / "soln/one.py", "self.x = 41 + 1", "self.x = [][1]")
    with pytest.raises(PublishError) as e:
        plan(lab)
    assert "the step 'set_y'" not in str(e.value) and "steps and checks do not pass" in str(e.value)


def test_a_tool_that_is_too_old(lab, monkeypatch):
    import llmgrader_lab
    monkeypatch.delattr(llmgrader_lab, "steps", raising=False)
    monkeypatch.setitem(sys.modules, "llmgrader_lab.steps", None)
    with pytest.raises(PublishError, match=r'pip install "llmgrader-lab>=0\.10"'):
        plan(lab)


def test_a_dry_run_runs_nothing(lab, monkeypatch, capsys):
    monkeypatch.setattr(parts, "run_steps", lambda *a: pytest.fail("it ran the lab"))
    public = str(lab.parents[2] / "public")
    assert main([str(lab), "--public", public, "--dry-run"]) == 0
    assert "the lab's steps, as they are" in capsys.readouterr().out


# ------------------------------------------------------------------ the example

def example_parts():
    return lab_documents.lab_parts(ET.parse(EXAMPLE / "kde_steps.xml").getroot())


def test_the_example_publishes(tmp_path):
    assert not check_unit(EXAMPLE / "kde_steps.xml").errors
    assert not check_path(str(EXAMPLE / "tests/kde_steps_tests.xml")).errors
    (tmp_path / ".git").mkdir()
    write_plan(make_plan(EXAMPLE, tmp_path, run_checks=False))      # they need Matplotlib, which tests do without
    folder = tmp_path / "labs/kde_steps"
    assert {f.name for f in folder.iterdir()} == {"points.py", "density.py", "width.py", "checks.py", "lab_build.py", "RUBRIC.md",
                                                  "responses.xml"}
    for f in folder.glob("*.py"):
        ast.parse(f.read_text(encoding="utf-8"))
    # A submission that was not started is as it was published.
    for name in ("density.py", "width.py"):
        assert (EXAMPLE / "students/unfinished" / name).read_text(encoding="utf-8") == (folder / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("student, failed", [("good", set()), ("wrong-points", {"cluster-shape"}),
                                             ("unfinished", {"one-per-width", "sums-to-one", "width-is-std", "one-score-per-width",
                                                             "best-has-top-score", "best-is-inside", "score-per-point"})])
def test_the_examples_results_are_current(student, failed):
    """After a change to a file of the lab, run its tests/make_results.py."""
    lab, found = Lab("kde_steps", read_parts(example_parts())), set()
    want = lab_documents.lab_rules.checks_hash([lab_documents.lab_rules.file_hash(f, (EXAMPLE / f).read_bytes())
                                                for f in lab.parts[0].checks.sources])
    for part in lab.parts:
        folder = EXAMPLE / "students" / student
        results = parts.saved(folder, part, final=True)
        assert results.checks == want
        # The student's folder has no copy of the author's files.
        assert set(parts.out_of_date(folder, part, results, final=True)) <= {"checks.py", "lab_build.py", "the lab's checks"}
        found |= {r.id for r in results.results if not r.passed}
    assert found == failed


def test_the_example_works(tmp_path):
    pytest.importorskip("matplotlib")
    (tmp_path / ".git").mkdir()
    assert make_plan(EXAMPLE, tmp_path).checked[0] == "all 9 steps work on the solution"
