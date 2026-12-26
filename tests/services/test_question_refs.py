"""One-question links: references, the /q/ route, and coming back from sign-in.

``plans/html_materials.md``, sections 6 and 7.
"""

import json
import re
from pathlib import Path

import pytest

from llmgrader.app import create_app
from llmgrader.routes.api import safe_next_path
from llmgrader.services.authoring_check import check_config
from llmgrader.services.question_refs import (
    QuestionRefError,
    QuestionRefs,
    slug_clashes,
    slugify,
)

FADING = "Unit 3:  Multipath and Fading"
REFS = QuestionRefs(
    {FADING: ["Two-path resolution", "Is B > 1/T?", "a b", "A-B", "复习"],
     "Unit 4: Coding": ["Two-path resolution"]},
    {FADING: "unit3"},
)


def test_slugs():
    assert slugify(FADING) == "unit-3-multipath-and-fading"
    assert slugify("Is B > 1/T?") == "is-b-1-t"
    assert slugify("复习") == ""


@pytest.mark.parametrize("unit", ["unit3", "UNIT3", FADING, "unit 3: multipath and fading",
                                  "unit-3-multipath-and-fading"])
@pytest.mark.parametrize("question", ["two-path-resolution", "Two-path resolution",
                                      "two-path  RESOLUTION"])
def test_every_way_to_write_a_reference(unit, question):
    assert REFS.resolve(unit, question) == (FADING, "Two-path resolution")


def test_what_matches_nothing_is_an_error_that_names_it():
    with pytest.raises(QuestionRefError, match="no unit .unit9"):
        REFS.resolve("unit9", "two-path-resolution")
    with pytest.raises(QuestionRefError, match="Multipath and Fading has no question .nope"):
        REFS.resolve("unit3", "nope")
    with pytest.raises(QuestionRefError):
        REFS.resolve("unit3", "???")        # an empty slug matches nothing, not everything


def test_an_ambiguous_slug_is_never_guessed():
    with pytest.raises(QuestionRefError, match="more than one question"):
        REFS.resolve("unit3", "a--b")
    assert REFS.resolve("unit3", "a b") == (FADING, "a b")
    assert slug_clashes(["a b", "A-B", "c", "复习", "??"]) == [["a b", "A-B"]]


def test_every_question_has_a_reference_that_opens_it():
    for unit, qtags in REFS.questions.items():
        for qtag in qtags:
            assert REFS.resolve(*REFS.parts_for(unit, qtag)) == (unit, qtag)
    assert REFS.parts_for(FADING, "Two-path resolution") == ("unit3", "two-path-resolution")
    assert REFS.parts_for("Unit 4: Coding", "Two-path resolution")[0] == "unit-4-coding"
    assert REFS.parts_for(FADING, "a b") == ("unit3", "a b")


# -- the portal ---------------------------------------------------------------

QUESTION = """  <question qtag="{qtag}">
    <question_text><![CDATA[<p>Q</p>]]></question_text>
    <solution><![CDATA[<p>S</p>]]></solution>
    <grading_notes>N</grading_notes>
    <parts><part><part_label>all</part_label><points>1</points></part></parts>
  </question>
"""


def write_course(root: Path, units: list[tuple[str, str, list[str]]]) -> Path:
    """*units* are (id or "", name, qtags)."""
    root.mkdir(parents=True, exist_ok=True)
    entries = ""
    for n, (unit_id, name, qtags) in enumerate(units):
        questions = "".join(QUESTION.format(qtag=q) for q in qtags)
        (root / f"u{n}.xml").write_text(
            f'<unit id="u{n}" title="U{n}" version="1.0">\n{questions}</unit>\n', encoding="utf-8")
        entries += (f"<unit>{f'<id>{unit_id}</id>' if unit_id else ''}<name>{name}</name>"
                    f"<source>u{n}.xml</source><destination>u{n}.xml</destination></unit>")
    config = root / "llmgrader_config.xml"
    config.write_text(
        "<llmgrader><course><course_id>wireless</course_id><name>W</name><term>S</term></course>"
        f"<units>{entries}</units></llmgrader>", encoding="utf-8")
    return config


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setenv("LLMGRADER_SECRET_KEY", "k")
    monkeypatch.setenv("LLMGRADER_GOOGLE_CLIENT_ID", "id")
    monkeypatch.setenv("LLMGRADER_GOOGLE_CLIENT_SECRET", "secret")
    write_course(tmp_path / "pkg", [
        ("unit3", "Unit 3:  Fading", ["Two-path resolution", "S/N or C/N?", "a b", "a-b"]),
        ("", "Unit 4:  Coding", ["Hamming"])])
    (tmp_path / "scratch").mkdir()
    app = create_app(scratch_dir=str(tmp_path / "scratch"), soln_pkg=str(tmp_path / "pkg"))
    app.config["TESTING"] = True
    return app.test_client()


def opened(response) -> dict:
    match = re.search(r"LLMGRADER_OPEN_QUESTION = (.*);", response.get_data(as_text=True))
    return json.loads(match.group(1))


def test_a_link_opens_its_question(client):
    page = client.get("/c/wireless/q/unit3/two-path-resolution")
    assert page.status_code == 200
    target = opened(page)
    assert target["qtag"] == "Two-path resolution"
    assert target["unit"] in client.get("/c/wireless/units").get_json()["items"][0]["name"]


def test_a_link_with_no_question_says_so(client):
    page = client.get("/c/wireless/q/unit3/nope")
    assert page.status_code == 404
    assert "nope" in opened(page)["error"] and "qtag" not in opened(page)
    assert opened(client.get("/c/wireless/")) is None
    assert client.get("/c/other/q/unit3/two-path-resolution").status_code == 404


def test_text_from_the_address_cannot_become_markup(client):
    page = client.get("/c/wireless/q/unit3/</script><script>alert(1)</script>")
    assert "<script>alert(1)" not in page.get_data(as_text=True)


def test_every_link_the_unit_lists_opens_that_question(client):
    units = [i["name"] for i in client.get("/c/wireless/units").get_json()["items"]]
    links = {}
    for unit in units:
        listed = client.get(f"/c/wireless/unit/{unit}").get_json()["links"]
        for qtag, link in listed.items():
            assert opened(client.get(link)) == {"unit": unit, "qtag": qtag}
        links.update(listed)
    assert links["Two-path resolution"] == "/c/wireless/q/unit3/two-path-resolution"
    assert links["Hamming"] == "/c/wireless/q/unit-4-coding/hamming"


# -- sign-in ------------------------------------------------------------------

def test_sign_in_remembers_where_it_was_asked(client):
    client.get("/auth/login?next=/c/wireless/q/unit3/a%2520b")
    with client.session_transaction() as session:
        assert session["oauth_next"] == "/c/wireless/q/unit3/a%20b"


@pytest.mark.parametrize("target", [
    None, "", "https://evil.example/", "//evil.example/", "/\\evil.example/", "\\\\evil.example",
    "/\t/evil.example", "/\n/evil.example", "javascript:alert(1)", "c/wireless/"])
def test_sign_in_never_leaves_the_portal(target):
    assert safe_next_path(target) == "/"


# -- the validator ------------------------------------------------------------

def test_unit_ids_are_checked(tmp_path):
    ok = check_config(write_course(tmp_path / "ok", [("unit3", "Fading", ["q"]), ("", "B", ["q"])]))
    assert ok.ok, ok.errors
    twice = check_config(write_course(tmp_path / "x", [("u", "A", ["q"]), ("u", "B", ["q"])]))
    assert any("already has" in e for e in twice.errors)
    taken = check_config(write_course(tmp_path / "y", [("unit-b", "A", ["q"]), ("", "Unit B", ["q"])]))
    assert any("Unit B" in e for e in taken.errors)
    bad = check_config(write_course(tmp_path / "z", [("Unit 3", "A", ["q"])]))
    assert not bad.ok


def test_qtags_that_share_a_link_name_are_a_warning(tmp_path):
    report = check_config(write_course(tmp_path / "c", [("", "A", ["a b", "A-B", "c"])]))
    assert report.ok
    assert any("'a b', 'A-B'" in w for w in report.warnings)
