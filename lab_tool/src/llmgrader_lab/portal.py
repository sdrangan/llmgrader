"""The course portal, as the student's browser talks to it: the same requests, and no others.

It uses only the standard library. Every request is short, since the portal answers one at a time: a grade
is started, and then asked about until it is done.
"""
from __future__ import annotations

import http.client
import http.cookiejar
import json
import secrets
import ssl
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlsplit

from . import __version__

#: What the portal puts in a grade when no API key could be used.
NO_KEY = "__START_API_KEY_WALKTHROUGH__"
LOCAL = ("localhost", "127.0.0.1", "::1")
TIMEOUT = 60        # seconds for one answer. The portal can be starting up


class PortalError(Exception):
    """The portal could not be used. The message is for the student."""

    def __init__(self, message: str, status: int = 0, body: dict | None = None):
        super().__init__(message)
        self.status = status            # of HTTP, or 0 if there was no answer
        self.body = body or {}


@dataclass(frozen=True)
class Address:
    """A course on a portal: https://<host>/c/<course>."""
    base: str
    course: str

    @property
    def host(self) -> str:
        return urlsplit(self.base).netloc

    @property
    def origin(self) -> str:
        parts = urlsplit(self.base)
        return f"{parts.scheme}://{parts.netloc}"

    @property
    def course_url(self) -> str:
        return f"{self.base}/c/{quote(self.course, safe='')}"


def address(portal: str, course: str) -> Address:
    """The address in ``responses.xml``. A key is sent there, so it has to be a safe one."""
    try:
        parts = urlsplit(portal.strip())
        host, _ = parts.hostname, parts.port
    except ValueError:
        parts, host = urlsplit(""), None
    if not host or parts.username or parts.query or parts.fragment or parts.scheme not in ("https", "http"):
        raise PortalError(f"'{portal}' in responses.xml is not a portal's address. It looks like https://portal.example.com")
    if parts.scheme != "https" and host not in LOCAL:
        raise PortalError(f"The portal's address starts with {parts.scheme}://, and your API key is only sent over https://")
    return Address(f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}", course)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect could take a key to another host."""

    def redirect_request(self, *args, **kwargs):
        return None


class Portal:
    """One course on a portal. *hidden* are the keys and tokens that must never be printed or saved."""

    def __init__(self, address: Address, hidden: tuple[str, ...] = ()):
        self.address = address
        self.hidden = tuple(h for h in hidden if h)
        # The portal knows a session by its cookie, and shows Claude's thinking only to the one that asked.
        self.opener = urllib.request.build_opener(
            _NoRedirect, urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def clean(self, value: Any) -> Any:
        """*value* without any key, in case an answer repeats one."""
        if isinstance(value, str):
            for h in self.hidden:
                value = value.replace(h, "[hidden]")
            return value.encode("utf-8", "replace").decode("utf-8")     # half of an emoji cannot be saved
        if isinstance(value, dict):
            return {k: self.clean(v) for k, v in value.items()}
        return [self.clean(v) for v in value] if isinstance(value, list) else value

    def request(self, url: str, body: bytes | None = None, content_type: str = "application/json",
                timeout: float = TIMEOUT) -> dict:
        host = self.address.host
        request = urllib.request.Request(url, data=body, headers={
            "User-Agent": f"llmgrader-lab/{__version__}", "Accept": "application/json",
            **({"Content-Type": content_type} if body is not None else {})})
        try:
            with self.opener.open(request, timeout=timeout) as answer:
                status, raw = answer.status, answer.read()
        except urllib.error.HTTPError as e:
            with e:
                status = e.code
                try:
                    raw = e.read()
                except (OSError, http.client.HTTPException):
                    raw = b""
        except (OSError, http.client.HTTPException) as e:
            reason = getattr(e, "reason", e)
            hint = ""
            if isinstance(reason, ssl.SSLCertVerificationError) and sys.platform == "darwin":
                hint = ". On a Mac, open Applications > Python 3.x, and run 'Install Certificates.command' once"
            raise PortalError(self.clean(f"Could not reach {host}: {reason or type(e).__name__}{hint}")) from None
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if isinstance(data, dict):
            data = self.clean(data)
        if status >= 300:
            says = data.get("error") if isinstance(data, dict) else None
            raise PortalError(str(says or f"{host} answered {status}"), status, data if isinstance(data, dict) else None)
        if not isinstance(data, dict):
            raise PortalError(f"{host} did not answer as an LLM Grader portal does", status)
        return data

    def course_url(self, *path: str) -> str:
        return "/".join([self.address.course_url, *(quote(p, safe="") for p in path)])

    def unit(self, name: str, timeout: float = TIMEOUT) -> dict:
        """The unit as the page gets it: its questions under ``items``, by qtag."""
        try:
            d = self.request(self.course_url("unit", name), timeout=timeout)
        except PortalError as e:
            if e.status == 404:
                raise PortalError(f"{self.address.host} has no unit '{name}' in the course '{self.address.course}'. The course "
                                  "changed: update your copy of its repository, and run 'llmgrader_work start' again", 404) from None
            raise
        if not isinstance(d.get("items"), dict) or not all(isinstance(i, dict) for i in d["items"].values()):
            raise PortalError(f"{self.address.host} sent no questions for {name}")
        # The JSON is sorted by name. "qtags" has the course's order.
        order = {qtag: n for n, qtag in enumerate(d.get("qtags") or [])}
        d["items"] = dict(sorted(d["items"].items(), key=lambda i: order.get(i[0], len(order))))
        return d

    def models(self) -> dict:
        return self.request(f"{self.address.base}/api/models")

    def start(self, fields: dict, files: dict[str, bytes] | None = None) -> str:
        """Start a grade, and return the job's id. With *files*, ``{path: bytes}``, they are uploaded."""
        if files is None:
            body, kind = json.dumps(fields).encode(), "application/json"
        else:
            body, kind = form({**fields, "paths": list(files)}, list(files.values()))
        for again in (False, True):
            try:
                return str(self.request(self.course_url("grade", "jobs"), body, kind)["job_id"])
            except PortalError as e:
                job = e.body
                if e.status == 409 and all(job.get(k) == fields[k] for k in ("unit", "qtag", "part_label")):
                    return str(job["job_id"])
                # The answer was lost, and the job may have started. Asking once more in the same session
                # gets that job, and not a second one.
                if e.status or again:
                    raise
            except KeyError:
                raise PortalError(f"{self.address.host} did not say which job it started") from None
        raise AssertionError

    def job(self, job_id: str) -> dict:
        return self.request(self.course_url("grade", "jobs", job_id))

    def submission(self, unit: str, grades: dict) -> dict:
        """``results_json``, ``results_txt`` and ``signature`` for Gradescope, from grades that the portal gave."""
        d = self.request(self.course_url("api", "submission", unit), json.dumps({"grades": grades}).encode())
        if not isinstance(d.get("results_json"), str) or not isinstance(d.get("results_txt"), str):
            raise PortalError(f"{self.address.host} did not make a submission")
        return d


def form(fields: dict, files: list[bytes]) -> tuple[bytes, str]:
    """A form as the page sends an upload: the fields as JSON in ``payload``, then each file."""
    edge = secrets.token_hex(24)
    out = [f'--{edge}\r\nContent-Disposition: form-data; name="payload"\r\n\r\n'.encode(),
           json.dumps(fields).encode(), b"\r\n"]
    for data in files:
        out += [f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="file"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n".encode(), data, b"\r\n"]
    return b"".join([*out, f"--{edge}--\r\n".encode()]), f"multipart/form-data; boundary={edge}"
