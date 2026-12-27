"""Small PDFs made on the spot, so no test needs a file it cannot redistribute."""

from pathlib import Path

import pymupdf


def write_pdf(path: Path, pages: list[str], *, size: float = 10, password: str = "") -> Path:
    """One line of text per line given. Lines are kept exactly."""
    pdf = pymupdf.open()
    for text in pages:
        page = pdf.new_page(width=612, height=792)
        y = 40
        for line in text.split("\n"):
            page.insert_text((50, y), line, fontsize=size)
            y += size * 1.3
    if password:
        pdf.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password)
    else:
        pdf.save(path)
    pdf.close()
    return path


def write_scan(path: Path, text: str) -> Path:
    """A page that is only a picture of text."""
    source = pymupdf.open()
    source.new_page(width=612, height=792).insert_text((50, 80), text, fontsize=14)
    picture = source[0].get_pixmap(dpi=100)
    pdf = pymupdf.open()
    page = pdf.new_page(width=612, height=792)
    page.insert_image(page.rect, pixmap=picture)
    pdf.save(path)
    return path


class Script:
    """Stands in for every model. Give it one function per step; it remembers what it was asked."""

    def __init__(self, **steps):
        self.steps = steps
        self.asked: list = []

    async def complete(self, model, effort, request):
        from submittal_review.llm import Reply, Usage

        self.asked.append(request)
        value = self.steps[request.role](request)
        return Reply(request.schema.model_validate(value), model, Usage(100, 10), 0.01, 0.001)

    def count(self, role: str) -> int:
        return sum(r.role == role for r in self.asked)
