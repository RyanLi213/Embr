"""Stand-ins for paid outside services, so tests make no network calls and cost nothing."""

import hashlib
import math
import re
from collections.abc import Sequence

from embr_api.library.embeddings import EmbeddingBatch
from embr_api.models.library import EMBEDDING_DIMENSIONS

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
