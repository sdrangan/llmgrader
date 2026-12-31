"""A stand-in for GitHub with one repository, ada/work, below ``requests``.  It answers as GitHub does.

It imports no test module, so that the UI tests can use it too.
"""

import base64
import io
import json

import pytest
import requests
from PIL import Image

from llmgrader.coursemcp import code
from llmgrader.services import lab_submission

COMMIT = "a" * 40


def png(color="red", size=(4, 4)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


def refs(**branches) -> bytes:
    def line(s):
        return f"{len(s) + 4:04x}{s}".encode()
    first, *rest = branches.items()
    return (line("# service=git-upload-pack\n") + b"0000"
            + line(f"{first[1]} HEAD\0multi_ack symref=HEAD:refs/heads/{first[0]} agent=git\n")
            + b"".join(line(f"{sha} refs/heads/{name.replace('__', '/')}\n") for name, sha in branches.items())
            + b"0000")


TOKEN = "github_pat_TOKENSENTINEL0123456789"
MINE = {"repository": "Ada/Work", "token": TOKEN}
FILES = {"README.md": b"# Plan\n", "sim/run.py": b"x = 1\n", "sim/out/power.rpt": b"LUT 12\n", "plots/p.png": png(),
         "report.pdf": b"%PDF-1.7", "tool.bin": b"\x80\x81\xff\x00"}


class Reply:
    def __init__(self, status, body=b""):
        self.status_code, self.body = status, body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def iter_content(self, size):
        yield self.body


class GitHub:
    def __init__(self):
        self.files = dict(FILES)
        self.private = True
        self.raw_takes_tokens = True
        self.branches = {"main": COMMIT}
        self.fail = {}          # a part of an address: the statuses to answer with first
        self.cut = False
        self.asked = []

    def get(self, session, url, headers=None, allow_redirects=True, **kwargs):
        assert allow_redirects is False
        self.asked.append(url)
        for part, statuses in self.fail.items():
            if part in url and statuses:
                return Reply(statuses.pop(0))
        sent = headers.get("Authorization", "")
        basic = "Basic " + base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
        if url.endswith("/info/refs?service=git-upload-pack"):
            return Reply(200, refs(**self.branches)) if sent == basic or not self.private else Reply(401)
        assert url.lower().split("/")[2:] and f"/{COMMIT}" in url or f"ref={COMMIT}" in url, url
        if "/git/trees/" in url:
            assert url.endswith(f"/git/trees/{COMMIT}?recursive=1") and headers["Accept"] == "application/vnd.github.json"
            tree = [{"path": p, "type": "blob", "mode": "100644", "size": len(d)} for p, d in self.files.items()]
            tree += [{"path": "sim", "type": "tree", "mode": "040000"}, {"path": "sub", "type": "commit", "mode": "160000"},
                     {"path": "alias", "type": "blob", "mode": "120000", "size": 9},
                     {"path": "a\nb.md", "type": "blob", "mode": "100644", "size": 9}]
            return Reply(200, json.dumps({"tree": tree, "truncated": self.cut}).encode()) if sent == f"Bearer {TOKEN}" else Reply(404)
        if url.startswith("https://raw.githubusercontent.com/"):
            path, opens = url.split(f"/{COMMIT}/")[1], not self.private or self.raw_takes_tokens and sent == f"token {TOKEN}"
        else:
            path, opens = url.split("/contents/")[1].split("?")[0], sent == f"Bearer {TOKEN}"
        return Reply(200, self.files[path]) if opens and path in self.files else Reply(404)


@pytest.fixture()
def hub(monkeypatch):
    hub = GitHub()
    monkeypatch.setattr(requests.Session, "get", lambda session, url, **kw: hub.get(session, url, **kw))
    monkeypatch.setattr(code, "run_git", lambda *a, **k: pytest.fail("git was run"))
    lab_submission._cache.clear()
    yield hub
    lab_submission._cache.clear()
