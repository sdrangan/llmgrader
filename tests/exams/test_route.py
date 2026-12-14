"""The LLM half of the exam parser, with a stand-in for the model.

The student writes on Problem 1's answer page, Problem 2's answer page and
the extra page.  The stand-in router says the extra page continues Problem 2
(and carries a name), and that Problem 1's answer page also has work for
Problem 2.  No model is called.
"""

from __future__ import annotations

import json
import re

import pytest

from llmgrader.exams.route import Routing, problem_list
from llmgrader.exams.split import Router, split_all
from llmgrader.exams.strip import strip_export
from llmgrader.exams.workdir import WorkDir

MODEL = "gpt-5.6-luna"


#: Ed's scan without its cover: scan page -> printed page (0 for a blank back).
#: Template pages 3,5,7,9,11 are printed pages 2..6.
PRINTED = {1: 2, 3: 3, 5: 4, 7: 5, 9: 6}

#: What the stand-in reads on each scan page: (printed page, work).
READS = {
    1: (2, []),                                                    # P1's statement, nothing written
    3: (3, [{"problem": 1, "parts": ["a"], "evidence": "f'(x) = 2x cos(x^2)"},
            {"problem": 2, "parts": [], "evidence": "u = x, dv = sin x"},
            {"problem": 7, "parts": [], "evidence": "no such problem"}]),
    5: (4, []),
    7: (5, [{"problem": 2, "parts": [], "evidence": "by parts"}]),
    9: (6, [{"problem": 2, "parts": [], "evidence": "P2 cont."}]),
}


class StandIn:
    """Answers like a router would: by scan page, reading the footer itself."""

    def __init__(self, fail: bool = False, reads: dict | None = None):
        self.calls = 0
        self.fail = fail
        self.reads = reads or READS
        self.labels: list[str] = []

    def __call__(self, content):
        self.calls += 1
        if self.fail:
            raise ConnectionError("no network")
        texts = [c["text"] for c in content if c["type"] == "input_text"]
        labels = [re.match(r"Image (\d+): scan page (\d+)\.$", t) for t in texts[1:]]
        self.labels = [f"scan page {m.group(2)}" for m in labels]
        pages = []
        for m in labels:
            k, scan = int(m.group(1)), int(m.group(2))
            printed, work = self.reads.get(scan, (0, []))
            pages.append({"image": k, "printed_page": printed, "work": work,
                          "identity_visible": scan == 9})
        return json.dumps({"pages": pages}), 1000, 100


@pytest.fixture(scope="module")
def ed_export(template, tmp_path_factory):
    from llmgrader.exams.synthetic import SyntheticStudent, build_export

    student = SyntheticStudent("900000009", "Ed Example", "ed@example.edu", "N10000009",
                               write_on=[5, 9, 11])
    return build_export(template, tmp_path_factory.mktemp("ed_export"), students=[student])


def _work(ed_export, template, page_map, tmp_path) -> WorkDir:
    work = WorkDir(tmp_path / "work")
    strip_export(ed_export, template, page_map, work)
    return work


def _router(call, page_map, **kw) -> Router:
    return Router(MODEL, call, "Problem 1: Chain rule\n\nProblem 2: Integration by parts",
                  {q.number for q in page_map.questions}, jobs=1, **kw)


def test_pages_go_where_the_router_says(ed_export, template, page_map, tmp_path) -> None:
    work = _work(ed_export, template, page_map, tmp_path)
    call = StandIn()
    [r] = split_all(work, template, page_map, router=_router(call, page_map))

    assert call.calls == 1
    # Only pages with writing are shown, each labelled with what align found.
    # Every page that is not blank, labelled only by its place in the scan.
    assert call.labels == [f"scan page {s}" for s in PRINTED]
    assert r.routed_by == MODEL
    q1, q2 = r.question(1), r.question(2)
    assert q1.scan_pages == [1, 3]                 # a printed page is never taken away
    assert q2.scan_pages == [3, 5, 7, 9]           # + P1's answer page, + the extra page
    assert r.extra_pages == []
    assert any("scan page 9" in f and "routed here: P2 cont." in f for f in q2.flags)
    assert any("scan page 3" in f and "u = x, dv = sin x" in f for f in q2.flags)
    assert any("also has work for Problem 2" in f for f in q1.flags)
    assert not any("extra pages" in f for f in q1.flags)
    assert "Problem 1" in q1.grader_note and "Problem 2" in q2.grader_note
    assert not any("blank" in f for f in q1.flags + q2.flags)
    assert not any("check it" in f and "name" not in f for f in r.flags)   # router and print agree
    assert any("name or ID" in f for f in r.flags)
    assert (work.split / r.anon_id / "route.json").exists()


def test_a_cached_routing_is_not_paid_for_twice(ed_export, template, page_map, tmp_path) -> None:
    work = _work(ed_export, template, page_map, tmp_path)
    call = StandIn()
    split_all(work, template, page_map, router=_router(call, page_map))
    [again] = split_all(work, template, page_map, router=_router(call, page_map))
    assert call.calls == 1
    assert again.question(2).scan_pages == [3, 5, 7, 9]

    split_all(work, template, page_map, router=_router(call, page_map, reroute=True))
    assert call.calls == 2
    # Another model is another routing.
    other = Router("gpt-6-luna", call, "Problem 1: Chain rule\n\nProblem 2: Integration by parts", {1, 2}, jobs=1)
    split_all(work, template, page_map, router=other)
    assert call.calls == 3


def test_a_failed_call_falls_back_to_position_and_is_retried(ed_export, template, page_map, tmp_path) -> None:
    work = _work(ed_export, template, page_map, tmp_path)
    [r] = split_all(work, template, page_map, router=_router(StandIn(fail=True), page_map))
    assert any("routing failed" in f for f in r.flags)
    assert r.routed_by == ""
    assert r.extra_pages == [9]
    assert [q.scan_pages for q in r.questions] == [[1, 3], [5, 7]]
    assert not (work.split / r.anon_id / "route.json").exists()

    call = StandIn()
    [r] = split_all(work, template, page_map, router=_router(call, page_map))
    assert call.calls == 1 and r.routed_by == MODEL


def test_the_router_never_sees_the_solution_or_the_rubric(page_map) -> None:
    questions = {
        "Chain rule": {"question_text": "<p>Differentiate <b>sin(x^2)</b>.</p>",
                       "parts": [{"part_label": "a", "points": 4}, {"part_label": "b", "points": 6}],
                       "solution": "SENTINEL_SOLUTION", "grading_notes": "SENTINEL_NOTES",
                       "rubrics": {"r": {"display_text": "SENTINEL_RUBRIC"}}, "solution_images": ["SENTINEL_IMG"]},
        "Integration by parts": {"question_text": "Integrate x sin x.", "parts": [{"part_label": "all"}],
                                 "solution": "SENTINEL_SOLUTION"},
    }
    text = problem_list(page_map, questions)
    assert "SENTINEL" not in text
    assert "Problem 1: Chain rule (parts a, b)\nDifferentiate sin(x^2)." in text
    assert "Problem 2: Integration by parts\nIntegrate x sin x." in text


def test_a_shared_page_tells_the_grader_which_problem_to_grade() -> None:
    from llmgrader.exams.grade import SCAN_NOTE, GradeTask

    task = GradeTask("x1", 2, "Integration by parts", [], MODEL, note="Grade only Problem 2.")
    assert task.student_text == SCAN_NOTE + "\nGrade only Problem 2."
    assert GradeTask("x1", 1, "Chain rule", [], MODEL).student_text == SCAN_NOTE


def test_a_confident_print_match_beats_the_routers_reading(ed_export, template, page_map, tmp_path) -> None:
    """The router reads scan page 7 as printed page 3 (P1's answer page),
    where align matched it to printed page 5 at ~1.0: align wins."""
    work = _work(ed_export, template, page_map, tmp_path)
    reads = dict(READS)
    reads[7] = (3, [{"problem": 1, "parts": ["b"], "evidence": "chain rule again"}])
    reads[3] = (3, [{"problem": 1, "parts": ["a"], "evidence": "f'(x)"}])
    reads[9] = (6, [])
    [r] = split_all(work, template, page_map, router=_router(StandIn(reads=reads), page_map))
    q1, q2 = r.question(1), r.question(2)
    # Scan page 7's print matches printed page 5 strongly: that wins, and the
    # disagreement is reported.  Its handwriting still goes where the router says.
    assert any("scan page 7" in f and "matches printed page 5" in f and "placed as page 5" in f
               for f in r.flags)
    assert q2.scan_pages == [5, 7]
    assert 7 in q1.scan_pages
    assert not any("not found in the scan" in f for f in q2.flags)
    assert any("scan page 9 (extra page) belongs to no problem" in f for f in r.flags)


def test_a_blank_answer_page_is_blank_not_missing(tmp_path) -> None:
    """A real final's answer pages print one short line, too little ink for
    the page to count as not blank. An unwritten one is matched to its
    template but never shown to the router, so it must still count as found:
    the answer is blank, not missing a page."""
    from conftest import PAGES, draw_template
    from conftest import UNIT
    from llmgrader.exams.overrides import BLANK
    from llmgrader.exams.pagemap import page_map_for_unit
    from llmgrader.exams.synthetic import SyntheticStudent, build_export

    pages = [list(p) for p in PAGES]
    pages[2], pages[4] = ["Problem 1"], ["Problem 2"]   # the answer pages: one short line
    template = draw_template(tmp_path / "sparse_exam_duplex.pdf", pages)
    page_map = page_map_for_unit(UNIT, template, print_id="exam", duplex_input=True)
    student = SyntheticStudent("900000010", "Flo Example", "flo@example.edu", "N10000010",
                               write_on=[5])          # Problem 1's answer page only
    export = build_export(template, tmp_path / "export", students=[student])
    work = WorkDir(tmp_path / "work")
    strip_export(export, template, page_map, work)

    reads = {1: (2, []), 3: (3, [{"problem": 1, "parts": ["a"], "evidence": "f'(x)"}]),
             5: (4, []), 7: (5, []), 9: (6, [])}
    call = StandIn(reads=reads)
    [r] = split_all(work, template, page_map, router=_router(call, page_map))

    assert "scan page 7" not in call.labels            # P2's answer page: no ink, not routed
    q2 = r.question(2)
    assert q2.scan_pages == [5, 7]                     # its statement and its blank answer page
    assert not any("not found" in f for f in q2.flags + r.flags), q2.flags
    assert q2.status == BLANK
    assert r.question(1).status != BLANK
