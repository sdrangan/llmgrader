"""A mirrored reveal.js deck as slides the material tools can read.

``plans/html_materials.md``, sections 1 and 4.  On top of
``services/deck_html.py``, which finds a deck's slides, this gives each one
the fields of a package deck's slide (``deck.json``) plus what only an HTML
deck has: the permanent ``slide_id`` and the ``data-`` attributes.

The source is parsed, never run, so anything JavaScript draws is absent: the
author's ``data-describe`` stands for a figure.  LaTeX stays as written.  A
bad deck is served as well as it parses, and says what is wrong in
``problems``; it never costs the sync the rest of the repo.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

from llmgrader.services.deck_html import HEADINGS, VOID, Element, _Tree, parse_deck

# A text file's limit protects line-by-line reading; a deck is served a slide
# at a time, so only inlined images would come near this one.
MAX_DECK_BYTES = 2 * 1024 * 1024

UNIT_META = "llmgrader:unit"

SKIPPED_TAGS = {"script", "style", "svg", "button", "iframe", "template", "canvas", "noscript"}
BLOCK_TAGS = HEADINGS | {
    "address", "article", "aside", "blockquote", "caption", "dd", "details", "div", "dl", "dt",
    "fieldset", "figcaption", "figure", "footer", "form", "header", "hr", "li", "main", "nav",
    "ol", "p", "pre", "section", "summary", "table", "tbody", "tfoot", "thead", "tr", "ul"}
RUNTIME_ATTRS = ("data-markdown", "data-external", "data-external-replace")

_GAP_NOISE = re.compile(r"<!--.*?-->|</[A-Za-z][^>]*>", re.S)
_SPACES = re.compile(r"\s+")
_LIST_STYLE = re.compile(r"list-style(?:-type)?\s*:\s*([a-z-]+)", re.I)
_LIST_TYPES = {"lower-alpha": "a", "lower-latin": "a", "upper-alpha": "A", "upper-latin": "A",
               "lower-roman": "i", "upper-roman": "I", "decimal": "1"}


@dataclass
class HtmlDeck:
    path: str
    title: str
    description: str = ""
    unit: str = ""                               # <meta name="llmgrader:unit">, as written
    slides: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def find(self, slide_id: str) -> dict | None:
        """The slide with this id, in any case; the first, should two share it."""
        wanted = (slide_id or "").strip().lstrip("#/")
        return next((s for s in self.slides if s["slide_id"] == wanted), None) or next(
            (s for s in self.slides if wanted and s["slide_id"].lower() == wanted.lower()), None)


# ---------------------------------------------------------------- text


def _list_marker(element: Element, number: int) -> str:
    if element.tag != "ol":
        return "- "
    style = _LIST_STYLE.search(element.attrs.get("style", ""))
    kind = element.attrs.get("type") or _LIST_TYPES.get(style.group(1).lower() if style else "", "1")
    if kind in ("a", "A") and number > 0:
        letters = ""
        while number:
            number, digit = divmod(number - 1, 26)
            letters = chr(ord(kind) + digit) + letters
        return f"{letters}. "
    if kind in ("i", "I") and 0 < number < 4000:
        roman = ""
        for value, text in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"),
                            (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"),
                            (4, "iv"), (1, "i")):
            while number >= value:
                roman, number = roman + text, number - value
        return f"{roman if kind == 'i' else roman.upper()}. "
    return f"{number}. "


def _integer(text: str | None, default: int) -> int:
    try:
        return int((text or "").strip())
    except ValueError:
        return default


class _Text:
    """The visible text of an element, one line per block.

    Works from the source between the tree's elements, so an element nobody
    closed simply runs to the end of the one holding it.
    """

    def __init__(self, source: str, skip=()):
        self.source = source
        self.skip = {id(e) for e in skip}
        self.lines: list[str] = []
        self.line = ""
        self.bare_marker = False         # the line holds only a list marker
        self.lists: list[list] = []      # [list element, next number]
        self.in_cell = False
        self.in_pre = False

    def of(self, element: Element, end: int) -> str:
        self._inside(element, end)
        self._break()
        return "\n".join(self.lines).strip("\n")

    def _break(self) -> None:
        if self.in_cell:
            self._add(" ")
        elif not self.bare_marker:
            if self.line.strip():
                self.lines.append(self.line.rstrip())
            self.line = ""

    def _add(self, text: str) -> None:
        if self.in_pre:
            *whole, last = (self.line + text).split("\n")
            self.lines += [line.rstrip() for line in whole]
            self.line = last
            self.bare_marker = False
            return
        text = _SPACES.sub(" ", text)
        if not self.line or self.line.endswith(" "):
            text = text.lstrip(" ")
        if text:
            self.line += text
            self.bare_marker = self.bare_marker and not text.strip()

    def _gap(self, start: int, end: int) -> None:
        text = self.source[start:end]
        if text:
            self._add(html.unescape(_GAP_NOISE.sub("", text)))

    def _inside(self, element: Element, end: int) -> None:
        at = element.inner
        stop = element.inner_end if element.inner_end >= 0 else end
        for child in element.children:
            self._gap(at, child.start)
            self._element(child, stop)
            at = child.inner if child.tag in VOID else child.end if child.closed else stop
        self._gap(at, stop)

    def _element(self, element: Element, end: int) -> None:
        tag, attrs = element.tag, element.attrs
        if (tag in SKIPPED_TAGS or id(element) in self.skip or "hidden" in attrs
                or attrs.get("aria-hidden", "").lower() == "true"):
            return
        if tag == "br":
            self._break()
        elif tag == "img":
            self._add(f" {attrs.get('alt', '')} ")
        elif tag in VOID:
            if tag in BLOCK_TAGS:
                self._break()
        elif tag in ("td", "th"):
            if self.line.strip():
                self.line = self.line.rstrip() + " | "
            outer, self.in_cell = self.in_cell, True
            self._inside(element, end)
            self.in_cell = outer
        elif tag in ("sup", "sub"):
            # 10<sup>-3</sup> must not read as 10-3.
            inner = _Text(self.source, ()).of(element, end)
            self._add(("^" if tag == "sup" else "_") + "{" + inner + "}" if inner else "")
        elif tag in BLOCK_TAGS:
            self._block(element, end)
        else:
            self._inside(element, end)

    def _block(self, element: Element, end: int) -> None:
        tag = element.tag
        outer_cell, outer_pre = self.in_cell, self.in_pre
        if tag == "tr":
            self.in_cell = False
        self._break()
        if tag in ("ol", "ul"):
            self.bare_marker = False
            self._break()               # a list as the first thing in an item
            self.lists.append([element, _integer(element.attrs.get("start"), 1)])
        elif tag == "li" and not self.in_cell:
            self.bare_marker = False
            self._break()
            if self.lists:
                holder = self.lists[-1]
                number = _integer(element.attrs.get("value"), holder[1])
                holder[1] = number + 1
                self.line = "  " * (len(self.lists) - 1) + _list_marker(holder[0], number)
                self.bare_marker = True
        elif tag == "pre" and not self.in_cell:
            self.in_pre = True
        self._inside(element, end)
        self.in_pre = outer_pre
        if tag in ("ol", "ul"):
            self.lists.pop()
        if tag in ("li", "ol", "ul"):
            self.bare_marker = False
        self._break()
        self.in_cell = outer_cell


def html_text(fragment: str) -> str:
    """The visible text of a piece of HTML, read as a slide's is."""
    return _Text(fragment).of(_Tree(fragment).root, len(fragment))


def _one_line(text: str) -> str:
    return " ".join(text.split())


# ---------------------------------------------------------------- slides


def _slide(source: str, section: Element, end: int) -> dict:
    # A stack marked as a solution covers its slides: missing one would show
    # a worked solution as an ordinary slide.
    kind = (section.attrs.get("data-kind") or (section.parent.attrs.get("data-kind", "")
            if section.parent.tag == "section" else "")).strip().lower()
    inside = list(section.walk())
    notes = [e for e in inside if e.tag == "aside" and "notes" in e.classes]
    in_notes = {id(d) for n in notes for d in n.walk()}
    heading = next((e for e in inside if e.tag in HEADINGS and e.closed
                    and id(e) not in in_notes), None)
    title = _one_line(_Text(source).of(heading, heading.end)) if heading is not None else ""
    text = _Text(source, skip=[*notes, *([heading] if title else [])]).of(section, end)
    if not title and text:
        # The first line of a solution may be the answer, and titles are listed.
        title = "Solution" if kind == "solution" else text.splitlines()[0][:80]
    spoken = [_Text(source).of(n, end) for n in notes]
    if section.attrs.get("data-notes"):
        spoken.append(section.attrs["data-notes"].strip())
    questions = section.attrs.get("data-question", "").split()
    filled, empty = set(), []
    for element in inside:
        named = element.attrs.get("data-question", "").split()
        questions += named
        # Empty as llmgrader-question.js judges it: no element, no text.
        inner_end = element.inner_end if element.inner_end >= 0 else end
        if element.children or _GAP_NOISE.sub("", source[element.inner:inner_end]).strip():
            filled.update(named)
        else:
            empty += named
    return {
        "title": title,
        "text": text,
        "notes": "\n".join(n for n in spoken if n),
        "description": _one_line(section.attrs.get("data-describe", "")),
        "links": list(dict.fromkeys(e.attrs["href"].strip() for e in inside
                                    if e.tag == "a" and e.attrs.get("href", "").strip())),
        "image": None,
        "slide_id": section.attrs.get("id", "").strip(),
        "kind": kind,
        "questions": list(dict.fromkeys(questions)),
        # Shown by the page's script from the portal, so not in the source.
        "unfilled": [q for q in dict.fromkeys(empty) if q not in filled],
        "figure": section.attrs.get("data-figure", "").strip(),
    }


def _hidden(section: Element) -> bool:
    return section.attrs.get("data-visibility", "").strip().lower() == "hidden"


def _meta(tree: _Tree, name: str) -> str:
    return next((_one_line(e.attrs.get("content", "")) for e in tree.root.walk()
                 if e.tag == "meta" and e.attrs.get("name", "").strip().lower() == name), "")


def looks_like_deck(source: str) -> bool:
    """A cheap test, for a file too large to parse."""
    lowered = source.lower()
    return "<section" in lowered and "reveal" in lowered and "slides" in lowered


def read_deck(path: str, source: str) -> HtmlDeck | None:
    """*source* as a deck, or None for any other page.

    Pages are numbered as reveal.js shows them: a slide hidden with
    ``data-visibility`` is not there, and a stack's slides follow one another.
    """
    found = parse_deck(source)
    if found is None:
        return None
    tree = _Tree(source)
    page_title = next((e for e in tree.root.walk() if e.tag == "title" and e.closed), None)
    title = (_one_line(html.unescape(source[page_title.inner:page_title.inner_end]))
             if page_title is not None else "")
    deck = HtmlDeck(path, title, _meta(tree, "description"), _meta(tree, UNIT_META))

    stacks: list[Element] = []           # the top-level sections shown, in order
    counts: dict[int, int] = {}          # the slides shown so far in each stack
    seen: dict[str, int] = {}
    for slide in found.slides:
        section = slide.section
        holder = section.parent
        stacked = holder is not None and holder.tag == "section"
        if _hidden(section) or (stacked and _hidden(holder)):
            continue
        top = holder if stacked else section
        if not stacks or stacks[-1] is not top:
            stacks.append(top)
        down = counts.get(id(top), 0)
        counts[id(top)] = down + 1
        n = len(deck.slides) + 1
        end = section.inner_end if section.inner_end >= 0 else len(source)
        entry = {"n": n, **_slide(source, section, end)}
        # Where reveal.js puts it, for a link to a slide with no id.
        entry["position"] = f"{len(stacks) - 1}" + (f"/{down}" if down else "")
        name = f"slide {n}" + (f" ({entry['slide_id']})" if entry["slide_id"] else "")
        if any(a in section.attrs for a in RUNTIME_ATTRS):
            entry.update(text="", notes="", title=entry["slide_id"] or f"Slide {n}")
            deck.problems.append(f"{name} is made at run time (data-markdown or data-external), "
                                 "so its text cannot be read")
        if not entry["slide_id"]:
            deck.problems.append(f"{name} has no id, so links to it break when slides move")
        elif entry["slide_id"] in seen:
            deck.problems.append(f"{name} has the same id as slide {seen[entry['slide_id']]}")
        else:
            seen[entry["slide_id"]] = n
        deck.slides.append(entry)
    if not deck.title:
        deck.title = next((s["title"] for s in deck.slides if s["title"]), "")
    deck.problems += list(dict.fromkeys(tree.problems))
    return deck
