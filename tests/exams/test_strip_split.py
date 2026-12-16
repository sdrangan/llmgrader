"""The cover stripper and the LLM exam parser, on synthetic scans."""

from __future__ import annotations

import shutil

import pytest

from llmgrader.exams.split import EXTRA_ATTACH, SplitResult, split_all
from llmgrader.exams.strip import added_pages, strip_export
from llmgrader.exams.workdir import WorkDir

pymupdf = pytest.importorskip("pymupdf")


def by_name(work: WorkDir) -> dict[str, str]:
    return {e.name: e.anon_id for e in work.read_roster()}


def test_every_scan_is_anonymized_and_the_roster_comes_from_the_metadata(stripped) -> None:
    work, results = stripped
    assert all(r.ok for r in results), [r.problems for r in results]
    roster = work.read_roster()
    assert sorted(e.name for e in roster) == ["Ada Example", "Ben Example", "Cy Example", "Di Example"]
    assert {e.sid for e in roster} == {"N10000001", "N10000002", "N10000003", "N10000004"}
    # 14 scanned pages, less the cover sheet's two; Gradescope's two pages are not scans.
    pages = {r.submission: r.pages_out for r in results}
    assert pages == {"900000001": 10, "900000002": 10, "900000003": 12, "900000004": 10}


def test_the_anonymous_files_carry_no_identity(stripped) -> None:
    work, _ = stripped
    for anon_id in work.anon_ids():
        assert anon_id.startswith("x")
        with pymupdf.open(work.anon / f"{anon_id}.pdf") as doc:
            assert not any(v for v in doc.metadata.values() if v and v != "PDF 1.7")
    names = ("Ada", "Ben", "Cy", "Di", "N1000")
    for path in work.root.rglob("*"):
        if path.is_file() and "private" not in path.parts:
            assert not any(n in path.name for n in names)


def test_rerunning_keeps_every_anonymous_id(stripped, export, template, page_map) -> None:
    work, _ = stripped
    before = by_name(work)
    strip_export(export, template, page_map, work)
    assert by_name(work) == before


def test_a_scan_without_its_cover_is_refused(export, template, page_map, tmp_path) -> None:
    bad = tmp_path / "export"
    bad.mkdir()
    shutil.copy(export / "submission_metadata.yml", bad)
    with pymupdf.open(export / "900000001.pdf") as doc:
        doc.delete_pages([1, 2])                    # the cover sheet, after Gradescope's summary page
        doc.save(bad / "900000001.pdf")
    work = WorkDir(tmp_path / "work")
    [result] = strip_export(bad, template, page_map, work)
    assert result.anon_id is None and "cover not found" in result.problems[0]
    assert not list(work.anon.glob("*.pdf"))


def test_gradescopes_added_pages_are_found_in_each_pdf(export, template, tmp_path) -> None:
    """The bulk export wraps each scan in a summary page and an empty last
    page; a submission downloaded on its own has neither."""
    from llmgrader.exams.synthetic import SyntheticStudent, build_export

    with pymupdf.open(export / "900000001.pdf") as doc:
        assert added_pages(doc) == (1, 1)
        assert "Ada Example" in doc[0].get_text()           # the summary page names the student
    raw = SyntheticStudent("900000001", "Ada Example", "ada@example.edu", "N10000001", added_pages=(0, 0))
    exp = build_export(template, tmp_path / "raw", students=[raw])
    with pymupdf.open(exp / "900000001.pdf") as doc:
        assert added_pages(doc) == (0, 0)
    assert added_pages(pymupdf.open()) == (0, 0)


def test_a_submission_downloaded_on_its_own_replaces_its_export_file(
        stripped, export, template, page_map, tmp_path) -> None:
    """A page missing from the bulk export is fixed by downloading that one
    submission: it has no added pages, and must lose none of its own."""
    from llmgrader.exams.synthetic import SyntheticStudent, build_export

    work, results = stripped
    before = {r.submission: r for r in results}["900000001"]
    mixed = tmp_path / "export"
    shutil.copytree(export, mixed)
    raw = SyntheticStudent("900000001", "Ada Example", "ada@example.edu", "N10000001", added_pages=(0, 0))
    build_export(template, tmp_path / "raw", students=[raw])
    shutil.copy(tmp_path / "raw" / "900000001.pdf", mixed / "900000001.pdf")

    redo = WorkDir(tmp_path / "work")
    shutil.copytree(work.root, redo.root)
    results = {r.submission: r for r in strip_export(mixed, template, page_map, redo)}
    assert results["900000001"].added == (0, 0)
    assert results["900000002"].added == (1, 1)
    assert results["900000001"].pages_out == before.pages_out
    assert results["900000001"].anon_id == before.anon_id
    # The old fixed default, one page off each end, took the cover's front
    # with the first page and refused the scan.
    [cut] = strip_export(mixed, template, page_map, WorkDir(tmp_path / "cut"),
                         scanner_lead=1, scanner_trail=1, exams=["900000001"])
    assert cut.anon_id is None and "cover not found" in cut.problems[0]


def test_each_question_gets_its_printed_pages(split) -> None:
    work, results, ids = split
    ada = results[ids["Ada Example"]]
    assert [q.scan_pages for q in ada.questions] == [[1, 3], [5, 7]]
    assert [q.images for q in ada.questions] == [["q1_p1.png", "q1_p2.png"], ["q2_p1.png", "q2_p2.png"]]
    for q in ada.questions:
        assert (work.split / ada.anon_id / q.pdf).exists()
    assert SplitResult.read(work.split / ada.anon_id / "split.json").questions[1].scan_pages == [5, 7]


def test_a_blank_answer_is_flagged(split) -> None:
    _, results, ids = split
    ada = results[ids["Ada Example"]]
    assert not ada.question(1).blank
    assert ada.question(2).blank
    assert "nothing written: blank answer" in ada.question(2).flags


def test_writing_on_a_back_goes_with_its_page(split) -> None:
    _, results, ids = split
    ben = results[ids["Ben Example"]]
    assert ben.question(1).scan_pages == [1, 2, 3]
    assert not ben.question(1).flags


def test_an_added_sheet_goes_with_the_page_before_it(split) -> None:
    _, results, ids = split
    cy = results[ids["Cy Example"]]
    assert cy.question(1).scan_pages == [1, 3, 5, 6]
    assert sum("added page" in f for f in cy.question(1).flags) == 2
    assert cy.question(2).scan_pages == [7, 9]


def test_a_skewed_shifted_scan_splits_cleanly(split) -> None:
    _, results, ids = split
    di = results[ids["Di Example"]]
    assert [q.scan_pages for q in di.questions] == [[1, 3], [5, 7]]
    assert not any(q.flags for q in di.questions)


def test_writing_on_the_extra_page_is_flagged_and_can_be_attached(export, template, page_map, tmp_path) -> None:
    from llmgrader.exams.synthetic import SyntheticStudent, build_export

    student = SyntheticStudent("900000009", "Ed Example", "ed@example.edu", "N10000009",
                               write_on=[5, 9, 11])
    exp = build_export(template, tmp_path / "export", students=[student])
    work = WorkDir(tmp_path / "work")
    strip_export(exp, template, page_map, work)
    [flagged] = split_all(work, template, page_map)
    assert flagged.extra_pages == [9]
    assert flagged.extra_images == ["extra_p1.png"]
    assert all(any("extra pages" in f for f in q.flags) for q in flagged.questions)
    assert all(9 not in q.scan_pages for q in flagged.questions)

    [attached] = split_all(work, template, page_map, extra=EXTRA_ATTACH)
    assert all(9 in q.scan_pages for q in attached.questions)


def test_a_shrunk_skewed_a4_scan_still_splits(template, page_map, tmp_path) -> None:
    """What a real final's scans looked like: printed at 92% to fit, scanned
    onto A4-shaped pages, some sheets 5-6 degrees off."""
    from llmgrader.exams.synthetic import SyntheticStudent, build_export

    student = SyntheticStudent("900000010", "Fay Example", "fay@example.edu", "N10000010",
                               print_scale=0.92, a4=True, rotation_deg=5.5, shift_px=(6, -4))
    exp = build_export(template, tmp_path / "export", students=[student], answer_pages=[5, 9])
    work = WorkDir(tmp_path / "work")
    [stripped] = strip_export(exp, template, page_map, work)
    assert stripped.ok, stripped.problems
    assert 1.12 <= stripped.scale <= 1.18      # 1/0.92 for the print, x 11.69/11 for A4
    [r] = split_all(work, template, page_map)
    assert [q.scan_pages for q in r.questions] == [[1, 3], [5, 7]]
    assert not any(q.flags for q in r.questions)
