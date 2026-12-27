"""Reads whole uploaded documents in a helper process.

A project manual takes seconds to read and PyMuPDF must not be used from several threads, so this keeps the web server
free to answer.
"""

import asyncio
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from submittal_review.documents import Document
from submittal_review.spec_book import SpecBook


def read(path: Path, is_spec: bool) -> tuple[dict[int, str], list[dict]]:
    doc = Document.open(path)
    pages = {n: doc.text(n) for n in range(1, doc.page_count + 1)}
    found = SpecBook(doc).sections if is_spec else []
    return pages, [{"number": s.number, "title": s.title, "page": s.start} for s in found]


class Reader:
    def __init__(self):
        self._workers = ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn"))

    async def read(self, path: Path, is_spec: bool) -> tuple[dict[int, str], list[dict]]:
        return await asyncio.get_running_loop().run_in_executor(self._workers, read, path, is_spec)

    def close(self) -> None:
        self._workers.shutdown(cancel_futures=True)
