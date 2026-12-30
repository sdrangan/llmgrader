"""Reads ``responses.xml``: which file, folder or link answers each question (plans/local_answers.md).

The file is the student's. It is only ever added to, as text, so that comments and layout stay.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from xml.parsers import expat
from xml.sax.saxutils import escape, quoteattr

from .rules import RESPONSES, RuleError

FILE, FOLDER, LINK = KINDS = ("response_file", "folder", "link")
SETTINGS = ("model", "timeout")
MAX_TIMEOUT = 1800


@dataclass
class Entry:
    """One question, as the student answers it."""
    qtag: str
    line: int
    kind: str = ""              # one of KINDS
    value: str = ""             # a path, or a link. "" for one that is not filled in
    model: str = ""             # "" for the course's own
    timeout: float | None = None


@dataclass
class Responses:
    portal: str
    course: str
    unit: str
    entries: list[Entry]
    head: tuple[int, int] = (0, 0)      # where the first tag is, in bytes
    end: int = 0                        # where the last tag starts


def parse(data: bytes, name: str = RESPONSES) -> Responses:
    """Read the file's bytes. A RuleError names the line."""
    bom = 3 if data.startswith(b"\xef\xbb\xbf") else 0
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        raise RuleError(f"{name} is saved as UTF-16. Save it as UTF-8")
    data = data[bom:]
    parser = expat.ParserCreate()
    parser.buffer_text = True
    found: list[Entry] = []
    path: list[str] = []
    root: dict[str, str] = {}
    head = end = 0
    text = ""
    seen: set[str] = set()          # what the question at hand has already

    def wrong(message: str, line: int = 0) -> RuleError:
        return RuleError(f"{name}, line {line or parser.CurrentLineNumber}: {message}")

    def start(tag: str, attributes: dict[str, str]) -> None:
        nonlocal head, text
        depth = len(path)
        if depth == 0:
            if tag != "responses":
                raise wrong(f"the file starts with <{tag}>, and not with <responses>")
            for a in ("portal", "course", "unit"):
                if not attributes.get(a, "").strip():
                    raise wrong(f'<responses> needs {a}="..."')
            root.update(attributes)
            head = parser.CurrentByteIndex
        elif depth == 1:
            if tag != "question":
                raise wrong(f"<{tag}> is not known here. Only <question> goes in <responses>")
            qtag = attributes.get("qtag", "").strip()
            if not qtag:
                raise wrong('<question> needs qtag="..."')
            if any(e.qtag == qtag for e in found):
                raise wrong(f"the question '{qtag}' is here twice")
            seen.clear()
            found.append(Entry(qtag, parser.CurrentLineNumber))
        elif depth == 2:
            if tag not in (*KINDS, *SETTINGS):
                raise wrong(f"<{tag}> is not known. A <question> has <response_file>, <folder> or <link>, and can have "
                            "<model> and <timeout>")
            if tag in seen or tag in KINDS and seen & set(KINDS):
                raise wrong(f"'{found[-1].qtag}' has <{tag}> and another answer. Keep one" if tag not in seen
                            else f"'{found[-1].qtag}' has <{tag}> twice")
            seen.add(tag)
        else:
            raise wrong(f"<{tag}> cannot be inside <{path[-1]}>")
        path.append(tag)
        text = ""

    def finish(tag: str) -> None:
        nonlocal end, text
        path.pop()
        value, text = text.strip(), ""
        if len(path) == 2:
            entry = found[-1]
            if tag in KINDS:
                entry.kind, entry.value = tag, value
            elif tag == "model":
                entry.model = value
            elif value:
                try:
                    entry.timeout = float(value)
                except ValueError:
                    entry.timeout = 0
                if not 1 <= entry.timeout <= MAX_TIMEOUT:
                    raise wrong(f"<timeout> is in seconds, from 1 to {MAX_TIMEOUT}, and not '{value}'")
        elif value:
            raise wrong(f"there is text outside the tags: {value[:40]!r}")
        elif not path:
            end = parser.CurrentByteIndex

    def characters(more: str) -> None:
        nonlocal text
        text += more

    def doctype(*_) -> None:
        raise wrong("a <!DOCTYPE> is not allowed")

    def declaration(version, encoding, standalone) -> None:
        if (encoding or "utf-8").lower() not in ("utf-8", "us-ascii"):
            raise wrong(f"it is saved as {encoding}. Save it as UTF-8")

    parser.XmlDeclHandler = declaration
    parser.StartElementHandler, parser.EndElementHandler = start, finish
    parser.CharacterDataHandler, parser.StartDoctypeDeclHandler = characters, doctype
    try:
        parser.Parse(data, True)
    except expat.ExpatError as e:
        raise RuleError(f"{name}, line {e.lineno}: this is not valid XML ({expat.ErrorString(e.code)}). In a name or a "
                        "link, write & as &amp;") from e
    tag_end = re.compile(rb"""<responses(?:"[^"]*"|'[^']*'|[^>"'])*>""").match(data, head).end()
    return Responses(root["portal"].strip(), root["course"].strip(), root["unit"].strip(), found,
                     (head + bom, tag_end + bom), end + bom)


def read(folder: Path) -> Responses:
    return parse((folder / RESPONSES).read_bytes())


def element(entry: Entry, newline: str = "\n") -> str:
    """A question as it is written in the file."""
    lines = [f"  <question qtag={quoteattr(entry.qtag)}>", f"    <{entry.kind}>{escape(entry.value)}</{entry.kind}>"]
    if entry.model:
        lines.append(f"    <model>{escape(entry.model)}</model>")
    if entry.timeout:
        lines.append(f"    <timeout>{entry.timeout:g}</timeout>")
    return newline.join([*lines, "  </question>", ""])


def updated(mine: bytes, theirs: Responses) -> tuple[bytes, list[Entry]]:
    """The student's file with the questions of the course's that it does not have, and those questions.

    Everything that the student wrote keeps its bytes. The first tag is the course's: a portal can move."""
    now = parse(mine)
    missing = [e for e in theirs.entries if e.qtag not in {m.qtag for m in now.entries}]
    newline = "\r\n" if b"\r\n" in mine else "\n"
    start, stop = now.head
    head = mine[start:stop]
    closed = head.endswith(b"/>")
    if (now.portal, now.course, now.unit) != (theirs.portal, theirs.course, theirs.unit) or closed:
        head = first_tag(theirs).encode("utf-8")
    if closed:
        head += (newline + "</responses>").encode()
        return mine[:start] + _with(head, len(head) - len(b"</responses>"), missing, newline) + mine[stop:], missing
    whole = _with(mine, now.end, missing, newline)
    return whole[:start] + head + whole[stop:], missing


def _with(text: bytes, at: int, entries: list[Entry], newline: str) -> bytes:
    if not entries:
        return text
    new = "".join(element(e, newline) for e in entries)
    before = text[:at]
    if not before.rstrip(b" \t").endswith(b"\n"):
        new = newline + new
    return before + new.encode("utf-8") + text[at:]


def first_tag(r: Responses) -> str:
    return f"<responses portal={quoteattr(r.portal)} course={quoteattr(r.course)} unit={quoteattr(r.unit)}>"
