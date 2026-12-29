"""The check that every change has to pass: small made-up cases from two projects, answered from a recording.

A changed prompt asks a new question, and the recording has no answer to it, so the gate stops until someone records
again. The new answers then have to score at least as well as the ones before.
"""

import json
from pathlib import Path

import yaml

from submittal_review.config import Settings
from submittal_review.evals.cases import Case, CaseResult
from submittal_review.evals.graph_runner import runner
from submittal_review.evals.metrics import Scorecard, score
from submittal_review.llm import Recorder

FOLDER = Path(__file__).parents[2] / "gate"
COMMERCIAL = FOLDER / "distribution-center"  # a second project: solar and large equipment
PROJECTS = {"library": FOLDER, "distribution-center": COMMERCIAL}
# The evidence page is not in here: these data sheets have one page each.
HIGHER_IS_BETTER = (
    "outcome_accuracy",
    "finding_recall",
    "finding_precision",
    "requirement_recall",
)


def load(folder: Path = FOLDER) -> list[Case]:
    record = yaml.safe_load((folder / "cases.yaml").read_text())
    return [
        Case(
            id=case["id"], spec=folder / "spec.pdf", drawings=folder / "drawings.pdf",
            submittal=folder / "submittals" / f"{case['id']}.pdf", section=case["section"], product=case["product"],
            expected_outcome=case["outcome"], expected_findings=case.get("findings", []),
            requirement_clauses=record["requirements"][case["section"]], read_drawings=case.get("drawings", False),
        )
        for case in record["cases"]
    ]  # fmt: skip


async def run(settings: Settings, *, record: bool = False, folder: Path = FOLDER) -> tuple[Scorecard, list[CaseResult]]:
    """With `record`, ask the real models and keep their answers. Otherwise use only what was kept."""
    from submittal_review.llm.router import provider_for

    inner = provider_for(settings.model_mid.partition(":")[0], settings.call_timeout_seconds) if record else None
    recorder = Recorder(folder / "answers.jsonl", inner)
    review = runner("graph", settings, log=folder / "calls.jsonl", provider=recorder)
    cases = load(folder)
    results = [await review(case, 1) for case in cases]
    if record:
        recorder.save(drop_stale=not any(r.error for r in results))  # a broken run still paid for its answers
    return score(cases, results), results


def problems(card: Scorecard, results: list[CaseResult], folder: Path = FOLDER) -> list[str]:
    """Why this change must not go in. Empty when all is well."""
    if not results:
        return ["No cases were run, so nothing was checked."]
    found = [f"{r.case_id} did not finish. {r.error}" for r in results if r.error]
    if found:
        return found
    before = Scorecard.model_validate_json((folder / "baseline.json").read_text())
    if card.false_approvals > before.false_approvals:
        found.append(f"False approvals went from {before.false_approvals} to {card.false_approvals}.")
    for name in HIGHER_IS_BETTER:
        old, new = getattr(before, name), getattr(card, name)
        if old is not None and (new is None or new < old - 1e-9):
            shown = "nothing" if new is None else f"{new:.1%}"
            found.append(f"{name.replace('_', ' ').capitalize()} fell from {old:.1%} to {shown}.")
    return found + [f"Missed: {m}" for m in card.missed if m not in before.missed] if found else []


def save_baseline(card: Scorecard, folder: Path = FOLDER) -> None:
    (folder / "baseline.json").write_text(json.dumps(card.model_dump(), indent=1) + "\n")
