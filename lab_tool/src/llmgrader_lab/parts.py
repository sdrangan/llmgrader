"""Runs a lab's checks, and copies the results that the student chooses to submit."""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import rules
from .rules import FINAL, RESULTS, CheckResult, Lab, Part, Results, RuleError, working_path


@dataclass
class Run:
    """What happened when a part's checks ran."""
    results: Results | None = None          # None if nothing was saved
    ran: list[tuple[str, float]] = field(default_factory=list)
    printed: str = ""                       # the end of the code's output, if it stopped
    problem: str = ""                       # why nothing was saved


def on_disk(folder: Path, paths: tuple[str, ...]) -> str | None:
    """The first of a file's accepted paths that is there."""
    return next((p for p in paths if (folder / p).is_file()), None)


def hash_of(folder: Path, path: str, where: str | None = None) -> str:
    """The hash of a file named *path* when it is submitted, read from *where* if that differs."""
    return rules.file_hash(path, (folder / (where or path)).read_bytes())


def clean(note: str, folder: Path) -> str:
    """A note with nothing in it that differs between two runs, or between computers."""
    for place, name in ((folder, ""), (Path.home(), "~/")):
        for form in {str(place), place.as_posix(), str(place).replace("\\", "\\\\")}:
            note = re.sub(re.escape(form) + r"(?:\\\\|[\\/])?", lambda _: name, note)
    return rules.one_line(re.sub(r"\b0x[0-9a-fA-F]{6,}\b", "0x...", note))


def _stop(process: subprocess.Popen) -> None:
    """End a run and whatever it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.kill()
    process.wait()


def _run_checks(folder: Path, lab: Lab, part: Part, python: str) -> tuple[list[dict], bool]:
    """Start the runner. Returns the lines that it reported, and whether time ran out."""
    with tempfile.TemporaryDirectory() as tmp:
        report, spec = Path(tmp, "report"), Path(tmp, "spec.json")
        report.touch()
        spec.write_text(json.dumps({
            "report": str(report), "src": part.checks.src, "function": part.checks.function,
            "ids": [c.id for c in part.checks.items],
            "files": {p: f.paths for q in lab.parts for f in q.files for p in f.paths}}), encoding="utf-8")
        env = {**os.environ, "MPLBACKEND": "Agg", "PYTHONDONTWRITEBYTECODE": "1"}
        # No input and no terminal: a call to input() fails at once, and does not wait.
        process = subprocess.Popen([python, str(Path(__file__).with_name("runner.py")), str(spec)],
                                   cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, start_new_session=os.name != "nt")
        late = False
        try:
            process.wait(timeout=part.checks.time_limit)
        except subprocess.TimeoutExpired:
            late = True
        finally:
            if process.poll() is None:
                _stop(process)
        lines = [json.loads(line) for line in report.read_text(encoding="utf-8").splitlines() if line.endswith("}")]
    return lines, late


def _file_time(folder: Path) -> int:
    """Now, by the clock that dates files. On Windows it can be ahead of time.time()."""
    with tempfile.NamedTemporaryFile(dir=folder) as f:
        return os.stat(f.name).st_mtime_ns


def _others(folder: Path, lab: Lab, part: Part) -> list[str]:
    """The other parts' results. Running this part may write them again, from another draw of random numbers."""
    return [rules.working_path(p) for other in lab.parts if other.id != part.id
            for p in [*(p for f in other.result_files for p in f.paths), *([other.record] if other.checks else [])]
            if (folder / rules.working_path(p)).is_file()]


def run(folder: Path, lab: Lab, part: Part, python: str = sys.executable) -> Run:
    """Run a part's checks with *python*, and save what they found in RESULTS."""
    if not (folder / part.checks.src).is_file():
        return Run(problem=f"{part.checks.src} is missing. Copy it again with 'llmgrader_work start'")
    (folder / RESULTS).mkdir(exist_ok=True)
    # So that a plot the code no longer makes is missing, and not left over.
    for path in [part.record, *(p for f in part.result_files for p in f.paths)]:
        (folder / working_path(path)).unlink(missing_ok=True)
        (folder / working_path(path)).parent.mkdir(parents=True, exist_ok=True)
    checks_hash = hash_of(folder, part.checks.src)
    began = _file_time(folder / RESULTS)

    with tempfile.TemporaryDirectory() as kept:
        others = _others(folder, lab, part)
        for path in others:
            Path(kept, path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(folder / path, Path(kept, path))
        try:
            lines, late = _run_checks(folder, lab, part, python)
        finally:
            for path in others:
                shutil.copy2(Path(kept, path), folder / path)

    out = Run(ran=[(x["ran"], x["seconds"]) for x in lines if "ran" in x])
    mistake = next((x["lab_error"] for x in lines if "lab_error" in x), None)
    if mistake:
        return Run(problem=f"The lab's own checks have a mistake: {mistake}. Please tell your instructor")
    end = next((x for x in lines if "done" in x), None)
    stopped = next((x["stopped"] for x in lines if "stopped" in x), None)
    out.printed = next((x["printed"] for x in lines if "stopped" in x), "")
    if stopped is None and end is None:
        stopped = (f"still running after {part.checks.time_limit} seconds, so it was stopped" if late
                   else "Python itself crashed while running the code")
    stopped = clean(stopped or "not reached, because of an earlier check", folder)

    found = {x["check"]: CheckResult(x["check"], x["passed"], clean(x["note"], folder)) for x in lines if "check" in x}
    # When the run did not end, it could not say which files it used.
    sources = end["sources"] if end else [p for f in part.files if not is_final(f) and (p := on_disk(folder, f.paths))]
    sources = [s for s in sources if (folder / s).is_file()]
    if any((folder / s).stat().st_mtime_ns > began for s in sources):
        return Run(problem="The code was saved while it was running. Run this again")
    files = {s: hash_of(folder, s) for s in sources}
    for f in part.result_files:
        for path in f.paths:
            if (folder / working_path(path)).is_file():
                files[path] = hash_of(folder, path, working_path(path))
    out.results = Results(lab.name, part.id, checks_hash, files,
                          tuple(found.get(c.id) or CheckResult(c.id, False, stopped) for c in part.checks.items),
                          tuple(clean(x["note"], folder) for x in lines if "note" in x and "check" not in x)[:20])
    (folder / working_path(part.record)).write_bytes(out.results.text().encode("utf-8"))
    return out


def is_final(f: rules.LabFile) -> bool:
    return rules.is_result(f.path)


def saved(folder: Path, part: Part, final: bool) -> Results | None:
    """The part's results in FINAL, or in RESULTS. None if there are none."""
    path = folder / (part.record if final else working_path(part.record))
    if not path.is_file():
        return None
    try:
        return rules.parse_results(path.read_text(encoding="utf-8", errors="replace"), part)
    except RuleError as e:
        raise RuleError(f"{path.relative_to(folder).as_posix()} {e}") from e


def out_of_date(folder: Path, part: Part, results: Results, final: bool) -> list[str]:
    """What has changed since the results were made. With one part of a question (`Part.only`), the
    files that only its other parts need are not looked at."""
    hashes = {}
    for path in results.files:
        if not rules.is_result(path):
            there = (folder / path).is_file() and _inside(folder, path)
            hashes[path] = hash_of(folder, path) if there else "missing"
    for f in part.result_files:
        for path in f.paths:
            where = path if final else working_path(path)
            if (folder / where).is_file():
                hashes[path] = hash_of(folder, path, where)
            elif path in results.files:
                hashes[path] = "missing"
    checks = folder / part.checks.src
    return results.out_of_date(hash_of(folder, part.checks.src) if checks.is_file() else "missing", hashes)


def _inside(folder: Path, path: str) -> bool:
    try:
        rules.clean_path(path)
    except RuleError:
        return False
    return True


def same(folder: Path, part: Part) -> bool:
    """Whether FINAL has the same files as RESULTS."""
    paths = [p for f in part.result_files for p in f.paths] + ([part.record] if part.checks else [])
    return all(_bytes(folder / p) == _bytes(folder / working_path(p)) for p in paths)


def _bytes(path: Path) -> bytes | None:
    return path.read_bytes().replace(b"\r\n", b"\n") if path.is_file() else None


@dataclass
class Copied:
    copied: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)     # the ids of checks that failed
    problem: str = ""


def copy(folder: Path, part: Part, again: str) -> Copied:
    """Copy one part's results, all from the same run, to FINAL."""
    if not part.checks and not part.result_files:
        return Copied(problem="This part has no results to copy")
    paths = [p for f in part.result_files for p in f.paths]
    failed = []
    if part.checks:
        try:
            results = saved(folder, part, final=False)
        except RuleError as e:
            return Copied(problem=str(e))
        if results is None:
            return Copied(problem=f"There are no results yet. First run: {again}")
        changed = out_of_date(folder, part, results, final=False)
        if changed:
            return Copied(problem=f"{_and(changed)} changed since the last run. First run: {again}")
        failed = [r.id for r in results.results if not r.passed]
        paths.append(part.record)           # last, so that a copy cut short looks out of date
    elif not any((folder / working_path(p)).is_file() for p in paths):
        return Copied(problem=f"{RESULTS} has none of this part's files yet. Run your code first")
    out = Copied(failed=failed)
    for path in paths:
        source, target = folder / working_path(path), folder / path
        if source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            out.copied.append(path[len(FINAL) + 1:])
        elif target.is_file():
            target.unlink()                 # from an older run, which this one replaces
            out.removed.append(path[len(FINAL) + 1:])
    return out


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]
