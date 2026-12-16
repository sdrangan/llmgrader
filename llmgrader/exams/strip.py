"""The cover stripper: anonymous scans, and the private map back to students.

Reads the Gradescope exam assignment's export -- one ``<submission>.pdf`` per
student and ``submission_metadata.yml`` -- and writes, for each student:

- ``anon/<id>.pdf``: the scan with the pages Gradescope added (``added_pages``)
  and the exam's cover sheet removed, so no name is on it;
- a row of ``private/roster_map.csv``: the anonymous id, the submission, and
  the student's name, SID and email, **taken from the metadata**.  The cover
  page is never read.

**The cover is found, not assumed.**  The scan is aligned to the template and
every page up to the last one matching the cover sheet is dropped.  If no page
matches the cover's front well, the student is refused and reported, and no
anonymous PDF is written: a scan whose cover cannot be found may still have a
name on its first page.

Anonymous ids are random, and re-running reuses the id already recorded for a
submission, so later steps' files stay valid.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from pathlib import Path

from .align import MATCH_WEAK, align_scan, has_ink, page_images
from .pagemap import PageMap
from .workdir import RosterEntry, WorkDir, matches_file, read_scales, write_scales

class StripError(Exception):
    pass


def added_pages(doc) -> tuple[int, int]:
    """The pages Gradescope added around a scan: ``(front, back)``.

    The bulk export prints each submission from a web page, which puts a
    summary page in front (the student's name and the score) and an empty page
    at the back; a submission downloaded on its own is the bare scan.  Every
    page of a scan is an image and neither added page carries one, so the
    pages at each end with no image are the added ones.  A PDF with no image
    at all has nothing to tell apart: ``(0, 0)``."""
    has_image = [bool(page.get_images()) for page in doc]
    if not any(has_image):
        return 0, 0
    front = has_image.index(True)
    back = has_image[::-1].index(True)
    return front, back


@dataclass
class StripResult:
    submission: str
    anon_id: str | None
    pages_in: int
    pages_out: int = 0
    added: tuple[int, int] = (0, 0)                     # pages dropped before alignment: front, back
    scale: float = 1.0                                  # the scan's size against the template
    problems: list[str] = field(default_factory=list)   # not anonymized
    warnings: list[str] = field(default_factory=list)   # anonymized, but look

    @property
    def ok(self) -> bool:
        return self.anon_id is not None and not self.problems


def read_metadata(export_dir: Path) -> dict[str, list[dict]]:
    """``{pdf file name: [{name, sid, email}, ...]}`` from the export's metadata."""
    import yaml

    path = export_dir / "submission_metadata.yml"
    if not path.exists():
        raise StripError(f"{path} not found: is this a Gradescope export?")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = {}
    for file_name, entry in data.items():
        entry = entry or {}
        submitters = entry.get(":submitters") or entry.get("submitters") or []
        out[str(file_name)] = [
            {key: str(s.get(f":{key}") or s.get(key) or "") for key in ("name", "sid", "email")}
            for s in submitters
        ]
    return out


def _new_id(taken: set[str]) -> str:
    while True:
        candidate = "x" + secrets.token_hex(3)
        if candidate not in taken:
            return candidate


def strip_export(
    export_dir: str | Path,
    template_pdf: str | Path,
    page_map: PageMap,
    work: WorkDir,
    *,
    scanner_lead: int | None = None,
    scanner_trail: int | None = None,
    exams: list[str] | None = None,
) -> list[StripResult]:
    """Anonymize the export's scans.  *scanner_lead* / *scanner_trail* are the
    pages to drop at each end before alignment; None, the default, finds them
    in each PDF (``added_pages``), so an export and a submission downloaded
    on its own can sit in the same folder."""
    import pymupdf

    export_dir = Path(export_dir)
    metadata = read_metadata(export_dir)
    pdfs = sorted(export_dir.glob("*.pdf"))
    if not pdfs:
        raise StripError(f"{export_dir}: no PDFs")
    pdfs = [p for p in pdfs if matches_file(p.name, exams)]
    if not pdfs:
        raise StripError(f"--exam {' '.join(exams or [])}: no PDF in {export_dir} has that in its name")

    roster = {e.submission: e for e in work.read_roster()}
    scales = read_scales(work)
    taken = {e.anon_id for e in roster.values()}
    template_images = page_images(str(template_pdf), scan=False)
    cover = page_map.cover_pages
    if not cover:
        raise StripError("the page map has no cover page, so there is nothing to strip")
    cover_front = cover[0]

    work.anon.mkdir(parents=True, exist_ok=True)
    results = []
    for pdf in pdfs:
        submitters = metadata.get(pdf.name)
        with pymupdf.open(str(pdf)) as doc:
            result = StripResult(pdf.stem, None, doc.page_count)
            results.append(result)
            if not submitters:
                result.problems.append("no submitter in submission_metadata.yml")
                continue
            if len(submitters) > 1:
                result.warnings.append(f"{len(submitters)} submitters; using the first")

            found_lead, found_trail = added_pages(doc)
            lead = found_lead if scanner_lead is None else scanner_lead
            trail = found_trail if scanner_trail is None else scanner_trail
            result.added = (lead, trail)
            last = doc.page_count - trail
            if last - lead < 1:
                result.problems.append("no pages left after the pages Gradescope added")
                continue
            body = list(range(lead, last))                    # 0-based doc pages
            all_images = page_images(doc, scan=True)
            fit = align_scan([all_images[i] for i in body], template_images)
            alignment, scan_images = fit.alignment, fit.scans     # indexed like body
            result.scale = fit.scale

            front = [m for m in alignment.matches if m.template == cover_front]
            if not front or front[0].recall is None or front[0].recall < MATCH_WEAK:
                got = "no page" if not front else f"a page at {front[0].recall or 0:.2f}"
                result.problems.append(
                    f"cover not found ({got} matched it); not anonymized. Check the scan, "
                    f"or --scanner-lead / --scanner-trail."
                )
                continue
            last_cover_scan = max(m.scan for m in alignment.matches if m.template in cover)
            keep = body[last_cover_scan:]                     # after the cover sheet
            for m in alignment.matches:
                if m.template in cover[1:] and has_ink(scan_images[m.scan - 1].mask):
                    result.warnings.append(
                        "writing on the back of the cover was dropped with it; check the scan"
                    )
            if last_cover_scan > len(cover):
                result.warnings.append(
                    f"{last_cover_scan - len(cover)} page(s) before or inside the cover sheet "
                    "were dropped with it"
                )

            entry = roster.get(pdf.stem)
            if entry is None:
                anon_id = _new_id(taken)
                taken.add(anon_id)
                s = submitters[0]
                entry = RosterEntry(anon_id, pdf.stem, s["name"], s["sid"], s["email"])
                roster[pdf.stem] = entry
            result.anon_id = entry.anon_id

            out = pymupdf.open()
            for i in keep:
                out.insert_pdf(doc, from_page=i, to_page=i)
            out.set_metadata({})
            out.save(work.anon / f"{entry.anon_id}.pdf", garbage=3, deflate=True)
            out.close()
            result.pages_out = len(keep)
            scales[entry.anon_id] = fit.scale

    work.write_roster(list(roster.values()))
    work.write_index({e.anon_id: e.submission for e in roster.values()})
    write_scales(work, scales)
    return results
