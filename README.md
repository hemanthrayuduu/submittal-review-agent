# Submittal review agent

Before a contractor installs a product, an architect or engineer checks its data sheet against the project spec, clause
by clause. This tool does the first pass. It reads the project manual, the drawings and one submittal, marks every
product requirement **met**, **not met** or **can't verify**, shows the page behind each mark, and drafts one of four
outcomes. A person decides. It never sends anything.

**[Try the recorded demo](https://submittal-review-agent.netlify.app)**: 14 finished reviews in two made-up projects. No sign-up, no key.

![The review screen](docs/images/review.png)

> A portfolio project, not a product. It has not been checked by a licensed professional, it has no login, and its
> answers are drafts.

## What it scores

Against a plain agent: Claude Sonnet 5.6, which also does most of the reading in this tool, with the same files, one prompt
and none of the steps below.

| | Practice, plain agent | Practice, this tool | AEC-Bench, plain agent | AEC-Bench, this tool |
| --- | ---: | ---: | ---: | ---: |
| **False approvals** | **0 of 10** | **0 of 10** | **0 of 20** | **1 of 20** |
| Right outcome | 50% | 70% | 53% | 53% |
| Benchmark's own score | n/a | n/a | 16% | 28% |
| Expected problems found | 58% | 73% | n/a | n/a |
| Objections that were expected | 7% | 30% | n/a | n/a |
| Evidence on the labelled page | n/a | 92% | n/a | n/a |
| Cost per review | $0.19 | $0.36 | $0.28 | $0.73 |
| Time per review | 32 s | 70 s | 42 s | 97 s |

**It names the actual problems better than a plain agent, at two to three times the cost. It does not pick the overall
outcome better on the benchmark, and there it let one bad submittal through, which the plain agent did not.**
[What it still gets wrong](docs/FAILURES.md) explains that case and the others.

These are single runs. One benchmark case is worth almost three points, so small differences mean nothing yet.

**A cheaper model is not worth it.** On the practice set, with Claude Haiku 5.5 doing all the reading and checking that
Sonnet does (Opus stays the second reader):

| | As shipped | Small model |
| --- | ---: | ---: |
| **False approvals** | **0 of 10** | **1 of 10** |
| Right outcome | 70% | 35% |
| Expected problems found | 73% | 64% |
| Objections that were expected | 30% | 16% |
| Cost per review | $0.36 | $0.17 |
| Time per review | 70 s | 87 s |

Two more experiments are ready to run but not measured: the tool without its second reader (`graph-no-critic`) and with
the drawings step on (`graph-drawings`). So nothing here shows yet what either step is worth.

## How it works

```
intake -> requirements ---------\
       -> claims -> drawings ----+-> scope -> check (one each) -> critique (one each) -> settle -> decide -> human
                                                ^------------ up to 2 retries ----------------'
```

Models read and judge. Code owns everything that has a right answer:

- **Clause numbers** come from the parsed spec. A model is only ever given ids to choose from.
- **Quotes** are looked up on the cited page. A quote that is not there goes back, twice at most, and then the finding
  becomes "can't verify" with a flag.
- **Numbers** are compared with units in code, and only when both values are really in the documents.
- **The outcome** comes from six fixed rules. No model picks it.
- **The letter** is a template filled from what the person approved.

A second model tries to disprove findings before a person sees them. The graph is built with LangGraph and saved to
Postgres after every step, so a review can be stopped, survive a crash, and wait days for its decision.

## Try it

You need Python 3.12, [uv](https://docs.astral.sh/uv/), Node 24, and an Anthropic key. No Docker: a real Postgres starts
by itself.

```bash
uv sync
npm --prefix web ci --ignore-scripts && npm --prefix web run build
export ANTHROPIC_API_KEY=...          # or add --local below to use the Claude Code you are signed in to
uv run submittal serve                # http://127.0.0.1:8000
```

Every model call is logged with its tokens and cost in `.data/calls/`. To see the steps in LangSmith as well, set
`LANGSMITH_API_KEY` and `LANGSMITH_TRACING=true`. That has not been tried with a real key yet.

`gate/` holds two small made-up projects to try, each with a `spec.pdf`, a `drawings.pdf` and submittals: a branch library
(fans and floor tile, eight submittals) and, in `gate/distribution-center/`, a large warehouse with solar panels on its
roof (modules, an inverter, rooftop cooling units and a switchboard, six submittals).

## Measuring it

```bash
uv run submittal fetch practice                     # public project manuals and data sheets, from their publishers
uv run submittal eval practice --setup graph        # or: single, graph-no-critic, graph-small-checker, graph-drawings
uv run submittal fetch benchmark && uv run submittal eval benchmark --setup graph --repeat 3
```

- **Practice set:** 20 cases from five public projects, five for each outcome. It is the only set used for tuning. Its
  labels were written by AI agents that never saw this tool, and no person has confirmed them yet.
- **AEC-Bench:** [36 submittal cases](https://github.com/nomic-ai/aec-bench), scored by the benchmark's own script. Its
  answer keys were never used for tuning.
- **Gate:** the 14 made-up cases, with every model answer recorded. CI replays them without a key. Changing a prompt
  makes the recording stale, so the build fails until someone records again (`uv run submittal gate --record`), and the
  new answers must score at least as well as the old.

The headline number is the **false approval rate**: how often a bad product gets through. Precision is always shown
beside recall, because the benchmark does not punish false alarms and a reviewer does.

## What it does not do

- **It can approve a sheet that says too little.** It let one of 20 bad benchmark submittals through. Many small gaps do
  not add up in its rules, so read the open points before you confirm an approval.
- **It is too strict with good products.** On the benchmark it sent back 13 of 16 acceptable ones. On the practice set,
  about seven of every ten objections are not in the expected answers.
- **It reads clauses literally.** A spec asks for an ASME Section VIII stamp on a water heater, the sheet shows the HLW
  stamp such heaters normally carry, and the tool says "not met". An engineer would usually accept it.
- **It cannot know what the drawings schedule** unless the drawings step is on. A clause such as "as scheduled" ends as
  "can't verify". When you know the product is the exact one the drawings name, tick that box as you upload it: what its
  sheet leaves out is then listed for you to confirm, and does not send it back. The scores above were measured without it.
- **It checks one product against one spec section.** Requirements in Division 01, addenda and other sections are not
  read, and neither are samples, test reports or anything that is not in the submitted PDF.
- **Scanned pages** are read from their image, 20 at most. In a submittal, pages past that are named as not read. A spec
  section with more is refused, because a clause nobody read would go missing without a word.
- **One person at a time.** Opening a very large spec takes a few seconds, and the server does nothing else meanwhile.
- **OpenAI models** can be chosen in the settings, but that path has only been tested against a stand-in, never live.

[What it still gets wrong](docs/FAILURES.md) goes through the misses.

## Layout

| Path | What is in it |
| --- | --- |
| `submittal_review/graph` | The steps, how they connect, and what is saved |
| `submittal_review/prompts` | One file for each model step |
| `submittal_review/{spec_book,quotes,quantities,decision}.py` | The parts with a right answer |
| `submittal_review/evals` | Scoring, the benchmark, the baseline, the gate |
| `submittal_review/api`, `web` | The server and the six screens |
| `practice`, `gate`, `results` | Labels, the made-up project, scorecards |
| `docs/superpowers` | The design and the plan |
| [docs/DEPLOY.md](docs/DEPLOY.md) | Azure. Written, not deployed |
| [docs/DEMO.md](docs/DEMO.md) | The recorded demo: the same screens without a server or a key |

The code is public to read. See [LICENSE](LICENSE) for what that does and does not allow.
