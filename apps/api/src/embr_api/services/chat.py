"""Business logic for Ask Embr's chat: the daily limit, the safety check, the search and
the answer, streamed back as events. Routes call this; it knows nothing about HTTP.

Each database step opens its own short session, so no connection is held while Claude
writes. Nothing the person wrote is saved, logged or traced.
"""

import datetime as dt
import logging
import time
from collections.abc import AsyncGenerator
from contextlib import aclosing

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from embr_api.chat.providers import AIUnavailableError, ChatAI, Mentions, Usage, embed_question
from embr_api.chat.search import close_enough, preferred_conditions
from embr_api.chat.tracing import ChatTrace
from embr_api.core.auth import SignedInPerson
from embr_api.models.about_you import JOINTS, TOPICS
from embr_api.repositories.about_you import find_about_you
from embr_api.repositories.chat_questions import QuestionCount, count_and_record
from embr_api.repositories.library import ChunkHit, search_chunks
from embr_api.repositories.users import save_signed_in_user
from embr_api.schemas.about_you import AboutYouAnswers
from embr_api.schemas.chat import (
    ChatDone,
    ChatError,
    ChatEvent,
    ChatFixed,
    ChatRemaining,
    ChatSource,
    ChatSources,
    ChatSuggestion,
    ChatText,
    ChatTurn,
    FixedReason,
)

logger = logging.getLogger(__name__)

# How many library pieces the answer is written from
SEARCH_LIMIT = 5

# The fixed reply for each safety category ("ordinary" questions get an answer)
_SAFETY_REPLIES: dict[str, FixedReason] = {
    "medical_decision": "medical",
    "emergency": "emergency",
    "crisis": "crisis",
    "off_topic": "off_topic",
}


async def run_chat(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    ai: ChatAI,
    person: SignedInPerson,
    turns: list[ChatTurn],
    limit: int,
    trace: ChatTrace,
) -> AsyncGenerator[ChatEvent]:
    """Answers the newest message in `turns`, as events: `remaining` first, `done` last.

    The question counts toward the daily limit as soon as it arrives, even if the AI
    then fails, so a broken answer can't be retried for free without end.
    """
    async with session_factory() as session:
        # Saved here too, in case /v1/me (which runs in the background) hasn't yet
        user = await save_signed_in_user(
            session,
            clerk_id=person.clerk_id,
            email=person.email,
            name=person.name,
            phone=person.phone,
        )
        count = await count_and_record(
            session, user_id=user.id, limit=limit, now=dt.datetime.now(dt.UTC)
        )
        await session.commit()
        saved = await find_about_you(session, user_id=user.id) if count.allowed else None
    about_you = (
        None if saved is None else AboutYouAnswers.model_validate(saved, from_attributes=True)
    )

    yield ChatRemaining(left=count.left)

    outcome = "answered"
    steps = reply(
        session_factory=session_factory,
        ai=ai,
        turns=turns,
        count=count,
        about_you=about_you,
        trace=trace,
    )
    # aclosing: if the person leaves mid-answer, Claude's stream is closed right away
    async with aclosing(steps) as events:
        async for event in events:
            if isinstance(event, ChatFixed):
                outcome = f"fixed:{event.reason}"
            elif isinstance(event, ChatError):
                outcome = "error"
            yield event

    yield ChatDone()
    await trace.finish(outcome)


async def reply(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    ai: ChatAI,
    turns: list[ChatTurn],
    count: QuestionCount,
    about_you: AboutYouAnswers | None,
    trace: ChatTrace,
) -> AsyncGenerator[ChatEvent]:
    """Every event between `remaining` and `done`. The answer benchmark runs it too, so it
    scores exactly what people get."""
    if not count.allowed:
        yield ChatFixed(reason="limit", retry_in_hours=count.retry_in_hours)
        return

    try:
        started = time.time_ns()
        checked, usage = await ai.checker.check(turns)
        trace.check(
            model=ai.check_model, category=checked.category, usage=usage, started_ns=started
        )
        if checked.category != "ordinary":
            # Never a suggestion after a safety reply
            yield ChatFixed(reason=_SAFETY_REPLIES[checked.category])
            return

        started = time.time_ns()
        question = await embed_question(ai.embedder, turns[-1].content)
        async with session_factory() as session:
            hits = await search_chunks(
                session,
                embedding=question.vectors[0],
                model=ai.embedder.model,
                limit=SEARCH_LIMIT,
                prefer_conditions=preferred_conditions(about_you.condition if about_you else None),
                prefer_joints=about_you.joints if about_you else (),
            )
        trace.search(embedding_tokens=question.tokens, hits=hits, started_ns=started)

        if close_enough(hits):
            started = time.time_ns()
            cited: list[ChunkHit] = []
            usage = Usage(input_tokens=0, output_tokens=0)
            async with aclosing(ai.answerer.answer(turns, hits, about_you)) as pieces:
                async for piece in pieces:
                    if piece.text:
                        yield ChatText(text=piece.text)
                    # Claude cites search results by position; anything else is ignored
                    if piece.cited is not None and 0 <= piece.cited < len(hits):
                        cited.append(hits[piece.cited])
                    if piece.usage is not None:
                        usage = piece.usage
            trace.answer(model=ai.answer_model, usage=usage, started_ns=started)
            yield ChatSources(sources=_sources(cited))
        else:
            yield ChatFixed(reason="not_in_guides")

        suggestion = _suggestion(checked.mentions, about_you)
        if suggestion is not None:
            yield suggestion
    except AIUnavailableError as error:
        # The message names the kind of failure only, never what the person asked
        logger.warning("Ask Embr couldn't answer: %s", error)
        yield ChatError(code="ai_unavailable")


def _sources(cited: list[ChunkHit]) -> list[ChatSource]:
    """The pages behind the cited pieces, each once, in the order first cited."""
    pages: dict[str, ChatSource] = {}
    for hit in cited:
        pages.setdefault(hit.url, ChatSource(title=hit.title, source=hit.source, url=hit.url))
    return list(pages.values())


def _suggestion(mentions: Mentions, about_you: AboutYouAnswers | None) -> ChatSuggestion | None:
    """What the person mentioned about themselves that isn't saved yet, or None if nothing
    is new. Only for people with saved answers: the rest get the first-visit questions."""
    if about_you is None:
        return None
    condition = mentions.condition if mentions.condition != about_you.condition else None
    joints = sorted({j for j in mentions.joints if j not in about_you.joints}, key=JOINTS.index)
    topics = sorted({t for t in mentions.topics if t not in about_you.topics}, key=TOPICS.index)
    if condition is None and not joints and not topics:
        return None
    return ChatSuggestion(condition=condition, joints=joints, topics=topics)
