"""Fake mode (`EMBR_AI_MODE=fake`): the chat runs with no Claude or Voyage key, answering
from one made-up test page. The end-to-end test and trying the chat on a laptop use it."""

import asyncio
import os
import subprocess
import sys
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from embr_api.chat import fake_library
from embr_api.core.auth import get_token_verifier
from embr_api.core.config import Settings
from embr_api.main import create_app
from tests.conftest import API_ROOT, TEST_ISSUER, FakeClerk, read_events, run_sql, signed_in

TEST_PAGE = {
    "title": "Living with arthritis (test page)",
    "source": "Embr test page",
    "url": "https://example.org/embr-test-guide",
}
TEST_PAGE_TEXT = (
    "Warm water, gentle hand exercises and a jar opener can make stiff hands easier in the morning."
)


def _pages(database_url: str) -> int:
    rows = asyncio.run(
        run_sql(
            database_url,
            "SELECT count(*) FROM library_documents WHERE url = :url",
            {"url": TEST_PAGE["url"]},
        )
    )
    count: int = rows[0][0]
    return count


@pytest.fixture
def empty_library(database_url: str) -> None:
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))


@pytest.fixture
def fake_mode(
    database_url: str, fake_clerk: FakeClerk, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """The app in fake mode, after the test page command has run (twice: safe to repeat)."""
    settings = Settings(
        _env_file=None, database_url=database_url, clerk_issuer=TEST_ISSUER, ai_mode="fake"
    )
    monkeypatch.setattr(fake_library, "get_settings", lambda: settings)
    assert fake_library.main() == 0
    assert fake_library.main() == 0
    asyncio.run(run_sql(database_url, "DELETE FROM users"))

    app = create_app(settings)
    app.dependency_overrides[get_token_verifier] = fake_clerk.verifier
    with TestClient(app) as client:
        yield client


def _ask(client: TestClient, fake_clerk: FakeClerk, question: str) -> list[dict[str, object]]:
    response = client.post(
        "/v1/chat",
        json={"messages": [{"role": "user", "content": question}]},
        headers=signed_in(fake_clerk),
    )
    return read_events(response)


@pytest.mark.usefixtures("empty_library")
def test_fake_mode_answers_from_the_test_page(
    fake_mode: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    events = _ask(fake_mode, fake_clerk, "What helps stiff hands?")

    assert events == [
        {"type": "remaining", "left": 29},
        {"type": "text", "text": "From the guides: "},
        {"type": "text", "text": TEST_PAGE_TEXT},
        {"type": "sources", "sources": [TEST_PAGE]},
        {"type": "done"},
    ]
    assert _pages(database_url) == 1


@pytest.mark.usefixtures("empty_library")
def test_fake_mode_gives_the_fixed_reply_for_dose_questions(
    fake_mode: TestClient, fake_clerk: FakeClerk
) -> None:
    events = _ask(fake_mode, fake_clerk, "Should I change my methotrexate dose?")

    assert events == [
        {"type": "remaining", "left": 29},
        {"type": "fixed", "reason": "medical", "retry_in_hours": None},
        {"type": "done"},
    ]


@pytest.mark.usefixtures("empty_library")
def test_the_test_page_command_refuses_outside_fake_mode(database_url: str) -> None:
    result = subprocess.run(  # noqa: S603 (runs this project's own command)
        [sys.executable, "-m", "embr_api.chat.fake_library"],
        cwd=API_ROOT,
        env={**os.environ, "EMBR_AI_MODE": "real", "EMBR_DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert result.returncode == 1
    assert "EMBR_AI_MODE=fake" in result.stderr
    assert _pages(database_url) == 0


@pytest.mark.usefixtures("empty_library")
def test_fake_mode_has_a_news_item_for_people_with_oa(
    fake_mode: TestClient, fake_clerk: FakeClerk
) -> None:
    headers = signed_in(fake_clerk)
    saved = fake_mode.put(
        "/v1/me/about-you", json={"condition": "oa", "joints": [], "topics": []}, headers=headers
    )
    assert saved.status_code == 200

    cards = fake_mode.get("/v1/news/for-you", headers=headers).json()

    assert [card["url"] for card in cards] == [fake_library.TEST_NEWS_URL]
    assert cards[0]["site"] == "Embr test page"
