"""The demo site writes the letter in the browser. Both versions must give the text in this file, word for word."""

import json
from pathlib import Path

import pytest

from submittal_review.letter import draft_letter
from submittal_review.models import Finding, Verdict, after_review

EXAMPLES = Path(__file__).parents[1] / "web" / "src" / "demo" / "letters.json"


def write(example: dict) -> str:
    verdict = Verdict(**example["verdict"])
    findings = after_review([Finding(**f) for f in example["findings"]], verdict)
    return draft_letter(**example["about"], outcome=verdict.outcome, reviewer=verdict.reviewer, findings=findings)


@pytest.mark.parametrize("example", json.loads(EXAMPLES.read_text()), ids=lambda e: e["name"])
def test_the_letter_matches_the_shared_example(example):
    assert write(example) == example["letter"]
