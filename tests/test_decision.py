import pytest

from submittal_review.decision import decide
from submittal_review.models import Finding, Kind, Outcome, Status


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


def test_the_wrong_document_is_sent_back_unless_it_already_proves_a_failure():
    assert decide([MET], wrong_document="installation manual").outcome is Outcome.REVISE_AND_RESUBMIT
    assert decide([MET, FAIL], wrong_document="installation manual").outcome is Outcome.REJECTED


@pytest.mark.parametrize("findings", [[], [MINOR]])
def test_proving_nothing_is_never_an_approval(findings):
    assert decide(findings).outcome is Outcome.REVISE_AND_RESUBMIT
