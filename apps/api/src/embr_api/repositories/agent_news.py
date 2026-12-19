"""Database code for the agent version of the daily job (step 3).

The agent saves what it picks in `agent_news_items`, never in the library, so no
one sees it. It treats the library as it was before today's fixed run: what the
fixed job read today still counts as new to the agent, so the two are compared
on the same footing.
"""

import uuid

from sqlalchemy import exists, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.models.agent_news import AgentNewsItem
from embr_api.models.library import LibraryDocument
from embr_api.news.read import NewsForm


async def known_before_today(
    session: AsyncSession, url: str, *, fixed_run_id: uuid.UUID | None, agent_run_id: uuid.UUID
) -> bool:
    """Whether `url` was known before today: a guide, news from an earlier run (kept or
    not), or something an earlier agent run saved. Today's fixed run doesn't count."""
    library = select(LibraryDocument.id).where(LibraryDocument.url == url)
    if fixed_run_id is not None:
        library = library.where(
            or_(LibraryDocument.run_id.is_(None), LibraryDocument.run_id != fixed_run_id)
        )
    agent = select(AgentNewsItem.id).where(
        AgentNewsItem.url == url, AgentNewsItem.run_id != agent_run_id
    )
    return bool(await session.scalar(select(or_(exists(library), exists(agent)))))


async def read_by_run(session: AsyncSession, url: str, run_id: uuid.UUID) -> LibraryDocument | None:
    """The library row for `url` if the run `run_id` read it, kept or dropped."""
    found: LibraryDocument | None = await session.scalar(
        select(LibraryDocument).where(LibraryDocument.url == url, LibraryDocument.run_id == run_id)
    )
    return found


async def save_agent_item(
    session: AsyncSession, *, run_id: uuid.UUID, url: str, title: str, site: str, form: NewsForm
) -> bool:
    """Saves one of the agent's picks with the reader's form. False when this run had
    already saved it. Doesn't commit."""
    result = await session.execute(
        insert(AgentNewsItem)
        .values(
            run_id=run_id,
            url=url,
            title=title,
            site=site,
            summary=form.summary,
            news_kind=form.kind,
            conditions=list(form.conditions),
            joints=list(form.joints),
            topics=list(form.topics),
            published_on=form.published_on,
        )
        .on_conflict_do_nothing(constraint="agent_news_items_run_id_url_key")
        .returning(AgentNewsItem.id)
    )
    return result.scalar() is not None
