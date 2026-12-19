"""The daily "what's new" job. Google Cloud runs it every morning; by hand it's:

    uv run python -m embr_api.news.collect                            (local database)
    EMBR_AI_MODE=fake uv run python -m embr_api.news.collect          (free, no internet)

It lists what's new in the feeds and on PubMed, searches each topic on the
trusted sites, skips addresses it has seen before, reads each new one (PubMed's
abstracts as they come, other pages after downloading them), and saves it,
kept or dropped. A run
stops itself once it has cost more than `news_run_cost_limit` (50 cents).
Logs say counts and kinds of failure only, never what a page says.
"""

import asyncio
import datetime as dt
import functools
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

import httpx
from anthropic import AsyncAnthropic
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from embr_api.chat.providers import Usage
from embr_api.chat.tracing import PRICES
from embr_api.core.config import Settings, get_settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.news.agent.job import AgentParts, real_agent_parts, run_agent_job
from embr_api.news.feeds import FEEDS, FeedFinder
from embr_api.news.fetch import Download, Fetch, download
from embr_api.news.pubmed import PubMedFinder
from embr_api.news.read import Reader, Unreadable, read_found
from embr_api.news.search import SEARCH_FEE_DOLLARS, Finder, Found, Searcher
from embr_api.news.sources import ALLOWED_SITES, TOPICS, SearchTopic, site_name
from embr_api.repositories.news import (
    RunCounts,
    finish_run,
    known_urls,
    save_dropped,
    save_news,
    start_run,
)

logger = logging.getLogger(__name__)

# Who the job says it is to every site it downloads from (Ryan's choice, 2026-12-18)
NEWS_USER_AGENT = "EmbrNewsBot/1.0 (+https://embr-lovat.vercel.app)"
# The model used for the cost: both steps run on Haiku
PRICED_MODEL = "claude-haiku-5-5"


@dataclass
class _Candidate:
    found: Found
    # The "about you" topics every source found it for
    topics: set[str] = field(default_factory=set)


async def collect(
    session_factory: async_sessionmaker[AsyncSession],
    searcher: Searcher,
    reader: Reader,
    download: Download,
    today: dt.date,
    *,
    topics: Sequence[SearchTopic] = TOPICS,
    cost_limit: float = 0.50,
    finders: Sequence[Finder] = (),
) -> RunCounts:
    """One run of the job, saved as it goes. Gives what it did. The finders (feeds,
    PubMed) run first and cost nothing; then each topic is searched on the web."""
    counts = RunCounts()
    async with session_factory() as session:
        run_id = await start_run(session, "fixed")
        await session.commit()
    counts.run_id = run_id

    candidates: dict[str, _Candidate] = {}
    for finder in finders:
        result = await finder.find(today)
        if result.error:
            counts.notes.append(f"{finder.name}: {result.error}")
        for found in result.found:
            _add_found(candidates, found, counts)
    for topic in topics:
        if _over_limit(counts, cost_limit):
            break
        result = await searcher.search(topic, ALLOWED_SITES, today)
        counts.searches += result.searches
        _add_cost(counts, result.usage, searches=result.searches)
        if result.error:
            counts.notes.append(f"{topic.query}: {result.error}")
        for found in result.found:
            _add_found(candidates, found, counts, topic.topics)

    async with session_factory() as session:
        known = await known_urls(session, list(candidates))
    new = [candidate for url, candidate in candidates.items() if url not in known]
    counts.new = len(new)

    failed_reads = 0
    for candidate in new:
        if _over_limit(counts, cost_limit):
            break
        async with session_factory() as session:
            if not await _read_and_save(
                session, run_id, candidate, reader, download, today, counts
            ):
                failed_reads += 1
            await session.commit()
    if failed_reads:
        pages = "page" if failed_reads == 1 else "pages"
        counts.notes.append(f"{failed_reads} {pages} couldn't be read by Claude")

    async with session_factory() as session:
        await finish_run(session, run_id, counts, "; ".join(counts.notes) or None)
        await session.commit()
    logger.info(
        "News run: %d searches, %d found, %d new, %d kept, %d dropped, $%.4f",
        *(counts.searches, counts.found, counts.new, counts.kept, counts.dropped),
        counts.cost_dollars,
    )
    return counts


def _add_found(
    candidates: dict[str, _Candidate],
    found: Found,
    counts: RunCounts,
    searched_for: Sequence[str] = (),
) -> None:
    """Adds what a source found; an address found again only adds its topics."""
    counts.found += 1
    candidate = candidates.setdefault(found.url, _Candidate(found))
    candidate.topics.update(found.topics, searched_for)


async def _read_and_save(
    session: AsyncSession,
    run_id: uuid.UUID,
    candidate: _Candidate,
    reader: Reader,
    download: Download,
    today: dt.date,
    counts: RunCounts,
) -> bool:
    """Reads and saves one new address. False when Claude couldn't read it: then nothing
    is saved, so it's tried again on the next run."""
    found = candidate.found
    url, site = found.url, site_name(found.url)
    outcome = await read_found(found, reader, download, today, candidate.topics)
    _add_cost(counts, outcome.usage)
    if isinstance(outcome, Unreadable):
        if outcome.retry:
            return False
        await save_dropped(
            session, run_id=run_id, url=url, title=found.title, site=site, reason=outcome.reason
        )
        counts.dropped += 1
        return True

    await save_news(
        session,
        run_id=run_id,
        url=url,
        title=outcome.title,
        site=site,
        verdict=outcome.verdict,
        page_hash=outcome.page_hash,
    )
    if outcome.verdict.kept:
        counts.kept += 1
    else:
        counts.dropped += 1
    return True


def _add_cost(counts: RunCounts, usage: Usage, searches: int = 0) -> None:
    input_price, output_price = PRICES[PRICED_MODEL]
    counts.input_tokens += usage.input_tokens
    counts.output_tokens += usage.output_tokens
    counts.cost_dollars += (
        usage.input_tokens * input_price / 1_000_000
        + usage.output_tokens * output_price / 1_000_000
        + searches * SEARCH_FEE_DOLLARS
    )


def _over_limit(counts: RunCounts, cost_limit: float) -> bool:
    if counts.cost_dollars < cost_limit:
        return False
    note = f"stopped at the cost limit (${counts.cost_dollars:.4f} of ${cost_limit:.4f})"
    if note not in counts.notes:
        counts.notes.append(note)
    return True


async def run_job(
    settings: Settings,
    searcher: Searcher,
    reader: Reader,
    download: Download,
    today: dt.date,
    *,
    topics: Sequence[SearchTopic] = TOPICS,
    finders: Sequence[Finder] = (),
    agent: AgentParts | None = None,
) -> int:
    """Runs the job, then the agent when it's switched on. 0 when the fixed job ran; 1
    when no topic could be searched or the database failed. The agent never changes it."""
    engine = create_engine(settings.database_url)
    try:
        sessions = create_session_factory(engine)
        try:
            counts = await collect(
                sessions,
                searcher,
                reader,
                download,
                today,
                topics=topics,
                cost_limit=settings.news_run_cost_limit,
                finders=finders,
            )
        except (SQLAlchemyError, OSError) as error:
            logger.error("News run failed: the database didn't answer (%s)", type(error).__name__)
            return 1
        if counts.searches == 0:
            logger.error("News run failed: no topic could be searched")
            return 1
        if agent is not None and settings.news_agent == "on":
            await _run_agent(sessions, agent, reader, download, today, counts.run_id)
        return 0
    finally:
        await engine.dispose()


async def _run_agent(
    sessions: async_sessionmaker[AsyncSession],
    agent: AgentParts,
    reader: Reader,
    download: Download,
    today: dt.date,
    fixed_run_id: uuid.UUID | None,
) -> None:
    """The agent's run. Anything going wrong is logged by its kind only, and doesn't fail
    the job: a failed job would run again and pay for the fixed job twice."""
    try:
        await run_agent_job(sessions, agent, reader, download, today, fixed_run_id=fixed_run_id)
    except Exception as error:
        logger.error("Agent run failed (%s)", type(error).__name__)


def main() -> int:
    """Runs the job with real search and reading, or the fakes in fake AI mode.
    2 when Anthropic's key isn't set."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    # The web libraries log every address they ask for, and PubMed's carry the contact email
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    settings = get_settings()
    # UTC's day: the job runs at 6 in the morning in Toronto, when UTC is on the same day
    today = dt.datetime.now(dt.UTC).date()
    if settings.ai_mode == "fake":
        from embr_api.chat.fakes import (
            FAKE_AGENT_FIND,
            FakeFinder,
            FakeReader,
            FakeSearcher,
            FakeThink,
            fake_download,
        )

        reader = FakeReader(published_on=today)
        find = Found(FAKE_AGENT_FIND, "A find by the fake agent", None, published_on=today)
        agent = AgentParts(
            FakeThink(),
            [FakeFinder([find], name="Fake feed")],
            lambda term: FakeFinder(name="PubMed"),
        )
        return asyncio.run(
            run_job(settings, FakeSearcher(), reader, fake_download, today, agent=agent)
        )
    if settings.anthropic_api_key is None:
        print("EMBR_ANTHROPIC_API_KEY isn't set. Add it to apps/api/.env first.")
        return 2
    return asyncio.run(_run_real(settings, settings.anthropic_api_key.get_secret_value(), today))


def real_finders(fetch: Fetch, settings: Settings) -> list[Finder]:
    """The sources that list new items by themselves: each feed, then PubMed."""
    feeds: list[Finder] = [FeedFinder(fetch, feed) for feed in FEEDS]
    return [*feeds, PubMedFinder(fetch, email=settings.ncbi_email)]


async def _run_real(settings: Settings, api_key: str, today: dt.date) -> int:
    from embr_api.news.read import ClaudeReader
    from embr_api.news.search import ClaudeSearcher

    claude = AsyncAnthropic(api_key=api_key, timeout=60.0, max_retries=2)
    async with httpx.AsyncClient(headers={"User-Agent": NEWS_USER_AGENT}) as web:
        fetch = functools.partial(download, web)
        return await run_job(
            settings,
            ClaudeSearcher(claude),
            ClaudeReader(claude),
            fetch,
            today,
            finders=real_finders(fetch, settings),
            agent=real_agent_parts(claude, fetch, settings),
        )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
