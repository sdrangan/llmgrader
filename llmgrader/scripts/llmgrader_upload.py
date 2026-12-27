#!/usr/bin/env python3
"""Validate, build and upload a course to its portal, and check it is served.

    llmgrader_upload                    # run in the solutions repo, like create_soln_pkg
    llmgrader_upload --dry-run          # says what would change, sends nothing
    llmgrader_upload --allow-removed    # dropping a unit or question is intended

The course id, and normally the portal's address, come from
``llmgrader_config.xml``.  The course's upload token comes from
``LLMGRADER_UPLOAD_TOKEN`` and nowhere else: an option would end up in shell
history.  It is never printed.

Exit codes:

    0  the portal serves this content
    1  the course has a problem: invalid, does not build, uncommitted changes
    2  wrong usage or settings
    3  the portal refused the token
    4  the portal refused the package, removed questions included
    5  the portal could not be reached, or what it serves could not be confirmed

See docs/admin/buildcourse/release.md and plans/portal_repo.md, 5.0.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit

import requests

from llmgrader.scripts import create_soln_pkg
from llmgrader.services.authoring_check import check_path
from llmgrader.services.package_archive import MAX_ARCHIVE_BYTES
from llmgrader.services.package_contents import (
    Changes, compare_contents, describe_removed, package_contents)
from llmgrader.services.package_info import read_package_info
from llmgrader.services.upload_tokens import TOKEN_RE

TOKEN_ENV = "LLMGRADER_UPLOAD_TOKEN"
CONFIG = "llmgrader_config.xml"

OK, COURSE, USAGE, TOKEN, REFUSED, UNCONFIRMED = 0, 1, 2, 3, 4, 5

# Render's free services sleep, and take about a minute to answer again.
WAKE_LIMIT_S = 180
RETRY_EVERY_S = 5
CONNECT_TIMEOUT_S = 30
READ_TIMEOUT_S = 90
SEND_TIMEOUT_S = 300
RETRY_STATUSES = {429, 500, 502, 503, 504}

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class Stop(Exception):
    """End the run with *code*, telling the user *message*."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


def read_config(path: Path) -> tuple[str, str]:
    """``(course id, portal address)``; the address may be ``""``."""
    if not path.is_file():
        raise Stop(USAGE, f"No {CONFIG} here. Run this in the course's solutions repo.")
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise Stop(COURSE, f"{path}: not valid XML: {exc}")
    course_id = (root.findtext("course/course_id") or "").strip()
    if not course_id:
        raise Stop(COURSE, f"{CONFIG} has no <course_id>, which says which course to update.")
    return course_id, (root.findtext("course/portal") or "").strip()


def check_portal(address: str) -> str:
    """The portal's origin, or a refusal: https only, except on this machine."""
    if not address:
        raise Stop(USAGE, "No portal address. Add <portal>https://...</portal> at the end of "
                          f"<course> in {CONFIG}, or pass --portal.")
    try:
        parts = urlsplit(address)
        host, _ = parts.hostname, parts.port
    except ValueError:
        host = None
    if not host or parts.scheme not in ("http", "https"):
        raise Stop(USAGE, f"Not a portal address: {address!r}. Give it as https://<portal>.")
    if parts.username is not None or parts.query or parts.fragment or parts.path.strip("/"):
        raise Stop(USAGE, "Give the portal's bare address, https://<portal>, with nothing after it.")
    if parts.scheme != "https" and host not in LOCAL_HOSTS:
        raise Stop(USAGE, f"Refusing to send the token over http to {host}. Use https.")
    return f"{parts.scheme}://{parts.netloc}"


def read_token() -> str:
    token = (os.environ.get(TOKEN_ENV) or "").strip()
    if not token:
        raise Stop(USAGE, f"{TOKEN_ENV} is not set. An admin creates the token in Manage "
                          "Courses, and it belongs in a GitHub secret or your environment.")
    # Checked here, because an error about a malformed header would quote it.
    if not TOKEN_RE.fullmatch(token):
        raise Stop(USAGE, f"{TOKEN_ENV} does not hold an upload token, which starts with "
                          "'llmgup_'. (LLMGRADER_MCP_TOKEN is a different one.)")
    return token


# ---------------------------------------------------------------------------
# The portal
# ---------------------------------------------------------------------------


class _Bearer(requests.auth.AuthBase):
    """The token as an auth object, which a .netrc entry cannot override."""

    def __init__(self, token: str):
        self._token = token

    def __call__(self, request):
        request.headers["Authorization"] = f"Bearer {self._token}"
        return request


class Portal:
    def __init__(self, origin: str, course_id: str, token: str, *, say=print):
        self.origin = origin
        self.url = f"{origin}/api/courses/{course_id}/package"
        self.course_id = course_id
        self.auth = _Bearer(token)
        self.say = say

    def _check(self, response) -> None:
        """Stop on an answer that is not this address's own."""
        status = response.status_code
        if 300 <= status < 400:
            raise Stop(USAGE, f"{self.origin} answered with a redirect, which is not followed "
                              "so that the token goes nowhere else. Check the portal's address.")
        if status == 401:
            raise Stop(TOKEN, f"The portal did not accept the token for '{self.course_id}'. It "
                              "may be another course's, revoked, or for a course this portal "
                              "does not have. Nothing was changed.")
        if status in (404, 405):
            raise Stop(USAGE, f"{self.origin} has no address for uploading a package. Check that "
                              "it is the portal, and that it runs LLM Grader 0.4.0 or later.")

    def served(self, limit: float = WAKE_LIMIT_S) -> dict:
        """What the portal serves for the course, waiting for it to wake up."""
        deadline = time.monotonic() + limit
        told = False
        while True:
            try:
                response = requests.get(self.url, auth=self.auth, allow_redirects=False,
                                        timeout=(CONNECT_TIMEOUT_S, READ_TIMEOUT_S))
                problem = f"it answered {response.status_code}"
            except (requests.ConnectionError, requests.Timeout) as exc:
                response, problem = None, type(exc).__name__
            if response is not None and response.status_code not in RETRY_STATUSES:
                self._check(response)
                payload = _json(response)
                if response.status_code != 200 or not isinstance(payload.get("units"), dict):
                    raise Stop(USAGE, f"{self.origin} did not answer as a portal does "
                                      f"(status {response.status_code}).")
                return payload
            if time.monotonic() + RETRY_EVERY_S > deadline:
                raise Stop(UNCONFIRMED, f"{self.origin} did not answer within {limit:.0f} s "
                                        f"({problem}).")
            if not told:
                self.say("Waiting for the portal. One that was asleep takes about a minute.")
                told = True
            time.sleep(RETRY_EVERY_S)

    def send(self, archive: Path, *, allow_removed: bool) -> None:
        """Send the package, once.  A lost answer is left to the read-back."""
        try:
            with open(archive, "rb") as body:
                response = requests.put(
                    self.url, data=body, auth=self.auth, allow_redirects=False,
                    params={"allow_removed": "1"} if allow_removed else None,
                    headers={"Content-Type": "application/zip"},
                    timeout=(CONNECT_TIMEOUT_S, SEND_TIMEOUT_S))
        except (requests.ConnectionError, requests.Timeout) as exc:
            self.say(f"The portal's answer was lost ({type(exc).__name__}). Checking what it serves.")
            return
        self._check(response)
        if response.status_code >= 500:
            self.say(f"The portal answered {response.status_code}. Checking what it serves.")
            return
        if response.status_code != 200:
            payload = _json(response)
            message = str(payload.get("error") or f"status {response.status_code}")
            if payload.get("code") == "removed":
                message += "\nIf this is intended, run again with --allow-removed."
            raise Stop(REFUSED, f"The portal refused the package: {message}")


def _json(response) -> dict:
    try:
        payload = response.json()
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


# ---------------------------------------------------------------------------
# The course
# ---------------------------------------------------------------------------


def validate(config: Path) -> None:
    report = check_path(config)
    if report.errors:
        raise Stop(COURSE, "The course does not validate, so nothing was built:\n"
                           + "\n".join(f"  {error}" for error in report.errors))


def build(config: Path) -> dict:
    """Build ``soln_package/`` and its zip here; its ``package_info.json``."""
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = create_soln_pkg.main(["--config", str(config)])
    if code:
        raise Stop(COURSE, f"The package did not build:\n{output.getvalue().strip()}")
    for line in output.getvalue().splitlines():
        if line.lstrip().startswith("Warning"):
            print(line.strip())
    return read_package_info("soln_package")


def uncommitted(info: dict) -> list[str]:
    """What the package was built from that no commit records."""
    sources = info.get("sources") or {}
    problems = [f"{repo}: {state}" for repo, state in sources.items()
                if not state.endswith("(clean)")]
    outside = info.get("inputs_outside_git", 0)
    if outside:
        problems.append(f"{outside} source file{'s' if outside != 1 else ''} or folders "
                        "in no git repository")
    return problems


def change_lines(changes: Changes) -> list[str]:
    lines = []
    for label, items in (("added", changes.added), ("changed", changes.changed),
                         ("removed", changes.removed)):
        by_unit: dict[str, list[str]] = {}
        for unit, qtag in items:
            by_unit.setdefault(unit, []).append(qtag)
        lines += [f"{label}: {unit}: {', '.join(qtags)}" for unit, qtags in by_unit.items()]
    return lines or ["No question changed, but something else did: a figure, the course "
                     "materials or the course's settings."]


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------


def run(args, summary: list[str]) -> None:
    config = Path(CONFIG)
    course_id, configured = read_config(config)
    origin = check_portal((args.portal or configured).strip())
    portal = Portal(origin, course_id, read_token())
    summary.append(f"Course `{course_id}` on {origin}")

    # First, so that a sleeping portal wakes while nothing waits on it, and a
    # wrong token is found before a build.
    served = portal.served()
    print(f"{course_id} on {origin} serves {served.get('version') or 'no package'}.")

    validate(config)
    info = build(config)
    archive = Path("soln_package.zip")
    version, sha = info["version"], info["content_sha256"]
    commits = ", ".join(f"{repo} {state}" for repo, state in (info.get("sources") or {}).items())
    print(f"Built {version}" + (f" from {commits}." if commits else "."))

    dirty = uncommitted(info)
    if dirty:
        message = "The package holds changes that no commit records:\n" + "\n".join(
            f"  {line}" for line in dirty)
        if not args.allow_dirty:
            raise Stop(COURSE, message + "\nCommit them, or pass --allow-dirty.")
        print(message)

    if served.get("content_sha256") == sha:
        print("The portal already serves this content. Nothing to send.")
        summary.append(f"Already serving this content, as version `{served.get('version')}`.")
        return

    changes = compare_contents(served["units"], package_contents("soln_package"))
    lines = change_lines(changes)
    print("\n".join(f"  {line}" for line in lines))
    detail = [f"- {_plain(line)}" for line in lines]
    if archive.stat().st_size > MAX_ARCHIVE_BYTES:
        raise Stop(REFUSED, f"The package is {archive.stat().st_size // (1024 * 1024)} MB, over "
                            f"the portal's limit of {MAX_ARCHIVE_BYTES // (1024 * 1024)} MB.")
    if changes.removed and not args.allow_removed:
        raise Stop(REFUSED, "This package drops questions the course has now: "
                            f"{describe_removed(changes)}.\nLinks, QR codes and saved answers "
                            "depend on them. If this is intended, run again with --allow-removed.")

    if args.dry_run:
        print("Dry run: nothing was sent.")
        summary += ["Dry run, nothing sent. It would change:", *detail]
        return

    size = archive.stat().st_size / (1024 * 1024)
    print(f"Sending {size:.1f} MB.")
    portal.send(archive, allow_removed=args.allow_removed)

    now = portal.served()
    if now.get("version") != version or now.get("content_sha256") != sha:
        raise Stop(UNCONFIRMED, f"The portal serves {now.get('version')}, not {version}. The "
                                "upload did not take effect. Run this again.")
    print(f"The portal now serves {version}: {origin}/c/{course_id}/")
    summary += [f"Now serving version `{version}`"
                + (f", from {_plain(commits)}." if commits else "."), "", *detail]


def _plain(text: str) -> str:
    """Text for the Markdown summary with nothing in it read as markup."""
    return "".join(f"\\{ch}" if ch in "\\`*_[]<>|#!" else ch for ch in text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate, build and upload this course to its portal, then check that "
                    f"the portal serves it. The upload token is read from {TOKEN_ENV}.")
    parser.add_argument("--portal", help="the portal's address, https://...; default: <portal> "
                                         f"in {CONFIG}")
    parser.add_argument("--dry-run", action="store_true",
                        help="build and say what would change; send nothing")
    parser.add_argument("--allow-removed", action="store_true",
                        help="dropping or renaming a unit or question is intended")
    parser.add_argument("--allow-dirty", action="store_true",
                        help="upload even if the package holds uncommitted changes")
    parser.add_argument("--summary", type=Path, metavar="FILE",
                        help="add a short Markdown summary to FILE (for a GitHub workflow)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # A unit named with a character the console cannot show must not end the
    # run between sending the package and checking it.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    summary: list[str] = []
    try:
        run(args, summary)
        code, heading = OK, "Checked" if args.dry_run else "Released"
    except Stop as stop:
        print(stop.message, file=sys.stderr)
        code, heading = stop.code, "Not released"
        summary += [f"Stopped with exit code {stop.code}:", "",
                    *(f"    {line}" for line in stop.message.splitlines())]
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as handle:
            handle.write("\n".join([f"## {heading}", "", *summary, ""]))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
