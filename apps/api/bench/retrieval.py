"""The retrieval benchmark: how often search finds the page section that answers a question.

Every question in `data/retrieval_questions.jsonl` lists the section(s) that answer
it. Two scores:

- **Recall at 5:** the share of questions with a right answer in the top 5 results
  (Ask Embr's answer is written from the top 5).
- **MRR at 10:** mean reciprocal rank. A right answer first scores 1, second 1/2,
  third 1/3, and so on; none in the top 10 scores 0. It rewards putting it near the top.

The fixture file saves the library's pieces and the questions with their embeddings,
so CI can score search on a throwaway database with no API calls and no cost.

Run by hand against the local library (no API calls):

    uv run python -m bench.retrieval
"""

import asyncio
import gzip
import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.core.config import get_settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.models.library import LibraryChunk, LibraryDocument
from embr_api.repositories.library import search_chunks

# (page address, section heading)
Answer = tuple[str, str]

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "library" / ("retrieval.json.gz")
)

# CI fails if search gets worse than this: each is the first measured score minus 0.03,
# rounded down. Measured 2026-12-17 with voyage-4 on the first 159 questions: recall at 5
# 0.987, MRR at 10 0.935.
RECALL_AT_5_FLOOR = 0.95
MRR_AT_10_FLOOR = 0.90


def recall_at_k(ranked: Sequence[Answer], answers: Collection[Answer], k: int) -> float:
    """1.0 if any of the first `k` results is a right answer, else 0.0."""
    return 1.0 if any(result in answers for result in ranked[:k]) else 0.0


def reciprocal_rank(
    ranked: Sequence[Answer], answers: Collection[Answer], cutoff: int = 10
) -> float:
    """1/rank of the first right answer within `cutoff` results, else 0.0. Every result
    counts as a place, including two pieces from the same section."""
    for rank, result in enumerate(ranked[:cutoff], start=1):
        if result in answers:
            return 1 / rank
    return 0.0


@dataclass(frozen=True)
class FixtureChunk:
    url: str
    title: str
    source: str
    heading: str
    position: int
    text: str
    embedding: list[float]


@dataclass(frozen=True)
class FixtureQuestion:
    id: str
    question: str
    answers: tuple[Answer, ...]
    embedding: list[float]


@dataclass(frozen=True)
class RetrievalFixture:
    model: str
    dimensions: int
    chunks: tuple[FixtureChunk, ...]
    questions: tuple[FixtureQuestion, ...]


@dataclass(frozen=True)
class RetrievalScores:
    recall_at_5: float
    mrr_at_10: float
    questions: int
    # Ids of the questions with no right answer in the top 5
    misses: tuple[str, ...]


def load_fixture(path: Path) -> RetrievalFixture:
    data = json.loads(gzip.decompress(path.read_bytes()))
    return RetrievalFixture(
        model=data["model"],
        dimensions=data["dimensions"],
        chunks=tuple(FixtureChunk(**chunk) for chunk in data["chunks"]),
        questions=tuple(
            FixtureQuestion(
                id=question["id"],
                question=question["question"],
                answers=tuple((url, heading) for url, heading in question["answers"]),
                embedding=question["embedding"],
            )
            for question in data["questions"]
        ),
    )


async def load_fixture_into_db(session: AsyncSession, fixture: RetrievalFixture) -> None:
    """Replaces every guide page in the database with the fixture's pages and pieces."""
    await session.execute(delete(LibraryDocument).where(LibraryDocument.kind == "guide"))
    documents: dict[str, LibraryDocument] = {}
    for chunk in fixture.chunks:
        if chunk.url not in documents:
            documents[chunk.url] = LibraryDocument(
                url=chunk.url,
                kind="guide",
                source=chunk.source,
                title=chunk.title,
                content_hash="fixture",
            )
            session.add(documents[chunk.url])
    await session.flush()
    session.add_all(
        LibraryChunk(
            document_id=documents[chunk.url].id,
            position=chunk.position,
            heading=chunk.heading,
            text=chunk.text,
            embedding=chunk.embedding,
            embedding_model=fixture.model,
        )
        for chunk in fixture.chunks
    )
    await session.commit()


async def ranked_answers(
    session: AsyncSession, fixture: RetrievalFixture, question: FixtureQuestion, limit: int = 10
) -> list[Answer]:
    """Search's top results for the question, as (page address, heading) pairs."""
    hits = await search_chunks(
        session, embedding=question.embedding, model=fixture.model, limit=limit
    )
    return [(hit.url, hit.heading) for hit in hits]


async def score_retrieval(session: AsyncSession, fixture: RetrievalFixture) -> RetrievalScores:
    """Searches with every question's saved embedding and scores the results."""
    recalls: list[float] = []
    reciprocal_ranks: list[float] = []
    misses: list[str] = []
    for question in fixture.questions:
        ranked = await ranked_answers(session, fixture, question)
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


def main() -> int:
    """Scores the local library. Returns 1 if a score is below its floor, else 0."""
    settings = get_settings()
    fixture = load_fixture(FIXTURE_PATH)
    if settings.embedding_model != fixture.model:
        print(f"The fixture was made with {fixture.model}, not {settings.embedding_model}.")
        return 1
    scores = asyncio.run(_score_local(settings.database_url, fixture))
    print(f"Questions: {scores.questions}")
    print(f"Recall at 5: {scores.recall_at_5:.3f} (floor {RECALL_AT_5_FLOOR})")
    print(f"MRR at 10: {scores.mrr_at_10:.3f} (floor {MRR_AT_10_FLOOR})")
    below = scores.recall_at_5 < RECALL_AT_5_FLOOR or scores.mrr_at_10 < MRR_AT_10_FLOOR
    return 1 if below else 0


async def _score_local(database_url: str, fixture: RetrievalFixture) -> RetrievalScores:
    engine = create_engine(database_url)
    try:
        async with create_session_factory(engine)() as session:
            scores = await score_retrieval(session, fixture)
            questions = {question.id: question for question in fixture.questions}
            if scores.misses:
                print(f"\nMissed ({len(scores.misses)}): the question, then search's top 3")
            for question_id in scores.misses:
                question = questions[question_id]
                top = await ranked_answers(session, fixture, question, limit=3)
                print(f"\n{question_id}: {question.question}")
                for url, heading in top:
                    print(f"   {heading}  ({url})")
            print()
            return scores
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
