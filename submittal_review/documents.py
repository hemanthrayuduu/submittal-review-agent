"""Opening PDFs. The files come from strangers, so size and page caps apply and nothing in them is run."""

import hashlib
from functools import cached_property
from pathlib import Path

import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

Box = tuple[float, float, float, float]  # x0, y0, x1, y1 as fractions of the page, from the top left


class DocumentError(ValueError):
    """The file cannot be used. The message is safe to show to a person."""


class Document:
    def __init__(self, path: Path, pdf: pymupdf.Document):
        self.path = path
        self._pdf = pdf
        self._text: dict[int, str] = {}

    @classmethod
    def open(cls, path: Path | str, *, max_pages: int = 3000, max_mb: float = 200) -> "Document":
        path = Path(path)
        size = path.stat().st_size / 1e6
        if size > max_mb:
            raise DocumentError(f"The file is {size:.0f} MB. The limit is {max_mb:.0f} MB.")
        with path.open("rb") as f:
            if b"%PDF-" not in f.read(1024):
                raise DocumentError("This is not a PDF file.")
        try:
            pdf = pymupdf.open(path, filetype="pdf")
        except Exception as error:
            raise DocumentError("The PDF is damaged and cannot be opened.") from error
        if pdf.needs_pass:
            raise DocumentError("The PDF is locked with a password.")
        if pdf.page_count == 0:
            raise DocumentError("The PDF has no pages.")
        if pdf.page_count > max_pages:
            raise DocumentError(f"The PDF has {pdf.page_count} pages. The limit is {max_pages}.")
        return cls(path, pdf)

    @property
    def page_count(self) -> int:
        return self._pdf.page_count

    @cached_property
    def sha256(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    def page(self, number: int) -> pymupdf.Page:
        if not 1 <= number <= self.page_count:
            raise IndexError(f"page {number} of {self.page_count}")
        return self._pdf[number - 1]

    def text(self, number: int) -> str:
        if number not in self._text:
            self._text[number] = self.page(number).get_text(sort=False)
        return self._text[number]

    def words(self, number: int) -> list[tuple]:
        """(x0, y0, x1, y1, word, block, line, index) in reading order."""
        return self.page(number).get_text("words", sort=False)

    def is_scanned(self, number: int) -> bool:
        """A page with almost no text but with a picture or drawing: its words can only be read by eye."""
        if len(self.text(number).split()) >= 8:
            return False
        page = self.page(number)
        return bool(page.get_images()) or len(page.get_drawings()) > 50

    def png(self, number: int, dpi: int = 110, clip: Box | None = None) -> bytes:
        page = self.page(number)
        area = None
        if clip:
            w, h = page.rect.width, page.rect.height
            area = pymupdf.Rect(clip[0] * w, clip[1] * h, clip[2] * w, clip[3] * h)
        return page.get_pixmap(dpi=dpi, clip=area, alpha=False).tobytes("png")
