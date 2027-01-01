"""Everything the app remembers, apart from the graph's own saved state."""

import hashlib
import os
from pathlib import Path
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from submittal_review.documents import Document


class Store:
    def __init__(self, pool: AsyncConnectionPool, folder: Path):
        self._pool, self._folder = pool, folder.resolve() / "files"
        self._folder.mkdir(parents=True, exist_ok=True)

    async def _all(self, sql: str, *values: Any) -> list[dict]:
        async with self._pool.connection() as db:
            return await (await db.execute(sql, values)).fetchall()

    async def _one(self, sql: str, *values: Any) -> dict | None:
        async with self._pool.connection() as db:
            return await (await db.execute(sql, values)).fetchone()

    async def _do(self, sql: str, *values: Any) -> int:
        async with self._pool.connection() as db:
            return (await db.execute(sql, values)).rowcount

    # Files

    def path(self, sha256: str) -> Path:
        return self._folder / f"{sha256}.pdf"

    def keep_file(self, temporary: Path) -> str:
        """Move an uploaded file to where it lives. The same file is stored once."""
        sha = hashlib.sha256(temporary.read_bytes()).hexdigest()
        os.replace(temporary, self.path(sha))
        return sha

    async def add_document(self, project_id: str, kind: str, name: str, sha256: str) -> dict:
        pages = Document.open(self.path(sha256)).page_count
        return await self._one(
            "INSERT INTO documents (project_id, kind, name, sha256, pages) VALUES (%s, %s, %s, %s, %s) RETURNING *",
            project_id, kind, name, sha256, pages,
        )  # fmt: skip

    async def set_sections(self, document_id: str, sections: list[dict]) -> None:
        await self._do("UPDATE documents SET sections = %s WHERE id = %s", Jsonb(sections), document_id)

    async def unread_documents(self) -> list[dict]:
        """Documents whose text never made it into the search tables, because the program stopped in between."""
        return await self._all(
            "SELECT * FROM documents d WHERE NOT EXISTS (SELECT 1 FROM pages WHERE document_id = d.id)"
        )

    async def documents(self, project_id: str) -> dict[str, dict]:
        """The project's spec and drawings. A newer upload replaces an older one."""
        rows = await self._all(
            "SELECT * FROM documents WHERE project_id = %s AND kind <> 'submittal' ORDER BY created_at", project_id
        )
        return {r["kind"]: r for r in rows}

    async def all_documents(self, project_id: str) -> list[dict]:
        """Every file ever uploaded to the project, replaced ones and submittals too."""
        return await self._all("SELECT * FROM documents WHERE project_id = %s", project_id)

    # Projects

    async def add_project(self, name: str) -> str:
        return str((await self._one("INSERT INTO projects (name) VALUES (%s) RETURNING id", name))["id"])

    async def projects(self) -> list[dict]:
        return await self._all("SELECT * FROM projects ORDER BY created_at DESC")

    async def project(self, id: str) -> dict | None:
        return await self._one("SELECT * FROM projects WHERE id = %s", id) if is_id(id) else None

    async def delete_project(self, id: str) -> None:
        """The project and everything in it. A file that another project uses too is kept."""
        files = [r["sha256"] for r in await self.all_documents(id)]
        await self._do("DELETE FROM projects WHERE id = %s", id)
        used = {r["sha256"] for r in await self._all("SELECT sha256 FROM documents WHERE sha256 = ANY(%s)", files)}
        for sha in set(files) - used:
            self.path(sha).unlink(missing_ok=True)

    # Reviews

    async def add_review(self, project_id: str, submittal_id: str, section: str | None, title: str) -> str:
        row = await self._one(
            "INSERT INTO reviews (project_id, submittal_id, section_asked, title) VALUES (%s, %s, %s, %s) RETURNING id",
            project_id, submittal_id, section, title,
        )  # fmt: skip
        return str(row["id"])

    async def reviews(self, project_id: str) -> list[dict]:
        return await self._all("SELECT * FROM reviews WHERE project_id = %s ORDER BY created_at DESC", project_id)

    async def review(self, id: str) -> dict | None:
        if not is_id(id):
            return None
        return await self._one(
            """SELECT r.*, p.name AS project_name, d.name AS submittal_name, d.sha256 AS submittal_sha,
                      d.pages AS submittal_pages
               FROM reviews r JOIN projects p ON p.id = r.project_id JOIN documents d ON d.id = r.submittal_id
               WHERE r.id = %s""",
            id,
        )

    async def update_review(self, id: str, **changes: Any) -> None:
        names = ", ".join(f"{name} = %s" for name in changes)  # names come from this code, never from a request
        await self._do(f"UPDATE reviews SET {names} WHERE id = %s", *changes.values(), id)

    async def move(self, id: str, to: str, *, only_from: tuple[str, ...]) -> bool:
        """Change the status only if it is what the caller thinks it is. Two clicks at once cannot both win."""
        sql = "UPDATE reviews SET status = %s, error = '' WHERE id = %s AND status = ANY(%s)"
        return await self._do(sql, to, id, list(only_from)) == 1

    async def stop_the_unfinished(self) -> int:
        """After a crash or restart nothing is running, whatever the table says."""
        return await self._do("UPDATE reviews SET status = 'stopped' WHERE status = 'running'")

    # Events

    async def add_event(self, review_id: str, body: dict) -> int:
        row = await self._one(
            """INSERT INTO events (review_id, seq, body)
               SELECT %s, coalesce(max(seq), 0) + 1, %s FROM events WHERE review_id = %s RETURNING seq""",
            review_id, Jsonb(body), review_id,
        )  # fmt: skip
        return row["seq"]

    async def events(self, review_id: str, after: int = 0) -> list[dict]:
        rows = await self._all(
            "SELECT seq, body FROM events WHERE review_id = %s AND seq > %s ORDER BY seq", review_id, after
        )
        return [{"seq": r["seq"], **r["body"]} for r in rows]

    # What people decided

    async def record_verdict(self, review_id: str, verdict: dict, letter: str, correction: dict | None) -> None:
        async with self._pool.connection() as db, db.transaction():
            await db.execute(
                "UPDATE reviews SET verdict = %s, outcome = %s, letter = %s, decided_at = now(), status = 'decided' "
                "WHERE id = %s",
                (Jsonb(verdict), verdict["outcome"], letter, review_id),
            )
            if correction:
                await db.execute(
                    "INSERT INTO corrections (review_id, body) VALUES (%s, %s) "
                    "ON CONFLICT (review_id) DO UPDATE SET body = excluded.body",
                    (review_id, Jsonb(correction)),
                )

    async def corrections(self) -> list[dict]:
        return [r["body"] for r in await self._all("SELECT body FROM corrections ORDER BY created_at")]


def is_id(text: str) -> bool:
    try:
        UUID(text)
    except ValueError:
        return False
    return True
