import re

import pytest
from helpers import Script, write_pdf, write_scan
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from submittal_review.config import Settings
from submittal_review.graph.answers import Label
from submittal_review.graph.build import build_graph
from submittal_review.graph.steps import CannotReview, digits, sort_clauses
from submittal_review.llm import ModelError, Models
from submittal_review.models import Finding, Verdict, after_review
from submittal_review.spec_book import Clause

SPEC = """SECTION 08 51 13
ALUMINUM WINDOWS
PART 1 GENERAL
1.01 WARRANTY
A. Provide a manufacturer warranty of 10 years.
PART 2 PRODUCTS
2.01 MANUFACTURERS
A. Provide products by one of the following:
1. Northlight
2. Harbor Glazing
B. Substitutions are not permitted.
2.02 PERFORMANCE
A. Air infiltration: maximum 0.30 cfm/sf.
B. Design pressure: minimum 50 psf.
C. Free from defects that impair appearance.
2.03 FAUCETS
A. Faucets: chrome plated brass.
PART 3 EXECUTION
3.01 INSTALLATION
A. Install plumb and level.
END OF SECTION"""

SHEET = """Northlight Series 40 Window
Air infiltration 0.10 cfm/sf
Design pressure 55 psf
Warranty 10 years"""

KINDS = {
    "1.01.A": ("warranty", True), "2.01.A": ("manufacturer", True), "2.01.A.1": ("part_of_parent", True),
    "2.01.A.2": ("part_of_parent", True), "2.01.B": ("administrative", False), "2.02.A": ("performance", True),
    "2.02.B": ("performance", True), "2.02.C": ("material", False), "2.03.A": ("material", True),
}  # fmt: skip


def label(request):
    ids = [line.split(" | ")[0] for line in request.prompt.splitlines()]
    return {"clauses": [{"id": i, "kind": KINDS[i][0], "name": f"name of {i}", "value": "", "measurable": KINDS[i][1]}
                        for i in ids]}  # fmt: skip


def product(request, **changes):
    return {
        "manufacturer": "Northlight", "product": "Series 40", "product_type": "window", "model_chosen": True,
        "document_type": "data_sheet", "document_name": "data sheet", "summary": "",
    } | changes  # fmt: skip


def met(quote, page=1, status="MET", comparison=None, expected=True, reason="because"):
    return {"status": status, "reason": reason, "quote": quote, "page": page, "comparison": comparison,
            "worth_sending_back": expected}  # fmt: skip


GOOD = {
    "1.01.A": met("Warranty 10 years"),
    "2.01.A": met("Northlight Series 40 Window"),
    "2.02.A": met("Air infiltration 0.10 cfm/sf", comparison={"required": "0.30 cfm/sf", "rule": "max",
                                                             "submitted": "0.10 cfm/sf"}),
    "2.02.B": met("Design pressure 55 psf", comparison={"required": "50 psf", "rule": "min", "submitted": "55 psf"}),
    "2.02.C": met("", status="CANNOT_VERIFY", expected=False),
}  # fmt: skip


def clause_of(request) -> str:
    return re.search(r"^Requirement ([\w.]+),", request.prompt, re.M)[1]


def script(answers=None, critique=None, **steps):
    """A model that reviews the window correctly, except where told otherwise."""
    answers = GOOD | (answers or {})

    def check(request):
        answer = answers[clause_of(request)]
        return answer(request) if callable(answer) else answer

    return Script(**{
        "requirements": label, "claims": product, "check": check,
        "scope": lambda r: {"not_this_product": [{"id": "2.03.A", "about": "faucets"}]},
        "critique": critique or (lambda r: {"verdict": "keep", "reason": "", "worth_sending_back": False}),
    } | steps)  # fmt: skip


@pytest.fixture
def review(tmp_path):
    spec, sheet = write_pdf(tmp_path / "spec.pdf", [SPEC]), write_pdf(tmp_path / "sheet.pdf", [SHEET])
    saver = InMemorySaver()
    config = {"configurable": {"thread_id": "one"}}

    class Review:
        folder = tmp_path

        async def run(self, fake, start=True, **given):
            graph = build_graph(Models(Settings(_env_file=None), provider=fake), saver)
            state = {"spec_path": str(spec), "submittal_path": str(sheet), "section": "08 51 13"} | given
            self.events = [e async for e in graph.astream(state if start else None, config, stream_mode="custom",
                                                          durability="sync")]  # fmt: skip
            self.state = (await graph.aget_state(config)).values
            return self.state

        async def answer(self, fake, verdict):
            graph = build_graph(Models(Settings(_env_file=None), provider=fake), saver)
            return await graph.ainvoke(Command(resume=verdict), config)

        def finding(self, id) -> Finding:
            return Finding(**self.state["findings"][id])

    return Review()


async def test_a_good_product_is_approved_with_evidence_for_every_requirement(review):
    fake = script()
    state = await review.run(fake)
    assert state["decision"]["outcome"] == "approved"
    assert set(state["findings"]) == {"1.01.A", "2.01.A", "2.02.A", "2.02.B", "2.02.C"}
    assert {c.doc for c in review.finding("2.02.A").citations} == {"spec", "submittal"}
    assert review.finding("2.02.A").by_numbers


async def test_lists_join_their_clause_and_everything_left_out_says_why(review):
    state = await review.run(script())
    makers = next(r for r in state["requirements"] if r["id"] == "2.01.A")
    assert makers["text"].endswith("1. Northlight\n2. Harbor Glazing")
    assert "faucets" in state["not_checked"]["2.03.A"]["why"]
    assert {"2.01.B", "2.03.A", "part-3"} == set(state["not_checked"])


def test_a_line_that_only_introduces_others_is_not_checked_by_itself():
    def clause(id, text):
        return Clause(id=id, clause=id, text=text, page=1, part=2)

    clauses = [clause("2.1.A", "Classification as follows:"), clause("2.1.A.1", "Type: IV."), clause("2.1.B", "Color:")]
    labels = {c.id: Label(id=c.id, kind="performance", name="n", value="", measurable=True) for c in clauses}
    listed, _ = sort_clauses(clauses, labels)
    assert [r.id for r in listed] == ["2.1.A.1", "2.1.B"]


def test_a_list_of_makers_is_one_requirement_whatever_the_model_calls_it():
    def clause(id, text, context=""):
        return Clause(id=id, clause=id, text=text, page=1, part=2, context=context)

    clauses = [
        clause("2.1.A", "The following companies are approved:"), clause("2.1.A.1", "Northlight"),
        clause("2.1.A.2", "Harbor Glazing"), clause("2.1.B", "Substitutions will be considered."),
    ]  # fmt: skip
    kinds = {"2.1.A": "heading"}
    labels = {c.id: Label(id=c.id, kind=kinds.get(c.id, "manufacturer"), name="n", value="", measurable=True)
              for c in clauses}  # fmt: skip
    listed, _ = sort_clauses(clauses, labels)
    assert [(r.id, r.kind) for r in listed] == [("2.1.A", "manufacturer"), ("2.1.B", "manufacturer")]
    assert "2. Harbor Glazing" in listed[0].text


def test_a_clause_that_opens_a_list_of_makers_is_not_a_name_in_one():
    def clause(id, text):
        return Clause(id=id, clause=id, text=text, page=1, part=2)

    clauses = [
        clause("2.7.A", "Lavatories, wall hung:"), clause("2.7.A.1", "Provide products by one of the following:"),
        clause("2.7.A.1.a", "Northlight"), clause("2.7.A.2", "Size: 20 by 18 inches."),
    ]  # fmt: skip
    kinds = {"2.7.A": "heading", "2.7.A.2": "performance"}
    labels = {c.id: Label(id=c.id, kind=kinds.get(c.id, "manufacturer"), name="n", value="", measurable=True)
              for c in clauses}  # fmt: skip
    listed, _ = sort_clauses(clauses, labels)
    assert [r.id for r in listed] == ["2.7.A.1", "2.7.A.2"] and "a. Northlight" in listed[0].text


@pytest.mark.parametrize(
    ("article", "kept"),
    [("SUBMITTALS", False), ("LEED Submittals > Product data", False), ("ACTION SUBMITTALS", False), ("PANELS", True),
     ("PERFORMANCE > As shown in submittals", True)],
)  # fmt: skip
def test_what_has_to_be_sent_in_is_not_a_property_of_the_product(article, kept):
    c = Clause(id="1.3.A", clause="1.3.A", text="Low emitting: certified.", page=1, part=1, context=article)
    label = Label(id="1.3.A", kind="certification", name="n", value="", measurable=True)
    listed, left_out = sort_clauses([c], {"1.3.A": label})
    assert bool(listed) is kept and bool(left_out) is not kept


async def test_a_quote_that_is_not_there_is_sent_back_and_then_no_longer_believed(review):
    fake = script({"2.02.B": met("Design pressure 80 psf")})
    state = await review.run(fake)
    finding = review.finding("2.02.B")
    assert (finding.status, finding.critical, finding.attempts) == ("CANNOT_VERIFY", True, 3)
    assert "not in the submittal" in finding.flagged
    assert state["decision"]["outcome"] == "revise_and_resubmit"
    assert sum(r.role == "check" and clause_of(r) == "2.02.B" for r in fake.asked) == 3
    assert sum(r.role == "check" and clause_of(r) == "2.02.A" for r in fake.asked) == 1


async def test_a_retry_that_finds_the_right_quote_is_kept(review):
    def second_time_right(request):
        return GOOD["2.02.B"] if "sent back" in request.prompt else met("Design pressure 80 psf")

    await review.run(script({"2.02.B": second_time_right}))
    finding = review.finding("2.02.B")
    assert (finding.status, finding.attempts, finding.flagged) == ("MET", 2, "")


async def test_a_right_quote_with_a_wrong_page_is_put_on_its_page(review):
    await review.run(script({"2.02.B": GOOD["2.02.B"] | {"page": 9}}))
    assert next(c.page for c in review.finding("2.02.B").citations if c.doc == "submittal") == 1


async def test_arithmetic_wins_over_the_model(review):
    numbers = {"required": "50 psf", "rule": "min", "submitted": "55 psf"}
    await review.run(script({"2.02.B": met("Design pressure 55 psf", status="NOT_MET", comparison=numbers)}))
    finding = review.finding("2.02.B")
    assert finding.status == "CANNOT_VERIFY" and "By arithmetic" in finding.flagged


async def test_numbers_the_model_made_up_are_not_compared(review):
    numbers = {"required": "50 psf", "rule": "min", "submitted": "20 psf"}  # the sheet says 55
    await review.run(script({"2.02.B": met("Design pressure 55 psf", comparison=numbers)}))
    finding = review.finding("2.02.B")
    assert finding.status == "MET" and not finding.by_numbers


async def test_the_second_reader_can_send_a_finding_back_or_take_it_down(review):
    def critique(request):
        verdicts = {"1.01.A": "retry", "2.01.A": "downgrade"}
        return {
            "verdict": verdicts.get(clause_of(request), "keep"),
            "reason": "The quote is about another model.",
            "worth_sending_back": True,
        }

    fake = script(critique=critique)
    await review.run(fake)
    lowered, argued = review.finding("2.01.A"), review.finding("1.01.A")
    assert (lowered.status, lowered.attempts) == ("CANNOT_VERIFY", 1) and "First marked MET" in lowered.flagged
    assert (argued.status, argued.attempts) == ("CANNOT_VERIFY", 3)
    assert not any(r.role == "critique" and clause_of(r) == "2.02.A" for r in fake.asked)  # arithmetic settled it


async def test_an_unproven_failure_still_holds_up_approval(review):
    fail = met("Warranty 10 years", status="NOT_MET", expected=False)
    fake = script(
        {"1.01.A": fail},
        critique=lambda r: {"verdict": "downgrade", "reason": "Not settled.", "worth_sending_back": False},
    )
    state = await review.run(fake)
    assert review.finding("1.01.A").critical and state["decision"]["outcome"] == "revise_and_resubmit"


async def test_a_different_design_is_noted_but_arithmetic_still_rules(review):
    alloy = met("Northlight Series 40 Window", status="MET_WITH_NOTE")
    numbers = {"required": "50 psf", "rule": "min", "submitted": "55 psf"}
    worse = met("Air infiltration 0.10 cfm/sf", status="MET_WITH_NOTE", comparison=numbers | {
        "required": "0.30 cfm/sf", "submitted": "0.10 cfm/sf"})  # fmt: skip
    state = await review.run(script({"2.02.C": alloy, "2.02.A": worse}))
    assert state["decision"]["outcome"] == "revise_and_resubmit"  # 0.10 is not at least 0.30, so it is no mere note
    assert review.finding("2.02.C").status == "MET_WITH_NOTE"


async def test_the_product_named_by_the_sender_reaches_the_first_reader(review):
    fake = script()
    await review.run(fake, stated_product="Northlight Series 40")
    assert any("The sender calls it: Northlight Series 40" in r.prompt for r in fake.asked if r.role == "claims")


async def test_without_the_critic_only_code_checks_answers(review):
    fake = script()
    await review.run(fake, options={"critic": False})
    assert fake.count("critique") == 0


async def test_clause_numbers_from_the_model_are_ignored_and_skipped_clauses_are_kept(review):
    def sloppy(request):
        answer = label(request)["clauses"]
        kept = [a for a in answer if a["id"] != "2.02.B"]
        return {"clauses": [*kept, answer[0] | {"id": "9.99.Z"}]}

    state = await review.run(script(requirements=sloppy))
    ids = {r["id"] for r in state["listed"]}
    assert "9.99.Z" not in ids and "2.02.B" in ids


async def test_one_refused_answer_is_flagged_and_does_not_stop_the_review(review):
    def refuse(request):
        raise ModelError("refusal", "no")

    state = await review.run(script({"2.02.B": refuse}))
    assert review.finding("2.02.B").flagged and state["decision"]["outcome"] == "revise_and_resubmit"


async def test_after_an_outage_only_the_unfinished_checks_run_again(review):
    def down(request):
        raise ModelError("provider", "connection lost")

    first = script({"2.02.C": down})
    with pytest.raises(ModelError):
        await review.run(first)
    finished = {clause_of(r) for r in first.asked if r.role == "check"} - {"2.02.C"}
    second = script()
    state = await review.run(second, start=False)
    again = [clause_of(r) for r in second.asked if r.role == "check"]
    assert "2.02.C" in again and finished and not finished & set(again)
    assert second.count("requirements") == 0 and state["decision"]["outcome"] == "approved"


async def test_it_waits_for_a_person_and_keeps_their_corrections(review):
    await review.run(script())
    verdict = Verdict(outcome="rejected", reviewer="R. Lee", actions=[
        {"requirement_id": "2.02.B", "action": "edit", "status": "NOT_MET", "reason": "Wrong size tested."},
        {"requirement_id": "2.02.C", "action": "dismiss", "reason": "Not needed."},
    ])  # fmt: skip
    done = await review.answer(script(), verdict.model_dump(mode="json"))
    assert done["human"]["outcome"] == "rejected"
    final = {f.requirement_id: f for f in after_review([Finding(**f) for f in done["findings"].values()], verdict)}
    assert final["2.02.B"].status == "NOT_MET" and final["2.02.B"].checked_by == "R. Lee"
    assert "2.02.C" not in final


async def test_a_change_without_a_reason_is_refused(review):
    await review.run(script())
    findings = {k: Finding(**f) for k, f in review.state["findings"].items()}
    verdict = Verdict(outcome="approved", reviewer=" ", actions=[
        {"requirement_id": "2.02.B", "action": "dismiss"}, {"requirement_id": "nope", "action": "agree"},
    ])  # fmt: skip
    assert len(verdict.problems(findings)) == 3


async def test_the_wrong_kind_of_document_is_sent_back(review):
    manual = lambda r: product(r, document_type="installation_manual", document_name="installation guide")  # noqa: E731
    state = await review.run(script(claims=manual))
    assert state["decision"]["outcome"] == "revise_and_resubmit" and "installation guide" in state["decision"]["rule"]


@pytest.mark.parametrize(("named", "outcome"), [(True, "approved"), (False, "revise_and_resubmit")])
async def test_the_person_can_say_it_is_the_product_named_on_the_drawings(review, named, outcome):
    silent = script({"2.02.B": met("", status="CANNOT_VERIFY")})
    state = await review.run(silent, named_product=named)
    assert state["decision"]["outcome"] == outcome
    assert not any("named on the drawings" in r.prompt for r in silent.asked)  # it is no hint to the models


async def test_a_section_the_spec_does_not_have_is_an_error_with_a_plain_message(review):
    with pytest.raises(CannotReview, match="no section 09 99 99"):
        await review.run(script(), section="099999")


async def test_the_section_is_found_from_the_product_when_nobody_names_it(review):
    state = await review.run(script(section=lambda r: {"number": "08 51 13"}), section=None)
    assert state["section_info"]["title"] == "ALUMINUM WINDOWS"


async def test_progress_is_told_as_it_happens(review):
    await review.run(script())
    checks = [e for e in review.events if e["step"] == "check" and e["state"] == "done"]
    assert len(checks) == 5 and review.events[-1]["outcome"] == "approved"


async def test_a_scanned_page_is_read_by_eye_and_its_quotes_are_checked_against_that(review):
    scan = write_scan(review.folder / "scan.pdf", "Design pressure 55 psf")
    text = SHEET.replace("55 psf", "55 psf minimum tested")
    fake = script({"2.02.B": GOOD["2.02.B"], "1.01.A": met("Warranty 25 years")}, read=lambda r: {"text": text})
    await review.run(fake, submittal_path=str(scan))
    assert fake.count("read") == 1 and review.finding("2.02.B").status == "MET"
    assert "not in the submittal" in review.finding("1.01.A").flagged


async def test_scanned_pages_beyond_the_limit_are_named_not_taken_for_silence(review, monkeypatch):
    monkeypatch.setattr("submittal_review.graph.steps.MOST_SCANNED_PAGES", 0)
    scan = write_scan(review.folder / "scan.pdf", "Design pressure 55 psf")
    fake = script()
    state = await review.run(fake, submittal_path=str(scan))
    assert "1 scanned pages from page 1" in state["not_checked"]["scans"]["name"]
    assert all("was not read" in r.shared for r in fake.asked if r.role == "check")


async def test_a_section_with_nothing_to_check_says_so(review):
    def paperwork(request):
        return {"clauses": [c | {"kind": "administrative"} for c in label(request)["clauses"]]}

    with pytest.raises(CannotReview, match="no product requirements"):
        await review.run(script(requirements=paperwork))


async def test_a_spec_that_is_only_pictures_says_so(review):
    scan = write_scan(review.folder / "scan.pdf", "SECTION 08 51 13")
    with pytest.raises(CannotReview, match="scan without text"):
        await review.run(script(), spec_path=str(scan))


@pytest.mark.parametrize(
    ("status", "left_as", "outcome"),
    [("MET", "CANNOT_VERIFY", "revise_and_resubmit"), ("MET_WITH_NOTE", "CANNOT_VERIFY", "revise_and_resubmit"),
     ("NOT_MET", "NOT_MET", "rejected")],
)  # fmt: skip
async def test_a_pass_that_nobody_checked_again_does_not_stand(review, status, left_as, outcome):
    """The second reader gave no usable answer. A failure stays a failure, but a pass was never confirmed."""

    def silent(request):
        raise ModelError("refusal", "no")

    fake = script({"1.01.A": met("Warranty 10 years", status=status)}, critique=silent)
    state = await review.run(fake)
    finding = review.finding("1.01.A")
    assert (finding.status, finding.holds_up_approval) == (left_as, True)
    assert "no usable answer" in finding.flagged and state["decision"]["outcome"] == outcome


async def test_when_every_maker_named_is_for_another_item_the_checkers_are_told_so(review):
    others = [{"id": "2.01.A", "about": "faucets"}, {"id": "2.03.A", "about": "faucets"}]
    fake = script(scope=lambda r: {"not_this_product": others})
    await review.run(fake)
    checks = [r.prompt for r in fake.asked if r.role == "check"]
    assert checks and all("Harbor Glazing" in p and "judged to be about other items" in p for p in checks)
    assert not any("any maker's product may be submitted" in p for p in checks)


async def test_an_approval_with_small_gaps_says_so(review):
    state = await review.run(script())  # 2.02.C, the appearance clause, is one a data sheet cannot prove
    assert state["decision"]["outcome"] == "approved" and "1 smaller point" in state["decision"]["rule"]


def test_a_minus_is_part_of_a_number():
    assert digits("-40 F to 1,500 F") == {"-40", "1500"} and digits("6-8 mm") == {"6", "8"}
    assert digits("\u221240 F") == {"-40"}
