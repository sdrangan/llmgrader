"""A lab in steps (plans/lab_steps.md). The author's build file lists them, and the student runs it:

    lab = Lab()
    lab.add(InstructionStep("write_draw", "Complete the TODOs in draw(), in points.py"))
    lab.add(FunctionStep("draw", points.draw))
    lab.add(FunctionStep("points_check", checks.points_check))
    lab.main()

An `InstructionStep` is what the student does, and the other steps are what the lab does. Those are methods of an ordinary class, with the lab's variables in ``self``. Nobody declares what a step uses or
sets: `Lab` watches the objects while a step runs. It imports only the standard library, and the student's files
import nothing from it.
"""
from __future__ import annotations

import argparse
import ast
import dis
import functools
import hashlib
import inspect
import os
import pickle
import re
import shutil
import sys
import textwrap
import traceback
import zipfile
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .rules import RESULTS, RuleError, clean_path

STEPS = "steps"                         # in RESULTS: the variables that each step set
DEBUGGERS = re.compile(r"[\\/](pydevd|debugpy|_pydevd?_\w+|pdb\.py|bdb\.py)")

OK, FIX, TODO, WAIT, SAVED, SKIP = "ok", "FIX", "TODO", "wait", "saved", "skip"
FIGURES = (".png", ".jpg", ".jpeg", ".pdf", ".svg")
#: What is not a failure.
GOOD = (OK, SAVED, SKIP)

Key = tuple[int, str]                   # a variable: the id of a watched object, and the attribute's name


class LabError(Exception):
    """The author's build file has a mistake."""


class StepFailed(Exception):
    """A step did not work, and this says why. The message is for the student, and is printed as it is."""


class _Wait(BaseException):
    """Stops a step that reads what a failed one is about. Not an Exception, so that a student's
    ``except Exception`` lets it through."""


@dataclass
class Config:
    """What `Lab.run` gives to every step."""
    through: str | None = None          # the last step to run. None for all of them
    keep_going: bool = False            # also run what uses a failed result
    redo: tuple[str, ...] = ()          # steps to run even if their files are current
    debug: bool = False                 # let an error in a step through, for a debugger
    grade: str | None = None            # run this `GradeStep`, and nothing else
    yes: bool = False                   # do not ask before a paid grade
    params: dict = field(default_factory=dict)          # the lab's own settings


@dataclass
class Check:
    id: str
    passed: bool
    text: str = ""


class Checks:
    """What a check method fills in and returns."""

    def __init__(self):
        self.results: list[Check] = []
        self.notes: list[str] = []
        if _running:
            _running[-1].checks.append(self)            # so that an error later in the method does not lose it

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results)

    def that(self, id: str, passed, note: str = "", *, ok: str = "") -> bool:
        """Pass if *passed*. *note* says what is wrong, and *ok* what is right."""
        if any(r.id == id for r in self.results):
            raise LabError(f"the check '{id}' is reported twice")
        passed = bool(passed)
        self.results.append(Check(id, passed, str(ok if passed else note)))
        return passed

    def fraction(self, id: str, frac: float, note: str = "", *, ok: str = "") -> float:
        """Pass if *frac* is 1, and say how far it got if not."""
        frac = min(1.0, max(0.0, float(frac)))
        self.that(id, frac >= 1.0, f"{int(frac * 100)}% passed" + (f". {note}" if note else ""), ok=ok)
        return frac

    @contextmanager
    def attempt(self, id: str, *, ok: str = ""):
        """Pass if the block raises nothing. For calls into the student's code."""
        try:
            yield
        except LabError:
            raise
        except Exception as e:
            self.that(id, False, f"it raised {type(e).__name__}: {e}")
        else:
            self.that(id, True, ok=ok)

    def note(self, message: str) -> None:
        """Say something that is not a pass or a fail."""
        self.notes.append(str(message))

    def __str__(self) -> str:
        return "\n".join([f"{'[ok]' if r.passed else '[FIX]':5} {r.id}" + (f": {r.text}" if r.text else "")
                          for r in self.results] + self.notes)


# ----------------------------------------------------------------------- the steps

class LabStep(ABC):
    """One step of a lab. *files* are in RESULTS. With *needs*, it runs only if one of its files is missing, or
    older than a file that it needs."""

    def __init__(self, name: str, *, files=(), needs=None):
        self.name = name
        self.files = _paths(name, "files", files)
        self.needs = None if needs is None else _paths(name, "needs", needs)
        if not re.fullmatch(r"\w[\w-]*", name):
            raise LabError(f"'{name}' is not a name for a step. Use letters, digits, _ and -")
        if self.needs is not None and not self.files:
            raise LabError(f"the step '{name}' has needs and no files, so nothing says whether it is current")

    @abstractmethod
    def run(self, config: Config) -> Any:
        """Do the step. See `Lab` for what may be returned."""

    def completion_text(self, result: Any) -> str:
        """What to print when it is done. Only words: `Lab` decides whether it passed."""
        return "no error" if result is None else str(result)

    description = ""                    # for --list
    source: Path | None = None          # the file with the step's own code
    target: object = None               # the object whose method it is


class FunctionStep(LabStep):
    """Calls a function or a bound method, with no arguments. Without *description*, `--list` shows the first line of
    its docstring."""

    def __init__(self, name: str, function, *, files=(), needs=None, description: str | None = None):
        super().__init__(name, files=files, needs=needs)
        if not callable(function):
            raise LabError(f"the step '{name}' was given {function!r}, which cannot be called")
        self.function = function
        while isinstance(function, functools.partial):
            function = function.func
        if inspect.ismethod(function) and not isinstance(function.__self__, type):
            self.target = function.__self__
        code = getattr(inspect.unwrap(function), "__code__", None)
        self.source = Path(code.co_filename).resolve() if code and os.path.isfile(code.co_filename) else None
        self.description = (inspect.getdoc(function) or "").partition("\n")[0] if description is None else str(description)

    def run(self, config: Config) -> Any:
        return self.function()


class InstructionStep(LabStep):
    """Says what the student has to do. Nothing runs, so it has no outcome: the steps after it, up to the next
    instruction, show whether it is done."""

    def __init__(self, name: str, text: str):
        super().__init__(name)
        self.text = textwrap.dedent(str(text)).strip()
        if not self.text:
            raise LabError(f"the instruction '{name}' has no text")
        self.description = self.text.partition("\n")[0]

    def run(self, config: Config) -> None:
        """Nothing to run."""


class GradeStep(LabStep):
    """Has the portal grade one question of the lab, or one part of it, or without *question* all of the lab's
    questions. Only `Config.grade` runs it, since it costs money."""

    def __init__(self, name: str, question: str | None = None, part: str | None = None):
        super().__init__(name)
        if part is not None and question is None:
            raise LabError(f"the step '{name}' names a part, so it has to name its question too")
        self.question, self.part = question, part
        what = f"{question or 'the lab'}" + (f", part {part}" if part is not None else "")
        self.description = f"Have the portal grade {what}. Paid, and only with --grade {name}"

    def run(self, config: Config) -> str:
        from . import grade                     # only now: nothing else here needs the portal
        from .common import Stop
        try:
            if grade.from_step(Path.cwd(), self.question, self.part, config.yes):
                raise StepFailed("not everything was graded. See above")
        except (Stop, RuleError) as e:
            raise StepFailed(str(e)) from e
        return "graded. See above"


def _paths(name: str, what: str, paths) -> tuple[str, ...]:
    paths = (paths,) if isinstance(paths, (str, os.PathLike)) else tuple(paths)
    try:
        paths = tuple(clean_path(os.fspath(p)) for p in paths)
    except RuleError as e:
        raise LabError(f"the step '{name}' has a mistake in {what}: {e}") from e
    if what == "files":
        for p in paths:
            if p.split("/")[0] in (RESULTS, STEPS):
                raise LabError(f"the step '{name}' cannot make {p}. Its files are already in {RESULTS}/, and "
                               f"{RESULTS}/{STEPS}/ is for the variables")
    return paths


@dataclass
class Outcome:
    """What happened to one step."""
    name: str
    state: str
    text: str = ""
    checks: Checks | None = None
    sets: tuple[str, ...] = ()          # the variables that it set
    uses: tuple[str, ...] = ()          # the earlier steps whose variables or files it used
    not_saved: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()       # the lab's files that this came from: code and needs, its own and those of `uses`
    paid: bool = False                  # a grade

    @property
    def good(self) -> bool:
        return self.state in GOOD

    @property
    def why(self) -> str:
        """The text without the lines of the checks."""
        return self.text.removeprefix(str(self.checks or "")).strip()

    def __str__(self) -> str:
        # That a step ran does not say that it is right, so only a check and a grade print [ok].
        checked = self.paid or self.checks and self.checks.results
        head = f"{f'[{self.state}]' if self.state != OK or checked else '[ran]':7} {self.name}"
        if not str(self.checks or ""):
            out = head + (f": {self.text}" if self.text else "")
        else:
            out = head + "".join(f"\n    {line}" for line in self.text.splitlines())
        return out + (f"\n    (not saved: {', '.join(self.not_saved)})" if self.not_saved else "")


# --------------------------------------------------------------------- one step's run

class _Call:
    """What one step reads, sets and prints while it runs."""

    def __init__(self, lab: Lab, step: LabStep):
        self.lab, self.step = lab, step
        self.reads: dict[Key, str | None] = {}          # and a digest, to see a change in place
        self.sets: dict[Key, None] = {}                 # in order
        self.checks: list[Checks] = []
        self.touched: set[int] = set()                  # the watched objects that it read anything of
        self.printed = False
        self.wait = ""                  # why it cannot go on. A bare ``except:`` in the code cannot hide it
        self.missing: tuple[AttributeError, object, str] | None = None
        self.after: list[str] = []      # the steps that may set what is missing


#: The step that runs now, last. Only a step that runs a lab itself makes it longer than one.
_running: list[_Call] = []

#: A list while runner.py loads a build file. `Lab.main` then adds its lab and params to it, and runs nothing.
hosted: list[tuple[Lab, dict]] | None = None


def _digest(value) -> str | None:
    """Tells whether a value was changed in place. None if it can't be, or if that can't be told."""
    try:
        if type(value).__module__.partition(".")[0] == "numpy" and hasattr(value, "tobytes"):
            if not value.dtype.hasobject:
                return hashlib.blake2b(value.tobytes()).hexdigest() + str((value.shape, value.dtype))
            value = value.tolist()
        if isinstance(value, (list, dict, set, bytearray)):
            return hashlib.blake2b(pickle.dumps(value)).hexdigest()
    except Exception:
        pass
    return None


def _debugger_reads() -> bool:
    """Whether a debugger is reading the variable, to show it, and not the step's own code."""
    f = sys._getframe(2)
    while f is not None and f.f_code is not Lab._call.__code__:
        if DEBUGGERS.search(f.f_code.co_filename):
            return True
        f = f.f_back
    return False


def _watching(cls: type) -> type:
    """A subclass that tells the running step's `_Call` what is read and set."""

    class Watched(cls):
        def __getattribute__(self, name):
            call = _running[-1] if _running else None
            if call is None or name[:2] == "__":
                return super().__getattribute__(name)
            call.touched.add(id(self))
            try:
                value = super().__getattribute__(name)
            except AttributeError as e:
                call.missing = e, self, name
                raise
            call.lab._read(call, (id(self), name), value)
            return value

        def __setattr__(self, name, value):
            super().__setattr__(name, value)
            if _running:
                _running[-1].sets[id(self), name] = None

    Watched.__name__, Watched.__qualname__ = cls.__name__, cls.__qualname__
    Watched.__module__, Watched.__doc__ = cls.__module__, cls.__doc__
    return Watched


class _Out:
    """Standard output that notes whether a step printed anything."""

    def __init__(self, stream, call: _Call):
        self._stream, self._call = stream, call

    def write(self, text) -> int:
        self._call.printed = self._call.printed or bool(text)
        return self._stream.write(text)

    def __getattr__(self, name):
        return getattr(self._stream, name)


# --------------------------------------------------------------------------- the lab

class Lab:
    """The steps of a lab, in order.

    A step may return nothing, a line of text, a figure (saved as its one file) or a `Checks`. It fails if it raises
    an error, if a check fails, or if one of its files is not there. Then a later step waits if it reads a variable that
    the failed step set. For a check, it is a variable that the check read and that was set since the check before it."""

    def __init__(self, folder: str | os.PathLike | None = None):
        if folder is None:              # the folder of the build file
            file = sys._getframe(1).f_globals.get("__file__")
            folder = os.path.dirname(os.path.abspath(file)) if file else os.getcwd()
        self.folder = Path(folder).resolve()
        self.steps: list[LabStep] = []
        self._objects: dict[int, tuple[object, type, type]] = {}        # with its class, and the watching one
        self._classes: dict[type, type] = {}
        self._start: dict[int, dict] | None = None      # the objects' variables before the first run

    def add(self, step: LabStep) -> LabStep:
        if any(s.name == step.name for s in self.steps):
            raise LabError(f"there are two steps named '{step.name}'")
        made = {f: s.name for s in self.steps for f in s.files}
        for f in step.files:
            if f in made:
                raise LabError(f"the steps '{made[f]}' and '{step.name}' both make {f}")
        if step.target is not None and id(step.target) not in self._objects:
            self._watch(step.target)
        self.steps.append(step)
        return step

    def _watch(self, target: object) -> None:
        cls = type(target)
        watched = self._classes.setdefault(cls, None) or _watching(cls)
        self._classes[cls] = watched
        try:
            vars(target)
            target.__class__ = watched              # try it now, so that the author sees the problem
            target.__class__ = cls
        except TypeError as e:
            raise LabError(f"{cls.__name__} is not an ordinary Python class, so its variables cannot be followed") from e
        self._objects[id(target)] = target, cls, watched

    # ------------------------------------------------------------------ all steps

    def run(self, config: Config | None = None, report=functools.partial(print, flush=True)) -> list[Outcome]:
        """Run the steps, and give *report* what happened to each. Starts afresh if it is called again."""
        config = config or Config()
        names = [s.name for s in self.steps]
        for name in (*config.redo, *([config.through] if config.through else [])):
            if name not in names:
                raise LabError(f"there is no step named '{name}'")
        # `check` runs the whole lab afresh, and that run is the one that is graded.
        steps = self.steps if config.grade is None else [s for s in self.steps if s.name == config.grade]
        if config.grade is not None and not (steps and isinstance(steps[0], GradeStep)):
            raise LabError(f"there is no grade step named '{config.grade}'")
        if self._start is None:
            self._start = {i: dict(vars(o)) for i, (o, _, _) in self._objects.items()}
        for i, (o, _, _) in self._objects.items():
            vars(o).clear()
            vars(o).update(self._start.get(i, {}))
        self._config = config
        self._maker: dict[Key, str] = {}        # the step that set each variable
        self._bad: dict[Key, str] = {}          # variables not to build on, and the step to fix
        self._fresh: set[Key] = set()           # set since the last check
        self._out: dict[str, Outcome] = {}
        self._imports: dict[Path, set[Path]] = {}
        back = os.getcwd()
        os.chdir(self.folder)
        try:
            for step in steps:
                if not isinstance(step, InstructionStep):
                    self._touched: set[int] = set()
                    outcome = self._out[step.name] = self._step(step)
                    outcome.sources, outcome.paid = self._sources(step, outcome), isinstance(step, GradeStep)
                    report(outcome)
                if step.name == config.through:
                    break
        finally:
            os.chdir(back)
        return list(self._out.values())

    def to_do(self, done: list[Outcome]) -> tuple[list[InstructionStep], list[LabStep]]:
        """After a run: instructions that no step can confirm, and then what is next: instructions to follow, or the
        step that --through did not reach, such as the check of what was just written."""
        out, groups = {o.name: o for o in done}, [([], [])]
        for s in self.steps:
            if isinstance(s, InstructionStep):
                if groups[-1][1] or not groups[-1][0]:
                    groups.append(([], []))
                groups[-1][0].append(s)
            elif isinstance(s, GradeStep):
                if groups[-1][0] and not groups[-1][1]:     # so the instructions after it are other ones
                    groups.append(([], []))
            else:
                groups[-1][1].append(s)
        notes = []
        for instructions, steps in groups:
            ran = [out[s.name] for s in steps if s.name in out]
            if not all(o.good for o in ran):
                return notes, instructions          # none, if the step to fix comes before all instructions
            if instructions and not steps:
                notes += instructions
            elif instructions and not ran:          # not reached, with --through
                return notes, instructions
            elif len(ran) < len(steps):
                return notes, steps[len(ran):][:1]
        return notes, []

    def _read(self, call: _Call, key: Key, value) -> None:
        """A step's code reads a variable. Raises _Wait if it is one that must not be built on."""
        if key in call.sets or key in call.reads and not call.wait:
            return
        if key not in self._maker or _debugger_reads():
            return
        if key in self._bad and (value is ... or not self._config.keep_going):
            call.wait = call.wait or (f"uses {key[1]}, which is not set yet" if value is ...
                                      else f"uses {key[1]}, so fix {self._bad[key]} first")
            call.reads.setdefault(key, None)
            raise _Wait
        call.reads.setdefault(key, _digest(value))

    # ------------------------------------------------------------------- one step

    def _step(self, step: LabStep) -> Outcome:
        if isinstance(step, GradeStep) and self._config.grade != step.name:
            return Outcome(step.name, SKIP, f"to have it graded, add --grade {step.name}")
        results = Path(RESULTS)
        files = [results / f for f in step.files]
        makers = {f: s.name for s in self.steps[:self.steps.index(step)] for f in s.files}
        needs = {n: results / n if n in makers else Path(n) for n in step.needs or ()}
        used = list(dict.fromkeys(makers[n] for n in needs if n in makers))

        def cannot(state, text):
            for f in files:             # they are not of this run
                f.unlink(missing_ok=True)
            return Outcome(step.name, state, text, uses=tuple(used))

        for n, path in needs.items():
            maker = self._out.get(makers.get(n, ""))
            if maker and not maker.good and not (self._config.keep_going and path.exists()):
                return cannot(WAIT, f"needs {n}, so fix {maker.name} first")
            if not path.exists():
                return cannot(FIX, f"needs {n}, which is not in the lab's folder")
        if step.needs is not None and step.name not in self._config.redo and _current(files, [*needs.values(), step.source]):
            return Outcome(step.name, SAVED, f"{', '.join(step.files)} {'is' if len(files) == 1 else 'are'} up to date",
                           uses=tuple(used))

        for f in files:                 # so that an old plot is not taken for a new one
            f.unlink(missing_ok=True)
            f.parent.mkdir(parents=True, exist_ok=True)
        saved = results / STEPS / step.name
        if saved.is_dir():
            shutil.rmtree(saved)
        call, state = _Call(self, step), ""
        try:
            state, text, checks = self._call(step, call, files)
            sets, reads = self._changes(call)
            self._touched = call.touched
            used += [n for n in dict.fromkeys([*(self._maker[k] for k in reads), *call.after]) if n not in used]
            if step.needs is not None and state == OK and (sets or reads):
                # It would be skipped, though the variable changed, or without setting it.
                state = FIX
                name = [*sets, *reads][0][1]
                text = (f"it sets self.{name}, which would be missing when this step is skipped. Pass it on in a file"
                        if sets else f"it uses self.{name}, and would be skipped even if that changed. Read it from a file "
                        "that this step needs")
        finally:
            if step.needs is not None and state != OK:
                for f in files:         # half a result must not look current
                    f.unlink(missing_ok=True)

        for key in sets:
            self._maker[key] = step.name
            self._bad.pop(key, None)
        self._fresh.update(sets)
        if state != OK:
            root = next((self._bad[k] for k in reads if k in self._bad), step.name) if state == WAIT else step.name
            about = [k for k in reads if k in self._fresh] if checks and state == FIX else []
            self._bad.update(dict.fromkeys([*sets, *about], root))
        if checks and state != WAIT:
            self._fresh.clear()
        return Outcome(step.name, state, text, checks, tuple(dict.fromkeys(k[1] for k in sets)), tuple(used),
                       self._save(saved, sets))

    def _call(self, step: LabStep, call: _Call, files: list[Path]) -> tuple[str, str, Checks | None]:
        """Run a step's code. Returns its state, the text to print, and its checks."""
        before = {i: dict(vars(o)) for i, (o, _, _) in self._objects.items()}
        out, error, result = sys.stdout, None, None
        for o, _, watched in self._objects.values():
            o.__class__ = watched
        _running.append(call)
        sys.stdout = _Out(out, call)
        try:
            result = step.run(self._config)
        except _Wait:
            pass
        except LabError:
            raise
        except (Exception, SystemExit) as e:
            if self._config.debug and not call.wait and not isinstance(e, StepFailed):
                raise
            error = e
        finally:
            _running.pop()
            if isinstance(sys.stdout, _Out):
                sys.stdout = out
            for o, cls, _ in self._objects.values():
                o.__class__ = cls
        for i, (o, _, _) in self._objects.items():      # such as vars(self)["x"] = 1
            for name, value in vars(o).items():
                if name not in before[i] or before[i][name] is not value:
                    call.sets[i, name] = None

        checks = result if isinstance(result, Checks) else None
        if (error or call.wait) and call.checks and call.checks[-1].results:
            checks = call.checks[-1]
        if not call.wait and call.missing and error is call.missing[0]:
            call.after = self._not_done(call.missing[1], call.missing[2])
            if call.after:
                call.wait = f"uses {call.missing[2]}, which is not set yet. See {' and '.join(call.after)}"
        if call.wait:
            return WAIT, "\n".join(filter(None, [str(checks or ""), call.wait])), checks
        if isinstance(error, NotImplementedError):
            return TODO, str(error) or "it is not written yet", checks
        if isinstance(error, StepFailed):
            return FIX, str(error), checks
        if error is not None:
            text = describe(error, self.folder)
            if call.checks:             # a check that did not get to its end still says which variables it is about
                checks = checks or call.checks[-1]
                text = "\n".join(filter(None, [str(checks), f"this could not be checked: {text}"]))
            return FIX, text, checks

        unset = [name for i, name in call.sets if i in self._objects and vars(self._objects[i][0]).get(name) is ...]
        if unset:
            return TODO, f"set {', '.join(f'self.{n}' for n in unset)}", None
        if hasattr(result, "savefig"):
            if len(files) != 1:
                raise LabError(f"the step '{step.name}' returns a figure, so it needs one name in files, to save it as")
            result.savefig(files[0])
            plt = sys.modules.get("matplotlib.pyplot")
            if plt and isinstance(result, plt.Figure):
                plt.close(result)
            result = None
        lost = [f.relative_to(RESULTS).as_posix() for f in files if not f.is_file()]
        hint = ""
        if len(files) == len(lost) == 1 and files[0].suffix.lower() in FIGURES and isinstance(step, FunctionStep):
            hint = f". Return the figure from {getattr(step.function, '__name__', 'the function')}()"
        idle = not call.sets and result is None and not call.printed and not self._changes(call)[0]
        if idle and (lost or not files):
            return TODO, f"it has not made {' or '.join(lost)} yet{hint}" if lost else "it has not set anything yet", None
        if lost:
            return FIX, "\n".join(filter(None, [str(checks or ""), f"it did not make {' or '.join(lost)}{hint}"])), checks
        return OK if not checks or checks.passed else FIX, step.completion_text(result), checks

    def _changes(self, call: _Call) -> tuple[list[Key], list[Key]]:
        """The variables that a step set or changed in place, and the earlier steps' variables that it read."""
        sets = [k for k in call.sets if k[0] in self._objects]
        for key, digest in call.reads.items():
            if digest and key not in call.sets and _digest(vars(self._objects[key[0]][0]).get(key[1])) != digest:
                sets.append(key)
        return sets, list(call.reads)

    def _not_done(self, target: object, name: str) -> list[str]:
        """The earlier steps of an object that failed, and so may be why a variable of its is not there."""
        failed = [s for s in self.steps if s.target is target and s.name in self._out and not self._out[s.name].good]
        # Those whose code sets it, or else those that wait for nothing else.
        return [s.name for s in [s for s in failed if name in _names_set(s)]
                or [s for s in failed if self._out[s.name].state != WAIT] or failed]

    def _sources(self, step: LabStep, outcome: Outcome) -> tuple[str, ...]:
        """The lab's own files that a step's outcome came from."""
        makes = {f for s in self.steps for f in s.files}
        files = [Path(self.folder, n) for n in step.needs or () if n not in makes]
        # A variable that a constructor set has no step, so the classes of the objects count too.
        code = [step.source] if step.source else []
        code += [Path(f) for i in self._touched if i in self._objects and (f := _file_of(self._objects[i][1]))]
        found = {*local_sources(code, self.folder, self._imports), *own_paths(files, self.folder)}
        return tuple(sorted(found.union(*(self._out[name].sources for name in outcome.uses))))

    # ------------------------------------------------------------- saved variables

    def _save(self, folder: Path, sets: list[Key]) -> tuple[str, ...]:
        """Save the variables that a step set, to look at. Returns those that could not be."""
        arrays, left = {}, []
        np = sys.modules.get("numpy")
        for i, name in sets:
            value = vars(self._objects[i][0]).get(name, ...)
            if value is ... or id(value) in self._objects or not str(name).isidentifier():
                continue
            folder.mkdir(parents=True, exist_ok=True)
            if np and type(value) is np.ndarray and not value.dtype.hasobject:
                arrays[name] = value
                continue
            try:
                data = pickle.dumps(value)
            except Exception:
                left.append(name)
            else:
                (folder / f"{name}.pkl").write_bytes(data)
        if arrays:
            # Not np.savez(**arrays): a variable can be named "file".
            with zipfile.ZipFile(folder / "arrays.npz", "w") as z:
                for name, value in arrays.items():
                    with z.open(f"{name}.npy", "w", force_zip64=True) as f:
                        np.lib.format.write_array(f, value, allow_pickle=False)
        return tuple(left)

    # ------------------------------------------------------------ the command line

    def main(self, argv: list[str] | None = None, *, params: dict | None = None) -> None:
        """Run the lab from the command line. Ends Python with exit code 1 if a step is not done."""
        if hosted is not None:
            hosted.append((self, params or {}))
            return
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(errors="replace")
        names = [s.name for s in self.steps]
        ran = [s.name for s in self.steps if not isinstance(s, InstructionStep)]
        ap = argparse.ArgumentParser(description="Run the lab's steps in order, and say how each one went.",
                                     allow_abbrev=False)     # so that a rule about --grade also sees each paid run
        ap.add_argument("--list", action="store_true", help="list the steps")
        ap.add_argument("--through", metavar="STEP", choices=names, help="stop after this step")
        ap.add_argument("--keep-going", action="store_true", help="also run the steps that use a failed result")
        ap.add_argument("--redo", metavar="STEP", choices=ran, action="append", default=[],
                        help="run this step even if its files are up to date")
        ap.add_argument("--debug", action="store_true", help="stop at an error with Python's own message, or in your debugger")
        grades = [s.name for s in self.steps if isinstance(s, GradeStep)]
        if grades:
            ap.add_argument("--grade", metavar="STEP", choices=grades, help="run all of the lab's checks, copy the results to "
                            f"results_final, and have the portal grade what this step names. Paid. One of: {', '.join(grades)}")
            ap.add_argument("--yes", action="store_true", help="with --grade: do not ask before a paid grade")
        ap.set_defaults(grade=None, yes=False)
        a = ap.parse_args(argv)
        if a.grade and (a.through or a.keep_going or a.redo):
            ap.error("use --grade without --through, --keep-going or --redo. It runs the whole lab")
        if a.yes and not a.grade:
            ap.error("--yes goes with --grade")
        if a.list:
            width = max(map(len, names), default=0)
            for s in self.steps:
                who = "YOU" if isinstance(s, InstructionStep) else "paid" if s.name in grades else "runs"
                print(f"  {who:4}  {s.name:{width}}  {s.description}".rstrip())
            return
        try:
            done = self.run(Config(a.through, a.keep_going, tuple(a.redo), a.debug, a.grade, a.yes, params or {}))
        except LabError as e:
            print(f"The lab has a mistake: {e}. Please tell your instructor", file=sys.stderr)
            _exit(2)
            return
        if not a.grade:
            notes, after = self.to_do(done)
            for s in notes:
                print(f"[note]  {s.name}: {s.text}".replace("\n", "\n        "))
            for n, s in enumerate(after):
                text = s.text if isinstance(s, InstructionStep) else f"Run it with --through {s.name}"
                print(("\nNext:   " if not n else "        ") + s.name + textwrap.indent(f"\n{text}", " " * 8))
        if not all(o.good for o in done):
            _exit(1)


def _exit(code: int) -> None:
    if "debugpy" not in sys.modules:    # there, it would look like one more error to stop at
        sys.exit(code)


def _names_set(step: LabStep) -> set[str]:
    """The names of the attributes that a step's own function assigns to, of any object."""
    left, found = [getattr(inspect.unwrap(getattr(step, "function", step)), "__code__", None)], set()
    while left:
        code = left.pop()
        if inspect.iscode(code):
            found |= {i.argval for i in dis.get_instructions(code) if i.opname == "STORE_ATTR"}
            left += code.co_consts
    return found


def _file_of(cls: type) -> str | None:
    return getattr(sys.modules.get(cls.__module__), "__file__", None)


def describe(error: BaseException, folder: Path) -> str:
    """An error, with its line in the lab's own files."""
    places = [(f.filename, f.lineno) for f in traceback.extract_tb(error.__traceback__)]
    text = str(error)
    if isinstance(error, SyntaxError) and error.filename:
        places.append((error.filename, error.lineno))
        text = error.msg
    where = ""
    for name, line in places:
        found = own_paths([Path(name)], folder) if os.path.isabs(name) else ()
        if found:
            where = f" ({found[0]}, line {line})"
    if isinstance(error, SystemExit):
        return f"it ended Python, with exit code {error.code}{where}"
    return f"{type(error).__name__}" + (f": {text}" if text else "") + where


def own_paths(files, folder: Path) -> list[str]:
    """Those files that are the lab's own, relative to its folder."""
    found = [p.resolve() for p in files]
    return [p.relative_to(folder).as_posix() for p in found if p.is_relative_to(folder) and "site-packages" not in p.parts]


def local_sources(code, folder: Path, known: dict[Path, set[Path]] | None = None) -> list[str]:
    """The lab's own files among *code*, and in all that they import. *known* keeps what each file imports."""
    known, left, seen = {} if known is None else known, list(code), set()
    while left:
        path = left.pop().resolve()
        if path not in seen:
            seen.add(path)
            if path not in known:
                known[path] = _local_imports(path, folder)
            left += known[path]
    return own_paths(sorted(seen), folder)


def _local_imports(path: Path, folder: Path) -> set[Path]:
    """The modules in the lab's folder that a file imports, wherever in it."""
    try:
        tree = ast.parse(path.read_bytes())
    except (OSError, SyntaxError, ValueError):
        return set()
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            base, names = folder, [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = path.parents[node.level - 1] if node.level else folder
            module = node.module or ""
            names = [module, *(f"{module}.{a.name}".strip(".") for a in node.names)]
        else:
            continue
        for name in filter(None, names):
            parts = name.split(".")
            for n in range(1, len(parts) + 1):
                at = base.joinpath(*parts[:n])
                found |= {p for p in (at.with_name(at.name + ".py"), at / "__init__.py") if p.is_file()}
    return found


def _current(files: list[Path], needs: list[Path | None]) -> bool:
    """Whether every file is there, and none is older than a file that it was made from."""
    if not all(f.is_file() for f in files):
        return False
    oldest = min(f.stat().st_mtime_ns for f in files)
    return all(n.stat().st_mtime_ns <= oldest for n in needs if n)


def load(step: str, folder: str | os.PathLike = ".") -> dict[str, Any]:
    """The variables that a step set when it last ran, by name. *folder* is the lab's.

    Only for your own results: opening a pickle can run code."""
    saved = Path(folder, RESULTS, STEPS, step)
    if not saved.is_dir():
        raise FileNotFoundError(f"there are no variables of a step named '{step}' in {saved.parent}")
    out = {p.stem: pickle.loads(p.read_bytes()) for p in sorted(saved.glob("*.pkl"))}
    if (saved / "arrays.npz").is_file():
        import numpy as np
        with np.load(saved / "arrays.npz", allow_pickle=False) as z:
            out.update({name: z[name] for name in z.files})
    return out
