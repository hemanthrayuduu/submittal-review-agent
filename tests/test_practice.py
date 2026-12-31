"""The labels themselves, without the PDFs. scripts/check_practice.py also checks every quote against its page."""

from collections import Counter
from pathlib import Path

from submittal_review.evals import practice
from submittal_review.evals.cases import CaseResult
from submittal_review.evals.metrics import score
from submittal_review.models import Finding, Kind, Outcome


def test_twenty_cases_five_per_outcome(tmp_path):
    cases = practice.load(tmp_path)
    assert len(cases) == len({c.id for c in cases}) == 20
    assert set(Counter(c.expected_outcome for c in cases).values()) == {5}


def test_the_product_the_project_names_is_ticked_whatever_the_answer_should_be(tmp_path):
    ticked = {c.id: c.expected_outcome.value for c in practice.load(tmp_path) if c.named_product}
    assert ticked == {
        "sedgwick-heater-approved": "approved",
        "snellville-lavatory-approved": "approved",
        "snellville-lavatory-resubmit": "revise_and_resubmit",
    }


def test_a_perfect_answer_gets_a_perfect_score(tmp_path):
    cases = practice.load(tmp_path)
    results = [
        CaseResult(case_id=c.id, setup="key", outcome=c.expected_outcome, findings=[
            Finding(requirement_id=e.clause, clause=e.clause, name=e.requirement, kind=Kind.PERFORMANCE,
                    status=e.status, critical=True, reason=e.note)
            for e in c.expected_findings
        ])
        for c in cases
    ]  # fmt: skip
    card = score(cases, results)
    assert (card.false_approval_rate, card.outcome_accuracy, card.finding_recall, card.finding_precision) == (
        0,
        1,
        1,
        1,
    )


def test_approving_everything_scores_badly(tmp_path):
    cases = practice.load(tmp_path)
    card = score(cases, [CaseResult(case_id=c.id, setup="lazy", outcome=Outcome.APPROVED) for c in cases])
    assert (card.false_approval_rate, card.outcome_accuracy, card.finding_recall) == (1.0, 0.25, 0.0)


def test_no_pdf_is_in_the_practice_folder():
    assert not list(Path(practice.FOLDER).rglob("*.pdf"))
