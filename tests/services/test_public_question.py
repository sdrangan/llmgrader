"""The one address another site may read: a question's text.

``plans/html_materials.md``, section 8.  It is public and cached, so the
tests that matter are about what must not be in it.
"""

import pytest

from llmgrader.app import create_app

UNIT = """<unit id="u" title="U" version="1.0">
  <question qtag="Two-path resolution" preferred_model="complex">
    <question_text><![CDATA[<p>Q \\(1/B\\)</p><img src="/pkg_assets/fig/a.png">
      <a href="https://other.example/c/wireless/pkg_assets/x">x</a>]]></question_text>
    <solution><![CDATA[<p>SENTINEL-SOLUTION</p>]]></solution>
    <grading_notes>SENTINEL-NOTES</grading_notes>
    <rubrics>
      <item id="SENTINEL-ID" condition_type="positive" action="fail">
        <display_text>SENTINEL-DISPLAY</display_text>
        <condition>SENTINEL-CONDITION</condition>
      </item>
    </rubrics>
    <parts>
      <part><part_label>a</part_label><points>4</points></part>
      <part><part_label>b</part_label><points>6</points></part>
    </parts>
  </question>
</unit>
"""
CONFIG = """<llmgrader>
  <course><course_id>wireless</course_id><name>W</name><term>S</term></course>
  <units><unit><id>unit3</id><name>Unit 3:  Fading</name>
    <source>u.xml</source><destination>u.xml</destination></unit></units>
</llmgrader>
"""
ADDRESS = "/c/wireless/api/question/unit3/two-path-resolution"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LLMGRADER_STORAGE_PATH", str(tmp_path / "storage"))
    monkeypatch.setenv("LLMGRADER_SECRET_KEY", "k")
    monkeypatch.delenv("LLMGRADER_PUBLIC_URL", raising=False)
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "u.xml").write_text(UNIT, encoding="utf-8")
    (pkg / "llmgrader_config.xml").write_text(CONFIG, encoding="utf-8")
    (tmp_path / "scratch").mkdir()
    app = create_app(scratch_dir=str(tmp_path / "scratch"), soln_pkg=str(pkg))
    app.config["TESTING"] = True
    return app.test_client()


def test_exactly_the_listed_fields(client):
    response = client.get(ADDRESS)
    question = response.get_json()
    assert set(question) == {"unit", "qtag", "question_html", "parts", "url"}
    assert question["qtag"] == "Two-path resolution"
    assert question["parts"] == [{"label": "a", "points": 4}, {"label": "b", "points": 6}]
    assert question["url"] == "http://localhost/c/wireless/q/unit3/two-path-resolution"
    assert "SENTINEL" not in response.get_data(as_text=True)


def test_figure_addresses_are_absolute(client, monkeypatch):
    html = client.get(ADDRESS).get_json()["question_html"]
    assert 'src="http://localhost/c/wireless/pkg_assets/fig/a.png"' in html
    # Behind the hosting proxy the visitor used https; an http figure on an
    # https page is blocked by the browser.
    proxied = client.get(ADDRESS, headers={"X-Forwarded-Proto": "https"}).get_json()
    assert 'src="https://localhost/c/wireless/pkg_assets/fig/a.png"' in proxied["question_html"]
    assert proxied["url"].startswith("https://localhost/")
    monkeypatch.setenv("LLMGRADER_PUBLIC_URL", "https://portal.example/")
    assert client.get(ADDRESS).get_json()["url"].startswith("https://portal.example/c/")


def test_another_site_can_read_it_and_nothing_else(client):
    origin = {"Origin": "https://sdrangan.github.io"}
    assert client.get(ADDRESS, headers=origin).headers["Access-Control-Allow-Origin"] == "*"
    for path in ("/c/wireless/", "/c/wireless/units", "/c/wireless/unit/Unit 3:  Fading",
                 "/c/wireless/q/unit3/two-path-resolution", "/api/models", "/api/auth/session"):
        assert "Access-Control-Allow-Origin" not in client.get(path, headers=origin).headers


def test_a_cached_response_carries_no_session(client):
    response = client.get(ADDRESS)
    assert "public" in response.headers["Cache-Control"]
    assert "Set-Cookie" not in response.headers
    assert "Cookie" not in response.headers.get("Vary", "")
    assert "Set-Cookie" in client.get("/c/wireless/units").headers      # the check can fail


def test_an_unknown_question_says_so(client):
    response = client.get("/c/wireless/api/question/unit3/nope")
    assert response.status_code == 404
    assert "nope" in response.get_json()["error"]
    assert response.headers["Access-Control-Allow-Origin"] == "*"   # so the page can show it
    assert "Cache-Control" not in response.headers                  # it may be uploaded next
    assert client.get("/c/other/api/question/unit3/two-path-resolution").status_code == 404
