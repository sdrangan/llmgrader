import base64
import mimetypes
import os
import re
import tempfile
import textwrap
import xml.etree.ElementTree as ET
import xml.parsers.expat as expat

from dataclasses import dataclass, field
from datetime import datetime
from importlib import resources
from pathlib import Path, PurePosixPath

import xmlschema

from llmgrader.services import lab_documents
from llmgrader.services.models import resolve_preferred_model
from llmgrader.services.prompt import AFTER_GRADING, rubric_hidden_in
from llmgrader.services.question_refs import slugify

# A unit with no unit_type attribute (plans/exam_units.md, decision 1).
DEFAULT_UNIT_TYPE = "problem_set"

# A unit with no <question> yet: valid, and left off the portal until it has one.
NO_QUESTIONS_WARNING = "no questions yet; the portal does not show this unit until it has one."

SHOW_THINKING_WARNING = (
    "<show_thinking> is on, so students see a summary of Claude's thinking on their own answer. "
    "It can quote the solution, the rubric, the grading notes and any private document."
)

#: Neither is an error: the rubric stays hidden, which is the safer of the two.
THINKING_HIDDEN_WARNING = (
    "<show_thinking> has no effect on students here, since the thinking can quote the rubric, and "
    'student="after_grading" hides that. Remove one of the two.'
)


def strip_code_block_leading_newlines(html_text: str) -> str:
    def strip_newlines_match(match):
        code_content = match.group(1)
        stripped_code = code_content.lstrip("\n")
        return f"<pre><code>{stripped_code}</code></pre>"

    pattern = r"<pre><code>(.*?)</code></pre>"
    return re.sub(pattern, strip_newlines_match, html_text, flags=re.DOTALL)


def clean_cdata(text: str) -> str:
    if not text:
        return ""
    if text.startswith("\n"):
        text = text[1:]
    text = textwrap.dedent(text).strip()
    return strip_code_block_leading_newlines(text)


def element_text(elem) -> str:
    """Everything inside *elem*, inline markup included, as clean_cdata cleans it.

    ``elem.text`` is only the text *before the first child element*, so a
    rubric condition written as ``the <code>v</code> update ...`` outside
    CDATA was cut to "the".  The children are serialized back as written --
    an author's ``<code>`` is the same markup a CDATA block would have carried.
    """
    if elem is None:
        return ""
    inner = (elem.text or "") + "".join(
        ET.tostring(child, encoding="unicode") for child in elem
    )
    return clean_cdata(inner)


@dataclass
class UnitPackageData:
    units: dict
    units_order: list[dict]
    units_list: list[str]
    xml_path_list: list[str]
    soln_pkg_path: str
    validation_errors: list[str]
    validation_alert: str | None
    unit_metadata: dict = field(default_factory=dict)
    course_info: dict = field(default_factory=dict)


class UnitParser:
    def __init__(
        self,
        *,
        scratch_dir: str,
        soln_pkg: str | None = None,
        supported_tools: list[str] | None = None,
        course_id: str | None = None,
    ):
        self.scratch_dir = scratch_dir
        self.soln_pkg = soln_pkg
        self.supported_tools = supported_tools or []
        # Which course's package to resolve under <storage>/courses/ when no
        # explicit soln_pkg is given.  None keeps the pre-registry layout,
        # <storage>/soln_pkg (plans/multicourse.md, phase 2).
        self.course_id = course_id

    def _empty_package(self, soln_pkg_path: str) -> UnitPackageData:
        return UnitPackageData(
            units={},
            units_order=[],
            units_list=[],
            xml_path_list=[],
            soln_pkg_path=soln_pkg_path,
            validation_errors=[],
            validation_alert=None,
        )

    @staticmethod
    def _parse_course_info(config_root: ET.Element) -> dict:
        """Read the <course> block used for the page banner.

        <title> overrides the banner headline; without it the headline falls
        back to <name>. <instructors> is optional and the banner omits the
        subtitle line when it is missing.
        """
        course_elem = config_root.find("course")
        if course_elem is None:
            return {}

        def text(tag: str) -> str:
            return (course_elem.findtext(tag) or "").strip()

        name = text("name")
        return {
            # Optional machine-facing id (plans/multicourse.md, decision 3).
            # The registry resolves an id once, at registration, and reads it
            # from courses.json afterwards -- so this is the *authored* value,
            # not necessarily the id the course is registered under.
            "course_id": text("course_id"),
            "name": name,
            "semester": text("semester") or text("term"),
            "title": text("title") or name,
            "instructors": text("instructors"),
        }

    @staticmethod
    def _schema_path(schema_name: str) -> str:
        return str(resources.files("llmgrader.schemas").joinpath(schema_name))

    @classmethod
    def _load_schema(cls, schema_name: str) -> xmlschema.XMLSchema:
        return xmlschema.XMLSchema(cls._schema_path(schema_name))

    @staticmethod
    def _path_with_optional_indices(stack: list[tuple[str, int]]) -> str:
        parts = []
        for depth, (tag, index) in enumerate(stack):
            if depth == 0 or index == 1:
                parts.append(tag)
            else:
                parts.append(f"{tag}[{index}]")
        return "/" + "/".join(parts)

    @classmethod
    def _build_xml_line_lookup(cls, xml_path: str) -> dict[str, int]:
        line_lookup: dict[str, int] = {}
        ambiguous_paths: set[str] = set()
        stack: list[tuple[str, int]] = []
        sibling_counts: list[dict[str, int]] = []

        parser = expat.ParserCreate()

        def start_element(name: str, attrs):
            if sibling_counts:
                parent_counts = sibling_counts[-1]
                index = parent_counts.get(name, 0) + 1
                parent_counts[name] = index
            else:
                index = 1

            stack.append((name, index))
            sibling_counts.append({})

            full_path = "/" + "/".join(f"{tag}[{tag_index}]" for tag, tag_index in stack)
            normalized_path = cls._path_with_optional_indices(stack)
            line_number = parser.CurrentLineNumber

            line_lookup.setdefault(full_path, line_number)

            if normalized_path in ambiguous_paths:
                return
            if normalized_path in line_lookup and line_lookup[normalized_path] != line_number:
                ambiguous_paths.add(normalized_path)
                line_lookup.pop(normalized_path, None)
                return
            line_lookup.setdefault(normalized_path, line_number)

        def end_element(name: str):
            if sibling_counts:
                sibling_counts.pop()
            if stack:
                stack.pop()

        parser.StartElementHandler = start_element
        parser.EndElementHandler = end_element

        with open(xml_path, "rb") as handle:
            parser.Parse(handle.read(), True)

        return line_lookup

    @staticmethod
    def _format_schema_errors(xml_path: str, errors) -> list[str]:
        try:
            line_lookup = UnitParser._build_xml_line_lookup(xml_path)
        except Exception:
            line_lookup = {}

        formatted_errors = []
        for error in errors:
            location = getattr(error, "path", None) or "/"
            reason = getattr(error, "reason", None) or str(error)
            line_number = line_lookup.get(location)
            if line_number is not None:
                formatted_errors.append(f"{xml_path}: line {line_number}: {location}: {reason}")
            else:
                formatted_errors.append(f"{xml_path}: {location}: {reason}")
        return formatted_errors

    @staticmethod
    def _build_validation_alert(validation_errors: list[str]) -> str | None:
        if not validation_errors:
            return None

        unit_count = len({error.split(":", 1)[0] for error in validation_errors})
        noun = "file" if unit_count == 1 else "files"
        verb = "was" if unit_count == 1 else "were"
        return (
            f"Errors in units detected. {unit_count} XML {noun} failed validation and {verb} not loaded. "
            "Run create_soln_pkg to obtain a full error report."
        )

    @classmethod
    def validate_config_file(cls, config_path: str) -> list[str]:
        schema = cls._load_schema("llmgrader_config.xsd")
        return cls._format_schema_errors(config_path, list(schema.iter_errors(config_path)))

    @classmethod
    def validate_unit_file(cls, unit_path: str) -> list[str]:
        schema = cls._load_schema("unit.xsd")
        schema_errors = cls._format_schema_errors(unit_path, list(schema.iter_errors(unit_path)))

        try:
            root = ET.parse(unit_path).getroot()
        except Exception as exc:
            return [f"{unit_path}: /: Failed to parse XML: {exc}"]

        authoring_errors, _ = cls._validate_unit_authoring_conventions(
            root,
            source_label=unit_path,
            workspace_root=None,
        )
        if schema_errors:
            return schema_errors + authoring_errors

        return cls._validate_unit_semantics(unit_path, root) + authoring_errors

    @classmethod
    def validate_unit_text(cls, unit_xml: str, *, workspace_root: str | None = None) -> dict:
        try:
            root = ET.fromstring(unit_xml)
        except ET.ParseError as exc:
            return {
                "valid": False,
                "errors": [f"Failed to parse XML: {exc}"],
                "warnings": [],
            }

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir) / "candidate_unit.xml"
            temp_path.write_text(unit_xml, encoding="utf-8")
            parser_errors = [
                error.replace(str(temp_path), "<unit_xml>")
                for error in cls.validate_unit_file(str(temp_path))
            ]

        authoring_errors, authoring_warnings = cls._validate_unit_authoring_conventions(
            root,
            source_label="<unit_xml>",
            workspace_root=workspace_root,
        )
        errors = parser_errors + [error for error in authoring_errors if error not in parser_errors]

        return {
            "valid": not errors,
            "errors": errors,
            "warnings": authoring_warnings,
        }

    @staticmethod
    def _validate_package_destination(destination_path: str) -> str | None:
        normalized = (destination_path or "").strip().replace("\\", "/")
        if not normalized:
            return "Destination path must not be empty."

        pure_path = PurePosixPath(normalized)
        if pure_path.is_absolute() or re.match(r"^[A-Za-z]:/", normalized):
            return "Destination path must be relative to the package root."

        if any(part == ".." for part in pure_path.parts):
            return "Destination path must not contain '..'."

        return None

    @staticmethod
    def _question_path(qtag: str) -> str:
        return f"/unit/question[@qtag='{qtag}']"

    @staticmethod
    def _parse_question_parts_for_validation(question: ET.Element) -> list[dict]:
        parts: list[dict] = []
        parts_elem = question.find("parts")
        if parts_elem is None:
            return parts

        for part in parts_elem.findall("part"):
            part_id = part.get("id")
            part_label_elem = part.find("part_label")
            points_elem = part.find("points")

            if part_label_elem is not None and part_label_elem.text:
                part_label = part_label_elem.text.strip()
            elif part_id:
                part_label = part_id
            else:
                part_label = "all"

            points = 0.0
            if points_elem is not None and points_elem.text:
                try:
                    points = float(points_elem.text.strip())
                except ValueError:
                    points = 0.0
            elif part.get("points"):
                try:
                    points = float(part.get("points"))
                except ValueError:
                    points = 0.0

            parts.append({"part_label": part_label, "points": points})

        return parts

    @staticmethod
    def is_feedback_only(rubric_item: ET.Element) -> bool:
        """True for an item marked ``scored="false"``: graded for feedback, worth no points."""
        return (rubric_item.get("scored") or "").strip().lower() in {"false", "0"}

    @staticmethod
    def _parse_partial_credit_for_validation(question: ET.Element) -> bool:
        partial_credit_elem = question.find("partial_credit")
        if partial_credit_elem is not None and partial_credit_elem.text:
            return partial_credit_elem.text.strip().lower() == "true"
        return False

    @staticmethod
    def _parse_rubric_items_for_validation(question: ET.Element) -> list[dict]:
        rubric_items: list[dict] = []
        rubrics_elem = question.find("rubrics")
        if rubrics_elem is None:
            return rubric_items

        for rubric_item in rubrics_elem.findall("item"):
            item_id = (rubric_item.get("id") or "").strip() or "(unnamed rubric item)"
            part = (rubric_item.get("part") or "").strip()
            if not part:
                part_elem = rubric_item.find("part")
                if part_elem is not None and part_elem.text:
                    part = part_elem.text.strip()
            if not part:
                part = "all"

            point_adjustment = None
            point_adjustment_attr = rubric_item.get("point_adjustment")
            if point_adjustment_attr is not None:
                try:
                    point_adjustment = float(point_adjustment_attr)
                except (TypeError, ValueError):
                    point_adjustment = None

            rubric_items.append(
                {
                    "id": item_id,
                    "part": part,
                    "point_adjustment": point_adjustment,
                    "scored": not UnitParser.is_feedback_only(rubric_item),
                }
            )

        return rubric_items

    @classmethod
    def _validate_unit_semantics(cls, unit_path: str, root: ET.Element) -> list[str]:
        validation_errors: list[str] = []

        for question in root.findall("question"):
            qtag = (question.get("qtag") or "").strip() or "(missing qtag)"
            question_path = cls._question_path(qtag)
            partial_credit = cls._parse_partial_credit_for_validation(question)
            parts = cls._parse_question_parts_for_validation(question)
            rubric_items = cls._parse_rubric_items_for_validation(question)
            has_rubrics = bool(rubric_items)

            rubric_total_elem = question.find("rubric_total")
            rubric_total = None
            if rubric_total_elem is not None and rubric_total_elem.text:
                rubric_total = rubric_total_elem.text.strip()

            effective_rubric_total = None
            if partial_credit and has_rubrics:
                effective_rubric_total = rubric_total or "sum_positive"

            multi_part = len(parts) > 1
            if not multi_part or effective_rubric_total not in {"sum_positive", "sum_negative"}:
                continue

            part_points = {part["part_label"]: float(part["points"]) for part in parts}

            for rubric_item in rubric_items:
                rubric_part = rubric_item["part"]
                rubric_id = rubric_item["id"]

                if not rubric_item["scored"]:
                    if rubric_part != "all" and rubric_part not in part_points:
                        validation_errors.append(
                            f"{unit_path}: {question_path}: rubric item '{rubric_id}' references unknown part '{rubric_part}'."
                        )
                    continue

                if rubric_part == "all":
                    validation_errors.append(
                        f"{unit_path}: {question_path}: rubric_total '{effective_rubric_total}' on a multi-part question does not allow rubric item '{rubric_id}' with part='all'."
                    )
                    continue

                if rubric_part not in part_points:
                    validation_errors.append(
                        f"{unit_path}: {question_path}: rubric item '{rubric_id}' references unknown part '{rubric_part}'."
                    )

            if effective_rubric_total != "sum_positive":
                continue

            positive_sums = {part_label: 0.0 for part_label in part_points}
            for rubric_item in rubric_items:
                rubric_part = rubric_item["part"]
                point_adjustment = rubric_item["point_adjustment"]
                if not rubric_item["scored"]:
                    continue
                if rubric_part in positive_sums and point_adjustment is not None and point_adjustment > 0:
                    positive_sums[rubric_part] += float(point_adjustment)

            for part_label, max_points in part_points.items():
                positive_sum = positive_sums.get(part_label, 0.0)
                if abs(positive_sum - max_points) > 1e-9:
                    validation_errors.append(
                        f"{unit_path}: {question_path}: rubric_total 'sum_positive' requires positive rubric items for part '{part_label}' to sum to {max_points}, but found {positive_sum}."
                    )

        validation_errors.extend(cls._validate_print_blocks(unit_path, root))
        return validation_errors

    @staticmethod
    def _validate_print_blocks(unit_path: str, root: ET.Element) -> list[str]:
        """A <print> block may list only this unit's questions, each once.

        The schema cannot see across elements, and an unknown qtag would
        otherwise drop a question from the printed exam without a word.
        """
        errors = []
        qtags = {(q.get("qtag") or "").strip() for q in root.findall("question")}
        for block in root.findall("print"):
            block_id = block.get("id") or ""
            seen: set[str] = set()
            for entry in block.findall("question"):
                qtag = (entry.get("qtag") or "").strip()
                if qtag not in qtags:
                    errors.append(f"{unit_path}: /unit/print[@id='{block_id}']: "
                                  f"question '{qtag}' is not a question in this unit.")
                elif qtag in seen:
                    errors.append(f"{unit_path}: /unit/print[@id='{block_id}']: "
                                  f"question '{qtag}' is listed twice.")
                seen.add(qtag)
        return errors

    @classmethod
    def _validate_unit_authoring_conventions(
        cls,
        root: ET.Element,
        *,
        source_label: str,
        workspace_root: str | None,
    ) -> tuple[list[str], list[str]]:
        errors: list[str] = []
        warnings: list[str] = []

        if root.tag != "unit":
            errors.append(f"{source_label}: /: Root element must be <unit>.")
            return errors, warnings

        unit_id = (root.get("id") or "").strip()
        if not unit_id:
            errors.append(f"{source_label}: /unit: Missing required unit id attribute on <unit>.")

        questions = root.findall("question")
        lab_errors, lab_warnings = lab_documents.unit_problems(root)
        errors += [f"{source_label}: {problem}" for problem in lab_errors]
        warnings += [f"{source_label}: {problem}" for problem in lab_warnings]

        if not questions:
            # A unit planned but not yet written: a course skeleton lists its
            # units before their questions exist.  Valid, so the course still
            # validates and builds; the portal leaves it out until it has one.
            warnings.append(f"{source_label}: /unit: {NO_QUESTIONS_WARNING}")
            return errors, warnings

        seen_qtags: set[str] = set()
        supported_tools = {"web_search", "repository"}

        for index, question in enumerate(questions, start=1):
            qtag = (question.get("qtag") or "").strip() or f"question[{index}]"
            question_path = cls._question_path(qtag)

            if qtag in seen_qtags:
                errors.append(f"{source_label}: {question_path}: Duplicate qtag '{qtag}'.")
            seen_qtags.add(qtag)

            question_text = (question.findtext("question_text") or "").strip()
            if not question_text:
                errors.append(f"{source_label}: {question_path}: Missing or empty <question_text>.")

            solution = element_text(question.find("solution"))
            if not solution:
                errors.append(f"{source_label}: {question_path}: Missing or empty <solution>.")

            partial_credit_text = (question.findtext("partial_credit") or "").strip().lower()
            partial_credit = partial_credit_text == "true"
            if partial_credit_text and partial_credit_text not in {"true", "false"}:
                errors.append(f"{source_label}: {question_path}: <partial_credit> must be 'true' or 'false'.")

            if (question.findtext("show_thinking") or "").strip().lower() == "true":
                hidden = rubric_hidden_in(question)
                warnings.append(f"{source_label}: {question_path}: "
                                + (THINKING_HIDDEN_WARNING if hidden else SHOW_THINKING_WARNING))

            tool_value = (question.findtext("tool") or "").strip()
            if tool_value and tool_value not in supported_tools:
                warnings.append(
                    f"{source_label}: {question_path}: Unsupported tool '{tool_value}'. The grader supports web_search and repository."
                )

            tool_values = {(t.text or "").strip() for t in question.findall("tool")}
            if "repository" in tool_values:
                # The model would get only the repository's tools, and nobody would know.
                if "web_search" in tool_values:
                    errors.append(f"{source_label}: {question_path}: has both <tool>repository</tool> and "
                                  "<tool>web_search</tool>. They do not work together yet. Remove one.")
                if question.find("submission") is not None:
                    errors.append(f"{source_label}: {question_path}: has both <submission> and <tool>repository</tool>. "
                                  "Remove <tool> to have the listed files graded, or <submission> if the files cannot "
                                  "be named in advance.")

            part_labels = cls._extract_part_labels_for_validation(question)
            rubric_ids: set[str] = set()
            feedback_only_ids: set[str] = set()
            rubrics_elem = question.find("rubrics")
            rubric_items = rubrics_elem.findall("item") if rubrics_elem is not None else []

            for rubric_index, rubric_item in enumerate(rubric_items, start=1):
                rubric_id = (rubric_item.get("id") or "").strip() or f"rubric[{rubric_index}]"
                rubric_path = f"{question_path}/rubrics/item[@id='{rubric_id}']"

                if rubric_id in rubric_ids:
                    errors.append(f"{source_label}: {rubric_path}: Duplicate rubric item id '{rubric_id}'.")
                rubric_ids.add(rubric_id)

                rubric_part = (rubric_item.get("part") or "").strip()
                if not rubric_part:
                    part_elem = rubric_item.find("part")
                    rubric_part = (part_elem.text or "").strip() if part_elem is not None and part_elem.text else "all"

                if rubric_part != "all" and rubric_part not in part_labels:
                    errors.append(f"{source_label}: {rubric_path}: References unknown part '{rubric_part}'.")

                # The grader renders the criteria table as "Part {part}: {display_text}",
                # so a display_text that opens with its own part label comes out doubled.
                if rubric_part != "all":
                    display_text = (rubric_item.findtext("display_text") or "").strip()
                    repeated = re.match(
                        rf"parts?\s*\(?{re.escape(rubric_part)}\)?\s*[:.\-–]",
                        display_text,
                        re.IGNORECASE,
                    )
                    if repeated:
                        warnings.append(
                            f"{source_label}: {rubric_path}: <display_text> starts with "
                            f"'{repeated.group(0)}'; the grader already prefixes the part, so this "
                            f"renders as 'Part {rubric_part}: Part {rubric_part}: ...'. Drop the label."
                        )

                scored_attr = rubric_item.get("scored")
                if scored_attr is not None and scored_attr.strip().lower() not in {"true", "false", "1", "0"}:
                    errors.append(f"{source_label}: {rubric_path}: scored must be 'true' or 'false'.")

                if cls.is_feedback_only(rubric_item):
                    feedback_only_ids.add(rubric_id)
                    if not element_text(rubric_item.find("condition")):
                        errors.append(
                            f"{source_label}: {rubric_path}: A feedback-only item needs a <condition> saying what to analyze."
                        )
                    for attr_name in ("point_adjustment", "condition_type", "action"):
                        if rubric_item.get(attr_name) is not None:
                            errors.append(
                                f"{source_label}: {rubric_path}: {attr_name} has no meaning on a feedback-only item (scored='false'); remove it."
                            )
                    continue

                if partial_credit:
                    if rubric_item.get("point_adjustment") is None:
                        errors.append(
                            f"{source_label}: {rubric_path}: Partial-credit rubric items should include point_adjustment."
                        )
                    if rubric_item.get("condition_type") is not None:
                        warnings.append(
                            f"{source_label}: {rubric_path}: condition_type is ignored for partial-credit rubric items."
                        )
                    if rubric_item.get("action") is not None:
                        warnings.append(
                            f"{source_label}: {rubric_path}: action is ignored for partial-credit rubric items."
                        )
                else:
                    if rubric_item.get("point_adjustment") is not None:
                        warnings.append(
                            f"{source_label}: {rubric_path}: point_adjustment is ignored for binary rubric items."
                        )
                    condition_type = (rubric_item.get("condition_type") or "").strip().lower()
                    if condition_type not in {"positive", "negative"}:
                        warnings.append(
                            f"{source_label}: {rubric_path}: Binary rubric items should set condition_type to 'positive' or 'negative'."
                        )
                    action = (rubric_item.get("action") or "").strip().lower()
                    if action not in {"fail", "feedback"}:
                        warnings.append(
                            f"{source_label}: {rubric_path}: Binary rubric items should set action to 'fail' or 'feedback'."
                        )

            rubric_total = (question.findtext("rubric_total") or "").strip()
            if rubric_total and not rubric_items:
                warnings.append(f"{source_label}: {question_path}: rubric_total is ignored when there are no rubric items.")
            if rubric_total and not partial_credit:
                warnings.append(f"{source_label}: {question_path}: rubric_total is ignored on non-partial-credit questions.")

            if rubrics_elem is not None:
                for group_index, group_elem in enumerate(rubrics_elem.findall("group"), start=1):
                    group_path = f"{question_path}/rubrics/group[{group_index}]"
                    group_type = (group_elem.get("type") or "").strip()
                    if group_type != "one_of":
                        warnings.append(
                            f"{source_label}: {group_path}: Unsupported group type '{group_type or '(missing)'}'; only one_of is supported."
                        )
                        continue

                    valid_ids: list[str] = []
                    seen_group_ids: set[str] = set()
                    for child in group_elem.findall("id"):
                        child_id = (child.text or "").strip()
                        if not child_id:
                            warnings.append(f"{source_label}: {group_path}: Empty rubric group id is ignored.")
                            continue
                        if child_id in seen_group_ids:
                            warnings.append(
                                f"{source_label}: {group_path}: Duplicate rubric group id '{child_id}' is ignored."
                            )
                            continue
                        seen_group_ids.add(child_id)
                        if child_id not in rubric_ids:
                            warnings.append(
                                f"{source_label}: {group_path}: Unknown rubric id '{child_id}' is ignored."
                            )
                            continue
                        if child_id in feedback_only_ids:
                            errors.append(
                                f"{source_label}: {group_path}: '{child_id}' is feedback-only (scored='false') and cannot be in a one_of group, which chooses between scored items."
                            )
                            continue
                        valid_ids.append(child_id)

                    if len(valid_ids) < 2:
                        warnings.append(
                            f"{source_label}: {group_path}: one_of groups should contain at least two valid rubric ids."
                        )

            if workspace_root:
                warnings.extend(
                    cls._warn_pkg_asset_references_for_validation(
                        question,
                        question_path=question_path,
                        source_label=source_label,
                        workspace_root=workspace_root,
                    )
                )

        return errors, warnings

    @staticmethod
    def _extract_part_labels_for_validation(question: ET.Element) -> set[str]:
        part_labels: set[str] = set()
        parts_elem = question.find("parts")
        if parts_elem is None:
            return part_labels

        for part_elem in parts_elem.findall("part"):
            part_label = (part_elem.findtext("part_label") or "").strip()
            if not part_label:
                part_label = (part_elem.get("id") or "").strip() or "all"
            part_labels.add(part_label)

        return part_labels

    @staticmethod
    def _warn_pkg_asset_references_for_validation(
        question: ET.Element,
        *,
        question_path: str,
        source_label: str,
        workspace_root: str,
    ) -> list[str]:
        warnings: list[str] = []
        root = Path(workspace_root).expanduser().resolve()
        if not root.exists():
            return warnings

        for elem_name in ["question_text", "solution", "slide_question", "slide_solution"]:
            elem = question.find(elem_name)
            text = ET.tostring(elem, encoding="unicode") if elem is not None else ""
            if "/pkg_assets/" in text:
                config_path = root / "llmgrader_config.xml"
                if not config_path.exists():
                    warnings.append(
                        f"{source_label}: {question_path}: Found /pkg_assets/ reference in <{elem_name}> but no llmgrader_config.xml exists under the workspace root for cross-checking."
                    )
        return warnings

    @classmethod
    def validate_course_package_config(cls, config_path: str) -> list[str]:
        config_path = os.path.abspath(config_path)
        validation_errors = cls.validate_config_file(config_path)
        if validation_errors:
            return validation_errors

        try:
            config_root = ET.parse(config_path).getroot()
        except Exception as exc:
            return [f"{config_path}: /: Failed to parse XML: {exc}"]

        units_elem = config_root.find("units")
        if units_elem is None:
            return [f"{config_path}: /llmgrader: Missing <units> section."]

        config_dir = os.path.dirname(config_path)
        collected_errors: list[str] = cls._unit_id_errors(config_path, units_elem)
        for unit_elem in units_elem.findall("unit"):
            unit_name = unit_elem.findtext("name") or "(unnamed unit)"
            source_path = unit_elem.findtext("source")
            destination_path = unit_elem.findtext("destination")

            if not source_path:
                if destination_path:
                    source_path = destination_path
                else:
                    collected_errors.append(
                        f"{config_path}: /llmgrader/units: Unit '{unit_name}' is missing both <source> and <destination>."
                    )
                    continue

            xml_path = os.path.abspath(os.path.join(config_dir, source_path))
            if not os.path.exists(xml_path):
                collected_errors.append(f"{xml_path}: /: File referenced by unit '{unit_name}' does not exist.")
                continue

            collected_errors.extend(cls.validate_unit_file(xml_path))
            collected_errors.extend(
                lab_documents.file_problems(Path(xml_path), default_root=Path(config_dir))[0])

        assets_elem = config_root.find("assets")
        if assets_elem is None:
            return collected_errors

        for asset_index, asset_elem in enumerate(assets_elem.findall("asset"), start=1):
            source_path = (asset_elem.findtext("source") or "").strip()
            destination_path = (asset_elem.findtext("destination") or "").strip()
            asset_label = destination_path or f"asset[{asset_index}]"

            if not source_path:
                collected_errors.append(
                    f"{config_path}: /llmgrader/assets/asset[{asset_index}]: Asset '{asset_label}' is missing <source>."
                )
                continue

            destination_error = cls._validate_package_destination(destination_path)
            if destination_error:
                collected_errors.append(
                    f"{config_path}: /llmgrader/assets/asset[{asset_index}]: Asset '{asset_label}' has invalid <destination>: {destination_error}"
                )

            asset_source_path = os.path.abspath(os.path.join(config_dir, source_path))
            if not os.path.exists(asset_source_path):
                collected_errors.append(
                    f"{asset_source_path}: /: Asset source referenced by '{asset_label}' does not exist."
                )

        return collected_errors

    @staticmethod
    def _unit_id_errors(config_path: str, units_elem: ET.Element) -> list[str]:
        """A unit <id> must mean one unit: not repeated, and not what another
        unit's name gives as a slug, which would silently take over its links."""
        units = [((u.findtext("id") or "").strip(), (u.findtext("name") or "").strip())
                 for u in units_elem.findall("unit")]
        errors = []
        seen: dict[str, str] = {}
        for unit_id, name in units:
            if not unit_id:
                continue
            where = f"{config_path}: /llmgrader/units: Unit '{name}'"
            if unit_id in seen:
                errors.append(f"{where} has the <id> '{unit_id}', which '{seen[unit_id]}' already has.")
            seen.setdefault(unit_id, name)
            for _, other in units:
                if other != name and slugify(other) == unit_id:
                    errors.append(f"{where} has the <id> '{unit_id}', which is also how links "
                                  f"name '{other}'.")
        return errors

    def _resolve_solution_package_path(self) -> str:
        """Where this parser's package lives.

        An explicit soln_pkg wins.  Otherwise the path is derived from the
        storage root, and *course_id* decides the layout: with one, the
        per-course <storage>/courses/<id>/soln_pkg that CourseRegistry owns;
        without one, the single-course <storage>/soln_pkg this portal used
        before the registry existed.
        """
        if self.soln_pkg is not None:
            soln_pkg_path = self.soln_pkg
        else:
            storage_root = os.environ.get("LLMGRADER_STORAGE_PATH")

            if storage_root:
                root = storage_root
            else:
                root = os.path.join(os.getcwd(), "local_data")
                os.makedirs(root, exist_ok=True)

            if self.course_id:
                soln_pkg_path = os.path.join(root, "courses", self.course_id, "soln_pkg")
            else:
                soln_pkg_path = os.path.join(root, "soln_pkg")

        soln_pkg_path = os.path.abspath(soln_pkg_path)
        os.makedirs(soln_pkg_path, exist_ok=True)
        return soln_pkg_path

    def _log_question_warning(self, log, unit_name: str, qtag: str, message: str):
        log.write(f"Warning: question {qtag} in unit {unit_name} {message}\n")

    def _parse_rubric_total(
        self,
        question: ET.Element,
        *,
        partial_credit: bool,
        has_rubrics: bool,
        unit_name: str,
        qtag: str,
        log,
    ) -> str | None:
        rubric_total_elem = question.find("rubric_total")
        rubric_total = None
        if rubric_total_elem is not None and rubric_total_elem.text:
            rubric_total = rubric_total_elem.text.strip()

        allowed_values = {"sum_positive", "sum_negative", "flexible"}
        if rubric_total and rubric_total not in allowed_values:
            self._log_question_warning(
                log,
                unit_name,
                qtag,
                f"has invalid rubric_total '{rubric_total}'; defaulting to 'sum_positive'.",
            )
            rubric_total = None

        if not has_rubrics:
            if rubric_total is not None:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    "defines rubric_total without any rubrics; ignoring it.",
                )
            return None

        if not partial_credit:
            if rubric_total is not None:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    "defines rubric_total on a non-partial-credit question; ignoring it.",
                )
            return None

        return rubric_total or "sum_positive"

    def _parse_rubric_item(
        self,
        rubric_item: ET.Element,
        *,
        partial_credit: bool,
        unit_name: str,
        qtag: str,
        log,
    ) -> tuple[str | None, dict | None]:
        item_id = (rubric_item.get("id") or "").strip()
        if not item_id:
            self._log_question_warning(log, unit_name, qtag, "has rubric item without an id; ignoring.")
            return None, None

        feedback_only = self.is_feedback_only(rubric_item)
        allowed_attrs = {"id", "part", "scored"}
        if feedback_only:
            pass
        elif partial_credit:
            allowed_attrs.update({"point_adjustment"})
        else:
            allowed_attrs.update({"condition_type", "action"})

        for attr_name in sorted(rubric_item.attrib):
            if attr_name not in allowed_attrs:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    f"has rubric item {item_id} with unexpected attribute '{attr_name}'; ignoring it.",
                )

        allowed_child_tags = {"display_text", "condition", "notes", "part"}
        for child in rubric_item:
            if child.tag not in allowed_child_tags:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    f"has rubric item {item_id} with unexpected element <{child.tag}>; ignoring it.",
                )

        part = (rubric_item.get("part") or "").strip()
        if not part:
            part_elem = rubric_item.find("part")
            if part_elem is not None and part_elem.text:
                part = part_elem.text.strip()
        if not part:
            part = "all"

        condition_elem = rubric_item.find("condition")
        condition = element_text(condition_elem)

        display_text_elem = rubric_item.find("display_text")
        display_text = element_text(display_text_elem)
        if not display_text:
            display_text = condition

        notes_elem = rubric_item.find("notes")
        notes = element_text(notes_elem)

        rubric_data = {
            "condition": condition,
            "display_text": display_text,
            "notes": notes,
            "part": part,
        }

        if feedback_only:
            # Graded for its analysis alone: no points, no pass/fail, so none of the
            # scoring attributes apply and the dict carries none of them.
            rubric_data["scored"] = False
            return item_id, rubric_data

        if partial_credit:
            if rubric_item.get("condition_type") is not None:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    f"has partial-credit rubric item {item_id} with attribute 'condition_type', which is only used for binary grading; ignoring it.",
                )
            if rubric_item.get("action") is not None:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    f"has partial-credit rubric item {item_id} with attribute 'action', which is only used for binary grading; ignoring it.",
                )

            point_adjustment_attr = rubric_item.get("point_adjustment")
            if point_adjustment_attr is None:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    f"has partial-credit rubric item {item_id} without a point_adjustment; using 0.0.",
                )
                point_adjustment = 0.0
            else:
                try:
                    point_adjustment = float(point_adjustment_attr)
                except (TypeError, ValueError):
                    self._log_question_warning(
                        log,
                        unit_name,
                        qtag,
                        f"has partial-credit rubric item {item_id} with invalid point adjustment '{point_adjustment_attr}'; using 0.0.",
                    )
                    point_adjustment = 0.0

            rubric_data["point_adjustment"] = point_adjustment
        else:
            if rubric_item.get("point_adjustment") is not None:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    f"has binary rubric item {item_id} with point_adjustment, which is only used for partial-credit grading; ignoring it.",
                )

            condition_type = (rubric_item.get("condition_type") or "").strip().lower()
            if condition_type not in {"positive", "negative"}:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    f"has binary rubric item {item_id} with missing or invalid condition_type; defaulting to 'positive'.",
                )
                condition_type = "positive"

            action = (rubric_item.get("action") or "").strip().lower()
            if action not in {"fail", "feedback"}:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    f"has binary rubric item {item_id} with missing or invalid action; defaulting to 'fail'.",
                )
                action = "fail"

            rubric_data["condition_type"] = condition_type
            rubric_data["action"] = action

        return item_id, rubric_data

    def _parse_rubric_groups(
        self,
        rubrics_elem: ET.Element,
        rubric_ids: set[str],
        *,
        unit_name: str,
        qtag: str,
        log,
    ) -> list[dict]:
        groups: list[dict] = []

        for group_elem in rubrics_elem.findall("group"):
            for attr_name in sorted(group_elem.attrib):
                if attr_name != "type":
                    self._log_question_warning(
                        log,
                        unit_name,
                        qtag,
                        f"has rubric group with unexpected attribute '{attr_name}'; ignoring it.",
                    )

            group_type = (group_elem.get("type") or "").strip()
            if not group_type:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    "has rubric group without a type; ignoring it.",
                )
                continue

            if group_type != "one_of":
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    f"has rubric group with unsupported type '{group_type}'; ignoring it.",
                )
                continue

            group_ids: list[str] = []
            for child in group_elem:
                if child.tag != "id":
                    self._log_question_warning(
                        log,
                        unit_name,
                        qtag,
                        f"has rubric group of type '{group_type}' with unexpected element <{child.tag}>; ignoring it.",
                    )
                    continue

                child_id = (child.text or "").strip()
                if not child_id:
                    self._log_question_warning(
                        log,
                        unit_name,
                        qtag,
                        f"has rubric group of type '{group_type}' with an empty <id>; ignoring it.",
                    )
                    continue
                if child_id in group_ids:
                    self._log_question_warning(
                        log,
                        unit_name,
                        qtag,
                        f"has rubric group of type '{group_type}' with duplicate id '{child_id}'; ignoring the duplicate.",
                    )
                    continue
                if child_id not in rubric_ids:
                    self._log_question_warning(
                        log,
                        unit_name,
                        qtag,
                        f"has rubric group of type '{group_type}' referencing unknown rubric id '{child_id}'; ignoring that reference.",
                    )
                    continue
                group_ids.append(child_id)

            if len(group_ids) < 2:
                self._log_question_warning(
                    log,
                    unit_name,
                    qtag,
                    f"has rubric group of type '{group_type}' with fewer than two valid ids; ignoring it.",
                )
                continue

            groups.append({"type": group_type, "ids": group_ids})

        return groups

    def _scope_pkg_asset_urls(self, html: str) -> str:
        """Prefix ``/pkg_assets/`` URLs in served HTML with this course.

        Question and solution HTML carry ``/pkg_assets/<path>`` image URLs that
        the browser fetches back.  Unprefixed, they resolve against whichever
        course the server happens to look up -- so course A's figure can be
        served out of course B's package, silently and as a wrong picture
        rather than an error (plans/multicourse.md, decision 6).

        Done here rather than in the front end because there is one parser and
        several renderers, and because it keeps the HTML the server sends
        self-contained.

        No course id (a loose unit file, the authoring tools) leaves the URLs
        alone: there is nothing to scope them to.
        """
        if not html or not self.course_id or "/pkg_assets/" not in html:
            return html
        return html.replace("/pkg_assets/", f"/c/{self.course_id}/pkg_assets/")

    #: The image types a grading model accepts.  The page can show anything a
    #: browser can, SVG included, but a model rejects the whole request over one
    #: image it cannot read (OpenAI: "400 unsupported image format"), so a figure
    #: outside this set is left out of what the model is sent.
    MODEL_IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"})

    _IMG_SRC_RE = re.compile(r'<img\b[^>]*\bsrc=["\']([^"\']+)["\']', re.IGNORECASE)

    @staticmethod
    def image_mime_type(src: str) -> str:
        """The MIME type of an ``<img>`` src: a data URI's declared type, or the
        file extension's."""
        if src.startswith("data:"):
            return src[len("data:"):].split(";", 1)[0].split(",", 1)[0].lower()
        ext = os.path.splitext(src.split("?", 1)[0])[1].lower()
        # Explicit for the types that matter: mimetypes depends on the
        # platform's registry, and Windows may not know .webp.
        return {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml"}.get(ext) \
            or mimetypes.guess_type(f"x{ext}")[0] or "application/octet-stream"

    @classmethod
    def model_unreadable_images(cls, html: str) -> list[str]:
        """The ``<img>`` srcs in *html* that a grading model cannot read."""
        return [src for src in cls._IMG_SRC_RE.findall(html or "")
                if cls.image_mime_type(src) not in cls.MODEL_IMAGE_TYPES]

    @staticmethod
    def _extract_solution_images(solution_html: str, soln_pkg_path: str, xml_path: str, log) -> list[str]:
        """Extract images from solution HTML and return them as base64 data URIs.

        Handles three kinds of ``src`` values found in ``<img>`` tags:

        * ``data:`` URIs — passed through unchanged.
        * ``/pkg_assets/<path>`` absolute URLs — resolved to
          ``<soln_pkg_path>/<path>`` on disk.
        * Relative paths — resolved relative to the directory that contains
          ``xml_path``.

        Files that cannot be found are skipped with a warning logged to
        ``log``.  So is any image a model cannot read (an SVG, say: see
        ``MODEL_IMAGE_TYPES``): it stays on the page, but sending it would fail
        every grade of the question.  ``create_soln_pkg`` warns about these.
        """
        srcs = UnitParser._IMG_SRC_RE.findall(solution_html)

        data_uris: list[str] = []
        xml_dir = os.path.dirname(os.path.abspath(xml_path))

        for src in srcs:
            mime_type = UnitParser.image_mime_type(src)
            if mime_type not in UnitParser.MODEL_IMAGE_TYPES:
                log.write(f"Warning: solution image {src[:80]} is {mime_type}, which a grading "
                          "model cannot read; it is shown on the page but not sent for grading. "
                          "Export it as PNG.\n")
                continue

            # Already a data URI — use as-is.
            if src.startswith("data:"):
                data_uris.append(src)
                continue

            # Resolve the file path.
            if src.startswith("/pkg_assets/"):
                relative = src[len("/pkg_assets/"):]
                file_path = os.path.join(soln_pkg_path, relative)
            else:
                file_path = os.path.join(xml_dir, src)

            file_path = os.path.normpath(file_path)

            if not os.path.isfile(file_path):
                log.write(f"Warning: solution image not found, skipping: {file_path}\n")
                continue

            try:
                with open(file_path, "rb") as fh:
                    encoded = base64.b64encode(fh.read()).decode("ascii")
                data_uris.append(f"data:{mime_type};base64,{encoded}")
            except OSError as exc:
                log.write(f"Warning: could not read solution image {file_path}: {exc}\n")

        return data_uris

    @staticmethod
    def _add_lab_fields(question_dict: dict, question: ET.Element, documents: dict[str, dict]) -> None:
        """What a lab adds to a question (plans/lab_documents.md).

        References become the labels that the prompt gives the files, and the
        documents referred to come with the question.  An ordinary question is
        left exactly as it was.
        """
        submission = lab_documents.read_submission(question)
        if submission is not None:
            question_dict["submission"] = submission
        refs = lab_documents.question_refs(question)
        used, given = lab_documents.question_documents(question, documents)
        if used:
            question_dict["documents"] = used
        if given:
            question_dict["given_files"] = given
        level = (question.find("solution").get("mcp") if question.find("solution") is not None else None)
        if level:
            question_dict["solution_mcp"] = level
        if not refs:
            return
        for name in ("solution", "grading_notes"):
            question_dict[name] = lab_documents.replace_refs(question_dict[name])
        for item in question_dict["rubrics"].values():
            for name in ("condition", "notes", "display_text"):
                item[name] = lab_documents.replace_refs(item[name])

    def _parse_unit_file(
        self, name: str, xml_path: str, soln_pkg_path: str, log, validation_errors: list[str]
    ) -> tuple[dict, dict] | None:
        """One unit file's questions and metadata, or None if it does not load.

        Shared by ``parse`` (the units llmgrader_config.xml lists) and
        ``parse_unit_files`` (the course MCP's units, which it does not).
        Problems are appended to *validation_errors* and written to *log*.
        """
        log.write(f"Processing unit: {name}\n")
        log.write(f"  XML file: {xml_path}\n")

        if not os.path.exists(xml_path):
            error = f"{xml_path}: /: File does not exist."
            validation_errors.append(error)
            log.write(f"Validation error: {error}\n")
            return None

        unit_validation_errors = self.validate_unit_file(xml_path)
        if unit_validation_errors:
            validation_errors.extend(unit_validation_errors)
            log.write(f"Skipping unit {name}: XML schema validation failed.\n")
            for error in unit_validation_errors:
                log.write(f"Validation error: {error}\n")
            return None

        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
        except Exception as exc:
            error = f"{xml_path}: /: Failed to parse XML: {exc}"
            validation_errors.append(error)
            log.write(f"Validation error: {error}\n")
            return None

        if not root.findall("question"):
            # Planned but not written yet: not an error, and nothing to show.
            log.write(f"Skipping unit {name}: no questions yet.\n")
            return None

        digitalsign_elem = root.find("digitalsign")
        digitalsign = (
            digitalsign_elem is not None
            and (digitalsign_elem.text or "").strip().lower() == "true"
        )
        metadata = {
            "digitalsign": digitalsign,
            # plans/exam_units.md, decision 1.  Reported by the course MCP;
            # the grader ignores both.
            "unit_type": (root.get("unit_type") or "").strip() or DEFAULT_UNIT_TYPE,
            "semester": (root.get("semester") or "").strip(),
        }

        try:
            documents = lab_documents.load_package_documents(root, xml_path, soln_pkg_path)
            checks = lab_documents.load_checks(root, xml_path, soln_pkg_path)
            # With one question, there is nothing for --part to tell apart.
            has_parts = len(lab_documents.lab_parts(root)) > 1
        except lab_documents.DocumentError as exc:
            error = f"{xml_path}: /unit/documents: {exc}"
            validation_errors.append(error)
            log.write(f"Validation error: {error}\n")
            return None

        unit_dict = {}

        for question in root.findall("question"):
            qtag = question.get("qtag")
            if not qtag:
                log.write(f"Skipping question in unit {name}: missing qtag attribute\n")
                continue

            preferred_model = question.get("preferred_model", "")
            if preferred_model and resolve_preferred_model(
                preferred_model, qtag=qtag
            ) is None:
                # Warn, never fail: the unit still loads and the
                # grader falls back to DEFAULT_MODEL_SIMPLE. Deliberately
                # not a validation_error -- that raises a banner
                # saying the file failed validation and was not
                # loaded, which would not be true.
                log.write(
                    f"[WARN] Question '{qtag}' in unit {name}: "
                    f"preferred_model '{preferred_model}' is not a tier "
                    f"name or a known model; grading will use the "
                    f"default model.\n"
                )

            question_text_elem = question.find("question_text")
            question_text = element_text(question_text_elem)

            solution_elem = question.find("solution")
            solution = element_text(solution_elem)
            # Extract first: the extractor resolves the unprefixed
            # /pkg_assets/ form against the package on disk, and it
            # has no business knowing about URLs.
            solution_images = self._extract_solution_images(solution, soln_pkg_path, xml_path, log)
            solution = self._scope_pkg_asset_urls(solution)
            question_text = self._scope_pkg_asset_urls(question_text)

            grading_notes_elem = question.find("grading_notes")
            grading_notes = element_text(grading_notes_elem)

            # What an AI may vary when making practice variants.
            # Ignored by the grader; served by the course MCP's
            # get_question (plans/course_mcp.md, decision 11).
            variation_elem = question.find("variation_guidance")
            variation_guidance = element_text(variation_elem)

            required_elem = question.find("required")
            if required_elem is None:
                required_elem = question.find("grade")
            if required_elem is not None and required_elem.text:
                required = required_elem.text.strip().lower() == "true"
            else:
                required = True

            partial_credit_elem = question.find("partial_credit")
            if partial_credit_elem is not None and partial_credit_elem.text:
                partial_credit = partial_credit_elem.text.strip().lower() == "true"
            else:
                partial_credit = False

            show_thinking = (question.findtext("show_thinking") or "").strip().lower() == "true"

            tools = []
            for tool_elem in question.findall("tool"):
                if tool_elem.text is None:
                    continue
                tool_name = tool_elem.text.strip()
                if not tool_name:
                    continue
                if tool_name not in self.supported_tools:
                    log.write(
                        f"Warning: question {qtag} in unit {name} requested unsupported tool '{tool_name}'; ignoring.\n"
                    )
                    continue
                tools.append(tool_name)

            rubrics = {}
            rubric_groups = []
            rubrics_elem = question.find("rubrics")
            if rubrics_elem is not None:
                for child in rubrics_elem:
                    if child.tag not in {"item", "group"}:
                        self._log_question_warning(
                            log,
                            name,
                            qtag,
                            f"has unexpected element <{child.tag}> inside <rubrics>; ignoring it.",
                        )

                for rubric_item in rubrics_elem.findall("item"):
                    item_id, rubric_data = self._parse_rubric_item(
                        rubric_item,
                        partial_credit=partial_credit,
                        unit_name=name,
                        qtag=qtag,
                        log=log,
                    )
                    if item_id is None or rubric_data is None:
                        continue
                    rubrics[item_id] = rubric_data

                rubric_groups = self._parse_rubric_groups(
                    rubrics_elem,
                    set(rubrics.keys()),
                    unit_name=name,
                    qtag=qtag,
                    log=log,
                )

            rubric_total = self._parse_rubric_total(
                question,
                partial_credit=partial_credit,
                has_rubrics=bool(rubrics),
                unit_name=name,
                qtag=qtag,
                log=log,
            )

            parts = []
            parts_elem = question.find("parts")
            if parts_elem is not None:
                for part in parts_elem.findall("part"):
                    part_id = part.get("id")
                    part_label_elem = part.find("part_label")
                    points_elem = part.find("points")

                    if part_label_elem is not None and part_label_elem.text:
                        part_label = part_label_elem.text.strip()
                    elif part_id:
                        part_label = part_id
                    else:
                        part_label = "all"

                    if points_elem is not None and points_elem.text:
                        try:
                            points = float(points_elem.text.strip())
                        except ValueError:
                            points = 0.0
                    elif part.get("points"):
                        try:
                            points = float(part.get("points"))
                        except ValueError:
                            points = 0.0
                    else:
                        points = 0.0

                    parts.append({"part_label": part_label, "points": points})

            question_dict = {
                "qtag": qtag,
                "question_text": question_text,
                "solution": solution,
                "solution_images": solution_images,
                "grading_notes": grading_notes,
                "variation_guidance": variation_guidance,
                "parts": parts,
                "required": required,
                "partial_credit": partial_credit,
                "show_thinking": show_thinking,
                "tools": tools,
                "rubrics": rubrics,
                "rubric_total": rubric_total,
                "rubric_groups": rubric_groups,
                "preferred_model": preferred_model,
            }
            if rubric_hidden_in(question):
                question_dict["rubric_student"] = AFTER_GRADING
            self._add_lab_fields(question_dict, question, documents)
            if has_parts and "submission" in question_dict:
                question_dict["submission"]["part"] = lab_documents.part_id(question)
            if qtag in checks:
                question_dict["checks"] = checks[qtag]

            unit_dict[qtag] = question_dict

        required_fields = [
            "qtag",
            "question_text",
            "solution",
            "grading_notes",
            "parts",
            "required",
        ]

        valid_questions = {}
        for qtag, qdict in unit_dict.items():
            missing_fields = [field for field in required_fields if field not in qdict]
            if missing_fields:
                log.write(
                    f"Skipping question {qtag} in unit {name}: missing required fields: {missing_fields}\n"
                )
                continue
            valid_questions[qtag] = qdict

        unit_dict = valid_questions

        if len(unit_dict) == 0:
            log.write(f"Skipping unit {name}: no valid questions found\n")
            return None

        log.write(f"Unit {name} successfully loaded with questions:\n")
        for qtag in unit_dict:
            log.write(f"  qtag={qtag} \n")

        return unit_dict, metadata

    def parse_unit_files(self, entries: list[tuple[str, str]]) -> tuple[dict, dict, list[str]]:
        """Parse unit files that no llmgrader_config.xml lists.

        *entries* is ``[(name, path), ...]``, each path relative to the
        package.  The course MCP's own units (plans/exam_units.md, decision 3)
        come through here: the same parsing as ``parse``, so they reach the
        tools in the same shape.  Returns ``(units, unit_metadata,
        validation_errors)``; a unit that fails to load is left out.
        """
        soln_pkg_path = self._resolve_solution_package_path()
        units: dict = {}
        unit_metadata: dict = {}
        validation_errors: list[str] = []
        log_path = os.path.join(self.scratch_dir, "load_mcp_units_log.txt")
        with open(log_path, "w", encoding="utf-8") as log:
            for name, relative in entries:
                xml_path = os.path.join(soln_pkg_path, os.path.normpath(relative))
                parsed = self._parse_unit_file(name, xml_path, soln_pkg_path, log, validation_errors)
                if parsed is not None:
                    units[name], unit_metadata[name] = parsed
        return units, unit_metadata, validation_errors

    def parse(self) -> UnitPackageData:
        soln_pkg_path = self._resolve_solution_package_path()
        log_path = os.path.join(self.scratch_dir, "load_unit_pkg_log.txt")
        validation_errors: list[str] = []

        with open(log_path, "w", encoding="utf-8") as log:
            try:
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                log.write(f"Loading unit package at {now}\n")
                log.write(f"Using solution package path: {soln_pkg_path}\n")

                llmgrader_config_path = os.path.join(soln_pkg_path, "llmgrader_config.xml")
                if not os.path.exists(llmgrader_config_path):
                    log.write(f"[ERROR] llmgrader_config.xml not found in solution package: {llmgrader_config_path}\n")
                    package = self._empty_package(soln_pkg_path)
                    package.validation_errors = [f"{llmgrader_config_path}: /: File does not exist."]
                    package.validation_alert = self._build_validation_alert(package.validation_errors)
                    return package

                config_validation_errors = self.validate_config_file(llmgrader_config_path)
                if config_validation_errors:
                    log.write("[ERROR] llmgrader_config.xml failed schema validation.\n")
                    validation_errors.extend(config_validation_errors)
                    for error in config_validation_errors:
                        log.write(f"Validation error: {error}\n")
                    package = self._empty_package(soln_pkg_path)
                    package.validation_errors = validation_errors
                    package.validation_alert = self._build_validation_alert(validation_errors)
                    return package

                try:
                    config_tree = ET.parse(llmgrader_config_path)
                    config_root = config_tree.getroot()
                    log.write("Successfully parsed llmgrader_config.xml\n")
                except Exception as exc:
                    log.write(f"Failed to parse llmgrader_config.xml: {exc}\n")
                    package = self._empty_package(soln_pkg_path)
                    package.validation_errors = [f"{llmgrader_config_path}: /: Failed to parse XML: {exc}"]
                    package.validation_alert = self._build_validation_alert(package.validation_errors)
                    return package

                course_info = self._parse_course_info(config_root)
                log.write(f"Course info: {course_info}\n")

                units_elem = config_root.find("units")
                if units_elem is None:
                    log.write("No <units> section found in llmgrader_config.xml\n")
                    package = self._empty_package(soln_pkg_path)
                    package.course_info = course_info
                    package.validation_errors = [f"{llmgrader_config_path}: /llmgrader: Missing <units> section."]
                    package.validation_alert = self._build_validation_alert(package.validation_errors)
                    return package

                units_order: list[dict] = []
                units_list: list[str] = []
                unit_ids: dict[str, str] = {}
                lab_folders: dict[str, str] = {}
                sources = [u.findtext("source") or "" for u in units_elem.findall("unit")]
                xml_path_list: list[str] = []

                for child in units_elem:
                    if child.tag == "section":
                        section_name = (child.text or "").strip()
                        units_order.append({"type": "section", "name": section_name})
                        log.write(f"Found section: {section_name}\n")
                    elif child.tag == "unit":
                        name = child.findtext("name")
                        destination = child.findtext("destination")
                        if not name or not destination:
                            log.write("Skipping unit: missing <name> or <destination> element\n")
                            continue
                        units_order.append({"type": "unit", "name": name})
                        units_list.append(name)
                        unit_ids[name] = (child.findtext("id") or "").strip()
                        lab_folders[name] = lab_documents.published_folder(child.findtext("source") or "", sources)
                        xml_path_list.append(destination)
                        log.write(f"Found unit in config: {name} -> {destination}\n")

                if not units_list:
                    log.write("No <unit> elements found in llmgrader_config.xml\n")
                    package = self._empty_package(soln_pkg_path)
                    package.course_info = course_info
                    return package

                units = {}
                unit_metadata: dict[str, dict] = {}

                for name, xml_path in zip(units_list, xml_path_list):
                    xml_path = os.path.join(soln_pkg_path, os.path.normpath(xml_path))
                    parsed = self._parse_unit_file(name, xml_path, soln_pkg_path, log, validation_errors)
                    if parsed is None:
                        continue
                    units[name], unit_metadata[name] = parsed
                    if unit_ids.get(name):
                        unit_metadata[name]["id"] = unit_ids[name]
                    if lab_folders.get(name) and any("submission" in q for q in units[name].values()):
                        unit_metadata[name]["lab_folder"] = lab_folders[name]

                if len(units) == 0:
                    log.write("No valid directories units found.\n")

                valid_unit_names = set(units.keys())
                filtered_units_order = [
                    item for item in units_order if item["type"] == "section" or item["name"] in valid_unit_names
                ]
                filtered_units_list = [name for name in units_list if name in valid_unit_names]
                filtered_xml_path_list = [
                    xml_path for name, xml_path in zip(units_list, xml_path_list) if name in valid_unit_names
                ]

                return UnitPackageData(
                    units=units,
                    units_order=filtered_units_order,
                    units_list=filtered_units_list,
                    xml_path_list=filtered_xml_path_list,
                    soln_pkg_path=soln_pkg_path,
                    validation_errors=validation_errors,
                    validation_alert=self._build_validation_alert(validation_errors),
                    unit_metadata=unit_metadata,
                    course_info=course_info,
                )
            except Exception as exc:
                log.write(f"[ERROR] Exception during unit parsing: {exc}\n")
                package = self._empty_package(soln_pkg_path)
                package.validation_errors = [f"Exception during unit parsing: {exc}"]
                package.validation_alert = self._build_validation_alert(package.validation_errors)
                return package
