from pathlib import Path

from submittal_review.evals.cases import Case, CaseResult
from submittal_review.evals.run import run_set, table
from submittal_review.models import Outcome

CASES = [Case(id=i, spec=Path("s"), submittal=Path("p"), section="1", product="x", expected_outcome="approved",
              expected_findings=[]) for i in ("a", "b")]  # fmt: skip


async def test_a_run_continues_where_it_broke(tmp_path):
    asked = []

    async def runner(case, repeat):
        asked.append(case.id)
        if case.id == "b" and asked.count("b") == 1:
            return CaseResult(case_id="b", setup="x", error="timeout")
        return CaseResult(case_id=case.id, setup="x", outcome=Outcome.APPROVED, cost=0.1)

    first = await run_set(CASES, runner, tmp_path, say=lambda _: None)
    assert [bool(r.error) for r in first] == [False, True]
    assert "INCOMPLETE: 1 of 2 runs broke" in table(CASES, first)
    assert "Outcome accuracy       50.0%" in table(CASES, first)
    second = await run_set(CASES, runner, tmp_path, say=lambda _: None)
    assert asked == ["a", "b", "b"]
    assert not any(r.error for r in second)
    assert "Outcome accuracy       100.0%" in table(CASES, second) and "INCOMPLETE" not in table(CASES, second)
    assert (tmp_path / "summary.json").exists()
