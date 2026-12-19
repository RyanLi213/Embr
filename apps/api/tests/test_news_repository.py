"""Saving what the daily job finds, and picking the news for one person, on a real Postgres."""

import asyncio
import datetime as dt
import uuid
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.core.database import create_engine, create_session_factory
from embr_api.news.read import NewsForm, Verdict
from embr_api.repositories.library import search_chunks
from embr_api.repositories.news import (
    NewsPick,
    RunCounts,
    finish_run,
    known_urls,
    news_for_you,
    save_dropped,
    save_news,
    start_run,
)
from embr_api.schemas.about_you import AboutYouAnswers
from tests.conftest import run_sql

TODAY = dt.date(2026, 12, 18)


def _in_session[T](database_url: str, work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    """Runs `work` in one session and commits it."""

    async def run() -> T:
        engine = create_engine(database_url)
        async with create_session_factory(engine)() as session:
            result = await work(session)
            await session.commit()
        await engine.dispose()
        return result

    return asyncio.run(run())


def _verdict(kept: bool = True, **changes: Any) -> Verdict:
    form = NewsForm.model_validate(
        {
            "keep": kept,
            "reason": "Useful.",
            "summary": "A short summary.",
            "published_on": None,
            "kind": "gadget",
            "conditions": [],
            "joints": [],
            "topics": [],
            "claims_cure_or_treatment_change": False,
        }
        | changes
    )
    return Verdict(form, kept, "Useful." if kept else "Not useful.")


def _save(database_url: str, url: str, verdict: Verdict, title: str = "An item") -> None:
    async def work(session: AsyncSession) -> None:
        run_id = await start_run(session, "fixed")
        await save_news(
            session,
            run_id=run_id,
            url=url,
            title=title,
            site="Arthritis Foundation",
            verdict=verdict,
            page_hash="hash",
        )

    _in_session(database_url, work)


def _picks(database_url: str, condition: str = "other", **lists: list[str]) -> list[NewsPick]:
    about_you = AboutYouAnswers.model_validate(
        {
            "condition": condition,
            "joints": lists.get("joints", []),
            "topics": lists.get("topics", []),
        }
    )
    return _in_session(database_url, lambda session: news_for_you(session, about_you, TODAY))


@pytest.fixture(autouse=True)
def empty_tables(database_url: str) -> None:
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))
    asyncio.run(run_sql(database_url, "DELETE FROM collection_runs"))


def test_known_urls_finds_kept_dropped_and_failed_items(database_url: str) -> None:
    _save(database_url, "https://a.org/kept", _verdict(kept=True))
    _save(database_url, "https://a.org/dropped", _verdict(kept=False))

    async def drop_failed(session: AsyncSession) -> None:
        run_id = await start_run(session, "fixed")
        await save_dropped(
            session,
            run_id=run_id,
            url="https://a.org/failed",
            title="Failed",
            site="Arthritis Foundation",
            reason="couldn't download",
        )

    _in_session(database_url, drop_failed)

    urls = [
        "https://a.org/kept",
        "https://a.org/dropped",
        "https://a.org/failed",
        "https://a.org/new",
    ]
    found = _in_session(database_url, lambda session: known_urls(session, urls))

    assert found == {"https://a.org/kept", "https://a.org/dropped", "https://a.org/failed"}


def test_a_saved_item_keeps_the_form(database_url: str) -> None:
    verdict = _verdict(
        published_on="2026-12-15",
        kind="research",
        conditions=["ra"],
        joints=["hands_wrists"],
        topics=["research_news"],
    )
    _save(database_url, "https://a.org/item", verdict)

    rows = asyncio.run(
        run_sql(
            database_url,
            "SELECT kind, source, summary, news_kind, kept, reason, published_on, conditions,"
            " joints, topics, run_id IS NOT NULL FROM library_documents",
        )
    )

    assert rows == [
        (
            "news",
            "Arthritis Foundation",
            "A short summary.",
            "research",
            True,
            "Useful.",
            dt.date(2026, 12, 15),
            ["ra"],
            ["hands_wrists"],
            ["research_news"],
            True,
        )
    ]


def test_a_finished_run_has_its_counts(database_url: str) -> None:
    async def work(session: AsyncSession) -> uuid.UUID:
        run_id = await start_run(session, "fixed")
        counts = RunCounts(
            searches=10,
            found=14,
            new=9,
            kept=4,
            dropped=5,
            input_tokens=90_000,
            output_tokens=4_000,
            cost_dollars=0.1234,
        )
        await finish_run(session, run_id, counts, "one topic failed")
        return run_id

    run_id = _in_session(database_url, work)

    rows = asyncio.run(
        run_sql(
            database_url,
            "SELECT searches, found, new, kept, dropped, input_tokens, output_tokens,"
            " cost_dollars, error, finished_at IS NOT NULL FROM collection_runs WHERE id = :id",
            {"id": run_id},
        )
    )
    assert rows == [(10, 14, 9, 4, 5, 90_000, 4_000, Decimal("0.1234"), "one topic failed", True)]


def test_a_dropped_item_is_never_picked(database_url: str) -> None:
    _save(database_url, "https://a.org/dropped", _verdict(kept=False, topics=["gadgets_tools"]))

    assert _picks(database_url, topics=["gadgets_tools"]) == []


def test_an_item_from_15_days_ago_is_not_picked(database_url: str) -> None:
    _save(
        database_url,
        "https://a.org/old",
        _verdict(topics=["gadgets_tools"], published_on="2026-12-03"),
    )
    _save(
        database_url,
        "https://a.org/new",
        _verdict(topics=["gadgets_tools"], published_on="2026-12-04"),
    )

    assert [pick.url for pick in _picks(database_url, topics=["gadgets_tools"])] == [
        "https://a.org/new"
    ]


def test_an_item_without_a_date_counts_from_when_it_was_found(database_url: str) -> None:
    _save(database_url, "https://a.org/found-today", _verdict(topics=["gadgets_tools"]))
    _save(database_url, "https://a.org/found-long-ago", _verdict(topics=["gadgets_tools"]))
    asyncio.run(
        run_sql(
            database_url,
            "UPDATE library_documents SET created_at = now() - interval '30 days'"
            " WHERE url = 'https://a.org/found-long-ago'",
        )
    )

    today = dt.datetime.now(dt.UTC).date()
    about_you = AboutYouAnswers.model_validate(
        {"condition": "other", "joints": [], "topics": ["gadgets_tools"]}
    )
    picks = _in_session(database_url, lambda session: news_for_you(session, about_you, today))

    assert [pick.url for pick in picks] == ["https://a.org/found-today"]


def test_more_matches_come_first_then_newest(database_url: str) -> None:
    _save(
        database_url,
        "https://a.org/one-newer",
        _verdict(topics=["gadgets_tools"], published_on="2026-12-17"),
    )
    _save(
        database_url,
        "https://a.org/two",
        _verdict(topics=["gadgets_tools", "research_news"], published_on="2026-12-10"),
    )
    _save(
        database_url,
        "https://a.org/one-older",
        _verdict(topics=["gadgets_tools"], published_on="2026-12-12"),
    )

    picks = _picks(database_url, topics=["gadgets_tools", "research_news"])

    assert [pick.url for pick in picks] == [
        "https://a.org/two",
        "https://a.org/one-newer",
        "https://a.org/one-older",
    ]


def test_at_most_3_are_picked(database_url: str) -> None:
    for number in range(5):
        _save(database_url, f"https://a.org/{number}", _verdict(joints=["knees"]))

    assert len(_picks(database_url, joints=["knees"])) == 3


def test_both_matches_an_oa_item(database_url: str) -> None:
    _save(database_url, "https://a.org/oa", _verdict(conditions=["oa"]))

    assert [pick.url for pick in _picks(database_url, condition="both")] == ["https://a.org/oa"]
    assert _picks(database_url, condition="ra") == []


def test_a_pick_has_what_the_card_shows(database_url: str) -> None:
    _save(
        database_url,
        "https://a.org/opener",
        _verdict(joints=["hands_wrists"], published_on="2026-12-17"),
        title="A new jar opener",
    )

    assert _picks(database_url, joints=["hands_wrists"]) == [
        NewsPick(
            title="A new jar opener",
            summary="A short summary.",
            url="https://a.org/opener",
            site="Arthritis Foundation",
            published_on=dt.date(2026, 12, 17),
        )
    ]


def test_nothing_in_common_picks_nothing(database_url: str) -> None:
    _save(database_url, "https://a.org/item", _verdict(conditions=["ra"], joints=["knees"]))

    assert _picks(database_url, condition="oa", joints=["hips"], topics=["sleep_energy"]) == []


def test_the_chat_search_ignores_news(database_url: str) -> None:
    _save(database_url, "https://a.org/news", _verdict())
    rows = asyncio.run(run_sql(database_url, "SELECT id FROM library_documents"))
    vector = "[" + ",".join(["0.1"] * 1024) + "]"
    asyncio.run(
        run_sql(
            database_url,
            "INSERT INTO library_chunks (document_id, position, heading, text, embedding,"
            " embedding_model) VALUES (:id, 0, 'Overview', 'News text.',"
            " CAST(:embedding AS vector), 'voyage-4')",
            {"id": rows[0][0], "embedding": vector},
        )
    )

    hits = _in_session(
        database_url,
        lambda session: search_chunks(session, embedding=[0.1] * 1024, model="voyage-4"),
    )

    assert hits == []
