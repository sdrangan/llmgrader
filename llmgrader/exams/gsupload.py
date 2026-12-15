"""Upload the feedback zips to the GS exam feedback assignment, in a browser.

Gradescope has no API for an instructor to upload a submission for a
student, so this drives its web page with Playwright, in a visible browser
the instructor logs in to.  The login stays in a browser profile under
``~/.llmgrader/gradescope-browser``, outside any repository.

``inspect`` is the first step on a new Gradescope layout: it waits for the
instructor to open the upload dialog and records the dialog's structure,
with every text that could name a student scrambled to its shape ("Jane Doe
(jd1234@nyu.edu)" -> "Aaaa Aaa (aa9999@aaa.aaa)"), so an agent can read it.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

PROFILE_DIR = Path.home() / ".llmgrader" / "gradescope-browser"
GRADESCOPE = "https://www.gradescope.com/"

#: Words a Gradescope control may say.  A text made only of these is kept as
#: is; anything else is scrambled, since it may be a name.
UI_WORDS = set("""
a add all an and any assignment assignments back browse by cancel choose close code
course create delete download drag drop edit email export file files for from grade
grades graded here history import in manage member members name new no none not of
on or owner publish published regrade remove required review roster save search
select selected settings sid student students submission submissions submit the to
upload uploaded uploading view with your x
""".split())


def scramble(text: str) -> str:
    """Letters to a/A, digits to 9; punctuation and spacing kept."""
    return re.sub(r"[A-Z]", "A", re.sub(r"[a-z]", "a", re.sub(r"\d", "9", text)))


def safe_text(text: str) -> str:
    text = " ".join((text or "").split())
    if not text:
        return ""
    words = re.findall(r"[A-Za-z]+", text)
    if "@" not in text and not re.search(r"\d", text) and all(w.lower() in UI_WORDS for w in words):
        return text[:80]
    return scramble(text[:80])


#: Runs in the page: the structure of *root*, texts left raw for Python to
#: make safe (nothing leaves this process before safe_text).
_DUMP_JS = r"""
(root) => {
  const pick = ['id','name','type','role','class','aria-label','aria-labelledby','placeholder',
                'for','href','action','method','data-react-class','accept','multiple','value'];
  const out = [];
  const visible = el => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
  const want = 'button,a,input,select,option,label,form,textarea,[role],h1,h2,h3,h4,li,'+
               '[data-react-class],[class*=select],[class*=Select],[class*=dropdown],[class*=modal]';
  for (const el of root.querySelectorAll(want)) {
    const a = {};
    for (const k of pick) { const v = el.getAttribute(k); if (v !== null) a[k] = v; }
    let depth = 0; for (let p = el; p && p !== root; p = p.parentElement) depth++;
    out.push({tag: el.tagName.toLowerCase(), attrs: a, visible: visible(el), depth,
              text: (el.children.length === 0 || ['button','a','option','label','li'].includes(el.tagName.toLowerCase()))
                    ? (el.innerText || el.textContent || '').slice(0, 200) : ''});
  }
  return out;
}
"""


def _safe_attrs(attrs: dict) -> dict:
    out = {}
    for k, v in attrs.items():
        if k in ("value", "aria-label", "placeholder"):
            out[k] = safe_text(v)
        elif k == "href":
            out[k] = re.sub(r"\d+", "9", v)
        else:
            out[k] = v
    return out


def _snapshot(page, root_selector: str) -> list[dict]:
    root = page.query_selector(root_selector)
    if root is None:
        return []
    items = root.evaluate(_DUMP_JS)
    return [{"tag": i["tag"], "depth": i["depth"], "visible": i["visible"],
             "attrs": _safe_attrs(i["attrs"]), "text": safe_text(i["text"])} for i in items]


def _launch(p, headless: bool = False):
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    # no_viewport: the page follows the window, so a small screen can still
    # scroll to the bottom of Manage Submissions.
    return p.chromium.launch_persistent_context(str(PROFILE_DIR), headless=headless, no_viewport=True)


def inspect(out: Path, *, wait_s: int = 900, watch_s: int = 45) -> Path:
    """Open Gradescope; once a dialog with a file input is open, record it
    (and the page's controls) every few seconds for *watch_s*, so opening the
    student dropdown in that time is captured too."""
    from playwright.sync_api import sync_playwright

    print("A browser is opening. Log in to Gradescope, go to the exam feedback assignment's "
          "Manage Submissions, click Upload Submission, then open the student dropdown in the dialog.",
          flush=True)
    with sync_playwright() as p:
        ctx = _launch(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(GRADESCOPE)
        deadline = time.time() + wait_s
        found = False
        while time.time() < deadline and not found:
            if not ctx.pages:
                # Every tab closed, e.g. by a login popup flow: keep a tab open.
                try:
                    ctx.new_page().goto(GRADESCOPE)
                except Exception:
                    raise RuntimeError("the browser was closed before the upload dialog was opened")
            for candidate in list(ctx.pages):
                try:
                    if candidate.query_selector("input[type=file]"):
                        page, found = candidate, True
                        break
                except Exception:
                    pass
            time.sleep(2)
        if not found:
            ctx.close()
            raise TimeoutError("no upload dialog appeared")
        print("Upload dialog found; recording for "
              f"{watch_s} s -- open the student dropdown now.", flush=True)
        snaps = []
        end = time.time() + watch_s
        while time.time() < end:
            snaps.append({
                "t": round(watch_s - (end - time.time())),
                "url": re.sub(r"\d+", "9", page.url),
                "dialogs": [_snapshot(page, sel) for sel in
                            ("[role=dialog]", ".modal.in, .modal.show, .modal--open", "dialog[open]")],
                "page": _snapshot(page, "body"),
            })
            time.sleep(5)
        ctx.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snaps, indent=1), encoding="utf-8")
    print(f"Wrote {out}", flush=True)
    return out


# ------------------------------------------------------------------ upload
#
# Layout recorded with ``inspect`` on 2026-12-15 (Manage Submissions of a
# programming assignment, "Upload Submission" dialog):
#   - "Upload Submission" is ``a.js-submitAssignment`` in the bottom action bar;
#   - the file goes to a Dropzone area, ``.js-dropzone``;
#   - the student is a selectize type-ahead on ``input[name="submission[owner_id]"]``,
#     whose options live in JavaScript (``element.selectize.options``);
#   - ``button.js-submitCode`` uploads, and the page moves to the new submission.
# Students are named only inside this process: what it prints and returns
# carries anonymous ids, so an agent can read it.

UPLOAD_BUTTON = ".js-submitAssignment"  # an <a> in the bottom action bar
FORM = "form.js-submitCodeForm"
DROPZONE = ".js-dropzone"
PICKER = "input.js-studentPickerDropdown.selectized"
SUBMIT = "button.js-submitCode"

_OPTIONS_JS = r"""
(sel) => {
  const el = document.querySelector(sel);
  if (!el || !el.selectize) return null;
  const s = el.selectize;
  return Object.values(s.options).map(o => {
    const out = {value: String(o[s.settings.valueField])};
    out.texts = Object.values(o).filter(v => typeof v === 'string');
    out.label = String(o[s.settings.labelField] || '');
    return out;
  });
}
"""

_SET_JS = r"""
([sel, value]) => {
  const s = document.querySelector(sel).selectize;
  s.setValue(value);
  return String(s.getValue());
}
"""

#: All rows of the Manage Submissions table, from DataTables when it is
#: there (the table is paged), else from the rows on the page.
_ROWS_JS = r"""
() => {
  const strip = h => { const d = document.createElement('div'); d.innerHTML = h; return d.innerText.trim(); };
  const t = document.querySelector('table');
  if (!t) return [];
  if (window.jQuery && jQuery.fn.dataTable && jQuery.fn.dataTable.isDataTable(t)) {
    return jQuery(t).DataTable().rows().data().toArray()
      .map(r => (Array.isArray(r) ? r : Object.values(r)).map(c => strip(String(c))));
  }
  return [...t.querySelectorAll('tbody tr')].map(tr => [...tr.cells].map(c => c.innerText.trim()));
}
"""


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9@.]+", " ", (text or "").lower()).split())


@dataclass
class Target:
    anon_id: str
    name: str
    email: str
    zip_path: Path
    total: str = ""
    option: str = ""
    problem: str = ""


def match_options(targets: list["Target"], options: list[dict]) -> None:
    """Set each target's selectize option value, by email when an option
    carries one, else by the exact name; a name two options share is refused."""
    by_email: dict[str, list[str]] = {}
    by_name: dict[str, list[str]] = {}
    for o in options:
        for text in o["texts"]:
            for email in re.findall(r"[\w.+-]+@[\w.-]+", text):
                by_email.setdefault(email.lower(), []).append(o["value"])
        by_name.setdefault(_norm(o["label"]), []).append(o["value"])
    for t in targets:
        hits = by_email.get(t.email.lower(), []) if t.email else []
        if not hits:
            hits = by_name.get(_norm(t.name), [])
        hits = sorted(set(hits))
        if len(hits) == 1:
            t.option = hits[0]
        else:
            t.problem = "not in the student list" if not hits else f"{len(hits)} students match"


def targets_for(work, only: list[str] | None = None) -> list[Target]:
    import csv
    from .release import zip_name

    totals = {}
    scores = work.feedback / "scores.csv"
    if scores.exists():
        with scores.open(newline="", encoding="utf-8") as f:
            totals = {r["sid"]: r["total"] for r in csv.DictReader(f)}
    out = []
    for e in work.read_roster():
        if only and e.anon_id not in only:
            continue
        z = work.feedback / zip_name(e.name, e.sid, e.email)
        t = Target(e.anon_id, e.name, e.email, z, totals.get(e.sid, ""))
        if not z.exists():
            t.problem = "no feedback zip: run release"
        out.append(t)
    return out


def _wait_for(page, url: str, selector: str, wait_s: int) -> None:
    """Go to *url* and wait for *selector*.  While a login form is showing
    (a password box), wait for the instructor; on any other page that is not
    *url* -- the dashboard a login lands on, say -- go back to *url*."""
    page.goto(url)
    deadline = time.time() + wait_s
    told = False
    last_goto = time.time()
    while time.time() < deadline:
        try:
            if page.query_selector(selector):
                return
            on_login = page.query_selector("input[type=password]") is not None
        except Exception:  # navigating
            page.wait_for_timeout(1000)
            continue
        if on_login:
            if not told:
                print("Log in to Gradescope in the browser window; this waits for you.", flush=True)
                told = True
        elif not page.url.startswith(url) and time.time() - last_goto > 5:
            page.goto(url)
            last_goto = time.time()
        page.wait_for_timeout(2000)
    raise TimeoutError(f"{selector} did not appear at {url}")


_STATE_JS = r"""
([form, picker]) => {
  const f = document.querySelector(form);
  const owner = f ? f.querySelector('[name="submission[owner_id]"]') : null;
  const errs = [...document.querySelectorAll(
      '.dz-error-message, .form--error, .alert, [role=alert], .flash, .errorMessage, .js-errorMessage, .tiiAlert')]
    .filter(e => e.offsetWidth || e.offsetHeight).map(e => e.innerText.trim()).filter(Boolean);
  return {owner: owner ? owner.value : null,
          files: f ? f.querySelectorAll("[aria-label='Remove file']").length : 0,
          dialog_open: !!(f && (f.offsetWidth || f.offsetHeight)),
          errors: errs.slice(0, 5)};
}
"""


def _safe_for(text: str, t: "Target") -> str:
    """*text* as is if it holds no part of the student's name or email, else scrambled."""
    parts = [w.lower() for w in re.findall(r"[A-Za-z]{2,}", t.name)] + [t.email.lower()]
    low = (text or "").lower()
    if "@" in low or any(p and p in low for p in parts):
        return scramble(text)
    return text


def _pick_student(page, t: "Target") -> None:
    """Choose the student the way the instructor does -- click the box, type
    the name, click the entry -- so the dialog's own handlers run.  The entry
    is the one whose selectize value matched, so a shared name cannot pick
    the wrong student."""
    box = page.locator(f"{FORM} .selectize-input").first
    box.click()
    typed = page.locator(f"{FORM} .selectize-input input[type=text]").first
    typed.fill("")
    typed.type(t.name, delay=20)
    entry = page.locator(f".selectize-dropdown-content [data-value='{t.option}']").first
    try:
        entry.wait_for(state="visible", timeout=10_000)
    except Exception:
        # The name as Gradescope spells it may differ: fall back to the email.
        typed.fill("")
        typed.type(t.email or "", delay=20)
        entry.wait_for(state="visible", timeout=10_000)
    entry.click()
    got = page.evaluate("(sel) => String(document.querySelector(sel).selectize.getValue())", PICKER)
    if got != t.option:
        raise RuntimeError("the student could not be selected")


def _upload_one(page, url: str, t: Target, timeout_s: int) -> None:
    _wait_for(page, url, UPLOAD_BUTTON, 60)
    page.click(UPLOAD_BUTTON)
    page.wait_for_selector(FORM, state="visible", timeout=20_000)
    with page.expect_file_chooser(timeout=20_000) as chooser:
        page.click(DROPZONE)
    chooser.value.set_files(str(t.zip_path))
    page.wait_for_selector(f"{FORM} [aria-label='Remove file']", state="visible", timeout=20_000)
    _pick_student(page, t)
    state = page.evaluate(_STATE_JS, [FORM, PICKER])
    if state["owner"] != t.option or not state["files"]:
        raise RuntimeError(f"form not ready: student set={state['owner'] == t.option}, files={state['files']}")
    responses: list[str] = []

    def _on_response(r):
        if r.request.method == "POST":
            responses.append(f"POST {re.sub(r'[0-9]+', '9', r.url.split('?')[0])} -> {r.status}")
    page.on("response", _on_response)
    before = page.url
    page.locator(f"dialog[open] {SUBMIT}, {FORM} {SUBMIT}").first.click()
    try:
        # wait_for_url, not a sleep loop: in Playwright's sync API page.url
        # only updates during a Playwright call, so a loop of time.sleep
        # never sees the page move.
        try:
            page.wait_for_url(lambda u: u != before and re.search(r"/submissions/[0-9]+", u) is not None,
                              timeout=timeout_s * 1000)
            return
        except Exception:
            pass
        try:
            state = page.evaluate(_STATE_JS, [FORM, PICKER])
        except Exception:
            state = {}
        errors = [_safe_for(e, t)[:120] for e in state.get("errors", [])]
        raise TimeoutError(
            "the page did not move to the new submission; "
            f"url={re.sub(r'[0-9]+', '9', page.url)}; posts={responses or 'none'}; "
            f"dialog_open={state.get('dialog_open')}; files={state.get('files')}; errors={errors or 'none'}")
    finally:
        page.remove_listener("response", _on_response)


def submitted_scores(page, url: str) -> dict[str, str]:
    """Manage Submissions as {normalized name: score}."""
    _wait_for(page, url, "table", 60)
    rows = page.evaluate(_ROWS_JS)
    out = {}
    for r in rows:
        if len(r) >= 3:
            out[_norm(r[0])] = r[2]
    return out


def upload_all(work, assignment_url: str, *, only: list[str] | None = None, dry_run: bool = False,
               verify_only: bool = False, timeout_s: int = 120, wait_s: int = 900) -> dict:
    """Match, then upload, every selected student's zip; finally compare each
    student's score on Manage Submissions with scores.csv.  Returns counts and
    anonymous ids only."""
    from playwright.sync_api import sync_playwright

    url = assignment_url.rstrip("/")
    url = re.sub(r"/submissions$", "", url) + "/submissions"
    targets = targets_for(work, only)
    report = {"selected": len(targets), "uploaded": [], "failed": {}, "unmatched": {},
              "score_mismatch": {}, "not_listed": []}
    with sync_playwright() as p:
        ctx = _launch(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        if not verify_only:
            _wait_for(page, url, UPLOAD_BUTTON, wait_s)
            page.click(UPLOAD_BUTTON)
            page.wait_for_selector(FORM, state="visible", timeout=20_000)
            options = page.evaluate(_OPTIONS_JS, PICKER) or []
            if not options:
                ctx.close()
                raise RuntimeError("the upload dialog's student list is empty or has changed: run inspect")
            match_options([t for t in targets if not t.problem], options)
            report["options"] = len(options)
            for t in targets:
                if t.problem:
                    report["unmatched"][t.anon_id] = t.problem
            ready = [t for t in targets if not t.problem]
            print(f"{len(ready)} of {len(targets)} matched to a student in the dialog "
                  f"({len(options)} students listed).", flush=True)
            if not dry_run:
                for k, t in enumerate(ready, 1):
                    try:
                        _upload_one(page, url, t, timeout_s)
                        report["uploaded"].append(t.anon_id)
                        print(f"  [{k}/{len(ready)}] {t.anon_id} uploaded", flush=True)
                    except Exception as exc:  # noqa: BLE001 -- reported, the rest go on
                        msg = str(exc).splitlines()[0][:600]
                        report["failed"][t.anon_id] = msg
                        print(f"  [{k}/{len(ready)}] {t.anon_id} FAILED: {msg}", flush=True)
        if not dry_run:
            time.sleep(0 if verify_only else 5)
            listed = submitted_scores(page, url)
            for t in targets:
                if t.problem and not verify_only:
                    continue
                score = listed.get(_norm(t.name))
                if score is None:
                    report["not_listed"].append(t.anon_id)
                elif t.total and score not in ("", "-") and float(score) != float(t.total):
                    report["score_mismatch"][t.anon_id] = f"Gradescope {score}, expected {t.total}"
        ctx.close()
    return report


if __name__ == "__main__":  # python -m llmgrader.exams.gsupload inspect OUT
    import sys
    if len(sys.argv) >= 3 and sys.argv[1] == "inspect":
        inspect(Path(sys.argv[2]))
    else:
        print("usage: python -m llmgrader.exams.gsupload inspect OUT.json")
