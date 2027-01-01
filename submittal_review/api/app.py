"""The web server. web/src/api.ts describes the same routes from the other side.

There is no login. Run it on your own computer or behind something that has one.
"""

import asyncio
import json
import logging
import tempfile
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from submittal_review.api.runs import Refused, Runs
from submittal_review.config import Settings, settings
from submittal_review.db import database
from submittal_review.documents import Document, DocumentError
from submittal_review.graph.evidence import boxes
from submittal_review.letter import letter_pdf
from submittal_review.models import Citation, Verdict
from submittal_review.reading import Reader
from submittal_review.search import Embedder, Search
from submittal_review.store import Store

log = logging.getLogger(__name__)
Kind = Literal["spec", "submittal", "drawings"]
CHUNK = 1024 * 1024


class Letter(BaseModel):
    markdown: str = Field(max_length=200_000)


class App:
    """What the routes share."""

    def __init__(self, given: Settings, provider=None, embedder: Embedder | None = None):
        self.settings, self._provider, self._embedder = given, provider, embedder
        self._reading: dict[str, asyncio.Task] = {}

    @asynccontextmanager
    async def lifespan(self, _: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            pool = await stack.enter_async_context(database(self.settings))
            self.store = Store(pool, self.settings.data_dir)
            embedder = self._embedder or (Embedder() if self.settings.embeddings else None)
            self.search = Search(pool, embedder)
            self.reader = Reader()
            stack.callback(self.reader.close)
            self.runs = Runs(self.settings, self.store, pool, self._provider)
            await self.runs.open()
            stack.push_async_callback(self.runs.close)
            for document in await self.store.unread_documents():
                self.read(document)
            stack.push_async_callback(self._stop_reading)
            yield

    async def _stop_reading(self) -> None:
        for task in self._reading.values():
            task.cancel()
        await asyncio.gather(*self._reading.values(), return_exceptions=True)

    # Uploads

    async def upload(self, project_id: str, kind: Kind, file: UploadFile) -> dict:
        document = await self.store.add_document(project_id, kind, clean_name(file.filename), await self.receive(file))
        self.read(document)
        return document

    async def receive(self, file: UploadFile) -> str:
        """Take in a PDF up to the size limit, look at it, and store it. Returns its hash."""
        most, size = self.settings.max_upload_mb * 1e6, 0
        self.settings.data_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.settings.data_dir, suffix=".upload", delete=False) as target:
            path = Path(target.name)
            try:
                while chunk := await file.read(CHUNK):
                    size += len(chunk)
                    if size > most:
                        raise HTTPException(413, f"The file is larger than {self.settings.max_upload_mb:.0f} MB.")
                    target.write(chunk)
                target.flush()
                try:
                    Document.open(path, max_pages=self.settings.max_upload_pages)
                except DocumentError as error:
                    raise HTTPException(422, f"{clean_name(file.filename)}: {error}") from error
                return self.store.keep_file(path)
            finally:
                path.unlink(missing_ok=True)

    def read(self, document: dict) -> None:
        """Fill the search tables in the background."""

        async def work() -> None:
            id = str(document["id"])
            is_spec = document["kind"] == "spec"
            pages, sections = await self.reader.read(self.store.path(document["sha256"]), is_spec)
            if is_spec:
                await self.store.set_sections(id, sections)
            await self.search.index(id, pages)

        task = asyncio.create_task(work())
        self._reading[str(document["id"])] = task
        task.add_done_callback(
            lambda t: t.cancelled() or t.exception() and log.error("reading failed", exc_info=t.exception())
        )

    async def erase(self, project_id: str) -> None:
        """The project, its reviews and letters, its files, and whatever is still working on them."""
        ids = [str(d["id"]) for d in await self.store.all_documents(project_id)]
        reading = [task for id in ids if (task := self._reading.pop(id, None))]
        for task in reading:
            task.cancel()
        await asyncio.gather(*reading, return_exceptions=True)
        for review in await self.store.reviews(project_id):
            await self.runs.forget(str(review["id"]))
        await self.store.delete_project(project_id)

    async def sections(self, project_id: str) -> list[dict]:
        spec = (await self.store.documents(project_id))["spec"]
        if spec["sections"] is None and (task := self._reading.get(str(spec["id"]))):
            await asyncio.wait([task])
            spec = (await self.store.documents(project_id))["spec"]
        return spec["sections"] or []

    # Lookups that end in a 404

    async def project(self, id: str) -> dict:
        if not (record := await self.store.project(id)):
            raise HTTPException(404, "There is no such project.")
        documents = await self.store.documents(id)
        return {
            "id": str(record["id"]), "name": record["name"], "created_at": record["created_at"],
            "spec": file_info(documents.get("spec")), "drawings": file_info(documents.get("drawings")),
            "reviews": [summary(r) for r in await self.store.reviews(id)],
        }  # fmt: skip

    async def review(self, id: str) -> dict:
        if not (record := await self.store.review(id)):
            raise HTTPException(404, "There is no such review.")
        return record

    async def document(self, review: dict, kind: str) -> dict:
        """The file of a review: id, name, pages and hash."""
        if kind == "submittal":
            return {"id": review["submittal_id"], "name": review["submittal_name"], "pages": review["submittal_pages"],
                    "sha256": review["submittal_sha"]}  # fmt: skip
        if found := (await self.store.documents(review["project_id"])).get(kind):
            return found
        raise HTTPException(404, f"This project has no {kind}.")


def create_app(given: Settings | None = None, *, provider=None, embedder: Embedder | None = None) -> FastAPI:
    shared = App(given or settings(), provider, embedder)
    app = FastAPI(title="Submittal review", lifespan=shared.lifespan)
    app.state.shared = shared
    app.add_middleware(UploadLimit, most_mb=shared.settings.max_upload_mb)

    @app.exception_handler(Refused)
    async def refused(_: Request, error: Refused) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 409)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        """One readable sentence, like every other error here."""
        said = "; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in error.errors())
        return JSONResponse({"detail": said}, 422)

    @app.get("/api/health")
    async def health() -> dict:
        return {"ok": True}

    # Projects

    @app.get("/api/projects")
    async def projects() -> list[dict]:
        return [await shared.project(str(p["id"])) for p in await shared.store.projects()]

    @app.post("/api/projects", status_code=201)
    async def add_project(
        name: Annotated[str, Form(min_length=1, max_length=200)],
        spec: Annotated[UploadFile, File()],
        drawings: Annotated[UploadFile | None, File()] = None,
    ) -> dict:
        id = await shared.store.add_project(name.strip() or "Untitled project")
        try:
            await shared.upload(id, "spec", spec)
            if drawings and drawings.filename:
                await shared.upload(id, "drawings", drawings)
        except BaseException:
            await shared.erase(id)  # half a project is of no use to anyone
            raise
        return await shared.project(id)

    @app.get("/api/projects/{id}")
    async def one_project(id: str) -> dict:
        return await shared.project(id)

    @app.delete("/api/projects/{id}")
    async def delete_project(id: str) -> dict:
        await shared.project(id)
        await shared.erase(id)
        return {"status": "deleted"}

    @app.get("/api/projects/{id}/sections")
    async def sections(id: str) -> list[dict]:
        await shared.project(id)
        return await shared.sections(id)

    @app.post("/api/projects/{id}/reviews", status_code=201)
    async def add_review(
        id: str, submittal: Annotated[UploadFile, File()], section: Annotated[str, Form(max_length=40)] = ""
    ) -> dict:
        await shared.project(id)
        document = await shared.upload(id, "submittal", submittal)
        review = await shared.store.add_review(id, document["id"], section.strip() or None, document["name"])
        shared.runs.start(review)
        return {"id": review}

    # One review

    @app.get("/api/reviews/{id}")
    async def one_review(id: str) -> dict:
        record = await shared.review(id)
        return await full_review(shared, record)

    @app.get("/api/reviews/{id}/events")
    async def events(id: str, after: int = 0) -> StreamingResponse:
        await shared.review(id)

        async def lines() -> AsyncIterator[str]:
            async for event in shared.runs.follow(id, after):
                yield f"id: {event['seq']}\ndata: {json.dumps(event)}\n\n" if event else "event: ping\ndata: {}\n\n"
            yield "event: end\ndata: {}\n\n"

        return StreamingResponse(lines(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    @app.post("/api/reviews/{id}/stop")
    async def stop(id: str) -> dict:
        await shared.review(id)
        await shared.runs.stop(id)
        return {"status": (await shared.review(id))["status"]}

    @app.post("/api/reviews/{id}/resume")
    async def resume(id: str) -> dict:
        await shared.review(id)
        await shared.runs.resume(id)
        return {"status": "running"}

    @app.post("/api/reviews/{id}/decision")
    async def decision(id: str, verdict: Verdict) -> dict:
        await shared.review(id)
        await shared.runs.decide(id, verdict)
        return {"status": "decided"}

    @app.get("/api/reviews/{id}/files/{kind}.pdf")
    async def file(id: str, kind: Kind) -> FileResponse:
        document = await shared.document(await shared.review(id), kind)
        return FileResponse(shared.store.path(document["sha256"]), media_type="application/pdf")

    @app.get("/api/reviews/{id}/highlights/{requirement_id}")
    async def highlights(id: str, requirement_id: str) -> list[dict]:
        review = await shared.review(id)
        finding = (await shared.runs.state(id)).get("findings", {}).get(requirement_id)
        if not finding:
            raise HTTPException(404, "There is no such finding.")
        found = []
        for citation in map(Citation.model_validate, finding["citations"]):
            document = await shared.document(review, citation.doc)
            page = Document.open(shared.store.path(document["sha256"]))
            found.append(citation.model_dump() | {"boxes": boxes(page, citation)})
        return found

    @app.get("/api/reviews/{id}/search")
    async def search(id: str, doc: Kind, q: str) -> list[dict]:
        document = await shared.document(await shared.review(id), doc)
        return [hit.model_dump() for hit in await shared.search.query(document["id"], q[:300])]

    # The letter

    @app.get("/api/reviews/{id}/letter")
    async def letter(id: str) -> dict:
        return {"markdown": decided_letter(await shared.review(id))}

    @app.put("/api/reviews/{id}/letter")
    async def save_letter(id: str, given: Letter) -> dict:
        decided_letter(await shared.review(id))
        await shared.store.update_review(id, letter=given.markdown)
        return {"markdown": given.markdown}

    @app.get("/api/reviews/{id}/letter.pdf")
    async def print_letter(id: str) -> Response:
        pdf = letter_pdf(decided_letter(await shared.review(id)))
        headers = {"Content-Disposition": 'attachment; filename="submittal-review.pdf"'}
        return Response(pdf, media_type="application/pdf", headers=headers)

    @app.get("/api/evals")
    async def evals() -> list[dict]:
        folder = shared.settings.results_dir
        return [json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))] if folder.is_dir() else []

    @app.get("/api/{rest:path}", include_in_schema=False)
    async def unknown(rest: str) -> None:
        raise HTTPException(404, "There is no such address.")

    @app.get("/{path:path}", include_in_schema=False)
    async def screens(path: str) -> FileResponse:
        """The built screens. Any address that is not a file belongs to the page itself."""
        if "\0" in path:
            raise HTTPException(404, "There is no such address.")
        root = shared.settings.web_dir.resolve()
        wanted = (root / path).resolve()
        if path and wanted.is_file() and wanted.is_relative_to(root):
            return FileResponse(wanted)
        if (root / "index.html").is_file():
            return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})
        raise HTTPException(404, "The screens are not built yet. Run: npm --prefix web run build")

    return app


class UploadLimit:
    """Turns away a request that says it is too large before any of it is stored.

    Form files are written to disk before a route sees them, so the check inside the route comes too late for these.
    """

    def __init__(self, app, most_mb: float):
        self._app, self._most_mb = app, most_mb

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and scope["method"] == "POST":
            headers = dict(scope["headers"])
            length = headers.get(b"content-length", b"")
            if length.isdigit() and int(length) > 2 * self._most_mb * 1e6 + 1e6:  # a spec, a drawing set, some fields
                refusal = JSONResponse({"detail": f"A file is larger than {self._most_mb:.0f} MB."}, 413)
                return await refusal(scope, receive, send)
            if not length and headers.get(b"content-type", b"").startswith(b"multipart/"):
                return await JSONResponse({"detail": "Say how large the upload is."}, 411)(scope, receive, send)
        await self._app(scope, receive, send)


def clean_name(name: str | None) -> str:
    """For showing only. Files are stored under their hash."""
    last = (name or "").replace("\\", "/").rpartition("/")[2]
    return "".join(c for c in last if c.isprintable()).strip()[:200] or "document.pdf"


def file_info(document: dict | None) -> dict | None:
    return {"name": document["name"], "pages": document["pages"]} if document else None


def summary(review: dict) -> dict[str, Any]:
    record = {k: review[k] for k in ("title", "section", "created_at", "status", "outcome")}
    return {"id": str(review["id"])} | record


def decided_letter(review: dict) -> str:
    if review["status"] != "decided":
        raise HTTPException(409, "There is no letter until a person has decided this review.")
    return review["letter"]


async def full_review(shared: App, record: dict) -> dict:
    id = str(record["id"])
    state = await shared.runs.state(id)
    requirements = {r["id"]: r for r in state.get("listed", [])}
    findings = [
        f | {"requirement": requirements[key]["text"], "context": requirements[key]["context"]}
        for key, f in state.get("findings", {}).items()
    ]
    documents = await shared.store.documents(record["project_id"])
    verdict = record["verdict"]
    return {
        "id": id, "project": {"id": str(record["project_id"]), "name": record["project_name"]},
        "section": state.get("section_info"), "product": state.get("product"),
        "status": record["status"], "error": record["error"], "draft": state.get("decision"),
        "verdict": verdict and verdict | {"decided_at": record["decided_at"]},
        "findings": findings, "not_checked": list(state.get("not_checked", {}).values()),
        "events": await shared.store.events(id),
        "files": {
            "spec": file_info(documents.get("spec")), "drawings": file_info(documents.get("drawings")),
            "submittal": {"name": record["submittal_name"], "pages": record["submittal_pages"]},
        },
        "cost": record["cost"], "calls": record["calls"], "seconds": record["seconds"],
    }  # fmt: skip
