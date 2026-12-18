"""Turns text into numbers (embeddings) that place it by meaning, using Voyage AI.

Pieces of the library are embedded as "document"s and questions as "query"s:
Voyage tunes each side for the other, which makes search find better matches.
Calls go straight to Voyage's web API (one request per batch), so the API's
server image doesn't carry Voyage's SDK and everything it brings with it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

import httpx

from embr_api.models.library import EMBEDDING_DIMENSIONS

VOYAGE_EMBEDDINGS_URL = "https://api.voyageai.com/v1/embeddings"
# Texts per request: well under Voyage's limits (1,000 texts, 320,000 tokens for voyage-4)
BATCH_SIZE = 128


@dataclass(frozen=True)
class EmbeddingBatch:
    # One list of numbers per text, in the order the texts were given
    vectors: list[list[float]]
    # How many tokens Voyage counted (what it charges for)
    tokens: int


class EmbeddingError(Exception):
    """Voyage couldn't be reached, refused the request, or sent back something unexpected."""


class Embedder(Protocol):
    # The model that makes the numbers. Numbers from different models can't be compared
    model: str

    async def embed_documents(self, texts: Sequence[str]) -> EmbeddingBatch: ...

    async def embed_query(self, text: str) -> EmbeddingBatch: ...

    async def embed_queries(self, texts: Sequence[str]) -> EmbeddingBatch: ...


class VoyageEmbedder:
    def __init__(self, api_key: str, model: str, client: httpx.AsyncClient | None = None) -> None:
        self.model = model
        self._api_key = api_key
        self.client = client or httpx.AsyncClient(timeout=30)

    async def embed_documents(self, texts: Sequence[str]) -> EmbeddingBatch:
        return await self._embed_in_batches(texts, "document")

    async def embed_query(self, text: str) -> EmbeddingBatch:
        return await self._embed([text], "query")

    async def embed_queries(self, texts: Sequence[str]) -> EmbeddingBatch:
        """Many questions at once (for the benchmark), in as few requests as possible."""
        return await self._embed_in_batches(texts, "query")

    async def _embed_in_batches(
        self, texts: Sequence[str], input_type: Literal["document", "query"]
    ) -> EmbeddingBatch:
        vectors: list[list[float]] = []
        tokens = 0
        for start in range(0, len(texts), BATCH_SIZE):
            batch = await self._embed(texts[start : start + BATCH_SIZE], input_type)
            vectors.extend(batch.vectors)
            tokens += batch.tokens
        return EmbeddingBatch(vectors, tokens)

    async def _embed(
        self, texts: Sequence[str], input_type: Literal["document", "query"]
    ) -> EmbeddingBatch:
        try:
            response = await self.client.post(
                VOYAGE_EMBEDDINGS_URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "input": list(texts),
                    "model": self.model,
                    "input_type": input_type,
                    "output_dimension": EMBEDDING_DIMENSIONS,
                    "truncation": True,
                },
            )
        except httpx.HTTPError as error:
            raise EmbeddingError(f"couldn't reach Voyage ({type(error).__name__})") from error
        if response.status_code != 200:
            raise EmbeddingError(f"Voyage answered {response.status_code}: {response.text[:200]}")

        body = response.json()
        data = sorted(body["data"], key=lambda item: item["index"])
        vectors: list[list[float]] = [item["embedding"] for item in data]
        if len(vectors) != len(texts) or any(
            len(vector) != EMBEDDING_DIMENSIONS for vector in vectors
        ):
            raise EmbeddingError(
                f"expected {len(texts)} embeddings of {EMBEDDING_DIMENSIONS} numbers each"
            )
        return EmbeddingBatch(vectors, int(body["usage"]["total_tokens"]))
