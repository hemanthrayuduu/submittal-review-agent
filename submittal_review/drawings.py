"""Finds the few places in a drawing set that talk about the submitted product.

A sheet is far too large to read whole, so code picks the crops from the text layer and a model only reads those.
Sheets with no text layer are skipped: there is nothing to search in them.
"""

import re
from collections import Counter
from dataclasses import dataclass

from submittal_review.documents import Box, Document

WINDOW, STEP = 0.4, 0.2  # share of the sheet in one crop, and how far to slide it
COMMON = set("and for the with type types section product products system systems equipment work general note notes "
             "miscellaneous interior exterior standard series unit units".split())  # fmt: skip


@dataclass(frozen=True)
class Region:
    page: int
    clip: Box
    why: str  # the words that made it worth reading


def terms(*texts: str) -> set[str]:
    """The telling words of a product name or section title, without plural endings."""
    words = re.findall(r"[a-z]{3,}", " ".join(texts).lower())
    return {_stem(w) for w in words} - COMMON


def _stem(word: str) -> str:
    return re.sub(r"(?<=[a-z]{3})(es|s)$", "", word)


def pick_regions(doc: Document, wanted: set[str], limit: int = 3) -> list[Region]:
    """The best crop of each sheet, best sheets first. Rare words count more, and so does a schedule."""
    sheets: dict[int, list[tuple[float, float, str]]] = {}
    for n in range(1, doc.page_count + 1):
        rect = doc.page(n).rect
        hits = []
        for x0, y0, x1, y1, word, *_ in doc.words(n):
            key = _stem(re.sub(r"[^a-z]", "", word.lower()))
            if key in wanted or key == "schedule":
                hits.append(((x0 + x1) / 2 / rect.width, (y0 + y1) / 2 / rect.height, key))
        if any(key != "schedule" for _, _, key in hits):
            sheets[n] = hits
    spread = Counter(key for hits in sheets.values() for key in {k for _, _, k in hits})
    found = []
    for n, hits in sheets.items():
        score, clip, why = max(_window(hits, spread, x, y) for x in _steps() for y in _steps())
        if why:
            found.append((score, -n, Region(n, clip, ", ".join(why))))
    return [region for _, _, region in sorted(found, key=lambda f: f[:2], reverse=True)[:limit]]


def _steps() -> list[float]:
    return [round(i * STEP, 2) for i in range(round((1 - WINDOW) / STEP) + 1)]


def _window(hits, spread: Counter, x: float, y: float) -> tuple[float, Box, tuple[str, ...]]:
    inside = Counter(key for hx, hy, key in hits if x <= hx <= x + WINDOW and y <= hy <= y + WINDOW)
    words = tuple(sorted(k for k in inside if k != "schedule"))
    if not words:
        return 0.0, (0, 0, 0, 0), ()
    # A word on one sheet says more than a word on all of them. Repeats help a little: tables repeat.
    score = sum((1 + min(inside[k], 5) / 5) / spread[k] ** 0.5 for k in words)
    if inside["schedule"]:
        score *= 2
    return score, (x, y, min(1.0, x + WINDOW), min(1.0, y + WINDOW)), words
