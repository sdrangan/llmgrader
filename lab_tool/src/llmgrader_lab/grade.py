"""`llmgrader_lab grade`: has the portal grade a lab, or a project, and shows the feedback.

It sends what the student would send from the page, so a grade is the same whichever was used. Everything that
is free to check is checked first, and nothing is graded twice unless it is asked for.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from argparse import Namespace
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import cli, feedback, rules
from .cli import Stop, git, show, shown
from .grades import Grades, number, required, results_json, results_txt, score, submission
from .portal import NO_KEY, Portal, PortalError, parse_address

KEYS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
GITHUB_TOKEN = "LLMGRADER_GITHUB_TOKEN"
TIERS = ("simple", "standard", "complex")
MAX_MODULES = 10            # as the portal
POLL = 1.0                  # seconds between two questions to the portal
LOST = 90.0                 # seconds without an answer from the portal, before giving up on it
CACHED = 300                # seconds for which GitHub may still give out the files of before a push


@dataclass
class Task:
    """One paid grade, as it would be."""
    qtag: str
    item: dict
    label: str                              # a part of the question, or "all"
    mark: str                               # stands for the work: the same work has the same one
    answer: str = ""                        # what is sent as the answer: a link, or "" for an upload
    source: str = ""                        # of a lab's files
    files: dict[str, bytes] | None = None   # of an upload
    github_token: dict | None = None
    commit: str = ""
    model: dict = field(default_factory=dict)

    @property
    def title(self) -> str:
        return self.qtag if self.label == "all" else f"{self.qtag}, part {self.label}"


def env(name: str) -> str:
    return os.environ.get(name, "").strip()


def main(a: Namespace) -> int:
    for path, option, ending in ((a.feedback, "--feedback", ".html"), (a.create_submission, "--create_submission", ".zip")):
        # So that a slip, such as --feedback lab.py, cannot overwrite the work.
        if path is not None and path.suffix.lower() != ending:
            raise Stop(f"{option} writes a file that ends in {ending}, and not {path}")
        if path is not None and not path.expanduser().resolve().parent.is_dir():
            raise Stop(f"{option}: there is no folder {path.expanduser().resolve().parent}")
    if a.timeout is not None and not 1 <= a.timeout <= 1800:
        raise Stop("--timeout is in seconds, from 1 to 1800")
    if a.message and not a.question:
        raise Stop("--message goes with --question, for a project")
    if a.question and a.upload:
        raise Stop("A project is graded from its link, so it cannot be uploaded")
    hidden = tuple(env(n) for n in (*KEYS.values(), GITHUB_TOKEN))
    try:
        return (project if a.question else lab)(a, hidden)
    except PortalError as e:
        raise Stop(str(e)) from None
    except KeyboardInterrupt:
        print("\nStopped. If a grade had started, the portal goes on with it: run the same command within the hour to "
              "get it, and it is not paid for again.")
        return 130


# ---------------------------------------------------------------------- a lab

def slug(qtag: str) -> str:
    """A question's id in lab.json, as the portal makes it."""
    return re.sub(r"[^a-z0-9]+", "-", qtag.lower()).strip("-")


def lab(a: Namespace, hidden: tuple[str, ...]) -> int:
    folder = (a.folder or Path(".")).expanduser().resolve()
    if a.folder is None and not (folder / rules.LAB_FILE).is_file():
        raise Stop(f"{folder} has no {rules.LAB_FILE}. For a lab, give its folder, such as labs/kde. For a project, give "
                   "--question and the question's address on the portal")
    folder, the_lab = cli.read_lab(folder)
    if a.upload and not the_lab.uploads:
        raise Stop("This lab takes a link to GitHub, and not an upload. Run the command again without --upload")
    if not the_lab.portal_url:
        raise Stop(f"This lab's {rules.LAB_FILE} does not say where the portal is, so it cannot be graded from here. Run "
                   f"'llmgrader_lab check {shown(folder)} --submit', and submit it on the portal")
    portal = Portal(parse_address(the_lab.portal_url), hidden)
    chosen, label = cli.choose(the_lab, a.part)
    whole = a.part is None or bool(label)
    ready = cli.look(folder, the_lab, chosen, a.part is None, label, a.upload)
    if ready.bad:
        print(f"\n{ready.bad} thing{'s' * (ready.bad > 1)} to fix first. Nothing was graded.")
        if a.part is None and (len(the_lab.parts) > 1 or any(p.labels for p in the_lab.parts)):
            print("To have one part graded, add --part.")
        return 1

    unit, first = portal.question()
    found = portal.unit(unit)
    items = found["items"]
    if len(the_lab.parts) > 1:
        by_id = {slug(q): q for q, item in items.items() if item.get("submission")}
        missing = [p.id for p in the_lab.parts if p.id not in by_id]
        if missing:
            raise Stop(f"The portal has no question for {', '.join(missing)}. The lab changed: get the new "
                       f"{rules.LAB_FILE} with 'llmgrader_lab start'")
        mine = [by_id[p.id] for p in the_lab.parts]
        wanted = mine if whole else [by_id[p.id] for _, p in chosen]
    else:
        # The address is the lab's first question. Without parts in lab.json there can be more, all from one folder.
        mine = wanted = [first] if the_lab.parts else [q for q, item in items.items() if item.get("submission")]
    if not mine or not all(items.get(q, {}).get("submission") for q in mine):
        raise Stop(f"'{first}' on the portal does not take files. Get the new {rules.LAB_FILE} with 'llmgrader_lab start'")

    source, token = how(the_lab, ready)
    commit = "" if ready.upload else git("rev-parse", "HEAD", cwd=folder) or ""
    tasks = []
    for qtag in wanted:
        files = used(folder, items[qtag], label or "all")
        if source not in items[qtag]["submission"].get("sources", [source]):
            raise Stop(f"The portal does not take this lab from {source} any more. Get the new {rules.LAB_FILE} with "
                       "'llmgrader_lab start'")
        tasks.append(Task(qtag, items[qtag], label or "all",
                          fingerprint(*(f"{p} {rules.file_hash(p, data)}" for p, data in sorted(files.items()))),
                          ready.link or "", source, files if ready.upload else None, token, commit))
    outside = [q for q, item in items.items() if required(item) and q not in mine]
    return run(a, portal, folder, unit, found, tasks, mine, outside, the_lab.title, 120)


def how(the_lab: rules.Lab, ready: cli.Ready) -> tuple[str, dict | None]:
    """The source to name to the portal, and the GitHub token to send with it."""
    if ready.upload:
        return next(s for s in rules.UPLOADS if s in the_lab.sources), None
    if rules.PRIVATE_GITHUB not in the_lab.sources:
        return rules.GITHUB, None
    link = rules.parse_link(ready.link)
    if rules.GITHUB in the_lab.sources and cli.is_public(link.repo_url):
        return rules.GITHUB, None
    if not env(GITHUB_TOKEN):
        raise Stop(f"{link.owner}/{link.repo} is private, and the portal needs a token to read it. Make one for that "
                   f"repository, and set it as {GITHUB_TOKEN}: https://sdrangan.github.io/llmgrader/docs/student/private.html")
    return rules.PRIVATE_GITHUB, {"repository": f"{link.owner}/{link.repo}", "token": env(GITHUB_TOKEN)}


def used(folder: Path, item: dict, label: str) -> dict[str, bytes]:
    """The files that the portal uses for a question, as the page picks them out of a folder."""
    listed, found = set(), {}
    try:
        for f in item["submission"]["files"]:
            paths = [rules.clean_path(p) for p in (f["path"], f.get("alt")) if p]
            listed.update(paths)
            path = next((p for p in paths if cli.exact(folder, p)), None)
            if path and (label == "all" or rules.used_by(label, *f.get("parts", []))):
                found[path] = (folder / path).read_bytes()
        checks = item.get("checks")
        if checks:
            record = rules.clean_path(f"{rules.FINAL}/{checks['part']}.json")
            if cli.exact(folder, record):
                found[record] = (folder / record).read_bytes()
                # The student's own modules that the checks ran with, to tell whether the results are current.
                ran = json.loads(found[record])["files"]
                for path in sorted(p for p in ran if p.endswith(".py") and p not in listed)[:MAX_MODULES]:
                    if cli.exact(folder, rules.clean_path(path)):
                        found[path] = (folder / path).read_bytes()
    except (KeyError, TypeError, AttributeError, ValueError) as e:
        if isinstance(e, rules.RuleError):
            raise
        raise Stop("The portal's list of files for this lab cannot be read. Upgrade with: "
                   "pip install --upgrade llmgrader-lab") from e
    if sum(map(len, found.values())) > rules.MAX_TOTAL_BYTES:
        raise Stop(f"The files add up to more than {rules.MAX_TOTAL_BYTES/1e6:.0f} MB. Make them smaller")
    return found


def fingerprint(*facts: str) -> str:
    return hashlib.sha256("\n".join(facts).encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ a project

def project(a: Namespace, hidden: tuple[str, ...]) -> int:
    portal = Portal(parse_address(a.question), hidden)
    at = (a.folder or Path(".")).expanduser().resolve()
    if not at.is_dir():
        raise Stop(f"{at} is not a folder")
    root = cli.top(at)
    if root is None:
        raise Stop("This folder is not in a git repository. A project is graded from its repository on GitHub")
    # Only a folder that was asked for: a student who stands in src/ still means the whole project.
    inside = at.relative_to(root).as_posix() if a.folder else "."
    rows, link, commit = look_at_project(root, "" if inside == "." else inside)
    print(f"Project: {portal.address.question}\n\nRepository")
    show(rows)
    bad = [ok for ok, _ in rows].count(False)
    if bad:
        print(f"\n{bad} thing{'s' * (bad > 1)} to fix first. Nothing was graded.")
        return 1
    print(f"  Link:  {link}")

    unit, qtag = portal.question()
    found = portal.unit(unit)
    items = found["items"]
    item = items.get(qtag) or {}
    if item.get("submission"):
        raise Stop(f"'{qtag}' asks for certain files, so it is a lab. Run 'llmgrader_lab grade' with the lab's folder, "
                   "and without --question")
    if "web_search" not in (item.get("tools") or []):
        raise Stop(f"'{qtag}' does not take a link to a repository. Answer it on the portal")
    labels = [p["part_label"] for p in item.get("parts") or []]
    label = "all"
    if a.part:
        label = next((p for p in labels if p.lower() == a.part.lower()), "")
        if not label:
            raise Stop(f"'{qtag}' has no part '{a.part}'. Its parts are: {', '.join(labels)}")
    answer = f"{a.message.strip()}\n\n{link}" if a.message.strip() else link
    task = Task(qtag, item, label, fingerprint(commit, answer), answer, commit=commit)
    projects = [q for q, i in items.items() if "web_search" in (i.get("tools") or []) and not i.get("submission")]
    outside = [q for q, i in items.items() if required(i) and q not in projects]
    return run(a, portal, root, unit, found, [task], projects, outside, qtag, 300)


def look_at_project(root: Path, folder: str) -> tuple[list[tuple[bool | None, str]], str, str]:
    """What to print for the repository, the link to send, and the commit."""
    rows: list[tuple[bool | None, str]] = []
    try:
        link = rules.parse_remote(git("config", "--get", "remote.origin.url", cwd=root) or "")
    except rules.RuleError:
        return [(False, "The repository is not connected to GitHub: its 'origin' is not on github.com")], "", ""
    head, branch = git("rev-parse", "HEAD", cwd=root), git("symbolic-ref", "--short", "-q", "HEAD", cwd=root)
    if not branch or not head:
        return [(False, "There is no branch with a commit here. Run: git switch main")], "", ""

    status = [line for line in (git("status", "--porcelain", cwd=root) or "").split("\n") if line]
    changed = [line[3:] for line in status if not line.startswith("??")]
    new = [line[3:] for line in status if line.startswith("??")]
    rows.append((not changed, "Not committed: " + some(changed) if changed else "Every change is committed"))

    on_github = git("ls-remote", "--symref", "origin", "HEAD", f"refs/heads/{branch}", cwd=root)
    default = branch
    if on_github is None:
        rows.append((None, "Could not reach GitHub, so could not tell whether your work is pushed"))
    else:
        if m := re.search(r"^ref: refs/heads/(\S+)\s+HEAD$", on_github, re.M):
            default = m[1]
        there = re.search(rf"^(\S+)\s+refs/heads/{re.escape(branch)}$", on_github, re.M)
        rows.append((False, f"Branch '{branch}' is not on GitHub yet. Run: git push -u origin {branch}") if not there
                    else (True, "Everything is pushed") if there[1] == head
                    else (False, "GitHub does not have your latest commit, or has one that you do not. Run: git pull, "
                                 "then git push"))
    public = cli.is_public(link.repo_url)
    rows.append((public, {
        True: "The repository is public",
        False: f"{link.repo_url} is private, or does not exist. A project has to be public to be graded",
        None: "Could not tell whether the repository is public"}[public]))
    if new:
        print(f"Not in Git, so the grader does not see: {some(new)}\n")
    whole = branch == default and not folder
    return rows, link.repo_url if whole else rules.folder_link(link, branch, folder), head


def some(names: list[str]) -> str:
    return ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")


def pushed_ago(root: Path) -> float | None:
    """Seconds since this computer last pushed the branch, or None if it did not."""
    branch = git("symbolic-ref", "--short", "-q", "HEAD", cwd=root)
    last = git("reflog", "show", "-1", "--date=unix", "--format=%gd %gs", f"refs/remotes/origin/{branch}", "--", cwd=root)
    m = re.search(r"@\{(\d+)\} update by push", last or "")
    return max(0.0, time.time() - int(m[1])) if m else None


# ------------------------------------------------------------------ the model

def choose_model(wanted: str | None, item: dict, catalog: dict) -> dict:
    """The model for a question: the one that was asked for, or that the page would start with."""
    models = {m["id"]: m for m in catalog["models"]}
    tiers, default = catalog["tier_defaults"], catalog["default_provider"]
    have = [p for p, name in KEYS.items() if env(name)]
    provider = default if default in have or not have else have[0]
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


def key_of(model: dict) -> str:
    return KEYS.get(model["provider"], "")


# -------------------------------------------------------------------- grading

def run(a: Namespace, portal: Portal, folder: Path, unit: str, found: dict, tasks: list[Task], mine: list[str],
        outside: list[str], title: str, timeout: float) -> int:
    """Grade the tasks that need it, and write what was asked for.

    *mine* are the questions that this tool can grade here, and *outside* the unit's other required ones."""
    grades = Grades(folder, portal.address.course_url, unit)
    if a.create_submission:
        without = [q for q in outside if not grades.of(q).parts]
        if without:
            raise Stop(f"No zip can be made here: {unit} also needs {', '.join(without)}, which only the portal can grade, "
                       "and a new submission on Gradescope replaces the last one. Those would count as 0. Submit this "
                       "unit from the portal's dashboard. Nothing was graded; run this again without --create_submission "
                       "for the feedback")
    try:
        catalog = portal.models()
        for task in tasks:
            task.model = choose_model(a.model, task.item, catalog)
    except (KeyError, TypeError) as e:
        raise Stop("The portal's list of models cannot be read. Upgrade with: pip install --upgrade llmgrader-lab") from e

    todo, waiting = [], []
    print()
    for task in tasks:
        saved, job = grades.of(task.qtag).parts.get(task.label), grades.of(task.qtag).jobs.get(task.label)
        if job and job.get("mark") == task.mark and (not a.model or job.get("model") == task.model["id"]):
            waiting.append(task)
        elif (saved and saved.get("mark") == task.mark and not a.regrade
              and (not a.model or saved.get("model") == task.model["id"])):
            print(f"{task.title}: {points(saved)}. Nothing changed since that grade, so it is not graded again. To pay for "
                  "another, add --regrade")
        else:
            todo.append(task)
    # A job of an earlier run that was stopped. If the portal has forgotten it, it is graded like the others.
    for task in waiting:
        try:
            portal.job(grades.of(task.qtag).jobs[task.label]["id"])
            print(f"{task.title}: a grade is under way or done, from a run that was stopped")
        except PortalError as e:
            if e.status != 404:
                raise
            del grades.of(task.qtag).jobs[task.label]
            todo.append(task)
    waiting = [t for t in waiting if t not in todo]

    if todo:
        print(f"To grade on {portal.address.host}:")
        for task in todo:
            print(f"  {task.title}, with {task.model['label']}, " + (
                f"paid by your {key_of(task.model)}" if env(key_of(task.model))
                else f"with no key of yours: {key_of(task.model)} is not set. It works only if your class has a key"))
        ago = None if tasks[0].source else pushed_ago(folder)
        if ago is not None and ago < CACHED:
            print(f"  Note: you pushed {ago / 60:.0f} min ago, and GitHub can give the grader older files for about "
                  f"{CACHED // 60} min after a push. It is safer to wait {(CACHED - ago) / 60:.0f} min")
    ungraded = [q for q in mine if required(found["items"][q]) and not grades.of(q).parts
                and q not in [t.qtag for t in tasks]] if a.create_submission else []
    if ungraded:
        print(f"The zip would have no grade for {', '.join(ungraded)}, which count{'s' * (len(ungraded) == 1)} as 0")
    if a.dry_run:
        print("Nothing was graded.")
        return 0
    if (todo or ungraded) and not a.yes and not agreed(len(todo)):
        print("Nothing was graded.")
        return 1

    for task in todo:       # a grade that was not waited for, of work that has changed since
        grades.of(task.qtag).jobs.pop(task.label, None)
    failed = []
    for task in tasks:
        if task in todo or task in waiting:
            if not grade(portal, grades, task, unit, a.timeout or timeout):
                failed.append(task)
    grades.tidy()
    graded = [t for t in tasks if t not in failed]
    if a.feedback and graded:
        write(a.feedback, feedback.page(title, [section(t, grades.of(t.qtag).parts[t.label]) for t in graded]).encode("utf-8"))
        print(f"\nThe feedback, as a page: {shown(a.feedback.expanduser().resolve())}")
    if failed:
        print(f"\nNot graded: {', '.join(t.title for t in failed)}"
              + (". No zip was made" if a.create_submission else ""))
        return 1
    if a.create_submission:
        zipped(a.create_submission, portal, grades, unit, found, tasks)
    return 0


def agreed(paid: int) -> bool:
    if not sys.stdin.isatty():
        raise Stop("Nothing was graded. To go on without being asked, add --yes")
    what = f"{paid} paid grade{'s' * (paid > 1)}. " if paid else ""
    return input(f"{what}Go on? [y/N] ").strip().lower() in ("y", "yes")


def points(grade: dict) -> str:
    if grade.get("points") is None:
        return str(grade.get("result") or "graded")
    return f"{number(grade['points'])} of {number(grade.get('max_points'))} points"


def grade(portal: Portal, grades: Grades, task: Task, unit: str, timeout: float) -> bool:
    """Have one task graded, print the feedback and save it. False if it was not graded."""
    mine = grades.of(task.qtag)
    if task.label not in mine.jobs:
        fields = {"unit": unit, "qtag": task.qtag, "part_label": task.label, "student_solution": task.answer,
                  "model": task.model["id"], "provider": task.model["provider"], "api_key": env(key_of(task.model)),
                  "timeout": timeout, **({"source": task.source} if task.source else {}),
                  **({"github_token": task.github_token} if task.github_token else {})}
        kept = grades.keep(task.files) if task.files is not None else None
        try:
            job = portal.start(fields, task.files)
        except PortalError as e:
            show([(False, f"{task.title}: {e}")])
            return False
        # Before anything else, so that a run that is stopped here can be picked up again.
        mine.jobs[task.label] = {"id": job, "mark": task.mark, "model": task.model["id"], "answer": task.answer,
                                 "commit": task.commit, "uploaded": kept}
        grades.save()
    job = mine.jobs[task.label]
    result = wait(portal, job["id"], task.title)
    del mine.jobs[task.label]
    problem = trouble(result, task, timeout)
    if problem:
        grades.save()
        print(f"\n{task.title}: not graded\n{feedback.wrapped(problem)}")
        return False
    mine.parts[task.label] = {
        **{k: result.get(k) for k in ("result", "points", "max_points", "feedback", "full_explanation",
                                      "tokens_in", "tokens_out")},
        "submitted": result.get("submitted") or job["answer"], "graded_at": result.get("finished_at") or "",
        **{k: job.get(k) for k in ("mark", "model", "commit", "uploaded")}}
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


def trouble(job: dict, task: Task, timeout: float) -> str:
    """Why a job that ended gave no grade, or ""."""
    status = job.get("status")
    if status == "incomplete":
        return ("These files are not ready, so nothing was graded or paid for:\n"
                + "\n".join(f"- {p}" for p in job.get("file_problems") or []))
    if status == "timed_out":
        return f"It took longer than {timeout:.0f} seconds. Allow more with --timeout {min(1800, timeout * 2):.0f}"
    if status != "done":
        return str(job.get("error") or job.get("message") or f"The portal says '{status}'")
    if job.get("full_explanation") == NO_KEY:
        return (f"{job.get('feedback') or 'An API key is needed'}\n\nSet {key_of(task.model)} to your own key. In VS Code, a "
                "terminal has the keys that were set when VS Code started, so restart it after a change.")
    if job.get("result") == "error":
        said = str(job.get("full_explanation") or job.get("feedback") or "The grader reported an error")
        if "key" in said.lower():
            said += (f"\n\nThe key came from {key_of(task.model)}. In VS Code, a terminal has the keys that were set when VS "
                     "Code started, so restart it after a change.")
        return said
    return ""


# ------------------------------------------------------------- what is written

def write(path: Path, data: bytes) -> None:
    path = path.expanduser().resolve()
    try:
        path.write_bytes(data)
    except OSError as e:
        raise Stop(f"{path} could not be written: {e.strerror or e}. Your grades are saved, so run this again and "
                   "nothing is paid for twice") from e


def section(task: Task, saved: dict) -> dict:
    when = saved.get("graded_at") or ""
    try:
        when = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
    except ValueError:
        pass
    about = [f"Graded {when} with {saved.get('model')}", f"Submitted: {saved.get('submitted')}"]
    if saved.get("commit"):
        about.append(f"Commit: {saved['commit']}")
    return {"heading": task.title, "score": points(saved)[0].upper() + points(saved)[1:],
            "feedback": saved.get("feedback") or "No feedback.", "explanation": saved.get("full_explanation") or "",
            "about": about}


def zipped(path: Path, portal: Portal, grades: Grades, unit: str, found: dict, tasks: list[Task]) -> None:
    """Write the zip for Gradescope, from every grade that is saved for the unit."""
    items = {q: item for q, item in found["items"].items() if required(item)}
    if not any(grades.of(q).parts for q in items):
        raise Stop("No zip was made: none of the questions that count has a grade")
    scores = {q: score(item, grades.of(q).parts) for q, item in items.items()}
    results = results_json(scores, portal.address.course)
    signature = portal.sign(unit, results) if found.get("digitalsign") else None
    files, gone = {}, []
    for qtag, item in items.items():
        uploads = [g for g in grades.of(qtag).parts.values() if g.get("uploaded")]
        if uploads:
            last = grades.kept(max(uploads, key=lambda g: g.get("graded_at") or "")["uploaded"])
            if last is None:
                gone.append(qtag)
            else:
                files[qtag] = last
    write(path, submission(results, results_txt(unit, scores), signature, files))
    print(f"\nFor Gradescope: {shown(path.expanduser().resolve())}")
    for qtag, s in scores.items():
        note = "" if grades.of(qtag).parts else ", not graded"
        print(f"  {qtag}: {s.points} of {s.out_of}{note}")
    others = [q for q in items if grades.of(q).parts and q not in [t.qtag for t in tasks]]
    if others:
        print(f"  From an earlier run, even if you changed your work since: {', '.join(others)}")
    if gone:
        print(f"  The uploaded files of {', '.join(gone)} are not here any more, so the zip has only the grade")
    print("Nothing is handed in yet. Upload this file to the assignment on Gradescope.")
