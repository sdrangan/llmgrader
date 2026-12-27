"""static/js/llmgrader-question.js: a portal question on another site's page.

The page here comes from an address of its own, so the browser applies the
cross-site rules it would apply to a github.io page.
"""

import re
import shutil
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import expect

from llmgrader import app as llmgrader_app

SCRIPT = Path(llmgrader_app.__file__).parent / "static" / "js" / "llmgrader-question.js"
WAIT = 8_000


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture()
def show(page, live_server, tmp_path):
    """Open a course page with this body; returns the Playwright page.

    Served from a real second port, not a Playwright route: Chrome treats a
    routed page as a public site and refuses it anything on this computer.
    """
    shutil.copy(SCRIPT, tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def _show(body: str, *, portal: str | None = f"{live_server}/c/course2", head: str = ""):
        meta = f'<meta name="llmgrader:portal" content="{portal}">' if portal else ""
        (tmp_path / "index.html").write_text(
            f"<!DOCTYPE html><html><head>{meta}{head}"
            f'<script src="llmgrader-question.js" defer></script></head><body>{body}</body></html>',
            encoding="utf-8")
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        return page

    yield _show
    server.shutdown()
    server.server_close()


def test_a_question_from_the_portal(show, live_server):
    page = show('<div id="q" data-question="unit2/s2"></div>')
    expect(page.locator("#q .llmgrader-question-body")).to_contain_text("10 divided by 2", timeout=WAIT)
    expect(page.locator("#q .llmgrader-question-points")).to_have_text("1 point")
    expect(page.locator("#q a")).to_have_attribute("href", f"{live_server}/c/course2/q/unit2/s2")
    expect(page.locator("#q .llmgrader-question-qr svg")).to_be_visible()


def test_the_link_can_be_placed_elsewhere(show, live_server):
    page = show('<div id="q" data-question="unit2/s2"></div><div id="other" data-question="unit2/s1"></div>'
                '<div id="link" data-question-link="unit2/s2"></div>')
    expect(page.locator("#q .llmgrader-question-points")).to_have_text("1 point", timeout=WAIT)
    expect(page.locator("#q a, #q svg")).to_have_count(0)
    expect(page.locator("#link a")).to_have_attribute("href", f"{live_server}/c/course2/q/unit2/s2")
    expect(page.locator("#link svg")).to_be_visible()
    expect(page.locator("#other a")).to_have_count(1)       # its link was not placed elsewhere


def test_a_slide_and_written_content_are_left_alone(show):
    page = show('<section id="s" data-question="unit2/s1"></section>'
                '<div id="full" data-question="unit2/s1">My own words</div>'
                '<div id="q" data-question="unit2/s1"></div>')
    expect(page.locator("#q .llmgrader-question-body")).to_contain_text("France", timeout=WAIT)
    assert page.locator("#s").inner_html() == ""
    assert page.locator("#full").inner_html() == "My own words"


@pytest.mark.parametrize("answer", ["down", "never", "broken"])
def test_the_link_does_not_need_the_portal(show, page, live_server, answer):
    def portal(route):
        if answer == "down":
            route.abort()
        elif answer == "broken":
            route.fulfill(status=502, content_type="text/html", body="<h1>Bad gateway</h1>")
        # "never": leave the request open
    page.route("**/api/question/**", portal)
    show('<div id="q" data-question="unit2/s2"></div>')
    expect(page.locator("#q a")).to_have_attribute("href", re.compile("/c/course2/q/unit2/s2$"), timeout=WAIT)
    expect(page.locator("#q .llmgrader-question-qr svg")).to_be_visible()
    expect(page.locator("#q .llmgrader-question-problem")).to_have_count(0)


def test_mistakes_are_shown_on_the_page(show):
    page = show('<div id="a" data-question="unit2/no-such"></div><div id="b" data-question="s2"></div>')
    expect(page.locator("#a .llmgrader-question-problem")).to_contain_text("no-such", timeout=WAIT)
    expect(page.locator("#b .llmgrader-question-problem")).to_contain_text("multipath/two-path-resolution")


def test_a_page_without_the_portals_address_says_so(show):
    page = show('<div id="q" data-question="unit2/s2"></div>', portal=None)
    expect(page.locator("#q .llmgrader-question-problem")).to_contain_text("llmgrader:portal", timeout=WAIT)


KATEX = "<script>window.done = []; window.renderMathInElement = e => done.push(e.textContent)</script>"


def test_equations_are_typeset_after_the_question_arrives(show):
    page = show('<div id="q" data-question="unit2/s2"></div>', head=KATEX)
    page.wait_for_function("done.length === 1 && done[0].includes('10 divided by 2')", timeout=WAIT)


def test_a_page_can_typeset_for_itself(show):
    own = ("<script>document.addEventListener('llmgrader:question', e => {"
           "e.preventDefault(); window.got = e.detail.qtag; })</script>")
    page = show('<div id="q" data-question="unit2/s2"></div>', head=KATEX + own)
    page.wait_for_function("window.got === 's2'", timeout=WAIT)
    assert page.evaluate("done.length") == 0


FILLED = """<div id="q" data-question="unit2/s2"><!-- llmgrader:question unit2/s2 0 (x) -->
<div class="llmgrader-question-body"><p>Written here</p></div>
<div class="llmgrader-question-points">3 points</div><!-- /llmgrader:question --></div>"""


def test_a_filled_question_is_kept_and_gets_its_link(show, page, live_server):
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/api/question/" in r.url else None)
    show(FILLED)
    expect(page.locator("#q a")).to_have_attribute("href", f"{live_server}/c/course2/q/unit2/s2", timeout=WAIT)
    expect(page.locator("#q .llmgrader-question-qr svg")).to_be_visible()
    expect(page.locator("#q .llmgrader-question-body")).to_have_text("Written here")
    expect(page.locator("#q .llmgrader-question-points")).to_have_text("3 points")
    page.wait_for_load_state("networkidle")
    assert asked == []


def test_a_filled_question_with_its_link_elsewhere(show):
    page = show(FILLED + '<div id="link" data-question-link="unit2/s2"></div>')
    expect(page.locator("#link svg")).to_be_visible(timeout=WAIT)
    expect(page.locator("#q a, #q svg")).to_have_count(0)


def test_a_filled_question_survives_a_missing_address(show):
    page = show(FILLED + '<div id="other" data-question="unit2/s1"></div>', portal=None)
    expect(page.locator("#other .llmgrader-question-problem")).to_be_visible(timeout=WAIT)
    expect(page.locator("#q")).to_contain_text("Written here")
