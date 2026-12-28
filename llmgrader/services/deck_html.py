"""Finding things in a reveal.js deck, and making question HTML safe to put in one.

``plans/html_materials.md``, sections 1 and 8.  A deck is read, never run,
and never written back from a parsed tree: :func:`parse_deck` returns
*offsets* into the text, so a caller can replace one stretch of it and leave
every other byte alone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "param", "source", "track", "wbr"}
# Elements HTML lets an author leave unclosed.
OPTIONAL_END = {"p", "li", "dt", "dd", "tr", "td", "th", "thead", "tbody", "tfoot",
                "colgroup", "option", "optgroup", "caption"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


# "?set=8&deg=0" in an attribute: a browser leaves "&deg" alone when "=" follows,
# and Python's parser makes it a degree sign.
_QUERY_AMP = re.compile(r"&(?=[A-Za-z][A-Za-z0-9]*=)")


class _Attributes(HTMLParser):
    def __init__(self, tag_text: str):
        super().__init__()
        self.attrs = None
        self.feed(_QUERY_AMP.sub("&amp;", tag_text))

    def handle_starttag(self, tag, attrs):
        self.attrs = attrs if self.attrs is None else self.attrs


@dataclass
class Element:
    tag: str
    attrs: dict[str, str]
    start: int                      # of the opening tag
    inner: int                      # just after the opening tag
    parent: "Element | None" = None
    children: list["Element"] = field(default_factory=list)
    inner_end: int = -1             # of its own closing tag; -1 without one
    end: int = -1                   # just after its closing tag

    @property
    def closed(self) -> bool:
        return self.end >= 0

    @property
    def classes(self) -> list[str]:
        return self.attrs.get("class", "").split()

    def walk(self):
        for child in self.children:
            yield child
            yield from child.walk()


class _Tree(HTMLParser):
    """Elements with offsets.  Collects ``problems``: tags that do not match."""

    def __init__(self, text: str):
        super().__init__(convert_charrefs=False)
        self.text = text
        self._lines = [0] + [m.end() for m in re.finditer("\n", text)]
        self.root = Element("", {}, 0, 0)
        self._open = [self.root]
        self.problems: list[str] = []
        self.feed(text)
        self.close()
        for element in self._open[1:]:
            if element.tag not in OPTIONAL_END:
                self.problems.append(f"<{element.tag}> is never closed")

    def _here(self) -> int:
        line, column = self.getpos()
        return self._lines[line - 1] + column

    def _add(self, tag, attrs) -> Element:
        start = self._here()
        if _QUERY_AMP.search(self.get_starttag_text()):
            attrs = _Attributes(self.get_starttag_text()).attrs or attrs
        # The first of a repeated attribute counts, as in a browser.
        values: dict[str, str] = {}
        for name, value in attrs:
            values.setdefault(name, value or "")
        element = Element(tag, values, start, start + len(self.get_starttag_text()),
                          parent=self._open[-1])
        self._open[-1].children.append(element)
        return element

    def handle_starttag(self, tag, attrs):
        element = self._add(tag, attrs)
        if tag not in VOID:
            self._open.append(element)

    def handle_startendtag(self, tag, attrs):
        # "<path/>" closes itself inside <svg> or <math> only; elsewhere a
        # browser ignores the slash.
        if tag in VOID or tag in {"svg", "math"} or any(
                e.tag in {"svg", "math"} for e in self._open):
            element = self._add(tag, attrs)
            element.inner_end = element.end = element.inner
        else:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        start = self._here()
        for depth in range(len(self._open) - 1, 0, -1):
            if self._open[depth].tag == tag:
                break
        else:
            self.problems.append(f"</{tag}> closes nothing")
            return
        for skipped in self._open[depth + 1:]:
            if skipped.tag not in OPTIONAL_END:
                self.problems.append(f"<{skipped.tag}> is not closed before </{tag}>")
        element = self._open[depth]
        element.inner_end = start
        close = self.text.find(">", start)
        element.end = close + 1 if close >= 0 else len(self.text)
        del self._open[depth:]


@dataclass
class Slide:
    section: Element

    @property
    def id(self) -> str:
        return self.section.attrs.get("id", "").strip()

    @property
    def kind(self) -> str:
        return self.section.attrs.get("data-kind", "").strip().lower()

    @property
    def references(self) -> list[str]:
        """The questions the ``<section>`` itself names."""
        return self.section.attrs.get("data-question", "").split()

    @property
    def heading(self) -> Element | None:
        return next((e for e in self.section.walk() if e.tag in HEADINGS and e.closed), None)

    @property
    def question_elements(self) -> list[Element]:
        return [e for e in self.section.walk() if "data-question" in e.attrs]


@dataclass
class DeckTree:
    slides: list[Slide]
    ids: set[str]                   # every id in the page


def parse_deck(text: str) -> DeckTree | None:
    """The slides of a reveal.js deck, or None for any other page.

    A deck has what reveal.js itself requires: ``.slides`` with a
    ``<section>``, inside ``.reveal``.  A section holding sections is a
    vertical stack, and the inner ones are its slides.
    """
    if "<section" not in text.lower():
        return None
    tree = _Tree(text)
    slides: list[Slide] = []
    for reveal in tree.root.walk():
        if "reveal" not in reveal.classes:
            continue
        for holder in reveal.walk():
            if "slides" not in holder.classes:
                continue
            for section in (c for c in holder.children if c.tag == "section"):
                inner = [c for c in section.children if c.tag == "section"]
                slides += [Slide(s) for s in inner or [section]]
        break
    if not slides:
        return None
    return DeckTree(slides, {e.attrs["id"] for e in tree.root.walk() if e.attrs.get("id")})


# ---------------------------------------------------------------- a question's HTML

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_VERBATIM = re.compile(r"(<(pre|code)\b.*?</\2\s*>)", re.S | re.I)
# The delimiters KaTeX's auto-render and MathJax look for by default.
_MATH = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]|\$\$.*?\$\$"
                   r"|\\begin\{(equation|align|alignat|gather|CD)(\*?)\}.*?\\end\{\1\2\}", re.S)
_BARE_AMP = re.compile(r"&(?!(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);)")


def _escape(match: re.Match) -> str:
    math = _BARE_AMP.sub("&amp;", match.group(0))
    return math.replace("<", "&lt;").replace(">", "&gt;")


def escape_math(html: str) -> str:
    """*html* with bare ``&``, ``<`` and ``>`` in its equations as entities.

    A browser turns them back before the math library reads the text, so the
    equation is the same; without this, ``a<b`` starts a tag.  Entities
    already written are kept, and so is code, where ``\\(`` is not math.
    """
    out = []
    at = 0
    for block in _VERBATIM.finditer(html):
        out += [_MATH.sub(_escape, html[at:block.start()]), block.group(0)]
        at = block.end()
    out.append(_MATH.sub(_escape, html[at:]))
    return "".join(out)


def slide_fragment(html: str) -> str:
    """A question's HTML as it goes into a page: no comments, safe equations.

    Comments may be the author's notes to themselves, and the page is public.
    """
    return escape_math(_COMMENT.sub("", html)).strip()


def fragment_problems(fragment: str) -> list[str]:
    """Why :func:`slide_fragment`'s result would break the page it goes into."""
    problems = []
    if "<!--" in fragment:
        problems.append("a comment is never closed")
    tree = _Tree(fragment)
    for tag in ("section", "script"):
        if any(e.tag == tag for e in tree.root.walk()):
            problems.append(f"it has a <{tag}>, which cannot go inside a slide")
    return problems + tree.problems
