"""Business logic for the "New for you" cards. Routes call this; it knows nothing about HTTP.

Picks are worked out from the person's "about you" answers each time they're
asked for, and never saved or logged.
"""

import datetime as dt

from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.core.auth import SignedInPerson
from embr_api.repositories import news
from embr_api.repositories.about_you import find_about_you
from embr_api.repositories.users import find_user_id
from embr_api.schemas.about_you import AboutYouAnswers
from embr_api.schemas.news import NewsCard


async def news_for_you(session: AsyncSession, person: SignedInPerson) -> list[NewsCard]:
    """Up to 3 recent items that fit the person's answers; none if they haven't saved any."""
    user_id = await find_user_id(session, clerk_id=person.clerk_id)
    if user_id is None:
        return []
    saved = await find_about_you(session, user_id=user_id)
    if saved is None:
        return []
    answers = AboutYouAnswers.model_validate(saved, from_attributes=True)
    today = dt.datetime.now(dt.UTC).date()
    picks = await news.news_for_you(session, answers, today)
    return [
        NewsCard(
            title=pick.title,
            summary=pick.summary,
            url=pick.url,
            site=pick.site,
            published_on=pick.published_on,
        )
        for pick in picks
    ]
