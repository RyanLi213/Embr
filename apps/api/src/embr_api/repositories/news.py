"""Database code for the daily news: runs of the job, what they found, and the picks
shown to one person.

News sits in `library_documents` as `kind = 'news'`, next to the guides. Every
address the job has read is saved, kept or not, so it's never read (or paid
for) twice. Nothing here is personal: picks are worked out from someone's
"about you" answers each time, and never saved.
"""

import datetime as dt
import uuid
from collections.abc import Collection
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from sqlalchemy import ColumnElement, Date, cast, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.models.collection_runs import CollectionRun
from embr_api.models.library import LibraryDocument
from embr_api.news.read import Verdict
from embr_api.schemas.about_you import AboutYouAnswers

# How long an item stays new
NEW_FOR_DAYS = 14
# The conditions on news items each "about you" answer matches
CONDITION_MATCHES: dict[str, tuple[str, ...]] = {"ra": ("ra",), "oa": ("oa",), "both": ("ra", "oa")}


@dataclass
class RunCounts:
    """What one run did, added up as it goes."""

    searches: int = 0
    found: int = 0
    new: int = 0
    kept: int = 0
    dropped: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_dollars: float = 0.0
    # Short notes on what went wrong (kinds of failure only, never page text)
    notes: list[str] = field(default_factory=list)
    # The run's row in `collection_runs`, once it's started
    run_id: uuid.UUID | None = None


@dataclass(frozen=True)
class NewsPick:
    title: str
    summary: str
    url: str
    site: str
    published_on: dt.date | None


async def known_urls(session: AsyncSession, urls: Collection[str]) -> set[str]:
    """Which of `urls` are already in the library, as news (kept or not) or as a guide."""
    if not urls:
        return set()
    found = await session.scalars(
        select(LibraryDocument.url).where(LibraryDocument.url.in_(list(urls)))
    )
    return set(found.all())


async def start_run(session: AsyncSession, kind: Literal["fixed", "agent"]) -> uuid.UUID:
    """Adds a row for a run that's starting, and gives its ID."""
    run = CollectionRun(kind=kind)
    session.add(run)
    await session.flush()
    return run.id


async def finish_run(
    session: AsyncSession, run_id: uuid.UUID, counts: RunCounts, error: str | None
) -> None:
    """Saves a run's counts, cost and any error, and when it finished."""
    await session.execute(
        update(CollectionRun)
        .where(CollectionRun.id == run_id)
        .values(
            finished_at=func.now(),
            searches=counts.searches,
            found=counts.found,
            new=counts.new,
            kept=counts.kept,
            dropped=counts.dropped,
            input_tokens=counts.input_tokens,
            output_tokens=counts.output_tokens,
            cost_dollars=Decimal(f"{counts.cost_dollars:.4f}"),
            error=error,
        )
    )


async def save_news(
    session: AsyncSession,
    *,
    run_id: uuid.UUID | None,
    url: str,
    title: str,
    site: str,
    verdict: Verdict,
    page_hash: str,
) -> None:
    """Saves an item that was read, kept or dropped, with Claude's form. Doesn't commit."""
    form = verdict.form
    await _insert(
        session,
        url=url,
        source=site,
        title=title,
        content_hash=page_hash,
        summary=form.summary,
        news_kind=form.kind,
        kept=verdict.kept,
        reason=verdict.reason,
        published_on=form.published_on,
        conditions=list(form.conditions),
        joints=list(form.joints),
        topics=list(form.topics),
        run_id=run_id,
    )


async def save_dropped(
    session: AsyncSession, *, run_id: uuid.UUID, url: str, title: str, site: str, reason: str
) -> None:
    """Saves an address that couldn't be read at all (e.g. "couldn't download"), as
    dropped, so it isn't tried again. It has no summary or text. Doesn't commit."""
    await _insert(
        session,
        url=url,
        source=site,
        title=title,
        content_hash="",
        summary="",
        news_kind="news",
        kept=False,
        reason=reason,
        run_id=run_id,
    )


async def _insert(session: AsyncSession, *, url: str, **values: object) -> None:
    # The job checks known addresses first; "do nothing" covers one found twice in a run
    await session.execute(
        insert(LibraryDocument)
        .values(url=url, kind="news", **values)
        .on_conflict_do_nothing(index_elements=["url"])
    )


async def news_for_you(
    session: AsyncSession, about_you: AboutYouAnswers, today: dt.date, limit: int = 3
) -> list[NewsPick]:
    """Up to `limit` kept items from the past 14 days that share something with the
    person's answers: their kind of arthritis ("both" means RA and OA), a joint or a
    topic. Most things in common first, then newest."""
    conditions = set(CONDITION_MATCHES.get(about_you.condition, ()))
    joints, topics = set(about_you.joints), set(about_you.topics)
    shares: list[ColumnElement[bool]] = [
        column.overlap(sorted(values))
        for column, values in (
            (LibraryDocument.conditions, conditions),
            (LibraryDocument.joints, joints),
            (LibraryDocument.topics, topics),
        )
        if values
    ]
    if not shares:
        return []

    day = func.coalesce(LibraryDocument.published_on, cast(LibraryDocument.created_at, Date))
    rows = (
        await session.execute(
            select(LibraryDocument, day.label("day")).where(
                LibraryDocument.kind == "news",
                LibraryDocument.kept.is_(True),
                day >= today - dt.timedelta(days=NEW_FOR_DAYS),
                or_(*shares),
            )
        )
    ).all()

    def in_common(item: LibraryDocument) -> int:
        return (
            len(conditions & set(item.conditions))
            + len(joints & set(item.joints))
            + len(topics & set(item.topics))
        )

    ranked = sorted(rows, key=lambda row: (in_common(row[0]), row[1]), reverse=True)
    return [
        NewsPick(
            title=item.title,
            summary=item.summary or "",
            url=item.url,
            site=item.source,
            published_on=item.published_on,
        )
        for item, _ in ranked[:limit]
    ]
