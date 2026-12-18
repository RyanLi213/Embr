"""The embedding comparison: would search find the right page sections as well with a
cheaper or local embedding model? Scores each model on the retrieval test questions
with the same recall at 5 and MRR at 10 as `retrieval.py`.

- **voyage-4:** what Embr uses, from the fixture's saved numbers (no calls).
- **voyage-4-lite:** Voyage's cheaper model (uses Voyage's free tokens).
- **bge-small:** `BAAI/bge-small-en-v1.5`, a small free model that runs on this
  computer through fastembed. Needs the `bench` dependency group.

Ranking is done here in plain Python, not in the database, since each model's numbers
have a different length.

    uv run --group bench python -m bench.embeddings
"""

import asyncio
import datetime as dt
import json
import math
from collections.abc import Awaitable, Callable, Sequence

from bench.retrieval import (
    FIXTURE_PATH,
    Answer,
    RetrievalFixture,
    RetrievalScores,
    load_fixture,
    recall_at_k,
    reciprocal_rank,
)
from bench.runs import numbered_path
from embr_api.core.config import get_settings
from embr_api.library.chunking import ChunkDraft, embedding_text
from embr_api.library.embeddings import EmbeddingBatch, EmbeddingError, VoyageEmbedder

BGE_MODEL = "BAAI/bge-small-en-v1.5"
# Voyage's free tier allows 3 requests a minute; one refusal waits this long and retries
VOYAGE_WAIT_SECONDS = 61

Vectors = list[list[float]]


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    lengths = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / lengths if lengths else 0.0


def rank(
    query: Sequence[float],
    pieces: Sequence[Sequence[float]],
    labels: Sequence[Answer],
    limit: int = 10,
) -> list[Answer]:
    """The labels of the `limit` pieces closest to the query (by angle, so a vector's
    length doesn't matter), closest first."""
    order = sorted(range(len(pieces)), key=lambda index: -_cosine(query, pieces[index]))
    return [labels[index] for index in order[:limit]]


def score_vectors(
    question_vectors: Sequence[Sequence[float]],
    piece_vectors: Sequence[Sequence[float]],
    fixture: RetrievalFixture,
) -> RetrievalScores:
    """One model's scores: question i's vector against every piece's vector."""
    labels = [(chunk.url, chunk.heading) for chunk in fixture.chunks]
    recalls: list[float] = []
    reciprocal_ranks: list[float] = []
    misses: list[str] = []
    for question, vector in zip(fixture.questions, question_vectors, strict=True):
        ranked = rank(vector, piece_vectors, labels)
        answers = set(question.answers)
        recall = recall_at_k(ranked, answers, k=5)
        recalls.append(recall)
        reciprocal_ranks.append(reciprocal_rank(ranked, answers, cutoff=10))
        if recall == 0.0:
            misses.append(question.id)
    count = len(fixture.questions)
    return RetrievalScores(
        recall_at_5=sum(recalls) / count,
        mrr_at_10=sum(reciprocal_ranks) / count,
        questions=count,
        misses=tuple(misses),
    )


def _piece_texts(fixture: RetrievalFixture) -> list[str]:
    """The same text the library loader embeds for each piece."""
    return [
        embedding_text(chunk.title, ChunkDraft(chunk.position, chunk.heading, chunk.text))
        for chunk in fixture.chunks
    ]


async def _with_one_retry(call: Callable[[], Awaitable[EmbeddingBatch]]) -> EmbeddingBatch:
    try:
        return await call()
    except EmbeddingError:
        print("  Voyage refused (its free tier allows 3 requests a minute). Waiting a minute.")
        await asyncio.sleep(VOYAGE_WAIT_SECONDS)
        return await call()


async def _voyage_lite(api_key: str, fixture: RetrievalFixture) -> tuple[Vectors, Vectors]:
    embedder = VoyageEmbedder(api_key, "voyage-4-lite")
    questions = [question.question for question in fixture.questions]
    pieces = await _with_one_retry(lambda: embedder.embed_documents(_piece_texts(fixture)))
    asked = await _with_one_retry(lambda: embedder.embed_queries(questions))
    return asked.vectors, pieces.vectors


def _bge(fixture: RetrievalFixture) -> tuple[Vectors, Vectors] | None:
    """bge-small's numbers, or None when fastembed isn't installed."""
    try:
        from fastembed import TextEmbedding  # in the bench group only
    except ImportError:
        return None
    model = TextEmbedding(BGE_MODEL)
    pieces: Vectors = [list(map(float, v)) for v in model.passage_embed(_piece_texts(fixture))]
    questions = [question.question for question in fixture.questions]
    asked: Vectors = [list(map(float, v)) for v in model.query_embed(questions)]
    return asked, pieces


def main() -> int:
    settings = get_settings()
    fixture = load_fixture(FIXTURE_PATH)
    scores: dict[str, RetrievalScores] = {
        "voyage-4": score_vectors(
            [question.embedding for question in fixture.questions],
            [chunk.embedding for chunk in fixture.chunks],
            fixture,
        )
    }

    if settings.voyage_api_key:
        print("Embedding with voyage-4-lite ...")
        asked, pieces = asyncio.run(
            _voyage_lite(settings.voyage_api_key.get_secret_value(), fixture)
        )
        scores["voyage-4-lite"] = score_vectors(asked, pieces, fixture)
    else:
        print("voyage-4-lite: skipped. EMBR_VOYAGE_API_KEY isn't set in .env.")

    print("Embedding with bge-small on this computer ...")
    bge = _bge(fixture)
    if bge is None:
        print("bge-small: skipped. Install it first: uv sync --group bench")
    else:
        scores["bge-small"] = score_vectors(*bge, fixture)

    print(f"\n{'Model':<15}{'Recall at 5':>13}{'MRR at 10':>11}{'Misses':>8}")
    for model, score in scores.items():
        print(
            f"{model:<15}{score.recall_at_5:>13.3f}{score.mrr_at_10:>11.3f}{len(score.misses):>8}"
        )

    today = dt.date.today()
    path = numbered_path(f"embeddings-{today.isoformat()}")
    path.parent.mkdir(parents=True, exist_ok=True)
    results = {
        "kind": "embeddings",
        "date": today.isoformat(),
        "questions": len(fixture.questions),
        "pieces": len(fixture.chunks),
        "models": {
            model: {
                "recall_at_5": score.recall_at_5,
                "mrr_at_10": score.mrr_at_10,
                "misses": list(score.misses),
            }
            for model, score in scores.items()
        },
    }
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
