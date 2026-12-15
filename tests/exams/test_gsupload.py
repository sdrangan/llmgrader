"""The Gradescope upload step's matching and text scrambling (no browser)."""

from pathlib import Path

from llmgrader.exams.gsupload import Target, match_options, safe_text, scramble


def _t(anon, name, email=""):
    return Target(anon, name, email, Path(f"{anon}.zip"))


def test_scramble_keeps_ui_words_and_hides_names() -> None:
    assert safe_text("Upload Submission") == "Upload Submission"
    assert safe_text("Jane Doe (jd1234@nyu.edu)") == "Aaaa Aaa (aa9999@aaa.aaa)"
    assert safe_text("N10000001") == "A99999999"
    assert scramble("Ada") == "Aaa"


def test_match_by_email_first_then_exact_name() -> None:
    options = [
        {"value": "1", "label": "Jane Doe", "texts": ["Jane Doe", "jd1234@nyu.edu"]},
        {"value": "2", "label": "John  Roe", "texts": ["John  Roe"]},
        {"value": "3", "label": "Sam Lee", "texts": ["Sam Lee"]},
        {"value": "4", "label": "Sam Lee", "texts": ["Sam Lee"]},
    ]
    a, b, c, d = (_t("xa", "Jane Q. Doe", "JD1234@nyu.edu"), _t("xb", "john roe"),
                  _t("xc", "Sam Lee"), _t("xd", "Nobody Here"))
    match_options([a, b, c, d], options)
    assert (a.option, b.option) == ("1", "2")
    assert c.option == "" and c.problem == "2 students match"
    assert d.option == "" and d.problem == "not in the student list"
