"""The records that pass between steps. Everything here turns into plain JSON for the saved graph state."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Status(StrEnum):
    MET = "MET"
    NOT_MET = "NOT_MET"
    CANNOT_VERIFY = "CANNOT_VERIFY"
    MET_WITH_NOTE = "MET_WITH_NOTE"


class Outcome(StrEnum):
    APPROVED = "approved"
    APPROVED_AS_NOTED = "approved_as_noted"
    REVISE_AND_RESUBMIT = "revise_and_resubmit"
    REJECTED = "rejected"


class Kind(StrEnum):
    """What a clause is about. Only the first five are checked against a data sheet."""

    PERFORMANCE = "performance"
    MATERIAL = "material"
    MANUFACTURER = "manufacturer"
    WARRANTY = "warranty"
    CERTIFICATION = "certification"
    OTHER_SUBMITTAL = "other_submittal"
    EXECUTION = "execution"
    ADMINISTRATIVE = "administrative"


CHECKED_KINDS = frozenset({Kind.PERFORMANCE, Kind.MATERIAL, Kind.MANUFACTURER, Kind.WARRANTY, Kind.CERTIFICATION})

DocKind = Literal["spec", "submittal", "drawings"]


class Citation(BaseModel):
    doc: DocKind
    page: int = Field(ge=1, description="1-based PDF page")
    quote: str


class Requirement(BaseModel):
    """One clause of the spec that the product has to satisfy."""

    id: str  # unique in the review, taken from the clause tree
    clause: str  # as a reviewer would write it: 2.03.A.1
    text: str
    context: str = ""  # the article title and parent clauses, which often carry half the meaning
    name: str
    value: str = ""
    kind: Kind
    measurable: bool = False
    page: int


class Finding(BaseModel):
    requirement_id: str
    clause: str
    name: str
    kind: Kind
    status: Status
    critical: bool = False  # a can't verify that should hold up approval
    reason: str
    citations: list[Citation] = []
    attempts: int = 1
    flagged: str = ""  # why a person should look harder at this one
    by_numbers: bool = False  # settled by arithmetic on values found in both documents
    checked_by: str = ""

    @property
    def holds_up_approval(self) -> bool:
        return self.status is Status.NOT_MET or (self.status is Status.CANNOT_VERIFY and self.critical)


class Decision(BaseModel):
    outcome: Outcome
    rule: str
    because: list[str] = []  # clauses that caused it


class Action(BaseModel):
    """What a person did with one finding."""

    requirement_id: str
    action: Literal["agree", "edit", "dismiss"]
    status: Status | None = None
    reason: str = ""


class Verdict(BaseModel):
    """What a person decided about the whole review. Nothing leaves draft without one."""

    outcome: Outcome
    reviewer: str
    actions: list[Action] = []

    def problems(self, findings: dict[str, Finding]) -> list[str]:
        """Why this cannot be accepted. Checked before a paused review is woken up."""
        found = [] if self.reviewer.strip() else ["Say who is reviewing."]
        for a in self.actions:
            if a.requirement_id not in findings:
                found.append(f"There is no finding {a.requirement_id}.")
            elif a.action != "agree" and not a.reason.strip():
                found.append(f"Give a reason for changing {findings[a.requirement_id].clause}.")
            elif a.action == "edit" and a.status is None:
                found.append(f"Choose a status for {findings[a.requirement_id].clause}.")
        if self.outcome is Outcome.APPROVED and not found:
            left = [f for f in after_review(list(findings.values()), self) if f.holds_up_approval]
            if left:
                clauses = ", ".join(dict.fromkeys(f.clause for f in left))
                found.append(f"Still open: {clauses}. To approve, change or dismiss each with a reason, or choose "
                             "another outcome.")  # fmt: skip
        return found


def after_review(findings: list[Finding], verdict: Verdict) -> list[Finding]:
    """The findings as the person left them. Dismissed ones are gone."""
    actions = {a.requirement_id: a for a in verdict.actions}
    kept = []
    for finding in findings:
        action = actions.get(finding.requirement_id)
        if action and action.action == "dismiss":
            continue
        if action and action.action == "edit":
            finding = finding.model_copy(update={
                "status": action.status, "reason": action.reason, "checked_by": verdict.reviewer, "flagged": "",
                "critical": finding.critical or action.status is Status.CANNOT_VERIFY,  # a person asked for it
            })  # fmt: skip
        kept.append(finding)
    return kept
