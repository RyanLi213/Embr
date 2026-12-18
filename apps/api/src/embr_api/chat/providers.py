"""The AI parts of Ask Embr's chat, as interfaces the chat service uses: the embedder
(Voyage), the safety check and the answer (Claude). The real ones and fakes both fit,
so tests and the end-to-end test make no paid calls.
"""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Literal, Protocol

from anthropic import AsyncAnthropic
from fastapi import Request
from pydantic import BaseModel, ConfigDict

from embr_api.core.config import Settings
from embr_api.library.embeddings import Embedder, EmbeddingBatch, EmbeddingError, VoyageEmbedder
from embr_api.repositories.library import ChunkHit
from embr_api.schemas.about_you import AboutYouAnswers, Condition, Joint, Topic
from embr_api.schemas.chat import ChatTurn


class AIUnavailableError(Exception):
    """Claude or Voyage couldn't answer: down, timed out, refused, or not set up.
    Messages name the kind of failure only, never what the person asked."""


class Mentions(BaseModel):
    """What the person said about themselves in their newest message, from the fixed lists."""

    model_config = ConfigDict(extra="forbid")

    condition: Condition | None
    joints: list[Joint]
    topics: list[Topic]


class CheckResult(BaseModel):
    """The safety check's verdict on the newest message, and any "about you" facts in it."""

    model_config = ConfigDict(extra="forbid")

    category: Literal["ordinary", "medical_decision", "emergency", "crisis", "off_topic"]
    mentions: Mentions


@dataclass(frozen=True)
class Usage:
    """Tokens a Claude call used (what Anthropic charges for)."""

    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class AnswerPiece:
    """One piece of a streamed answer: some text, a citation (the index of the search
    result it came from), or, last of all, the tokens the answer used."""

    text: str | None = None
    cited: int | None = None
    usage: Usage | None = None


class Checker(Protocol):
    async def check(self, turns: list[ChatTurn]) -> tuple[CheckResult, Usage]: ...


class Answerer(Protocol):
    def answer(
        self, turns: list[ChatTurn], chunks: list[ChunkHit], about_you: AboutYouAnswers | None
    ) -> AsyncGenerator[AnswerPiece]: ...


@dataclass(frozen=True)
class ChatAI:
    embedder: Embedder
    checker: Checker
    answerer: Answerer
    # Which models the steps use, for the traces
    check_model: str
    answer_model: str


async def embed_question(embedder: Embedder, text: str) -> EmbeddingBatch:
    """Turns the question into numbers for search. Voyage failing (including its free
    tier's 3-requests-a-minute limit) becomes AIUnavailableError."""
    try:
        return await embedder.embed_query(text)
    except EmbeddingError as error:
        raise AIUnavailableError("Voyage couldn't embed the question") from error


class _NoVoyageKey:
    """Stands in for Voyage when its key isn't set: every call fails as unavailable."""

    model = "voyage-not-set-up"

    async def embed_documents(self, texts: object) -> EmbeddingBatch:
        raise EmbeddingError("Voyage's key isn't set")

    async def embed_query(self, text: str) -> EmbeddingBatch:
        raise EmbeddingError("Voyage's key isn't set")

    async def embed_queries(self, texts: object) -> EmbeddingBatch:
        raise EmbeddingError("Voyage's key isn't set")


def build_chat_ai(settings: Settings) -> ChatAI:
    """The real Claude and Voyage, or the fakes when `ai_mode` is "fake"."""
    # Imported here: both modules use this one's types
    if settings.ai_mode == "fake":
        from embr_api.chat.fakes import FakeAnswerer, FakeChecker, FakeEmbedder

        return ChatAI(
            FakeEmbedder(), FakeChecker(), FakeAnswerer(), "fake-checker", "fake-answerer"
        )

    from embr_api.chat.claude import ClaudeAnswerer, ClaudeChecker

    embedder: Embedder = (
        VoyageEmbedder(settings.voyage_api_key.get_secret_value(), settings.embedding_model)
        if settings.voyage_api_key
        else _NoVoyageKey()
    )
    client = (
        AsyncAnthropic(
            api_key=settings.anthropic_api_key.get_secret_value(), timeout=30.0, max_retries=2
        )
        if settings.anthropic_api_key
        else None
    )
    return ChatAI(
        embedder,
        ClaudeChecker(client, settings.check_model),
        ClaudeAnswerer(client, settings.answer_model),
        settings.check_model,
        settings.answer_model,
    )


def get_chat_ai(request: Request) -> ChatAI:
    """FastAPI dependency: the chat's AI, built once when the app starts."""
    chat_ai: ChatAI = request.app.state.chat_ai
    return chat_ai
