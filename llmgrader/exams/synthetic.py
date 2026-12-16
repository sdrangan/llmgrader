"""Synthetic scanned exams: a Gradescope export with no student in it.

Builds what the Gradescope exam assignment's export looks like -- one PDF per
"student" plus ``submission_metadata.yml`` -- from an exam's duplex template.
It is how the pipeline is tested and demonstrated, since real student scans
never go in the repo (plans/scanned_exam_grading.md, decision 7).

Each scanned page is the template page rendered as an image, with:

- scribbles standing in for handwriting on the answer pages, and sometimes on
  a back;
- a slight rotation and shift, and a gray paper tone, as a scanner gives;
- the pages the bulk export adds: a summary page in front, naming the student,
  and an empty page at the back -- neither is an image;
- optionally, a sheet of added paper (front and back) after a chosen page.

The scribbles are not legible.  They test page routing, not grading; grading
needs the instructor's own handwritten copies (Stage 4).
"""

from __future__ import annotations

import io
import random
from dataclasses import dataclass, field
from pathlib import Path

#: Gradescope's scans are 200-300 dpi.  At 72, small print such as an answer
#: page's one-line header blurs below the ink threshold and every answer page
#: is reported as a weak match; 150 keeps them at 0.93 or better.
SCAN_DPI = 150


@dataclass
class SyntheticStudent:
    submission_id: str
    name: str
    email: str
    sid: str
    #: Template pages (1-based, duplex) to write on.  None: every printed answer page.
    write_on: list[int] | None = None
    #: Template backs to write on.
    write_on_backs: list[int] = field(default_factory=list)
    #: Template pages after which a sheet of added paper (front and back) goes.
    added_sheet_after: list[int] = field(default_factory=list)
    rotation_deg: float = 0.6
    shift_px: tuple[int, int] = (4, -3)
    #: Pages the bulk export adds around the scan: a summary page in front,
    #: an empty one at the back.  (0, 0): the submission downloaded on its own.
    added_pages: tuple[int, int] = (1, 1)
    #: Printed shrunk to fit (a printer's "fit to page"): 0.92 is what a real
    #: final's scans showed.
    print_scale: float = 1.0
    #: Scanned onto an A4-shaped page, as Gradescope's scans are: the Letter
    #: sheet's sides are cut and paper added above and below.
    a4: bool = False


def _scribble(draw, box, rng: random.Random, lines: int = 6) -> None:
    """Lines of wobbly strokes inside *box*: enough ink to look like writing."""
    x0, y0, x1, y1 = box
    line_h = max(14, (y1 - y0) // (lines + 1))
    for k in range(lines):
        y = y0 + (k + 1) * line_h
        x = x0 + rng.randint(0, 20)
        end = x1 - rng.randint(0, (x1 - x0) // 3)
        while x < end:
            w = rng.randint(15, 45)
            pts = [(x + t, y + rng.randint(-5, 5)) for t in range(0, w, 4)]
            if len(pts) > 1:
                draw.line(pts, fill=40, width=2)
            x += w + rng.randint(6, 14)


def _scan_image(img, student: SyntheticStudent, rng: random.Random):
    from PIL import Image, ImageFilter

    img = img.convert("L")
    if student.print_scale != 1.0:
        w, h = img.size
        small = img.resize((round(w * student.print_scale), round(h * student.print_scale)),
                           Image.Resampling.BILINEAR)
        img = Image.new("L", (w, h), 255)
        img.paste(small, ((w - small.width) // 2, (h - small.height) // 2))
    img = img.rotate(student.rotation_deg + rng.uniform(-0.2, 0.2), resample=Image.Resampling.BICUBIC,
                     fillcolor=255, translate=student.shift_px)
    if student.a4:
        w, h = img.size
        page = Image.new("L", (round(w * 8.27 / 8.5), round(h * 11.69 / 11.0)), 255)
        page.paste(img, ((page.width - w) // 2, (page.height - h) // 2))
        img = page
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    # Paper tone: white becomes light gray.
    return img.point(lambda v: int(v * 0.93 + 4))


def _render(page, dpi: int):
    import pymupdf
    from PIL import Image

    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def _blank(size):
    from PIL import Image

    return Image.new("L", size, 255)


def build_scan(template_pdf: str | Path, student: SyntheticStudent, *, seed: int = 0,
               answer_pages: list[int] | None = None):
    """The scanned PDF of one synthetic student, as a PyMuPDF document."""
    import pymupdf
    from PIL import ImageDraw

    rng = random.Random(f"{seed}:{student.submission_id}")
    src = pymupdf.open(str(template_pdf))
    write_on = set(student.write_on if student.write_on is not None else (answer_pages or []))
    images = []
    size = None
    for index, page in enumerate(src, start=1):
        img = _render(page, SCAN_DPI)
        size = img.size
        draw = ImageDraw.Draw(img)
        w, h = img.size
        if index == 1:
            # The cover: the student's name on its line.
            draw.text((int(w * 0.3), int(h * 0.38)), student.name, fill=30)
        if index in write_on:
            _scribble(draw, (int(w * 0.1), int(h * 0.2), int(w * 0.9), int(h * 0.85)), rng)
        if index in student.write_on_backs:
            _scribble(draw, (int(w * 0.1), int(h * 0.1), int(w * 0.9), int(h * 0.5)), rng, lines=4)
        images.append(img)
        if index in student.added_sheet_after:
            for _ in range(2):
                extra = _blank(size)
                _scribble(ImageDraw.Draw(extra), (int(w * 0.1), int(h * 0.1), int(w * 0.9), int(h * 0.7)), rng)
                images.append(extra)

    out = pymupdf.open()
    width_pt, height_pt = (595.0, 842.0) if student.a4 else (src[0].rect.width, src[0].rect.height)
    lead, trail = student.added_pages
    for _ in range(lead):
        # Gradescope's summary page: text, no image, and the student's name on it.
        page = out.new_page(width=width_pt, height=height_pt)
        page.insert_text((72, 72), f"Ungraded Final  Student {student.name}  Total Points - / 100 pts")
    for img in images:
        buf = io.BytesIO()
        _scan_image(img, student, rng).save(buf, format="PNG")
        page = out.new_page(width=width_pt, height=height_pt)
        page.insert_image(page.rect, stream=buf.getvalue())
    for _ in range(trail):
        out.new_page(width=width_pt, height=height_pt)         # the empty last page
    src.close()
    return out


def default_students() -> list[SyntheticStudent]:
    """Four made-up students covering the cases the parser has to handle."""
    return [
        SyntheticStudent("900000001", "Ada Example", "ada@example.edu", "N10000001"),
        SyntheticStudent("900000002", "Ben Example", "ben@example.edu", "N10000002",
                         write_on_backs=[4], rotation_deg=-0.8, shift_px=(-5, 6)),
        SyntheticStudent("900000003", "Cy Example", "cy@example.edu", "N10000003",
                         added_sheet_after=[6]),
        SyntheticStudent("900000004", "Di Example", "di@example.edu", "N10000004",
                         rotation_deg=1.2, shift_px=(8, 8)),
    ]


def metadata_yaml(students: list[SyntheticStudent]) -> str:
    """``submission_metadata.yml`` in the shape Gradescope's export uses."""
    lines = ["---"]
    for s in students:
        lines += [
            f"{s.submission_id}.pdf:",
            "  :submitters:",
            f"  - :name: {s.name}",
            f"    :sid: {s.sid}",
            f"    :email: {s.email}",
            "  :created_at: 2026-12-14 00:00:00.000000000 Z",
            "  :score: 0.0",
            "  :original_filename: scan.pdf",
        ]
    return "\n".join(lines) + "\n"


def build_export(template_pdf: str | Path, out_dir: str | Path, *,
                 students: list[SyntheticStudent] | None = None,
                 answer_pages: list[int] | None = None, seed: int = 0) -> Path:
    """Write a synthetic Gradescope export: one PDF per student and the metadata."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    students = students or default_students()
    for s in students:
        doc = build_scan(template_pdf, s, seed=seed, answer_pages=answer_pages)
        doc.save(out_dir / f"{s.submission_id}.pdf")
        doc.close()
    (out_dir / "submission_metadata.yml").write_text(metadata_yaml(students), encoding="utf-8")
    return out_dir
