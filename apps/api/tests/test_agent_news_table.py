"""The `agent_news_items` table, tested straight on a real Postgres.

The agent version of the daily job (step 3) saves what it picks here, apart from
the library, so no one ever sees it. Each item belongs to one agent run.
"""

import asyncio
import datetime as dt
import uuid
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from tests.conftest import API_ROOT, run_sql

OPENER = "https://creakyjoints.org/news/opener"
SAVE_ITEM = """
    INSERT INTO agent_news_items (run_id, url, title, site, summary, news_kind)
    VALUES (:run_id, :url, 'A new jar opener', 'CreakyJoints',
            'A jar opener that needs less grip.', :news_kind)
"""


def _start_run(database_url: str) -> uuid.UUID:
    rows = asyncio.run(
        run_sql(database_url, "INSERT INTO collection_runs (kind) VALUES ('agent') RETURNING id")
    )
    run_id: uuid.UUID = rows[0][0]
    return run_id


def _save(
    database_url: str, run_id: uuid.UUID, url: str = OPENER, news_kind: str = "gadget"
) -> None:
    params = {"run_id": run_id, "url": url, "news_kind": news_kind}
    asyncio.run(run_sql(database_url, SAVE_ITEM, params))


def _items(database_url: str) -> list[tuple[Any, ...]]:
    return asyncio.run(
        run_sql(
            database_url,
            "SELECT url, conditions, joints, topics, published_on, created_at"
            " FROM agent_news_items",
        )
    )


@pytest.fixture(autouse=True)
def empty_tables(database_url: str) -> None:
    """Every test starts with no runs (and so no agent items)."""
    asyncio.run(run_sql(database_url, "DELETE FROM agent_news_items"))
    asyncio.run(run_sql(database_url, "DELETE FROM collection_runs"))


def test_an_item_starts_with_no_tags_and_no_date(database_url: str) -> None:
    _save(database_url, _start_run(database_url))

    [(url, conditions, joints, topics, published_on, created_at)] = _items(database_url)
    assert url == OPENER
    assert (conditions, joints, topics) == ([], [], [])
    assert published_on is None
    assert isinstance(created_at, dt.datetime)


def test_the_same_address_twice_in_one_run_is_refused(database_url: str) -> None:
    run_id = _start_run(database_url)
    _save(database_url, run_id)

    with pytest.raises(IntegrityError, match="agent_news_items_run_id_url_key"):
        _save(database_url, run_id)


def test_the_same_address_in_two_runs_is_allowed(database_url: str) -> None:
    _save(database_url, _start_run(database_url))
    _save(database_url, _start_run(database_url))

    assert len(_items(database_url)) == 2


def test_deleting_the_run_deletes_its_items(database_url: str) -> None:
    run_id = _start_run(database_url)
    _save(database_url, run_id)

    asyncio.run(run_sql(database_url, "DELETE FROM collection_runs WHERE id = :id", {"id": run_id}))

    assert _items(database_url) == []


def test_an_item_must_be_one_of_the_four_kinds(database_url: str) -> None:
    with pytest.raises(IntegrityError, match="agent_news_items_news_kind_check"):
        _save(database_url, _start_run(database_url), news_kind="video")


def test_an_item_needs_a_run(database_url: str) -> None:
    with pytest.raises(IntegrityError, match="agent_news_items_run_id_fkey"):
        _save(database_url, uuid.uuid4())


def test_the_agent_migration_downgrades_cleanly(database_url: str) -> None:
    alembic_config = Config(str(API_ROOT / "alembic.ini"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)

    command.downgrade(alembic_config, "0007")
    try:
        gone = asyncio.run(run_sql(database_url, "SELECT to_regclass('agent_news_items') IS NULL"))
    finally:
        command.upgrade(alembic_config, "head")

    assert gone == [(True,)]
