"""Is this quote really on this page, and where?

A finding is only as good as its proof, so this is strict about what counts: letters and digits must match one for one.
It is relaxed only about things that differ between a PDF and a retyped line: spaces, line breaks, hyphens at a line
end, quote marks and dashes.
"""

import re
import unicodedata

from submittal_review.documents import Box, Document

SHORTEST = 4  # letters and digits. Anything shorter turns up by chance.


def _key(text: str) -> str:
    """Letters, digits and the few signs that change a value. A dot counts only inside a number."""
    text = unicodedata.normalize("NFKC", text).lower().replace("\u2212", "-")
    text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)
    return "".join(c for c in text if c.isalnum() or c in ".%<>=\u2264\u2265\u00b0\u00b1")


def find_quote(doc: Document, page: int, quote: str) -> list[Box]:
    """One box per line of the quote, as fractions of the page. Empty when the quote is not there."""
    if not 1 <= page <= doc.page_count:
        return []
    pieces = _pieces(quote)
    if not pieces:
        return []
    # A table can be stored by column and read by row, so both orders count.
    for words in (doc.words(page), [w for row in doc.rows(page) for w in row]):
        if found := _find(pieces, [_key(w[4]) for w in words]):
            return _boxes(doc, page, [words[i] for i in found])
    return []


def quote_in_text(text: str, quote: str) -> bool:
    """The same test against plain text, for pages that were read from a picture."""
    pieces = _pieces(quote)
    return bool(pieces and _find(pieces, [_key(w) for w in text.split()]))


def _pieces(quote: str) -> list[str]:
    pieces = [key for part in re.split(r"\.{3,}|\u2026", quote) if (key := _key(part))]
    return pieces if sum(map(len, pieces)) >= SHORTEST else []


def _find(pieces: list[str], words: list[str]) -> list[int]:
    """Which words the pieces cover, in order. Empty unless every piece is there."""
    joined = "".join(words)
    owner = [i for i, word in enumerate(words) for _ in word]  # the word each letter came from
    found: list[int] = []
    start = 0
    for piece in pieces:
        at = _whole_match(joined, owner, piece, start)
        if at < 0:
            return []
        start = at + len(piece)
        found += sorted(set(owner[at:start]))
    return found


def _whole_match(text: str, owner: list[int], key: str, start: int) -> int:
    """Like str.find, but 500 is not found inside 1500, nor 0.7 inside 0.75. Neighboring words may touch."""
    at = text.find(key, start)
    while at >= 0:
        end = at + len(key)
        cut_before = at > 0 and owner[at - 1] == owner[at] and text[at - 1].isdigit() and key[0].isdigit()
        cut_after = end < len(text) and owner[end] == owner[end - 1] and text[end].isdigit() and key[-1].isdigit()
        if not (cut_before or cut_after):
            return at
        at = text.find(key, at + 1)
    return -1


def _boxes(doc: Document, page: int, words: list[tuple]) -> list[Box]:
    rect = doc.page(page).rect
    lines: dict[tuple[int, int], list[tuple]] = {}
    for w in words:
        lines.setdefault((w[5], w[6]), []).append(w)
    return [
        (
            max(0.0, min(w[0] for w in line) / rect.width),
            max(0.0, min(w[1] for w in line) / rect.height),
            min(1.0, max(w[2] for w in line) / rect.width),
            min(1.0, max(w[3] for w in line) / rect.height),
        )
        for line in lines.values()
    ]
