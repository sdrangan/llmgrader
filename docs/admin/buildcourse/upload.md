---
title: Uploading the Package
parent: Putting It Online
nav_order: 3
has_children: false
---

# Uploading a Solution Package 

Your course reaches students as a **solution package**: one ZIP file with the
course configuration and every unit, which you upload to the
[portal](../deploy/). You upload it once to add the course, and again whenever
you change it. Previewing on your laptop needs no upload.

After the first time, you can instead
[release the course from GitHub](./release.md) by pushing a commit, with no zip
and no sign-in.

## Ask the agent

> Check the course and build the package.

The agent validates every unit, checks for uncommitted changes in units you
weren't working on, builds `soln_package.zip`, and rebuilds the Gradescope
autograder of any unit it edited.

## Where it stops for you

1. **Before building, if other units have uncommitted changes.** The build
   packages every unit as it is on disk, so it names those files and asks.
2. **When the package is built.** It gives you the zip's path, lists which
   units changed, and gives you a way to preview them. Uploading is yours:
   the steps are below. The agent can do it only if you have set up
   [releasing from GitHub](./release.md), and only when you ask.

---

## Create the Solution Package

Once the [package configuration XML file](./pkgconfig.md) and the [unit XML files](./unitxml.md)
have been written, you can create the package.

* Activate the virtual environment with the `llmgrader` python package.
* Run 

```bash
create_soln_pkg --config llmgrader_config.xml
```

`create_soln_pkg` is a console script installed with the package, so it must be
run with the virtual environment active.  If `--config` is omitted, it looks for
`llmgrader_config.xml` in the current directory.

This script produces:

```
soln_package.zip
```

The ZIP contains the files at the root level (no nested folder).

---

## Validate the Package (Optional but Recommended)

Before uploading, you may want to inspect the ZIP:

- Ensure `llmgrader_config.xml` is present  
- Ensure all `<destination>` files listed in the config are present  
- Ensure filenames match exactly (case‑sensitive on Linux)  

If anything is missing, the portal will reject the package with a clear error message.

---

## Upload via the Admin Interface

Sign in to the portal [as an administrator](../setup/oauth.md) and open the
admin view with **File → Switch View → Admin**. An **Admin** menu appears.

### The first time: add the course

1. Select **Admin → Manage Courses…**.
2. Under **Add a course from a package**, choose `soln_package.zip`.
3. Click **Add Course**.

You don't type a name: the course's name and id are read from the package. The
course is then served at `https://<portal>/c/<course_id>/`, which is the
address to give students.

### After that: update the course

1. Select **Admin → Load Course Package…**.
2. Choose the **course** to load into.
3. Choose `soln_package.zip`.
4. Click **Load**.

For an update, the portal will:

- check that the package is for the course you chose
- extract the new ZIP to a temporary directory
- load `llmgrader_config.xml`
- validate and load all units
- replace the course's previous package, but only once the new one has loaded  
- show the new version, and name any question the new package no longer has

If you are looking at that course, the question, solution and rubric on screen
are redrawn from the new package. Students who already have the page open see
the old question until they reload it.

If any XML is malformed or missing, the upload will fail with a descriptive error.

---

## What Happens After Upload

After a successful upload:

- The package is extracted into the grader’s persistent storage
- Units are reloaded immediately
- The admin UI displays the course name and number of units

This means you can update course content at any time without redeploying the application.

---

## If the Upload Is Refused

The grader refuses an upload rather than half-applying it, and in every case
**the course keeps serving what it served before**.

**"This package is for a different course."**  The package's
[`<course_id>`](./pkgconfig.md#the-course-id) does not match the course you
selected, and the message names both. Because `create_soln_pkg` names every
archive `soln_package.zip`, an instructor running two courses has two
identically named files — this check is what stops one course's content
replacing another's. Either you picked the wrong file, or you picked the wrong
target course, or the package belongs to a course that does not exist yet and
should be created with **Add Course**.

**A validation or extraction error.**  A corrupt ZIP, a missing file listed in
the configuration, or a unit that fails schema validation. One invalid unit
refuses the whole package, rather than loading the course without it. A unit
with no questions yet is not an error. A package over 200 MB, or 600 MB
unpacked, is refused too. The package is
parsed in a temporary directory before anything is replaced, so the error is
reported and the live course is untouched. Fix the package and upload again.

---

## Serving More Than One Course

One portal can host several courses, each with its own units, students' saved
work and submissions. Creating, updating and archiving them is covered in
[Serving several courses from one portal](../deploy/courses.md).



