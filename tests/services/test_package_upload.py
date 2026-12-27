"""The upload token's address, and what a refused package leaves behind.

``plans/portal_repo.md``, 5.0.  The two properties that matter most: nothing
but a course's own token opens the address, and whatever is wrong with a
package, the course goes on serving what it had.
"""

import io
import json
import stat
import struct
import zipfile
from pathlib import Path

import pytest

from llmgrader.app import create_app
from llmgrader.services import package_archive
from llmgrader.services.package_archive import ArchiveError, extract_package
from llmgrader.services.package_contents import compare_contents, describe_removed

UNIT = '<unit id="u" title="t" version="1.0">{questions}</unit>'
QUESTION = ('<question qtag="{qtag}"><question_text>{text}</question_text><solution>s</solution>'
            '<parts><part><part_label>all</part_label><points>1</points></part></parts>'
            '{extra}</question>')
MCP_TOKEN = "an-mcp-token-that-is-long-enough"


def package(course_id="alpha", units=None, *, extra="", members=()) -> bytes:
    """A package zip.  *units* is ``{unit name: {qtag: question text}}``."""
    units = {"Unit 1": {"q1": "one", "q2": "two"}, "Unit 2": {"q3": "three"}} if units is None else units
    listed = "".join(f"<unit><name>{name}</name><source>u{i}.xml</source>"
                     f"<destination>u{i}.xml</destination></unit>" for i, name in enumerate(units))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("llmgrader_config.xml",
                         f"<llmgrader><course><course_id>{course_id}</course_id><name>{course_id}</name>"
                         f"<semester>S</semester></course><units>{listed}</units></llmgrader>")
        for i, questions in enumerate(units.values()):
            archive.writestr(f"u{i}.xml", UNIT.format(questions="".join(
                QUESTION.format(qtag=qtag, text=text, extra=extra) for qtag, text in questions.items())))
        for name, data in members:
            archive.writestr(name, data)
    return buffer.getvalue()


NEW = {"Unit 1": {"q1": "ONE", "q2": "two"}, "Unit 2": {"q3": "three"}}


@pytest.fixture()
def app(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setenv("LLMGRADER_SECRET_KEY", "test-secret-key")
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "dev-open")
    monkeypatch.setenv("LLMGRADER_MCP_TOKEN", MCP_TOKEN)
    monkeypatch.delenv("LLMGRADER_MIGRATE_COURSE_ID", raising=False)
    courses = tmp_path / "storage" / "courses"
    for course_id in ("alpha", "beta"):
        with zipfile.ZipFile(io.BytesIO(package(course_id))) as archive:
            archive.extractall(courses / course_id / "soln_pkg")
    (courses / "courses.json").write_text(json.dumps({"default": "alpha", "courses": [
        {"id": c, "name": c, "semester": "S", "created_at": "2026-01-01", "id_source": "authored"}
        for c in ("alpha", "beta")]}), encoding="utf-8")
    app = create_app(scratch_dir=str(tmp_path / "scratch"), soln_pkg=None)
    app.config["TESTING"] = True
    return app


def new_token(app, course_id="alpha") -> str:
    response = app.test_client().post(f"/api/admin/courses/{course_id}/upload-token")
    assert response.status_code == 201
    assert response.headers["Cache-Control"] == "no-store"
    return response.get_json()["token"]


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def put(app, token, data, course_id="alpha", query=""):
    return app.test_client().put(f"/api/courses/{course_id}/package{query}", data=data,
                                 headers=bearer(token))


def question(app, qtag="q1", unit="Unit 1", course_id="alpha") -> str:
    return app.registry.grader_for(course_id).units[unit][qtag]["question_text"]


def course_dir(app, course_id="alpha") -> Path:
    return Path(app.registry.course_dir(course_id))


def leftovers(app) -> list[str]:
    """Staging folders, archives being checked and packages set aside."""
    root = course_dir(app)
    return [p.name for p in root.rglob("*")
            if "upload-staging" in p.name or ".previous-" in p.name
            or (p.suffix == ".zip" and p.parent.name != "uploads")]


# ---------------------------------------------------------------------------
# The right token
# ---------------------------------------------------------------------------


def test_the_token_updates_its_course_and_the_version_reads_back(app):
    token = new_token(app)
    before = app.test_client().get("/api/courses/alpha/package", headers=bearer(token)).get_json()

    response = put(app, token, package(units=NEW))

    assert response.status_code == 200, response.get_json()
    after = app.test_client().get("/api/courses/alpha/package", headers=bearer(token)).get_json()
    assert question(app) == "ONE"
    assert after["version"] == response.get_json()["version"] != before["version"]
    assert response.get_json()["replaced_version"] == before["version"]
    changes = compare_contents(before["units"], after["units"])
    assert (changes.changed, changes.added, changes.removed) == ([("Unit 1", "q1")], [], [])
    assert question(app, course_id="beta") == "one"
    assert leftovers(app) == []


def test_what_is_served_names_questions_and_nothing_inside_them(app):
    text = app.test_client().get("/api/courses/alpha/package",
                                 headers=bearer(new_token(app))).get_data(as_text=True)
    assert "q3" in text
    assert "three" not in text and "solution" not in text


def test_a_load_is_recorded_with_where_it_came_from(app):
    put(app, new_token(app), package(units=NEW))
    app.test_client().post("/admin/upload", data={"file": (io.BytesIO(package()), "p.zip"),
                                                  "course_id": "alpha"})
    lines = [json.loads(line) for line in
             (course_dir(app) / "package_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [line["via"] for line in lines] == ["token", "admin"]
    assert lines[1]["replaced"] == lines[0]["version"]
    listed = app.test_client().get("/api/admin/courses").get_json()["courses"][0]
    assert listed["last_load"] == lines[1]
    assert listed["package_version"] == lines[1]["version"]
    assert listed["upload_token"]["last_used_at"]


# ---------------------------------------------------------------------------
# Any other token
# ---------------------------------------------------------------------------


def test_only_the_courses_own_token_is_accepted(app, monkeypatch):
    revoked = new_token(app)
    replaced = new_token(app)          # replacing also ends `revoked`
    assert app.test_client().delete("/api/admin/courses/alpha/upload-token").get_json()["revoked"]
    good = new_token(app)
    other = new_token(app, "beta")
    data = package(units=NEW)

    def body_not_read(*args, **kwargs):
        raise AssertionError("the body was read")
    monkeypatch.setattr(type(app.registry.grader_for("alpha")), "new_archive_path", body_not_read)

    client = app.test_client()
    attempts = [
        {}, bearer(""), bearer("wrong"), bearer(revoked), bearer(replaced), bearer(other),
        bearer(MCP_TOKEN), bearer(good[:-1]), {"Authorization": good}, {"Authorization": f"Basic {good}"},
        {"X-Token": good}, {"Cookie": f"token={good}"},
    ]
    refusals = [client.put("/api/courses/alpha/package", data=data, headers=h) for h in attempts]
    refusals += [client.get("/api/courses/alpha/package", headers=h) for h in attempts]
    refusals += [client.put(f"/api/courses/alpha/package?token={good}&access_token={good}", data=data),
                 client.put("/api/courses/nowhere/package", data=data, headers=bearer(good)),
                 client.put("/api/courses/../package", data=data, headers=bearer(good))]
    refusals = [r for r in refusals if r.status_code != 404]    # a path that is no address at all

    assert {r.status_code for r in refusals} == {401}
    assert len({r.data for r in refusals}) == 1       # an unknown course looks like a wrong token
    assert not any("Set-Cookie" in r.headers for r in refusals)
    assert question(app) == "one"


def test_a_signed_in_admin_still_needs_the_token(app, monkeypatch):
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "normal")
    monkeypatch.setattr(app.api_controller, "is_admin_email", lambda email: True)
    client = app.test_client()
    with client.session_transaction() as session:
        session["user"] = {"email": "admin@example.edu"}
        session["user_email"] = "admin@example.edu"
    assert client.put("/api/courses/alpha/package", data=package(units=NEW)).status_code == 401
    assert question(app) == "one"


def test_archiving_a_course_ends_its_token(app):
    token = new_token(app)
    assert app.test_client().delete("/api/admin/courses/alpha").status_code == 200
    assert put(app, token, package()).status_code == 401
    assert not (course_dir(app) / "upload_token.json").exists()


def test_the_token_opens_no_admin_address(app, monkeypatch):
    """From the app's own route list, so a new admin route is covered too."""
    token = new_token(app)
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "normal")
    client = app.test_client()
    tried = []
    for rule in app.url_map.iter_rules():
        if "admin" not in rule.rule or rule.rule.startswith("/static"):
            continue
        path = rule.rule
        for arg in rule.arguments:
            path = path.replace(f"<{arg}>", "alpha").replace(f"<path:{arg}>", "alpha").replace(
                f"<int:{arg}>", "1")
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            response = client.open(path, method=method, headers=bearer(token))
            assert response.status_code in (302, 401, 403), (method, path, response.status_code)
            tried.append(path)
    assert len(tried) > 8


def test_only_a_hash_is_stored_and_nothing_logs_the_token(app, capsys):
    token = new_token(app)
    put(app, token, package(units=NEW))
    put(app, token, b"not a zip")
    put(app, token, package("beta"))
    put(app, token + "x", package())
    out, err = capsys.readouterr()
    assert token not in out + err
    for path in Path(app.registry.courses_root()).rglob("*"):
        if path.is_file():
            assert token.encode() not in path.read_bytes(), path
    assert token not in app.test_client().get("/api/admin/courses").get_data(as_text=True)


def test_noting_a_use_cannot_bring_a_revoked_token_back(app):
    from llmgrader.services.upload_tokens import UploadTokens
    token = new_token(app)
    tokens = UploadTokens(course_dir(app))
    tokens.revoke()
    tokens.note_use()           # a request that was under way when it was revoked
    assert tokens.status() is None
    assert put(app, token, package()).status_code == 401


def test_no_token_for_the_placeholder_of_an_empty_portal(tmp_path, monkeypatch):
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "empty"))
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "dev-open")
    monkeypatch.delenv("LLMGRADER_MIGRATE_COURSE_ID", raising=False)
    app = create_app(scratch_dir=str(tmp_path / "scratch"), soln_pkg=None)
    placeholder = app.registry.default_course_id
    client = app.test_client()
    assert client.post(f"/api/admin/courses/{placeholder}/upload-token").status_code == 409
    assert client.get("/api/admin/courses").get_json()["courses"][0]["upload_token_available"] is False


# ---------------------------------------------------------------------------
# A package with something wrong
# ---------------------------------------------------------------------------


def linked_zip() -> bytes:
    buffer = io.BytesIO(package(units=NEW))
    with zipfile.ZipFile(buffer, "a") as archive:
        info = zipfile.ZipInfo("link")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, "/etc/passwd")
    return buffer.getvalue()


BAD = {
    "not a zip": b"not a zip",
    "empty": b"",
    "cut short": package(units=NEW)[:-200],
    "another course": package("beta", NEW),
    "an invalid unit": package(units={**NEW, "Unit 3": {"q9": "x"}}, extra="<bogus/>"),
    "no units": package(units={}),
    "parent path": package(units=NEW, members=[("../../evil.txt", "x")]),
    "backslash path": package(units=NEW, members=[("a\\..\\..\\evil.txt", "x")]),
    "absolute path": package(units=NEW, members=[("/evil.txt", "x")]),
    "drive path": package(units=NEW, members=[("C:/evil.txt", "x")]),
    "a link": linked_zip(),
}


@pytest.mark.parametrize("name", BAD)
@pytest.mark.parametrize("route", ["token", "admin"])
def test_a_bad_package_changes_nothing(app, tmp_path, name, route):
    token = new_token(app)
    assert put(app, token, package()).status_code == 200      # one good archive on file
    kept = sorted(p.name for p in (course_dir(app) / "uploads").iterdir())
    version = app.registry.grader_for("alpha").package_version

    if route == "token":
        response = put(app, token, BAD[name])
    else:
        response = app.test_client().post("/admin/upload", data={
            "file": (io.BytesIO(BAD[name]), "soln_package.zip"), "course_id": "alpha"})

    assert response.status_code in (400, 409, 411), response.get_json()
    assert response.get_json()["error"]
    assert question(app) == "one"
    assert app.registry.grader_for("alpha").package_version == version
    assert sorted(p.name for p in (course_dir(app) / "uploads").iterdir()) == kept
    assert leftovers(app) == []
    assert not list(tmp_path.rglob("evil.txt"))


def test_one_invalid_unit_refuses_the_whole_package(app):
    """It used to load without the unit, which then vanished from the course."""
    data = io.BytesIO(package(units=NEW))
    with zipfile.ZipFile(data, "a") as archive, pytest.warns(UserWarning):
        archive.writestr("u1.xml", UNIT.format(questions="<bogus>TOP-SECRET</bogus>"))
    response = put(app, new_token(app), data.getvalue())
    assert response.status_code == 400
    payload = response.get_json()
    assert payload["code"] == "invalid" and "u1.xml" in payload["error"]
    assert "TOP-SECRET" not in payload["error"]
    assert "staging" not in payload["error"]            # no server paths
    assert set(app.registry.grader_for("alpha").units) == {"Unit 1", "Unit 2"}


def test_an_empty_unit_is_not_an_error(app):
    response = put(app, new_token(app), package(units={**NEW, "Later": {}}))
    assert response.status_code == 200, response.get_json()


def test_a_failure_after_the_swap_puts_the_old_package_back(app, monkeypatch):
    grader = app.registry.grader_for("alpha")
    real, calls = grader.load_unit_pkg, []

    def fails_once():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        real()
    monkeypatch.setattr(grader, "load_unit_pkg", fails_once)

    assert put(app, new_token(app), package(units=NEW)).status_code == 400
    assert len(calls) == 2
    assert question(app) == "one"
    assert "one" in (course_dir(app) / "soln_pkg" / "u0.xml").read_text(encoding="utf-8")
    assert leftovers(app) == []


def test_size_limits(app, monkeypatch):
    token = new_token(app)
    monkeypatch.setattr("llmgrader.routes.api.MAX_ARCHIVE_BYTES", 100)
    assert put(app, token, package()).status_code == 413
    chunked = app.test_client().put("/api/courses/alpha/package", headers=bearer(token),
                                    data=package(), environ_overrides={"HTTP_TRANSFER_ENCODING": "chunked"})
    assert chunked.status_code == 411
    assert question(app) == "one"


def test_unpacked_limits(tmp_path):
    archive = tmp_path / "p.zip"
    archive.write_bytes(package(members=[("big.bin", b"\0" * 50_000)]))
    with pytest.raises(ArchiveError, match="unpacks to more"):
        extract_package(archive, tmp_path / "a", max_unpacked=20_000)
    with pytest.raises(ArchiveError, match="more than 2 files"):
        extract_package(archive, tmp_path / "b", max_files=2)
    assert not (tmp_path / "a").exists()


def test_a_zip_that_misstates_its_size(tmp_path):
    """The declared total passes, so only the count while unpacking can stop it."""
    data = package(members=[("big.bin", b"\0" * 50_000)])
    real, lie = struct.pack("<L", 50_000), struct.pack("<L", 10)
    assert data.count(real) == 2           # the local and the central header
    archive = tmp_path / "p.zip"
    archive.write_bytes(data.replace(real, lie))
    with pytest.raises(ArchiveError):
        extract_package(archive, tmp_path / "out", max_unpacked=20_000)
    assert not (tmp_path / "out").exists()


def test_the_limits_leave_room_for_the_largest_course():
    assert package_archive.MAX_ARCHIVE_BYTES >= 4 * 40 * 1024 * 1024


# ---------------------------------------------------------------------------
# Removed questions
# ---------------------------------------------------------------------------


def test_dropping_a_question_is_refused_by_name_unless_allowed(app):
    token = new_token(app)
    smaller = package(units={"Unit 1": {"q1": "ONE"}, "Unit 2": {"q3": "three"}})

    refused = put(app, token, smaller)
    assert refused.status_code == 409
    assert refused.get_json()["code"] == "removed"
    assert refused.get_json()["removed"] == [["Unit 1", "q2"]]
    assert "Unit 1: q2" in refused.get_json()["error"]
    assert question(app) == "one"

    assert put(app, token, smaller, query="?allow_removed=1").status_code == 200
    assert question(app) == "ONE"


def test_renaming_a_unit_counts_and_is_named(app):
    renamed = package(units={"Unit One": {"q1": "one", "q2": "two"}, "Unit 2": {"q3": "three"}})
    response = put(app, new_token(app), renamed)
    assert response.status_code == 409
    assert "renamed to 'Unit One'" in response.get_json()["error"]


def test_the_admin_page_is_told_what_was_dropped(app):
    response = app.test_client().post("/admin/upload", data={
        "file": (io.BytesIO(package(units={"Unit 1": {"q1": "ONE"}})), "p.zip"), "course_id": "alpha"})
    assert response.status_code == 200
    assert response.get_json()["removed_text"] == "Unit 1: q2; Unit 2: q3"


def test_describe_removed_of_nothing():
    assert describe_removed(compare_contents({}, {"U": {"q": "1"}})) == ""
