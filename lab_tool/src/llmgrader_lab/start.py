"""``start``: makes the student's folder for a unit from the course's, or brings it up to date."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from . import feedback, lab, repo, responses, rules, skill, vscode
from .common import Stop, shown
from .grades import KEPT, LAST
from .portal import Portal, PortalError, address
from .responses import FILE, FOLDER, LINK, Entry
from .rules import RESPONSES, RESULTS, RuleError
from .work import LAB, PROJECT, Work, kind_of, lab_part, numbered, read_unit, slug

QUESTIONS = "questions.html"
RUBRIC = "RUBRIC.md"
#: What the tool writes in the student's folder, and Git has no use for.
MADE = (QUESTIONS,)
#: The instructor's, for the student's agent, which reads it in the course repository: a copy would go out of date.
GUIDELINES = "agent_guidelines.md"


def course_top(source: Path) -> Path | None:
    """The top of the course repository, found without Git, which not every student has."""
    return next((p for p in (source, *source.parents) if (p / ".git").exists()), None)


def start(source: Path, dest: Path | None) -> int:
    source = source.expanduser().resolve()
    if source.name == RESPONSES:
        source = source.parent
    if not (source / RESPONSES).is_file():
        raise Stop(f"{source} has no {RESPONSES}. Give a unit's folder in your copy of the course repository, such as "
                   "../course/units/one/problems. If your copy is old, update it with: git pull")
    theirs = responses.read(source)
    course = course_top(source)
    if dest is None:
        dest = Path(source.relative_to(course)) if course and course != source else Path(source.name)
    dest = dest.expanduser().resolve()
    if course and (dest == course or course in dest.parents):
        raise Stop("This is the course repository. Go to a folder of your own first, such as ../my-work, then run the command again.")
    if source == dest or source in dest.parents:
        raise Stop("The folder cannot be copied into itself.")
    if dest.exists() and not dest.is_dir():
        raise Stop(f"{dest} is a file, and the folder has to go there")

    mine = (dest / RESPONSES).read_bytes() if (dest / RESPONSES).is_file() else None
    if mine is not None:
        responses.parse(mine)           # a mistake in it is reported before anything is written
    try:
        portal = Portal(address(theirs.portal, theirs.course))
    except PortalError as e:
        raise Stop(str(e)) from None
    dest.mkdir(parents=True, exist_ok=True)
    try:
        unit, why = read_unit(portal, dest, theirs.unit, online=False)
    except PortalError as e:
        unit, why = None, str(e)
    items = unit["items"] if unit else {}
    add_missing(theirs, items)

    owned = {RUBRIC}
    parts = [lab_part(qtag, item) for qtag, item in items.items() if kind_of(item) == LAB]
    owned |= {f for p in parts if p.checks for f in p.checks.sources}
    copied, kept = [], []
    ignore = dest / ".gitignore"
    was_ignoring = ignore.exists()
    for f in sorted(source.rglob("*")):
        rel = f.relative_to(source)
        if lab.SKIP & set(rel.parts) or f.is_symlink() or not f.is_file() or rel.as_posix() in (RESPONSES, *MADE):
            continue
        if rel.parts[0] in (LAST, KEPT):        # of somebody who tried the unit in the course's folder
            continue
        if rel.name.lower() == GUIDELINES:
            continue
        target = dest / rel
        if target.exists() and rel.as_posix() not in owned:
            kept.append(rel.as_posix())
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)
        copied.append(rel.as_posix())

    if mine is None:
        text, added = (source / RESPONSES).read_bytes(), []
        text = responses.updated(text, theirs)[0]
    else:
        text, added = responses.updated(mine, theirs)
    if text != mine:
        (dest / RESPONSES).write_bytes(text)
        (kept if mine is not None else copied).append(RESPONSES)
    said = responses.parse(text)
    copied += new_answers(dest, said.entries)
    if not was_ignoring:
        lines = ignore.read_text(encoding="utf-8").splitlines() if ignore.exists() else []
        lines += [x for x in ([f"{RESULTS}/"] if any(map(lab.runs, parts)) else []) + list(MADE) if x not in lines]
        ignore.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"{theirs.unit}\n\nIn {dest}:")
    for c in copied:
        print(f"  new       {c}")
    for k in kept:
        print(f"  kept      {k}" + (f", with {len(added)} question{'s' * (len(added) != 1)} added: "
                                    + ", ".join(e.qtag for e in added) if k == RESPONSES and added else
                                    ", with the course's new address" if k == RESPONSES else ""))
    if unit:
        work = Work(dest, said, portal, unit, numbered(unit, said))
        (dest / QUESTIONS).write_text(page(work), encoding="utf-8")
        print(f"  questions {QUESTIONS}")
    if why:
        print(f"\nNote: {why}. " + ("The questions are those of the last time." if unit else
              f"So {QUESTIONS} could not be made. Run this again later."))
    print()
    add_skill(Path.cwd())
    if (dest / vscode.BUILD).is_file():
        add_debugger(Path.cwd())
    warn_if_public(dest, [q for q in items.values() if kind_of(q) not in (LAB, PROJECT)])
    print(f"\nRead the questions in {shown(dest / QUESTIONS)}, and write your answers in the files. Then run:\n"
          f"  llmgrader_work check {shown(dest)}\n  llmgrader_work grade {shown(dest)}")
    return 0


def add_missing(theirs: responses.Responses, items: dict[str, dict]) -> None:
    """Add the questions that the portal has, and an old copy of the course repository has not."""
    has = {e.qtag for e in theirs.entries}
    names = {e.value.lower() for e in theirs.entries}
    for n, (qtag, item) in enumerate(items.items(), start=1):
        if qtag in has:
            continue
        kind = kind_of(item)
        entry = Entry(qtag, 0, FOLDER, ".") if kind == LAB else Entry(qtag, 0, LINK, "")
        if kind not in (LAB, PROJECT):
            name = f"{slug(qtag) or f'question-{n}'}.md"
            if name in names or name == RUBRIC.lower():
                name = f"question-{n}.md"
            entry = Entry(qtag, 0, FILE, name)
            names.add(name)
        theirs.entries.append(entry)


def new_answers(dest: Path, entries: list[Entry]) -> list[str]:
    """An empty file for each typed answer that has none."""
    made = []
    for e in entries:
        if e.kind != FILE or not e.value:
            continue
        try:
            path = dest / rules.clean_path(e.value)
        except RuleError as error:
            raise Stop(f"{RESPONSES}, line {e.line}: {error}") from None
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
            made.append(e.value)
    return made


def page(work: Work) -> str:
    asked = []
    links = work.unit.get("links") or {}
    for q in work.questions:
        points = sum(p.get("points") or 0 for p in q.item.get("parts") or [] if p.get("part_label") != "all") or next(
            (p.get("points") for p in q.item.get("parts") or []), 0)
        labels = [f"{p['part_label']} ({p.get('points')})" for p in q.item.get("parts") or [] if p.get("part_label") != "all"]
        entry = q.entry
        how = ("Not in responses.xml yet" if entry is None else f"Your answer goes in {entry.value}" if entry.kind == FILE
               else f"Put the link to your repository in {RESPONSES}" if q.kind == PROJECT
               else f"Your answer is the files in this folder. {RUBRIC} lists them")
        address_of = str(links.get(q.qtag) or "")
        asked.append({
            "heading": f"{q.number}. {q.qtag}" + ("" if q.required else " (optional)"),
            "points": f"{points:g} point{'s' * (points != 1)}" + (f". Parts: {', '.join(labels)}" if labels else ""),
            "text": str(q.item.get("question_text") or ""), "how": how,
            "address": work.portal.address.origin + address_of if address_of.startswith("/") else ""})
    return feedback.questions(work.said.unit, work.portal.address.origin, asked)


def units(course: Path) -> int:
    """List the units that can be started from a copy of the course repository."""
    given, course = course, course.expanduser().resolve()
    if not course.is_dir():
        raise Stop(f"{course} is not a folder. Give your copy of the course repository, such as ../course")
    found = []
    for f in course.rglob(RESPONSES):
        at = f.parent.relative_to(course)
        if any(p.startswith(".") or p in lab.SKIP for p in at.parts):
            continue
        try:
            found.append((responses.read(f.parent).unit, at))
        except (RuleError, Stop) as e:
            print(f"Note: {(given / at).as_posix()}: {e}")
    if not found:
        raise Stop(f"{course} has no unit with a {RESPONSES}. If it is an old copy of the course repository, update it with: git pull")
    # Unit 10 comes after unit 9.
    found.sort(key=lambda u: ([(int(p), "") if p.isdigit() else (-1, p.lower()) for p in re.split(r"(\d+)", u[0])], u[1]))
    here = Path.cwd().resolve()
    for name, at in found:
        print(f"{name}\n  {(given / at).as_posix()}" + ("" if here == course or not (here / at / RESPONSES).is_file() else
                                                 f"\n  started here, in {at.as_posix()}"))
    return 0


# ------------------------------------------------------------------ around it

def warn_if_public(dest: Path, typed: list) -> None:
    """Classmates could read the answers in a public repository."""
    if not typed:
        return
    link = repo.public_home(dest)
    if link:
        print(f"\nWarning: {link} is public, so your classmates can read the answers that you push there. Make it "
              "private, or do not push this folder.")


def add_skill(root: Path) -> None:
    """Copy the skill for the student's AI agent. The work can be done without it, so nothing here stops it."""
    try:
        copies = skill.install(root)
    except OSError as e:
        print(f"The skill for your AI agent could not be copied: {e}")
        return
    for state in dict.fromkeys(state for _, state in copies):
        at = " and ".join(shown(path) for path, s in copies if s == state)
        print({"new": f"Added a skill for your AI agent, in {at}. You can ask it: \"Grade this and give me the "
                      "feedback\", or \"I am stuck, how do I start?\"",
               "updated": f"Updated the skill for your AI agent, in {at}",
               "same": f"The skill for your AI agent is up to date, in {at}",
               "edited": f"Left alone, since it was edited: {at}. To get the new one, delete it and run this again"}[state])


def add_debugger(root: Path) -> None:
    try:
        if vscode.install(root):
            print(f"Added {vscode.LAUNCH}, to run a lab's steps in VS Code's debugger: open a file of the lab, and press F5")
    except OSError as e:
        print(f"The settings for VS Code's debugger could not be written: {e}")


def agent_setup(folder: Path) -> int:
    folder = folder.expanduser().resolve()
    if not folder.is_dir():
        raise Stop(f"{folder} is not a folder")
    add_skill(folder)
    return 0
