"""A lab in steps (plans/lab_steps.md)."""
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from llmgrader_lab import steps
from llmgrader_lab.steps import Checks, Config, FunctionStep, GradeStep, InstructionStep, Lab, LabError, LabStep, load


class Points:
    def draw(self):
        """Draw the points

        More about it."""
        self.X = [1, 2, 3]

    def double(self):
        self.X2 = [2 * x for x in self.X]


class Density:
    def __init__(self, points):
        self.points = points

    def grid(self):
        self.G = [0, 1]

    def fit(self):
        self.d = [x + g for x in self.points.X2 for g in self.G]


class LabChecks:
    def __init__(self, points, density, good=True):
        self.points, self.density, self.good = points, density, good

    def points_check(self):
        c = Checks()
        c.that("count", len(self.points.X) == 3, "wrong count", ok="3 points")
        c.that("double", self.points.X2[0] == 2 and self.good, "X2 is wrong")
        return c

    def density_check(self):
        c = Checks()
        c.that("sum", sum(self.density.d) > 0 and len(self.points.X) == 3 and self.good, "bad sum")
        return c


def make(folder, *functions, **options):
    """A lab with a step for each function, named after it."""
    lab = Lab(folder)
    for f in functions:
        lab.add(FunctionStep(f.__name__, f, **options.get(f.__name__, {})))
    return lab


def states(lab, **config):
    return {o.name: o.state for o in lab.run(Config(**config))}


@pytest.fixture
def parts():
    p = Points()
    return p, Density(p)


# ------------------------------------------------------------------ what holds what back

def test_all_steps_run_and_say_what_they_used(tmp_path, parts, capsys):
    p, d = parts
    out = make(tmp_path, p.draw, p.double, LabChecks(p, d).points_check, d.grid, d.fit).run()
    assert [o.state for o in out] == ["ok"] * 5
    assert [o.uses for o in out] == [(), ("draw",), ("draw", "double"), (), ("double", "grid")]
    assert out[0].sets == ("X",)
    text = capsys.readouterr().out
    assert "[ran]   draw: no error\n" in text
    assert "[ok]    points_check\n    [ok]  count: 3 points\n    [ok]  double\n" in text


def test_a_failed_check_holds_back_only_what_uses_its_variables(tmp_path, parts, capsys):
    p, d = parts
    lab = make(tmp_path, p.draw, p.double, LabChecks(p, d, good=False).points_check, d.grid, d.fit)
    assert states(lab) == dict(draw="ok", double="ok", points_check="FIX", grid="ok", fit="wait")
    assert "[wait]  fit: uses X2, so fix points_check first" in capsys.readouterr().out
    assert states(lab, keep_going=True)["fit"] == "ok"


def test_a_check_is_only_about_what_was_set_since_the_check_before(tmp_path, parts):
    """density_check also reads points.X, which points_check passed."""
    p, d = parts
    good, bad = LabChecks(p, d), LabChecks(p, d, good=False)

    def uses_points():
        return str(p.X)

    lab = make(tmp_path, p.draw, p.double, good.points_check, d.grid, d.fit, bad.density_check, uses_points)
    assert states(lab)["density_check"] == "FIX"
    assert states(lab)["uses_points"] == "ok"


def test_what_waits_names_the_step_to_fix(tmp_path, parts, capsys):
    class Chain:
        def one(self):
            self.a = 1
            raise ValueError("bad")

        def two(self):
            self.b = 1
            self.b += self.a

        def three(self):
            self.c = self.b

    c = Chain()
    assert states(make(tmp_path, c.one, c.two, c.three)) == dict(one="FIX", two="wait", three="wait")
    assert "three: uses b, so fix one first" in capsys.readouterr().out


def test_except_in_the_students_code_does_not_hide_a_wait(tmp_path, parts):
    p, d = parts

    went_on = []

    def broad():
        try:
            return str(p.X2)
        except Exception:
            went_on.append(1)

    def bare():
        try:
            return str(p.X2)
        except:  # noqa: E722
            return "hidden"

    lab = make(tmp_path, p.draw, p.double, LabChecks(p, d, good=False).points_check, broad, bare)
    assert (states(lab)["broad"], states(lab)["bare"]) == ("wait", "wait")
    assert not went_on


def test_a_variable_that_is_not_there(tmp_path, parts, capsys):
    """It waits if a step of the same object is not done. If not, the name is wrong."""
    class Unwritten:
        def angles(self):
            pass

        def use(self):
            return self.theta

    class Typo:
        def set(self):
            self.theta = 1

        def use(self):
            return self.tehta

    u, t = Unwritten(), Typo()
    assert states(make(tmp_path, u.angles, u.use)) == dict(angles="TODO", use="wait")
    assert states(make(tmp_path, t.set, t.use)) == dict(set="ok", use="FIX")
    text = capsys.readouterr().out
    assert "use: uses theta, which is not set yet" in text and "AttributeError" in text and "tehta" in text


def test_a_second_run_starts_afresh(tmp_path, parts):
    p, d = parts
    lab = make(tmp_path, p.draw, p.double, d.grid, d.fit)
    lab.run()
    lab.steps.pop(0)
    assert states(lab) == dict(double="FIX", grid="ok", fit="wait")


# ----------------------------------------------------------------------- not written yet

def test_todo(tmp_path, capsys):
    class Skeleton:
        def nothing(self):
            """Only a docstring"""

        def named(self):
            self.theta = ...
            self.phi = ...

        def use(self):
            return self.theta

        def refuses(self):
            raise NotImplementedError

        def prints(self):
            print("the peak is 3")

        def plot(self):
            pass

    s = Skeleton()
    lab = make(tmp_path, s.nothing, s.named, s.use, s.refuses, s.prints, s.plot, plot=dict(files="a.png"))
    assert states(lab, keep_going=True) == dict(nothing="TODO", named="TODO", use="wait", refuses="TODO", prints="ok", plot="TODO")
    text = capsys.readouterr().out
    assert "[TODO]  named: set self.theta, self.phi" in text
    assert "[TODO]  plot: it has not made a.png yet" in text


def test_a_change_in_place_is_a_change(tmp_path, parts):
    class Loss:
        def make(self):
            self.x = [1, 2]
            self.seen = {}

        def scale(self):
            self.x[0] = 5

        def by_dict(self):
            vars(self)["y"] = 1

        def check(self):
            c = Checks()
            c.that("x", self.x[0] == 0)
            return c

        def reads(self):
            return self.x[0]

    s = Loss()
    out = make(tmp_path, s.make, s.scale, s.by_dict, s.reads).run()
    assert [o.state for o in out] == ["ok"] * 4
    assert out[1].sets == ("x",) and out[2].sets == ("y",) and out[3].uses == ("scale",)
    assert load("scale", tmp_path) == {"x": [5, 2]}
    assert load("make", tmp_path) == {"x": [1, 2], "seen": {}}


def test_a_numpy_change_in_place(tmp_path):
    np = pytest.importorskip("numpy")

    class A:
        def make(self):
            self.x, self.file = np.zeros((2, 3), complex), np.ones(2)

        def change(self):
            self.x[0, 0] = 1j

    a = A()
    assert make(tmp_path, a.make, a.change).run()[1].sets == ("x",)
    saved = load("make", tmp_path)
    assert saved["x"].shape == (2, 3) and saved["x"][0, 0] == 0 and saved["file"].tolist() == [1, 1]
    assert load("change", tmp_path)["x"][0, 0] == 1j


# ------------------------------------------------------------------------------ messages

def test_an_error_has_its_line_and_no_traceback(tmp_path):
    (tmp_path / "work.py").write_text("class W:\n    def f(self):\n        return self.g()\n    def g(self):\n        return [][1]\n")
    (tmp_path / "lab_build.py").write_text(textwrap.dedent("""
        from llmgrader_lab.steps import FunctionStep, Lab
        from work import W
        lab = Lab()
        lab.add(FunctionStep("f", W().f))
        lab.main()
        """))
    done = cli(tmp_path)
    assert done.returncode == 1 and done.stdout == "[FIX]   f: IndexError: list index out of range (work.py, line 5)\n"
    assert "Traceback" not in done.stderr
    debug = cli(tmp_path, "--debug")
    assert 'work.py", line 5, in g' in debug.stderr


def test_a_check_that_cannot_finish_keeps_what_it_found(tmp_path, parts, capsys):
    p, d = parts

    def shape_check():
        c = Checks()
        c.that("count", len(p.X) == 3)
        c.that("deep", p.X[0][0] == 1)
        return c

    def uses():
        return str(p.X)

    out = make(tmp_path, p.draw, shape_check, uses).run()
    assert [o.state for o in out] == ["ok", "FIX", "wait"]
    assert [r.id for r in out[1].checks.results] == ["count"]
    assert "this could not be checked: TypeError" in capsys.readouterr().out


def test_text_and_exit(tmp_path, capsys):
    def says():
        return "2.0 s recorded"

    def ends():
        sys.exit(3)

    assert states(make(tmp_path, says, ends)) == dict(says="ok", ends="FIX")
    text = capsys.readouterr().out
    assert "[ran]   says: 2.0 s recorded" in text and "it ended Python, with exit code 3" in text


def test_a_new_kind_of_step(tmp_path, capsys):
    class Power(LabStep):
        def run(self, config):
            return config.params["power"]

        def completion_text(self, result):
            return f"{result} dBm"

    lab = Lab(tmp_path)
    lab.add(Power("power"))
    lab.run(Config(params={"power": 10}))
    assert "[ran]   power: 10 dBm" in capsys.readouterr().out


def test_checks():
    c = Checks()
    assert c.that("a", 1, "wrong", ok="fine") is True
    c.fraction("half", .5, "see row 3")
    with c.attempt("calls"):
        raise ValueError("no")
    c.note("by the way")
    assert not c.passed
    assert str(c).splitlines() == ["[ok]  a: fine", "[FIX] half: 50% passed. see row 3", "[FIX] calls: it raised ValueError: no", "by the way"]
    with pytest.raises(LabError, match="twice"):
        c.that("a", True)


def test_a_debugger_that_shows_a_variable_changes_nothing(tmp_path, parts):
    """debugpy reads the variables of self in the step's own thread, from its own files. Tried with the real one in 2026-12."""
    p, d = parts
    shown = {}
    exec(compile("def show(o):\n    return o.X2", os.path.join("x", "pydevd_resolver.py"), "exec"), shown)

    def paused():
        shown["show"](p)
        return "went on"

    out = make(tmp_path, p.draw, p.double, LabChecks(p, d, good=False).points_check, paused).run()
    assert (out[3].state, out[3].uses) == ("ok", ())


# --------------------------------------------------------------------------------- files

class Figure:
    def __init__(self, text="new"):
        self.text = text

    def savefig(self, path):
        Path(path).write_text(self.text)


def test_files(tmp_path, capsys):
    made = []

    def plot():
        return Figure()

    def writes():
        if made:
            Path("results/sub/b.txt").write_text("b")
        return "written"

    lab = make(tmp_path, plot, writes, plot=dict(files="a.png"), writes=dict(files=["sub/b.txt"]))
    (tmp_path / "results" / "sub").mkdir(parents=True)
    (tmp_path / "results" / "sub" / "b.txt").write_text("old")
    assert states(lab) == dict(plot="ok", writes="FIX")           # the old file does not count
    assert "it did not make sub/b.txt" in capsys.readouterr().out
    assert not (tmp_path / "results" / "sub" / "b.txt").exists()
    assert (tmp_path / "results" / "a.png").read_text() == "new"
    made.append(1)
    assert states(lab)["writes"] == "ok"


class Radio:
    """The steps count their runs in a class variable, which no step can lose."""
    runs, fail = 0, False

    def capture(self):
        Radio.runs += 1
        Path("results/c.txt").write_text(f"capture {Radio.runs}")
        if Radio.fail:
            raise OSError("no radio")
        return "done"

    def read(self):
        self.iq = Path("results/c.txt").read_text()


def age(path, seconds):
    t = time.time() - seconds
    os.utime(path, (t, t))


@pytest.fixture
def radio(tmp_path):
    Radio.runs, Radio.fail = 0, False
    (tmp_path / "radio.json").write_text("{}")
    age(tmp_path / "radio.json", 100)
    r = Radio()
    lab = make(tmp_path, r.capture, r.read, capture=dict(needs=["radio.json"], files=["c.txt"]))
    lab.steps[0].source = code = tmp_path / "radio.py"
    code.write_text("")
    age(code, 100)
    return lab, tmp_path


def test_a_step_with_needs_runs_only_when_it_must(radio):
    lab, folder = radio
    out = folder / "results" / "c.txt"
    assert states(lab) == dict(capture="ok", read="ok")
    assert states(lab) == dict(capture="saved", read="ok") and load("read", folder) == {"iq": "capture 1"}
    for changed in ("radio.json", "radio.py"):          # what it needs, and its own code
        age(out, 50)
        assert states(lab)["capture"] == "saved"
        age(folder / changed, 0)
        assert states(lab)["capture"] == "ok"
        age(folder / changed, 100)
    assert Radio.runs == 3
    out.unlink()
    assert states(lab)["capture"] == "ok"
    assert states(lab, redo=("capture",))["capture"] == "ok"
    assert Radio.runs == 5


def test_half_a_result_is_not_current(radio):
    lab, folder = radio
    Radio.fail = True
    assert states(lab) == dict(capture="FIX", read="FIX")
    assert not (folder / "results" / "c.txt").exists()
    Radio.fail = False
    assert states(lab) == dict(capture="ok", read="ok")


def test_a_step_that_can_be_skipped_shares_only_files(tmp_path, capsys):
    class R:
        def setup(self):
            self.fc = 1

        def reads(self):
            Path("results/a").write_text(str(self.fc))

        def sets(self):
            Path("results/b").write_text("b")
            self.n = 1

    r = R()
    lab = make(tmp_path, r.setup, r.reads, r.sets, reads=dict(needs=[], files="a"), sets=dict(needs=[], files="b"))
    for _ in range(2):                                  # and it does not count as current the next time
        assert states(lab) == dict(setup="ok", reads="FIX", sets="FIX")
    text = capsys.readouterr().out
    assert "it uses self.fc" in text and "it sets self.n" in text


def test_a_need_that_an_earlier_step_makes(tmp_path, capsys):
    good = []

    def first():
        if good:
            Path("results/a").write_text("a")
        return "x"

    def second():
        Path("results/b").write_text(Path("results/a").read_text())

    lab = make(tmp_path, first, second, first=dict(files="a"), second=dict(needs="a", files="b"))
    assert states(lab) == dict(first="FIX", second="wait")
    assert "second: needs a, so fix first first" in capsys.readouterr().out
    good.append(1)
    assert states(lab) == dict(first="ok", second="ok")
    lab.steps[1].needs = ("no.json",)
    assert states(lab)["second"] == "FIX"


def test_what_cannot_be_saved_is_named(tmp_path, capsys):
    class A:
        def make(self):
            self.f, self.n = lambda: 1, 2

    out = make(tmp_path, A().make).run()
    assert out[0].state == "ok" and out[0].not_saved == ("f",)
    assert load("make", tmp_path) == {"n": 2}
    with pytest.raises(FileNotFoundError, match="named 'other'"):
        load("other", tmp_path)


# -------------------------------------------------------------------- the author's mistakes

def test_mistakes_in_the_build_file(tmp_path):
    def f():
        return Figure()

    def step(name="f", **options):
        return FunctionStep(name, f, **options)

    for name, options, message in [("a b", {}, "not a name"), ("f", dict(needs="x"), "no files"), ("f", dict(files="../x"), "mistake in files"),
                                   ("f", dict(files="results/x"), "already in results"), ("f", dict(files="steps/x"), "for the variables")]:
        with pytest.raises(LabError, match=message):
            step(name, **options)
    with pytest.raises(LabError, match="cannot be called"):
        FunctionStep("f", 3)
    lab = Lab(tmp_path)
    lab.add(step(files="x"))
    with pytest.raises(LabError, match="two steps"):
        lab.add(step())
    with pytest.raises(LabError, match="both make x"):
        lab.add(step("g", files="x"))
    with pytest.raises(LabError, match="no step named"):
        lab.run(Config(through="z"))
    with pytest.raises(LabError, match="returns a figure"):
        make(tmp_path, f).run()

    class Slots:
        __slots__ = ("x",)

        def go(self):
            self.x = 1

    with pytest.raises(LabError, match="ordinary Python class"):
        make(tmp_path, Slots().go)


# ----------------------------------------------------------------------- the command line

def cli(folder, *args, cwd=None):
    env = {**os.environ, "PYTHONPATH": str(Path(steps.__file__).parents[1])}
    return subprocess.run([sys.executable, str(folder / "lab_build.py"), *args], cwd=cwd or folder, env=env, text=True, capture_output=True)


def test_the_command(tmp_path):
    lab = tmp_path / "lab"
    lab.mkdir()
    (lab / "points.py").write_text(textwrap.dedent('''
        class Points:
            def draw(self):
                """Draw the points"""
                self.X = open("data.txt").read()
            def plot(self):
                """Plot them"""
        '''))
    (lab / "data.txt").write_text("1 2")
    (lab / "lab_build.py").write_text(textwrap.dedent("""
        from llmgrader_lab.steps import FunctionStep, Lab
        from points import Points
        p = Points()
        lab = Lab()
        lab.add(FunctionStep("draw", p.draw))
        lab.add(FunctionStep("plot", p.plot))
        if __name__ == "__main__":
            lab.main()
        """))
    assert cli(lab, "--list").stdout == "  runs  draw  Draw the points\n  runs  plot  Plot them\n"
    done = cli(lab, "--through", "draw", cwd=tmp_path)            # from any folder
    assert (done.returncode, done.stdout) == (0, "[ran]   draw: no error\n\nNext:   plot\n        Run it with --through plot\n")
    assert load("draw", lab) == {"X": "1 2"} and not (tmp_path / "results").exists()
    done = cli(lab)
    assert (done.returncode, done.stdout) == (1, "[ran]   draw: no error\n[TODO]  plot: it has not set anything yet\n")
    assert "invalid choice" in cli(lab, "--through", "nothing").stderr


def test_a_description_in_place_of_the_docstring(tmp_path):
    p = Points()
    assert FunctionStep("draw", p.draw).description == "Draw the points"
    assert FunctionStep("draw", p.draw, description="Make them").description == "Make them"


def guided(folder, good=True):
    """Two parts, with an instruction for each, and one that nothing can confirm."""
    p = Points()
    d = Density(p)
    c = LabChecks(p, d, good)
    lab = Lab(folder)
    lab.add(InstructionStep("write_points", "Write draw() and double()"))
    for f in (p.draw, p.double, c.points_check):
        lab.add(FunctionStep(f.__name__, f))
    lab.add(InstructionStep("explain", """
        Explain it in README.md
        In two sentences"""))
    lab.add(GradeStep("grade_points", "Points"))
    lab.add(InstructionStep("choose", "Choose a grid"))
    lab.add(InstructionStep("write_fit", "Write fit()"))
    for f in (d.grid, d.fit, c.density_check):
        lab.add(FunctionStep(f.__name__, f))
    return lab


def names(found):
    return tuple([s.name for s in part] for part in found)


def test_a_figure_that_is_not_returned(tmp_path, capsys):
    class Plots:
        def show(self):
            self.drawn = 1

        def write(self):
            self.text = 1

    p = Plots()
    make(tmp_path, p.show, p.write, show=dict(files="a.png"), write=dict(files="a.csv")).run()
    out = capsys.readouterr().out
    assert "[FIX]   show: it did not make a.png. Return the figure from show()\n" in out
    assert "[FIX]   write: it did not make a.csv\n" in out


def test_a_wait_names_the_step_that_sets_the_variable(tmp_path, capsys):
    class Radio:
        def first(self):
            self.x = 1 / 0

        def loss(self):
            self.scale = 1 / 0
            self.loss_db = 3

        def other(self):
            self.y = 1 / 0

        def show(self):
            return self.loss_db

        def dynamic(self):
            return getattr(self, "named_nowhere")

    r = Radio()
    lab = make(tmp_path, r.first, r.loss, r.other, r.show, r.dynamic)
    out = {o.name: o for o in lab.run()}
    assert out["show"].text == "uses loss_db, which is not set yet. See loss" and out["show"].uses == ("loss",)
    assert out["dynamic"].text.endswith("See first and loss and other"), "none of them says that it sets it"


def test_a_check_that_waits_before_its_first_result_is_one_line(tmp_path, capsys):
    class Unwritten(Points):
        def draw(self):
            self.X = ...

    p = Unwritten()
    make(tmp_path, p.draw, LabChecks(p, Density(p)).points_check).run()
    assert "[wait]  points_check: uses X, which is not set yet\n" in capsys.readouterr().out


def test_grade_cannot_be_shortened(tmp_path, capsys):
    lab = steps.Lab()
    lab.add(steps.GradeStep("grade_it"))
    with pytest.raises(SystemExit) as e:
        lab.main(["--gra", "grade_it"])
    assert e.value.code == 2 and "unrecognized arguments" in capsys.readouterr().err


def test_an_instruction_has_no_outcome(tmp_path):
    lab = guided(tmp_path)
    done = lab.run()
    assert [o.name for o in done] == ["draw", "double", "points_check", "grade_points", "grid", "fit", "density_check"]
    assert names(lab.to_do(done)) == (["explain"], []), "all is done, and nothing can confirm explain"
    assert lab.run(Config(through="write_points")) == []
    with pytest.raises(LabError, match="the instruction 'a' has no text"):
        InstructionStep("a", "  \n")


def test_what_to_do_next(tmp_path, monkeypatch):
    lab = guided(tmp_path, good=False)
    assert names(lab.to_do(lab.run())) == ([], ["write_points"]), "a failed check leads back to its instruction"
    assert names(lab.to_do(lab.run(Config(keep_going=True)))) == ([], ["write_points"])
    lab = guided(tmp_path)
    for through, want in (("write_points", ([], ["write_points"])), ("draw", ([], ["double"])), ("double", ([], ["points_check"])),
                          ("fit", (["explain"], ["density_check"])),
                          ("points_check", (["explain"], ["choose", "write_fit"])), ("write_fit", (["explain"], ["choose", "write_fit"])),
                          ("density_check", (["explain"], []))):
        assert names(lab.to_do(lab.run(Config(through=through)))) == want, through
    def fit(self):
        """Not written"""

    monkeypatch.setattr(Density, "fit", fit)
    lab = guided(tmp_path)
    assert names(lab.to_do(lab.run())) == (["explain"], ["choose", "write_fit"])


def test_a_step_that_ran_is_not_called_ok(tmp_path, capsys):
    lab = guided(tmp_path)
    lab.main(["--through", "draw"])
    out = capsys.readouterr().out
    assert "[ran]   draw" in out and "[ok]" not in out
    assert out.endswith("\n\nNext:   double\n        Run it with --through double\n")
    lab.main(["--through", "points_check"])
    out = capsys.readouterr().out
    assert "[ran]   double" in out and "[ok]    points_check" in out


def test_a_failure_before_every_instruction(tmp_path):
    def first():
        raise ValueError("no data")

    lab = make(tmp_path, first)
    lab.add(InstructionStep("write", "Write it"))
    lab.add(FunctionStep("draw", Points().draw))
    assert lab.to_do(lab.run()) == ([], []), "no instruction is about it"


def test_the_command_says_what_to_do(tmp_path, capsys):
    lab = guided(tmp_path)
    lab.main(["--list"])
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "  YOU   write_points   Write draw() and double()" and out[1] == "  runs  draw           Draw the points"
    assert out[4] == "  YOU   explain        Explain it in README.md" and out[5].startswith("  paid  grade_points   Have the portal")
    lab.main(["--through", "points_check"])
    assert capsys.readouterr().out.endswith("""
[note]  explain: Explain it in README.md
        In two sentences

Next:   choose
        Choose a grid
        write_fit
        Write fit()
""")
    with pytest.raises(SystemExit):
        guided(tmp_path, good=False).main([])
    assert capsys.readouterr().out.endswith("\n\nNext:   write_points\n        Write draw() and double()\n")
    with pytest.raises(SystemExit):
        lab.main(["--redo", "explain"])
    assert "invalid choice" in capsys.readouterr().err


def test_it_needs_only_the_standard_library():
    src = str(Path(steps.__file__).parents[1])
    code = f"import sys; sys.path.insert(0, {src!r}); import llmgrader_lab.steps"
    subprocess.run([sys.executable, "-I", "-S", "-c", code], check=True)
