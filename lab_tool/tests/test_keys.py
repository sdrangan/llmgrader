"""`set_key`, and which key pays for a grade."""
import json
import os
import stat
import subprocess
import sys

import pytest

from conftest import KEY, typed
from llmgrader_lab import key_window, keys
from llmgrader_lab.cli import main

OPENAI = "sk-proj-SAVED_SENTINEL_1234"
CLAUDE = "sk-ant-api03-SAVED_SENTINEL_5678"


@pytest.fixture
def types(fake, monkeypatch):
    """The student types this key in a terminal."""
    def do(key):
        monkeypatch.setattr(keys, "can_type", lambda: True)
        monkeypatch.setattr("getpass.getpass", lambda prompt: key)
        return main(["set_key"])
    return do


def test_a_key_is_saved_once(types, capsys):
    assert types(f" {OPENAI}\n") == 0 == types(CLAUDE)
    assert json.loads(keys.path().read_text()) == {"openai": OPENAI, "anthropic": CLAUDE}
    if os.name == "posix":
        assert stat.S_IMODE(keys.path().stat().st_mode) == 0o600
    out = capsys.readouterr()
    assert "OpenAI" in out.out and "Anthropic" in out.out and "SENTINEL" not in out.out + out.err
    assert main(["set_key", "--remove"]) == 0 and not keys.path().exists()
    assert main(["set_key", "--remove"]) == 0


@pytest.mark.parametrize("bad", ["", "\x16", "sk-short", "AIza" + "x" * 30, "sk-" + "a b" * 10, "sk-" + "\u2022" * 30])
def test_what_is_not_a_key_is_not_saved(types, capsys, bad):
    assert types(OPENAI) == 0
    assert types(bad) == 2 and "Nothing was saved" in capsys.readouterr().err
    assert keys.saved() == {"openai": OPENAI}


def test_a_saved_key_comes_first(types, loose, fake, capsys, monkeypatch):
    d = loose.start("u", {"Q": typed()})
    (d / "q.md").write_text("x")
    types(OPENAI)
    capsys.readouterr()
    fake.next = [fake.done(feedback=f"{OPENAI} and {KEY}")]
    assert main(["grade", "u", "--yes"]) == 0
    out = capsys.readouterr().out
    assert fake.started[0][0]["api_key"] == OPENAI and "paid by your saved OpenAI key" in out
    assert main(["copy_grades", "u"]) == 0 == main(["submit", "u"])
    assert "SENTINEL" not in out + capsys.readouterr().out
    assert not [p for p in loose.root.rglob("*") if p.is_file() and b"SENTINEL" in p.read_bytes()]

    main(["set_key", "--remove"])
    types(CLAUDE)
    monkeypatch.delenv("OPENAI_API_KEY")
    assert main(["grade", "u", "--yes", "--regrade"]) == 0
    assert (fake.started[1][0]["model"], fake.started[1][0]["api_key"]) == ("c-small", CLAUDE)
    keys.path().write_text("{")
    assert main(["grade", "u", "--yes", "--regrade"]) == 2 and "Save your key again" in capsys.readouterr().err
    assert types(CLAUDE) == 0 and keys.saved() == {"anthropic": CLAUDE}


def test_a_rejected_key_can_be_typed_again(fake, capsys, monkeypatch):
    monkeypatch.setattr(keys, "can_type", lambda: True)
    typed_keys = iter(["mykey", OPENAI])
    monkeypatch.setattr("getpass.getpass", lambda prompt: next(typed_keys))
    assert main(["set_key", "--terminal"]) == 0 and keys.saved() == {"openai": OPENAI}
    out = capsys.readouterr().out
    assert "does not look like a key" in out and "SENTINEL" not in out

    def nothing(prompt):
        raise EOFError
    monkeypatch.setattr("getpass.getpass", nothing)
    assert main(["set_key"]) == 2 and "No key was typed" in capsys.readouterr().err


class Window:
    def __init__(self, does=lambda: None, ended=False):
        self.does, self.ended = does, ended

    def poll(self):
        self.does()
        return 0 if self.ended else None

    def wait(self, timeout):
        self.ended = True


@pytest.fixture
def screen(fake, monkeypatch):
    """A screen, and a shell where nobody can type, as an agent has it."""
    monkeypatch.setattr(keys, "has_screen", lambda: True)
    monkeypatch.setattr(keys, "can_type", lambda: False)
    monkeypatch.setattr(keys, "WAIT", 0.3)
    monkeypatch.setattr("getpass.getpass", lambda prompt: pytest.fail("it asked in a shell where nobody can type"))

    def opens(window=None, console=None):
        monkeypatch.setattr(keys, "open_window", lambda: window)
        monkeypatch.setattr(keys, "open_console", lambda: console)
    return opens


def test_an_agent_opens_a_window(screen, capsys, monkeypatch):
    window = Window(lambda: keys.write({"openai": OPENAI}))
    screen(window)
    assert main(["set_key"]) == 0 and window.ended
    out = capsys.readouterr().out
    assert keys.TITLE in out and "Your key is saved" in out and "SENTINEL" not in out
    screen(Window(ended=True))
    assert main(["set_key"]) == 1 and "was closed, or the key was not accepted" in capsys.readouterr().out
    screen(Window())
    assert main(["set_key"]) == 1 and "still open" in capsys.readouterr().out


def test_a_terminal_window_if_the_small_one_cannot_open(screen, capsys):
    screen(None, Window(lambda: keys.write({"openai": OPENAI})))
    assert main(["set_key"]) == 0
    screen(None, True)
    assert main(["set_key"]) == 1 and "still open" in capsys.readouterr().out
    screen(None, None)
    assert main(["set_key"]) == 2 and "set_key --terminal" in capsys.readouterr().err


def test_a_real_terminal_gets_the_window_too(screen, capsys, monkeypatch):
    """An agent of VS Code can have a real terminal, and the student does not look for a question there."""
    monkeypatch.setattr(keys, "can_type", lambda: True)
    screen(Window(lambda: keys.write({"openai": OPENAI})), None)
    assert main(["set_key"]) == 0 and keys.saved() == {"openai": OPENAI}
    monkeypatch.setattr("getpass.getpass", lambda prompt: CLAUDE)
    assert main(["set_key", "--terminal"]) == 0 and set(keys.saved()) == {"openai", "anthropic"}
    main(["set_key", "--remove"])
    screen(None, None)
    assert main(["set_key"]) == 0 and keys.saved() == {"anthropic": CLAUDE}


def test_no_screen_and_nobody_to_type(fake, capsys, monkeypatch):
    monkeypatch.setattr(keys, "can_type", lambda: False)
    for more in ([], ["--terminal"]):
        assert main(["set_key", *more]) == 2 and "Open a terminal yourself" in capsys.readouterr().err


@pytest.mark.parametrize("types_here", [True, False])
def test_the_cloud_saves_nothing(screen, capsys, monkeypatch, types_here):
    monkeypatch.setattr(keys, "can_type", lambda: types_here)
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    for more in ([], ["--terminal"]):
        assert main(["set_key", *more]) == 2 and "in the cloud" in capsys.readouterr().err
    assert not keys.path().exists()


def test_an_input_from_nowhere_is_no_terminal(monkeypatch):
    with open(os.devnull) as nowhere:
        monkeypatch.setattr("sys.stdin", nowhere)
        assert not keys.can_type()
    monkeypatch.setattr("sys.stdin", None)
    assert not keys.can_type()


@pytest.mark.parametrize("platform, names, seen", [
    ("win32", {}, True), ("darwin", {}, True), ("linux", {}, False), ("linux", {"DISPLAY": ":0"}, True),
    ("linux", {"DISPLAY": ":10", "SSH_CONNECTION": "x"}, True), ("win32", {"SSH_CONNECTION": "x"}, False),
    ("darwin", {"SSH_CONNECTION": "x"}, False)])
def test_when_there_is_a_screen(monkeypatch, platform, names, seen):
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "SSH_CONNECTION"):
        monkeypatch.delenv(name, raising=False)
    for name, value in names.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(sys, "platform", platform)
    assert keys.has_screen() is seen


@pytest.mark.parametrize("platform", ["win32", "darwin", "linux"])
def test_the_terminal_window_of_each_system(monkeypatch, platform):
    ran = []
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "executable", '/a "b"/python')
    monkeypatch.setattr(subprocess, "CREATE_NEW_CONSOLE", 16, raising=False)
    monkeypatch.setattr(subprocess, "Popen", lambda run, **k: ran.append((run, k)) or "window")
    monkeypatch.setattr(subprocess, "run", lambda run, **k: ran.append((run, k)) or subprocess.CompletedProcess(run, 0))
    monkeypatch.setattr("shutil.which", lambda name: name if name == "xterm" else None)
    got = keys.open_console()
    asks = ["-m", "llmgrader_lab", "set_key", "--console"]
    if platform == "linux":
        assert got is True and ran[0][0] == ["xterm", "-e", sys.executable, *asks]
        monkeypatch.setattr("shutil.which", lambda name: None)
        assert keys.open_console() is None
    elif platform == "win32":
        assert got == "window" and ran[0][0][1:] == asks and ran[0][1] == {"creationflags": 16}
    else:
        assert got is True and ran[0][0][:2] == ["osascript", "-e"]
        assert """do script "'/a \\"b\\"/python' -m llmgrader_lab set_key --console\"""" in ran[0][0][2]


@pytest.mark.parametrize("program, opens", [
    ("print('ready', flush=True); input()", True), ("raise SystemExit(3)", False), ("import time; time.sleep(60)", False)])
def test_the_window_says_when_it_is_open(monkeypatch, tmp_path, program, opens):
    """A window that fails, or that never appears, gives way to the next way to ask."""
    (tmp_path / "llmgrader_lab").mkdir()
    (tmp_path / "llmgrader_lab" / "__init__.py").write_text("")
    (tmp_path / "llmgrader_lab" / "__main__.py").write_text(program.replace("input()", "import time; time.sleep(60)"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(keys, "STARTS", 10 if "sleep" not in program else 1)
    window = keys.open_window()
    assert (window is not None) is opens
    if window:
        window.kill()
        window.wait()


@pytest.fixture
def root(fake, monkeypatch):
    tk = pytest.importorskip("tkinter")
    monkeypatch.setattr(keys, "in_windows", lambda: {"anthropic": CLAUDE})
    try:
        root = tk.Tk()
    except tk.TclError as e:
        pytest.skip(f"no screen: {e}")
    root.withdraw()
    key_window.fill(root)
    yield root
    root.destroy()


def inside(root, name):
    return next(w for w in root.winfo_children()[0].winfo_children() if w.winfo_name() == name)


def test_the_window_takes_a_second_try(root, capsys):
    said = inside(root, "said")
    assert root.title() == keys.TITLE and inside(root, "key").cget("show") == "\u2022"
    inside(root, "key").insert(0, "mykey")
    inside(root, "save").invoke()
    assert not root.saved and "does not look like a key" in root.getvar(str(said.cget("textvariable"))) and not keys.path().exists()
    assert inside(root, "key").get() == ""
    inside(root, "key").insert(0, f" {OPENAI} ")
    inside(root, "save").invoke()
    assert root.saved and keys.saved() == {"openai": OPENAI} and inside(root, "key").get() == ""
    shown = root.getvar(str(said.cget("textvariable")))
    assert "Saved your OpenAI key" in shown and "SENTINEL" not in shown + capsys.readouterr().out


def test_the_real_window_opens(root):
    """In its own process, as `set_key` starts it. It is on the screen for a moment."""
    window = keys.open_window()
    assert window is not None and window.poll() is None
    window.kill()
    window.wait()


def test_the_window_uses_the_key_of_windows_only_when_asked(root):
    assert keys.saved() == {} == {k: v for k, v in keys.find().items() if k == "anthropic"}
    assert "SENTINEL" not in inside(root, "use_anthropic").cget("text")
    inside(root, "use_anthropic").invoke()
    assert root.saved and keys.saved() == {"anthropic": CLAUDE}


def test_a_key_that_the_shell_did_not_get(fake, monkeypatch):
    monkeypatch.setattr(keys, "in_windows", lambda: {"openai": OPENAI, "anthropic": CLAUDE})
    said = keys.how()
    assert "Windows has your ANTHROPIC_API_KEY, but" in said and "OPENAI" not in said and "SENTINEL" not in said
    assert "anthropic" not in keys.find()


def test_a_key_that_a_cloud_session_adds(loose, fake, capsys, monkeypatch):
    d = loose.start("u", {"Q": typed()})
    (d / "q.md").write_text("x")
    monkeypatch.delenv("OPENAI_API_KEY")
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    capsys.readouterr()
    assert main(["grade", "u", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "no key of yours" in out and "X-LLMGrader-OpenAI-Key" in out and "llmgrader_work set_key" not in out
    fake.header_keys = ["anthropic"]
    assert main(["grade", "u", "--yes"]) == 0
    assert "paid by the Anthropic key that your cloud session adds" in capsys.readouterr().out
    # The tool has no key to send: the portal takes the header's.
    assert fake.started[0][0]["model"] == "c-small" and not fake.started[0][0].get("api_key")


def test_a_dry_run_speaks_of_the_key_before_the_first_answer(loose, fake, capsys, monkeypatch):
    loose.start("u", {"Q": typed()})
    capsys.readouterr()
    assert main(["grade", "u", "--dry-run"]) == 1
    out = capsys.readouterr().out
    assert "To grade, there is your OPENAI_API_KEY" in out and KEY not in out
    monkeypatch.delenv("OPENAI_API_KEY")
    assert main(["grade", "u", "--dry-run"]) == 1
    assert "no key of yours yet" in (out := capsys.readouterr().out) and "llmgrader_work set_key" in out
    fake.header_keys = ["anthropic"]
    assert main(["grade", "u", "--dry-run"]) == 1
    assert "the Anthropic key that your cloud session adds" in capsys.readouterr().out
    assert main(["grade", "u"]) == 1 and "To grade, there is" not in capsys.readouterr().out
    assert fake.started == []


def test_a_key_of_the_students_own_comes_before_the_headers(fake, monkeypatch):
    assert keys.find(["openai"])["openai"].value == KEY
    monkeypatch.delenv("OPENAI_API_KEY")
    keys.write({"openai": OPENAI})
    assert keys.find(["openai"])["openai"].value == OPENAI
    assert keys.find(["someone-new"]).keys() == {"openai"}
