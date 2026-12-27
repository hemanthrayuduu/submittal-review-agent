"""Runs a set of cases through a setup, a few at a time, and keeps every result on disk so a run can continue."""

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from submittal_review.evals import benchmark
from submittal_review.evals.cases import Case, CaseResult
from submittal_review.evals.metrics import Scorecard, by_repeat, score, spread

Runner = Callable[[Case, int], Awaitable[CaseResult]]


async def run_set(
    cases: list[Case], runner: Runner, folder: Path, *, repeats: int = 1, parallel: int = 2,
    say: Callable[[str], None] = print,
) -> list[CaseResult]:  # fmt: skip
    """Finished results are kept. Broken ones are tried again on the next run."""
    folder.mkdir(parents=True, exist_ok=True)
    gate = asyncio.Semaphore(parallel)

    async def one(case: Case, repeat: int) -> CaseResult:
        path = folder / f"{case.id}.{repeat}.json"
        if path.exists() and not (old := CaseResult.model_validate_json(path.read_text())).error:
            return old
        async with gate:
            result = await runner(case, repeat)
        if case.task_dir and not result.error:
            result.official_score = benchmark.official_score(case.task_dir, result.findings)
        path.write_text(result.model_dump_json(indent=1))
        verdict = result.error[:120] or f"{result.outcome} (expected {case.expected_outcome})"
        say(f"{case.id} #{repeat}: {verdict}  ${result.cost:.3f}  {result.seconds:.0f}s")
        return result

    results = await asyncio.gather(*(one(c, n) for n in range(1, repeats + 1) for c in cases))
    write_summary(cases, list(results), folder)
    return list(results)


def write_summary(cases: list[Case], results: list[CaseResult], folder: Path) -> Scorecard:
    whole = score(cases, results)
    record = {
        "name": folder.name, "set": folder.name.partition("-")[0], "setup": results[0].setup if results else "",
        "written": time.strftime("%Y-%m-%d %H:%M"),
        "overall": whole.model_dump(), "repeats": [c.model_dump(exclude={"missed"}) for c in by_repeat(cases, results)],
    }  # fmt: skip
    (folder / "summary.json").write_text(json.dumps(record, indent=1))
    return whole


def table(cases: list[Case], results: list[CaseResult]) -> str:
    cards, whole = by_repeat(cases, results), score(cases, results)
    names = [
        ("False approval rate", "false_approval_rate"), ("Outcome accuracy", "outcome_accuracy"),
        ("Official score", "official_score"), ("Finding recall", "finding_recall"),
        ("Finding precision", "finding_precision"), ("Recall, same article", "same_article_recall"),
        ("Requirement recall", "requirement_recall"), ("Evidence on right page", "evidence_on_page"),
    ]  # fmt: skip
    lines = [f"{label:22} {spread(cards, name)}" for label, name in names]
    lines.append(f"{'Cost per review':22} ${whole.cost_per_review or 0:.3f}")
    lines.append(f"{'Seconds per review':22} {whole.seconds_per_review or 0:.0f}")
    lines.append(f"{'Runs':22} {whole.cases}")
    if whole.errors:
        lines.insert(0, f"INCOMPLETE: {whole.errors} of {whole.cases} runs broke and count as misses. Run it again.")
    return "\n".join([*lines, *(f"  missed  {m}" for m in whole.missed)])
