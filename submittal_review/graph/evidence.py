"""Text and quotes from the files of one review."""

import re
from collections import Counter

from submittal_review.documents import Box, Document
from submittal_review.models import Citation
from submittal_review.quotes import find_quote, quote_in_text

WHOLE = 240_000  # characters of submittal that go to a checker in one piece, about 65,000 tokens
WORD = re.compile(r"[a-z]{3,}|\d+(?:\.\d+)?")


class Files:
    """Opened once per run, and read as needed."""

    def __init__(self, paths: dict[str, str | None]):
        self._paths = paths
        self._open: dict[str, Document] = {}

    def __getitem__(self, kind: str) -> Document:
        if kind not in self._open:
            path = self._paths.get(kind)
            if not path:
                raise KeyError(f"this review has no {kind}")
            self._open[kind] = Document.open(path)
        return self._open[kind]


def submittal_pages(doc: Document, transcripts: dict[str, str]) -> dict[int, str]:
    """What each page says. A picture nobody read says so, because an empty page would look like a silent one."""

    def text(n: int) -> str:
        if str(n) in transcripts:
            return transcripts[str(n)]
        return "[This page is a picture and was not read.]" if doc.is_scanned(n) else doc.layout(n)

    return {n: text(n) for n in range(1, doc.page_count + 1)}


def as_text(pages: dict[int, str], wanted: str = "") -> str:
    """All pages with their numbers. When that is too long for one prompt, the pages that best match `wanted`."""
    if sum(map(len, pages.values())) > WHOLE:
        pages = {n: pages[n] for n in sorted(best_pages(pages, wanted))}
    return "\n\n".join(f"===== PAGE {n} =====\n{text}" for n, text in pages.items())


def best_pages(pages: dict[int, str], wanted: str, room: int = WHOLE) -> list[int]:
    """Pages that share the rarest words with `wanted`, best first, until the room is used up. Page 1 always comes."""
    words = {n: set(WORD.findall(text.lower())) for n, text in pages.items()}
    common = Counter(w for page in words.values() for w in page)
    terms = set(WORD.findall(wanted.lower()))
    value = {n: sum(1 / common[w] for w in terms & page) for n, page in words.items()}
    chosen: list[int] = []
    for n in sorted(pages, key=lambda n: (n != 1, -value[n], n)):
        if len(pages[n]) <= room:
            chosen.append(n)
            room -= len(pages[n])
    return chosen


def locate(doc: Document, page: int, quote: str, transcripts: dict[str, str], *, only: bool = False) -> int | None:
    """The page that really carries the quote: the one named, or else, unless `only`, the first that does."""

    def here(n: int) -> bool:
        if str(n) in transcripts:
            return quote_in_text(transcripts[str(n)], quote)
        return bool(find_quote(doc, n, quote))

    order = [page] if only else [page, *(n for n in range(1, doc.page_count + 1) if n != page)]
    return next((n for n in order if 1 <= n <= doc.page_count and here(n)), None)


def boxes(doc: Document, citation: Citation) -> list[Box]:
    """Where to draw the highlight. A scanned page has no word positions, so there is none."""
    return find_quote(doc, citation.page, citation.quote)


def cite_spec(doc: Document, page: int, text: str, transcripts: dict[str, str]) -> Citation | None:
    """The start of the clause as printed. A clause can run over a page end, so it is cut until it is found."""
    words = text.split()
    for length in (40, 25, 15, 8, 5, 3):
        quote = " ".join(words[:length])
        if len(words) >= length // 2 and locate(doc, page, quote, transcripts, only=True):
            return Citation(doc="spec", page=page, quote=quote)
    return None
