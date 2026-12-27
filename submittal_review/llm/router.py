"""Sends each step's question to the model chosen for it, within a cost cap, and writes down every call."""

import asyncio
import json
import time
from collections.abc import Callable
from pathlib import Path

from langsmith import traceable

from submittal_review.config import Settings
from submittal_review.llm.base import BudgetExceeded, ModelError, Provider, Reply, Request, dearest

TIERS = {
    "section": "small", "requirements": "small",
    "read": "mid", "claims": "mid", "scope": "mid", "drawings": "mid", "check": "mid",
    "critique": "critic",
}  # fmt: skip
RETRY_ONCE = {"schema", "timeout"}
WORTH_CACHING = 4000  # characters


def provider_for(name: str, timeout: float) -> Provider:
    # Imported here so that using one provider does not need the others to be set up.
    if name == "anthropic":
        from submittal_review.llm.anthropic_api import AnthropicProvider

        return AnthropicProvider(timeout)
    if name == "openai":
        from submittal_review.llm.openai_api import OpenAIProvider

        return OpenAIProvider(timeout)
    if name == "claude-cli":
        from submittal_review.llm.claude_cli import ClaudeCliProvider

        return ClaudeCliProvider(timeout)
    raise ValueError(f"Unknown model provider {name!r}. Use anthropic, openai or claude-cli.")


class Models:
    """One per review: it carries that review's spending."""

    def __init__(
        self,
        settings: Settings,
        *,
        wrap: Callable[[Provider], Provider] | None = None,
        provider: Provider | None = None,
        log: Path | None = None,
        gate: asyncio.Semaphore | None = None,
        spent: float = 0.0,
        calls: int = 0,
    ):
        self._names = {"small": settings.model_small, "mid": settings.model_mid, "critic": settings.model_critic}
        self._timeout, self._cap = settings.call_timeout_seconds, settings.max_cost_per_review
        self._fixed, self._wrap, self._log = provider, wrap, log
        self._providers: dict[str, Provider] = {}
        self._gate = gate or asyncio.Semaphore(settings.max_parallel_calls)
        self._first: dict[tuple[str, str], asyncio.Event] = {}
        self.spent, self.calls = spent, calls  # not zero when a stopped review goes on

    def name_for(self, role: str) -> tuple[str, str, str]:
        """provider, model and effort for a step."""
        provider, _, rest = self._names[TIERS[role]].partition(":")
        model, _, effort = rest.partition("/")
        return provider, model, effort or "medium"

    def _provider_for(self, name: str) -> Provider:
        if self._fixed:
            return self._fixed
        if name not in self._providers:
            made = provider_for(name, self._timeout)
            self._providers[name] = self._wrap(made) if self._wrap else made
        return self._providers[name]

    @traceable(run_type="chain", name="ask", process_inputs=lambda i: {"role": i["request"].role})
    async def ask(self, request: Request) -> Reply:
        """Calls that share a long text wait for the first of them, so the rest can read it from the cache."""
        lead = (request.role, request.shared)
        if len(request.shared) < WORTH_CACHING:
            return await self._ask(request)
        if lead in self._first:
            await self._first[lead].wait()
            return await self._ask(request)
        self._first[lead] = asyncio.Event()
        try:
            return await self._ask(request)
        finally:
            self._first[lead].set()

    async def _ask(self, request: Request) -> Reply:
        name, model, effort = self.name_for(request.role)
        for attempt in (1, 2):
            async with self._gate:
                if self.spent >= self._cap:
                    raise BudgetExceeded(self.spent, self._cap)
                began = time.monotonic()
                try:
                    reply = await self._provider_for(name).complete(model, effort, request)
                except ModelError as error:
                    self._note(request, model, time.monotonic() - began, error=str(error))
                    if attempt == 2 or error.kind not in RETRY_ONCE:
                        raise
                    continue
            self.spent += dearest(reply.usage) if reply.cost is None else reply.cost
            self.calls += 1
            self._note(request, reply.model, reply.seconds, reply=reply)
            return reply
        raise AssertionError("unreachable")

    def _note(self, request: Request, model: str, seconds: float, reply: Reply | None = None, error: str = "") -> None:
        if not self._log:
            return
        record = {"at": round(time.time(), 1), "role": request.role, "model": model, "seconds": round(seconds, 2)}
        record |= {"usage": vars(reply.usage), "cost": reply.cost} if reply else {"error": error}
        self._log.parent.mkdir(parents=True, exist_ok=True)
        with self._log.open("a") as f:
            f.write(json.dumps(record) + "\n")
