"""The news columns and the `collection_runs` table, tested straight on a real Postgres.

News found by the daily job sits in `library_documents` next to the guides, with
a short summary, what kind of item it is, whether it was kept, and why. Each
daily run is one row in `collection_runs`.
"""

import asyncio
import uuid
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from tests.conftest import API_ROOT, run_sql

SAVE_ITEM = """
    INSERT INTO library_documents
        (url, kind, source, title, content_hash, summary, news_kind, kept, reason, run_id)
    VALUES
        (:url, :kind, 'Arthritis Society', 'A new jar opener', 'abc123',
         :summary, :news_kind, :kept, :reason, :run_id)
    RETURNING id
"""

NEWS: dict[str, Any] = {
    "kind": "news",
    "summary": "A jar opener that needs less grip.",
    "news_kind": "gadget",
    "kept": True,
    "reason": "New and useful for sore hands.",
}
GUIDE: dict[str, Any] = dict.fromkeys(("summary", "news_kind", "kept", "reason")) | {
    "kind": "guide"
}


def _start_run(database_url: str) -> uuid.UUID:
    rows = asyncio.run(
        run_sql(database_url, "INSERT INTO collection_runs (kind) VALUES ('fixed') RETURNING id")
    )
    run_id: uuid.UUID = rows[0][0]
    return run_id


def _save_item(
    database_url: str, url: str = "https://example.org/news", **fields: Any
) -> uuid.UUID:
    values = {"url": url, "run_id": None} | fields
    rows = asyncio.run(run_sql(database_url, SAVE_ITEM, values))
    item_id: uuid.UUID = rows[0][0]
    return item_id


@pytest.fixture(autouse=True)
def empty_tables(database_url: str) -> None:
    """Every test starts with no library pages and no runs."""
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))
    asyncio.run(run_sql(database_url, "DELETE FROM collection_runs"))


def test_news_without_a_summary_is_refused(database_url: str) -> None:
    with pytest.raises(IntegrityError, match="library_documents_news_fields_check"):
        _save_item(database_url, **(NEWS | {"summary": None}))


def test_a_guide_needs_none_of_the_news_fields(database_url: str) -> None:
    _save_item(database_url, **GUIDE)

    rows = asyncio.run(run_sql(database_url, "SELECT count(*) FROM library_documents"))
    assert rows == [(1,)]


def test_news_kind_must_be_one_of_the_four(database_url: str) -> None:
    with pytest.raises(IntegrityError, match="library_documents_news_kind_check"):
        _save_item(database_url, **(NEWS | {"news_kind": "blog"}))


def test_a_run_kind_must_be_fixed_or_agent(database_url: str) -> None:
    with pytest.raises(IntegrityError, match="collection_runs_kind_check"):
        asyncio.run(run_sql(database_url, "INSERT INTO collection_runs (kind) VALUES ('daily')"))


def test_a_new_run_starts_with_zero_counts(database_url: str) -> None:
    run_id = _start_run(database_url)

    rows = asyncio.run(
        run_sql(
            database_url,
            "SELECT searches, found, new, kept, dropped, input_tokens, output_tokens,"
            " cost_dollars, finished_at, error, started_at IS NOT NULL"
            " FROM collection_runs WHERE id = :id",
            {"id": run_id},
        )
    )
    assert rows == [(0, 0, 0, 0, 0, 0, 0, 0, None, None, True)]


def test_deleting_a_run_keeps_its_items(database_url: str) -> None:
    run_id = _start_run(database_url)
    item_id = _save_item(database_url, **(NEWS | {"run_id": run_id}))

    asyncio.run(run_sql(database_url, "DELETE FROM collection_runs WHERE id = :id", {"id": run_id}))

    rows = asyncio.run(
        run_sql(
            database_url, "SELECT run_id FROM library_documents WHERE id = :id", {"id": item_id}
        )
    )
    assert rows == [(None,)]


def test_the_news_migration_downgrades_cleanly(database_url: str) -> None:
    alembic_config = Config(str(API_ROOT / "alembic.ini"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)

    command.downgrade(alembic_config, "0006")
    try:
        tables = asyncio.run(run_sql(database_url, "SELECT to_regclass('collection_runs') IS NULL"))
        columns = asyncio.run(
            run_sql(
                database_url,
                "SELECT count(*) FROM information_schema.columns"
                " WHERE table_name = 'library_documents' AND column_name = 'summary'",
            )
        )
    finally:
        command.upgrade(alembic_config, "head")

    assert tables == [(True,)]
    assert columns == [(0,)]
