"""`llmgrader_lab grade` (lab_tool/) against the real portal (plans/lab_grade_cli.md).

The app runs on a local port, with a fake model. The tool's own tests use a stand-in for the portal, so this
file holds that stand-in to the truth: the requests, the prompt, the zip and its signature.
"""

import contextlib
import json
import re
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import pytest
from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lab_tool/src"))

from llmgrader_lab import grade as tool_grade  # noqa: E402
from llmgrader_lab import cli, grades  # noqa: E402
from llmgrader_lab.cli import main as lab_main  # noqa: E402

from llmgrader.gradescope import autograde  # noqa: E402
from llmgrader.services.signing import generate_key_pair  # noqa: E402
from llmgrader.services import lab_documents, question_refs  # noqa: E402
from llmgrader.services.gradetests import SubmissionQuestion, submission_results_json, submission_results_txt  # noqa: E402

from fake_claude import FakeClaude, grade_reply  # noqa: E402
from test_file_submissions import rows, upload  # noqa: E402
from test_lab_checks import PARTS_UNIT, RECORD, work  # noqa: E402,F401
from test_labs import app, client, course, github, grade, grader, model, package, png  # noqa: E402,F401

DASHBOARD = Path(__file__).resolve().parents[2] / "llmgrader/static/js/dashboard.js"
KEY = "sk-KEY_SENTINEL"


@pytest.fixture()
def unit_xml():
    return (PARTS_UNIT.replace('type="github"', 'sources="folder,github"')
            .replace('version="1.0">', 'version="1.0">\n  <digitalsign>true</digitalsign>', 1)
            .replace('<question qtag="Typed">', '<question qtag="Typed">\n    <required>false</required>'))


@pytest.fixture()
def url(app, monkeypatch):  # noqa: F811
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(tool_grade, "POLL", 0.05)
    for name in ("ANTHROPIC_API_KEY", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture()
def lab(work, course, url, tmp_path, monkeypatch):  # noqa: F811
    """The student's finished lab, in no Git repository."""
    import xml.etree.ElementTree as ET
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    root = ET.parse(course / "labs/a/a.xml").getroot()
    (work / "lab.json").write_text(json.dumps({
        "format": 2, "lab": "a", "title": "Lab A", "sources": ["folder", "github"],
        "parts": lab_documents.lab_parts(root), "portal_url": f"{url}/c/alpha/q/lab/lab-one"}), encoding="utf-8")
    return work


def test_the_tool_sends_what_the_page_sends(lab, client, grader, model, capsys):  # noqa: F811
    assert lab_main(["grade", str(lab), "--yes", "--feedback", str(lab / "f.html")]) == 0
    out = capsys.readouterr().out
    assert "Lab one: 2 of 2 points" in out and "Good." in out
    paths = ["lab.py", "results_final/p.png", RECORD, "mine.py"]
    assert upload(client, {p: (lab / p).read_bytes() for p in paths})[1]["status"] == "done"
    assert model[0] == model[1], "the same prompt as from the page"
    mine, page = rows(grader, "model, student_soln, submission_source, submission_files")
    assert {**mine, "model": 0} == {**page, "model": 0} and mine["submission_source"] == "folder"
    assert "2 of 2 points" in (lab / "f.html").read_text(encoding="utf-8")
    kept = [p for p in lab.rglob("*") if p.is_file() and b"KEY_SENTINEL" in p.read_bytes()]
    assert not kept and "KEY_SENTINEL" not in out


def test_the_zip_is_what_the_autograder_takes(lab, model, monkeypatch, tmp_path, capsys):  # noqa: F811
    private, public = generate_key_pair()
    monkeypatch.setenv("LLMGRADER_PRIVATE_KEY", private)
    assert lab_main(["grade", str(lab), "--yes", "--create_submission", str(tmp_path / "s.zip")]) == 0
    there = tmp_path / "gradescope"
    with zipfile.ZipFile(tmp_path / "s.zip") as z:
        z.extractall(there)
    assert (there / "files/Lab one/lab.py").read_bytes() == (lab / "lab.py").read_bytes()
    saved = json.loads((lab / ".llmgrader/grades.json").read_text(encoding="utf-8"))
    (course_grades,) = saved["courses"].values()
    got = course_grades["Lab"]["Lab one"]["parts"]["all"]
    question = SubmissionQuestion("Lab one", "x", 2, 2, got["feedback"], got["full_explanation"])
    assert (there / "results.json").read_bytes() == submission_results_json([question], "alpha").encode()
    assert (there / "results.txt").read_bytes() == submission_results_txt("Lab", [question]).encode()

    (there / "key").write_text(public)
    (there / "course").write_text("alpha")
    monkeypatch.setattr(autograde, "SUBMISSION_DIR", there)
    monkeypatch.setattr(autograde, "RESULTS_PATH", there / "out/results.json")
    monkeypatch.setattr(autograde, "SIGNING_KEY_PATH", there / "key")
    autograde.main()
    assert json.loads((there / "out/results.json").read_text())["score"] == 2
    data = (there / "results.json").read_bytes()
    (there / "results.json").write_bytes(data.replace(b'"score": 2', b'"score": 3'))
    autograde.main()
    assert "signature" in (there / "out/results.json").read_text().lower()


def test_what_the_portal_refuses_is_explained(lab, model, monkeypatch, capsys):  # noqa: F811
    """The results are from older code. The tool sees that first; a portal that sees it too starts no paid call."""
    code = (lab / "lab.py").read_text(encoding="utf-8")
    (lab / "lab.py").write_text(code + "# changed\n", encoding="utf-8")
    assert lab_main(["grade", str(lab), "--yes"]) == 1
    assert "results_final is out of date" in capsys.readouterr().out
    monkeypatch.setattr(cli, "check_results", lambda *a: (True, "ok"))
    assert lab_main(["grade", str(lab), "--yes"]) == 1
    out = " ".join(capsys.readouterr().out.split())
    assert "nothing was graded or paid for: - " in out and "lab.py" in out and model == []


def test_thinking_is_shown_only_where_the_course_allows_it(lab, grader, monkeypatch, capsys):  # noqa: F811
    with contextlib.closing(FakeClaude()) as claude:
        claude.text = json.dumps(grade_reply(point_parts=[2], rubric_eval=[
            {"id": "shape", "evidence": "seen", "point_awarded": 2, "result": "pass"}]))
        monkeypatch.setenv("LLMGRADER_AUTH_MODE", "normal")     # in dev-open, everybody is an admin
        claude.think_seconds = 1.0
        monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
        monkeypatch.delenv("OPENAI_API_KEY")
        monkeypatch.setenv("ANTHROPIC_BASE_URL", claude.url)
        run = ["grade", str(lab), "--yes", "--regrade"]
        assert lab_main(run) == 0, capsys.readouterr().out
        out = capsys.readouterr().out
        assert "secret thought" not in out and re.search(r"0:0\d  Thinking", out)
        grader.units["Lab"]["Lab one"]["show_thinking"] = True
        assert lab_main([*run, "--feedback", str(lab / "f.html")]) == 0
        assert "  | secret thought" in capsys.readouterr().out
        assert [p for p in lab.rglob("*") if p.is_file() and b"secret thought" in p.read_bytes()] == []


# ---------------------------------------------------------------- a project

PROJECT = """
  <question qtag="Plan (v2)">
    <question_text><![CDATA[<p>Give the link to your project.</p>]]></question_text>
    <solution>Any.</solution>
    <grading_notes>None.</grading_notes>
    <required>false</required>
    <parts><part><part_label>all</part_label><points>2</points></part></parts>
    <tool>web_search</tool>
  </question>
</unit>"""


@pytest.mark.parametrize("unit_xml", [PARTS_UNIT.replace("\n</unit>", PROJECT)], ids=["project"])
def test_a_project_is_the_link_that_a_student_would_paste(url, grader, monkeypatch, tmp_path, capsys):  # noqa: F811
    assert "web_search" in grader.units["Lab"]["Plan (v2)"]["tools"]
    asked = []

    class Client:
        def __init__(self, *args, **kwargs):
            self.responses = self

        def create(self, **request):
            asked.append(request)
            return type("R", (), {"usage": None, "output": [], "output_text": json.dumps(
                {"full_explanation": "ok", "feedback": "Good plan.", "result": "pass", "result_parts": ["pass"],
                 "points": 2, "point_parts": [2]})})()

    monkeypatch.setattr("llmgrader.services.grader.OpenAI", Client)
    repo = tmp_path / "mine"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    monkeypatch.setattr(tool_grade, "look_at_project", lambda root, folder: ([(True, "ok")], "https://github.com/ada/work", "c1"))
    assert lab_main(["grade", str(repo), "--question", f"{url}/c/alpha/q/lab/plan-v2", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "Plan (v2): 2 of 2 points" in out and "Good plan." in out
    assert "https://github.com/ada/work" in json.dumps(asked[0]["input"], default=str) and asked[0]["tools"]
    assert rows(grader, "student_soln") == [{"student_soln": "https://github.com/ada/work"}]


# ------------------------------------------------------- the same as the page

def test_the_tool_and_the_portal_name_a_part_alike():
    for qtag in ("Lab one", "Width (2)", "A--b", " Größe 3 "):
        assert tool_grade.slug(qtag) == question_refs.slugify(qtag)


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's own code")
def test_the_results_are_the_dashboards():
    def g(points, most, feedback):
        return {"points": points, "max_points": most, "feedback": feedback, "full_explanation": "Because \\(x\\) é 😀"}
    two = [{"part_label": "a", "points": 4}, {"part_label": "b", "points": 6}]
    items = {"One": {"required": True, "parts": [{"part_label": "all", "points": 10}]},
             "Parts": {"parts": two}, "Better": {"parts": two}, "None": {"parts": two}, "One part": {"parts": two},
             "Optional": {"required": False, "parts": two}, "Zero": {"parts": two}}
    saved = {"One": {"all": g(7.5, 10, "A\nB")}, "Parts": {"a": g(4, 4, "x"), "b": g(3.25, 6, "y"), "all": g(7, 10, "z")},
             "Better": {"a": g(1, 4, "x"), "all": g(8.0, 10, "z")}, "One part": {"b": g(6, 6, "only")},
             "Zero": {"all": g(0, 10, "no")}, "Optional": {"all": g(5, 10, "x")}}
    script = DASHBOARD.read_text(encoding="utf-8") + """
const {items, state} = JSON.parse(require('fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify([JSON.stringify(buildResultsJson('U', state, items), null, 2), buildResultsTxt('U', state, items)]));
"""
    state = {"U": {q: {"parts": p} for q, p in saved.items()}}
    ran = subprocess.run(["node", "-e", "const COURSE_ID = 'alpha'; globalThis.document = {addEventListener() {}}; "
                          "globalThis.window = globalThis;\n" + script],
                         input=json.dumps({"items": items, "state": state}), capture_output=True, text=True, encoding="utf-8")
    assert ran.returncode == 0, ran.stderr
    page_json, page_txt = json.loads(ran.stdout)
    scores = {q: grades.score(i, saved.get(q, {})) for q, i in items.items() if grades.required(i)}
    assert grades.results_json(scores, "alpha") == page_json
    assert grades.results_txt("U", scores) == page_txt
