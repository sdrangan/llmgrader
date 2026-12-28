"""Make results_final/ in every folder of students/, as a student would.

    python tests/make_results.py            # all of them, about two minutes
    python tests/make_results.py notebook   # one

Run it in labs/kde after a change to checks.py or to a submission: the results hold a
hash of each file they were made from. It needs llmgrader, llmgrader-lab, scikit-learn,
SciPy and Matplotlib. It then breaks what a submission is meant to have broken.
"""
import json
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from llmgrader_lab import parts, rules

from llmgrader.services import lab_documents

LAB = Path(__file__).resolve().parents[1]
STUDENTS = LAB / "students"


def make(name: str) -> str:
    """Run every part of a submission and copy its results. Returns what the checks found."""
    root = ET.parse(LAB / "kde.xml").getroot()
    lab = rules.parse_lab(json.dumps({"format": 2, "lab": "kde", "parts": lab_documents.lab_parts(root)}))
    final = STUDENTS / name / "results_final"
    final.mkdir(exist_ok=True)
    found = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp, "kde")
        shutil.copytree(STUDENTS / name, folder)
        shutil.rmtree(folder / "results_final")
        shutil.copy(LAB / "checks.py", folder)
        if name == "stale-results":         # it was run before the code was changed
            shutil.copy(STUDENTS / "good/lab.py", folder)
        for part in lab.parts:
            run = parts.run(folder, lab, part)
            copied = parts.copy(folder, part, "check")
            if run.problem or copied.problem:
                raise SystemExit(f"{name}, {part.id}: {run.problem or copied.problem}")
            found += [f"{r.id}: {r.note}" for r in run.results.results if not r.passed]
            if name == "edited-results" and part.id == "points":
                edited = json.loads(run.results.text())
                edited["results"] = [{"id": r["id"], "passed": True} for r in edited["results"]]
                (folder / part.record).write_text(json.dumps(edited, indent=2) + "\n", encoding="utf-8", newline="\n")
        old_plot = (final / "kde.png").read_bytes() if name == "stale-plot" else None
        for file in (folder / "results_final").iterdir():
            shutil.copyfile(file, final / file.name)
    if name == "stale-plot":                # the plot of an older version is still there
        (final / "kde.png").write_bytes(old_plot)
    if name == "missing-plot":
        (final / "kde.png").unlink()
    return "; ".join(found) or "every check passed"


if __name__ == "__main__":
    for student in sys.argv[1:] or sorted(p.name for p in STUDENTS.iterdir()):
        print(f"{student}: {make(student)}", flush=True)
