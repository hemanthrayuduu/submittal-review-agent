"""Is this quote really on this page, and where?

A finding is only as good as its proof, so this is strict about what counts: letters and digits must match one for one,
and so must the signs that change a value: a minus, a fraction stroke, the dash of a range, a point, a limit sign.
It is relaxed only about things that differ between a PDF and a retyped line: spaces, line breaks, hyphens at a line
end, quote marks, the kind of dash and the comma in 1,500.
"""

import re
import unicodedata

from submittal_review.documents import Box, Document

SHORTEST = 4  # letters and digits. Anything shorter turns up by chance.
MINUS = r"(?<![^\s(])-(?=\.?\d)"  # at the start of a word, in plain text. Elsewhere it is a hyphen or a range
_SAME = str.maketrans({"\u2212": "-", "\u2013": "-", "\u2044": "/", "\u00d7": "x"})
_PIECE = re.compile(
    rf"(?P<comma>(?<=\d),(?=\d{{3}}(?!\d)))|(?P<zero>(?<![\w.])\.(?=\d))"
    rf"|(?P<kept>[^\W_]|[%<>=\u2264\u2265\u00b0\u00b1]|(?<=\d)\.(?=\d)|{MINUS})|(?P<other>.)",
    re.S,
)
_PART_OF_A_VALUE = set(".-/<>=\u2264\u2265\u00b1")


def plain(text: str) -> str:
    """The same text with one way to write each sign: 3\u00bd is 3 1/2 and every minus is a hyphen."""
    text = re.sub(r"(?<=\d)(?=[\u00bc-\u00be\u2150-\u215e])", " ", text)
    return unicodedata.normalize("NFKC", text).lower().translate(_SAME)


def _key(text: str) -> tuple[str, list[int]]:
    """What has to match, and where in `text` each sign of it stands. `text` must be plain already."""
    key, places = "", []
    between, began = "", 0  # what was dropped since the last sign that was kept, and where that starts
    for m in _PIECE.finditer(text):
        if m["comma"]:
            continue
        if m["other"]:
            began = began if between else m.start()
            between += m[0]
            continue
        new = "0." if m["zero"] else m[0]
        if between and key[-1:].isdigit() and new[0].isdigit():  # 1/2 is not 12, and 6-8 is not 68
            key += "/" if "/" in between else "-"
            space = re.search(r"\s", between)  # a gap with a space in it belongs to neither word
            places.append(began + (space.start() if space else 0))
        key += new
        places += [m.start()] * len(new)
        between = ""
    return key, places


def find_quote(doc: Document, page: int, quote: str) -> list[Box]:
    """One box per line of the quote, as fractions of the page. Empty when the quote is not there."""
    if not 1 <= page <= doc.page_count:
        return []
    pieces = _pieces(quote)
    if not pieces:
        return []
    # A table can be stored by column and read by row, so both orders count.
    for words in (doc.words(page), [w for row in doc.rows(page) for w in row]):
        if found := _find(pieces, [w[4] for w in words]):
            return _boxes(doc, page, [words[i] for i in found])
    return []


def quote_in_text(text: str, quote: str) -> bool:
    """The same test against plain text, for pages that were read from a picture."""
    pieces = _pieces(quote)
    return bool(pieces and _find(pieces, text.split()))


def _pieces(quote: str) -> list[str]:
    pieces = [key for part in re.split(r"\.{3,}|\u2026", quote) if (key := _key(plain(part))[0])]
    return pieces if sum(map(len, pieces)) >= SHORTEST else []


def _find(pieces: list[str], words: list[str]) -> list[int]:
    """Which words the pieces cover, in order. Empty unless every piece is there."""
    text, word_at = "", []
    for i, word in enumerate(map(plain, words)):
        text += word + " "
        word_at += [i] * len(word) + [-1]
    key, places = _key(text)
    owner = [word_at[p] for p in places]  # the word each sign came from. -1 for a gap between two words
    found: list[int] = []
    start = 0
    for piece in pieces:
        at = _whole_match(key, owner, piece, start)
        if at < 0:
            return []
        start = at + len(piece)
        found += sorted(set(owner[at:start]) - {-1})
    return found


def _whole_match(text: str, owner: list[int], key: str, start: int) -> int:
    """Like str.find, but 500 is not found inside 1500, nor 0.7 inside 0.75, nor 40 inside -40.

    Neighboring words may touch.
    """

    def cuts(edge: int, outside: int, inside: str) -> bool:
        """Is a value cut in two between these two places?"""
        if not 0 <= outside < len(text) or owner[edge] != owner[outside]:
            return False
        return inside.isdigit() and (text[outside].isdigit() or text[outside] in _PART_OF_A_VALUE)

    at = text.find(key, start)
    while at >= 0:
        last = at + len(key) - 1
        if not cuts(at, at - 1, key[0]) and not cuts(last, last + 1, key[-1]):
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
