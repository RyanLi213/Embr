"""The library tables' own rules, tested straight on a real, throwaway Postgres.

`library_documents` holds one row per trusted page; `library_chunks` holds the
small pieces each page is cut into, with the numbers (embedding) search uses.
"""

import asyncio
import uuid

import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError

from tests.conftest import run_sql

SAVE_DOCUMENT = """
    INSERT INTO library_documents (url, kind, source, title, content_hash)
    VALUES (:url, :kind, 'NIAMS', 'Arthritis', 'abc123')
    RETURNING id
"""

SAVE_CHUNK = """
    INSERT INTO library_chunks
        (document_id, position, heading, text, embedding, embedding_model)
    VALUES
        (:document_id, :position, 'Overview', 'Some text.', CAST(:embedding AS vector), 'voyage-4')
"""


def _vector(size: int) -> str:
    """A vector written the way pgvector reads it as text, e.g. "[0.1,0.1,0.1]"."""
    return "[" + ",".join(["0.1"] * size) + "]"


def _save_document(
    database_url: str, url: str = "https://example.org/a", kind: str = "guide"
) -> uuid.UUID:
    rows = asyncio.run(run_sql(database_url, SAVE_DOCUMENT, {"url": url, "kind": kind}))
    document_id: uuid.UUID = rows[0][0]
    return document_id


def _save_chunk(
    database_url: str, document_id: uuid.UUID, position: int, dimensions: int = 1024
) -> None:
    asyncio.run(
        run_sql(
            database_url,
            SAVE_CHUNK,
            {"document_id": document_id, "position": position, "embedding": _vector(dimensions)},
        )
    )


@pytest.fixture(autouse=True)
def empty_library(database_url: str) -> None:
    """Every test starts with an empty library."""
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))


def test_chunks_are_deleted_with_their_document(database_url: str) -> None:
    document_id = _save_document(database_url)
    _save_chunk(database_url, document_id, position=0)
    _save_chunk(database_url, document_id, position=1)

    asyncio.run(
        run_sql(database_url, "DELETE FROM library_documents WHERE id = :id", {"id": document_id})
    )

    rows = asyncio.run(run_sql(database_url, "SELECT count(*) FROM library_chunks"))
    assert rows == [(0,)]


def test_a_page_address_is_saved_once(database_url: str) -> None:
    _save_document(database_url, url="https://example.org/same")

    with pytest.raises(IntegrityError, match="library_documents_url_key"):
        _save_document(database_url, url="https://example.org/same")


def test_kind_must_be_guide_or_news(database_url: str) -> None:
    with pytest.raises(IntegrityError, match="library_documents_kind_check"):
        _save_document(database_url, kind="blog")


def test_embeddings_must_have_1024_numbers(database_url: str) -> None:
    document_id = _save_document(database_url)

    with pytest.raises(DBAPIError, match="expected 1024 dimensions"):
        _save_chunk(database_url, document_id, position=0, dimensions=3)


def test_the_embedding_index_uses_cosine_distance(database_url: str) -> None:
    rows = asyncio.run(
        run_sql(
            database_url,
            "SELECT indexdef FROM pg_indexes WHERE indexname = 'library_chunks_embedding_idx'",
        )
    )

    assert len(rows) == 1
    assert "hnsw" in rows[0][0]
    assert "vector_cosine_ops" in rows[0][0]
