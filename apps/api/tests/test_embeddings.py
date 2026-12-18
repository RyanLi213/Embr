"""Turning text into numbers (embeddings) with Voyage, tested against a pretend Voyage server."""

import asyncio
import json
import math
from typing import Any

import httpx
import pytest

from embr_api.core.config import Settings
from embr_api.library.embeddings import BATCH_SIZE, EmbeddingError, VoyageEmbedder
from tests.fakes import FakeEmbedder


class _FakeVoyage:
    """Answers like Voyage's embeddings endpoint and records every request.

    Each text gets a vector whose first number is the text's last word ("text 7" → 7.0),
    so tests can check the vectors come back in the right order.
    """

    def __init__(self, dimensions: int = 1024, status: int = 200) -> None:
        self.dimensions = dimensions
        self.status = status
        self.requests: list[httpx.Request] = []
        self.bodies: list[dict[str, Any]] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        body = json.loads(request.content)
        self.bodies.append(body)
        if self.status != 200:
            return httpx.Response(self.status, json={"detail": "Provided API key is invalid."})
        data = [
            {
                "object": "embedding",
                "index": index,
                "embedding": [float(text.split()[-1])] + [0.0] * (self.dimensions - 1),
            }
            for index, text in enumerate(body["input"])
        ]
        # Voyage may list results in any order; each carries its index
        data.reverse()
        return httpx.Response(
            200, json={"data": data, "usage": {"total_tokens": 10 * len(body["input"])}}
        )

    def embedder(self) -> VoyageEmbedder:
        client = httpx.AsyncClient(transport=httpx.MockTransport(self.handle))
        return VoyageEmbedder(api_key="not-a-real-key", model="voyage-4", client=client)


def test_documents_are_embedded_as_documents() -> None:
    voyage = _FakeVoyage()

    batch = asyncio.run(voyage.embedder().embed_documents(["text 0", "text 1"]))

    assert len(voyage.requests) == 1
    request = voyage.requests[0]
    assert request.method == "POST"
    assert str(request.url) == "https://api.voyageai.com/v1/embeddings"
    assert request.headers["Authorization"] == "Bearer not-a-real-key"
    assert voyage.bodies[0] == {
        "input": ["text 0", "text 1"],
        "model": "voyage-4",
        "input_type": "document",
        "output_dimension": 1024,
        "truncation": True,
    }
    assert [vector[0] for vector in batch.vectors] == [0.0, 1.0]
    assert batch.tokens == 20


def test_query_is_embedded_as_a_query() -> None:
    voyage = _FakeVoyage()

    batch = asyncio.run(voyage.embedder().embed_query("question 0"))

    assert voyage.bodies[0]["input_type"] == "query"
    assert voyage.bodies[0]["input"] == ["question 0"]
    assert len(batch.vectors) == 1


def test_many_questions_are_embedded_as_queries_in_batches() -> None:
    voyage = _FakeVoyage()
    questions = [f"question {index}" for index in range(130)]

    batch = asyncio.run(voyage.embedder().embed_queries(questions))

    assert [len(body["input"]) for body in voyage.bodies] == [128, 2]
    assert {body["input_type"] for body in voyage.bodies} == {"query"}
    assert [vector[0] for vector in batch.vectors] == [float(index) for index in range(130)]


def test_fake_embedder_records_batched_queries() -> None:
    fake = FakeEmbedder()

    batch = asyncio.run(fake.embed_queries(["stiff hands", "sore knees"]))

    assert len(batch.vectors) == 2
    assert fake.calls == [("query", ["stiff hands", "sore knees"])]


def test_long_lists_go_in_batches_of_128() -> None:
    voyage = _FakeVoyage()
    texts = [f"text {index}" for index in range(300)]

    batch = asyncio.run(voyage.embedder().embed_documents(texts))

    assert BATCH_SIZE == 128
    assert [len(body["input"]) for body in voyage.bodies] == [128, 128, 44]
    assert [vector[0] for vector in batch.vectors] == [float(index) for index in range(300)]
    assert batch.tokens == 3000


def test_no_texts_make_no_call() -> None:
    voyage = _FakeVoyage()

    batch = asyncio.run(voyage.embedder().embed_documents([]))

    assert voyage.requests == []
    assert batch.vectors == []


def test_wrong_vector_length_is_refused() -> None:
    voyage = _FakeVoyage(dimensions=3)

    with pytest.raises(EmbeddingError, match="1024"):
        asyncio.run(voyage.embedder().embed_documents(["text 0"]))


def test_a_refused_request_says_what_happened_without_the_key() -> None:
    voyage = _FakeVoyage(status=401)

    with pytest.raises(EmbeddingError, match="401") as error:
        asyncio.run(voyage.embedder().embed_documents(["text 0"]))

    assert "not-a-real-key" not in str(error.value)


def test_no_connection_is_an_embedding_error() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no internet", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(fail))
    embedder = VoyageEmbedder(api_key="not-a-real-key", model="voyage-4", client=client)

    with pytest.raises(EmbeddingError, match="couldn't reach Voyage"):
        asyncio.run(embedder.embed_query("question 0"))


def test_it_makes_its_own_client_when_given_none() -> None:
    embedder = VoyageEmbedder(api_key="not-a-real-key", model="voyage-4")

    assert embedder.model == "voyage-4"
    assert isinstance(embedder.client, httpx.AsyncClient)


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True)) / (
        math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    )


def test_fake_embedder_is_deterministic_and_puts_similar_texts_close() -> None:
    fake = FakeEmbedder()

    async def vectors() -> list[list[float]]:
        first = await fake.embed_documents(["stiff hands in the morning"])
        again = await fake.embed_documents(["stiff hands in the morning"])
        others = await fake.embed_documents(
            ["morning stiffness in the hands", "knee replacement surgery"]
        )
        return [first.vectors[0], again.vectors[0], *others.vectors]

    stiff, stiff_again, similar, different = asyncio.run(vectors())

    assert stiff == stiff_again
    assert len(stiff) == 1024
    assert _cosine(stiff, similar) > _cosine(stiff, different)
    assert fake.calls[0] == ("document", ["stiff hands in the morning"])


def test_settings_read_the_voyage_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EMBR_VOYAGE_API_KEY", "pa-test-secret")

    settings = Settings(_env_file=None)

    assert settings.voyage_api_key is not None
    assert settings.voyage_api_key.get_secret_value() == "pa-test-secret"
    assert "pa-test-secret" not in repr(settings)
    assert settings.embedding_model == "voyage-4"


def test_settings_have_no_voyage_key_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EMBR_VOYAGE_API_KEY", raising=False)

    assert Settings(_env_file=None).voyage_api_key is None
