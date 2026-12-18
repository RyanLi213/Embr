"""The chat's daily limit: when each person asked a question, and nothing else.

`chat_questions` keeps only who asked and when, never what. These tests run on a
real, throwaway Postgres.
"""

import asyncio
import datetime as dt
import uuid

import pytest

from embr_api.core.database import create_engine, create_session_factory
from embr_api.repositories.chat_questions import QuestionCount, count_and_record
from tests.conftest import run_sql

NOW = dt.datetime(2026, 12, 17, 12, 0, tzinfo=dt.UTC)


@pytest.fixture
def person(database_url: str) -> uuid.UUID:
    """An empty database with one person in it. Gives their id."""
    asyncio.run(run_sql(database_url, "DELETE FROM users"))
    rows = asyncio.run(
        run_sql(database_url, "INSERT INTO users (clerk_id) VALUES ('user_alex') RETURNING id")
    )
    person_id: uuid.UUID = rows[0][0]
    return person_id


def _asked(database_url: str, user_id: uuid.UUID, hours_ago: float) -> None:
    """Pretends the person asked a question `hours_ago` hours before NOW."""
    asyncio.run(
        run_sql(
            database_url,
            "INSERT INTO chat_questions (user_id, asked_at) VALUES (:user_id, :asked_at)",
            {"user_id": user_id, "asked_at": NOW - dt.timedelta(hours=hours_ago)},
        )
    )


def _times(database_url: str, user_id: uuid.UUID) -> list[dt.datetime]:
    rows = asyncio.run(
        run_sql(
            database_url,
            "SELECT asked_at FROM chat_questions WHERE user_id = :user_id ORDER BY asked_at",
            {"user_id": user_id},
        )
    )
    return [row[0] for row in rows]


def _count_and_record(database_url: str, user_id: uuid.UUID, limit: int = 3) -> QuestionCount:
    async def run() -> QuestionCount:
        engine = create_engine(database_url)
        async with create_session_factory(engine)() as session:
            count = await count_and_record(session, user_id=user_id, limit=limit, now=NOW)
            await session.commit()
        await engine.dispose()
        return count

    return asyncio.run(run())


def test_a_question_time_is_recorded(database_url: str, person: uuid.UUID) -> None:
    _asked(database_url, person, hours_ago=1)

    assert _times(database_url, person) == [NOW - dt.timedelta(hours=1)]


def test_question_times_are_deleted_with_the_person(database_url: str, person: uuid.UUID) -> None:
    _asked(database_url, person, hours_ago=1)

    asyncio.run(run_sql(database_url, "DELETE FROM users WHERE id = :id", {"id": person}))

    assert asyncio.run(run_sql(database_url, "SELECT count(*) FROM chat_questions")) == [(0,)]


def test_the_table_has_no_place_for_text(database_url: str) -> None:
    rows = asyncio.run(
        run_sql(
            database_url,
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_name = 'chat_questions' ORDER BY column_name
            """,
        )
    )

    assert [row[0] for row in rows] == ["asked_at", "id", "user_id"]


def test_under_the_limit_records_and_counts_down(database_url: str, person: uuid.UUID) -> None:
    counts = [_count_and_record(database_url, person, limit=3) for _ in range(3)]

    assert counts == [
        QuestionCount(allowed=True, left=2, retry_in_hours=None),
        QuestionCount(allowed=True, left=1, retry_in_hours=None),
        QuestionCount(allowed=True, left=0, retry_in_hours=None),
    ]
    assert _times(database_url, person) == [NOW, NOW, NOW]


def test_at_the_limit_nothing_is_recorded(database_url: str, person: uuid.UUID) -> None:
    for hours_ago in (3, 2, 1):
        _asked(database_url, person, hours_ago)

    count = _count_and_record(database_url, person, limit=3)

    assert count.allowed is False
    assert count.left == 0
    assert len(_times(database_url, person)) == 3


def test_retry_in_hours_comes_from_the_oldest_question(
    database_url: str, person: uuid.UUID
) -> None:
    # The oldest turns 24 hours old in 3.5 hours: "about 4 hours"
    for hours_ago in (20.5, 10, 1):
        _asked(database_url, person, hours_ago)

    assert _count_and_record(database_url, person, limit=3).retry_in_hours == 4


def test_retry_in_hours_is_at_least_1(database_url: str, person: uuid.UUID) -> None:
    for hours_ago in (23.99, 10, 1):
        _asked(database_url, person, hours_ago)

    assert _count_and_record(database_url, person, limit=3).retry_in_hours == 1


def test_questions_older_than_24_hours_dont_count_and_are_deleted(
    database_url: str, person: uuid.UUID
) -> None:
    for hours_ago in (30, 25, 24.5):
        _asked(database_url, person, hours_ago)

    count = _count_and_record(database_url, person, limit=3)

    assert count == QuestionCount(allowed=True, left=2, retry_in_hours=None)
    assert _times(database_url, person) == [NOW]


def test_other_peoples_questions_dont_count(database_url: str, person: uuid.UUID) -> None:
    rows = asyncio.run(
        run_sql(database_url, "INSERT INTO users (clerk_id) VALUES ('user_sam') RETURNING id")
    )
    for hours_ago in (3, 2, 1):
        _asked(database_url, rows[0][0], hours_ago)

    assert _count_and_record(database_url, person, limit=3).left == 2
