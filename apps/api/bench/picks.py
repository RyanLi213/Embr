"""The picks score: does the "New for you" query pick items that fit each person?

`data/picks.jsonl` holds about 8 sample people (their "about you" answers) and, for
each, the labelled items Ryan says fit them. Ryan's labelled items (kept ones only,
with his tags) are added to the database inside a transaction that's always rolled
back, the real `news_for_you` query runs for each person, and the score is the share
of picks that fit, plus anyone given a pick when nothing fits. Free, so CI runs it
(`tests/test_picks_benchmark.py`) against the floor below.
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from bench.news_labels import DATA, NewsLabel
from embr_api.models.library import LibraryDocument
from embr_api.repositories.news import news_for_you
from embr_api.schemas.about_you import AboutYouAnswers

PICKS_PATH = DATA / "picks.jsonl"
# Set from the first run's share, minus 0.05, once Ryan's labels are in
PICK_SHARE_FLOOR: float | None = None


class PicksProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    about_you: AboutYouAnswers
    # Addresses of the labelled items that fit this person
    fits: list[str]


@dataclass(frozen=True)
class PicksScore:
    picks_fit: int
    picks_total: int
    given_picks_when_none_fit: list[str] = field(default_factory=list)

    @property
    def share(self) -> float:
        """Share of picks that fit; 1.0 when nothing was picked."""
        return self.picks_fit / self.picks_total if self.picks_total else 1.0


def load_profiles(path: Path = PICKS_PATH) -> list[PicksProfile]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [PicksProfile.model_validate_json(line) for line in lines if line.strip()]


async def run_picks(
    session: AsyncSession,
    labels: Sequence[NewsLabel],
    profiles: Sequence[PicksProfile],
    today: dt.date,
) -> PicksScore:
    """Adds the kept labelled items (found today) and scores each person's picks.
    Never commits: the caller rolls back, so nothing stays in the database."""
    session.add_all(
        LibraryDocument(
            url=label.url,
            kind="news",
            source="Benchmark",
            title=label.url,
            content_hash="",
            summary="A labelled item.",
            news_kind="news",
            kept=True,
            reason="Labelled by hand.",
            published_on=today,
            conditions=list(label.conditions),
            joints=list(label.joints),
            topics=list(label.topics),
        )
        for label in labels
        if label.keep
    )
    await session.flush()

    fit = total = 0
    wrongly_given: list[str] = []
    for profile in profiles:
        picks = await news_for_you(session, profile.about_you, today)
        fit += sum(1 for pick in picks if pick.url in profile.fits)
        total += len(picks)
        if not profile.fits and picks:
            wrongly_given.append(profile.id)
    return PicksScore(fit, total, wrongly_given)
