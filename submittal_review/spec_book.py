"""Turns a project manual into sections and numbered clauses.

Clause numbers matter: a finding filed under the wrong one is a wrong finding. So they are read here, from the printed
text, and no model is ever asked for one.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

from submittal_review.documents import Document

NUMBER = re.compile(r"(?<!\d)(\d{2})[ \-_]?(\d{2})[ \-_]?(\d{2})(?:\.(\d{2}))?(?!\d)")
HEADING = re.compile(
    r"^(?:SECTION|SEC\.)?\s*(\d{2}[ \-_]?\d{2}[ \-_]?\d{2}(?:\.\d{2})?)\s*(?:[-\u2013\u2014:]\s*)?([A-Z(].*)?$", re.I
)
PART = re.compile(r"^PART\s+(\d|I{1,3})\b\s*[-\u2013\u2014:.]*\s*(.*)$", re.I)
END = re.compile(r"^END\s+OF\s+(?:SECTION|DOCUMENT)\b", re.I)
ARTICLE = re.compile(r"^(\d)\.(\d{1,2})\.?(?![\d.])\s*(.*)$")
LEVELS = [
    ("A.", re.compile(r"^([A-Z])\.(?=\s|$)\s*(.*)$")),
    ("1.", re.compile(r"^(\d{1,2})\.(?=\s|$)\s*(.*)$")),
    ("a.", re.compile(r"^([a-z])\.(?=\s|$)\s*(.*)$")),
    ("1)", re.compile(r"^\(?(\d{1,2})\)(?=\s|$)\s*(.*)$")),
    ("a)", re.compile(r"^\(?([a-z])\)(?=\s|$)\s*(.*)$")),
]


def normal_number(text: str) -> str | None:
    """`085313`, `08-53-13` and `Section 08 53 13` all become `08 53 13`."""
    match = NUMBER.search(text)
    if not match:
        return None
    a, b, c, d = match.groups()
    return f"{a} {b} {c}" + (f".{d}" if d else "")


@dataclass(frozen=True)
class Section:
    number: str
    title: str
    start: int  # first PDF page, from 1
    end: int
    first_line: int = 0  # where the section begins on its first page


@dataclass
class Clause:
    id: str  # unique in the section. The same as `clause` unless the book uses a number twice
    clause: str
    text: str
    page: int
    part: int
    context: str = ""
    implied: bool = False  # the book prints no numbers here, so these were counted off in order


@dataclass
class _Open:
    """A clause while its lines are still coming in."""

    path: list[str]
    lines: list[str]
    page: int
    parents: list["_Open"] = field(default_factory=list)

    @property
    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self.lines)).strip()


class SpecBook:
    def __init__(self, doc: Document, transcripts: dict[str, str] | None = None):
        """`transcripts` is the text of pages that are only pictures, by page number."""
        self.doc, self._transcripts = doc, transcripts or {}
        self._lines: dict[int, list[str]] = {}
        self.sections = self._find_sections()

    def find(self, number: str) -> Section | None:
        wanted = normal_number(number)
        exact = [s for s in self.sections if s.number == wanted]
        # The longest run wins: a book sometimes repeats a heading on a cover sheet.
        return max(exact, key=lambda s: s.end - s.start, default=None)

    def text(self, section: Section) -> str:
        return "\n".join(line for _, line in self._section_lines(section))

    # --- sections -----------------------------------------------------------------------------------------------

    def _page_lines(self, page: int) -> list[str]:
        if page not in self._lines:
            text = self._transcripts.get(str(page)) or self.doc.text(page)
            raw = (re.sub(r"\s+", " ", line).strip() for line in text.split("\n"))
            self._lines[page] = [line for line in raw if line]
        return self._lines[page]

    def _find_sections(self) -> list[Section]:
        starts: list[tuple[int, int, str, str]] = []  # page, line, number, title
        for page in range(1, self.doc.page_count + 1):
            lines = self._page_lines(page)
            for i, line in enumerate(lines):
                if not (part := PART.match(line)) or part[1].upper() not in ("1", "I"):
                    continue
                if heading := self._heading_above(page, i):
                    starts.append((*heading[:2], heading[2], heading[3]))
        sections = []
        for n, (page, line, number, title) in enumerate(starts):
            limit = starts[n + 1][0] if n + 1 < len(starts) else self.doc.page_count + 1
            shares_page = n + 1 < len(starts) and starts[n + 1][1] > 0 and self._ends_on(limit, starts[n + 1][1])
            last = limit if shares_page else max(page, limit - 1)
            sections.append(Section(number, title, page, self._real_end(page, line, last), line))
        return sections

    def _heading_above(self, page: int, part_line: int) -> tuple[int, int, str, str] | None:
        """The section heading that belongs to a `PART 1` line: just above it, or at the foot of the page before."""
        above = [(page, i) for i in range(part_line)]
        if part_line < 3 and page > 1:
            before = self._page_lines(page - 1)
            if len(before) < 25:  # a title page of its own
                above = [(page - 1, i) for i in range(len(before))] + above
        best = None
        for p, i in reversed(above[-40:]):
            line = self._page_lines(p)[i]
            if END.match(line):
                break
            match = HEADING.match(line)
            if not match or re.search(r"[-\u2013/]\s*\d{1,3}$", line):  # the second is a page label: 08 53 13 - 2
                continue
            title = (match[2] or "").strip(" -\u2013\u2014") or self._title_below(p, i)
            said_section = line.upper().startswith("SEC")
            if best is None or said_section or title and not best[3]:
                best = (p, i, normal_number(match[1]), title)
            if said_section:
                break
        return best

    def _title_below(self, page: int, line: int) -> str:
        for text in self._page_lines(page)[line + 1 : line + 6]:
            if PART.match(text):
                break
            if re.fullmatch(r"[A-Z][A-Z0-9 ,/&()'\-\u2013]{3,}", text) and not NUMBER.search(text):
                return text
        return ""

    def _ends_on(self, page: int, before: int) -> bool:
        return any(END.match(line) for line in self._page_lines(page)[:before])

    def _real_end(self, start: int, first_line: int, last: int) -> int:
        for page in range(start, last + 1):
            lines = self._page_lines(page)[first_line if page == start else 0 :]
            if any(END.match(line) for line in lines):
                return page
        return last

    # --- clauses ------------------------------------------------------------------------------------------------

    def _section_lines(self, section: Section) -> list[tuple[int, str]]:
        pages = range(section.start, section.end + 1)
        furniture = self._page_furniture(section)
        lines = []
        for page in pages:
            for i, line in enumerate(self._page_lines(page)):
                if page == section.start and i < section.first_line:
                    continue
                if END.match(line):
                    return lines
                if _shape(line) not in furniture:
                    lines.append((page, line))
        return lines

    def _page_furniture(self, section: Section) -> set[str]:
        """Headers and footers: lines near an edge that come back, apart from their numbers, on most pages."""
        pages = list(range(section.start, section.end + 1))
        if len(pages) < 3:  # too few to judge, so look at the neighbours too
            pages = list(range(max(1, section.start - 2), min(self.doc.page_count, section.end + 2) + 1))
        seen: Counter[str] = Counter()
        for page in pages:
            lines = self._page_lines(page)
            edge = lines[:16] + lines[-8:] if len(lines) > 24 else lines
            seen.update({_shape(line) for line in edge if not _is_numbering(line)})
        need = max(2, round(len(pages) * 0.6))
        return {shape for shape, count in seen.items() if count >= need}

    def clauses(self, section: Section) -> list[Clause]:
        lines = self._section_lines(section)
        numbered = _walk(lines)
        if any(c.part == 2 for c in numbered):
            return numbered
        return _walk_unnumbered(lines) or numbered


def _shape(line: str) -> str:
    return re.sub(r"\d+", "#", line).upper()


def _is_numbering(line: str) -> bool:
    return bool(PART.match(line) or ARTICLE.match(line) or any(p.match(line) for _, p in LEVELS))


def _order(value: str) -> int:
    return int(value) if value.isdigit() else ord(value.lower()) - ord("a") + 1


def _walk(lines: list[tuple[int, str]]) -> list[Clause]:
    part, article, title = 0, 0, _Open([], [], 0)
    stack: list[tuple[str, int, _Open]] = []  # kind of numbering, its count, the clause
    done: list[tuple[int, _Open]] = []
    waiting_for_title = False

    def start(kind: str, value: str, rest: str, page: int) -> None:
        above = stack[-1][2] if stack else title
        clause = _Open([*above.path, value], [rest] if rest else [], page, [*above.parents, above])
        stack.append((kind, _order(value), clause))
        done.append((part, clause))

    for page, line in lines:
        if match := PART.match(line):
            part = {"I": 1, "II": 2, "III": 3}.get(match[1].upper()) or int(match[1])
            article, stack, title, waiting_for_title = 0, [], _Open([], [], page), False
            continue
        if part == 0:
            continue
        match = ARTICLE.match(line)
        if match and int(match[1]) == part and article <= int(match[2]) <= article + 3 and _is_title(match[3]):
            if int(match[2]) or article:
                article, stack = int(match[2]), []
                title = _Open([f"{match[1]}.{match[2]}"], [match[3]] if match[3] else [], page)
                waiting_for_title = not match[3]
                continue
        if article == 0:
            continue
        if waiting_for_title:
            title.lines.append(line)
            waiting_for_title = False
            continue
        for kind, pattern in LEVELS:
            match = pattern.match(line)
            if not match:
                continue
            count = _order(match[1])
            at = next((i for i, (k, _, _) in enumerate(stack) if k == kind), None)
            if at is not None and stack[at][1] < count <= stack[at][1] + 2:
                del stack[at:]
                start(kind, match[1], match[2], page)
                break
            if at is None and count == 1 and (stack or kind in ("A.", "1.")):
                start(kind, match[1], match[2], page)
                break
        else:
            if stack:
                stack[-1][2].lines.append(line)
            elif title.lines and title.lines[-1].isupper() and line.isupper():
                title.lines.append(line)  # a title over two lines
            else:  # an article that goes straight to text, with no paragraph letter
                clause = _Open(title.path, [line], page, [title])
                stack.append(("", 0, clause))
                done.append((part, clause))
    return _finish(done, implied=False)


def _is_title(rest: str) -> bool:
    """`2.02 PERFORMANCE` and a bare `2.02` start an article. `1.5 times the design pressure` does not."""
    return not rest or bool(re.match(r"[A-Z][A-Za-z]", rest))


def _walk_unnumbered(lines: list[tuple[int, str]]) -> list[Clause]:
    """Some offices print headings and paragraphs with no numbers. Count them off in order instead.

    Lists inside a paragraph are often still numbered, and those keep their printed numbers.
    """
    part, article, letter = 0, 0, 0
    title: _Open | None = None
    done: list[tuple[int, _Open]] = []
    current: _Open | None = None
    inside: list[tuple[str, _Open]] = []
    for page, line in lines:
        if match := PART.match(line):
            part = {"I": 1, "II": 2, "III": 3}.get(match[1].upper()) or int(match[1])
            article, title, current, inside = 0, None, None, []
            continue
        if part and re.fullmatch(r"[A-Z][A-Z0-9 ,/&()'\-\u2013]{3,}", line):
            article, letter, current, inside = article + 1, 0, None, []
            title = _Open([f"{part}.{article}"], [line], page)
            continue
        if not title:
            continue
        item = next(((kind, m) for kind, p in LEVELS if (m := p.match(line))), None)
        if item and current:
            kind, match = item
            at = next((i for i, (k, _) in enumerate(inside) if k == kind), len(inside))
            del inside[at:]
            above = inside[-1][1] if inside else current
            clause = _Open([*above.path, match[1]], [match[2]] if match[2] else [], page, [*above.parents, above])
            inside.append((kind, clause))
            done.append((part, clause))
            continue
        latest = inside[-1][1] if inside else current
        if latest is None or latest.text.endswith((".", ";", ":")):
            name = chr(ord("A") + letter % 26) * (letter // 26 + 1)
            letter, inside = letter + 1, []
            latest = current = _Open([*title.path, name], [], page, [title])
            done.append((part, current))
        latest.lines.append(line)
    return _finish(done, implied=True)


def _finish(done: list[tuple[int, _Open]], *, implied: bool) -> list[Clause]:
    used: Counter[str] = Counter()
    clauses = []
    for part, item in done:
        if not item.text:
            continue
        path = ".".join(item.path)
        used[path] += 1
        clauses.append(
            Clause(
                id=path if used[path] == 1 else f"{path}#{used[path]}",
                clause=path,
                text=item.text,
                page=item.page,
                part=part,
                context=" > ".join(p.text for p in item.parents if p.text),
                implied=implied,
            )
        )
    return clauses
