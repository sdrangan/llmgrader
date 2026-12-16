"""Downloading one student's original scan (no browser, no Gradescope)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from llmgrader.exams import gsdownload as D
from llmgrader.exams.workdir import WorkDir

pymupdf = pytest.importorskip("pymupdf")

EXAM_URL = "https://www.gradescope.com/courses/1382380/assignments/8546206"
FEEDBACK_URL = "https://www.gradescope.com/courses/1382380/assignments/9225907"


def _original(template, tmp_path, submission="900000001") -> Path:
    """Ada's scan as "Download Original" gives it: no pages added around it."""
    from llmgrader.exams.synthetic import SyntheticStudent, build_export

    raw = SyntheticStudent(submission, "Ada Example", "ada@example.edu", "N10000001",
                           write_on=[5], added_pages=(0, 0))
    out = build_export(template, tmp_path / "raw", students=[raw])
    return out / f"{submission}.pdf"


def _work(export, template, page_map, unit, tmp_path):
    """A stripped work folder over a copy of the export, as the CLI leaves it."""
    from llmgrader.scripts.llmgrader_exam import main

    exp = tmp_path / "assignment_8546206_export"
    shutil.copytree(export, exp)
    work = tmp_path / "work"
    assert main(["strip", "--export", str(exp), "--unit", str(unit), "--template", str(template),
                 "--work", str(work), "--print-id", "exam"]) == 0
    return exp, WorkDir(work)


# ------------------------------------------------------------------ urls


def test_assignment_urls() -> None:
    assert D.parse_assignment_url(EXAM_URL + "/submissions/456438619") == ("1382380", "8546206")
    assert D.submission_url(EXAM_URL + "/", "456438619") == EXAM_URL + "/submissions/456438619"
    with pytest.raises(D.DownloadError):
        D.parse_assignment_url("https://www.gradescope.com/courses/1382380")


def test_the_exam_assignment_comes_from_the_export_name_and_the_feedback_course() -> None:
    assert D.exam_assignment_url(Path("x/assignment_8546206_export"), FEEDBACK_URL) == EXAM_URL
    assert D.exam_assignment_url(Path("x/final_export"), FEEDBACK_URL) is None
    assert D.exam_assignment_url(Path("x/assignment_8546206_export"), None) is None


# ------------------------------------------------------------------ the file


def test_an_original_is_a_pdf_of_scanned_pages(export, template, tmp_path) -> None:
    assert D.check_original(_original(template, tmp_path)) == []
    printed = D.check_original(export / "900000001.pdf")       # the bulk export's, pages added
    assert printed and "not scanned images" in printed[0]
    page = tmp_path / "login.pdf"
    page.write_bytes(b"<!DOCTYPE html><html>Log in</html>")
    assert "not a PDF" in D.check_original(page)[0]


def test_installing_moves_the_old_file_beside_the_export(tmp_path) -> None:
    exp = tmp_path / "assignment_1_export"
    exp.mkdir()
    (exp / "123.pdf").write_bytes(b"old")
    new = tmp_path / "new.pdf"
    new.write_bytes(b"new")
    moved = D.install_original(exp, "123", new)
    assert (exp / "123.pdf").read_bytes() == b"new"
    assert moved.parent == tmp_path / "assignment_1_export_replaced"
    assert moved.read_bytes() == b"old" and moved.name.startswith("123_")
    assert sorted(p.name for p in exp.iterdir()) == ["123.pdf"]


# ------------------------------------------------------------------ the page


class _Response:
    ok, status = True, 200

    def __init__(self, body):
        self._body = body

    def body(self):
        return self._body


class _Tab:
    def __init__(self, url):
        self.url, self.closed = url, False

    def wait_for_url(self, test, timeout=None):
        assert test(self.url)

    def close(self):
        self.closed = True


class _Page:
    """Just enough of a Playwright page for _fetch: a submission page whose
    Download Original is a link (*href*), or a button that opens a tab on
    *tab_url*, as Gradescope's does."""

    def __init__(self, body, href=None, tab_url=None):
        self.url = ""
        self.gets = []
        self.tabs = []
        page = self

        class _Req:
            def get(self, url):
                page.gets.append(url)
                return _Response(body)

        class _Ctx:
            request = _Req()
            listeners = []

            def on(self, event, fn):
                self.listeners.append(fn)

            def remove_listener(self, event, fn):
                self.listeners.remove(fn)

        class _Loc:
            first = None

            def get_attribute(self, name):
                return href

            def click(self):
                tab = _Tab(tab_url)
                page.tabs.append(tab)
                for fn in list(page.context.listeners):
                    fn(tab)

        self.context = _Ctx()
        self._loc = _Loc()
        self._loc.first = self._loc

    def goto(self, url):
        self.url = url

    def query_selector(self, selector):
        return object() if selector == D.DOWNLOAD_ORIGINAL else None

    def locator(self, selector):
        return self._loc

    def on(self, event, fn):
        pass

    def remove_listener(self, event, fn):
        pass

    def wait_for_timeout(self, ms):
        pass


SUBMISSION = D.submission_url("https://www.gradescope.com/courses/1/assignments/2", "3")


def test_the_tab_download_original_opens_is_fetched_with_the_browsers_session(tmp_path) -> None:
    s3 = "https://bucket.s3-us-west-2.amazonaws.com/uploads/pdf_attachment/file/7/output.pdf?sig=x"
    page = _Page(b"%PDF-1.7 ...", tab_url=s3)
    dest = tmp_path / "3.pdf"
    D._fetch(page, SUBMISSION, dest, 5)
    assert page.gets == [s3]
    assert dest.read_bytes() == b"%PDF-1.7 ..."
    assert page.tabs[0].closed and not page.context.listeners


def test_a_link_is_fetched_without_a_click(tmp_path) -> None:
    page = _Page(b"%PDF-1.7 ...", href="/courses/1/assignments/2/submissions/3/original")
    dest = tmp_path / "3.pdf"
    D._fetch(page, SUBMISSION, dest, 5)
    assert page.gets == ["https://www.gradescope.com/courses/1/assignments/2/submissions/3/original"]
    assert not page.tabs and dest.read_bytes() == b"%PDF-1.7 ..."


# ------------------------------------------------------------------ the command


def test_download_dry_run_names_the_pages_and_keeps_the_feedback_url(
        export, template, page_map, unit, tmp_path, capsys) -> None:
    from llmgrader.scripts.llmgrader_exam import main

    exp, work = _work(export, template, page_map, unit, tmp_path)
    (work.root / "gradescope.json").write_text(json.dumps({"assignment_url": FEEDBACK_URL}))
    ada = next(e for e in work.read_roster() if e.name == "Ada Example")
    capsys.readouterr()
    # The export is the one strip recorded, and the exam's URL comes from its name.
    assert main(["download", "--work", str(work.root), "--exam", ada.anon_id, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert f"{EXAM_URL}/submissions/900000001" in out
    assert "Ada" not in out and "Example" not in out
    saved = json.loads((work.root / "gradescope.json").read_text())
    assert saved == {"assignment_url": FEEDBACK_URL, "exam_assignment_url": EXAM_URL}


def test_download_without_any_url_asks_for_one(export, template, page_map, unit, tmp_path, capsys) -> None:
    from llmgrader.scripts.llmgrader_exam import main

    exp, work = _work(export, template, page_map, unit, tmp_path)
    renamed = exp.with_name("final_export")
    exp.rename(renamed)
    assert main(["download", "--work", str(work.root), "--export", str(renamed),
                 "--exam", "900000001", "--dry-run"]) == 1
    assert "Give --assignment" in capsys.readouterr().out


def test_a_downloaded_original_replaces_the_export_file_and_is_stripped(
        export, template, page_map, unit, tmp_path, monkeypatch, capsys) -> None:
    from llmgrader.scripts.llmgrader_exam import main

    exp, work = _work(export, template, page_map, unit, tmp_path)
    ada = next(e for e in work.read_roster() if e.name == "Ada Example")
    pages_before = pymupdf.open(work.anon / f"{ada.anon_id}.pdf").page_count
    original = _original(template, tmp_path)

    def fake_download(export_dir, url, submissions, **kw):
        assert url == EXAM_URL and submissions == ["900000001"]
        report = D.DownloadReport(downloaded=submissions)
        tmp = tmp_path / "staged.pdf"
        shutil.copy(original, tmp)
        report.replaced["900000001"] = str(D.install_original(export_dir, "900000001", tmp))
        return report

    monkeypatch.setattr(D, "download_originals", fake_download)
    capsys.readouterr()
    assert main(["download", "--work", str(work.root), "--exam", ada.anon_id,
                 "--assignment", EXAM_URL]) == 0
    out = capsys.readouterr().out
    assert f"strip 900000001: {ada.anon_id}, {pages_before} pages (0 + 0 dropped)" in out
    assert f"--exam {ada.anon_id} --reroute" in out
    assert "Ada" not in out and "Example" not in out
    assert not list(exp.glob("*_*.pdf")), "the old file stays out of the export"
    assert len(list((tmp_path / "assignment_8546206_export_replaced").glob("900000001_*.pdf"))) == 1
    # The student keeps their anonymous id, and only their scan was touched.
    assert next(e for e in work.read_roster() if e.name == "Ada Example").anon_id == ada.anon_id
