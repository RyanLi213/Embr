"""HTTP layer for Ask Embr's chat. The reply streams back as server-sent events, so the
website can show the answer while it's being written.

Sign-in and the request's rules are checked before the stream starts, so a refused
request still gets a plain 401 or 422.
"""

from collections.abc import AsyncIterator
from contextlib import aclosing
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.sse import EventSourceResponse
from opentelemetry.sdk.trace import TracerProvider
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from embr_api.chat.providers import ChatAI, get_chat_ai
from embr_api.chat.tracing import ChatTrace, get_tracer_provider
from embr_api.core.auth import SignedInPerson, get_signed_in_person
from embr_api.core.config import Settings, get_settings
from embr_api.core.database import get_session_factory
from embr_api.schemas.chat import ChatEvent, ChatRequest
from embr_api.services.chat import run_chat

router = APIRouter(prefix="/chat", tags=["chat"])

SignedIn = Annotated[SignedInPerson, Depends(get_signed_in_person)]
AI = Annotated[ChatAI, Depends(get_chat_ai)]
SessionFactory = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]
AppSettings = Annotated[Settings, Depends(get_settings)]
Tracing = Annotated[TracerProvider | None, Depends(get_tracer_provider)]

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "Not signed in, or the sign-in token isn't valid"},
}


@router.post(
    "",
    response_class=EventSourceResponse,
    summary="Ask Embr a question. The reply streams back as events, `remaining` first, `done` last",
    responses=_ERRORS,
)
async def chat(
    body: ChatRequest,
    person: SignedIn,
    ai: AI,
    session_factory: SessionFactory,
    settings: AppSettings,
    tracing: Tracing,
) -> AsyncIterator[ChatEvent]:
    events = run_chat(
        session_factory=session_factory,
        ai=ai,
        person=person,
        turns=body.messages,
        limit=settings.daily_question_limit,
        trace=ChatTrace(tracing),
    )
    # aclosing: when the person leaves, the chat (and Claude's stream) stops right away
    async with aclosing(events) as stream:
        async for event in stream:
            yield event
