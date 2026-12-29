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


def test_a_folder_from_the_page_to_the_feedback(view, tmp_path):
    gp, page = view
    requests = sent(page)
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
    body = requests[0].post_data_buffer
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
def test_a_zip_with_and_without_a_folder_at_the_top(view, top):
    gp, page = view
    requests = sent(page)
    choose(page, zipped(top=top), "zip")
    expect(page.locator(".submission-list li")).to_contain_text(["lab.py", "plots/p.png"], timeout=WAIT)
    gp.grade_button.click()
    expect(gp.feedback_box).to_contain_text("uploaded", timeout=WAIT)
    assert b"private" not in requests[0].post_data_buffer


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
