"""The daily job from start to end, on a real Postgres, with pretend search, reading and
downloads, so it costs nothing and touches no website."""

import asyncio
import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from embr_api.chat.fakes import FakeReader, FakeSearcher
from embr_api.core.config import Settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.news import collect as collect_module
from embr_api.news.collect import collect, run_job
from embr_api.news.fetch import Download, DownloadRefusedError
from embr_api.news.read import NewsForm
from embr_api.news.search import Found
from embr_api.news.sources import SearchTopic
from embr_api.repositories.news import RunCounts
from tests.conftest import run_sql

TODAY = dt.date(2026, 12, 18)
GADGETS = SearchTopic("arthritis gadgets", ("gadgets_tools",))
SLEEP = SearchTopic("arthritis sleep", ("sleep_energy",))
OPENER = Found("https://www.arthritis.org/news/opener", "A jar opener", None)
PILLOW = Found("https://www.arthritis.org/news/pillow", "A better pillow", None)
WORDS = " ".join(["word"] * 100)


def _page(title: str) -> str:
    return f"<html><body><article><h1>{title}</h1><p>{WORDS}</p></article></body></html>"


def _download(pages: dict[str, str | Exception] | None = None) -> Download:
    """Every address gives a normal article unless `pages` says otherwise."""

    async def download(url: str) -> str:
        page = (pages or {}).get(url, _page("An article"))
        if isinstance(page, Exception):
            raise page
        return page

    return download


def _collect(
    database_url: str,
    searcher: FakeSearcher,
    reader: FakeReader | None = None,
    download: Download | None = None,
    cost_limit: float = 0.50,
) -> RunCounts:
    async def run() -> RunCounts:
        engine = create_engine(database_url)
        try:
            return await collect(
                create_session_factory(engine),
                searcher,
                reader or FakeReader(),
                download or _download(),
                TODAY,
                topics=(GADGETS, SLEEP),
                cost_limit=cost_limit,
            )
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _items(database_url: str) -> list[tuple[Any, ...]]:
    return asyncio.run(
        run_sql(
            database_url,
            "SELECT url, kept, reason, topics FROM library_documents"
            " WHERE kind = 'news' ORDER BY url",
        )
    )


def _runs(database_url: str) -> list[tuple[Any, ...]]:
    return asyncio.run(
        run_sql(
            database_url,
            "SELECT searches, found, new, kept, dropped, input_tokens, output_tokens,"
            " cost_dollars, error, finished_at IS NOT NULL FROM collection_runs",
        )
    )


@pytest.fixture(autouse=True)
def empty_tables(database_url: str) -> None:
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))
    asyncio.run(run_sql(database_url, "DELETE FROM collection_runs"))


def test_an_address_two_topics_find_is_read_once(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: [OPENER, PILLOW]})
    reader = FakeReader()

    counts = _collect(database_url, searcher, reader)

    assert searcher.calls == [GADGETS.query, SLEEP.query]
    assert reader.calls == [OPENER.url, PILLOW.url]
    assert (counts.found, counts.new, counts.kept) == (3, 2, 2)


def test_an_address_saved_on_an_earlier_day_is_not_read_again(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: []})
    _collect(database_url, searcher)
    reader = FakeReader()

    counts = _collect(database_url, searcher, reader)

    assert reader.calls == []
    assert (counts.found, counts.new) == (1, 0)


def test_one_topic_failing_is_noted_and_the_other_still_runs(database_url: str) -> None:
    searcher = FakeSearcher({SLEEP.query: [PILLOW]}, failing=[GADGETS.query])

    counts = _collect(database_url, searcher)

    assert counts.notes == ["arthritis gadgets: search failed (APIConnectionError)"]
    assert [row[0] for row in _items(database_url)] == [PILLOW.url]


def test_a_refused_download_is_saved_as_dropped(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: []})
    download = _download({OPENER.url: DownloadRefusedError("points to a private address")})

    counts = _collect(database_url, searcher, download=download)

    assert _items(database_url) == [(OPENER.url, False, "couldn't download", [])]
    assert (counts.kept, counts.dropped) == (0, 1)


def test_a_page_without_an_article_is_saved_as_dropped(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: []})
    download = _download({OPENER.url: "<html><body><p>Page not found.</p></body></html>"})

    _collect(database_url, searcher, download=download)

    assert _items(database_url) == [(OPENER.url, False, "couldn't read the page", [])]


def test_a_failed_read_is_noted_and_left_for_tomorrow(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: []})

    counts = _collect(database_url, searcher, FakeReader({OPENER.url: None}))

    assert _items(database_url) == []
    assert counts.notes == ["1 page couldn't be read by Claude"]


def test_a_kept_item_gets_the_topics_it_was_searched_for(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: []})

    _collect(database_url, searcher)

    assert _items(database_url) == [
        (OPENER.url, True, "The fake reader keeps everything.", ["gadgets_tools"])
    ]


def test_the_run_is_saved_with_its_counts_and_cost(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: [PILLOW]})

    counts = _collect(database_url, searcher)

    # 2 searches at $0.01, plus 2 x 1,000 search and 2 x 500 reading tokens at $0.10 per
    # million in, and 2 x 20 and 2 x 80 out at $0.50 per million
    assert counts.cost_dollars == pytest.approx(0.0204)
    assert _runs(database_url) == [(2, 2, 2, 2, 0, 3000, 200, Decimal("0.0204"), None, True)]


def test_past_the_cost_limit_it_stops_and_says_so(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: [PILLOW]})
    reader = FakeReader()

    counts = _collect(database_url, searcher, reader, cost_limit=0.015)

    assert searcher.calls == [GADGETS.query, SLEEP.query]
    assert reader.calls == []
    assert counts.notes == ["stopped at the cost limit ($0.0202 of $0.0150)"]
    assert _runs(database_url)[0][8] == "stopped at the cost limit ($0.0202 of $0.0150)"


def test_the_job_fails_when_no_topic_could_be_searched(database_url: str) -> None:
    searcher = FakeSearcher(failing=[GADGETS.query, SLEEP.query])
    settings = Settings(_env_file=None, database_url=database_url, ai_mode="fake")

    code = asyncio.run(
        run_job(settings, searcher, FakeReader(), _download(), TODAY, topics=(GADGETS, SLEEP))
    )

    assert code == 1


def test_the_job_fails_when_the_database_does_not_answer() -> None:
    settings = Settings(
        _env_file=None, database_url="postgresql+asyncpg://embr:embr@localhost:1/embr"
    )

    code = asyncio.run(run_job(settings, FakeSearcher(), FakeReader(), _download(), TODAY))

    assert code == 1


def test_main_runs_the_whole_job_in_fake_mode(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(_env_file=None, database_url=database_url, ai_mode="fake")
    monkeypatch.setattr(collect_module, "get_settings", lambda: settings)

    assert collect_module.main() == 0
    assert len(_items(database_url)) == 10


def test_main_needs_anthropic_s_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        collect_module, "get_settings", lambda: Settings(_env_file=None, anthropic_api_key=None)
    )

    assert collect_module.main() == 2
    assert "EMBR_ANTHROPIC_API_KEY isn't set" in capsys.readouterr().out


def test_the_cost_limit_can_stop_the_searches_too(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: [PILLOW]})

    counts = _collect(database_url, searcher, cost_limit=0.005)

    assert searcher.calls == [GADGETS.query]
    assert counts.notes == ["stopped at the cost limit ($0.0101 of $0.0050)"]


def test_an_item_claude_drops_is_saved_as_dropped(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: []})
    form = NewsForm(
        keep=False,
        reason="An advert.",
        summary="A shop page.",
        published_on=None,
        kind="product",
        conditions=[],
        joints=[],
        topics=[],
        claims_cure_or_treatment_change=False,
    )

    counts = _collect(database_url, searcher, FakeReader({OPENER.url: form}))

    assert _items(database_url) == [(OPENER.url, False, "An advert.", ["gadgets_tools"])]
    assert (counts.kept, counts.dropped) == (0, 1)
