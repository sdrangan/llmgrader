"""A grade step of a lab in steps (plans/lab_steps.md), as a student runs it: python lab_build.py --grade <step>."""
import io
import os
import subprocess
import sys

import pytest

from conftest import KEY, lab as question, push
from llmgrader_lab import grade
from llmgrader_lab.cli import main
from llmgrader_lab.steps import Config, FunctionStep, GradeStep, Lab, LabError, StepFailed
from test_check_steps import BUILD, CHECKS, CODE, DENSITY, LAB, POINTS, one_question, passed, put, record
from test_steps import Points

GRADED = BUILD.replace("import FunctionStep,", "import FunctionStep, GradeStep,").replace(
    'lab.add(FunctionStep("fit"', '''lab.add(GradeStep("grade_points", question="Points"))
lab.add(FunctionStep("fit"''').replace('\nif __name__', '''lab.add(GradeStep("grade_all"))

if __name__''')


def begin(world, build=GRADED, parts=LAB, sources=("folder",), more=None):
    d = world.start("labs/kde", {**{p["title"]: question(p, [CHECKS, build], sources) for p in parts}, **(more or {})},
                    {"checks.py": CHECKS, "lab_build.py": build})
    for name, text in CODE.items():
        (d / name).write_text(text)
    return d


@pytest.fixture
def lab(loose, capsys):
    """Its files are uploaded, so it needs no Git."""
    d = begin(loose)
    capsys.readouterr()
    return d


def run(d, *options, **how):
    # A process of its own has none of conftest's changes. So it must not reach GitHub, where stu/works does not exist.
    offline = {"HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9"}
    return subprocess.run([sys.executable, "lab_build.py", *options], cwd=d, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", env={**os.environ, **offline, "PYTHONIOENCODING": "utf-8"}, **how)


def test_a_grade_is_only_given_when_it_is_asked_for(lab, fake):
    before = len(fake.asked)
    done = run(lab)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "[skip]  grade_points: to have it graded, add --grade grade_points\n" in done.stdout
    assert run(lab, "--through", "grade_points").returncode == 0
    assert "Have the portal grade Points. Paid" in run(lab, "--list").stdout
    assert fake.started == [] and len(fake.asked) == before, "the portal is not even asked"
    assert main(["check", "labs/kde"]) == 0
    assert fake.started == [] and "notes" not in record(lab)


def test_from_the_step_to_a_grade(lab, fake):
    done = run(lab, "--grade", "grade_points", "--yes")
    assert done.returncode == 0, done.stdout + done.stderr
    (fields, files), = fake.started
    assert fields["qtag"] == "Points" and fields["part_label"] == "all"
    assert set(files) == {"points.py", "helper.py", "results_final/scatter.png", "results_final/points.json"}
    out = done.stdout
    order = [out.index(t) for t in ("[ok]  n-points", "Copied to results_final", "To grade on", "Points: 8 of 10", "Label the axes.",
                                    "[ok]    grade_points: graded")]
    assert order == sorted(order)
    assert "To submit them, run" not in out and "To have it graded" not in out and "fit" not in out
    assert KEY not in out + done.stderr


def test_nothing_is_paid_for_twice(lab, fake):
    run(lab, "--grade", "grade_points", "--yes")
    other = lab / "density.py"
    other.write_text(DENSITY + "\n# more\n")         # of the other question
    # A new plot is new work, and this one differs in every run.
    put(lab, points=POINTS.replace("os.urandom(8)", "bytes(8)"))
    assert run(lab, "--grade", "grade_points", "--yes").returncode == 0 and len(fake.started) == 2
    done = run(lab, "--grade", "grade_points", "--yes")
    assert done.returncode == 0 and "not graded again" in done.stdout and len(fake.started) == 2


def test_a_grade_without_a_question_is_of_the_labs_questions(loose, fake):
    d = begin(loose, more={"Typed": {"required": True, "tools": [], "question_text": "Why?", "parts": [
        {"part_label": "all", "points": 1}], "preferred_tier": None, "preferred_model_resolved": None}})
    (d / "typed.md").write_text("Because")
    assert run(d, "--grade", "grade_all", "--yes").returncode == 0
    assert [f["qtag"] for f, _ in fake.started] == ["Points", "Density"]


def test_one_part_of_a_question(loose, fake):
    build = GRADED.replace('question="Points"', 'question="KDE", part="1"')
    d = begin(loose, build, one_question())
    assert run(d, "--grade", "grade_points", "--yes").returncode == 0
    (fields, files), = fake.started
    assert fields["part_label"] == "1" and "README.md" not in files


def test_it_asks_before_a_payment(lab, fake):
    done = run(lab, "--grade", "grade_points")
    assert done.returncode == 1 and fake.started == []
    assert "[FIX]   grade_points: Nothing was graded. To go on without being asked, add --yes" in done.stdout
    assert "Traceback" not in done.stderr
    assert "Traceback" not in run(lab, "--grade", "grade_points", "--debug").stderr


def test_an_input_that_only_looks_like_a_terminal(monkeypatch):
    """As NUL does on Windows."""
    monkeypatch.setattr("sys.stdin", type("Nul", (io.StringIO,), {"isatty": lambda self: True})(""))
    with pytest.raises(grade.Stop, match="Nothing was graded. To go on without being asked, add --yes"):
        grade.agreed(1)
    assert grade.lower_is_wanted("Points", {"points": 2, "max_points": 2}, {"points": 1, "max_points": 2}) is False


def test_work_that_fails_a_check_can_be_graded(lab, fake):
    put(lab, points=POINTS.replace("[1, 2, 3, 4, helper.LAST]", "[1, 2]"))
    done = run(lab, "--grade", "grade_points", "--yes")
    assert done.returncode == 0 and "[FIX] n-points: there are 2 points, not 5" in done.stdout
    assert len(fake.started) == 1 and passed(lab)["n-points"] is False


def test_a_lab_on_github_has_to_be_pushed_first(world, fake, capsys):
    d = begin(world, sources=("github",))
    head = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=d, capture_output=True, text=True).stdout
    done = run(d, "--grade", "grade_points", "--yes")
    assert done.returncode == 1 and "Not ready, so not graded: Points" in done.stdout and fake.started == []
    assert subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=d, capture_output=True, text=True).stdout == head
    assert not subprocess.run(["git", "diff", "--cached", "--name-only"], cwd=d, capture_output=True, text=True).stdout
    put(d, points=POINTS.replace("os.urandom(8)", "bytes(8)"))
    run(d, "--grade", "grade_points", "--yes")
    push(d)
    done = run(d, "--grade", "grade_points", "--yes")
    assert done.returncode == 0 and len(fake.started) == 1
    assert "Could not tell whether the repository is public" in done.stdout


@pytest.mark.parametrize("change, why", [
    (lambda d: (d / "responses.xml").unlink(), "There is no responses.xml here"),
    (lambda d: (d / "lab_build.py").write_text(GRADED.replace('question="Points"', 'question="Pints"')), "There is no question 'Pints'"),
    (lambda d: (d / "responses.xml").write_text((d / "responses.xml").read_text().replace("<folder>.", "<folder>other", 1)),
     "does not say that 'Points' is answered with this folder"),
    (lambda d: (d / "lab_build.py").write_text(GRADED.replace('"fit"', '"draw"')), "two steps named"),
])
def test_what_stops_it_costs_nothing(lab, fake, change, why):
    change(lab)
    done = run(lab, "--grade", "grade_points", "--yes")
    assert done.returncode and why in done.stdout + done.stderr and fake.started == []


def test_checks_that_cannot_run_cost_nothing(lab, fake):
    (lab / "checks.py").write_text(CHECKS.replace('"mean"', '"median"'))
    done = run(lab, "--grade", "grade_points", "--yes")
    assert done.returncode == 1 and "tell your instructor" in done.stdout and "Nothing was graded" in done.stdout
    assert fake.started == []


def test_the_portal_cannot_be_reached(lab, fake):
    fake.server.shutdown()
    fake.server.server_close()
    done = run(lab, "--grade", "grade_points", "--yes")
    assert done.returncode == 1 and "[FIX]   grade_points: " in done.stdout and "Traceback" not in done.stdout + done.stderr


@pytest.mark.parametrize("options", [["--grade", "draw"], ["--grade"], ["--yes"], ["--grade", "grade_points", "--through", "draw"],
                                     ["--grade", "grade_points", "--redo", "draw"]])
def test_options_that_do_not_fit(lab, fake, options):
    assert run(lab, *options).returncode == 2 and fake.started == []


def test_a_lab_with_no_grade_step_has_no_such_option(tmp_path, capsys):
    lab = Lab(tmp_path)
    lab.add(FunctionStep("draw", Points().draw))
    with pytest.raises(SystemExit):
        lab.main(["--help"])
    assert "--grade" not in capsys.readouterr().out
    with pytest.raises(LabError, match="no grade step named 'draw'"):
        lab.run(Config(grade="draw"))
    with pytest.raises(LabError, match="has to name its question"):
        GradeStep("g", part="1")


def test_the_config_reaches_the_step(tmp_path, monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(grade, "from_step", lambda *a: asked.append(a) or 0)
    p, lab = Points(), Lab(tmp_path)
    lab.add(FunctionStep("draw", p.draw))
    lab.add(GradeStep("g", "Points", "1"))
    out = lab.run(Config(grade="g", yes=True))
    assert asked == [(tmp_path.resolve(), "Points", "1", True)] and [o.state for o in out] == ["ok"]
    assert [o.state for o in lab.run()] == ["ok", "skip"] and len(asked) == 1


def test_a_step_can_say_why_it_failed(tmp_path, capsys):
    def capture():
        raise StepFailed("the radio is not plugged in")

    lab = Lab(tmp_path)
    lab.add(FunctionStep("capture", capture))
    lab.run()
    assert capsys.readouterr().out == "[FIX]   capture: the radio is not plugged in\n"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no pty")
@pytest.mark.parametrize("answer, paid", [("y", 1), ("n", 0)])
def test_the_question_can_be_answered_in_a_terminal(lab, fake, answer, paid):
    import pty
    ours, theirs = pty.openpty()
    child = subprocess.Popen([sys.executable, "lab_build.py", "--grade", "grade_points"], cwd=lab, stdin=theirs, stdout=theirs,
                             stderr=theirs)
    os.close(theirs)
    out = b""
    while True:
        try:
            more = os.read(ours, 4096)
        except OSError:         # how Linux says that the other end is closed
            break
        if not more:
            break
        out += more
        if out.endswith(b"Go on? [y/N] "):
            os.write(ours, answer.encode() + b"\n")
    os.close(ours)
    assert child.wait() == 1 - paid, out.decode()
    assert len(fake.started) == paid
