"""The draft letter. Written by code from what the person approved, so it cannot say anything they did not."""

import html
import io
import re

import pymupdf

from submittal_review.models import Finding, Outcome, Status

OPENING = {
    Outcome.APPROVED: "We reviewed this submittal against the project specification and take no exception to it.",
    Outcome.APPROVED_AS_NOTED: "We reviewed this submittal against the project specification. It is approved with the "
                               "notes below.",
    Outcome.REVISE_AND_RESUBMIT: "We reviewed this submittal against the project specification. Please revise it and "
                                 "send it again with the items below.",
    Outcome.REJECTED: "We reviewed this submittal against the project specification. It is rejected because it does "
                      "not meet the requirements below.",
}  # fmt: skip
NAMES = {
    Outcome.APPROVED: "Approved", Outcome.APPROVED_AS_NOTED: "Approved as noted",
    Outcome.REVISE_AND_RESUBMIT: "Revise and resubmit", Outcome.REJECTED: "Rejected",
}  # fmt: skip
SECTIONS = (
    (Status.NOT_MET, "Requirements not met"),
    (Status.CANNOT_VERIFY, "Information needed"),
    (Status.MET_WITH_NOTE, "Notes"),
)


def draft_letter(*, project: str, section: str, product: str, outcome: Outcome, reviewer: str, date: str,
                 findings: list[Finding]) -> str:  # fmt: skip
    """`findings` are the ones left after the person's review. Dismissed ones must already be gone."""
    lines = [
        "# Submittal review", "",
        f"**Project:** {_line(project)}  ", f"**Spec section:** {_line(section)}  ",
        f"**Submitted product:** {_line(product)}  ", f"**Date:** {_line(date)}  ",
        f"**Outcome:** {NAMES[outcome]}", "", OPENING[outcome], "",
    ]  # fmt: skip
    for status, heading in SECTIONS:
        chosen = [f for f in findings if f.status is status]
        if status is Status.CANNOT_VERIFY:
            chosen = [f for f in chosen if f.critical]  # small gaps are for the reviewer, not for the contractor
        if chosen:
            lines += [f"## {heading}", "", *(_item(f) for f in chosen), ""]
    lines += ["This review covers conformance with the contract documents only. The contractor remains responsible for "
              "dimensions, quantities and coordination with other trades.", "",
              "An AI tool drafted the findings in this review. The person named below made the decision.", "",
              f"Reviewed by {_line(reviewer)}"]  # fmt: skip
    return "\n".join(lines) + "\n"


def _item(f: Finding) -> str:
    where = "; ".join(dict.fromkeys(f"{c.doc} page {c.page}" for c in f.citations))
    return f"- **{f.clause}, {_line(f.name)}.** {_line(f.reason)}{f' ({where})' if where else ''}"


def _line(text: str) -> str:
    """Text that came from a model or a person, kept to one line and free of Markdown signs."""
    return re.sub(r"([*_#`\[\]])", r"\\\1", " ".join(text.split()))


CSS = """
body { font-family: serif; font-size: 11pt; line-height: 1.4; }
h1 { font-size: 17pt; margin: 0 0 10pt 0; } h2 { font-size: 12.5pt; margin: 12pt 0 4pt 0; }
p { margin: 0 0 8pt 0; } li { margin-bottom: 5pt; }
"""


def letter_pdf(markdown: str) -> bytes:
    page = pymupdf.Rect(0, 0, 612, 792)
    story = pymupdf.Story(_html(markdown), user_css=CSS)
    out = io.BytesIO()
    writer = pymupdf.DocumentWriter(out)
    more = 1
    while more:
        device = writer.begin_page(page)
        more, _ = story.place(page + (64, 64, -64, -64))
        story.draw(device)
        writer.end_page()
    writer.close()
    return out.getvalue()


def _html(markdown: str) -> str:
    """The small part of Markdown that the letter uses. Everything else is shown as typed."""
    markdown = "".join(c for c in markdown if c >= " " or c == "\n")  # _inline uses control characters as its own marks
    blocks: list[str] = []
    for block in re.split(r"\n\s*\n", markdown.strip()):
        lines = block.split("\n")
        if match := re.fullmatch(r"(#{1,3}) (.+)", block):
            blocks.append(f"<h{len(match[1])}>{_inline(match[2])}</h{len(match[1])}>")
        elif all(line.startswith("- ") for line in lines):
            blocks.append("<ul>" + "".join(f"<li>{_inline(line[2:])}</li>" for line in lines) + "</ul>")
        else:
            text = "\n".join(_inline(line.rstrip()) + ("<br/>" if line.endswith("  ") else "") for line in lines)
            blocks.append(f"<p>{text}</p>")
    return "".join(blocks)


def _inline(text: str) -> str:
    text = re.sub(r"\\([*_#`\[\]])", lambda m: f"\x01{ord(m[1])}\x02", text)  # set aside signs that are plain text
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text, quote=False))
    return re.sub(r"\x01(\d+)\x02", lambda m: chr(int(m[1])), text)
