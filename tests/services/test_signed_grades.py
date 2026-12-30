"""Signed grades, and the submission made from them (services/submission_results.py)."""

import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from llmgrader.services import submission_results as results  # noqa: E402
from llmgrader.services.signing import generate_key_pair, verify_signature  # noqa: E402

from test_labs import app, client, course, github, grader, package, png, grade  # noqa: E402,F401
from test_lab_checks import PARTS_UNIT  # noqa: E402

DASHBOARD = Path(__file__).resolve().parents[2] / "llmgrader/static/js/dashboard.js"
PRIVATE, PUBLIC = generate_key_pair()


@pytest.fixture()
def unit_xml():
    return PARTS_UNIT.replace('version="1.0">', 'version="1.0">\n  <digitalsign>true</digitalsign>', 1)


@pytest.fixture()
def key(monkeypatch):
    monkeypatch.setenv("LLMGRADER_PRIVATE_KEY", PRIVATE)


def as_the_page_keeps(job):
    """A grade after it has been through the browser: 2.0 is 2, and a missing text is ""."""
    kept = {k: job.get(k) for k in ("points", "max_points", "signed")}
    kept.update({k: job.get(k) or "" for k in ("result", "feedback", "full_explanation")})
    return json.loads(json.dumps(kept), parse_float=lambda s: int(float(s)) if float(s).is_integer() else float(s))


def submit(client, grades, unit="Lab"):  # noqa: F811
    r = client.post(f"/c/alpha/api/submission/{unit}", json={"grades": grades})
    return r.status_code, r.get_json()


@pytest.fixture()
def passes(monkeypatch):
    """A stand-in model that passes the typed question."""
    class Client:
        def __init__(self, *args, **kwargs):
            self.responses = self

        def create(self, **request):
            return type("R", (), {"usage": None, "output": [], "output_text": json.dumps(
                {"full_explanation": "It is é.", "feedback": "Good.", "result": "pass", "point_parts": [1], "points": 1,
                 "result_parts": ["pass"]})})()

    monkeypatch.setattr("llmgrader.services.grader.OpenAI", Client)


@pytest.fixture()
def typed(client, passes, key):  # noqa: F811
    _, job = grade(client, "z = 1", qtag="Typed")
    assert job["status"] == "done", job
    return as_the_page_keeps(job)


def test_a_grade_that_the_portal_gave_is_signed_and_taken(client, typed):  # noqa: F811
    assert set(typed["signed"]) == {"model", "graded_at", "answer", "signature"}
    assert typed["signed"]["answer"] == results.answer_hash("z = 1")
    status, got = submit(client, {"Typed": {"all": typed}})
    assert status == 200, got
    payload = json.loads(got["results_json"])
    assert payload["score"] == typed["points"] > 0 and payload["course_id"] == "alpha"
    assert verify_signature(got["results_json"].encode(), got["signature"], PUBLIC)
    assert typed["feedback"] in got["results_txt"]


@pytest.mark.parametrize("change", [
    {"points": 100}, {"max_points": 9}, {"feedback": "Perfect."}, {"full_explanation": "x"}, {"result": "x"},
    {"signed.model": "x"}, {"signed.graded_at": "2020"}, {"signed.answer": "0" * 64}, {"signed.signature": "AAAA"},
    {"signed": None}, {"signed": "x"}], ids=lambda c: next(iter(c)))
def test_a_changed_grade_is_refused(client, typed, change):  # noqa: F811
    forged = copy.deepcopy(typed)
    for name, value in change.items():
        where = forged["signed"] if name.startswith("signed.") else forged
        where[name.removeprefix("signed.")] = value
    status, got = submit(client, {"Typed": {"all": forged}})
    assert status == 400 and "'Typed'" in got["error"] and "signature" not in got


def test_a_grade_counts_only_where_it_was_given(client, typed, grader):  # noqa: F811
    assert submit(client, {"Lab one": {"all": typed}})[0] == 400
    grader.units["Other"], grader.unit_metadata["Other"] = grader.units["Lab"], grader.unit_metadata["Lab"]
    assert submit(client, {"Typed": {"all": typed}}, "Other")[0] == 400
    grader.course_id = "beta"
    assert submit(client, {"Typed": {"all": typed}})[0] == 400


def test_a_grade_cannot_pass_for_results(typed):
    record = results._record("alpha", "Lab", "Typed", "all", typed, typed["signed"])
    assert verify_signature(record, typed["signed"]["signature"], PUBLIC)
    with pytest.raises(ValueError):
        json.loads(record)


def test_nothing_else_is_signed(client, key):  # noqa: F811
    assert client.post("/c/alpha/api/sign/Lab", json={"results_json": "{}"}).status_code == 404
    for body in ({}, {"grades": []}, {"grades": {"Typed": 3}}, {"grades": {"Typed": {"all": 3}}}, {"grades": {}}, []):
        r = client.post("/c/alpha/api/submission/Lab", json=body)
        assert r.status_code == 400 and "signature" not in r.get_json(), body
    assert client.post("/c/alpha/api/submission/Nope", json={"grades": {}}).status_code == 404


def test_a_portal_with_no_key_says_so(client, typed, monkeypatch):  # noqa: F811
    monkeypatch.delenv("LLMGRADER_PRIVATE_KEY")
    status, got = submit(client, {"Typed": {"all": typed}})
    assert status == 503 and "LLMGRADER_PRIVATE_KEY" in got["error"]


def test_a_unit_that_is_not_signed_works_without_a_key(client, passes, grader):  # noqa: F811
    grader.unit_metadata["Lab"]["digitalsign"] = False
    _, job = grade(client, "z = 1", qtag="Typed")
    assert "signed" not in job
    status, got = submit(client, {"Typed": {"all": as_the_page_keeps(job)}})
    assert status == 200 and got["signature"] is None


def test_the_answer_covers_its_images_and_files():
    one = results.answer_hash("x", ["data:image/png;base64,AA"])
    files = [{"path": "a.py", "size": 1, "sha256": "1"}]
    assert len({results.answer_hash("x"), one, results.answer_hash("x", ["data:image/png;base64,AB"]),
                results.answer_hash("x", None, files)}) == 4


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's own code")
def test_the_dashboards_scores_are_the_submissions():
    def g(points, most, feedback):
        return {"points": points, "max_points": most, "feedback": feedback, "full_explanation": "Because \\(x\\) é 😀"}
    two = [{"part_label": "a", "points": 4}, {"part_label": "b", "points": 6}]
    items = {"One": {"required": True, "parts": [{"part_label": "all", "points": 10}]},
             "Parts": {"parts": two}, "Better": {"parts": two}, "None": {"parts": two}, "One part": {"parts": two},
             "Zero": {"parts": two}}
    saved = {"One": {"all": g(7.5, 10, "A\nB")}, "Parts": {"a": g(4, 4, "x"), "b": g(3.25, 6, "y"), "all": g(7, 10, "z")},
             "Better": {"a": g(1, 4, "x"), "all": g(8.0, 10, "z")}, "One part": {"b": g(6, 6, "only")},
             "Zero": {"all": g(0, 10, "no")}}
    script = "globalThis.document = {addEventListener() {}}; globalThis.window = globalThis;\n" + DASHBOARD.read_text(
        encoding="utf-8") + """
const {items, saved} = JSON.parse(require('fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(Object.keys(items).map(q => {
    const r = buildQuestionResult(q, saved[q] ? {parts: saved[q]} : undefined, items[q]);
    return [q, r.score, r.maxScore, r.output, r.feedback, r.explanation];
})));"""
    ran = subprocess.run(["node", "-e", script], input=json.dumps({"items": items, "saved": saved}),
                         capture_output=True, text=True, encoding="utf-8")
    assert ran.returncode == 0, ran.stderr
    mine = [results.question_result(q, i, saved.get(q, {})) for q, i in items.items()]
    assert json.loads(ran.stdout) == [[r.qtag, r.score, r.max_score, r.output, r.feedback, r.explanation] for r in mine]
