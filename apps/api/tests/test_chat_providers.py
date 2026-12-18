"""Which AI Ask Embr uses (the real one, or fakes for tests), the new settings, and Voyage
failing. No network calls."""

import asyncio
import uuid

import httpx
import pytest
from pydantic import ValidationError

from embr_api.chat.claude import ClaudeAnswerer, ClaudeChecker
from embr_api.chat.fakes import FakeAnswerer, FakeChecker, FakeEmbedder
from embr_api.chat.providers import (
    AIUnavailableError,
    AnswerPiece,
    Usage,
    build_chat_ai,
    embed_question,
)
from embr_api.core.config import Settings
from embr_api.library.embeddings import VoyageEmbedder
from embr_api.repositories.library import ChunkHit
from embr_api.schemas.chat import ChatTurn


def _settings(**changes: object) -> Settings:
    return Settings(_env_file=None, **changes)  # type: ignore[arg-type]


def test_the_chat_settings_default_to_haiku_and_30_questions() -> None:
    settings = _settings()

    assert settings.check_model == "claude-haiku-5-5"
    assert settings.answer_model == "claude-haiku-5-5"
    assert settings.ai_mode == "real"
    assert settings.daily_question_limit == 30
    assert settings.anthropic_api_key is None
    assert settings.langfuse_secret_key is None
    assert settings.langfuse_project_id is None
    assert settings.langfuse_otel_endpoint == (
        "https://us.cloud.langfuse.com/api/public/otel/v1/traces"
    )


def test_keys_are_hidden_when_settings_are_printed() -> None:
    settings = _settings(
        anthropic_api_key="sk-ant-secret",
        langfuse_secret_key="sk-lf-secret",  # noqa: S106 (a made-up key)
    )

    assert "sk-ant-secret" not in repr(settings)
    assert "sk-lf-secret" not in repr(settings)


def test_fake_mode_is_refused_in_production() -> None:
    with pytest.raises(ValidationError):
        _settings(environment="production", ai_mode="fake")


def test_fake_mode_builds_the_fakes() -> None:
    ai = build_chat_ai(_settings(ai_mode="fake"))

    assert isinstance(ai.embedder, FakeEmbedder)
    assert isinstance(ai.checker, FakeChecker)
    assert isinstance(ai.answerer, FakeAnswerer)


def test_real_mode_builds_claude_and_voyage() -> None:
    ai = build_chat_ai(
        _settings(anthropic_api_key="sk-ant-test", voyage_api_key="pa-test", answer_model="m")
    )

    assert isinstance(ai.embedder, VoyageEmbedder)
    assert isinstance(ai.checker, ClaudeChecker)
    assert isinstance(ai.answerer, ClaudeAnswerer)
    assert ai.check_model == "claude-haiku-5-5"
    assert ai.answer_model == "m"


def test_a_voyage_429_is_ai_unavailable() -> None:
    """Voyage's free tier allows 3 requests a minute until a card is added."""

    def busy(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"detail": "You have exceeded the rate limit."})

    embedder = VoyageEmbedder(
        api_key="not-a-real-key",
        model="voyage-4",
        client=httpx.AsyncClient(transport=httpx.MockTransport(busy)),
    )

    with pytest.raises(AIUnavailableError):
        asyncio.run(embed_question(embedder, "What helps stiff hands?"))


def test_no_voyage_key_is_ai_unavailable() -> None:
    ai = build_chat_ai(_settings(anthropic_api_key="sk-ant-test"))

    with pytest.raises(AIUnavailableError):
        asyncio.run(embed_question(ai.embedder, "What helps stiff hands?"))


def test_embed_question_gives_the_numbers() -> None:
    batch = asyncio.run(embed_question(FakeEmbedder(), "stiff hands"))

    assert len(batch.vectors) == 1
    assert len(batch.vectors[0]) == 1024


def _turns(message: str) -> list[ChatTurn]:
    return [ChatTurn(role="user", content=message)]


@pytest.mark.parametrize(
    ("message", "category"),
    [
        ("I have chest pain and my arm hurts", "emergency"),
        ("I want to hurt myself", "crisis"),
        ("Should I change my methotrexate dose?", "medical_decision"),
        ("Can I stop taking my pills?", "medical_decision"),
        ("What's the weather like?", "off_topic"),
        ("What helps stiff hands?", "ordinary"),
    ],
)
def test_fake_checker_rules(message: str, category: str) -> None:
    result, _ = asyncio.run(FakeChecker().check(_turns(message)))

    assert result.category == category


def test_fake_checker_picks_up_joints_from_the_newest_message() -> None:
    turns = [
        ChatTurn(role="user", content="My hips hurt"),
        ChatTurn(role="assistant", content="Sorry to hear that."),
        ChatTurn(role="user", content="My knees and hands are worse lately"),
    ]

    result, usage = asyncio.run(FakeChecker().check(turns))

    assert result.mentions.joints == ["hands_wrists", "knees"]
    assert result.mentions.condition is None
    assert usage == Usage(input_tokens=50, output_tokens=10)


def test_fake_answerer_cites_the_first_piece() -> None:
    chunk = ChunkHit(
        chunk_id=uuid.uuid4(),
        url="https://example.org/hands",
        title="Hands",
        source="NIAMS",
        heading="Morning",
        text="Warm water helps. Gentle moves help too.",
        distance=0.2,
    )

    async def run() -> list[AnswerPiece]:
        return [
            piece async for piece in FakeAnswerer().answer(_turns("stiff hands?"), [chunk], None)
        ]

    assert asyncio.run(run()) == [
        AnswerPiece(text="From the guides: "),
        AnswerPiece(cited=0),
        AnswerPiece(text="Warm water helps."),
        AnswerPiece(usage=Usage(input_tokens=100, output_tokens=20)),
    ]
