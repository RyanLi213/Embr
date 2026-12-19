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
import hashlib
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
from embr_api.library.extract import ExtractionError
from embr_api.models.about_you import TOPICS as TOPIC_ORDER
from embr_api.news.extract import extract_article
from embr_api.news.feeds import FEEDS, FeedFinder
from embr_api.news.fetch import Download, DownloadRefusedError, Fetch, download
from embr_api.news.pubmed import PubMedFinder
from embr_api.news.read import Reader, check_form
from embr_api.news.search import Finder, Found, Searcher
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
# Claude's web search costs $10 per 1,000 searches
SEARCH_FEE_DOLLARS = 0.01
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
    """Downloads, reads and saves one new address. False when Claude couldn't read it:
    then nothing is saved, so it's tried again on the next run."""
    found = candidate.found
    url, site = found.url, site_name(found.url)
    if found.text is not None:
        title, text = found.title, found.text
    else:
        try:
            article = extract_article(await download(url))
        except (DownloadRefusedError, ExtractionError) as error:
            reason = (
                "couldn't download"
                if isinstance(error, DownloadRefusedError)
                else "couldn't read the page"
            )
            await save_dropped(
                session, run_id=run_id, url=url, title=found.title, site=site, reason=reason
            )
            counts.dropped += 1
            return True
        title, text = article.title or found.title, article.text

    form, usage = await reader.read(title, url, text)
    _add_cost(counts, usage)
    if form is None:
        return False
    # The topics it was found for count too, in the order screens list them, and a day
    # the source gives beats the one Claude read off the page
    topics = sorted(set(form.topics) | candidate.topics, key=TOPIC_ORDER.index)
    published_on = found.published_on or form.published_on
    verdict = check_form(
        form.model_copy(update={"topics": topics, "published_on": published_on}),
        today,
        require_date=not found.new_by_source,
    )
    page_hash = hashlib.sha256(text.encode()).hexdigest()
    await save_news(
        session,
        run_id=run_id,
        url=url,
        title=title,
        site=site,
        verdict=verdict,
        page_hash=page_hash,
    )
    if verdict.kept:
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
) -> int:
    """Runs the job. 0 when it ran; 1 when no topic could be searched or the database failed."""
    engine = create_engine(settings.database_url)
    try:
        counts = await collect(
            create_session_factory(engine),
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
    finally:
        await engine.dispose()
    if counts.searches == 0:
        logger.error("News run failed: no topic could be searched")
        return 1
    return 0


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
        from embr_api.chat.fakes import FakeReader, FakeSearcher, fake_download

        reader = FakeReader(published_on=today)
        return asyncio.run(run_job(settings, FakeSearcher(), reader, fake_download, today))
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
        )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
