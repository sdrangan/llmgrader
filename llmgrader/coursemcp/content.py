"""Course content shaped for a student's AI: lookups, text and figures.

Plain functions over a ``Grader``'s loaded units -- and the units the
course publishes to the MCP alone -- kept apart from the MCP tool definitions
so they can be tested without a server.

Every result here is bounded by construction (``plans/course_mcp.md``
decision 3): an index entry carries a short label rather than the question
text, and figures travel only with a single question, never with a list.
"""

from __future__ import annotations

import base64
import binascii
import html
import os
import re
from dataclasses import dataclass
from urllib.parse import quote

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError

from llmgrader.coursemcp.materials import UnitResolver, load_materials
from llmgrader.coursemcp.questions import CourseQuestions
from llmgrader.services.grader import GraderRawResult, _build_message_content
from llmgrader.services.lab_documents import part_option, student_commands
from llmgrader.services.lab_rules import GITHUB, is_result
from llmgrader.services.prompt import document_label, rubric_hidden
from llmgrader.services.question_refs import QuestionRefs
from llmgrader.services.unit_parser import DEFAULT_UNIT_TYPE

# The unit_type of a unit that holds material and no questions
# (plans/unified_materials.md): course setup, a lecture with no problem set.
MATERIAL_UNIT_TYPE = "material"
MATERIAL_SECTION = "Course material"

# What a worked solution comes with, whether it is a question's (get_solution)
# or a material of a kind with the tutor policy: one text, so the two cannot
# drift apart.
TUTOR_INSTRUCTION = (
    "This is a worked solution. Use it to help the student reason toward the "
    "answer: check their reasoning, find where it goes wrong, or build a hint. "
    "Show it to them only if they ask to see it."
)

# The same for a list of search hits, where most are not solutions.
SEARCH_INSTRUCTION = (
    "Hits with policy 'tutor' are worked solutions. Use those to help the "
    "student reason toward the answer, and show them only if the student asks. "
    "The other hits are ordinary material that you can share freely."
)

# What a slide comes with when it poses a question that an open slide answers.
EXAMPLE_SLIDE_NOTE = (
    "This is a worked example from the lecture. If the student wants to try it "
    "first, give hints. Otherwise explain it freely, solution included."
)

# What any other slide that poses a question comes with.
QUESTION_SLIDE_NOTE = (
    "This slide poses a question for students to work out. Help the student "
    "reason toward the answer; do not work it through unless they ask."
)

# A figure larger than this is described rather than sent.  Tool results are
# context: one oversized image can exhaust a client's window on its own.
MAX_FIGURE_BYTES = 2_000_000
LABEL_CHARS = 100

_IMG_RE = re.compile(r"<img\b[^>]*>", re.I | re.S)
_SRC_RE = re.compile(r"""\bsrc\s*=\s*["']([^"']+)["']""", re.I)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_BLANK_LINES_RE = re.compile(r"\n\s*\n\s*\n+")
_DATA_URI_RE = re.compile(r"^data:(image/[\w.+-]+);base64,(.*)$", re.S)


@dataclass
class Figure:
    data: bytes
    mime: str


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------


@dataclass
class CourseUnits:
    """Every unit the MCP serves: the portal's, the MCP-only ones, and the
    units that hold only material.

    ``order`` is list_units' sequence of section headings and units;
    ``units`` maps a unit name to its questions, as ``Grader.units`` does;
    ``meta`` maps it to ``unit_type`` and ``semester`` (and a material unit's
    ``description``).
    """
    units: dict
    order: list[dict]
    meta: dict


def course_units(grader) -> CourseUnits:
    """The portal's units in teaching order, then the MCP-only units.

    plans/exam_units.md, decision 3: every content tool looks units up here,
    so an exam the portal never lists is, to the assistant, one more unit.
    The MCP-only ones are parsed once per package (``Materials``).
    """
    units = dict(grader.units)
    order = [dict(item) for item in grader.units_order]
    if not any(item["type"] == "unit" for item in order):
        order += [{"type": "unit", "name": name} for name in grader.units]
    meta = {name: dict(grader.unit_metadata.get(name, {})) for name in units}

    materials = load_materials(grader.soln_pkg)
    if materials is not None and materials.units:
        parsed, parsed_meta = materials.parsed_units(
            scratch_dir=grader.scratch_dir, course_id=grader.course_id)
        section = None
        for entry in materials.units:
            name = entry["name"]
            # The build refuses a name the portal uses; should a package
            # disagree, the portal's unit keeps it.
            if name not in parsed or name in units:
                continue
            if entry.get("section") and entry["section"] != section:
                order.append({"type": "section", "name": entry["section"]})
            section = entry.get("section")
            order.append({"type": "unit", "name": name})
            units[name] = parsed[name]
            meta[name] = parsed_meta.get(name, {})
    material_units = [u for u in (materials.material_units if materials else [])
                      if u["name"] not in units]
    if material_units:
        order.append({"type": "section", "name": MATERIAL_SECTION})
        for unit in material_units:
            order.append({"type": "unit", "name": unit["name"]})
            units[unit["name"]] = {}
            meta[unit["name"]] = {"unit_type": MATERIAL_UNIT_TYPE,
                                  "description": unit.get("description", "")}
    for name in meta:
        meta[name].setdefault("unit_type", DEFAULT_UNIT_TYPE)
        meta[name].setdefault("semester", "")
    return CourseUnits(units, order, meta)


def unit_names(grader) -> list[str]:
    """The course's unit names in the order list_units gives them."""
    return [item["name"] for item in course_units(grader).order if item["type"] == "unit"]


def unit_resolver(grader) -> UnitResolver:
    """What a material's unit reference resolves against: every unit, and
    those with an id by it as well (``materials.UnitResolver``)."""
    materials = load_materials(grader.soln_pkg)
    material_units = materials.material_units if materials else []
    material_names = {u["name"] for u in material_units}
    metadata = getattr(grader, "unit_metadata", None) or {}
    return UnitResolver([n for n in unit_names(grader) if n not in material_names],
                        material_units,
                        {name: meta.get("id", "") for name, meta in metadata.items()})


def course_questions(grader) -> CourseQuestions:
    """What a slide's ``data-question`` resolves against."""
    metadata = getattr(grader, "unit_metadata", None) or {}
    return CourseQuestions(course_units(grader).units,
                           {name: meta.get("id", "") for name, meta in metadata.items()})


def portal_question_url(grader, base: str | None, course_id: str, unit: str,
                        qtag: str) -> str | None:
    """The portal's page for one question (``open_question`` in
    routes/api.py), or None for a unit only the MCP has."""
    if not base or qtag not in grader.units.get(unit, {}):
        return None
    ref_unit, ref_question = QuestionRefs.for_grader(grader).parts_for(unit, qtag)
    return f"{base}/c/{course_id}/q/{quote(ref_unit, safe='')}/{quote(ref_question)}"


def resolve_unit(grader, unit: str) -> str:
    """The unit name *unit* refers to, or a ToolError listing the valid ones.

    Exact match first, then case- and whitespace-insensitive -- unit names
    carry double spaces ("Unit 2:  Sequential Logic"), which an AI will not
    reproduce reliably.
    """
    units = course_units(grader).units
    if unit in units:
        return unit
    wanted = _WS_RE.sub(" ", unit).strip().lower()
    for name in units:
        if _WS_RE.sub(" ", name).strip().lower() == wanted:
            return name
    raise ToolError(
        f"Unknown unit {unit!r}. Valid units, from list_units: "
        + "; ".join(repr(n) for n in unit_names(grader))
    )


def resolve_question(grader, unit: str, qtag: str) -> tuple[str, str, dict]:
    """``(unit_name, qtag, question)``, or a ToolError listing valid qtags."""
    unit_name = resolve_unit(grader, unit)
    questions = course_units(grader).units[unit_name]
    if qtag in questions:
        return unit_name, qtag, questions[qtag]
    wanted = qtag.strip().lower()
    for tag, question in questions.items():
        if tag.strip().lower() == wanted:
            return unit_name, tag, question
    raise ToolError(
        f"Unknown question {qtag!r} in {unit_name!r}. Valid qtags, from "
        "list_questions: " + "; ".join(repr(t) for t in questions)
    )


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------


def plain_text(fragment: str) -> str:
    """An HTML fragment as one line of plain text."""
    return _WS_RE.sub(" ", html.unescape(_TAG_RE.sub(" ", fragment or ""))).strip()


def question_label(question: dict) -> str:
    """A short, plain-text label for the question index."""
    text = plain_text(question.get("question_text", ""))
    if len(text) <= LABEL_CHARS:
        return text
    return text[: LABEL_CHARS - 1].rsplit(" ", 1)[0] + "…"


def tidy_html(fragment: str) -> str:
    """The fragment with figures replaced by numbered placeholders.

    The HTML is otherwise kept: an AI reads it fine, and it carries the
    structure -- code blocks, lists, \\( math \\) -- that plain text would
    flatten.  ``[Figure n]`` matches the n-th image sent with the result.
    """
    counter = iter(range(1, 1000))
    text = _IMG_RE.sub(lambda _m: f"[Figure {next(counter)}]", fragment or "")
    return _BLANK_LINES_RE.sub("\n\n", text).strip()


def parts_summary(question: dict) -> list[dict]:
    return [
        {"part": part.get("part_label", ""), "points": part.get("points", 0)}
        for part in question.get("parts") or []
    ]


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------


def _decode_data_uri(uri: str) -> Figure | None:
    match = _DATA_URI_RE.match(uri.strip())
    if not match:
        return None
    try:
        return Figure(base64.b64decode(match.group(2)), match.group(1))
    except (binascii.Error, ValueError):
        return None


def _read_package_asset(soln_pkg: str, src: str) -> Figure | None:
    """``/pkg_assets/<path>`` (course-prefixed or not) read from the package.

    Confined to the package directory, as ``send_from_directory`` confines
    the portal's own /pkg_assets route.
    """
    if not soln_pkg or "/pkg_assets/" not in src:
        return None
    relative = src.split("/pkg_assets/", 1)[1].split("?", 1)[0]
    root = os.path.realpath(soln_pkg)
    path = os.path.realpath(os.path.join(root, relative))
    if not path.startswith(root + os.sep) or not os.path.isfile(path):
        return None
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "svg": "image/svg+xml"}.get(
        ext, f"image/{ext or 'png'}")
    with open(path, "rb") as fh:
        return Figure(fh.read(), mime)


def figures_in(fragment: str, soln_pkg: str) -> list[Figure | None]:
    """One entry per ``<img>`` in *fragment*, in order; None if unresolvable."""
    figures: list[Figure | None] = []
    for tag in _IMG_RE.findall(fragment or ""):
        match = _SRC_RE.search(tag)
        src = match.group(1) if match else ""
        figures.append(_decode_data_uri(src) or _read_package_asset(soln_pkg, src))
    return figures


def solution_figures(question: dict, soln_pkg: str) -> list[Figure | None]:
    """The solution's figures, preferring the parser's resolved data URIs."""
    resolved = [_decode_data_uri(uri) for uri in question.get("solution_images") or []]
    in_html = figures_in(question.get("solution", ""), soln_pkg)
    if resolved and len(resolved) == len(in_html):
        return resolved
    return in_html


def figure_notes(figures: list[Figure | None]) -> list[str]:
    """What the text should say about figures that are not attached."""
    notes = []
    for number, figure in enumerate(figures, start=1):
        if figure is None:
            notes.append(f"Figure {number} could not be loaded from the course package.")
        elif len(figure.data) > MAX_FIGURE_BYTES:
            notes.append(f"Figure {number} is too large to send "
                         f"({len(figure.data) // 1000} kB); view it on the course portal.")
    return notes


def sendable(figures: list[Figure | None]) -> list[Figure]:
    return [f for f in figures if f is not None and len(f.data) <= MAX_FIGURE_BYTES]


# ---------------------------------------------------------------------------
# Practice grading (plans/mcp_grading.md)
# ---------------------------------------------------------------------------

# Stands where the portal puts the student's answer.  The answer itself never
# reaches the server for the prompt: the AI has it in the conversation.
STUDENT_ANSWER_PLACEHOLDER = (
    "[The student's answer: take it from the conversation, including any "
    "images of their work.]"
)

GRADING_INSTRUCTION = (
    "This is the prompt the course portal sends its grading model, with the "
    "student's answer left out. Grade the student's answer from the "
    "conversation by following the prompt exactly, as the portal's grader "
    "would. Produce the JSON object it asks for, matching response_schema, "
    "and pass it as grade to score_grade with the same unit, qtag and part; "
    "do not show the raw JSON to the student. Show them score_grade's points "
    "and feedback, and say it is a practice estimate. The reference solution "
    "images the prompt mentions are the figures attached to this result. "
    "The reference solution is the instructor's worked solution: use it to "
    "grade, and show it to the student only if they ask to see it."
)

ESTIMATE_DISCLAIMER = (
    "A practice estimate: graded by the student's own AI with the portal's "
    "prompt and scoring, not by the portal's grading model. Only an answer "
    "submitted on the course portal is graded for credit."
)


def part_labels(question: dict) -> list[str]:
    return [part.get("part_label", "all") for part in question.get("parts") or []]


def resolve_part(question: dict, qtag: str, part: str) -> str:
    """*part* as the question names it, or a ToolError listing the valid ones.

    ``all`` grades every part at once, as the portal's All button does.
    """
    labels = part_labels(question)
    if part == "all" or part in labels:
        return part
    wanted = part.strip().lower()
    if wanted == "all":
        return "all"
    for label in labels:
        if label.strip().lower() == wanted:
            return label
    raise ToolError(
        f"Unknown part {part!r} of {qtag!r}. Valid parts: 'all'"
        + "".join(f", {label!r}" for label in labels if label != "all")
    )


# ---------------------------------------------------------------------------
# Labs: what a student's assistant may see (plans/lab_documents.md)
# ---------------------------------------------------------------------------

READABLE_LEVELS = ("open", "tutor")

PRIVATE_SOLUTION_NOTE = (
    "The instructor keeps this solution private, so it is not available here. "
    "Help the student from the question, the rubric and the course's materials, "
    "and say so if they ask to see it."
)

PRIVATE_RUBRIC_NOTE = (
    "The instructor shows what this question's rubric looks for only with a "
    "grade, so the rubric and the grading prompt are not available here. Say so "
    "if the student asks for them. Do help the student: from the question, its "
    "parts and points, and the course's materials. Only the portal can grade it."
)

LEFT_OUT_NOTE = (
    "These are not available to an assistant, and the portal's grader has them. "
    "Tell the student that this estimate is less exact because of it."
)

HOW_TO_SUBMIT = (
    "The student puts these files at these paths, in one folder of a public "
    "GitHub repository of their own, commits and pushes them, and pastes the "
    "link to that folder into the answer box on the portal (portal_url). The "
    "portal reads the latest commit. A notebook is read without its saved "
    "outputs, so its plots must be saved as the files listed."
)

HOW_TO_SUBMIT_FILES = (
    "The student puts these files at these paths, in one folder, and submits "
    "it on the portal (portal_url), in one of these ways: {ways}. After any "
    "change, they submit it again. A notebook is read without its saved "
    "outputs, so its plots must be saved as the files listed."
)

WAYS_TO_SUBMIT = {
    "folder": "choose the folder, from which only the files needed are sent",
    "zip": "choose a zip of the folder",
    "github": (
        "push it to a public GitHub repository of their own, and paste the "
        "link to the folder"
    ),
    "private-github": (
        "push it to a private GitHub repository of their own, paste the link "
        "to the folder, and let the portal read it with a fine-grained token "
        "that they save once in File > Preferences. The token is for the "
        "portal only: never ask for it, or let the student paste it here"
    ),
}

HOW_TO_USE_COMMANDS = (
    "Run these in the student's own folder for the course, with the course "
    "repository beside it. start copies the lab's starting files and its "
    "RUBRIC.md, and never overwrites the student's work. check says what is "
    "missing, {before}. grade, which costs the student money, has the portal "
    "grade it and brings back the feedback. submit writes the zip that the "
    "student uploads to Gradescope. They save time and are not required. "
    "RUBRIC.md in the lab's folder has {rubric}, for an assistant that "
    "reads the student's files."
)
BEFORE_GITHUB = "after the student commits and pushes"
BEFORE_FILES = "and needs no Git if the files can be uploaded"


ONE_OF_THE_PARTS = "This question is one part of the lab, and the commands name it. "

HOW_TO_USE_PARTS = (
    "The lab is one question with the parts {parts}, and one folder serves for "
    "all of them. To check one part while working, add --part and its label "
    "to a command, such as {first}. On the portal, the student chooses "
    "one part for early feedback, and All for the final grade."
)

HOW_TO_USE_RESULTS_FILES = (
    "The code "
    "writes its files in results/. check runs the "
    "lab's checks and says what to fix. copy_results copies that run to "
    "results_final/, which is graded. After any change to the code, run check and copy_results "
    "again, or the portal calls the results out of date."
)

HOW_TO_USE_RESULTS = (
    "The code "
    "writes its files in results/, which is not committed. check runs the "
    "lab's checks and says what to fix. copy_results copies that run to "
    "results_final/, which is committed and graded. After any change to the code, run check and copy_results "
    "again, or the portal calls the results out of date."
)


HOW_TO_USE_STEPS = (
    "This lab runs in steps. In the lab's folder, `python {build}` runs them in order, says how each one went, and "
    "ends with what the student has to do next. Add --list to list what the student does and what the lab runs, or --through STEP to "
    "stop after one. The student writes ordinary classes in the listed files, and "
    "does not edit {build}."
)


def check_entries(question: dict) -> list[dict]:
    """The checks that a student's own computer runs, and what each looks for."""
    return [dict(c) for c in (question.get("checks") or {}).get("items", [])]


def lab_submission(grader, unit_name: str, question: dict) -> dict:
    """What to submit for a lab, how, and the commands that help."""
    sources = question["submission"]["sources"]
    uploads = sources != [GITHUB]
    submission = {**question["submission"], "how_to_submit": HOW_TO_SUBMIT_FILES.format(
        ways="; or ".join(WAYS_TO_SUBMIT[s] for s in sources)) if uploads else HOW_TO_SUBMIT}
    part = submission.get("part")       # None for a lab that is one question
    results = bool(part or question.get("checks") or any(is_result(f["path"]) for f in submission["files"]))
    folder = (grader.unit_metadata.get(unit_name) or {}).get("lab_folder")
    if folder:
        materials = load_materials(grader.soln_pkg)
        repo = ((materials.code if materials else None) or {}).get("repo") or ""
        if repo:
            submission["course_repository"] = repo
        submission["commands"] = {**student_commands(folder, repo, part, results=results,
                                                     steps=(question.get("checks") or {}).get("steps", "")),
                                  "how_to_use": HOW_TO_USE_COMMANDS.format(
                                      before=BEFORE_FILES if uploads else BEFORE_GITHUB,
                                      rubric="the points of each part, and not this question's rubric"
                                      if rubric_hidden(question) else "the rubric")}
    if results:
        submission["how_to_use_results"] = (ONE_OF_THE_PARTS if part else "") + (
            HOW_TO_USE_RESULTS_FILES if uploads else HOW_TO_USE_RESULTS)
    named = question.get("checks", {}).get("items", []) + submission["files"]
    if not part and any(entry.get("part") or entry.get("parts") for entry in named):
        labels = part_labels(question)
        submission["how_to_use_parts"] = HOW_TO_USE_PARTS.format(parts=", ".join(labels), first=part_option(labels[0]))
    if question.get("checks"):
        if question["checks"].get("steps"):
            submission["how_to_use_steps"] = HOW_TO_USE_STEPS.format(build=question["checks"]["steps"])
        submission["checks"] = check_entries(question)
    return submission


def private_solution_note(question: dict) -> str:
    """The note, without sending an assistant to a rubric that it cannot read."""
    if rubric_hidden(question):
        return PRIVATE_SOLUTION_NOTE.replace("the question, the rubric and", "the question and")
    return PRIVATE_SOLUTION_NOTE


def require_rubric(question: dict, qtag: str) -> None:
    """Refuse a practice grade where it would show a hidden rubric."""
    if rubric_hidden(question):
        raise ToolError(f"No practice grade for {qtag!r}. {PRIVATE_RUBRIC_NOTE}")


LESS_EXACT = "The portal's grader has it, so this estimate is less exact."


def solution_readable(question: dict) -> bool:
    return question.get("solution_mcp", "tutor") in READABLE_LEVELS


def documents_at(question: dict, *levels: str) -> list[dict]:
    return [d for d in question.get("documents") or [] if d["mcp"] in levels]


def document_entries(question: dict) -> list[dict]:
    """Every document a question refers to: what it is, and which tool has it.

    A private one is named, since the rubric refers to it, and nothing more.
    """
    where = {"open": "get_question", "tutor": "get_solution"}
    return [{"id": d["id"], "description": d["description"],
             "available": d["mcp"] in where,
             **({"read_with": where[d["mcp"]]} if d["mcp"] in where else {})}
            for d in question.get("documents") or []]


def document_contents(documents: list[dict]) -> list[dict]:
    """Documents that may be read, with their text. An image is attached apart."""
    return [{"id": d["id"], "name": d["name"], "description": d["description"],
             **({"text": d["text"]} if d.get("text") else
                {"image": f"attached, after the label {document_label(d)}"
                 if document_figure(d) else "too large to send"})}
            for d in documents]


def document_figure(document: dict) -> Figure | None:
    figure = _decode_data_uri(document.get("image") or "")
    return figure if figure and len(figure.data) <= MAX_FIGURE_BYTES else None


def _for_assistant(question: dict) -> dict:
    """The question with what a student's assistant may not see taken out."""
    changed = dict(question)
    if not solution_readable(question):
        changed["solution"] = f"(The instructor keeps the solution private. {LESS_EXACT})"
        changed["solution_images"] = []
    if question.get("documents"):
        changed["documents"] = [
            d if d["mcp"] in READABLE_LEVELS and (d.get("text") or document_figure(d))
            else {**d, "text": None, "image": None, "withheld": f"Not available here. {LESS_EXACT}"}
            for d in question["documents"]]
    return changed


def withheld_from_prompt(question: dict) -> list[str]:
    """What the grading prompt an assistant gets leaves out, by name."""
    withheld = [] if solution_readable(question) else ["the reference solution"]
    return withheld + [document_label(d) for d in _for_assistant(question).get("documents") or []
                       if d.get("withheld")]


def grading_prompt(grader, question: dict, part: str) -> tuple[str, str, object]:
    """``(prompt, grading_mode, max_points)``: what ``Grader.grade`` sends.

    The same ``build_task_prompt`` and the same image annotation, with the
    placeholder where the student's answer goes, and without anything the
    instructor keeps from a student's assistant.  The portal annotates
    student images too; the AI has those itself.
    """
    question = _for_assistant(question)
    task, max_points = grader.build_task_prompt(question, STUDENT_ANSWER_PLACEHOLDER,
                                                part_label=part)
    text, _uris = _build_message_content(task, question.get("solution_images") or [], [])
    partial_credit = question.get("partial_credit", False) is True
    mode = grader.prompt_builder.get_grading_mode(partial_credit, part_labels(question), part)
    return text, mode, max_points


def score_grade(grader, question: dict, part: str, grade: dict) -> dict:
    """The AI's raw grade scored as ``Grader.grade`` scores a model's reply.

    A grade that does not parse, or that the portal would turn into an error
    (a part total missing or out of range), is a ToolError naming the
    problem, so the AI can fix it and call again rather than show a student
    "error".
    """
    if not isinstance(grade, dict):
        raise ToolError("grade must be the JSON object the grading prompt asks for.")
    try:
        raw = GraderRawResult.model_validate(grade).model_dump()
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or 'grade'}: {err['msg']}"
            for err in exc.errors()
        )
        raise ToolError(f"grade does not match response_schema: {problems}") from exc

    _prompt, max_points = grader.build_task_prompt(question, "", part_label=part)
    result = grader.grade_post_process(
        raw,
        partial_credit=question.get("partial_credit", False) is True,
        max_points_part=max_points,
        part_labels=part_labels(question),
        part_label=part,
        rubrics=question.get("rubrics", {}),
        rubric_total=question.get("rubric_total"),
        tools=question.get("tools", []),
    ).model_dump()

    # The portal reports a malformed reply as result "error" with the reason
    # appended to full_explanation.  Here the AI can still correct it.
    if result["result"] == "error" and raw.get("result") != "error":
        explanation = str(result.get("full_explanation", ""))
        reason = explanation.rsplit("\n\n", 1)[-1] if explanation else "the grade is incomplete"
        raise ToolError(f"grade cannot be scored: {reason} Fix it and call score_grade again.")
    return result
