---
title: API Keys and Models
parent: Student Guide
nav_order: 2
has_children: false
---

# API Keys and Models

The grader runs on AI models from two companies: OpenAI's GPT models and
Anthropic's Claude models. You need a key from **one** of them. If you add
both, you can choose between them.

## OpenAI key

* Go to the [API keys page](https://platform.openai.com/account/api-keys) of
  OpenAI's platform. **Log in**, or create an account.
* Create a key and copy it. It starts with `sk-`.
* In the grader, open **File → Preferences**, paste the key in the **OpenAI API
  Key** box and click **Save**.

## Claude key

* Go to the [Claude Console](https://platform.claude.com/). **Log in**, or
  create an account.
* Open **API keys**, create a key and copy it. It starts with `sk-ant-`.
* In the grader, open **File → Preferences**, paste the key in the **Claude API
  Key** box and click **Save**.

Grading uses API credits in the Console, not a claude.ai subscription.

**Important notes**
- Your key is never stored on the server. It stays in your browser (in local
  storage) and is sent only with your grading requests, so the model can run.
  The server does not save, log, or retain it.
- Costs are typically low. You can follow what you spend on your OpenAI
  dashboard or in the Claude Console.
- Your answers go to the company whose model grades them. See
  [Data Privacy](../overview/dataprivacy.md).

## Which model to use?

To the right of the **Grade** button, a **gear box** opens a preferences dialog
where you can pick the model. Most of the time you should not have to: your
instructor can pin the right model to each question, and the dialog is there
for the exceptions.

**Default models from** in the same dialog sets whose models your questions
start with. If you have only a Claude key, it is Claude. If your instructor
chose one particular model for a question, you get that model.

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

Your key is never stored on the server: it stays in your browser and is sent
with the grading request only. Monitor spend on your OpenAI dashboard
or in the Claude Console.
