"""Static questions and solutions in a course's HTML decks.

``plans/html_materials.md``, section 8; the command is
``llmgrader_fill_questions``.  The unit XML in the private repo is the source,
and the deck in the public repo carries a copy between two comment markers.

Three rules hold everything together:

* **Only four elements of a question are ever read** for writing:
  ``question_text``, ``solution`` and their ``slide_`` versions.  Rubrics and
  grading notes are never loaded here, so no mode can publish them.
* **A solution is added only when it is named.**  A plain run refreshes the
  ones already in a deck.
* **Everything is planned before anything is written.**  A deck is written
  whole or not at all, by replacing stretches of its text; what is outside
  the markers keeps its bytes.

The opening marker carries a hash of the text it was written with, which is
what tells a hand edit (the hash does not match the text) from a copy that is
out of date (it matches, and the XML has moved on).
"""

from __future__ import annotations

import fnmatch
import hashlib
import posixpath
import re
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from urllib.parse import quote, unquote
from xml.etree import ElementTree as ET

from llmgrader.services.authoring_check import PKG_PREFIX, _read_config, _resolve_pkg_asset
from llmgrader.services.deck_html import (
    DeckTree, Element, Slide, fragment_problems, parse_deck, slide_fragment)
from llmgrader.services.question_refs import QuestionRefError, QuestionRefs, slugify
from llmgrader.services.unit_parser import element_text

FIGURES_DIR = "question-figures"
QUESTION, SOLUTION = "question", "solution"
COURSE_CONFIG = "llmgrader_config.xml"

PUBLIC_WARNING = ("A solution becomes public on the next push, and stays in the repo's git "
                  "history even if you remove it later.")
REMOVED_WARNING = ("Earlier commits still hold a removed solution: anyone can read it in the "
                   "repo's git history.")


class FillError(Exception):
    """Nothing can be done, worded for the person who ran the command."""


# ------------------------------------------------------------------- the course

@dataclass
class QuestionSource:
    """One question, as far as this module may know it."""
    unit_path: Path
    qtag: str
    required: bool
    parts: list[tuple[str, float]]
    text: dict[str, tuple[str, str]]        # QUESTION/SOLUTION -> (element name, html)


def _points(part) -> float:
    try:
        return float((part.findtext("points") or part.get("points") or "0").strip())
    except ValueError:
        return 0.0


def _read_question(elem, unit_path: Path) -> QuestionSource:
    def first(*names):
        for name in names:
            html = element_text(elem.find(name))
            if html:
                return name, html
        return names[-1], ""

    # As the portal reads it: a question that does not say is required.
    said = elem.find("required")
    if said is None:
        said = elem.find("grade")
    required = said is None or not (said.text or "").strip() or said.text.strip().lower() == "true"
    parts = [((p.findtext("part_label") or p.get("id") or "all").strip(), _points(p))
             for p in elem.findall("parts/part")]
    return QuestionSource(unit_path, elem.get("qtag") or "", required, parts, {
        QUESTION: first("slide_question", "question_text"),
        SOLUTION: first("slide_solution", "solution"),
    })


class Course:
    """The questions of a solutions repo and the decks of its public one."""

    def __init__(self, course_config: Path, site_root: Path, decks: dict[Path, str]):
        self.config = _read_config(course_config)
        if self.config is None:
            raise FillError(f"{course_config} is not readable XML.")
        self.site_root = site_root
        self.decks = decks                  # deck file -> its folder's name
        self.questions: dict[tuple[str, str], QuestionSource] = {}
        qtags: dict[str, list[str]] = {}
        for name, source, _ in self.config.units:
            try:
                root = ET.parse(source).getroot()
            except (OSError, ET.ParseError) as exc:
                raise FillError(f"{source} cannot be read: {exc}") from exc
            qtags[name] = []
            for elem in root.findall("question"):
                question = _read_question(elem, source)
                qtags[name].append(question.qtag)
                self.questions[name, question.qtag] = question
        ids = {(u.findtext("name") or "").strip(): (u.findtext("id") or "").strip()
               for u in ET.parse(course_config).getroot().findall("units/unit")}
        self.refs = QuestionRefs(qtags, ids)

    @classmethod
    def load(cls, mcp_config: str | Path, roots: dict[str, str] | None = None,
             *, spec=None, code=None) -> "Course":
        """*spec* and *code* are what a build has already read, if one is running."""
        from llmgrader.coursemcp.materials import MaterialsError, read_code, read_materials

        mcp_config = Path(mcp_config).resolve()
        course_config = mcp_config.parent / COURSE_CONFIG
        for path in (course_config, mcp_config):
            if not path.is_file():
                raise FillError(
                    f"No {path.name} in {path.parent}.\nRun this from the course's solutions "
                    "repo, the private one that holds the unit XML, or pass --config <path>.")
        try:
            spec = spec or read_materials(mcp_config, roots)
            code = code or read_code(mcp_config, roots, spec=spec)
        except MaterialsError as exc:
            raise FillError(str(exc)) from exc
        if code is None or code.local_root is None:
            raise FillError(f"{mcp_config.name} does not say where the public repo is on this "
                            "computer: it needs <code repo=... root=...> and a <root> of that id.")
        if not code.local_root.is_dir():
            raise FillError(f"The public repo is not at {code.local_root}. Clone it there, "
                            "or pass --root ID=PATH.")
        return cls(course_config, code.local_root, find_decks(spec, code.local_root))

    def resolve(self, reference: str) -> tuple[str, str]:
        unit, slash, question = reference.partition("/")
        if not slash or not unit or not question:
            raise QuestionRefError(f"\u201c{reference}\u201d is not a unit and a question, "
                                   "such as multipath/two-path-resolution.")
        return self.refs.resolve(unit, question)

    def show(self, path: Path) -> str:
        return path.relative_to(self.site_root).as_posix()


def find_decks(spec, site_root: Path) -> dict[Path, str]:
    """``{deck file: folder name}`` for each reveal.js page the course's mirror
    items and patterns cover.  Any kind: the file says it is a deck."""
    from llmgrader.coursemcp.code import is_build_output

    places: list[tuple[str, Path]] = []
    for pattern in spec.patterns:
        head, _, glob = pattern["path"].strip("/").rpartition("/")
        base = site_root / head
        if base.is_dir():
            places += [(f.name, f) for f in sorted(base.iterdir())
                       if f.is_dir() and fnmatch.fnmatchcase(f.name, glob)]
    for item in spec.items:
        if item.source == "mirror":
            places += [(item.id, site_root / part.path) for part in item.parts if not part.docs]
    decks: dict[Path, str] = {}
    for name, place in places:
        for path in sorted(place.rglob("*.html")) if place.is_dir() else [place]:
            if (path.suffix.lower() != ".html" or not path.is_file() or path in decks
                    or is_build_output(path.relative_to(site_root).as_posix())):
                continue
            if parse_deck(path.read_bytes().decode("utf-8", errors="replace")) is not None:
                decks[path] = name
    return decks


# --------------------------------------------------------------- what is written

def _lf(text: str) -> str:
    return text.replace("\r\n", "\n")


def _hash(content: str) -> str:
    return hashlib.sha256(_lf(content).encode("utf-8")).hexdigest()[:12]


_OPEN = re.compile(r"<!-- llmgrader:(question|solution) (\S+) ([0-9a-f]{12}) [^>]*-->\r?\n?")
_CLOSE = "<!-- /llmgrader:{kind} -->"


def _block(kind: str, reference: str, content: str) -> str:
    return (f"<!-- llmgrader:{kind} {reference} {_hash(content)} "
            f"(generated: edit the unit XML) -->\n{content}{_CLOSE.format(kind=kind)}")


@dataclass
class Block:
    """A marked stretch of a deck."""
    kind: str
    reference: str
    hash: str
    content: str
    start: int
    end: int

    @property
    def edited(self) -> bool:
        return _hash(self.content) != self.hash


def _find_block(text: str, kind: str, start: int, end: int) -> Block | None:
    """The marked block in ``text[start:end]``; ValueError for broken markers."""
    inside = text[start:end]
    opening = _OPEN.search(inside)
    close = _CLOSE.format(kind=kind)
    if opening is None:
        if "llmgrader:question" in inside or "llmgrader:solution" in inside:
            raise ValueError("the llmgrader markers are damaged")
        return None
    closing = inside.find(close, opening.end())
    if opening.group(1) != kind or closing < 0 or _OPEN.search(inside, opening.end()):
        raise ValueError("the llmgrader markers are damaged")
    return Block(kind, opening.group(2), opening.group(3), inside[opening.end():closing],
                 start + opening.start(), start + closing + len(close))


_ADDRESS = re.compile(r"""(\b(src|href)\s*=\s*)(["'])(.*?)\3""", re.S | re.I)
_REMOTE = ("http://", "https://", "data:", "//")


@dataclass
class Content:
    html: str
    figures: dict[str, Path]        # file name in FIGURES_DIR -> its source


def _figure(course: Course, question: QuestionSource, address: str) -> tuple[str, Path]:
    """``(name in FIGURES_DIR, source file)`` for an address in unit XML.

    The name comes from the whole address, so two units' ``fig.png`` stay
    apart, and it never depends on what else is in the deck.
    """
    clean = unquote(re.split(r"[?#]", address.strip(), maxsplit=1)[0])
    if ".." in clean.split("/"):
        raise ValueError(f"image {address!r} has '..' in its path")
    if clean.startswith(PKG_PREFIX):
        relative = clean[len(PKG_PREFIX):]
        source = _resolve_pkg_asset(relative, question.unit_path, course.config)
        if source is None:
            raise ValueError(f"image {address!r} does not resolve: no <asset> in "
                             f"{course.config.path.name} maps to a file for it")
    elif clean.startswith("/"):
        raise ValueError(f"image {address!r} is an absolute path; use /pkg_assets/...")
    else:
        relative = f"{question.unit_path.stem}/{posixpath.normpath(clean)}"
        source = question.unit_path.parent / clean
        if not source.is_file():
            raise ValueError(f"image {address!r} does not exist beside the unit file")
    # Jekyll publishes no name that starts with "_" or ".".
    name = re.sub(r"\s+", "-", relative.replace("/", "-")).lstrip("_.")
    return name, source


def make_content(course: Course, question: QuestionSource, kind: str) -> Content:
    """The HTML between the markers, and the figures it uses.  ValueError,
    worded for the author, for HTML that cannot go on a slide."""
    element, raw = question.text[kind]
    if not raw:
        raise ValueError(f"<{element}> is empty")
    html = slide_fragment(raw)
    problems = fragment_problems(html)
    if problems:
        raise ValueError(f"<{element}>: " + "; ".join(problems))
    figures: dict[str, Path] = {}

    def rewrite(match: re.Match) -> str:
        before, attribute, mark, address = match.groups()
        packaged = address.strip().startswith(PKG_PREFIX)
        if attribute.lower() == "href" and not packaged:
            return match.group(0)
        if address.strip().lower().startswith(_REMOTE):
            return match.group(0)
        name, source = _figure(course, question, address)
        if figures.setdefault(name, source) != source:
            raise ValueError(f"two images would both be called {name}; rename one")
        return f"{before}{mark}{FIGURES_DIR}/{quote(name)}{mark}"

    try:
        html = re.sub(r"<[A-Za-z][^>]*>", lambda tag: _ADDRESS.sub(rewrite, tag.group(0)), html)
    except ValueError as exc:
        raise ValueError(f"<{element}>: {exc}") from exc
    if PKG_PREFIX in html:
        raise ValueError(f"<{element}>: it uses {PKG_PREFIX} outside a quoted src or href")
    if kind == QUESTION:
        # The class names llmgrader-question.js uses, so one set of rules
        # styles a question however it got there.
        html = f'<div class="llmgrader-question-body">\n{html}\n</div>'
        if question.parts:
            html += f'\n<div class="llmgrader-question-points">{_points_line(question.parts)}</div>'
    return Content(_lf(html) + "\n", figures)


def _points_line(parts: list[tuple[str, float]]) -> str:
    """As pointsLine in llmgrader-question.js words it."""
    def points(value: float) -> str:
        return f"{value:g} {'point' if value == 1 else 'points'}"
    if len(parts) == 1:
        return points(parts[0][1])
    return escape(", ".join(f"{label}: {points(value)}" for label, value in parts))


# --------------------------------------------------------------------- the plan

@dataclass
class Options:
    solutions: list[str] = field(default_factory=list)      # references to add or refresh
    removals: list[str] = field(default_factory=list)
    allow_required: bool = False
    force: bool = False


@dataclass
class DeckPlan:
    path: Path
    name: str
    old: str
    new: str
    changes: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)       # reported; exit code 1
    notes: list[str] = field(default_factory=list)          # reported only
    blocked: bool = False                                   # a problem that keeps it unwritten
    figures: dict[str, Path] = field(default_factory=dict)  # to copy: name -> source
    dropped: set[str] = field(default_factory=set)          # names its old text used

    @property
    def folder(self) -> Path:
        return self.path.parent / FIGURES_DIR


@dataclass
class Plan:
    course: Course
    decks: list[DeckPlan]
    added: bool = False             # a solution that was not public yet
    removed: bool = False

    @property
    def problems(self) -> bool:
        return any(d.problems for d in self.decks)

    @property
    def changes(self) -> bool:
        return any(d.changes for d in self.decks)


def solution_id(question_slide_id: str) -> str:
    return question_slide_id.removesuffix("-question") + "-solution"


def _solution_slide(slide: Slide, text: str, reference: str, block: str) -> str:
    heading = slide.heading
    tag, title = "h2", "Solution"
    if heading is not None:
        tag = heading.tag
        words = _lf(text[heading.inner:heading.inner_end]).strip()
        rest = re.sub(r"^question(\s*:\s*|$)", "", words, flags=re.I)
        title = f"Solution: {rest}" if rest else "Solution"
    return (f'<section id="{escape(solution_id(slide.id))}" data-kind="solution" '
            f'data-question="{escape(reference)}">\n<{tag}>{title}</{tag}>\n'
            f'<div class="llmgrader-solution">{block}</div>\n</section>')


class _DeckPlanner:
    """Collects replacements ``(start, end, text)`` for one deck."""

    def __init__(self, course: Course, path: Path, name: str, options: Options):
        self.course = course
        self.options = options
        raw = path.read_bytes()
        try:
            self.text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise FillError(f"{course.show(path)} is not UTF-8: {exc}") from exc
        self.newline = "\r\n" if "\r\n" in self.text else "\n"
        self.tree: DeckTree = parse_deck(self.text)
        self.plan = DeckPlan(path, name, self.text, self.text)
        self.edits: list[tuple[int, int, str]] = []
        self.added = self.removed = False

    # -- reporting

    def problem(self, slide: Slide, message: str, *, block: bool = True) -> None:
        self.plan.problems.append(f"slide {slide.id or '(no id)'}: {message}")
        self.plan.blocked |= block

    def replace(self, start: int, end: int, text: str) -> None:
        self.edits.append((start, end, text.replace("\n", self.newline)))

    # -- lookups

    def _is(self, reference: str, key: tuple[str, str]) -> bool:
        try:
            return self.course.resolve(reference) == key
        except QuestionRefError:
            return False

    def question_slide(self, key) -> tuple[Slide, str] | None:
        for slide in self.tree.slides:
            if slide.kind == QUESTION:
                for element in slide.question_elements:
                    reference = element.attrs["data-question"].strip()
                    if self._is(reference, key):
                        return slide, reference
        return None

    def solution_slides(self, key) -> list[Slide]:
        return [s for s in self.tree.slides if s.kind == SOLUTION
                and any(self._is(r, key) for r in s.references)]

    def block_in(self, slide: Slide, kind: str, element: Element) -> tuple[Block | None, bool]:
        """``(block, readable)``; reports broken markers."""
        try:
            return _find_block(self.text, kind, element.inner, element.inner_end), True
        except ValueError as exc:
            self.problem(slide, f"{exc}; restore them, or empty the element and run this again")
            return None, False

    # -- one block

    def content(self, slide: Slide, key, reference: str, kind: str) -> Content | None:
        try:
            return make_content(self.course, self.course.questions[key], kind)
        except ValueError as exc:
            self.problem(slide, f"{reference}: {exc}")
            return None

    def refresh(self, slide: Slide, block: Block, reference: str, content: Content) -> None:
        """Bring an existing block up to date, unless it was edited by hand."""
        same = _lf(block.content) == content.html
        if block.edited and not same and not self.options.force:
            self.problem(slide, f"the {block.kind} was edited by hand between the llmgrader "
                                "markers. Make the change in the unit XML and run again with "
                                "--force to replace it")
            return
        self._use_figures(slide, content)
        if same and not block.edited and block.reference == reference:
            return
        self.plan.dropped |= _figure_names(block.content)
        self.replace(block.start, block.end, _block(block.kind, reference, content.html))
        self.plan.changes.append(f"{slide.id or '(no id)'}: {block.kind} updated from {reference}")

    def _use_figures(self, slide: Slide, content: Content) -> None:
        for name, source in content.figures.items():
            if self.plan.figures.setdefault(name, source) != source:
                self.problem(slide, f"two images would both be called {name}; rename one")

    # -- the passes

    def questions(self) -> None:
        for slide in self.tree.slides:
            for element in slide.question_elements:
                reference = element.attrs["data-question"].strip()
                if slide.kind != QUESTION:
                    self.plan.notes.append(
                        f"slide {slide.id or '(no id)'}: {reference} is not filled, since the "
                        'slide is not data-kind="question"')
                    continue
                if len(reference.split()) != 1:
                    self.problem(slide, "data-question on the element to fill must name one "
                                        f"question, not {reference!r}", block=False)
                    continue
                try:
                    key = self.course.resolve(reference)
                except QuestionRefError as exc:
                    self.problem(slide, f"{reference}: {exc}", block=False)
                    continue
                if not element.closed:
                    self.problem(slide, f"the <{element.tag}> for {reference} is never closed")
                    continue
                block, readable = self.block_in(slide, QUESTION, element)
                if not readable:
                    continue
                content = self.content(slide, key, reference, QUESTION)
                if content is None:
                    continue
                if block is not None:
                    self.refresh(slide, block, reference, content)
                    continue
                if self.text[element.inner:element.inner_end].strip() and not self.options.force:
                    self.problem(slide, f"the element for {reference} already has text, written "
                                        "by hand. Empty it, or run again with --force to replace it")
                    continue
                self._use_figures(slide, content)
                self.replace(element.inner, element.inner_end,
                             _block(QUESTION, reference, content.html))
                self.plan.changes.append(f"{slide.id or '(no id)'}: question filled from {reference}")

    def solutions(self, wanted: dict, removing: set) -> None:
        """*wanted* maps the questions to add here to their references."""
        for slide in self.tree.slides:
            if slide.kind != SOLUTION or not slide.section.closed:
                continue
            block, readable = self.block_in(slide, SOLUTION, slide.section)
            if not readable or block is None:
                continue
            try:
                key = self.course.resolve(block.reference)
            except QuestionRefError as exc:
                self.problem(slide, f"{block.reference}: {exc}", block=False)
                continue
            if key in removing:
                continue
            if self.course.questions[key].required and not self.options.allow_required:
                self.problem(slide, f"{block.reference} is now a required question, and this "
                                    "slide shows its solution. Take it out with "
                                    "--remove-solution, or pass --allow-required", block=False)
                continue
            content = self.content(slide, key, block.reference, SOLUTION)
            if content is not None:
                self.refresh(slide, block, block.reference, content)
        for key, reference in wanted.items():
            self._add(key, reference)
        for key in removing:
            self._remove(key)

    def _add(self, key, reference: str) -> None:
        existing = self.solution_slides(key)
        if any("<!-- llmgrader:solution " in self.text[s.section.inner:s.section.inner_end]
               for s in existing):
            return                          # refreshed above
        slide, written = self.question_slide(key)
        if existing:
            self.problem(slide, f"slide {existing[0].id or '(no id)'} already has a solution to "
                                f"{reference}, written by hand. Delete that slide first to "
                                "have it written from the unit XML")
            return
        if not slide.id or not slide.section.closed:
            self.problem(slide, "a question slide needs an id and a closing </section> before "
                                "its solution can be added")
            return
        if solution_id(slide.id) in self.tree.ids:
            self.problem(slide, f"the id {solution_id(slide.id)} is already used in this deck")
            return
        content = self.content(slide, key, written, SOLUTION)
        if content is None:
            return
        self._use_figures(slide, content)
        self.replace(slide.section.end, slide.section.end, "\n\n" + _solution_slide(
            slide, self.text, written, _block(SOLUTION, written, content.html)))
        self.plan.changes.append(f"{solution_id(slide.id)}: solution slide added for {written}")
        self.added = True

    def _remove(self, key) -> None:
        question = self.question_slide(key)
        for slide in self.solution_slides(key):
            section = slide.section
            if not section.closed:
                self.problem(slide, "its <section> is never closed")
                continue
            block, readable = self.block_in(slide, SOLUTION, section)
            if not readable:
                continue
            if block is None:
                self.problem(slide, "this solution slide was written by hand, so delete it by hand")
                continue
            written = _lf(self.text[section.start:section.end])
            generated = question and _solution_slide(
                question[0], self.text, question[1], _lf(self.text[block.start:block.end]))
            if (block.edited or written != generated) and not self.options.force:
                self.problem(slide, "it has been changed by hand, such as its title or notes. "
                                    "Save what you want to keep, then run again with --force")
                continue
            before = len(self.text[:section.start].rstrip())
            self.plan.dropped |= _figure_names(block.content)
            self.replace(before, section.end, "")
            self.plan.changes.append(f"{slide.id}: solution slide removed")
            self.removed = True

    def finish(self) -> DeckPlan:
        new = self.text
        for start, end, text in sorted(self.edits, key=lambda e: e[:2], reverse=True):
            new = new[:start] + text + new[end:]
        plan = self.plan
        if plan.blocked:
            plan.changes, plan.figures, plan.dropped = [], {}, set()
            self.added = self.removed = False
            return plan
        plan.new = new
        for name, source in sorted(plan.figures.items()):
            if not _same_file(source, plan.folder / name):
                plan.changes.append(f"{FIGURES_DIR}/{name} copied")
        return plan


def _figure_names(html: str) -> set[str]:
    return {unquote(n) for n in re.findall(rf"""["']{FIGURES_DIR}/([^"']+)["']""", html)}


def _same_file(source: Path, copy: Path) -> bool:
    if not copy.is_file():
        return False
    a, b = source.read_bytes(), copy.read_bytes()
    if source.suffix.lower() == ".svg":         # text: git may change its line endings
        a, b = a.replace(b"\r\n", b"\n"), b.replace(b"\r\n", b"\n")
    return a == b


def make_plan(course: Course, deck: str | None = None, options: Options | None = None) -> Plan:
    """What a run would do.  FillError when the request itself cannot be met."""
    options = options or Options()
    chosen = {p: n for p, n in course.decks.items() if deck is None or n == deck}
    if not chosen:
        names = ", ".join(sorted(set(course.decks.values()))) or "none"
        raise FillError((f"No deck in a folder called {deck!r}." if deck is not None
                         else f"No HTML slide deck found in {course.site_root}.")
                        + f" Decks: {names}.")
    planners = {p: _DeckPlanner(course, p, n, options) for p, n in chosen.items()}

    def lookup(reference: str) -> tuple[str, str]:
        try:
            return course.resolve(reference)
        except QuestionRefError as exc:
            raise FillError(f"{reference}: {exc}") from exc

    wanted: dict[Path, dict] = {p: {} for p in planners}
    removing: dict[Path, set] = {p: set() for p in planners}
    for reference in options.solutions:
        key = lookup(reference)
        if course.questions[key].required and not options.allow_required:
            raise FillError(
                f"{reference} is a required question, so its solution is not added. (A question "
                "with no <required> element counts as required.) Mark it "
                "<required>false</required>, or pass --allow-required.")
        places = [p for p, planner in planners.items() if planner.question_slide(key)]
        if not places:
            raise FillError(f"No question slide shows {reference}, so there is no place for "
                            "its solution.")
        if len(places) > 1:
            raise FillError(f"{reference} is in more than one deck: "
                            + ", ".join(course.show(p) for p in places)
                            + ". Name one deck, so that only one gets the solution.")
        wanted[places[0]][key] = reference
    for reference in options.removals:
        key = lookup(reference)
        places = [p for p, planner in planners.items() if planner.solution_slides(key)]
        if not places:
            raise FillError(f"No solution slide for {reference} to remove.")
        for path in places:
            if key in wanted[path]:
                raise FillError(f"{reference} is both to add and to remove.")
            removing[path].add(key)

    plan = Plan(course, [])
    for path, planner in planners.items():
        planner.questions()
        planner.solutions(wanted[path], removing[path])
        plan.decks.append(planner.finish())
        plan.added |= planner.added
        plan.removed |= planner.removed
    return plan


def apply_plan(plan: Plan) -> list[str]:
    """Write *plan*; returns the figures deleted because nothing uses them now."""
    for deck in plan.decks:
        if deck.blocked:
            continue
        # Figures first, so a deck never names one that is not there yet.
        for name, source in deck.figures.items():
            if not _same_file(source, deck.folder / name):
                deck.folder.mkdir(exist_ok=True)
                (deck.folder / name).write_bytes(source.read_bytes())
        if deck.new != deck.old:
            deck.path.write_bytes(deck.new.encode("utf-8"))
    deleted = []
    for deck in plan.decks:
        # Only a figure this command had written into the deck, and only once
        # no page beside it names it.
        pages = [p.read_text(encoding="utf-8", errors="replace")
                 for p in deck.path.parent.glob("*.html")]
        for name in sorted(deck.dropped):
            path = deck.folder / name
            if (path.parent == deck.folder and path.is_file()
                    and not any(name in _figure_names(page) for page in pages)):
                path.unlink()
                deleted.append(plan.course.show(path))
        if deck.dropped and deck.folder.is_dir() and not any(deck.folder.iterdir()):
            deck.folder.rmdir()
    return deleted


def stale_copies(mcp_config: str | Path, roots: dict[str, str] | None = None,
                 *, spec=None, code=None) -> list[str]:
    """For the package builds: one line per deck whose copies are out of date.

    Never raises for a course's own mistakes, since a slide must not block an
    upload; a course with no HTML deck gets nothing.
    """
    try:
        course = Course.load(mcp_config, roots, spec=spec, code=code)
        if not course.decks:
            return []
        plan = make_plan(course)
    except FillError as exc:
        return [f"the questions in HTML decks were not checked: {exc}"]
    lines = []
    for deck in plan.decks:
        lines += [f"{course.show(deck.path)}: {line}" for line in deck.changes + deck.problems]
    if lines:
        lines.append("run llmgrader_fill_questions to bring the slides up to date")
    return lines
