"""HTTP layer for what the signed-in person tells Ask Embr about themselves.

There's no user ID in the address: the sign-in token decides whose answers these are,
so nobody can reach someone else's by changing the address.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.core.auth import SignedInPerson, get_signed_in_person
from embr_api.core.database import get_session
from embr_api.schemas.about_you import AboutYouAnswers, AboutYouResponse
from embr_api.services import about_you

router = APIRouter(prefix="/me/about-you", tags=["about-you"])

SignedIn = Annotated[SignedInPerson, Depends(get_signed_in_person)]
Session = Annotated[AsyncSession, Depends(get_session)]

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not signed in, or the sign-in token isn't valid"},
}


@router.get(
    "",
    summary="What the signed-in person has told Ask Embr about themselves, or null if nothing",
    responses=_ERRORS,
)
async def load(person: SignedIn, session: Session) -> AboutYouResponse | None:
    return await about_you.load_about_you(session, person)


@router.put(
    "",
    summary="Save what the signed-in person tells Ask Embr, replacing any earlier answers",
    responses=_ERRORS,
)
async def save(answers: AboutYouAnswers, person: SignedIn, session: Session) -> AboutYouResponse:
    return await about_you.save_about_you(session, person, answers)


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete what the signed-in person told Ask Embr (safe to repeat)",
    responses=_ERRORS,
)
async def delete(person: SignedIn, session: Session) -> None:
    await about_you.delete_about_you(session, person)
