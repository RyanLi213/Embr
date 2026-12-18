"""Database code for the chat's daily limit: counting and recording when people ask.

Only times are stored, never what was asked.
"""

import datetime as dt
import math
import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.models.chat_question import ChatQuestion
from embr_api.models.user import User

# How far back the limit looks
WINDOW = dt.timedelta(hours=24)


@dataclass(frozen=True)
class QuestionCount:
    # Whether this question may be answered (it was under the limit, and is now recorded)
    allowed: bool
    # How many more questions the person can ask in the next 24 hours
    left: int
    # When over the limit: about how many hours until they can ask again (at least 1)
    retry_in_hours: int | None


async def count_and_record(
    session: AsyncSession, *, user_id: uuid.UUID, limit: int, now: dt.datetime
) -> QuestionCount:
    """Counts the person's questions in the 24 hours before `now`, and records this one
    if they're under `limit`. Doesn't commit: the caller does.

    The person's row is locked first, so two questions sent at the same moment are
    counted one after the other and can't both slip under the limit.
    """
    await session.execute(select(User.id).where(User.id == user_id).with_for_update())
    since = now - WINDOW
    # Older times are no use to the limit, so they aren't kept
    await session.execute(
        delete(ChatQuestion).where(ChatQuestion.user_id == user_id, ChatQuestion.asked_at < since)
    )
    count, oldest = (
        await session.execute(
            select(func.count(), func.min(ChatQuestion.asked_at)).where(
                ChatQuestion.user_id == user_id, ChatQuestion.asked_at >= since
            )
        )
    ).one()

    if count >= limit:
        hours_until_free = (oldest + WINDOW - now) / dt.timedelta(hours=1)
        return QuestionCount(
            allowed=False, left=0, retry_in_hours=max(1, math.ceil(hours_until_free))
        )

    session.add(ChatQuestion(user_id=user_id, asked_at=now))
    await session.flush()
    return QuestionCount(allowed=True, left=limit - count - 1, retry_in_hours=None)
