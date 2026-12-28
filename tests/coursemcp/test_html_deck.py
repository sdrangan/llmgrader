"""Lectures written as HTML pages, read from the mirror: ``plans/html_materials.md``.

``tests/fixtures/html_deck`` is a small public course repo: one deck of five
slides, its figure, and a demo.  The parser and the catalog are tested on
their own; the tools run through the WSGI mount over one real clone of it,
shared by the module because cloning is what costs time.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

import pytest

import llmgrader.coursemcp.code as code_module
from llmgrader.coursemcp import html_deck
from llmgrader.coursemcp.catalog import build_catalog, catalog_problems
from llmgrader.coursemcp.code import CodeConfig, build_snapshot, validate_snapshot
from llmgrader.coursemcp.html_deck import read_deck
from llmgrader.coursemcp.materials import UnitResolver, load_materials
from test_course_code import commit_all, error_text, git, payload
from test_course_mcp import CONFIG_XML, HEADERS, build_app, call_tool

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "html_deck"
DECK_PATH = "units/multipath/index.html"
UNIT = "Unit 3:  Multipath and Fading"
SLIDE_IDS = ["many-paths", "bandwidth-taps", "fading-live", "two-path-question",
             "two-path-solution"]
SITE = "https://example.github.io/wireless"

CODE = {"repo": "https://github.com/test/wireless", "branch": "main",
        "includes": [{"path": "units", "format": "text"}, {"path": "demos", "format": "text"},
                     {"path": "docs/demos", "format": "page"}],
        "excludes": [], "site": None, "overrides": None}
MANIFEST = {
    "version": 2,
    "kinds": [{"id": "slides", "description": "Lecture slides", "policy": "open"},
              {"id": "demo", "description": "Demos", "policy": "open"}],
    "material_units": [], "items": [], "mirror_items": [], "refinements": [], "decks": [],
    "units": [], "unit_types": [], "code": CODE,
    "patterns": [{"kind": "slides", "path": "units/*", "docs": None, "units": []},
                 {"kind": "demo", "path": "demos/*", "docs": "docs/demos/*", "units": []}],
}


def fixture_text() -> str:
    return (FIXTURE / DECK_PATH).read_text(encoding="utf-8")


def deck_html(body: str, unit: str = "") -> str:
    head = f"<meta name='llmgrader:unit' content='{unit}'>" if unit else ""
    return (f"<html><head><title>T</title>{head}</head><body><div class='reveal'>"
            f"<div class='slides'>{body}</div></div></body></html>")


def slides_of(body: str) -> list[dict]:
    return read_deck("x.html", deck_html(body)).slides


def text_of(body: str) -> str:
    return slides_of(f"<section id='s'><h1>H</h1>{body}</section>")[0]["text"]


# ---------------------------------------------------------------------------
# Reading a deck
# ---------------------------------------------------------------------------


def test_the_fixture_reads_as_five_slides() -> None:
    deck = read_deck(DECK_PATH, fixture_text())
    assert deck.title == "Multipath, bandwidth and fading"
    assert deck.description.startswith("Why bandwidth decides")
    assert deck.unit == "multipath"
    assert [s["slide_id"] for s in deck.slides] == SLIDE_IDS
    assert [s["n"] for s in deck.slides] == [1, 2, 3, 4, 5]
    assert [s["kind"] for s in deck.slides] == ["concept", "concept", "figure", "question",
                                                "solution"]
    assert deck.problems == []
    first, _, fading, question, solution = deck.slides
    assert first["title"] == "The receiver hears many copies of one signal"
    assert first["title"] not in first["text"]
    assert r"\[ r(t)=\sum_{\ell} g_\ell\, e^{-j2\pi f_c\tau_\ell}\, u(t-\tau_\ell) \]" in first["text"]
    assert first["notes"].startswith("Until now the channel was one gain")
    assert "Until now" not in first["text"]
    assert fading["figure"] == "fig-fading.html?scene=room&bw=20"
    assert "draggable receiver" in fading["description"]
    assert fading["links"] == ["../../docs/demos/two-paths/"]
    # Parts are lettered as the class refers to them, and the markers are gone.
    assert question["text"].splitlines()[2:] == [
        "a. Find the delay difference, in ns.",
        r"b. Find the bandwidth \(B\) that separates the paths.",
        "c. At 20 MHz, how far does the receiver move from a peak to a null?"]
    assert "llmgrader:" not in question["text"]
    assert question["questions"] == solution["questions"] == ["multipath/two-path-resolution"]


@pytest.mark.parametrize("text", [
    "<html><body><p>An exported notebook</p></body></html>",
    "<div class='slides'><section>No reveal around it</section></div>",
    "<div class='reveal'><div class='slides'></div></div>",
])
def test_another_page_is_not_a_deck(text) -> None:
    assert read_deck("x.html", text) is None


def test_text_keeps_lists_tables_code_and_alt_text() -> None:
    assert text_of("<ol start='3'><li>c<ul><li>x</li></ul></li><li><p>d</p></li></ol>") == (
        "3. c\n  - x\n4. d")
    assert text_of("<ol style='list-style-type: lower-roman'><li>one</li><li>two</li></ol>") == (
        "i. one\nii. two")
    assert text_of("<table><tr><th>a</th><th>b</th></tr><tr><td><p>1</p></td><td>2</td></tr>"
                   "</table>") == "a | b\n1 | 2"
    assert text_of("<pre><code>def f():\n    return 1\n</code></pre>after") == (
        "def f():\n    return 1\nafter")
    assert text_of("<p>See <img src='x.png' alt='a coax'> here</p>") == "See a coax here"
    assert text_of("<p>1 &lt; 2 &amp; 10<sup>-3</sup></p>") == "1 < 2 & 10^{-3}"


def test_what_a_reader_does_not_see_is_left_out() -> None:
    assert text_of("<p>kept</p><script>var a = '<p>x</p>'</script><style>p{}</style>"
                   "<svg><text>x</text></svg><button>x</button><i aria-hidden='true'>x</i>"
                   "<!-- x --><p hidden>x</p>") == "kept"


def test_unclosed_items_and_cells_still_read() -> None:
    assert text_of("<ol type=a><li>one<li>two</ol><p>after") == "a. one\nb. two\nafter"
    assert text_of("<table><tr><td>1<td>2<tr><td>3<td>4</table>") == "1 | 2\n3 | 4"


def test_notes_may_be_an_attribute() -> None:
    [slide] = slides_of("<section id='a' data-notes='Say this.'><h1>H</h1></section>")
    assert slide["notes"] == "Say this."


def test_vertical_and_hidden_slides_are_numbered_as_shown() -> None:
    slides = slides_of(
        "<section id='a'>a</section>"
        "<section id='h' data-visibility='hidden'>h</section>"
        "<section><section id='b1'>b1</section><section id='b2'>b2</section>"
        "<section data-visibility='hidden' id='b3'>b3</section></section>"
        "<section data-visibility='hidden'><section id='c'>c</section></section>"
        "<section id='d'>d</section>")
    assert [(s["n"], s["slide_id"], s["position"]) for s in slides] == [
        (1, "a", "0"), (2, "b1", "1"), (3, "b2", "1/1"), (4, "d", "2")]


def test_duplicate_missing_and_run_time_slides_are_reported() -> None:
    deck = read_deck("x.html", deck_html(
        "<section id='a'>1</section><section id='a'>2</section><section>3</section>"
        "<section id='m' data-markdown='notes.md'></section><section id='z'>5</section>"))
    assert len(deck.slides) == 5 and deck.slides[4]["text"] == "5"
    report = "\n".join(deck.problems)
    assert "slide 2 (a) has the same id as slide 1" in report
    assert "slide 3 has no id" in report
    assert "slide 4 (m) is made at run time" in report
    assert deck.find("a")["text"] == "1"


def test_an_unclosed_tag_is_reported_and_the_deck_still_read() -> None:
    deck = read_deck("x.html", deck_html("<section id='a'><div>one</section>"
                                         "<section id='b'>two</section>"))
    assert [s["text"] for s in deck.slides] == ["one", "two"]
    assert deck.problems == ["<div> is not closed before </section>"]


def test_a_query_string_is_not_read_as_an_entity() -> None:
    """A browser leaves "&deg=" alone in an attribute; free-space has one."""
    [slide] = slides_of("<section id='a' data-figure='fig.html?set=8&deg=0'>"
                        "<a href='f.html?a=1&copy=2&amp;b=3'>x</a></section>")
    assert slide["figure"] == "fig.html?set=8&deg=0"
    assert slide["links"] == ["f.html?a=1&copy=2&b=3"]


# ---------------------------------------------------------------------------
# The snapshot and the catalog
# ---------------------------------------------------------------------------


def tree(tmp_path: Path, files: dict | None = None) -> Path:
    root = tmp_path / "wireless"
    shutil.copytree(FIXTURE, root)
    for path, text in (files or {}).items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    return root


def snapshot_of(root: Path):
    return build_snapshot(root, CodeConfig.from_dict(CODE), "c0ffee")


def catalog_of(root: Path, *, names=(UNIT,), ids=None, questions=None, **manifest):
    package = root.parent / "pkg"
    (package / "mcp_materials").mkdir(parents=True, exist_ok=True)
    (package / "mcp_materials" / "manifest.json").write_text(
        json.dumps({**MANIFEST, **manifest}), encoding="utf-8")
    ids = {UNIT: "multipath"} if ids is None else ids
    return build_catalog(load_materials(str(package)), snapshot_of(root),
                         UnitResolver(list(names), [], ids), questions)


def test_a_folder_becomes_an_item_described_by_its_deck(tmp_path) -> None:
    catalog = catalog_of(tree(tmp_path))
    item = catalog.items["multipath"]
    assert (item.title, item.unit_names) == ("Multipath, bandwidth and fading", [UNIT])
    assert item.units[0]["via"] == f"deck {DECK_PATH}"
    # The figure is not a part: its drawing code would fill the search.
    assert [(p.path, p.format, p.source) for p in item.parts] == [(DECK_PATH, "slides", "mirror")]
    # A slide's relative link gives the demo its slide and unit, and a docs
    # page that links the deck's folder makes them related.
    demo = catalog.items["two-paths"]
    assert demo.unit_names == [UNIT]
    assert [(s["deck"], s["slide"]) for s in demo.slides] == [("multipath", 3)]
    assert demo.related == ["multipath"]
    assert catalog.report == [] and catalog_problems(catalog) == []


@pytest.mark.parametrize("name, ids", [(UNIT, {UNIT: "multipath"}), ("Multipath", {}),
                                       ("Multipath!", {})])
def test_a_deck_names_its_unit_by_id_name_or_slug(tmp_path, name, ids) -> None:
    assert catalog_of(tree(tmp_path), names=[name], ids=ids).items["multipath"].unit_names == [name]


def test_a_deck_whose_unit_is_not_in_the_course_is_skipped_and_reported(tmp_path) -> None:
    draft = deck_html("<section id='a'><a href='../multipath/'>back</a></section>", "mimo")
    root = tree(tmp_path, {
        "units/mimo/index.html": draft,
        "materials.xml": "<materials><item id='mimo' title='MIMO'/></materials>"})
    catalog = catalog_of(root)
    assert "mimo" not in catalog.items and "multipath" in catalog.items
    assert catalog.report == ["Skipped deck units/mimo/index.html: its unit, 'mimo', is not in "
                              "llmgrader_config.xml"]
    assert catalog_problems(catalog) == []          # the build goes on
    # Once the unit is there, so is the deck.
    assert "mimo" in catalog_of(root, names=[UNIT, "MIMO"]).items


def test_a_skipped_deck_takes_no_unit_from_a_slide_that_links_to_it(tmp_path) -> None:
    linked = fixture_text().replace("../../docs/demos/two-paths/", "../mimo/")
    root = tree(tmp_path, {"units/mimo/index.html": deck_html("<section id='a'>A</section>", "mimo"),
                           DECK_PATH: linked})
    catalog = catalog_of(root, patterns=MANIFEST["patterns"][:1])
    assert list(catalog.items) == ["multipath"]


def test_a_deck_that_names_no_unit_is_skipped_unless_something_gives_one(tmp_path) -> None:
    root = tree(tmp_path, {"units/draft/index.html": deck_html("<section id='a'>A</section>")})
    catalog = catalog_of(root)
    assert "draft" not in catalog.items and catalog_problems(catalog) == []
    assert any("units/draft/index.html: nothing gives it a unit" in r for r in catalog.report)
    refined = {"id": "draft", "kind": None, "title": None, "description": None, "units": [UNIT],
               "slides": [], "not_slides": []}
    assert catalog_of(root, refinements=[refined]).items["draft"].unit_names == [UNIT]


def test_materials_xml_overrides_the_unit_a_deck_names(tmp_path) -> None:
    root = tree(tmp_path, {
        "materials.xml": "<materials><item id='multipath' unit='Other'/></materials>"})
    catalog = catalog_of(root, names=[UNIT, "Other"])
    assert catalog.items["multipath"].unit_names == ["Other"]
    assert catalog.items["two-paths"].unit_names == ["Other"]


def test_an_item_that_is_not_a_deck_still_needs_a_unit(tmp_path) -> None:
    catalog = catalog_of(tree(tmp_path, {"demos/lonely/a.py": "x = 1\n"}))
    assert any("these have none" in p and "lonely" in p for p in catalog_problems(catalog))


def test_a_folder_with_no_deck_yet_is_reported(tmp_path) -> None:
    catalog = catalog_of(tree(tmp_path, {"units/sync/fig.html": "<p>figure</p>"}))
    assert "sync" not in catalog.items and catalog_problems(catalog) == []
    assert "Skipped units/sync: it has no slide deck or other file to serve yet" in catalog.report


def test_a_folder_with_nothing_like_a_deck_is_not_reported(tmp_path) -> None:
    """With no page in it, a folder is no lecture being drafted."""
    catalog = catalog_of(tree(tmp_path, {"units/data/table.bin": "x"}))
    assert not [r for r in catalog.report if "units/data" in r]


def test_a_docs_link_to_an_html_file_is_not_broken(tmp_path) -> None:
    page = "---\ntitle: P\n---\n\n[a](./notebook.html) [b](./gone.html) [c](index.html)\n"
    catalog = catalog_of(tree(tmp_path, {"docs/demos/two-paths/more.md": page}))
    assert [r for r in catalog.report if "Broken" in r] == [
        "Broken reference: docs/demos/two-paths/more.md:5 cites docs/demos/two-paths/gone.html, "
        "which does not exist"]


def test_an_oversized_deck_is_reported_and_costs_nothing_else(tmp_path, monkeypatch) -> None:
    limit = len(fixture_text().encode()) + 1000
    monkeypatch.setattr(html_deck, "MAX_DECK_BYTES", limit)
    root = tree(tmp_path, {
        "units/big/index.html": deck_html(f"<section id='a'>{'x' * limit}</section>"),
        "units/multipath/fig-big.html": "x" * (limit + 1)})
    catalog = catalog_of(root)
    assert "big" not in catalog.items and "multipath" in catalog.items
    # A large page that is no deck is nobody's news.
    [line] = [r for r in catalog.report if "is not served" in r]
    assert "units/big/index.html" in line


def test_a_deck_that_breaks_the_reader_leaves_the_rest_served(tmp_path) -> None:
    root = tree(tmp_path, {"units/bad/index.html": deck_html("<section>" + "<b>" * 5000)})
    snapshot = snapshot_of(root)
    validate_snapshot(snapshot)
    assert DECK_PATH in snapshot.decks and "units/bad/index.html" not in snapshot.decks
    assert "units/bad/index.html could not be read" in snapshot.deck_problems[0]


def test_a_repo_of_decks_alone_is_served(tmp_path) -> None:
    config = CodeConfig.from_dict({**CODE, "includes": [{"path": "units", "format": "text"}]})
    snapshot = build_snapshot(tree(tmp_path), config, "c0ffee")
    assert not snapshot.files
    validate_snapshot(snapshot)


def test_live_links_use_the_id_and_survive_an_inserted_slide(tmp_path) -> None:
    root = tree(tmp_path)

    def link(slide_id):
        snapshot = snapshot_of(root)
        slide = snapshot.decks[DECK_PATH].find(slide_id)
        return slide["n"], snapshot.slide_url(DECK_PATH, slide)

    assert link("fading-live") == (3, f"{SITE}/{DECK_PATH}#/fading-live")
    first = '<section id="many-paths"'
    (root / DECK_PATH).write_text(
        fixture_text().replace(first, '<section id="123">New</section>' + first), encoding="utf-8")
    assert link("fading-live") == (4, f"{SITE}/{DECK_PATH}#/fading-live")
    assert link("123") == (1, f"{SITE}/{DECK_PATH}#/0")     # digits alone are a position


def test_with_no_site_there_are_no_links_and_the_build_says_so(tmp_path) -> None:
    root = tree(tmp_path, {"_config.yml": "title: no address\n"})
    catalog = catalog_of(root)
    assert catalog.snapshot.slide_url(DECK_PATH) is None
    assert any("have no links" in line for line in catalog.report)


def test_portal_unit_ids_in_the_package_config(tmp_path) -> None:
    from llmgrader.coursemcp.materials import MaterialsError, build_materials, read_materials

    (tmp_path / "llmgrader_config.xml").write_text(
        "<llmgrader><units><unit><id>setup</id><name>U</name><source>u.xml</source></unit></units>"
        "</llmgrader>", encoding="utf-8")
    config = tmp_path / "llmgrader_mcp_config.xml"
    text = ("<llmgrader_mcp><roots><root id='r' path='.'/></roots><materials>"
            "<kind id='k' description='K'/><unit id='{}' name='Setup'/>"
            "<item id='page' kind='k' root='r' path='page.html' unit='setup'/>"
            "</materials></llmgrader_mcp>")
    (tmp_path / "page.html").write_text("<p>x</p>", encoding="utf-8")
    config.write_text(text.format("setup"), encoding="utf-8")
    with pytest.raises(MaterialsError, match="also the <id>"):
        read_materials(config)
    config.write_text(text.format("other"), encoding="utf-8")
    spec = read_materials(config)
    assert spec.items[0].units == ["U"]
    # An HTML file is the mirror's to serve, never the package's.
    with pytest.raises(MaterialsError, match="public repository"):
        build_materials(spec, tmp_path / "pkg", log=lambda *_: None)


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("html_deck")
    repo = tree(tmp_path)
    git("init", "-q", "-b", "main", cwd=repo)
    git("config", "uploadpack.allowFilter", "true", cwd=repo)
    commit_all(repo, "deck")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("LLMGRADER_MCP_CODE", "1")
        patch.setattr(code_module, "remote_url", lambda config: repo.as_uri())
        patch.setattr("llmgrader.coursemcp.server.FIRST_FETCH_WAIT_S", 60)
        # The unit's <id> is what the deck's <meta> names.
        patch.setattr("test_course_mcp.CONFIG_XML",
                      CONFIG_XML.replace("<unit>", "<unit>\n      <id>multipath</id>"))
        app = build_app(tmp_path, patch, enabled=True)
        root = tmp_path / "storage" / "courses" / "alpha" / "soln_pkg" / "mcp_materials"
        root.mkdir()
        (root / "manifest.json").write_text(json.dumps(MANIFEST), encoding="utf-8")
        yield app.test_client()


def tool(client, name, **kwargs):
    return call_tool(client, name, {"course_id": "alpha", **kwargs})


def test_get_material_outlines_the_deck(client) -> None:
    item = payload(tool(client, "get_material", id="multipath"))
    assert [u["unit"] for u in item["units"]] == ["Alpha Unit"]
    [part] = item["parts"]
    assert part["format"] == "slides" and part["pages"] == 5 and part["images"] is False
    assert part["view_url"] == f"{SITE}/{DECK_PATH}"
    assert [line["slide_id"] for line in part["outline"]] == SLIDE_IDS
    demo = payload(tool(client, "get_material", id="two-paths"))
    assert demo["slides"] == [{"id": "multipath", "path": DECK_PATH, "page": 3,
                               "slide_id": "fading-live",
                               "view_url": f"{SITE}/{DECK_PATH}#/fading-live"}]


def test_read_material_by_slide_id_and_by_page(client) -> None:
    result = tool(client, "read_material", id="multipath", slide_id="fading-live")
    slide = json.loads(result["content"][-1]["text"])       # Gemini keeps only the last block
    assert (slide["page"], slide["of"], slide["slide_id"]) == (3, 5, "fading-live")
    assert slide["title"] == "Fading is paths you can't separate"
    assert slide["figure_description"].startswith("Interactive room")
    assert slide["view_url"] == f"{SITE}/{DECK_PATH}#/fading-live"
    assert "view_url" in slide["image"]
    assert slide["materials"] == [{"id": "two-paths", "title": "Two paths"}]
    assert payload(tool(client, "read_material", id="multipath", page=3)) == slide
    assert payload(tool(client, "read_material", id="multipath", page=3,
                        slide_id="Fading-Live")) == slide


@pytest.mark.parametrize("args, expected", [
    ({"slide_id": "fading"}, "Its slide ids: many-paths, bandwidth-taps"),
    ({"slide_id": "fading-live", "page": 2}, "is page 3, not 2"),
    ({"page": 6}, "pages 1 to 5; pass page or slide_id"),
    ({}, "pages 1 to 5"),
    ({"id": "two-paths", "path": "demos/two-paths/two_paths.py", "slide_id": "x"},
     "not a slide deck"),
])
def test_a_wrong_slide_is_an_error_that_says_what_is_right(client, args, expected) -> None:
    assert expected in error_text(tool(client, "read_material", **{"id": "multipath", **args}))


def test_search_finds_a_slide_by_its_text_notes_and_figure(client) -> None:
    for query in ("raised cosine", "draggable receiver", "bandwidth separate"):
        hit = payload(tool(client, "search_materials", query=query, format="slides"))["hits"][0]
        assert hit["id"] == "multipath" and hit["slide_id"] in SLIDE_IDS
        assert hit["view_url"] == f"{SITE}/{DECK_PATH}#/{hit['slide_id']}"
    # The figure's own source is not in any result.
    assert "addEventListener" in (FIXTURE / "units/multipath/fig-fading.html").read_text("utf-8")
    hits = payload(tool(client, "search_materials", query="addEventListener"))["hits"]
    assert not [h for h in hits if "fig-" in h["path"] or "addEventListener" in json.dumps(h)]


def test_the_usage_log_keeps_the_slide_id(client) -> None:
    # Buffered, so that the response is closed and its row written.
    client.post("/mcp", buffered=True, headers=HEADERS, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "read_material",
            "arguments": {"course_id": "alpha", "id": "multipath", "page": 2}}})
    with sqlite3.connect(client.application.course_mcp.usage.db_path) as conn:
        row = conn.execute("SELECT material, slide, slide_id FROM mcp_calls "
                           "ORDER BY id DESC LIMIT 1").fetchone()
    assert row == ("multipath", 2, "bandwidth-taps")
