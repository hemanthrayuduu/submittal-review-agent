"""The practice set: labels in this repository, PDFs downloaded from their publishers."""

import re
from pathlib import Path

import yaml

from submittal_review.documents import Document
from submittal_review.evals.cases import Case, Expected
from submittal_review.evals.fetch import download
from submittal_review.spec_book import SpecBook

FOLDER = Path(__file__).parents[2] / "practice"


def fetch(cache: Path) -> list[str]:
    """Get every PDF. Returns what could not be fetched: publishers move files."""
    problems = []
    for project, _, cases in _groups():
        for document in [*project["documents"].values(), *(c["submittal"] for c in cases)]:
            try:
                download(document["url"], _file(cache, document), sha256=document["sha256"])
            except (OSError, ValueError) as error:
                problems.append(f"{document['url']}: {error}")
    return problems


def load(cache: Path, groups: list[str] | None = None) -> list[Case]:
    loaded = []
    for project, section, cases in _groups(groups):
        spec = _file(cache, project["documents"]["spec"])
        drawings = project["documents"].get("drawings")
        clauses = None
        relabel = {}
        if spec.exists():
            book = SpecBook(Document.open(spec))
            found = book.clauses(book.find(section["section"]))
            if any(c.implied for c in found):  # no printed numbers, so ours and the labeler's may differ
                relabel = {e["spec_quote"]: _clause_with(found, e["spec_quote"])
                           for c in cases for e in c["expected_findings"]}  # fmt: skip
            else:
                clauses = [r["clause"] for r in section["requirements"]]
        for case in cases:
            expected = [Expected(**e) for e in case["expected_findings"]]
            for e in expected:
                e.clause = relabel.get(e.spec_quote) or e.clause
            loaded.append(
                Case(
                    id=case["id"],
                    spec=spec,
                    submittal=_file(cache, case["submittal"]),
                    drawings=_file(cache, drawings) if drawings else None,
                    section=case["section"],
                    product=case["product"],
                    named_product=case.get("named_product", False),
                    expected_outcome=case["expected_outcome"],
                    expected_findings=expected,
                    requirement_clauses=clauses,
                )  # fmt: skip
            )
    return loaded


def _groups(only: list[str] | None = None):
    for folder in sorted(p.parent for p in FOLDER.glob("*/project.yaml")):
        if only and folder.name not in only:
            continue
        cases = [yaml.safe_load(p.read_text()) for p in sorted((folder / "cases").glob("*.yaml"))]
        yield (
            yaml.safe_load((folder / "project.yaml").read_text()),
            yaml.safe_load((folder / "section.yaml").read_text()),
            cases,
        )


def _file(cache: Path, document: dict) -> Path:
    return cache / "practice" / f"{document['sha256']}.pdf"


def _clause_with(clauses, quote: str) -> str | None:
    def squash(text: str) -> str:
        return re.sub(r"[^a-z0-9]", "", text.lower())

    start = squash(quote)[:40]
    return next((c.clause for c in clauses if start in squash(c.text)), None)
