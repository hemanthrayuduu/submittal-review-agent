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
    checked_by: str = ""


class Decision(BaseModel):
    outcome: Outcome
    rule: str
    because: list[str] = []  # clauses that caused it
