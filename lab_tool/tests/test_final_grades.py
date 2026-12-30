"""The last grades in `grades/`, and those that count in `grades_final/`."""
import json
import shutil
import subprocess
import zipfile

import pytest

from conftest import PNG, git, lab, project, push, typed
from llmgrader_lab import repo
from llmgrader_lab.cli import main

AT = "units/one"
RUN = ["grade", AT, "--yes"]
COPY = ["copy_grades", AT]


@pytest.fixture
def unit(loose, capsys):
    d = loose.start(AT, {"Derivative": typed(), "Second": typed()})
    (d / "derivative.md").write_text("one")
    capsys.readouterr()
    return d


def everything(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def points_of(folder, qtag="Derivative"):
    (course,), = [json.loads((folder / "grades.json").read_text())["courses"].values()]
    return {label: g["points"] for label, g in course["Unit 1"][qtag]["parts"].items()}


def test_a_new_grade_leaves_the_final_one(unit, fake, capsys):
    assert main(RUN) == 0
    assert "copy_grades units/one" in capsys.readouterr().out.replace("\\", "/")
    assert not (unit / "grades_final").exists()
    assert main(COPY) == 0
    assert "Derivative: 8 of 10 points" in capsys.readouterr().out
    before = everything(unit / "grades_final")
    assert {"grades.json", "feedback.html", ".gitignore", ".gitattributes"} == set(before)
    (unit / "derivative.md").write_text("two")
    fake.next = [fake.done(3)]
    assert main(RUN) == 0
    assert everything(unit / "grades_final") == before and points_of(unit / "grades") == {"all": 3}

    # The zip has the final grade, and says that the last one is another.
    capsys.readouterr()
    assert main(["submit", AT]) == 0
    out = capsys.readouterr().out
    assert fake.submitted[-1]["Derivative"]["all"]["points"] == 8
    assert "your last grade, 3 of 10 points, is not in grades_final" in out and "Your answer changed since" in out
    assert main(["check", AT, "derivative"]) == 0
    out = capsys.readouterr().out
    assert "Graded: 3 of 10 points\n" in out and "In grades_final: 8 of 10 points, and your answer changed since" in out


def test_a_lower_grade_replaces_a_higher_one_only_when_asked(unit, fake, capsys, monkeypatch):
    assert main(RUN) == 0 == main(COPY)
    fake.next = [fake.done(3)]
    assert main([*RUN, "--regrade"]) == 0
    capsys.readouterr()
    assert main(COPY) == 1 and points_of(unit / "grades_final") == {"all": 8}
    out = capsys.readouterr().out
    assert "still the higher one, 8 of 10 points. The last one is 3" in out and "--yes" in out
    monkeypatch.setattr("sys.stdin", type("In", (), {"isatty": lambda self: True})())
    monkeypatch.setattr("builtins.input", lambda text: "y")
    assert main(COPY) == 0 and points_of(unit / "grades_final") == {"all": 3}
    fake.next = [fake.done(2)]
    monkeypatch.setattr("builtins.input", lambda text: "")
    assert main([*RUN, "--regrade"]) == 0 and main(COPY) == 1 and points_of(unit / "grades_final") == {"all": 3}
    assert main([*COPY, "derivative", "--yes"]) == 0 and points_of(unit / "grades_final") == {"all": 2}
    capsys.readouterr()
    assert main(COPY) == 0 and "as before" in capsys.readouterr().out


def test_nothing_counts_as_0_unsaid(unit, fake, capsys):
    assert main(COPY) == 2 and "no grade to copy" in capsys.readouterr().err
    assert main(["submit", AT]) == 2 and "llmgrader_work grade" in capsys.readouterr().err
    assert main(RUN) == 0
    assert main(["submit", AT]) == 2
    err = capsys.readouterr().err
    assert "would count as 0: Derivative" in err and "copy_grades" in err and "--yes" not in err
    assert main(["submit", AT, "--yes"]) == 2, "there is nothing else to submit"
    (unit / "second.md").write_text("s")
    assert main(RUN) == 0 == main([*COPY, "second"])
    assert main(["submit", AT]) == 2 and "--yes" in capsys.readouterr().err and fake.submitted == []
    assert main(["submit", AT, "--yes"]) == 0 and list(fake.submitted[-1]) == ["Second"]
    assert main([*COPY, "derivative"]) == 0 == main(["submit", AT])
    assert list(fake.submitted[-1]) == ["Derivative", "Second"]


def test_a_new_clone_has_what_counts(world, fake, monkeypatch, capsys):
    """As a session in the cloud, which starts from what was pushed."""
    d = world.start(AT, {"Derivative": typed(), "Lab": lab({"id": "l", "files": [{"id": "a", "path": "a.py"}]}, sources=("folder",))},
                    {"a.py": "a = 1\r\n"})
    (d / ".gitignore").write_text("questions.html\nfeedback.html\nsubmission.zip\n*.json\n")       # as an older version, and more
    (d / "p.png").write_bytes(PNG)
    (d / "derivative.md").write_text("![p](p.png)")
    assert main(RUN) == 0
    assert "grades" not in subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=world.work, capture_output=True, text=True).stdout
    assert main(COPY) == 0 == main(["submit", AT])
    first = zipfile.ZipFile(d / "grades_final/submission.zip")
    want = {n: first.read(n) for n in first.namelist()}
    git(world.work, "config", "core.autocrlf", "true")
    push(world.work)
    names = subprocess.run(["git", "ls-files"], cwd=world.work, capture_output=True, text=True).stdout.split()
    assert {f"{AT}/grades_final/{n}" for n in ("grades.json", "feedback.html", "submission.zip")} <= set(names)
    assert not [n for n in names if "/grades/" in n]

    git(world.root, "-c", "core.autocrlf=true", "clone", "https://github.com/stu/works", "again")
    monkeypatch.chdir(world.root / "again")
    again = world.root / "again" / AT
    assert not (again / "grades").exists()
    paid = len(fake.started)
    capsys.readouterr()
    assert main(["submit", AT]) == 0
    second = zipfile.ZipFile(again / "grades_final/submission.zip")
    assert {n: second.read(n) for n in second.namelist()} == want
    assert "changed since" not in capsys.readouterr().out
    assert main(RUN) == 0 and len(fake.started) == paid, "a final grade is not paid for again"


def test_grades_of_an_older_version_are_moved(unit, fake, capsys):
    (unit / "p.png").write_bytes(PNG)
    (unit / "derivative.md").write_text("![p](p.png)")
    assert main(RUN) == 0
    (unit / "grades").rename(unit / ".llmgrader")
    (unit / ".llmgrader/feedback.html").rename(unit / "feedback.html")
    assert main(RUN) == 0 and len(fake.started) == 1
    assert not (unit / ".llmgrader").exists() and not (unit / "feedback.html").exists()
    assert main(COPY) == 0 == main(["submit", AT])
    assert "images/Derivative/0.png" in zipfile.ZipFile(unit / "grades_final/submission.zip").namelist()


def test_a_folder_of_the_students_own_is_left_alone(unit, fake, capsys):
    shutil.rmtree(unit / "grades")
    (unit / "grades").mkdir()
    (unit / "grades/data.csv").write_text("1")
    assert main(RUN) == 2 and "Rename yours" in capsys.readouterr().err
    assert everything(unit / "grades") == {"data.csv": b"1"} and fake.started == []


def test_grades_in_the_course_folder_are_not_copied(loose, fake):
    d = loose.start(AT, {"Derivative": typed()}, {"grades/grades.json": "x", "grades_final/submission.zip": "x", "sub/grades/a": "x"})
    assert not (d / "grades/grades.json").exists() and not (d / "grades_final").exists() and (d / "sub/grades/a").exists()


def test_a_public_repository_is_warned_about(world, fake, capsys):
    d = world.start("labs/one", {"Lab": lab({"id": "l", "files": [{"id": "a", "path": "a.py"}]}, sources=("folder",))}, {"a.py": "a"})
    assert main(["grade", "labs/one", "--yes"]) == 0
    capsys.readouterr()
    assert main(["copy_grades", "labs/one"]) == 0
    assert "stu/works is public, and grades_final has your answers" in capsys.readouterr().out and (d / "grades_final").is_dir()


def test_committing_a_grade_does_not_change_the_project(world, fake, capsys):
    link = "https://github.com/stu/works"
    world.start("proj", {"Proposal": project()}, Proposal=("link", link))
    push(world.work)
    run = ["grade", "proj", "--yes"]
    assert main(run) == 0 == main(["copy_grades", "proj"]), capsys.readouterr()
    push(world.work, "grades")
    assert main(["submit", "proj"]) == 0 == main(run)
    assert len(fake.started) == 1, capsys.readouterr().out
    (world.work / "proj/new.py").write_text("x")
    push(world.work, "work")
    assert main(run) == 0 and len(fake.started) == 2
    assert repo.public_home(world.work) == link
