"""What a test case is, and what running one gives back."""

from pathlib import Path

from pydantic import BaseModel

from submittal_review.models import Finding, Outcome, Status


class Expected(BaseModel):
    clause: str
    status: Status
    requirement: str = ""
    spec_page: int | None = None
    spec_quote: str = ""
    submittal_page: int | None = None
    submittal_quote: str | None = None
    keywords: list[str] = []
    note: str = ""


class Case(BaseModel):
    id: str
    spec: Path
    submittal: Path
    drawings: Path | None = None
    section: str
    product: str
    expected_outcome: Outcome
    expected_findings: list[Expected] | None = None  # None when only the benchmark's own scorer may look
    requirement_clauses: list[str] | None = None
    named_product: bool = False  # what a person would tick: the project names this exact product
    task_dir: Path | None = None  # benchmark cases only
    read_drawings: bool = False  # look at the drawings whatever the setup says


class CaseResult(BaseModel):
    case_id: str
    setup: str
    repeat: int = 1
    outcome: Outcome | None = None
    findings: list[Finding] = []
    requirement_clauses: list[str] = []  # clauses the requirements step kept, before narrowing to this product
    official_score: float | None = None
    cost: float = 0.0
    seconds: float = 0.0
    calls: int = 0
    error: str = ""  # set when the run broke. Such a run has no score, good or bad
