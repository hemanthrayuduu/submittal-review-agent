"""Turns a review that a person corrected into a test case, in the shape of the practice set."""

from submittal_review.evals.cases import Case, Expected
from submittal_review.evals.metrics import raised
from submittal_review.models import Finding, Status, Verdict, after_review


def as_case(review_id: str, *, files: dict[str, str | None], section: str, product: str, findings: list[Finding],
            verdict: Verdict, draft_outcome: str) -> dict | None:  # fmt: skip
    """None when the person agreed with everything: that teaches nothing new."""
    changed = [a for a in verdict.actions if a.action != "agree"]
    if not changed and verdict.outcome == draft_outcome:
        return None
    clauses = {f.requirement_id: f.clause for f in findings}
    final = []
    for f in after_review(findings, verdict):
        if any(a.requirement_id == f.requirement_id and a.status is Status.CANNOT_VERIFY for a in changed):
            f = f.model_copy(update={"critical": True})  # a person cared enough to say it is missing
        final.append(f)
    return {
        "id": f"correction-{review_id[:8]}", "files": files, "section": section, "product": product,
        "expected_outcome": verdict.outcome.value,
        "expected_findings": [{"clause": f.clause, "status": f.status.value, "requirement": f.name, "note": f.reason}
                              for f in raised(final)],
        "changes": [{"clause": clauses[a.requirement_id], **a.model_dump(mode="json", exclude={"requirement_id"})}
                    for a in changed],
    }  # fmt: skip


def load(records: list[dict]) -> list[Case]:
    """Corrections as cases that the evaluation can run."""
    return [
        Case(
            id=r["id"], spec=r["files"]["spec"], submittal=r["files"]["submittal"], drawings=r["files"].get("drawings"),
            section=r["section"], product=r["product"], expected_outcome=r["expected_outcome"],
            expected_findings=[Expected(**e) for e in r["expected_findings"]],
        )
        for r in records
    ]  # fmt: skip
