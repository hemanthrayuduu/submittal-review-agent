"""The recorded demo is built from the real app, answered by the gate's recording."""

import json

from submittal_review.demo import build
from submittal_review.evals.gate import load


def test_the_demo_holds_every_recorded_review_and_its_evidence(db_settings, tmp_path):
    build(tmp_path / "demo", db_settings)
    text = (tmp_path / "demo" / "demo.json").read_text()
    data = json.loads(text)
    [project] = data["projects"]
    cases = load()

    assert len(project["reviews"]) == len(cases) == 8
    expected = {f"review-{n}": case.expected_outcome for n, case in enumerate(cases, 1)}
    assert {r["id"]: r["outcome"] for r in project["reviews"]} == expected
    for id, review in data["reviews"].items():
        assert review["status"] == "waiting" and review["findings"]
        assert set(data["highlights"][id]) == {f["requirement_id"] for f in review["findings"]}
        assert (tmp_path / "demo" / f"{id}.pdf").read_bytes().startswith(b"%PDF")
        assert data["pages"][id]["1"]
    assert (tmp_path / "demo" / "spec.pdf").is_file() and (tmp_path / "demo" / "drawings.pdf").is_file()
    assert data["pages"]["spec"] and data["pages"]["drawings"] and data["evals"]


def test_the_demo_does_not_give_away_the_answer_or_this_computer(db_settings, tmp_path):
    build(tmp_path / "demo", db_settings)
    text = (tmp_path / "demo" / "demo.json").read_text()
    assert not [case.id for case in load() if case.id in text]
    assert str(tmp_path) not in text and "/Users/" not in text and "/home/" not in text
