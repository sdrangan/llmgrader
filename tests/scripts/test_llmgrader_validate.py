import shutil
from pathlib import Path

import pytest

from llmgrader.services.authoring_check import check_config, check_path, check_unit
from llmgrader.scripts import llmgrader_validate

EXAMPLE = Path(__file__).resolve().parents[2] / "example_repo"


@pytest.fixture
def course(tmp_path) -> Path:
    dest = tmp_path / "course"
    shutil.copytree(EXAMPLE, dest, ignore=shutil.ignore_patterns("soln_package", "*.zip"))
    return dest


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_example_units_and_config_are_clean(course):
    for unit in ("unit1/calculus.xml", "unit2/python.xml", "unit3/circuits.xml"):
        report = check_unit(course / unit)
        assert report.ok, report.errors
        assert report.config == (course / "llmgrader_config.xml").resolve()
    report = check_config(course / "llmgrader_config.xml")
    assert report.ok, report.errors


def test_missing_pkg_asset_is_an_error(course):
    unit = course / "unit1" / "calculus.xml"
    edit(unit, "unit1_images/xexpx_soln.png", "unit1_images/nope.png")
    report = check_unit(unit)
    assert any("'/pkg_assets/unit1_images/nope.png' does not resolve" in e for e in report.errors)
    # and the course-level check reports it too
    assert any("nope.png" in e for e in check_config(course / "llmgrader_config.xml").errors)


def test_course_prefix_in_an_image_is_an_error(course):
    unit = course / "unit1" / "calculus.xml"
    edit(unit, "/pkg_assets/unit1_images/xexpx_soln.png", "/c/calc-f26/pkg_assets/unit1_images/xexpx_soln.png")
    assert any("course prefix" in e for e in check_unit(unit).errors)


@pytest.mark.parametrize("html, said", [
    ('<img src="/pkg_assets/unit1_images/nope.png">', "does not resolve"),
    ("<div>open", "never closed"), ("<section>x</section>", "cannot go inside a slide")])
def test_slide_versions_are_checked(course, html, said):
    unit = course / "unit1" / "calculus.xml"
    text = unit.read_text(encoding="utf-8")
    slide = "</solution><slide_solution><![CDATA[%s]]></slide_solution>"
    unit.write_text(text.replace("</solution>", slide % r"<p>\(a<b\)</p>", 1), encoding="utf-8")
    assert check_unit(unit).ok
    unit.write_text(text.replace("</solution>", slide % html, 1), encoding="utf-8")
    assert any("<slide_solution>" in e and said in e for e in check_unit(unit).errors)


def test_relative_image_must_exist(course):
    unit = course / "unit1" / "calculus.xml"
    edit(unit, "/pkg_assets/unit1_images/xexpx_soln.png", "figs/plot.png")
    assert any("'figs/plot.png' does not exist" in e for e in check_unit(unit).errors)
    (course / "unit1" / "figs").mkdir()
    (course / "unit1" / "figs" / "plot.png").write_bytes(b"\x89PNG")
    assert check_unit(unit).ok


def test_unit_not_in_config_is_warned(course):
    draft = course / "unit1" / "draft.xml"
    shutil.copy(course / "unit1" / "calculus.xml", draft)
    report = check_unit(draft)
    assert report.ok
    assert any("left out of the package" in w for w in report.warnings)


def test_schema_errors_carry_the_real_path_and_line(course):
    unit = course / "unit1" / "calculus.xml"
    edit(unit, "<rubric_total>sum_positive</rubric_total>", "<rubric_total>sum_all</rubric_total>")
    errors = check_unit(unit).errors
    assert errors and all(str(unit.resolve()) in e for e in errors)
    assert any("line " in e and "rubric_total" in e for e in errors)


def test_loose_unit_without_config_warns(tmp_path):
    unit = tmp_path / "calculus.xml"
    shutil.copy(EXAMPLE / "unit1" / "calculus.xml", unit)
    report = check_unit(unit)
    assert report.ok and report.config is None
    assert any("no llmgrader_config.xml" in w for w in report.warnings)


def test_unit_test_file_points_to_llmgrader_test(course):
    report = check_path(course / "unit1" / "tests" / "calculus_tests.xml")
    assert not report.ok and "llmgrader_test check" in report.errors[0]


def test_a_folder(course, monkeypatch, capsys):
    monkeypatch.chdir(course)
    assert llmgrader_validate.main(["labs/kde_steps"]) == 0
    assert "kde_steps.xml: unit ok" in capsys.readouterr().out
    assert llmgrader_validate.main(["."]) == 0
    assert "llmgrader_config.xml" in capsys.readouterr().out
    assert llmgrader_validate.main(["labs"]) == 1
    assert "has no unit XML. The units in its folders are:" in capsys.readouterr().err


def test_cli_exit_codes(course, monkeypatch, capsys):
    monkeypatch.chdir(course)
    assert llmgrader_validate.main([]) == 0                       # ./llmgrader_config.xml
    shutil.copy(course / "unit1" / "calculus.xml", course / "unit1" / "draft.xml")
    assert llmgrader_validate.main(["unit1/draft.xml"]) == 0      # a warning only
    assert llmgrader_validate.main(["--strict", "unit1/draft.xml"]) == 1
    edit(course / "unit1" / "draft.xml", "<rubric_total>sum_positive</rubric_total>", "<rubric_total>x</rubric_total>")
    assert llmgrader_validate.main(["unit1/draft.xml"]) == 1
    out = capsys.readouterr().out
    assert "ERROR" in out


def test_cli_without_a_config_here(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert llmgrader_validate.main([]) == 2
