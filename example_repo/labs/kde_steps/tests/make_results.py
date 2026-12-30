"""Make results_final/ in every folder of students/, as a student would.

    python tests/make_results.py                 # all of them
    python tests/make_results.py unfinished      # one

Run it in labs/kde_steps after a change to checks.py, lab_build.py or a submission: the results
hold a hash of each file they were made from. It needs llmgrader, llmgrader-lab, NumPy and Matplotlib.
"""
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
    """Run a submission's steps once, and copy the results of each question. Returns what is not right."""
    root = ET.parse(LAB / "kde_steps.xml").getroot()
    lab = rules.Lab("kde_steps", rules.read_parts(lab_documents.lab_parts(root)))
    final = STUDENTS / name / "results_final"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp, "kde_steps")
        shutil.copytree(STUDENTS / name, folder, ignore=shutil.ignore_patterns("results_final"))
        for file in ("checks.py", "lab_build.py"):
            shutil.copy(LAB / file, folder)
        runs = parts.run_steps(folder, lab)
        for part in lab.parts:
            copied = parts.copy(folder, part, "check")
            if runs[part.id].problem or copied.problem:
                raise SystemExit(f"{name}, {part.id}: {runs[part.id].problem or copied.problem}")
        shutil.rmtree(final, ignore_errors=True)
        shutil.copytree(folder / "results_final", final)
    found = [f"{r.id}: {r.note}" for run in runs.values() for r in run.results.results if not r.passed]
    return "\n  ".join(found) or "every check passed"


if __name__ == "__main__":
    for student in sys.argv[1:] or sorted(p.name for p in STUDENTS.iterdir()):
        print(f"{student}: {make(student)}", flush=True)
