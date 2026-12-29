"""Recorded answers, so tests and CI can run the real pipeline with no key, no network and no cost.

A recording is keyed by the whole question. Change a prompt and the old answers no longer apply: that is the point.
"""

import json
from pathlib import Path

from submittal_review.llm.base import Provider, Reply, Request, Usage


class NotRecorded(Exception):
    def __init__(self, role: str):
        super().__init__(
            f"No recorded answer for this '{role}' question. A prompt, a model or an input changed. "
            "Record again with: uv run submittal gate --record"
        )
        self.role = role


class Recorder:
    """With `inner`, answers are taken from it and written down. Without, only written answers are used."""

    def __init__(self, path: Path, inner: Provider | None = None):
        self.path, self._inner = path, inner
        self._answers: dict[str, dict] = {}
        self._used: set[str] = set()
        if path.exists():
            for line in path.read_text().splitlines():
                record = json.loads(line)
                self._answers[record["key"]] = record

    async def complete(self, model: str, effort: str, request: Request) -> Reply:
        key = request.key(f"{model}/{effort}")
        record = self._answers.get(key)
        if record is None:
            if self._inner is None:
                raise NotRecorded(request.role)
            reply = await self._inner.complete(model, effort, request)
            record = {
                "key": key, "role": request.role, "model": reply.model, "value": reply.value.model_dump(mode="json"),
                "usage": vars(reply.usage), "seconds": round(reply.seconds, 2), "cost": reply.cost,
            }  # fmt: skip
            self._answers[key] = record
        self._used.add(key)
        value = request.schema.model_validate(record["value"])
        return Reply(value, record["model"], Usage(**record["usage"]), record["seconds"], record["cost"])

    def save(self, *, drop_stale: bool = True) -> None:
        """Write the answers, sorted. The stale ones are those this run did not use."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        kept = self._used if drop_stale else self._answers
        lines = [json.dumps(self._answers[k], ensure_ascii=False) for k in sorted(kept)]
        self.path.write_text("\n".join(lines) + "\n")
