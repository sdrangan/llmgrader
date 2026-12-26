# The course config, the package and a preview

The goal is a course config that lists every unit and image, a package
built from it, and a way for the instructor to see the content before
students do. Everything here is free and local. Uploading is the
instructor's (stop 5).

The manual is `docs/admin/buildcourse/pkgconfig.md` (the config),
`docs/admin/buildcourse/upload.md` (build and upload),
`docs/admin/buildcourse/htmlnotes.md` (HTML preview) and
`docs/admin/deploy/local.md` (running the portal locally).

## Adding a unit or an image

**A unit** is in the course only if `llmgrader_config.xml` lists it under
`<units>`, with a `<name>` (what students see), a `<source>` (the file,
relative to the config) and a `<destination>` (its file name in the
package). Copy the form of the entries already there. The order of
`<unit>` entries is the order on the portal.

**An image or folder of images** goes under `<assets>`, as a `<source>` in
the repository and a `<destination>` in the package. Unit XML then refers to
it as `/pkg_assets/<destination>/...`. Prefer adding a file to a folder
that is already mapped over adding a new mapping.

A unit can start with a short `<id>`, which links and slides use to open its
questions (`docs/admin/buildcourse/links.md`). Name the topic, such as
`multipath`, not the number, which changes when units move. Never change one
that exists: it may be printed on slides.

Don't touch `<course_id>`. Changing `<name>` or `<semester>` only changes
the banner: the portal keeps the id it registered.

Then validate the whole course:

```
llmgrader_validate
```

## Previewing

Two free ways, for the instructor to look at, since you can't see a page:

- **One unit as HTML**: `create_qfile --input <unit file> --soln` writes
  `<unit>_soln.html` beside the unit, with the solutions, math and images
  rendered. Without `--soln` it is the student's view. Give the instructor
  the path. Both files are build output, so don't commit them unless the
  course already tracks such files.
- **The whole portal, locally**: after building (below), the instructor
  runs `python run.py --soln_pkg <course root>/soln_package` in their LLM
  Grader checkout and opens `http://127.0.0.1:5000/`. That is a server they
  start and stop. Give them the command. If you can run a background
  process and show a page beside the conversation (the Claude desktop app's
  browser pane), offer to start it and open it there instead, and stop it
  when they're done. Grading there uses an OpenAI key they enter themselves
  under **File -> Preferences**, so it costs money like any grading; never
  enter a key for them.

## Building the package

`create_soln_pkg` rebuilds **every** unit in the config, from whatever is on
disk. So before building:

```
git status --short
```

If a unit other than the ones you were working on has uncommitted changes,
it will go into the package too. Name those files and ask whether to build
anyway.

Then, from the course root:

```
create_soln_pkg --config llmgrader_config.xml
```

It validates first and stops on any error. It replaces `soln_package/` and
writes `soln_package.zip`. If the course has an `llmgrader_mcp_config.xml`,
it also builds the course MCP's materials, and can stop on a problem there.
That is a separate configuration (`docs/admin/mcp/`): report the problem,
and don't change the MCP config unless asked.

## Gradescope autograders

A problem graded through Gradescope has an `autograder/` folder beside its
unit, holding a copy of the unit (`grade_schema.xml`) and `autograder.zip`.
Both go stale when the unit changes. If you edited such a unit, rebuild
from the unit's folder:

```
build_autograder --schema <unit file>
```

Use the course id the existing autograder was built with (`--course-id`, or
`$LLMGRADER_COURSE_ID`). See `docs/admin/gradescope/gradescope.md`. It only
writes files. Uploading the new zip to Gradescope is the instructor's.

## Stop 5: the package is built

Report:

- the path of `soln_package.zip` and the number of units in it;
- which units changed since the last commit (`git status`);
- any autograder you rebuilt;
- the preview command or HTML paths.

Uploading the package is the instructor's, in the portal's admin view: **Admin
-> Manage Courses** (Add Course) the first time, **Admin -> Load Course
Package** after that (`upload.md#upload-via-the-admin-interface`).
The portal checks the package's course id and validates it before replacing
anything, so a wrong or broken package is refused and the course keeps
serving what it had.
