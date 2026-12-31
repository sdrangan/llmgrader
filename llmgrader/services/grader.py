import os
import shutil
from pathlib import Path
import json
import os
from urllib import response
import pandas as pd
from openai import OpenAI, APIConnectionError, APIStatusError, APITimeoutError
import re
import sqlite3
import time
import base64
import uuid
from datetime import datetime
from concurrent.futures import TimeoutError as ThreadTimeoutError
from openai import APITimeoutError

from concurrent.futures import ThreadPoolExecutor
import threading

from typing import Union, Literal
from llmgrader.services.parselatex import parse_latex_soln
import sys
from pydantic import ValidationError, ConfigDict, field_validator, model_validator


import sys
from datetime import datetime, timezone
from llmgrader.services import repository_tools
from llmgrader.services.lab_submission import SubmissionError
from llmgrader.services.prompt import PromptBuilder, lab_images
from llmgrader.services.package_archive import ArchiveError, extract_package
from llmgrader.services.package_contents import (
    compare_contents, describe_removed, package_contents)
from llmgrader.services.package_info import package_version
from llmgrader.services.portal_storage import PortalStorage
from llmgrader.services.unit_parser import UnitParser
from llmgrader.services.models import (
    DEFAULT_MODEL_SIMPLE,
    PROVIDER_KEYS,
    default_for_tier,
    get_spec,
    migrate_allowed_models,
    provider_for,
    resolve_preferred_model,
)

def _ts():
    # timezone-aware UTC timestamp with millisecond precision
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3] + "Z"

_SECRET_KEY_PATTERN = re.compile(r"key|token|secret", re.IGNORECASE)

# Sentinel placed in ``full_explanation`` to tell the front end to open the API
# key wizard.  It must survive grade_post_process untouched -- the front end
# matches it exactly -- so every writer of that field checks for it first.
API_KEY_WALKTHROUGH_TOKEN = "__START_API_KEY_WALKTHROUGH__"


def redact_secrets(value):
    """Return ``value`` with any secret-looking mapping entry masked.

    Anything whose key name contains "key", "token" or "secret" is replaced
    with a placeholder, recursively.  Use this before printing a config or
    preferences dict: stdout is the deploy log stream, so a raw dump of admin
    preferences publishes the shared API keys.
    """
    if isinstance(value, dict):
        return {k: _redact_entry(k, v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_secrets(item) for item in value]
    return value


def _has_key(api_key) -> bool:
    """Whether ``api_key`` is usable: a string that is more than whitespace."""
    return isinstance(api_key, str) and bool(api_key.strip())


def _redact_entry(key, value):
    # Only string values are masked, so a non-secret container that happens to
    # match -- `tokenLimit` -- still shows its contents.
    if isinstance(value, str) and value and _SECRET_KEY_PATTERN.search(str(key)):
        return "[redacted]"
    return redact_secrets(value)


def preferred_model_for(question_dict, qtag: str | None = None) -> str | None:
    """Resolve a question's authored ``preferred_model`` to a live model id.

    Returns None when the question has no preference or names something that
    cannot be resolved, so the caller falls back to DEFAULT_MODEL_SIMPLE. This never
    raises into a student's grading request -- a typo in course XML degrades
    to the default and shows up in the logs.
    """
    spec = resolve_preferred_model((question_dict or {}).get("preferred_model"), qtag=qtag)
    return spec.id if spec is not None else None


# Scratch directories already claimed by a live Grader, as absolute paths.
# Module level rather than per-instance, because the whole point is to notice
# the *other* instance's claim.
_claimed_scratch_dirs: set[str] = set()
_claimed_scratch_lock = threading.Lock()


def claim_scratch_dir(path: str) -> bool:
    """Record a claim on *path*, returning True if this caller claimed it first.

    This is the one place that decides whether a Grader owns -- and may
    therefore delete -- its scratch directory.  ``Grader.__init__`` used to
    rmtree unconditionally, which is correct for one Grader per process and
    destructive the moment there are two: constructing the second course's
    Grader would wipe the first course's staged package out from under it.

    The first claimant owns the directory and any later Grader pointed at the
    same path shares it without clearing.  Claims are never released; a Grader
    lives for the life of the process.

    This is an *in-process* guard and nothing more -- the set is module level,
    so it says nothing about a second gunicorn worker pointed at the same path.
    That is why CourseRegistry (phase 2) puts both the course id and the pid in
    the scratch path: the claim keeps two Graders in one process off each
    other, and disjoint paths keep two workers off each other.
    """
    resolved = os.path.abspath(path)
    with _claimed_scratch_lock:
        if resolved in _claimed_scratch_dirs:
            return False
        _claimed_scratch_dirs.add(resolved)
        return True


# Uploaded archives retained per course by prune_uploads.  Three is enough to
# roll back a bad upload and cheap enough not to think about.
UPLOAD_RETENTION = 3

# Validation errors named in a refusal; llmgrader_validate shows them all.
MAX_REPORTED_PROBLEMS = 20


def prune_uploads(uploads_dir: str, keep: int = UPLOAD_RETENTION) -> list[str]:
    """Keep the newest *keep* archives in *uploads_dir*, delete the rest.

    Newest by modification time, with the name as a tiebreak so the order is
    stable for two files written in the same second.
    """
    try:
        names = [
            name for name in os.listdir(uploads_dir)
            if os.path.isfile(os.path.join(uploads_dir, name))
        ]
    except FileNotFoundError:
        return []

    names.sort(
        key=lambda name: (os.path.getmtime(os.path.join(uploads_dir, name)), name),
        reverse=True,
    )

    removed = []
    for name in names[keep:]:
        path = os.path.join(uploads_dir, name)
        try:
            os.remove(path)
            removed.append(path)
        except OSError as exc:
            print(f"[Upload] Could not prune old archive {path}: {exc}")
    return removed


def log_error(msg: str):
    print(f"[{_ts()}] ERROR: {msg}", file=sys.stderr, flush=True)

def log_std(msg: str):
    print(f"[{_ts()}] INFO: {msg}", file=sys.stdout, flush=True)



from pydantic import BaseModel




class RubricEvalItem(BaseModel):
    """One rubric item's assessment, as returned by the grader.

    Not yet wired into GradeResult.rubric_eval: that field is populated straight
    from LLM output, so typing it here would turn an entry the UI currently
    renders as a blank row into a failed grade for the student. See
    plans/feedback.md.
    """

    model_config = ConfigDict(extra="forbid")

    evidence: str
    point_awarded: float | None = None
    result: Literal["pass", "fail", "feedback", "n/a"] | None = None

    @model_validator(mode="after")
    def validate_outcome(self):
        if self.point_awarded is None and self.result is None:
            raise ValueError("rubric_eval items must include point_awarded or result.")
        return self


class GradeResult(BaseModel):
    """
    Data model for the grading result.

    max_point_parts: float | list[float] | None
        - If the question has multiple parts and we are grading all parts (part_label == "all"), this will be a list of maximum points for each part, in the same order as part_labels
        - If the question has multiple parts but we are grading a specific part, this will be the maximum points for that part.
        - If the question has only one part, this will be the maximum points for that part.
        - This field is returned even if partial_credit is False, since the maximum points may still be relevant for grading and feedback.
        - The field is computed pre-grader
    point_parts: float | list[float] | None
        If partial_credit is True, this field contains the points awarded for each part of the question with an identical structure as `max_point_parts`.  In the multi-part case when part_label == "all", 
        the points for each part are returned by the grader.  In the case of grading a specific part or a single-part question, the grader returns `points` and that value is copied to `point_parts`
        post-grader for consistency.
        If partial_credit is False, the values are derived post-grader from `result_parts` with 0 points for "fail", "error", or "partial" and max_points for "pass".
    result_parts: Literal["pass", "fail", "error", "partial"] | list[Literal["pass", "fail", "error", "partial"]]
        - If partial_credit is False, this field has the same format as `max_point_parts`.  Specifically, if the question has multiple parts and part_label == "all", 
        this field is a list of results for each part of the question, in the same order as part_labels. In this case, the grader populates each result with "pass", "fail", or "error".
        The "partial" value is not used. If the question has multiple parts but we are grading a specific or the question has a single part, the field is a single value of "pass", "fail", or "error".
        The value will be copied post-grader from `result` to `result_parts` for consistency.
        - If partial_credit is True, the field is populated post-grading by the backend with values in points with 'pass' indicating full points, 'partial' indicating some points between 1 and max_points, 
        and 'fail' indicating 0 points.  The grader should not return the "partial" value in this case, since the backend will determine it based on the points awarded.
    result : Literal["pass", "fail", "error", "partial"]
        - If partial_credit is False and grading a specific part or single-part question, the field is filled by the grader and then copied to `result_parts` for consistency.  
        The grader should return "pass", "fail", or "error" in this case, but not "partial". 
        - In all other cases, the field is derived post-grader by the backend as follows:   If any(result_parts == 'error'), the result is "error".  
        Else if all(result_parts == 'pass') , the result is "pass", else if all(results_parts=='fail'), result = "fail", else result='partial'.  . 
    points : float | None
        When partial_credit==True and  grading a specific part or single-part question, the grader returns the points awarded for that part.  
        This value is copied post-grader to the appropriate position in `point_parts` for consistency.
        In all other cases, the value is derived post-grader by summing the point_parts.
    max_points : float | None
        The total maximum points for the question, i.e., sum(max_point_parts)
        The grader does not need to return this field since the backend will compute it.
    rubric_eval : dict[str, dict] | None
        For each rubric item id, the grader returns a dictionary for the assessment of 
        each rubric item with the following fields:
        rubric_eval[id]['evidence'] : str`
            A concise description of the evidence observed in the student's solution as to why or why not
            the condition of the rubric has been met.  
        rubric_eval[id]['point_awarded'] : float
            the point_adjustment specified for the rubric item in the XML.  If the condition is not met,
            the point_awarded should be 0.  This fields is filled out only for partial_credit
            grading.
        rubric_eval[id]['result'] : "pass" | "fail" | "feedback" | "n/a"
            The final recommended result in the case of binary grading.  
            - 'fail' indicates that the rubric  
    """

    model_config = ConfigDict(extra="forbid")

    max_point_parts: float | list[float] | None
    point_parts: float | list[float] | None
    result_parts: Literal["pass", "fail", "error", "partial"] | list[Literal["pass", "fail", "error", "partial"]]
    result: Literal["pass", "fail", "error", "partial"]
    full_explanation: str
    feedback: str
    points: float | None = None
    max_points: float | None
    rubric_eval: dict[str, dict] | None = None



class GraderRawResult(BaseModel):
    """
    Raw fields that the LLM grader may return before backend post-processing.
    """
    point_parts: list[float] | None = None
    result_parts: list[Literal["pass", "fail", "error"]] | None = None
    result: Union[Literal["pass", "fail", "error"], float, None] = None
    full_explanation: str
    feedback: str
    points: float | None = None
    rubric_eval: dict[str, dict] | None = None

    @field_validator("rubric_eval", mode="before")
    @classmethod
    def _drop_stray_rubric_entries(cls, value):
        # The model sometimes puts a stray non-object entry in rubric_eval,
        # such as "feedback": "<text>" beside the rubric ids.  Every rubric id
        # maps to an object, so such an entry is not an evaluation; drop it
        # rather than fail the whole grade over it.
        if isinstance(value, dict):
            return {key: entry for key, entry in value.items() if isinstance(entry, dict)}
        return value

def summarize_tool_calls(response) -> str:
    """
    Summarize tool activity from an OpenAI Responses API object.
    """
    def get_value(obj, key, default=None):
        if obj is None:
            return default
        if isinstance(obj, dict):
            return obj.get(key, default)
        return getattr(obj, key, default)

    summary = []

    for item in get_value(response, "output", []) or []:
        item_type = get_value(item, "type")

        if item_type == "reasoning":
            summary.append("- reasoning")
            continue

        if item_type == "web_search_call":
            action = get_value(item, "action", {})
            action_type = get_value(action, "type")

            if action_type == "search":
                query = get_value(action, "query")
                if query:
                    summary.append(f"- web_search: {query}")
                else:
                    summary.append("- web_search")
            elif action_type == "open_page":
                url = get_value(action, "url")
                if url:
                    summary.append(f"- open_page: {url}")
                else:
                    summary.append("- open_page")
            else:
                summary.append("- web_search_call")
            continue

        if item_type == "message":
            summary.append("- message (final answer)")

    return "\n".join(summary)


def normalize_json_response_text(text: str) -> str:
    """
    Normalize model output so JSON parsing can tolerate fenced or wrapped content.
    """
    normalized = (text or "").strip()
    if not normalized:
        return normalized

    if normalized.startswith("```"):
        normalized = re.sub(r"^```(?:json)?\s*", "", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"\s*```$", "", normalized).strip()

    start = normalized.find("{")
    end = normalized.rfind("}")
    if start != -1 and end != -1 and end >= start:
        normalized = normalized[start:end + 1]

    return strip_trailing_commas(normalized)


def strip_trailing_commas(text: str) -> str:
    """
    Remove commas that directly precede a closing ``}`` or ``]``.

    A request with the web_search tool cannot also ask for JSON mode, so the
    model writes its JSON freehand and now and then leaves a trailing comma
    (seen from GPT-6 Luna on a long rubric), which fails the whole grade.
    Commas inside string literals are left alone.
    """
    out = []
    in_string = False
    escaped = False
    pending_comma = None  # index in `out` of a comma not yet known to be valid
    for ch in text:
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch in "}]" and pending_comma is not None:
            del out[pending_comma]
            pending_comma = None
        elif ch == ",":
            pending_comma = len(out)
        elif not ch.isspace():
            pending_comma = None
        if ch == '"':
            in_string = True
        out.append(ch)
    return "".join(out)


def _build_message_content(task, ref_images, student_images):
    """Assemble the user message for a grading request.

    Returns ``(text, image_uris)``: the task annotated with which image sets
    are attached, and the data URIs in canonical order -- reference solution
    images first, then the student's.  Providers differ only in how they wrap
    a URI into a content part, so everything above that lives here; keeping it
    per-provider is how the two paths silently drifted apart before.

    ``image_uris`` is empty when there are no images, in which case the caller
    sends ``text`` on its own rather than a content-part list.
    """
    ref_images = ref_images or []
    student_images = student_images or []

    if not ref_images and not student_images:
        return task, []

    text = task
    if ref_images:
        text += "\n\n--- REFERENCE SOLUTION IMAGES ---\nSee reference solution images below."
    if student_images:
        text += "\n\n--- STUDENT SOLUTION IMAGES ---\nSee attached student images below."

    return text, [*ref_images, *student_images]


#: What a grading job can say it is doing.  This and a rubric item's number are
#: all that a student is told, so no text the model wrote can be among it.
#: "files" is a lab's fetch, or the opening of a project's repository, which the
#: job itself reports.  "reading" has the number of a project's files read so far.
GRADE_STAGES = ("files", "reading", "thinking", "explanation", "feedback", "rubric")


class ProviderTimeoutError(Exception):
    """A provider's SDK gave up waiting, whatever that SDK calls it."""


def _make_openai_caller(*, model, api_key, task, timeout, tools, ref_images,
                        student_images, supported_tools, rubric_ids=(), labeled_images=(),
                        on_progress=None, on_thinking=None, private=False, reader=None):
    """Build the callable that grades one request through the Responses API.

    ``rubric_ids``, ``on_progress`` and ``on_thinking`` are part of the
    interface callers share and are not used here.

    ``private`` says that the request has files that the student has not
    published.  OpenAI keeps a response for 30 days unless ``store`` is false.
    (Its abuse monitoring logs, also up to 30 days, are not ours to turn off.)

    ``reader`` (repository_tools.Reader) lets the model read a project's files.
    """
    # The reader decides about retries, since the SDK's could pass its deadline.
    client = OpenAI(api_key=api_key, **({"max_retries": 0} if reader is not None else {}))
    requested_tools = [tool for tool in (tools or []) if tool in supported_tools]

    text, image_uris = _build_message_content(task, ref_images, student_images)
    if image_uris or labeled_images:
        # Responses API expects top-level input items to be messages, not raw
        # content parts.
        message_content = [{"type": "input_text", "text": text}]
        for data_uri in image_uris:
            message_content.append({"type": "input_image", "image_url": data_uri})
        for label, data_uri in labeled_images:
            message_content.append({"type": "input_text", "text": label})
            message_content.append({"type": "input_image", "image_url": data_uri})
        openai_input = [{"role": "user", "content": message_content}]
    else:
        openai_input = text

    spec = get_spec(model)

    def is_busy(exc):
        if isinstance(exc, APIStatusError):
            return exc.status_code == 429 or exc.status_code >= 500
        return isinstance(exc, APIConnectionError)

    def read_and_reply(request_kwargs):
        """The reply that has the grade, after the model has read what it asked for.

        Nothing is stored, for a public repository too, so that there is one
        way through here.  So each request sends everything again, the
        model's reasoning included, which comes back encrypted.
        """
        items = openai_input
        if isinstance(items, str):
            items = [{"role": "user", "content": items}]
        request_kwargs = {k: v for k, v in request_kwargs.items() if k not in ("input", "timeout")}
        request_kwargs.update(store=False, tools=repository_tools.OPENAI_TOOLS)
        while True:
            reader.next_round()
            if reader.final:
                items = [*items, {"role": "developer", "content": repository_tools.GRADE_NOW}]
                request_kwargs["tool_choice"] = "none"
            resp = reader.ask(
                lambda seconds: client.responses.create(**request_kwargs, input=items, timeout=seconds), is_busy)
            if resp.usage is not None:
                details = getattr(resp.usage, "input_tokens_details", None)
                reader.count(resp.usage.input_tokens, resp.usage.output_tokens,
                             getattr(details, "cached_tokens", None) or 0)
            calls = [item for item in resp.output if item.type == "function_call"]
            if not calls or reader.final:
                return resp
            results = []
            for call in calls:
                text, image = reader.run(call.name, call.arguments)
                results.append({"type": "function_call_output", "call_id": call.call_id, "output": text if image is None else [
                    {"type": "input_text", "text": text}, {"type": "input_image", "image_url": image}]})
            items = [*items, *resp.output, *results]

    def call_openai():
        request_kwargs = {
            "model": model,
            "input": openai_input,
            "timeout": timeout,
        }

        # Grading wants a deterministic answer, so ask for temperature 0
        # where the model allows it. The GPT-5.6 family rejects the
        # parameter outright (Unsupported parameter: temperature is not
        # supported with this model), so the key must be absent rather than
        # set to any value. Unknown models are treated the same way --
        # omitting is the safe default.
        if spec is not None and spec.supports_temperature:
            request_kwargs["temperature"] = 0

        if "web_search" in requested_tools:
            request_kwargs["tools"] = [{"type": "web_search"}]
        else:
            request_kwargs["text"] = {
                "format": {
                    "type": "json_object"
                }
            }

        if reader is not None:
            resp = read_and_reply(request_kwargs)
        else:
            if private:
                request_kwargs["store"] = False
            resp = client.responses.create(**request_kwargs)

        response_text = resp.output_text or ""
        if not response_text.strip():
            raise ValueError("OpenAI response did not contain output_text.")

        normalized_response_text = normalize_json_response_text(response_text)

        try:
            parsed = GraderRawResult.model_validate_json(normalized_response_text)
        except ValidationError as exc:
            raise ValueError(f"Failed to parse OpenAI JSON response: {exc}") from exc

        if reader is not None:
            return parsed, reader.tokens_in, reader.tokens_out, reader.summary()

        tool_call_summary = summarize_tool_calls(resp)

        # Get the total tokens used (input + output)
        if resp.usage is not None:
            inputs_tokens = resp.usage.input_tokens
            output_tokens = resp.usage.output_tokens
        else:
            inputs_tokens = 0
            output_tokens = 0
        return parsed, inputs_tokens, output_tokens, tool_call_summary

    return call_openai


#: Claude counts its thinking toward this as well as the reply.  The largest
#: reply in the probe was a fraction of it.
CLAUDE_MAX_TOKENS = 16_000
#: For a project, whose rubric is long and whose evidence is in many files.
CLAUDE_PROJECT_MAX_TOKENS = 32_000


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


def _closed_object(properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_CLAUDE_OUTCOME = {"type": "string", "enum": ["pass", "fail", "error"]}

#: The reply Claude is held to: GraderRawResult, with ``rubric_eval`` as a
#: list.  Structured outputs need every key of an object named in the schema,
#: and rubric ids differ per question, so the id moves inside each entry and
#: :func:`fold_claude_reply` turns the list back into an object.
CLAUDE_REPLY_SCHEMA = _closed_object({
    "full_explanation": {"type": "string"},
    "feedback": {"type": "string"},
    "result": _nullable(_CLAUDE_OUTCOME),
    "points": _nullable({"type": "number"}),
    "point_parts": _nullable({"type": "array", "items": {"type": "number"}}),
    "result_parts": _nullable({"type": "array", "items": _CLAUDE_OUTCOME}),
    "rubric_eval": {"type": "array", "items": _closed_object({
        "id": {"type": "string"},
        "evidence": {"type": "string"},
        "point_awarded": _nullable({"type": "number"}),
        "result": _nullable({"type": "string", "enum": ["pass", "fail", "feedback", "n/a"]}),
    })},
})

#: Why Claude stopped, for every reason that leaves no grade to read.
_CLAUDE_STOP_MESSAGES = {
    "max_tokens": "Claude's reply was too long and was cut off. Try again.",
    "refusal": "Claude declined to grade this answer. Try again, or choose another model.",
    "schema_enforcement_failed": (
        "Claude's reply did not match the grading format. Try again."
    ),
}


def fold_claude_reply(reply: dict, rubric_ids) -> dict:
    """Turn a :data:`CLAUDE_REPLY_SCHEMA` reply into GraderRawResult's shape.

    Nulls are dropped, so the grader sees an absent field as it does from
    OpenAI.  An id the question does not define is dropped too: Claude Haiku
    once made some up for a question with no rubric, and their points would be
    added to the score.  A repeated id fails the grade, since nothing says
    which entry is right.
    """
    folded = {k: v for k, v in reply.items() if v is not None and k != "rubric_eval"}
    rubric_eval: dict[str, dict] = {}
    for entry in reply["rubric_eval"]:
        rubric_id = entry["id"]
        if rubric_id not in rubric_ids:
            continue
        if rubric_id in rubric_eval:
            raise ValueError(f"Claude graded rubric item {rubric_id!r} twice.")
        rubric_eval[rubric_id] = {
            k: v for k, v in entry.items() if k != "id" and v is not None
        }
    if rubric_eval:
        folded["rubric_eval"] = rubric_eval
    return folded


def claude_content(text: str, image_uris) -> list[dict]:
    """A Messages API user turn: the text, then each data URI as an image."""
    content = [{"type": "text", "text": text}]
    for data_uri in image_uris:
        header, data = data_uri.split(",", 1)
        content.append({"type": "image", "source": {
            "type": "base64",
            "media_type": header.removeprefix("data:").split(";")[0],
            "data": data,
        }})
    return content


def claude_text(resp) -> str:
    """The reply's text.  Its first block can be thinking."""
    return "".join(block.text for block in resp.content if block.type == "text")


#: Errors that can arrive inside a stream, after its 200, for which the SDK
#: would have retried an ordinary request.
_CLAUDE_BUSY_ERRORS = {"api_error", "overloaded_error", "rate_limit_error", "timeout_error"}


def claude_reply_progress(text: str, rubric_ids) -> tuple[str, int]:
    """How far a partly written :data:`CLAUDE_REPLY_SCHEMA` reply has got.

    Returns ``(stage, item)``, a stage of :data:`GRADE_STAGES` and the number
    of the rubric item being written.  Nothing the model wrote is returned,
    since a student sees this.  A key is told from the same words inside a
    string by its quotes, which would be escaped there.
    """
    rubric = re.search(r'(?<!\\)"rubric_eval"\s*:', text)
    if rubric:
        ids = re.findall(r'(?<!\\)"id"\s*:\s*"([^"]*)"', text[rubric.end():])
        item = len({i for i in ids if i in rubric_ids})
        if item:
            return "rubric", item
    if re.search(r'(?<!\\)"feedback"\s*:', text):
        return "feedback", 0
    return "explanation", 0


def _make_anthropic_caller(*, model, api_key, task, timeout, tools, ref_images,
                           student_images, supported_tools, rubric_ids=(), labeled_images=(),
                           on_progress=None, on_thinking=None, private=False, reader=None):
    """Build the callable that grades one request through Claude's Messages API.

    The reply is streamed, so that ``on_progress(stage, item)`` can follow it.
    ``on_thinking(text)`` gets all of Claude's summarized thinking so far.  The
    summary is asked for only when ``on_thinking`` is given; otherwise Claude
    sends none.  Asking changes neither the grade nor the bill.

    ``reader`` (repository_tools.Reader) lets Claude read a project's files.
    ``private`` changes nothing: the Messages API has no stored responses.
    """
    # Imported here so that an environment without the package still grades
    # with OpenAI.
    import anthropic

    if any(tool in supported_tools for tool in (tools or []) if reader is None or tool != repository_tools.TOOL):
        # grade() refuses these with a message for the student.  Never drop
        # the tool and grade without it.
        raise ValueError("Claude cannot grade a question that uses tools yet.")

    # One retry, for a busy server.  The SDK's default of two also retries
    # timeouts, and would keep making paid calls after grade() has given up.
    #
    # A streamed read timeout starts again at every event, so ``timeout`` is
    # also held to from when each request was sent, as it was for a reply that
    # came all at once.  The hook sees the SDK's own retries too.
    requests = {"count": 0, "sent": time.monotonic()}

    def note_request(_request):
        requests.update(count=requests["count"] + 1, sent=time.monotonic())

    client = anthropic.Anthropic(
        api_key=api_key,
        max_retries=0 if reader is not None else 1,     # the reader has its own, within its deadline
        http_client=anthropic.DefaultHttpxClient(event_hooks={"request": [note_request]}),
    )

    content = claude_content(*_build_message_content(task, ref_images, student_images))
    for label, data_uri in labeled_images:
        content += claude_content(label, [data_uri])

    output_config = {"format": {"type": "json_schema", "schema": CLAUDE_REPLY_SCHEMA}}
    spec = get_spec(model)
    if spec is not None and spec.effort is not None:
        output_config["effort"] = spec.effort

    request = {
        "model": model,
        "max_tokens": CLAUDE_MAX_TOKENS,
        "messages": [{"role": "user", "content": content}],
        "output_config": output_config,
        "timeout": timeout,
    }
    if on_thinking is not None:
        # "adaptive" is what these models do when the field is left out.
        request["thinking"] = {"type": "adaptive", "display": "summarized"}

    earlier_thinking = ""       # a project's, from the rounds before this one

    def stream_reply(max_retries, timeout=timeout):
        """One streamed reply, as a whole message."""
        nonlocal earlier_thinking
        text, thinking = "", earlier_thinking
        progress = None

        def report(stage, item=0):
            nonlocal progress
            if on_progress is not None and progress != (stage, item):
                progress = (stage, item)
                on_progress(stage, item)

        files_read = len(reader.repository.read) if reader is not None else 0
        report(*(("reading", files_read) if files_read else ("thinking",)))
        if on_thinking is not None:
            on_thinking(thinking)
        with client.with_options(max_retries=max_retries).messages.stream(
                **{**request, "timeout": timeout}) as stream:
            for event in stream:
                if time.monotonic() - requests["sent"] > timeout:
                    raise ProviderTimeoutError(f"No whole reply after {timeout:g}s.")
                if event.type == "content_block_start":
                    if event.content_block.type == "thinking" and thinking:
                        thinking += "\n\n"
                elif event.type == "content_block_delta":
                    if event.delta.type == "thinking_delta" and event.delta.thinking:
                        thinking += event.delta.thinking
                        if on_thinking is not None:
                            on_thinking(thinking)
                    elif event.delta.type == "text_delta" and on_progress is not None:
                        text += event.delta.text
                        report(*claude_reply_progress(text, rubric_ids))
            message = stream.get_final_message()
        if reader is not None:
            earlier_thinking = thinking
        return message

    def is_busy(exc):
        if isinstance(exc, anthropic.APIStatusError) and exc.status_code != 200:
            return exc.status_code == 429 or exc.status_code >= 500
        return isinstance(exc, anthropic.APIError) and is_retryable(exc)

    def read_and_reply():
        """The reply that has the grade, after Claude has read what it asked for."""
        messages = request["messages"]
        request.update(tools=repository_tools.CLAUDE_TOOLS, max_tokens=CLAUDE_PROJECT_MAX_TOKENS,
                       # Each round sends all the earlier ones again, at the price of a cache read.
                       cache_control={"type": "ephemeral"})
        while True:
            reader.next_round()
            if reader.final:
                messages[-1]["content"].append({"type": "text", "text": repository_tools.GRADE_NOW})
                request["tool_choice"] = {"type": "none"}
            resp = reader.ask(lambda seconds: stream_reply(max_retries=0, timeout=seconds), is_busy)
            # Claude's input_tokens leaves out what was written to the cache or read from it.
            cached = resp.usage.cache_read_input_tokens or 0
            reader.count(resp.usage.input_tokens + (resp.usage.cache_creation_input_tokens or 0) + cached,
                         resp.usage.output_tokens, cached)
            if resp.stop_reason != "tool_use" or reader.final:
                return resp
            results = []
            for block in resp.content:
                if block.type == "tool_use":
                    text, image = reader.run(block.name, block.input)
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": claude_content(text, [image] if image else [])})
            # The whole reply goes back unchanged: its thinking is valid only so.
            messages += [{"role": "assistant", "content": resp.content}, {"role": "user", "content": results}]

    def is_retryable(exc):
        if isinstance(exc, anthropic.APIStatusError):
            return exc.status_code == 200 and exc.type in _CLAUDE_BUSY_ERRORS
        return True

    def call_claude():
        try:
            try:
                resp = read_and_reply() if reader is not None else stream_reply(max_retries=1)
            except (ProviderTimeoutError, anthropic.APIConnectionError,
                    anthropic.APIStatusError) as exc:
                # The SDK retries only until a reply starts, and most of the
                # wait is after that.  Never more than two requests in all.
                if reader is not None or requests["count"] > 1 or not is_retryable(exc):
                    raise
                resp = stream_reply(max_retries=0)
        except anthropic.APITimeoutError as exc:
            raise ProviderTimeoutError(str(exc)) from exc

        # Anything but a finished reply is an error, never a zero.  A refusal
        # is not retried on another model: the grade would come from a model
        # other than the one recorded on the submission.
        if resp.stop_reason != "end_turn":
            raise ValueError(_CLAUDE_STOP_MESSAGES.get(
                resp.stop_reason, f"Claude stopped early ({resp.stop_reason}). Try again."
            ))

        text = claude_text(resp)
        if reader is not None:
            # With tools, the grade is the last text.
            text = next((block.text for block in reversed(resp.content) if block.type == "text"), "")
        try:
            parsed = GraderRawResult.model_validate(fold_claude_reply(json.loads(text), rubric_ids))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValueError(f"Failed to parse Claude JSON response: {exc}") from exc

        if reader is not None:
            return parsed, reader.tokens_in, reader.tokens_out, reader.summary()
        return parsed, resp.usage.input_tokens, resp.usage.output_tokens, ""

    return call_claude


#: Provider dispatch table. `ModelSpec.provider` is the key, so the registry
#: and this table stay in sync by construction -- adding a provider is one new
#: factory plus one entry here, with no edits to grade() or the dispatch.
PROVIDER_CALLERS = {
    "openai": _make_openai_caller,
    "anthropic": _make_anthropic_caller,
}


class Grader:
    SUPPORTED_TOOLS = ["web_search", repository_tools.TOOL]

    # ------------------------------------------------------------------
    # Compatibility shims.
    #
    # The portal-wide half of this class -- the database, the admin
    # preferences file, the student image store and the display formatting of
    # database rows -- moved to PortalStorage (plans/multicourse.md, phase 1)
    # so that several Graders can share one of them.  The names below are kept
    # because routes/api.py, services/gradetests.py, tools/replay_submissions.py
    # and six test modules still reach through a Grader for them; moving those
    # call sites onto the storage object is a later commit, not dead weight.
    #
    # These two are aliases, not copies: the same dict objects PortalStorage
    # uses, so initialize_field_format's in-place defaulting stays visible
    # through either name.
    # ------------------------------------------------------------------
    DB_SCHEMA = PortalStorage.DB_SCHEMA
    FIELD_FORMAT = PortalStorage.FIELD_FORMAT

    
    def __init__(self,
                 scratch_dir : str ="scratch",
                 soln_pkg : str | None = None,
                 storage : PortalStorage | None = None,
                 owns_scratch : bool | None = None,
                 course_id : str | None = None,
                 uploads_dir : str | None = None,
                 ):
        """
        Main Grader service class.

        A Grader owns one course's content: its units, its solution package,
        its scratch directory and the grading path.  Everything global to the
        portal -- the submissions database, the admin preferences file, the
        student image store -- belongs to the PortalStorage it holds.

        Parameters
        ----------
        scratch_dir: str
            Path to the scratch directory for temporary files.
        soln_pkg: str | None
            Path to a solution package (if testing locally).
        storage: PortalStorage | None
            The portal-wide storage service.  Omitted, the Grader builds its
            own, which is what every caller does today; a registry serving
            several courses passes one shared instance so the database is
            opened and migrated once rather than once per course.
        owns_scratch: bool | None
            Whether this instance may clear *scratch_dir* on construction.
            None -- the default -- means "own it if no live Grader already
            does"; see claim_scratch_dir.
        course_id: str | None
            The course this Grader serves, used to resolve its package under
            <storage>/courses/<id>/soln_pkg when *soln_pkg* is not given.
            None keeps the pre-registry <storage>/soln_pkg layout.
        uploads_dir: str | None
            Where save_uploaded_file keeps the archive as uploaded, newest
            UPLOAD_RETENTION retained.  None -- what every caller outside the
            registry passes -- keeps today's behaviour: the archive is written
            to scratch and forgotten.
        """
        self.scratch_dir = scratch_dir
        self.soln_pkg = soln_pkg
        self.course_id = course_id
        self.uploads_dir = uploads_dir
        self._upload_lock = threading.Lock()

        # Opening and migrating the database happens here, inside PortalStorage.
        self.storage = PortalStorage() if storage is None else storage

        # Initialize units dictionary
        self.units = {}
        self.unit_metadata = {}
        self.units_order = []
        self.units_list = []
        self.xml_path_list = []
        self.unit_validation_errors = []
        self.unit_validation_alert = None
        self.course_info = {}
        # The loaded package's version (services/package_info.py), stamped on
        # every submission.  None until a package is loaded.
        self.package_version = None
        self.prompt_builder = PromptBuilder()

        self._prepare_scratch_dir(owns_scratch)

        # Load units from the solution package
        self.load_unit_pkg()

    def _prepare_scratch_dir(self, owns_scratch: bool | None) -> None:
        """Make scratch_dir exist, emptying it first only if we own it.

        Ownership is decided once, here, and recorded on self.owns_scratch so
        that anything else tempted to delete the tree can check.  See
        claim_scratch_dir for why an unconditional rmtree is not safe once more
        than one Grader exists.
        """
        first_claim = claim_scratch_dir(self.scratch_dir)
        self.owns_scratch = first_claim if owns_scratch is None else owns_scratch

        # Remove old scratch directory if it exists and is ours to remove
        if self.owns_scratch and os.path.exists(self.scratch_dir):
            shutil.rmtree(self.scratch_dir)

        # Recreate it fresh
        os.makedirs(self.scratch_dir, exist_ok=True)

       
    # ------------------------------------------------------------------
    # Delegating shims onto PortalStorage.  See the note beside DB_SCHEMA:
    # these exist so that existing callers outside this file keep working, and
    # are meant to be deleted once those callers move.  New code should reach
    # for ``grader.storage`` instead.
    # ------------------------------------------------------------------

    @property
    def db_path(self) -> str:
        """Path to the shared submissions database (PortalStorage.db_path)."""
        return self.storage.db_path

    def temp_modify_db(self):
        """Shim for PortalStorage.temp_modify_db."""
        return self.storage.temp_modify_db()

    def init_db(self):
        """Shim for PortalStorage.init_db."""
        return self.storage.init_db()

    def insert_submission(self, **kwargs):
        """Shim for PortalStorage.insert_submission."""
        return self.storage.insert_submission(**kwargs)

    def _apply_format(self, fmt: str, value):
        """Shim for PortalStorage._apply_format."""
        return self.storage._apply_format(fmt, value)

    def format_db_entry(self, row: dict) -> dict:
        """Shim for PortalStorage.format_db_entry."""
        return self.storage.format_db_entry(row)

    def get_storage_path(self) -> str:
        """Shim for PortalStorage.get_storage_path."""
        return self.storage.get_storage_path()

    def get_db_path(self) -> str:
        """Shim for PortalStorage.get_db_path."""
        return self.storage.get_db_path()

    def get_admin_pref_path(self) -> str:
        """Shim for PortalStorage.get_admin_pref_path."""
        return self.storage.get_admin_pref_path()

    def get_soln_images_path(self) -> str:
        """Shim for PortalStorage.get_soln_images_path."""
        return self.storage.get_soln_images_path()

    @staticmethod
    def initialize_field_format():
        """Shim for PortalStorage.initialize_field_format.

        Safe to call through either name: Grader.FIELD_FORMAT and
        Grader.DB_SCHEMA are the very dicts PortalStorage fills in.
        """
        return PortalStorage.initialize_field_format()

    def new_archive_path(self, name: str | None) -> str:
        """Where an archive is written while it is checked: this process's scratch."""
        base = os.path.basename((name or "").replace("\\", "/")) or "soln_package.zip"
        if self.uploads_dir is None:
            return os.path.join(self.scratch_dir, base)
        # Milliseconds, so that two uploads in the same second are two files.
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%f")[:-3]
        return os.path.join(self.scratch_dir, f"{stamp}_{base}")

    def _keep_archive(self, archive_path: str) -> None:
        """File an archive that has just been loaded, and prune the older ones.

        With an uploads_dir (a registered course) the archive is kept under the
        course, timestamped, and the oldest beyond UPLOAD_RETENTION are pruned:
        keeping the last few costs a few megabytes and buys re-extraction
        without re-upload (plans/multicourse.md, decision 4).  Only a package
        that loaded gets here, so refused ones never push out good ones.

        Without one -- every caller outside the registry -- it stays in scratch.
        """
        if self.uploads_dir is None:
            return
        try:
            os.makedirs(self.uploads_dir, exist_ok=True)
            shutil.move(archive_path, os.path.join(self.uploads_dir, os.path.basename(archive_path)))
            prune_uploads(self.uploads_dir)
        except OSError as exc:
            print(f"[Upload] Could not keep the uploaded archive: {exc}")

    @staticmethod
    def _remove_tree(path: str) -> None:
        def remove_readonly(func, target, excinfo):
            os.chmod(target, 0o666)
            func(target)

        shutil.rmtree(path, onexc=remove_readonly)

    def _stage_uploaded_package(self, archive_path: str):
        """Extract *archive_path* somewhere harmless and check it parses.

        Returns ``(staging_dir, None)`` when the package is usable, or
        ``(None, (payload, status))`` when it is not.  The live package is
        never touched here -- that is the whole point.
        """
        staging = os.path.join(
            self.scratch_dir,
            f"upload-staging-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}",
        )
        os.makedirs(staging, exist_ok=True)

        try:
            extract_package(archive_path, staging)
        except ArchiveError as exc:
            print(f"[Upload] Refused: {exc}")
            return None, ({"error": str(exc)}, 400)
        except Exception as exc:  # noqa: BLE001 -- reported, not raised into a route
            shutil.rmtree(staging, ignore_errors=True)
            print(f"[Upload] Unexpected error while extracting ZIP: {exc}")
            return None, ({"error": "Failed to extract ZIP file."}, 500)

        # Parse the staged copy with the same parser that will serve it.  An
        # archive that unzips but does not load is just as fatal to a course as
        # one that does not unzip, so both have to be caught before the swap.
        try:
            parsed = UnitParser(
                scratch_dir=self.scratch_dir,
                soln_pkg=staging,
                supported_tools=self.SUPPORTED_TOOLS,
                course_id=self.course_id,
            ).parse()
        except Exception as exc:  # noqa: BLE001
            self._remove_tree(staging)
            print(f"[Upload] Staged package failed to parse: {exc}")
            return None, ({"error": f"Failed to load units: {exc}"}, 400)

        if parsed is None or not parsed.units:
            alert = getattr(parsed, "validation_alert", None) if parsed else None
            self._remove_tree(staging)
            print("[Upload] No units found in the staged package")
            return None, (
                {"error": alert or "No valid units found. Check llmgrader_config.xml."},
                400,
            )

        # A unit that fails validation is skipped by the parser, so the package
        # would load without it and the unit would vanish from the course.
        # A unit that is merely empty is not an error (plans/portal_repo.md, 5.0).
        if parsed.validation_errors:
            problems = [error.replace(staging + os.sep, "").replace(staging, "")
                        for error in parsed.validation_errors]
            self._remove_tree(staging)
            print(f"[Upload] Refused: {len(problems)} validation error(s) in the staged package")
            shown = problems[:MAX_REPORTED_PROBLEMS]
            more = len(problems) - len(shown)
            return None, ({
                "error": "The package has validation errors, so nothing was changed. "
                         "Run llmgrader_validate in the course's folder.\n"
                         + "\n".join(shown) + (f"\n... and {more} more" if more else ""),
                "code": "invalid",
            }, 400)

        return staging, None

    def _swap_in_package(self, staging: str, soln_pkg_path: str) -> str | None:
        """Replace the live package with the staged one, keeping a way back.

        The old package is renamed aside, so a failure mid-swap restores what
        was being served rather than leaving the course with no package at
        all.  Returns where it is, for the caller to remove or put back, or
        None when there was no package.
        """
        parent = os.path.dirname(os.path.abspath(soln_pkg_path)) or "."
        os.makedirs(parent, exist_ok=True)

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
        previous = os.path.join(parent, f".{os.path.basename(soln_pkg_path)}.previous-{stamp}")

        had_previous = os.path.isdir(soln_pkg_path)
        if had_previous:
            os.rename(soln_pkg_path, previous)

        try:
            shutil.move(staging, soln_pkg_path)
        except Exception:
            if had_previous:
                if os.path.isdir(soln_pkg_path):
                    self._remove_tree(soln_pkg_path)
                os.rename(previous, soln_pkg_path)
            raise

        return previous if had_previous else None

    def _restore_package(self, previous: str | None, soln_pkg_path: str) -> None:
        """Serve the package set aside by ``_swap_in_package`` again."""
        self._remove_tree(soln_pkg_path)
        if previous is not None:
            os.rename(previous, soln_pkg_path)
        self.soln_pkg = soln_pkg_path
        self.load_unit_pkg()

    def save_uploaded_file(self, file_storage, *, expected_course_id: str | None = None):
        """Save an uploaded form file and load it: see :meth:`load_package_archive`."""
        archive_path = self.new_archive_path(file_storage.filename)
        file_storage.save(archive_path)
        return self.load_package_archive(archive_path, expected_course_id=expected_course_id)

    def load_package_archive(self, archive_path: str, *, expected_course_id: str | None = None,
                             allow_removed: bool = True):
        """Load a solution package ZIP, already on disk, into this course.

        Validate, then swap: the archive is extracted to a staging directory
        and parsed there, and the live package is replaced only once the staged
        one is known to load (plans/multicourse.md, decision 10).  A failure
        after the swap puts the old package back.  *archive_path* is consumed:
        kept with the course's uploads if it loaded, deleted if not.

        *expected_course_id* is the course to load into.  When it is given and
        the archive names a different course, the upload is refused: every
        archive on disk is called ``soln_package.zip``, so picking the wrong
        file for the right course is the likelier mistake.  Renaming a course
        to match the archive is deliberately not offered -- the id is a key in
        three independent stores, and that migration is not this function's to
        make.

        Unless *allow_removed*, a package without a question the course serves
        now is refused.  Links, QR codes and saved answers depend on them.
        """
        with self._upload_lock:
            loaded = False
            try:
                result = self._load_package_archive(archive_path, expected_course_id, allow_removed)
                loaded = isinstance(result, dict)
                if loaded:
                    self._keep_archive(archive_path)
                return result
            finally:
                if not loaded and os.path.exists(archive_path):
                    os.remove(archive_path)

    def _load_package_archive(self, archive_path, expected_course_id, allow_removed):
        soln_pkg_path = self.soln_pkg
        if soln_pkg_path is None:
            return {"error": "Internal error: soln_pkg_path not set"}, 500

        print(f"[Upload] Using solution package path: {soln_pkg_path}")

        staging, failure = self._stage_uploaded_package(archive_path)
        if failure is not None:
            return failure

        try:
            if expected_course_id:
                mismatch = self._course_mismatch(staging, expected_course_id)
                if mismatch is not None:
                    return mismatch

            changes = compare_contents(self.served_contents(), package_contents(staging))
            if changes.removed and not allow_removed:
                print(f"[Upload] Refused: {len(changes.removed)} question(s) would be removed")
                return ({
                    "error": "This package drops questions the course has now: "
                             f"{describe_removed(changes)}. Nothing was changed.",
                    "code": "removed",
                    "removed": [list(item) for item in changes.removed],
                }, 409)

            replaced_version = self.package_version
            previous = self._swap_in_package(staging, soln_pkg_path)
            staging = None
        finally:
            if staging and os.path.isdir(staging):
                self._remove_tree(staging)

        problem = None
        try:
            self.load_unit_pkg()
            if not self.units:
                problem = self.unit_validation_alert or "No valid units found. Check llmgrader_config.xml."
        except Exception as e:  # noqa: BLE001 -- whatever it was, the old package goes back
            problem = f"Failed to load units: {e}"
        if problem is not None:
            print(f"[Upload] {problem} Putting the previous package back.")
            self._restore_package(previous, soln_pkg_path)
            return {"error": problem}, 400

        if previous is not None:
            try:
                self._remove_tree(previous)
            except OSError as exc:
                # The new package is already serving; a leftover directory is
                # untidy, not broken.
                print(f"[Upload] Could not remove the previous package at {previous}: {exc}")

        print(f"[Upload] Loaded {len(self.units)} unit(s): {list(self.units.keys())}")

        return {
            "status": "ok",
            "validation_alert": self.unit_validation_alert,
            "replaced_version": replaced_version,
            "removed": [list(item) for item in changes.removed],
            "removed_text": describe_removed(changes),
        }

    def served_contents(self) -> dict:
        """The units and questions served now, each question with a hash."""
        if not self.soln_pkg:
            return {}
        return {name: questions for name, questions in package_contents(self.soln_pkg).items()
                if name in self.units}

    def _course_mismatch(self, staging: str, expected_course_id: str):
        """``(payload, 409)`` when the staged package is a different course."""
        from llmgrader.services.course_registry import identify_package

        archive_course_id, _source, block = identify_package(staging)
        if archive_course_id == expected_course_id:
            return None

        archive_name = (block.get("name") or archive_course_id).strip()
        if block.get("semester"):
            archive_name = f"{archive_name}, {block['semester']}"

        print(
            f"[Upload] Refused: archive is '{archive_course_id}' but the target "
            f"course is '{expected_course_id}'"
        )
        return (
            {
                "error": (
                    f"This package is for {archive_name} ({archive_course_id}), but you "
                    f"chose to load it into '{expected_course_id}'. Nothing was changed. "
                    "Pick the right archive, or add it as a new course."
                ),
                "archive_course_id": archive_course_id,
                "target_course_id": expected_course_id,
            },
            409,
        )

    def load_unit_pkg(self):
        parser = UnitParser(
            scratch_dir=self.scratch_dir,
            soln_pkg=self.soln_pkg,
            supported_tools=self.SUPPORTED_TOOLS,
            course_id=self.course_id,
        )
        unit_package = parser.parse()

        if unit_package is None:
            # Defensive: treat as empty package
            self.soln_pkg = self.soln_pkg or None
            self.units = {}
            self.unit_metadata = {}
            self.units_order = []
            self.units_list = []
            self.xml_path_list = []
            self.unit_validation_errors = ["Unit package could not be loaded (None returned)"]
            self.unit_validation_alert = "Unit package could not be loaded."
            self.course_info = {}
            self.package_version = None
            return

        self.soln_pkg = unit_package.soln_pkg_path
        self.units = unit_package.units
        self.unit_metadata = unit_package.unit_metadata
        self.units_order = unit_package.units_order
        self.units_list = unit_package.units_list
        self.xml_path_list = unit_package.xml_path_list
        self.unit_validation_errors = unit_package.validation_errors
        self.unit_validation_alert = unit_package.validation_alert
        self.course_info = unit_package.course_info
        self.package_version = package_version(self.soln_pkg)
    
    def build_task_prompt(
        self,
        question_dict: dict,
        student_soln : str,
        part_label: str = "all",
        submission=None,
    ) -> tuple[str, int | list[int] | None]:
        """
        Build the grading prompt sent to the language model.

        Parameters
        ----------
        question_dict: dict
            The question configuration dictionary loaded from the unit package.
        student_soln: str
            The student's submitted solution text.
        part_label: str
            The specific part being graded, or "all" for whole-question grading.
        submission: Submission | None
            The files of a lab, read already.  They take the place of student_soln.

        Returns
        -------
        prompt : str
            The full prompt text to send to the grading model.
        max_points_part : float | list[float]
            If the input `max_points` is None, returns None.
            If part_label == 'all', returns max_points and the question has multiple parts, returns 
            max_points, the list with points for all parts
            If part_label is a specific part or the question has a single part, returns
            the maximum points for that part.  Note that this field is returned even if partial_credit is False,
            since the maximum points may still be relevant for grading and feedback.
        """
        return self.prompt_builder.build_task_prompt(question_dict, student_soln, part_label, submission)

    def grade_post_process(
        self,
        raw_grade: dict,
        partial_credit: bool,
        max_points_part: int | list[int] | None,
        part_labels: list[str] | None = None,
        part_label: str = "all",
        rubrics: dict[str, dict] | None = None,
        rubric_total: str | None = None,
        tools: list[str] | None = None,
        tool_call_summary: str | None = None,
    ) -> GradeResult:
        """
        Fill in derived GradeResult fields that are not returned directly by the grader.
        """
        full_explanation = str(raw_grade.get("full_explanation", ""))
        feedback = str(raw_grade.get("feedback", ""))
        rubric_eval = raw_grade.get("rubric_eval")

        # A feedback-only item (scored="false") reports an analysis and nothing
        # else.  Strip any award or outcome the model attached anyway, so no
        # total, part total or result can count it.
        feedback_only_ids = {
            rubric_id
            for rubric_id, rubric_data in (rubrics or {}).items()
            if isinstance(rubric_data, dict) and rubric_data.get("scored", True) is False
        }
        if isinstance(rubric_eval, dict) and feedback_only_ids:
            cleaned_eval = {}
            for rubric_id, rubric_entry in rubric_eval.items():
                if hasattr(rubric_entry, "model_dump"):
                    rubric_entry = rubric_entry.model_dump()
                if rubric_id in feedback_only_ids and isinstance(rubric_entry, dict):
                    rubric_entry = {"evidence": rubric_entry.get("evidence", "")}
                cleaned_eval[rubric_id] = rubric_entry
            rubric_eval = cleaned_eval

        def total_max_points(value):
            if isinstance(value, list):
                return float(sum(value))
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return float(value)
            return None

        def classify_points(points_value, max_value):
            if max_value is None or points_value is None:
                return "error"
            if points_value >= float(max_value):
                return "pass"
            if points_value > 0:
                return "partial"
            return "fail"

        def aggregate_result(result_parts_value):
            if isinstance(result_parts_value, list):
                if any(part_result == "error" for part_result in result_parts_value):
                    return "error"
                if all(part_result == "pass" for part_result in result_parts_value):
                    return "pass"
                if all(part_result == "fail" for part_result in result_parts_value):
                    return "fail"
                return "partial"
            if result_parts_value == "error":
                return "error"
            if result_parts_value == "pass":
                return "pass"
            if result_parts_value == "fail":
                return "fail"
            return "partial"

        def append_result_table(
            text: str,
            point_parts_value,
            max_point_parts_value,
            result_parts_value,
        ) -> str:
            if isinstance(max_point_parts_value, list):
                row_labels = part_labels if part_labels and len(part_labels) == len(max_point_parts_value) else [str(index + 1) for index in range(len(max_point_parts_value))]
                row_points = point_parts_value if isinstance(point_parts_value, list) else [point_parts_value] * len(max_point_parts_value)
                row_results = result_parts_value if isinstance(result_parts_value, list) else [result_parts_value] * len(max_point_parts_value)
                row_max_points = max_point_parts_value
            else:
                row_labels = [part_label]
                row_points = [point_parts_value]
                row_results = [result_parts_value]
                row_max_points = [max_point_parts_value]

            table_lines = [
                "",
                "| Part | points | max_points | result |",
                "| --- | --- | --- | --- |",
            ]
            for row_label, row_point, row_max_point, row_result in zip(row_labels, row_points, row_max_points, row_results):
                table_lines.append(f"| {row_label} | {row_point} | {row_max_point} | {row_result} |")

            if text:
                return text + "\n" + "\n".join(table_lines)
            return "\n".join(table_lines).lstrip("\n")

        def append_tool_summary(explanation: str, tool_names: list[str] | None, summary: str | None) -> str:
            # The wizard sentinel is matched exactly by the front end; appending
            # a tool line to it silently disables the API key walkthrough.
            if explanation == API_KEY_WALKTHROUGH_TOKEN:
                return explanation

            tool_names = tool_names or []
            tools_line = f"Tools: {', '.join(tool_names)}" if tool_names else "Tools: None"

            if summary:
                summary_block = f"{tools_line}\nTool Summary:\n{summary}"
            else:
                summary_block = tools_line

            if explanation:
                return explanation + "\n\n" + summary_block
            return summary_block

        def append_rubric_feedback(
            feedback_text: str,
            rubric_eval_value,
            rubric_definitions: dict[str, dict] | None,
        ) -> str:
            if not isinstance(rubric_eval_value, dict) or not rubric_eval_value:
                return feedback_text

            def table_cell(value) -> str:
                text = str(value if value is not None else "")
                text = " ".join(text.splitlines())
                return text.replace("|", "\\|").strip()

            rubric_definitions = rubric_definitions or {}
            uses_points = any(
                isinstance(
                    entry.model_dump() if hasattr(entry, "model_dump") else entry,
                    dict,
                )
                and (
                    (entry.model_dump() if hasattr(entry, "model_dump") else entry).get("point_awarded")
                    is not None
                )
                for entry in rubric_eval_value.values()
            )
            value_header = "Points" if uses_points else "Outcome"
            rubric_lines = [
                "",
                "Rubric evaluation:",
                f"| Criteria | {value_header} | Evaluation |",
                "| --- | --- | --- |",
            ]

            note_lines = []
            for rubric_id, rubric_entry in rubric_eval_value.items():
                if hasattr(rubric_entry, "model_dump"):
                    rubric_entry = rubric_entry.model_dump()
                if not isinstance(rubric_entry, dict):
                    continue

                rubric_meta = rubric_definitions.get(rubric_id, {})
                part = rubric_meta.get("part", "all")
                display_text = rubric_meta.get("display_text", rubric_id)

                if rubric_id in feedback_only_ids:
                    # Not a criterion: listed below the table, with no score cell.
                    note_text = " ".join(str(rubric_entry.get("evidence", "")).split())
                    if note_text:
                        label = display_text if part == "all" else f"Part {part}: {display_text}"
                        note_lines.append(f"- **{label}:** {note_text}")
                    continue
                point_adjustment = rubric_meta.get("point_adjustment")
                point_awarded = rubric_entry.get("point_awarded")
                rubric_result = rubric_entry.get("result")
                evidence = str(rubric_entry.get("evidence", "")).strip()

                criteria_text = display_text if part == "all" else f"Part {part}: {display_text}"

                if point_awarded is not None:
                    points_text = f"{point_awarded} / {point_adjustment}"
                else:
                    points_text = str(rubric_result or "")
                rubric_lines.append(
                    "| "
                    + table_cell(criteria_text)
                    + " | "
                    + table_cell(points_text)
                    + " | "
                    + table_cell(evidence or "None")
                    + " |"
                )

            sections = []
            if len(rubric_lines) > 4:
                sections.append("\n".join(rubric_lines))
            if note_lines:
                sections.append("\n".join(["", "Notes:"] + note_lines))
            if not sections:
                return feedback_text

            appendix = "\n\n".join(section.strip("\n") for section in sections)
            if feedback_text:
                return feedback_text + "\n\n" + appendix.lstrip("\n")
            return appendix.lstrip("\n")

        def invalid_grade(message: str) -> GradeResult:
            explanation = full_explanation
            if explanation == API_KEY_WALKTHROUGH_TOKEN:
                # Keep the sentinel intact -- a missing key reaches here on any
                # multi-part question, because the stub grade carries no
                # point_parts.
                pass
            elif explanation:
                explanation += f"\n\n{message}"
            else:
                explanation = message

            if isinstance(max_points_part, list):
                result_parts_value = ["error"] * len(max_points_part)
            else:
                result_parts_value = "error"

            return GradeResult(
                max_point_parts=max_points_part,
                point_parts=None,
                result_parts=result_parts_value,
                result="error",
                full_explanation=explanation,
                feedback=append_rubric_feedback(feedback, rubric_eval, rubrics),
                points=None,
                max_points=total_max_points(max_points_part),
                rubric_eval=rubric_eval,
            )

        max_points_total = total_max_points(max_points_part)

        def rubric_points_total(rubric_eval_value, max_value: float | None, mode: str | None) -> float | None:
            if not isinstance(rubric_eval_value, dict) or not rubric_eval_value:
                return None
            if mode == "flexible":
                return None

            total = 0.0
            saw_numeric_award = False
            for rubric_entry in rubric_eval_value.values():
                if hasattr(rubric_entry, "model_dump"):
                    rubric_entry = rubric_entry.model_dump()
                if not isinstance(rubric_entry, dict):
                    continue

                point_awarded = rubric_entry.get("point_awarded")
                if point_awarded is None:
                    continue
                if not isinstance(point_awarded, (int, float)) or isinstance(point_awarded, bool):
                    return None

                total += float(point_awarded)
                saw_numeric_award = True

            if not saw_numeric_award:
                return None

            if mode == "sum_negative" and max_value is not None:
                total = float(max_value) + total

            if max_value is None:
                return total
            return max(0.0, min(float(max_value), total))

        def rubric_point_parts_total(
            rubric_eval_value,
            rubrics_value: dict[str, dict] | None,
            labels: list[str] | None,
            max_values: list[float] | None,
            mode: str | None,
        ) -> list[float] | None:
            if mode == "flexible":
                return None
            if not isinstance(rubric_eval_value, dict) or not rubric_eval_value:
                return None
            if not isinstance(rubrics_value, dict) or not rubrics_value:
                return None
            if not labels or not max_values or len(labels) != len(max_values):
                return None

            if mode == "sum_negative":
                point_parts_total = [float(value) for value in max_values]
            else:
                point_parts_total = [0.0 for _ in max_values]

            saw_numeric_award = False
            for rubric_id, rubric_entry in rubric_eval_value.items():
                if hasattr(rubric_entry, "model_dump"):
                    rubric_entry = rubric_entry.model_dump()
                if not isinstance(rubric_entry, dict):
                    continue

                point_awarded = rubric_entry.get("point_awarded")
                if point_awarded is None:
                    continue
                if not isinstance(point_awarded, (int, float)) or isinstance(point_awarded, bool):
                    return None

                rubric_data = rubrics_value.get(rubric_id)
                if not isinstance(rubric_data, dict):
                    continue

                rubric_part = rubric_data.get("part", "all")
                if rubric_part == "all":
                    return None

                try:
                    part_index = labels.index(rubric_part)
                except ValueError:
                    return None

                point_parts_total[part_index] += float(point_awarded)
                saw_numeric_award = True

            if not saw_numeric_award:
                return None

            return [
                max(0.0, min(float(max_value), float(point_value)))
                for point_value, max_value in zip(point_parts_total, max_values)
            ]

        if partial_credit:
            if isinstance(max_points_part, list):
                point_parts = rubric_point_parts_total(
                    rubric_eval,
                    rubrics,
                    part_labels,
                    max_points_part,
                    rubric_total,
                )

                if point_parts is None:
                    raw_point_parts = raw_grade.get("point_parts")
                    if not isinstance(raw_point_parts, list) or len(raw_point_parts) != len(max_points_part):
                        return invalid_grade("Grader error: expected point_parts as a list matching the part structure.")

                    point_parts = []
                    for point_value, max_value in zip(raw_point_parts, max_points_part):
                        if not isinstance(point_value, (int, float)) or isinstance(point_value, bool):
                            return invalid_grade("Grader error: all values in point_parts must be numeric.")
                        point_value = float(point_value)
                        if point_value < 0 or point_value > float(max_value):
                            return invalid_grade("Grader error: point_parts contains a value outside the allowed range.")
                        point_parts.append(point_value)

                result_parts = [
                    classify_points(point_value, max_value)
                    for point_value, max_value in zip(point_parts, max_points_part)
                ]
                points = float(sum(point_parts))
                result = aggregate_result(result_parts)

                return GradeResult(
                    max_point_parts=max_points_part,
                    point_parts=point_parts,
                    result_parts=result_parts,
                    result=result,
                    full_explanation=append_tool_summary(
                        full_explanation,
                        tools,
                        tool_call_summary,
                    ),
                    feedback=append_rubric_feedback(
                        append_result_table(feedback, point_parts, max_points_part, result_parts),
                        rubric_eval,
                        rubrics,
                    ),
                    points=points,
                    max_points=max_points_total,
                    rubric_eval=rubric_eval,
                )

            scalar_max_points = max_points_total
            points_value = rubric_points_total(rubric_eval, scalar_max_points, rubric_total)

            if points_value is None:
                raw_points = raw_grade.get("points")
                if not isinstance(raw_points, (int, float)) or isinstance(raw_points, bool):
                    return invalid_grade("Grader error: expected numeric points for this grading mode.")
                points_value = float(raw_points)

            if scalar_max_points is not None and (points_value < 0 or points_value > scalar_max_points):
                return invalid_grade("Grader error: points is outside the allowed range.")

            result_parts = classify_points(points_value, scalar_max_points)
            result = aggregate_result(result_parts)
            return GradeResult(
                max_point_parts=max_points_part,
                point_parts=points_value,
                result_parts=result_parts,
                result=result,
                full_explanation=append_tool_summary(
                    full_explanation,
                    tools,
                    tool_call_summary,
                ),
                feedback=append_rubric_feedback(
                    append_result_table(feedback, points_value, max_points_part, result_parts),
                    rubric_eval,
                    rubrics,
                ),
                points=points_value,
                max_points=max_points_total,
                rubric_eval=rubric_eval,
            )

        valid_results = {"pass", "fail", "error"}
        if isinstance(max_points_part, list):
            raw_result_parts = raw_grade.get("result_parts")
            if not isinstance(raw_result_parts, list) or len(raw_result_parts) != len(max_points_part):
                return invalid_grade("Grader error: expected result_parts as a list matching the part structure.")
            if any(result_value not in valid_results for result_value in raw_result_parts):
                return invalid_grade("Grader error: result_parts contains an invalid value.")

            point_parts = [
                float(max_value) if result_value == "pass" else 0.0
                for result_value, max_value in zip(raw_result_parts, max_points_part)
            ]
            result = aggregate_result(raw_result_parts)

            return GradeResult(
                max_point_parts=max_points_part,
                point_parts=point_parts,
                result_parts=raw_result_parts,
                result=result,
                full_explanation=append_tool_summary(
                    full_explanation,
                    tools,
                    tool_call_summary,
                ),
                feedback=append_rubric_feedback(
                    append_result_table(feedback, point_parts, max_points_part, raw_result_parts),
                    rubric_eval,
                    rubrics,
                ),
                points=float(sum(point_parts)),
                max_points=max_points_total,
                rubric_eval=rubric_eval,
            )

        raw_result = raw_grade.get("result")
        if raw_result not in valid_results:
            return invalid_grade("Grader error: expected result to be pass, fail, or error.")

        point_parts = float(max_points_total) if raw_result == "pass" and max_points_total is not None else 0.0
        return GradeResult(
            max_point_parts=max_points_part,
            point_parts=point_parts,
            result_parts=raw_result,
            result=raw_result,
            full_explanation=append_tool_summary(
                full_explanation,
                tools,
                tool_call_summary,
            ),
            feedback=append_rubric_feedback(
                append_result_table(feedback, point_parts, max_points_part, raw_result),
                rubric_eval,
                rubrics,
            ),
            points=point_parts,
            max_points=max_points_total,
            rubric_eval=rubric_eval,
        )


    def _make_llm_caller(self, provider, model, api_key, task, timeout, tools=None, solution_images=None, ref_solution_images=None, rubric_ids=(), labeled_images=(), on_progress=None, on_thinking=None, private=False, reader=None):
        """
        Creates a function that calls the specified LLM provider with the given parameters.

        Dispatch only: the per-provider work lives in the factories registered
        in :data:`PROVIDER_CALLERS`.

        Parameters
        ----------
        provider: str
            The LLM provider to use, a key of :data:`PROVIDER_CALLERS`.
        model: str
            The model to use for grading.
        api_key: str
            The API key for authentication with the LLM provider.
        task: str
            The input prompt to send to the LLM.
        timeout: float
            The timeout in seconds for the API call.
        tools: list[str] | None
            Built-in tool names enabled for the request.
        solution_images: list[str] | None
            Optional list of base64 data URI strings representing images attached
            by the student alongside their solution.
        ref_solution_images: list[str] | None
            Optional list of base64 data URI strings extracted from the reference
            solution (e.g. from <img> tags in the <solution> CDATA block).
        labeled_images: list[tuple[str, str]]
            A lab's images, as (label, data URI), sent last, each directly after
            its label.
        on_progress, on_thinking: callable | None
            See :meth:`grade`.
        private: bool
            The request has files that the student has not published.
        reader: repository_tools.Reader | None
            For a project, what the model reads the repository with.

        Returns
        -------
        function
            A function that, when called, will execute the API call to the
            specified LLM provider and return:
                result:  GradeResult
                    Grading result
                input_tokens, output_tokens: int
                    Number of tokens used in the API call (input & output)
                tool_call_summary: str | None
                    Summary of any built-in tool calls made
        """
        try:
            factory = PROVIDER_CALLERS[provider]
        except KeyError:
            raise ValueError(f"Unknown provider '{provider}'") from None

        # A provider's SDK given no key falls back to its environment variable,
        # which on a portal would spend the server's key with no allow-list or
        # token limit applied.
        if not _has_key(api_key):
            raise ValueError(f"No API key for provider '{provider}'")

        return factory(
            model=model,
            api_key=api_key,
            task=task,
            timeout=timeout,
            tools=tools,
            ref_images=ref_solution_images or [],
            student_images=solution_images or [],
            supported_tools=self.SUPPORTED_TOOLS,
            rubric_ids=rubric_ids,
            **({"labeled_images": labeled_images} if labeled_images else {}),
            **({"on_progress": on_progress} if on_progress else {}),
            **({"on_thinking": on_thinking} if on_thinking else {}),
            **({"private": True} if private else {}),
            **({"reader": reader} if reader is not None else {}),
        )

    def get_admin_key(self, model: str) -> tuple[str | None, str | None]:
        """
        Determine whether the admin key may be used for this grading request.

        The key is the one saved for the model's own provider.  The allow-list
        and the token limit are shared by every provider.

        Returns:
            (admin_key_or_none, reason_message_or_none)

            If admin_key is None, reason_message contains the full user-facing message.
            If admin_key is not None, reason_message is None.
        """

        prefs = self.load_admin_preferences()
        # stdout is the deploy log stream -- never dump prefs unredacted.
        print(f"Admin preferences loaded: {redact_secrets(prefs)}")
        provider_key = PROVIDER_KEYS[provider_for(model)]
        admin_key = prefs.get(provider_key.pref)

        # 1. No admin key at all
        if not _has_key(admin_key):
            return None, (
                f"Please add your {provider_key.label} API key to continue."
            )

        # 2. Model not allowed for admin usage
        allowed_models = prefs.get("allowedModels", [])
        if model not in allowed_models:
            return None, (
                "This model is not available for the free community service. "
                f"Select another model or add your own {provider_key.label} API key."
            )

        # 3. Token-limit logic
        limit_info = prefs.get("tokenLimit", {})
        token_limit = limit_info.get("limit", 0)
        period = limit_info.get("period", "unlimited")

        # Compute cutoff timestamp based on period
        from datetime import datetime, timedelta

        now = datetime.now(timezone.utc)
        cutoff = None

        if period == "per_hour":
            cutoff = now - timedelta(hours=1)
            reset_period = "hour"
        elif period == "per_day":
            cutoff = now - timedelta(days=1)
            reset_period = "day"
        elif period == "per_week":
            cutoff = now - timedelta(weeks=1)
            reset_period = "week"
        elif period == "per_month":
            cutoff = now - timedelta(days=30)
            reset_period = "month"
        elif period == "unlimited":
            cutoff = None

        # If there is no cutoff, we can skip the DB query and token counting
        if cutoff is None:
            return admin_key, None

        
        # Query DB for token usage in the window
        import sqlite3
        conn = sqlite3.connect(self.storage.db_path)
        cursor = conn.cursor()

        cutoff_str = cutoff.isoformat(timespec="seconds")
        sql = """
            SELECT SUM(tokens_in + tokens_out)
            FROM submissions
            WHERE used_admin_key = 1
            AND timestamp >= ?
        """
        params = (cutoff_str,)
        print(f"Executing DB query:\n{sql}\nWith params: {params}")
        cursor.execute(sql, params)
        total_tokens = cursor.fetchone()[0] or 0
        conn.close()

        # 4. Compare to token limit
        if total_tokens >= token_limit:
            return None, (
                f"The community usage has exceeded the free token limit for this {reset_period}. "
                f"Please add your {provider_key.label} API key to continue."
            )

        # 5. All checks passed
        return admin_key, None

    def api_key_walkthrough(self) -> str:
        """
        Returns a special token that tells the frontend to launch the
        API Key Setup Wizard modal.
        """
        return API_KEY_WALKTHROUGH_TOKEN

    def grade(
            self, 
            question_dict: dict,
            student_soln : str, 
            part_label: str="all",
            unit_name: str = "",
            qtag: str = "",
            provider : str | None = None,
            model: str | None = None,
            api_key: str | None = None,
            timeout: float = 20.,
            solution_images: list[str] | None = None,
            session_id: str | None = None,
            submission=None,
            repository=None,
            is_test: bool = False,
            on_progress=None,
            on_thinking=None) -> GradeResult:
        """
        Grades a student's solution with the requested model.
        
        Parameters
        ----------
        question_dict: dict
            The question configuration dictionary loaded from the unit package.
        student_soln: str
            The student's solution text.
        part_label: str
            The part label to grade (or "all" for whole question).
        unit_name: str
            The unit name for the question.
        qtag: str
            The question tag identifier.
        provider: str
            Optional, and only a cross-check: the model decides its provider,
            and naming a different one raises ValueError.
        model: str | None
            The model to use for grading.  When None, the question's
            preferred_model is used, falling back to DEFAULT_MODEL_SIMPLE.
        api_key: str | None
            The API key (either OpenAI API key or Hugging Face token) to use for authentication.
        timeout: float
            The timeout in seconds for the API call.
        solution_images: list[str] | None
            Optional list of base64 data URI strings representing images attached
            by the student alongside their solution.
        session_id: str | None
            Optional 8-character hex session UUID for analytics (no PII).
        submission: Submission | None
            The files of a lab (services/lab_submission.py), which a question
            with a <submission> needs; student_soln is then their link, or
            for an upload their names and hashes.
        repository: Repository | None
            The student's open repository (services/repository.py), which a
            question with the ``repository`` tool needs.  Its deadline takes
            the place of ``timeout``.
        is_test: bool
            An admin trying a question: stored, and kept out of the statistics.
        on_progress: callable | None
            Called on a worker thread as ``on_progress(stage, item)`` while
            Claude replies, with a stage of GRADE_STAGES.  Safe
            to show a student.  OpenAI models report nothing.
        on_thinking: callable | None
            Called as ``on_thinking(text)`` with Claude's summarized thinking
            so far.  **It can quote the solution, the rubric and a lab's
            private documents**: pass it only for an admin, and do not store
            the text.  Without it, the thinking is never requested.

        Returns
        -------
        grade: dictionary corresponding to GradeResult
            The grading dictionary result containing 'result', 'full_explanation', and 'feedback'.
            Note the pydantic GradeResult model is converted to a dict before returning.
        """
        if question_dict.get("submission") and submission is None:
            raise ValueError(f"'{qtag}' is a lab: it is graded from its files, and none were given.")

        if repository_tools.TOOL in (question_dict.get("tools") or []) and repository is None:
            raise ValueError(f"'{qtag}' is graded from the student's repository, and none was opened.")

        # An explicitly requested model always wins; otherwise the question's
        # preferred_model sets the default, and DEFAULT_MODEL_SIMPLE backstops
        # both.
        model = model or preferred_model_for(question_dict, qtag) or DEFAULT_MODEL_SIMPLE

        model_provider = provider_for(model)
        if provider is not None and provider != model_provider:
            raise ValueError(
                f"Model '{model}' is served by '{model_provider}', not '{provider}'"
            )
        provider = model_provider

        question_text = str(question_dict.get("question_text", ""))
        solution = str(question_dict.get("solution", ""))
        grading_notes = str(question_dict.get("grading_notes", ""))
        required = question_dict.get("required", True) is not False
        partial_credit = question_dict.get("partial_credit", False) is True
        tools = question_dict.get("tools", [])
        parts = question_dict.get("parts", [])
        rubrics = question_dict.get("rubrics", {})
        rubric_total = question_dict.get("rubric_total")
        part_labels = [part.get("part_label", "all") for part in parts]
        max_points = [part.get("points", 0) for part in parts]
        if not qtag:
            qtag = str(question_dict.get("qtag", ""))

        grade = None
        tokens_in = 0
        tokens_out = 0
        timed_out = False
        tool_call_summary = None
        used_admin_key = False
        t0 = time.time()

        task, max_points_part = self.build_task_prompt(
            question_dict,
            student_soln,
            part_label=part_label,
            **({"submission": submission} if submission is not None else {}),
        )
        labeled_images = lab_images(question_dict, submission)
        reader = None
        # What the database keeps: not the list of files, which can be made again from the commit.
        stored_prompt = task
        if repository is not None:
            reader = repository_tools.Reader(repository, on_progress)
            timeout = max(1.0, round(reader.left()))
            stored_prompt = task + repository_tools.RULES
            task = stored_prompt + repository.overview()

        # Before the key check, so nobody is asked for a key that would not help.
        spec = get_spec(model)
        if spec is not None and not spec.supports_web_search and "web_search" in (tools or []):
            detail = (
                f"This question needs web search, which {spec.label} can't use here yet. "
                f"Choose an OpenAI model, such as {default_for_tier('complex').label}."
            )
            grade = {"result": "error", "full_explanation": detail, "feedback": detail}

        # Every provider, not just the first one: this is what applies the
        # allow-list and the token limit to a request that brings no key.
        if grade is None and not _has_key(api_key):
            admin_key, reason = self.get_admin_key(model)
            if admin_key is None:
                token = self.api_key_walkthrough()
                grade = self.grade_post_process(
                    {
                        "result": "error",
                        "full_explanation": token,
                        "feedback": reason,
                    },
                    partial_credit=partial_credit,
                    max_points_part=max_points_part,
                    part_labels=part_labels,
                    part_label=part_label,
                    rubrics=rubrics,
                    rubric_total=rubric_total,
                    tools=tools,
                ).model_dump()
                # Which key to ask for, so the browser opens the right
                # instructions.  Not part of GradeResult.
                grade["provider"] = provider
                return grade
            api_key = admin_key
            used_admin_key = True

        # Only attempt API call if no error yet
        if grade is None:
            log_std(f'Calling {provider} for grading...')
            
            # Create the API call function
            try:
                call_llm = self._make_llm_caller(
                    provider, model, api_key, task, timeout,
                    tools=tools,
                    solution_images=solution_images or [],
                    ref_solution_images=question_dict.get("solution_images", []),
                    rubric_ids=set(rubrics or {}),
                    **({"labeled_images": labeled_images} if labeled_images else {}),
                    **({"on_progress": on_progress} if on_progress else {}),
                    **({"on_thinking": on_thinking} if on_thinking else {}),
                    **({"private": True} if submission is not None and submission.private else {}),
                    **({"reader": reader} if reader is not None else {}),
                )
            except Exception as e:
                detail = f"Failed to initialize LLM client: {e}"
                grade = {
                    "result": "error",
                    "full_explanation": detail,
                    "feedback": f"Initialization failed. {detail}"
                }

        if grade is None:

            executor = ThreadPoolExecutor(max_workers=1)
            future = executor.submit(call_llm)
            
            try:
                additional_timeout = 5.0  # seconds
                total_timeout = timeout + additional_timeout
                
                # Get the result with timeout
                response, tokens_in, tokens_out, tool_call_summary = future.result(timeout=total_timeout)
                grade = response.model_dump()
                log_std(f"Received response from {provider}.")

            except ThreadTimeoutError:
                # Thread timed out
                timed_out = True
                log_error(f"Thread timed out after {total_timeout} seconds.")
                explanation = (
                    f"{provider} API did not respond within {total_timeout} seconds. "
                    f"(timeout={timeout}, extra={additional_timeout})."
                )
                grade = {
                    "result": "error",
                    "full_explanation": explanation,
                    "feedback": (
                        f"{provider} server not responding in time. Try again. "
                        f"{explanation}"
                    )
                }

            except SubmissionError as e:
                # GitHub failed while the model was reading.  The message is for the student.
                grade = {"result": "error", "full_explanation": str(e), "feedback": str(e)}

            except (APITimeoutError, ProviderTimeoutError, repository_tools.OutOfTime):
                timed_out = True
                log_error(f"{provider} API call timed out at the SDK level.")
                # SDK-level timeout
                explanation = (
                    f"{provider} API responded with a timeout after {timeout} seconds."
                )
                grade = {
                    "result": "error",
                    "full_explanation": explanation,
                    "feedback": (
                        "The grading request took too long to process. "
                        f"{explanation}"
                    )
                }
            
            except Exception as e:
                log_error(f"{provider} API call failed: {str(e)}")
                detail = f'{provider} API call failed: {str(e)}'
                grade = {
                    'result': 'error',
                    'full_explanation': detail,
                    'feedback': (
                        f'There was an error while trying to grade the solution '
                        f'using {provider}. {detail}'
                    )}
            finally:
                # IMPORTANT: do NOT overwrite grade here
                executor.shutdown(wait=False, cancel_futures=True)

        if reader is not None:
            # Also for a grade that failed: its earlier requests were paid for.
            tokens_in, tokens_out = reader.tokens_in, reader.tokens_out
            tool_call_summary = reader.summary()
        kept = repository.submission() if repository is not None else submission

        grade = self.grade_post_process(
            grade,
            partial_credit=partial_credit,
            max_points_part=max_points_part,
            part_labels=part_labels,
            part_label=part_label,
            rubrics=rubrics,
            rubric_total=rubric_total,
            tools=tools,
            tool_call_summary=tool_call_summary,
        ).model_dump()
        if kept is not None:
            # In the feedback, so that it reaches the student and Gradescope too.
            grade["feedback"] = f"{grade['feedback']}\n\n{kept.summary()}".strip()

        # ---------------------------------------------------------
        # 4. Save raw response to scratch/resp.json
        # ---------------------------------------------------------
        resp_path = os.path.join(self.scratch_dir, "resp.json")
        with open(resp_path, "w", encoding="utf-8") as f:
            f.write(json.dumps(grade, indent=2))
        
        # ---------------------------------------------------------
        # 5. Persist student solution images to storage_path/soln_images/
        # ---------------------------------------------------------
        saved_image_paths = self.save_solution_images(solution_images or [])

        # Files that the student has not published are not kept.
        if submission is not None and submission.private:
            stored_prompt, _ = self.build_task_prompt(
                question_dict, student_soln, part_label=part_label, submission=submission.without_contents())

        # ---------------------------------------------------------
        # 6. Log submission to database (ALWAYS happens)
        # ---------------------------------------------------------
        t1 = time.time()
        latency_ms = int((t1 - t0) * 1000)
        point_parts = grade.get("point_parts")
        max_point_parts = grade.get("max_point_parts")
        result_parts = grade.get("result_parts")
        self.storage.insert_submission(
            timestamp=datetime.now(timezone.utc).isoformat(),
            client_id=session_id,
            # None for a Grader built without a course (llmgrader_test, the
            # replay tool); the column is nullable and stays NULL.
            course_id=self.course_id,
            package_version=self.package_version,
            question_text=question_text,
            ref_soln=solution,
            grading_notes=grading_notes,
            student_soln=student_soln,
            submission_commit=kept.commit if kept is not None else None,
            submission_source=(kept.source or None) if kept is not None else None,
            submission_files=json.dumps(kept.record()) if kept is not None else None,
            is_test=1 if is_test else None,
            part_label=part_label,
            unit_name=unit_name,
            qtag=qtag,
            required=required,
            partial_credit=partial_credit,
            tools_json=json.dumps(tools if tools is not None else []),
            model=model,
            timeout=timeout,
            latency_ms=latency_ms,
            raw_prompt=stored_prompt,
            result=grade.get("result", "error"),
            full_explanation=grade.get("full_explanation", ""),
            feedback=grade.get("feedback", ""),
            point_parts_json=json.dumps(point_parts) if isinstance(point_parts, list) else None,
            max_point_parts_json=json.dumps(max_point_parts) if isinstance(max_point_parts, list) else None,
            result_parts_json=json.dumps(result_parts),
            points=grade.get("points"),
            max_points=grade.get("max_points"),
            tokens_in = tokens_in,
            tokens_out = tokens_out,
            timed_out=1 if timed_out else 0,
            used_admin_key=used_admin_key,
            solution_image_paths_json=json.dumps(saved_image_paths) if saved_image_paths else None,
        )

        # Token counts ride out on the response dict for display only.  They are
        # already recorded on the submission row above, so they are deliberately
        # not part of GradeResult and never reach the feedback column.
        grade["tokens_in"] = tokens_in
        grade["tokens_out"] = tokens_out

        return grade
        
    
    def load_solution_file(self, text):
        """
        Parse a student solution file or reference solution file.
        Return a dict keyed by qtag, matching the new JSON structure.
        """

        # Parse the LaTeX solution file
        items = parse_latex_soln(text)   # now returns dict: qtag -> {question, solution, grading}

        if not isinstance(items, dict):
            print("ERROR: parse_latex_soln did not return a dict keyed by qtag.")
            return {"error": "Invalid solution file format"}

        resp = {}
        for qtag, entry in items.items():
            resp[qtag] = {
                "question_latex": entry.get("question_latex", ""),
                "solution": entry.get("solution", ""),
                "grading_notes": entry.get("grading", "")
            }

        print(f"Loaded solution file with {len(resp)} qtags.")
        return resp
    
    # Map from MIME subtype to file extension
    _MIME_EXT = {
        "png": "png",
        "jpeg": "jpg",
        "jpg": "jpg",
        "gif": "gif",
        "webp": "webp",
    }

    def save_solution_images(self, solution_images: list[str]) -> list[str]:
        """
        Persist a list of base64 data URI strings to the portal-wide
        soln_images/ directory (PortalStorage.get_soln_images_path()).

        Each image is saved as ``<uuid>.<ext>`` where the extension is derived
        from the data URI MIME type (e.g. ``data:image/png;base64,...``).

        Parameters
        ----------
        solution_images: list[str]
            List of base64 data URI strings (may be empty).

        Returns
        -------
        list[str]
            Relative paths of the saved images, e.g. ``["soln_images/abc123.png"]``.
            Returns an empty list if *solution_images* is empty.
        """
        if not solution_images:
            return []

        images_dir = self.storage.get_soln_images_path()
        saved_paths = []

        for data_uri in solution_images:
            try:
                # data:image/<subtype>;base64,<data>
                if not data_uri.startswith("data:"):
                    print(f"[save_solution_images] Skipping non-data-URI string")
                    continue

                header, _, b64data = data_uri.partition(",")
                # header looks like "data:image/png;base64"
                mime_part = header.split(":")[1].split(";")[0]  # "image/png"
                subtype = mime_part.split("/")[-1].lower()      # "png"
                ext = self._MIME_EXT.get(subtype, "bin")

                filename = f"{uuid.uuid4().hex}.{ext}"
                filepath = os.path.join(images_dir, filename)

                image_bytes = base64.b64decode(b64data)
                with open(filepath, "wb") as f:
                    f.write(image_bytes)

                saved_paths.append(f"soln_images/{filename}")
            except Exception as e:
                print(f"[save_solution_images] Failed to save image: {e}")

        return saved_paths

    def load_admin_preferences(self) -> dict:
        """
        Load admin preferences from the JSON file at
        PortalStorage.get_admin_pref_path().  The file is portal-wide; this
        reader stays on Grader because the grading path is its only caller.

        Returns the stored dict on success, or a default dict if the file
        does not exist or contains malformed JSON.
        """
        defaults = {
            **{key.pref: "" for key in PROVIDER_KEYS.values()},
            # None, not [] -- an absent config has never been configured, so
            # migrate_allowed_models seeds it from the registry rather than
            # reading it as a deliberate "community key disabled".
            "allowedModels": None,
            "tokenLimit": {
                "limit": 0,
                "period": "unlimited"
            }
        }

        path = self.storage.get_admin_pref_path()
        if not os.path.exists(path):
            defaults["allowedModels"] = migrate_allowed_models(None)
            return defaults

        try:
            with open(path, "r", encoding="utf-8") as f:
                prefs = json.load(f)
        except (json.JSONDecodeError, OSError):
            return defaults

        # A stored allow-list names models by id, so a slate refresh leaves it
        # pointing at retired ones -- which would block every model the UI can
        # offer. Migrate on read rather than rewriting the file. A missing key
        # is seeded from the registry; an explicit [] stays disabled.
        prefs["allowedModels"] = migrate_allowed_models(prefs.get("allowedModels"))
        return prefs
