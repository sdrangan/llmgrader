"""The LLM half of the exam parser: which problem the writing on each page answers.

The deterministic half (``align``) knows which *printed* page every scanned
page is.  It cannot know where a student actually wrote an answer: "P2 cont.
on last page", Problem 3 worked in Problem 2's space, an added sheet that
covers two problems.  So one model call per student looks at every page with
writing on it, each labelled with what ``align`` found it to be, and says
which problems the handwriting on it belongs to, with a line of evidence.

The router never sees a cover page -- the cover is gone before ``split``
runs, and that step is deterministic on purpose, so anonymity does not rest
on a model.  It is given the problems' statements and parts, never the
solution or the rubric: it sorts, it does not grade.

One call per student rather than per page, so that "see page 12" can be
followed.  The reply is cached in ``split/<id>/route.json`` keyed by model and
by a hash of every page image sent, so re-running ``split`` costs nothing
unless the scan or the model changed (``reroute=True`` forces a new call).
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .pagemap import ANSWER, BACK, EXTRA, QUESTION, PageMap

ROUTE_VERSION = 3          # 2: the router reads each page's footer itself

#: Rough tokens, for --dry-run's estimate only.
IMAGE_TOKENS_ESTIMATE = 1400       # measured: a Letter page at 110 dpi, gpt-5.6-luna
PROMPT_TOKENS_ESTIMATE = 1500
OUTPUT_TOKENS_PER_PAGE = 120

#: Characters of each problem statement the router is shown: enough to
#: recognise the work, short enough that ten problems stay cheap.
QUESTION_TEXT_LIMIT = 900

ADDED = "added"
ADDED_EXTRA = "added-extra"


class RouteError(Exception):
    pass


@dataclass
class RoutePage:
    """One page sent to the router."""
    scan: int            # 1-based, in the anonymous scan
    label: str           # what align found it to be, in words
    image: str           # file name of its PNG under split/<id>/pages/
    sha: str             # sha256 of that PNG, for the cache


@dataclass
class Work:
    problem: int
    parts: list[str] = field(default_factory=list)
    evidence: str = ""


@dataclass
class PageRoute:
    scan: int
    work: list[Work] = field(default_factory=list)
    identity_visible: bool = False
    printed_page: int = 0       # the n of its "Page n of N" footer; 0 for a back or added paper

    @property
    def problems(self) -> list[int]:
        seen: list[int] = []
        for w in self.work:
            if w.problem not in seen:
                seen.append(w.problem)
        return seen

    def evidence_for(self, problem: int) -> str:
        return "; ".join(w.evidence for w in self.work if w.problem == problem and w.evidence)


@dataclass
class Routing:
    model: str
    pages: list[PageRoute]
    tokens_in: int = 0
    tokens_out: int = 0
    cached: bool = False

    def for_scan(self, scan: int) -> PageRoute | None:
        return next((p for p in self.pages if p.scan == scan), None)


# ----------------------------------------------------------------- labels


def page_label(role: str, questions: list[int], printed: str, total_printed: int,
               after_problems: list[int] | None = None) -> str:
    """What the router is told a page is, from what align found."""
    def problems(ns: list[int]) -> str:
        return " and ".join(f"Problem {n}" for n in ns) if ns else "no problem"

    page = f" (printed page {printed} of {total_printed})" if printed else ""
    if role == QUESTION:
        return f"printed page for {problems(questions)}, with its statement{page}"
    if role == ANSWER:
        return f"printed answer page for {problems(questions)}{page}"
    if role == EXTRA:
        return f"printed extra page, for any problem{page}"
    if role == BACK:
        return f"back of the page printed for {problems(questions)}"
    if role == ADDED_EXTRA:
        return "a sheet the student added, scanned among the extra pages"
    if role == ADDED:
        return f"a sheet the student added, scanned after the pages for {problems(after_problems or questions)}"
    return role


# ----------------------------------------------------------------- prompt


def _plain(text: str) -> str:
    text = re.sub(r"<(br|/p|/li|/div|/h\d|/tr|/td|/th|li)\b[^>]*>", "\n", text or "", flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def page_list(page_map: PageMap) -> str:
    """What each printed page of the exam is, by its footer number."""
    total = max((int(p.printed) for p in page_map.pages if p.printed.isdigit()), default=0)
    lines = [f"The exam has {total} printed pages, each with a footer \"Page n of {total}\"."]
    for p in page_map.pages:
        if not p.printed:
            continue
        ns = " and ".join(f"Problem {n}" for n in p.questions)
        what = {"cover": "the cover sheet (removed before you see the exam)",
                QUESTION: f"the statement of {ns}", ANSWER: f"an answer page for {ns}",
                EXTRA: "an extra page, for any problem"}.get(p.role, p.role)
        lines.append(f"  Page {p.printed}: {what}")
    return "\n".join(lines)


def exam_text(page_map: PageMap, questions: dict[str, dict]) -> str:
    """Everything the router is told about the exam: its problems and its pages."""
    return problem_list(page_map, questions) + "\n\nTHE PRINTED PAGES\n\n" + page_list(page_map)


def problem_list(page_map: PageMap, questions: dict[str, dict]) -> str:
    """The problems as the router sees them: number, title, parts, statement.
    Never the solution, the grading notes or the rubric."""
    blocks = []
    for q in page_map.questions:
        qd = questions.get(q.qtag) or {}
        parts = [str(p.get("part_label") or "").strip() for p in (qd.get("parts") or [])]
        parts = [p for p in parts if p and p != "all"]
        head = f"Problem {q.number}: {q.qtag}"
        if parts:
            head += f" (parts {', '.join(parts)})"
        text = _plain(str(qd.get("question_text") or ""))
        if len(text) > QUESTION_TEXT_LIMIT:
            text = text[:QUESTION_TEXT_LIMIT].rsplit(" ", 1)[0] + " ..."
        blocks.append(head + "\n" + text)
    return "\n\n".join(blocks)


INSTRUCTIONS = """\
You are sorting one student's handwritten exam into problems before it is
graded by someone else. Do not grade anything and do not solve anything.

THE EXAM'S PROBLEMS

{problems}

THE STUDENT'S PAGES

The images below are the pages of the student's scan that are not blank, in
the order they were scanned. Pages can be out of order, and some may be
missing. Some are printed exam pages, with the "Page n of N" footer; others
are the blank back of a printed page, or paper the student added, with only
handwriting on them. A printed page says which problem it is for, but
students do not always stay there. They continue an answer on the back of a page, on an extra
page or on paper they added; they sometimes answer one problem in the space
of another; and they leave pointers such as "continued on page 12",
"see back", "P3 cont.", "from front" or arrows.

For each image, give printed_page: the n of its "Page n of N" footer, or 0
if the page has no such footer (a back, or added paper). Read the footer on
that image itself. Do not number pages by their order: sheets can be missing
or out of order, so the page after printed page 7 is not always page 8. Then list every
problem the student's handwritten work on that page belongs to, with the parts if you can tell, and one short line of evidence:
a label or pointer the student wrote, or what the work is about (for example
"integration by parts with u = x", "continues 2(b) from page 5").

- Decide from the student's handwriting. The printed header is the best guess
  only when the work itself gives no other sign.
- Follow the student's own pointers. Page numbers they write refer to the
  printed page numbers.
- Only the student's handwriting counts as work. A printed page with nothing
  written on it gets an empty list: that is how a blank answer is found.
- One page can hold work for more than one problem: list each.
- If a page has no work toward any problem (stray marks, a crossed-out start
  with nothing else, a doodle), give an empty list for it.
- Set identity_visible to true if a name, student ID, NetID or signature is
  written on the page. Do not transcribe it.

Return one entry for every image, using the image numbers given.
"""

ROUTE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["pages"],
    "properties": {
        "pages": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["image", "printed_page", "work", "identity_visible"],
                "properties": {
                    "image": {"type": "integer"},
                    "printed_page": {"type": "integer"},
                    "work": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["problem", "parts", "evidence"],
                            "properties": {
                                "problem": {"type": "integer"},
                                "parts": {"type": "array", "items": {"type": "string"}},
                                "evidence": {"type": "string"},
                            },
                        },
                    },
                    "identity_visible": {"type": "boolean"},
                },
            },
        },
    },
}


def build_content(problems_text: str, pages: list[RoutePage], images: dict[str, bytes]) -> list[dict]:
    """The message content: the instructions, then each page's label and image."""
    content = [{"type": "input_text", "text": INSTRUCTIONS.format(problems=problems_text)}]
    for k, page in enumerate(pages, start=1):
        content.append({"type": "input_text", "text": f"Image {k}: {page.label}."})
        uri = "data:image/png;base64," + base64.b64encode(images[page.image]).decode("ascii")
        content.append({"type": "input_image", "image_url": uri})
    return content


def make_openai_router(*, model: str, api_key: str | None, timeout: float):
    """``call(content) -> (reply text, tokens in, tokens out)``, through the
    Responses API with the same client and temperature gate as the grader,
    and the reply pinned to ``ROUTE_SCHEMA``."""
    from llmgrader.services.grader import OpenAI
    from llmgrader.services.models import get_spec

    client = OpenAI(api_key=api_key)
    spec = get_spec(model)

    def call(content: list[dict]) -> tuple[str, int, int]:
        kwargs = {
            "model": model,
            "input": [{"role": "user", "content": content}],
            "timeout": timeout,
            "text": {"format": {"type": "json_schema", "name": "exam_page_routing",
                                "schema": ROUTE_SCHEMA, "strict": True}},
        }
        if spec is not None and spec.supports_temperature:
            kwargs["temperature"] = 0
        resp = client.responses.create(**kwargs)
        text = resp.output_text or ""
        if not text.strip():
            raise RouteError("the model returned no text")
        usage = resp.usage
        return text, (usage.input_tokens or 0) if usage else 0, (usage.output_tokens or 0) if usage else 0

    return call


def parse_reply(text: str, pages: list[RoutePage], problem_numbers: set[int]) -> list[PageRoute]:
    """The router's JSON, mapped back from image numbers to scan pages.
    Unknown problems are dropped; an image the reply leaves out gets no route."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RouteError(f"the reply is not JSON: {exc}") from None
    routes: dict[int, PageRoute] = {}
    for entry in data.get("pages") or []:
        k = entry.get("image")
        if not isinstance(k, int) or not 1 <= k <= len(pages):
            continue
        scan = pages[k - 1].scan
        work = [Work(int(w["problem"]), [str(p) for p in w.get("parts") or []], str(w.get("evidence") or "").strip())
                for w in entry.get("work") or []
                if isinstance(w.get("problem"), int) and w["problem"] in problem_numbers]
        printed = entry.get("printed_page")
        routes[scan] = PageRoute(scan, work, bool(entry.get("identity_visible")),
                                 printed if isinstance(printed, int) and printed > 0 else 0)
    return [routes[p.scan] for p in pages if p.scan in routes]


# ----------------------------------------------------------------- cache


def _cache_key(model: str, pages: list[RoutePage], problems_text: str) -> dict:
    return {
        "version": ROUTE_VERSION,
        "model": model,
        "problems_sha": hashlib.sha256(problems_text.encode("utf-8")).hexdigest()[:16],
        "pages": [{"scan": p.scan, "label": p.label, "sha": p.sha} for p in pages],
    }


def read_cache(path: Path, model: str, pages: list[RoutePage], problems_text: str) -> Routing | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if data.get("key") != _cache_key(model, pages, problems_text):
        return None
    routes = [PageRoute(r["scan"], [Work(**w) for w in r["work"]], r["identity_visible"],
                        r.get("printed_page", 0))
              for r in data.get("routes") or []]
    return Routing(model, routes, data.get("tokens_in", 0), data.get("tokens_out", 0), cached=True)


def write_cache(path: Path, routing: Routing, pages: list[RoutePage], problems_text: str) -> None:
    path.write_text(json.dumps({
        "key": _cache_key(routing.model, pages, problems_text),
        "tokens_in": routing.tokens_in,
        "tokens_out": routing.tokens_out,
        "routes": [asdict(r) for r in routing.pages],
    }, indent=2), encoding="utf-8")


def route(pages: list[RoutePage], images: dict[str, bytes], problems_text: str,
          problem_numbers: set[int], *, model: str, call) -> Routing:
    """One routing call.  *call* is ``make_openai_router(...)`` or a stand-in."""
    if not pages:
        return Routing(model, [])
    text, tokens_in, tokens_out = call(build_content(problems_text, pages, images))
    return Routing(model, parse_reply(text, pages, problem_numbers), tokens_in, tokens_out)


def estimate_cost(model: str, page_counts: list[int]) -> float | None:
    """Rough dollars for routing students with these many pages each."""
    from llmgrader.services.gradetests import price_call
    from llmgrader.services.models import get_spec

    spec = get_spec(model)
    if spec is None:
        return None
    total = 0.0
    for n in page_counts:
        if not n:
            continue
        usd, _ = price_call(spec, PROMPT_TOKENS_ESTIMATE + IMAGE_TOKENS_ESTIMATE * n, OUTPUT_TOKENS_PER_PAGE * n)
        total += usd
    return total


def sha_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]
