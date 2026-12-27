import pymupdf
import pytest
from helpers import Script, write_pdf
from test_graph import SHEET, SPEC, script

from submittal_review.documents import Document
from submittal_review.drawings import pick_regions, terms


@pytest.fixture
def sheets(tmp_path):
    """Two large sheets: a plan that names windows once, and one with a window schedule in its lower right."""
    pdf = pymupdf.open()
    plan = pdf.new_page(width=2592, height=1728)
    plan.insert_text((300, 300), "SEE WINDOW TYPES", fontsize=12)
    plan.insert_text((1500, 900), "DOOR SCHEDULE", fontsize=14)
    detail = pdf.new_page(width=2592, height=1728)
    for i, line in enumerate(
        ["WINDOW SCHEDULE", "MARK  AIR LEAKAGE", "WINDOW A  0.20 CFM/SF", "WINDOW B  0.25 CFM/SF"]
    ):
        detail.insert_text((1900, 1200 + i * 20), line, fontsize=12)
    pdf.new_page(width=2592, height=1728).insert_text((100, 100), "ROOF PLAN")
    pdf.save(tmp_path / "drawings.pdf")
    return tmp_path / "drawings.pdf"


def test_the_schedule_is_found_and_the_crop_holds_it(sheets):
    first, *rest = pick_regions(Document.open(sheets), terms("vinyl windows"))
    x0, y0, x1, y1 = first.clip
    assert first.page == 2 and first.why == "window"
    assert x0 < 1900 / 2592 < x1 and y0 < 1200 / 1728 < y1
    assert [r.page for r in rest] == [1]  # the roof plan never comes up


def test_a_set_that_never_mentions_the_product_gives_nothing(sheets):
    assert pick_regions(Document.open(sheets), terms("water heater")) == []


async def run(tmp_path, fake, **given):
    from langgraph.checkpoint.memory import InMemorySaver

    from submittal_review.config import Settings
    from submittal_review.graph.build import build_graph
    from submittal_review.llm import Models

    spec, sheet = write_pdf(tmp_path / "spec.pdf", [SPEC]), write_pdf(tmp_path / "sheet.pdf", [SHEET])
    graph = build_graph(Models(Settings(_env_file=None), provider=fake), InMemorySaver())
    start = {"spec_path": str(spec), "submittal_path": str(sheet), "section": "08 51 13"} | given
    return await graph.ainvoke(start, {"configurable": {"thread_id": "d"}})


async def test_facts_reach_the_checkers_only_when_their_quote_is_on_the_sheet(sheets, tmp_path):
    facts = [
        {"page": 2, "fact": "Window A: air leakage 0.20 cfm/sf", "quote": "WINDOW A 0.20 CFM/SF"},
        {"page": 2, "fact": "Window A: triple glazed", "quote": "TRIPLE GLAZED"},
    ]
    fake: Script = script(drawings=lambda r: {"facts": facts})
    state = await run(tmp_path, fake, drawings_path=str(sheets), options={"drawings": True})
    assert [f["fact"] for f in state["drawing_facts"]] == ["Window A: air leakage 0.20 cfm/sf"]
    assert all("air leakage 0.20" in r.prompt for r in fake.asked if r.role == "check")


async def test_drawings_are_left_alone_unless_asked_for(sheets, tmp_path):
    fake = script()
    await run(tmp_path, fake, drawings_path=str(sheets))
    assert fake.count("drawings") == 0
