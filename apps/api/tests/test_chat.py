"""Ask Embr's chat (`POST /v1/chat`) against a real, throwaway Postgres, with stand-ins for
Claude and Voyage that follow a script and note what they were given.

The two guide pages are embedded by hand, so the search order is known in advance. For
any question except FAR_QUESTION it's: stiff hands' first piece (distance 0.005), then
the knees page (0.016), then stiff hands' second piece (0.042). FAR_QUESTION is far from
every page.
"""

import asyncio
import datetime as dt
import logging
from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from embr_api.chat.fakes import Category
from embr_api.chat.providers import (
    AIUnavailableError,
    AnswerPiece,
    ChatAI,
    CheckResult,
    Mentions,
    Usage,
    get_chat_ai,
)
from embr_api.chat.tracing import ChatTrace
from embr_api.core.auth import SignedInPerson
from embr_api.core.database import create_engine, create_session_factory
from embr_api.library.embeddings import EmbeddingBatch, EmbeddingError
from embr_api.repositories.library import ChunkHit
from embr_api.schemas.about_you import AboutYouAnswers, Condition, Joint, Topic
from embr_api.schemas.chat import ChatTurn
from embr_api.services.chat import run_chat
from tests.conftest import FakeClerk, read_events, run_sql, signed_in

URL = "/v1/chat"
MODEL = "chat-test-embedder"

QUESTION = "What helps stiff hands in the morning?"
FAR_QUESTION = "Which train goes to the airport?"

# The person the fake Clerk signs in as, for the tests that call the service directly
ALEX = SignedInPerson(
    clerk_id="user_test123", email="alex@example.com", name="Alex Example", phone=None
)

STIFF_HANDS = {
    "title": "Stiff hands",
    "source": "NIAMS",
    "url": "https://example.org/chat-test/stiff-hands",
}
KNEES = {
    "title": "Knees",
    "source": "Arthritis Society",
    "url": "https://example.org/chat-test/knees",
}


def _vector(*weights: tuple[int, float]) -> list[float]:
    """1,024 zeros, with the given (position, value) pairs set."""
    vector = [0.0] * 1024
    for position, value in weights:
        vector[position] = value
    return vector


NEAR = _vector((0, 1.0))
FAR = _vector((5, 1.0))


# ---- Stand-ins for Voyage and Claude ----


class PinnedEmbedder:
    """Plays Voyage: FAR_QUESTION gets the FAR numbers, any other question the NEAR ones."""

    model = MODEL

    def __init__(self, *, fails: bool = False) -> None:
        self.fails = fails
        self.calls: list[str] = []

    async def embed_query(self, text: str) -> EmbeddingBatch:
        self.calls.append(text)
        if self.fails:
            raise EmbeddingError("Voyage answered 429")
        return EmbeddingBatch([FAR if text == FAR_QUESTION else NEAR], tokens=9)

    async def embed_documents(self, texts: Sequence[str]) -> EmbeddingBatch:
        raise AssertionError("the chat only embeds questions")

    async def embed_queries(self, texts: Sequence[str]) -> EmbeddingBatch:
        raise AssertionError("the chat embeds one question at a time")


class ScriptedChecker:
    """Plays Claude's safety check: always gives the same verdict, or fails."""

    def __init__(
        self,
        category: Category = "ordinary",
        *,
        condition: Condition | None = None,
        joints: Sequence[Joint] = (),
        topics: Sequence[Topic] = (),
        fails: bool = False,
    ) -> None:
        mentions = Mentions(condition=condition, joints=list(joints), topics=list(topics))
        self.result = CheckResult(category=category, mentions=mentions)
        self.fails = fails
        self.calls: list[list[ChatTurn]] = []

    async def check(self, turns: list[ChatTurn]) -> tuple[CheckResult, Usage]:
        self.calls.append(turns)
        if self.fails:
            raise AIUnavailableError("Claude's check failed (APIStatusError)")
        return self.result, Usage(input_tokens=50, output_tokens=10)


ANSWER = (
    AnswerPiece(text="Warm water "),
    AnswerPiece(cited=0),
    AnswerPiece(text="helps."),
    AnswerPiece(usage=Usage(input_tokens=900, output_tokens=42)),
)


class ScriptedAnswerer:
    """Plays Claude's answer: yields `pieces`, then fails if told to. Notes what it was
    given, whether it got to the end, and whether it was closed."""

    def __init__(self, pieces: Sequence[AnswerPiece] = ANSWER, *, fails: bool = False) -> None:
        self.pieces = list(pieces)
        self.fails = fails
        self.calls: list[tuple[list[ChatTurn], list[ChunkHit], AboutYouAnswers | None]] = []
        self.finished = False
        self.closed = False

    async def answer(
        self, turns: list[ChatTurn], chunks: list[ChunkHit], about_you: AboutYouAnswers | None
    ) -> AsyncGenerator[AnswerPiece]:
        self.calls.append((turns, chunks, about_you))
        try:
            for piece in self.pieces:
                yield piece
            if self.fails:
                raise AIUnavailableError("Claude's answer failed (APIConnectionError)")
            self.finished = True
        finally:
            self.closed = True


def _ai(
    *,
    embedder: PinnedEmbedder | None = None,
    checker: ScriptedChecker | None = None,
    answerer: ScriptedAnswerer | None = None,
) -> ChatAI:
    return ChatAI(
        embedder or PinnedEmbedder(),
        checker or ScriptedChecker(),
        answerer or ScriptedAnswerer(),
        "test-checker",
        "test-answerer",
    )


# ---- Setting up and reading back ----


async def _add_library(database_url: str) -> None:
    await run_sql(
        database_url,
        "DELETE FROM library_documents WHERE url LIKE 'https://example.org/chat-test/%'",
    )
    pages: list[tuple[dict[str, str], list[str], list[str], list[tuple[str, list[float]]]]] = [
        (
            STIFF_HANDS,
            [],
            [],
            [
                ("Warm water helps stiff hands. Try it first.", _vector((0, 1.0), (1, 0.10))),
                ("A jar opener makes lids easier.", _vector((0, 1.0), (1, 0.30))),
            ],
        ),
        (KNEES, ["oa"], ["knees"], [("Gentle cycling helps knees.", _vector((0, 1.0), (1, 0.18)))]),
    ]
    for page, conditions, joints, pieces in pages:
        rows = await run_sql(
            database_url,
            """
            INSERT INTO library_documents
                (url, kind, source, title, content_hash, conditions, joints)
            VALUES (:url, 'guide', :source, :title, 'hash', :conditions, :joints)
            RETURNING id
            """,
            {**page, "conditions": conditions, "joints": joints},
        )
        for position, (text, vector) in enumerate(pieces):
            await run_sql(
                database_url,
                """
                INSERT INTO library_chunks
                    (document_id, position, heading, text, embedding, embedding_model)
                VALUES (:document_id, :position, 'Tips', :text, CAST(:embedding AS vector), :model)
                """,
                {
                    "document_id": rows[0][0],
                    "position": position,
                    "text": text,
                    "embedding": "[" + ",".join(str(value) for value in vector) + "]",
                    "model": MODEL,
                },
            )


@pytest.fixture
def library(database_url: str) -> None:
    asyncio.run(_add_library(database_url))


@pytest.fixture
def no_users(database_url: str) -> None:
    """For the tests that call the service directly, without the `client` fixture."""
    asyncio.run(run_sql(database_url, "DELETE FROM users"))


def _asked_earlier(database_url: str, times: int, hours_ago: float) -> None:
    """Saves the fake Clerk's person, with `times` questions asked `hours_ago` hours ago."""
    rows = asyncio.run(
        run_sql(database_url, "INSERT INTO users (clerk_id) VALUES ('user_test123') RETURNING id")
    )
    asyncio.run(
        run_sql(
            database_url,
            """
            INSERT INTO chat_questions (user_id, asked_at)
            SELECT CAST(:user_id AS uuid), CAST(:asked_at AS timestamptz)
            FROM generate_series(1, :times)
            """,
            {
                "user_id": rows[0][0],
                "asked_at": dt.datetime.now(dt.UTC) - dt.timedelta(hours=hours_ago),
                "times": times,
            },
        )
    )


def _count(database_url: str, table: str) -> int:
    count: int = asyncio.run(run_sql(database_url, f"SELECT count(*) FROM {table}"))[0][0]  # noqa: S608
    return count


def _ask(
    client: TestClient, fake_clerk: FakeClerk, ai: ChatAI, *messages: str
) -> list[dict[str, Any]]:
    """Sends a conversation (the person and Ask Embr taking turns, starting and ending with
    the person; just QUESTION if none is given) and reads back the events."""
    cast(FastAPI, client.app).dependency_overrides[get_chat_ai] = lambda: ai
    turns = [
        {"role": "user" if number % 2 == 0 else "assistant", "content": message}
        for number, message in enumerate(messages or (QUESTION,))
    ]
    response = client.post(URL, json={"messages": turns}, headers=signed_in(fake_clerk))
    return read_events(response)


def _save_about_you(
    client: TestClient,
    fake_clerk: FakeClerk,
    condition: Condition,
    joints: list[Joint],
    topics: list[Topic],
) -> None:
    answers = {"condition": condition, "joints": joints, "topics": topics}
    response = client.put("/v1/me/about-you", json=answers, headers=signed_in(fake_clerk))
    assert response.status_code == 200


def _types(events: list[dict[str, Any]]) -> list[str]:
    return [event["type"] for event in events]


async def _collect(events: AsyncIterator[BaseModel]) -> list[dict[str, Any]]:
    return [event.model_dump() async for event in events]


def _question(text: str = QUESTION) -> list[ChatTurn]:
    return [ChatTurn(role="user", content=text)]


REMAINING_29 = {"type": "remaining", "left": 29}
DONE = {"type": "done"}


def _fixed(reason: str) -> dict[str, Any]:
    return {"type": "fixed", "reason": reason, "retry_in_hours": None}


def _suggestion(
    condition: Condition | None, joints: list[Joint], topics: list[Topic]
) -> dict[str, Any]:
    return {"type": "suggestion", "condition": condition, "joints": joints, "topics": topics}


# ---- An ordinary question ----


@pytest.mark.usefixtures("library")
def test_an_ordinary_question_streams_its_events_in_order(
    client: TestClient, fake_clerk: FakeClerk
) -> None:
    events = _ask(client, fake_clerk, _ai())

    assert events == [
        REMAINING_29,
        {"type": "text", "text": "Warm water "},
        {"type": "text", "text": "helps."},
        {"type": "sources", "sources": [STIFF_HANDS]},
        DONE,
    ]


@pytest.mark.usefixtures("library")
def test_sources_are_the_pages_cited_each_once_in_order(
    client: TestClient, fake_clerk: FakeClerk
) -> None:
    # In search order, piece 0 is stiff hands, 1 is knees and 2 is stiff hands again
    citing = ScriptedAnswerer(
        [
            AnswerPiece(text="Try "),
            AnswerPiece(cited=1),
            AnswerPiece(cited=2),
            AnswerPiece(text="these."),
            AnswerPiece(cited=0),
            AnswerPiece(cited=1),
        ]
    )

    events = _ask(client, fake_clerk, _ai(answerer=citing))

    assert events[-2] == {"type": "sources", "sources": [KNEES, STIFF_HANDS]}


@pytest.mark.usefixtures("library")
def test_a_citation_to_no_search_result_is_ignored(
    client: TestClient, fake_clerk: FakeClerk
) -> None:
    citing = ScriptedAnswerer([AnswerPiece(text="Try this."), AnswerPiece(cited=7)])

    events = _ask(client, fake_clerk, _ai(answerer=citing))

    assert events[-2] == {"type": "sources", "sources": []}


@pytest.mark.usefixtures("library")
def test_the_check_reads_the_whole_conversation_and_search_only_the_newest_question(
    client: TestClient, fake_clerk: FakeClerk
) -> None:
    embedder, checker, answerer = PinnedEmbedder(), ScriptedChecker(), ScriptedAnswerer()
    conversation = ("My hands ache.", "That sounds hard.", QUESTION)

    _ask(
        client,
        fake_clerk,
        _ai(embedder=embedder, checker=checker, answerer=answerer),
        *conversation,
    )

    expected = [
        ChatTurn(role="user", content="My hands ache."),
        ChatTurn(role="assistant", content="That sounds hard."),
        ChatTurn(role="user", content=QUESTION),
    ]
    assert checker.calls == [expected]
    assert embedder.calls == [QUESTION]
    assert answerer.calls[0][0] == expected


@pytest.mark.usefixtures("library")
def test_without_saved_answers_the_answer_gets_the_plain_search_order(
    client: TestClient, fake_clerk: FakeClerk
) -> None:
    answerer = ScriptedAnswerer()

    _ask(client, fake_clerk, _ai(answerer=answerer))

    ((_, chunks, about_you),) = answerer.calls
    assert about_you is None
    assert [hit.title for hit in chunks] == ["Stiff hands", "Knees", "Stiff hands"]


@pytest.mark.usefixtures("library")
def test_the_persons_answers_reach_the_answer_and_the_search(
    client: TestClient, fake_clerk: FakeClerk
) -> None:
    _save_about_you(client, fake_clerk, "oa", ["knees"], [])
    answerer = ScriptedAnswerer()

    _ask(client, fake_clerk, _ai(answerer=answerer))

    ((_, chunks, about_you),) = answerer.calls
    assert about_you == AboutYouAnswers(condition="oa", joints=["knees"], topics=[])
    # The knees page is tagged OA and knees, so it moves above the closer stiff hands piece
    assert [hit.title for hit in chunks] == ["Knees", "Stiff hands", "Stiff hands"]


# ---- Fixed replies ----


@pytest.mark.usefixtures("library")
@pytest.mark.parametrize(
    ("category", "reason"),
    [
        ("medical_decision", "medical"),
        ("emergency", "emergency"),
        ("crisis", "crisis"),
        ("off_topic", "off_topic"),
    ],
)
def test_each_safety_category_gets_its_fixed_reply_and_no_search_or_answer(
    client: TestClient, fake_clerk: FakeClerk, category: Category, reason: str
) -> None:
    # Saved answers and a new joint mentioned, but a safety reply never comes with a suggestion
    _save_about_you(client, fake_clerk, "oa", ["knees"], [])
    embedder, answerer = PinnedEmbedder(), ScriptedAnswerer()
    checker = ScriptedChecker(category, joints=["hips"])

    events = _ask(client, fake_clerk, _ai(embedder=embedder, checker=checker, answerer=answerer))

    assert events == [REMAINING_29, _fixed(reason), DONE]
    assert embedder.calls == []
    assert answerer.calls == []


@pytest.mark.usefixtures("library")
def test_a_question_far_from_every_page_gets_not_in_guides(
    client: TestClient, fake_clerk: FakeClerk
) -> None:
    answerer = ScriptedAnswerer()

    events = _ask(client, fake_clerk, _ai(answerer=answerer), FAR_QUESTION)

    assert events == [REMAINING_29, _fixed("not_in_guides"), DONE]
    assert answerer.calls == []


# ---- The daily limit ----


@pytest.mark.usefixtures("library")
def test_the_31st_question_in_24_hours_gets_the_limit_without_any_ai(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    _asked_earlier(database_url, times=30, hours_ago=1)
    embedder, checker = PinnedEmbedder(), ScriptedChecker()

    events = _ask(client, fake_clerk, _ai(embedder=embedder, checker=checker))

    assert events == [
        {"type": "remaining", "left": 0},
        {"type": "fixed", "reason": "limit", "retry_in_hours": 23},
        DONE,
    ]
    assert checker.calls == []
    assert embedder.calls == []
    assert _count(database_url, "chat_questions") == 30


@pytest.mark.usefixtures("library")
def test_remaining_counts_down(client: TestClient, fake_clerk: FakeClerk) -> None:
    left = [_ask(client, fake_clerk, _ai())[0]["left"] for _ in range(3)]

    assert left == [29, 28, 27]


@pytest.mark.usefixtures("library", "no_users")
def test_two_questions_at_once_at_the_limit_answer_only_one(database_url: str) -> None:
    _asked_earlier(database_url, times=29, hours_ago=1)

    async def ask_twice_at_once() -> list[list[dict[str, Any]]]:
        engine = create_engine(database_url)
        session_factory = create_session_factory(engine)
        try:
            return await asyncio.gather(
                *(
                    _collect(
                        run_chat(
                            session_factory=session_factory,
                            ai=_ai(),
                            person=ALEX,
                            turns=_question(),
                            limit=30,
                            trace=ChatTrace(),
                        )
                    )
                    for _ in range(2)
                )
            )
        finally:
            await engine.dispose()

    replies = asyncio.run(ask_twice_at_once())

    fixed = [event["reason"] for events in replies for event in events if event["type"] == "fixed"]
    assert fixed == ["limit"]
    assert sorted(_types(events)[-2] for events in replies) == ["fixed", "sources"]
    assert _count(database_url, "chat_questions") == 30


# ---- When the AI fails ----


@pytest.mark.usefixtures("library")
def test_the_check_failing_sends_an_error_and_still_counts(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    embedder = PinnedEmbedder()

    events = _ask(client, fake_clerk, _ai(embedder=embedder, checker=ScriptedChecker(fails=True)))

    assert events == [REMAINING_29, {"type": "error", "code": "ai_unavailable"}, DONE]
    assert embedder.calls == []
    assert _count(database_url, "chat_questions") == 1


@pytest.mark.usefixtures("library")
def test_an_ai_failure_is_logged_by_its_kind_only(
    client: TestClient, fake_clerk: FakeClerk, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger="embr_api")

    _ask(client, fake_clerk, _ai(checker=ScriptedChecker(fails=True)))

    warnings = [
        record.getMessage() for record in caplog.records if record.name.startswith("embr_api")
    ]
    assert warnings == ["Ask Embr couldn't answer: Claude's check failed (APIStatusError)"]
    assert not any(QUESTION in message for message in caplog.messages)


@pytest.mark.usefixtures("library")
def test_voyage_failing_sends_an_error(client: TestClient, fake_clerk: FakeClerk) -> None:
    answerer = ScriptedAnswerer()

    events = _ask(client, fake_clerk, _ai(embedder=PinnedEmbedder(fails=True), answerer=answerer))

    assert events == [REMAINING_29, {"type": "error", "code": "ai_unavailable"}, DONE]
    assert answerer.calls == []


@pytest.mark.usefixtures("library")
def test_the_answer_failing_halfway_keeps_the_text_and_ends_with_done(
    client: TestClient, fake_clerk: FakeClerk
) -> None:
    halfway = ScriptedAnswerer([AnswerPiece(text="Warm water ")], fails=True)

    events = _ask(client, fake_clerk, _ai(answerer=halfway))

    assert events == [
        REMAINING_29,
        {"type": "text", "text": "Warm water "},
        {"type": "error", "code": "ai_unavailable"},
        DONE,
    ]


@pytest.mark.usefixtures("library", "no_users")
def test_leaving_mid_answer_closes_the_claude_stream(database_url: str) -> None:
    answerer = ScriptedAnswerer()

    async def leave_after_the_first_text() -> tuple[list[str], bool]:
        engine = create_engine(database_url)
        events = run_chat(
            session_factory=create_session_factory(engine),
            ai=_ai(answerer=answerer),
            person=ALEX,
            turns=_question(),
            limit=30,
            trace=ChatTrace(),
        )
        seen: list[str] = [(await anext(events)).type, (await anext(events)).type]
        await events.aclose()
        # Checked at once: left to itself, Python would only close it a moment later
        closed_right_away = answerer.closed
        await engine.dispose()
        return seen, closed_right_away

    seen, closed_right_away = asyncio.run(leave_after_the_first_text())

    assert seen == ["remaining", "text"]
    assert closed_right_away
    assert not answerer.finished


# ---- Suggestions ----


@pytest.mark.usefixtures("library")
def test_a_suggestion_lists_only_whats_new(client: TestClient, fake_clerk: FakeClerk) -> None:
    _save_about_you(client, fake_clerk, "oa", ["knees"], ["sleep_energy"])
    checker = ScriptedChecker(
        condition="oa", joints=["knees", "hips"], topics=["sleep_energy", "gadgets_tools"]
    )

    events = _ask(client, fake_clerk, _ai(checker=checker))

    assert _types(events) == ["remaining", "text", "text", "sources", "suggestion", "done"]
    assert events[-2] == _suggestion(None, ["hips"], ["gadgets_tools"])


@pytest.mark.usefixtures("library")
def test_a_different_condition_is_suggested(client: TestClient, fake_clerk: FakeClerk) -> None:
    _save_about_you(client, fake_clerk, "oa", [], [])

    events = _ask(client, fake_clerk, _ai(checker=ScriptedChecker(condition="ra")))

    assert events[-2] == _suggestion("ra", [], [])


@pytest.mark.usefixtures("library")
def test_nothing_new_sends_no_suggestion(client: TestClient, fake_clerk: FakeClerk) -> None:
    _save_about_you(client, fake_clerk, "oa", ["knees"], [])
    checker = ScriptedChecker(condition="oa", joints=["knees"])

    events = _ask(client, fake_clerk, _ai(checker=checker))

    assert _types(events) == ["remaining", "text", "text", "sources", "done"]


@pytest.mark.usefixtures("library")
def test_no_suggestion_without_saved_answers(client: TestClient, fake_clerk: FakeClerk) -> None:
    events = _ask(client, fake_clerk, _ai(checker=ScriptedChecker(joints=["knees"])))

    assert _types(events) == ["remaining", "text", "text", "sources", "done"]


@pytest.mark.usefixtures("library")
def test_not_in_guides_still_sends_a_suggestion(client: TestClient, fake_clerk: FakeClerk) -> None:
    _save_about_you(client, fake_clerk, "oa", [], [])

    events = _ask(client, fake_clerk, _ai(checker=ScriptedChecker(joints=["hips"])), FAR_QUESTION)

    assert events == [
        REMAINING_29,
        _fixed("not_in_guides"),
        _suggestion(None, ["hips"], []),
        DONE,
    ]


# ---- Sign-in, the request's rules and the spec ----


@pytest.mark.usefixtures("library")
def test_chat_works_before_me_has_run(
    client: TestClient, fake_clerk: FakeClerk, database_url: str
) -> None:
    # Nobody is saved yet: the chat saves the person itself
    events = _ask(client, fake_clerk, _ai())

    assert events[0] == REMAINING_29
    rows = asyncio.run(run_sql(database_url, "SELECT clerk_id, email FROM users"))
    assert rows == [("user_test123", "alex@example.com")]
    assert _count(database_url, "chat_questions") == 1


def test_chat_needs_sign_in(client: TestClient, database_url: str) -> None:
    response = client.post(URL, json={"messages": [{"role": "user", "content": QUESTION}]})

    assert response.status_code == 401
    assert _count(database_url, "chat_questions") == 0


PRIVATE = "my private flare story"


@pytest.mark.parametrize(
    "messages",
    [
        [{"role": "user", "content": PRIVATE * 50}],
        [{"role": "user", "content": PRIVATE}, {"role": "assistant", "content": "  "}],
        [{"role": "assistant", "content": PRIVATE}, {"role": "user", "content": QUESTION}],
        [{"role": "user", "content": PRIVATE}] * 11,
    ],
    ids=["too long", "blank", "starts with Ask Embr", "too many turns"],
)
def test_a_refused_request_never_repeats_the_message(
    client: TestClient, fake_clerk: FakeClerk, database_url: str, messages: list[dict[str, str]]
) -> None:
    response = client.post(URL, json={"messages": messages}, headers=signed_in(fake_clerk))

    assert response.status_code == 422
    assert "private" not in response.text
    assert _count(database_url, "chat_questions") == 0


def test_the_spec_lists_every_event(client: TestClient) -> None:
    spec = cast(FastAPI, client.app).openapi()

    chat = spec["paths"]["/v1/chat"]["post"]
    assert "itemSchema" in chat["responses"]["200"]["content"]["text/event-stream"]
    assert "401" in chat["responses"]
    events = ("Remaining", "Fixed", "Text", "Sources", "Source", "Suggestion", "Error", "Done")
    assert {f"Chat{name}" for name in events} <= set(spec["components"]["schemas"])
