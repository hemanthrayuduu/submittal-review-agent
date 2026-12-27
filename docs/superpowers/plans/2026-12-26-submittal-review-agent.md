# Submittal Review Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A working review tool that marks every product requirement in a spec section met, not met or can't verify with page evidence, drafts one of four outcomes for a person to approve, and measures itself.

**Architecture:** Code finds the section, the clauses and the quotes. Small model jobs label, extract, compare and criticise inside a LangGraph graph that saves state to Postgres and pauses for a person. The same graph runs in the app, on the practice set and on the benchmark.

**Tech Stack:** Python 3.12, uv, LangGraph 1.3, Anthropic and OpenAI SDKs, PyMuPDF, Pint, Postgres with pgvector, fastembed, FastAPI, React, Vite, TypeScript, PDF.js, pytest, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-26-submittal-review-agent-design.md`

## Global Constraints

- Python 3.12 only. `[tool.uv] exclude-newer` is pinned, so a package release less than about ten days old is never installed.
- No LiteLLM. No Docling. No Docker needed for local development or tests.
- Benchmark answer keys (`gt.json`, `tests/test.sh`) are read only by the scorer at run time. Never print expected findings during development.
- PDFs are never committed, except the synthetic gate set.
- All model calls go through `submittal_review/llm/`. Tests make no network calls.
- Clause numbers come only from `spec_book.py`. A clause id that a model returns and the tree does not hold is an error.
- Graph state is plain JSON types.
- Statuses: `MET`, `NOT_MET`, `CANNOT_VERIFY`, `MET_WITH_NOTE`. Outcomes: `approved`, `approved_as_noted`, `revise_and_resubmit`, `rejected`.
- Critic retries: 2 at most.
- Nothing is pushed to `main`. Nothing is deployed.

## Review Focus

1. **A quote split across lines, hyphenated, or with curly quotes and odd spaces** is still found on its page. (Task 1)
2. **A scanned page with no text** is read as an image and flagged, never treated as an empty page that says nothing. (Tasks 1 and 7)
3. **A spec book where the section number also appears in the contents list, in cross references and in page footers** opens at the real section start and ends at its real end. (Task 2)
4. **Units that look comparable and are not** (`psi` against `psf`, `cfm/sf` against `cfm`), and ranges such as `3000 to 4000 psi`, give no numeric verdict instead of a wrong one. (Task 3)
5. **A model call that fails midway** leaves the review resumable and visibly failed, and evaluation counts it as an error, not as "no findings". (Tasks 4, 5 and 7)

---

## Branch 1: `feat/1-evaluation`

### Task 1: Contracts, settings and PDF reading

**Files:** Create `pyproject.toml`, `submittal_review/{config,models,documents,quotes}.py`; Test `tests/test_documents.py`, `tests/test_quotes.py`, `tests/conftest.py` (builds small PDFs with PyMuPDF).

**Interfaces, produces:**
- `models.py`: `Status`, `Outcome`, `Kind` (string enums), `Citation(doc: Literal["spec","submittal","drawings"], page: int, quote: str)`, `Requirement(id, clause, text, context, name, value, kind, measurable, page)`, `Finding(requirement_id, clause, name, kind, status, critical, reason, citations, attempts, flagged, checked_by)`, `Decision(outcome, rule, because)`.
- `documents.py`: `Document.open(path: Path) -> Document` with `.sha256`, `.page_count`, `.text(page: int) -> str` (1-based), `.is_scanned(page) -> bool`, `.png(page, dpi=110, clip=None) -> bytes`. Raises `DocumentError` for a non-PDF, an encrypted file, or one over the size or page cap.
- `quotes.py`: `find_quote(doc, page, quote) -> list[Rect]` (empty when absent), `Rect` is `(x0, y0, x1, y1)` as fractions of the page.

- [x] Tests: quote over a line break, hyphenated word, curly quotes, wrong page gives `[]`, a quote under 4 characters gives `[]`; scanned page detected; encrypted and non-PDF rejected.
- [x] Implement, run `uv run pytest tests/test_documents.py tests/test_quotes.py`, expect all pass. Commit.

### Task 2: Spec book

**Files:** Create `submittal_review/spec_book.py`; Test `tests/test_spec_book.py`.

**Interfaces, produces:** `SpecBook(doc)` with `.sections -> list[Section(number, title, start, end)]`, `.find(number: str) -> Section | None` (accepts `085313`, `08 53 13`, `08 53 13.13`), `.clauses(section) -> list[Clause(id, clause, text, parents, page, part)]`. `clause` is the dotted path, for example `2.03.A.1`.

Approach: strip lines repeated at the top or bottom of most pages of the section, then walk enumerators (`1.02`, `A.`, `1.`, `a.`, `1)`, `a)`) with a level stack. An enumerator is accepted only when it is the next one expected at its level or the first of a deeper level, so a stray `A.` in running text does not start a clause.

- [x] Tests: enumerators on their own line and inline; contents list and cross references ignored; page header between two halves of one clause; `2.3` and `2.03` styles kept as printed; end of section by next heading and by `END OF SECTION`.
- [x] Check on three real manuals: every section named in the 36 benchmark instructions is found, reading the instructions only. Commit.

### Task 3: Quantities

**Files:** Create `submittal_review/quantities.py`; Test `tests/test_quantities.py`.

**Interfaces, produces:** `compare(required: str, comparator: Literal["min","max","equal","range"], submitted: str) -> bool | None`. `None` means code cannot decide.

- [x] Tests: `0.09 cfm/ft2` max against `0.14 cfm/sf` is `False`; `20.7 MPa` min against `3000 psi` is `True` (0.5% tolerance); `psi` against `psf` converts and is not equal; `cfm` against `cfm/sf` is `None`; `3000 to 4000 psi` against min 3500 is `None`; `1/2 inch` against `12.7 mm` equal; `60 mil` against `0.060 in` equal; words only gives `None`. Commit.

### Task 4: Model access

**Files:** Create `submittal_review/llm/{base,anthropic_api,openai_api,claude_cli,recorded,router}.py`, `submittal_review/prompts/`; Test `tests/test_llm.py`.

**Interfaces, produces:**
- `Request(role, system, shared, prompt, images: list[bytes], schema: type[BaseModel])`. `shared` is the cacheable prefix.
- `Reply(value: BaseModel, model, usage: Usage(input, output, cache_read, cache_write), seconds, cost)`.
- `class Models: async def ask(self, request) -> Reply`, built by `Models.from_settings(settings)`. Holds the role map, a concurrency limit, a cost cap (`BudgetExceeded`) and a JSONL call log.
- `Recorder(path, inner | None)`: with `inner` it records, without it replays and raises `NotRecorded`.
- Errors: `ModelError` for refusal, cut-off answer, schema failure, timeout, wrong model served.

- [x] Tests with fake transports: parsed answer, refusal, `max_tokens` stop, `schema_enforcement_failed` retried once, cost arithmetic from the price table, budget stop, record then replay, changed prompt raises `NotRecorded`. Commit.

### Task 5: Measures, benchmark and practice set

**Files:** Create `submittal_review/evals/{metrics,benchmark,practice,run}.py`, `submittal_review/cli.py`, `practice/`, `scripts/check_practice.py`; Test `tests/test_metrics.py`, `tests/test_benchmark.py`, `tests/test_practice.py`.

**Interfaces, produces:**
- `CaseResult(case_id, outcome | None, findings, requirement_clauses, cost, seconds, error | None)`; `score(cases, results) -> Scorecard`.
- `benchmark.fetch()`, `benchmark.cases(level)`, `benchmark.official_score(case, findings) -> float`.
- `practice.load() -> list[Case]`, `practice.fetch()`.
- CLI: `submittal fetch benchmark|practice`, `submittal eval practice|benchmark --setup graph|single --repeat N`.

- [x] Tests: an errored case is not scored and is counted; the official scorer run on a perfect answer gives 1.0 and on an empty one 0.0 for a synthetic answer key; precision counts extra findings; ranges over repeats. Commit.

### Task 6: Baseline agent

**Files:** Create `submittal_review/evals/single_agent.py`; Test `tests/test_single_agent.py`.

One agent with read-only file tools over page-marked text, the benchmark's own instructions, one answer. Uses the same `CaseResult`.

- [x] Test the prompt and the answer parsing with a fake runner. Run live on two practice cases. Commit.

## Branch 2: `feat/2-review-graph`

### Task 7: Decision rules and the graph

**Files:** Create `submittal_review/decision.py`, `submittal_review/graph/{state,steps,build}.py`, prompts; Test `tests/test_decision.py`, `tests/test_graph.py`.

**Interfaces, produces:**
- `decide(findings, document_type) -> Decision`: six rules in the spec's order.
- `build_graph(models, checkpointer) -> CompiledStateGraph`; input `{review_id, spec_path, drawings_path | None, submittal_path, section | None, options}`; pauses at `human` with `{findings, decision}`; resume value `{actions: [{requirement_id, action, status?, reason?}], outcome, reviewer}`.

- [x] Decision tests: one per rule, plus precedence (not met beats missing).
- [x] Graph tests with scripted models: MET without a real quote is retried and then flagged as can't verify; a retry that fixes the quote is kept; the numbers overrule the model; at most two retries; the graph pauses, resumes and records corrections; a failure in one checker, then `ainvoke(None)`, finishes without repeating finished checkers; an invented clause id is rejected. Commit.

### Task 8: Drawings

**Files:** Create `submittal_review/drawings.py`; Test `tests/test_drawings.py`.

`pick_regions(doc, terms, limit=3) -> list[Region(page, clip, why)]` from text and table positions, then one vision call. Off by default until the experiment shows it helps.

- [x] Tests: the schedule on a synthetic sheet is found and cropped; no match gives no call. Commit.

### Task 9: Gate set

**Files:** Create `scripts/make_gate_set.py`, `gate/`, `submittal_review/evals/gate.py`; Test `tests/test_gate.py`.

Eight cases, two per outcome, fictional makers, two spec sections, one drawing with a schedule. `submittal gate` replays and compares with `gate/baseline.json`; `submittal gate --record` calls the live model.

- [x] Tests: replay matches the baseline; an edited prompt fails with a message that says how to record again; a worse scorecard fails and names the measure. Commit.

## Branch 3: `feat/3-app`

### Task 10: Database, search, store

**Files:** Create `submittal_review/{db,search,store}.py`, `submittal_review/schema.sql`; Test `tests/test_store.py`, `tests/test_search.py`.

**Interfaces, produces:** `connect(settings) -> AsyncConnectionPool` (embedded Postgres when `DATABASE_URL` is unset); `Search.index(doc_id, pages)`, `Search.query(doc_id, text, k) -> list[Hit(page, score)]` merging full text and vector ranks; `Store` with projects, documents, reviews, findings, corrections.

- [x] Tests: an exact model number outranks a similar paragraph; corrections survive a restart. Commit.

### Task 11: Letter and correction library

**Files:** Create `submittal_review/{letter,library}.py`; Test `tests/test_letter.py`, `tests/test_library.py`.

`draft_letter(review) -> str` (Markdown), `letter_pdf(markdown) -> bytes`. Every sentence about a clause comes from an approved finding. Dismissed findings never appear.

- [x] Tests for both rules, and that a correction is saved as a case the metrics code can load. Commit.

### Task 12: API

**Files:** Create `submittal_review/api/{app,runs}.py`; Test `tests/test_api.py`.

Routes: `GET/POST /api/projects`, `POST /api/projects/{id}/reviews`, `GET /api/reviews/{id}`, `GET /api/reviews/{id}/events` (server-sent events), `POST /api/reviews/{id}/stop|resume|decision`, `GET /api/reviews/{id}/documents/{kind}.pdf`, `GET /api/reviews/{id}/highlights/{requirement_id}`, `GET/PUT /api/reviews/{id}/letter`, `GET /api/reviews/{id}/letter.pdf`, `GET /api/evals`.

- [x] Tests with scripted models: full review from upload to letter; decision refused while running or twice; hostile file name; oversize and non-PDF upload refused; stop then resume. Commit.

### Task 13: Screens

**Files:** Create `web/`.

Six screens from the spec against the API above. PDF.js page with highlight boxes from fractions of the page.

- [x] Type check and build pass. Walk the whole flow in a real browser on the gate set demo project. Commit.

## Branch 4: `feat/4-ship`

### Task 14: CI, container, Azure files

**Files:** Create `.github/workflows/ci.yml`, `Dockerfile`, `infra/main.bicep`, `docs/DEPLOY.md`.

- [x] CI runs lint, tests against a real Postgres service, the gate, the web build and the image build. All green on GitHub.
- [x] `demo/bad-prompt` branch: a harmful prompt change, recorded honestly. Its CI run is red at the gate. Keep the link.

### Task 15: Live measurements and README

- [x] Practice set and benchmark: baseline and graph, one run each. Experiment: small checker.
- [ ] Experiments: critic off, drawings on. Not measured: the usage limit ended both runs. No repeats yet.
- [x] README with real numbers only, what was not run, and failure examples.
- [x] Decisions page.
