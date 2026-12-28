"""Labs in parts, with checks that run. Real processes, and real git repositories."""
import json
import os
import re
import subprocess
import sys
import time

import pytest

from llmgrader_lab import parts, rules
from llmgrader_lab.cli import main
from test_lab import PNG, git, world  # noqa: F401  (world is a fixture)

LAB = {
    "format": 2, "lab": "kde", "title": "Lab: Density Estimation",
    "parts": [
        {"id": "points", "title": "Points",
         "files": [{"id": "code", "path": "lab.py", "alt": "lab.ipynb"},
                   {"id": "scatter", "path": "results_final/scatter.png"}],
         "checks": {"src": "checks.py", "function": "points", "time_limit": 20,
                    "items": [{"id": "n-points", "description": "There are 5 points"},
                              {"id": "mean", "description": "The mean is right"}]}},
        {"id": "width", "title": "Best width",
         "files": [{"id": "code", "path": "lab.py", "alt": "lab.ipynb"}, {"id": "readme", "path": "README.md"},
                   {"id": "plot", "path": "results_final/width.png"}],
         "checks": {"src": "checks.py", "function": "width", "time_limit": 20,
                    "items": [{"id": "best", "description": "The width is sensible"}]}},
    ],
}
CHECKS = '''
def points(checks):
    v = checks.run("lab.py")
    checks.that("n-points", len(v["X"]) == 5, f"there are {len(v['X'])} points, not 5")
    mean = sum(v["X"]) / len(v["X"])
    checks.that("mean", abs(mean - 3) < 1, f"the mean is {mean:.1f}, and about 3 is expected")

def width(checks):
    v = checks.run("lab.py")
    checks.that("best", 0.1 < v["best"] < 0.5, f"the best width is {v['best']}")
'''
# Each run draws other plots, as a program with no fixed seed does.
CODE = f'''
import os
X = [1, 2, 3, 4, 5]
best = 0.2
for name in ("scatter", "width"):
    with open(f"results/{{name}}.png", "wb") as f:
        f.write({PNG!r} + os.urandom(8))
'''


@pytest.fixture
def lab(world):  # noqa: F811
    """The student's folder, started and with working code."""
    source = world / "course/labs/kde"
    (source / "lab.json").write_text(json.dumps(LAB))
    (source / "checks.py").write_text(CHECKS)
    assert main(["start", "../course/labs/kde"]) == 0
    d = world / "work/labs/kde"
    (d / "lab.py").write_text(CODE)
    (d / "README.md").write_text("Why")
    return d


def push(d):
    git(d, "add", ".")
    git(d, "commit", "-m", "lab")
    git(d, "push", "-u", "origin", "main")


def record(d, part="points", where="results"):
    return json.loads((d / where / f"{part}.json").read_text(encoding="utf-8"))


def passed(d, part="points"):
    return {r["id"]: r["passed"] for r in record(d, part)["results"]}


def notes(d, part="points"):
    return " | ".join(r.get("note", "") for r in record(d, part)["results"])


def tree(d):
    return {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*") if p.is_file()}


def test_from_start_to_the_link(lab, capsys):
    assert (lab / ".gitignore").read_text() == "results/\n"
    capsys.readouterr()
    assert main(["check", "labs/kde", "--part", "1"]) == 0
    out = capsys.readouterr().out
    assert "[ok]  lab.py ran in" in out and "[ok]  results/scatter.png" in out
    assert "[ok]  n-points: There are 5 points" in out and "copy_results" in out and "--part 1" in out
    assert not (lab / "results_final").exists() and not (lab / "results/width.json").exists()

    assert main(["copy_results", "labs/kde", "--part", "1"]) == 0
    assert "scatter.png, points.json" in capsys.readouterr().out
    push(lab)
    assert main(["check", "labs/kde", "--part", "1", "--submit"]) == 0
    out = capsys.readouterr().out
    assert "results_final is up to date, with 2 of 2 checks passed" in out
    assert "https://github.com/stu/works/tree/main/labs/kde\n" in out
    tracked = subprocess.run(["git", "ls-files"], cwd=lab, capture_output=True, text=True).stdout.split()
    assert "results_final/points.json" in tracked and not [t for t in tracked if t.startswith("results/")]

    # The other part is not done, and this is said of the whole lab only.
    assert main(["check", "labs/kde", "--submit"]) == 1
    assert "results_final/width.json is not there" in capsys.readouterr().out


def test_submit_runs_nothing(lab):
    main(["check", "labs/kde"])
    main(["copy_results", "labs/kde"])
    push(lab)
    before = tree(lab)
    assert main(["check", "labs/kde", "--submit"]) == 0
    assert tree(lab) == before


def test_a_failed_check_is_shown_saved_and_can_be_submitted(lab, capsys):
    (lab / "lab.py").write_text(CODE.replace("[1, 2, 3, 4, 5]", "[8, 8, 8]"))
    assert main(["check", "labs/kde", "--part", "points"]) == 1
    out = capsys.readouterr().out
    assert "[FIX] n-points: there are 3 points, not 5" in out and "the mean is 8.0" in out
    assert main(["copy_results", "labs/kde", "--part", "points"]) == 0
    assert "Some checks failed in this run: n-points, mean" in capsys.readouterr().out
    push(lab)
    assert main(["check", "labs/kde", "--part", "1", "--submit"]) == 0
    assert "0 of 2 checks passed" in capsys.readouterr().out


def test_check_never_writes_to_results_final(lab):
    main(["check", "labs/kde"])
    main(["copy_results", "labs/kde"])
    before = tree(lab / "results_final")
    (lab / "lab.py").write_text(CODE.replace("[1, 2, 3, 4, 5]", "[8]"))
    main(["check", "labs/kde"])
    assert tree(lab / "results_final") == before


@pytest.mark.parametrize("path, says", [("lab.py", "lab.py changed"), ("checks.py", "the lab's checks changed"),
                                        ("results/scatter.png", "results_final/scatter.png changed")])
def test_copy_refuses_what_changed_after_the_run(lab, capsys, path, says):
    main(["check", "labs/kde", "--part", "1"])
    (lab / path).write_bytes((lab / path).read_bytes() + b"\n#")
    assert main(["copy_results", "labs/kde", "--part", "1"]) == 1
    assert says in capsys.readouterr().out
    assert not (lab / "results_final").exists()


def test_copy_with_no_run(lab, capsys):
    assert main(["copy_results", "labs/kde"]) == 1
    assert "First run: llmgrader_lab check" in capsys.readouterr().out


def test_submit_says_when_results_are_out_of_date(lab, capsys):
    main(["check", "labs/kde"])
    main(["copy_results", "labs/kde"])
    (lab / "README.md").write_text("A better answer")       # not something that ran
    push(lab)
    assert main(["check", "labs/kde", "--submit"]) == 0
    (lab / "lab.py").write_text(CODE + "# more\n")
    push(lab)
    capsys.readouterr()
    assert main(["check", "labs/kde", "--submit"]) == 1
    assert "results_final is out of date: lab.py changed" in capsys.readouterr().out


def test_running_one_part_leaves_the_others_results(lab):
    """The code makes every plot again on each run, from other random numbers."""
    main(["check", "labs/kde"])
    first = tree(lab / "results")
    main(["check", "labs/kde", "--part", "2"])
    after = tree(lab / "results")
    assert after["scatter.png"] == first["scatter.png"] and after["width.png"] != first["width.png"]
    assert main(["copy_results", "labs/kde"]) == 0


def test_a_plot_that_is_no_longer_made(lab, capsys):
    main(["check", "labs/kde", "--part", "1"])
    main(["copy_results", "labs/kde", "--part", "1"])
    (lab / "lab.py").write_text("X = [1, 2, 3, 4, 5]\nimport os; os.makedirs('plots'); "
                                "open('plots/scatter.png', 'wb').write(b'x')\n")
    capsys.readouterr()
    assert main(["check", "labs/kde", "--part", "1"]) == 1
    out = capsys.readouterr().out
    assert "results/scatter.png: the code did not make it. Is it plots/scatter.png?" in out
    assert main(["copy_results", "labs/kde", "--part", "1"]) == 0
    assert "Removed from results_final, since this run did not make it: scatter.png" in capsys.readouterr().out
    assert not (lab / "results_final/scatter.png").exists()


def test_two_runs_save_the_same_bytes(lab):
    (lab / "lab.py").write_text("X = [1, 2]\nclass Thing: pass\nraise ValueError(f'{Thing()} in {__file__}')\n")
    saved = []
    for _ in range(2):
        main(["check", "labs/kde", "--part", "1"])
        saved.append((lab / "results/points.json").read_bytes())
    text = saved[0].decode()
    assert saved[0] == saved[1] and b"\r" not in saved[0]
    assert "lab.py stopped at line 3: ValueError" in text and "0x..." in text
    assert str(lab.parent.parent.name) not in text and lab.as_posix() not in text and json.dumps(str(lab))[1:-1] not in text


def test_line_endings_do_not_make_results_old(lab):
    main(["check", "labs/kde"])
    main(["copy_results", "labs/kde"])
    for path in ("lab.py", "checks.py", "results_final/points.json"):
        text = (lab / path).read_bytes().replace(b"\r\n", b"\n")
        for ending in (b"\n", b"\r\n"):
            (lab / path).write_bytes(text.replace(b"\n", ending))
            part = rules.parse_lab(json.dumps(LAB)).parts[0]
            assert parts.out_of_date(lab, part, parts.saved(lab, part, True), final=True) == []


@pytest.mark.parametrize("code, says", [
    ("[1][5]\nX = [1, 2, 3, 4, 5]", "lab.py stopped at line 1: IndexError"),
    ("def f(:\n", "lab.py stopped at line 1: SyntaxError"),
    ("import sys; sys.exit(3)", "exit code 3"),
    ("input('?')", "EOFError"),
    ("Y = 1", "lab.py has no variable named X"),
    ("X = None", "this could not be checked: TypeError"),
    ("import no_such_package", "No module named 'no_such_package'"),
    ("import os; os._exit(1)", "Python itself crashed"),
])
def test_code_that_fails_is_a_failed_check(lab, code, says):
    (lab / "lab.py").write_text(code)
    assert main(["check", "labs/kde", "--part", "1"]) == 1
    assert says in notes(lab) and not any(passed(lab).values())


def test_a_later_part_that_is_not_written_does_not_fail_this_one(lab, capsys):
    (lab / "lab.py").write_text(CODE.replace("best = 0.2", "") + "print('trying')\nbest = guess\n")
    assert main(["check", "labs/kde", "--part", "1"]) == 0
    out = capsys.readouterr().out
    assert "lab.py stopped at line" in out and "name 'guess' is not defined" in out
    assert all(passed(lab).values()) and "guess" in record(lab)["notes"][0]
    assert main(["copy_results", "labs/kde", "--part", "1"]) == 0
    assert main(["check", "labs/kde", "--part", "2"]) == 1
    assert "no variable named best. lab.py stopped at line" in record(lab, "width")["results"][0]["note"]


def test_code_saved_just_before_the_run_is_fine_and_during_it_is_not(lab, capsys, monkeypatch):
    # The clock that Python reads can be behind the one that dates files.
    monkeypatch.setattr(time, "time", lambda: 0)
    (lab / "lab.py").write_text(CODE)
    assert main(["check", "labs/kde", "--part", "1"]) == 0
    (lab / "lab.py").write_text(CODE + "import time; time.sleep(0.1); open('lab.py', 'a').write('# more')\n")
    assert main(["check", "labs/kde", "--part", "1"]) == 1
    assert "saved while it was running" in capsys.readouterr().out


def test_code_that_never_ends_or_prints_without_end(lab, monkeypatch, capsys):
    (lab / "lab.json").write_text(json.dumps(LAB).replace('"time_limit": 20', '"time_limit": 3'))
    # What it started has to end too.
    (lab / "lab.py").write_text("import subprocess, sys\n"
                                "subprocess.Popen([sys.executable, '-c', \"import time; time.sleep(6); open('alive', 'w')\"])\n"
                                "while True: print('x' * 1000)\n")
    began = time.monotonic()
    assert main(["check", "labs/kde", "--part", "1"]) == 1
    assert time.monotonic() - began < 15
    assert "still running after 3 seconds" in notes(lab)
    assert len(capsys.readouterr().out) < 5000
    time.sleep(6)
    assert not (lab / "alive").exists()


def test_what_the_code_printed_is_shown_when_it_stops(lab, capsys):
    (lab / "lab.py").write_text("print('loss is 7')\n1/0\n")
    main(["check", "labs/kde", "--part", "1"])
    assert "loss is 7" in capsys.readouterr().out
    assert "loss is 7" not in (lab / "results/points.json").read_text()


def test_students_files_do_not_break_the_runner(lab):
    for name in ("json", "random", "types", "rules", "cli"):
        (lab / f"{name}.py").write_text("raise RuntimeError('mine')\n")
    (lab / "helper.py").write_text("N = 5\n")
    (lab / "lab.py").write_text("from helper import N\nX = list(range(1, N + 1))\n")
    main(["check", "labs/kde", "--part", "1"])
    assert all(passed(lab).values()), notes(lab)
    # A module of the student's counts as part of the code.
    assert set(record(lab)["files"]) == {"lab.py", "helper.py"}
    (lab / "helper.py").write_text("N = 6\n")
    assert main(["copy_results", "labs/kde", "--part", "1"]) == 1


def test_a_notebook(lab):
    (lab / "lab.py").unlink()
    cells = [{"cell_type": "markdown", "source": "# X = 0"},
             {"cell_type": "code", "source": ["%matplotlib inline\n", "X = [1, 2, 3]\n", "!pip list"], "outputs": []},
             {"cell_type": "code", "source": "%%bash\nexit 1"},
             {"cell_type": "code", "source": "%%time\nX += [4, 5]\ndisplay(X)"}]
    (lab / "lab.ipynb").write_text(json.dumps({"cells": cells}))
    main(["check", "labs/kde", "--part", "1"])
    assert all(passed(lab).values()), notes(lab)
    # Opening it and saving it changes its outputs, and not the work.
    cells[1]["outputs"], cells[1]["execution_count"] = [{"text": "new"}], 9
    (lab / "lab.ipynb").write_text(json.dumps({"cells": cells}, indent=1))
    assert main(["copy_results", "labs/kde", "--part", "1"]) == 0
    cells[1]["source"] = "X = [1]"
    (lab / "lab.ipynb").write_text(json.dumps({"cells": cells}))
    assert main(["copy_results", "labs/kde", "--part", "1"]) == 1


@pytest.mark.parametrize("body, says", [
    ('checks.that("typo", True)', "'typo', which is not in the lab's list"),
    ('checks.that("mean", True); checks.that("mean", True)', "'mean' twice"),
    ('with checks.attempt("mean"): checks.that("typo", True)', "'typo'")])
def test_a_mistake_of_the_authors_is_not_the_students(lab, capsys, body, says):
    (lab / "checks.py").write_text(f"def points(checks):\n    {body}\n")
    assert main(["check", "labs/kde", "--part", "1"]) == 1
    out = capsys.readouterr().out
    assert says in out and "tell your instructor" in out and not (lab / "results/points.json").exists()


def test_the_other_ways_to_check(lab):
    (lab / "checks.py").write_text('''def points(checks):
    v = checks.run("lab.py")
    checks.note("a remark")
    checks.fraction("n-points", 0.999, "one is off")
    with checks.attempt("mean"):
        v["f"](1)
''')
    (lab / "lab.py").write_text("def f(x):\n    raise KeyError('no')\n")
    main(["check", "labs/kde", "--part", "1"])
    assert "99% passed. one is off" in notes(lab) and "it raised KeyError: 'no'" in notes(lab)
    assert record(lab)["notes"] == ["a remark"]


def test_part_names(lab, capsys):
    for name in ("2", "width", "best WIDTH"):
        assert main(["check", "labs/kde", "--part", name]) == 0
    assert main(["check", "labs/kde", "--part", "3"]) == 2
    assert "2  Best width" in capsys.readouterr().err


def test_a_newer_copy_of_the_lab_brings_its_checks(lab, world, capsys):  # noqa: F811
    main(["check", "labs/kde"])
    (world / "course/labs/kde/checks.py").write_text(CHECKS + "\n# stricter\n")
    assert main(["start", "../course/labs/kde"]) == 0
    assert "stricter" in (lab / "checks.py").read_text() and (lab / "lab.py").read_text() == CODE
    assert main(["copy_results", "labs/kde"]) == 1


def test_a_part_with_files_and_no_checks(lab, capsys):
    d = json.loads(json.dumps(LAB))
    del d["parts"][0]["checks"]
    (lab / "lab.json").write_text(json.dumps(d))
    assert main(["copy_results", "labs/kde", "--part", "1"]) == 1
    assert main(["check", "labs/kde", "--part", "1"]) == 1
    (lab / "results").mkdir(exist_ok=True)
    (lab / "results/scatter.png").write_bytes(PNG)
    assert main(["check", "labs/kde", "--part", "1"]) == 0
    assert main(["copy_results", "labs/kde", "--part", "1"]) == 0
    push(lab)
    assert main(["check", "labs/kde", "--part", "1", "--submit"]) == 0


def test_parts_with_nothing_to_run_are_checked_as_before(lab, capsys):
    d = {**LAB, "parts": [{"id": "one", "files": [{"id": "code", "path": "lab.py"}]},
                          {"id": "two", "files": [{"id": "readme", "path": "README.md"}]}]}
    (lab / "lab.json").write_text(json.dumps(d))
    push(lab)
    (lab / "README.md").unlink()
    assert main(["check", "labs/kde", "--part", "1"]) == 0
    assert main(["check", "labs/kde"]) == 1
    assert main(["copy_results", "labs/kde"]) == 2


@pytest.mark.parametrize("change, says", [
    (lambda d: d["parts"][1].update(id="points"), "same id"),
    (lambda d: d["parts"][1]["files"].append({"id": "s", "path": "results_final/scatter.png"}), "belongs to two parts"),
    (lambda d: d["parts"][0]["files"].append({"id": "s", "path": "results_final/points.json"}), "cannot be listed"),
    (lambda d: d["parts"][0]["checks"].update(items=[]), "cannot be run"),
    (lambda d: d["parts"][0]["checks"].update(src="../checks.py"), "not a path inside"),
    (lambda d: d["parts"][0].update(id="A/b"), "lowercase"),
    (lambda d: d.update(format=3), "Upgrade")])
def test_bad_parts(change, says):
    d = json.loads(json.dumps(LAB))
    change(d)
    with pytest.raises(rules.RuleError, match=re.escape(says)):
        rules.parse_lab(json.dumps(d))


@pytest.mark.parametrize("text", ["", "[]", "{}", "[" * 100_000, '{"format": 1, "part": "width"}',
                                  '{"format":1,"part":"points","checks":"x","files":{},"results":[{"id":"mean","passed":"yes"}]}'])
def test_results_that_a_student_broke(text):
    with pytest.raises(rules.RuleError, match="cannot be read"):
        rules.parse_results(text, rules.parse_lab(json.dumps(LAB)).parts[0])


def test_edited_results_hold_only_what_the_lab_asks_for():
    part = rules.parse_lab(json.dumps(LAB)).parts[0]
    text = json.dumps({"format": 1, "lab": "kde", "part": "points", "checks": "x", "files": {"../../secret": "h"},
                       "results": [{"id": "mean", "passed": True, "note": "a\nb" + "c" * 999}, {"id": "extra", "passed": True}]})
    found = rules.parse_results(text, part)
    assert [(r.id, r.passed) for r in found.results] == [("n-points", False), ("mean", True)]
    assert "\n" not in found.results[1].note and len(found.results[1].note) <= rules.MAX_NOTE_CHARS


def test_the_runner_is_in_the_package():
    done = subprocess.run([sys.executable, "-c", "import llmgrader_lab.runner"], capture_output=True, env=os.environ)
    assert done.returncode == 0
