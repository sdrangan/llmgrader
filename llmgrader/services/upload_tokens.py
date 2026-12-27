"""The upload token of one course, and the record of what was loaded into it.

``plans/portal_repo.md``, 5.0.  A token replaces the package of its own course
and reads what that course serves; nothing else accepts one.  Only its hash is
kept.  A plain SHA-256 is enough: the token is 32 random bytes, so there is no
guessing for a slow hash to slow down.

Three files in ``<storage>/courses/<id>/``:

* ``upload_token.json`` -- the hash and when it was created.  Written when a
  token is created and deleted when it is revoked, and at no other time.
* ``upload_token_used.json`` -- when it was last used.  Apart, so that noting a
  use can never write back a token revoked meanwhile.
* ``package_log.jsonl`` -- one line per package loaded.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path

TOKEN_PREFIX = "llmgup_"
TOKEN_RE = re.compile(r"llmgup_[A-Za-z0-9_\-]{43}")

TOKEN_FILE = "upload_token.json"
USED_FILE = "upload_token_used.json"
LOG_FILE = "package_log.jsonl"

_NO_TOKEN = "0" * 64     # compared against when there is none, so both cases cost the same


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8", "surrogateescape")).hexdigest()


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


class UploadTokens:
    """The token of the course whose directory is *course_dir*."""

    def __init__(self, course_dir: str | Path):
        self.dir = Path(course_dir)

    def create(self) -> str:
        """Make a token, replacing any there was.  The only time it is seen."""
        token = TOKEN_PREFIX + secrets.token_urlsafe(32)
        (self.dir / USED_FILE).unlink(missing_ok=True)
        _write(self.dir / TOKEN_FILE, {"sha256": _digest(token), "created_at": _now()})
        return token

    def revoke(self) -> bool:
        existed = (self.dir / TOKEN_FILE).is_file()
        (self.dir / TOKEN_FILE).unlink(missing_ok=True)
        (self.dir / USED_FILE).unlink(missing_ok=True)
        return existed

    def status(self) -> dict | None:
        """``{created_at, last_used_at}``, or None without a token."""
        data = _read(self.dir / TOKEN_FILE)
        if not data.get("sha256"):
            return None
        return {"created_at": data.get("created_at"),
                "last_used_at": _read(self.dir / USED_FILE).get("at")}

    def note_use(self) -> None:
        try:
            _write(self.dir / USED_FILE, {"at": _now()})
        except OSError as exc:
            print(f"[Upload] Could not record the token's use: {exc}")


def token_matches(course_dir: str | Path | None, given: str) -> bool:
    """Whether *given* is the token of the course in *course_dir*.

    None is a course that is not served.  It goes through the same comparison
    as a wrong token, so the two answers look alike.
    """
    stored = _read(Path(course_dir) / TOKEN_FILE).get("sha256") if course_dir else None
    known = isinstance(stored, str) and len(stored) == 64
    same = hmac.compare_digest(_digest(given).encode(), (stored if known else _NO_TOKEN).encode())
    return same and known


def record_load(course_dir: str | Path, *, version: str | None, replaced: str | None,
                via: str, sources: dict | None = None) -> None:
    """Add a line to the course's package log.  Never fails an upload."""
    line = {"at": _now(), "version": version, "replaced": replaced, "via": via,
            "sources": sources or {}}
    try:
        path = Path(course_dir) / LOG_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(line) + "\n")
    except OSError as exc:
        print(f"[Upload] Could not write the package log: {exc}")


def last_load(course_dir: str | Path) -> dict | None:
    try:
        lines = (Path(course_dir) / LOG_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        try:
            return json.loads(line)
        except ValueError:
            continue
    return None
