# Plan: file submissions from GitHub or the student's computer

**Status: all four steps are built (2026-12-29). Step 1 is merged.** A real
fine-grained token was confirmed to work on 2026-12-31, on the raw host too. Sundeep agreed to all four
decisions on 2026-12-29, as recommended. It extends `lab_documents.md` and
`lab_checks.md`. The request it answers is at the end, word for word.

None of the requests that this one replaces has started: no branch has unmerged work on
private repositories, trying a folder, Claude models for repository questions, or required
files with web search.

## In brief

- **One new attribute:** `<submission sources="folder, zip, github">`. Without it, only
  public GitHub, as now.
- **The browser picks out the files, for a folder and for a zip.** The portal receives only
  the listed files, so it never opens a zip or sees the rest of a folder.
- **Every source ends in the same function** that GitHub and the grading tests use today
  (`read_files` and `read_results` in `lab_submission.py`). Limits, warnings, prompt, scoring
  and feedback are therefore shared.
- **Three steps:** folder and zip; then skill, validation and docs; then private GitHub.
- **After step 1, Sundeep can try Lab 1** as an admin, with no change to the course.

## Decisions

| | Question | Agreed |
|---|---|---|
| 1 | The database keeps the full text of every submitted text file, inside `raw_prompt`. Keep it for uploads and private repositories? | **No.** Store each file's name, size and hash in place of its text |
| 2 | May the portal's start command change, so that one slow upload does not block everyone? | **Yes**, before students upload. See "The portal's one worker" |
| 3 | Should the Gradescope download include uploaded files? | **Yes, as a later step.** See "Gradescope" |
| 4 | If GitHub's raw host does not accept a fine-grained token, may the token go to `api.github.com` as well? | **Yes.** Only step 3 needs the answer |

## Where the request and the code conflict

1. **Files are kept today.** `Grader.grade` stores the whole prompt in
   `submissions.raw_prompt`, and the prompt holds the text of each student file. An admin can
   read it on the submission page. Images are not stored. This is decision 1.
2. **The portal serves one request at a time.** It runs one gunicorn sync worker, which is busy
   for as long as an upload takes to arrive. This is decision 2.
3. **A required file list with `web_search` is accepted today**, with a warning that the tool
   "is not needed". The model is in fact given both, and Claude models refuse the question. An
   error in the shared parser would make a portal drop such a unit when it starts. So
   `llmgrader_validate` will report an error, and the portal will keep loading the unit.
4. **`<submission type="github">` is required by the schema.** `type` becomes optional, and
   stays accepted. An older portal refuses a package that has `sources`, so the portal is
   upgraded first.
5. **Many messages assume a push**: "and push again", "check that your work is pushed", "Submit
   a link to a folder in your public GitHub repository", "You upload nothing". They are in the
   portal, the page, `RUBRIC.md`, `get_question`, the student tool and the docs. Each needs
   wording for its source.
6. **Nothing says who made a grade.** There is no column for a test, and the Analytics presets
   count every row.
7. **A grading job stays in memory for an hour** after it ends. Files and tokens must be
   removed from it as soon as they have been used.
8. **CI does not run the browser tests** (`tests/ui`). The zip is read in the browser, so its
   tests run by hand before a merge. Everything that protects the portal is on the server, and
   is tested in CI.

## Names

| Name | In the XML | Model reads |
|---|---|---|
| Typed answer | neither element | The text and attached images |
| File submission | `<submission>` | The listed files |
| Open project | `<tool>web_search</tool>` | A public link, by searching |

"Lab" stays as the name of one use of a file submission: the student tool, `lab.json` and the
lab pages keep it. No element, module or saved answer is renamed.

## The XML

```xml
<submission sources="folder, zip, github, private-github">
  <file id="code" path="lab.py" alt="lab.ipynb">All of the code</file>
  <file id="plot" path="results_final/plot.png">The plot</file>
</submission>
```

| Source | Meaning |
|---|---|
| `github` | A link to a public repository |
| `private-github` | A link to a private one, read with the student's token (step 3) |
| `folder` | A folder on the student's computer |
| `zip` | The same files, in a zip |

- **The order matters.** The page shows the sources in this order and selects the first, so the
  first is the one the instructor recommends. No second attribute is needed.
- No `sources` means `github`. `type="github"` alone means the same.
- The values are checked in `lab_documents.py` and not by the schema, so that the message can
  name the unknown source and list the four.
- Until step 3, `private-github` is reported as not available yet.

## The question page

The list of files stays. Below it, a row of choices replaces the single link box:

```
Submit from:  (•) Folder   ( ) Zip file   ( ) GitHub link

[ Choose the lab's folder ]

These files will be sent:                        for part: All
  lab.py                          4 KB
  results_final/plot.png         81 KB
  results_final/lab.json          1 KB   what the checks found
  helpers.py                      2 KB   used by your code when the checks ran
Not found: README.md

                                                  [ Grade ]
```

- **With one source, there is no row of choices.** A question that allows only `github` looks
  as it does now.
- **An admin sees all sources**, with those that students don't get marked "admin only". This
  applies to file submissions only: the other two types have no file list.
- **Folder** uses `<input webkitdirectory>`, which current browsers support. The browser's own
  prompt may say that it will "upload" every file in the folder. The page says beforehand that
  only the files listed are sent.
- **Zip** uses JSZip, which the page already loads. If everything is in one top-level folder,
  that folder is skipped.
- **If the files are one level down**, as when the whole repository was chosen, the page says
  which folder seems to be right. It does not choose it.
- **Choosing once serves every part**, until the page is reloaded. The list follows the Part menu.
- **After a reload, the folder has to be chosen again.** The grade and feedback are kept. The
  files are not: browser storage is too small for them.
- **If a file changed after it was chosen**, the browser refuses to read it. The page then says
  which file, and asks for the folder again.

Which files are sent: the listed ones for the chosen part, the checks' record
(`results_final/<part>.json`), and the student's own modules named in that record, up to the 10
that the portal compares today.

## What the portal receives

`POST /c/<course>/grade/jobs` accepts a second form, `multipart/form-data`: the fields it takes
now, as JSON, the source, and the files. In order, before any thread starts or model is called:

1. The request is limited to `MAX_TOTAL_BYTES` (20 MB) plus a small allowance.
2. The source must be one that the question allows, or the user an admin. Otherwise 403. This
   covers every source, a GitHub link included.
3. Each path must be clean (`lab_rules.clean_path`), appear once, and be one that the question
   can use. Anything else refuses the whole request.
4. The files go into memory as `{path: bytes}`, and `read_files` applies the limits it has now.
   **They are never written to the portal's disk by our code, and never run.** The web framework
   may hold a large file in a temporary file while the request arrives, and deletes it.

After `read_files`, the job drops the bytes. The parsed copy goes when the grade ends.

**Why the browser opens the zip.** The request asks for a limit on the unpacked size, and for
unsafe zips to be refused. If the portal never opens one, neither can harm it, and there is one
upload path to secure in place of two. The browser still refuses a zip with more than 20 MB of
needed files, an encrypted one, and one where a needed path appears twice.

### Code

- `lab_submission.py`: a new `read_upload(files, listed, checks)`, a small `read` function over
  a dictionary. `Submission` gains `source`, and the messages take their last words from it.
  `summary()` says "uploaded" and gives the hashes where GitHub has a commit.
- `routes/api.py`: the second request form, the source rule, and `is_test`.
- `static/js/file-submission.js`: new, for choosing, unpacking and listing. `app.js` only calls it.
- `lab_documents.py`, `unit.xsd`: `sources`.

## What is recorded

| | Public GitHub | Upload | Private GitHub |
|---|---|---|---|
| Answer | The link | "Uploaded: lab.py (sha256 ...), ..." | The link |
| Version | Commit | Names and hashes | Commit |
| File text in `raw_prompt` | As now | Left out | Left out |
| Feedback | "from commit abc1234" | "uploaded", with short hashes | "from commit abc1234" |

- New columns: `submission_source`, `submission_files` (names, sizes and SHA-256), and `is_test`.
  They are added in the way `submission_commit` was.
- **What is still kept from a private file:** whatever the model quotes in its feedback and
  explanation. That cannot be removed reliably.
- **What decision 1 costs:** if a student disputes a grade, the database cannot show what was
  graded. The hashes can confirm a copy that the student provides.
- The folder's own name is not sent, since it may hold a student's name.
- **Tests.** A signed-in admin's grade of a file submission is stored with `is_test = 1`. The
  Analytics queries leave those rows out, and a new preset shows them. Its tokens still count
  toward the free limit if it used the portal's key, since they were paid for. Admins' grades of
  the other two types are unchanged.

## The portal's one worker

A 20 MB upload at 5 Mbit/s takes about 32 seconds. If Render passes it on as it arrives, no other
page opens in that time. I found nothing from Render that says whether it holds uploads first.

Typed answers with photos have the same problem already, but they are smaller.

**Recommendation:** in `rangan-portal`, let the worker use threads:

```bash
gunicorn --workers 1 --worker-class gthread --threads 8 --timeout 120 "llmgrader.app:create_app()"
```

It stays one process, so the jobs in memory still work, and the development server already runs
this code with threads. Tested on 2026-12-29 with three uploads of 10 seconds each: another page took
9 seconds with the sync worker, and no measurable time with threads. 400 mixed page and MCP
requests, 16 at a time, all succeeded with both. Sundeep makes the change in Render, before students
upload.

## Private GitHub (step 3)

- **Preferences** gets a "Private repositories" list: owner/repository, token, Test, Remove.
  It is in the browser's `localStorage`, as API keys are, and separate from them.
- **Matching is exact**, on owner and repository together, ignoring case. The browser chooses the
  token, and the server checks again that it belongs to the repository in the link.
- **Sent only when the student selects Private GitHub** for that request. The server refuses a
  token that comes with any other source.
- **The path of a token:** request, job, fetch, gone. It is removed from the job before the
  model is called. It is never in the answer, the link, the prompt or a log line, and error
  messages are fixed texts, not GitHub's own.
- **Addresses:** the two that are used now, with no redirects, as now.
- **The cache is skipped** for a request with a token: nothing is stored, and nothing is read. So
  no other request can be given a private file.
- **Test** runs in the background and the page asks for the outcome, since no request may wait
  for GitHub.
- **Messages** for: no token for this repository; wrong or expired; valid, but not for this
  repository or without Contents access. GitHub may answer the same way for some of these. If
  so, the message names both.

**Confirmed on 2026-12-31: it does.** Reports disagree on whether `raw.githubusercontent.com` accepts a
fine-grained token, and I found no GitHub page that settles it. If it ignores one, every file
would look missing. The test needs a small private repository and a token from Sundeep. If it
fails, GitHub's documented contents API is the way, and that is a third host (decision 4). Its
limit on requests is then per student, and not shared by the class.

**As built,** both are in place, since no token was there to try. The raw host is asked first. When it
answers 404, the contents API is asked too, and the first of the two to give a file is used from then on.
So a student's token goes to `api.github.com` only if the raw host refuses it, or a file is missing.

## The student's tool (`llmgrader-lab` 0.4)

- `lab.json` gains `"sources"`. The format number stays: I checked that 0.3 ignores the new key.
- `check --submit` checks files and results as now, and then:
  - **the lab allows GitHub, and the folder is in a repository on GitHub:** the Git checks, and
    the link;
  - **otherwise, if the lab allows a folder or a zip:** no Git checks. It says which folder to
    choose, or which files to put in the zip;
  - **`--upload`** chooses the second for a student who has a repository but wants to upload.
- A private repository is `[FIX]` only if the lab does not allow `private-github`. If it does, the
  line says that a token is needed. If the lab allows uploads, it says that too.
- `start` and `copy_results` stop saying that the work must be on GitHub, where it need not be.

An older tool still works. It tells a student with a private repository to make it public, so
labs that allow more sources ask for 0.4.

`RUBRIC.md` and `get_question` list the allowed sources and give instructions for each. The
course's `RUBRIC.md` and `lab.json` change when the lab is next published.

## Authoring skill, validation and docs (step 2)

- `question.md` in `llmgrader-course-authoring` starts with choosing the response type: the three
  cases, one line on why, and a question only if it is unclear.
- A new `files.md` covers any file submission: the one message that asks for files, sources, the
  recommended source, checks, starting files and documents. `lab.md` keeps what is special to a lab.
- `examples/` gets a unit for each response type and one for each choice of sources. A test runs
  `llmgrader_validate` on every one.
- The skill suggests trying an example solution from a local folder before students get the
  question, and never changes the sources of an existing question unasked.
- The grading-tests skill does not change: `<submission_dir>` already reads a folder.
- `llmgrader_validate`: an unknown source, a repeated one, and `web_search` with a file list, each
  explained with the names above.
- Docs: a student page on submitting files, with a section for each source; `labs.md`,
  `labformat.md`, `unitxml.md` and `projects.md`; and the changelog's "Upgrading". The page on
  fine-grained tokens comes with step 3.

## Gradescope

Today the download has a link that a person can open. For an upload it would have only names and
hashes, so a person could not see the work.

**Proposed, as step 4, and not built without a yes:** keep the files of the last grade in the
browser (IndexedDB), and add them to the zip under `files/<question>/`. The signed
`results.json` already has their hashes, so a reviewer can tell whether they are the graded ones.
The autograder does not change.

**As built,** a private repository has only its link in the download, which a reviewer cannot open without
access. The portal does not send its files back to the browser.

## Steps

| | What | Useful by itself because |
|---|---|---|
| 1 | Folder and zip on the page and the server, `sources`, recording, `is_test`, source-specific messages, `llmgrader-lab` 0.4, `RUBRIC.md` and `get_question`, a short student page | Sundeep can try Lab 1, and a course can allow uploads |
| 2 | Skill, examples, `llmgrader_validate` messages, authoring docs | An instructor's agent offers the choices |
| 3 | Private GitHub, with its docs and skill text | Students need not publish their work |
| 4 | Uploaded files in the Gradescope download, if agreed | A person can review an upload |

Each step is a pull request. A merge to `main` deploys the portal, so each merge is Sundeep's.

**Cost.** Building and testing need no paid calls: the tests use a fake model. Trying Lab 1 is one
paid grade for each press of Grade, and Sundeep's to make.

## Tests

| What | Where |
|---|---|
| Folder, zip, public and private GitHub, from the page to the feedback, with a fake model | `tests/ui`, by hand before a merge |
| The same files from every source give the same prompt | CI |
| A source that is not allowed: refused for a student, accepted for an admin | CI |
| Paths outside the folder, absolute, repeated or not listed; too large in one file and in all | CI |
| A zip with `../` names, a huge unpacked size, a password, one top-level folder | `tests/ui` |
| No file text in the database for an upload or a private repository, and no files left in the job | CI |
| `introwireless` and `introwireless-soln`: a token for one is never sent for the other | CI and `tests/ui` |
| A private file fetched with a token, then asked for without one | CI |
| A marked token, searched for in the prompt, output, every database column, `scratch/`, the job's answer and every error | CI |
| A redirect is refused, and the token does not follow it | CI |
| Results out of date, from an upload; a missing module | CI |
| Existing fixtures and `example_repo` load, and give the same prompt as before | CI |
| `check --submit` in and out of a repository, and with `--upload` | `lab_tool`, on Linux, Windows and Mac |

## Room for later: an open project that the portal reads

Not built. Two choices leave room for it. Each source is a `read(path)` function, so a
`list_files` can be added beside it. The commit and hashes are recorded for each grade, not for
each file list. An upload would need another rule for what the browser sends, since such a
question has no list. Questions with `web_search` stay as they are.

## The request

From an agent working on introwireless, passed on by Sundeep on 2026-12-29.

```text
FILE SUBMISSIONS: let students hand in files from GitHub or their computer

First, save this as plans/file_submissions.md, with your design for the
page, the XML and the order of work. List anything here that conflicts with
the code. Show Sundeep the plan, and build only after he agrees.

This replaces earlier requests about private repositories, trying a folder,
Claude models for repository questions, and mixing required files with web
search. If any of those has started, say so and stop to ask.


WHY
- An instructor's example solutions are private, and the portal reads only
  public repositories. So nobody can try a lab in the portal without
  publishing a solution.
- Students should not have to make their work public.


1. NAMES
A question has one of three response types. Use these names in the docs, the
page and the skills:
- Typed answer: text and images.
- File submission: a list of files that the author names (<submission>).
  "Lab" is one use of it.
- Open project: text with a public link, which the model browses with
  <tool>web_search</tool>.
Keep the XML element names, existing packages and saved answers working.


2. SOURCES
Let the author list the sources that a <submission> allows: public GitHub,
private GitHub, folder, zip. If none are listed, only public GitHub, as now.
The student picks one on the question page. An admin may use any source on
any question, to try it. Check both rules on the server.

a. Folder: a folder picker. The browser sends only the files that the
   question lists, the check results, and the files needed to tell whether
   those results are current. Show the list before sending.
b. Zip: the same files, from a zip. Accept one top-level folder.
c. Public GitHub: as now.
d. Private GitHub: a "Private repositories" list in Preferences, with a
   token for each repository, and a button to test it.
   - Keep tokens in the browser. Send one only with that user's own
     request, and never store or log it on the server.
   - Use a token only if owner and repository match exactly, ignoring case.
     Never match by prefix: sdrangan/introwireless is a prefix of
     sdrangan/introwireless-soln.
   - Send it only to github.com and raw.githubusercontent.com, and refuse
     redirects. Confirm that fine-grained, read-only tokens work for both.
   - Only the portal's own code uses it. Never put it in a prompt, a tool
     call, feedback or an error message.
   - A cached private file must not be readable by a request without the
     token.
   - Give clear messages for a missing, expired or refused token.


3. AFTER THE FILES ARRIVE
All sources share one path: the same size limits, warnings before any paid
call, one part or All, prompt, model, scoring and feedback. Reuse
lab_submission.read_folder where it fits.
- Uploads are untrusted. Never run them. Refuse paths outside the folder,
  and limit the unpacked size of a zip. Delete them after grading.
- GitHub: record the commit, as now. Upload: record the file names and
  hashes, and say "uploaded" in the feedback.
- Mark an admin's try as a test, and keep it out of student statistics.
- Check what the submissions database keeps from private files, and tell
  Sundeep.
- Propose whether the Gradescope download should include uploaded files, so
  that a person can review them. Ask before building that.


4. STUDENT TOOL
llmgrader_lab check --submit should also serve a student who uploads: check
the files and the results, skip the Git steps, and say what to upload.
A private repository should not be reported as an error if the lab allows
it. Put the allowed sources in lab.json, and in the instructions of
RUBRIC.md and get_question.


5. AUTHORING SKILL
Update llmgrader-course-authoring, so that an agent helping an instructor
offers the choices and writes the right XML.
a. For a new question, work out which response type fits, and say why in a
   line. Ask only if it is unclear.
   - Typed answer: text, math, short code, a photo of handwritten work.
   - File submission: files that can be named in advance. Plots are seen,
     and every student is graded on the same files.
   - Open project: files that can't be named in advance. Say its limits:
     OpenAI models only, plots are not seen, no fixed version is graded.
b. For a file submission, ask in one message: which files, with exact names
   and the part that uses each; which sources to allow, suggesting all four
   with a line on each; which one to recommend to students; and whether it
   needs checks, starting files or reference documents.
c. Give a complete XML example for each response type and for the choices of
   sources. Test that each one passes llmgrader_validate.
d. Write the students' instructions to match the allowed sources.
e. Before students get the question, suggest that the instructor try an
   example solution in the portal from a local folder.
f. Never change the sources of an existing question unless asked.
Update the grading-tests skill if test cases change.


6. VALIDATION AND DOCS
- llmgrader_validate explains mistakes in these terms: an unknown source, or
  web_search together with a file list.
- Student guide: how to use each source, how to make a fine-grained token
  (one repository, Contents: read-only, an expiry date), and that a new
  upload is needed after each change.
- Authoring pages: the three response types, the sources, and trying a
  solution before class.
- Changelog: say what a course must do to allow more sources.


7. TESTS
Every source, end to end. A source that is not allowed is refused on the
server, and so is a non-admin who tries to use one. The prefix case. The
cache case. A token never reaches a prompt, log, database row or error.
Unsafe and oversized zips. Old packages behave as before.


ORDER
Ship in steps, each useful alone:
1. Folder and zip, for students and admins. This lets Sundeep try Lab 1.
2. The authoring skill, validation and docs for those.
3. Private GitHub, with its docs and skill text.


NOT NOW, BUT LEAVE ROOM FOR IT
An open project where the model reads the repository through the portal,
with list_files and read_file, instead of web search. It would work for
private repositories and Claude models, show plots, and grade one fixed
commit. Do not build it yet. Questions with web_search stay as they are.


Paid grading calls are Sundeep's to run. Say the cost and ask first.
```
