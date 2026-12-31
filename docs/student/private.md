---
title: Private Repositories
parent: Student Guide
nav_order: 11
has_children: false
---

# Private Repositories

If a question offers **Private GitHub** next to **Submit from**, your work can stay in a
private repository. The portal reads it with a **token** that you make on GitHub. You do this
once for each repository.

A [project](./projects.md) can be in a private repository too, if its page has a **Private
repositories** button.

If you would rather not make a token, choose your folder or a zip instead, if the question
offers them. See [Submitting Files](./files.md).

## Make a token

1. Open GitHub's page for
   [a new fine-grained token](https://github.com/settings/personal-access-tokens/new?name=LLM+Grader&contents=read&expires_in=120).
   The link fills in some of the fields. To find the page yourself: your picture, **Settings**,
   **Developer settings**, **Personal access tokens**, **Fine-grained tokens**, **Generate new
   token**.
2. **Expiration:** a date soon after the course ends.
3. **Repository access:** choose **Only select repositories**, and select the one repository
   with your work.
4. **Permissions:** under the repository permissions, **Contents** with **Read-only**. GitHub
   adds **Metadata** by itself. The token needs nothing else.
5. Press **Generate token**, and copy it. GitHub shows it only once.

If an organization owns the repository, choose it as the **Resource owner**. It may have to
approve the token before it works.

## Save it in the portal

1. Open **File → Preferences**, and then **Private repositories**.
2. Press **Add a repository**. Enter the repository as `owner/name`, and paste the token.
3. Press **Test**. It says whether the portal can read the repository.
4. Press **Save**.

## Submit

Push your work. On the question's page, choose **Private GitHub**, paste the link to your
folder, and press **Grade**. As with a public repository, the portal reads your latest commit,
so after a change you push and press **Grade** again.

For a project there is nothing to choose: put the link in your answer, and press **Grade**.

## Keep the token safe

- **It stays in this browser.** On another computer, save it again. On a shared one, remove it
  when you are done.
- **The portal doesn't keep it.** It gets the token only when you grade from that repository or
  press **Test**, uses it to read the files from GitHub, and then forgets it.
- **The AI model never gets it.** Don't give it to your own AI assistant either, and never put it
  in a file of your repository.
- **Your files aren't kept.** The portal records the link, the commit, and the names, sizes and
  hashes of the files, along with your grade and feedback. The feedback can quote a line of your
  work.
- If you think that someone else has it, delete it on the same GitHub page, and make a new one.

## If something goes wrong

| The message says | What to do |
|---|---|
| There is no token for your repository | Save one in Preferences. The name must be exactly the one in the link |
| GitHub did not accept the token | It is mistyped, expired or deleted. Make a new one |
| The token cannot read the repository | Check the name, the selected repository, and **Contents: Read-only** |
| The files were not found | Check that the link opens the right folder, and that your work is pushed |
