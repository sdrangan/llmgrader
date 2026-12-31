"""Solution slides, and slides and questions that name each other:
``plans/html_materials.md``, sections 5 and 6 (phase 3b).

The fixture deck has a question slide and its solution.  Here it also gets a
concept slide about two questions, one of them a past exam's that only the MCP
has, and a question slide nobody has filled in yet.
"""

from __future__ import annotations

import json
import threading
import time

import pytest

import llmgrader.coursemcp.code as code_module
from llmgrader.coursemcp.catalog import catalog_problems
from llmgrader.coursemcp.content import EXAMPLE_SLIDE_NOTE, QUESTION_SLIDE_NOTE, TUTOR_INSTRUCTION
from llmgrader.coursemcp.html_deck import html_text
from llmgrader.coursemcp.questions import CourseQuestions
from test_course_code import blocking_git, commit_all, error_text, git, payload, within
from test_course_mcp import CONFIG_XML, UNIT_XML, build_app
from test_html_deck import (
    CODE,
    DECK_PATH,
    MANIFEST,
    SITE,
    UNIT,
    catalog_of,
    deck_html,
    fixture_text,
    slides_of,
    tool,
    tree,
)

QTAG = "Two-path resolution"
STATIC = "A reflection travels 6 m farther"          # on the filled slide
PACKAGE = "SENTINEL-PACKAGE-TEXT"                     # in the unit XML only
LINK_URL = "http://localhost/c/alpha/q/multipath"

EXTRA = """
<section id="about-two" data-kind="concept" data-question="multipath/q2 past-midterm/fading-margin">
<h1>Two things to ask</h1><p>Concept text.</p></section>
<section id="unfilled-question" data-kind="question"><h1>Question: next</h1>
<div data-question="multipath/q2"></div>
<div data-question-link="multipath/q2"></div></section>
<section id="draft-question" data-kind="question"><h1>Question: draft</h1>
<div data-question="multipath/not-written-yet"></div></section>
"""
EXAM = """<unit id="x" title="Past midterm" version="1.0"><question qtag="Fading margin">
<question_text><![CDATA[<p>Exam text</p>]]></question_text><solution>S</solution>
<parts><part><part_label>all</part_label><points>1</points></part></parts></question></unit>"""


def deck_with(extra: str) -> str:
    text = fixture_text()
    return text.replace("</section>\n\n</div></div>", f"</section>\n{extra}\n</div></div>")


def make_client(tmp_path, patch, *, policy="open"):
    repo = tree(tmp_path, {DECK_PATH: deck_with(EXTRA)})
    git("init", "-q", "-b", "main", cwd=repo)
    git("config", "uploadpack.allowFilter", "true", cwd=repo)
    commit_all(repo, "deck")
    patch.setenv("LLMGRADER_MCP_CODE", "1")
    patch.setattr(code_module, "remote_url", lambda config: repo.as_uri())
    patch.setattr("llmgrader.coursemcp.server.FIRST_FETCH_WAIT_S", 60)
    with pytest.MonkeyPatch.context() as course:
        course.setattr("test_course_mcp.CONFIG_XML",
                       CONFIG_XML.replace("<unit>", "<unit>\n      <id>multipath</id>"))
        course.setattr("test_course_mcp.UNIT_XML", UNIT_XML.replace('qtag="q1"', f'qtag="{QTAG}"')
                       .replace("Question one", PACKAGE)
                       .replace("<p>Question two</p>", "<p>Second &lt;question&gt; \\(x^2\\)</p>"))
        app = build_app(tmp_path, patch, enabled=True)
    root = tmp_path / "storage" / "courses" / "alpha" / "soln_pkg" / "mcp_materials"
    (root / "units").mkdir(parents=True)
    (root / "units" / "exam.xml").write_text(EXAM, encoding="utf-8")
    kinds = [{**MANIFEST["kinds"][0], "policy": policy}, MANIFEST["kinds"][1]]
    (root / "manifest.json").write_text(json.dumps({
        **MANIFEST, "kinds": kinds,
        "units": [{"name": "Past midterm", "section": "Exams", "file": "units/exam.xml"}]}),
        encoding="utf-8")
    return app.test_client()


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        yield make_client(tmp_path_factory.mktemp("deck_questions"), patch)


def read(client, slide_id):
    return payload(tool(client, "read_material", id="multipath", slide_id=slide_id))


# ---------------------------------------------------------------------------
# Solution slides
# ---------------------------------------------------------------------------


def test_a_solution_on_an_open_slide_is_an_ordinary_slide(client) -> None:
    for slide_id in ("two-path-solution", "many-paths", "two-path-question", "about-two"):
        assert "instruction" not in read(client, slide_id)
    # Nor is the same solution held back when it comes from the portal.
    assert "instruction" not in payload(tool(client, "get_solution", unit="Alpha Unit", qtag=QTAG))
    assert payload(tool(client, "get_solution", unit="Alpha Unit", qtag="q2"))["instruction"] == TUTOR_INSTRUCTION


def test_the_solution_slides_of_a_tutor_deck_are_held_back(tmp_path, monkeypatch) -> None:
    client = make_client(tmp_path, monkeypatch, policy="tutor")
    assert read(client, "two-path-solution")["instruction"] == TUTOR_INSTRUCTION
    assert read(client, "two-path-question")["note"].startswith(QUESTION_SLIDE_NOTE)
    assert payload(tool(client, "get_solution", unit="Alpha Unit", qtag=QTAG))["instruction"] == TUTOR_INSTRUCTION
    item = payload(tool(client, "get_material", id="multipath"))
    [line] = [x for x in item["parts"][0]["outline"] if x["slide_id"] == "two-path-solution"]
    assert "excerpt" not in line and item["instruction"] == TUTOR_INSTRUCTION


def test_the_outline_names_questions_and_solutions(client) -> None:
    item = payload(tool(client, "get_material", id="multipath"))
    outline = {line["slide_id"]: line for line in item["parts"][0]["outline"]}
    solution = outline["two-path-solution"]
    assert solution.pop("excerpt")
    assert solution == {"page": 5, "title": "Solution: two paths", "slide_id": "two-path-solution", "kind": "solution"}
    assert outline["two-path-question"]["kind"] == "question"
    assert outline["two-path-question"]["excerpt"] and "kind" not in outline["many-paths"]
    assert "instruction" not in item


def test_a_search_hit_on_an_open_solution_is_not_marked(client) -> None:
    result = payload(tool(client, "search_materials", query="quarter of a wavelength"))
    assert "two-path-solution" in [h.get("slide_id") for h in result["hits"]]
    assert not any("policy" in h for h in result["hits"]) and "instruction" not in result


def test_a_solution_in_a_private_deck_stays_unreadable(tmp_path, monkeypatch) -> None:
    client = make_client(tmp_path, monkeypatch, policy="private")
    assert "not made it available" in error_text(
        tool(client, "read_material", id="multipath", slide_id="two-path-solution"))
    # Nor does a question lead to it.
    assert "slides" not in payload(tool(client, "get_question", unit="Alpha Unit", qtag=QTAG))


def test_a_solution_with_no_heading_does_not_show_its_answer_as_a_title() -> None:
    [slide] = slides_of("<section id='a' data-kind='solution'><p>50 MHz</p></section>")
    assert (slide["title"], slide["text"]) == ("Solution", "50 MHz")


def test_a_stack_marked_as_a_solution_covers_its_slides() -> None:
    slides = slides_of("<section data-kind='solution'><section id='a'>x</section>"
                       "<section id='b' data-kind='concept'>y</section></section>")
    assert [s["kind"] for s in slides] == ["solution", "concept"]


# ---------------------------------------------------------------------------
# From a slide to its questions
# ---------------------------------------------------------------------------


def test_a_question_slide_says_so_and_names_the_solution(client) -> None:
    slide = read(client, "two-path-question")
    assert slide["note"] == (EXAMPLE_SLIDE_NOTE
                             + " The worked solution is on page 5 (two-path-solution).")
    assert slide["questions"] == [{"unit": "Alpha Unit", "qtag": QTAG,
                                   "portal_url": f"{LINK_URL}/two-path-resolution"}]
    # The link opens that question on the portal.
    page = client.get(slide["questions"][0]["portal_url"].removeprefix("http://localhost"))
    assert page.status_code == 200 and QTAG in page.get_data(as_text=True)
    assert read(client, "unfilled-question")["note"] == QUESTION_SLIDE_NOTE
    assert "note" not in read(client, "two-path-solution")


def test_a_concept_slide_may_be_about_several_questions(client) -> None:
    slide = read(client, "about-two")
    assert slide["questions"] == [
        {"unit": "Alpha Unit", "qtag": "q2", "portal_url": f"{LINK_URL}/q2"},
        {"unit": "Past midterm", "qtag": "Fading margin"}]      # the portal has no such page
    assert slide["text"] == "Concept text." and "note" not in slide


def test_question_text_is_the_slides_own_or_the_packages(client) -> None:
    filled = read(client, "two-path-question")
    assert filled["text"].count(STATIC) == 1 and PACKAGE not in json.dumps(filled)
    assert read(client, "unfilled-question")["text"] == "Second <question> \\(x^2\\)"
    hits = payload(tool(client, "search_materials", query="second question"))["hits"]
    assert "unfilled-question" in [h.get("slide_id") for h in hits]


@pytest.mark.parametrize("inside, text", [
    ("", "PKG"), ("  <!-- fill me -->\n", "PKG"), ("By hand", "By hand"),
    ("<img src='q.png' alt='A room'>", "A room")])
def test_an_element_with_anything_in_it_is_left_as_it_is(tmp_path, inside, text) -> None:
    root = tree(tmp_path, {DECK_PATH: deck_html(
        f"<section id='a'><h1>H</h1><div data-question='multipath/q'>{inside}</div></section>",
        "multipath")})
    questions = CourseQuestions({UNIT: {"q": {"question_text": "<p>PKG</p>"}}}, {UNIT: "multipath"})
    catalog = catalog_of(root, questions=questions)
    [page] = catalog.deck_pages[DECK_PATH]
    assert page["text"] == text and page["questions"] == [(UNIT, "q")]


def test_a_question_reads_as_a_slide_does() -> None:
    assert html_text("<p>One</p><ol type='a'><li>x<li>y</ol><!-- no -->") == "One\na. x\nb. y"


# ---------------------------------------------------------------------------
# A reference that matches nothing
# ---------------------------------------------------------------------------


def test_an_unmatched_reference_is_reported_and_left_out(client, tmp_path) -> None:
    slide = read(client, "draft-question")
    assert "questions" not in slide and "note" in slide
    questions = CourseQuestions({UNIT: {QTAG: {}, "q2": {}}}, {UNIT: "multipath"})
    catalog = catalog_of(tree(tmp_path, {DECK_PATH: deck_with(EXTRA)}), questions=questions)
    assert catalog.report == [
        f"Deck {DECK_PATH}: slide about-two: past-midterm/fading-margin: "
        "This course has no unit \u201cpast-midterm\u201d.",
        f"Deck {DECK_PATH}: slide draft-question: multipath/not-written-yet: "
        f"{UNIT} has no question \u201cnot-written-yet\u201d."]
    assert catalog_problems(catalog) == []


def test_a_question_slide_finds_its_solution_with_no_such_question(tmp_path) -> None:
    catalog = catalog_of(tree(tmp_path), questions=CourseQuestions({UNIT: {}}, {UNIT: "multipath"}))
    [part] = catalog.items["multipath"].parts
    question = catalog.deck_pages[DECK_PATH][3]
    assert [p["slide_id"] for _, _, p in catalog.solution_slides(part, question)] == [
        "two-path-solution"]


def test_the_package_build_reports_it_once_and_succeeds(tmp_path) -> None:
    from llmgrader.scripts.llmgrader_mcp_build import check_materials
    from llmgrader.coursemcp.materials import build_materials, read_code, read_materials, read_units

    tree(tmp_path, {DECK_PATH: deck_with(EXTRA)})
    (tmp_path / "unit.xml").write_text(
        UNIT_XML.format(unit_title="U").replace('qtag="q1"', f'qtag="{QTAG}"'), encoding="utf-8")
    (tmp_path / "exam.xml").write_text(EXAM, encoding="utf-8")
    (tmp_path / "llmgrader_config.xml").write_text(
        CONFIG_XML.replace("<unit>", "<unit><id>multipath</id>").format(
            course_id="c", name="C", unit_title="U"), encoding="utf-8")
    config = tmp_path / "llmgrader_mcp_config.xml"
    config.write_text(
        "<llmgrader_mcp><roots><root id='pub' path='wireless'/><root id='here' path='.'/></roots>"
        "<units><unit root='here' name='Past midterm'>exam.xml</unit></units>"
        f"<code repo='{CODE['repo']}' branch='main' root='pub'/>"
        "<materials><kind id='slides' description='S'/>"
        "<items kind='slides' source='mirror' path='units/*'/></materials></llmgrader_mcp>",
        encoding="utf-8")
    spec = read_materials(config)
    code = read_code(config, spec=spec)
    build_materials(spec, tmp_path / "pkg", units=read_units(config), code=code.config,
                    log=lambda *_: None)
    lines = []
    check_materials(config, {}, spec, code, tmp_path / "pkg", log=lines.append)     # no error
    assert sum("multipath/not-written-yet" in line for line in lines) == 1, lines
    assert not any("fading-margin" in line for line in lines)       # the exam has it


# ---------------------------------------------------------------------------
# From a question to its slides
# ---------------------------------------------------------------------------


def test_get_question_gives_its_slides_and_its_address(client) -> None:
    tool(client, "list_materials")          # the copy of the repo is there
    question = payload(tool(client, "get_question", unit="Alpha Unit", qtag=QTAG))
    assert question["portal_url"] == f"{LINK_URL}/two-path-resolution"
    assert question["slides"] == [
        {"id": "multipath", "path": DECK_PATH, "page": page, "slide_id": slide_id, "kind": kind,
         "title": title, "view_url": f"{SITE}/{DECK_PATH}#/{slide_id}"}
        for page, slide_id, kind, title in [
            (4, "two-path-question", "question", "Question: can you separate the paths?"),
            (5, "two-path-solution", "solution", "Solution: two paths")]]
    exam = payload(tool(client, "get_question", unit="Past midterm", qtag="Fading margin"))
    assert "portal_url" not in exam and [s["slide_id"] for s in exam["slides"]] == ["about-two"]


def test_get_question_never_waits_for_git(tmp_path, monkeypatch) -> None:
    client = make_client(tmp_path, monkeypatch)
    release = threading.Event()
    blocking_git(monkeypatch, release, [])
    try:
        started = time.monotonic()
        question = payload(within(10, lambda: tool(client, "get_question", unit="Alpha Unit",
                                                   qtag=QTAG)))
        # FIRST_FETCH_WAIT_S is 60 here, so waiting at all would show.
        assert time.monotonic() - started < 5
        assert "slides" not in question and question["portal_url"]
    finally:
        release.set()


def test_with_no_mirror_a_question_still_has_its_address(tmp_path, monkeypatch) -> None:
    client = build_app(tmp_path, monkeypatch, enabled=True).test_client()
    question = payload(tool(client, "get_question", unit="Alpha Unit", qtag="q1"))
    assert question["portal_url"] == "http://localhost/c/alpha/q/alpha-unit/q1"
    assert "slides" not in question
