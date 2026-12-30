"""Whether each question is ready to be graded, and what would be sent. Nothing here costs money or runs code."""
from __future__ import annotations

import base64
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import lab, repo, rules
from .common import Stop
from .responses import FILE, LINK
from .rules import RESPONSES, RuleError
from .work import LAB, PROJECT, Answer, Question, Work, fingerprint, read_answer

GITHUB_TOKEN = "LLMGRADER_GITHUB_TOKEN"
PRIVATE_HELP = "https://sdrangan.github.io/llmgrader/docs/student/private.html"
UNKNOWN = "?"       # starts the mark of work that may have changed: it never counts as the same
_GITHUB = re.compile(r"https://github\.com/[^\s<>()\[\]\"'`]+")


@dataclass
class Ready:
    """One question's answer, as it is now."""
    rows: list[tuple[bool | None, str]] = field(default_factory=list)      # what to print
    empty: bool = False                     # not answered
    mark: str = ""                          # stands for the work: the same work has the same one
    text: str = ""                          # what is sent as the answer: text, a link, or "" for an upload
    images: dict[str, bytes] = field(default_factory=dict)
    files: dict[str, bytes] | None = None   # of an upload
    source: str = ""                        # of a lab's files
    commit: str = ""
    root: Path | None = None                # the repository, if it is here and the grader reads it from GitHub

    @property
    def bad(self) -> bool:
        return any(ok is False for ok, _ in self.rows)

    def image_uris(self) -> list[str]:
        return [f"data:{rules.image_type(d)};base64,{base64.b64encode(d).decode()}" for d in self.images.values()]


def look(work: Work, q: Question) -> Ready:
    """What there is of an answer, and what is wrong with it."""
    if q.entry is None:
        return Ready([(False, f"{RESPONSES} does not have this question. Run 'llmgrader_work start' again, and it is added")],
                     empty=True)
    if not q.entry.value:
        return Ready([(None, "Not answered: there is no link yet" if q.kind == PROJECT else "Not answered")], empty=True)
    if q.kind == LAB:
        return from_link(work, q) if q.entry.kind == LINK else from_folder(work, q)
    if q.entry.kind == LINK:
        return project(work, Ready(text=q.entry.value), q.entry.value)
    found = read_answer(work, q.entry)
    ready = typed(q.entry.value, found)
    if q.kind == PROJECT and not ready.empty and not ready.bad:
        link = _GITHUB.search(found.text)
        if link:
            return project(work, ready, link[0].rstrip(".,;:"))
        ready.rows.append((None, f"{q.entry.value} has no link to a repository on GitHub"))
    return ready


def typed(name: str, answer: Answer) -> Ready:
    if answer.empty:
        return Ready([(None, f"Not answered: {name} is empty, or not there")], empty=True)
    if answer.problems:
        return Ready([(False, f"{name}: {p}" if name not in p else p) for p in answer.problems])
    words, n = len(answer.text.split()), len(answer.images)
    return Ready([(True, f"{name}: {words} word{'s' * (words != 1)}" + (f", {n} image{'s' * (n > 1)}" if n else ""))],
                 mark=answer.mark, text=answer.text, images=answer.images)


def project(work: Work, ready: Ready, url: str) -> Ready:
    """A project is read by the model, from its public address."""
    if url.startswith("https://") and not re.match(r"https://(www\.)?github\.com(/|$)", url):
        ready.rows.append((None, f"{url} is not on GitHub, so this could not check it"))
        ready.mark = UNKNOWN + fingerprint(ready.text)
        return ready
    try:
        link = rules.parse_link(url)
    except RuleError as e:
        ready.rows.append((False, str(e)))
        return ready
    rows, ready.commit = repo.look_at_project(link, work.folder)
    ready.rows += rows
    ready.mark = ("" if ready.commit else UNKNOWN) + fingerprint(ready.commit, ready.text)
    ready.root = repo.top(work.folder) if len(rows) > 2 else None
    return ready


# ---------------------------------------------------------------------- a lab

def from_folder(work: Work, q: Question) -> Ready:
    folder, need = work.path(q.entry), q.needs
    if not folder.is_dir():
        return Ready([(False, f"{RESPONSES}, line {q.entry.line}: there is no folder {q.entry.value}")])
    sources = q.item["submission"].get("sources", [])
    rows, found = lab.check_files(folder, need.files)
    if any(not ok and rules.FINAL in msg for ok, msg in rows) and lab.runs(need):
        rows.append((None, f"The files in {rules.FINAL} are copied there by: {lab.command('copy_results', work, q)}"))
    if need.checks:
        rows.append(lab.check_results(work, q))
        found += [need.record] if lab.exact(folder, need.record) else []
    ready = Ready(rows)
    link = ""
    if not lab.takes_folder(q):
        git_rows, link = repo.check_git(folder, found, tuple(sources))
        ready.rows += git_rows
    if ready.bad:
        return ready
    files = lab.used(folder, q.item, q.label or "all")
    ready.mark = fingerprint(*(f"{p} {rules.file_hash(p, data)}" for p, data in sorted(files.items())))
    if lab.takes_folder(q):
        ready.files, ready.source = files, next(s for s in rules.UPLOADS if s in sources)
    else:
        ready.text, ready.root = link, repo.top(folder)
        ready.commit = repo.git("rev-parse", "HEAD", cwd=folder) or ""
        ready.source = source_of(sources, rules.parse_link(link))
        ready.rows.append((True, f"The link that is sent: {link}"))
    return ready


def source_of(sources: list[str], link: rules.GitHubLink) -> str:
    if rules.PRIVATE_GITHUB not in sources or rules.GITHUB in sources and repo.is_public(link.repo_url):
        return rules.GITHUB
    return rules.PRIVATE_GITHUB


def from_link(work: Work, q: Question) -> Ready:
    """A lab that is in some other repository. Its files are not here, so the portal checks them."""
    sources = q.item["submission"].get("sources", [])
    if not any(s in rules.LINKS for s in sources):
        return Ready([(False, f"This lab takes its files, and not a link. In {RESPONSES}, use <folder>.</folder>")])
    try:
        link = rules.parse_link(q.entry.value)
    except RuleError as e:
        return Ready([(False, f"{RESPONSES}, line {q.entry.line}: {e}")])
    ready = Ready([(None, "The files are on GitHub, so this did not check them. The portal does, before a grade is paid for")],
                  text=q.entry.value, source=source_of(sources, link))
    found = repo.heads(link.repo_url, work.folder) or {}
    try:
        ready.commit = found.get(link.split_tree([b for b in found if b])[0] if link.tree else "", "") if found else ""
    except RuleError as e:
        ready.rows.append((False, str(e)))
    ready.mark = ("" if ready.commit else UNKNOWN) + fingerprint(ready.commit, ready.text, q.label)
    return ready


def github_token(ready: Ready) -> dict | None:
    """The student's token for a private repository, which only the portal gets."""
    if ready.source != rules.PRIVATE_GITHUB:
        return None
    link, token = rules.parse_link(ready.text), os.environ.get(GITHUB_TOKEN, "").strip()
    if not token:
        raise Stop(f"{link.owner}/{link.repo} is private, and the portal needs a token to read it. Make one for that "
                   f"repository, and set it as {GITHUB_TOKEN}: {PRIVATE_HELP}")
    return {"repository": f"{link.owner}/{link.repo}", "token": token}


__all__ = ["FILE", "GITHUB_TOKEN", "Ready", "github_token", "look"]
