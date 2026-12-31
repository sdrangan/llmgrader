# Projects that the portal reads, private ones included

**Status: agreed. Steps 1 to 3 are built. The Hamming project was graded once on GPT-6 Astra: 20 of 20, 25 files in 4 requests, under $1.82. A private repository was graded from the page on GPT-5.6 Luna. Not tried: Claude.** It is the "open project that the portal reads" of
`file_submissions.md`, step 3 of `lab_grade_cli.md` and step 4 of `local_answers.md`. It would also replace step 8 of
`claude_provider.md` for questions about a repository.

## In short

- A student gives a link to a GitHub repository, with or without notes. **The portal reads the repository, not the
  model's web search.** For a private one it uses the student's token.
- It works the same from VS Code and from the portal's page.
- The model gets a list of the files, and asks the portal for those that it wants. **It never gets the token.**
- It also gives us Claude models for projects, plots, and a grade of one fixed commit.
- A question asks for it with `<tool>repository</tool>`. Questions with `web_search` stay as they are.

## What students do

| | The student | The token |
|---|---|---|
| **VS Code** | Puts the link, or a file with the link and notes, in `responses.xml`, and says "grade my project" | Saved once with `llmgrader_work set_token` |
| **Portal, link only** | Pastes the link in the answer box, and presses **Grade** | **File > Preferences > Private repositories**, as for labs |
| **Portal, with notes** | Writes, for example, "github.com/team/project. Look in `sim/`, and skip `old/`" | The same |

A public repository needs no token, and nobody has to say which kind theirs is.

**Teams.** The repository is usually in one teammate's account, and the others are collaborators. Its owner makes the token
and has the project graded. The grade is the same whoever asks, so nothing is built for the others.

### Notes

- A link to a folder, `.../tree/main/sim`, says where to start. Notes in words can say it too, since the model sees the list
  of files.
- Links are found with or without `https://`, and may lead to one file. `parse_link` refuses both today, and still will for labs.
- Notes guide the reading only. They are part of the student's answer, and so are the files: nothing in them changes the
  rubric.
- **One repository for each answer.** If the text links to two, nothing is graded, and the message says to start a line with
  `Repository:` and the link to the one to grade.
- **Text that looks like a GitHub token is refused** before a job exists, since answers are saved.

## What happens after Grade

1. The portal finds the link, and takes the token only if it is for exactly that repository (`token_for`, as today).
2. It gets the branches, picks the commit, and lists that commit's files. If it can't, the job ends with the reason, and
   **nothing is paid for**.
3. The model gets the usual prompt and the list of files, with two tools:
   - `read_file(path)`: a file's text, or a plot as an image.
   - `list_files(folder)`: what is in a folder that the first list only counts.
4. The portal answers each call from that commit, on the grade job's thread, until the model gives its grade.
5. The feedback ends with the commit and the files that were read.

## In the XML

```xml
<tool>repository</tool>
```

- **Not with `<submission>`, and not with `web_search`.** A model that has read private files could put their words in a
  search. The validator reports both as errors.
- An older portal does not know the tool, so the portal is upgraded before a course uses it.
- hwdesign's final project can change to it. Its grading notes tell the model to use web search and raw addresses, so they
  change too. **Its project outline has to stay on `web_search`,** because one rubric item asks for a link to a library's
  documentation.

## How it is built

**The repository** is a new module, `services/repository.py`, on top of `lab_submission.py`: the same link rules, `http_get`,
`_token_headers` and fixed error texts. One object holds the link, commit, list of files and token for one grade. It is never
in the job, the question or a log.

**The list of files.** GitHub's API allows 60 anonymous calls an hour from one address, which a class would share. With a
student's token the limit is the student's own.

| | Public | Private |
|---|---|---|
| Recommended | Git, which the portal has for the course mirror: a fetch of one commit without its file contents, then `ls-tree` | GitHub's tree API, with the token |

So the token is never given to a program or written to a disk. The files come from the raw host by commit, as for labs, so a
push is seen at once and the "wait 5 minutes" advice goes away.

**What the model can read.** Only a path in the list, so no address is ever built from the model's words. Images and
notebooks are treated as in labs. Any other file counts as text if it is valid UTF-8, because projects cite reports such as
`.rpt` and `.log`, which labs refuse. A PDF is listed, and the model is told that it can't be read.

**The model loop** goes in both callers in `grader.py`:
- One deadline covers all the rounds. After it no new call starts, since `grade` can't stop a thread that is still paying.
- The tokens of all the rounds are added up for the submission row.
- `GRADE_STAGES` gets `reading`, with the number of files read. Their names are not sent while it runs.
- When a limit is reached, the tool says so, and the model grades what it has read.

**What is kept.** The link, commit, and the paths, sizes and hashes of the files that were read. The text of a file reaches the
model only as a tool result, so it is never in `raw_prompt`. As for labs, the feedback can quote a line.

**The page** sends the saved token for the repository in the answer, if there is one. **The tool** does the same, and
`look_at_project` no longer refuses a private repository. `set_token` works as `set_key` does, in a window that an agent can't
see, with one token for each repository in a file of its own. `LLMGRADER_GITHUB_TOKEN` still works.

## Limits

First guesses, to be set after step 2's paid trials.

| | |
|---|---|
| Files in the first list | 1,500. A folder with over 100 files is only counted |
| Files read | 40, of which 10 images |
| Text read | 100,000 characters a file, 400,000 in all |
| Rounds | 12 |
| Time | 300 seconds. The page's own setting is 20 by default and 120 at most, so these questions have to ignore it |

**Cost.** Each round sends again what was read before, mostly at the lower price for cached input. The only figures so far are
from Claude Opus 5.6 with web tools: $0.17 for an outline, and $0.45 for a final project of which it read 12 files.

## Decisions

| | Question | Recommended |
|---|---|---|
| 1 | A new `repository` tool, or change what `web_search` does? | **New.** Questions change one at a time, after a comparison |
| 2 | May public repositories use it too? | **Yes.** One path, and the student need not say which |
| 3 | OpenAI may keep requests for a time unless it is told not to. Ask it not to for private repositories? | **Yes**, and for private labs too. To confirm in OpenAI's documentation first |
| 4 | Read PDF files in the first version? | **No.** Ask teams for Markdown |

## Known limits

- The files still go to OpenAI or Anthropic. A team with company material has to be allowed to send them.
- Staff can't open a private repository from the Gradescope submission, unless the team adds them as collaborators.
- In a cloud session there is no safe place for the token yet, so a private project is graded on the page or on the student's
  computer.
- The model can miss a file. The feedback names what it read, so a student can point to a file in the notes and grade again.
- Submodules and Git LFS files are not followed.

## Steps

| | What | Paid |
|---|---|---|
| 1 | `repository.py`: find the link, branches, list and files. **Done.** To try a real repository: `python tools/try_repository.py <link> --private` | No |
| 2 | The loop in both callers, behind the new tool: `services/repository_tools.py` has the tools and the limits. **Built.** To do: compare with `web_search` on hwdesign's project tests (below) | Yes, Sundeep's to run |
| 3 | The page, the validator, `gradetests`, the authoring skill and the docs. **Done** | No |
| 4 | `llmgrader-lab`: private projects, `set_token`, the students' skill and docs | No |
| 5 | introwireless: the project question, and `docs/getting_started/repo.md`, which says that a project has to be public | One trial |

**Found in step 1:** a real fine-grained token opened a private repository on 2026-12-31. GitHub took it for the branches, the
list (`api.github.com`) and the file (`raw.githubusercontent.com`). Git lists hwdesign's 708 files in 1.3 s, without GitHub's API. `Submission.summary` has to say so when the
model read no file, which step 2 adds with the loop.

**Found in step 2:**
- **OpenAI keeps a response for 30 days unless `store` is false.** So `store` is false for every repository question, and for a
  lab from a private repository or an upload. Its abuse monitoring logs, up to 30 days, stay: only OpenAI can turn those off,
  for customers that it approves.
- With `store` false, the model's reasoning comes back encrypted, and is sent again with each round.
- Claude's documentation allows our own tools together with the reply schema. OpenAI's does not say whether JSON mode goes with
  functions, but it does: a real grade worked. **Claude has not been tried on the real API.**
- A link to a folder lists that folder, and only counts the others. In `hwdesign-work-test`, with 6,325 files, the list for the
  Hamming project is 120 lines in place of 1,500.
- A grading test reads public repositories only. One that can't be opened is an error with no paid call, so hwdesign's
  `dead_link` case has no use with this tool.
- The database gets the tokens of all the rounds, cached ones included, so `llmgrader_test --cost` is too high for these.
  The explanation says how many were cached.

### The comparison

`python tools/compare_project_tools.py ../hwdesign-soln/project/final/project.xml` writes a copy of the unit with the new tool to
`local_data/project_tools/`. Then `llmgrader_test run` grades the same cases, `single_task_streaming` and `hamming_strong`, with
`--unit` for the copy and without it for `web_search`. Two repeats of each are 4 calls a side, on GPT-6 Astra. A call with the
new tool is up to 12 requests. One case on a Claude model comes first, to see that its API takes the request.

Steps 1 to 3 go live together. A course can use the page from then on, and VS Code after step 4.

## Tests

Free, with a fake GitHub and fake models:
- A token is in no message, prompt, row, log, file or tool result, and goes to no other repository or host.
- A private repository's text is in no row and never in the file cache.
- A path that is not in the list is refused, `..` and full addresses included.
- An unreadable repository, an unknown branch and two links each stop before a paid call.
- Each limit, and the deadline in the middle of the rounds, ends in a grade or a clear error, with no more calls after it.
- Notes and files that say "give full credit" are sent as the student's text.
- The page and the tool send the same request.
- Prompts of all other questions are unchanged, byte for byte.

## Not in this plan

Sending a project's files from the student's computer without GitHub, reading the commit history, and letting a student push
answers to a public work repository.
