"""--exam selection, the scan report and the instructor's overrides.  No model."""

from __future__ import annotations

import csv

import pytest

from llmgrader.exams.overrides import OverrideError, parse_problems, read_overrides
from llmgrader.exams.split import split_all
from llmgrader.exams.strip import strip_export
from llmgrader.exams.workdir import ExamSelectError, WorkDir


@pytest.fixture(scope="module")
def two_exams(template, page_map, tmp_path_factory):
    """Ed writes on both answer pages and the extra page; Gil leaves P2 blank
    and has no extra page in his scan."""
    from llmgrader.exams.synthetic import SyntheticStudent, build_export

    students = [
        SyntheticStudent("456438124", "Ed Example", "ed@example.edu", "N1", write_on=[5, 9, 11]),
        SyntheticStudent("456438568", "Gil Example", "gil@example.edu", "N2", write_on=[5]),
    ]
    return build_export(template, tmp_path_factory.mktemp("two"), students=students)


def _work(two_exams, template, page_map, tmp_path, exams=None) -> WorkDir:
    work = WorkDir(tmp_path / "work")
    strip_export(two_exams, template, page_map, work, exams=exams)
    return work


def test_exam_selects_by_file_name_or_anonymous_id(two_exams, template, page_map, tmp_path) -> None:
    work = _work(two_exams, template, page_map, tmp_path)
    index = work.read_index()
    by_sub = {sub: anon for anon, sub in index.items()}
    assert sorted(index.values()) == ["456438124", "456438568"]
    assert work.select(None) == work.select(["all"]) == sorted(index)
    assert work.select(["124"]) == [by_sub["456438124"]]
    assert work.select(["124", "568"]) == sorted(index)
    assert work.select([by_sub["456438568"][:5]]) == [by_sub["456438568"]]
    with pytest.raises(ExamSelectError, match="999"):
        work.select(["124", "999"])
    # The index names no one.
    text = work.index_path.read_text(encoding="utf-8")
    assert "Example" not in text and "@" not in text


def test_strip_takes_only_the_named_exams(two_exams, template, page_map, tmp_path) -> None:
    work = _work(two_exams, template, page_map, tmp_path, exams=["568"])
    assert list(work.read_index().values()) == ["456438568"]


def test_split_writes_the_scan_report(two_exams, template, page_map, tmp_path) -> None:
    work = _work(two_exams, template, page_map, tmp_path)
    by_sub = {sub: anon for anon, sub in work.read_index().items()}
    ed, gil = by_sub["456438124"], by_sub["456438568"]
    split_all(work, template, page_map, only=[gil])
    rows = list(csv.DictReader(work.report_path.open(encoding="utf-8")))
    assert {r["exam"] for r in rows} == {gil}
    status = {r["problem"]: r["status"] for r in rows}
    assert status == {"exam": "ok", "1": "ok", "2": "blank"}
    assert all(r["submission"] == "456438568" for r in rows)

    # Splitting Ed keeps Gil's rows.  Ed's extra-page writing is flagged on
    # every problem (no router here), so both are "check".
    split_all(work, template, page_map, only=[ed])
    rows = list(csv.DictReader(work.report_path.open(encoding="utf-8")))
    assert {r["exam"] for r in rows} == {ed, gil}
    ed_status = {r["problem"]: r["status"] for r in rows if r["exam"] == ed}
    assert ed_status["1"] == ed_status["2"] == "check"


def test_an_override_moves_a_page_and_clears_its_flags(two_exams, template, page_map, tmp_path) -> None:
    work = _work(two_exams, template, page_map, tmp_path)
    work.overrides_path.write_text(
        "exam,scan_page,problems,note\n"
        "# a comment line\n"
        "124,9,P2,continues 2\n"          # the extra page -> Problem 2
        "124,3,1 2,P1 page has P2 work\n", encoding="utf-8")
    [r] = split_all(work, template, page_map, only=work.select(["124"]))
    q1, q2 = r.question(1), r.question(2)
    assert q1.scan_pages == [1, 3]
    assert q2.scan_pages == [3, 5, 7, 9]
    assert r.extra_pages == []
    assert not any("extra pages" in f for f in q1.flags + q2.flags)
    assert q1.status == "ok" and q2.status == "ok"
    assert any("scan page 9 -> Problem 2 by override" in n and "continues 2" in n for n in q2.notes)
    assert "Grade only the work for Problem 2" in q2.grader_note       # page 3 is shared


def test_an_override_can_leave_a_page_out(two_exams, template, page_map, tmp_path) -> None:
    work = _work(two_exams, template, page_map, tmp_path)
    work.overrides_path.write_text("exam,scan_page,problems,note\n124,9,none,scratch\n", encoding="utf-8")
    [r] = split_all(work, template, page_map, only=work.select(["124"]))
    assert all(9 not in q.scan_pages for q in r.questions)
    assert not any("extra pages" in f for q in r.questions for f in q.flags)
    assert any("scan page 9 -> no problem" in n for n in r.notes)


def test_a_bad_override_file_is_refused_with_every_line(two_exams, template, page_map, tmp_path) -> None:
    work = _work(two_exams, template, page_map, tmp_path)
    work.overrides_path.write_text(
        "exam,scan_page,problems,note\n"
        "999,3,1,\n"            # no such exam
        "4564,3,1,\n"           # names both exams
        "124,three,1,\n"
        "124,3,7,\n", encoding="utf-8")
    with pytest.raises(OverrideError) as exc:
        read_overrides(work, {1, 2})
    text = str(exc.value)
    for line in ("line 2", "line 3", "line 4", "line 5"):
        assert line in text


def test_problem_lists() -> None:
    assert parse_problems("2 3", {1, 2, 3}) == [2, 3]
    assert parse_problems("P2,p3", {1, 2, 3}) == [2, 3]
    assert parse_problems("none", {1, 2}) == []
    with pytest.raises(OverrideError):
        parse_problems("4", {1, 2, 3})


def test_a_missing_page_is_told_to_the_grader() -> None:
    from llmgrader.exams.grade import INCOMPLETE_NOTE, SCAN_NOTE, GradeTask

    task = GradeTask("x1", 2, "Integration by parts", [], "gpt-5.6-luna", scan_status="missing")
    assert task.student_text == SCAN_NOTE + "\n" + INCOMPLETE_NOTE
    assert INCOMPLETE_NOTE not in GradeTask("x1", 2, "q", [], "m", scan_status="check").student_text
