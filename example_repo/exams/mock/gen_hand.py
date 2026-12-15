"""Generate the mock handwritten answer to dblint_exam.xml with an OpenAI image model.

    python gen_hand.py <out.png> [--model gpt-image-2.6-sunburst]

One image call, about 7 cents.  The output varies from run to run: look at it
before using it, and run again if it is wrong (a dark background, a step
"corrected", a label missing).  dblint_hand.png beside this file is the one the
documentation uses.  Its first version also labeled the lower work "(c)", from
an earlier three-part draft of the question; that label was erased by hand.

The handwriting comes out on white, with no printed text, so mock_scan.py can
lay it over the real printed page: the page alignment then sees the exact
print, as it would on a student's scan.
"""
import argparse
import base64
import json

from openai import OpenAI

PROMPT = (
    "A flat, top-down scan of handwritten math on plain pure-white paper. Only the "
    "handwriting and a hand-drawn sketch: no ruled lines, no grid, no paper edges, no "
    "shadows, no printed text, no hands or pens, nothing else. Written quickly by a "
    "college student in a timed exam with a black ballpoint pen: natural, slightly "
    "messy handwriting, lines that drift and slant a little, uneven spacing and letter "
    "sizes, not a font. Write EXACTLY the math given below, symbol for symbol. Do not "
    "correct any step, even if it looks wrong, and do not add any other steps or words.\n\n"
    "Layout, three areas:\n"
    "1. Upper left, labeled \"(a)\": a freehand sketch of x-y axes (arrows on both axes, "
    "labeled x and y). A diagonal straight line from the origin up to the right, labeled "
    "\"y = x\". A vertical line at x = 1, labeled \"x = 1\". The triangle BELOW the "
    "diagonal line, between the x-axis, the vertical line x = 1 and the diagonal, is "
    "shaded with quick diagonal pen hatching. The corners are marked with dots and "
    "labeled \"(0,0)\", \"(1,0)\" and \"(1,1)\". Inside the shaded triangle, one thin "
    "vertical strip is drawn with a small up-arrow from the x-axis to the diagonal line, "
    "and next to it the note \"y: 0 → x\".\n"
    "2. Upper right, labeled \"(b)\": a hand-drawn curved arrow from the sketch points to:\n"
    "   I = ∫ from 0 to 1 ∫ from 0 to x of e^{x²} dy dx\n"
    "   (two integral signs, the outer with limits 0 and 1, the inner with limits 0 and x)\n"
    "3. Lower half, NO label (it continues part (b)), written left to right and a little "
    "crooked:\n"
    "   I = ∫ from 0 to 1 of x e^{x²} dx\n"
    "   then a small side note to the right, circled: \"u = x²,  du = 2x dx\"\n"
    "   (note: the student then FORGETS the factor 1/2; keep this mistake)\n"
    "   = ∫ from 0 to 1 of e^u du = e^u from 0 to 1 = e − 1\n"
    "   with the final \"e − 1\" boxed.\n"
)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--model", default="gpt-image-2.6-sunburst")
    args = ap.parse_args()
    r = OpenAI().images.generate(model=args.model, prompt=PROMPT, size="1536x1024",
                                 quality="high", n=1)
    with open(args.out, "wb") as f:
        f.write(base64.b64decode(r.data[0].b64_json))
    usage = getattr(r, "usage", None)
    print(args.out, json.dumps(usage.model_dump() if usage else None))


if __name__ == "__main__":
    main()
