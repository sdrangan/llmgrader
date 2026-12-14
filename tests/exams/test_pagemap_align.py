"""The page map, and matching scanned pages to template pages."""

from __future__ import annotations

import pytest

from llmgrader.exams.align import align, page_images
from llmgrader.exams.pagemap import ANSWER, BACK, COVER, EXTRA, QUESTION, PageMap, page_map_for_unit

pymupdf = pytest.importorskip("pymupdf")


def test_the_page_map_places_every_page(page_map) -> None:
    roles = [p.role for p in page_map.pages]
    assert roles == [COVER, BACK, QUESTION, BACK, ANSWER, BACK, QUESTION, BACK, ANSWER, BACK, EXTRA, BACK]
    assert [(q.number, q.qtag, q.points, q.pages) for q in page_map.questions] == [
        (1, "Chain rule", 10.0, [3, 4, 5, 6]),
        (2, "Integration by parts", 10.0, [7, 8, 9, 10]),
    ]
    assert page_map.cover_pages == [1, 2]
    assert page_map.extra_pages == [11, 12]
    assert page_map.printed_label(1) == "pages 2-3"


def test_the_one_sided_pdf_gives_the_same_map(template, page_map, unit) -> None:
    one_sided = template.with_name(template.stem + "_onesided.pdf")
    other = page_map_for_unit(unit, one_sided, print_id="exam", duplex_input=False)
    assert other.to_json() == page_map.to_json()


def test_the_map_round_trips_and_drops_its_cover(page_map, tmp_path) -> None:
    path = tmp_path / "map.json"
    page_map.write(path)
    assert PageMap.read(path).to_json() == page_map.to_json()

    bare = page_map.without_cover()
    assert bare.page_count == 10
    assert bare.cover_pages == []
    assert bare.question(1).pages == [1, 2, 3, 4]
    assert bare.page(1).printed == "2"


def _scan(export, submission: str):
    masks = page_images(str(export / f"{submission}.pdf"), scan=True)
    return masks[1:-1]                              # the scanner's own first and last page


def test_a_clean_scan_matches_page_for_page(template, export) -> None:
    a = align(_scan(export, "900000001"), page_images(str(template), scan=False))
    assert [m.template for m in a.matches] == list(range(1, 13))
    assert not a.missing and not a.weak()


def test_an_added_sheet_is_found_where_it_was_put(template, export) -> None:
    a = align(_scan(export, "900000003"), page_images(str(template), scan=False))
    assert [m.scan for m in a.matches if m.added] == [7, 8]
    assert not a.missing


def test_a_missing_sheet_is_reported(template, export) -> None:
    masks = _scan(export, "900000001")
    del masks[4:6]                                  # Problem 1's answer page and its back
    a = align(masks, page_images(str(template), scan=False))
    assert a.missing == [5, 6]


def test_sheets_scanned_out_of_order_are_placed_by_their_print(template, export) -> None:
    masks = _scan(export, "900000001")
    masks[2:4], masks[6:8] = masks[6:8], masks[2:4]   # Problem 1 and Problem 2 swapped
    a = align(masks, page_images(str(template), scan=False))
    moved = {m.scan: m.template for m in a.matches if m.moved}
    assert moved[3] == 7 and moved[7] == 3
    assert moved[4] == 8 and moved[8] == 4
