"""HTTP layer for the health checks: receives the request, calls the service.

Two questions, as monitors and deploy tools expect:
- `/v1/health/live`: is the API running? Always 200; never touches the database.
- `/v1/health/ready`: can it do its job? 200 when the database answers, 503
  when it doesn't, so a simple monitor that only reads the status code notices.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.core.config import Settings, get_settings
from embr_api.core.database import get_session
from embr_api.schemas.health import HealthResponse, LiveResponse
from embr_api.services.health import get_health

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", summary="Check that the API is running")
async def read_live() -> LiveResponse:
    return LiveResponse(status="ok")


@router.get(
    "/ready",
    summary="Check that the API can reach its database",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": HealthResponse,
            "description": "The API is running, but its database doesn't answer",
        }
    },
)
async def read_ready(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_session)],
    response: Response,
) -> HealthResponse:
    health = await get_health(settings, session)
    if health.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return health
