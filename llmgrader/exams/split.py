"""The LLM exam parser: one anonymous scan into one set of pages per question.

Deterministic despite the name.  For each ``anon/<id>.pdf`` it aligns the
pages to the template without its cover (``align``), routes every page to a
question, and writes ``split/<id>/``:

- ``q<n>.pdf`` -- the question's pages, as scanned;
- ``q<n>_p<k>.png`` -- the same pages as grayscale images, for the grader and
  for the feedback card;
- ``extra_p<k>.png`` -- the extra pages, if anything is written on them;
- ``split.json`` -- which scanned page went where, and every flag.

**Routing.**  A page matched to a template page goes to that page's
question(s); its back goes with it.  A page the student added goes with the
page before it, and is flagged.  A back, or an added page, with nothing
written on it is left out: it would cost tokens and tell the grader nothing.
A printed page is always kept, even blank: a blank answer is an answer.

**Extra pages.**  "Continued on the last page" cannot be routed by position.
By default writing there is flagged on every question for the instructor;
``extra="attach"`` also attaches those pages to every question for the grader.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .align import HAS_INK_FRACTION, MATCH_WEAK, PageImage, align, has_ink, page_images, student_ink
from .pagemap import ANSWER, BACK, EXTRA, QUESTION, PageMap
from .workdir import WorkDir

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

    def question(self, number: int) -> SplitQuestion:
        return next(q for q in self.questions if q.number == number)

    def write(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def read(cls, path: Path) -> "SplitResult":
        data = json.loads(path.read_text(encoding="utf-8"))
        data["questions"] = [SplitQuestion(**q) for q in data["questions"]]
        return cls(**data)


def split_one(anon_pdf: Path, out_dir: Path, page_map: PageMap, templates: list[PageImage],
              *, dpi: int = DEFAULT_DPI, extra: str = EXTRA_FLAG) -> SplitResult:
    """Split one anonymous scan.  *page_map* and *templates* are the
    template's **without its cover**, as the scan is."""
    import pymupdf

    out_dir.mkdir(parents=True, exist_ok=True)
    for old in list(out_dir.glob("*.png")) + list(out_dir.glob("*.pdf")):
        old.unlink()

    doc = pymupdf.open(str(anon_pdf))
    scans = page_images(doc, scan=True)
    alignment = align(scans, templates)

    result = SplitResult(anon_pdf.stem, page_map.unit_id, page_map.print_id, doc.page_count,
                         [SplitQuestion(q.number, q.qtag) for q in page_map.questions])
    by_number = {q.number: q for q in result.questions}

    # -- route every scanned page
    routed: list[tuple[int, list[int], str]] = []   # (scan page, question numbers, role)
    prev_questions: list[int] = []
    prev_role = ""
    prev_template = 0
    for match in alignment.matches:
        if match.template is None:
            questions, role = prev_questions, ("added-extra" if prev_role in (EXTRA, "added-extra") else "added")
            where = f"after template page {prev_template}" if prev_template else "before the first page"
            if has_ink(scans[match.scan - 1].mask):
                if role == "added-extra":
                    result.flags.append(f"added page (scan page {match.scan}) among the extra pages")
                for n in questions:
                    by_number[n].flags.append(f"added page (scan page {match.scan}, {where}) included")
            routed.append((match.scan, questions, role))
            continue
        page = page_map.page(match.template)
        role = page.role
        if role == BACK and prev_role in (EXTRA, "added-extra"):
            role = EXTRA
        questions = list(page.questions)
        if match.moved:
            for n in questions:
                by_number[n].flags.append(f"scan page {match.scan} was out of order; placed by its print")
        if match.recall is not None and match.recall < MATCH_WEAK and not match.moved:
            for n in questions:
                by_number[n].flags.append(
                    f"scan page {match.scan} matches its template page weakly ({match.recall:.2f})")
        routed.append((match.scan, questions, role))
        prev_questions, prev_role, prev_template = questions, role, match.template

    for t in alignment.missing:
        page = page_map.page(t)
        if page.role == BACK:
            continue
        for n in page.questions:
            by_number[n].flags.append(f"template page {t} is missing from the scan")
        if page.role == EXTRA:
            result.flags.append(f"extra page {t} is missing from the scan")

    # -- what to keep, and how much the student wrote
    match_of = {m.scan: m for m in alignment.matches}
    keep: dict[int, list[int]] = {n: [] for n in by_number}
    for scan, questions, role in routed:
        match = match_of[scan]
        template = templates[match.template - 1] if match.template else None
        written = student_ink(scans[scan - 1], template, match.shift)
        if role in (EXTRA, "added-extra"):
            if written >= HAS_INK_FRACTION:
                result.extra_pages.append(scan)
            continue
        printed = role in (QUESTION, ANSWER)
        if not printed and written < HAS_INK_FRACTION:
            continue
        for n in questions:
            keep[n].append(scan)
            by_number[n].student_ink += written

    if result.extra_pages:
        message = f"writing on the extra pages (scan pages {result.extra_pages}); it may continue this answer"
        for q in result.questions:
            q.flags.append(message + ("; attached" if extra == EXTRA_ATTACH else ""))

    # -- write the pages
    def render(scan: int, name: str) -> str:
        pix = doc[scan - 1].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
        pix.save(out_dir / name)
        return name

    result.extra_images = [render(s, f"extra_p{k}.png") for k, s in enumerate(result.extra_pages, start=1)]
    for q in result.questions:
        pages = keep[q.number]
        if extra == EXTRA_ATTACH:
            pages = pages + [s for s in result.extra_pages if s not in pages]
        q.scan_pages = pages
        q.images = [render(s, f"q{q.number}_p{k}.png") for k, s in enumerate(pages, start=1)]
        if pages:
            part = pymupdf.open()
            for s in pages:
                part.insert_pdf(doc, from_page=s - 1, to_page=s - 1)
            q.pdf = f"q{q.number}.pdf"
            part.save(out_dir / q.pdf, garbage=3, deflate=True)
            part.close()
        else:
            q.flags.append("no pages found for this question")
        if q.blank:
            q.flags.append("nothing written: blank answer")
        q.student_ink = round(q.student_ink, 5)

    doc.close()
    result.write(out_dir / "split.json")
    return result


def template_without_cover(template_pdf: str | Path, page_map: PageMap) -> tuple[PageMap, list[PageImage]]:
    images = page_images(str(template_pdf), scan=False)
    cover = set(page_map.cover_pages)
    return page_map.without_cover(), [m for i, m in enumerate(images, start=1) if i not in cover]


def split_all(work: WorkDir, template_pdf: str | Path, page_map: PageMap, *,
              dpi: int = DEFAULT_DPI, extra: str = EXTRA_FLAG,
              only: list[str] | None = None) -> list[SplitResult]:
    pm, masks = template_without_cover(template_pdf, page_map)
    results = []
    for anon_id in work.anon_ids():
        if only and anon_id not in only:
            continue
        results.append(split_one(work.anon / f"{anon_id}.pdf", work.split / anon_id, pm, masks,
                                 dpi=dpi, extra=extra))
    return results
