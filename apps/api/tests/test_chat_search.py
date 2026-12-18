"""When Ask Embr says a question isn't in its guides, and which pages fit a person."""

import asyncio
import uuid

import pytest

from bench.retrieval import FIXTURE_PATH, RetrievalFixture, load_fixture, load_fixture_into_db
from embr_api.chat.search import NOT_IN_GUIDES_DISTANCE, close_enough, preferred_conditions
from embr_api.core.database import create_engine, create_session_factory
from embr_api.repositories.library import ChunkHit, search_chunks
from embr_api.schemas.about_you import Condition


def _hit(distance: float) -> ChunkHit:
    return ChunkHit(
        chunk_id=uuid.uuid4(),
        url="https://example.org",
        title="Arthritis",
        source="NIAMS",
        heading="Overview",
        text="Some text.",
        distance=distance,
    )


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ("ra", ("ra",)),
        ("oa", ("oa",)),
        ("both", ("ra", "oa")),
        ("other", ()),
        ("not_sure", ()),
        (None, ()),
    ],
)
def test_preferred_conditions(condition: Condition | None, expected: tuple[str, ...]) -> None:
    assert preferred_conditions(condition) == expected


def test_nothing_found_is_not_close_enough() -> None:
    assert close_enough([]) is False


def test_close_enough_looks_at_the_closest_hit() -> None:
    assert close_enough([_hit(NOT_IN_GUIDES_DISTANCE), _hit(0.9)]) is True
    assert close_enough([_hit(NOT_IN_GUIDES_DISTANCE + 0.01)]) is False


def test_the_cutoff_keeps_all_but_one_of_the_159_questions(database_url: str) -> None:
    """With the library's real embeddings (saved in the fixture, no API calls), nearly every
    question the guides answer must find a piece within the cut-off."""
    fixture = load_fixture(FIXTURE_PATH)

    async def best_distances(fixture: RetrievalFixture) -> list[float]:
        engine = create_engine(database_url)
        try:
            async with create_session_factory(engine)() as session:
                await load_fixture_into_db(session, fixture)
                return [
                    (
                        await search_chunks(
                            session, embedding=question.embedding, model=fixture.model, limit=1
                        )
                    )[0].distance
                    for question in fixture.questions
                ]
        finally:
            await engine.dispose()

    distances = asyncio.run(best_distances(fixture))

    assert len(distances) == len(fixture.questions) >= 150
    assert sum(distance > NOT_IN_GUIDES_DISTANCE for distance in distances) <= 1
