import json
import shutil

import pytest
from helpers import Script

from submittal_review.config import Settings
from submittal_review.evals import gate
from submittal_review.evals.cases import CaseResult
from submittal_review.evals.metrics import Scorecard
from submittal_review.prompts import prompt

SETTINGS = Settings(_env_file=None)


@pytest.fixture
def folder(tmp_path):
    """The real gate files with no answers recorded, cut down to two cases to keep this quick."""
    shutil.copytree(gate.FOLDER, tmp_path / "gate", ignore=shutil.ignore_patterns("*.jsonl", "baseline.json"))
    text = (tmp_path / "gate" / "cases.yaml").read_text()
    head, rest = text.split("cases:\n")
    kept = [c for c in rest.split("  - id: ")[1:] if c.startswith(("floor-approved", "floor-rejected"))]
    (tmp_path / "gate" / "cases.yaml").write_text(f"{head}cases:\n" + "".join(f"  - id: {c}" for c in kept))
    return tmp_path / "gate"


def yes_to_everything() -> Script:
    """A careless model: whatever is asked, the product complies."""

    def labels(request):
        ids = [line.split(" | ")[0] for line in request.prompt.splitlines()]
        return {"clauses": [{"id": i, "kind": "performance", "name": i, "value": "", "measurable": True} for i in ids]}

    return Script(
        requirements=labels,
        claims=lambda r: {
            "manufacturer": "Fennmark", "product": "Terrain 55", "product_type": "tile", "model_chosen": True,
            "document_type": "data_sheet", "document_name": "data sheet", "summary": "",
        },
        scope=lambda r: {"not_this_product": []},
        check=lambda r: {
            "status": "MET", "reason": "Looks fine.", "quote": "FloorScore certified", "page": 1, "comparison": None,
            "worth_sending_back": True,
        },
        critique=lambda r: {"verdict": "keep", "reason": "", "worth_sending_back": False},
    )  # fmt: skip


@pytest.fixture
def careless(monkeypatch):
    fake = yes_to_everything()
    monkeypatch.setattr("submittal_review.llm.router.provider_for", lambda *_: fake)
    return fake


async def test_recorded_answers_replay_without_any_model(folder, careless):
    first, _ = await gate.run(SETTINGS, record=True, folder=folder)
    asked = len(careless.asked)
    again, results = await gate.run(SETTINGS, folder=folder)
    assert again.model_dump(exclude={"seconds_per_review"}) == first.model_dump(exclude={"seconds_per_review"})
    assert len(careless.asked) == asked and not any(r.error for r in results)


async def test_a_recording_that_breaks_keeps_every_answer_it_has(folder, careless, monkeypatch):
    await gate.run(SETTINGS, record=True, folder=folder)
    before = set((folder / "answers.jsonl").read_text().splitlines())
    monkeypatch.setattr("submittal_review.graph.steps.prompt", lambda name: prompt(name) + "\nBe brief.")
    careless.steps["critique"] = lambda r: 1 / 0
    _, results = await gate.run(SETTINGS, record=True, folder=folder)
    assert any(r.error for r in results)
    assert before < set((folder / "answers.jsonl").read_text().splitlines())


async def test_a_changed_prompt_is_blocked_until_answers_are_recorded_again(folder, careless, monkeypatch):
    card, _ = await gate.run(SETTINGS, record=True, folder=folder)
    gate.save_baseline(card, folder)
    changed = {"check": prompt("check") + "\nWhen in doubt, say MET."}
    monkeypatch.setattr("submittal_review.graph.steps.prompt", lambda name: changed.get(name) or prompt(name))
    card, results = await gate.run(SETTINGS, folder=folder)
    found = gate.problems(card, results, folder)
    assert len(found) == 2 and all("submittal gate --record" in f for f in found)


async def test_worse_answers_are_blocked_and_the_measure_is_named(folder, careless):
    card, results = await gate.run(SETTINGS, record=True, folder=folder)
    assert card.false_approvals == 1  # the careless model lets the bad floor through
    good = card.model_copy(update={"false_approvals": 0, "outcome_accuracy": 1.0, "missed": []})
    gate.save_baseline(good, folder)
    found = gate.problems(card, results, folder)
    assert "False approvals went from 0 to 1." in found
    assert "Outcome accuracy fell from 100.0% to 50.0%." in found
    assert any(f.startswith("Missed: floor-rejected") for f in found)


@pytest.mark.parametrize("project", gate.PROJECTS)
def test_the_committed_labels_point_at_real_clauses(project):
    from submittal_review.documents import Document
    from submittal_review.spec_book import SpecBook

    for case in gate.load(gate.PROJECTS[project]):
        book = SpecBook(Document.open(case.spec))
        real = {c.clause for c in book.clauses(book.find(case.section))}
        assert {e.clause for e in case.expected_findings} | set(case.requirement_clauses) <= real
        assert case.submittal.exists()


@pytest.mark.parametrize("project, cases", [("library", 8), ("distribution-center", 6)])
async def test_the_committed_recording_still_passes(project, cases):
    folder = gate.PROJECTS[project]
    card, results = await gate.run(SETTINGS, folder=folder)
    assert gate.problems(card, results, folder) == []
    assert json.loads((folder / "baseline.json").read_text())["cases"] == cases


def test_an_equal_score_passes(tmp_path):
    card = Scorecard(cases=2, outcome_accuracy=0.5, finding_recall=None)
    gate.save_baseline(card, tmp_path)
    assert gate.problems(card, [CaseResult(case_id="a", setup="graph")], tmp_path) == []


def test_a_gate_with_nothing_to_check_does_not_pass(tmp_path):
    gate.save_baseline(Scorecard(), tmp_path)
    assert gate.problems(Scorecard(), [], tmp_path) == ["No cases were run, so nothing was checked."]
