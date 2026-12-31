"""VS Code's settings for running a lab in steps in its debugger."""
from __future__ import annotations

import json
from pathlib import Path

BUILD = "lab_build.py"
LAUNCH = ".vscode/launch.json"
EXTENSIONS = ".vscode/extensions.json"


def _text(value: dict) -> str:
    return json.dumps(value, indent=2) + "\n"


def launch() -> str:
    """One entry for every lab: it runs the lab that the open file is in. It names no Python, so VS Code uses the one that is selected."""
    return _text({
        "version": "0.2.0",
        "configurations": [{
            "name": "Lab: run up to a step",
            "type": "debugpy",
            "request": "launch",
            "program": f"${{fileDirname}}/{BUILD}",
            "args": ["--through", "${input:step}", "--debug"],
            "cwd": "${fileDirname}",
            "console": "integratedTerminal"}],
        "inputs": [{
            "id": "step",
            "type": "promptString",
            "description": f"The step to run up to, such as draw. {BUILD} --list shows them"}]})


def files() -> dict[str, bytes]:
    """For a course's starter repository."""
    return {LAUNCH: launch().encode("utf-8"),
            EXTENSIONS: _text({"recommendations": ["ms-python.python", "ms-python.debugpy"]}).encode("utf-8")}


def install(root: Path) -> bool:
    """Add the debugger's entry to a work repository that has none. Never changes one that is there."""
    target = root / LAUNCH
    if target.exists() or target.is_symlink():
        return False
    target.parent.mkdir(exist_ok=True)
    target.write_text(launch(), encoding="utf-8", newline="\n")
    return True
