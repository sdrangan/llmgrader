"""`check` and `copy_results` with a lab in steps (plans/lab_steps.md)."""
import copy
import json
import os
import sys
import time

import pytest

from conftest import PNG, lab as question, push, ready
from llmgrader_lab import parts, rules
from llmgrader_lab.cli import main

SPEC = {"src": "checks.py", "steps": "lab_build.py", "time_limit": 20}
LAB = [
    {"id": "points", "title": "Points",
     "files": [{"id": "code", "path": "points.py"}, {"id": "scatter", "path": "results_final/scatter.png"}],
     "checks": {**SPEC, "items": [{"id": "n-points", "description": "There are 5 points"},
                                  {"id": "mean", "description": "The mean is right"}]}},
    {"id": "density", "title": "Density",
     "files": [{"id": "code", "path": "density.py"}, {"id": "readme", "path": "README.md"},
               {"id": "plot", "path": "results_final/density.png"}],
     "checks": {**SPEC, "items": [{"id": "sums-to-one", "description": "The density sums to 1"}]}},
]
POINTS = f'''
import os
import helper

class Points:
    def draw(self):
        self.X = [1, 2, 3, 4, helper.LAST]

    def plot(self):
        with open("results/scatter.png", "wb") as f:
            f.write({PNG!r} + os.urandom(8))
'''
DENSITY = f'''
class Density:
    def __init__(self, points):
        self.points = points

    def fit(self):
        total = sum(self.points.X)
        self.d = [x / total for x in self.points.X]

    def plot(self):
        with open("results/density.png", "wb") as f:
            f.write({PNG!r} + bytes(len(self.d)))
'''
CHECKS = '''
from llmgrader_lab.steps import Checks

class LabChecks:
    def __init__(self, points, density):
        self.points, self.density = points, density

    def points_check(self):
        c = Checks()
        X = self.points.X
        c.that("n-points", len(X) == 5, f"there are {len(X)} points, not 5")
        mean = sum(X) / len(X)
        c.that("mean", abs(mean - 3) < 1, f"the mean is {mean:.1f}, and about 3 is expected", ok=f"the mean is {mean:.1f}")
        return c

    def density_check(self):
        c = Checks()
        total = sum(self.density.d)
        c.that("sums-to-one", abs(total - 1) < 0.01, f"it sums to {total:.2f}")
        return c
'''
BUILD = '''
from llmgrader_lab.steps import FunctionStep, Lab
from checks import LabChecks
from density import Density
from points import Points

points = Points()
density = Density(points)
checks = LabChecks(points, density)
lab = Lab()
lab.add(FunctionStep("draw", points.draw))
lab.add(FunctionStep("scatter", points.plot, files=["scatter.png"]))
lab.add(FunctionStep("points_check", checks.points_check))
lab.add(FunctionStep("fit", density.fit))
lab.add(FunctionStep("density_plot", density.plot, files=["density.png"]))
lab.add(FunctionStep("density_check", checks.density_check))

if __name__ == "__main__":
    lab.main()
'''
CODE = {"points.py": POINTS, "density.py": DENSITY, "helper.py": "LAST = 5\n", "README.md": "Why"}


def items(d=LAB, checks=CHECKS, build=BUILD):
    return {p["title"]: question(p, [checks, build]) for p in d}


def put(d, **files):
    for name, text in files.items():
        (d / f"{name}.py").write_text(text)


def course(world, d, checks=CHECKS, build=BUILD, lab=LAB):
    """The course has another lab, and the student has its files."""
    world.portal.items = items(lab, checks, build)
    put(d, checks=checks, lab_build=build)


@pytest.fixture
def lab(world, capsys):
    d = world.start("labs/kde", items(), {"checks.py": CHECKS, "lab_build.py": BUILD})
    for name, text in CODE.items():
        (d / name).write_text(text)
    capsys.readouterr()
    return d


def record(d, part="points", where="results"):
    return json.loads((d / where / f"{part}.json").read_text(encoding="utf-8"))


def passed(d, part="points"):
    return {r["id"]: r["passed"] for r in record(d, part)["results"]}


def said(d, part="points"):
    r = record(d, part)
    return " | ".join([x.get("note", "") for x in r["results"]] + r.get("notes", []))


def submit(d):
    assert main(["copy_results", "labs/kde"]) == 0
    push(d)


def test_from_start_to_the_link(lab, capsys):
    assert main(["check", "labs/kde"]) == 0
    out = capsys.readouterr().out
    assert "[ok]  lab_build.py ran in" in out and "[ok]  results/scatter.png" in out
    assert "[ok]  n-points: There are 5 points" in out and "[ok]  mean: the mean is 3.0" in out
    assert not (lab / "results_final").exists()
    submit(lab)
    capsys.readouterr()
    assert ready("labs/kde") == 0
    out = capsys.readouterr().out
    assert "with 2 of 2 checks passed" in out and "with 1 of 1 checks passed" in out


def test_the_record_says_what_each_result_was_made_from(lab):
    main(["check", "labs/kde"])
    points, density = record(lab), record(lab, "density")
    part_1 = ["helper.py", "points.py"]
    assert points["uses"] == {"n-points": part_1, "mean": part_1, "results_final/scatter.png": part_1}
    assert density["uses"] == dict.fromkeys(("results_final/density.png", "sums-to-one"), ["density.py", *part_1])
    assert set(points["files"]) == {*part_1, "results_final/scatter.png"}
    assert "notes" not in points


def test_one_run_fills_in_every_question(lab):
    put(lab, points=POINTS + "\nopen('ran.txt', 'a').write('once ')\n")
    main(["check", "labs/kde"])
    assert (lab / "ran.txt").read_text() == "once "
    (lab / "results/density.json").unlink()
    main(["check", "labs/kde", "points"])
    assert passed(lab, "density") == {"sums-to-one": True}


def test_the_same_outcome_gives_the_same_record(lab):
    main(["check", "labs/kde"])
    before = (lab / "results/density.json").read_bytes()
    main(["check", "labs/kde"])
    assert (lab / "results/density.json").read_bytes() == before


@pytest.mark.parametrize("file, old", [("density.py", ["density"]), ("points.py", ["points", "density"]),
                                       ("helper.py", ["points", "density"]), ("README.md", [])])
def test_only_what_an_edit_can_change_is_out_of_date(lab, capsys, file, old):
    main(["check", "labs/kde"])
    submit(lab)
    (lab / file).write_text(CODE[file] + "\n# more\n")
    push(lab)
    capsys.readouterr()
    assert [p for p in ("points", "density") if ready("labs/kde", p)] == old
    assert f"{file} changed" in capsys.readouterr().out or not old


def test_an_edit_before_copy_results(lab, capsys):
    main(["check", "labs/kde"])
    put(lab, density=DENSITY + "\n# more\n")
    assert main(["copy_results", "labs/kde", "points"]) == 0
    assert main(["copy_results", "labs/kde", "density"]) == 1
    assert "density.py changed since the last run" in capsys.readouterr().out


@pytest.mark.parametrize("points, why", [
    (POINTS.replace("self.X = [1, 2, 3, 4, helper.LAST]", "self.X = 1 / 0"), "ZeroDivisionError: division by zero (points.py, line 7)"),
    (POINTS.replace("self.X = [1, 2, 3, 4, helper.LAST]", "self.X = ..."), "set self.X"),
    (POINTS.replace("self.X = [1, 2, 3, 4, helper.LAST]", "raise SystemExit(3)"), "it ended Python, with exit code 3"),
])
def test_an_error_in_part_1_is_told_for_what_uses_it(lab, points, why):
    put(lab, points=points)
    assert main(["check", "labs/kde"]) == 1
    assert passed(lab) == {"n-points": False, "mean": False}
    assert f"draw: {why}" in said(lab) and "not reached. points_check: uses X" in said(lab)
    assert f"draw: {why}" in said(lab, "density"), "the density uses the points"
    assert set(record(lab)["uses"]) == {"n-points", "mean", "results_final/scatter.png"}


def test_a_mistake_in_part_2_does_not_block_part_1_or_reach_its_record(lab):
    put(lab, density=DENSITY.replace("x / total", "x / nothing"))
    assert main(["check", "labs/kde", "points"]) == 0
    assert "notes" not in record(lab)
    assert main(["check", "labs/kde", "density"]) == 1
    assert "fit: NameError" in said(lab, "density")


def test_a_failed_check_of_part_1_does_not_stop_part_2(lab):
    put(lab, points=POINTS.replace("[1, 2, 3, 4, helper.LAST]", "[1, 2]"))
    assert main(["check", "labs/kde"]) == 1
    assert "there are 2 points, not 5" in said(lab)
    assert passed(lab, "density") == {"sums-to-one": True} and (lab / "results/density.png").is_file()


def test_what_a_check_waits_for_makes_it_out_of_date(lab):
    """The check reads only self.d, which is not there because the points are not."""
    put(lab, points=POINTS.replace("self.X = [1, 2, 3, 4, helper.LAST]", "pass"))
    main(["check", "labs/kde"])
    assert "points.py" in record(lab, "density")["uses"]["sums-to-one"]


def test_a_file_that_python_cannot_read(lab, capsys):
    put(lab, density="class Density:\n    def fit(self:\n")
    assert main(["check", "labs/kde"]) == 1
    assert "the lab could not start: SyntaxError" in said(lab) and "(density.py, line 2)" in said(lab)
    assert {"points.py", "density.py", "helper.py"} <= set(record(lab)["files"]) and "uses" not in record(lab)
    main(["copy_results", "labs/kde"])
    put(lab, density=DENSITY)
    push(lab)
    capsys.readouterr()
    assert ready("labs/kde", "points") == 1
    assert "density.py changed" in capsys.readouterr().out


def test_missing_files(lab, capsys):
    (lab / "density.py").unlink()
    assert main(["check", "labs/kde"]) == 1
    assert "density.py was not found" in said(lab)
    put(lab, density="import not_there\n" + DENSITY)
    main(["check", "labs/kde"])
    out = capsys.readouterr().out
    assert "needs not_there, which is not installed" in out and "Install the package there" in out
    (lab / "lab_build.py").unlink()
    assert main(["check", "labs/kde"]) == 1
    assert "lab_build.py is missing" in capsys.readouterr().out


def test_a_step_that_never_ends_is_named(lab, world):
    d = copy.deepcopy(LAB)
    for p in d:
        p["checks"]["time_limit"] = 3
    course(world, lab, lab=d)
    put(lab, density=DENSITY.replace("total = sum(self.points.X)", "while True: pass"))
    assert main(["check", "labs/kde"]) == 1
    assert passed(lab) == {"n-points": True, "mean": True}
    assert "still running after 3 seconds, so it was stopped, in the step fit" in said(lab, "density")
    assert {"points.py", "density.py"} <= set(record(lab, "density")["files"])


def test_an_old_plot_is_not_left(lab, world, capsys):
    main(["check", "labs/kde"])
    put(lab, points=POINTS.replace("[1, 2, 3, 4, helper.LAST]", "1 / 0"), density=DENSITY.replace("def plot(self):", "def plot(self):\n        return"))
    main(["check", "labs/kde"])
    assert (lab / "results/scatter.png").is_file(), "it does not use the points"
    assert not (lab / "results/density.png").exists()
    course(world, lab, build=BUILD.replace('lab.add(FunctionStep("scatter", points.plot, files=["scatter.png"]))\n', ""))
    main(["check", "labs/kde"])
    assert not (lab / "results/scatter.png").exists()


def test_a_lab_that_is_newer_than_the_portals(lab, world, capsys):
    """The portal still has the lab as one program, so it asks for a function that is not there."""
    old = copy.deepcopy(LAB)
    for p in old:
        p["checks"].pop("steps")
        p["checks"]["function"] = "lab"
    world.portal.items = {p["title"]: question(p, "def lab(checks):\n    pass\n") for p in old}
    assert main(["check", "labs/kde"]) == 1
    out = capsys.readouterr().out
    assert "checks.py is not the version that the portal has" in out and "the portal may not have the change yet" in out


def test_instructions_are_not_in_the_record(lab, world):
    """Only the version of the checks differs, since that is a hash of the build file."""
    put(lab, points=POINTS.replace("os.urandom(8)", "bytes(8)"))
    main(["check", "labs/kde"])
    before = record(lab), record(lab, "density")
    build = BUILD.replace("import FunctionStep,", "import FunctionStep, InstructionStep,")
    for step, text in (("draw", "Write draw()"), ("fit", "Write fit()")):
        build = build.replace(f'lab.add(FunctionStep("{step}"', f'lab.add(InstructionStep("write_{step}", "{text}"))\nlab.add(FunctionStep("{step}"')
    course(world, lab, build=build)
    assert main(["check", "labs/kde"]) == 0
    after = record(lab), record(lab, "density")
    assert all(b.pop("checks") != a.pop("checks") for a, b in zip(after, before)) and after == before


def test_the_authors_mistakes(lab, world, capsys):
    for checks, build, why in [
        (CHECKS.replace('"mean"', '"median"'), BUILD, "it reports 'median', which is not in the lab's list"),
        (CHECKS.replace('"sums-to-one"', '"mean"'), BUILD, "it reports 'mean' twice"),
        (CHECKS, BUILD.replace("    lab.main()", "    pass"), "lab_build.py does not end with lab.main()"),
        (CHECKS, BUILD.replace('"fit"', '"draw"'), "two steps named 'draw'"),
    ]:
        course(world, lab, checks, build)
        assert main(["check", "labs/kde"]) == 1
        out = capsys.readouterr().out
        assert why in out and "tell your instructor" in out
        assert not (lab / "results/points.json").exists()


def test_a_check_that_nothing_reports_fails(lab, world):
    course(world, lab, checks=CHECKS.replace('c.that("mean"', 'len("mean") or c.that("mean"'))
    main(["check", "labs/kde"])
    assert passed(lab)["mean"] is False and "no step reported it" in said(lab)


@pytest.mark.parametrize("where", ["checks", "lab_build"])
def test_either_of_the_authors_files_is_part_of_the_version(lab, world, capsys, where):
    main(["check", "labs/kde"])
    submit(lab)
    new = {"checks": CHECKS, "build": BUILD}
    new["checks" if where == "checks" else "build"] += "\n# better\n"
    world.portal.items = items(LAB, **new)
    capsys.readouterr()
    assert ready("labs/kde") == 1
    assert "checks.py or lab_build.py is not the course's current one" in capsys.readouterr().out
    course(world, lab, **new)
    push(lab)
    assert ready("labs/kde") == 1
    assert "the lab's checks changed" in capsys.readouterr().out


SLOW = POINTS.replace("class Points:", "class Points:\n    def capture(self):\n"
                      "        open('ran.txt', 'a').write('once ')\n"
                      "        open('results/raw.txt', 'w').write(open('radio.json').read())\n")


def test_a_step_that_is_not_repeated(lab, world, capsys):
    course(world, lab, build=BUILD.replace('lab.add(FunctionStep("draw"', '''\
lab.add(FunctionStep("capture", points.capture, needs=["radio.json"], files=["raw.txt"]))
lab.add(FunctionStep("draw"''').replace('lab.add(FunctionStep("scatter", points.plot, files=["scatter.png"]))',
                                        'lab.add(FunctionStep("scatter", points.plot, needs=["raw.txt"], files=["scatter.png"]))'))
    put(lab, points=SLOW)
    (lab / "radio.json").write_text("{}")
    main(["check", "labs/kde"])
    assert "notes" not in record(lab)
    assert "radio.json" in record(lab)["uses"]["results_final/scatter.png"]
    first = (lab / "results/scatter.png").read_bytes()
    main(["check", "labs/kde"])
    assert (lab / "ran.txt").read_text() == "once " and (lab / "results/scatter.png").read_bytes() == first
    assert "scatter did not run again: scatter.png is up to date" in said(lab)
    assert "radio.json" in record(lab)["uses"]["results_final/scatter.png"]
    os.utime(lab / "radio.json", (time.time() + 1,) * 2)        # newer than the capture, whatever the disk's clock
    (lab / "radio.json").write_text('{"gain": 2}')
    main(["check", "labs/kde"])
    assert (lab / "ran.txt").read_text() == "once once "


def one_question():
    """The same lab as one question with two parts."""
    return [{"id": "kde", "title": "KDE", "labels": ["1", "2"],
             "files": [{**f, "id": f"{f['id']}{n}", "parts": [n]} for n, p in zip("12", LAB) for f in p["files"]],
             "checks": {**SPEC, "items": [{**c, "part": n} for n, p in zip("12", LAB) for c in p["checks"]["items"]]}}]


def test_parts_of_one_question(world, capsys):
    d = world.start("labs/kde", items(one_question()), {"checks.py": CHECKS, "lab_build.py": BUILD})
    for name, text in CODE.items():
        (d / name).write_text(text)
    main(["check", "labs/kde"])
    submit(d)
    put(d, density=DENSITY + "\n# more\n")
    push(d)
    capsys.readouterr()
    assert ready("labs/kde", "--part", "1") == 0
    assert ready("labs/kde", "--part", "2") == 1
    assert ready("labs/kde") == 1


def test_a_question_that_is_answered_elsewhere(lab):
    """Its checks are still the lab's, and not a mistake of the author's."""
    text = (lab / "responses.xml").read_text()
    head, _, tail = text.partition('qtag="Density"')
    (lab / "responses.xml").write_text(head + 'qtag="Density"' + tail.replace("<folder>.</folder>", "<folder></folder>", 1))
    main(["check", "labs/kde", "points"])
    assert passed(lab) == {"n-points": True, "mean": True} and not (lab / "results/density.json").exists()


def test_a_students_random_py_does_not_break_the_engine(lab):
    for name in ("random", "inspect", "pickle", "rules"):
        put(lab, **{name: "raise RuntimeError('mine')\n"})
    assert main(["check", "labs/kde"]) == 0


def test_check_and_the_build_file_agree(lab):
    """What `python lab_build.py` says of each check is what the record has."""
    import subprocess
    put(lab, points=POINTS.replace("helper.LAST]", "helper.LAST, 6]"))
    out = subprocess.run([sys.executable, "lab_build.py", "--keep-going"], cwd=lab, capture_output=True, text=True).stdout
    main(["check", "labs/kde"])
    assert {i: f"[ok]  {i}" in out for p in ("points", "density") for i in passed(lab, p)} == {**passed(lab), **passed(lab, "density")}


FUNCTIONS = '''
def points(checks):
    X = checks.run("points.py")["X"]
    checks.that("n-points", len(X) == 5, f"there are {len(X)} points, not 5")
'''


def test_a_lab_without_steps_gives_the_same_bytes_as_before(world):
    """The text of version 0.8.2."""
    spec = {"src": "checks.py", "function": "points", "time_limit": 20, "items": [{"id": "n-points", "description": ""}]}
    d = world.start("labs/kde", {"Points": question({"id": "points", "files": [{"id": "code", "path": "points.py"}],
                                                     "checks": spec}, FUNCTIONS)}, {"checks.py": FUNCTIONS})
    put(d, points="X = [1, 2]\n")
    main(["check", "labs/kde"])
    checks, code = (rules.file_hash("x.py", t.encode()) for t in (FUNCTIONS, "X = [1, 2]\n"))
    assert (d / "results/points.json").read_text(encoding="utf-8") == f'''{{
  "format": 1,
  "lab": "kde",
  "part": "points",
  "checks": "{checks}",
  "files": {{
    "points.py": "{code}"
  }},
  "results": [
    {{
      "id": "n-points",
      "passed": false,
      "note": "there are 2 points, not 5"
    }}
  ]
}}
'''


@pytest.mark.parametrize("change, why", [
    (lambda d: d[0]["checks"].update(function="points"), "cannot be run"),
    (lambda d: d[0]["checks"].pop("steps"), "cannot be run"),
    (lambda d: d[0]["checks"].update(steps="../x.py"), "not a path inside"),
    (lambda d: d[0]["checks"].update(steps="other.py"), "different build files"),
    (lambda d: d[1]["checks"]["items"].append({"id": "mean"}), "'mean' is in two questions"),
])
def test_a_lab_that_cannot_be_read(change, why):
    d = copy.deepcopy(LAB)
    rules.read_parts(d)
    change(d)
    with pytest.raises(rules.RuleError, match=why):
        rules.read_parts(d)


@pytest.mark.parametrize("uses", [1, "x", {"n-points": 3}, ["n-points"]])
def test_uses_that_a_student_broke(uses):
    part = rules.read_parts(LAB)[0]
    d = {"format": 1, "lab": "kde", "part": "points", "checks": "h", "files": {}, "results": [], "uses": uses}
    with pytest.raises(rules.RuleError, match="cannot be read"):
        rules.parse_results(json.dumps(d), part)


def test_a_result_that_does_not_say_what_it_was_made_from_may_be_old():
    part = rules.read_parts(LAB)[0]
    results = rules.Results("kde", "points", "h", {"points.py": "1", "density.py": "1"},
                            tuple(rules.CheckResult(c.id, True) for c in part.checks.items),
                            uses={"n-points": ("points.py",), "mean": ("points.py",)})
    assert results.out_of_date("h", {"points.py": "1", "density.py": "2"}) == []
    del results.uses["mean"]
    assert results.out_of_date("h", {"points.py": "1", "density.py": "2"}) == ["density.py"]
