"""One question to a model, and one checked answer."""

import hashlib
import json
from dataclasses import dataclass, field
from typing import Protocol

from pydantic import BaseModel, ConfigDict


class Answer(BaseModel):
    """Base for everything a model may answer. Extra fields are an error, not a surprise later on."""

    model_config = ConfigDict(extra="forbid")


class ModelError(Exception):
    """The call gave no usable answer. Never treat this as "nothing found"."""

    def __init__(self, kind: str, message: str):
        super().__init__(f"{kind}: {message}")
        self.kind = kind  # refusal, cut_off, schema, timeout, wrong_model, provider


class BudgetExceeded(ModelError):
    def __init__(self, spent: float, cap: float):
        super().__init__("budget", f"spent ${spent:.2f} of the ${cap:.2f} allowed for this review")


@dataclass(frozen=True)
class Image:
    png: bytes
    source: str  # file hash, page and crop. Identifies the picture without depending on how it was drawn


@dataclass(frozen=True)
class Request:
    role: str  # which step is asking: requirements, claims, check, critique, drawings, letter, section
    system: str
    prompt: str
    schema: type[BaseModel]
    shared: str = ""  # long text that sibling calls repeat, so providers can cache it
    images: tuple[Image, ...] = ()

    def key(self, model: str) -> str:
        """The same question to the same model always has the same key."""
        parts = [model, self.role, self.system, self.shared, self.prompt, *[i.source for i in self.images]]
        parts.append(json.dumps(self.schema.model_json_schema(), sort_keys=True))
        return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


@dataclass(frozen=True)
class Usage:
    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0


@dataclass(frozen=True)
class Reply:
    value: BaseModel
    model: str
    usage: Usage = field(default_factory=Usage)
    seconds: float = 0.0
    cost: float | None = 0.0  # dollars at list price. None when the price is not known


class Provider(Protocol):
    async def complete(self, model: str, effort: str, request: Request) -> Reply: ...


# Dollars per million tokens: input, output, cache read, cache write. Anthropic list prices, checked 2026-12.
# Haiku costs more above 100,000 prompt tokens.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-sonnet-5-6": (2.00, 10.00, 0.10, 2.50),
    "claude-opus-5-6": (4.00, 20.00, 0.20, 5.00),
}
LONG_HAIKU = (0.50, 2.50, 0.05, 0.625)


def dearest(usage: Usage) -> float:
    """A stand-in for a price that is not known. Too high on purpose, so that a cost limit still stops the run."""
    return max(price(model, usage) for model in PRICES)


def price(model: str, usage: Usage) -> float | None:
    rates = PRICES.get(model)
    if rates is None:
        return None
    if model == "claude-haiku-5-5" and usage.input + usage.cache_read + usage.cache_write > 100_000:
        rates = LONG_HAIKU
    amounts = (usage.input, usage.output, usage.cache_read, usage.cache_write)
    return sum(rate * amount for rate, amount in zip(rates, amounts, strict=True)) / 1e6
