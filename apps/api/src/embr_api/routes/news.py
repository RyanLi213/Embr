"""HTTP layer for the "New for you" cards on Ask Embr's start screen.

There's no user ID in the address: the sign-in token decides whose answers the
picks come from.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.core.auth import SignedInPerson, get_signed_in_person
from embr_api.core.database import get_session
from embr_api.schemas.news import NewsCard
from embr_api.services import news

router = APIRouter(prefix="/news", tags=["news"])

SignedIn = Annotated[SignedInPerson, Depends(get_signed_in_person)]
Session = Annotated[AsyncSession, Depends(get_session)]

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not signed in, or the sign-in token isn't valid"},
}


@router.get(
    "/for-you",
    summary='Up to 3 recent news items that fit the signed-in person\'s "about you" answers',
    responses=_ERRORS,
)
async def for_you(person: SignedIn, session: Session) -> list[NewsCard]:
    return await news.news_for_you(session, person)
