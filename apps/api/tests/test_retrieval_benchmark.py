"""The retrieval benchmark, run in CI: search must keep finding the right page sections.

Uses the saved fixture (the library's pieces and the test questions, with their
embeddings), so it needs no API key and costs nothing. If a change to search makes
it worse than the floors in `bench/retrieval.py`, this fails.
"""

import asyncio

from bench.retrieval import (
    FIXTURE_PATH,
    MRR_AT_10_FLOOR,
    RECALL_AT_5_FLOOR,
    RetrievalScores,
    load_fixture,
    load_fixture_into_db,
    score_retrieval,
)
from embr_api.core.config import Settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.models.library import EMBEDDING_DIMENSIONS


def test_fixture_matches_the_library_settings() -> None:
    fixture = load_fixture(FIXTURE_PATH)

    assert fixture.model == Settings(_env_file=None).embedding_model
    assert fixture.dimensions == EMBEDDING_DIMENSIONS
    assert len(fixture.questions) >= 120


def test_search_still_finds_the_right_pages(database_url: str) -> None:
    fixture = load_fixture(FIXTURE_PATH)

    async def run() -> RetrievalScores:
        engine = create_engine(database_url)
        try:
            async with create_session_factory(engine)() as session:
                await load_fixture_into_db(session, fixture)
                return await score_retrieval(session, fixture)
        finally:
            await engine.dispose()

    scores = asyncio.run(run())

    assert scores.questions == len(fixture.questions)
    assert scores.recall_at_5 >= RECALL_AT_5_FLOOR
    assert scores.mrr_at_10 >= MRR_AT_10_FLOOR
