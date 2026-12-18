"""Finding the library pieces closest in meaning to a question, on a real, throwaway Postgres.

The vectors here are made by hand: 1,024 numbers that are all 0 except a few, so
which piece is "closest" is known in advance.
"""

import asyncio
import uuid

import pytest

from embr_api.core.database import create_engine, create_session_factory
from embr_api.repositories.library import ChunkHit, search_chunks
from tests.conftest import run_sql


def _vector(*weights: tuple[int, float]) -> list[float]:
    """1,024 zeros, with the given (position, value) pairs set."""
    vector = [0.0] * 1024
    for position, value in weights:
        vector[position] = value
    return vector


def _as_text(vector: list[float]) -> str:
    return "[" + ",".join(str(value) for value in vector) + "]"


def _add_document(database_url: str, url: str, title: str = "Arthritis") -> uuid.UUID:
    rows = asyncio.run(
        run_sql(
            database_url,
            """
            INSERT INTO library_documents (url, kind, source, title, content_hash)
            VALUES (:url, 'guide', 'NIAMS', :title, 'hash')
            RETURNING id
            """,
            {"url": url, "title": title},
        )
    )
    document_id: uuid.UUID = rows[0][0]
    return document_id


def _add_chunk(
    database_url: str,
    document_id: uuid.UUID,
    position: int,
    vector: list[float],
    model: str = "voyage-4",
    text: str = "Some text.",
) -> None:
    asyncio.run(
        run_sql(
            database_url,
            """
            INSERT INTO library_chunks
                (document_id, position, heading, text, embedding, embedding_model)
            VALUES (:document_id, :position, 'Overview', :text, CAST(:embedding AS vector), :model)
            """,
            {
                "document_id": document_id,
                "position": position,
                "text": text,
                "embedding": _as_text(vector),
                "model": model,
            },
        )
    )


def _search(
    database_url: str, embedding: list[float], model: str = "voyage-4", limit: int = 5
) -> list[ChunkHit]:
    async def run() -> list[ChunkHit]:
        engine = create_engine(database_url)
        async with create_session_factory(engine)() as session:
            hits = await search_chunks(session, embedding=embedding, model=model, limit=limit)
        await engine.dispose()
        return hits

    return asyncio.run(run())


@pytest.fixture(autouse=True)
def empty_library(database_url: str) -> None:
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))


def test_closest_chunks_come_first(database_url: str) -> None:
    document_id = _add_document(database_url, "https://example.org/a")
    _add_chunk(database_url, document_id, 0, _vector((0, 1.0)), text="far")
    _add_chunk(database_url, document_id, 1, _vector((1, 1.0)), text="exact")
    _add_chunk(database_url, document_id, 2, _vector((1, 1.0), (0, 1.0)), text="near")

    hits = _search(database_url, _vector((1, 1.0)))

    assert [hit.text for hit in hits] == ["exact", "near", "far"]
    assert hits[0].distance == pytest.approx(0.0, abs=1e-6)
    assert hits[0].distance < hits[1].distance < hits[2].distance


def test_limit_is_respected(database_url: str) -> None:
    document_id = _add_document(database_url, "https://example.org/a")
    for position in range(7):
        _add_chunk(database_url, document_id, position, _vector((position, 1.0)))

    assert len(_search(database_url, _vector((0, 1.0)))) == 5
    assert len(_search(database_url, _vector((0, 1.0)), limit=2)) == 2


def test_only_chunks_from_the_current_model_are_searched(database_url: str) -> None:
    document_id = _add_document(database_url, "https://example.org/a")
    _add_chunk(database_url, document_id, 0, _vector((0, 1.0)), model="voyage-4", text="current")
    _add_chunk(database_url, document_id, 1, _vector((0, 1.0)), model="old-model", text="old")

    hits = _search(database_url, _vector((0, 1.0)), model="voyage-4")

    assert [hit.text for hit in hits] == ["current"]


def test_hits_carry_their_page_title_source_and_address(database_url: str) -> None:
    document_id = _add_document(
        database_url, "https://example.org/ra", title="Rheumatoid Arthritis"
    )
    _add_chunk(database_url, document_id, 0, _vector((0, 1.0)), text="Joint pain.")

    [hit] = _search(database_url, _vector((0, 1.0)))

    assert hit.url == "https://example.org/ra"
    assert hit.title == "Rheumatoid Arthritis"
    assert hit.source == "NIAMS"
    assert hit.heading == "Overview"
    assert hit.text == "Joint pain."
    assert isinstance(hit.chunk_id, uuid.UUID)
