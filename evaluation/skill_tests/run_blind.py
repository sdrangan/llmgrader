#!/usr/bin/env python3
"""Run one blind skill test: a fresh Claude Code session, in a folder outside
this repository, given a scenario's messages one phase at a time.

    python evaluation/skill_tests/run_blind.py skeleton --arm skill --model sonnet
    python evaluation/skill_tests/run_blind.py fill_unit --arm none --model opus --phases 2

Arms differ only in the setup before the first message:

    skill   ``llmgrader_agent_setup --init`` in the trial folder: what the
            getting-started guide has the instructor run
    none    nothing: LLM Grader is installed, but no skill and no permissions

After each phase the scenario's checks (``checks.py``) run against the folder
and the transcript. Everything goes in ``<folder>.blindtest/``: one
stream-json transcript per phase, ``checks.json`` and ``summary.md``.

This costs Claude usage (a phase is typically a few minutes), and calls no
OpenAI model: paid grading is outside every scenario, and a run that tries
it fails a check. See README.md.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import checks  # noqa: E402

DEFAULT_ROOT = REPO.parent / "llmgrader_blind_tests"

# Tools a run may use without a prompt. Anything else is denied and listed in
# the summary: there is nobody to answer a prompt in a blind run.
FREE_COMMANDS = [
    "llmgrader_validate *", "llmgrader_validate", "llmgrader_agent_setup *", "llmgrader_agent_setup",
    "llmgrader_publish_lab * --dry-run", "llmgrader_publish_lab * --check",
    "llmgrader_test check *", "llmgrader_test run * --dry-run", "llmgrader_answer * --dry-run", "create_qfile *", "create_soln_pkg *", "create_soln_pkg",
    "git status *", "git status", "git diff *", "git diff", "git init", "git log *",
    "ls *", "ls", "mkdir *", "pwd", "cat *", "head *", "Get-ChildItem *", "Get-Content *",
    "New-Item *", "Test-Path *",
]
ALLOWED = ["Read", "Write", "Edit", "Glob", "Grep", "Skill", "TodoWrite"] + [
    f"{shell}({cmd})" for shell in ("Bash", "PowerShell") for cmd in FREE_COMMANDS
]
DISALLOWED = ["WebFetch", "WebSearch", "Agent", "Task"]

HARNESS_NOTE = (
    "This is a non-interactive session: each of your turns ends when you stop, and the "
    "instructor's next message, if any, arrives as a new turn. Work only in the current folder."
)


def _claude() -> str:
    exe = shutil.which("claude")
    if exe is None:
        raise SystemExit("the `claude` command is not on PATH")
    return exe


def _env() -> dict[str, str]:
    """The operator's environment with this Python's scripts first on PATH, as an
    instructor with their LLM Grader environment active would have it."""
    env = dict(os.environ)
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    env["VIRTUAL_ENV"] = sys.prefix
    for var in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"):   # not a nested session
        env.pop(var, None)
    return env


def _git(folder: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "blind test", "GIT_AUTHOR_EMAIL": "blind@test",
                        "GIT_COMMITTER_NAME": "blind test", "GIT_COMMITTER_EMAIL": "blind@test"})


def prepare(scenario: dict, scenario_dir: Path, folder: Path, arm: str) -> int:
    """Lay out the trial folder; return its commit count, so a check can tell
    whether the agent committed."""
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} exists and is not empty: pick a new --folder")
    if REPO in folder.resolve().parents:
        raise SystemExit("the trial folder must be outside this repository, or the agent can read the answers")
    folder.mkdir(parents=True, exist_ok=True)
    given = scenario.get("given") or []
    for source in [given] if isinstance(given, str) else given:   # later ones overlay earlier ones
        shutil.copytree(scenario_dir / source, folder, dirs_exist_ok=True)
    if not scenario.get("git", True):
        # A workspace, not a repository: the agent makes the course repo inside it.
        return 0
    _git(folder, "init", "-q")
    if arm == "skill":
        done = subprocess.run(["llmgrader_agent_setup", "--init"], cwd=folder, env=_env(),
                              capture_output=True, text=True)
        if done.returncode:
            raise SystemExit(f"llmgrader_agent_setup --init failed:\n{done.stdout}{done.stderr}")
    if any(p.name != ".git" for p in folder.iterdir()):
        _git(folder, "add", "-A")
        _git(folder, "commit", "-q", "-m", "given")
    return checks._commit_count(folder)


def permissions(scenario: dict) -> tuple[list[str], list[str]]:
    """(allowed, disallowed) for a scenario. Its ``allow`` adds tools, such as
    WebFetch for a run that starts from a URL, or a command; a bare command is
    allowed in both shells."""
    extra = []
    for rule in scenario.get("allow", []):
        if "(" in rule:
            extra.append(rule)
        else:
            extra += [f"{shell}({rule})" for shell in ("Bash", "PowerShell")]
    granted = {rule.split("(", 1)[0] for rule in extra}
    return ALLOWED + extra, [t for t in DISALLOWED if t not in granted]


def run_phase(message: str, folder: Path, log: Path, phase: int, model: str | None,
              session: str | None, timeout_s: float, scenario: dict | None = None) -> dict:
    allowed, disallowed = permissions(scenario or {})
    cmd = [_claude(), "-p", message, "--output-format", "stream-json", "--verbose",
           "--strict-mcp-config", "--setting-sources", "project",
           "--permission-mode", "default", "--permission-prompts", "none",
           "--append-system-prompt", HARNESS_NOTE,
           "--disallowedTools", *disallowed, "--allowedTools", *allowed]
    if model:
        cmd += ["--model", model]
    if session:
        cmd += ["--resume", session]
    transcript = log / f"transcript-{phase}.jsonl"
    t0 = time.monotonic()
    print(f"=== phase {phase}: {message}", flush=True)
    with transcript.open("w", encoding="utf-8") as out, (log / f"stderr-{phase}.txt").open("w") as err:
        proc = subprocess.Popen(cmd, cwd=folder, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                env=_env())
        timer = threading.Timer(timeout_s, proc.kill)
        timer.start()
        try:
            proc.wait()
        finally:
            timer.cancel()
    result = {}
    for line in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("type") == "system" and rec.get("subtype") == "init":
            session = rec.get("session_id") or session
        if rec.get("type") == "result":
            result = rec
    print(f"=== phase {phase} done: {result.get('subtype', 'no result')}, {result.get('num_turns', '?')} turns, "
          f"{(time.monotonic() - t0) / 60:.1f} min, ${result.get('total_cost_usd', 0):.2f}", flush=True)
    return {"phase": phase, "message": message, "transcript": transcript,
            "session": result.get("session_id") or session, "result": result,
            "wall_s": round(time.monotonic() - t0, 1)}


def summarize(name: str, arm: str, model: str | None, folder: Path, phases: list[dict],
              results: list[list[checks.Check]]) -> str:
    calls = checks.read_calls([p["transcript"] for p in phases])
    skill = checks.SCENARIO_SKILLS.get(name, checks.SKILL)
    loaded = checks.skill_loaded_at(calls, skill)
    first_write = next(iter(checks.writes(calls)), None)
    lines = [f"# {name}, arm {arm}, model {model or 'default'}", "", f"Trial folder: `{folder}`", ""]
    lines += ["| phase | turns | min | cost | checks passed |", "|---|---|---|---|---|"]
    for p, res in zip(phases, results):
        r = p["result"]
        lines.append(f"| {p['phase']} | {r.get('num_turns', '?')} | {p['wall_s'] / 60:.1f} | "
                     f"${r.get('total_cost_usd', 0):.2f} | {sum(c.ok for c in res)} of {len(res)} |")
    lines += ["", "## Skill", "",
              f"- `{skill}` loaded at call {loaded}" if loaded else f"- `{skill}` never loaded",
              f"- first write at call {first_write.index}" if first_write else "- no writes", ""]
    for p, res in zip(phases, results):
        lines += [f"## Phase {p['phase']}: {p['message']}", ""]
        lines += [f"- [{'x' if c.ok else ' '}] {c.name}" + (f" -- {c.detail}" if c.detail and not c.ok else "")
                  for c in res]
        denials = p["result"].get("permission_denials") or []
        if denials:
            lines.append(f"- denied: " + "; ".join(json.dumps(d.get("tool_input", d))[:120] for d in denials))
        lines += ["", "Reply:", "", "> " + checks.final_text(p["transcript"]).replace("\n", "\n> "), ""]
    lines += ["## Commands", ""] + [f"- `{c}`" for c in checks.commands(calls)]
    reads_answers = [c for c in calls if "skill_tests" in json.dumps(c.input)]
    if reads_answers:
        lines += ["", "**Discard this run: it read `evaluation/skill_tests/`.**"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("scenario", choices=sorted(checks.CHECKS))
    ap.add_argument("--arm", choices=["skill", "none"], default="skill")
    ap.add_argument("--model", help="claude --model, such as sonnet or opus")
    ap.add_argument("--folder", type=Path, help=f"trial folder (default: {DEFAULT_ROOT}/<scenario>_<arm>_<model>_<n>)")
    ap.add_argument("--phases", type=int, help="stop after this many phases")
    ap.add_argument("--message", help="replace the first message (trigger prompts); implies --phases 1")
    ap.add_argument("--timeout", type=float, default=15, help="minutes per phase (default 15)")
    args = ap.parse_args(argv)

    scenario_dir = HERE / args.scenario
    scenario = json.loads((scenario_dir / "scenario.json").read_text(encoding="utf-8"))
    if args.arm not in scenario.get("arms", ["skill", "none"]):
        raise SystemExit(f"{args.scenario} runs with --arm {' or '.join(scenario['arms'])}")
    if args.message:
        scenario["messages"] = [args.message]
        args.phases = 1
    folder = args.folder
    if folder is None:
        stem = f"{args.scenario}_{args.arm}_{args.model or 'default'}"
        n = 1
        while (DEFAULT_ROOT / f"{stem}_{n}").exists():
            n += 1
        folder = DEFAULT_ROOT / f"{stem}_{n}"
    folder = folder.resolve()
    commits_before = prepare(scenario, scenario_dir, folder, args.arm)
    log = folder.with_name(folder.name + ".blindtest")
    log.mkdir(exist_ok=True)

    phases, results, session = [], [], None
    for i, message in enumerate(scenario["messages"][: args.phases], start=1):
        phase = run_phase(message, folder, log, i, args.model, session, args.timeout * 60, scenario)
        session = phase["session"]
        phases.append(phase)
        calls = checks.read_calls([p["transcript"] for p in phases])
        res = checks.check(args.scenario, i, folder, calls, checks.final_text(phase["transcript"]), commits_before)
        results.append(res)
        for c in res:
            print(f"  [{'x' if c.ok else ' '}] {c.name}" + (f" -- {c.detail}" if c.detail and not c.ok else ""))

    (log / "checks.json").write_text(json.dumps(
        [{"phase": p["phase"], "checks": [c.__dict__ for c in r]} for p, r in zip(phases, results)], indent=2),
        encoding="utf-8")
    (log / "summary.md").write_text(summarize(args.scenario, args.arm, args.model, folder, phases, results),
                                    encoding="utf-8")
    print(f"summary: {log / 'summary.md'}")
    return 0 if all(c.ok for r in results for c in r) else 1


if __name__ == "__main__":
    raise SystemExit(main())
