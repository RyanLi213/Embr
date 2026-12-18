"""Makes the retrieval benchmark's fixture from the local library, run by hand:

    uv run python -m bench.make_fixtures

It saves the library's pieces (made with the current embedding model) and the
questions with their embeddings, so CI can score search for free. Run it
again whenever the questions, the pages or the embedding model change. It uses
Voyage once, for the questions only (a few cents' worth at most, free for now).
"""

import asyncio
import gzip
import json
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

from sqlalchemy import select

from bench.retrieval import FIXTURE_PATH, Answer
from embr_api.core.config import Settings, get_settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.library.load_guides import build_embedder
from embr_api.models.library import EMBEDDING_DIMENSIONS, LibraryChunk, LibraryDocument

QUESTIONS_PATH = Path(__file__).resolve().parent / "data" / "retrieval_questions.jsonl"


def bad_labels(
    questions: Sequence[Mapping[str, Any]], library: Collection[Answer]
) -> list[tuple[str, Answer]]:
    """Every (question id, label) whose (page address, heading) isn't in the library."""
    return [
        (question["id"], (url, heading))
        for question in questions
        for url, heading in question["answers"]
        if (url, heading) not in library
    ]


def main() -> int:
    """Writes the fixture. Returns 1 (writing nothing) if a label or the key is wrong."""
    settings = get_settings()
    if settings.voyage_api_key is None:
        print("EMBR_VOYAGE_API_KEY isn't set. Add it to apps/api/.env first.")
        return 2
    return asyncio.run(_make(settings))


async def _make(settings: Settings) -> int:
    questions = [
        json.loads(line) for line in QUESTIONS_PATH.read_text(encoding="utf-8").splitlines() if line
    ]
    chunks = await _library_chunks(settings)
    library = {(chunk["url"], chunk["heading"]) for chunk in chunks}

    bad = bad_labels(questions, library)
    if bad:
        for question_id, (url, heading) in bad:
            print(f"{question_id}: no section {heading!r} on {url}")
        return 1

    batch = await build_embedder(settings).embed_queries(
        [question["question"] for question in questions]
    )
    fixture = {
        "model": settings.embedding_model,
        "dimensions": EMBEDDING_DIMENSIONS,
        "chunks": chunks,
        "questions": [
            {**question, "embedding": _rounded(vector)}
            for question, vector in zip(questions, batch.vectors, strict=True)
        ],
    }
    FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
    # mtime=0 keeps the file identical when nothing changed, so Git sees no difference
    FIXTURE_PATH.write_bytes(gzip.compress(json.dumps(fixture).encode(), mtime=0))
    print(f"wrote {FIXTURE_PATH.relative_to(Path.cwd())}")
    print(f"{len(chunks)} pieces, {len(questions)} questions, Voyage tokens used: {batch.tokens}")
    return 0


async def _library_chunks(settings: Settings) -> list[dict[str, Any]]:
    """The local library's pieces made with the current model, in page order."""
    engine = create_engine(settings.database_url)
    try:
        async with create_session_factory(engine)() as session:
            rows = await session.execute(
                select(
                    LibraryDocument.url,
                    LibraryDocument.title,
                    LibraryDocument.source,
                    LibraryChunk.heading,
                    LibraryChunk.position,
                    LibraryChunk.text,
                    LibraryChunk.embedding,
                )
                .join(LibraryDocument, LibraryDocument.id == LibraryChunk.document_id)
                .where(LibraryChunk.embedding_model == settings.embedding_model)
                .order_by(LibraryDocument.url, LibraryChunk.position)
            )
            return [
                {
                    "url": row.url,
                    "title": row.title,
                    "source": row.source,
                    "heading": row.heading,
                    "position": row.position,
                    "text": row.text,
                    "embedding": _rounded(row.embedding),
                }
                for row in rows
            ]
    finally:
        await engine.dispose()


def _rounded(vector: Sequence[float]) -> list[float]:
    """Six decimals: plenty for search, and the file stays small."""
    return [round(float(value), 6) for value in vector]


if __name__ == "__main__":
    raise SystemExit(main())
