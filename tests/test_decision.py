import pytest

from submittal_review.decision import decide
from submittal_review.letter import draft_letter
from submittal_review.models import Finding, Kind, Outcome, Status, Verdict, after_review


def f(clause, status, kind=Kind.PERFORMANCE, critical=False):
    return Finding(
        requirement_id=clause, clause=clause, name="n", kind=kind, status=status, critical=critical, reason=""
    )


MET = f("1.A", Status.MET)
FAIL = f("2.A", Status.NOT_MET)
BARRED = f("2.B", Status.NOT_MET, Kind.MANUFACTURER)
MISSING = f("2.C", Status.CANNOT_VERIFY, critical=True)
MINOR = f("2.D", Status.CANNOT_VERIFY)
NOTED = f("2.E", Status.MET_WITH_NOTE, Kind.MANUFACTURER)


@pytest.mark.parametrize(
    ("findings", "outcome", "because"),
    [
        ([MET], Outcome.APPROVED, []),
        ([MET, MINOR], Outcome.APPROVED, []),
        ([MET, MINOR, NOTED], Outcome.APPROVED_AS_NOTED, ["2.E"]),
        ([MET, NOTED, MISSING], Outcome.REVISE_AND_RESUBMIT, ["2.C"]),
        ([MET, BARRED, MISSING], Outcome.REJECTED, ["2.B"]),
        ([MET, NOTED, MISSING, BARRED, FAIL], Outcome.REJECTED, ["2.A"]),
    ],
)
def test_the_first_rule_that_fits_wins(findings, outcome, because):
    decision = decide(findings)
    assert (decision.outcome, decision.because) == (outcome, because)


@pytest.mark.parametrize("findings", [[MET], [MET, FAIL], [BARRED]])
def test_the_wrong_document_is_sent_back_whatever_it_seems_to_show(findings):
    assert decide(findings, wrong_document="installation manual").outcome is Outcome.REVISE_AND_RESUBMIT


DOUBTFUL = MISSING.model_copy(update={"requirement_id": "2.F", "clause": "2.F", "flagged": "First marked NOT_MET"})


def test_what_the_sheet_of_the_named_product_leaves_out_is_for_a_person_to_confirm():
    decision = decide([MET, MINOR, MISSING], named_product=True)
    assert decision.outcome is Outcome.APPROVED and "2.C" in decision.rule and "2.D" not in decision.rule
    open_points = {f.requirement_id: f for f in (MET, MINOR, MISSING)}
    (problem,) = verdict("approved").problems(open_points)  # nobody can confirm it without answering that point
    assert "2.C" in problem
    noted = decide([MET, NOTED, MISSING], named_product=True)
    assert (noted.outcome, noted.because) == (Outcome.APPROVED_AS_NOTED, ["2.E"]) and "2.C" in noted.rule


@pytest.mark.parametrize(
    ("findings", "outcome"),
    [
        ([MET, MISSING, FAIL], Outcome.REJECTED),
        ([MET, MISSING, BARRED], Outcome.REJECTED),
        ([MET, MISSING, DOUBTFUL], Outcome.REVISE_AND_RESUBMIT),
        ([MISSING, MINOR], Outcome.REVISE_AND_RESUBMIT),
    ],
)
def test_being_the_named_product_excuses_no_failure_and_no_doubt(findings, outcome):
    assert decide(findings, named_product=True).outcome is outcome


def test_the_wrong_document_for_the_named_product_is_still_sent_back():
    decision = decide([MET, MISSING], wrong_document="installation manual", named_product=True)
    assert decision.outcome is Outcome.REVISE_AND_RESUBMIT


@pytest.mark.parametrize("findings", [[], [MINOR]])
def test_proving_nothing_is_never_an_approval(findings):
    assert decide(findings).outcome is Outcome.REVISE_AND_RESUBMIT


def verdict(outcome, *actions):
    return Verdict(outcome=outcome, reviewer="R. Lee", actions=list(actions))


@pytest.mark.parametrize("still_open", [FAIL, BARRED, MISSING])
def test_a_person_cannot_approve_over_an_open_failure(still_open):
    findings = {f.requirement_id: f for f in (MET, still_open)}
    agreed = {"requirement_id": still_open.requirement_id, "action": "agree"}
    for given in (verdict("approved"), verdict("approved", agreed)):
        (problem,) = given.problems(findings)
        assert still_open.clause in problem and "dismiss" in problem
    dismissed = {**agreed, "action": "dismiss", "reason": "The owner accepts this."}
    changed = {**agreed, "action": "edit", "status": "MET", "reason": "Shown on page 4."}
    assert verdict("approved", dismissed).problems(findings) == verdict("approved", changed).problems(findings) == []


@pytest.mark.parametrize("outcome", ["approved_as_noted", "revise_and_resubmit", "rejected"])
def test_every_other_outcome_may_leave_failures_open(outcome):
    assert verdict(outcome).problems({"2.A": FAIL, "2.C": MISSING}) == []


def test_small_gaps_do_not_stop_a_person_approving():
    assert verdict("approved").problems({"1.A": MET, "2.D": MINOR}) == []


def test_what_a_person_marks_as_missing_is_asked_for():
    change = {"requirement_id": "2.A", "action": "edit", "status": "CANNOT_VERIFY", "reason": "Send the Type B sheet."}
    (left,) = after_review([FAIL], verdict("revise_and_resubmit", change))
    letter = draft_letter(project="P", section="S", product="X", outcome=Outcome.REVISE_AND_RESUBMIT,
                          reviewer="R. Lee", date="today", findings=[left])  # fmt: skip
    assert "Information needed" in letter and "Send the Type B sheet." in letter
    assert verdict("approved", change).problems({"2.A": FAIL})
