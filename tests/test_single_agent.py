import json

from submittal_review.evals.cases import Case
from submittal_review.evals.single_agent import run
from submittal_review.models import Outcome, Status


def fake_claude(tmp_path, record: dict) -> str:
    script = tmp_path / "claude"
    script.write_text(
        f"#!/bin/sh\ncat > '{tmp_path}/prompt'\nls -R . > '{tmp_path}/files'\ncat spec.txt > '{tmp_path}/spec'\n"
        f"echo \"$@\" > '{tmp_path}/flags'\necho '{json.dumps(record)}'\n"
    )
    script.chmod(0o755)
    return str(script)


def a_case(make_pdf) -> Case:
    return Case(id="c", spec=make_pdf("spec.pdf", "page one", "page two"), submittal=make_pdf("s.pdf", "NRC 0.55"),
                section="09 51 13", product="Ceiling tile X", expected_outcome="rejected")  # fmt: skip


async def test_the_agent_gets_the_documents_and_its_answer_is_read(make_pdf, tmp_path):
    answer = {"outcome": "rejected", "findings": [
        {"status": "NOT_MET", "spec_clause": "2.3.F", "requirement": "NRC", "title": "0.55 is below 0.70"},
        {"status": "CANNOT_VERIFY", "spec_clause": "2.3.H", "requirement": "LR", "title": "silent"},
    ]}  # fmt: skip
    record = {"type": "result", "structured_output": answer, "total_cost_usd": 0.12, "num_turns": 7}
    result = await run(a_case(make_pdf), "m", "low", command=fake_claude(tmp_path, record))
    assert (result.outcome, result.cost, result.calls, result.error) == (Outcome.REJECTED, 0.12, 7, "")
    assert [(f.clause, f.status, f.critical) for f in result.findings] == [
        ("2.3.F", Status.NOT_MET, False), ("2.3.H", Status.CANNOT_VERIFY, True),
    ]  # fmt: skip
    assert "Section 09 51 13" in (tmp_path / "prompt").read_text()
    flags = (tmp_path / "flags").read_text()
    assert "--permission-mode dontAsk" in flags and "--allowedTools" not in flags  # those may read any file at all
    assert "page-01.png" in (tmp_path / "files").read_text()
    assert "===== PAGE 2 =====\npage two" in (tmp_path / "spec").read_text()


async def test_a_failed_run_is_an_error_with_no_outcome(make_pdf, tmp_path):
    record = {"type": "result", "is_error": True, "result": "usage limit reached", "total_cost_usd": 0.02}
    result = await run(a_case(make_pdf), "m", "low", command=fake_claude(tmp_path, record))
    assert (result.outcome, result.findings, result.cost) == (None, [], 0.02)
    assert "usage limit" in result.error
