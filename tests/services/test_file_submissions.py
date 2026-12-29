"""Files uploaded from the student's computer (plans/file_submissions.md).

The browser takes the files out of a folder or a zip (tests/ui/test_file_submissions.py);
these are the server's half. No test reaches GitHub or a model.
"""

import io
import json
import sqlite3
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lab_tool/src"))

from llmgrader.services import lab_submission  # noqa: E402
from llmgrader.services.authoring_check import check_unit  # noqa: E402
from llmgrader.services.lab_submission import SubmissionError, check_paths, fetch, read_folder, read_upload  # noqa: E402

from test_lab_checks import PARTS_UNIT, RECORD, work  # noqa: E402,F401
from test_labs import (  # noqa: E402,F401
    COMMIT, FILES, LINK, UNIT, app, client, course, github, grade, grader, model, package, png, tool)

CODE = b"x = 1  # STUDENT_SENTINEL\n"
PLOT = png()
OPEN = UNIT.replace('<submission type="github">', '<submission sources="folder, zip, github">')
FOLDER_ONLY = UNIT.replace('<submission type="github">', '<submission sources="folder">')
JOBS = "/c/alpha/grade/jobs"


@pytest.fixture()
def unit_xml():
    return OPEN


def upload(client, files=None, source="folder", paths=None, wait=True, **extra):  # noqa: F811
    files = {"lab.py": CODE, "plots/p.png": PLOT} if files is None else files
    fields = {"unit": "Lab", "qtag": "Lab one", "student_solution": "", "part_label": "all", "api_key": "k",
              "provider": "openai", "model": "gpt-5.6-terra", "timeout": 20, "source": source,
              "paths": list(files) if paths is None else paths, **extra}
    reply = client.post(JOBS, content_type="multipart/form-data", data={"payload": json.dumps(fields),
                                    "file": [(io.BytesIO(data), "file") for data in files.values()]})
    if reply.status_code >= 400 or not wait:
        return reply.status_code, reply.get_json()
    job = reply.get_json()["job_id"]
    for _ in range(200):
        body = client.get(f"{JOBS}/{job}").get_json()
        if body["status"] not in ("queued", "running"):
            return 200, body
        time.sleep(0.05)
    raise AssertionError("the job did not end")


def rows(grader, columns="*"):  # noqa: F811
    with sqlite3.connect(grader.storage.db_path) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(f"SELECT {columns} FROM submissions ORDER BY id")]


# -------------------------------------------------------------------- the XML

def problems(course, sources):  # noqa: F811
    unit = course / "labs/a/a.xml"
    unit.write_text(UNIT.replace('type="github"', sources), encoding="utf-8")
    return "\n".join(check_unit(unit).errors)


@pytest.mark.parametrize("sources, says", [
    ('sources="folder,dropbox"', "'dropbox' is not a source of files"), ('sources=""', "sources= is empty"),
    ('sources="zip, zip"', "lists 'zip' twice")])
def test_bad_sources(course, sources, says):  # noqa: F811
    assert says in problems(course, sources)


def test_good_sources(course):  # noqa: F811
    for sources in ("", 'type="github"', 'sources="zip"', 'sources="private-github"', 'sources=" folder ,zip,github "', 'type="github" sources="zip"'):
        assert not problems(course, sources), sources


def test_files_with_web_search_is_an_error_for_the_author_only(course, grader, package):  # noqa: F811
    unit = course / "labs/a/a.xml"
    both = UNIT.replace("</submission>", "</submission><tool>web_search</tool>", 1)
    assert both != UNIT
    unit.write_text(both, encoding="utf-8")
    report = check_unit(unit)
    assert [e for e in report.errors if "a file submission" in e and "open project" in e], report.errors
    assert "open project" not in "".join(report.warnings)
    result = grader.unit_parser.validate_unit_text(both) if hasattr(grader, "unit_parser") else None
    assert not result or not result["errors"], "a portal still loads it"


def test_the_page_gets_the_sources_in_order_and_an_admin_the_others(client, grader):  # noqa: F811
    got = client.get("/c/alpha/unit/Lab").get_json()["items"]["Lab one"]["submission"]
    assert got["sources"] == ["folder", "zip", "github"] and got["admin_sources"] == ["private-github"]
    grader.units["Lab"]["Lab one"]["submission"]["sources"] = ["zip"]
    got = client.get("/c/alpha/unit/Lab").get_json()["items"]["Lab one"]["submission"]
    assert got["admin_sources"] == ["github", "private-github", "folder"]


# ------------------------------------------------------------------ one path

def test_every_source_gives_the_same_prompt(client, grader, github, model, tmp_path):  # noqa: F811
    pages, _, raw = github
    pages[raw + "lab.py"], pages[raw + "plots/p.png"] = (200, CODE), (200, PLOT)
    for source in ("folder", "zip"):
        assert upload(client, source=source)[1]["status"] == "done"
    assert grade(client)[1]["status"] == "done"
    assert model[0] == model[1] == model[2] and "STUDENT_SENTINEL" in model[0]
    (tmp_path / "w/plots").mkdir(parents=True)
    (tmp_path / "w/lab.py").write_bytes(CODE)
    (tmp_path / "w/plots/p.png").write_bytes(PLOT)
    question = grader.units["Lab"]["Lab one"]
    prompts = [grader.prompt_builder.build_task_prompt(question, "", submission=s)[0] for s in (
        read_folder(tmp_path / "w", FILES), fetch(LINK, FILES),
        read_upload({"lab.py": CODE, "plots/p.png": PLOT}, FILES, None, "zip"))]
    assert prompts[0] == prompts[1] == prompts[2]


def test_an_upload_is_graded_and_only_its_hashes_are_kept(client, app, grader, model, tmp_path):  # noqa: F811
    _, body = upload(client)
    assert body["status"] == "done" and body["points"] == 2, body
    assert "uploaded" in body["feedback"] and "commit" not in body["feedback"]
    sha = lab_submission.hashlib.sha256(CODE).hexdigest()
    assert f"`lab.py` (sha256 `{sha[:12]}`)" in body["feedback"]
    assert body["submitted"].startswith("Uploaded from a folder: lab.py (sha256 " + sha)
    assert "STUDENT_SENTINEL" in model[0]

    row, = rows(grader)
    assert row["submission_source"] == "folder" and row["submission_commit"] is None
    assert row["student_soln"] == body["submitted"] and row["is_test"] is None
    assert json.loads(row["submission_files"])[0] == {"path": "lab.py", "size": len(CODE), "sha256": sha}
    assert f"(Not kept: {len(CODE)} bytes, sha256 {sha})" in row["raw_prompt"]
    assert "STUDENT_SENTINEL" not in str(row)

    # Nor is it on the disk, or in the job that stays in memory for an hour.
    kept = [p for p in tmp_path.rglob("*") if p.is_file() and b"STUDENT_SENTINEL" in p.read_bytes()]
    assert kept == []
    jobs = app.blueprints["course"] and [c for c in _controllers() if c.grade_jobs]
    assert jobs and "STUDENT_SENTINEL" not in str([c.grade_jobs for c in jobs])


def _controllers():
    import gc
    from llmgrader.routes.api import APIController
    return [o for o in gc.get_objects() if type(o) is APIController]


def test_github_is_recorded_as_before_with_its_files(client, grader, github, model):  # noqa: F811
    _, body = grade(client)
    assert "`aaaaaaa`" in body["feedback"] and "submitted" not in body
    row, = rows(grader)
    assert (row["student_soln"], row["submission_commit"], row["submission_source"]) == (LINK, COMMIT, "github")
    assert "x = 1" in row["raw_prompt"], "public already, and kept as it always was"


def test_missing_files_say_what_to_do(client, model):  # noqa: F811
    _, body = upload(client, {"lab.py": CODE})
    assert body["status"] == "incomplete" and body["file_problems"] == ["plots/p.png was not found"] and not model
    _, body = upload(client, {"lab.py": CODE}, allow_missing=True)
    assert body["status"] == "done" and "Not graded: plots/p.png was not found" in body["feedback"]
    _, body = upload(client, {}, source="zip")
    assert body["status"] == "error" and "None of the files are in that zip" in body["error"]


# -------------------------------------------------------------- what is refused

@pytest.mark.parametrize("path", [
    "../lab.py", "/lab.py", "plots/../lab.py", "plots\\p.png", "C:/lab.py", "./lab.py", "", "lab.py\n", 7, None,
    "notes.txt", "other.py", "results_final/lab-one.json"])
def test_a_path_that_the_question_cannot_use(client, grader, model, path):  # noqa: F811
    status, body = upload(client, {"lab.py": CODE, "x": b"x"}, paths=["lab.py", path])
    assert status == 400 and body["error"] and not model and not rows(grader)


def test_the_paths_and_the_files_must_agree(client, model):  # noqa: F811
    assert upload(client, paths=["lab.py", "lab.py"])[0] == 400
    assert upload(client, paths=["lab.py"])[0] == 400
    assert upload(client, paths="lab.py")[0] == 400
    assert client.post(JOBS, data={"payload": "[" * 10}).status_code == 400
    assert client.post(JOBS, data={"payload": "[]"}).status_code == 400
    assert not model


def test_an_upload_that_is_too_large(client, model, monkeypatch):  # noqa: F811
    monkeypatch.setattr("llmgrader.routes.api.MAX_UPLOAD_BYTES", 5000)
    status, body = upload(client, {"lab.py": b"x" * 9000})
    assert status == 413 and "more than 20 MB" in body["error"] and not model


def test_one_file_that_is_too_large(client, model, monkeypatch):  # noqa: F811
    monkeypatch.setattr(lab_submission.lab_rules, "MAX_FILE_BYTES", 10)
    _, body = upload(client)
    assert body["status"] == "incomplete" and "lab.py" in body["file_problems"][0]


def test_a_typed_question_takes_no_files(client):  # noqa: F811
    status, body = upload(client, qtag="Typed")
    assert status == 400 and "does not take files" in body["error"]


# ------------------------------------------------------- who may use which source

@pytest.fixture()
def signed_in(app, monkeypatch):  # noqa: F811
    """A portal where sign-in counts, and a client for a student or an admin."""
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "normal")
    monkeypatch.setattr("llmgrader.routes.api.APIController.is_admin_email", lambda self, e: e == "admin@example.com")

    def make(email=None):
        client = app.test_client()
        if email:
            with client.session_transaction() as session:
                session["user_email"] = email
        return client
    return make


@pytest.mark.parametrize("unit_xml", [FOLDER_ONLY])
def test_a_student_may_use_only_the_questions_sources(signed_in, grader, github, model):  # noqa: F811
    for email in (None, "student@example.com"):
        student = signed_in(email)
        assert "admin_sources" not in str(student.get("/c/alpha/unit/Lab").get_json())
        status, body = upload(student, source="zip")
        assert status == 403 and body["error"] == "This question does not take a zip file. It takes a folder."
        assert grade(student)[0] == 403, "a link too, which older pages send without a source"
        assert upload(student)[1]["status"] == "done"
    assert not github[1] and [r["is_test"] for r in rows(grader)] == [None, None]


@pytest.mark.parametrize("unit_xml", [FOLDER_ONLY])
def test_an_admin_may_use_any_and_it_is_a_test(signed_in, grader, github, model):  # noqa: F811
    admin = signed_in("admin@example.com")
    assert upload(admin, source="zip")[1]["status"] == "done"
    assert grade(admin)[1]["status"] == "done"
    assert upload(admin)[1]["status"] == "done"
    assert [(r["submission_source"], r["is_test"]) for r in rows(grader)] == [("zip", 1), ("github", 1), ("folder", 1)]


def test_the_source_must_fit_the_request(client, model):  # noqa: F811
    assert upload(client, source="github")[0] == 403
    assert upload(client, source="dropbox")[0] == 403
    assert upload(client, source=["zip"])[0] == 403
    assert grade(client, source="folder")[0] == 403
    assert not model


# ---------------------------------------------------------------- with checks

class TestWithChecks:
    @pytest.fixture()
    def unit_xml(self):
        return PARTS_UNIT.replace('type="github"', 'sources="folder,zip"')

    @staticmethod
    def files(work, *names):  # noqa: F811
        return {n: (work / n).read_bytes() for n in (names or ("lab.py", "results_final/p.png", RECORD, "mine.py"))}

    def test_current_results_are_sent(self, client, grader, model, work):  # noqa: F811
        _, body = upload(client, self.files(work))
        assert body["status"] == "done" and "passed 2 of 2" in body["feedback"], body
        assert "import mine" not in rows(grader)[0]["raw_prompt"]

    def test_a_note_can_quote_a_file_and_is_not_kept(self, client, grader, model, work, course):  # noqa: F811
        from test_lab_checks import run_and_copy
        (work / "mine.py").write_text("ONE = 'NOTE_SENTINEL'\n", encoding="utf-8")
        run_and_copy(work, course)
        _, body = upload(client, self.files(work))
        assert body["status"] == "done" and "NOTE_SENTINEL" in model[0]
        assert "NOTE_SENTINEL" not in rows(grader)[0]["raw_prompt"]

    @pytest.mark.parametrize("change, says", [
        (lambda f: f.update({"lab.py": b"x = 2\n"}), "lab.py changed after the checks ran"),
        (lambda f: f.pop("mine.py"), "mine.py changed after the checks ran"),
        (lambda f: f.pop(RECORD), "was not found"), (lambda f: f.update({RECORD: b"{"}), "cannot be read")])
    @pytest.mark.parametrize("source, then", [("folder", "choose the folder again"), ("zip", "make the zip again")])
    def test_results_that_cannot_be_used(self, client, model, work, change, says, source, then):  # noqa: F811
        files = self.files(work)
        change(files)
        _, body = upload(client, files, source=source)
        problem = " ".join(body["file_problems"])
        assert body["status"] == "incomplete" and says in problem and then in problem and "push" not in problem

    def test_only_a_few_modules_may_come_along(self, grader):  # noqa: F811
        question = grader.units["Lab"]["Lab one"]
        listed = ["lab.py", RECORD]
        assert check_paths(listed + [f"m{n}.py" for n in range(10)], question)
        with pytest.raises(SubmissionError, match="does not ask for"):
            check_paths(listed + [f"m{n}.py" for n in range(11)], question)
        with pytest.raises(SubmissionError, match="does not ask for"):
            check_paths(["secrets.txt"], question)


# ------------------------------------------------------- the Gradescope folder

@pytest.mark.parametrize("sources, there", [(["folder"], True), (["github", "private-github"], False)])
def test_a_test_submission_has_the_files_of_an_upload(tmp_path, grader, sources, there):  # noqa: F811
    from types import SimpleNamespace
    from llmgrader.services import gradetests
    for path, data in {"lab.py": CODE, "plots/p.png": PLOT, "notes.txt": b"mine"}.items():
        (tmp_path / "w" / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "w" / path).write_bytes(data)
    question = {**grader.units["Lab"]["Lab one"]}
    question["submission"] = {**question["submission"], "sources": sources}
    item = SimpleNamespace(case=SimpleNamespace(submission_dir="w"), file_path=str(tmp_path / "cases.xml"))
    files = gradetests._uploaded_files(item, question)
    gradetests._write_submission_files(str(tmp_path / "out"), [
        gradetests.SubmissionQuestion("Lab one", "c", 1, 1, files=files)])
    found = sorted(p.relative_to(tmp_path / "out").as_posix() for p in (tmp_path / "out").rglob("*") if p.is_file())
    assert found == (["files/Lab one/lab.py", "files/Lab one/plots/p.png"] if there else [])


# ------------------------------------------------- what an assistant is told

def test_get_question_says_how_to_submit(client, grader):  # noqa: F811
    got = tool(client, "get_question", unit="Lab", qtag="Lab one")[0]["submission"]
    assert got["sources"] == ["folder", "zip", "github"]
    said = got["how_to_submit"]
    assert said.index("choose the folder") < said.index("choose a zip") < said.index("public GitHub")
    assert "push" not in got["commands"]["how_to_use"]
