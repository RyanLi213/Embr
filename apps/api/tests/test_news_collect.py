"""The daily job from start to end, on a real Postgres, with pretend search, reading and
downloads, so it costs nothing and touches no website."""

import asyncio
import datetime as dt
import logging
from decimal import Decimal
from typing import Any

import pytest

from embr_api.chat.fakes import FakeFinder, FakeReader, FakeSearcher
from embr_api.core.config import Settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.news import collect as collect_module
from embr_api.news.collect import collect, run_job
from embr_api.news.fetch import HTML_TYPES, Download, DownloadRefusedError
from embr_api.news.pubmed import PubMedFinder
from embr_api.news.read import NewsForm
from embr_api.news.search import Finder, Found
from embr_api.news.sources import SearchTopic
from embr_api.repositories.news import RunCounts
from tests.conftest import run_sql

TODAY = dt.date(2026, 12, 18)
GADGETS = SearchTopic("arthritis gadgets", ("gadgets_tools",))
SLEEP = SearchTopic("arthritis sleep", ("sleep_energy",))
OPENER = Found("https://www.arthritis.org/news/opener", "A jar opener", None)
PILLOW = Found("https://www.arthritis.org/news/pillow", "A better pillow", None)
WORDS = " ".join(["word"] * 100)


def _reader(forms: dict[str, NewsForm | None] | None = None) -> FakeReader:
    """The fake reader, with every page it reads dated today (pages here have a date)."""
    return FakeReader(forms, published_on=TODAY)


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
    finders: tuple[Finder, ...] = (),
) -> RunCounts:
    async def run() -> RunCounts:
        engine = create_engine(database_url)
        try:
            return await collect(
                create_session_factory(engine),
                searcher,
                reader or _reader(),
                download or _download(),
                TODAY,
                topics=(GADGETS, SLEEP),
                cost_limit=cost_limit,
                finders=finders,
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


def _summaries(database_url: str) -> list[tuple[Any, ...]]:
    return asyncio.run(
        run_sql(database_url, "SELECT url, summary FROM library_documents WHERE kind = 'news'")
    )


def _recording_download(calls: list[str]) -> Download:
    inner = _download()

    async def download(url: str) -> str:
        calls.append(url)
        return await inner(url)

    return download


def _nothing() -> FakeSearcher:
    """Web searches that find nothing, so only the finders' items are read."""
    return FakeSearcher({GADGETS.query: [], SLEEP.query: []})


PAPER = Found(
    "https://pubmed.ncbi.nlm.nih.gov/123/",
    "Walking for knee osteoarthritis",
    None,
    text="Walking three times a week eased knee pain in adults with osteoarthritis. " + WORDS,
    published_on=TODAY,
    topics=("research_news",),
)


@pytest.fixture(autouse=True)
def empty_tables(database_url: str) -> None:
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))
    asyncio.run(run_sql(database_url, "DELETE FROM collection_runs"))


def test_an_address_two_topics_find_is_read_once(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: [OPENER, PILLOW]})
    reader = _reader()

    counts = _collect(database_url, searcher, reader)

    assert searcher.calls == [GADGETS.query, SLEEP.query]
    assert reader.calls == [OPENER.url, PILLOW.url]
    assert (counts.found, counts.new, counts.kept) == (3, 2, 2)


def test_an_address_saved_on_an_earlier_day_is_not_read_again(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: []})
    _collect(database_url, searcher)
    reader = _reader()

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

    counts = _collect(database_url, searcher, _reader({OPENER.url: None}))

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
    reader = _reader()

    counts = _collect(database_url, searcher, reader, cost_limit=0.015)

    assert searcher.calls == [GADGETS.query, SLEEP.query]
    assert reader.calls == []
    assert counts.notes == ["stopped at the cost limit ($0.0202 of $0.0150)"]
    assert _runs(database_url)[0][8] == "stopped at the cost limit ($0.0202 of $0.0150)"


def test_the_job_fails_when_no_topic_could_be_searched(database_url: str) -> None:
    searcher = FakeSearcher(failing=[GADGETS.query, SLEEP.query])
    settings = Settings(_env_file=None, database_url=database_url, ai_mode="fake")

    code = asyncio.run(
        run_job(settings, searcher, _reader(), _download(), TODAY, topics=(GADGETS, SLEEP))
    )

    assert code == 1


def test_the_job_fails_when_the_database_does_not_answer() -> None:
    settings = Settings(
        _env_file=None, database_url="postgresql+asyncpg://embr:embr@localhost:1/embr"
    )

    code = asyncio.run(run_job(settings, FakeSearcher(), _reader(), _download(), TODAY))

    assert code == 1


def test_main_runs_the_whole_job_in_fake_mode(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(_env_file=None, database_url=database_url, ai_mode="fake")
    monkeypatch.setattr(collect_module, "get_settings", lambda: settings)

    assert collect_module.main() == 0
    assert len(_items(database_url)) == 10


def test_run_job_passes_its_finders_on(database_url: str) -> None:
    settings = Settings(_env_file=None, database_url=database_url, ai_mode="fake")

    code = asyncio.run(
        run_job(
            settings,
            _nothing(),
            _reader(),
            _download(),
            TODAY,
            topics=(GADGETS, SLEEP),
            finders=(FakeFinder([PAPER]),),
        )
    )

    assert code == 0
    assert [row[0] for row in _items(database_url)] == [PAPER.url]


def test_the_real_job_reads_both_feeds_and_pubmed_with_the_contact_email() -> None:
    settings = Settings(_env_file=None, ncbi_email="someone@example.org")

    async def fetch(url: str, *, kinds: frozenset[str] = HTML_TYPES) -> str:
        return ""

    finders = collect_module.real_finders(fetch, settings)

    assert [finder.name for finder in finders] == ["ScienceDaily", "CreakyJoints", "PubMed"]
    pubmed = finders[-1]
    assert isinstance(pubmed, PubMedFinder)
    assert pubmed.email == "someone@example.org"


def test_the_job_says_it_is_embr_s_news_bot() -> None:
    assert collect_module.NEWS_USER_AGENT == "EmbrNewsBot/1.0 (+https://embr-lovat.vercel.app)"


def test_the_contact_email_is_blank_unless_set() -> None:
    assert Settings(_env_file=None).ncbi_email == ""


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
        published_on=TODAY,
        kind="product",
        conditions=[],
        joints=[],
        topics=[],
        claims_cure_or_treatment_change=False,
    )

    counts = _collect(database_url, searcher, _reader({OPENER.url: form}))

    assert _items(database_url) == [(OPENER.url, False, "An advert.", ["gadgets_tools"])]
    assert (counts.kept, counts.dropped) == (0, 1)


def test_a_finder_s_text_is_read_without_downloading_the_page(database_url: str) -> None:
    downloads: list[str] = []
    reader = _reader()

    _collect(
        database_url,
        _nothing(),
        reader,
        download=_recording_download(downloads),
        finders=(FakeFinder([PAPER]),),
    )

    assert downloads == []
    assert reader.calls == [PAPER.url]
    assert _summaries(database_url)[0][1].startswith("Walking three times a week")


def test_a_finder_s_address_without_text_is_downloaded(database_url: str) -> None:
    downloads: list[str] = []
    story = Found("https://www.sciencedaily.com/releases/2026/12/a.htm", "A story", None)

    _collect(
        database_url,
        _nothing(),
        download=_recording_download(downloads),
        finders=(FakeFinder([story]),),
    )

    assert downloads == [story.url]


def test_a_finder_s_topics_join_a_search_s_topics_for_the_same_address(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: []})
    from_feed = Found(OPENER.url, OPENER.title, None, topics=("research_news",))
    reader = _reader()

    _collect(database_url, searcher, reader, finders=(FakeFinder([from_feed]),))

    assert reader.calls == [OPENER.url]
    assert _items(database_url)[0][3] == ["gadgets_tools", "research_news"]


def test_a_finder_s_publication_day_decides_the_age_rule(database_url: str) -> None:
    old = Found(OPENER.url, OPENER.title, None, published_on=TODAY - dt.timedelta(days=30))

    _collect(database_url, _nothing(), finders=(FakeFinder([old]),))

    assert _items(database_url)[0][1:3] == (False, "older than 14 days")


def test_a_failing_finder_is_noted_and_the_searches_still_run(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: []})
    broken = FakeFinder(error="the site answered 503", name="ScienceDaily")

    counts = _collect(database_url, searcher, finders=(broken,))

    assert counts.notes == ["ScienceDaily: the site answered 503"]
    assert searcher.calls == [GADGETS.query, SLEEP.query]
    assert [row[0] for row in _items(database_url)] == [OPENER.url]


def test_a_finder_s_items_add_no_search_fee(database_url: str) -> None:
    counts = _collect(database_url, _nothing(), finders=(FakeFinder([PAPER]),))

    # Only the 2 web searches are paid for; the paper costs its reading tokens alone
    assert (counts.searches, counts.found, counts.kept) == (2, 1, 1)
    assert counts.cost_dollars == pytest.approx(0.02 + 0.0002 + 0.00002 + 0.00005 + 0.00004)


def test_a_web_page_with_no_date_is_dropped(database_url: str) -> None:
    searcher = FakeSearcher({GADGETS.query: [OPENER], SLEEP.query: []})

    counts = _collect(database_url, searcher, FakeReader())

    assert _items(database_url)[0][1:3] == (False, "no date, so it can't count as new")
    assert (counts.kept, counts.dropped) == (0, 1)


def test_a_pubmed_paper_with_no_date_is_still_judged_by_claude(database_url: str) -> None:
    undated = Found(PAPER.url, PAPER.title, None, text=PAPER.text, new_by_source=True)

    _collect(database_url, _nothing(), FakeReader(), finders=(FakeFinder([undated]),))

    assert _items(database_url)[0][1] is True


def test_main_keeps_request_addresses_out_of_the_logs(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # httpx logs every address it asks for, and PubMed's carry the contact email
    settings = Settings(_env_file=None, database_url=database_url, ai_mode="fake")
    monkeypatch.setattr(collect_module, "get_settings", lambda: settings)

    collect_module.main()

    for name in ("httpx", "httpx2"):
        assert logging.getLogger(name).getEffectiveLevel() >= logging.WARNING
