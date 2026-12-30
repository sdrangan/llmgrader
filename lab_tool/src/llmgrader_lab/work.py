"""A folder in which a student answers a unit: its ``responses.xml``, and what the portal says of each question."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import responses, rules
from .common import Stop, shown
from .grades import LAST, make_home
from .portal import Portal, PortalError, address
from .responses import FILE, LINK, Entry
from .rules import RESPONSES, RuleError

TYPED, LAB, PROJECT = "typed", "lab", "project"
TAKES = {TYPED: (FILE,), LAB: (responses.FOLDER, LINK), PROJECT: (LINK, FILE)}
UPGRADE = "Upgrade with: pip install --upgrade llmgrader-lab"


def slug(qtag: str) -> str:
    """A question's short name, as the portal makes it."""
    return re.sub(r"[^a-z0-9]+", "-", qtag.lower()).strip("-")


def kind_of(item: dict) -> str:
    if item.get("submission"):
        return LAB
    return PROJECT if "web_search" in (item.get("tools") or []) else TYPED


@dataclass
class Question:
    """One question: what the course asks, and how the student answers it."""
    number: int
    qtag: str
    item: dict
    entry: Entry | None         # None if responses.xml does not have it
    part: rules.Part | None     # of a lab
    label: str = ""             # the part that --part names, or "" for all of it

    @property
    def kind(self) -> str:
        return kind_of(self.item)

    @property
    def required(self) -> bool:
        return self.item.get("required") is not False

    @property
    def title(self) -> str:
        return f"{self.qtag}, part {self.label}" if self.label else self.qtag

    @property
    def needs(self) -> rules.Part:
        """What is needed of a lab: all of the question, or the part that was asked for."""
        return self.part.only(self.label) if self.label else self.part

    @property
    def name(self) -> str:
        """How a command names it."""
        return slug(self.qtag) or str(self.number)


def lab_part(qtag: str, item: dict) -> rules.Part:
    """The files and checks of a lab question, from what the portal says of it."""
    try:
        submission, checks = item["submission"], item.get("checks")
        labels = [p["part_label"] for p in item.get("parts") or [] if p["part_label"] != "all"]
        named = [*(f.get("parts") for f in submission["files"]), *(c.get("part") for c in (checks or {}).get("items", []))]
        entry = {"id": (checks or {}).get("part") or submission.get("part") or slug(qtag), "title": qtag,
                 "files": submission["files"], "checks": checks, "labels": labels if any(named) else []}
        # A check can name several parts, "1, 2": it is then shown with those of the whole question.
        if checks:
            entry["checks"] = {**checks, "items": [
                {**c, "part": c["part"] if c.get("part") in labels else ""} for c in checks["items"]]}
        return rules.read_parts([entry])[0]
    except (KeyError, TypeError, AttributeError) as e:
        raise Stop(f"The portal's list of files for '{qtag}' cannot be read. {UPGRADE}") from e


@dataclass
class Work:
    folder: Path
    said: responses.Responses
    portal: Portal
    unit: dict = field(default_factory=dict)
    questions: list[Question] = field(default_factory=list)
    offline: str = ""           # why the saved copy of the unit is used, if it is
    runs: dict[Path, dict] = field(default_factory=dict)    # of labs in steps: one run covers every question

    @property
    def items(self) -> dict[str, dict]:
        return self.unit["items"]

    def path(self, entry: Entry) -> Path:
        """Where an answer's file or folder is."""
        value = entry.value.replace("\\", "/")
        if entry.kind == FILE:
            try:
                return self.folder / rules.clean_path(value)
            except RuleError:
                raise RuleError(f"{RESPONSES}, line {entry.line}: '{value}' is not a path inside {shown(self.folder)}") from None
        return (self.folder / value).resolve()

    def lab_with(self, question: Question) -> rules.Lab:
        """The lab questions that are answered from the same folder. They share its results."""
        at = self.path(question.entry)
        labs = [q for q in self.questions if q.kind == LAB and q.part]
        here = [q for q in labs if q.entry and q.entry.kind == responses.FOLDER and q.entry.value and self.path(q.entry) == at]
        return rules.Lab(self.folder.name, tuple(q.part for q in here), frozenset(
            c.id for q in labs if q not in here and q.part.checks for c in q.part.checks.items))


def read_unit(portal: Portal, folder: Path, name: str, online: bool, timeout: float = 60) -> tuple[dict, str]:
    """The unit's questions from the portal, or from the copy of the last time. Also why it is the copy."""
    make_home(folder)
    copy = folder / LAST / "unit.json"
    try:
        found = portal.unit(name, timeout)
    except PortalError as e:
        if online or e.status or not copy.is_file():
            raise
        try:
            saved = json.loads(copy.read_text(encoding="utf-8"))
            if saved["from"] == [portal.address.course_url, name] and isinstance(saved["unit"]["items"], dict):
                return saved["unit"], str(e)
        except (OSError, ValueError, KeyError, TypeError):
            pass
        raise
    copy.write_text(json.dumps({"from": [portal.address.course_url, name], "unit": found}, ensure_ascii=False), encoding="utf-8")
    return found, ""


def numbered(unit: dict, said: responses.Responses) -> list[Question]:
    entries = {e.qtag: e for e in said.entries}
    found = [Question(n, qtag, item, entries.get(qtag), lab_part(qtag, item) if kind_of(item) == LAB else None)
             for n, (qtag, item) in enumerate(unit["items"].items(), start=1)]
    for q in found:
        if q.entry and q.entry.kind and q.entry.kind not in TAKES[q.kind]:
            raise RuleError(f"{RESPONSES}, line {q.entry.line}: '{q.qtag}' is answered with "
                            + " or ".join(f"<{k}>" for k in TAKES[q.kind]) + f", and not with <{q.entry.kind}>")
    rules.check_parts(tuple(q.part for q in found if q.part))
    return found


def is_work(folder: Path) -> bool:
    return (folder / RESPONSES).is_file()


def find(names: list[str]) -> tuple[Path, list[str]]:
    """The folder that a command is about, and the questions that it names."""
    if names:
        first = Path(names[0]).expanduser()
        if first.name == RESPONSES and first.is_file():
            return first.resolve().parent, names[1:]
        if is_work(first):
            return first.resolve(), names[1:]
    here = Path.cwd()
    if is_work(here):
        return here.resolve(), names
    at = f"{shown(Path(names[0]).expanduser().resolve())} has no {RESPONSES}" if names else f"There is no {RESPONSES} here"
    raise Stop(f"{at}. Give the folder that 'llmgrader_work start' made, such as units/one/problems")


def open_work(names: list[str], hidden: tuple[str, ...] = (), online: bool = False,
              part: str | None = None) -> tuple[Work, list[Question], bool]:
    """The folder, the questions that the command is about, and whether it named them."""
    folder, wanted = find(names)
    said = responses.read(folder)
    try:
        portal = Portal(address(said.portal, said.course), hidden)
        unit, why = read_unit(portal, folder, said.unit, online, 60 if online else 10)
    except PortalError as e:
        raise Stop(str(e)) from None
    work = Work(folder, said, portal, unit, numbered(unit, said), why)
    if why:
        print(f"Note: {why}. This uses what the portal said the last time\n")
    gone = [e.qtag for e in said.entries if e.qtag not in work.items]
    if gone:
        print(f"Note: the course no longer has {', '.join(gone)}. You can take {'it' if len(gone) == 1 else 'them'} out of "
              f"{RESPONSES}\n")
    chosen = choose(work, wanted)
    if part is not None:
        if len(chosen) != 1:
            raise Stop("--part names a part of one question, so name the question too")
        labels = [p.get("part_label") for p in chosen[0].item.get("parts") or []]
        label = next((p for p in labels if p and p.lower() == part.lower()), None)
        if label is None or len(labels) < 2 and label != "all":
            raise Stop(f"'{chosen[0].qtag}' has no part '{part}'."
                       + (f" Its parts are: {', '.join(labels)}" if len(labels) > 1 else " It is graded as a whole"))
        chosen[0].label = "" if label == "all" else label
    return work, chosen, bool(wanted)


def choose(work: Work, wanted: list[str]) -> list[Question]:
    if not wanted:
        return work.questions
    chosen = []
    for name in wanted:
        found = [q for q in work.questions if name.lower() == q.qtag.lower()] or \
                [q for q in work.questions if slug(name) and slug(name) == slug(q.qtag)] or \
                [q for q in work.questions if name == str(q.number)]
        if len(found) != 1:
            raise Stop(f"There is no question '{name}' in {work.said.unit}. Its questions are:\n" + "\n".join(
                f"  {q.number}  {q.name}" + (f"  ({q.qtag})" if q.qtag != q.name else "") for q in work.questions))
        if found[0] not in chosen:
            chosen.append(found[0])
    return chosen


# --------------------------------------------------------------- a typed answer

ENDINGS = (".md", ".txt", ".tex")
#: As on the page. The page also makes images smaller, which needs more than the standard library.
MAX_IMAGES = 5
MAX_IMAGE_BYTES = 3_500_000

_CODE = re.compile(r"^(```|~~~).*?^\1|`[^`\n]+`", re.S | re.M)
_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*(?:<([^>]+)>|([^)\s]+))(?:\s+[\"'][^)]*)?\s*\)")


@dataclass
class Answer:
    """What is in the file of a typed answer."""
    text: str = ""
    images: dict[str, bytes] = field(default_factory=dict)      # path: bytes, in the order of the text
    problems: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.text and not self.problems

    @property
    def mark(self) -> str:
        return fingerprint(self.text, *(hashlib.sha256(d).hexdigest() for d in self.images.values()))


def fingerprint(*facts: str) -> str:
    return hashlib.sha256("\n".join(facts).encode("utf-8", "replace")).hexdigest()


def read_answer(work: Work, entry: Entry | None) -> Answer:
    """A typed answer, with the images that it links. An empty or missing file is an empty answer."""
    from urllib.parse import unquote
    if entry is None or not entry.value:
        return Answer()
    path = work.path(entry)
    if path.suffix.lower() not in ENDINGS:
        return Answer(problems=[f"{entry.value} has to be a {', '.join(ENDINGS[:-1])} or {ENDINGS[-1]} file"])
    if not path.is_file():
        return Answer()
    if not path.resolve().is_relative_to(work.folder):
        return Answer(problems=[f"{entry.value} leads out of this folder"])
    if path.stat().st_size > rules.MAX_FILE_BYTES:
        return Answer(problems=[f"{entry.value} is too large"])
    try:
        text = rules.read_text(path.name, path.read_bytes()).strip()
    except RuleError as e:
        return Answer(problems=[f"{entry.value} {e}"])
    found = Answer(text)
    if path.suffix.lower() != ".md":
        return found
    for m in _IMAGE.finditer(_CODE.sub("", text)):
        name = unquote(m[1] or m[2])
        if re.match(r"[a-z][a-z0-9+.-]+:", name, re.I) or name.startswith("//"):
            found.problems.append(f"the image {name[:80]} is not a file here. Save it in this folder, and link the file")
            continue
        at = (path.parent / name).resolve()
        if not at.is_relative_to(work.folder):
            found.problems.append(f"the image {name} is outside this folder. Copy it here")
        elif not at.is_file():
            found.problems.append(f"the image {name} was not found")
        elif at.stat().st_size > MAX_IMAGE_BYTES:
            found.problems.append(f"the image {name} is {at.stat().st_size / 1e6:.1f} MB, and the limit is "
                                  f"{MAX_IMAGE_BYTES / 1e6:.1f} MB. Make it smaller: about 1500 pixels wide is enough")
        elif not rules.image_type(data := at.read_bytes()):
            found.problems.append(f"the image {name} is not a PNG, JPEG, GIF or WebP image")
        else:
            found.images[at.relative_to(work.folder).as_posix()] = data
    if len(found.images) > MAX_IMAGES:
        found.problems.append(f"it links {len(found.images)} images, and the limit is {MAX_IMAGES}")
    return found
