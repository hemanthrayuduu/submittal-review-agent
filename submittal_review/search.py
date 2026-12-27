"""Find a page by exact words or by meaning.

Two rankings, merged by position. Exact words find a model number, which looks like noise to an embedding. Meaning finds
"air leakage" when the page says "infiltration".
"""

import asyncio
from functools import cached_property

from pgvector import Vector
from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel

MODEL = "BAAI/bge-small-en-v1.5"  # 384 numbers per page, runs on a laptop, no key
MOST_PAGES = 300  # a longer book is searched by words only, because embedding it would take minutes
K = 60  # the usual constant for merging rankings


class Hit(BaseModel):
    page: int
    snippet: str


class Embedder:
    @cached_property
    def _model(self):
        from fastembed import TextEmbedding

        return TextEmbedding(MODEL)

    def pages(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.passage_embed(texts, batch_size=16)]

    def question(self, text: str) -> list[float]:
        return next(iter(self._model.query_embed(text))).tolist()


class Search:
    def __init__(self, pool: AsyncConnectionPool, embedder: Embedder | None = None):
        """Without an embedder it searches by words only."""
        self._pool, self._embedder = pool, embedder

    async def index(self, document_id: str, pages: dict[int, str]) -> None:
        # Postgres cannot store the zero character, and some PDFs contain it.
        rows = [(document_id, n, text.replace("\x00", "")) for n, text in pages.items()]
        async with self._pool.connection() as db, db.cursor() as cursor:
            await cursor.executemany(
                "INSERT INTO pages (document_id, page, body) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", rows
            )
        if self._embedder and len(rows) <= MOST_PAGES:
            vectors = await asyncio.to_thread(self._embedder.pages, [text for _, _, text in rows])
            async with self._pool.connection() as db, db.cursor() as cursor:
                await cursor.executemany(
                    "UPDATE pages SET meaning = %s::vector WHERE document_id = %s AND page = %s",
                    [(Vector(v).to_text(), document_id, n) for v, (_, n, _) in zip(vectors, rows, strict=True)],
                )

    async def query(self, document_id: str, text: str, limit: int = 8) -> list[Hit]:
        if not text.strip():
            return []
        async with self._pool.connection() as db:
            by_words = await (await db.execute(
                """SELECT page FROM pages,
                          websearch_to_tsquery('simple', %(q)s) a, websearch_to_tsquery('english', %(q)s) b
                   WHERE document_id = %(d)s AND (words @@ a OR words @@ b)
                   ORDER BY ts_rank_cd(words, a) + ts_rank_cd(words, b) DESC, page LIMIT 30""",
                {"q": text, "d": document_id},
            )).fetchall()  # fmt: skip
            by_meaning = []
            embedded = await (await db.execute(
                "SELECT 1 FROM pages WHERE document_id = %s AND meaning IS NOT NULL LIMIT 1", (document_id,)
            )).fetchone()  # fmt: skip
            if self._embedder and embedded:
                vector = Vector(await asyncio.to_thread(self._embedder.question, text)).to_text()
                by_meaning = await (await db.execute(
                    "SELECT page FROM pages WHERE document_id = %s ORDER BY meaning <=> %s::vector LIMIT 30",
                    (document_id, vector),
                )).fetchall()  # fmt: skip
            points: dict[int, float] = {}
            for ranking in (by_words, by_meaning):
                for place, row in enumerate(ranking):
                    points[row["page"]] = points.get(row["page"], 0) + 1 / (K + place)
            best = sorted(points, key=lambda n: (-points[n], n))[:limit]
            rows = await (await db.execute(
                """SELECT page, ts_headline('simple', body, websearch_to_tsquery('simple', %s),
                          'StartSel="", StopSel="", MaxWords=24, MinWords=12') AS snippet
                   FROM pages WHERE document_id = %s AND page = ANY(%s)""",
                (text, document_id, best),
            )).fetchall()  # fmt: skip
        snippets = {r["page"]: " ".join(r["snippet"].split()) for r in rows}
        return [Hit(page=n, snippet=snippets[n]) for n in best]
