"""The agent in the daily job (step 3): it runs right after the fixed job when
`EMBR_NEWS_AGENT=on`, and logs its own row in `collection_runs` (kind "agent").

It never makes the job fail: the fixed job's work is already saved by then, and
a failed job is run again, which would pay for the fixed job twice.
"""

import datetime as dt
import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from anthropic import AsyncAnthropic
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from embr_api.core.config import Settings
from embr_api.news.agent.graph import AgentReport, ClaudeThink, Think, run_agent
from embr_api.news.agent.tools import AgentTools
from embr_api.news.feeds import FEEDS, FeedFinder
from embr_api.news.fetch import Download, Fetch
from embr_api.news.pubmed import PubMedFinder, PubMedQuery
from embr_api.news.read import Reader
from embr_api.news.search import Finder
from embr_api.repositories.news import RunCounts, finish_run, start_run

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AgentParts:
    """What the agent runs on: Claude's "think", the feeds, and PubMed searches made from
    Claude's own search words."""

    think: Think
    feeds: Sequence[Finder]
    pubmed: Callable[[str], Finder]


def real_agent_parts(client: AsyncAnthropic, fetch: Fetch, settings: Settings) -> AgentParts:
    """The real ones: Haiku, both feeds, and PubMed with the contact email."""
    return AgentParts(
        ClaudeThink(client),
        [FeedFinder(fetch, feed) for feed in FEEDS],
        lambda term: PubMedFinder(
            fetch, email=settings.ncbi_email, queries=(PubMedQuery(term, ()),)
        ),
    )


async def run_agent_job(
    session_factory: async_sessionmaker[AsyncSession],
    parts: AgentParts,
    reader: Reader,
    download: Download,
    today: dt.date,
    *,
    fixed_run_id: uuid.UUID | None,
) -> AgentReport:
    """One agent run, logged in `collection_runs`: "new" counts what it read, "kept"
    what it saved, and "error" any limit that ended it or what went wrong."""
    async with session_factory() as session:
        run_id = await start_run(session, "agent")
        await session.commit()
    tools = AgentTools(
        session_factory,
        reader,
        download,
        run_id=run_id,
        fixed_run_id=fixed_run_id,
        today=today,
        feeds=parts.feeds,
        pubmed=parts.pubmed,
    )
    report = await run_agent(parts.think, tools, today)

    counts = RunCounts(
        searches=report.searches,
        found=report.found,
        new=report.read,
        kept=report.saved,
        dropped=report.read - report.saved,
        input_tokens=report.input_tokens,
        output_tokens=report.output_tokens,
        cost_dollars=report.cost_dollars,
    )
    notes = [f"stopped by its {report.stopped_by} limit"] if report.stopped_by else []
    if report.error:
        notes.append(report.error)
    async with session_factory() as session:
        await finish_run(session, run_id, counts, "; ".join(notes) or None)
        await session.commit()
    logger.info(
        "Agent run: %d searches, %d found, %d read, %d saved, $%.4f",
        *(report.searches, report.found, report.read, report.saved, report.cost_dollars),
    )
    return report
