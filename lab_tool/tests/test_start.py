"""`start`, and which folder and question a command is about."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from conftest import lab, project, typed
from llmgrader_lab import repo, skill, vscode
from llmgrader_lab.cli import main

UNIT = {"Derivative": typed(question_text='<p>Find \\(x\\). <img src="/c/alpha/pkg_assets/a.png"></p>'),
        "KDE lab": lab({"id": "kde-lab", "files": [{"id": "code", "path": "lab.py"}]}, sources=("folder",)),
        "Proposal": project(required=False)}
AT = "units/one/problems"


def test_the_folder_that_is_made(loose, fake, capsys):
    d = loose.start(AT, UNIT, {"lab.py": "# TODO", "RUBRIC.md": "v1", "__pycache__/x.pyc": "x",
                                "agent_guidelines.md": "Show the TODO first"})
    assert d == loose.work / AT and (d / "derivative.md").read_bytes() == b"" and (d / "lab.py").read_text() == "# TODO"
    assert not (d / "__pycache__").exists()
    assert not (d / "agent_guidelines.md").exists() and "agent_guidelines" not in capsys.readouterr().out
    assert (d / "responses.xml").read_bytes() == (loose.course / AT / "responses.xml").read_bytes()
    assert (d / ".gitignore").read_text().split() == ["questions.html"] and (d / "grades/.gitignore").read_text() == "*\n"
    page = (d / "questions.html").read_text(encoding="utf-8")
    assert f'src="{fake.url}/c/alpha/pkg_assets/a.png"' in page and "Your answer goes in derivative.md" in page
    assert f'href="{fake.url}/c/alpha/q/one/0"' in page and "Proposal (optional)" in page and page.count("<script") == 1
    assert (loose.work / ".claude/skills/llmgrader-work/SKILL.md").is_file()
    assert "KEY" not in str(fake.asked), "no key is sent to read the questions"


def test_a_rerun_never_changes_the_students_work(loose, fake, capsys):
    d = loose.start(AT, UNIT, {"lab.py": "# TODO", "RUBRIC.md": "v1"})
    mine = (d / "responses.xml").read_bytes().replace(b"derivative.md", b"calc.md").replace(b"</responses>", b"<!-- x --></responses>")
    (d / "responses.xml").write_bytes(mine)
    (d / "lab.py").write_text("my work")
    (d / "calc.md").write_text("y")
    loose.start(AT, {**UNIT, "New one": typed()}, {"RUBRIC.md": "v2"})
    assert (d / "lab.py").read_text() == "my work" and (d / "calc.md").read_text() == "y" and (d / "RUBRIC.md").read_text() == "v2"
    now = (d / "responses.xml").read_text()
    assert "calc.md" in now and "<!-- x -->" in now and "new-one.md" in now and (d / "new-one.md").exists()
    assert "with 1 question added: New one" in capsys.readouterr().out


def test_a_question_that_an_old_copy_of_the_course_does_not_have(loose, fake):
    at = loose.publish(AT, {"Old": typed()})
    fake.items = {"Old": typed(), "Rubric": typed(), "\u03c3": typed(), **UNIT}
    assert main(["start", f"../course/{AT}"]) == 0
    text = (at / "responses.xml").read_text(encoding="utf-8")
    assert "<response_file>question-2.md<" in text and "<response_file>question-3.md<" in text
    assert "<folder>.</folder>" in text and "<link></link>" in text


def test_no_network(loose, fake, capsys):
    at = loose.publish(AT, UNIT, {"lab.py": "x"})
    for f in (loose.course / AT / "responses.xml",):
        f.write_text(f.read_text().replace(fake.url, "http://127.0.0.1:9"))
    assert main(["start", f"../course/{AT}"]) == 0
    assert (at / "derivative.md").exists() and not (at / "questions.html").exists()
    assert "could not be made. Run this again later" in capsys.readouterr().out
    # Afterwards, check works from the copy of the last time.
    loose.start(AT, UNIT)
    fake.server.shutdown()
    fake.server.server_close()
    capsys.readouterr()
    assert main(["check", AT, "derivative"]) == 1
    out = capsys.readouterr().out
    assert "the last time" in out and "Not answered" in out
    assert main(["grade", AT, "--yes"]) == 2, "a grade needs the portal"


def test_where_it_goes(world, monkeypatch, capsys):
    world.publish(AT, UNIT)
    monkeypatch.chdir(world.course)
    assert main(["start", AT, "mine"]) == 2
    assert "your own" in capsys.readouterr().err and not (world.course / "mine").exists()
    monkeypatch.chdir(world.work)
    assert main(["start", "../course"]) == 2
    assert "has no responses.xml" in capsys.readouterr().err
    assert main(["start", f"../course/{AT}/responses.xml", "."]) == 0
    assert (world.work / "derivative.md").exists()


def test_the_questions_keep_the_courses_order(loose, capsys):
    loose.start(AT, {"Zeta": typed(), "Alpha": typed()})
    capsys.readouterr()
    main(["check", AT])
    assert "1. Zeta" in capsys.readouterr().out


def test_a_mistake_in_the_students_file_stops_it(loose, capsys):
    d = loose.start(AT, UNIT)
    (d / "responses.xml").write_text("<responses")
    assert main(["start", f"../course/{AT}"]) == 2
    assert "line 1" in capsys.readouterr().err and (d / "responses.xml").read_text() == "<responses"


def test_a_public_repository_is_warned_about(world, monkeypatch, capsys):
    world.start(AT, UNIT)
    assert "classmates can read" in capsys.readouterr().out
    monkeypatch.setattr(repo, "is_public", lambda url: False)
    main(["check", AT])
    assert "classmates" not in capsys.readouterr().out
    monkeypatch.setattr(repo, "is_public", lambda url: True)
    world.start("labs/kde", {"KDE lab": UNIT["KDE lab"]}, {"lab.py": "x"})
    assert "classmates" not in capsys.readouterr().out, "a lab can be public"


def test_a_command_finds_its_folder_and_questions(loose, monkeypatch, capsys):
    d = loose.start(AT, UNIT, {"lab.py": "x = 1"})
    (d / "derivative.md").write_text("two words")
    for names in ([AT], [f"{AT}/responses.xml"], [AT, "1"], [AT, "DERIVATIVE", "kde lab"]):
        assert main(["check", *names]) == 0, names
    monkeypatch.chdir(d)
    assert main(["check"]) == 0 == main(["check", "kde-lab"])
    capsys.readouterr()
    assert main(["check", "proposal"]) == 1, "it is asked for, and not answered"
    assert main(["check", "nothing"]) == 2
    assert "1  derivative  (Derivative)" in capsys.readouterr().err
    monkeypatch.chdir(loose.work)
    assert main(["check", "units"]) == 2 == main(["check"])
    assert "no responses.xml" in capsys.readouterr().err


def test_the_wrong_kind_of_answer(loose, capsys):
    d = loose.start(AT, UNIT, {"lab.py": "x"})
    (d / "responses.xml").write_text((d / "responses.xml").read_text().replace(
        "<response_file>derivative.md</response_file>", "<link>https://github.com/a/b</link>"))
    assert main(["check", AT]) == 2
    assert "line 2: 'Derivative' is answered with <response_file>, and not with <link>" in capsys.readouterr().err


def test_a_question_that_the_course_removed(loose, fake, capsys):
    loose.start(AT, UNIT, {"lab.py": "x"})
    fake.items = {"KDE lab": UNIT["KDE lab"]}
    assert main(["check", AT]) == 0
    assert "no longer has Derivative, Proposal" in capsys.readouterr().out


def test_a_terminal_without_the_titles_letters(loose, fake):
    fake.unit = "\u0141ab \u03c3\u00b2"
    at = loose.publish(AT, UNIT)
    env = {**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"}
    done = subprocess.run([sys.executable, "-m", "llmgrader_lab", "start", f"../course/{AT}"], env=env, capture_output=True)
    assert done.returncode == 0 and at.is_dir(), done.stderr


# ------------------------------------------------------------------- the skill

def test_the_skill_is_kept_up_to_date(loose, capsys):
    loose.start(AT, UNIT)
    at = loose.work / ".claude/skills/llmgrader-work/SKILL.md"
    assert at.read_text(encoding="utf-8") == skill.shipped()
    # An older copy that nobody edited is replaced, and an edited one is left alone.
    at.write_text("old", encoding="utf-8")
    (at.parent / skill.MARK).write_text(skill._hash("old"))
    assert main(["agent_setup", "."]) == 0 and at.read_text(encoding="utf-8") == skill.shipped()
    at.write_text("mine", encoding="utf-8")
    assert main(["agent_setup"]) == 0 and at.read_text(encoding="utf-8") == "mine"
    out = capsys.readouterr().out
    assert "Left alone" in out and "is up to date, in .agents" in out.replace("\\", "/")


def test_every_agent_finds_the_skill(loose, capsys):
    """Also in a work repo from before Codex was supported."""
    loose.start(AT, UNIT)
    shutil.rmtree(loose.work / ".agents")
    capsys.readouterr()
    assert main(["agent_setup"]) == 0
    assert (loose.work / ".agents/skills/llmgrader-work/SKILL.md").read_text(encoding="utf-8") == skill.shipped()
    out = capsys.readouterr().out.replace("\\", "/")
    assert "up to date, in .claude" in out and "Added a skill for your AI agent, in .agents" in out


def test_the_debugger_is_set_up_once(loose, capsys):
    at = loose.work / ".vscode/launch.json"
    loose.start(AT, UNIT, {"lab.py": "# TODO"})
    assert not at.exists(), "only a lab in steps has a use for it"
    loose.start(AT, UNIT, {"lab_build.py": "# steps"})
    made = json.loads(at.read_text(encoding="utf-8"))
    assert "press F5" in capsys.readouterr().out and at.read_bytes() == vscode.files()[vscode.LAUNCH]
    entry, = made["configurations"]
    assert entry["program"] == "${fileDirname}/lab_build.py" and entry["args"] == ["--through", "${input:step}", "--debug"]
    assert made["inputs"][0]["id"] == "step"
    at.write_text("mine")
    loose.start(AT, UNIT)
    assert at.read_text() == "mine" and "F5" not in capsys.readouterr().out


@pytest.mark.parametrize("args", [["grade", ".", "--ye"], ["submit", "--y"], ["copy_grades", "--ye"]])
def test_no_option_can_be_shortened(args, capsys):
    """An agent's rule about --yes has to see each one."""
    with pytest.raises(SystemExit) as e:
        main(args)
    assert e.value.code == 2 and "unrecognized arguments" in capsys.readouterr().err


def test_the_skill_names_only_what_exists(capsys):
    from llmgrader_lab import answers, keys, responses, steps
    from llmgrader_lab.start import GUIDELINES
    text = skill.shipped()
    has = ""
    for command in set(re.findall(r"llmgrader_work (\w+)", text)) - {"is"}:
        with pytest.raises(SystemExit) as e:
            main([command, "--help"])
        assert e.value.code == 0
        has += capsys.readouterr().out
    lab = steps.Lab()               # python lab_build.py
    lab.add(steps.GradeStep("grade_it"))
    with pytest.raises(SystemExit):
        lab.main(["--help"])
    has += capsys.readouterr().out
    ours = re.sub(r"`(git|gh) [^`]*`|python -m pip[^`]*", "", text)
    for option in set(re.findall(r"--[a-z][a-z_-]+", ours)) - {"--version"}:
        assert option in has, option
    for tag in set(re.findall(r"</?([a-z_]+)[ >]", text)):
        assert tag in (*responses.KINDS, *responses.SETTINGS, "question", "responses"), tag
    for name in (*keys.VARIABLES.values(), answers.GITHUB_TOKEN):
        assert name in text
    assert "not allowed" not in text.lower()
    assert f"../course/{GUIDELINES}" in text


def test_units_lists_what_can_be_started(loose, fake, capsys):
    for name, folder in (("Unit 10: Last", "units/z"), ("Unit 2: Two", "units/b"), ("Unit 1: One", "units/free-space/problems")):
        fake.unit = name
        loose.publish(folder, {"Q": typed()})
    hidden = loose.course / ".git/old"
    hidden.mkdir(parents=True)
    (hidden / "responses.xml").write_text("<responses/>")
    (loose.course / "broken").mkdir()
    (loose.course / "broken/responses.xml").write_text("<resp")
    fake.unit = "Unit 2: Two"
    assert main(["start", "../course/units/b"]) == 0
    capsys.readouterr()
    assert main(["units", "../course"]) == 0
    out = capsys.readouterr().out
    assert out.index("Unit 1: One") < out.index("Unit 2: Two") < out.index("Unit 10: Last")
    assert "../course/units/free-space/problems" in out and out.count("started here") == 1 and "Note: ../course/broken: " in out
    assert main(["units", "../nowhere"]) == 2 and main(["units", "."]) == 0
    empty = loose.root / "empty"
    empty.mkdir()
    assert main(["units", "../empty"]) == 2 and "git pull" in capsys.readouterr().err
