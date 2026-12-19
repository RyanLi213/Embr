"""`GET /v1/news/for-you`: the "New for you" cards, picked from the person's own "about
you" answers, on a real Postgres."""

import asyncio
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FakeClerk, run_sql, signed_in

URL = "/v1/news/for-you"

SAVE_ITEM = """
    INSERT INTO library_documents
        (url, kind, source, title, content_hash, summary, news_kind, kept, reason,
         published_on, conditions, joints, topics)
    VALUES
        (:url, 'news', 'Arthritis Foundation', :title, 'hash', 'A short summary.', 'gadget',
         :kept, 'Useful.', current_date - CAST(:days_ago AS integer), :conditions, :joints, :topics)
"""


def _add_item(
    database_url: str,
    url: str,
    days_ago: int = 1,
    kept: bool = True,
    conditions: tuple[str, ...] = (),
    joints: tuple[str, ...] = (),
    topics: tuple[str, ...] = (),
) -> None:
    values: dict[str, Any] = {
        "url": url,
        "title": f"Item {url[-1]}",
        "days_ago": days_ago,
        "kept": kept,
        "conditions": list(conditions),
        "joints": list(joints),
        "topics": list(topics),
    }
    asyncio.run(run_sql(database_url, SAVE_ITEM, values))


def _save_about_you(client: TestClient, headers: dict[str, str], **answers: Any) -> None:
    body = {"condition": "other", "joints": [], "topics": []} | answers
    assert client.put("/v1/me/about-you", json=body, headers=headers).status_code == 200


@pytest.fixture(autouse=True)
def empty_library(database_url: str) -> None:
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))


def test_signed_out_is_refused(client: TestClient) -> None:
    assert client.get(URL).status_code == 401


def test_no_about_you_answers_gives_no_cards(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    _add_item(database_url, "https://a.org/1", topics=("gadgets_tools",))

    response = client.get(URL, headers=signed_in(fake_clerk))

    assert response.status_code == 200
    assert response.json() == []


def test_matching_items_come_back_newest_first_at_most_3(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    headers = signed_in(fake_clerk)
    _save_about_you(client, headers, topics=["gadgets_tools"])
    for number, days_ago in enumerate((5, 1, 3, 2), start=1):
        _add_item(database_url, f"https://a.org/{number}", days_ago, topics=("gadgets_tools",))
    _add_item(database_url, "https://a.org/5", topics=("sleep_energy",))
    _add_item(database_url, "https://a.org/6", kept=False, topics=("gadgets_tools",))

    response = client.get(URL, headers=headers)

    assert response.status_code == 200
    cards = response.json()
    assert [card["url"] for card in cards] == [
        "https://a.org/2",
        "https://a.org/4",
        "https://a.org/3",
    ]
    assert set(cards[0]) == {"title", "summary", "url", "site", "published_on"}
    assert cards[0]["site"] == "Arthritis Foundation"
    assert cards[0]["summary"] == "A short summary."


def test_nothing_about_the_person_is_logged(
    client: TestClient,
    fake_clerk: FakeClerk,
    database_url: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="embr_api")
    headers = signed_in(fake_clerk)
    _save_about_you(client, headers, condition="ra", joints=["knees"], topics=["sleep_energy"])
    _add_item(database_url, "https://a.org/1", joints=("knees",))

    assert len(client.get(URL, headers=headers).json()) == 1

    messages = " ".join(
        record.getMessage() for record in caplog.records if record.name.startswith("embr_api")
    )
    for private in ("knees", "sleep_energy", "user_", "@example.com"):
        assert private not in messages
