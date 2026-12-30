"""The student's API keys: saved once with ``set_key``, or in the environment.

A saved key is in the student's home folder, outside every repository. It comes before the environment, since a
terminal of VS Code keeps the variables of when VS Code started. An agent starts ``set_key``, and the student types
the key in a window of their own, so that the agent never sees it.
"""
from __future__ import annotations

import getpass
import json
import os
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from .common import Stop

#: A cloud session can add a key to its requests to the portal, in one of these, and nothing in the session sees it.
HEADERS = {"openai": "X-LLMGrader-OpenAI-Key", "anthropic": "X-LLMGrader-Anthropic-Key"}
VARIABLES = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
COMPANIES = {"openai": "OpenAI", "anthropic": "Anthropic"}
WAIT = 100.0        # seconds to wait for the student. An agent's command is often stopped after 120
COMMAND = "llmgrader_work set_key"
CLOUD = ("Claude can ask you for it with a form (request_credential). Or save it in the settings of your cloud environment, as a network secret for your course portal's host, in the header "
         f"{HEADERS['openai']} or {HEADERS['anthropic']}, with nothing before the key. See "
         "https://sdrangan.github.io/llmgrader/docs/student/claude.html#in-the-cloud")


@dataclass(frozen=True)
class Key:
    value: str
    where: str          # how a message names it


def path() -> Path:
    return Path.home() / ".llmgrader" / "keys.json"


def saved() -> dict[str, str]:
    """The keys that ``set_key`` saved, by company."""
    try:
        d = json.loads(path().read_text(encoding="utf-8"))
        return {p: d[p] for p in VARIABLES if isinstance(d.get(p), str) and d[p]}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, AttributeError):
        raise Stop(f"Your saved keys cannot be read. Save your key again: {COMMAND}") from None


def in_the_cloud() -> bool:
    """Whether this is a cloud session of Claude Code."""
    return os.environ.get("CLAUDE_CODE_REMOTE", "").lower() == "true"


def how(what: str = "yours") -> str:
    """How the student saves a key, where they are."""
    return CLOUD if in_the_cloud() else f"To save {what}: {COMMAND}"


def find(added: list[str] | tuple[str, ...] = ()) -> dict[str, Key]:
    """The key to use for each company that has one. *added* are the companies whose key the portal says is in a header."""
    found = {p: Key(value, f"your saved {COMPANIES[p]} key") for p, value in saved().items()}
    for provider, name in VARIABLES.items():
        value = os.environ.get(name, "").strip()
        if value and provider not in found:
            found[provider] = Key(value, f"your {name}")
        elif provider in added and provider not in found:
            found[provider] = Key("", f"the {COMPANIES[provider]} key that your cloud session adds")
    return found


def secrets() -> tuple[str, ...]:
    """Everything that must never be printed or saved with a grade: the key that is not used, too."""
    return tuple(v for v in (*saved().values(), *(os.environ.get(n, "").strip() for n in VARIABLES.values())) if v)


def company(key: str) -> str:
    """Whose key it is, by how it starts."""
    if not key.startswith("sk-") or len(key) < 20 or not key.isascii() or not key.isprintable() or " " in key:
        raise Stop("That does not look like a key from OpenAI or Anthropic, which starts with sk-. Nothing was saved. "
                   "Copy the whole key, and try again. In some windows you paste with a right click")
    return "anthropic" if key.startswith("sk-ant-") else "openai"


def write(keys: dict[str, str]) -> None:
    at = path()
    if not keys:
        at.unlink(missing_ok=True)
        return
    at.parent.mkdir(mode=0o700, exist_ok=True)
    new = at.with_suffix(".new")
    new.unlink(missing_ok=True)
    # Nobody else on the computer may read it, from the moment that it exists.
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(keys, f)
    os.replace(new, at)


def set_key(remove: bool = False, window: bool = False) -> int:
    if remove:
        there = path().exists()
        write({})
        print("Your saved keys are deleted. A key in the environment is still used" if there else "No key was saved")
        return 0
    if sys.stdin.isatty():
        if not window:
            return ask()
        try:
            return ask()
        except Stop as e:
            print(e)
            return 2
        finally:
            input("\nPress Enter, and close this window. ")
    return ask_in_a_window()


def ask() -> int:
    """Ask for the key. Only for a terminal, where nothing that is typed is shown."""
    print("Paste your API key from OpenAI or Anthropic, and press Enter. It stays hidden: you will not see it.")
    key = getpass.getpass("Key: ").strip()
    provider = company(key)
    try:
        others = saved()
    except Stop:
        others = {}
    write({**others, provider: key})
    print(f"Saved your {COMPANIES[provider]} key for {COMMAND.split()[0]}, in {path()}. It is only sent to your course's portal, "
          "when you have work graded.")
    return 0


# ------------------------------------------------- a window for the student

def open_window() -> subprocess.Popen | bool | None:
    """Open a terminal that asks for the key: its process, True if there is none to watch, or None if it cannot."""
    run = [sys.executable, "-m", "llmgrader_lab", "set_key", "--window"]
    try:
        if sys.platform == "win32":
            return subprocess.Popen(run, creationflags=subprocess.CREATE_NEW_CONSOLE)
        if sys.platform == "darwin":
            line = shlex.join(run).replace("\\", "\\\\").replace('"', '\\"')
            script = f'tell application "Terminal"\nactivate\ndo script "{line}"\nend tell'
            return subprocess.run(["osascript", "-e", script], capture_output=True, timeout=30).returncode == 0 or None
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def stamp() -> int:
    try:
        return path().stat().st_mtime_ns
    except OSError:
        return 0


def ask_in_a_window() -> int:
    """For an agent, whose shell nobody can type in."""
    if in_the_cloud():
        raise Stop("This session runs in the cloud, on a computer that is deleted later, so a key cannot be saved here. " + CLOUD)
    before = stamp()
    window = open_window()
    if window is None:
        raise Stop(f"No window could be opened to ask for your key. Open a terminal yourself, and run:\n  {COMMAND}\nIf that is "
                   f"not found, run:\n  {shlex.join([sys.executable, '-m', 'llmgrader_lab', 'set_key'])}")
    print("A window has opened. Paste your key there, and never into a chat.", flush=True)
    until = time.monotonic() + WAIT
    while time.monotonic() < until:
        ended = window is not True and window.poll() is not None
        if stamp() != before:
            print("Your key is saved.")
            return 0
        if ended:
            break
        time.sleep(0.2)
    print("No key is saved yet. " + ("The window was closed." if ended else "The window is still open, and the key is saved when it "
          "is typed there."))
    return 1
