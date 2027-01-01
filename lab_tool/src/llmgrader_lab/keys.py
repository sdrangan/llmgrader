"""The student's API keys: saved once with ``set_key``, or in the environment.

A saved key is in the student's home folder, outside every repository. It comes before the environment, since a
terminal of VS Code keeps the variables of when VS Code started, and GitHub Copilot takes the keys out of its agent's
shell. An agent starts ``set_key``, and the student pastes the key in a window of their own, so that the agent never
sees it.

``set_key`` asks in the first of these that works: a small window (``key_window.py``), this terminal, a new terminal
window. In a cloud session it asks nowhere.
"""
from __future__ import annotations

import getpass
import json
import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .common import Stop

#: A cloud session can add a key to its requests to the portal, in one of these, and nothing in the session sees it.
HEADERS = {"openai": "X-LLMGrader-OpenAI-Key", "anthropic": "X-LLMGrader-Anthropic-Key"}
VARIABLES = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
COMPANIES = {"openai": "OpenAI", "anthropic": "Anthropic"}
WAIT = 100.0        # seconds to wait for the student. An agent's command is often stopped after 120
STARTS = 20.0       # seconds for the window to appear, before the next way is tried
TRIES = 3
COMMAND = "llmgrader_work set_key"
TITLE = "LLM Grader: paste your API key"
READY = "ready"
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


def saved_or_none() -> dict[str, str]:
    """The saved keys, or none if the file is broken: a new key then replaces it."""
    try:
        return saved()
    except Stop:
        return {}


def in_windows() -> dict[str, str]:
    """The keys that are set for the student in Windows, which an agent's shell may lack.

    Only the window uses them, when the student presses the button for it. ``find`` never does: whoever left a key out
    of a shell may have meant to.
    """
    if sys.platform != "win32":
        return {}
    import winreg
    found = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as at:
            for provider, name in VARIABLES.items():
                try:
                    value = str(winreg.QueryValueEx(at, name)[0]).strip()
                except OSError:
                    continue
                if value:
                    found[provider] = value
    except OSError:
        pass
    return found


def in_the_cloud() -> bool:
    """Whether this is a cloud session of Claude Code."""
    return os.environ.get("CLAUDE_CODE_REMOTE", "").lower() == "true"


def how(what: str = "yours") -> str:
    """How the student saves a key, where they are."""
    if in_the_cloud():
        return CLOUD
    left_out = [VARIABLES[p] for p in in_windows() if not os.environ.get(VARIABLES[p], "").strip()] if what == "yours" else []
    return f"To save {what}: {COMMAND}" + (f". Windows has your {' and '.join(left_out)}, but this shell did not get it. The window "
                                           "that opens has a button to use it" if left_out else "")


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


def save(key: str) -> str:
    """Save a key, and return what to tell the student."""
    key = key.strip()
    provider = company(key)
    write({**saved_or_none(), provider: key})
    return (f"Saved your {COMPANIES[provider]} key for {COMMAND.split()[0]}, in {path()}. It is only sent to your course's portal, "
            "when you have work graded.")


def set_key(remove: bool = False, terminal: bool = False, window: bool = False, console: bool = False) -> int:
    """*window* and *console* are for the processes that this command starts itself."""
    if remove:
        there = path().exists()
        write({})
        print("Your saved keys are deleted. A key in the environment is still used" if there else "No key was saved")
        return 0
    if window:
        from . import key_window
        return key_window.show()
    if console:
        return ask_in_this_console()
    if in_the_cloud():
        raise Stop("This session runs in the cloud, on a computer that is deleted later, so a key cannot be saved here. " + CLOUD)
    if terminal and not can_type():
        raise Stop(f"Nobody can type in this shell. {by_hand()}")
    if not terminal and has_screen():
        opened = open_window()
        if opened:
            return wait_for(opened, closes=True)
    if can_type():
        return ask()
    opened = open_console() if has_screen() else None
    if opened is None:
        raise Stop(f"No window could be opened to ask for your key. {by_hand()}")
    return wait_for(opened)


def by_hand() -> str:
    return (f"Open a terminal yourself, and run:\n  {COMMAND} --terminal\nIf that is not found, run:\n  "
            f"{shlex.join([sys.executable, '-m', 'llmgrader_lab', 'set_key', '--terminal'])}")


def can_type() -> bool:
    """Whether somebody can type here. On Windows, isatty() is also true for an input from nowhere (NUL)."""
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    if sys.platform != "win32":
        return True
    import ctypes
    import msvcrt
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    mode = ctypes.c_ulong()
    try:
        return bool(kernel32.GetConsoleMode(msvcrt.get_osfhandle(sys.stdin.fileno()), ctypes.byref(mode)))
    except (OSError, ValueError):
        return False


def has_screen() -> bool:
    """Whether the student would see a window that opens. Over SSH, it would open on the other computer."""
    if sys.platform in ("win32", "darwin"):
        return not os.environ.get("SSH_CONNECTION")
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def ask() -> int:
    """Ask for the key. Only for a terminal, where nothing that is typed is shown."""
    print("Paste your API key from OpenAI or Anthropic, and press Enter. NOTHING APPEARS when you paste: the key stays hidden.\n"
          "If Ctrl+V does not paste, try a right click.", flush=True)
    for left in reversed(range(TRIES)):
        try:
            print(save(getpass.getpass("Key: ")))
            return 0
        except EOFError:
            raise Stop("No key was typed. Nothing was saved") from None
        except Stop as e:
            if not left:
                raise
            print(f"{e}.\n")
    return 2


def ask_in_this_console() -> int:
    """In the terminal window that ``open_console`` opened."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(TITLE)
    else:
        print(f"\033]0;{TITLE}\007", end="")
    print(f"{TITLE}\n{'=' * len(TITLE)}\n")
    try:
        return ask()
    except Stop as e:
        print(e)
        return 2
    finally:
        input("\nPress Enter, and close this window. ")


# ------------------------------------------------- a window for the student

def open_window() -> subprocess.Popen | None:
    """Open the small window, and return its process once it is on the screen. None if this computer cannot show it."""
    run = [sys.executable, "-m", "llmgrader_lab", "set_key", "--window"]
    hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        window = subprocess.Popen(run, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **hidden)
    except OSError:
        return None
    # In a thread, since a window that neither opens nor fails must not hold the command.
    lines: list[bytes] = []
    reader = threading.Thread(target=lambda: lines.append(window.stdout.readline()), daemon=True)
    reader.start()
    reader.join(STARTS)
    if lines and lines[0].strip() == READY.encode():
        return window
    window.kill()
    return None


def open_console() -> subprocess.Popen | bool | None:
    """Open a terminal that asks for the key: its process, True if there is none to watch, or None if it cannot."""
    run = [sys.executable, "-m", "llmgrader_lab", "set_key", "--console"]
    try:
        if sys.platform == "win32":
            return subprocess.Popen(run, creationflags=subprocess.CREATE_NEW_CONSOLE)
        if sys.platform == "darwin":
            line = shlex.join(run).replace("\\", "\\\\").replace('"', '\\"')
            script = f'tell application "Terminal"\nactivate\ndo script "{line}"\nend tell'
            return subprocess.run(["osascript", "-e", script], capture_output=True, timeout=30).returncode == 0 or None
        for name, option in (("gnome-terminal", "--"), ("konsole", "-e"), ("x-terminal-emulator", "-e"), ("xterm", "-e")):
            if shutil.which(name):
                # It may hand the work to a terminal that already runs, and end at once.
                subprocess.Popen([name, option, *run], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
                return True
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def stamp() -> int:
    try:
        return path().stat().st_mtime_ns
    except OSError:
        return 0


def wait_for(window: subprocess.Popen | bool, closes: bool = False) -> int:
    """Wait for the student. *closes*: the window closes by itself once the key is saved."""
    before = stamp()
    print(f'A window has opened, named "{TITLE}". It can be behind another window: look for it on the taskbar or in the Dock. Paste your key '
          f"there, and never into a chat. This command waits up to {WAIT:.0f} seconds.", flush=True)
    until = time.monotonic() + WAIT
    while time.monotonic() < until:
        ended = window is not True and window.poll() is not None
        if stamp() != before:
            print("Your key is saved.", flush=True)
            if closes and not ended:
                # An agent's shell can take the window with it when it ends, before the student has read it.
                try:
                    window.wait(10)
                except subprocess.TimeoutExpired:
                    pass
            return 0
        if ended:
            break
        time.sleep(0.2)
    print("No key is saved yet. " + ("The window was closed, or the key was not accepted." if ended else "The window is still open, and the "
          "key is saved when it is pasted there.") + f" To try in a terminal of your own: {COMMAND} --terminal")
    return 1
