"""The agent in the daily job: it runs right after the fixed job when switched on, logs
its own run, and never makes the job fail (the fixed job's work is already saved).
Pretend Claude, sources and downloads, on a real Postgres, so it costs nothing."""

import asyncio
import datetime as dt
import logging
from typing import Any

import httpx2
import pytest
from anthropic import APIConnectionError
from anthropic.types import Message, MessageParam

from embr_api.chat.fakes import FAKE_AGENT_FIND, FakeFinder, FakeReader, FakeSearcher, FakeThink
from embr_api.core.config import Settings
from embr_api.news import collect as collect_module
from embr_api.news.agent.graph import ClaudeThink
from embr_api.news.agent.job import AgentParts, real_agent_parts
from embr_api.news.collect import run_job
from embr_api.news.fetch import HTML_TYPES
from embr_api.news.pubmed import PubMedFinder
from embr_api.news.search import Finder, Found
from embr_api.news.sources import SearchTopic
from tests.conftest import run_sql
from tests.fakes import PretendAnthropic, claude_message

TODAY = dt.date(2026, 12, 18)
GADGETS = SearchTopic("arthritis gadgets", ("gadgets_tools",))
WORDS = " ".join(["word"] * 100)
PAPER = Found(
    "https://pubmed.ncbi.nlm.nih.gov/123/",
    "Walking for knee osteoarthritis",
    None,
    text=f"Walking eased knee pain. {WORDS}",
    new_by_source=True,
)


async def _page(url: str) -> str:
    return f"<html><body><article><h1>News</h1><p>{WORDS}</p></article></body></html>"


def _feed(*found: Found) -> FakeFinder:
    return FakeFinder(list(found), name="Fake feed")


def _parts(think: Any, *feeds: Finder) -> AgentParts:
    return AgentParts(think, feeds, lambda term: FakeFinder(name="PubMed"))


def _job(
    database_url: str,
    agent: AgentParts,
    *,
    switched_on: bool = True,
    finders: tuple[Finder, ...] = (),
    reader: FakeReader | None = None,
) -> int:
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        ai_mode="fake",
        news_agent="on" if switched_on else "off",
    )
    return asyncio.run(
        run_job(
            settings,
            FakeSearcher({GADGETS.query: []}),
            reader or FakeReader(published_on=TODAY),
            _page,
            TODAY,
            topics=(GADGETS,),
            finders=finders,
            agent=agent,
        )
    )


def _runs(database_url: str) -> list[tuple[Any, ...]]:
    return asyncio.run(
        run_sql(
            database_url,
            "SELECT kind, searches, found, new, kept, dropped, cost_dollars > 0, error,"
            " finished_at IS NOT NULL FROM collection_runs ORDER BY started_at",
        )
    )


def _agent_items(database_url: str) -> list[str]:
    rows = asyncio.run(run_sql(database_url, "SELECT url FROM agent_news_items"))
    return [row[0] for row in rows]


@pytest.fixture(autouse=True)
def empty_tables(database_url: str) -> None:
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))
    asyncio.run(run_sql(database_url, "DELETE FROM collection_runs"))


def test_the_agent_is_off_unless_switched_on() -> None:
    assert Settings(_env_file=None).news_agent == "off"


def test_switched_off_the_agent_does_not_run(database_url: str) -> None:
    think = FakeThink()

    code = _job(database_url, _parts(think), switched_on=False)

    assert code == 0
    assert think.calls == 0
    assert [run[0] for run in _runs(database_url)] == ["fixed"]


def test_the_agent_runs_after_the_fixed_job_and_logs_its_run(database_url: str) -> None:
    find = Found(FAKE_AGENT_FIND, "A jar opener", None, published_on=TODAY)

    code = _job(database_url, _parts(FakeThink(), _feed(find)))

    assert code == 0
    fixed, agent = _runs(database_url)
    assert fixed[0] == "fixed"
    # kind, searches, found, new (read), kept (saved), dropped, cost > 0, error, finished
    assert agent == ("agent", 0, 1, 1, 1, 0, True, None, True)
    assert _agent_items(database_url) == [FAKE_AGENT_FIND]
    # Nothing the agent finds goes to the library
    rows = asyncio.run(run_sql(database_url, "SELECT count(*) FROM library_documents"))
    assert rows == [(0,)]


def test_the_agent_reuses_what_the_fixed_job_read_today(database_url: str) -> None:
    reader = FakeReader(published_on=TODAY)

    _job(
        database_url,
        _parts(FakeThink(url=PAPER.url), _feed(PAPER)),
        finders=(FakeFinder([PAPER]),),
        reader=reader,
    )

    # Read once, by the fixed job: the agent got its verdict for free
    assert reader.calls == [PAPER.url]
    assert _agent_items(database_url) == [PAPER.url]


def test_claude_failing_in_the_agent_is_logged_and_the_job_still_succeeds(
    database_url: str,
) -> None:
    failure = APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com"))

    async def think(messages: list[MessageParam], searches_left: int) -> Message:
        raise failure

    code = _job(database_url, _parts(think))

    assert code == 0
    assert _runs(database_url)[1][7] == "Claude failed (APIConnectionError)"


def test_a_limit_ending_the_agent_run_is_noted(database_url: str) -> None:
    expensive = FakeThink(input_tokens=4_000_000, keep_going=True)

    _job(database_url, _parts(expensive))

    assert _runs(database_url)[1][7] == "stopped by its cost limit"


def test_an_agent_crash_does_not_fail_the_job(
    database_url: str, caplog: pytest.LogCaptureFixture
) -> None:
    async def think(messages: list[MessageParam], searches_left: int) -> Message:
        raise RuntimeError("a bug")

    with caplog.at_level(logging.ERROR):
        code = _job(database_url, _parts(think))

    assert code == 0
    assert "Agent run failed (RuntimeError)" in caplog.text
    # Only the kind of failure is logged, never its details
    assert "a bug" not in caplog.text


def test_main_runs_the_fake_agent_in_fake_mode(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(_env_file=None, database_url=database_url, ai_mode="fake", news_agent="on")
    monkeypatch.setattr(collect_module, "get_settings", lambda: settings)

    assert collect_module.main() == 0
    assert [run[0] for run in _runs(database_url)] == ["fixed", "agent"]
    assert _agent_items(database_url) == [FAKE_AGENT_FIND]


def test_the_real_agent_gets_claude_both_feeds_and_its_own_pubmed_searches() -> None:
    settings = Settings(_env_file=None, ncbi_email="someone@example.org")
    pretend = PretendAnthropic(claude_message({"type": "text", "text": "Done."}))

    async def fetch(url: str, *, kinds: frozenset[str] = HTML_TYPES) -> str:
        return ""

    parts = real_agent_parts(pretend.client(), fetch, settings)

    assert isinstance(parts.think, ClaudeThink)
    assert [feed.name for feed in parts.feeds] == ["ScienceDaily", "CreakyJoints"]
    pubmed = parts.pubmed("(hand exercise)")
    assert isinstance(pubmed, PubMedFinder)
    assert pubmed.email == "someone@example.org"
    assert [query.term for query in pubmed.queries] == ["(hand exercise)"]
