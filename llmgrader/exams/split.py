"""The LLM exam parser: one anonymous scan into one set of pages per question.

Three phases, so the model calls can run in parallel while every PyMuPDF call
stays on one thread (PyMuPDF is not thread-safe):

1. **Lay out** (deterministic, ``lay_out``).  Align each ``anon/<id>.pdf`` to
   the template without its cover, say what every scanned page is (a printed
   page of Problem n, its back, an extra page, a sheet the student added),
   measure the writing on it, and render the pages that may be kept to
   ``split/<id>/pages/s<scan>.png``.  Writes ``layout.json``.
2. **Route** (the model, ``route_all``).  One call per student over the pages
   with writing on them: which problem does the work on each page belong to?
   See ``route.py``.  Cached in ``route.json``.  Skipped with ``router=None``.
3. **Assemble** (``assemble``).  Each question's pages, as scanned:
   ``q<n>.pdf``, ``q<n>_p<k>.png`` for the grader and the feedback card, and
   ``split.json`` with which scanned page went where and every flag.

**Without the router**, a page goes to the question it was printed for; its
back goes with it; a sheet the student added goes with the page before it,
flagged; writing on the extra pages is flagged on every question
(``extra="attach"`` also gives those pages to every question).

**With the router**, a printed page still always goes to its own question --
a printed page is never taken away -- and also to any other problem the
router found work for on it.  A back, an extra page or an added sheet goes
where the router says.  Anything routed away from where it was printed is
flagged, with the router's evidence, so the instructor checks it.  A question
that shares a page with another is told, in ``grader_note``, to grade only its
own work.

A back or an added page with nothing written on it is left out: it would cost
tokens and tell the grader nothing.  A printed page is always kept, even blank:
a blank answer is an answer.
"""

from __future__ import annotations

import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .align import HAS_INK_FRACTION, MATCH_STRONG, MATCH_WEAK, has_ink, PageImage, align, align_scan, page_images, scaled, student_ink
from .pagemap import ANSWER, BACK, EXTRA, QUESTION, PageMap
from .route import (ADDED, ADDED_EXTRA, RoutePage, Routing, page_label, read_cache, route, sha_of,
                    write_cache)
from .overrides import mentions_page, question_status, read_overrides, write_report
from .workdir import WorkDir, read_scales

DEFAULT_DPI = 110

EXTRA_FLAG = "flag"
EXTRA_ATTACH = "attach"


@dataclass
class SplitQuestion:
    number: int
    qtag: str
    scan_pages: list[int] = field(default_factory=list)   # 1-based, in the anonymous scan
    images: list[str] = field(default_factory=list)
    pdf: str = ""
    student_ink: float = 0.0
    flags: list[str] = field(default_factory=list)
    grader_note: str = ""
    status: str = "ok"            # ok, check, missing or blank: see overrides.question_status
    notes: list[str] = field(default_factory=list)   # what the instructor's overrides did

    @property
    def blank(self) -> bool:
        return self.student_ink < HAS_INK_FRACTION


@dataclass
class SplitResult:
    anon_id: str
    unit_id: str
    print_id: str
    pages_in: int
    questions: list[SplitQuestion]
    extra_pages: list[int] = field(default_factory=list)
    extra_images: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    routed_by: str = ""          # the router's model, "" when placed by position only
    notes: list[str] = field(default_factory=list)

    def question(self, number: int) -> SplitQuestion:
        return next(q for q in self.questions if q.number == number)

    def write(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def read(cls, path: Path) -> "SplitResult":
        data = json.loads(path.read_text(encoding="utf-8"))
        data["questions"] = [SplitQuestion(**q) for q in data["questions"]]
        return cls(**data)


# ----------------------------------------------------------------- 1. lay out


@dataclass
class ScanPage:
    scan: int                      # 1-based, in the anonymous scan
    template: int | None           # 1-based, in the template without its cover
    role: str                      # question, answer, back, extra, added, added-extra
    questions: list[int]           # where it goes by position
    written: float                 # fraction of the page that is the student's ink
    label: str                     # what align found it to be, in words, for flags
    image: str = ""                # pages/s<scan>.png, if rendered
    any_ink: bool = True           # print or writing: False for a blank page
    cv_printed: str = ""           # the printed page align matched it to, "" for none
    cv_recall: float | None = None

    @property
    def inked(self) -> bool:
        return self.written >= HAS_INK_FRACTION

    @property
    def printed(self) -> bool:
        return self.role in (QUESTION, ANSWER)

    @property
    def extra(self) -> bool:
        return self.role in (EXTRA, ADDED_EXTRA)


@dataclass
class Layout:
    anon_id: str
    unit_id: str
    print_id: str
    pages_in: int
    pages: list[ScanPage]
    questions: list[tuple[int, str]]                       # (number, qtag)
    question_flags: dict[str, list[str]] = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)
    #: printed page number -> (role, questions), for placing what the router read
    printed_pages: dict[str, tuple[str, list[int]]] = field(default_factory=dict)

    def flag(self, number: int, text: str) -> None:
        self.question_flags.setdefault(str(number), []).append(text)

    def routable(self) -> list[ScanPage]:
        """The pages the router is shown: every page that is not blank."""
        return [p for p in self.pages if p.any_ink and p.image]

    def write(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def read(cls, path: Path) -> "Layout":
        data = json.loads(path.read_text(encoding="utf-8"))
        data["pages"] = [ScanPage(**p) for p in data["pages"]]
        data["questions"] = [tuple(q) for q in data["questions"]]
        data["printed_pages"] = {k: (v[0], list(v[1])) for k, v in data.get("printed_pages", {}).items()}
        return cls(**data)


def render_page(page, dpi: int):
    """A scanned page as a grayscale pixmap the size of a Letter page at *dpi*.

    Not ``get_pixmap(dpi=...)``: a scan's page box is whatever the scanner
    wrote -- Gradescope's are 2384 x 3371 points for an 8.5-inch sheet -- and
    rendering that at 110 dpi gives a 3600 x 5100 image, 16 times the tokens
    for the router and the grader and a feedback card of megabytes."""
    import pymupdf

    zoom = min(8.5 * dpi / page.rect.width, 11.0 * dpi / page.rect.height)
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY, alpha=False)


def lay_out(anon_pdf: Path, out_dir: Path, page_map: PageMap, templates: list[PageImage],
            *, dpi: int = DEFAULT_DPI, scale: float | None = None) -> Layout:
    """Phase 1 for one scan.  *page_map* and *templates* are the template's
    **without its cover**, as the scan is."""
    import pymupdf

    pages_dir = out_dir / "pages"
    if pages_dir.exists():
        shutil.rmtree(pages_dir)
    pages_dir.mkdir(parents=True)

    doc = pymupdf.open(str(anon_pdf))
    scans = page_images(doc, scan=True)
    if scale is None:                 # not fitted by strip: fit it here
        fit = align_scan(scans, templates)
        alignment, scans = fit.alignment, fit.scans
    else:
        scans = [scaled(s, scale) for s in scans]
        alignment = align(scans, templates)
    # The highest printed number, not a count: the cover is gone but its footer said "1 of N".
    total_printed = max((int(p.printed) for p in page_map.pages if p.printed.isdigit()), default=0)

    layout = Layout(anon_pdf.stem, page_map.unit_id, page_map.print_id, doc.page_count, [],
                    [(q.number, q.qtag) for q in page_map.questions],
                    printed_pages={p.printed: (p.role, list(p.questions)) for p in page_map.pages if p.printed})

    prev_questions: list[int] = []
    prev_role = ""
    for match in alignment.matches:
        template = templates[match.template - 1] if match.template else None
        written = student_ink(scans[match.scan - 1], template, match.shift)
        if match.template is None:
            role = ADDED_EXTRA if prev_role in (EXTRA, ADDED_EXTRA) else ADDED
            questions = [] if role == ADDED_EXTRA else list(prev_questions)
            label = page_label(role, questions, "", total_printed, after_problems=prev_questions)
            layout.pages.append(ScanPage(match.scan, None, role, questions, written, label,
                                         any_ink=has_ink(scans[match.scan - 1].mask)))
            continue
        page = page_map.page(match.template)
        role = page.role
        if role == BACK and prev_role in (EXTRA, ADDED_EXTRA):
            role = EXTRA
        questions = [] if role == EXTRA else list(page.questions)
        if match.moved:
            for n in questions:
                layout.flag(n, f"scan page {match.scan} was out of order; placed by its print")
        if match.recall is not None and match.recall < MATCH_WEAK and not match.moved:
            for n in questions:
                if scans[match.scan - 1].blank:
                    layout.flag(n, f"scan page {match.scan} is blank where printed page {page.printed} "
                                   "should be: is that sheet missing from the scan?")
                else:
                    layout.flag(n, f"scan page {match.scan} matches its template page weakly ({match.recall:.2f})")
        label = page_label(role, questions, page.printed, total_printed)
        layout.pages.append(ScanPage(match.scan, match.template, role, questions, written, label,
                                     any_ink=has_ink(scans[match.scan - 1].mask),
                                     cv_printed=page.printed, cv_recall=match.recall))
        prev_questions, prev_role = questions, role

    for t in alignment.missing:
        page = page_map.page(t)
        if page.role == BACK:
            continue
        for n in page.questions:
            layout.flag(n, f"template page {t} is missing from the scan")
        if page.role == EXTRA:
            layout.flags.append(f"extra page {t} is missing from the scan")

    for p in layout.pages:
        if p.printed or p.inked or p.any_ink:
            p.image = f"s{p.scan}.png"
            render_page(doc[p.scan - 1], dpi).save(pages_dir / p.image)
    doc.close()
    layout.write(out_dir / "layout.json")
    return layout


# ----------------------------------------------------------------- 2. route


@dataclass
class Router:
    """How to route: the model, the call (``route.make_openai_router`` or a
    stand-in), and the problems as the router sees them."""
    model: str
    call: object
    problems_text: str
    problem_numbers: set[int]
    reroute: bool = False
    jobs: int = 4


def route_pages(layout: Layout, out_dir: Path) -> tuple[list[RoutePage], dict[str, bytes]]:
    pages, images = [], {}
    for p in layout.routable():
        data = (out_dir / "pages" / p.image).read_bytes()
        images[p.image] = data
        # Only its place in the scan: the router reads what the page is itself.
        pages.append(RoutePage(p.scan, f"scan page {p.scan}", p.image, sha_of(data)))
    return pages, images


def route_all(work: WorkDir, layouts: list[Layout], router: Router, progress=None) -> dict[str, Routing | Exception]:
    """Phase 2: one call per student, cached; a failure is returned, not raised."""
    def one(layout: Layout) -> tuple[str, Routing | Exception]:
        out_dir = work.split / layout.anon_id
        cache = out_dir / "route.json"
        try:
            pages, images = route_pages(layout, out_dir)
            hit = None if router.reroute else read_cache(cache, router.model, pages, router.problems_text)
            if hit is not None:
                result = hit
            else:
                result = route(pages, images, router.problems_text, router.problem_numbers,
                               model=router.model, call=router.call)
                write_cache(cache, result, pages, router.problems_text)
        except Exception as exc:          # a failed call is reported, and retried next run
            result = exc
        if progress:
            progress(layout, result)
        return layout.anon_id, result

    if router.jobs <= 1:
        return dict(one(l) for l in layouts)
    with ThreadPoolExecutor(max_workers=router.jobs) as pool:
        return dict(pool.map(one, layouts))


# ----------------------------------------------------------------- 3. assemble


def _problems(ns: list[int]) -> str:
    return ", ".join(f"Problem {n}" for n in ns)


def assemble(layout: Layout, out_dir: Path, anon_pdf: Path, routing: Routing | Exception | None = None,
             *, extra: str = EXTRA_FLAG, overrides: list | None = None) -> SplitResult:
    import pymupdf

    for old in list(out_dir.glob("q*.png")) + list(out_dir.glob("extra_p*.png")) + list(out_dir.glob("q*.pdf")):
        old.unlink()

    result = SplitResult(layout.anon_id, layout.unit_id, layout.print_id, layout.pages_in,
                         [SplitQuestion(n, qtag) for n, qtag in layout.questions])
    by_number = {q.number: q for q in result.questions}

    if isinstance(routing, Exception):
        result.flags.append(f"routing failed ({type(routing).__name__}: {routing}); pages placed by "
                            "position only. Run split again to retry.")
        routing = None
    if routing is not None:
        result.routed_by = routing.model

    if routing is None:
        for n, flags in layout.question_flags.items():
            by_number[int(n)].flags.extend(flags)
        result.flags.extend(layout.flags)
        keep, shared, unrouted_extra = _place_by_position(layout, by_number)
        worked = None
    else:
        keep, shared, worked = _place_routed(layout, routing, result, by_number)
        unrouted_extra = []

    image_of = {p.scan: p.image for p in layout.pages}
    written = {p.scan: p.written for p in layout.pages}
    for o in overrides or []:
        if not image_of.get(o.scan_page):
            result.flags.append(f"override on line {o.line}: scan page {o.scan_page} is blank or not in "
                                f"this scan ({layout.pages_in} pages); ignored")
            continue
        for n, pages in keep.items():
            if o.scan_page in pages:
                pages.remove(o.scan_page)
                by_number[n].student_ink -= written[o.scan_page]
        if o.scan_page in unrouted_extra:
            unrouted_extra.remove(o.scan_page)
        result.flags = [f for f in result.flags if not mentions_page(f, o.scan_page)]
        for q in result.questions:
            q.flags = [f for f in q.flags if not mentions_page(f, o.scan_page)]
        for n in o.problems:
            keep[n].append(o.scan_page)
            by_number[n].student_ink += written[o.scan_page]
            by_number[n].notes.append(o.describe())
        if not o.problems:
            result.notes.append(o.describe())
    counts: dict[int, int] = {}
    for pages in keep.values():
        for s in pages:
            counts[s] = counts.get(s, 0) + 1
    shared = {n for n, pages in keep.items() if any(counts[s] > 1 for s in pages)}

    if unrouted_extra:
        result.extra_pages = unrouted_extra
        message = f"writing on the extra pages (scan pages {unrouted_extra}); it may continue this answer"
        for q in result.questions:
            q.flags.append(message + ("; attached" if extra == EXTRA_ATTACH else ""))

    pages_dir = out_dir / "pages"
    result.extra_images = []
    for k, s in enumerate(result.extra_pages, start=1):
        name = f"extra_p{k}.png"
        shutil.copyfile(pages_dir / image_of[s], out_dir / name)
        result.extra_images.append(name)

    doc = pymupdf.open(str(anon_pdf))
    for q in result.questions:
        pages = sorted(keep[q.number])
        if extra == EXTRA_ATTACH:
            pages = pages + [s for s in result.extra_pages if s not in pages]
        q.scan_pages = pages
        q.images = []
        for k, s in enumerate(pages, start=1):
            name = f"q{q.number}_p{k}.png"
            shutil.copyfile(pages_dir / image_of[s], out_dir / name)
            q.images.append(name)
        if pages:
            part = pymupdf.open()
            for s in pages:
                part.insert_pdf(doc, from_page=s - 1, to_page=s - 1)
            q.pdf = f"q{q.number}.pdf"
            part.save(out_dir / q.pdf, garbage=3, deflate=True)
            part.close()
        else:
            q.flags.append("no pages found for this question")
        if q.blank:                       # by ink: deterministic, where the router's "no work" was not
            q.flags.append("nothing written: blank answer")
        if q.number in shared:
            q.grader_note = (f"Some of these pages also have the student's work for other problems. "
                             f"Grade only the work for Problem {q.number} ({q.qtag}).")
        q.student_ink = round(q.student_ink, 5)
        q.status = question_status(q.flags, q.scan_pages)
    doc.close()
    result.write(out_dir / "split.json")
    return result


def _keep(keep, shared, by_number, p: ScanPage, dest: list[int]) -> None:
    if len(dest) > 1:
        shared.update(dest)
    for n in dest:
        if p.scan not in keep[n]:
            keep[n].append(p.scan)
            by_number[n].student_ink += p.written


def _place_by_position(layout: Layout, by_number):
    """Each page where align matched it: no router, or the router failed."""
    keep: dict[int, list[int]] = {n: [] for n in by_number}
    shared: set[int] = set()
    unrouted_extra: list[int] = []
    for p in layout.pages:
        if p.extra:
            if p.inked:
                unrouted_extra.append(p.scan)
            continue
        if not p.printed and not p.inked:
            continue
        if p.role == ADDED and p.inked:
            for n in p.questions:
                by_number[n].flags.append(f"added page (scan page {p.scan}) included, placed by position")
        _keep(keep, shared, by_number, p, list(p.questions))
    return keep, shared, unrouted_extra


def _place_routed(layout: Layout, routing: Routing, result: SplitResult, by_number):
    """Each page where the router says: what it read on the page's footer
    decides which printed page it is, and the handwriting decides which
    problems it goes to.  A printed page always goes to its own problem.
    Where align matched the page strongly to a different printed page, both
    are reported, for the instructor to look at."""
    keep: dict[int, list[int]] = {n: [] for n in by_number}
    shared: set[int] = set()
    worked: set[int] = set()
    seen: dict[str, list[int]] = {}
    front: list[int] = []                 # the problems of the last printed page
    for p in layout.pages:
        r = routing.for_scan(p.scan)
        if r is None and p.printed and not p.any_ink and (p.cv_recall or 0) >= MATCH_WEAK:
            # A printed page with too little ink to show the router (an answer
            # page prints one short line), matched to its template: it is
            # there, unwritten. It goes to its own problem, as every printed
            # page does, so an unanswered problem is blank, not missing.
            seen.setdefault(p.cv_printed, []).append(p.scan)
            _keep(keep, shared, by_number, p, list(p.questions))
            front = list(p.questions)
            continue
        if r is None:
            if p.any_ink and p.image:
                result.flags.append(f"the router gave no answer for scan page {p.scan}; placed by position")
                if p.printed or p.inked:
                    _keep(keep, shared, by_number, p, list(p.questions))
            continue
        if r.identity_visible:
            result.flags.append(f"scan page {p.scan}: a name or ID may be written on it; check it")
        printed = str(r.printed_page) if r.printed_page else ""
        confident = bool(p.cv_printed) and (p.cv_recall or 0) >= MATCH_STRONG
        if confident and p.cv_printed != printed:
            # The print matched one page's own text closely: that beats a
            # reading of the footer, which on real scans was a guess from the
            # pages around it where sheets were missing.
            result.flags.append(f"scan page {p.scan}: the router read it as "
                                f"{'printed page ' + printed if printed else 'an unprinted page'}, but its print "
                                f"matches printed page {p.cv_printed} ({p.cv_recall:.2f}); placed as page "
                                f"{p.cv_printed}")
            printed = p.cv_printed
        info = layout.printed_pages.get(printed) if printed else None
        if printed and info is None:
            result.flags.append(f"scan page {p.scan}: read as printed page {printed}, which this exam does not have")
        if info is not None:
            seen.setdefault(printed, []).append(p.scan)
        targets = r.problems
        worked.update(targets)
        role, questions = info if info is not None else ("", [])
        if role in (QUESTION, ANSWER):
            dest = list(questions) + [m for m in targets if m not in questions]
            for m in dest[len(questions):]:
                by_number[m].flags.append(
                    f"scan page {p.scan} (printed page {printed}, for {_problems(questions)}) has work for "
                    f"this problem: {r.evidence_for(m)}")
                for n in questions:
                    by_number[n].flags.append(f"scan page {p.scan} also has work for Problem {m}")
            front = list(questions)
        elif targets:
            what = "extra page" if role == EXTRA else "a back or added paper"
            dest = targets
            if role == EXTRA or set(targets) != set(front):
                for m in targets:
                    by_number[m].flags.append(f"scan page {p.scan} ({what}) routed here: {r.evidence_for(m)}")
        else:
            if role == EXTRA and p.inked:
                result.flags.append(f"writing on scan page {p.scan} (extra page) belongs to no problem, "
                                    "the router says; not graded")
            continue
        _keep(keep, shared, by_number, p, dest)

    for printed, (role, questions) in layout.printed_pages.items():
        scans = seen.get(printed, [])
        if len(scans) > 1:
            result.flags.append(f"printed page {printed} appears more than once (scan pages {scans})")
        if not scans and role in (QUESTION, ANSWER):
            for n in questions:
                by_number[n].flags.append(f"printed page {printed} was not found in the scan")
        elif not scans and role == EXTRA:
            result.flags.append(f"extra page {printed} was not found in the scan")
    return keep, shared, worked


# ----------------------------------------------------------------- all three


def template_without_cover(template_pdf: str | Path, page_map: PageMap) -> tuple[PageMap, list[PageImage]]:
    images = page_images(str(template_pdf), scan=False)
    cover = set(page_map.cover_pages)
    return page_map.without_cover(), [m for i, m in enumerate(images, start=1) if i not in cover]


def lay_out_all(work: WorkDir, template_pdf: str | Path, page_map: PageMap, *,
                dpi: int = DEFAULT_DPI, only: list[str] | None = None) -> list[Layout]:
    """*only*: anonymous ids (``WorkDir.select`` turns ``--exam`` into them)."""
    pm, masks = template_without_cover(template_pdf, page_map)
    scales = read_scales(work)
    return [lay_out(work.anon / f"{anon_id}.pdf", work.split / anon_id, pm, masks, dpi=dpi,
                    scale=scales.get(anon_id))
            for anon_id in work.anon_ids() if not only or anon_id in only]


def split_one(anon_pdf: Path, out_dir: Path, page_map: PageMap, templates: list[PageImage],
              *, dpi: int = DEFAULT_DPI, extra: str = EXTRA_FLAG) -> SplitResult:
    """One scan, placed by position only (no router)."""
    layout = lay_out(anon_pdf, out_dir, page_map, templates, dpi=dpi)
    return assemble(layout, out_dir, anon_pdf, None, extra=extra)


def split_all(work: WorkDir, template_pdf: str | Path, page_map: PageMap, *,
              dpi: int = DEFAULT_DPI, extra: str = EXTRA_FLAG, only: list[str] | None = None,
              router: Router | None = None, progress=None) -> list[SplitResult]:
    # Read first: a mistake in the file stops the run before anything is paid for.
    overrides = read_overrides(work, {q.number for q in page_map.questions})
    layouts = lay_out_all(work, template_pdf, page_map, dpi=dpi, only=only)
    routings = route_all(work, layouts, router, progress) if router is not None else {}
    return assemble_all(work, layouts, routings, overrides, extra=extra)


def assemble_all(work: WorkDir, layouts: list[Layout], routings: dict, overrides: dict, *,
                 extra: str = EXTRA_FLAG) -> list[SplitResult]:
    """Phase 3 for every exam, then the scan report."""
    results = [assemble(l, work.split / l.anon_id, work.anon / f"{l.anon_id}.pdf", routings.get(l.anon_id),
                        extra=extra, overrides=overrides.get(l.anon_id))
               for l in layouts]
    write_report(work, results)
    return results
