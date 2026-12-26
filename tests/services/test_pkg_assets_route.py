"""Tests for the /pkg_assets/<path> Flask route that serves solution-package images."""

import os
from pathlib import Path

import pytest

from course_urls import course_path

from llmgrader.app import create_app


@pytest.fixture()
def pkg_dir(tmp_path: Path) -> Path:
    """Create a minimal solution package with an image."""
    pkg = tmp_path / "soln_pkg"
    pkg.mkdir()

    images = pkg / "unit1_good_images"
    images.mkdir()
    (images / "circuit.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    # Minimal config so UnitParser doesn't raise on missing config
    (pkg / "llmgrader_config.xml").write_text(
        (
            "<llmgrader>"
            "<course><name>Fixture Course</name><term>Fall 2026</term></course>"
            "<units><section>Empty Section</section></units>"
            "</llmgrader>"
        ),
        encoding="utf-8"
    )

    return pkg


@pytest.fixture()
def flask_test_client(tmp_path: Path, pkg_dir: Path, monkeypatch):
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    # Redirect Grader storage so the DB is isolated to this test's tmp_path
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "storage"))
    app = create_app(scratch_dir=str(scratch), soln_pkg=str(pkg_dir))
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_pkg_assets_returns_image(flask_test_client, pkg_dir: Path) -> None:
    resp = flask_test_client.get(course_path(flask_test_client, "/pkg_assets/unit1_good_images/circuit.png"))
    assert resp.status_code == 200
    assert resp.data.startswith(b"\x89PNG")


def test_pkg_assets_returns_404_for_missing_file(flask_test_client) -> None:
    resp = flask_test_client.get(course_path(flask_test_client, "/pkg_assets/unit1_good_images/nonexistent.png"))
    assert resp.status_code == 404


def test_pkg_assets_blocks_directory_traversal(flask_test_client) -> None:
    # Flask's send_from_directory raises 404 (or 400) for path traversal
    resp = flask_test_client.get(course_path(flask_test_client, "/pkg_assets/../../../etc/passwd"))
    assert resp.status_code in (400, 404)


# ---------------------------------------------------------------------------
# The allowlist: the package also holds every unit's solutions, rubrics and
# grading notes, and this route is public.  Only declared assets and the
# <stem>_images/ folders may come back; everything else is a 404.
# ---------------------------------------------------------------------------

SECRET = "SECRET-SOLUTION-TEXT"

LEAK_UNIT_XML = f"""<unit id="u1" title="Unit One" version="1.0">
  <question qtag="q1">
    <question_text><![CDATA[<p>What?</p><img src="/pkg_assets/figs/plot.png">]]></question_text>
    <solution><![CDATA[<p>{SECRET}</p>]]></solution>
    <grading_notes><![CDATA[{SECRET}]]></grading_notes>
    <parts><part><part_label>all</part_label><points>1</points></part></parts>
  </question>
</unit>
"""

LEAK_CONFIG_XML = """<llmgrader>
  <course><course_id>leaky</course_id><name>Leaky</name><term>Fall 2026</term></course>
  <units>
    <unit><name>Unit One</name><source>u1.xml</source><destination>units/u1.xml</destination></unit>
  </units>
  <assets>
    <asset><source>figs/</source><destination>figs</destination></asset>
    <asset><source>handout.pdf</source><destination>docs/handout.pdf</destination></asset>
    <asset><source>everything/</source><destination>.</destination></asset>
    <asset><source>units/</source><destination>units</destination></asset>
  </assets>
</llmgrader>
"""


@pytest.fixture()
def leaky_client(tmp_path: Path, monkeypatch):
    pkg = tmp_path / "soln_pkg"
    (pkg / "units").mkdir(parents=True)
    (pkg / "units" / "u1.xml").write_text(LEAK_UNIT_XML, encoding="utf-8")
    (pkg / "llmgrader_config.xml").write_text(LEAK_CONFIG_XML, encoding="utf-8")
    (pkg / "package_info.json").write_text(f'{{"version": "{SECRET}"}}', encoding="utf-8")
    (pkg / "notes.txt").write_text(SECRET, encoding="utf-8")
    (pkg / "figs").mkdir()
    (pkg / "figs" / "plot.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (pkg / "figs" / "data.csv").write_text("x,y\n1,2\n", encoding="utf-8")
    (pkg / "docs").mkdir()
    (pkg / "docs" / "handout.pdf").write_bytes(b"%PDF-1.4")
    (pkg / "docs" / "other.pdf").write_bytes(b"%PDF-1.4 " + SECRET.encode())
    (pkg / "u1_images").mkdir()
    (pkg / "u1_images" / "fig.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    mcp_units = pkg / "mcp_materials" / "units"
    (mcp_units / "midterm_images").mkdir(parents=True)
    (mcp_units / "midterm_images" / "c.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (mcp_units / "midterm.xml").write_text(LEAK_UNIT_XML, encoding="utf-8")
    (pkg / "mcp_materials" / "manifest.json").write_text("{}", encoding="utf-8")

    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setenv("LLMGRADER_AUTH_MODE", "normal")
    app = create_app(scratch_dir=str(scratch), soln_pkg=str(pkg))
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


@pytest.mark.parametrize("path", [
    "units/u1.xml",
    "llmgrader_config.xml",
    "package_info.json",
    "notes.txt",
    "docs/other.pdf",
    "mcp_materials/units/midterm.xml",
    "mcp_materials/manifest.json",
    "figs/../units/u1.xml",
    "u1_images/../llmgrader_config.xml",
    "figs/..%2Funits/u1.xml",
    "figs\\..\\units\\u1.xml",
    "_images/../package_info.json",
])
def test_pkg_assets_refuses_package_internals(leaky_client, path) -> None:
    """Signed out, in normal auth mode: none of these may come back."""
    resp = leaky_client.get(course_path(leaky_client, f"/pkg_assets/{path}"))
    assert resp.status_code == 404, path
    assert SECRET.encode() not in resp.data


@pytest.mark.parametrize("path, start", [
    ("figs/plot.png", b"\x89PNG"),
    ("figs/data.csv", b"x,y"),            # a declared asset directory serves any type
    ("docs/handout.pdf", b"%PDF"),        # a single-file asset
    ("u1_images/fig.png", b"\x89PNG"),    # create_soln_pkg's legacy images folder
    ("mcp_materials/units/midterm_images/c.png", b"\x89PNG"),
])
def test_pkg_assets_serves_declared_assets(leaky_client, path, start) -> None:
    resp = leaky_client.get(course_path(leaky_client, f"/pkg_assets/{path}"))
    assert resp.status_code == 200, path
    assert resp.data.startswith(start)
