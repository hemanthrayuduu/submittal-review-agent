"""Runs reviews in the background, writes down what happens, and wakes them up when a person decides."""

import asyncio
import logging
import time
from collections import defaultdict
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command
from psycopg_pool import AsyncConnectionPool

from submittal_review import library
from submittal_review.config import Settings
from submittal_review.documents import DocumentError
from submittal_review.graph.build import build_graph
from submittal_review.graph.steps import CannotReview
from submittal_review.letter import draft_letter
from submittal_review.llm import ModelError, Models
from submittal_review.models import Finding, Verdict, after_review
from submittal_review.store import Store

log = logging.getLogger(__name__)
SAFE_TO_SHOW = (ModelError, CannotReview, DocumentError)
CAN_RESUME = ("stopped", "failed")


class Refused(Exception):
    """The request does not fit the state of the review. The message is safe to show."""


class Runs:
    def __init__(self, settings: Settings, store: Store, pool: AsyncConnectionPool, provider=None):
        self._settings, self._store, self._provider = settings, store, provider
        self._saver = AsyncPostgresSaver(pool)
        self._slots = asyncio.Semaphore(settings.max_parallel_calls)
        self._tasks: dict[str, asyncio.Task] = {}
        self._news: dict[str, asyncio.Event] = defaultdict(asyncio.Event)

    async def open(self) -> None:
        await self._saver.setup()
        await self._store.stop_the_unfinished()

    async def close(self) -> None:
        for task in self._tasks.values():
            task.cancel()
        await asyncio.gather(*self._tasks.values(), return_exceptions=True)

    # Starting and stopping

    def start(self, review_id: str) -> None:
        self._tasks[review_id] = asyncio.create_task(self._run(review_id))

    async def resume(self, review_id: str) -> None:
        if not await self._store.move(review_id, "running", only_from=CAN_RESUME):
            raise Refused("Only a stopped or failed review can go on.")
        self.start(review_id)

    async def stop(self, review_id: str) -> None:
        task = self._tasks.get(review_id)
        if task is None or task.done():
            raise Refused("This review is not running.")
        task.cancel()
        await asyncio.wait([task])

    async def forget(self, review_id: str) -> None:
        """Stop the review if it runs, and remove what is kept of it outside the store."""
        if task := self._tasks.pop(review_id, None):
            task.cancel()
            await asyncio.wait([task])
        await self._saver.adelete_thread(review_id)
        self._call_log(review_id).unlink(missing_ok=True)

    def _call_log(self, review_id: str) -> Path:
        return self._settings.data_dir / "calls" / f"{review_id}.jsonl"

    async def _run(self, review_id: str) -> None:
        """Every way this can end leaves the review in a state a person can act on."""
        began = time.monotonic()
        status, error = "failed", ""
        models, used = None, {}
        try:
            record = await self._store.review(review_id)
            models = Models(
                self._settings, provider=self._provider, gate=self._slots, spent=record["cost"], calls=record["calls"],
                log=self._call_log(review_id),
            )  # fmt: skip
            graph, config = self._graph(models, review_id)
            saved = await graph.aget_state(config)
            start = None if saved.values else await self._first_state(record)
            async for event in graph.astream(start, config, stream_mode="custom", durability="sync"):
                await self._on_event(review_id, event, models)
            state = (await graph.aget_state(config)).values
            await self._store.update_review(review_id, outcome=state["decision"]["outcome"])
            status = "waiting"
        except asyncio.CancelledError:
            status = "stopped"
            await self._tell(review_id, {"step": "run", "state": "stopped"})
        except SAFE_TO_SHOW as problem:
            error = str(problem.args[0])
            await self._tell(review_id, {"step": "run", "state": "error", "reason": error})
        except Exception:
            log.exception("review %s broke", review_id)
            error = "Something went wrong in this program. The details are in its log."
            await self._tell(review_id, {"step": "run", "state": "error", "reason": error})
        finally:
            if models:
                seconds = record["seconds"] + time.monotonic() - began
                used = {"cost": models.spent, "calls": models.calls, "seconds": seconds}
            await self._store.update_review(review_id, status=status, error=error, **used)
            self._wake(review_id)

    def _graph(self, models: Models, review_id: str):
        return build_graph(models, self._saver), {"configurable": {"thread_id": review_id}}

    async def _first_state(self, record: dict) -> dict:
        files = await self._files(record)
        return {
            "review_id": str(record["id"]), "spec_path": files["spec"], "submittal_path": files["submittal"],
            "drawings_path": files["drawings"], "section": record["section_asked"],
            "options": {"drawings": bool(files["drawings"]) and self._settings.read_drawings},
        }  # fmt: skip

    async def _files(self, record: dict) -> dict[str, str | None]:
        documents = await self._store.documents(record["project_id"])
        drawings = documents.get("drawings")
        return {
            "spec": str(self._store.path(documents["spec"]["sha256"])),
            "submittal": str(self._store.path(record["submittal_sha"])),
            "drawings": str(self._store.path(drawings["sha256"])) if drawings else None,
        }

    # Telling

    async def _on_event(self, review_id: str, event: dict, models: Models) -> None:
        if event["step"] == "intake" and event["state"] == "done":
            await self._store.update_review(review_id, section=event["section"])
        if event["step"] == "claims" and event["state"] == "done":
            await self._store.update_review(review_id, title=event["product"][:200])
        await self._tell(review_id, event | {"cost": round(models.spent, 4), "calls": models.calls})

    async def _tell(self, review_id: str, event: dict) -> None:
        await self._store.add_event(review_id, event)
        self._wake(review_id)

    def _wake(self, review_id: str) -> None:
        self._news.pop(review_id, asyncio.Event()).set()

    async def follow(self, review_id: str, after: int) -> AsyncIterator[dict | None]:
        """Events as they happen, from the one after `after`. None now and then, to keep the line open."""
        while True:
            news = self._news[review_id]  # taken before reading, so nothing falls in between
            events = await self._store.events(review_id, after)
            for event in events:
                after = event["seq"]
                yield event
            if events:
                continue
            record = await self._store.review(review_id)
            if record is None or record["status"] != "running":  # None when its project was deleted meanwhile
                return
            try:
                await asyncio.wait_for(news.wait(), 8)
            except TimeoutError:
                yield None

    # What the review knows

    async def state(self, review_id: str) -> dict:
        graph, config = self._graph(Models(self._settings, provider=self._provider), review_id)
        return (await graph.aget_state(config)).values

    async def decide(self, review_id: str, verdict: Verdict) -> None:
        """Accept the person's decision once, then write the letter and the test case."""
        record = await self._store.review(review_id)
        if record["status"] != "waiting":
            raise Refused("This review is not waiting for a decision.")
        findings = {id: Finding(**f) for id, f in (await self.state(review_id))["findings"].items()}
        if found := verdict.problems(findings):
            raise Refused(" ".join(found))
        if not await self._store.move(review_id, "running", only_from=("waiting",)):
            raise Refused("Someone else has just decided this review.")
        try:
            graph, config = self._graph(Models(self._settings, provider=self._provider), review_id)
            if (await graph.aget_state(config)).next:  # already past the pause if an earlier try broke below
                await graph.ainvoke(Command(resume=verdict.model_dump(mode="json")), config)
            letter = draft_letter(
                project=record["project_name"], section=record["section"], product=record["title"],
                outcome=verdict.outcome, reviewer=verdict.reviewer, date=f"{date.today():%B %-d, %Y}",
                findings=after_review(list(findings.values()), verdict),
            )  # fmt: skip
            correction = library.as_case(
                review_id, files=await self._files(record), section=record["section"], product=record["title"],
                findings=list(findings.values()), verdict=verdict, draft_outcome=record["outcome"],
            )  # fmt: skip
            await self._store.record_verdict(review_id, verdict.model_dump(mode="json"), letter, correction)
        except BaseException:
            await self._store.move(review_id, "waiting", only_from=("running",))
            raise
