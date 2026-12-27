"""llmgrader_fill_questions: static questions and solutions in slide decks.

``plans/html_materials.md``, section 8.  A made-up solutions repo and public
repo sit side by side, as a course's do.  What matters most is what must not
happen: a solution nobody asked for, a rubric, or a lost hand edit.
"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

import pytest

from llmgrader.scripts.llmgrader_fill_questions import main

PNG = b"\x89PNG\r\n\x1a\n"
SECRETS = ("SECRET-RUBRIC", "SECRET-CONDITION", "SECRET-NOTES", "SECRET-COMMENT",
           "SECRET-VARIATION")

UNIT = r"""<unit id="free-space" title="Free space" version="1.0">
  <question qtag="Two-port power" preferred_model="simple">
    <question_text><![CDATA[
      <!-- SECRET-COMMENT: reuse next year -->
      <img src="/pkg_assets/fs_images/two_port.png" alt="A two-port">
      <p>FULL-QUESTION \[ S = \begin{bmatrix} 0.3 & -0.8j \\ -0.8j & 0.3 \end{bmatrix} \]
      for \(a<b\) and \(b>0\).</p>
      <ol type="a"><li>One<li>Two</ol>
    ]]></question_text>
    <solution><![CDATA[
      <p>THE-SOLUTION<!-- SECRET-COMMENT --></p><img src="/pkg_assets/fs_images/_worked.png">
    ]]></solution>
    <grading_notes>SECRET-NOTES</grading_notes>
    <variation_guidance>SECRET-VARIATION</variation_guidance>
    <required>false</required>
    <parts>
      <part><part_label>a</part_label><points>1</points></part>
      <part><part_label>b</part_label><points>2.5</points></part>
    </parts>
    <rubrics><item id="r" point_adjustment="+1"><display_text>SECRET-RUBRIC</display_text>
      <condition>SECRET-CONDITION</condition></item></rubrics>
  </question>
  <question qtag="Graded one">
    <question_text><![CDATA[<p>GRADED-QUESTION</p>]]></question_text>
    <solution><![CDATA[<p>GRADED-SOLUTION</p>]]></solution>
    <required>true</required>
    <parts><part><part_label>all</part_label><points>1</points></part></parts>
  </question>
  <question qtag="Silent one">
    <question_text><![CDATA[<p>SILENT-QUESTION</p>]]></question_text>
    <solution><![CDATA[<p>SILENT-SOLUTION</p>]]></solution>
    <parts><part><part_label>all</part_label><points>1</points></part></parts>
  </question>
</unit>
"""

CONFIG = """<llmgrader>
  <course><course_id>w</course_id><name>W</name><semester>S</semester></course>
  <units><unit><id>free-space</id><name>Unit 1:  Free Space</name>
    <source>units/fs.xml</source><destination>fs.xml</destination></unit></units>
  <assets><asset><source>units/images/</source><destination>fs_images</destination></asset></assets>
</llmgrader>
"""

MCP_CONFIG = """<llmgrader_mcp>
  <roots><root id="pub" path="../course"/></roots>
  <code repo="https://github.com/x/course" branch="main" root="pub"/>
  <materials>
    <kind id="slides" description="Slides"/>
    <items kind="slides" source="mirror" path="units/*"/>
  </materials>
</llmgrader_mcp>
"""

REF = "free-space/two-port-power"
DECK = """<!DOCTYPE html>
<html><head><title>D\u00e9ck</title></head>
<body><div class="reveal"><div class="slides">
<section id="intro" data-kind="concept"><h1>Intro</h1><svg><path d="M0 0"/></svg><p>open
<p>paragraphs   with  odd   spacing</section>

<section id="power-question" data-kind="question">
  <h1>Question: power &amp; ports</h1>
  <div class="question"><div data-question="free-space/two-port-power"></div><div data-question-link="free-space/two-port-power"></div></div>
  <aside class="notes">By hand.</aside></section>

<section id="end"   data-kind='concept'><h1>End</h1></section>
</div></div></body></html>
"""


class Repos:
    def __init__(self, base: Path):
        self.soln, self.site = base / "course-soln", base / "course"
        self.unit = self.soln / "units" / "fs.xml"
        self.deck = self.site / "units" / "free-space" / "index.html"
        self.figures = self.deck.parent / "question-figures"
        for folder in (self.soln / "units" / "images", self.deck.parent):
            folder.mkdir(parents=True)
        self.unit.write_text(UNIT, encoding="utf-8")
        (self.soln / "llmgrader_config.xml").write_text(CONFIG, encoding="utf-8")
        (self.soln / "llmgrader_mcp_config.xml").write_text(MCP_CONFIG, encoding="utf-8")
        for name in ("two_port.png", "_worked.png"):
            (self.soln / "units" / "images" / name).write_bytes(PNG + name.encode())
        self.write(DECK)
        (self.deck.parent / "fig.html").write_text("<p>a figure, not a deck</p>", encoding="utf-8")

    def write(self, text: str) -> None:
        self.deck.write_bytes(text.encode("utf-8"))

    @property
    def text(self) -> str:
        return self.deck.read_bytes().decode("utf-8")

    def edit(self, path: Path, old: str, new: str) -> None:
        text = path.read_bytes().decode("utf-8")
        assert old in text
        path.write_bytes(text.replace(old, new).encode("utf-8"))

    def published(self) -> str:
        """Everything in the public repo, names included."""
        return "\n".join(str(p.relative_to(self.site)) + "\n"
                         + p.read_bytes().decode("utf-8", "replace")
                         for p in sorted(self.site.rglob("*")) if p.is_file())

    def state(self) -> dict:
        return {p: p.read_bytes() for p in self.site.rglob("*") if p.is_file()}


@pytest.fixture()
def repos(tmp_path, monkeypatch):
    made = Repos(tmp_path)
    monkeypatch.chdir(made.soln)
    return made


def outside(text: str) -> str:
    """The deck with every marked block taken out."""
    import re
    return re.sub(r"<!-- llmgrader:(\w+) .*?<!-- /llmgrader:\1 -->", "", text, flags=re.S)


class Text(HTMLParser):
    """What a reader (or KaTeX) sees: entities turned back."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.out = ""
        self.feed(html)
        self.close()

    def handle_data(self, data):
        self.out += data


# ------------------------------------------------------------------- questions

@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_a_question_is_filled_and_nothing_else_changes(repos, newline):
    deck = DECK.replace("\n", newline)
    repos.write(deck)
    assert main([]) == 0
    text = repos.text
    assert "FULL-QUESTION" in text and "a: 1 point, b: 2.5 points" in text
    assert outside(text) == deck
    if newline == "\r\n":
        assert "\n" not in text.replace("\r\n", "")
    assert 'src="question-figures/fs_images-two_port.png"' in text
    assert (repos.figures / "fs_images-two_port.png").read_bytes() == PNG + b"two_port.png"

    before = repos.state()
    assert main([]) == 0
    assert main(["--check"]) == 0
    assert repos.state() == before


def test_git_changing_line_endings_is_not_an_edit(repos):
    main([])
    repos.write(repos.text.replace("\n", "\r\n"))
    before = repos.text
    assert main(["--check"]) == 0
    assert main([]) == 0
    assert repos.text == before


def test_a_plain_run_publishes_no_solution(repos):
    main([])
    published = repos.published()
    assert "SOLUTION" not in published and "worked" not in published


def test_equations_survive(repos):
    main([])
    seen = Text(repos.text).out
    assert r"\begin{bmatrix} 0.3 & -0.8j \\ -0.8j & 0.3 \end{bmatrix}" in seen
    assert r"\(a<b\) and \(b>0\)" in seen


def test_the_slide_version_is_used_when_there_is_one(repos):
    repos.edit(repos.unit, "<required>false</required>",
               "<required>false</required><slide_question><![CDATA[<p>SHORT-Q</p>]]></slide_question>"
               "<slide_solution><![CDATA[<p>SHORT-S</p>]]></slide_solution>")
    assert main(["--solution", REF]) == 0
    text = repos.text
    assert "SHORT-Q" in text and "SHORT-S" in text
    assert "FULL-QUESTION" not in text and "THE-SOLUTION" not in text
    assert not repos.figures.exists()


def test_check_fails_until_refilled(repos, capsys):
    assert main(["--check"]) == 1           # never filled
    assert repos.text == DECK
    main([])
    repos.edit(repos.unit, "FULL-QUESTION", "NEW-QUESTION")
    before = repos.state()
    assert main(["--check"]) == 1
    assert "Out of date" in capsys.readouterr().out
    assert main(["--dry-run"]) == 0
    assert repos.state() == before
    assert main([]) == 0
    assert main(["--check"]) == 0
    assert "NEW-QUESTION" in repos.text and "FULL-QUESTION" not in repos.text


def test_check_compares_figures(repos):
    main([])
    (repos.soln / "units" / "images" / "two_port.png").write_bytes(PNG + b"redrawn")
    assert main(["--check"]) == 1
    assert main([]) == 0
    assert (repos.figures / "fs_images-two_port.png").read_bytes() == PNG + b"redrawn"
    assert main(["--check"]) == 0


def test_a_figure_no_longer_used_is_deleted_and_others_are_not(repos):
    main([])
    mine = repos.figures / "mine.png"
    mine.write_bytes(PNG)
    repos.edit(repos.unit, '<img src="/pkg_assets/fs_images/two_port.png" alt="A two-port">', "")
    assert main([]) == 0
    assert [p.name for p in repos.figures.iterdir()] == ["mine.png"]


# ------------------------------------------------------------------- hand edits

def test_a_hand_edit_is_kept(repos, capsys):
    main([])
    repos.edit(repos.deck, "FULL-QUESTION", "MY-WORDS")
    repos.edit(repos.unit, "FULL-QUESTION", "NEW-QUESTION")
    before = repos.state()
    for arguments in ([], ["--check"], ["--solution", REF]):
        assert main(arguments) == 1
        assert repos.state() == before
    assert "edited by hand" in capsys.readouterr().out
    assert main(["--force"]) == 0
    assert "NEW-QUESTION" in repos.text and "MY-WORDS" not in repos.text


def test_text_with_no_markers_is_kept(repos):
    repos.write(DECK.replace(f'data-question="{REF}"></div>', f'data-question="{REF}">Mine</div>', 1))
    before = repos.text
    assert main([]) == 1
    assert repos.text == before


def test_damaged_markers_stop_the_deck(repos):
    main([])
    repos.edit(repos.deck, "<!-- /llmgrader:question -->", "")
    before = repos.text
    assert main(["--force"]) == 1
    assert repos.text == before


# ------------------------------------------------------------------- solutions

def test_a_solution_is_added_after_its_question(repos, capsys):
    main([])
    filled = repos.text
    assert main(["free-space", "--solution", REF]) == 0
    assert "public on the next push" in capsys.readouterr().out
    text = repos.text
    slide = text[text.index('<section id="power-solution"'):]
    slide = slide[:slide.index("</section>")]
    assert f'data-kind="solution" data-question="{REF}"' in slide
    assert "<h1>Solution: power &amp; ports</h1>" in slide and "THE-SOLUTION" in slide
    assert text.index("power-question") < text.index("power-solution") < text.index('id="end"')
    # Jekyll publishes no name that starts with "_".
    assert "question-figures/fs_images-_worked.png" in slide
    assert not [p for p in repos.site.rglob("*") if p.name.startswith("_")]

    # Naming it again, and a plain run, change nothing; an edit is refreshed.
    assert main(["--solution", REF]) == 0 and main([]) == 0
    assert repos.text == text
    repos.edit(repos.unit, "THE-SOLUTION", "BETTER-SOLUTION")
    assert main([]) == 0
    assert "BETTER-SOLUTION" in repos.text and "THE-SOLUTION" not in repos.text

    assert main(["--remove-solution", REF]) == 0
    assert "git history" in capsys.readouterr().out
    assert repos.text == filled
    assert "worked" not in repos.published()


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_a_solution_goes_inside_a_vertical_stack(repos, newline):
    deck = DECK.replace('<section id="power-question"', '<section><section id="power-question"').replace(
        "By hand.</aside></section>", "By hand.</aside></section></section>").replace("\n", newline)
    repos.write(deck)
    main([])
    filled = repos.text
    assert main(["--solution", REF]) == 0
    assert f"</section>{newline}</section>" not in repos.text
    assert "</section></section>" in repos.text[repos.text.index("power-solution"):]
    assert main(["--remove-solution", REF]) == 0
    assert repos.text == filled


@pytest.mark.parametrize("question, name", [("graded-one", "GRADED"), ("silent-one", "SILENT")])
def test_a_required_questions_solution_is_refused(repos, capsys, question, name):
    repos.write(DECK.replace("two-port-power", question))
    before = repos.state()
    assert main(["--solution", f"free-space/{question}"]) == 1
    assert "required" in capsys.readouterr().err
    assert repos.state() == before
    assert main(["--solution", f"free-space/{question}", "--allow-required"]) == 0
    assert f"{name}-SOLUTION" in repos.text
    # Not refreshed, and reported, by a run that does not say so again.
    repos.edit(repos.unit, f"{name}-SOLUTION", "LATER-SOLUTION")
    assert main([]) == 1
    assert "LATER-SOLUTION" not in repos.published()


def test_a_handwritten_solution_slide_is_kept_and_not_doubled(repos, capsys):
    mine = f'<section id="mine" data-kind="solution" data-question="{REF}"><h1>S</h1></section>\n'
    repos.write(DECK.replace('<section id="end"', mine + '<section id="end"'))
    before = repos.text
    assert main(["--solution", REF]) == 1
    assert "written by hand" in capsys.readouterr().out
    assert main(["--remove-solution", REF]) == 1
    assert repos.text == before
    assert main([]) == 0
    assert mine in repos.text


def test_removing_keeps_notes_written_by_hand(repos):
    main(["--solution", REF])
    end = "<!-- /llmgrader:solution --></div>"
    repos.edit(repos.deck, end, end + "<aside class='notes'>My notes</aside>")
    before = repos.text
    assert main(["--remove-solution", REF]) == 1
    assert repos.text == before
    assert main(["--remove-solution", REF, "--force"]) == 0
    assert "power-solution" not in repos.text


@pytest.mark.parametrize("arguments", [
    ["--solution", "free-space/no-such"], ["--solution", "free-space/silent-one", "--allow-required"],
    ["--remove-solution", REF], ["--solution", REF, "--remove-solution", REF], ["no-such-deck"]])
def test_a_request_that_cannot_be_met_writes_nothing(repos, arguments):
    before = repos.state()
    assert main(arguments) == 1
    assert repos.state() == before


# ------------------------------------------------------- in every mode, and errors

def test_no_mode_publishes_rubrics_notes_or_comments(repos):
    for arguments in ([], ["--check"], ["--dry-run"], ["--solution", REF], ["--force"],
                      ["--solution", REF, "--allow-required", "--force"],
                      ["--remove-solution", REF]):
        assert main(arguments) in (0, 1)
        published = repos.published()
        assert not [s for s in SECRETS if s in published], arguments


def test_an_unknown_reference_is_reported_and_the_rest_filled(repos, capsys):
    repos.write(DECK.replace('<section id="end"',
                             '<section id="later" data-kind="question"><div data-question="free-space/'
                             'not-yet"></div></section>\n<section id="end"'))
    assert main([]) == 1
    out = capsys.readouterr().out
    assert all(word in out for word in ("units/free-space/index.html", "later", "free-space/not-yet"))
    assert "FULL-QUESTION" in repos.text


@pytest.mark.parametrize("html, said", [
    ("<div>open", "never closed"), ("text</section>", "closes nothing"),
    ("<section>x</section>", "<section>"), ("<script>x</script>", "<script>"),
    ('<img src="/pkg_assets/fs_images/none.png">', "does not resolve"),
    ('<img src="/pkg_assets/fs_images/../../fs.xml">', "'..'"),
    ("<img src=/pkg_assets/fs_images/two_port.png>", "outside a quoted")])
def test_html_that_would_break_the_deck_is_refused(repos, capsys, html, said):
    repos.edit(repos.unit, "<required>false</required>",
               f"<required>false</required><slide_question><![CDATA[{html}]]></slide_question>")
    assert main([]) == 1
    assert said in capsys.readouterr().out
    assert repos.text == DECK


def test_outside_the_solutions_repo(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main([]) == 1
    assert "solutions repo" in capsys.readouterr().err


def test_the_public_repo_can_be_elsewhere(repos, tmp_path, capsys):
    moved = tmp_path / "elsewhere"
    repos.site.rename(moved)
    assert main([]) == 1
    assert "--root" in capsys.readouterr().err
    assert main(["--root", f"pub={moved}"]) == 0
    assert "FULL-QUESTION" in (moved / "units/free-space/index.html").read_text(encoding="utf-8")


# ------------------------------------------------------------ the package build

def test_the_build_warns_about_a_stale_slide_and_goes_on(repos, capsys):
    from llmgrader.scripts.create_soln_pkg import main as build
    (repos.site / "units" / "free-space" / "README.md").write_text("# Slides\n", encoding="utf-8")
    config = repos.soln / "llmgrader_mcp_config.xml"
    repos.edit(config, "</materials>", '<item id="free-space" unit="Unit 1: Free Space"/></materials>')
    import sys
    from unittest.mock import patch
    main([])
    repos.edit(repos.unit, "FULL-QUESTION", "NEW-QUESTION")
    capsys.readouterr()
    with patch.object(sys, "argv", ["create_soln_pkg"]):
        assert build() == 0
    out = capsys.readouterr().out
    assert "Warning: slides: units/free-space/index.html" in out
    assert "llmgrader_fill_questions" in out
    main([])
    capsys.readouterr()
    with patch.object(sys, "argv", ["create_soln_pkg"]):
        assert build() == 0
    assert "Warning: slides" not in capsys.readouterr().out
