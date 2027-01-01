"""``grade``, ``copy_grades`` and ``submit``: the portal grades the answers, and makes what Gradescope takes.

It sends what the student would send from the page, so a grade is the same whichever was used. Everything that
is free to check is checked first, and nothing is graded twice unless it is asked for.
"""
from __future__ import annotations

import os
import sys
import time
from argparse import Namespace
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import feedback, keys, lab, repo
from .answers import GITHUB_TOKEN, UNKNOWN, Ready, github_token, look
from .common import Stop, show, shown
from .grades import FEEDBACK, KEPT, ZIP, Grades, make_final, number, submission
from .portal import NO_KEY, Portal, PortalError
from .responses import FOLDER, MAX_TIMEOUT
from .rules import RESPONSES
from .work import LAB, PROJECT, UPGRADE, Question, Work, is_work, open_work

TIERS = ("simple", "standard", "complex")
POLL = 1.0                  # seconds between two questions to the portal
LOST = 90.0                 # seconds without an answer from the portal, before giving up on it
CACHED = 300                # seconds for which GitHub may still give out the files of before a push
#: What a grade is, and what the portal signed.
GRADE = ("result", "points", "max_points", "feedback", "full_explanation", "signed")


@dataclass
class Task:
    """One paid grade, as it would be."""
    question: Question
    ready: Ready
    model: dict
    wanted: str             # the model that the student named, or ""
    timeout: float
    token: dict | None = None
    payer: str = "not a key of yours"

    @property
    def qtag(self) -> str:
        return self.question.qtag

    @property
    def label(self) -> str:
        return self.question.label or "all"

    @property
    def title(self) -> str:
        return self.question.title


def hidden() -> tuple[str, ...]:
    return (*keys.secrets(), os.environ.get(GITHUB_TOKEN, "").strip())


def main(a: Namespace) -> int:
    if a.timeout is not None and not 1 <= a.timeout <= MAX_TIMEOUT:
        raise Stop(f"--timeout is in seconds, from 1 to {MAX_TIMEOUT}")
    return _guarded(lambda: run(a, *open_work(a.names, hidden(), online=True, part=a.part)))


def _guarded(grading: Callable[[], int]) -> int:
    try:
        return grading()
    except PortalError as e:
        raise Stop(str(e)) from None
    except KeyboardInterrupt:
        print("\nStopped. If a grade had started, the portal goes on with it: run the same command within the hour to "
              "get it, and it is not paid for again.")
        return 130


def from_step(folder: Path, question: str | None, part: str | None, yes: bool) -> int:
    """`check`, `copy_results` and `grade` for a `GradeStep`: of one question, or of all that this lab's folder answers."""
    home = next((p for p in (folder, *folder.parents) if is_work(p)), None)
    if home is None:
        raise Stop(f"There is no {RESPONSES} here, so the portal cannot be found. Make the lab's folder with 'llmgrader_work start'")

    def here(q: Question) -> bool:
        return bool(q.entry and q.entry.kind == FOLDER and q.entry.value) and work.path(q.entry) == folder

    def grading() -> int:
        nonlocal work
        work, chosen, _ = open_work([str(home), *([question] if question else [])], hidden(), online=True, part=part)
        if question is None:
            chosen = [q for q in chosen if q.kind == LAB and here(q)]
        if not chosen or chosen[0].kind != LAB or chosen[0].entry and chosen[0].entry.value and not here(chosen[0]):
            raise Stop(f"{shown(home / RESPONSES)} does not say that " + (f"'{chosen[0].qtag}'" if chosen else "a question")
                       + " is answered with this folder")
        run_first = [q for q in chosen if here(q) and lab.runs(q.part)]
        for q in run_first:
            print(f"\n{q.title}")
            lab.run_checks(work, q, then=False)         # work with a failed check may be graded too
        if run_first and lab.copy_results(work, run_first, then=False):
            print("\nNothing was graded.")
            return 1
        print()
        return run(Namespace(model=None, timeout=None, regrade=False, dry_run=False, yes=yes), work, chosen, True)

    work: Work = None
    return _guarded(grading)


# ------------------------------------------------------------------ the model

def choose_model(wanted: str | None, item: dict, catalog: dict, have: dict) -> dict:
    """The model for a question: the one that was asked for, or that the page would start with. *have* are the keys."""
    models = {m["id"]: m for m in catalog["models"]}
    tiers, default = catalog["tier_defaults"], catalog["default_provider"]
    provider = default if default in have or not have else next(iter(have))
    searches = "web_search" in (item.get("tools") or [])
    named = wanted or (None if item.get("preferred_tier") else item.get("preferred_model_resolved"))
    if named and named not in TIERS:
        if named not in models:
            raise Stop(f"The portal has no model '{named}'. It has: {', '.join(models)}. Or give a level: {', '.join(TIERS)}")
        model = models[named]
    else:
        tier = named or item.get("preferred_tier") or "simple"
        model = models[tiers[provider][tier]]
        if searches and not model.get("supports_web_search"):
            model = models[tiers[default][tier]]
    if searches and not model.get("supports_web_search"):
        raise Stop(f"{model['label']} cannot read a repository here yet. Leave out --model, or choose one of: "
                   + ", ".join(m["id"] for m in models.values() if m.get("supports_web_search")))
    return model


def paid_by(model: dict, mine: dict[str, keys.Key]) -> str:
    key = mine.get(model["provider"])
    if key:
        return f"paid by {key.where}"
    return (f"with no key of yours: {keys.VARIABLES.get(model['provider'], 'its key')} is not set in this shell, and none is saved. It works only "
            f"if your class has a key. {keys.how()}")


# -------------------------------------------------------------------- grading

def run(a: Namespace, work: Work, chosen: list[Question], named: bool) -> int:
    """Look at the answers, and grade those that need it."""
    grades, final = both(work)
    try:
        catalog = work.portal.models()
        mine = keys.find(catalog.get("header_keys") or [])
        catalog["models"], catalog["tier_defaults"], catalog["default_provider"]
    except KeyError as e:
        raise Stop(f"The portal's list of models cannot be read. {UPGRADE}") from e

    print(work.said.unit)
    tasks: list[Task] = []
    blank, left = [], []
    for q in chosen:
        ready = look(work, q)
        if ready.empty and not named:
            blank.append(q)
            continue
        print(f"\n{q.title}")
        show(ready.rows)
        if ready.empty or ready.bad:
            left.append(q)
            continue
        wanted = a.model or q.entry.model
        tasks.append(Task(q, ready, choose_model(wanted, q.item, catalog, mine), wanted,
                          a.timeout or q.entry.timeout or (300 if q.kind == PROJECT else 120), github_token(ready)))
        if tasks[-1].model["provider"] in mine:
            tasks[-1].payer = mine[tasks[-1].model["provider"]].where
    print()
    if blank:
        print(f"Not answered yet: {', '.join(q.qtag for q in blank)}")
    if left:
        print(f"Not ready, so not graded: {', '.join(q.title for q in left)}")
    if not tasks:
        if a.dry_run:       # else a student learns that there is no key only after the first answer
            print("To grade, there is " + (" and ".join(k.where for k in mine.values()) if mine else
                                           f"no key of yours yet. It works only if your class has one. {keys.how()}"))
        print("Nothing was graded.")
        return 1

    todo, waiting = [], []
    for task in tasks:
        job = grades.of(task.qtag).jobs.get(task.label)
        # A final grade counts too: in a new clone it is the only one there.
        saved = next((g for g in (grades.of(task.qtag).parts.get(task.label), final.of(task.qtag).parts.get(task.label))
                      if g and same(g, task.ready) and (not task.wanted or g.get("model") == task.model["id"])), None)
        if job and job.get("mark") == task.ready.mark and (not task.wanted or job.get("model") == task.model["id"]):
            waiting.append(task)
        elif saved and not a.regrade:
            print(f"{task.title}: {points(saved)}. Nothing changed since that grade, so it is not graded again. To pay for "
                  "another, add --regrade")
        else:
            todo.append(task)
    # A job of an earlier run that was stopped. If the portal has forgotten it, it is graded like the others.
    for task in waiting:
        try:
            work.portal.job(grades.of(task.qtag).jobs[task.label]["id"])
            print(f"{task.title}: a grade is under way or done, from a run that was stopped")
        except PortalError as e:
            if e.status != 404:
                raise
            del grades.of(task.qtag).jobs[task.label]
            todo.append(task)
    waiting = [t for t in waiting if t not in todo]

    if todo:
        print(f"To grade on {work.portal.address.host}:")
        for task in todo:
            print(f"  {task.title}, with {task.model['label']}, {paid_by(task.model, mine)}")
        pushes = [ago for r in {t.ready.root for t in todo if t.ready.root and not t.ready.source}
                  if (ago := repo.pushed_ago(r)) is not None and ago < CACHED]
        if pushes:
            print(f"  Note: you pushed {min(pushes) / 60:.0f} min ago, and GitHub can give the grader older files for about "
                  f"{CACHED // 60} min after a push. It is safer to wait {(CACHED - min(pushes)) / 60:.0f} min")
    if a.dry_run:
        print("Nothing was graded.")
        return 1 if left else 0
    if todo and not a.yes and not agreed(len(todo)):
        print("Nothing was graded.")
        return 1

    for task in todo:       # a grade that was not waited for, of work that has changed since
        grades.of(task.qtag).jobs.pop(task.label, None)
    failed, new = [], False
    for task in tasks:
        if task in todo or task in waiting:
            key = mine.get(task.model["provider"])
            if grade(work.portal, grades, task, work.said.unit, key.value if key else ""):
                new = True
            else:
                failed.append(task.title)
    grades.tidy()
    write_feedback(work, grades)
    if new:
        print(f"The next grade replaces these. To keep them as the ones that count: {command('copy_grades', work, chosen)}")
    if failed:
        print(f"\nNot graded: {', '.join(failed)}")
    return 1 if failed or left else 0


def both(work: Work) -> tuple[Grades, Grades]:
    """The last grades, and the final ones."""
    at = (work.folder, work.portal.address.course_url, work.said.unit)
    return Grades(*at), Grades(*at, final=True)


def command(verb: str, work: Work, chosen: list[Question]) -> str:
    """The command for one question, or for the whole folder."""
    return f"llmgrader_work {verb} {shown(work.folder)}" + (f" {chosen[0].name}" if len(chosen) == 1 else "")


def same(saved: dict, ready: Ready) -> bool:
    """Whether a grade is of the answer as it is now."""
    return saved.get("mark") == ready.mark and not ready.mark.startswith(UNKNOWN)


def asked(question: str) -> bool | None:
    """The answer, or None if nobody can give one. On Windows, an input from nowhere (NUL) says that it is a terminal."""
    if not sys.stdin.isatty():
        return None
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        print()
        return None


def agreed(paid: int) -> bool:
    what = f"{paid} paid grade{'s' * (paid > 1)}. " if paid else ""
    answer = asked(f"{what}Go on?")
    if answer is None:
        raise Stop("Nothing was graded. To go on without being asked, add --yes")
    return answer


def points(grade: dict) -> str:
    if grade.get("points") is None:
        return str(grade.get("result") or "graded")
    return f"{number(grade['points'])} of {number(grade.get('max_points'))} points"


def grade(portal: Portal, grades: Grades, task: Task, unit: str, key: str) -> bool:
    """Have one task graded, print the feedback and save it. False if it was not graded."""
    mine, ready = grades.of(task.qtag), task.ready
    if task.label not in mine.jobs:
        fields = {"unit": unit, "qtag": task.qtag, "part_label": task.label, "student_solution": ready.text,
                  "model": task.model["id"], "provider": task.model["provider"], "api_key": key,
                  "timeout": task.timeout, **({"source": ready.source} if ready.source else {}),
                  **({"solution_images": ready.image_uris()} if ready.images else {}),
                  **({"github_token": task.token} if task.token else {})}
        kept = grades.keep(ready.files) if ready.files is not None else None
        pictures = grades.keep(ready.images) if ready.images else None
        try:
            job = portal.start(fields, ready.files)
        except PortalError as e:
            show([(False, f"{task.title}: {e}")])
            return False
        # Before anything else, so that a run that is stopped here can be picked up again.
        mine.jobs[task.label] = {"id": job, "mark": ready.mark, "model": task.model["id"], "answer": ready.text,
                                 "commit": ready.commit, "uploaded": kept, "images": pictures}
        grades.save()
    job = mine.jobs[task.label]
    result = wait(portal, job["id"], task.title)
    del mine.jobs[task.label]
    problem = trouble(result, task)
    if problem:
        grades.save()
        print(f"\n{task.title}: not graded\n{feedback.wrapped(problem)}")
        return False
    mine.parts[task.label] = {
        **{k: result.get(k) for k in (*GRADE, "tokens_in", "tokens_out")},
        "submitted": result.get("submitted") or job["answer"], "graded_at": result.get("finished_at") or "",
        **{k: job.get(k) for k in ("mark", "model", "commit", "uploaded", "images")}}
    grades.save()
    saved = mine.parts[task.label]
    print(f"\n{task.title}: {points(saved)}\n\n{feedback.wrapped(saved['feedback'] or 'No feedback.')}")
    if (saved["full_explanation"] or "").strip():
        print(f"\n  Explanation\n\n{feedback.wrapped(saved['full_explanation'])}")
    return True


def wait(portal: Portal, job_id: str, title: str) -> dict:
    """Ask about a job until it ends, and show how it goes."""
    print()
    live = feedback.Live(title)
    heard = time.monotonic()
    try:
        while True:
            try:
                job = portal.job(job_id)
                heard = time.monotonic()
                if job.get("status") not in ("queued", "running"):
                    live.finish(job)
                    return job
                live.update(job)
            except PortalError as e:
                if e.status == 404:
                    return {"status": "error", "error": "The portal lost this grade, most likely because it was "
                                                        "restarted. Run the command again. It is a new grade, and paid again."}
                if time.monotonic() - heard > LOST:
                    raise PortalError(f"{e}. The grade may still be under way: run the same command within the hour to "
                                      "get it, and it is not paid for again") from None
            until = time.monotonic() + POLL
            while time.monotonic() < until:
                live.tick()
                time.sleep(min(0.2, POLL))
    finally:
        live.close()


def trouble(job: dict, task: Task) -> str:
    """Why a job that ended gave no grade, or ""."""
    status = job.get("status")
    if status == "incomplete":
        return ("These files are not ready, so nothing was graded or paid for:\n"
                + "\n".join(f"- {p}" for p in job.get("file_problems") or []))
    if status == "timed_out":
        return f"It took longer than {task.timeout:.0f} seconds. Allow more with --timeout {min(MAX_TIMEOUT, task.timeout * 2):.0f}"
    if status != "done":
        return str(job.get("error") or job.get("message") or f"The portal says '{status}'")
    if job.get("full_explanation") == NO_KEY:
        return f"{job.get('feedback') or 'An API key is needed'}\n\n{keys.how()}"
    if job.get("result") == "error":
        said = str(job.get("full_explanation") or job.get("feedback") or "The grader reported an error")
        if "key" in said.lower():
            said += f"\n\nIt was {task.payer}. {keys.how('another')}"
        return said
    return ""


# ------------------------------------------------------------- what is written

def write(path: Path, data: bytes) -> None:
    try:
        path.write_bytes(data)
    except OSError as e:
        raise Stop(f"{path} could not be written: {e.strerror or e}. Your grades are saved, so run this again and "
                   "nothing is paid for twice") from e


def write_feedback(work: Work, grades: Grades) -> None:
    """The page with every grade of the unit."""
    sections = [section(q, label, saved) for q in work.questions
                for label, saved in sorted(grades.of(q.qtag).parts.items(), key=lambda p: p[0] != "all")]
    if sections:
        write(grades.home / FEEDBACK, feedback.page(work.said.unit, sections).encode("utf-8"))
        print(f"\nThe feedback, as a page: {shown(grades.home / FEEDBACK)}")


def section(q: Question, label: str, saved: dict) -> dict:
    when = saved.get("graded_at") or ""
    try:
        when = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        pass
    submitted = str(saved.get("submitted") or "")
    typed = "\n" in submitted or len(submitted) > 300 or not submitted.startswith(("https://", "Uploaded from"))
    about = [f"Graded {when} with {saved.get('model')}", *([] if typed else [f"Submitted: {submitted}"])]
    if saved.get("commit"):
        about.append(f"Commit: {saved['commit']}")
    if saved.get("images"):
        about.append(f"Images: {', '.join(saved['images'])}")
    score = points(saved)
    return {"heading": q.qtag if label == "all" else f"{q.qtag}, part {label}", "score": score[0].upper() + score[1:],
            "feedback": saved.get("feedback") or "No feedback.", "explanation": saved.get("full_explanation") or "",
            "answer": submitted if typed else "", "about": about}


def copy_grades(names: list[str], yes: bool) -> int:
    """Copy the last grades to the final ones: of the questions that are named, or of all that have one."""
    work, chosen, named = open_work(names)
    grades, final = both(work)
    print(work.said.unit + "\n")
    copied, left = False, False
    for q in chosen:
        last, kept = grades.of(q.qtag).parts, final.of(q.qtag).parts
        if not last:
            if named:
                show([(False, f"{q.qtag}: it has no new grade")])
                left = True
            continue
        for label, new in last.items():
            title, old = q.qtag if label == "all" else f"{q.qtag}, part {label}", kept.get(label)
            if old == new:
                show([(True, f"{title}: {points(new)}, as before")])
                continue
            if old and float(new.get("points") or 0) < float(old.get("points") or 0) and not (
                    yes or lower_is_wanted(title, old, new)):
                show([(None, f"{title}: the final grade is still the higher one, {points(old)}. The last one is {points(new)}")])
                left = True
                continue
            if not copy_files(grades, final, new):
                show([(None, f"{title}: the files that were graded are not here any more, so only the grade is copied")])
            kept[label], copied = new, True
            show([(True, f"{title}: {points(new)}" + (f", in place of {points(old)}" if old else ""))])
    if not copied and not left and not any(final.of(q.qtag).parts for q in chosen):
        raise Stop(f"There is no grade to copy. First run: llmgrader_work grade {shown(work.folder)}")
    if copied:
        final.save()
        final.tidy()
        write_feedback(work, final)
        print(f"These are the grades that count. When you have all of them: llmgrader_work submit {shown(work.folder)}")
        warn_if_public(work.folder)
    if left and not yes and any(grades.of(q.qtag).parts for q in chosen):
        print("To replace a higher grade with the last one, name its question and add --yes")
    return 1 if left else 0


def lower_is_wanted(title: str, old: dict, new: dict) -> bool:
    return bool(asked(f"  {title}: replace {points(old)} with {points(new)}?"))


def copy_files(grades: Grades, final: Grades, grade: dict) -> bool:
    """Copy the files that were graded. False if they are gone."""
    whole = True
    for hashes in (grade.get("uploaded"), grade.get("images")):
        found = grades.kept(hashes) if hashes else {}
        if found is None:
            whole = False
        elif found:
            final.keep(found)
    return whole


def warn_if_public(folder: Path) -> None:
    """The grades have the answers in them."""
    link = repo.public_home(folder)
    if link:
        print(f"\nWarning: {link} is public, and {KEPT} has your answers and feedback. Make the repository private before you "
              "push it.")


def submit(names: list[str], yes: bool = False) -> int:
    """Write the zip for Gradescope, from the final grades of the unit."""
    work, chosen, named = open_work(names, hidden(), online=True)
    if named:
        raise Stop("A submission is of the whole unit, so give only the folder")
    last, grades = both(work)
    counts = [q for q in work.questions if q.required]
    have = {q.qtag: grades.of(q.qtag).parts for q in counts if grades.of(q.qtag).parts}
    never = [q.qtag for q in counts if q.qtag not in have and last.of(q.qtag).parts]
    if never and not (yes and have):
        raise Stop(f"No zip was made. These have a grade that is not in {KEPT}, so they would count as 0: {', '.join(never)}\n"
                   f"To count them, run: llmgrader_work copy_grades {shown(work.folder)}\nThen run this again."
                   + (" Or go on without them, with --yes" if have else ""))
    if not have:
        raise Stop("No zip was made: none of the questions that count has a grade. First run: "
                   f"llmgrader_work grade {shown(work.folder)}")
    try:
        made = work.portal.submission(work.said.unit, {
            qtag: {label: {k: g.get(k) for k in GRADE} for label, g in parts.items()} for qtag, parts in have.items()})
    except PortalError as e:
        raise Stop(f"No zip was made. {e}") from None
    images, files, gone = {}, {}, []
    for qtag, parts in have.items():
        latest = sorted(parts.values(), key=lambda g: g.get("graded_at") or "")
        for kind, into in (("images", images), ("uploaded", files)):
            some = next((g[kind] for g in reversed(latest) if g.get(kind)), None)
            if some:
                found = grades.kept(some)
                if found is None:
                    gone.append(qtag)
                else:
                    into[qtag] = found
    make_final(work.folder)
    write(grades.home / ZIP, submission(made, images, files))

    print(f"{work.said.unit}\n")
    scores = {s["qtag"]: s for s in made.get("questions") or []}
    warned = False
    for q in counts:
        s, ready = scores.get(q.qtag, {}), look(work, q)
        said = f"{number(s.get('score'))} of {number(s.get('max_score'))}"
        if q.qtag not in have:
            ok, note = None, ", not graded, so it counts as 0"
        elif not ready.empty and not ready.bad and "all" in have[q.qtag] and same(have[q.qtag]["all"], ready):
            ok, note = True, ""
        elif ready.mark.startswith(UNKNOWN) or "all" not in have[q.qtag]:
            ok, note = True, " (from its parts)" if "all" not in have[q.qtag] else ""
        else:
            ok, note = None, ". Your answer changed since, or cannot be read now, and the zip has the older one"
        warned = warned or ok is None
        show([(ok, f"{q.qtag}: {said}{note}")])
        for label, g in last.of(q.qtag).parts.items():
            if q.qtag in have and have[q.qtag].get(label) != g:
                show([(None, f"{q.qtag}{'' if label == 'all' else f', part {label}'}: your last grade, {points(g)}, is not in {KEPT}")])
    if gone:
        print(f"  The graded files of {', '.join(gone)} are not here any more, so the zip has only the grade")
    if warned:
        print(f"\nTo have the rest graded, run: llmgrader_work grade {shown(work.folder)}\nThen run copy_grades, and "
              "this again.")
    print(f"\nFor Gradescope: {shown(grades.home / ZIP)}\n"
          "Nothing is handed in yet. Upload this file to the assignment on Gradescope.")
    return 0
