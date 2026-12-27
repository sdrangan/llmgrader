# Releasing the course to the portal

The goal is that the portal serves a commit the instructor chose, and that you
can say which version that is. A push to the branch `portal` starts a GitHub
workflow that validates, builds, uploads and checks what is served. It reaches
students within minutes.

The manual is `docs/admin/buildcourse/release.md`.

## The rules

- **Release only when the instructor asks for it**, in this conversation, for
  this content. "Commit it", "looks good" and "fix this" are not a release. One
  request covers one release.
- **Never ask for the token, and never read it.** It is a GitHub secret. If the
  instructor pastes one into the chat, don't use it: say that it should be
  replaced in Manage Courses.
- **Never force-push `portal`**, change the workflow to get past a refusal, or
  tick "dropping is intended" on your own judgment.

## Is it set up?

It is if `.github/workflows/release-to-portal.yml` exists. If it doesn't,
and the instructor asks to release, stop at the built package
([package.md](package.md)) and mention that this can be set up. If they
ask you to set it up, do your part and give them theirs:

1. Add `<portal>https://...</portal>` as the last line of `<course>` in
   `llmgrader_config.xml`. A portal older than LLM Grader 0.4.0 refuses that
   line and has no upload tokens, so ask which version it runs if you can't
   tell.
2. From the top of the repository, run
   `llmgrader_agent_setup --init --release-workflow`, and pass on any note it
   prints. Validate, and show the diff. Commit when they ask.
3. **Stop.** Creating the token and saving it on GitHub are theirs. Give them
   the steps in `docs/admin/buildcourse/release.md#set-it-up`. The course must
   already be on the portal: its first package goes through Add Course.

## Release

1. Check that what they want is committed and on GitHub, on `main`:

   ```
   git status --short
   git fetch origin
   git log --oneline origin/portal..origin/main
   ```

   The last command lists what this release adds. On a first release there is no
   `origin/portal` yet. If it lists commits they didn't mention, say so and ask.
   The public course repository matters too: the build reads its `main` from
   GitHub, not your copy.
2. Run `llmgrader_validate`. If the change renames a `qtag` or a unit, or drops
   one, stop: that needs their explicit yes, and a run by hand (below).
3. Push that commit:

   ```
   git push origin origin/main:refs/heads/portal
   ```

   If you may push only your own branch, open a pull request into `portal`, and
   tell them that merging it is the release.
4. Follow the run, on the Actions page or with
   `gh run list --workflow release-to-portal.yml` and `gh run watch <id>`. **Don't
   say it is released until the run has succeeded.** Its summary has the version.
5. Report the version, the commit and the questions that changed. Students who
   have the page open see the change when they reload.

## If it fails

The portal goes on serving what it had. The step's exit code says what to do,
in the table at `docs/admin/buildcourse/release.md#the-command`:

- **1, the course has a problem.** Fix it as any other edit, and ask before
  releasing again.
- **3, the token was refused.** The instructor replaces it.
- **4, a question or unit would be dropped.** Tell them which. If it is intended,
  they run the workflow by hand and tick the box, or tell you to.
- **5, not reached or not confirmed.** Run the same workflow again.
