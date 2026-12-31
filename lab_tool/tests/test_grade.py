"""`grade` and `submit`, against a small stand-in for the portal."""
import io
import re
import subprocess
import zipfile

import pytest

from conftest import KEY, PNG, TOKEN, FakePortal, git, lab, project, push, typed
from llmgrader_lab import answers, feedback, portal, repo
from llmgrader_lab.cli import main

AT = "units/one"
RUN = ["grade", AT, "--yes"]


@pytest.fixture
def typed_unit(loose, capsys):
    """One question with a typed answer, and one that is not answered."""
    d = loose.start(AT, {"Derivative": typed(), "Second": typed()})
    (d / "derivative.md").write_text("\nIt is $y^2$.\n", encoding="utf-8")
    capsys.readouterr()
    return d


@pytest.fixture
def linked(world, capsys):
    """A lab that the portal reads from GitHub."""
    d = world.start("labs/kde", {"KDE lab": lab({"id": "kde", "files": [{"id": "code", "path": "lab.py"}]})}, {"lab.py": "x = 1"})
    push(d)
    capsys.readouterr()
    return d


def stop_at_once(monkeypatch):
    def stop(self):
        raise KeyboardInterrupt
    monkeypatch.setattr(feedback.Live, "tick", stop)


def sentinels(root):
    return [p for p in root.rglob("*") if p.is_file() and b"_SENTINEL" in p.read_bytes()]


# --------------------------------------------------------------- typed answers

def test_a_typed_answer(typed_unit, fake, loose, capsys):
    assert main(RUN) == 0
    out = capsys.readouterr().out
    (fields, files), = fake.started
    assert files is None and fields == {
        "unit": "Unit 1", "qtag": "Derivative", "part_label": "all", "model": "g-small", "provider": "openai",
        "student_solution": "It is $y^2$.", "api_key": KEY, "timeout": 120}
    assert "8 of 10 points" in out and "Label the axes." in out and "Not answered yet: Second" in out
    assert "Thinking" in out and "\x1b" not in out
    page = (typed_unit / "grades/feedback.html").read_text(encoding="utf-8")
    assert "8 of 10 points" in page and "Your answer, as it was graded" in page and "It is $y^2$." in page
    assert sentinels(loose.root) == [] and "KEY_SENTINEL" not in out, "the key is only in the request"


def test_images_are_sent_with_the_text(typed_unit, fake, capsys):
    (typed_unit / "a plot.png").write_bytes(PNG)
    (typed_unit / "derivative.md").write_text("See ![p](<a plot.png>) and `![no](code.png)`")
    assert main(RUN) == 0
    assert fake.started[0][0]["solution_images"] == ["data:image/png;base64,iVBORw0KGgo="]
    (typed_unit / "a plot.png").write_bytes(PNG + b"new")
    assert main(RUN) == 0 and len(fake.started) == 2, "the image is part of the answer"


@pytest.mark.parametrize("text, says", [
    ("![p](gone.png)", "gone.png"), ("![p](https://a.b/c.png)", "https://a.b/c.png"), ("![p](../x.png)", "../x.png"),
    ("![p](notes.txt)", "notes.txt"), ("![a](p.png)" * 1 + "".join(f"![a](p{n}.png)" for n in range(5)), "links 6 images"),
    ("![p](big.png)", "big.png")])
def test_an_image_that_cannot_be_sent_costs_nothing(typed_unit, fake, capsys, text, says):
    for name in ("p", *(f"p{n}" for n in range(5))):
        (typed_unit / f"{name}.png").write_bytes(PNG + name.encode())
    (typed_unit / "notes.txt").write_text("x")
    (typed_unit / "big.png").write_bytes(PNG + b"x" * 3_600_000)
    (typed_unit / "derivative.md").write_text(text)
    assert main(RUN) == 1
    assert says in capsys.readouterr().out and fake.started == []


def test_what_the_file_says_about_the_model(typed_unit, fake):
    xml = typed_unit / "responses.xml"
    xml.write_text(xml.read_text().replace("derivative.md</response_file>",
                                           "derivative.md</response_file><model>complex</model><timeout>400</timeout>"))
    assert main(RUN) == 0 == main([*RUN, "--model", "simple", "--timeout", "50"])
    assert [(f["model"], f["timeout"]) for f, _ in fake.started] == [("g-big", 400), ("g-small", 50)]
    assert main([*RUN, "--timeout", "9999"]) == 2


def test_nothing_is_paid_for_twice(typed_unit, fake, capsys):
    assert main(RUN) == 0 and main(RUN) == 0
    assert len(fake.started) == 1 and "not graded again" in capsys.readouterr().out
    assert main([*RUN, "--model", "g-small"]) == 0
    assert len(fake.started) == 1
    assert main([*RUN, "--model", "complex"]) == 0
    assert fake.started[-1][0]["model"] == "g-big"
    assert main([*RUN, "--regrade"]) == 0
    assert len(fake.started) == 3
    (typed_unit / "derivative.md").write_text("Another answer")
    assert main(["check", AT]) == 0
    assert "8 of 10 points, and your answer changed since" in capsys.readouterr().out
    assert main(RUN) == 0
    assert len(fake.started) == 4


def test_a_question_that_is_named_has_to_be_ready(typed_unit, fake, capsys):
    assert main(["grade", AT, "second", "--yes"]) == 1
    assert "second.md is empty" in capsys.readouterr().out and fake.started == []
    assert main(["grade", AT, "second", "derivative", "--yes"]) == 1 and len(fake.started) == 1


def test_it_asks_first(typed_unit, fake, capsys, monkeypatch):
    assert main(["grade", AT]) == 2, "nobody is there to ask"
    assert "--yes" in capsys.readouterr().err
    monkeypatch.setattr("sys.stdin", type("In", (io.StringIO,), {"isatty": lambda self: True})("\n"))
    assert main(["grade", AT]) == 1
    assert "1 paid grade." in capsys.readouterr().out
    assert main(["grade", AT, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "G Small" in out and "OPENAI_API_KEY" in out and "127.0.0.1" in out
    assert fake.started == [] and not (typed_unit / "grades/grades.json").exists()


# -------------------------------------------------- stopped runs and bad answers

def test_a_stopped_run_is_picked_up(typed_unit, fake, capsys, monkeypatch):
    with monkeypatch.context() as m:
        stop_at_once(m)
        assert main(RUN) == 130
    assert "not paid for again" in capsys.readouterr().out
    assert main(RUN) == 0
    assert len(fake.started) == 1 and "8 of 10 points" in capsys.readouterr().out
    assert main(RUN) == 0 and len(fake.started) == 1


def test_a_stopped_run_of_older_work_is_left(typed_unit, fake, capsys, monkeypatch):
    with monkeypatch.context() as m:
        stop_at_once(m)
        main(RUN)
    (typed_unit / "derivative.md").write_text("Better")
    fake.next = [fake.done(9)]
    assert main(RUN) == 0
    assert len(fake.started) == 2 and "9 of 10 points" in capsys.readouterr().out


def test_a_job_that_the_portal_forgot_is_graded_again(typed_unit, fake, monkeypatch):
    with monkeypatch.context() as m:
        stop_at_once(m)
        main(RUN)
    fake.replies.clear()
    assert main(["grade", AT]) == 2, "it is a new paid grade, so it asks"
    assert main(RUN) == 0 and len(fake.started) == 2


def test_a_lost_answer_does_not_start_a_second_job(typed_unit, fake):
    fake.drop = 1
    assert main(RUN) == 0
    assert len(fake.started) == 1


@pytest.mark.parametrize("end, says", [
    ({"status": "incomplete", "file_problems": ["lab.py was not found"]}, "lab.py was not found"),
    ({"status": "timed_out"}, "--timeout 240"),
    ({"status": "error", "error": "It broke"}, "It broke"),
    ({"status": "done", "result": "error", "full_explanation": f"Incorrect API key: {KEY}"}, "It was your OPENAI_API_KEY. To save another"),
    ({"status": "done", "full_explanation": portal.NO_KEY, "feedback": "A key is needed"}, "To save yours: llmgrader_work set_key"),
])
def test_what_is_not_a_grade_is_not_saved_as_one(typed_unit, fake, capsys, end, says):
    fake.next = [end]
    assert main(RUN) == 1
    out = capsys.readouterr().out
    assert says in " ".join(out.split()) and "KEY_SENTINEL" not in out
    assert "KEY_SENTINEL" not in (typed_unit / "grades/grades.json").read_text()
    assert main(["submit", AT]) == 2 and "No zip was made" in capsys.readouterr().err
    fake.next = [fake.done()]
    assert main(RUN) == 0 and len(fake.started) == 2


def test_a_refusal_by_the_portal(typed_unit, fake, capsys):
    fake.start_answer = (403, {"error": "This question is closed."})
    assert main(RUN) == 1
    assert "is closed" in capsys.readouterr().out


def test_saved_grades_that_cannot_be_read(typed_unit, fake, capsys):
    (typed_unit / "grades/grades.json").write_text("{")
    assert main(RUN) == 2
    assert "cannot be read" in capsys.readouterr().err and fake.started == []


def test_no_key(typed_unit, fake, capsys, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    assert main(["grade", AT, "--dry-run"]) == 0
    assert "OPENAI_API_KEY is not set" in capsys.readouterr().out
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant")
    assert main(["grade", AT, "--yes"]) == 0
    assert (fake.started[0][0]["model"], fake.started[0][0]["api_key"]) == ("c-small", "sk-ant")
    # A model of the other provider never gets this key.
    assert main(["grade", AT, "--yes", "--model", "g-big"]) == 0
    assert fake.started[1][0]["api_key"] == ""


def test_the_courses_own_model(typed_unit, fake):
    fake.items["Derivative"].update(preferred_model_resolved="c-big")
    assert main(["grade", AT, "--yes"]) == 0
    fake.items["Derivative"].update(preferred_tier="complex")
    assert main(["grade", AT, "--yes", "--regrade"]) == 0
    assert [f["model"] for f, _ in fake.started] == ["c-big", "g-big"]
    assert main(["grade", AT, "--yes", "--model", "nope"]) == 2


# ----------------------------------------------------------------- the address

@pytest.mark.parametrize("url", ["http://portal.example", "ftp://x", "", "https://me:pw@portal.example", "https://[x"])
def test_an_address_that_gets_no_key(url):
    with pytest.raises(portal.PortalError):
        portal.address(url, "alpha")


def test_an_address():
    a = portal.address("https://p.example/x/", "alpha")
    assert (a.course_url, a.origin, a.host) == ("https://p.example/x/c/alpha", "https://p.example", "p.example")


def test_a_redirect_is_not_followed(typed_unit, fake):
    other = FakePortal()
    fake.redirect = other.url
    assert main(RUN) == 2
    assert other.asked == [] and other.started == []
    other.server.shutdown()


# ------------------------------------------------------------------------ labs

def test_a_lab_is_graded_from_its_link(linked, fake, capsys):
    assert main(["grade", "labs/kde", "--yes"]) == 0
    (fields, files), = fake.started
    assert files is None and (fields["source"], fields["student_solution"]) == (
        "github", "https://github.com/stu/works/tree/main/labs/kde")
    status = subprocess.run(["git", "status", "--porcelain"], cwd=linked, capture_output=True, text=True).stdout
    assert status in ("", "?? .agents/\n?? .claude/\n"), "nothing that the tool writes is left for Git"
    (linked / "lab.py").write_text("y = 2\n")
    assert main(["grade", "labs/kde", "--yes"]) == 1, "it is not committed"
    assert "Nothing was graded" in capsys.readouterr().out and len(fake.started) == 1
    push(linked)
    assert main(["grade", "labs/kde", "--yes"]) == 0 and len(fake.started) == 2


@pytest.fixture
def two(loose, capsys):
    """A lab of two questions in one folder, which is uploaded."""
    d = loose.start("labs/two", {q: lab({"id": i, "files": [{"id": i, "path": f"{i}.py"}]}, sources=("folder",))
                                 for q, i in (("Points", "a"), ("Width (2)", "b"))}, {"a.py": b"a = 1\r\n", "b.py": b"b = 1\n"})
    (d / "private.txt").write_text("not asked for")
    capsys.readouterr()
    return d


def test_an_upload_sends_only_what_is_asked_for(two, fake):
    assert main(["grade", "labs/two", "--yes"]) == 0
    assert [(f["qtag"], f["source"], f["student_solution"], files) for f, files in fake.started] == [
        ("Points", "folder", "", {"a.py": b"a = 1\r\n"}), ("Width (2)", "folder", "", {"b.py": b"b = 1\n"})]
    (two / "b.py").write_text("b = 2\n")
    assert main(["grade", "labs/two", "--yes"]) == 0
    assert [f["qtag"] for f, _ in fake.started] == ["Points", "Width (2)", "Width (2)"]


def test_a_part_of_one_question(loose, fake, capsys):
    d = loose.start("labs/one", {"One": lab({"id": "one", "labels": ["1", "2"], "files": [
        {"id": "a", "path": "a.py", "parts": ["1"]}, {"id": "b", "path": "b.py", "parts": ["2"]}]}, sources=("folder",))},
        {"a.py": "a = 1"})
    assert main(["grade", "labs/one", "--yes"]) == 1
    assert main(["grade", "labs/one", "--part", "1", "--yes"]) == 0
    fields, files = fake.started[0]
    assert fields["part_label"] == "1" and list(files) == ["a.py"]
    capsys.readouterr()
    assert main(["copy_grades", "labs/one"]) == 0 == main(["submit", "labs/one"])
    assert "(from its parts)" in capsys.readouterr().out and list(fake.submitted[0]["One"]) == ["1"]
    assert d.is_dir()


def test_a_private_repository(world, fake, capsys, monkeypatch):
    d = world.start("labs/kde", {"KDE lab": lab({"id": "kde", "files": [{"id": "code", "path": "lab.py"}]},
                                                sources=("private-github",))}, {"lab.py": "x = 1"})
    push(d)
    monkeypatch.setattr(repo, "is_public", lambda url: False)
    run = ["grade", "labs/kde", "--yes"]
    assert main(run) == 2
    assert answers.GITHUB_TOKEN in capsys.readouterr().err and fake.started == []
    monkeypatch.setenv(answers.GITHUB_TOKEN, TOKEN)
    fake.next = [fake.done(feedback=f"I saw {TOKEN}")]
    assert main(run) == 0
    fields, _ = fake.started[0]
    assert fields["source"] == "private-github" and fields["github_token"] == {"repository": "stu/works", "token": TOKEN}
    assert "SENTINEL" not in capsys.readouterr().out and sentinels(world.root) == []


# -------------------------------------------------------------------- projects

LINK = "https://github.com/stu/works"


@pytest.fixture
def proposal(world, capsys):
    d = world.start("proj", {"Proposal": project()}, Proposal=("link", LINK))
    push(world.work)
    capsys.readouterr()
    return d


def test_a_project_sends_its_link(proposal, world, fake, capsys):
    (world.work / "huge.bin").write_text("not in Git")
    run = ["grade", "proj", "--yes"]
    assert main(run) == 0
    out = capsys.readouterr().out
    (fields, files), = fake.started
    assert files is None and "source" not in fields and "github_token" not in fields
    assert (fields["student_solution"], fields["model"], fields["timeout"]) == (LINK, "g-big", 300)
    assert "huge.bin" in out and "you pushed 0 min ago" in out
    assert main(run) == 0 and len(fake.started) == 1
    (world.work / "more.md").write_text("x")
    push(world.work)
    assert main(run) == 0 and len(fake.started) == 2, "the repository changed"


def test_a_project_with_a_message(world, fake):
    d = world.start("proj", {"Proposal": project()}, Proposal=("response_file", "proposal.md"))
    (d / "proposal.md").write_text(f"See docs/ in {LINK}.\n")
    push(world.work)
    assert main(["grade", "proj", "--yes"]) == 0
    assert fake.started[0][0]["student_solution"] == f"See docs/ in {LINK}."


def test_a_project_has_to_be_on_github(proposal, world, fake, capsys, monkeypatch):
    run = ["grade", "proj", "--yes"]
    (proposal / "responses.xml").write_text((proposal / "responses.xml").read_text() + "\n")
    assert main(run) == 1 and "Not committed: proj/responses.xml" in capsys.readouterr().out
    git(world.work, "commit", "-am", "x")
    assert main(run) == 1 and "git push" in capsys.readouterr().out
    git(world.work, "push")
    monkeypatch.setattr(repo, "is_public", lambda url: False)
    assert main(run) == 1 and "has to be public" in capsys.readouterr().out
    assert fake.started == []


def test_a_project_with_no_link_yet(world, fake, capsys):
    world.start("proj", {"Proposal": project()})
    assert main(["grade", "proj", "--yes"]) == 1 and main(["check", "proj"]) == 0
    assert "there is no link yet" in capsys.readouterr().out


def test_claude_cannot_read_a_project_yet(proposal, capsys, monkeypatch):
    run = ["grade", "proj", "--dry-run"]
    assert main([*run, "--model", "c-big"]) == 2
    assert "g-small, g-big" in capsys.readouterr().err
    monkeypatch.delenv("OPENAI_API_KEY")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant")
    assert main(run) == 0
    assert "G Big, with no key of yours: OPENAI_API_KEY is not set" in capsys.readouterr().out


# ---------------------------------------------------------------------- submit

def test_the_zip(two, fake, capsys):
    assert main(["grade", "labs/two", "points", "--yes"]) == 0 == main(["copy_grades", "labs/two"])
    assert main(["submit", "labs/two"]) == 0
    out = capsys.readouterr().out
    assert "Width (2): 0 of 10, not graded, so it counts as 0" in out and "Nothing is handed in yet" in out
    (two / "a.py").write_text("a = 3\n")          # after the grade: the zip has what was graded
    assert main(["grade", "labs/two", "2", "--yes"]) == 0 == main(["copy_grades", "labs/two", "2"])
    assert main(["submit", "labs/two"]) == 0
    assert "Points: 8 of 10. Your answer changed since" in capsys.readouterr().out
    z = zipfile.ZipFile(two / "grades_final/submission.zip")
    assert z.namelist() == ["results.json", "results.txt", "signature.txt", "files/Points/a.py", "files/Width (2)/b.py"]
    assert z.read("files/Points/a.py") == b"a = 1\r\n" and z.read("signature.txt") == b"SIGNED"
    grade = fake.submitted[-1]["Points"]["all"]
    assert grade["signed"] == {"signature": "S"} and set(grade) == {
        "result", "points", "max_points", "feedback", "full_explanation", "signed"}
    assert len(fake.started) == 2, "it is free"


def test_the_zip_has_the_images_and_no_optional_question(typed_unit, fake, capsys):
    fake.items["Extra"] = typed(required=False)
    main(["start", f"../course/{AT}"])
    (typed_unit / "extra.md").write_text("more")
    (typed_unit / "p.png").write_bytes(PNG)
    (typed_unit / "derivative.md").write_text("![p](p.png)")
    assert main(RUN) == 0 == main(["copy_grades", AT]) == main(["submit", AT])
    assert list(fake.submitted[0]) == ["Derivative"] and "Extra" not in capsys.readouterr().out.split("Unit 1")[-1]
    z = zipfile.ZipFile(typed_unit / "grades_final/submission.zip")
    assert z.namelist()[3:] == ["images/Derivative/0.png"] and z.read("images/Derivative/0.png") == PNG


def test_no_zip_when_the_portal_refuses_the_grades(typed_unit, fake, capsys):
    assert main(RUN) == 0 == main(["copy_grades", AT])
    fake.refusal = "The grade of Derivative was changed after it was made."
    assert main(["submit", AT]) == 2
    assert "No zip was made. The grade of Derivative was changed" in capsys.readouterr().err
    assert not (typed_unit / "grades_final/submission.zip").exists()
    assert main(["submit", AT, "derivative"]) == 2


# -------------------------------------------------------------- what is shown

class Screen(io.StringIO):
    tty = False

    def isatty(self):
        return self.tty


def test_it_never_looks_hung():
    now = [0.0]
    out = Screen()
    live = feedback.Live("Points", out, lambda: now[0])
    for _ in range(25):
        live.update({"status": "running"})
        now[0] += 1
    live.update({"status": "running", "progress": {"stage": "rubric", "item": 3, "items": 8}})
    lines = out.getvalue().splitlines()
    assert lines == ["  0:00  Grading", "  0:10  Grading", "  0:20  Grading", "  0:25  Checking rubric item 3 of 8"]
    out = Screen()
    out.tty = True
    live = feedback.Live("Points", out, lambda: now[0])
    live.update({"status": "queued"})
    now[0] += 65
    live.tick()
    live.close()
    assert "Waiting to start" in out.getvalue() and "1:05" in out.getvalue() and out.getvalue().endswith("\r\x1b[K")


def test_thinking_is_shown_once_and_cannot_move_the_cursor():
    out = Screen()
    live = feedback.Live("Points", out)
    live.update({"status": "running", "thinking": "First. Sec"})
    live.update({"status": "running", "thinking": "First. Second\x1b[2J one. Third"})
    live.finish({"thinking": "First. Second\x1b[2J one. Third"})
    said = [line for line in out.getvalue().splitlines() if "|" in line]
    assert said == ["  | First.", "  | Second[2J one.", "  | Third"]


def test_the_score_tables_are_tables_on_the_page():
    got = feedback.markdown("Rubric evaluation:\n| Criteria | Points | Evaluation |\n| --- | --- | --- |\n"
                            r"| The <b> size | 1 / 2 | Has \(\|x\|\), `a\|b` and c\|d |" "\n| Short | 0 / 1 |\n\nAfter")
    assert got.count("<table>") == 1 and "<th>Criteria</th><th>Points</th><th>Evaluation</th>" in got
    assert "<td>The &lt;b&gt; size</td><td>1 / 2</td>" in got and r"\(|x|\), <code>a|b</code> and c|d" in got
    assert "<tr><td>Short</td><td>0 / 1</td><td></td></tr>\n</table>\n<p>After</p>" in got
    assert "<table>" not in feedback.markdown("a | b\nc | d")


def test_the_page_has_no_html_of_the_model():
    page = feedback.page("A <b>", [{"heading": "Q", "score": "1 of 2", "about": ["x"], "explanation": "", "feedback":
        "**Bold** and `a<b` <img src=x onerror=alert(1)>\n\n- one\n  - two\n- three\n\n```\n<script>\n```\n"
        "[ok](https://a.b/c) [bad](javascript:alert(1)) 2*3*4\n\n3. third"}])
    assert "<strong>Bold</strong>" in page and "<code>a&lt;b</code>" in page and "&lt;img" in page
    assert "<img" not in page and "<script" not in page and 'href="javascript' not in page
    assert '<a href="https://a.b/c"' in page and "2*3*4" in page and '<ol start="3">' in page
    for tag in ("ul", "li", "ol", "p"):
        assert len(re.findall(rf"<{tag}[ >]", page)) == page.count(f"</{tag}>"), tag
    math = feedback.page("A", [{"heading": "Q", "score": "", "about": [], "explanation": "", "feedback": r"So \(a*b*c < d\)."}])
    assert r"\(a*b*c &lt; d\)" in math and math.count("<script") == 1


def test_a_typed_answer_is_shown_as_text():
    page = feedback.page("A", [{"heading": "Q", "score": "", "about": [], "explanation": "", "feedback": "x",
                                "answer": "<script>alert(1)</script>"}])
    assert "&lt;script&gt;alert(1)" in page and "<script" not in page
