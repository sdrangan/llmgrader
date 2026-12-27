# Plan: Claude models as a grading option

Status: **steps 1 (the probe, §12), 2 (keys on the server), 3 (the call and
the models) and 4 (the browser) are done.**
Date: 2026-12-27
Scope: the grader calls Claude through Anthropic's API, beside OpenAI. A
student or an admin supplies an Anthropic API key, picks a Claude model from
the same menu, and gets the same kind of grade. OpenAI stays the default.

Prices, model ids and API behavior below come from Anthropic's documentation,
read 2026-12-27. Measurements are from step 1, the same day: §12.

## Summary

| Asked for | Answer |
|---|---|
| A Claude key in Preferences | A second key field, stored as `anthropic_api_key` in the browser. Admin Preferences gets one too, or the shared key cannot serve Claude (§5) |
| A longer model menu | Three entries in `MODEL_REGISTRY`; the menu groups models by provider (§2, §5) |
| Defaults for simple and complex | Haiku 5.5 for `simple`, Opus 5.6 for `complex`, and Sonnet 5.6 for `standard`, which course XML can also name (§2, §3) |

`plans/update_model.md` left a seam for this: `ModelSpec.provider`,
`PROVIDER_CALLERS` in `grader.py` and `API_KEY_READERS` in `app.js`. The API
call itself is therefore the small part. Most of the work is in the places
that still assume one provider:

- **Tier defaults.** The registry allows exactly one default per tier, so
  `preferred_model="complex"` can only mean an OpenAI model today.
- **Keys.** `get_admin_key` always returns the OpenAI key, and the check for
  a missing key runs only when `provider == "openai"`.
- **The client names the provider.** `/grade` passes on whatever `provider`
  the browser sent.

## 1. What exists

| Piece | Where | State |
|---|---|---|
| Model slate | `services/models.py` | Has `provider`; `_tier_default` allows one default per tier |
| Provider dispatch | `PROVIDER_CALLERS`, `grader.py` | One entry, `openai` |
| Shared prompt and image order | `_build_message_content`, `grader.py` | Provider-neutral already |
| Shared key and allow-list | `Grader.get_admin_key` | Reads `openaiApiKey` only |
| Student key | `menu.js`, `index.html`, `API_KEY_READERS` in `app.js` | One field |
| Key wizard | `WIZARD_STEPS`, `admin.js` | OpenAI text only |
| CLIs | `llmgrader_test`, `llmgrader_answer`, `llmgrader_exam` | Read `OPENAI_API_KEY`, never pass a provider |

## 2. The slate

| Tier | Model | Id | $/1M in | $/1M out | Closest OpenAI list price |
|---|---|---|---|---|---|
| simple | Claude Haiku 5.5 | `claude-haiku-5-5` | 0.10 | 0.50 | GPT-6 Luna, same; GPT-5.6 Luna is 0.20 / 1.20 |
| standard | Claude Sonnet 5.6 | `claude-sonnet-5-6` | 2.00 | 10.00 | GPT-6 Sol, same; GPT-5.6 Terra is 2.00 / 12.00 |
| complex | Claude Opus 5.6 | `claude-opus-5-6` | 4.00 | 20.00 | GPT-5.6 Sol, same |

List prices are not costs per grade. Tokenizers differ between providers, and
Claude's thinking tokens are billed as output. The probe's average per grade,
without web search, was $0.0013 for Haiku, $0.025 for Sonnet and $0.044 for
Opus (§12). The OpenAI models have not been run on the same cases.

- All three have a 1M context window, read images and take
  `supports_temperature=False`. They can search, but are registered with
  `supports_web_search=False` until step 8.
- Haiku 5.5 charges 0.50 / 2.50 when the prompt is over 100,000 tokens, which
  the existing long-context fields express. The other two have one rate.
- All three ship with `offer_free=False`, so the shared key does not change.
- Claude Fable 5.2 (8.00 / 40.00) is left out: twice Opus's price, with no
  evidence that grading needs it. Adding it later is one registry entry.

One new `ModelSpec` field: `effort: str | None = None`. It sets how much a
Claude model thinks. Thinking cannot be turned off on Sonnet 5.6 or Opus 5.6,
and it counts against both the timeout and the bill. Send `medium` explicitly
for all three: in the probe `low` saved 2 to 9% and changed little else.

## 3. Defaults per provider

**`tier_default` becomes unique per (provider, tier).** The import-time check
requires every provider in the registry to have exactly one default for each
tier.

`DEFAULT_MODEL_SIMPLE`, `_STANDARD` and `_COMPLEX` keep their meaning: the
defaults of `DEFAULT_PROVIDER = "openai"`. `default_for_tier(tier)` and
`resolve_preferred_model(value)` gain an optional `provider`, defaulting to
that one, so existing callers and the CLIs behave as before.

### Which model a question gets

A course should not have to say which provider its students use.

1. A model the student picks always wins, as now.
2. A course that names a **tier** gets that tier's default for the student's
   provider. `complex` is GPT-5.6 Sol for one student and Opus 5.6 for another.
3. A course that names a **model id** gets that model, whatever the provider.
   A student without that provider's key uses the shared key if it covers the
   model, and otherwise sees the key wizard.

The student's provider is a setting in Preferences, "Default models from:
OpenAI / Claude", saved as `preferredProvider`. Until it is set, it is Claude
when the only saved key is an Anthropic one, and OpenAI otherwise. A student
who pastes only a Claude key then gets Claude on every question with nothing
else to change.

The browser resolves this, since only it knows which keys are saved:

- `/api/models` adds `tier_defaults: {provider: {tier: id}}` and
  `default_provider`.
- The unit payload's `preferred_model_resolved` stays, and gains
  `preferred_tier`, which is null when the course named a model id.
- `modelForQuestion` (`app.js`) uses both, on every question and on load.
- A tier question with `web_search` keeps OpenAI's default until step 8,
  whatever the student's provider.
- A question with no preference gets the student's own saved choice, or the
  simple default. It used to keep the previous question's model.

## 4. The server

### Provider comes from the model

`/grade` ignores the client's `provider` and uses `get_spec(model).provider`.
`Grader.grade` does the same when `provider` is not passed, so
`gradetests.py` and `exams/grade.py`, which pass only a model, work unchanged.
A `provider` that disagrees with the model is an error.

### Keys

```python
PROVIDER_KEYS = {
    "openai":    ProviderKey(pref="openaiApiKey",    env="OPENAI_API_KEY",    label="OpenAI"),
    "anthropic": ProviderKey(pref="anthropicApiKey", env="ANTHROPIC_API_KEY", label="Claude (Anthropic)"),
}
```

- `get_admin_key(model)` looks up the preference for the model's provider, and
  its messages name that provider.
- The missing-key check runs for **every** provider. This is a security
  requirement, not tidiness: with today's `provider == "openai"` condition, a
  Claude request with no key would skip the allow-list and the token limit,
  and Anthropic's SDK would then use any `ANTHROPIC_API_KEY` set on the
  portal. The factory also refuses an empty key itself.
- The allow-list stays one list of model ids. The token limit stays one total
  across both providers.
- `redact_secrets` already masks `anthropicApiKey`, because the name contains
  "key". Extend `test_admin_key_not_logged.py` to hold it to that.
- The error result carries the provider, so the wizard opens on the right
  instructions.

### The call: `_make_anthropic_caller`

New dependency: `anthropic>=2,<3` (2.25.0 is current). Use the official SDK
and its Messages API. An OpenAI-compatible endpoint would be less code but
would give up the reply schema, effort and web search.

- **Prompt:** unchanged, from `_build_message_content`. `get_grading_prompt`
  in the course MCP must stay byte for byte the portal's prompt, so nothing
  Claude-specific goes into it.
- **Images:** split each data URI into `media_type` and base64 data. Claude
  accepts the same four types as `MODEL_IMAGE_TYPES`, and student images are
  already scaled to 800 px.
- **No `temperature`.** Claude is therefore not asked for determinism, which
  is also true of the GPT-5.6 and GPT-6 models today.
- **`max_tokens`** is required, and thinking counts toward it: 16,000.
- **Reply:** join the `text` blocks after the last tool block. The first block
  can be thinking, and text before a search is narration.
- **Stop reasons:** accept only `end_turn`. `max_tokens`, `refusal` and
  `schema_enforcement_failed` each become an error the student can
  understand, never a zero. Do not retry a refusal on another model: the
  grade would come from a model other than the one recorded on the
  submission.
- **Timeouts:** `grade()` catches only OpenAI's `APITimeoutError`. Without
  Anthropic's class too, a Claude timeout is logged with `timed_out=0`.
- **Retries:** `max_retries=1`. The SDK default of 2 also retries timeouts,
  and could keep a paid call running after `grade()` has given up on it.
- **Web search:** `web_search_20260318` with `allowed_callers: ["direct"]` and
  `max_uses: 5`. Direct calls avoid the code-execution container that the tool
  otherwise uses. Handle `pause_turn` by sending the turn back, within the
  same timeout. Searches cost $10 per 1,000 on top of tokens.
- **Repository questions** need more than search (§12). Until step 8, a
  question with `web_search` is refused for a Claude model, with a message
  that says to pick an OpenAI model.
- **Tool summary:** a Claude version of `summarize_tool_calls` that returns
  the same lines.

### The reply format: the one real design choice

The prompt asks for `rubric_eval` as an object keyed by rubric id. Claude's
structured outputs require every key to be listed in the schema, so that
shape cannot be sent as it is.

| Option | For | Against |
|---|---|---|
| **A. One fixed schema**, with `rubric_eval` as a list of `{id, evidence, point_awarded, result}` that the caller folds back into an object | Valid JSON apart from the stop reasons above; one schema for every question | Adds about 900 input tokens; Sonnet 5.6 refuses it with web search (§12); the schema and the prompt describe `rubric_eval` differently |
| B. A schema per question, listing its rubric ids | Matches the prompt | Compiled per question, adding latency; Haiku 5.5 allows at most 16 nullable fields, which a long rubric exceeds |
| C. No schema, parsed by `normalize_json_response_text` | Least code | Malformed JSON becomes a failed grade: 2 of 11 Haiku replies on one question (§12) |

**Decision: A, except C when the question has web search.** The mismatch
between prompt and schema did no harm in the probe. The exception applies to
every Claude model, so there is one rule, and it is the rule the OpenAI caller
already follows: no JSON mode with web search. Drop null fields when folding, so `GraderRawResult` and
`grade_post_process` see what they see today. Fail the grade on a duplicate
id.

### Not in the first version

- **Prompt caching.** The student's answer comes last in the prompt, so every
  answer to one question shares a long prefix. `llmgrader_exam grade` already
  orders its calls to get OpenAI's automatic discount for that. Claude caches
  only where the request asks for it, and charges 1.25x to write the cache, so
  Claude exam runs cost full input price until this is added. Add it for exam
  runs first. When it is, `tokens_in` must add the cache read and write
  counts, which Claude reports separately from `input_tokens`.
- **`llmgrader_exam split`, `llmgrader_mcp_build --describe` and
  `create_grading_json`.** They stay on OpenAI and must refuse a Claude id
  with a clear message rather than send it to OpenAI. `llmgrader_exam grade`
  does get Claude, since it uses `Grader.grade`.

## 5. The browser

**Preferences** (`index.html`, `menu.js`)

- "Claude API key" under the OpenAI one, with the same Show/Hide behavior.
  Turn the OpenAI-specific save and load code into a loop over providers
  rather than copying it.
- "Default models from: OpenAI / Claude".
- The model menu groups models under "OpenAI" and "Claude" headings.
- Anthropic keys start with `sk-ant-`. Warn when one is pasted in the OpenAI
  field, or when the Claude field holds something else. Warn only, because
  key formats change.

**Admin Preferences** (`index.html`, `admin.js`)

- A Claude key field, saved as `anthropicApiKey`.
- The allow-list grouped the same way, with a note beside models whose
  provider has no shared key.
- `POST /api/admin/preferences` merges over the *defaults*, so an admin page
  left open across the upgrade would have blanked the new key on save. Done in
  step 2: a provider key the page does not send keeps its stored value.

**Key wizard** (`admin.js`): steps per provider. The Claude steps should say
that the key comes from the Claude Console and that API use is paid for
separately from a claude.ai subscription, with a $5 minimum purchase. Max,
Ultra and Team plans include some monthly API credits.

The wizard also says today that the key is "never sent to the LLM Grader
server". That is wrong: it is sent with each grading request and not stored,
as `docs/student/openai.md` says. Fix it in the same change.

## 6. Command line

- `llmgrader_test`, `llmgrader_answer` and `llmgrader_exam grade` choose the
  key from the model's provider. A run whose questions use both providers
  needs both variables, and says which is missing **before any paid call**.
- `--api-key` applies only to a run with a single provider.
- `llmgrader_answer` gets a Claude entry in its own `PROVIDER_CALLERS`.

## 7. Tests

**Offline**

- One default per tier for every provider; tier resolution for each provider;
  a course's model id is never swapped for another provider's.
- The Claude payload: image blocks, effort, no `temperature`, the schema, and
  text equal to `_build_message_content`.
- Folding the rubric list, and each stop reason as an error result.
- No key and no shared key opens the wizard and makes no call, **with
  `ANTHROPIC_API_KEY` set in the environment**.
- A `/grade` request whose `provider` contradicts its model.
- An Anthropic timeout sets `timed_out=1`.

**UI** (Playwright, which CI does not run): save and reload both keys, the
grouped menu, tier resolution with only a Claude key, and the Claude wizard.

**Live:** `tests/live` runs over the whole registry, so the new models are
covered once the key fixture is per provider. It should skip a provider with
no key and say so.

## 8. Is it a good enough grader?

Use the course's own `<unit_test>` cases, which an instructor wrote:

```
llmgrader_test run <course>/unitNN/tests/*.xml --model claude-haiku-5-5 --repeat 3 --html report.html
```

Run it for each Claude model and for the OpenAI default of the same tier.
Compare assertion failures, spread across repeats, cost and latency. `--dry-run`
prints the call count first.

**Do not use `tools/replay_submissions.py` for this.** It would send stored
student answers to a company they were not submitted to. Claude models can
ship without it, because they are opt-in and not on the shared key.

## 9. Docs

- `docs/overview/dataprivacy.md`: a request goes to the provider of the chosen
  model. Anthropic says API data is not used for training without permission,
  and that Opus 5.6 requires 30-day retention unless an organization qualifies
  for an exemption. The page tells institutions to confirm an agreement with
  their provider, and a second provider means a second agreement.
- `docs/student/openai.md`: cover both keys and add the Claude models. Keep
  the address, because the app links to it.
- Also `docs/student/grade.md`, `docs/admin/buildcourse/unitxml.md` (what a
  tier means with two providers), `solntest.md`, `aitest.md`,
  `docs/developer/models.md`, `CLAUDE.md`, and the skill files that mention
  `OPENAI_API_KEY`.
- `CHANGELOG.md`: one new dependency, no storage migration, and nothing
  changes until someone enters a Claude key.

## 10. Order of work

| Step | What | Paid calls |
|---|---|---|
| 1 | **Done, §12.** Probe script: all three models on a short question, a long rubric, an image and a web search; reply formats A and C; `low` and `medium` effort. Record latency, tokens and failures here | Yes, small |
| 2 | **Done.** Server: provider from the model, keys per provider, missing-key check for all | No |
| 3 | **Done.** `_make_anthropic_caller`, defaults per provider, the three registry entries | No |
| 4 | **Done.** Browser: Preferences, Admin Preferences, menu, wizard | No |
| 5 | Command line | No |
| 6 | Live suite and the §8 comparison | Yes |
| 7 | Docs, changelog, release tag | No |
| 8 | Repository questions: list the linked folder's files, add `web_fetch`, lift the refusal | Yes, small |

Step 2 is worth merging alone: it changes nothing visible and closes the key
gap before a second provider exists. Steps 3 and 4 should reach the portal in
the same release, or the menu offers models that have nowhere to enter a key.
Students see nothing until `rangan-portal` moves to the new tag.

Step 3 left two guards for later steps to remove:

- **Step 5:** `default_provider_only` in `gradetests.py`, `answers.py` and
  `exams/grade.py`. It stays in the tools §4 keeps on OpenAI, and in
  `tools/replay_submissions.py`.
- **Step 6:** `MODEL_IDS` in `tests/live/test_models_live.py` is OpenAI only.

Format C (§4) is not built: only web-search questions need it, and those are
refused until step 8.

Step 1 also settled the timeout: the slowest of 110 calls took 12.1 seconds,
so the 20-second default stays.

## 11. Decisions for the instructor

1. **Should the shared key offer Claude?** Recommended: no at first. Support
   the admin key, leave it empty, and decide after §8.
2. **May student answers go to Anthropic?** A student with their own key makes
   that choice. A shared key makes it for the class, so check the
   university's position first.
3. **Which provider is the default for a new student?** Recommended: OpenAI,
   until §8 gives a reason to change.

## 12. Step 1 results (2026-12-27)

`tools/probe_claude_grading.py` graded five answers with each model, through
the grader's own prompt and post-processing: 45 calls. Six trial calls and 59
repeats of the odd cases followed. Total about $1.75. No student work was
sent.

Medium effort, format A, one call each (web search: format C):

| Case | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---|---|---|
| Pass/fail, 4 rubric items | 3.1 s | 5.5 s | 5.1 s |
| Partial credit, 6 items | 7.1 s | 8.1 s | 8.4 s |
| Long, 12 items | 10.8 s | 11.8 s | 11.8 s |
| Handwritten image | 5.6 s | 6.5 s | 7.7 s |
| Web search offered | 3.0 s | 4.0 s | 3.8 s |
| Average cost, without the web case | $0.0013 | $0.025 | $0.044 |

**Reply format**

- **A never returned a malformed reply**, and never missed a rubric id. On the
  one question with no rubric, Haiku once invented three ids (1 reply in a
  trial run). Drop ids the question does not define when folding.
- **C broke on Haiku**: 2 of 11 replies on the partial-credit question had extra
  text after the JSON. The one inspected was complete but ended in a second
  `}`, which `normalize_json_response_text` does not repair. A had 0 failures in 12 on
  the same question. C did not fail on the other models, with far fewer calls.
- **Sonnet 5.6 refused all 8 requests that combined the schema with the web
  search tool**, before writing anything (`refusal`, category
  `reasoning_extraction`). The question was harmless: the definition of the
  ampere. The same request passed without the tool (4 of 4) and without the
  schema (6 of 6). Haiku and Opus accepted the combination. Hence format C for
  web-search questions.

**Grading**

- Every case matched its expected scores except one: Opus often gave 1 of 2
  points for the substitution in the handwritten answer, where the test
  expects 0 for the lost factor of 1/2. It did so in both formats (5 of 5 in
  C, 4 of 6 in A), so it is Opus's reading of the rubric and not the format.
- Haiku's total on the long question varied from 6 to 8 of 19 over 13 calls.
  Every score was inside what the test allows; the test does not pin every
  part.

**Not covered**

- The models rarely search unasked: no search in the 45 calls. Told to search,
  each did so once, in 5 to 9 seconds, adding about 11,000 input tokens.
- Which model grades best: one or a few calls per case cannot say. That is §8.

### Repository questions

Opus 5.6 only, medium effort, format C, with `web_search` and `web_fetch`; one
call per row, about $1.27 in all. The cases are the course's own grading
tests, and the repository is the instructor's.

| Case | Prompt as it is | With the folder's file addresses added |
|---|---|---|
| Project outline, folder link | 0/20: could not open it | **20/20**, 19 s, $0.17 |
| Final project (`hamming_strong`) | not run | **19.5/20**, 47 s, $0.45 |
| Dead link | 0/20, as expected, 20 s, $0.36 | not run |

- **As it is, it fails.** `web_fetch` opens only addresses already in the
  conversation. The grading notes tell the grader to build
  `raw.githubusercontent.com` addresses itself, and those were refused
  (`url_not_in_prior_context`). GitHub folder pages were refused too
  (`url_not_allowed`). Claude said it could not open the repository and did
  not invent a review. The dead link therefore proves little: a live link
  failed the same way.
- **With the addresses in the prompt, it works.** The probe listed the folder
  with one call to GitHub's tree API and appended the raw addresses of its
  text files. Both grades met every expectation of their tests. On the project
  Claude read 12 files, source included, before reaching the probe's limit
  of 12; seven more fetches were refused.

What step 8 has to settle:

- The list goes in the Claude caller, not in `build_task_prompt`, so the
  course MCP's grading prompt does not change.
- Which files to list. One test folder holds 1,777 files, most of them
  simulation data, so filter by type and cap the count.
- GitHub limits anonymous API calls per address, and a class shares the
  portal's. Use a token or cache the listing.
- A dead or private link is known from the listing, so it can be reported
  without a paid call.
- The timeout: 47 seconds is well past the 20-second default.
- Test the `cmdresp` lab and single-file links, which were not run.
