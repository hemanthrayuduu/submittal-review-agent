"""The shapes that models have to answer in."""

from typing import Literal

from pydantic import Field

from submittal_review.llm import Answer
from submittal_review.models import Status
from submittal_review.quantities import Rule


class SectionChoice(Answer):
    number: str


class Label(Answer):
    id: str
    kind: Literal[
        "performance", "material", "manufacturer", "warranty", "certification",
        "heading", "part_of_parent", "other_submittal", "execution", "administrative",
    ]  # fmt: skip
    name: str
    value: str
    measurable: bool


class Labels(Answer):
    clauses: list[Label]


class Transcript(Answer):
    text: str


class Product(Answer):
    manufacturer: str
    product: str
    product_type: str
    model_chosen: bool
    document_type: Literal["data_sheet", "installation_manual", "marketing", "certificate", "other"]
    document_name: str
    summary: str


class DrawingFact(Answer):
    page: int
    fact: str
    quote: str


class DrawingFacts(Answer):
    facts: list[DrawingFact]


class OtherProduct(Answer):
    id: str
    about: str = Field(description="the product or component this requirement is about, in a few words")


class Scope(Answer):
    not_this_product: list[OtherProduct]


class Comparison(Answer):
    required: str
    rule: Rule
    submitted: str


class Checked(Answer):
    status: Status
    reason: str
    quote: str
    page: int | None
    comparison: Comparison | None
    worth_sending_back: bool


class Critique(Answer):
    verdict: Literal["keep", "retry", "downgrade"]
    reason: str
    worth_sending_back: bool
