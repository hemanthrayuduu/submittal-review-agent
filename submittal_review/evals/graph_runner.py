"""Runs one case through the review graph, up to the point where a person would take over."""

import asyncio
import time
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from submittal_review.config import Settings
from submittal_review.evals.cases import Case, CaseResult
from submittal_review.graph.build import build_graph
from submittal_review.graph.evidence import Files, locate
from submittal_review.llm import Models
from submittal_review.models import Finding, Outcome

# What each setup changes. The rest stays as in the settings.
SETUPS = {
    "graph": {},
    "graph-no-critic": {"options": {"critic": False}},
    "graph-small-checker": {"settings": {"model_mid": "small"}},
    "graph-drawings": {"options": {"drawings": True}},
}


def runner(setup: str, settings: Settings, log: Path | None = None, provider=None):
    changes = SETUPS[setup]
    if changes.get("settings"):
        settings = settings.model_copy(update={"model_mid": settings.model_small})
    log = log or Path("runs") / "calls" / f"{setup}.jsonl"
    slots = asyncio.Semaphore(settings.max_parallel_calls)  # shared, so more cases do not mean more calls at once

    async def run(case: Case, repeat: int) -> CaseResult:
        began = time.monotonic()
        result = CaseResult(case_id=case.id, setup=setup, repeat=repeat)
        models = Models(settings, log=log, provider=provider, gate=slots)
        graph = build_graph(models, InMemorySaver())
        drawings = str(case.drawings) if case.drawings else None
        start = {
            "spec_path": str(case.spec), "submittal_path": str(case.submittal), "drawings_path": drawings,
            "section": case.section, "stated_product": case.product,
            "options": changes.get("options", {}) | ({"drawings": True} if case.read_drawings else {}),
        }  # fmt: skip
        try:
            state = await graph.ainvoke(start, {"configurable": {"thread_id": f"{case.id}.{repeat}"}})
            result.outcome = Outcome(state["decision"]["outcome"])
            result.findings = [Finding(**f) for f in state["findings"].values()]
            result.requirement_clauses = [r["clause"] for r in state["listed"]]
            count_citations(result, state)
        except Exception as error:  # a broken run is reported as broken, never scored
            result.error = f"{type(error).__name__}: {error}"[:500]
        result.cost, result.calls = round(models.spent, 4), models.calls
        result.seconds = round(time.monotonic() - began, 1)
        return result

    return run


def count_citations(result: CaseResult, state: dict) -> None:
    """Look every quote up again, apart from the pipeline's own check."""
    files = Files({"spec": state["spec_path"], "submittal": state["submittal_path"]})
    for finding in result.findings:
        for c in finding.citations:
            result.citations_checked += 1
            scans = state["transcripts"] if c.doc == "submittal" else {}
            result.citations_found += locate(files[c.doc], c.page, c.quote, scans) == c.page
