"""One Postgres for the whole test run, emptied before each test that uses it."""

import os

import pytest

from submittal_review.config import Settings
from submittal_review.db import database


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    """CI gives a server through TEST_DATABASE_URL. On a laptop one is started here."""
    if url := os.environ.get("TEST_DATABASE_URL"):
        yield url
        return
    import pgserver

    server = pgserver.get_server(tmp_path_factory.mktemp("pg"))
    yield server.get_uri()
    server.cleanup()


@pytest.fixture
def db_settings(database_url, tmp_path):
    return Settings(_env_file=None, database_url=database_url, data_dir=tmp_path / "data")


@pytest.fixture
async def pool(db_settings):
    async with database(db_settings) as opened:
        async with opened.connection() as db:
            await db.execute("TRUNCATE projects CASCADE")
        yield opened
