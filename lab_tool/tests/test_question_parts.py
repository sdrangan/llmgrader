"""A lab that is one question with several parts: `labels` in lab.json."""
import json
import re
from pathlib import Path

import pytest

from llmgrader_lab import rules
from llmgrader_lab.cli import main
from test_lab import world  # noqa: F401  (world is a fixture)
from test_parts import CODE, notes, passed, push

LAB = {
    "format": 2, "lab": "kde", "title": "Lab: Density Estimation",
    "parts": [{
        "id": "kde", "title": "KDE", "labels": ["1", "2"],
        "files": [{"id": "code", "path": "lab.py"},
                  {"id": "scatter", "path": "results_final/scatter.png", "parts": ["1"]},
                  {"id": "width", "path": "results_final/width.png", "parts": ["2"]},
                  {"id": "readme", "path": "README.md", "parts": ["2"]}],
        "checks": {"src": "checks.py", "function": "kde", "time_limit": 20,
                   "items": [{"id": "best", "description": "The width is sensible", "part": "2"},
                             {"id": "n-points", "description": "There are 5 points", "part": "1"},
                             {"id": "names", "description": "The names are kept"}]}}]}
CHECKS = '''
def kde(checks):
    v = checks.run("lab.py")
    open("ran.txt", "a").write("once ")
    checks.that("names", "X" in v)
    checks.that("n-points", len(v["X"]) == 5, f"there are {len(v['X'])} points, not 5")
    checks.that("best", 0.1 < v["best"] < 0.5, f"the best width is {v['best']}")
'''
SHOWN = str(Path("labs/kde"))       # as the tool prints it: Windows has backslashes
WRONG_2 = CODE.replace("best = 0.2", "best = 9")


@pytest.fixture
def lab(world):  # noqa: F811
    source = world / "course/labs/kde"
    (source / "lab.json").write_text(json.dumps(LAB))
    (source / "checks.py").write_text(CHECKS)
    assert main(["start", "../course/labs/kde"]) == 0
    d = world / "work/labs/kde"
    (d / "lab.py").write_text(CODE)
    (d / "README.md").write_text("Why")
    return d


def test_start_says_how_to_check_part_1(world, lab, capsys):  # noqa: F811
    assert main(["start", "../course/labs/kde"]) == 0
    assert f"llmgrader_lab check {SHOWN} --part 1" in capsys.readouterr().out


def test_the_whole_lab_is_grouped_by_part(lab, capsys):
    (lab / "lab.py").write_text(WRONG_2)
    assert main(["check", "labs/kde"]) == 1
    out = capsys.readouterr().out
    common, _, rest = out.partition("\nPart 1\n")
    first, _, second = rest.partition("\nPart 2\n")
    assert "lab.py ran in" in common and "[ok]  names" in common and "n-points" not in common
    assert "[ok]  results/scatter.png" in first and "[ok]  n-points" in first and "best" not in first
    assert "[ok]  results/width.png" in second and "[FIX] best: the best width is 9" in second
    assert "--part" not in out


def test_one_part_shows_only_its_checks_and_one_record_has_all(lab, capsys):
    (lab / "lab.py").write_text(WRONG_2)
    capsys.readouterr()
    assert main(["check", "labs/kde", "--part", "1"]) == 0, "part 2 is wrong, and was not asked about"
    out = capsys.readouterr().out
    assert "n-points" in out and "names" in out and "scatter.png" in out and "Every check of part 1 passed" in out
    assert "best" not in out and "width.png" not in out
    assert f"copy_results {SHOWN} --part 1" in out and f"check {SHOWN} --part 1 --submit" in out
    assert passed(lab, "kde") == {"best": False, "n-points": True, "names": True}
    assert (lab / "ran.txt").read_text() == "once ", "one run covers every part"
    assert [p.name for p in (lab / "results").glob("*.json")] == ["kde.json"]

    assert main(["check", "labs/kde", "--part", "2"]) == 1
    out = capsys.readouterr().out
    assert "[FIX] best" in out and "n-points" not in out and "scatter.png" not in out


def test_copy_results_copies_the_whole_run_and_speaks_of_the_part(lab, capsys):
    (lab / "lab.py").write_text(WRONG_2)
    main(["check", "labs/kde", "--part", "1"])
    capsys.readouterr()
    assert main(["copy_results", "labs/kde", "--part", "1"]) == 0
    out = capsys.readouterr().out
    assert "One record covers every part" in out and "Some checks failed" not in out
    assert f"check {SHOWN} --part 1 --submit" in out
    assert {p.name for p in (lab / "results_final").iterdir()} == {"kde.json", "scatter.png", "width.png"}
    main(["copy_results", "labs/kde"])
    assert "Some checks failed in this run: best." in capsys.readouterr().out


def test_submit_one_part_does_not_ask_for_the_others_files(lab, capsys):
    main(["check", "labs/kde"])
    main(["copy_results", "labs/kde"])
    (lab / "README.md").unlink()
    (lab / "results_final/width.png").unlink()
    push(lab)
    capsys.readouterr()
    assert main(["check", "labs/kde", "--part", "1", "--submit"]) == 0
    out = capsys.readouterr().out
    assert "Part 1: results_final is up to date, with 2 of 2 checks passed" in out
    assert "README.md" not in out and "width" not in out and "choose Part = 1" in out

    assert main(["check", "labs/kde", "--part", "2", "--submit"]) == 1
    assert "README.md" in capsys.readouterr().out
    assert main(["check", "labs/kde", "--submit"]) == 1


def test_submit_all_of_it(lab, capsys):
    main(["check", "labs/kde"])
    main(["copy_results", "labs/kde"])
    push(lab)
    capsys.readouterr()
    assert main(["check", "labs/kde", "--submit"]) == 0
    out = capsys.readouterr().out
    assert "with 3 of 3 checks passed" in out and "choose Part = All for the final grade" in out


def test_the_code_changing_makes_every_part_old(lab, capsys):
    main(["check", "labs/kde"])
    main(["copy_results", "labs/kde"])
    push(lab)
    (lab / "lab.py").write_text(CODE + "\n# more\n")
    push(lab)
    for part in "12":
        assert main(["check", "labs/kde", "--part", part, "--submit"]) == 1
    assert "lab.py changed" in capsys.readouterr().out


def test_names_of_parts(lab, capsys):
    capsys.readouterr()
    assert main(["check", "labs/kde", "--part", "KDE"]) == 0, "the question's own name is all of it"
    assert "Part 2" in capsys.readouterr().out
    assert main(["check", "labs/kde", "--part", "3"]) == 2
    err = capsys.readouterr().err
    assert "no part '3'" in err and re.search(r"^  1$\s^  2$", err, re.M)


def test_a_label_with_a_space_is_quoted(lab, capsys):
    text = json.dumps(LAB).replace('"1"', '"Task A"')
    (lab / "lab.json").write_text(text)
    assert main(["check", "labs/kde", "--part", "task a"]) == 0
    assert f'copy_results {SHOWN} --part "Task A"' in capsys.readouterr().out


def test_code_that_stops_in_part_2_passes_part_1(lab):
    (lab / "lab.py").write_text(CODE.replace("best = 0.2", "") + "\nbest = undefined\n")
    assert main(["check", "labs/kde", "--part", "1"]) == 0
    assert main(["check", "labs/kde", "--part", "2"]) == 1
    assert "best" in notes(lab, "kde")


def test_a_lab_without_checks_can_name_parts(lab, capsys):
    (lab / "lab.json").write_text(json.dumps({
        "format": 1, "lab": "kde", "title": "KDE", "labels": ["a", "b"],
        "files": [{"id": "code", "path": "lab.py", "parts": ["a"]}, {"id": "readme", "path": "README.md", "parts": ["b"]}]}))
    (lab / "README.md").unlink()
    push(lab)
    assert main(["check", "labs/kde", "--part", "a"]) == 0
    assert "README" not in capsys.readouterr().out
    assert main(["check", "labs/kde", "--part", "b"]) == 1
    assert main(["check", "labs/kde"]) == 1


def test_a_question_without_labels_is_as_before(lab, capsys):
    d = json.loads(json.dumps(LAB))
    del d["parts"][0]["labels"]
    for entry in (*d["parts"][0]["files"], *d["parts"][0]["checks"]["items"]):
        entry.pop("part", entry.pop("parts", None))
    (lab / "lab.json").write_text(json.dumps(d))
    capsys.readouterr()
    assert main(["check", "labs/kde", "--part", "1"]) == 0
    out = capsys.readouterr().out
    assert "best" in out and "n-points" in out and "\nPart" not in out


def test_only():
    whole = rules.parse_lab(json.dumps(LAB)).parts[0]
    one = whole.only("1")
    assert [f.id for f in one.files] == ["code", "scatter"] and [c.id for c in one.checks.items] == ["n-points", "names"]
    assert one.record == whole.record


@pytest.mark.parametrize("labels", ["1", [1], [["1"]], [""]])
def test_labels_that_cannot_be_read(labels):
    d = json.loads(json.dumps(LAB))
    d["parts"][0]["labels"] = labels
    with pytest.raises(rules.RuleError, match="cannot be read"):
        rules.parse_lab(json.dumps(d))
