"""Match a scanned exam's pages to its template's.

A scan is not the template page for page: students ask for extra paper, which
goes in wherever they put it, and a page can be missing or scanned out of
order.  So every scanned page is matched to a template page by what is printed
on it, and the order of the exam decides between pages that look alike.

**Registration first.**  Each page is rendered at 60 pixels to the inch and
reduced to an ink mask.  A scanned page is straightened (the skew that makes
its lines of text sharpest), and for each template page it is compared with,
shifted to where it lines up best (phase correlation).  Only then is it
compared, with a tolerance of a pixel.  With the slack a skewed, shifted scan
would otherwise need, a line of print blurs into a bar and two different
headings look alike; registered, different words look different.

**What a match means.**  A scanned page matches a printed template page when
it contains that page's print: the fraction of the template's ink found on the
registered scan is its *recall*.  What the student wrote is extra ink and costs
nothing, so a full page of handwriting still matches its page.  The template's
*Page n of N* footer is left out of the recall -- every page has one, and on
an answer page, which is otherwise a single line, it would be most of the
print -- but it is used for registration.  A template back is blank, so any
scanned page fits it equally well and only order places it.

**Order.**  The answer pages of different problems differ in a digit, and the
two answer pages of one problem not even in that.  So the pages are aligned by
dynamic programming, as two sequences: a scanned page either matches the next
template page, or is *added* (paper the student asked for), and a template
page may be *missing*.  The score rewards strong matches and charges for every
added and missing page.  A second pass moves a page that matched its place
weakly but another printed page strongly: a sheet scanned out of order.

Everything here is deterministic and calls no model.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

#: Mask size: 60 pixels to the inch on a Letter page.
PAGE_W, PAGE_H = 510, 660

#: A pixel is ink when it is this much darker than the page's paper.
INK_THRESHOLD = 0.30

#: Tolerance, in pixels, once a page is registered.
MATCH_RADIUS = 1

#: Largest shift registration may apply (half an inch); beyond it, the two
#: pages have nothing in common to line up and no shift is applied.
MAX_SHIFT = 30

#: Skew angles tried when straightening a scanned page, in degrees: coarse,
#: then refined around the best.  Real scans arrive 5-6 degrees off.
DESKEW_ANGLES = np.arange(-8.0, 8.01, 1.0)
DESKEW_REFINE = np.arange(-0.75, 0.76, 0.25)

#: Scales tried for a scan printed or scanned at a different size ("fit to
#: page" shrinks a few percent).  Registration only shifts, and a 3% scale is
#: 10 pixels at the top and bottom of a page, far outside MATCH_RADIUS.
#: Coarse steps, then refined.  An A4-shaped scan of a sheet printed at 92%
#: needs about 1.15.
SCALES = np.round(np.arange(0.85, 1.2001, 0.02), 3)
SCALE_REFINE = (-0.015, -0.01, -0.005, 0.0, 0.005, 0.01, 0.015)
#: Pages used to fit the scale: the matched pages with the most print.
SCALE_FIT_PAGES = 6
#: A scan whose text-heavy pages already match this well is not rescaled.
SCALE_GOOD_ENOUGH = 0.85

#: The bottom of the page holding the *Page n of N* footer.
FOOTER_FRACTION = 0.08

#: A template page with fewer ink pixels than this, footer aside, is a blank back.
BLANK_MIN_PIXELS = 40

#: Recall at which a match neither helps nor hurts the alignment score.
MATCH_NEUTRAL = 0.60
#: Below this, a match is reported as weak.
MATCH_WEAK = 0.80
#: A weak match is moved to another template page the scan matches at least
#: this well, and better than its own place by MOVE_MARGIN.
MATCH_STRONG = 0.88
MOVE_MARGIN = 0.15

#: Only template pages within this many places of a scanned page's position
#: (allowing for the pages added before it) are compared in the alignment.
BAND = 12

BLANK_MATCH_SCORE = 0.20
ADDED_PAGE_COST = 0.30
MISSING_PRINTED_COST = 1.00
MISSING_BLANK_COST = 0.25

#: Margin left out when deciding whether a page has writing on it: scanners
#: leave shadows along the edges.
INK_BORDER = 0.05
#: A page with at least this fraction of ink pixels (inside the border) has
#: writing on it.  Deliberately low: keeping a blank page costs a few tokens,
#: dropping a page with an answer on it costs a student their points.
HAS_INK_FRACTION = 0.0015


# ------------------------------------------------------------------ images


def page_gray(page, width: int = PAGE_W, height: int = PAGE_H) -> np.ndarray:
    """A PyMuPDF page as a ``height x width`` grayscale array, 0 black to 1 white.

    Rendered at a few times the size, then the *darkest* pixel of each block
    is kept: averaging turns thin print into light gray below the ink
    threshold."""
    import pymupdf
    from PIL import Image

    f = 2
    W, H = width * f, height * f
    # One zoom for both axes, fitting the page inside the Letter-shaped canvas:
    # scans are not always Letter-shaped (Gradescope's are A4-shaped images),
    # and stretching one to fit distorts it by ~9% across the page.  What size
    # remains between scan and template is fitted later (fit_scale).
    zoom = min(W / page.rect.width, H / page.rect.height)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY, alpha=False)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    sw, sh = min(W, round(page.rect.width * zoom)), min(H, round(page.rect.height * zoom))
    img = img.resize((sw, sh), Image.Resampling.BILINEAR)
    canvas = Image.new("L", (W, H), 255)
    canvas.paste(img, ((W - sw) // 2, (H - sh) // 2))
    big = np.asarray(canvas, dtype=np.float32)
    return big.reshape(height, f, width, f).min(axis=(1, 3)) / 255.0


def ink_mask(gray: np.ndarray) -> np.ndarray:
    """Ink pixels, relative to the page's own paper so a gray scan still works."""
    paper = float(np.percentile(gray, 90)) or 1.0
    return (paper - gray) / paper > INK_THRESHOLD


def dilate(mask: np.ndarray, radius: int = MATCH_RADIUS) -> np.ndarray:
    out = np.zeros_like(mask)
    h, w = mask.shape
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            ys, yd = (slice(dy, h), slice(0, h - dy)) if dy >= 0 else (slice(0, h + dy), slice(-dy, h))
            xs, xd = (slice(dx, w), slice(0, w - dx)) if dx >= 0 else (slice(0, w + dx), slice(-dx, w))
            out[yd, xd] |= mask[ys, xs]
    return out


def shifted(mask: np.ndarray, shift: tuple[int, int]) -> np.ndarray:
    """*mask* moved by (dy, dx), with what moves off the page dropped."""
    dy, dx = shift
    out = np.zeros_like(mask)
    h, w = mask.shape
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = mask[ys, xs]
    return out


def deskew(gray: np.ndarray) -> np.ndarray:
    """Rotate a scanned page so its lines of text are level: the angle at
    which the row sums of its ink vary most."""
    from PIL import Image

    mask = Image.fromarray(ink_mask(gray).astype(np.uint8) * 255)

    def sharpness(angle: float) -> float:
        rows = (np.asarray(mask.rotate(angle, resample=Image.Resampling.NEAREST)) > 127).sum(axis=1)
        return float(rows.astype(np.float64).var())

    coarse = max((float(a) for a in DESKEW_ANGLES), key=sharpness)
    best_angle = max((coarse + float(d) for d in DESKEW_REFINE), key=sharpness)
    best_angle = round(best_angle, 3)
    if best_angle == 0.0:
        return gray
    img = Image.fromarray((gray * 255).astype(np.uint8))
    return np.asarray(img.rotate(best_angle, resample=Image.Resampling.BILINEAR, fillcolor=255),
                      dtype=np.float32) / 255.0


def ink_fraction(mask: np.ndarray, border: float = INK_BORDER) -> float:
    h, w = mask.shape
    by, bx = int(h * border), int(w * border)
    inner = mask[by:h - by, bx:w - bx]
    return float(inner.mean()) if inner.size else 0.0


def has_ink(mask: np.ndarray) -> bool:
    return ink_fraction(mask) >= HAS_INK_FRACTION


@dataclass
class PageImage:
    """One page, ready to compare: its ink mask and that mask's spectrum."""

    mask: np.ndarray
    body: np.ndarray            # the mask without the footer band
    spectrum: np.ndarray        # of the mask at half resolution, for registration
    gray: np.ndarray | None = None   # a scan's straightened page, uint8, kept to rescale it

    @property
    def body_ink(self) -> int:
        return int(self.body.sum())

    @property
    def blank(self) -> bool:
        return self.body_ink < BLANK_MIN_PIXELS


def _page_image(mask: np.ndarray, gray: np.ndarray | None = None) -> PageImage:
    body = mask.copy()
    body[int(mask.shape[0] * (1 - FOOTER_FRACTION)):] = False
    h, w = mask.shape
    half = mask[:h - h % 2, :w - w % 2].reshape(h // 2, 2, w // 2, 2).any(axis=(1, 3))
    keep = None if gray is None else (gray * 255).astype(np.uint8)
    return PageImage(mask, body, np.fft.rfft2(half.astype(np.float32)), keep)


def scaled(page: PageImage, scale: float) -> PageImage:
    """A scanned page resized by *scale* about its centre, on white paper."""
    from PIL import Image

    if page.gray is None or scale == 1.0:
        return page
    h, w = page.gray.shape
    sw, sh = max(1, round(w * scale)), max(1, round(h * scale))
    img = Image.fromarray(page.gray).resize((sw, sh), Image.Resampling.BILINEAR)
    canvas = Image.new("L", (w, h), 255)
    canvas.paste(img, ((w - sw) // 2, (h - sh) // 2))
    gray = np.asarray(canvas, dtype=np.float32) / 255.0
    return _page_image(ink_mask(gray), gray)


def page_images(path_or_doc, *, scan: bool) -> list[PageImage]:
    """One PageImage per page of a PDF.  Scanned pages are straightened."""
    import pymupdf

    own = not isinstance(path_or_doc, pymupdf.Document)
    doc = pymupdf.open(path_or_doc) if own else path_or_doc
    try:
        out = []
        for page in doc:
            gray = page_gray(page)
            if scan:
                gray = deskew(gray)
                out.append(_page_image(ink_mask(gray), gray))
            else:
                out.append(_page_image(ink_mask(gray)))
        return out
    finally:
        if own:
            doc.close()


# ------------------------------------------------------------------ matching


def register(scan: PageImage, template: PageImage) -> tuple[int, int]:
    """The (dy, dx), within MAX_SHIFT, that lays the most of *template*'s
    print onto *scan*'s ink: a cross-correlation, computed by FFT.

    Not phase correlation, which whitens the spectrum and so lines up
    whatever has the most structure -- on an answer page, the handwriting
    rather than the one printed line it has to be matched by.

    Found at half resolution, then refined over the nine neighbouring shifts
    at full resolution: a quarter of the cost, which over a class's exams is
    minutes."""
    h, w = scan.mask.shape
    corr = np.fft.irfft2(template.spectrum * np.conj(scan.spectrum), s=(h // 2, w // 2))
    k = MAX_SHIFT // 2
    rows = np.r_[0:k + 1, -k:0]
    window = corr[np.ix_(rows, rows)]
    iy, ix = np.unravel_index(int(np.argmax(window)), window.shape)
    cy, cx = 2 * int(rows[iy]), 2 * int(rows[ix])
    best, best_shift = -1, (cy, cx)
    for dy in (cy - 1, cy, cy + 1):
        for dx in (cx - 1, cx, cx + 1):
            overlap = int((template.mask & shifted(scan.mask, (dy, dx))).sum())
            if overlap > best:
                best, best_shift = overlap, (dy, dx)
    return best_shift


def recall(scan: PageImage, template: PageImage) -> tuple[float | None, tuple[int, int]]:
    """The fraction of *template*'s print found on the registered *scan*, and
    the shift; None for a blank template page."""
    if template.blank:
        return None, (0, 0)
    shift = register(scan, template)
    found = template.body & dilate(shifted(scan.mask, shift))
    return float(found.sum()) / template.body_ink, shift


def student_ink(scan: PageImage, template: PageImage | None, shift: tuple[int, int]) -> float:
    """The fraction of the page the student wrote on: ink the print does not explain."""
    if template is None or template.blank:
        return ink_fraction(scan.mask)
    own = shifted(scan.mask, shift) & ~dilate(template.mask, MATCH_RADIUS + 1)
    return ink_fraction(own)


@dataclass
class PageMatch:
    scan: int                       # 1-based index in the scan
    template: int | None            # 1-based template index, None for an added page
    recall: float | None = None     # None for a blank template page or an added page
    shift: tuple[int, int] = (0, 0)
    moved: bool = False             # placed out of order, by the second pass

    @property
    def added(self) -> bool:
        return self.template is None


@dataclass
class Alignment:
    matches: list[PageMatch]                           # one per scanned page, in scan order
    missing: list[int] = field(default_factory=list)   # template pages no scanned page matched
    score: float = 0.0

    def weak(self) -> list[PageMatch]:
        return [m for m in self.matches if m.recall is not None and m.recall < MATCH_WEAK]


class _Scores:
    """Recall of scan page i against template page j, computed when first asked."""

    def __init__(self, scans: list[PageImage], templates: list[PageImage]):
        self.scans, self.templates = scans, templates
        self._cache: dict[tuple[int, int], tuple[float | None, tuple[int, int]]] = {}

    def __call__(self, i: int, j: int) -> tuple[float | None, tuple[int, int]]:
        key = (i, j)
        if key not in self._cache:
            self._cache[key] = recall(self.scans[i], self.templates[j])
        return self._cache[key]


def align(scans: list[PageImage], templates: list[PageImage]) -> Alignment:
    """Align scanned pages to template pages, in order.  See the module docstring."""
    m, n = len(scans), len(templates)
    blank = [t.blank for t in templates]
    scores = _Scores(scans, templates)
    extra = max(0, m - n)

    def value(i: int, j: int) -> float:
        if blank[j]:
            return BLANK_MATCH_SCORE
        r, _ = scores(i, j)
        return 2.0 * (r - MATCH_NEUTRAL)

    def in_band(i: int, j: int) -> bool:
        return -BAND <= i - j <= BAND + extra

    miss = [-(MISSING_BLANK_COST if blank[j] else MISSING_PRINTED_COST) for j in range(n)]
    NEG = -1e18
    best = np.full((m + 1, n + 1), NEG)
    move = np.zeros((m + 1, n + 1), dtype=np.int8)     # 1 match, 2 added, 3 missing
    best[0, 0] = 0.0
    for i in range(m + 1):
        for j in range(n + 1):
            if i == 0 and j == 0:
                continue
            candidates = []
            if i > 0 and j > 0 and in_band(i - 1, j - 1):
                candidates.append((best[i - 1, j - 1] + value(i - 1, j - 1), 1))
            if i > 0:
                candidates.append((best[i - 1, j] - ADDED_PAGE_COST, 2))
            if j > 0:
                candidates.append((best[i, j - 1] + miss[j - 1], 3))
            best[i, j], move[i, j] = max(candidates)

    matches: list[PageMatch] = []
    missing: list[int] = []
    i, j = m, n
    while i > 0 or j > 0:
        step = move[i, j]
        if step == 1:
            r, shift = (None, (0, 0)) if blank[j - 1] else scores(i - 1, j - 1)
            matches.append(PageMatch(i, j, r, shift))
            i, j = i - 1, j - 1
        elif step == 2:
            matches.append(PageMatch(i, None))
            i -= 1
        else:
            missing.append(j)
            j -= 1
    matches.reverse()
    missing.reverse()
    _move_out_of_order(matches, scores, blank, templates)
    return Alignment(matches, missing, float(best[m, n]))


def _move_out_of_order(matches: list[PageMatch], scores: _Scores, blank: list[bool],
                       templates: list[PageImage]) -> None:
    """The alignment keeps the exam's order, so a sheet scanned out of order
    comes back as a weak match to the page whose place it took.  Where that
    page matches another printed page strongly, move it there, and move the
    back that follows it along with it."""
    n = len(templates)

    def contested(match: PageMatch) -> bool:
        """Another page claims the same template page, and matches it better:
        typically the page moved there, leaving this one's true place empty."""
        return any(o is not match and o.template == match.template and (o.recall or 0) > match.recall
                   for o in matches)

    for _ in range(3):                      # a move can contest a page that has not moved yet
        changed = False
        previous_moved_to: int | None = None
        for match in matches:
            if previous_moved_to is not None and match.recall is None and match.template is not None:
                back = previous_moved_to + 1
                if back <= n and blank[back - 1] and match.template != back:
                    match.template, match.moved = back, True
                previous_moved_to = None
                continue
            previous_moved_to = None
            if match.recall is None or (match.recall >= MATCH_WEAK and not contested(match)):
                continue
            # Only pages with about as much print are candidates: an answer
            # page is little more than a header line, which a page with text
            # in the same place can contain.
            own_ink = templates[match.template - 1].body_ink
            best_j, best_r, best_shift = None, -1.0, (0, 0)
            for j in range(n):
                if blank[j] or j + 1 == match.template or templates[j].body_ink < 0.5 * own_ink:
                    continue
                r, shift = scores(match.scan - 1, j)
                if r is not None and r > best_r:
                    best_j, best_r, best_shift = j, r, shift
            if best_j is not None and best_r >= MATCH_STRONG and best_r >= match.recall + MOVE_MARGIN:
                match.template, match.recall, match.shift, match.moved = best_j + 1, best_r, best_shift, True
                previous_moved_to = match.template
                changed = True
        if not changed:
            break


# ------------------------------------------------------------------ scale


@dataclass
class ScanFit:
    """A scan's alignment, the pages it was made on, and the scale applied."""
    alignment: Alignment
    scans: list[PageImage]
    scale: float = 1.0


def fit_scale(scans: list[PageImage], templates: list[PageImage], alignment: Alignment) -> float:
    """The scale at which the matched text-heavy pages match best, or 1.0.

    Fitted on the pages the first alignment matched, the ones with the most
    print (the cover, problem statements): an answer page is one line, and a
    shift lines that up at any scale."""
    pairs = [(m.scan - 1, m.template - 1) for m in alignment.matches
             if m.template is not None and not templates[m.template - 1].blank]
    pairs.sort(key=lambda p: -templates[p[1]].body_ink)
    pairs = pairs[:SCALE_FIT_PAGES]
    if not pairs:
        return 1.0

    def mean_recall(scale: float) -> float:
        return float(np.mean([recall(scaled(scans[i], scale), templates[j])[0] or 0.0 for i, j in pairs]))

    if mean_recall(1.0) >= SCALE_GOOD_ENOUGH:
        return 1.0
    best = max(SCALES, key=mean_recall)
    fine = [round(float(best) + d, 4) for d in SCALE_REFINE]
    return max(fine, key=mean_recall)


def align_scan(scans: list[PageImage], templates: list[PageImage]) -> ScanFit:
    """``align``, then again at the scan's own scale if that aligns better.

    A scan printed shrunk to fit, or scanned at a slightly different size,
    matches its template's print only near the middle of each page: the
    order still comes out, but every page with text on it is weak.  The
    rescaled alignment is kept only when its score is higher."""
    first = align(scans, templates)
    scale = fit_scale(scans, templates, first)
    if scale == 1.0:
        return ScanFit(first, scans)
    rescaled = [scaled(s, scale) for s in scans]
    second = align(rescaled, templates)
    if second.score > first.score:
        return ScanFit(second, rescaled, scale)
    return ScanFit(first, scans)
