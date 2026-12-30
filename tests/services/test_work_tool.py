"""The student's tool (lab_tool/) against the real portal, from the published unit to Gradescope (plans/local_answers.md).

The app runs on a local port, with a fake model. The tool's own tests use a stand-in for the portal, so this
file holds that stand-in to the truth: the requests, the prompt, the zip and its signature.
"""

import contextlib
import json
import re
import shutil
import sys
import threading
import zipfile
from pathlib import Path

import pytest
from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lab_tool/src"))

from llmgrader_lab import answers, grade as tool_grade, keys as tool_keys, lab as tool_lab, work as tool_work  # noqa: E402
from llmgrader_lab import start as tool_start  # noqa: E402
from llmgrader_lab.cli import main as work_main  # noqa: E402

from llmgrader.gradescope import autograde  # noqa: E402
from llmgrader.services import question_refs  # noqa: E402
from llmgrader.services.lab_publish import make_plan, write_plan  # noqa: E402
from llmgrader.services.signing import generate_key_pair  # noqa: E402

from fake_claude import FakeClaude, grade_reply  # noqa: E402
from test_file_submissions import rows, upload  # noqa: E402
from test_lab_checks import PARTS_UNIT, RECORD, work  # noqa: E402,F401
from test_labs import app, client, course, github, grade, grader, model, package, png  # noqa: E402,F401

KEY = "sk-KEY_SENTINEL"
LINK = "https://github.com/ada/work"

PROJECT = """
  <question qtag="Plan (v2)">
    <question_text><![CDATA[<p>Give the link to your project.</p>]]></question_text>
    <solution>Any.</solution>
    <grading_notes>None.</grading_notes>
    <parts><part><part_label>all</part_label><points>2</points></part></parts>
    <tool>web_search</tool>
  </question>
</unit>"""




@pytest.fixture()
def unit_xml():
    """A lab, a typed question and a project."""
    return (PARTS_UNIT.replace('type="github"', 'sources="folder,github"')
            .replace('version="1.0">', 'version="1.0">\n  <digitalsign>true</digitalsign>', 1)
            .replace("  </documents>", "    <ignore>soln/data.npz</ignore>\n  </documents>")
            .replace("\n</unit>", PROJECT))


@pytest.fixture()
def keys(monkeypatch):
    private, public = generate_key_pair()
    monkeypatch.setenv("LLMGRADER_PRIVATE_KEY", private)
    return public


@pytest.fixture()
def url(app, monkeypatch, tmp_path):  # noqa: F811
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(tool_grade, "POLL", 0.05)
    for name in ("ANTHROPIC_API_KEY", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    for name in ("HOME", "USERPROFILE"):        # not the keys of the person who runs this
        monkeypatch.setenv(name, str(tmp_path / "home"))
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture()
def mine(work, course, url, keys, tmp_path, monkeypatch, capsys):  # noqa: F811
    """The student's folder for the unit, made from what was published, with the lab done."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    config = course / "llmgrader_config.xml"
    config.write_text(config.read_text(encoding="utf-8").replace("</course>", f"<portal>{url}</portal></course>"), encoding="utf-8")
    (course / ".git").mkdir()
    (tmp_path / "public/.git").mkdir(parents=True)
    write_plan(make_plan(course / "labs/a", tmp_path / "public", run_checks=False))
    (tmp_path / "student").mkdir()
    monkeypatch.chdir(tmp_path / "student")
    assert work_main(["start", "../public/labs/a"]) == 0
    folder = tmp_path / "student/labs/a"
    for f in work.rglob("*"):
        if f.is_file() and "results" not in f.relative_to(work).parts:
            (folder / f.relative_to(work)).parent.mkdir(exist_ok=True)
            shutil.copy(f, folder / f.relative_to(work))
    capsys.readouterr()
    return folder


def test_what_start_makes_from_the_published_unit(mine, url):
    entries = tool_work.responses.read(mine).entries
    assert [(e.qtag, e.kind, e.value) for e in entries] == [
        ("Lab one", "folder", "."), ("Typed", "response_file", "typed.md"), ("Plan (v2)", "link", "")]
    page = (mine / tool_start.QUESTIONS).read_text(encoding="utf-8")
    assert "<p>Make a plot.</p>" in page and f'{url}/c/alpha/q/lab/lab-one"' in page and "SENTINEL" not in page
    assert (mine / "RUBRIC.md").is_file() and (mine / "typed.md").read_bytes() == b""


def test_a_lab_is_sent_as_the_page_sends_it(mine, client, grader, model, capsys):  # noqa: F811
    assert work_main(["grade", str(mine), "lab-one", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "Lab one: 2 of 2 points" in out and "Good." in out
    paths = ["lab.py", "results_final/p.png", RECORD, "mine.py"]
    assert upload(client, {p: (mine / p).read_bytes() for p in paths})[1]["status"] == "done"
    assert model[0] == model[1], "the same prompt as from the page"
    by_tool, by_page = rows(grader, "model, student_soln, submission_source, submission_files")
    assert {**by_tool, "model": 0} == {**by_page, "model": 0} and by_tool["submission_source"] == "folder"
    kept = [p for p in mine.rglob("*") if p.is_file() and b"KEY_SENTINEL" in p.read_bytes()]
    assert not kept and "KEY_SENTINEL" not in out


@pytest.fixture()
def openai(monkeypatch):
    """The model of every question, behind the real caller."""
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
    return asked


def test_from_a_typed_answer_to_gradescope(mine, openai, keys, grader, monkeypatch, tmp_path, capsys):  # noqa: F811
    (mine / "fig.png").write_bytes(png("red"))
    (mine / "typed.md").write_text("Because $x^2$ é.\n\n![my plot](fig.png)\n", encoding="utf-8")
    xml = mine / "responses.xml"
    xml.write_text(xml.read_text(encoding="utf-8").replace("<link></link>", f"<link>{LINK}</link>"), encoding="utf-8")
    monkeypatch.setattr(answers.repo, "look_at_project", lambda link, near: ([(True, "ok")], "c1"))
    assert work_main(["grade", str(mine), "typed", "3", "--yes"]) == 0, capsys.readouterr()
    typed, plan = (json.dumps(r["input"], default=str, ensure_ascii=False) for r in openai)
    assert "Because $x^2$ é." in typed and "data:image/png;base64," in typed
    assert LINK in plan and openai[1]["tools"] and "Good plan." in capsys.readouterr().out
    assert [r["student_soln"] for r in rows(grader, "student_soln")] == [
        "Because $x^2$ é.\n\n![my plot](fig.png)", LINK]

    # The zip, as the autograder takes it. The lab has no grade.
    assert work_main(["copy_grades", str(mine)]) == 0
    assert work_main(["submit", str(mine)]) == 0
    assert "Lab one: 0 of 2, not graded" in capsys.readouterr().out
    there = tmp_path / "gradescope"
    with zipfile.ZipFile(mine / "grades_final/submission.zip") as z:
        z.extractall(there)
    assert [p.read_bytes() for p in (there / "images/Typed").iterdir()] == [png("red")]
    (there / "key").write_text(keys)
    (there / "course").write_text("alpha")
    monkeypatch.setattr(autograde, "SUBMISSION_DIR", there)
    monkeypatch.setattr(autograde, "RESULTS_PATH", there / "out/results.json")
    monkeypatch.setattr(autograde, "SIGNING_KEY_PATH", there / "key")
    autograde.main()
    assert json.loads((there / "out/results.json").read_text())["score"] == 3
    data = (there / "results.json").read_bytes()
    (there / "results.json").write_bytes(data.replace(b'"score": 3', b'"score": 4'))
    autograde.main()
    assert "signature" in (there / "out/results.json").read_text().lower()

    # A grade that the student edits makes no zip.
    saved = mine / "grades_final/grades.json"
    saved.write_text(saved.read_text(encoding="utf-8").replace("Good plan.", "Great plan."), encoding="utf-8")
    assert work_main(["submit", str(mine)]) == 2
    assert "No zip was made" in capsys.readouterr().err


def test_what_the_portal_refuses_is_explained(mine, model, monkeypatch, capsys):  # noqa: F811
    """The results are from older code. The tool sees that first; a portal that sees it too starts no paid call."""
    code = (mine / "lab.py").read_text(encoding="utf-8")
    (mine / "lab.py").write_text(code + "# changed\n", encoding="utf-8")
    run = ["grade", str(mine), "lab-one", "--yes"]
    assert work_main(run) == 1
    assert "results_final is out of date" in capsys.readouterr().out
    monkeypatch.setattr(tool_lab, "check_results", lambda *a: (True, "ok"))
    assert work_main(run) == 1
    out = " ".join(capsys.readouterr().out.split())
    assert "nothing was graded or paid for: - " in out and "lab.py" in out and model == []


def test_thinking_is_shown_only_where_the_course_allows_it(mine, grader, monkeypatch, capsys):  # noqa: F811
    with contextlib.closing(FakeClaude()) as claude:
        claude.text = json.dumps(grade_reply(point_parts=[2], rubric_eval=[
            {"id": "shape", "evidence": "seen", "point_awarded": 2, "result": "pass"}]))
        monkeypatch.setenv("LLMGRADER_AUTH_MODE", "normal")     # in dev-open, everybody is an admin
        claude.think_seconds = 1.0
        monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
        monkeypatch.delenv("OPENAI_API_KEY")
        monkeypatch.setenv("ANTHROPIC_BASE_URL", claude.url)
        run = ["grade", str(mine), "Lab one", "--yes", "--regrade"]
        assert work_main(run) == 0, capsys.readouterr().out
        out = capsys.readouterr().out
        assert "secret thought" not in out and re.search(r"0:0\d  Thinking", out)
        grader.units["Lab"]["Lab one"]["show_thinking"] = True
        assert work_main(run) == 0
        assert "  | secret thought" in capsys.readouterr().out
        assert [p for p in mine.rglob("*") if p.is_file() and b"secret thought" in p.read_bytes()] == []


def test_the_tool_and_the_portal_name_a_question_alike():
    for qtag in ("Lab one", "Width (2)", "A--b", " Größe 3 "):
        assert tool_work.slug(qtag) == question_refs.slugify(qtag)


# -------------------------------------------------- a key in a request's header

def test_the_tool_and_the_portal_name_the_same_headers():
    from llmgrader.services.models import PROVIDER_KEYS
    assert tool_keys.HEADERS == {provider: key.header for provider, key in PROVIDER_KEYS.items()}


def test_a_cloud_sessions_key_grades(mine, app, openai, monkeypatch, capsys):  # noqa: F811
    """The session adds the key on the way out, so neither the tool nor its output has it."""
    inner = app.wsgi_app
    monkeypatch.setattr(app, "wsgi_app", lambda env, start: inner({**env, "HTTP_X_LLMGRADER_OPENAI_KEY": "sk-HEADER_SENTINEL"}, start))
    monkeypatch.delenv("OPENAI_API_KEY")
    (mine / "typed.md").write_text("z = 1", encoding="utf-8")
    assert work_main(["grade", str(mine), "typed", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "that your cloud session adds" in out and "SENTINEL" not in out
    assert not [p for p in mine.rglob("*") if p.is_file() and b"HEADER_SENTINEL" in p.read_bytes()]
