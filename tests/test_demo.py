"""The recorded demo is built from the real app, answered by the gate's recording."""

import json

from submittal_review.demo import PROJECTS, build
from submittal_review.evals import gate

CASES = {
    f"review-{number}": (key, case)
    for key, _, _, first in PROJECTS
    for number, case in enumerate(gate.load(gate.PROJECTS[key]), first)
}


def test_the_demo_holds_every_recorded_review_and_its_evidence(db_settings, tmp_path):
    build(tmp_path / "demo", db_settings)
    text = (tmp_path / "demo" / "demo.json").read_text()
    data = json.loads(text)

    assert [p["id"] for p in data["projects"]] == ["distribution-center", "library"]
    listed = {r["id"]: (p["id"], r["outcome"]) for p in data["projects"] for r in p["reviews"]}
    assert len(CASES) == 14 and listed == {id: (key, case.expected_outcome) for id, (key, case) in CASES.items()}
    for id, review in data["reviews"].items():
        assert review["status"] == "waiting" and review["findings"]
        assert set(data["highlights"][id]) == {f["requirement_id"] for f in review["findings"]}
        assert (tmp_path / "demo" / f"{id}.pdf").read_bytes().startswith(b"%PDF")
        spec = CASES[id][1].spec  # each review opens the spec of its own project
        assert (tmp_path / "demo" / f"{id}-spec.pdf").read_bytes() == spec.read_bytes()
        assert data["pages"][id]["1"] and data["pages"][f"{id}-spec"] and data["pages"][f"{id}-drawings"]
    assert data["evals"]


def test_the_demo_does_not_give_away_the_answer_or_this_computer(db_settings, tmp_path):
    build(tmp_path / "demo", db_settings)
    text = (tmp_path / "demo" / "demo.json").read_text()
    assert not [case.id for _, case in CASES.values() if case.id in text]
    assert str(tmp_path) not in text and "/Users/" not in text and "/home/" not in text
