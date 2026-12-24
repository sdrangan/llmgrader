#!/usr/bin/env python3
"""Check that an installed (not editable) llmgrader can run a portal.

Not a pytest module: the test suite runs from a checkout, where every file is
on disk whether or not the package ships it.  CI builds a wheel, installs it
into a clean venv with the [serve] extra, and runs this from outside the
repository:

    <venv>/bin/python -I tests/packaging/check_installed.py --checkout .

See plans/portal_repo.md, 1.1.
"""

import argparse
import os
import signal
import socket
import subprocess
import sys
import sysconfig
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import llmgrader

PACKAGE = Path(llmgrader.__file__).resolve().parent
BIN = Path(sysconfig.get_path("scripts"))
START = "llmgrader.app:create_app()"   # what a portal's start command names


def check_files(checkout: Path) -> None:
    """Every file git tracks under llmgrader/ is in the installed package."""
    tracked = subprocess.run(
        ["git", "-C", str(checkout), "ls-files", "-z", "llmgrader"],
        check=True, capture_output=True, text=True,
    ).stdout.split("\0")
    missing = [name for name in tracked if name and not (PACKAGE.parent / name).is_file()]
    assert not missing, f"not installed; add to package-data in pyproject.toml: {missing}"


def check_scripts(work: Path) -> None:
    """The commands that copy files out of the package find them."""
    listed = subprocess.run(
        [BIN / "llmgrader_agent_setup", "--list"],
        cwd=work, check=True, capture_output=True, text=True,
    ).stdout
    for skill in (PACKAGE / "agent" / "skills").glob("*/SKILL.md"):
        assert skill.parent.name in listed, f"{skill.parent.name} not listed:\n{listed}"

    unit = work / "unit.xml"
    unit.write_text("<unit/>", encoding="utf-8")
    subprocess.run(
        [BIN / "build_autograder", "--schema", unit], cwd=work, check=True, capture_output=True
    )
    assert (work / "autograder.zip").is_file()


def get(url: str) -> tuple[int, str]:
    with urllib.request.urlopen(url, timeout=10) as response:
        return response.status, response.read().decode("utf-8")


def check_server(work: Path) -> None:
    """The production start command serves the UI, and writes only to storage."""
    cwd, storage = work / "portal", work / "storage"
    cwd.mkdir()
    storage.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    log_path = work / "server.log"
    env = {**os.environ, "LLMGRADER_STORAGE_PATH": str(storage), "PYTHONDONTWRITEBYTECODE": "1"}
    with open(log_path, "w") as log:
        server = subprocess.Popen(
            [BIN / "gunicorn", "--bind", f"127.0.0.1:{port}", START],
            cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT,
        )
    try:
        for _ in range(120):
            assert server.poll() is None, "gunicorn exited"
            try:
                status, page = get(base + "/")
                break
            except urllib.error.HTTPError:
                raise
            except OSError:
                time.sleep(0.25)
        else:
            raise AssertionError("gunicorn did not answer within 30 s")
        assert status == 200 and "/static/js/" in page, page[:500]
        for asset in (PACKAGE / "static").rglob("*.js"):
            path = asset.relative_to(PACKAGE).as_posix()
            assert get(f"{base}/{path}")[0] == 200, path
    except BaseException:
        print(log_path.read_text(), file=sys.stderr)
        raise
    finally:
        server.send_signal(signal.SIGTERM)
        server.wait(timeout=30)

    assert (storage / "db" / "llmgrader.db").is_file()
    stray = [str(path.relative_to(cwd)) for path in cwd.rglob("*")]
    assert not stray, f"the portal wrote to its working directory: {stray}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--checkout", type=Path, required=True, help="the llmgrader repository")
    checkout = parser.parse_args().checkout.resolve()
    assert checkout not in PACKAGE.parents or "site-packages" in PACKAGE.parts, (
        f"llmgrader was imported from the checkout ({PACKAGE}); install it without -e"
    )
    print(f"Checking {PACKAGE}")
    check_files(checkout)
    print("ok: every tracked file is installed")
    with tempfile.TemporaryDirectory() as tmp:
        check_scripts(Path(tmp))
        print("ok: llmgrader_agent_setup and build_autograder find their files")
        check_server(Path(tmp))
        print(f'ok: gunicorn "{START}" serves the UI')
    return 0


if __name__ == "__main__":
    sys.exit(main())
