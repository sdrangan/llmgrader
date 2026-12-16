"""Download one student's original scan from the Gradescope exam assignment.

The bulk export prints each submission from a web page, and now and then a
page prints blank that has writing on it in Gradescope (its image had not
loaded).  The fix is that submission's own "Download Original", which is the
scan as uploaded.  This fetches it in the same logged-in browser as
``gsupload``, puts it in the export folder under the export's name for it,
and moves the old file aside; ``strip`` then takes it as it is
(``strip.added_pages``: an original has no added pages).

Every submission page has a fixed address,
``/courses/<c>/assignments/<a>/submissions/<submission id>``, so nothing is
clicked through to reach it.  The exam assignment's id is in the export
folder's name (``assignment_<a>_export``) and the course in the feedback
assignment's URL; either can be given instead.

What this prints and returns carries submission and anonymous ids only.  The
PDF has the student's name on its cover, like every file in the export.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .gsupload import GRADESCOPE, _launch, _wait_for

#: "Download Original" in the action bar at the bottom of a submission's page,
#: a ``button.actionBar--action`` beside "Download Graded Copy" (recorded
#: 2026-12-16).  Found by its text, which survives a change of classes.
DOWNLOAD_ORIGINAL = ':is(a, button):has-text("Download Original")'

_ASSIGNMENT = re.compile(r"/courses/(\d+)/assignments/(\d+)")
_EXPORT_NAME = re.compile(r"assignment_(\d+)_export")


class DownloadError(Exception):
    pass


def parse_assignment_url(url: str) -> tuple[str, str]:
    """``(course, assignment)`` from any Gradescope URL inside an assignment."""
    m = _ASSIGNMENT.search(url or "")
    if not m:
        raise DownloadError(f"not a Gradescope assignment URL: {url!r}; "
                            "expected https://www.gradescope.com/courses/<course>/assignments/<assignment>")
    return m.group(1), m.group(2)


def assignment_url(course: str, assignment: str) -> str:
    return f"{GRADESCOPE.rstrip('/')}/courses/{course}/assignments/{assignment}"


def exam_assignment_url(export_dir: Path, feedback_url: str | None) -> str | None:
    """The exam assignment, from the export folder's name and the course of
    the feedback assignment; None when either is missing."""
    m = _EXPORT_NAME.search(Path(export_dir).name)
    if not m or not feedback_url:
        return None
    course, _ = parse_assignment_url(feedback_url)
    return assignment_url(course, m.group(1))


def submission_url(exam_url: str, submission: str) -> str:
    course, assignment = parse_assignment_url(exam_url)
    return f"{assignment_url(course, assignment)}/submissions/{submission}"


def check_original(pdf: Path) -> list[str]:
    """Why *pdf* is not a usable original scan; empty if it is.  An original
    is a PDF whose every page is a scanned image."""
    import pymupdf

    head = pdf.read_bytes()[:5]
    if head != b"%PDF-":
        return ["not a PDF (the download may be a login or error page)"]
    try:
        with pymupdf.open(str(pdf)) as doc:
            if doc.page_count == 0:
                return ["the PDF has no pages"]
            bare = [i + 1 for i, page in enumerate(doc) if not page.get_images()]
    except Exception as exc:  # noqa: BLE001 -- a broken file is the finding
        return [f"the PDF does not open: {exc}"]
    if bare:
        return [f"page(s) {', '.join(map(str, bare))} are not scanned images: "
                "is this the original, not the printed submission?"]
    return []


def replaced_dir(export_dir: Path) -> Path:
    """Where a replaced export file goes: beside the export, not in it, so a
    later ``strip`` of the whole folder cannot read it."""
    export_dir = Path(export_dir)
    return export_dir.with_name(export_dir.name + "_replaced")


def install_original(export_dir: Path, submission: str, new_pdf: Path) -> Path | None:
    """Put *new_pdf* in the export as ``<submission>.pdf``, moving the file it
    replaces to ``replaced_dir``.  Returns where the old file went, or None."""
    export_dir = Path(export_dir)
    target = export_dir / f"{submission}.pdf"
    moved = None
    if target.exists():
        aside = replaced_dir(export_dir)
        aside.mkdir(parents=True, exist_ok=True)
        moved = aside / f"{submission}_{time.strftime('%Y%m%d-%H%M%S')}.pdf"
        shutil.move(str(target), str(moved))
    shutil.move(str(new_pdf), str(target))
    return moved


@dataclass
class DownloadReport:
    downloaded: list[str] = field(default_factory=list)          # submission ids
    failed: dict[str, str] = field(default_factory=dict)          # submission id -> why
    replaced: dict[str, str] = field(default_factory=dict)        # submission id -> old file's new path


def _fetch(page, url: str, dest: Path, wait_s: int) -> None:
    """Open the submission's page and save its original to *dest*.

    As recorded on 2026-12-16, Download Original is a ``<button>`` that opens
    a new tab on a short-lived S3 link to the upload.  The tab's address is
    fetched with the browser's own session, and the tab closed.  A link
    (``href``) is fetched the same way without a click, and a click that
    downloads is caught as a download, so a change between the three still
    works."""
    _wait_for(page, url, DOWNLOAD_ORIGINAL, wait_s)
    button = page.locator(DOWNLOAD_ORIGINAL).first
    href = button.get_attribute("href")
    if href and not href.startswith(("#", "javascript:")):
        _save(page.context, _join(page.url, href), dest)
        return

    tabs: list = []
    downloads: list = []

    # Plain functions: Playwright cannot take a builtin such as list.append.
    def on_tab(tab):
        tabs.append(tab)

    def on_download(download):
        downloads.append(download)

    page.context.on("page", on_tab)
    page.on("download", on_download)
    try:
        button.click()
        for _ in range(120):                       # up to a minute, waiting in Playwright
            if tabs or downloads:
                break
            page.wait_for_timeout(500)
    finally:
        page.context.remove_listener("page", on_tab)
        page.remove_listener("download", on_download)
    if downloads:
        downloads[0].save_as(str(dest))
        return
    if not tabs:
        raise DownloadError("clicking Download Original neither opened a tab nor downloaded a file")
    tab = tabs[0]
    try:
        tab.wait_for_url(lambda u: u.startswith("http"), timeout=60_000)
        _save(page.context, tab.url, dest)
    finally:
        tab.close()


def _save(context, url: str, dest: Path) -> None:
    response = context.request.get(url)
    if not response.ok:
        raise DownloadError(f"Download Original answered HTTP {response.status}")
    dest.write_bytes(response.body())


def _join(base: str, href: str) -> str:
    from urllib.parse import urljoin

    return urljoin(base, href)


def download_originals(export_dir: Path, exam_url: str, submissions: list[str], *,
                       wait_s: int = 900) -> DownloadReport:
    """Fetch each submission's original into the export folder."""
    from playwright.sync_api import sync_playwright

    export_dir = Path(export_dir)
    # Downloads land outside the export, so a failed one never sits in it.
    staging = Path(tempfile.mkdtemp(prefix="llmgrader_download_"))
    report = DownloadReport()
    try:
        with sync_playwright() as p:
            ctx = _launch(p)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for k, submission in enumerate(submissions, 1):
                tmp = staging / f"{submission}.pdf"
                try:
                    _fetch(page, submission_url(exam_url, submission), tmp, wait_s)
                    problems = check_original(tmp)
                    if problems:
                        raise DownloadError("; ".join(problems))
                    moved = install_original(export_dir, submission, tmp)
                    report.downloaded.append(submission)
                    if moved:
                        report.replaced[submission] = str(moved)
                    print(f"  [{k}/{len(submissions)}] {submission} downloaded", flush=True)
                except Exception as exc:  # noqa: BLE001 -- reported, the rest go on
                    msg = str(exc).splitlines()[0][:400] if str(exc) else type(exc).__name__
                    report.failed[submission] = msg
                    print(f"  [{k}/{len(submissions)}] {submission} FAILED: {msg}", flush=True)
                    tmp.unlink(missing_ok=True)
            ctx.close()
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return report
