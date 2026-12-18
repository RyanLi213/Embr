"""Database code for "about you" answers. Only repositories talk to the database, and
every query here is limited to one person's own answers (`user_id`)."""

import uuid
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.models.about_you import AboutYou

# The "one row per person" rule in the database (migration 0005)
_ONE_PER_PERSON = "about_you_pkey"


async def find_about_you(session: AsyncSession, *, user_id: uuid.UUID) -> AboutYou | None:
    """The person's saved answers, or None if they haven't saved any."""
    found: AboutYou | None = await session.scalar(
        select(AboutYou).where(AboutYou.user_id == user_id)
    )
    return found


async def save_about_you(
    session: AsyncSession, *, user_id: uuid.UUID, answers: dict[str, Any]
) -> AboutYou:
    """Adds the person's answers, or replaces the ones already there.

    It's one statement ("insert, or update if this person already has answers"),
    so two saves at the same moment can never make two rows for one person.
    """
    statement = (
        insert(AboutYou)
        .values(user_id=user_id, **answers)
        .on_conflict_do_update(
            constraint=_ONE_PER_PERSON,
            set_={**answers, "updated_at": func.now()},
        )
        .returning(AboutYou)
    )
    # populate_existing: if these answers are already loaded, refresh them with the new values
    result = await session.scalars(statement, execution_options={"populate_existing": True})
    return result.one()


async def delete_about_you(session: AsyncSession, *, user_id: uuid.UUID) -> None:
    """Deletes the person's answers. Nothing happens if there are none."""
    await session.execute(delete(AboutYou).where(AboutYou.user_id == user_id))
