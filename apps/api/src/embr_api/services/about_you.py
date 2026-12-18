"""Business logic for "about you" answers. Routes call this; it knows nothing about HTTP."""

from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.core.auth import SignedInPerson
from embr_api.repositories import about_you
from embr_api.repositories.users import find_user_id, save_signed_in_user
from embr_api.schemas.about_you import AboutYouAnswers, AboutYouResponse


async def load_about_you(session: AsyncSession, person: SignedInPerson) -> AboutYouResponse | None:
    """The person's saved answers, or None. Only reads: someone never saved has none."""
    user_id = await find_user_id(session, clerk_id=person.clerk_id)
    if user_id is None:
        return None
    found = await about_you.find_about_you(session, user_id=user_id)
    return None if found is None else AboutYouResponse.model_validate(found)


async def save_about_you(
    session: AsyncSession, person: SignedInPerson, answers: AboutYouAnswers
) -> AboutYouResponse:
    """Saves the person's answers, replacing any earlier ones.

    Saves the person first too, in case /v1/me (which runs in the background) hasn't yet,
    so a quick first save is never lost.
    """
    user = await save_signed_in_user(
        session,
        clerk_id=person.clerk_id,
        email=person.email,
        name=person.name,
        phone=person.phone,
    )
    saved = await about_you.save_about_you(session, user_id=user.id, answers=answers.model_dump())
    await session.commit()
    return AboutYouResponse.model_validate(saved)


async def delete_about_you(session: AsyncSession, person: SignedInPerson) -> None:
    """Deletes the person's answers. Safe to repeat: answers already gone, or someone
    never saved, are simply left as they are."""
    user_id = await find_user_id(session, clerk_id=person.clerk_id)
    if user_id is None:
        return
    await about_you.delete_about_you(session, user_id=user_id)
    await session.commit()
