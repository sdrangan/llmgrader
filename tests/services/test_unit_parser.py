import base64
import json
import shutil
from pathlib import Path

import pytest

from llmgrader.services.unit_parser import SHOW_THINKING_WARNING, UnitParser


RESOURCE_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "unit_parser"


def _make_parser(tmp_path: Path) -> UnitParser:
    scratch_dir = tmp_path / "scratch"
    scratch_dir.mkdir(parents=True, exist_ok=True)
    return UnitParser(scratch_dir=str(scratch_dir), soln_pkg=str(tmp_path), supported_tools=["web_search"])


def _stage_package(tmp_path: Path, config_name: str) -> Path:
    shutil.copy2(RESOURCE_DIR / config_name, tmp_path / "llmgrader_config.xml")
    for xml_path in RESOURCE_DIR.glob("*.xml"):
        if xml_path.name.startswith("config_"):
            continue
        shutil.copy2(xml_path, tmp_path / xml_path.name)
    return tmp_path


def _load_expected(name: str) -> dict:
    return json.loads((RESOURCE_DIR / name).read_text(encoding="utf-8"))


def _package_snapshot(package) -> dict:
    return {
        "units": package.units,
        "units_order": package.units_order,
        "units_list": package.units_list,
        "xml_path_list": package.xml_path_list,
        "validation_errors": package.validation_errors,
        "validation_alert": package.validation_alert,
    }


def test_validate_unit_file_accepts_demo_unit() -> None:
    errors = UnitParser.validate_unit_file("soln_repos/demo_unit.xml")
    assert errors == []


def test_validate_unit_file_reports_line_number_for_schema_error() -> None:
    errors = UnitParser.validate_unit_file(str(RESOURCE_DIR / "unit_broken.xml"))

    assert len(errors) == 1
    assert "line 6" in errors[0]
    assert "/unit/question/required" in errors[0]


def test_validate_unit_file_reports_duplicate_qtag_authoring_error(tmp_path: Path) -> None:
        unit_path = tmp_path / "unit_duplicate_qtag.xml"
        unit_path.write_text(
                """\
<unit id="fixture_duplicate_qtag">
    <question qtag="q1">
        <question_text>Prompt A</question_text>
        <solution>Solution A</solution>
        <required>true</required>
        <partial_credit>false</partial_credit>
        <parts>
            <part><part_label>all</part_label><points>1</points></part>
        </parts>
    </question>
    <question qtag="q1">
        <question_text>Prompt B</question_text>
        <solution>Solution B</solution>
        <required>true</required>
        <partial_credit>false</partial_credit>
        <parts>
            <part><part_label>all</part_label><points>1</points></part>
        </parts>
    </question>
</unit>
""",
                encoding="utf-8",
        )

        errors = UnitParser.validate_unit_file(str(unit_path))

        assert any("Duplicate qtag 'q1'" in error for error in errors)


def test_parse_matches_expected_snapshot_for_valid_package(tmp_path: Path) -> None:
    _stage_package(tmp_path, "config_good.xml")

    package = _make_parser(tmp_path).parse()
    expected = _load_expected("expected_good.json")

    assert _package_snapshot(package) == expected


def test_parse_skips_invalid_units_and_sets_alert(tmp_path: Path) -> None:
    _stage_package(tmp_path, "config_broken_unit.xml")

    package = _make_parser(tmp_path).parse()

    assert sorted(package.units.keys()) == ["Fixture Good Unit"]
    assert package.units_order == [{"type": "unit", "name": "Fixture Good Unit"}]
    assert package.units_list == ["Fixture Good Unit"]
    assert package.xml_path_list == ["unit_good.xml"]
    assert package.validation_alert is not None
    assert "failed validation" in package.validation_alert
    assert len(package.validation_errors) == 1
    assert "unit_broken.xml" in package.validation_errors[0]


def test_parse_skips_semantically_invalid_rubric_units_and_sets_alert(tmp_path: Path) -> None:
    _stage_package(tmp_path, "config_semantic_broken_unit.xml")

    package = _make_parser(tmp_path).parse()

    assert sorted(package.units.keys()) == ["Fixture Good Unit"]
    assert package.units_order == [{"type": "unit", "name": "Fixture Good Unit"}]
    assert package.units_list == ["Fixture Good Unit"]
    assert package.xml_path_list == ["unit_good.xml"]
    assert package.validation_alert is not None
    assert "failed validation" in package.validation_alert
    assert any("unit_semantic_broken.xml" in error for error in package.validation_errors)
    assert any("does not allow rubric item" in error for error in package.validation_errors)
    assert any("requires positive rubric items" in error for error in package.validation_errors)


def test_a_unit_with_no_questions_validates_with_a_warning(tmp_path: Path) -> None:
    """A course skeleton lists its units before their questions are written."""
    unit = tmp_path / "planned.xml"
    unit.write_text('<unit id="planned" title="Unit 2: Kinematics">\n</unit>\n', encoding="utf-8")

    assert UnitParser.validate_unit_file(str(unit)) == []
    result = UnitParser.validate_unit_text(unit.read_text(encoding="utf-8"))
    assert result["valid"]
    assert any("no questions yet" in w for w in result["warnings"])


def test_parse_hides_a_unit_with_no_questions_without_an_alert(tmp_path: Path) -> None:
    """The portal shows a planned unit once it has a question, and raises no
    banner before then: an empty unit is not a broken one."""
    _stage_package(tmp_path, "config_good.xml")
    (tmp_path / "planned.xml").write_text('<unit id="planned"></unit>\n', encoding="utf-8")
    config = tmp_path / "llmgrader_config.xml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "</units>",
            "<unit><name>Planned Unit</name><source>planned.xml</source>"
            "<destination>planned.xml</destination></unit></units>",
        ),
        encoding="utf-8",
    )

    package = _make_parser(tmp_path).parse()

    assert "Planned Unit" not in package.units
    assert "Planned Unit" not in package.units_list
    assert {"type": "unit", "name": "Planned Unit"} not in package.units_order
    assert package.units  # the written units still load
    assert package.validation_errors == []
    assert package.validation_alert is None


def _stage_image_package(tmp_path: Path) -> Path:
    """Stage the image-unit test package, including the PNG fixture."""
    shutil.copy2(RESOURCE_DIR / "config_image_unit.xml", tmp_path / "llmgrader_config.xml")
    shutil.copy2(RESOURCE_DIR / "unit_with_image.xml", tmp_path / "unit_with_image.xml")
    shutil.copy2(RESOURCE_DIR / "soln_img.png", tmp_path / "soln_img.png")
    # Also place the image where /pkg_assets/unit_images/ would resolve to.
    unit_images_dir = tmp_path / "unit_images"
    unit_images_dir.mkdir()
    shutil.copy2(RESOURCE_DIR / "soln_img.png", unit_images_dir / "soln_img.png")
    return tmp_path


def test_solution_images_extracted_from_relative_src(tmp_path: Path) -> None:
    """solution_images contains a data URI when the solution has a relative <img> src."""
    _stage_image_package(tmp_path)

    package = _make_parser(tmp_path).parse()
    unit = package.units["Fixture Image Unit"]

    images = unit["q_with_image"]["solution_images"]
    assert len(images) == 1
    assert images[0].startswith("data:image/png;base64,")

    # Decoded content must match the original PNG bytes.
    original = (RESOURCE_DIR / "soln_img.png").read_bytes()
    _, encoded = images[0].split(",", 1)
    assert base64.b64decode(encoded) == original


def test_solution_images_extracted_from_pkg_assets_src(tmp_path: Path) -> None:
    """solution_images contains a data URI when the solution uses a /pkg_assets/ src."""
    _stage_image_package(tmp_path)

    package = _make_parser(tmp_path).parse()
    unit = package.units["Fixture Image Unit"]

    images = unit["q_pkg_assets_image"]["solution_images"]
    assert len(images) == 1
    assert images[0].startswith("data:image/png;base64,")


def test_solution_images_empty_when_no_img_tags(tmp_path: Path) -> None:
    """solution_images is an empty list when the solution contains no <img> tags."""
    _stage_image_package(tmp_path)

    package = _make_parser(tmp_path).parse()
    unit = package.units["Fixture Image Unit"]

    assert unit["q_no_image"]["solution_images"] == []


def test_solution_images_skips_missing_file(tmp_path: Path) -> None:
    """A missing image file is silently skipped; solution_images stays empty."""
    _stage_image_package(tmp_path)
    # Remove the PNG so it cannot be found.
    (tmp_path / "soln_img.png").unlink()

    package = _make_parser(tmp_path).parse()
    unit = package.units["Fixture Image Unit"]

    # Relative-src question: image file is gone → empty list.
    assert unit["q_with_image"]["solution_images"] == []

def test_solution_images_skip_svg_a_model_cannot_read(tmp_path: Path) -> None:
    """An SVG figure is left out of what the model is sent, with a warning.

    A model rejects the whole request over one image it cannot read, so
    sending the SVG would fail every grade of the question.
    """
    import io

    (tmp_path / "fig.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    shutil.copy2(RESOURCE_DIR / "soln_img.png", tmp_path / "fig.png")
    html = ('<img src="fig.svg"/> <img src="fig.png"/> '
            '<img src="data:image/svg+xml;base64,PHN2Zy8+"/>')
    log = io.StringIO()

    images = UnitParser._extract_solution_images(html, str(tmp_path), str(tmp_path / "u.xml"), log)

    assert len(images) == 1 and images[0].startswith("data:image/png;base64,")
    assert log.getvalue().count("is image/svg+xml, which a grading model cannot read") == 2
    assert "Export it as PNG" in log.getvalue()


def test_model_unreadable_images_names_only_unreadable_srcs() -> None:
    html = ('<img src="/pkg_assets/a/fig.svg"> <img src="b.PNG"> <img src="c.jpg"> '
            '<img src="d.webp"> <img src="data:image/gif;base64,R0"> <img src="e.bmp">')
    assert UnitParser.model_unreadable_images(html) == ["/pkg_assets/a/fig.svg", "e.bmp"]


def _unit_with_display_text(display_text: str, *, part: str = "a") -> str:
    return f"""<unit id="u" title="U" version="1.0">
  <question qtag="Q">
    <question_text>Question.</question_text>
    <solution>Solution.</solution>
    <partial_credit>true</partial_credit>
    <parts>
      <part><part_label>a</part_label><points>2</points></part>
    </parts>
    <rubrics>
      <item id="r1" part="{part}" point_adjustment="+2">
        <display_text>{display_text}</display_text>
        <condition>Condition.</condition>
      </item>
    </rubrics>
    <rubric_total>sum_positive</rubric_total>
  </question>
</unit>"""


def _display_text_warnings(display_text: str, *, part: str = "a") -> list[str]:
    result = UnitParser.validate_unit_text(_unit_with_display_text(display_text, part=part))
    assert result["errors"] == []
    return [w for w in result["warnings"] if "display_text" in w]


def test_display_text_repeating_its_part_label_warns() -> None:
    # services/grader.py renders "Part {part}: {display_text}", so this doubles up.
    warnings = _display_text_warnings("Part a: Packed vector type")
    assert len(warnings) == 1
    assert "Part a: Part a: ..." in warnings[0]


def test_display_text_part_label_variants_warn() -> None:
    for text in ("part a: Thing", "Part A: Thing", "Part (a): Thing", "Parts a: Thing", "Part a - Thing"):
        assert _display_text_warnings(text), f"expected a warning for {text!r}"


def test_display_text_without_its_part_label_does_not_warn() -> None:
    for text in ("Packed vector type", "Partial fraction setup", "Particle count is correct", "Part b: Thing"):
        assert _display_text_warnings(text) == [], f"unexpected warning for {text!r}"


def test_display_text_part_label_not_warned_for_whole_question_items() -> None:
    # part="all" gets no prefix from the grader, so there is nothing to double.
    result = UnitParser.validate_unit_text(_unit_with_display_text("Part a: Thing", part="all"))
    assert [w for w in result["warnings"] if "display_text" in w] == []


INLINE_MARKUP_UNIT = r"""<unit id="u" title="U" version="1.0">
  <question qtag="Q">
    <question_text>Simulate the <code>always_ff</code> block.</question_text>
    <solution>Use <b>non-blocking</b> assignments.</solution>
    <grading_notes>Accept <code>&lt;=</code> or an equivalent.</grading_notes>
    <partial_credit>true</partial_credit>
    <parts>
      <part><part_label>a</part_label><points>2</points></part>
    </parts>
    <rubrics>
      <item id="r1" part="a" point_adjustment="+2">
        <display_text>Uses the old <code>x</code></display_text>
        <condition>The <code>v</code> update tests the pre-update value of
        <code>x</code>, so the step out of \((25,10)\) gives \((35,10)\).</condition>
        <notes>Do not award it if the student flips <code>v</code> one cycle early.</notes>
      </item>
    </rubrics>
    <rubric_total>sum_positive</rubric_total>
  </question>
</unit>"""


def test_inline_markup_outside_cdata_is_kept_whole(tmp_path: Path) -> None:
    """Text after an inline tag must survive.

    Reading only ``elem.text`` stopped at the first child element, so
    "The <code>v</code> update tests ..." reached the grader as "The".  In
    one real course that cut 137 of 352 rubric items short.
    """
    (tmp_path / "llmgrader_config.xml").write_text("""<llmgrader>
  <course><name>C</name><semester>S</semester></course>
  <units><unit><name>U</name><source>u.xml</source><destination>u.xml</destination></unit></units>
</llmgrader>""", encoding="utf-8")
    (tmp_path / "u.xml").write_text(INLINE_MARKUP_UNIT, encoding="utf-8")

    question = _make_parser(tmp_path).parse().units["U"]["Q"]
    item = question["rubrics"]["r1"]

    # Whitespace aside -- a continuation line keeps its source indentation,
    # exactly as it does inside CDATA.
    assert " ".join(item["condition"].split()) == (
        r"The <code>v</code> update tests the pre-update value of "
        r"<code>x</code>, so the step out of \((25,10)\) gives \((35,10)\)."
    )
    assert item["display_text"] == "Uses the old <code>x</code>"
    assert item["notes"] == "Do not award it if the student flips <code>v</code> one cycle early."
    assert question["grading_notes"] == "Accept <code>&lt;=</code> or an equivalent."
    assert question["question_text"] == "Simulate the <code>always_ff</code> block."
    assert question["solution"] == "Use <b>non-blocking</b> assignments."


@pytest.mark.parametrize("element, shown", [
    ("", False),
    ("<show_thinking>false</show_thinking>", False),
    ("<show_thinking>true</show_thinking>", True),
])
def test_show_thinking_is_off_unless_set_and_warned_about(tmp_path, element, shown):
    text = _unit_with_display_text("Thing").replace("<parts>", f"{element}<parts>", 1)
    assert element in text
    result = UnitParser.validate_unit_text(text)
    assert not result["errors"]
    assert any(SHOW_THINKING_WARNING in w for w in result["warnings"]) is shown

    (tmp_path / "u.xml").write_text(text, encoding="utf-8")
    units, _, errors = _make_parser(tmp_path).parse_unit_files([("u", "u.xml")])
    assert not errors
    assert [q["show_thinking"] for q in units["u"].values()] == [shown]


def test_show_thinking_must_be_true_or_false():
    text = _unit_with_display_text("Thing").replace("<parts>", "<show_thinking>yes</show_thinking><parts>", 1)
    assert UnitParser.validate_unit_text(text)["errors"]
