"""Opening PDFs. The files come from strangers, so size and page caps apply and nothing in them is run."""

import hashlib
from functools import cached_property
from pathlib import Path

import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)

PLAIN = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES  # "fl" as two letters, not one joined sign

STAMP = 60  # words. More than this on a scanned page is its text, read by whoever scanned it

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
            self._text[number] = self.page(number).get_text(sort=False, flags=PLAIN)
        return self._text[number]

    def words(self, number: int) -> list[tuple]:
        """(x0, y0, x1, y1, word, block, line, index) in the order the file stores them."""
        return self.page(number).get_text("words", sort=False, flags=PLAIN)

    def rows(self, number: int) -> list[list[tuple]]:
        """The same words by where they sit on the page: rows from the top, each from left to right.

        Tables are often stored column by column. This puts a value back beside its label.
        """
        rows: list[list[tuple]] = []
        for word in sorted(self.words(number), key=lambda w: ((w[1] + w[3]) / 2, w[0])):
            middle = (word[1] + word[3]) / 2
            if rows and rows[-1][0][1] <= middle <= rows[-1][0][3]:
                rows[-1].append(word)
            else:
                rows.append([word])
        return [sorted(row, key=lambda w: w[0]) for row in rows]

    def layout(self, number: int) -> str:
        """Page text as it looks, one row per line, with wide gaps kept so columns stay apart."""
        lines = []
        for row in self.rows(number):
            line, edge = "", None
            for word in row:
                gap = 0 if edge is None else word[0] - edge
                line += ("   " if gap > 12 else " " if edge is not None else "") + word[4]
                edge = word[2]
            lines.append(line)
        return "\n".join(lines)

    def is_scanned(self, number: int) -> bool:
        """A page whose words can only be read by eye: hardly any text, but a picture or a drawing.

        A stamp or a header printed over a scan does not make it readable, so a picture that fills the page counts
        even with a line or two of text on it.
        """
        words = len(self.text(number).split())
        if words >= STAMP:
            return False
        page = self.page(number)
        if words < 8:
            return bool(page.get_images()) or len(page.get_drawings()) > 50
        shown = [pymupdf.Rect(i["bbox"]) & page.rect for i in page.get_image_info()]
        return any(abs(area) >= 0.6 * abs(page.rect) for area in shown)

    def png(self, number: int, dpi: int = 110, clip: Box | None = None) -> bytes:
        page = self.page(number)
        area = None
        if clip:
            w, h = page.rect.width, page.rect.height
            area = pymupdf.Rect(clip[0] * w, clip[1] * h, clip[2] * w, clip[3] * h)
        return page.get_pixmap(dpi=dpi, clip=area, alpha=False).tobytes("png")
