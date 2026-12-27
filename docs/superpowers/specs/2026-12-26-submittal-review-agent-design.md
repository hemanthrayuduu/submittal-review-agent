# Submittal review agent: design

Status: written while the owner was away, from the owner's project plan. Calls marked **(call)** were made without
asking and are the ones to check first.

## What it is and why

Before a contractor installs a product, an architect or engineer compares its data sheet with the project spec, clause
by clause. Books run to hundreds of pages. A missed mismatch means the wrong product goes in and has to come out again.

This tool reads the project manual, the drawings and one submittal, marks every product requirement met, not met or
can't verify, shows the page behind each mark, and drafts one of four outcomes. A person decides. It never sends
anything on its own.

It is meant to be judged on evidence: the headline number is the **false approval rate**, reported next to the official
AEC-Bench score.

## Goals

1. Every product requirement in the spec section ends with a status. Silence in the data sheet is never read as a pass.
2. Nothing is marked met or not met without a quote that is really on the cited page. Code checks this, not a prompt.
3. Clause numbers come from the parsed text. A model never supplies one.
4. Unit conversion and numeric comparison happen in code.
5. A reviewer can confirm or reject each finding without opening another file.
6. A crashed review resumes where it stopped.
7. A prompt change that hurts accuracy fails the build.
8. The benchmark is never used for tuning.

## Non-goals

Sending decisions to anyone. Accounts and permissions. Replacing the engineer. Reviewing shop drawings. The spec
against drawings conflict check (the plan's version two).

**Anti-goal:** a noisy agent that scores well on the benchmark because extra findings cost nothing there. Precision is
always reported beside recall.

## Approaches considered

| | How it works | Good | Bad |
| --- | --- | --- | --- |
| A. One agent with tools | A single model loop reads what it wants and writes findings | Simple. It is what the benchmark authors ran | No guarantee that every clause was checked, and the evidence is hard to audit. Kept as the **baseline** |
| **B. Fixed graph, one checker per requirement** (chosen) | Code finds the section and its clauses. Models only extract, compare and criticise, one small job at a time | Full coverage by construction, parallel, each step testable, cheap models are enough for most steps | More code, more calls |
| C. One long-context call | Whole section and data sheet in one prompt, all findings in one answer | Cheapest and fastest | Long lists get skipped or merged, and one bad answer spoils the whole review |

B is the owner's plan. The measured comparison with A is part of the deliverable.

## How a review runs

```
intake -> requirements ---------\
       -> claims -> drawings ----+-> scope -> check (one each) -> critique (one each) -> settle -> decide -> human
                                                ^------------ up to 2 retries ----------------'

when the person decides: letter and correction library
```

| Step | Input | Output | Done by |
| --- | --- | --- | --- |
| Intake | Three PDFs, optional section number | Page text, matched spec section, clause tree | Code, plus a small model only when no section number is given |
| Requirements | The clause tree | For each clause: is it a product requirement, short name, required value, kind | Small model labels clauses. It returns clause ids it was given, so it cannot invent one |
| Claims | The data sheet | Which product and model is submitted, document type, and facts with page and quote | Mid size model with page images for scanned pages |
| Drawing facts | Drawing pages that mention the section's product | Schedule rows and notes with sheet and quote | Code picks the crops, a vision model reads them. Off by default |
| Scope | All requirements and the submitted product | The ones about another item (faucets, when a lavatory was sent) are set aside with a reason | Mid size model |
| Check | One requirement, its parents' text, the data sheet, matching facts | Status, reason, quotes and pages, and the two numbers when the clause is numeric | Mid size model, then code re-does the arithmetic |
| Critique | One finding and the text of its cited pages | Keep, retry with a reason, or downgrade to can't verify | Code checks the quote first. A different model judges the rest |
| Decide | All findings | One of four outcomes and the rule that fired | Code only |
| Human | Findings and draft outcome | Agree, edit or dismiss for each finding, and the final outcome | A person. The graph is paused |
| Letter | Approved findings | Draft letter with clause references, as text and PDF | Code only. A template cannot invent a clause **(call)** |
| Library | The person's edits | One regression case per correction | Code |

**Scanned pages** are copied out once by a vision model during intake. Quotes from them are checked against that copy,
and they have no highlight, because there are no word positions.

**Lists.** The names in a list of makers are one requirement, not one each. A line that only introduces the clauses
below it is not checked by itself. Clauses under a "Submittals" article only say what to send in, so they are not
product requirements. Code applies these three rules after the model has labeled the clauses.

**Met with note** has two uses: a maker or model other than the one the spec is based on, and the same job done by a
different design that nothing shows to be worse, in a spec that leaves room for other makers.

**Retries.** At most two per finding. After that it becomes can't verify and is flagged for the reviewer.

**Saved state.** LangGraph checkpoints to Postgres after each step with `durability="sync"`. State holds plain JSON
data, never PDF text or custom classes, so a checkpoint can be read by any later version.

### Kinds of requirement

A thorough checker marks dozens of clauses "can't verify" on a good product, because a data sheet never talks about
delivery or installation. So each clause gets a kind:

- `performance`: a measurable property, rating or standard the product must meet
- `material`: what it is made of, its construction, finish or included parts
- `manufacturer`: named makers, basis of design, substitution terms
- `warranty`, `certification`
- `other_submittal`: proven by another document (samples, installer qualifications, closeout papers)
- `execution` and `administrative`: not about the product

Only the first five are checked. The rest are listed as "not checked here, and why", so nothing disappears.

### Decision rules, in order

1. The submitted document is the wrong type (installation manual, catalog with no product chosen): **revise and
   resubmit**. It cannot show that a product complies, nor that it does not.
2. Any `performance`, `material`, `certification` or `warranty` requirement is not met: **rejected**.
3. The manufacturer clause is not met because the spec names makers and allows no substitution: **rejected**.
4. Any required data is missing (a critical can't verify): **revise and resubmit**.
5. Something is met with a note, and nothing above applies: **approved as noted**.
6. Everything is met with evidence: **approved**. When nothing at all could be confirmed, **revise and resubmit**.

A can't verify is critical when the clause is measurable and an engineer would return the submittal to get the missing
value: a key rating, size, class, material or selection. The checker answers that question, and the critic answers it
again when it takes a finding down. A failure that turns out unproven is always critical. Non-critical ones are shown
to the reviewer and do not change the outcome.

## Data

- **AEC-Bench** (Apache 2.0), 36 submittal cases. Downloaded, never committed. Its own scorer script is run unchanged
  apart from the two hard-coded paths. Answer keys are never read during development.
- **Practice set**, 20 cases on five spec sections from five public projects, five per outcome. Only links, hashes and
  labels are committed. **(call)** Labels were written by separate AI agents that never saw the pipeline, and are
  marked `reviewed_by_human: false` until a person confirms them.
- **Gate set**, eight small synthetic cases with fictional makers, generated by a script. These can be committed and
  redistributed, so they drive CI, the demo project and the browser tests.
- **Reviewer corrections**, saved from the UI.

## Measures

| Measure | Definition |
| --- | --- |
| False approval rate | Cases expected as rejected or revise and resubmit that end approved or approved as noted, over all such cases |
| Official score | The benchmark's own scorer |
| Finding recall | Expected findings matched (same clause, same status) over expected |
| Finding precision | Matched findings over all not met, can't verify (critical) and met with note findings raised |
| Outcome accuracy | Exact outcome over cases |
| Requirement recall | Hand listed product requirements that the requirements step kept |
| Evidence on the right page | Of the problems found, those whose submittal quote is from the page the label names. That a quote exists proves nothing here, because code refuses any other |
| Cost and time | From logged tokens and list prices |

A run that crashed or returned nothing counts as a miss, with zero from the official scorer, and the table says the run
is incomplete. This matters because that scorer gives full marks to an empty answer on an approved case. Such a run
says nothing about false approvals, so that rate leaves it out.

## Stack

| Layer | Pick | Note |
| --- | --- | --- |
| Graph | LangGraph 1.3 | As planned |
| Models | Official Anthropic and OpenAI SDKs behind one small interface, `provider:model` names per step | **(call)** Replaces LiteLLM, whose PyPI releases were hijacked in March and October 2026 |
| Local model access | Optional `claude-cli:` provider that calls a signed-in Claude Code | **(call)** Lets the owner's machine run without an API key. For local development only |
| PDF text, tables, rendering | PyMuPDF | **(call)** Docling left out: it needs several GB of models, and this has to run on an 8 GB laptop |
| Database and search | Postgres with pgvector, plus full text search, merged by rank | Embeddings run locally with fastembed. Local development uses an embedded Postgres, so Docker is not required |
| API | FastAPI with server-sent events | As planned |
| UI | React, Vite, TypeScript, PDF.js | As planned |
| Tracing | LangSmith when its key is set, and a local log of every call with tokens and cost always | |
| Evaluation in CI | pytest with recorded model answers | **(call)** Plain pytest instead of DeepEval: every measure here is exact, so an LLM judge framework adds weight and no value |
| Benchmark runner | The benchmark's scorer called directly | **(call)** Harbor needs Docker for each case and adds nothing to the score |
| Hosting | Dockerfile and Bicep for Azure Container Apps | Written and checked, **not deployed**: that needs the owner's subscription and money |

### How the CI gate works without a key

Every model answer on the gate set is recorded, keyed by a hash of the full request. CI replays them. Change a prompt
and the hash no longer matches, so the gate fails until the answers are recorded again, and the new scorecard must not
be worse than the committed baseline. A bad prompt therefore cannot be merged by accident.

## Screens

Projects, New review, Live run, Review, Letter, Eval dashboard, as in the plan. Rules that hold everywhere: not met
first, can't verify second, met last and collapsed. No finding without its source page. Everything says draft until a
person approves. Edit and dismiss ask for a one line reason.

## Limits and safety

- Uploaded PDFs are untrusted. Size and page caps, no embedded scripts are run, file names are never used as paths, and
  prompts treat document text as data.
- A cost cap per review stops a run instead of overspending.
- No login exists, so it must not be put on the open internet as is.

## What only the owner can decide

Kept in one place: the decisions page delivered with this work.
