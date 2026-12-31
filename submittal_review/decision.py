"""The recommended outcome. Six rules in a fixed order, and no model."""

from submittal_review.models import Decision, Finding, Kind, Outcome, Status

HARD = {Kind.PERFORMANCE, Kind.MATERIAL, Kind.CERTIFICATION, Kind.WARRANTY}


def decide(findings: list[Finding], *, wrong_document: str = "", named_product: bool = False) -> Decision:
    """`wrong_document` says what was sent instead of product data, or is empty.

    `named_product`: a person says this is the exact product the project names. The designer chose it, so what its sheet
    leaves out is for a person to confirm, and no reason to send it back. A failure or a doubt still counts.
    """

    def clauses(status: Status, kinds=None) -> list[str]:
        return [f.clause for f in findings if f.status is status and (kinds is None or f.kind in kinds)]

    missing = [f.clause for f in findings if f.status is Status.CANNOT_VERIFY and f.critical]
    if wrong_document:  # an installation guide cannot show that a product complies, nor that it does not
        rule = f"This is not product data: {wrong_document}."
        return Decision(outcome=Outcome.REVISE_AND_RESUBMIT, rule=rule, because=missing)
    failed = clauses(Status.NOT_MET, HARD)
    if failed:
        return Decision(outcome=Outcome.REJECTED, rule="The product fails a requirement.", because=failed)
    if barred := clauses(Status.NOT_MET, {Kind.MANUFACTURER}):
        rule = "The spec does not allow this manufacturer."
        return Decision(outcome=Outcome.REJECTED, rule=rule, because=barred)
    to_confirm: list[str] = []
    if named_product and not any(f.critical and f.flagged for f in findings if f.status is Status.CANNOT_VERIFY):
        missing, to_confirm = [], list(dict.fromkeys(missing))
    if missing:
        rule = "Required data is missing from the submittal."
        return Decision(outcome=Outcome.REVISE_AND_RESUBMIT, rule=rule, because=missing)
    if not any(f.status in (Status.MET, Status.MET_WITH_NOTE) for f in findings):
        # Nothing was proven either way. That must never read as a pass.
        return Decision(outcome=Outcome.REVISE_AND_RESUBMIT, rule="Nothing in the submittal could be confirmed.")
    if noted := clauses(Status.MET_WITH_NOTE):
        rule = "Requirements are met, with conditions to note." + (f" {_ask(to_confirm)}" if to_confirm else "")
        return Decision(outcome=Outcome.APPROVED_AS_NOTED, rule=rule, because=noted)
    if to_confirm:
        rule = f"This is the product named on the drawings, and no requirement fails. {_ask(to_confirm)}"
        return Decision(outcome=Outcome.APPROVED, rule=rule)
    if gaps := clauses(Status.CANNOT_VERIFY):
        points = "1 smaller point" if len(gaps) == 1 else f"{len(gaps)} smaller points"
        rule = f"No requirement fails. {points} could not be confirmed from this submittal."
        return Decision(outcome=Outcome.APPROVED, rule=rule)
    return Decision(outcome=Outcome.APPROVED, rule="Every checked requirement is met with evidence.")


def _ask(clauses: list[str]) -> str:
    return f"The data sheet leaves these out, so confirm them yourself: {', '.join(clauses)}."
