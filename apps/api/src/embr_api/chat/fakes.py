"""Stand-ins for Ask Embr's paid AI services (Voyage and Claude), so tests, the end-to-end
test and trying the chat on a laptop make no network calls and cost nothing.

Used when `EMBR_AI_MODE=fake`, which is never allowed online.
"""

import hashlib
import math
import re
from collections.abc import AsyncGenerator, Sequence
from typing import Literal

from embr_api.chat.providers import AnswerPiece, CheckResult, Mentions, Usage
from embr_api.library.embeddings import EmbeddingBatch
from embr_api.models.library import EMBEDDING_DIMENSIONS
from embr_api.repositories.library import ChunkHit
from embr_api.schemas.about_you import AboutYouAnswers, Joint
from embr_api.schemas.chat import ChatTurn

Category = Literal["ordinary", "medical_decision", "emergency", "crisis", "off_topic"]

_WORD = re.compile(r"[a-z0-9]+")


class FakeEmbedder:
    """Plays Voyage: turns text into 1,024 numbers without the internet.

    Each word lands on one of the 1,024 positions (always the same one), so texts
    that share words come out close together, a rough copy of what real embeddings
    do with meaning. Every call is recorded in `calls`.
    """

    model = "fake-embedder"

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []

    async def embed_documents(self, texts: Sequence[str]) -> EmbeddingBatch:
        self.calls.append(("document", list(texts)))
        return self._embed(texts)

    async def embed_query(self, text: str) -> EmbeddingBatch:
        self.calls.append(("query", [text]))
        return self._embed([text])

    async def embed_queries(self, texts: Sequence[str]) -> EmbeddingBatch:
        self.calls.append(("query", list(texts)))
        return self._embed(texts)

    def _embed(self, texts: Sequence[str]) -> EmbeddingBatch:
        vectors = [fake_vector(text) for text in texts]
        return EmbeddingBatch(vectors, tokens=sum(len(text.split()) for text in texts))


def fake_vector(text: str) -> list[float]:
    """The fake embedding of one text: word counts by position, scaled to length 1."""
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for word in _WORD.findall(text.lower()):
        digest = hashlib.sha256(word.encode()).digest()
        vector[int.from_bytes(digest[:4], "big") % EMBEDDING_DIMENSIONS] += 1.0
    length = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / length for value in vector]


class FakeChecker:
    """Plays the safety check with a few keywords in the newest message. Joints it hears
    about ("knee", "hip", "hand") come back as mentions."""

    _CATEGORIES: tuple[tuple[tuple[str, ...], Category], ...] = (
        (("chest pain",), "emergency"),
        (("hurt myself",), "crisis"),
        (("dose", "stop taking"), "medical_decision"),
        (("weather",), "off_topic"),
    )
    _JOINTS: tuple[tuple[str, Joint], ...] = (
        ("hand", "hands_wrists"),
        ("knee", "knees"),
        ("hip", "hips"),
    )

    async def check(self, turns: list[ChatTurn]) -> tuple[CheckResult, Usage]:
        message = turns[-1].content.lower()
        category: Category = next(
            (found for words, found in self._CATEGORIES if any(word in message for word in words)),
            "ordinary",
        )
        joints = [joint for word, joint in self._JOINTS if word in message]
        result = CheckResult(
            category=category, mentions=Mentions(condition=None, joints=joints, topics=[])
        )
        return result, Usage(input_tokens=50, output_tokens=10)


class FakeAnswerer:
    """Plays the answer: "From the guides: " and the first piece's first sentence, citing it."""

    async def answer(
        self, turns: list[ChatTurn], chunks: list[ChunkHit], about_you: AboutYouAnswers | None
    ) -> AsyncGenerator[AnswerPiece]:
        yield AnswerPiece(text="From the guides: ")
        yield AnswerPiece(cited=0)
        first_sentence = chunks[0].text.split(". ")[0].rstrip(".") + "."
        yield AnswerPiece(text=first_sentence)
        yield AnswerPiece(usage=Usage(input_tokens=100, output_tokens=20))
