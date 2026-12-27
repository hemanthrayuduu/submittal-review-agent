from pathlib import Path

import pytest
from helpers import write_pdf


@pytest.fixture
def make_pdf(tmp_path):
    def make(name: str, *pages: str, **options) -> Path:
        return write_pdf(tmp_path / name, list(pages), **options)

    return make


pytest_plugins = ["db_fixtures"]
