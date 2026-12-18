"""The about_you table's own rules, tested straight on a real, throwaway Postgres.

The API checks every rule first. These tests prove the database also refuses
bad answers, as a second safety net if the API ever has a bug.
"""

import asyncio
import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from tests.conftest import run_sql

SAVE_ABOUT_YOU = """
    INSERT INTO about_you (user_id, condition, joints, topics)
    VALUES (:user_id, :condition, :joints, :topics)
"""


@pytest.fixture
def person(database_url: str) -> uuid.UUID:
    """An empty database with one person in it. Gives their id."""
    asyncio.run(run_sql(database_url, "DELETE FROM users"))
    rows = asyncio.run(
        run_sql(database_url, "INSERT INTO users (clerk_id) VALUES ('user_alex') RETURNING id")
    )
    person_id: uuid.UUID = rows[0][0]
    return person_id


def _save(
    database_url: str,
    user_id: uuid.UUID,
    condition: str = "ra",
    joints: list[str] | None = None,
    topics: list[str] | None = None,
) -> None:
    asyncio.run(
        run_sql(
            database_url,
            SAVE_ABOUT_YOU,
            {
                "user_id": user_id,
                "condition": condition,
                "joints": joints if joints is not None else ["hands_wrists", "knees"],
                "topics": topics if topics is not None else [],
            },
        )
    )


def test_good_answers_are_saved(database_url: str, person: uuid.UUID) -> None:
    _save(database_url, person)

    rows = asyncio.run(run_sql(database_url, "SELECT condition, joints, topics FROM about_you"))
    assert rows == [("ra", ["hands_wrists", "knees"], [])]


def test_one_row_per_person(database_url: str, person: uuid.UUID) -> None:
    _save(database_url, person)

    with pytest.raises(IntegrityError, match="about_you_pkey"):
        _save(database_url, person, condition="oa")


def test_condition_must_be_a_known_value(database_url: str, person: uuid.UUID) -> None:
    with pytest.raises(IntegrityError, match="about_you_condition_check"):
        _save(database_url, person, condition="lupus")


@pytest.mark.parametrize(
    ("field", "values", "check"),
    [
        ("joints", ["elbows", "toes"], "about_you_joints_check"),
        ("topics", ["diet"], "about_you_topics_check"),
    ],
)
def test_joints_and_topics_must_be_known_values(
    database_url: str, person: uuid.UUID, field: str, values: list[str], check: str
) -> None:
    with pytest.raises(IntegrityError, match=check):
        if field == "joints":
            _save(database_url, person, joints=values)
        else:
            _save(database_url, person, topics=values)


def test_answers_are_deleted_with_the_person(database_url: str, person: uuid.UUID) -> None:
    _save(database_url, person)

    asyncio.run(run_sql(database_url, "DELETE FROM users WHERE id = :id", {"id": person}))

    assert asyncio.run(run_sql(database_url, "SELECT count(*) FROM about_you")) == [(0,)]
