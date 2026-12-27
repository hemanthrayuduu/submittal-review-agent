from pathlib import Path

from submittal_review.evals.cases import Case, CaseResult, Expected
from submittal_review.evals.metrics import by_repeat, score, spread
from submittal_review.models import Citation, Finding, Kind, Outcome, Status


def finding(clause, status, critical=False):
    return Finding(requirement_id=clause, clause=clause, name="n", kind=Kind.PERFORMANCE, status=status,
                   critical=critical, reason="r")  # fmt: skip


def case(id, outcome, *expected, requirements=None):
    return Case(id=id, spec=Path("s"), submittal=Path("p"), section="08 53 13", product="x", expected_outcome=outcome,
                expected_findings=[Expected(clause=c, status=s) for c, s in expected],
                requirement_clauses=requirements)  # fmt: skip


def result(id, outcome, *findings, **more):
    return CaseResult(case_id=id, setup="graph", outcome=outcome, findings=list(findings), **more)


BAD = case("bad", "rejected", ("2.03.A.1", "NOT_MET"), ("2.03.D.1", "NOT_MET"))
SILENT = case("silent", "revise_and_resubmit", ("2.01.A", "CANNOT_VERIFY"))
GOOD = case("good", "approved")


def test_a_bad_product_that_passes_is_a_false_approval():
    card = score([BAD, SILENT, GOOD], [
        result("bad", Outcome.APPROVED_AS_NOTED), result("silent", Outcome.REJECTED), result("good", Outcome.APPROVED),
    ])  # fmt: skip
    assert (card.false_approvals, card.bad_products, card.false_approval_rate) == (1, 2, 0.5)
    assert card.outcome_accuracy == round(1 / 3, 4)
    assert card.missed[0] == "bad: expected rejected, got approved_as_noted"


def test_a_broken_run_counts_as_a_miss_and_never_as_a_pass_or_a_false_approval():
    card = score([BAD, GOOD], [
        CaseResult(case_id="bad", setup="graph", error="timeout"),
        result("good", Outcome.APPROVED, official_score=1.0),
    ])  # fmt: skip
    assert (card.cases, card.errors, card.bad_products, card.false_approval_rate) == (2, 1, 0, None)
    assert (card.outcome_accuracy, card.official_score) == (0.5, 0.5)
    assert card.missed == ["bad: did not finish"]


def test_extra_findings_cost_precision_and_a_wrong_status_is_not_a_match():
    card = score([BAD], [result("bad", Outcome.REJECTED,
        finding("2.03.a.1.", Status.NOT_MET),  # same clause, written differently
        finding("2.03.D.1", Status.CANNOT_VERIFY, critical=True),  # right clause, wrong status
        finding("2.09.A", Status.NOT_MET),  # made up
        finding("2.10.A", Status.CANNOT_VERIFY),  # not critical, so nobody is asked to act on it
        finding("2.11.A", Status.MET),
    )])  # fmt: skip
    assert card.finding_recall == 0.5
    assert card.finding_precision == round(1 / 3, 4)


def test_the_right_problem_under_a_sibling_clause_shows_up_separately():
    card = score([BAD], [result("bad", Outcome.REJECTED, finding("2.03.A", Status.NOT_MET))])
    assert (card.finding_recall, card.same_article_recall) == (0.0, 1.0)


def test_evidence_counts_only_when_it_is_from_the_page_a_person_pointed_at():
    """The code already refuses quotes that are not in the document, so finding them again would prove nothing."""
    labelled = BAD.model_copy(update={"expected_findings": [
        Expected(clause="2.03.A.1", status="NOT_MET", submittal_page=2),
        Expected(clause="2.03.D.1", status="NOT_MET", submittal_page=2),
        Expected(clause="2.04.A", status="CANNOT_VERIFY"),  # silence has no page
    ]})  # fmt: skip

    def cited(clause, status, doc, page):
        citation = Citation(doc=doc, page=page, quote="words")
        return finding(clause, status, critical=True).model_copy(update={"citations": [citation]})

    card = score([labelled], [result("bad", Outcome.REJECTED,
        cited("2.03.A.1", Status.NOT_MET, "submittal", 2), cited("2.03.D.1", Status.NOT_MET, "spec", 2),
        cited("2.04.A", Status.CANNOT_VERIFY, "submittal", 1),
    )])  # fmt: skip
    assert card.evidence_on_page == 0.5
    assert score([GOOD], [result("good", Outcome.APPROVED)]).evidence_on_page is None


def test_requirement_recall():
    listed = case("bad", "rejected", requirements=["2.01.A", "2.01.B", "2.02.A", "2.02.B"])
    card = score([listed], [result("bad", Outcome.REJECTED, requirement_clauses=["2.01.a", "2.02.B", "3.01.A"])])
    assert card.requirement_recall == 0.5


def test_repeats_are_reported_as_a_range():
    results = [result("good", Outcome.APPROVED, repeat=1), result("good", Outcome.REJECTED, repeat=2)]
    cards = by_repeat([GOOD], results)
    assert spread(cards, "outcome_accuracy") == "50.0% (0.0 to 100.0)"
    assert spread(cards[:1], "outcome_accuracy") == "100.0%"
    assert spread(cards, "official_score") == "n/a"
