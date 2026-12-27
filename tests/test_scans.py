"""Pages that are pictures: a clause or a value on one must never just go missing."""

import pymupdf
import pytest
from helpers import write_scan
from test_graph import GOOD, KINDS, SPEC, met, review, script  # noqa: F401  (review is a fixture)

from submittal_review.documents import Document
from submittal_review.graph.steps import CannotReview

FIRST, _, REST = SPEC.partition("B. Design pressure")
SCANNED = "B. Design pressure" + REST.partition("2.03 FAUCETS")[0]
LAST = "2.03 FAUCETS" + REST.partition("2.03 FAUCETS")[2]


def picture(pdf, text, stamp=""):
    source = pymupdf.open()
    source.new_page(width=612, height=792).insert_text((50, 80), text, fontsize=10)
    page = pdf.new_page(width=612, height=792)
    page.insert_image(page.rect, pixmap=source[0].get_pixmap(dpi=60))
    if stamp:
        page.insert_text((50, 30), stamp, fontsize=8)


@pytest.fixture
def scanned_spec(tmp_path):
    """The window section, with its middle page only a picture that carries a printed header."""

    def make(copies=1):
        pdf = pymupdf.open()
        pdf.new_page(width=612, height=792).insert_text((50, 40), FIRST, fontsize=10)
        for _ in range(copies):
            picture(pdf, SCANNED, stamp="Harbor Library, Project 1204, Issued for construction, March 3, page 2 of 3")
        pdf.new_page(width=612, height=792).insert_text((50, 40), LAST, fontsize=10)
        pdf.save(tmp_path / "scanned-spec.pdf")
        return str(tmp_path / "scanned-spec.pdf")

    return make


def test_a_picture_with_a_stamp_on_it_is_still_a_picture(scanned_spec):
    doc = Document.open(scanned_spec())
    assert [doc.is_scanned(n) for n in (1, 2, 3)] == [False, True, False]


async def test_a_clause_on_a_scanned_spec_page_is_checked_like_any_other(review, scanned_spec):  # noqa: F811
    fake = script({"2.02.B": met("Design pressure 55 psf", status="NOT_MET")}, read=lambda r: {"text": SCANNED})
    state = await review.run(fake, spec_path=scanned_spec())
    assert {r["id"] for r in state["listed"]} == {"1.01.A", "2.01.A", "2.02.A", "2.02.B", "2.02.C", "2.03.A"}
    assert state["decision"]["outcome"] == "rejected"
    cited = next(c for c in review.finding("2.02.B").citations if c.doc == "spec")
    assert (cited.page, cited.quote) == (2, "Design pressure: minimum 50 psf.")
    assert fake.count("read") == 1


async def test_a_review_that_goes_on_later_still_knows_the_scanned_spec_page(review, scanned_spec):  # noqa: F811
    from submittal_review.llm import ModelError

    def down(request):
        raise ModelError("provider", "connection lost")

    with pytest.raises(ModelError):
        await review.run(script({}, read=lambda r: {"text": SCANNED}, requirements=down), spec_path=scanned_spec())
    again = script()
    state = await review.run(again, start=False)
    assert again.count("read") == 0 and "2.02.B" in state["findings"]


async def test_a_section_with_too_many_scanned_pages_is_refused(review, scanned_spec, monkeypatch):  # noqa: F811
    monkeypatch.setattr("submittal_review.graph.steps.MOST_SCANNED_PAGES", 1)
    with pytest.raises(CannotReview, match="2 scanned pages"):
        await review.run(script(read=lambda r: {"text": SCANNED}), spec_path=scanned_spec(copies=2))


async def test_a_missing_section_mentions_pages_nobody_could_read(review, scanned_spec):  # noqa: F811
    with pytest.raises(CannotReview, match="no section 09 99 99.*1 of its pages"):
        await review.run(script(), spec_path=scanned_spec(), section="09 99 99")


def test_the_fixture_covers_every_clause():
    assert set(GOOD) | {"2.03.A"} <= set(KINDS)


async def test_a_scan_is_not_mistaken_for_an_empty_page(tmp_path):
    doc = Document.open(write_scan(tmp_path / "s.pdf", "NRC 0.70"))
    assert doc.is_scanned(1)
