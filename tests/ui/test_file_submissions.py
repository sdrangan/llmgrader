"""Handing in a folder or a zip, from the page to the feedback, with a fake model.

The unit's questions are made file submissions in the running server, so the
whole path is real: the browser takes the files out, and the server grades them.
"""

import io
import json
import zipfile

import pytest
from playwright.sync_api import expect

WAIT = 8_000
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82")
FILES = [{"id": "code", "path": "lab.py", "alt": "lab.ipynb", "description": "The code"},
         {"id": "plot", "path": "plots/p.png", "alt": "", "description": "The plot"}]
WORK = {"lab.py": b"x = 1\n", "plots/p.png": PNG, "secret.txt": b"private", "data/big.csv": b"1,2\n"}


@pytest.fixture()
def questions(live_server):
    """Every question of the first course, made a file submission for the length of a test."""
    import gc
    from llmgrader.services.course_registry import CourseRegistry
    registry = [o for o in gc.get_objects() if type(o) is CourseRegistry][-1]
    found = [q for unit in registry.grader_for("ui_test_course").units.values() for q in unit.values()]
    before = [dict(q) for q in found]
    for q in found:
        q["submission"] = {"sources": ["folder", "zip", "github"], "files": FILES}
    yield found
    for q, old in zip(found, before):
        q.clear()
        q.update(old)


@pytest.fixture()
def view(page, live_server, questions):
    from pages.grader_page import GraderPage
    gp = GraderPage(page)
    gp.navigate(live_server)
    gp.set_api_key("test-key-ui")
    gp.wait_for_questions_loaded()
    expect(page.locator("#file-submission")).to_be_visible(timeout=WAIT)
    return gp, page


def folder(tmp_path, files=WORK, name="kde"):
    for path, data in files.items():
        (tmp_path / name / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name / path).write_bytes(data)
    return tmp_path / name


def zipped(files=WORK, top="kde/"):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path, data in files.items():
            z.writestr(top + path, data)
    return {"name": "work.zip", "mimeType": "application/zip", "buffer": out.getvalue()}


def choose(page, files, source="folder"):
    page.locator(f"input[name=submission-source][value={source}]").check()
    page.locator("#submission-files-input").set_input_files(files)


def sent(page):
    """The request to grade, as the browser sent it."""
    got = []
    page.on("request", lambda r: got.append(r) if r.url.endswith("/grade/jobs") else None)
    return got


@pytest.fixture()
def received(live_server, monkeypatch):
    """The bodies of the requests to grade, as they reached the portal.

    Playwright gives no copy of a body that has files in it.
    """
    import gc
    from flask import Flask
    app = [o for o in gc.get_objects() if isinstance(o, Flask)][-1]
    serve, bodies = app.wsgi_app, []

    def keep_body(environ, start_response):
        if environ["PATH_INFO"].endswith("/grade/jobs"):
            body = environ["wsgi.input"].read(int(environ["CONTENT_LENGTH"]))
            bodies.append(body)
            environ["wsgi.input"] = io.BytesIO(body)
        return serve(environ, start_response)

    monkeypatch.setattr(app, "wsgi_app", keep_body)
    return bodies


def test_a_folder_from_the_page_to_the_feedback(view, received, tmp_path):
    gp, page = view
    expect(page.locator("input[name=submission-source]").first).to_have_value("folder")
    expect(page.locator("input[name=submission-source]").first).to_be_checked()
    expect(page.locator("#student-solution")).to_be_hidden()
    choose(page, folder(tmp_path))
    items = page.locator(".submission-list li")
    expect(items).to_contain_text(["lab.py", "plots/p.png"], timeout=WAIT)
    expect(items).to_have_count(2)
    gp.grade_button.click()
    expect(gp.feedback_box).to_contain_text("uploaded", timeout=WAIT)
    expect(gp.feedback_box).to_contain_text("lab.py")
    body, = received
    assert b"x = 1" in body and b"private" not in body and b"1,2" not in body and b"kde" not in body

    # A reload keeps the grade, and asks for the folder again.
    page.reload()
    expect(gp.feedback_box).to_contain_text("uploaded", timeout=WAIT)
    expect(page.locator("#file-submission")).to_contain_text("Choose the folder", timeout=WAIT)
    gp.grade_button.click()
    expect(gp.grade_live_status).to_contain_text("Choose your folder first", timeout=WAIT)
    page.locator("input[name=submission-source][value=github]").check()
    expect(page.locator("#student-solution")).to_have_value("")


@pytest.mark.parametrize("top", ["", "kde/", "a b/"])
def test_a_zip_with_and_without_a_folder_at_the_top(view, received, top):
    gp, page = view
    choose(page, zipped(top=top), "zip")
    expect(page.locator(".submission-list li")).to_contain_text(["lab.py", "plots/p.png"], timeout=WAIT)
    gp.grade_button.click()
    expect(gp.feedback_box).to_contain_text("uploaded", timeout=WAIT)
    body, = received
    assert b"x = 1" in body and PNG in body and b"private" not in body and b"1,2" not in body


def test_a_name_that_leads_out_of_the_zip_is_not_used(view):
    gp, page = view
    choose(page, zipped({"../lab.py": b"evil", "/plots/p.png": PNG, "plots/p.png": PNG}, top=""), "zip")
    expect(page.locator(".submission-list li")).to_have_count(1, timeout=WAIT)
    expect(page.locator(".submission-list")).to_contain_text("Not found: lab.py or lab.ipynb")


def test_a_zip_that_unpacks_to_too_much_is_not_sent(view):
    gp, page = view
    requests = sent(page)
    choose(page, zipped({"lab.py": b"\0" * 30_000_000, "plots/p.png": PNG}), "zip")
    expect(page.locator(".submission-list li")).to_have_count(2, timeout=WAIT)
    gp.grade_button.click()
    expect(gp.grade_live_status).to_contain_text("more than 20 MB", timeout=WAIT)
    assert not requests


def test_a_zip_that_lies_about_its_size_is_not_sent(view):
    gp, page = view
    requests = sent(page)
    big = 30_000_000
    data = zipped({"lab.py": b"\0" * big, "plots/p.png": PNG})
    raw = data["buffer"].replace(big.to_bytes(4, "little"), (100).to_bytes(4, "little"))
    assert raw != data["buffer"]
    choose(page, {**data, "buffer": raw}, "zip")
    gp.grade_button.click()
    expect(gp.grade_live_status).to_contain_text("lab.py is too large", timeout=WAIT)
    assert not requests


def test_a_zip_with_a_password_and_a_file_that_is_no_zip(view):
    _, page = view
    data = bytearray(zipped({"lab.py": b"x"}, top="")["buffer"])
    data[6] |= 1                                    # the flag, in both of the zip's headers
    data[data.index(b"PK\x01\x02") + 8] |= 1
    choose(page, {"name": "a.zip", "mimeType": "application/zip", "buffer": bytes(data)}, "zip")
    expect(page.locator(".submission-problem")).to_contain_text("has a password", timeout=WAIT)
    choose(page, {"name": "a.zip", "mimeType": "application/zip", "buffer": b"nope"}, "zip")
    expect(page.locator(".submission-problem")).to_contain_text("not a zip", timeout=WAIT)


def test_the_folder_above_is_pointed_out_and_not_used(view, tmp_path):
    _, page = view
    folder(tmp_path / "all", name="labs/kde")
    folder(tmp_path / "all", {"notes.md": b"x"}, name="labs")
    choose(page, tmp_path / "all" / "labs")
    expect(page.locator(".submission-list")).to_contain_text("seem to be in kde", timeout=WAIT)
    expect(page.locator(".submission-list li")).to_have_count(0)


def test_a_file_changed_after_choosing_is_named(view, tmp_path):
    gp, page = view
    work = folder(tmp_path)
    choose(page, work)
    expect(page.locator(".submission-list li")).to_have_count(2, timeout=WAIT)
    (work / "lab.py").write_bytes(b"x = 2222\n")
    gp.grade_button.click()
    expect(gp.grade_live_status).to_contain_text("lab.py changed after you chose the folder", timeout=WAIT)


def test_missing_files_are_said_to_be_fixed_and_chosen_again(view, tmp_path):
    gp, page = view
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    choose(page, folder(tmp_path, {"lab.py": b"x"}))
    expect(page.locator(".submission-list")).to_contain_text("Not found: plots/p.png", timeout=WAIT)
    gp.grade_button.click()
    expect(gp.grade_live_status).to_contain_text("Not graded", timeout=WAIT)
    assert len(asked) == 1 and "choose them again" in asked[0] and "push" not in asked[0]


def test_results_of_checks_go_with_the_modules_they_name(view, questions, tmp_path):
    gp, page = view
    for q in questions:
        q["checks"] = {"src": "checks.py", "function": "points", "part": "points", "hash": "sha256:0",
                       "items": [{"id": "n", "description": "500 points"}]}
    page.reload()
    record = {"files": {"lab.py": "x", "mine.py": "x", "checks.py": "x"}}
    work = folder(tmp_path, {**WORK, "mine.py": b"y", "other.py": b"z",
                             "results_final/points.json": json.dumps(record).encode()})
    expect(page.locator("#file-submission")).to_be_visible(timeout=WAIT)
    choose(page, work)
    expect(page.locator(".submission-list li code")).to_have_text(
        ["lab.py", "plots/p.png", "results_final/points.json", "mine.py"], timeout=WAIT)


def test_an_admin_sees_the_other_sources_marked(view, questions):
    _, page = view
    for q in questions:
        q["submission"] = {"sources": ["zip"], "files": FILES}
    page.reload()
    row = page.locator(".submission-sources")
    expect(row).to_contain_text("GitHub link (admin only)", timeout=WAIT)
    expect(row).to_contain_text("Folder (admin only)")
    expect(row).not_to_contain_text("Zip file (admin only)")


def test_a_link_can_still_be_typed_and_a_typed_question_has_no_choice(view, questions):
    gp, page = view
    page.locator("input[name=submission-source][value=github]").check()
    expect(gp.student_solution).to_be_visible()
    for q in questions:
        q.pop("submission")
    page.reload()
    expect(gp.student_solution).to_be_visible(timeout=WAIT)
    expect(page.locator("#file-submission")).to_be_hidden()


# ------------------------------------------------------ private repositories

TOKEN = "github_pat_0123456789abcdefghij"
OTHER = "github_pat_ANOTHER0123456789abc"


@pytest.fixture()
def hub(questions, monkeypatch):
    """GitHub with one private repository, ada/work, and what was asked of it."""
    from llmgrader.services import lab_submission
    asked = []

    def get(session, url, limit, deadline, token=None):
        asked.append((url, token))
        if token != TOKEN:
            return 401, b""
        if "info/refs" in url:
            line = b"a" * 40 + b" refs/heads/main\0symref=HEAD:refs/heads/main\n"
            return 200, b"%04x" % (len(line) + 4) + line
        return next(((200, data) for path, data in WORK.items() if url.endswith("/" + path)), (404, b""))

    monkeypatch.setattr(lab_submission, "http_get", get)
    for q in questions:
        q["submission"] = {"sources": ["private-github", "github"], "files": FILES}
    return asked


def add_token(page, repository, token):
    page.locator("#github-token-add").click()
    row = page.locator(".github-token").last
    row.locator(".github-token-repository").fill(repository)
    row.locator(".github-token-value").fill(token)
    return row


def test_a_private_repository_from_preferences_to_the_feedback(hub, view):
    gp, page = view
    requests = sent(page)
    said = []
    page.on("dialog", lambda d: (said.append(d.message), d.accept()))
    gp.student_solution.fill("https://github.com/Ada/work/tree/main/kde")
    gp.grade_button.click()
    expect(gp.grade_live_status).to_contain_text("There is no token for Ada/work", timeout=WAIT)
    assert not requests

    page.get_by_role("button", name="Private repositories…").click()
    add_token(page, "ada/work-soln", OTHER)
    row = add_token(page, "https://github.com/ada/work/tree/main/kde", OTHER)
    row.get_by_role("button", name="Test").click()
    expect(row.locator(".github-token-status")).to_contain_text("did not accept", timeout=WAIT)
    row.locator(".github-token-value").fill(TOKEN)
    row.get_by_role("button", name="Test").click()
    expect(row.locator(".github-token-status")).to_contain_text("can read ada/work", timeout=WAIT)
    page.locator("#preferences-save-btn").click()
    expect(page.locator("#preferences-modal")).to_be_hidden()
    assert json.loads(page.evaluate("localStorage.github_tokens")) == [
        {"repository": "ada/work-soln", "token": OTHER}, {"repository": "ada/work", "token": TOKEN}]

    hub.clear()
    gp.grade_button.click()
    expect(gp.feedback_box).to_contain_text("aaaaaaa", timeout=WAIT)
    assert OTHER not in requests[0].post_data and TOKEN in requests[0].post_data
    assert {token for _, token in hub} == {TOKEN}
    assert TOKEN not in page.evaluate("JSON.stringify(Object.entries(localStorage).filter(([k]) => k !== 'github_tokens'))")

    # The other source sends no token, though there is one.
    page.locator("input[name=submission-source][value=github]").check()
    gp.grade_button.click()
    expect(gp.grade_live_status).to_contain_text("is private, or does not exist", timeout=WAIT)
    assert TOKEN not in requests[1].post_data


@pytest.mark.parametrize("repository", ["ada/work-soln", "ada/wor", "eve/work"])
def test_a_token_for_a_like_name_is_not_used(hub, view, repository):
    gp, page = view
    page.evaluate("list => localStorage.setItem('github_tokens', JSON.stringify(list))",
                  [{"repository": repository, "token": TOKEN}])
    requests = sent(page)
    page.on("dialog", lambda d: d.accept())
    gp.student_solution.fill("https://github.com/ada/work")
    gp.grade_button.click()
    expect(gp.grade_live_status).to_contain_text("There is no token for ada/work", timeout=WAIT)
    assert not requests and not hub


def test_tokens_that_are_not_ready_are_not_saved_and_one_can_be_removed(hub, view):
    _, page = view
    page.get_by_role("button", name="Private repositories…").click()
    row = add_token(page, "nonsense", TOKEN)
    page.locator("#preferences-save-btn").click()
    expect(row.locator(".github-token-status")).to_contain_text("owner/name")
    expect(page.locator("#preferences-modal")).to_be_visible()
    row.locator(".github-token-repository").fill("ada/work")
    row.locator(".github-token-value").fill("ghp_0123456789abcdefghij")
    expect(row.locator(".github-token-status")).to_contain_text("all of your repositories")
    page.locator("#preferences-save-btn").click()
    expect(page.locator("#preferences-modal")).to_be_hidden()
    page.get_by_role("button", name="Private repositories…").click()
    expect(page.locator(".github-token")).to_have_count(1)
    page.get_by_role("button", name="Remove").click()
    page.locator("#preferences-cancel-btn").click()
    assert page.evaluate("localStorage.github_tokens"), "Cancel changes nothing"
    page.get_by_role("button", name="Private repositories…").click()
    page.get_by_role("button", name="Remove").click()
    page.locator("#preferences-save-btn").click()
    assert page.evaluate("localStorage.getItem('github_tokens')") is None


# ---------------------------------------------------------- the download

def download(page):
    if not page.locator("#download-submission-btn").is_visible():
        page.evaluate("loadView('dashboard')")
    expect(page.locator("#dashboard-table-body tr").first).to_be_visible(timeout=WAIT)
    with page.expect_download() as got:
        page.locator("#download-submission-btn").click()
    with zipfile.ZipFile(got.value.path()) as z:
        return {name: z.read(name) for name in z.namelist() if not name.endswith("/")}


def test_the_download_has_the_uploaded_files(view, questions, tmp_path):
    gp, page = view
    for q in questions:
        q["required"] = True
    page.reload()
    expect(page.locator("#file-submission")).to_be_visible(timeout=WAIT)
    said = []
    page.on("dialog", lambda d: (said.append(d.message), d.accept()))
    choose(page, folder(tmp_path))
    gp.grade_button.click()
    expect(gp.feedback_box).to_contain_text("uploaded", timeout=WAIT)
    page.reload()                   # they are in the browser's storage, and not only in memory
    expect(gp.feedback_box).to_contain_text("uploaded", timeout=WAIT)
    names = download(page)
    files = {name.split("/", 2)[2]: data for name, data in names.items() if name.startswith("files/")}
    assert files == {"lab.py": b"x = 1\n", "plots/p.png": PNG} and not said
    assert list(json.loads(names["results.json"])) == ["score", "output", "course_id", "tests"]

    page.evaluate("indexedDB.deleteDatabase('llmgrader_files')")
    names = download(page)
    assert "results.json" in names and not [n for n in names if n.startswith("files/")]
    page.wait_for_timeout(200)      # the message comes after the download
    assert len(said) == 1 and "not the files that you uploaded" in said[0], said


def test_a_signed_unit_takes_only_the_portals_own_grades(view, questions, monkeypatch, tmp_path):
    """The page keeps each grade's signature, and the portal makes the submission from them."""
    import gc
    from llmgrader.services.course_registry import CourseRegistry
    from llmgrader.services.signing import generate_key_pair, verify_signature
    registry = [o for o in gc.get_objects() if type(o) is CourseRegistry][-1]
    for meta in registry.grader_for("ui_test_course").unit_metadata.values():
        monkeypatch.setitem(meta, "digitalsign", True)
    private, public = generate_key_pair()
    monkeypatch.setenv("LLMGRADER_PRIVATE_KEY", private)
    gp, page = view
    for q in questions:
        q["required"] = True
    page.reload()
    expect(page.locator("#file-submission")).to_be_visible(timeout=WAIT)
    choose(page, folder(tmp_path))
    gp.grade_button.click()
    expect(gp.feedback_box).to_contain_text("uploaded", timeout=WAIT)
    page.reload()
    expect(gp.feedback_box).to_contain_text("uploaded", timeout=WAIT)
    names = download(page)
    assert verify_signature(names["results.json"], names["signature.txt"].decode(), public)
    assert json.loads(names["results.json"])["score"] > 0

    page.evaluate("""() => {
        for (const unit of Object.values(sessionState)) for (const q of Object.values(unit))
            for (const part of Object.values(q.parts || {})) part.points = 99;
        saveSessionState();
    }""")
    said = []
    page.on("dialog", lambda d: (said.append(d.message), d.accept()))
    page.locator("#download-submission-btn").click()
    page.wait_for_timeout(500)
    assert len(said) == 1 and "No submission was made" in said[0] and "Grade it again" in said[0], said
