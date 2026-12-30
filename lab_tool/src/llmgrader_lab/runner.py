"""Runs one part's checks, in a process of its own.

`check` starts this file as a script, with the lab's folder as the current one. The
checks and the student's code share the process, so that a check can use any variable
the code leaves. It imports only the standard library, and does so before the lab's
folder goes on the path: a student's own `random.py` must not break it.
"""
from __future__ import annotations

import importlib.util
import inspect
import io
import json
import os
import re
import sys
import time
import traceback
import types
from contextlib import contextmanager


class StudentError(Exception):
    """The student's code could not be checked. The message is for them."""


class LabError(Exception):
    """The author's checks have a mistake."""


class Tail(io.TextIOBase):
    """Keeps the end of what the code prints. A loop that prints forever must not fill the disk."""

    def __init__(self, limit: int = 2000):
        self.limit, self.text = limit, ""

    def writable(self) -> bool:
        return True

    def write(self, s) -> int:
        self.text = (self.text + s)[-self.limit:]
        return len(s)


class Variables(dict):
    """The variables a program leaves."""

    def __init__(self, values: dict, name: str, stopped: str = ""):
        super().__init__(values)
        self.name, self.stopped = name, stopped

    def __missing__(self, key):
        raise StudentError(f"{self.name} has no variable named {key}" + (f". {self.stopped}" if self.stopped else ""))


def notebook_code(text: str) -> str:
    """The code cells in order. Lines for Jupyter alone, such as %matplotlib, are dropped."""
    out = []
    for cell in json.loads(text)["cells"]:
        source = cell.get("source", "")
        source = "".join(source) if isinstance(source, list) else source
        if cell.get("cell_type") != "code" or re.match(r"\s*%%(?!time\b|timeit\b|capture\b)", source):
            continue
        out.append(re.sub(r"(?m)^(\s*)[%!].*$", r"\1pass", source))
    return "\n\n".join(out)


def describe(error: BaseException, name: str) -> str:
    """An error in the student's file, with its line."""
    line = None
    if isinstance(error, SyntaxError) and error.filename == name:
        line, what = error.lineno, error.msg
    else:
        what = str(error)
        for frame in traceback.extract_tb(error.__traceback__):
            if frame.filename == name:
                line = frame.lineno
    where = f" at line {line}" if line and not name.endswith(".ipynb") else ""
    return f"{name} stopped{where}: {type(error).__name__}" + (f": {what}" if what else "")


class Checks:
    """What the author's function is given."""

    def __init__(self, ids: list[str], files: dict[str, list[str]], send):
        self._ids, self._files, self._send = ids, files, send
        self._done: set[str] = set()
        self._ran: list[str] = []

    def _report(self, id: str, passed: bool, note: str) -> bool:
        if id not in self._ids:
            raise LabError(f"it reports '{id}', which is not in the lab's list of checks")
        if id in self._done:
            raise LabError(f"it reports '{id}' twice")
        self._done.add(id)
        self._send(check=id, passed=passed, note="" if passed else str(note))
        return passed

    def that(self, id: str, ok, note: str = "") -> bool:
        """Pass if *ok*. The note says what is wrong, and is shown only when it fails."""
        return self._report(id, bool(ok), note)

    def fraction(self, id: str, frac: float, note: str = "") -> float:
        """Pass if *frac* is 1, and say how far it got if not."""
        frac = min(1.0, max(0.0, float(frac)))
        self._report(id, frac >= 1.0, f"{int(frac * 100)}% passed" + (f". {note}" if note else ""))
        return frac

    @contextmanager
    def attempt(self, id: str):
        """Pass if the block raises nothing. For calls into the student's code."""
        try:
            yield
        except LabError:
            raise
        except Exception as e:
            self._report(id, False, str(e) if isinstance(e, StudentError) else f"it raised {type(e).__name__}: {e}")
        else:
            self._report(id, True, "")

    def note(self, message: str) -> None:
        """Say something that is not a pass or a fail."""
        self._send(note=str(message))

    def run(self, path: str) -> Variables:
        """Run a program of the student's, and return the variables it leaves.

        If it stops with an error, these are the variables it had by then: a later
        part that is not written yet must not fail this one. A check that asks for
        a variable it does not have fails, with the error."""
        names = self._files.get(path, [path])
        name = next((n for n in names if os.path.isfile(n)), None)
        if name is None:
            raise StudentError(f"{' or '.join(names)} was not found")
        self._ran.append(name)
        with open(name, "rb") as f:
            source = f.read()
        module = types.ModuleType("__main__")
        module.__file__ = os.path.abspath(name)
        module.__builtins__ = __builtins__
        if name.endswith(".ipynb"):
            module.display = print
            try:
                source = notebook_code(source.decode("utf-8-sig"))
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                raise StudentError(f"{name} is not a notebook that can be read") from e
        sys.modules["__main__"] = module
        sys.argv = [name]
        try:
            code = compile(source, name, "exec")
        except (SyntaxError, ValueError) as e:
            raise StudentError(describe(e, name)) from e
        began, stopped = time.monotonic(), ""
        try:
            exec(code, module.__dict__)
        except SystemExit as e:
            if e.code not in (None, 0):
                stopped = f"{name} ended early, with exit code {e.code}"
        except Exception as e:
            stopped = describe(e, name)
        if stopped:
            self.note(f"{stopped}. The checks used what it had done by then")
        else:
            self._send(ran=name, seconds=time.monotonic() - began)
        return Variables(module.__dict__, name, stopped)


def local_modules(folder: str, checks_file: str) -> list[str]:
    """The student's own modules that the code imported."""
    found = []
    for module in list(sys.modules.values()):
        path = getattr(module, "__file__", None)
        if not isinstance(path, str) or not path.endswith(".py"):
            continue
        path = os.path.abspath(path)
        rel = os.path.relpath(path, folder) if os.path.splitdrive(path)[0] == os.path.splitdrive(folder)[0] else ".."
        if not rel.startswith("..") and "site-packages" not in rel and rel != os.path.normpath(checks_file):
            found.append(rel.replace(os.sep, "/"))
    return found


def load_steps():
    """`llmgrader_lab.steps` from this file's folder, whichever Python this is, for the build file to import."""
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("llmgrader_lab", os.path.join(here, "__init__.py"),
                                                  submodule_search_locations=[here])
    package = sys.modules["llmgrader_lab"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package)
    return importlib.import_module("llmgrader_lab.steps")


def strings_in(code) -> set[str]:
    """The strings in a function's code."""
    found = set()
    for c in getattr(code, "co_consts", ()):
        if isinstance(c, str):
            found.add(c)
        elif isinstance(c, types.CodeType):
            found |= strings_in(c)
    return found


def run_steps(spec: dict, steps, folder: str, send, tail: Tail) -> None:
    """Run the lab of a build file, and report each step and check (plans/lab_steps.md)."""
    build, root = os.path.abspath(spec["steps"]), steps.Path(folder).resolve()
    authors = {os.path.normpath(spec[k]).replace(os.sep, "/") for k in ("src", "steps")}

    def students(paths) -> list[str]:
        return sorted(set(paths) - authors)

    # Before anything runs, for a run that does not end, or a file that cannot be imported.
    sources = set(steps.local_sources([steps.Path(build)], root))
    send(sources=students(sources))
    module = sys.modules["__main__"] = types.ModuleType("__main__")
    module.__file__, module.__builtins__, sys.argv = build, __builtins__, [build]
    steps.hosted = []
    try:
        with open(build, "rb") as f:
            exec(compile(f.read(), build, "exec"), module.__dict__)
    except steps.LabError as e:
        raise LabError(str(e)) from e
    except ModuleNotFoundError as e:
        file = (e.name or "").replace(".", "/") + ".py"
        raise StudentError(f"{file} was not found" if file in spec["files"] else
                           f"the lab needs {e.name}, which is not installed") from e
    except (Exception, SystemExit) as e:
        raise StudentError(f"the lab could not start: {steps.describe(e, root)}") from e
    if not steps.hosted:
        raise LabError(f"{spec['steps']} does not end with lab.main()")
    (lab, params), steps.hosted = steps.hosted[0], None
    sources |= {n for s in lab.steps for n in s.needs or () if os.path.isfile(n)} | set(local_modules(folder, spec["src"]))
    send(sources=students(sources), order=[s.name for s in lab.steps if not isinstance(s, steps.InstructionStep)],
         grades=[[s.name, s.question, s.part] for s in lab.steps if isinstance(s, steps.GradeStep)])

    by_name, done, found = {s.name: s for s in lab.steps}, set(), {}

    def report(outcome) -> None:
        for c in outcome.checks.results if outcome.checks else ():
            if c.id not in spec["ids"]:
                raise LabError(f"it reports '{c.id}', which is not in the lab's list of checks")
            if c.id in done:
                raise LabError(f"it reports '{c.id}' twice")
            done.add(c.id)
            send(check=c.id, passed=c.passed, note=c.text, step=outcome.name)
        notes = [*(outcome.checks.notes if outcome.checks else ())]
        if outcome.state == steps.SAVED:
            notes.append(f"{outcome.name} did not run again: {outcome.text}")
        elif not outcome.good and outcome.why:
            notes.append(f"{outcome.name}: {outcome.why}")
        found[outcome.name] = outcome
        send(step=outcome.name, uses=outcome.uses, files=by_name[outcome.name].files,
             sources=students(outcome.sources), notes=notes, state=outcome.state, why=outcome.why)

    began = time.monotonic()
    try:
        outcomes = lab.run(steps.Config(keep_going=True, params=params), report)
    except steps.LabError as e:
        raise LabError(str(e)) from e
    send(ran=spec["steps"], seconds=time.monotonic() - began)
    # A check that nothing reported: the step whose code names it says why.
    names = {s.name: strings_in(getattr(inspect.unwrap(getattr(s, "function", s)), "__code__", None)) for s in lab.steps}
    for id in spec["ids"]:
        if id not in done:
            step = next((n for n in names if id in names[n]), None)
            why = found[step].why if step and not found[step].good else ""
            send(check=id, passed=False, note=f"not reached. {step}: {why}" if why else "no step reported it",
                 **({"step": step} if step else {}))
    if not all(o.good for o in outcomes):
        send(printed=tail.text)
    send(done=True, sources=students(sources | set(local_modules(folder, spec["src"]))))


def main(spec_file: str) -> None:
    with open(spec_file, encoding="utf-8") as f:
        spec = json.load(f)
    folder = os.getcwd()
    report = open(spec["report"], "a", encoding="utf-8")

    def send(**line) -> None:
        report.write(json.dumps(line) + "\n")
        report.flush()                  # what was found before a crash still counts

    here = os.path.dirname(os.path.abspath(__file__))
    steps = load_steps() if spec.get("steps") else None
    sys.path[:] = [folder] + [p for p in sys.path if os.path.abspath(p or ".") not in (here, folder)]
    sys.stdout = sys.stderr = tail = Tail()
    checks = Checks(spec["ids"], spec["files"], send)
    try:
        if steps:
            return run_steps(spec, steps, folder, send, tail)
        module_spec = importlib.util.spec_from_file_location("_lab_checks", os.path.abspath(spec["src"]))
        module = importlib.util.module_from_spec(module_spec)
        try:
            module_spec.loader.exec_module(module)
        except ModuleNotFoundError as e:
            raise StudentError(f"the checks need {e.name}, which is not installed") from e
        function = getattr(module, spec["function"], None)
        if function is None:
            raise LabError(f"{spec['src']} has no function named {spec['function']}")
        function(checks)
    except StudentError as e:
        send(stopped=str(e), printed=tail.text)
    except LabError as e:
        send(lab_error=str(e))
    except Exception as e:
        if steps:               # the student's code is behind the engine, so this is the engine's own mistake
            raise
        # Such as an array of the wrong shape, which the check did not expect.
        send(stopped=f"this could not be checked: {type(e).__name__}: {e}", printed=tail.text)
    if steps:
        return send(done=True)
    send(done=True, sources=sorted({*checks._ran, *local_modules(folder, spec["src"])}))


if __name__ == "__main__":
    main(sys.argv[1])
