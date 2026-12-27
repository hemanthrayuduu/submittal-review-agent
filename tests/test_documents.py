import pytest
from helpers import write_scan

from submittal_review.documents import Document, DocumentError


def test_pages_are_counted_from_one(make_pdf):
    doc = Document.open(make_pdf("a.pdf", "first page text here", "second page text here"))
    assert doc.page_count == 2
    assert "first" in doc.text(1)
    assert "second" in doc.text(2)
    with pytest.raises(IndexError):
        doc.text(0)
    with pytest.raises(IndexError):
        doc.text(3)


def test_a_picture_of_text_is_a_scanned_page_not_an_empty_one(tmp_path):
    doc = Document.open(write_scan(tmp_path / "scan.pdf", "Air infiltration 0.14 cfm/sf"))
    assert doc.text(1).strip() == ""
    assert doc.is_scanned(1)


def test_a_blank_page_is_not_a_scan(make_pdf):
    assert not Document.open(make_pdf("blank.pdf", "")).is_scanned(1)


def test_a_page_can_be_drawn_whole_or_in_part(make_pdf):
    doc = Document.open(make_pdf("a.pdf", "hello"))
    whole, part = doc.png(1), doc.png(1, clip=(0, 0, 0.5, 0.5))
    assert whole.startswith(b"\x89PNG") and part.startswith(b"\x89PNG")
    assert len(part) < len(whole)


@pytest.mark.parametrize("content", [b"", b"hello, not a pdf", b"PK\x03\x04 zip"])
def test_files_that_are_not_pdfs_are_refused(tmp_path, content):
    path = tmp_path / "x.pdf"
    path.write_bytes(content)
    with pytest.raises(DocumentError):
        Document.open(path)


def test_a_locked_pdf_is_refused_with_a_reason(make_pdf):
    with pytest.raises(DocumentError, match="password"):
        Document.open(make_pdf("locked.pdf", "secret", password="x"))


def test_caps(make_pdf):
    path = make_pdf("long.pdf", *["page"] * 5)
    with pytest.raises(DocumentError, match="5 pages"):
        Document.open(path, max_pages=4)
    with pytest.raises(DocumentError, match="MB"):
        Document.open(path, max_mb=0)
