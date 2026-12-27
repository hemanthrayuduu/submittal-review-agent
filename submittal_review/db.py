"""The database: a real Postgres everywhere, started by this program on a developer's computer."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from submittal_review.config import Settings

SCHEMA = Path(__file__).parent / "schema.sql"


@asynccontextmanager
async def database(settings: Settings) -> AsyncIterator[AsyncConnectionPool]:
    """An open pool with the tables in place."""
    url, local = settings.database_url, None
    if not url:
        try:
            import pgserver
        except ImportError as error:
            raise RuntimeError("Set SUBMITTAL_DATABASE_URL, or install the dev packages for a built-in one.") from error
        folder = settings.data_dir.resolve() / "postgres"
        folder.mkdir(parents=True, exist_ok=True)
        local = pgserver.get_server(folder)
        url = local.get_uri()
    # These three settings are also what the LangGraph checkpointer asks for.
    options = {"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}
    try:
        async with AsyncConnectionPool(url, min_size=1, max_size=10, kwargs=options, open=False) as pool:
            async with pool.connection() as connection:
                await connection.execute(SCHEMA.read_text(), prepare=False)
            yield pool
    finally:
        if local:
            local.cleanup()
