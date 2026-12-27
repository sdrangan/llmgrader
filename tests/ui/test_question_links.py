"""Links that open one question, and two tabs open on one course.

``plans/html_materials.md``, section 7.  The two-tab tests guard students'
work: a tab that saves the copy it loaded erases what was typed in another.
"""

import re

import pytest
from playwright.sync_api import expect

from pages.grader_page import GraderPage

COURSE2 = "/c/course2"
WAIT = 8_000


def open_grader(page, url: str) -> GraderPage:
    page.goto(url)
    gp = GraderPage(page)
    gp.wait_for_grade_view()
    gp.wait_for_questions_loaded()
    return gp


@pytest.mark.parametrize("viewport", [{"width": 1280, "height": 800}, {"width": 390, "height": 844}],
                         ids=["desktop", "phone"])
def test_a_link_opens_its_question(page, live_server, viewport):
    page.set_viewport_size(viewport)
    gp = open_grader(page, f"{live_server}{COURSE2}/q/unit2/s2")
    expect(gp.question_select).to_have_value("s2", timeout=WAIT)
    assert "10 divided by 2" in page.locator("#question-text").text_content()
    expect(page.locator("#link-notice")).to_be_hidden()


def test_the_address_follows_and_survives_a_refresh(page, live_server):
    gp = open_grader(page, f"{live_server}{COURSE2}/")
    assert page.url.endswith(f"{COURSE2}/")         # the course's own address is left alone
    gp.question_select.select_option("s2")
    expect(page).to_have_url(re.compile(r"/c/course2/q/unit2/s2$"), timeout=WAIT)
    page.reload()
    gp.wait_for_questions_loaded()
    expect(gp.question_select).to_have_value("s2", timeout=WAIT)


def test_a_link_that_matches_nothing_says_so(page, live_server):
    open_grader(page, f"{live_server}{COURSE2}/q/unit2/no-such")
    notice = page.locator("#link-notice")
    expect(notice).to_contain_text("no-such", timeout=WAIT)
    assert page.url.endswith(f"{COURSE2}/")
    page.click("#link-notice-close")
    expect(notice).to_be_hidden()


def test_sign_in_returns_to_the_question(page, live_server):
    open_grader(page, f"{live_server}{COURSE2}/q/unit2/s2")
    href = page.evaluate("""() => {
        const link = document.getElementById('sign-in-link');
        document.addEventListener('click', e => e.preventDefault());
        link.click();
        return link.getAttribute('href');
    }""")
    assert href == "/auth/login?next=%2Fc%2Fcourse2%2Fq%2Funit2%2Fs2"


def test_an_older_tab_keeps_a_newer_tabs_answer(context, live_server):
    old = open_grader(context.new_page(), f"{live_server}{COURSE2}/q/unit2/s1")
    new = open_grader(context.new_page(), f"{live_server}{COURSE2}/q/unit2/s2")
    new.student_solution.fill("typed in the new tab")
    old.student_solution.fill("typed in the old tab")

    fresh = open_grader(context.new_page(), f"{live_server}{COURSE2}/q/unit2/s2")
    expect(fresh.student_solution).to_have_value("typed in the new tab", timeout=WAIT)
    fresh.question_select.select_option("s1")
    expect(fresh.student_solution).to_have_value("typed in the old tab", timeout=WAIT)


def test_an_edit_does_not_depend_on_the_other_tabs_event(page, live_server):
    """The browser delivers its storage event late or, to a frozen tab, never.
    Writing from the page itself fires none, so this is that case."""
    gp = open_grader(page, f"{live_server}{COURSE2}/q/unit2/s1")
    gp.student_solution.fill("first")
    page.evaluate("""() => {
        const key = 'llmgrader_session:course2';
        const state = JSON.parse(localStorage.getItem(key));
        state['Second Unit'].s2 = {student_solution: 'saved elsewhere'};
        localStorage.setItem(key, JSON.stringify(state));
    }""")
    gp.student_solution.fill("typed here")
    saved = page.evaluate(
        "JSON.parse(localStorage.getItem('llmgrader_session:course2'))['Second Unit']")
    assert saved["s1"]["student_solution"] == "typed here"
    assert saved["s2"]["student_solution"] == "saved elsewhere"


def test_the_same_question_in_two_tabs_shows_the_last_edit(context, live_server):
    first = open_grader(context.new_page(), f"{live_server}{COURSE2}/q/unit2/s1")
    second = open_grader(context.new_page(), f"{live_server}{COURSE2}/q/unit2/s1")
    second.student_solution.fill("Paris")
    expect(first.student_solution).to_have_value("Paris", timeout=WAIT)


def test_work_that_could_not_be_saved_is_not_thrown_away(page, live_server):
    gp = open_grader(page, f"{live_server}{COURSE2}/q/unit2/s1")
    page.evaluate("""() => {
        Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); };
    }""")
    gp.student_solution.fill("too big to save")
    gp.question_select.select_option("s2")
    gp.question_select.select_option("s1")
    expect(gp.student_solution).to_have_value("too big to save", timeout=WAIT)
