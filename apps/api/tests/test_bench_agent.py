"""Step 3's comparison: the agent against the fixed job on the same days. What each
picked, what both picked, how many picks Ryan's labels say are good or wrongly kept,
and what each cost and how long it took. Made-up runs, so nothing is paid for."""

import asyncio
import datetime as dt
from typing import Any

import pytest

from bench.agent_vs_fixed import (
    ApproachScore,
    RunPicks,
    compare,
    runs_from_database,
    table,
    totals,
)
from bench.news_labels import _items_from_database
from embr_api.chat.fakes import FAKE_AGENT_FIND
from tests.conftest import run_sql

DAY = dt.date(2026, 12, 19)
NEXT = dt.date(2026, 12, 20)
LABELS = {"https://a.org/a": True, "https://a.org/b": True, "https://a.org/c": False}


def _picks(
    kind: str, *urls: str, day: dt.date = DAY, cost: float = 0.2, seconds: float = 60.0
) -> RunPicks:
    return RunPicks(day, kind, frozenset(urls), cost, seconds)  # type: ignore[arg-type]


def test_each_approach_is_scored_against_the_labels() -> None:
    runs = [
        _picks("fixed", "https://a.org/a", "https://a.org/b", "https://a.org/c"),
        _picks("agent", "https://a.org/b", "https://a.org/c", "https://a.org/d", cost=0.25),
    ]

    [day] = compare(runs, LABELS)

    assert day.day == DAY
    assert day.both == 2
    assert day.fixed == ApproachScore(
        found=3, good=2, wrongly_kept=1, unlabelled=0, cost_dollars=0.2, seconds=60.0
    )
    # An item with no label is counted as unlabelled, never as good or bad
    assert day.agent == ApproachScore(
        found=3, good=1, wrongly_kept=1, unlabelled=1, cost_dollars=0.25, seconds=60.0
    )


def test_only_days_both_ran_are_compared() -> None:
    runs = [
        _picks("fixed", "https://a.org/a"),
        _picks("agent", "https://a.org/a"),
        _picks("fixed", "https://a.org/b", day=NEXT),
    ]

    assert [day.day for day in compare(runs, LABELS)] == [DAY]


def test_the_latest_run_of_each_kind_counts_on_a_day() -> None:
    runs = [
        _picks("fixed", "https://a.org/a"),
        _picks("fixed", "https://a.org/a", "https://a.org/b"),
        _picks("agent", "https://a.org/b"),
    ]

    [day] = compare(runs, LABELS)

    assert day.fixed.found == 2


def test_totals_add_up_every_day() -> None:
    runs = [
        _picks("fixed", "https://a.org/a", cost=0.2, seconds=60),
        _picks("agent", "https://a.org/a", "https://a.org/c", cost=0.25, seconds=90),
        _picks("fixed", "https://a.org/b", day=NEXT, cost=0.3, seconds=30),
        _picks("agent", "https://a.org/d", day=NEXT, cost=0.1, seconds=40),
    ]

    result = totals(compare(runs, LABELS))

    assert result["days"] == 2
    assert result["both"] == 1
    assert result["fixed"] == {
        "found": 2,
        "good": 2,
        "wrongly_kept": 0,
        "unlabelled": 0,
        "cost_dollars": pytest.approx(0.5),
        "seconds": 90.0,
    }
    assert result["agent"]["found"] == 3
    assert result["agent"]["wrongly_kept"] == 1
    assert result["agent"]["unlabelled"] == 1


def test_the_table_has_a_row_per_day_and_the_totals() -> None:
    runs = [_picks("fixed", "https://a.org/a"), _picks("agent", "https://a.org/a")]

    lines = table(compare(runs, LABELS)).splitlines()

    assert "Both" in lines[0]
    assert lines[2].startswith("2026-12-19")
    assert lines[-1].startswith("Total")


@pytest.fixture
def two_runs(database_url: str) -> None:
    """A fixed and an agent run on 2026-12-19, with what each read and picked."""
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))
    asyncio.run(run_sql(database_url, "DELETE FROM collection_runs"))
    for kind, minutes, cost in (("fixed", 2, 0.21), ("agent", 3, 0.27)):
        asyncio.run(
            run_sql(
                database_url,
                "INSERT INTO collection_runs (kind, started_at, finished_at, cost_dollars)"
                " VALUES (:kind, '2026-12-19 11:00+00',"
                " '2026-12-19 11:00+00'::timestamptz + make_interval(mins => :minutes), :cost)",
                {"kind": kind, "minutes": minutes, "cost": cost},
            )
        )
    for url, kept, summary in (
        ("https://a.org/kept", True, "Kept."),
        ("https://a.org/dropped", False, "Dropped."),
        ("https://a.org/no-download", False, ""),
    ):
        asyncio.run(
            run_sql(
                database_url,
                "INSERT INTO library_documents (url, kind, source, title, content_hash,"
                " summary, news_kind, kept, reason, run_id)"
                " SELECT :url, 'news', 'A site', 'An item', 'h', :summary, 'news', :kept,"
                " 'Why.', id FROM collection_runs WHERE kind = 'fixed'",
                {"url": url, "kept": kept, "summary": summary},
            )
        )
    for url in ("https://a.org/kept", "https://a.org/agent-only", FAKE_AGENT_FIND):
        asyncio.run(
            run_sql(
                database_url,
                "INSERT INTO agent_news_items (run_id, url, title, site, summary, news_kind)"
                " SELECT id, :url, 'An agent find', 'A site', 'Summary.', 'news'"
                " FROM collection_runs WHERE kind = 'agent'",
                {"url": url},
            )
        )


def test_runs_come_from_the_database_with_their_picks(database_url: str, two_runs: None) -> None:
    runs = asyncio.run(runs_from_database(database_url))

    by_kind: dict[str, Any] = {run.kind: run for run in runs}
    assert by_kind["fixed"] == RunPicks(DAY, "fixed", frozenset({"https://a.org/kept"}), 0.21, 120)
    assert by_kind["agent"].urls == frozenset(
        {"https://a.org/kept", "https://a.org/agent-only", FAKE_AGENT_FIND}
    )
    assert (by_kind["agent"].cost_dollars, by_kind["agent"].seconds) == (0.27, 180)


def test_labelling_lists_the_agent_s_finds_too(database_url: str, two_runs: None) -> None:
    items = asyncio.run(_items_from_database(database_url))

    urls = [item.url for item in items]
    # The fixed job's read items first, then the agent's own finds; fake mode's find never
    assert urls == ["https://a.org/kept", "https://a.org/dropped", "https://a.org/agent-only"]
    agent_only = items[-1]
    assert (agent_only.kept, agent_only.reason) == (True, "Saved by the agent.")
