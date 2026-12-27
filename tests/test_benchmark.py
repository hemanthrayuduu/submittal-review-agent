"""The benchmark is not downloaded in tests, so a made-up case with the same layout stands in for it."""

import json

import pytest

from submittal_review.evals import benchmark
from submittal_review.models import Citation, Finding, Kind, Outcome, Status

SCORER = r"""#!/bin/bash
python3 - <<"PYEOF"
import json, os
OUTPUT = "/workspace/output.jsonl"
REWARD_FILE = "/logs/verifier/reward.json"
lines = [json.loads(l) for l in open(OUTPUT) if l.strip()]
def hit(f):
    text = " ".join(str(v) for v in f.values()).lower()
    return f["spec_clause"].lower() == "2.03.d.1" and f["status"] == "NOT_MET" and sum(k in text for k in ["0.14", "air"]) >= 2
print("EXPECTED 2.03.D.1")
json.dump({"reward": float(any(map(hit, lines)))}, open(REWARD_FILE, "w"))
PYEOF
"""


@pytest.fixture
def cache(tmp_path):
    for name in ("easy-rejected2-windows", "hard-rr-vrf"):
        task = tmp_path / "aec-bench-tasks" / name
        (task / "environment").mkdir(parents=True)
        (task / "tests").mkdir()
        (task / "instruction.md").write_text(
            "3. A product submittal for Pella 250 Series Window at `/workspace/submittal.pdf`\n"
            "Review the submittal against Section 08 53 13 - Vinyl Windows in the spec."
        )
        base = "https://nomic-public-data.com/data/aec-bench-v1/submittal-review/"
        rows = [
            {"key": base + "x-manual.pdf", "dest": "spec.pdf"},
            {"key": base + f"{name}/submittal.pdf", "dest": "submittal.pdf"},
        ]
        (task / "environment" / "manifest.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\n")
        (task / "tests" / "test.sh").write_text(SCORER)
        key = {"expected_determination": "rejected", "expected_findings": [{"note": "secret"}]}
        (task / "gt.json").write_text(json.dumps(key))
    return tmp_path


def finding(status=Status.NOT_MET, **more):
    return Finding(requirement_id="1", clause="2.03.D.1", name="air infiltration", kind=Kind.PERFORMANCE, status=status,
                   reason="Too leaky.", citations=[Citation(doc="submittal", page=2, quote="Air 0.14 cfm/sf")], **more)  # fmt: skip


def test_cases_are_read_from_the_instructions_and_the_outcome_from_the_key(cache):
    easy, hard = benchmark.cases(cache)
    assert (easy.id, easy.section, easy.product) == ("easy-rejected2-windows", "08 53 13", "Pella 250 Series Window")
    assert easy.expected_outcome == hard.expected_outcome == Outcome.REJECTED  # whatever the name says
    assert easy.spec == cache / "aec-bench" / "x-manual.pdf"
    assert easy.expected_findings is None
    assert "secret" not in easy.model_dump_json()
    assert [c.id for c in benchmark.cases(cache, "hard")] == ["hard-rr-vrf"]


def test_the_official_scorer_runs_as_written(cache):
    task = benchmark.cases(cache, "easy")[0].task_dir
    assert benchmark.official_score(task, [finding()]) == 1.0
    assert benchmark.official_score(task, []) == 0.0
    assert benchmark.official_score(task, [finding(Status.MET)]) == 0.0


def test_an_unknown_scorer_is_refused(cache):
    task = benchmark.cases(cache, "easy")[0].task_dir
    (task / "tests" / "test.sh").write_text("echo changed")
    with pytest.raises(RuntimeError, match="not the one"):
        benchmark.official_score(task, [])


def test_only_findings_to_act_on_are_sent(cache):
    kept = benchmark.output_lines([finding(), finding(Status.CANNOT_VERIFY), finding(Status.MET)])
    assert [line["status"] for line in kept] == ["NOT_MET"]
    assert "0.14" in kept[0]["title"]
