"""What a review remembers between steps.

Plain JSON values only, so a review saved today can be read by a later version of this code. Page text is not kept
here: it is read again from the files.
"""

from typing import Annotated, Any, TypedDict


def merge(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Many checkers write at once, each under its own requirement."""
    return {**(old or {}), **(new or {})}


class Options(TypedDict, total=False):
    critic: bool  # ask a second model to disprove findings. On unless set to False
    drawings: bool  # look for facts in the drawing set. Off unless set to True


class Review(TypedDict, total=False):
    review_id: str
    spec_path: str
    submittal_path: str
    drawings_path: str | None
    section: str | None  # as given by the person, if they gave one
    stated_product: str  # what the sender calls it, if they said
    named_product: bool  # a person says it is the exact product the project names. Only the outcome rules see this
    options: Options

    section_info: dict[str, Any]  # number, title, first and last page
    product: dict[str, Any]  # what was submitted: the Claims answer
    transcripts: dict[str, str]  # text of scanned submittal pages, by page number
    spec_transcripts: dict[str, str]  # the same for scanned pages inside the spec section
    listed: list[dict[str, Any]]  # every product requirement in the section
    requirements: list[dict[str, Any]]  # the ones that apply to this product
    not_checked: Annotated[dict[str, dict[str, str]], merge]  # clause and why, for everything left out
    drawing_facts: list[dict[str, Any]]

    findings: Annotated[dict[str, dict[str, Any]], merge]
    problems: Annotated[dict[str, str], merge]  # what code found wrong with the latest answer, or empty
    verdicts: Annotated[dict[str, dict[str, str]], merge]  # the critic's latest word
    settled: Annotated[dict[str, bool], merge]
    retry: dict[str, str]  # requirement and what to look at again

    decision: dict[str, Any]
    human: dict[str, Any]
