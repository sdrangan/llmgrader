"""Build a mock Gradescope export of dblint_exam.xml: one made-up student whose
answer page carries the generated handwriting (gen_hand.py), scanned the way
llmgrader.exams.synthetic scans its pages.

    python mock_scan.py --out <export dir>

The template is printed first (from example_repo/exams):

    create_qfile --input dblint_exam.xml --print exam --duplex

The export then goes through llmgrader_exam strip, split and grade like a real
one (docs/admin/gsexams/).  The student is invented; no real work is used.
"""
import argparse
import io
import random
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops, ImageDraw, ImageFont

from llmgrader.exams.synthetic import (SCAN_DPI, SyntheticStudent, _blank, _render,
                                       _scan_image, metadata_yaml)

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "dblint_exam_exam_duplex.pdf"
#: Template page (1-based) -> handwriting image, top as a fraction of the page
#: height, and tilt in degrees.  Page 3 is the question page, with room below.
HAND = {3: ("dblint_hand.png", 0.31, -0.7)}
STUDENT = SyntheticStudent("900000101", "Mock Student", "mock@example.edu", "N19999999",
                           rotation_deg=0.5, shift_px=(3, -2))


def paste_hand(img: Image.Image, path: Path, top: float, tilt: float) -> None:
    """Lay a handwriting image over the page: ink darkens, white stays clear."""
    hand = Image.open(path).convert("L").point(lambda v: 255 if v > 200 else v)
    width = int(img.width * 0.86)
    hand = hand.resize((width, int(hand.height * width / hand.width)), Image.Resampling.LANCZOS)
    hand = hand.rotate(tilt, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    layer = Image.new("L", img.size, 255)
    layer.paste(hand, (int(img.width * 0.07), int(img.height * top)))
    img.paste(ImageChops.darker(img, layer))


def name_font() -> ImageFont.ImageFont:
    try:
        return ImageFont.truetype("segoepr.ttf", 36)   # a script font, on Windows
    except OSError:
        return ImageFont.load_default(36)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, type=Path, help="export directory to write")
    ap.add_argument("--preview", type=Path, help="also save the scanned answer page as a PNG here")
    args = ap.parse_args()

    rng = random.Random(7)
    src = pymupdf.open(str(TEMPLATE))
    images = []
    for index, page in enumerate(src, start=1):
        img = _render(page, SCAN_DPI)
        if index == 1:                       # the name goes on the cover, which strip drops
            ImageDraw.Draw(img).text((int(img.width * 0.3), int(img.height * 0.38)),
                                     STUDENT.name, font=name_font(), fill=35)
        if index in HAND:
            name, top, tilt = HAND[index]
            paste_hand(img, HERE / name, top, tilt)
        images.append(img)

    # The page Gradescope's scanner adds at each end, as in synthetic.py.
    size = images[0].size
    for front, box in ((True, (20, 20, size[0] // 3, 60)),
                       (False, (20, size[1] - 60, size[0] // 3, size[1] - 20))):
        sep = _blank(size)
        ImageDraw.Draw(sep).rectangle(box, fill=0)
        images.insert(0, sep) if front else images.append(sep)

    args.out.mkdir(parents=True, exist_ok=True)
    out = pymupdf.open()
    for k, img in enumerate(images):
        scanned = _scan_image(img, STUDENT, rng)
        if args.preview and k == 3:          # template page 3, after the scanner's lead page
            scanned.save(args.preview)
        buf = io.BytesIO()
        scanned.save(buf, format="PNG")
        page = out.new_page(width=src[0].rect.width, height=src[0].rect.height)
        page.insert_image(page.rect, stream=buf.getvalue())
    out.save(args.out / f"{STUDENT.submission_id}.pdf")
    (args.out / "submission_metadata.yml").write_text(metadata_yaml([STUDENT]), encoding="utf-8")
    print("wrote", args.out)


if __name__ == "__main__":
    main()
