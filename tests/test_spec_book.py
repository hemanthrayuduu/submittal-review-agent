import pytest

from submittal_review.documents import Document
from submittal_review.spec_book import SpecBook, normal_number

CONTENTS = """TABLE OF CONTENTS
08 41 13 ALUMINUM STOREFRONT
08 53 13 VINYL WINDOWS
08 71 00 DOOR HARDWARE
09 91 23 INTERIOR PAINTING
SECTION 08 80 00 GLAZING"""

BEFORE = """City Library
SECTION 08 41 13
ALUMINUM STOREFRONT
PART 1 - GENERAL
1.01 SUMMARY
A. See Section 08 53 13 for vinyl windows.
END OF SECTION 08 41 13"""

WINDOWS_1 = """City Library
SECTION 08 53 13
VINYL WINDOWS
PART 1 - GENERAL
1.01
SUMMARY
A.
Section includes vinyl windows.
1.
Single hung.
2.
Fixed.
B.
Related work: Section 08 80 00.
1.02
WARRANTY
A.
Ten years on glass.
PART 2 - PRODUCTS
2.01
MANUFACTURERS
A.
Basis of design: VPI Quality Windows. Grade
08 53 13 - 1"""

WINDOWS_2 = """City Library
A windows only, as tested.
2.02
PERFORMANCE
A.
Air infiltration, per ASTM E283:
1.
Single hung: 0.09 cfm/sf maximum.
a.
At 1.57 psf.
2.
Fixed: 0.05 cfm/sf maximum.
B. Structural: DP
1.5 times the design pressure, 0.4 percent set.
PART 3 - EXECUTION
3.01
INSTALLATION
A.
Install plumb.
END OF SECTION 08 53 13
08 53 13 - 2"""

AFTER = """City Library
SECTION 08 71 00
DOOR HARDWARE
PART 1 - GENERAL
1.01 SUMMARY
A. Hinges.
08 71 00 - 1"""


@pytest.fixture
def book(make_pdf):
    return SpecBook(Document.open(make_pdf("spec.pdf", CONTENTS, BEFORE, WINDOWS_1, WINDOWS_2, AFTER)))


def test_numbers_are_read_in_every_common_style():
    assert normal_number("085313") == normal_number("08 53 13") == normal_number("08-53-13") == "08 53 13"
    assert normal_number("Section 08 53 13.13") == "08 53 13.13"
    assert normal_number("windows") is None


def test_a_section_starts_at_its_heading_and_not_in_the_contents_list(book):
    section = book.find("085313")
    assert (section.number, section.title) == ("08 53 13", "VINYL WINDOWS")
    assert (section.start, section.end) == (3, 4)


def test_a_section_that_is_only_mentioned_is_not_found(book):
    assert book.find("08 80 00") is None
    assert [s.number for s in book.sections] == ["08 41 13", "08 53 13", "08 71 00"]


def clauses(book):
    return {c.clause: c for c in book.clauses(book.find("08 53 13"))}


def test_clause_paths_and_pages(book):
    found = clauses(book)
    assert list(found) == [
        "1.01.A", "1.01.A.1", "1.01.A.2", "1.01.B", "1.02.A",
        "2.01.A", "2.02.A", "2.02.A.1", "2.02.A.1.a", "2.02.A.2", "2.02.B", "3.01.A",
    ]  # fmt: skip
    assert found["2.02.A.1"].text == "Single hung: 0.09 cfm/sf maximum."
    assert found["2.02.A.1"].page == 4
    assert found["2.02.A.1"].part == 2


def test_context_carries_the_article_and_the_parents(book):
    assert clauses(book)["2.02.A.1.a"].context == (
        "PERFORMANCE > Air infiltration, per ASTM E283: > Single hung: 0.09 cfm/sf maximum."
    )


def test_a_clause_runs_over_the_page_break_without_the_page_header(book):
    assert clauses(book)["2.01.A"].text == "Basis of design: VPI Quality Windows. Grade A windows only, as tested."


def test_a_measurement_at_the_start_of_a_line_is_not_an_article(book):
    assert clauses(book)["2.02.B"].text == "Structural: DP 1.5 times the design pressure, 0.4 percent set."


def test_the_same_article_number_used_twice_keeps_both(make_pdf):
    text = """SECTION 09 51 13 - CEILINGS
PART 1 - GENERAL
1.1 SUMMARY
A. Ceilings.
PART 2 - PRODUCTS
2.1 PANELS
A. Mineral fiber.
2.1 GRID
A. Steel.
2.2 TRIM
A. Aluminum."""
    book = SpecBook(Document.open(make_pdf("s.pdf", text)))
    found = book.clauses(book.find("09 51 13"))
    assert [c.clause for c in found] == ["1.1.A", "2.1.A", "2.1.A", "2.2.A"]
    assert len({c.id for c in found}) == 4


def test_a_section_with_no_printed_numbers_gets_implied_ones(make_pdf):
    text = """22 34 00 WATER HEATERS
PART 1 GENERAL
SUMMARY
This Section includes water heaters.
PART 2 PRODUCTS
MANUFACTURERS
Provide heaters by Lochinvar.
WATER HEATERS
The heater shall carry an ASME HLW stamp for 160 psi.
The burner shall have a turndown of 5 to 1.
END OF SECTION"""
    book = SpecBook(Document.open(make_pdf("s.pdf", text)))
    found = book.clauses(book.find("22 34 00"))
    assert [(c.clause, c.implied) for c in found] == [
        ("1.1.A", True), ("2.1.A", True), ("2.2.A", True), ("2.2.B", True),
    ]  # fmt: skip
    assert found[3].text == "The burner shall have a turndown of 5 to 1."


def test_two_sections_on_one_page(make_pdf):
    text = """SECTION 10 14 00 - SIGNAGE
PART 1 - GENERAL
1.1 SUMMARY
A. Signs.
END OF SECTION
SECTION 10 28 00 - TOILET ACCESSORIES
PART 1 - GENERAL
1.1 SUMMARY
A. Grab bars.
END OF SECTION"""
    book = SpecBook(Document.open(make_pdf("s.pdf", text)))
    assert [c.text for c in book.clauses(book.find("10 14 00"))] == ["Signs."]
    assert [c.text for c in book.clauses(book.find("10 28 00"))] == ["Grab bars."]


def test_a_printed_list_inside_an_unnumbered_section_keeps_its_numbers(make_pdf):
    text = """22 34 00 WATER HEATERS
PART 2 PRODUCTS
WARRANTY
Warranty Period, from completion:
1.
Storage tanks: 5 years.
2.
Circulators: 1 year.
The warranty is in addition to other rights."""
    book = SpecBook(Document.open(make_pdf("s.pdf", "22 34 00 WATER HEATERS\nPART 1 GENERAL\n" + text[23:])))
    found = book.clauses(book.find("22 34 00"))
    assert [c.clause for c in found] == ["2.1.A", "2.1.A.1", "2.1.A.2", "2.1.B"]
    assert found[1].text == "Storage tanks: 5 years."
