"""Probe: can Claude grade through the portal's own prompt?  (plans/claude_provider.md, step 1)

A one-off measurement, not part of the package.  Each case is graded with the
grader's own prompt and post-processing; only the model call is new.  It
compares two reply formats:

  A  one fixed JSON schema, with rubric_eval as a list folded back to an object
  C  no enforcement; the reply is cleaned up and parsed as today

Every answer used is written by the instructor, by a model, or invented for the
documentation.  No student work is sent.

    python tools/probe_claude_grading.py --dry-run     # free: calls and estimate
    python tools/probe_claude_grading.py --mock        # free: fake local server
    python tools/probe_claude_grading.py --out X.json  # costs money

Needs `pip install "anthropic>=2,<3"` and a key in PROBE_ANTHROPIC_KEY (on
Windows, one set after the shell started is read from the user environment).
The usual name, ANTHROPIC_API_KEY, is avoided on purpose: Claude Code reads it
too, and would bill its own work to the key.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from llmgrader.services import gradetests as gt
from llmgrader.services.grader import (
    GraderRawResult, _build_message_content, normalize_json_response_text,
)

REPO = Path(__file__).resolve().parents[1]
HWDESIGN = REPO.parent / "hwdesign-soln"

#: Dollars per million tokens (input, output); Haiku's rate is for prompts to 100K.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-opus-5-6": (4.0, 20.0),
}
SEARCH_USD = 0.01
KEY_VAR = "PROBE_ANTHROPIC_KEY"
MAX_TOKENS = 16000
#: (format, effort) pairs run for every model and case.
ARMS = [("A", "medium"), ("A", "low"), ("C", "medium")]

IMAGE_TESTS = """<unit_test unit="{unit}">
  <case id="mock_scan" qtag="A double integral">
    <description>The documentation's invented scan: 1/2 dropped, 7/10.</description>
    <solution>My answer is in the attached image.</solution>
    <images><image>{image}</image></images>
    <expected_points><part label="a" min="3"/><part label="b" min="4" max="4"/></expected_points>
    <expected_rubrics>
      <item id="b_sub" min="0" max="0"/><item id="b_final" min="0" max="0"/>
    </expected_rubrics>
  </case>
</unit_test>
"""
WEB_TESTS = """<unit_test unit="{unit}">
  <case id="web_ampere" qtag="q_web">
    <description>A correct answer on a question with web search.</description>
    <solution>The ampere is defined by fixing the elementary charge e to 1.602176634e-19 coulomb, per the SI brochure.</solution>
    <expected_result>pass</expected_result>
  </case>
</unit_test>
"""


def nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


def closed(properties: dict) -> dict:
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


OUTCOME = {"type": "string", "enum": ["pass", "fail", "error"]}
SCHEMA = closed({
    "full_explanation": {"type": "string"},
    "feedback": {"type": "string"},
    "result": nullable(OUTCOME),
    "points": nullable({"type": "number"}),
    "point_parts": nullable({"type": "array", "items": {"type": "number"}}),
    "result_parts": nullable({"type": "array", "items": OUTCOME}),
    "rubric_eval": {"type": "array", "items": closed({
        "id": {"type": "string"},
        "evidence": {"type": "string"},
        "point_awarded": nullable({"type": "number"}),
        "result": nullable({"type": "string", "enum": ["pass", "fail", "feedback", "n/a"]}),
    })},
})


def fold(reply: dict) -> dict:
    """Format A back to the grader's shape: nulls dropped, rubric_eval by id."""
    out = {k: v for k, v in reply.items() if v is not None and k != "rubric_eval"}
    rubric = {}
    for entry in reply["rubric_eval"]:
        item_id = entry["id"]
        if item_id in rubric:
            raise ValueError(f"duplicate rubric id {item_id!r}")
        rubric[item_id] = {k: v for k, v in entry.items() if k != "id" and v is not None}
    if rubric:
        out["rubric_eval"] = rubric
    return out


def final_text(content) -> str:
    """The text after the last tool block; anything earlier is narration."""
    last = max((i for i, b in enumerate(content) if "tool" in b.type), default=-1)
    return "".join(b.text for b in content[last + 1:] if b.type == "text")


def load_cases(env) -> list:
    """Bind each case to the grader that will prompt and score it."""
    made = Path(env.root) / "cases"
    made.mkdir()
    image = made / "image.xml"
    image.write_text(IMAGE_TESTS.format(
        unit=(REPO / "example_repo/exams/dblint_exam.xml").as_posix(),
        image=(REPO / "example_repo/exams/mock/dblint_hand.png").as_posix()), encoding="utf-8")
    web = made / "web.xml"
    web.write_text(WEB_TESTS.format(
        unit=(REPO / "tests/live/fixtures/unit_live.xml").as_posix()), encoding="utf-8")
    wanted = [
        ("binary", REPO / "example_repo/unit1/tests/calculus_tests.xml", "power_rule_confusion"),
        ("partial", REPO / "example_repo/unit3/tests/circuits_tests.xml", "rc_ignores_initial_charge"),
        ("long", HWDESIGN / "units/unit06_timing/prob/tests/timing_tests.xml", "two_sum_stages"),
        ("image", image, "mock_scan"),
        ("web", web, "web_ampere"),
    ]
    options = gt.RunOptions(case_ids=[case_id for _, _, case_id in wanted])
    planned, _ = gt._plan_run([str(path) for _, path, _ in wanted], options, env, None, None)
    names = {case_id: name for name, _, case_id in wanted}
    return [(names[item.case.case_id], item) for item in planned]


def build_request(item, model: str, fmt: str, effort: str) -> dict:
    question = item.question_dict
    task, _ = item.grader.build_task_prompt(question, item.case.solution, part_label="all")
    text, uris = _build_message_content(
        task, question.get("solution_images") or [],
        gt.load_case_images(item.case, item.file_path))
    content = [{"type": "text", "text": text}]
    for uri in uris:
        head, data = uri.split(",", 1)
        content.append({"type": "image", "source": {
            "type": "base64", "media_type": head[5:].split(";")[0], "data": data}})
    request = {"model": model, "max_tokens": MAX_TOKENS,
               "messages": [{"role": "user", "content": content}],
               "output_config": {"effort": effort}}
    if fmt == "A":
        request["output_config"]["format"] = {"type": "json_schema", "schema": SCHEMA}
    if "web_search" in (question.get("tools") or []):
        request["tools"] = [{"type": "web_search_20260318", "name": "web_search",
                             "max_uses": 3, "allowed_callers": ["direct"]}]
    return request


def score(item, raw: dict) -> dict:
    question = item.question_dict
    parts = question.get("parts") or []
    _, max_points = item.grader.build_task_prompt(question, item.case.solution, part_label="all")
    return item.grader.grade_post_process(
        raw, partial_credit=question.get("partial_credit") is True,
        max_points_part=max_points,
        part_labels=[p.get("part_label", "all") for p in parts], part_label="all",
        rubrics=question.get("rubrics", {}), rubric_total=question.get("rubric_total"),
        tools=question.get("tools", []),
    ).model_dump()


def run_one(client, name, item, model, fmt, effort) -> dict:
    row = {"case": name, "model": model, "format": fmt, "effort": effort}
    start = time.time()
    text = ""
    try:
        reply = client.messages.create(**build_request(item, model, fmt, effort))
        usage = reply.usage
        searches = getattr(usage.server_tool_use, "web_search_requests", 0) or 0
        rate_in, rate_out = PRICES[model]
        row.update(stop=reply.stop_reason, tokens_in=usage.input_tokens,
                   tokens_out=usage.output_tokens, searches=searches,
                   usd=(usage.input_tokens * rate_in + usage.output_tokens * rate_out) / 1e6
                   + searches * SEARCH_USD)
        text = final_text(reply.content)
        row["blocks"] = [block.type for block in reply.content]
        if reply.stop_reason != "end_turn":
            raise ValueError(f"stop_reason {reply.stop_reason}")
        if fmt == "A":
            raw = fold(json.loads(text))
        else:
            try:
                json.loads(text)
                row["clean_json"] = True
            except ValueError:
                row["clean_json"] = False
            raw = json.loads(normalize_json_response_text(text))
        raw = GraderRawResult.model_validate(raw).model_dump()
        got, want = set(raw["rubric_eval"] or {}), set(item.question_dict.get("rubrics") or {})
        row["missing_ids"], row["extra_ids"] = sorted(want - got), sorted(got - want)
        grade = score(item, raw)
        row.update(points=grade["points"], max_points=grade["max_points"], result=grade["result"])
        row["misses"] = gt.evaluate_attempt(item.case, item.question_dict, grade)[0]
    except Exception as exc:  # a failure is a result of the probe
        row["error"] = f"{type(exc).__name__}: {exc}"[:600]
    row["seconds"] = round(time.time() - start, 1)
    row["text"] = text
    return row


class FakeClaude(BaseHTTPRequestHandler):
    """Answers every request with a well-formed reply built from the request."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        enforced = "format" in body["output_config"]
        entry = {"evidence": "mock \\(x\\)", "point_awarded": 0, "result": None}
        reply = {"full_explanation": "mock", "feedback": "mock", "result": "fail", "points": 0,
                 "point_parts": None, "result_parts": None,
                 "rubric_eval": [{"id": "mock", **entry}] if enforced else {"mock": entry}}
        text = json.dumps(reply)
        data = json.dumps({
            "id": "msg_mock", "type": "message", "role": "assistant", "model": body["model"],
            "content": [{"type": "thinking", "thinking": "", "signature": "x"},
                        {"type": "text", "text": text if enforced else f"```json\n{text}\n```"}],
            "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 500}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def find_key() -> str | None:
    key = os.environ.get(KEY_VAR)
    if not key and sys.platform == "win32":
        import winreg
        with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as env:
            key = winreg.QueryValueEx(env, KEY_VAR)[0]
    return key or None


def print_table(rows: list[dict]) -> None:
    print(f"{'case':<8} {'model':<18} {'fmt':<3} {'effort':<6} {'sec':>6} {'in':>6} {'out':>6} "
          f"{'$':>7} {'points':>8}  outcome")
    for r in rows:
        problems = [r["error"]] if "error" in r else [
            *r["misses"], *(f"missing id {i}" for i in r["missing_ids"]),
            *(f"extra id {i}" for i in r["extra_ids"])]
        if r.get("clean_json") is False:
            problems.append("(needed JSON cleanup)")
        points = f"{r['points']:g}/{r['max_points']:g}" if r.get("points") is not None else "-"
        print(f"{r['case']:<8} {r['model']:<18} {r['format']:<3} {r['effort']:<6} {r['seconds']:>6} "
              f"{r.get('tokens_in', 0):>6} {r.get('tokens_out', 0):>6} {r.get('usd', 0):>7.4f} "
              f"{points:>8}  {'; '.join(problems) or 'as expected'}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="print the plan; no calls")
    parser.add_argument("--mock", action="store_true", help="run against a fake local server")
    parser.add_argument("--model", action="append", choices=PRICES, help="only this model")
    parser.add_argument("--case", action="append", help="only this case")
    parser.add_argument("--max-usd", type=float, default=5.0,
                        help="start no more calls once this much is spent (default 5)")
    parser.add_argument("--out", help="write every row, with the raw replies, as JSON")
    args = parser.parse_args()

    with gt.RunEnvironment() as env:
        with contextlib.redirect_stdout(io.StringIO()):
            cases = [(n, i) for n, i in load_cases(env) if not args.case or n in args.case]
        jobs = [(name, item, model, fmt, effort) for model in (args.model or PRICES)
                for name, item in cases for fmt, effort in ARMS]
        guess = 0.0
        for name, item, model, fmt, effort in jobs:
            request = build_request(item, model, fmt, effort)
            content = request["messages"][0]["content"]
            # Rough: 3 characters a token, 2,000 an image, 20,000 of search results.
            tokens = (len(content[0]["text"]) / 3 + 2000 * (len(content) - 1)
                      + (20000 if "tools" in request else 0))
            guess += (tokens * PRICES[model][0] + 3000 * PRICES[model][1]) / 1e6
            guess += SEARCH_USD if "tools" in request else 0
        for name, item in cases:
            content = build_request(item, "claude-haiku-5-5", "A", "low")["messages"][0]["content"]
            print(f"{name:<8} {item.case.qtag}: {len(item.question_dict.get('rubrics') or {})} rubric "
                  f"items, {len(content[0]['text']):,} characters, {len(content) - 1} image(s)")
        print(f"{len(jobs)} calls, roughly ${guess:.2f}; stops at ${args.max_usd:.2f}")
        if args.dry_run:
            return 0

        import anthropic
        if args.mock:
            server = ThreadingHTTPServer(("127.0.0.1", 0), FakeClaude)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            client = anthropic.Anthropic(api_key="mock", base_url=f"http://127.0.0.1:{server.server_port}")
        else:
            key = find_key()
            if not key:
                print(f"{KEY_VAR} is not set.", file=sys.stderr)
                return 2
            client = anthropic.Anthropic(api_key=key, timeout=180, max_retries=1)

        spent, lock = 0.0, threading.Lock()

        def guarded(job):
            nonlocal spent
            if spent >= args.max_usd:
                return None
            row = run_one(client, *job)
            with lock:
                spent += row.get("usd", 0)
            return row

        with contextlib.redirect_stdout(io.StringIO()), ThreadPoolExecutor(8) as pool:
            results = list(pool.map(guarded, jobs))
        rows = [r for r in results if r]
        print_table(rows)
        skipped = f"; {len(results) - len(rows)} calls skipped at the limit" if len(rows) < len(results) else ""
        print(f"spent ${spent:.4f}{skipped}")
        if args.out:
            Path(args.out).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
