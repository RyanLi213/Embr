"""HTTP layer for the signed-in person's check-ins: receives the request, calls the service.

There's no user ID in any address: the sign-in token decides whose check-ins
these are, so nobody can reach someone else's by changing the address.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.core.auth import SignedInPerson, get_signed_in_person
from embr_api.core.database import get_session
from embr_api.schemas.check_in import (
    CheckInAnswers,
    CheckInDay,
    CheckInImport,
    CheckInImportResult,
    CheckInRange,
    CheckInResponse,
    DayText,
)
from embr_api.services import check_ins

router = APIRouter(prefix="/check-ins", tags=["check-ins"])

SignedIn = Annotated[SignedInPerson, Depends(get_signed_in_person)]
Session = Annotated[AsyncSession, Depends(get_session)]

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not signed in, or the sign-in token isn't valid"},
}


@router.put(
    "/{date}",
    summary="Save the signed-in person's check-in for one day, replacing any earlier one",
    responses=_ERRORS,
)
async def save_day(
    date: Annotated[CheckInDay, Path(description="The person's own day, as YYYY-MM-DD")],
    answers: CheckInAnswers,
    person: SignedIn,
    session: Session,
) -> CheckInResponse:
    return await check_ins.save_check_in(session, person, date, answers)


@router.delete(
    "/{date}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete the signed-in person's check-in for one day (safe to repeat)",
    responses=_ERRORS,
)
async def delete_day(
    date: Annotated[DayText, Path(description="The person's own day, as YYYY-MM-DD")],
    person: SignedIn,
    session: Session,
) -> None:
    await check_ins.delete_check_in(session, person, date)


@router.get(
    "",
    summary="The signed-in person's check-ins between two days (both included), oldest first",
    responses=_ERRORS,
)
async def load_days(
    days: Annotated[CheckInRange, Query()],
    person: SignedIn,
    session: Session,
) -> list[CheckInResponse]:
    return await check_ins.load_check_ins(session, person, days)


@router.post(
    "/import",
    summary="Move check-ins a browser saved before signing in into the signed-in person's account",
    responses=_ERRORS,
)
async def import_days(
    browser: CheckInImport,
    person: SignedIn,
    session: Session,
) -> CheckInImportResult:
    return await check_ins.import_check_ins(session, person, browser)
