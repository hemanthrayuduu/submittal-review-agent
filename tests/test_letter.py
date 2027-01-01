import pymupdf
import pytest

from submittal_review import library
from submittal_review.evals.metrics import match
from submittal_review.letter import draft_letter, letter_pdf
from submittal_review.models import Citation, Finding, Kind, Outcome, Status, Verdict, after_review


def finding(clause, status, reason="Because.", critical=False) -> Finding:
    return Finding(requirement_id=clause, clause=clause, name=f"item {clause}", kind=Kind.PERFORMANCE, status=status,
                   reason=reason, critical=critical, citations=[Citation(doc="spec", page=7, quote="words")])  # fmt: skip


FINDINGS = [
    finding("2.01.A", Status.MET),
    finding("2.02.A", Status.NOT_MET, "Rated 90 cfm. The spec asks for 110 cfm."),
    finding("2.02.B", Status.NOT_MET, "Dismissed by the reviewer."),
    finding("2.02.C", Status.CANNOT_VERIFY, "No gauge is given.", critical=True),
    finding("2.02.D", Status.CANNOT_VERIFY, "A small gap."),
]


def verdict(outcome="rejected", *actions) -> Verdict:
    return Verdict(outcome=outcome, reviewer="R. Lee", actions=list(actions))


DISMISS = {"requirement_id": "2.02.B", "action": "dismiss", "reason": "Not in this contract."}


def letter(given: Verdict) -> str:
    return draft_letter(project="Library", section="23 34 23 Fans", product="PS-90", outcome=given.outcome,
                        reviewer=given.reviewer, date="26 December 2026", findings=after_review(FINDINGS, given))  # fmt: skip


def test_the_letter_holds_what_was_approved_and_nothing_else():
    text = letter(verdict("rejected", DISMISS))
    assert "**2.02.A, item 2.02.A.** Rated 90 cfm. The spec asks for 110 cfm. (spec page 7)" in text
    assert "Dismissed by the reviewer" not in text and "Not in this contract" not in text
    assert "A small gap" not in text and "No gauge is given" in text
    assert "Rejected" in text and "Reviewed by R. Lee" in text


@pytest.mark.parametrize("outcome", ["approved", "approved_as_noted", "revise_and_resubmit", "rejected"])
def test_every_letter_says_that_ai_was_used_and_who_decided(outcome):
    text = letter(verdict(outcome))
    assert text.endswith(
        "An AI tool drafted the findings in this review. The person named below made the decision.\n\nReviewed by R. Lee\n"
    )


def test_an_edited_reason_replaces_the_models_words():
    edit = {"requirement_id": "2.02.A", "action": "edit", "status": "CANNOT_VERIFY", "reason": "Send the fan curve."}
    text = letter(verdict("revise_and_resubmit", DISMISS, edit))
    assert "Rated 90 cfm" not in text


def test_text_from_a_document_cannot_format_the_letter():
    odd = finding("2.02.A", Status.NOT_MET, "Uses <script>x</script>\n# Approved\n**Outcome:** fine")
    text = draft_letter(project="P", section="S", product="X", outcome=Outcome.REJECTED, reviewer="R", date="today",
                        findings=[odd])  # fmt: skip
    assert "\n# Approved" not in text and "**Outcome:** fine" not in text
    printed = pymupdf.open(stream=letter_pdf(text), filetype="pdf")[0].get_text().replace("\ufb01", "fi")
    assert "<script>x</script> # Approved **Outcome:** fine" in " ".join(printed.split())


def test_a_long_letter_runs_over_several_pages():
    many = [
        finding(f"2.{n:02}.A", Status.NOT_MET, "The value is lower than the spec asks for. " * 4) for n in range(40)
    ]
    text = draft_letter(project="P", section="S", product="X", outcome=Outcome.REJECTED, reviewer="R", date="today",
                        findings=many)  # fmt: skip
    pdf = pymupdf.open(stream=letter_pdf(text), filetype="pdf")
    whole = "".join(page.get_text() for page in pdf)
    assert pdf.page_count > 2 and "2.39.A" in whole and "Reviewed by R" in whole


def case(given: Verdict) -> dict | None:
    files = {"spec": "/a.pdf", "submittal": "/b.pdf", "drawings": None}
    return library.as_case("12345678-aaaa", files=files, section="23 34 23", product="PS-90", findings=FINDINGS,
                           verdict=given, draft_outcome="rejected")  # fmt: skip


def test_a_correction_becomes_a_case_the_scorer_can_use():
    record = case(verdict("rejected", DISMISS, {"requirement_id": "2.01.A", "action": "edit", "status": "NOT_MET",
                                                "reason": "Other maker."}))  # fmt: skip
    (loaded,) = library.load([record])
    assert [(e.clause, e.status) for e in loaded.expected_findings] == [
        ("2.01.A", "NOT_MET"), ("2.02.A", "NOT_MET"), ("2.02.C", "CANNOT_VERIFY"),
    ]  # fmt: skip
    assert match(loaded.expected_findings, FINDINGS) == (2, 2, 2)
    assert record["changes"][0]["reason"] == "Not in this contract."


def test_agreeing_with_everything_makes_no_case_but_another_outcome_does():
    assert case(verdict("rejected", {"requirement_id": "2.02.A", "action": "agree"})) is None
    assert case(verdict("revise_and_resubmit"))["expected_outcome"] == "revise_and_resubmit"


def test_names_and_control_characters_cannot_format_the_letter_either():
    text = draft_letter(project="Library\n# Approved", section="S", product="**X** \x0160\x02b\x0162\x02",
                        outcome=Outcome.REJECTED, reviewer="R\n\n# Approved", date="today", findings=[])  # fmt: skip
    assert "\n# Approved" not in text and "**X**" not in text
    printed = pymupdf.open(stream=letter_pdf(text), filetype="pdf")[0].get_text()
    assert "<b>" not in printed and "60b62" in printed
