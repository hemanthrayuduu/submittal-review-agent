"""Turns case results into a scorecard. Every measure is exact: no model judges another model here."""

from collections import defaultdict
from statistics import mean

from pydantic import BaseModel

from submittal_review.evals.cases import Case, CaseResult, Expected
from submittal_review.models import Finding, Outcome, Status

PASSING = {Outcome.APPROVED, Outcome.APPROVED_AS_NOTED}


class Scorecard(BaseModel):
    cases: int = 0
    errors: int = 0
    false_approvals: int = 0
    bad_products: int = 0
    false_approval_rate: float | None = None
    outcome_accuracy: float | None = None
    finding_recall: float | None = None
    finding_precision: float | None = None
    same_article_recall: float | None = None  # right problem, clause number off by a level
    requirement_recall: float | None = None
    citation_accuracy: float | None = None
    official_score: float | None = None
    cost_per_review: float | None = None
    seconds_per_review: float | None = None
    missed: list[str] = []


def raised(findings: list[Finding]) -> list[Finding]:
    """The findings a reviewer is asked to act on."""
    return [f for f in findings if f.status in (Status.NOT_MET, Status.MET_WITH_NOTE)
            or f.status is Status.CANNOT_VERIFY and f.critical]  # fmt: skip


def _same(clause_a: str, clause_b: str) -> bool:
    return clause_a.strip().rstrip(".").lower() == clause_b.strip().rstrip(".").lower()


def _article(clause: str) -> str:
    return ".".join(clause.split(".")[:2])


def match(expected: list[Expected], findings: list[Finding]) -> tuple[int, int, int]:
    """(expected ones found, expected ones found somewhere in the same article, raised findings that were expected)"""
    acted_on = raised(findings)
    exact = sum(any(_same(e.clause, f.clause) and e.status == f.status for f in acted_on) for e in expected)
    near = sum(any(_article(e.clause) == _article(f.clause) and e.status == f.status for f in acted_on)
               for e in expected)  # fmt: skip
    right = sum(any(_same(e.clause, f.clause) and e.status == f.status for e in expected) for f in acted_on)
    return exact, near, right


def _share(top: float, bottom: float) -> float | None:
    return round(top / bottom, 4) if bottom else None


def score(cases: list[Case], results: list[CaseResult]) -> Scorecard:
    by_id = {case.id: case for case in cases}
    done = [r for r in results if not r.error]
    card = Scorecard(cases=len(results), errors=len(results) - len(done))
    right_outcomes = found = near = correct = wanted = raised_count = 0
    listed = kept = checked = present = 0
    for result in done:
        case = by_id[result.case_id]
        right_outcomes += result.outcome == case.expected_outcome
        if result.outcome != case.expected_outcome:
            card.missed.append(f"{case.id}: expected {case.expected_outcome}, got {result.outcome}")
        if case.expected_outcome not in PASSING:
            card.bad_products += 1
            card.false_approvals += result.outcome in PASSING
        if case.expected_findings is not None:
            a, b, c = match(case.expected_findings, result.findings)
            found, near, correct = found + a, near + b, correct + c
            wanted += len(case.expected_findings)
            raised_count += len(raised(result.findings))
        if case.requirement_clauses and result.requirement_clauses:
            have = {c.lower() for c in result.requirement_clauses}
            listed += len(case.requirement_clauses)
            kept += sum(c.lower() in have for c in case.requirement_clauses)
        checked, present = checked + result.citations_checked, present + result.citations_found
    card.false_approval_rate = _share(card.false_approvals, card.bad_products)
    card.outcome_accuracy = _share(right_outcomes, len(done))
    card.finding_recall, card.same_article_recall = _share(found, wanted), _share(near, wanted)
    card.finding_precision = _share(correct, raised_count)
    card.requirement_recall = _share(kept, listed)
    card.citation_accuracy = _share(present, checked)
    official = [r.official_score for r in done if r.official_score is not None]
    card.official_score = round(mean(official), 4) if official else None
    if done:
        card.cost_per_review = round(mean(r.cost for r in done), 4)
        card.seconds_per_review = round(mean(r.seconds for r in done), 1)
    return card


def by_repeat(cases: list[Case], results: list[CaseResult]) -> list[Scorecard]:
    groups: dict[int, list[CaseResult]] = defaultdict(list)
    for result in results:
        groups[result.repeat].append(result)
    return [score(cases, groups[n]) for n in sorted(groups)]


def spread(cards: list[Scorecard], name: str) -> str:
    """`72.0%` for one run, `72.0% (68.0 to 75.0)` for several."""
    values = [v for card in cards if (v := getattr(card, name)) is not None]
    if not values:
        return "n/a"
    middle = f"{mean(values) * 100:.1f}%"
    return middle if len(values) == 1 else f"{middle} ({min(values) * 100:.1f} to {max(values) * 100:.1f})"
