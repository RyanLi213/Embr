"""The picks benchmark, run in CI: the "New for you" query must keep picking items that
fit each sample person. Free: no Claude, only the real query on a throwaway database
holding Ryan's labelled items."""

import asyncio
import datetime as dt

import pytest

from bench.news_labels import NewsLabel, load_labels
from bench.picks import PICK_SHARE_FLOOR, PicksProfile, PicksScore, load_profiles, run_picks
from embr_api.core.database import create_engine, create_session_factory
from tests.conftest import run_sql

TODAY = dt.date(2026, 12, 18)


def _score(database_url: str, labels: list[NewsLabel], profiles: list[PicksProfile]) -> PicksScore:
    async def run() -> PicksScore:
        engine = create_engine(database_url)
        try:
            async with create_session_factory(engine)() as session:
                score = await run_picks(session, labels, profiles, TODAY)
                await session.rollback()
                return score
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _label(url: str, keep: bool = True, **tags: list[str]) -> NewsLabel:
    return NewsLabel.model_validate(
        {"url": url, "keep": keep, "conditions": [], "joints": [], "topics": []} | tags
    )


def _profile(profile_id: str, fits: list[str], **answers: object) -> PicksProfile:
    about_you = {"condition": "other", "joints": [], "topics": []} | answers
    return PicksProfile.model_validate({"id": profile_id, "about_you": about_you, "fits": fits})


def test_the_score_counts_picks_that_fit(database_url: str) -> None:
    labels = [
        _label("https://a.org/knees", joints=["knees"]),
        _label("https://a.org/knees-sleep", joints=["knees"], topics=["sleep_energy"]),
        _label("https://a.org/dropped", keep=False, joints=["knees"]),
    ]
    profiles = [
        # Ryan says only the knee-and-sleep item fits this person
        _profile("p1", ["https://a.org/knees-sleep"], joints=["knees"], topics=["sleep_energy"]),
        # Nothing fits this person, and nothing should be picked
        _profile("p2", [], joints=["hips"]),
    ]

    score = _score(database_url, labels, profiles)

    # The dropped item is never picked; p1 gets 2 picks, 1 of which fits
    assert (score.picks_fit, score.picks_total) == (1, 2)
    assert score.share == 0.5
    assert score.given_picks_when_none_fit == []


def test_someone_nothing_fits_but_given_picks_is_listed(database_url: str) -> None:
    labels = [_label("https://a.org/knees", joints=["knees"])]

    score = _score(database_url, labels, [_profile("p1", [], joints=["knees"])])

    assert score.given_picks_when_none_fit == ["p1"]


def test_the_score_leaves_nothing_in_the_database(database_url: str) -> None:
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))

    _score(database_url, [_label("https://a.org/knees", joints=["knees"])], [])

    assert asyncio.run(run_sql(database_url, "SELECT count(*) FROM library_documents")) == [(0,)]


def test_the_picks_benchmark_meets_its_floor(database_url: str) -> None:
    labels, profiles = load_labels(), load_profiles()
    if not labels or not profiles:
        pytest.skip("No labelled news items yet: they come from step 2's first real runs")

    score = _score(database_url, labels, profiles)

    print(f"Picks that fit: {score.picks_fit} of {score.picks_total} ({score.share:.2f})")
    assert score.given_picks_when_none_fit == []
    assert PICK_SHARE_FLOOR is not None, "set PICK_SHARE_FLOOR from the first run, minus 0.05"
    assert score.share >= PICK_SHARE_FLOOR
