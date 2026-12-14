"""Which page of a printed exam belongs to which question.

``create_qfile --print exam --duplex`` writes ``<exam>_pagemap.json`` beside
the duplex template.  The parser reads it instead of guessing, because where a
question *starts* depends on how long its printed text runs, which only the
renderer knows.

A page map is built from the rendered PDF's text, by the headings
``create_qfile`` prints: the cover first, *Problem n* where a question starts,
*Use this page for Problem n.* on its answer pages, and *Extra page.* on the
pages for any problem.  A page with none of those continues the page before
it.  In the duplex template every printed page is followed by its blank back,
which belongs to the same question: students write on backs.

Page numbers in the map are **1-based indices into the duplex template**.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

PAGEMAP_VERSION = 1

COVER = "cover"
QUESTION = "question"
ANSWER = "answer"
EXTRA = "extra"
BACK = "back"

_PROBLEM_RE = re.compile(r"^\s*Problem (\d+)\b", re.M)
_ANSWER_RE = re.compile(r"^\s*Use this page for Problem (\d+)\.", re.M)
_EXTRA_RE = re.compile(r"^\s*Extra page\.", re.M)
_FOOTER_RE = re.compile(r"Page (\d+) of (\d+)")


class PageMapError(Exception):
    pass


@dataclass
class TemplatePage:
    index: int                      # 1-based, in the duplex template
    role: str                       # cover, question, answer, extra or back
    questions: list[int] = field(default_factory=list)   # problem numbers
    printed: str = ""               # the "Page n" footer, "" for a back


@dataclass
class MappedQuestion:
    number: int
    qtag: str
    points: float | None
    pages: list[int] = field(default_factory=list)       # duplex indices, backs included


@dataclass
class PageMap:
    unit_id: str
    print_id: str
    pages: list[TemplatePage]
    questions: list[MappedQuestion]
    version: int = PAGEMAP_VERSION

    # -------------------------------------------------------------- queries

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def cover_pages(self) -> list[int]:
        """The cover and its back, which the cover stripper removes."""
        cover = [p.index for p in self.pages if p.role == COVER]
        return [i for p in self.pages if p.role == BACK and p.index - 1 in cover
                for i in (p.index - 1, p.index)] or cover

    @property
    def extra_pages(self) -> list[int]:
        return [p.index for p in self.pages
                if p.role == EXTRA or (p.role == BACK and self.page(p.index - 1).role == EXTRA)]

    def page(self, index: int) -> TemplatePage:
        return self.pages[index - 1]

    def question(self, number: int) -> MappedQuestion:
        for q in self.questions:
            if q.number == number:
                return q
        raise KeyError(number)

    def printed_label(self, number: int) -> str:
        """``pages 2-3`` for a question, by the footers students can see."""
        printed = [self.page(i).printed for i in self.question(number).pages if self.page(i).printed]
        if not printed:
            return ""
        return f"page {printed[0]}" if len(printed) == 1 else f"pages {printed[0]}-{printed[-1]}"

    def without_cover(self) -> "PageMap":
        """The map of a scan whose cover sheet has been stripped: the same
        pages, renumbered from 1, and no cover."""
        drop = set(self.cover_pages)
        keep = [p for p in self.pages if p.index not in drop]
        renumber = {p.index: k for k, p in enumerate(keep, start=1)}
        pages = [TemplatePage(renumber[p.index], p.role, list(p.questions), p.printed) for p in keep]
        questions = [
            MappedQuestion(q.number, q.qtag, q.points, [renumber[i] for i in q.pages if i in renumber])
            for q in self.questions
        ]
        return PageMap(self.unit_id, self.print_id, pages, questions, self.version)

    # -------------------------------------------------------------- files

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    def write(self, path: str | Path) -> None:
        Path(path).write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def from_dict(cls, data: dict) -> "PageMap":
        if data.get("version") != PAGEMAP_VERSION:
            raise PageMapError(f"page map version {data.get('version')!r}; expected {PAGEMAP_VERSION}")
        return cls(
            unit_id=data["unit_id"],
            print_id=data["print_id"],
            pages=[TemplatePage(**p) for p in data["pages"]],
            questions=[MappedQuestion(**q) for q in data["questions"]],
        )

    @classmethod
    def read(cls, path: str | Path) -> "PageMap":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def build_page_map(
    pdf_path: str | Path,
    questions: list[tuple[str, float | None]],
    *,
    unit_id: str = "",
    print_id: str = "",
    duplex_input: bool,
) -> PageMap:
    """Build the page map from a rendered exam PDF.

    *questions* is ``[(qtag, points), ...]`` in printed order, as the
    ``<print>`` block lists them.  With *duplex_input* the PDF is the duplex
    template, whose blank pages are backs; otherwise it is the one-sided PDF,
    and each page's back is added after it.
    """
    import pymupdf

    with pymupdf.open(str(pdf_path)) as doc:
        texts = [page.get_text() for page in doc]

    if duplex_input:
        fronts = [(i + 1, t) for i, t in enumerate(texts) if t.strip()]
        back_of = {i + 1: i for i, t in enumerate(texts) if not t.strip() and i > 0}
    else:
        fronts = [(2 * i + 1, t) for i, t in enumerate(texts)]
        back_of = {2 * i + 2: 2 * i + 1 for i in range(len(texts))}
    count = len(texts) if duplex_input else 2 * len(texts)

    n_questions = len(questions)
    pages: dict[int, TemplatePage] = {}
    current: list[int] = []
    role = COVER
    for index, text in fronts:
        footer = _FOOTER_RE.search(text)
        printed = footer.group(1) if footer else ""
        starts = [int(n) for n in _PROBLEM_RE.findall(text) if 1 <= int(n) <= n_questions]
        answer = _ANSWER_RE.search(text)
        if answer:
            role, current = ANSWER, [int(answer.group(1))]
        elif _EXTRA_RE.search(text):
            role, current = EXTRA, []
        elif starts:
            # A page where one question ends and the next begins belongs to both.
            keep = current[-1:] if role == QUESTION and not text.lstrip().startswith("Problem") else []
            role, current = QUESTION, keep + starts
        # Otherwise the page continues the one before it: the title page before
        # any problem, or a question's text spilling onto a second page.
        pages[index] = TemplatePage(index, role, list(current), printed)

    for back_index, front_index in back_of.items():
        front = pages.get(front_index)
        if front is None:
            continue
        pages[back_index] = TemplatePage(back_index, BACK, list(front.questions), "")

    missing = [i for i in range(1, count + 1) if i not in pages]
    if missing:
        raise PageMapError(f"{pdf_path}: pages {missing} are neither printed pages nor backs")

    ordered = [pages[i] for i in range(1, count + 1)]
    mapped = []
    for number, (qtag, points) in enumerate(questions, start=1):
        q_pages = [p.index for p in ordered if number in p.questions]
        if not q_pages:
            raise PageMapError(f"{pdf_path}: no page is headed 'Problem {number}' ({qtag})")
        mapped.append(MappedQuestion(number, qtag, points, q_pages))
    return PageMap(unit_id, print_id, ordered, mapped)


def page_map_for_unit(unit_path: str | Path, pdf_path: str | Path, *,
                      print_id: str | None = None, duplex_input: bool) -> PageMap:
    """Build the page map for a unit's ``<print>`` block from a rendered PDF."""
    import xml.etree.ElementTree as ET

    from llmgrader.scripts.create_qfile import read_print_block

    block = read_print_block(str(unit_path), print_id)
    root = ET.parse(str(unit_path)).getroot()
    by_tag = {q.get("qtag", "").strip(): q for q in root.findall("question")}
    questions = []
    for qtag, _pages in block["questions"]:
        elem = by_tag.get(qtag)
        points = None
        if elem is not None:
            total = sum(float(p.findtext("points") or 0) for p in elem.findall("parts/part"))
            points = total or None
        questions.append((qtag, points))
    return build_page_map(pdf_path, questions, unit_id=root.get("id", ""),
                          print_id=block.get("id", ""), duplex_input=duplex_input)
