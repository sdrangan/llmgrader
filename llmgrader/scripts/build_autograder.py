import os
import shutil
import sys
import zipfile
import xml.etree.ElementTree as ET
import argparse
from pathlib import Path


def _check_digitalsign(schema_path: Path) -> bool:
    try:
        root = ET.parse(schema_path).getroot()
        elem = root.find("digitalsign")
        return elem is not None and (elem.text or "").strip().lower() == "true"
    except Exception:
        return False


TEMPLATE_FILES = ["autograde.py", "run_autograder", "requirements.txt", "setup.sh"]


def _template_dir() -> Path:
    try:
        import llmgrader
    except ImportError:
        print("Error: llmgrader package not found. Is it installed?")
        sys.exit(1)
    template_dir = Path(llmgrader.__file__).parent / "gradescope"
    if not template_dir.exists():
        print(f"Error: Gradescope template directory not found at {template_dir}")
        sys.exit(1)
    return template_dir


def _zip_dir(out_dir: Path, zip_path: Path) -> None:
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for path in out_dir.rglob("*"):
            z.write(path, path.relative_to(out_dir))


def _build_exam_feedback(cwd: Path, exam_id: str) -> int:
    """The autograder of a GS exam feedback assignment.  Signing is not
    optional here: students can submit to the assignment too."""
    public_key_b64 = (os.environ.get("LLMGRADER_PUBLIC_KEY") or "").strip()
    if not public_key_b64:
        print("Error: --exam-feedback needs LLMGRADER_PUBLIC_KEY: without a signature check, a "
              "student could upload feedback with any score.")
        print("Run 'generate_signing_keys' to create a key pair, then set the environment variable.")
        sys.exit(1)

    template_dir = _template_dir()
    out_dir = cwd / "autograder"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir()
    for fname in TEMPLATE_FILES:
        shutil.copy(template_dir / fname, out_dir / fname)
    (out_dir / "run_autograder").chmod(0o755)
    (out_dir / "signing_public_key.txt").write_text(public_key_b64, encoding="utf-8")
    (out_dir / "exam_feedback.txt").write_text(exam_id, encoding="utf-8")

    zip_path = cwd / "autograder.zip"
    _zip_dir(out_dir, zip_path)
    which = f"exam '{exam_id}'" if exam_id else "any exam (no --exam-id)"
    print(f"Created {zip_path}: exam feedback autograder for {which}, signature required.")
    return 0


def main():
    parser = argparse.ArgumentParser(
        description='Build a Gradescope autograder zip file.'
    )
    parser.add_argument(
        '--schema',
        type=str,
        default=None,
        help='Path to the XML schema file (e.g., unit1_basic_logic.xml). If not specified, searches for an XML file in the current directory.'
    )
    parser.add_argument(
        '--course-id',
        type=str,
        default=None,
        help=(
            "Course id this assignment grades. Embedded in the autograder so it can "
            "reject a submission built against a different course on the same portal. "
            "Defaults to $LLMGRADER_COURSE_ID; omit both and no course check is made."
        ),
    )
    parser.add_argument(
        '--exam-feedback',
        action='store_true',
        help=(
            "Build the autograder for a GS exam feedback assignment (plans/scanned_exam_grading.md): "
            "it shows the feedback `llmgrader_exam release` writes, after checking its signature, "
            "that it is for the student who submitted, and with --exam-id that it is for this exam. "
            "Needs LLMGRADER_PUBLIC_KEY; no --schema."
        ),
    )
    parser.add_argument(
        '--exam-id',
        type=str,
        default='',
        help="With --exam-feedback: the exam unit's id; feedback for any other exam is refused.",
    )
    args = parser.parse_args()

    cwd = Path.cwd()

    if args.exam_feedback:
        return _build_exam_feedback(cwd, args.exam_id.strip())

    if args.schema:
        schema_path = Path(args.schema)
        if not schema_path.is_absolute():
            schema_path = cwd / schema_path
        if not schema_path.exists():
            print(f"Error: Specified schema file not found: {schema_path}")
            sys.exit(1)
    else:
        xml_files = list(cwd.glob("*.xml"))
        if len(xml_files) == 0:
            print("Error: No XML files found in current directory.")
            print("Please specify a schema file with --schema option.")
            sys.exit(1)
        elif len(xml_files) > 1:
            print("Error: Multiple XML files found in current directory:")
            for f in xml_files:
                print(f"  - {f.name}")
            print("Please specify which one to use with --schema option.")
            sys.exit(1)
        schema_path = xml_files[0]
        print(f"Using schema file: {schema_path.name}")

    digitalsign = _check_digitalsign(schema_path)
    public_key_b64 = ""
    if digitalsign:
        public_key_b64 = (os.environ.get("LLMGRADER_PUBLIC_KEY") or "").strip()
        if not public_key_b64:
            print("Error: This unit has <digitalsign>true</digitalsign> but LLMGRADER_PUBLIC_KEY is not set.")
            print("Run 'generate_signing_keys' to create a key pair, then set the environment variable.")
            sys.exit(1)
        print("Signing enabled: embedding public key in autograder.")

    try:
        import llmgrader
    except ImportError:
        print("Error: llmgrader package not found. Is it installed?")
        sys.exit(1)

    template_dir = Path(llmgrader.__file__).parent / "gradescope"
    if not template_dir.exists():
        print(f"Error: Gradescope template directory not found at {template_dir}")
        sys.exit(1)

    out_dir = cwd / "autograder"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir()

    template_files = ["autograde.py", "run_autograder", "requirements.txt", "setup.sh"]
    for fname in template_files:
        src = template_dir / fname
        dst = out_dir / fname
        if not src.exists():
            print(f"Error: required template file missing: {src}")
            sys.exit(1)
        shutil.copy(src, dst)

    run_file = out_dir / "run_autograder"
    if run_file.exists():
        run_file.chmod(0o755)

    shutil.copy(schema_path, out_dir / "grade_schema.xml")

    if digitalsign:
        (out_dir / "signing_public_key.txt").write_text(public_key_b64, encoding="utf-8")

    # Optional, and off unless asked for: with no expected course the
    # autograder accepts any submission, exactly as it did before. Given one,
    # it refuses a submission that names a different course -- the mistake a
    # student with two courses on one portal makes when every download is
    # called submission.zip.
    course_id = (args.course_id or os.environ.get("LLMGRADER_COURSE_ID") or "").strip()
    if course_id:
        (out_dir / "expected_course.txt").write_text(course_id, encoding="utf-8")
        print(f"Course check enabled: this autograder grades '{course_id}'.")
    else:
        print(
            "No course id given (--course-id or $LLMGRADER_COURSE_ID); this autograder "
            "will accept a submission from any course on the portal."
        )

    zip_path = cwd / "autograder.zip"
    if zip_path.exists():
        zip_path.unlink()

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for path in out_dir.rglob("*"):
            z.write(path, path.relative_to(out_dir))

    print(f"Created autograder.zip in {cwd}")
