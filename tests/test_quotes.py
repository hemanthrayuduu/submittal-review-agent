import pymupdf
import pytest

from submittal_review.documents import Document
from submittal_review.quotes import find_quote, quote_in_text


def open_doc(make_pdf, *pages):
    return Document.open(make_pdf("q.pdf", *pages))


def test_a_quote_on_one_line(make_pdf):
    doc = open_doc(make_pdf, "Performance class: R-PG35\nAir infiltration: 0.14 cfm/sf")
    (box,) = find_quote(doc, 1, "Air infiltration: 0.14 cfm/sf")
    assert 0 < box[0] < box[2] < 1 and 0 < box[1] < box[3] < 1


def test_a_quote_over_a_line_break_gives_one_box_per_line(make_pdf):
    doc = open_doc(make_pdf, "The unit shall be rated for\ncontinuous outdoor use at all times.")
    assert len(find_quote(doc, 1, "rated for continuous outdoor use")) == 2


def test_a_word_split_by_a_hyphen(make_pdf):
    doc = open_doc(make_pdf, "Provide vapor-perme-\nable membrane at walls.")
    assert find_quote(doc, 1, "vapor-permeable membrane")


def test_curly_quotes_dashes_and_odd_spaces(make_pdf):
    doc = open_doc(make_pdf, "Manufacturer's 10 - year  warranty")
    assert find_quote(doc, 1, "Manufacturer\u2019s 10 \u2013 year warranty")


def test_the_wrong_page_and_made_up_text_are_not_found(make_pdf):
    doc = open_doc(make_pdf, "NRC 0.70", "NRC 0.55")
    assert find_quote(doc, 2, "NRC 0.70") == []
    assert find_quote(doc, 1, "NRC 0.75") == []
    assert find_quote(doc, 9, "NRC 0.70") == []


def test_numbers_are_never_matched_loosely(make_pdf):
    doc = open_doc(make_pdf, "Maximum air infiltration of 0.14 cfm per square foot of frame area under test")
    assert find_quote(doc, 1, "Maximum air infiltration of 0.19 cfm per square foot of frame area under test") == []


def test_a_number_is_not_found_inside_a_longer_number(make_pdf):
    doc = open_doc(make_pdf, "Capacity 1500 lb")
    assert find_quote(doc, 1, "500 lb") == []


def test_words_dropped_from_the_middle_with_an_ellipsis(make_pdf):
    doc = open_doc(make_pdf, "Frame: extruded aluminum, alloy 6063-T5, minimum thickness 0.062 inch")
    assert find_quote(doc, 1, "Frame: extruded aluminum ... minimum thickness 0.062 inch")


def test_very_short_quotes_prove_nothing(make_pdf):
    doc = open_doc(make_pdf, "a b c yes")
    assert find_quote(doc, 1, "yes") == []
    assert find_quote(doc, 1, "") == []


def test_numbers_in_neighboring_table_cells(make_pdf):
    doc = open_doc(make_pdf, "704  12  24 x 24  0.55  33  0.80")
    assert find_quote(doc, 1, "24 x 24 0.55")
    assert find_quote(doc, 1, "33 0.80")


def test_a_table_stored_by_column_can_be_quoted_by_row(tmp_path):
    pdf = pymupdf.open()
    page = pdf.new_page()
    for y, label in ((100, "Air infiltration"), (120, "Water resistance")):
        page.insert_text((50, y), label)
    for y, value in ((100, "0.14 cfm/sf"), (120, "5.43 psf")):
        page.insert_text((300, y), value)
    pdf.save(tmp_path / "t.pdf")
    doc = Document.open(tmp_path / "t.pdf")
    assert find_quote(doc, 1, "Air infiltration 0.14 cfm/sf")
    assert find_quote(doc, 1, "Air infiltration 5.43 psf") == []
    assert doc.layout(1).split("\n")[0] == "Air infiltration   0.14 cfm/sf"


def test_quotes_from_a_page_read_by_eye():
    assert quote_in_text("Air leakage: 0.14 cfm/sf\nat 1.57 psf", "air leakage 0.14 cfm/sf at 1.57 psf")
    assert not quote_in_text("Air leakage: 0.14 cfm/sf", "0.4 cfm/sf")


@pytest.mark.parametrize(
    ("printed", "claimed"),
    [
        ("Rated down to -40 F outdoors", "Rated down to 40 F outdoors"),
        ("Rated down to 40 F outdoors", "Rated down to -40 F outdoors"),
        ("Glass thickness 1/2 inch", "Glass thickness 12 inch"),
        ("Glass thickness 12 inch", "Glass thickness 1/2 inch"),
        ("Glass thickness 1-1/2 inch", "Glass thickness 11/2 inch"),
        ("Glass thickness 1 1/2 inch", "Glass thickness 11/2 inch"),
        ("Joint width 6-8 mm", "Joint width 68 mm"),
        ("Joint width 6 to 8 mm, 10 20 mm", "10 20 mm, 1020 mm"),
        ("Joint sizes 10 20 mm", "Joint sizes 1020 mm"),
        ("Height 2' 6\" clear", 'Height 26" clear'),
        ("Leakage of .5 gpm at most", "Leakage of 5 gpm at most"),
    ],
)
def test_a_sign_that_changes_the_value_has_to_match(make_pdf, printed, claimed):
    doc = open_doc(make_pdf, printed)
    assert find_quote(doc, 1, printed)
    assert find_quote(doc, 1, claimed) == [] and not quote_in_text(printed, claimed)


@pytest.mark.parametrize(
    ("printed", "claimed"),
    [
        ("Joint width 6-8 mm", "8 mm"),
        ("Glass thickness 1/2 inch", "2 inch"),
        ("Rated down to -40 F outdoors", "40 F outdoors"),
        ("Leakage 0.75 gpm", "75 gpm"),
        ("Emissions <50 ppm", "50 ppm"),
    ],
)
def test_a_quote_may_not_begin_in_the_middle_of_a_value(make_pdf, printed, claimed):
    assert find_quote(open_doc(make_pdf, printed), 1, claimed) == []


@pytest.mark.parametrize(
    ("printed", "claimed"),
    [
        ("Capacity 1,500 lb", "Capacity 1500 lb"),
        ("Capacity 1500 lb", "Capacity 1,500 lb"),
        ("Joint width 6-8 mm", "Joint width 6 \u2013 8 mm"),
        ("Panel 24 x 48 inches", "Panel 24 \u00d7 48 inches"),
        ("Leakage .5 gpm", "Leakage 0.5 gpm"),
        ("Glass 3 1/2 inch", "Glass 3\u00bd inch"),
        ("Rated down to -40 F", "Rated down to \u221240 F"),
        ("Rail height 2'-6\"", "Rail height 2' 6\""),
        ("Alloy 6063-T5 frame", "Alloy 6063 T5 frame"),
        ("Tested to ASTM E 84-20", "Tested to ASTM E84-20"),
        ("Overlay Form 1 and 2. 2. Pattern E", "Overlay Form 1 and 2."),
        ('Tegular 12 704 24 x 5/8" 0.55 33', 'Tegular 12   704   24 x 5/8"'),
        ("Sheet 60170 (2026) Commercial", "(2026) Commercial"),
    ],
)
def test_the_same_value_written_another_way_is_found(make_pdf, printed, claimed):
    assert find_quote(open_doc(make_pdf, printed), 1, claimed) and quote_in_text(printed, claimed)


def test_a_true_minus_sign_is_a_minus():  # plain text, because the font of the test files does not have the sign
    assert quote_in_text("Rated down to \u221240 F outdoors", "down to -40 F outdoors")
    assert not quote_in_text("Rated down to \u221240 F outdoors", "down to 40 F outdoors")
