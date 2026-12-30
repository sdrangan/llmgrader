"""`set_key`, and which key pays for a grade."""
import json
import os
import stat
import subprocess
import sys

import pytest

from conftest import KEY, typed
from llmgrader_lab import keys
from llmgrader_lab.cli import main

OPENAI = "sk-proj-SAVED_SENTINEL_1234"
CLAUDE = "sk-ant-api03-SAVED_SENTINEL_5678"


class Terminal:
    def isatty(self):
        return True


@pytest.fixture
def types(fake, monkeypatch):
    """The student types this key in a terminal."""
    def do(key):
        monkeypatch.setattr("sys.stdin", Terminal())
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


class Window:
    def __init__(self, does=lambda: None, ended=False):
        self.does, self.ended = does, ended

    def poll(self):
        self.does()
        return 0 if self.ended else None


def test_an_agent_opens_a_window(fake, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", type("Pipe", (), {"isatty": lambda self: False})())
    monkeypatch.setattr(keys, "WAIT", 0.3)
    monkeypatch.setattr(keys, "open_window", lambda: Window(lambda: keys.write({"openai": OPENAI})))
    assert main(["set_key"]) == 0
    out = capsys.readouterr().out
    assert "Your key is saved" in out and "SENTINEL" not in out
    monkeypatch.setattr(keys, "open_window", lambda: Window(ended=True))
    assert main(["set_key"]) == 1 and "was closed" in capsys.readouterr().out
    monkeypatch.setattr(keys, "open_window", lambda: True)
    assert main(["set_key"]) == 1 and "still open" in capsys.readouterr().out
    monkeypatch.setattr(keys, "open_window", lambda: None)
    assert main(["set_key"]) == 2 and "Open a terminal yourself" in capsys.readouterr().err
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    assert main(["set_key"]) == 2 and "in the cloud" in capsys.readouterr().err


@pytest.mark.parametrize("platform", ["win32", "darwin", "linux"])
def test_the_window_of_each_system(monkeypatch, platform):
    ran = []
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(sys, "executable", '/a "b"/python')
    monkeypatch.setattr(subprocess, "CREATE_NEW_CONSOLE", 16, raising=False)
    monkeypatch.setattr(subprocess, "Popen", lambda run, **k: ran.append((run, k)) or "window")
    monkeypatch.setattr(subprocess, "run", lambda run, **k: ran.append((run, k)) or subprocess.CompletedProcess(run, 0))
    got = keys.open_window()
    if platform == "linux":
        assert got is None and ran == []
    elif platform == "win32":
        assert got == "window" and ran[0][0][1:] == ["-m", "llmgrader_lab", "set_key", "--window"] and ran[0][1] == {"creationflags": 16}
    else:
        assert got is True and ran[0][0][:2] == ["osascript", "-e"]
        assert """do script "'/a \\"b\\"/python' -m llmgrader_lab set_key --window\"""" in ran[0][0][2]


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
