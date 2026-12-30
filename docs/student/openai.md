---
title: Get an API Key
parent: Student Guide
nav_order: 1
has_children: false
---

# Get an API Key

The grader runs on AI models from two companies: OpenAI's GPT models and Anthropic's Claude models. You need a key from **one** of
them, for official grades in any way of working. A [chat](./mcp.md) about the course needs none.

It costs little: **a routine question is a small fraction of a cent** with OpenAI's default model. See [what it costs](#what-this-costs-you).

## 1. Make a key

**From OpenAI:** open the [API keys page](https://platform.openai.com/account/api-keys), and log in or create an account. Create a key, and copy it. It
starts with `sk-`.

**From Anthropic:** open the [Claude Console](https://platform.claude.com/), and log in or create an account. Open **API keys**, create a key, and copy it. It
starts with `sk-ant-`.

With either company, the key is shown only once, so copy it right away. **It is not part of a ChatGPT or Claude subscription:** it is billed separately, and
the account needs credit.

## 2. Save it where you work

| You work | Where to save it |
|---|---|
| On the portal | **File → Preferences**. Paste it in the box for that company, and press **Save** |
| In your work repo, by hand | Run `llmgrader_work set_key`. See [Set Up Your Repositories](./repo.md#4-save-your-api-key) |
| With an agent, on your computer | Ask it to run `set_key`, and paste the key in the window that opens |
| With an agent, in the cloud | In the settings of your cloud environment. See [In the cloud](./claude.md#in-the-cloud) |

Save it in each place that you use. If you save a key from both companies, you can choose between their models.

{: .warning }
**A key is like a password for your money.** Never paste it into a chat, and never put it in a file of your repository.

**Where it goes:** the key is sent with your own grading requests to the course portal, which uses it to call the model. The portal does not save or log it.
Your answers go to the company whose model grades them. See [Data Privacy](../overview/dataprivacy.md).

## Which model to use?

Usually you don't choose: your instructor sets how hard each question is, and you get a model of the company that you have a key for.

To choose one yourself:

- **On the portal,** press the **gear** to the right of **Grade**. **Default models from** in the same dialog sets whose models your questions start with.
- **In your work repo,** add `--model standard` to `grade`, or name a model. See [the options](./local.md#have-it-graded).

### OpenAI models

The three GPT-5.6 models are the OpenAI defaults, named for how hard the problem is
rather than for what they cost:

| Model | Use it for | Cost per 1,000 graded questions | Typical response |
|---|---|---|---|
| **GPT-5.6 Luna** *(default)* | Routine short answers and single derivations | $0.30 | ~2 s |
| **GPT-5.6 Terra** | Multi-part derivations, proofs, short code | $2.84 | ~2 s |
| **GPT-5.6 Sol** | Projects, reports, anything needing long context or web search | $5.35 | ~3 s |

Two newer models from the GPT-6 family are also offered, as options you can
try rather than defaults:

| Model | Comparable to | List price vs. that model |
|---|---|---|
| **GPT-6 Luna** | GPT-5.6 Luna | About half |
| **GPT-6 Sol** | GPT-5.6 Terra | Slightly less |

Watch the generation number: **GPT-6 Sol is not an upgrade of GPT-5.6 Sol.**
The GPT-6 names moved down a slot, and GPT-6 Sol is priced, and meant to be
used, like GPT-5.6 Terra. Neither GPT-6 model has been measured on real grading
yet, so the costs above are list prices rather than measured ones, and they may
not be available on your course's shared key.

Worked examples:

* *"Differentiate \(y = a^x\)."* — **Luna.** One step, one right answer.
* *"Derive the transfer function, then find the critical path delay."* —
  **Terra.** Several dependent steps, where a model that loses the thread
  halfway through will mark a correct answer wrong.
* *"Here is my project outline; check it against the requirements."* —
  **Sol.** Long input, several criteria at once, and often a web search.

Luna is the default because it is the right answer for most questions, not
because it is the budget option — it graded a held-out sample of real
submissions as well as the more expensive models did. Reach for Terra or Sol
when a problem has several dependent steps, not as a general upgrade.

### Claude models

| Model | Use it for | Rough cost per 1,000 graded questions |
|---|---|---|
| **Claude Haiku 5.5** | Routine short answers and single derivations | $1.30 |
| **Claude Sonnet 5.6** | Multi-part derivations, proofs, short code | $25 |
| **Claude Opus 5.6** | The hardest questions | $44 |

These costs come from a small trial on longer questions than most, so don't
compare them directly with the OpenAI costs above. Claude models are new here
and have not been compared with the OpenAI models on real grading yet.

Claude models cannot grade questions that need a web search, such as a project
given as a GitHub link. Use an OpenAI model for those.

### What this costs you

The three GPT-5.6 prices above are measured on real grading requests, not list
prices.
A single routine question on Luna costs about **three hundredths of a cent**;
you would have to grade several thousand questions to spend a dollar. A project
outline on Sol with a web search is the expensive case at roughly **2 cents per
grading**, because the search results are billed as input.

You can follow what you spend on your OpenAI dashboard or in the Claude Console.
