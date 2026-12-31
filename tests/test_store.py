import asyncio

import pytest

from submittal_review.db import database
from submittal_review.search import Search
from submittal_review.store import Store


@pytest.fixture
async def store(pool, tmp_path):
    return Store(pool, tmp_path)


async def new_review(store, make_pdf) -> tuple[str, str]:
    project = await store.add_project("Library")
    sha = store.keep_file(make_pdf("sheet.pdf", "CX-110 fan"))
    document = await store.add_document(project, "submittal", "../../etc/passwd.pdf", sha)
    return project, await store.add_review(project, document["id"], None, "sheet.pdf")


async def test_a_file_is_stored_by_its_content_never_by_its_name(store, make_pdf):
    _, review = await new_review(store, make_pdf)
    record = await store.review(review)
    assert record["submittal_name"] == "../../etc/passwd.pdf"
    assert store.path(record["submittal_sha"]).exists() and store.path(record["submittal_sha"]).parent.name == "files"


async def test_only_one_of_two_clicks_wins(store, make_pdf):
    _, review = await new_review(store, make_pdf)
    await store.update_review(review, status="waiting")
    won = await asyncio.gather(*(store.move(review, "running", only_from=("waiting",)) for _ in range(5)))
    assert sum(won) == 1


async def test_events_are_numbered_and_can_be_read_from_the_middle(store, make_pdf):
    _, review = await new_review(store, make_pdf)
    for n in range(3):
        await store.add_event(review, {"step": "check", "state": "done", "id": str(n)})
    assert [e["seq"] for e in await store.events(review)] == [1, 2, 3]
    assert [e["id"] for e in await store.events(review, after=2)] == ["2"]


async def test_a_verdict_and_its_correction_survive_a_restart(store, make_pdf, db_settings, tmp_path):
    _, review = await new_review(store, make_pdf)
    await store.record_verdict(review, {"outcome": "rejected", "reviewer": "R. Lee"}, "Dear all", {"id": "case-1"})
    async with database(db_settings) as again:
        later = Store(again, tmp_path)
        assert await later.corrections() == [{"id": "case-1"}]
        assert (await later.review(review))["outcome"] == "rejected"


async def test_a_review_that_was_cut_off_can_be_continued_not_lost(store, make_pdf):
    _, review = await new_review(store, make_pdf)
    assert await store.stop_the_unfinished() == 1
    assert (await store.review(review))["status"] == "stopped"


async def test_a_nonsense_id_finds_nothing(store):
    assert await store.review("1 OR 1=1") is None and await store.project("nope") is None


class Meaning:
    """Stands in for the embedding model: pages about air are near questions about leaks."""

    def _place(self, text: str) -> list[float]:
        near = any(w in text.lower() for w in ("air", "leak"))
        return [1.0 if near else 0.0, 0.0 if near else 1.0] + [0.0] * 382

    def pages(self, texts):
        return [self._place(t) for t in texts]

    def question(self, text):
        return self._place(text)


@pytest.fixture
async def indexed(store, pool, make_pdf):
    project = await store.add_project("Library")
    sha = store.keep_file(make_pdf("spec.pdf", "a", "b", "c"))
    document = (await store.add_document(project, "spec", "spec.pdf", sha))["id"]
    pages = {
        1: "Fans similar to model CX and other fans of the CX family, all quiet fans",
        2: "Provide model CX-110 only",
        3: "Air infiltration shall not exceed 0.30 cfm/sf\x00",
    }
    search = Search(pool, Meaning())
    await search.index(document, pages)
    return search, document


async def test_an_exact_model_number_comes_before_a_similar_paragraph(indexed):
    search, document = indexed
    hits = await search.query(document, "CX-110")
    assert hits[0].page == 2 and "CX-110" in hits[0].snippet


async def test_meaning_finds_what_words_miss(indexed, pool):
    search, document = indexed
    assert (await search.query(document, "leakage"))[0].page == 3
    assert await Search(pool).query(document, "leakage") == []


@pytest.mark.parametrize("text", ["", "   ", "'; DROP TABLE pages; --", "((", '"open quote'])
async def test_odd_searches_do_no_harm(indexed, text):
    search, document = indexed
    await search.query(document, text)
    assert (await search.query(document, "CX-110"))[0].page == 2


async def test_a_database_from_before_the_tick_keeps_its_reviews(store, pool, make_pdf, db_settings):
    _, review = await new_review(store, make_pdf)
    async with pool.connection() as db:
        await db.execute("ALTER TABLE reviews DROP COLUMN named_product")
    async with database(db_settings):  # what happens at every start
        pass
    assert (await store.review(review))["named_product"] is False
