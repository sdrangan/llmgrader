"""llmgrader_exam: grade a scanned paper exam.  See plans/scanned_exam_grading.md.

    llmgrader_exam strip   --export <gradescope export> --unit exam.xml --template exam_duplex.pdf --work W
    llmgrader_exam split   --work W --dry-run          # lays out the pages, estimates routing
    llmgrader_exam split   --work W                    # one cheap model call per exam
    llmgrader_exam grade   --work W --dry-run          # counts the calls and estimates the cost
    llmgrader_exam grade   --work W                    # costs money
    llmgrader_exam review  --work W                    # writes W/review.html
    llmgrader_exam release --work W                    # writes W/feedback/<first>_<last>_<netid>_submission.zip
    llmgrader_exam upload  --work W --assignment <url> --dry-run   # matches students, uploads nothing
    llmgrader_exam upload  --work W                    # uploads every zip in a browser you log in to
    llmgrader_exam download --work W --exam <id>       # one student's original scan, then strip it
    llmgrader_exam status  --work W

``strip`` records the unit, the template and its page map in ``W/exam.json``,
so later steps need only ``--work``.  ``pagemap`` and ``synth`` are helpers:
the page map of an exam printed before ``create_qfile`` wrote one, and a
synthetic export (no student in it) to try the pipeline on.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _say(text: str = "") -> None:
    print(text, flush=True)


# ----------------------------------------------------------------- config


def _default_pagemap_path(template: Path) -> Path:
    stem = template.name[:-len("_duplex.pdf")] if template.name.endswith("_duplex.pdf") else template.stem
    return template.with_name(stem + "_pagemap.json")


def _load_page_map(unit: Path, template: Path, pagemap: Path | None, print_id: str | None):
    from llmgrader.exams.pagemap import PageMap, page_map_for_unit

    path = pagemap or _default_pagemap_path(template)
    if path.exists():
        return PageMap.read(path)
    _say(f"No page map at {path}; building it from the template.")
    return page_map_for_unit(unit, template, print_id=print_id, duplex_input=True)


class Exam:
    """What W/exam.json records."""

    def __init__(self, work: Path):
        from llmgrader.exams.pagemap import PageMap
        from llmgrader.exams.workdir import WorkDir

        path = work / "exam.json"
        if not path.exists():
            sys.exit(f"{path} not found: run `llmgrader_exam strip` first.")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.work = WorkDir(work)
        self.unit = Path(data["unit"])
        self.template = Path(data["template"])
        self.page_map = PageMap.from_dict(data["page_map"])
        self.export = Path(data["export"]) if data.get("export") else None

    @staticmethod
    def record(work: Path, unit: Path, template: Path, page_map, export: Path | None = None) -> None:
        work.mkdir(parents=True, exist_ok=True)
        from dataclasses import asdict

        data = {
            "unit": str(unit.resolve()),
            "template": str(template.resolve()),
            "page_map": asdict(page_map),
        }
        if export is not None:
            data["export"] = str(export.resolve())
        (work / "exam.json").write_text(json.dumps(data, indent=2), encoding="utf-8")


def _gradescope_config(work) -> dict:
    """W/gradescope.json: the feedback assignment's URL (``assignment_url``)
    and the exam assignment's (``exam_assignment_url``)."""
    path = work.root / "gradescope.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _save_gradescope_config(work, **values) -> None:
    """Merge *values* into W/gradescope.json, keeping every other key."""
    data = _gradescope_config(work)
    data.update(values)
    (work.root / "gradescope.json").write_text(json.dumps(data, indent=1), encoding="utf-8")


class _Unit:
    """UnitQuestions inside a RunEnvironment, closed on exit."""

    def __init__(self, unit_path: Path):
        self.unit_path = unit_path

    def __enter__(self):
        from llmgrader.exams.grade import UnitQuestions
        from llmgrader.services.gradetests import RunEnvironment

        self.env = RunEnvironment()
        try:
            return UnitQuestions(self.unit_path, self.env)
        except Exception:
            self.env.close()
            raise

    def __exit__(self, *exc):
        self.env.close()


def _select(work, tokens, ids=None) -> list[str]:
    from llmgrader.exams.workdir import ExamSelectError

    try:
        return work.select(tokens, ids)
    except ExamSelectError as exc:
        sys.exit(str(exc))


def _chosen(work, args, ids=None) -> list[str]:
    """The exams ``--exam`` or ``--sample`` picks, among *ids* (default: the split ones).

    A sample is drawn from every stripped exam, not from *ids*, so ``--sample 10``
    names the same ten exams at split, grade and card, however many are split."""
    from llmgrader.exams.workdir import ExamSelectError

    ids = work.split_ids() if ids is None else ids
    if getattr(args, "sample", None):
        if args.exam:
            sys.exit("Give --exam or --sample, not both.")
        try:
            picked = work.sample(args.sample, work.anon_ids() or ids)
        except ExamSelectError as exc:
            sys.exit(str(exc))
        return [i for i in picked if i in ids]
    return _select(work, args.exam, ids)


# ----------------------------------------------------------------- commands


def cmd_pagemap(args) -> int:
    from llmgrader.exams.pagemap import page_map_for_unit

    template = Path(args.template)
    pm = page_map_for_unit(args.unit, template, print_id=args.print_id, duplex_input=True)
    out = Path(args.out) if args.out else _default_pagemap_path(template)
    pm.write(out)
    _say(f"{out}: {pm.page_count} pages")
    for q in pm.questions:
        _say(f"  Problem {q.number}, {q.qtag}: template pages {q.pages} ({pm.printed_label(q.number)})")
    _say(f"  cover {pm.cover_pages}, extra {pm.extra_pages}")
    return 0


def cmd_synth(args) -> int:
    from llmgrader.exams.pagemap import ANSWER
    from llmgrader.exams.synthetic import build_export

    template = Path(args.template)
    pm = _load_page_map(Path(args.unit), template, None, args.print_id)
    answer_pages = [p.index for p in pm.pages if p.role == ANSWER]
    out = build_export(template, args.out, answer_pages=answer_pages, seed=args.seed)
    _say(f"Wrote a synthetic export (four made-up students) to {out}")
    return 0


def cmd_strip(args) -> int:
    from llmgrader.exams.strip import strip_export
    from llmgrader.exams.workdir import WorkDir

    unit, template, work = Path(args.unit), Path(args.template), Path(args.work)
    pm = _load_page_map(unit, template, Path(args.pagemap) if args.pagemap else None, args.print_id)
    Exam.record(work, unit, template, pm, export=Path(args.export))
    results = strip_export(args.export, template, pm, WorkDir(work),
                           scanner_lead=args.scanner_lead, scanner_trail=args.scanner_trail, exams=args.exam)
    refused = [r for r in results if r.anon_id is None]
    _say(f"Anonymized {len(results) - len(refused)} of {len(results)} scans into {work / 'anon'}.")
    by_added: dict[tuple[int, int], list[str]] = {}
    for r in results:
        by_added.setdefault(r.added, []).append(r.submission)
    for (front, back), subs in sorted(by_added.items(), key=lambda kv: -len(kv[1])):
        which = f"{len(subs)} scans" if len(subs) > 3 else ", ".join(subs)
        _say(f"  Dropped {front} page(s) before and {back} after the scan: {which}")
    for r in results:
        for note in r.problems:
            _say(f"  REFUSED {r.submission}: {note}")
        for note in r.warnings:
            _say(f"  {r.submission} ({r.anon_id}): {note}")
    _say(f"The roster map is {WorkDir(work).roster_path}: keep it private.")
    return 1 if refused else 0


def cmd_split(args) -> int:
    from llmgrader.exams import route as R
    from llmgrader.exams.split import Router, lay_out_all, route_all
    from llmgrader.services.models import DEFAULT_MODEL_SIMPLE, default_provider_only

    from llmgrader.exams.overrides import read_overrides, write_overrides_template
    from llmgrader.exams.split import assemble_all

    model = args.model or DEFAULT_MODEL_SIMPLE
    problem = None if args.no_llm else default_provider_only([model], "llmgrader_exam split")
    if problem:
        sys.exit(problem)

    exam = Exam(Path(args.work))
    w = exam.work
    ids = _chosen(w, args, w.anon_ids())
    # Read before anything is paid for: a mistake in the file stops the run.
    from llmgrader.exams.overrides import OverrideError
    try:
        overrides = read_overrides(w, {q.number for q in exam.page_map.questions})
    except OverrideError as exc:
        sys.exit(str(exc))
    layouts = lay_out_all(w, exam.template, exam.page_map, dpi=args.dpi, only=ids)
    pages = [len(l.routable()) for l in layouts]
    if args.no_llm:
        _say(f"Laid out {len(layouts)} exams; placing pages by position only (--no-llm).")
    else:
        _say(f"Laid out {len(layouts)} exams; {sum(pages)} non-blank pages to route, "
             f"one call per exam, model {model}.")
        if args.dry_run:
            usd = R.estimate_cost(model, pages)
            _say("Estimated cost: " + (f"${usd:.2f} at most (rough: ~1400 tokens a page; cached "
                                       "exams cost nothing)" if usd is not None else "unknown for this model"))
            return 0

    routings = {}
    if not args.no_llm:
        with _Unit(exam.unit) as unit:
            questions = {q.qtag: unit.question(q.qtag) for q in exam.page_map.questions}
        problems_text = R.exam_text(exam.page_map, questions)
        call = R.make_openai_router(model=model, api_key=args.api_key or os.environ.get("OPENAI_API_KEY"),
                                    timeout=args.timeout)
        router = Router(model, call, problems_text, {q.number for q in exam.page_map.questions},
                        reroute=args.reroute, jobs=args.jobs)

        def progress(layout, result):
            if isinstance(result, Exception):
                _say(f"  {layout.anon_id}: routing FAILED: {type(result).__name__}: {result}")
            else:
                how = "cached" if result.cached else f"{result.tokens_in} in / {result.tokens_out} out tokens"
                _say(f"  {layout.anon_id}: routed {len(result.pages)} pages ({how})")

        routings = route_all(w, layouts, router, progress)

    results = assemble_all(w, layouts, routings, overrides, extra=args.extra)
    flagged = 0
    for r in results:
        notes = r.flags + [f"P{q.number}: {f}" for q in r.questions for f in q.flags]
        flagged += bool(notes)
        pages_out = ", ".join(f"P{q.number} {len(q.images)}p" for q in r.questions)
        _say(f"{r.anon_id}: {r.pages_in} pages -> {pages_out}")
        for note in notes:
            _say(f"    {note}")
        for note in r.notes + [n for q in r.questions for n in q.notes]:
            _say(f"    {note}")
    spent = [x for x in routings.values() if not isinstance(x, Exception) and not x.cached]
    if spent:
        from llmgrader.services.gradetests import price_call
        from llmgrader.services.models import get_spec
        spec = get_spec(model)
        if spec is not None:
            usd = sum(price_call(spec, x.tokens_in, x.tokens_out)[0] for x in spent)
            _say(f"Routing: {len(spent)} calls, {sum(x.tokens_in for x in spent)} tokens in, "
                 f"{sum(x.tokens_out for x in spent)} out, about ${usd:.3f}.")
    failed = sum(isinstance(x, Exception) for x in routings.values())
    _say(f"Split {len(results)} exams; {flagged} with flags (they head the review page)."
         + (f" Routing failed for {failed}: run split again to retry." if failed else ""))
    _say(f"Scan report: {w.report_path}")
    made = write_overrides_template(w)
    _say(f"Corrections: {w.overrides_path}" + (" (created, empty)" if made else
                                                f" ({sum(len(v) for v in overrides.values())} applied)"))
    return 1 if failed else 0


def cmd_grade(args) -> int:
    from llmgrader.exams.grade import estimate_cost, execute, plan

    exam = Exam(Path(args.work))
    with _Unit(exam.unit) as unit:
        only = _chosen(exam.work, args)
        if args.sample:
            _say(f"Sample of {len(only)}: {' '.join(only)}")
        run = plan(exam.work, unit, model=args.model, regrade=args.regrade, stale=args.stale,
                   only=only, questions=args.question)
        pages = sum(len(t.images) for t in run.tasks)
        models = sorted({t.model for t in run.tasks})
        _say(f"{len(run.tasks)} grading calls ({pages} page images), {run.skipped} already graded; "
             f"model(s): {', '.join(models) or '-'}")
        if run.stale:
            _say(f"{run.stale} of the graded ones were graded before the question or rubric last "
                 f"changed; --stale regrades them.")
        warned = [x for x in run.tasks if x.scan_status in ("check", "missing")]
        if warned:
            _say(f"Scan warnings on {len(warned)} of them (status check or missing; see "
                 f"{exam.work.report_path.name}): " + ", ".join(f"{x.anon_id} P{x.number} {x.scan_status}"
                                                               for x in warned[:12])
                 + (" ..." if len(warned) > 12 else ""))
        if args.dry_run or args.cost:
            usd = estimate_cost(run, unit)
            _say("Estimated cost: " + (f"${usd:.{2 if usd >= 1 else 3}f} (rough: images at ~1400 "
                                       "tokens a page)" if usd is not None else "unknown for this model"))
        if args.dry_run or not run.tasks:
            return 0
        if args.max_calls is not None and len(run.tasks) > args.max_calls:
            _say(f"Refusing: {len(run.tasks)} calls is more than --max-calls {args.max_calls}.")
            return 1

        def progress(task, entry):
            g = entry["grade"]
            score = "error" if g.get("result") == "error" and not g.get("rubric_eval") \
                else f"{float(g.get('points') or 0):g}/{float(g.get('max_points') or 0):g}"
            _say(f"  {task.anon_id} P{task.number}: {score} ({entry['seconds']}s)")

        from llmgrader.exams.grade import ExamGradeError
        try:
            execute(run, exam.work, unit, api_key=args.api_key,
                    timeout=args.timeout, jobs=args.jobs, progress=progress)
        except ExamGradeError as exc:
            sys.exit(str(exc))
    for e in run.errors:
        _say(f"ERROR {e}")
    if run.spent:
        from llmgrader.exams.grade import spent_usd
        usd = spent_usd(run)
        _say(f"Spent: {len(run.spent)} calls, {sum(x[1] for x in run.spent)} tokens in, "
             f"{sum(x[2] for x in run.spent)} out, "
             + (f"about ${usd:.3f}." if usd is not None else "cost unknown for this model."))
    _say(f"Graded {len(run.tasks) - len(run.errors)} of {len(run.tasks)}. Next: llmgrader_exam review")
    return 1 if run.errors else 0


def cmd_review(args) -> int:
    from llmgrader.exams.review import write_review

    exam = Exam(Path(args.work))
    with _Unit(exam.unit) as unit:
        path = write_review(exam.work, unit)
    _say(f"Wrote {path}")
    return 0


def cmd_card(args) -> int:
    from llmgrader.exams.card import write_cards

    exam = Exam(Path(args.work))
    with _Unit(exam.unit) as unit:
        try:
            path, n = write_cards(exam.work, unit, exams=_chosen(exam.work, args),
                                  questions=args.question,
                                  out=Path(args.out) if args.out else None)
        except FileNotFoundError as exc:
            sys.exit(str(exc))
    _say(f"Wrote {n} card{'s' if n != 1 else ''} to {path}")
    return 0


def cmd_tally(args) -> int:
    from llmgrader.exams.tally import format_tally, tally

    exam = Exam(Path(args.work))
    with _Unit(exam.unit) as unit:
        try:
            tallies = tally(exam.work, unit, exams=_chosen(exam.work, args), questions=args.question)
        except FileNotFoundError as exc:
            sys.exit(str(exc))
    for line in format_tally(tallies):
        _say(line)
    return 0


def cmd_release(args) -> int:
    from llmgrader.exams.release import release_all
    from llmgrader.services.signing import private_key_from_env

    exam = Exam(Path(args.work))
    key = None if args.unsigned else private_key_from_env()
    if not key and not args.unsigned:
        _say("LLMGRADER_PRIVATE_KEY is not set. The exam feedback autograder refuses unsigned "
             "feedback; set the key, or pass --unsigned for a test against an unsigned autograder.")
        return 1
    with _Unit(exam.unit) as unit:
        released = release_all(exam.work, unit, exam.page_map, private_key=key,
                               only=_select(exam.work, args.exam, exam.work.split_ids()),
                               page_mode=args.pages)
    ok = [r for r in released if r.zip_path]
    _say(f"Wrote {len(ok)} feedback submissions to {exam.work.feedback}"
         + (" (UNSIGNED)" if not key else ""))
    # By anonymous id only: this output is read by agents, and the names are
    # in the zips' file names and scores.csv, which the instructor opens.
    for r in released:
        if r.problems:
            _say(f"  NOT RELEASED {r.anon_id}: {'; '.join(r.problems)}")
    _say(f"Totals, with names: {exam.work.feedback / 'scores.csv'}")
    return 0 if len(ok) == len(released) else 1


def cmd_upload(args) -> int:
    from llmgrader.exams.gsupload import inspect, upload_all

    exam = Exam(Path(args.work))
    if args.inspect:
        inspect(Path(args.inspect))
        return 0
    url = args.assignment or _gradescope_config(exam.work).get("assignment_url")
    if not url:
        _say("Give --assignment: the feedback assignment's URL, "
             "https://www.gradescope.com/courses/<course>/assignments/<assignment>.")
        return 1
    if args.assignment:
        _save_gradescope_config(exam.work, assignment_url=url)
    only = _select(exam.work, args.exam, exam.work.anon_ids()) if args.exam else None
    report = upload_all(exam.work, url, only=only, dry_run=args.dry_run, verify_only=args.verify)
    # Anonymous ids only: names stay in the browser and the zips' file names.
    for key in ("unmatched", "failed", "score_mismatch"):
        for anon_id, why in report.get(key, {}).items():
            _say(f"  {key.upper().replace('_', ' ')} {anon_id}: {why}")
    for anon_id in report.get("not_listed", []):
        _say(f"  NOT LISTED on Manage Submissions: {anon_id}")
    if args.dry_run:
        _say("Dry run: nothing uploaded.")
    elif not args.verify:
        _say(f"Uploaded {len(report['uploaded'])} of {report['selected']}. Scores appear once the "
             "autograder has run; check them later with --verify.")
    else:
        bad = len(report["score_mismatch"]) + len(report["not_listed"])
        _say(f"Verified {report['selected']} students: {bad} with a missing or different score.")
    problems = report["unmatched"] or report["failed"] or (args.verify and (report["score_mismatch"]
                                                                            or report["not_listed"]))
    return 1 if problems else 0


def _download_targets(work, export: Path, tokens: list[str]) -> list[str]:
    """Submission ids for ``download --exam``: a token naming a file of the
    export is taken as it is (a scan strip refused has no anonymous id); any
    other is matched like every --exam, and its exams' submission ids used."""
    index = work.read_index()
    out: list[str] = []
    for token in tokens:
        if (export / f"{token}.pdf").exists():
            hits = [token]
        else:
            hits = [index[i] for i in _select(work, [token], work.anon_ids()) if i in index]
        out += [h for h in hits if h not in out]
    return out


def cmd_download(args) -> int:
    from llmgrader.exams import gsdownload as D
    from llmgrader.exams.strip import strip_export

    exam = Exam(Path(args.work))
    export = Path(args.export) if args.export else exam.export
    if export is None:
        _say("Give --export: the Gradescope exam assignment's export directory.")
        return 1
    if not export.is_dir():
        _say(f"{export}: no such directory.")
        return 1
    config = _gradescope_config(exam.work)
    try:
        url = args.assignment or config.get("exam_assignment_url") \
            or D.exam_assignment_url(export, config.get("assignment_url"))
        if url:
            D.parse_assignment_url(url)
    except D.DownloadError as exc:
        _say(str(exc))
        return 1
    if not url:
        _say("Give --assignment: the exam assignment's URL (the one with the scans), "
             "https://www.gradescope.com/courses/<course>/assignments/<assignment>.")
        return 1
    if url != config.get("exam_assignment_url"):
        _save_gradescope_config(exam.work, exam_assignment_url=url)
    submissions = _download_targets(exam.work, export, args.exam)
    _say(f"Exam assignment: {url}")
    if args.dry_run:
        for s in submissions:
            _say(f"  {s}: {D.submission_url(url, s)}")
        _say("Dry run: nothing downloaded.")
        return 0

    report = D.download_originals(export, url, submissions)
    for s, old in report.replaced.items():
        _say(f"  {s}: the export's file is now {old}")
    for s, why in report.failed.items():
        _say(f"  FAILED {s}: {why}")
    _say(f"Downloaded {len(report.downloaded)} of {len(submissions)} into {export}.")
    if not report.downloaded:
        return 1

    results = strip_export(export, exam.template, exam.page_map, exam.work, exams=report.downloaded)
    refused = [r for r in results if r.anon_id is None]
    for r in results:
        front, back = r.added
        state = "REFUSED: " + "; ".join(r.problems) if r.anon_id is None else \
            f"{r.anon_id}, {r.pages_out} pages ({front} + {back} dropped)"
        _say(f"  strip {r.submission}: {state}")
        for note in r.warnings:
            _say(f"    {note}")
    ids = " ".join(r.anon_id for r in results if r.anon_id)
    if ids:
        work_arg = f'"{args.work}"' if " " in str(args.work) else str(args.work)
        _say(f"Next (one cheap routing call per exam): llmgrader_exam split --work {work_arg} "
             f"--exam {ids} --reroute")
    return 1 if refused or report.failed else 0


def cmd_status(args) -> int:
    from llmgrader.exams.grade import is_ungraded, read_grades

    exam = Exam(Path(args.work))
    w = exam.work
    n_q = len(exam.page_map.questions)
    graded = sum(
        sum(not is_ungraded(e) for e in read_grades(w.grades / f"{i}.json")["questions"].values())
        for i in w.split_ids()
    )
    _say(f"exam: {exam.page_map.unit_id} ({exam.unit})")
    _say(f"anonymized: {len(w.anon_ids())}   split: {len(w.split_ids())}   "
         f"graded: {graded} of {len(w.split_ids()) * n_q} questions")
    _say(f"review: {'yes' if w.review_path.exists() else 'no'}   "
         f"released: {len(list(w.feedback.glob('*.zip'))) if w.feedback.exists() else 0}")
    return 0


# ----------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="llmgrader_exam", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("pagemap", help="write the page map of an already-printed exam")
    p.add_argument("--unit", required=True)
    p.add_argument("--template", required=True, help="the ..._duplex.pdf")
    p.add_argument("--print-id", default=None)
    p.add_argument("--out", default=None)
    p.set_defaults(fn=cmd_pagemap)

    p = sub.add_parser("synth", help="write a synthetic Gradescope export to try the pipeline on")
    p.add_argument("--unit", required=True)
    p.add_argument("--template", required=True)
    p.add_argument("--print-id", default=None)
    p.add_argument("--out", required=True)
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(fn=cmd_synth)

    p = sub.add_parser("strip", help="the cover stripper: anonymous scans and the private roster map")
    p.add_argument("--export", required=True, help="the Gradescope exam assignment's export directory")
    p.add_argument("--unit", required=True)
    p.add_argument("--template", required=True, help="the ..._duplex.pdf the exam was printed from")
    p.add_argument("--pagemap", default=None, help="default: beside the template")
    p.add_argument("--print-id", default=None)
    p.add_argument("--work", required=True)
    p.add_argument("--scanner-lead", type=int, default=None,
                   help="pages to drop at the front; default: found in each PDF (Gradescope's "
                        "summary page, which has no scanned image)")
    p.add_argument("--scanner-trail", type=int, default=None,
                   help="pages to drop at the back; default: found in each PDF")
    p.add_argument("--exam", nargs="+", default=None, metavar="ID",
                   help="only exams whose file name contains one of "
                        "these, e.g. --exam 124 568; default: all")
    p.set_defaults(fn=cmd_strip)

    p = sub.add_parser("split", help="the LLM exam parser: pages per question (routing costs a little; --dry-run first)")
    p.add_argument("--work", required=True)
    p.add_argument("--dpi", type=int, default=110)
    p.add_argument("--extra", choices=["flag", "attach"], default="flag",
                   help="writing on the extra pages: flag it, or also attach it to every question")
    p.add_argument("--exam", nargs="+", default=None, metavar="ID",
                   help="only exams whose file name (submission id) or anonymous id contains one of "
                        "these, e.g. --exam 124 568; default: all")
    p.add_argument("--sample", default=None, metavar="N",
                   help="a fixed pseudo-random N exams (3) or share (50%%); a larger sample holds "
                        "every smaller one")
    p.add_argument("--model", default=None, help="the router's model (default: the simple tier's)")
    p.add_argument("--no-llm", action="store_true", help="place pages by position only; no model call")
    p.add_argument("--dry-run", action="store_true", help="lay out the pages and estimate the routing cost")
    p.add_argument("--reroute", action="store_true", help="call the router again even where it is cached")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--timeout", type=float, default=180.0)
    p.add_argument("--api-key", default=None, help="default: $OPENAI_API_KEY")
    p.set_defaults(fn=cmd_split)

    p = sub.add_parser("grade", help="the LLM exam grader (costs money; --dry-run first)")
    p.add_argument("--work", required=True)
    p.add_argument("--model", default=None, help="default: each question's preferred_model")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--timeout", type=float, default=120.0)
    p.add_argument("--api-key", default=None, help="default: $OPENAI_API_KEY, or $ANTHROPIC_API_KEY for a Claude model")
    p.add_argument("--dry-run", action="store_true", help="count the calls and estimate the cost")
    p.add_argument("--cost", action="store_true", help="print the estimate before grading")
    p.add_argument("--max-calls", type=int, default=None, help="refuse a run with more calls")
    p.add_argument("--regrade", action="store_true", help="grade again what is already graded")
    p.add_argument("--stale", action="store_true",
                   help="grade again only what was graded before its question or rubric changed")
    p.add_argument("--sample", default=None, metavar="N",
                   help="a fixed pseudo-random N exams (3) or share (50%%); a larger sample holds "
                        "every smaller one, so growing it grades only the new exams")
    p.add_argument("--exam", nargs="+", default=None, metavar="ID",
                   help="only exams whose file name (submission id) or anonymous id contains one of "
                        "these, e.g. --exam 124 568; default: all")
    p.add_argument("--question", nargs="*", type=int, default=None, help="problem numbers")
    p.set_defaults(fn=cmd_grade)

    p = sub.add_parser("review", help="write review.html: every grade, riskiest first")
    p.add_argument("--work", required=True)
    p.set_defaults(fn=cmd_review)

    p = sub.add_parser("card", help="write cards.html: chosen grades, pages embedded, for any screen")
    p.add_argument("--work", required=True)
    p.add_argument("--exam", nargs="+", default=None, metavar="ID",
                   help="only exams whose file name (submission id) or anonymous id contains one of "
                        "these, e.g. --exam 124 568; default: all")
    p.add_argument("--sample", default=None, metavar="N",
                   help="a fixed pseudo-random N exams (3) or share (50%%); a larger sample holds "
                        "every smaller one, so growing it grades only the new exams")
    p.add_argument("--question", nargs="*", type=int, default=None, help="problem numbers; default: all")
    p.add_argument("--out", default=None, help="default: W/cards.html")
    p.set_defaults(fn=cmd_card)

    p = sub.add_parser("tally", help="how many exams lost each rubric item: counts and ids, no evidence")
    p.add_argument("--work", required=True)
    p.add_argument("--exam", nargs="+", default=None, metavar="ID",
                   help="any part of the file names or anonymous ids")
    p.add_argument("--sample", default=None, metavar="N",
                   help="a fixed pseudo-random sample: a count, or a share such as 50%%")
    p.add_argument("--question", nargs="*", type=int, default=None, help="problem numbers; default: all")
    p.set_defaults(fn=cmd_tally)

    p = sub.add_parser("release", help="write the signed feedback submissions, one per student")
    p.add_argument("--work", required=True)
    p.add_argument("--unsigned", action="store_true", help="for testing against an unsigned autograder")
    p.add_argument("--exam", nargs="+", default=None, metavar="ID",
                   help="only exams whose file name (submission id) or anonymous id contains one of "
                        "these, e.g. --exam 124 568; default: all")
    p.add_argument("--pages", choices=("bilevel", "gray4", "png"), default="bilevel",
                   help="how the pages are embedded in the cards: 1-bit black and white (default, "
                        "smallest), four gray levels, or the split's grayscale PNG. Gradescope shows "
                        "a broken image when results.json is large; the PDFs under Code stay full quality")
    p.set_defaults(fn=cmd_release)

    p = sub.add_parser("upload", help="upload the feedback zips to the GS exam feedback assignment, "
                                      "in a browser you log in to")
    p.add_argument("--work", required=True)
    p.add_argument("--assignment", default=None, metavar="URL",
                   help="the feedback assignment, https://www.gradescope.com/courses/<c>/assignments/<a>; "
                        "saved in W/gradescope.json for later runs")
    p.add_argument("--exam", nargs="+", default=None, metavar="ID",
                   help="only these anonymous ids or submission ids; default: every student")
    p.add_argument("--dry-run", action="store_true",
                   help="open the upload dialog and match every student, but upload nothing")
    p.add_argument("--verify", action="store_true",
                   help="upload nothing; compare each student's score on Manage Submissions with scores.csv")
    p.add_argument("--inspect", default=None, metavar="OUT.json",
                   help="record the upload dialog's structure, names scrambled, for when Gradescope changes")
    p.set_defaults(fn=cmd_upload)

    p = sub.add_parser("download", help="download students' original scans from the GS exam assignment, "
                                        "in a browser you log in to, and strip them")
    p.add_argument("--work", required=True)
    p.add_argument("--exam", nargs="+", required=True, metavar="ID",
                   help="anonymous ids or submission ids, e.g. --exam xed18e3")
    p.add_argument("--export", default=None,
                   help="the exam assignment's export directory; default: the one strip recorded")
    p.add_argument("--assignment", default=None, metavar="URL",
                   help="the exam assignment (the scans), https://www.gradescope.com/courses/<c>/assignments/<a>; "
                        "default: from the export folder's name and the feedback assignment's course; "
                        "saved in W/gradescope.json")
    p.add_argument("--dry-run", action="store_true", help="print the submission pages; open no browser")
    p.set_defaults(fn=cmd_download)

    p = sub.add_parser("status", help="how far the exam has got")
    p.add_argument("--work", required=True)
    p.set_defaults(fn=cmd_status)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
