"""Step 3's comparison: the agent against the fixed job, on each day both ran.

For each day (from the local database): what each picked (the fixed job's kept
items, the agent's saved ones), what both picked, how many picks Ryan's labels
(`bench.news_labels`) call good or wrongly kept, and what each cost and how long it
took. A pick with no label yet counts as unlabelled, never as good or bad. When a
day has several runs of a kind, the latest counts.

    uv run python -m bench.agent_vs_fixed

Prints a table and saves the numbers to `results/agent-vs-fixed-<date>.json`. It
reads the database only, so it costs nothing.
"""

import asyncio
import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, fields
from typing import Any, Literal

from sqlalchemy import make_url, select

from bench.news_labels import LOCAL_HOSTS, load_labels
from bench.runs import git_commit, numbered_path, write_results
from embr_api.core.config import get_settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.models.agent_news import AgentNewsItem
from embr_api.models.collection_runs import CollectionRun
from embr_api.models.library import LibraryDocument

Kind = Literal["fixed", "agent"]


@dataclass(frozen=True)
class RunPicks:
    """One finished run: the day it ran (UTC), and the addresses it picked."""

    day: dt.date
    kind: Kind
    urls: frozenset[str]
    cost_dollars: float
    seconds: float


@dataclass(frozen=True)
class ApproachScore:
    found: int
    # Picks Ryan labelled "keep", and picks he labelled "drop"
    good: int
    wrongly_kept: int
    unlabelled: int
    cost_dollars: float
    seconds: float


@dataclass(frozen=True)
class DayComparison:
    day: dt.date
    fixed: ApproachScore
    agent: ApproachScore
    # Picked by both
    both: int


def score(run: RunPicks, labels: Mapping[str, bool]) -> ApproachScore:
    good = sum(1 for url in run.urls if labels.get(url) is True)
    wrong = sum(1 for url in run.urls if labels.get(url) is False)
    return ApproachScore(
        found=len(run.urls),
        good=good,
        wrongly_kept=wrong,
        unlabelled=len(run.urls) - good - wrong,
        cost_dollars=run.cost_dollars,
        seconds=run.seconds,
    )


def compare(runs: Sequence[RunPicks], labels: Mapping[str, bool]) -> list[DayComparison]:
    """One comparison per day that has both kinds of run, oldest first. `runs` come
    oldest first, so a later run of a kind on the same day replaces an earlier one."""
    latest: dict[tuple[dt.date, str], RunPicks] = {}
    for run in runs:
        latest[(run.day, run.kind)] = run
    days: list[DayComparison] = []
    for day in sorted({day for day, _ in latest}):
        fixed, agent = latest.get((day, "fixed")), latest.get((day, "agent"))
        if fixed is not None and agent is not None:
            both = len(fixed.urls & agent.urls)
            days.append(DayComparison(day, score(fixed, labels), score(agent, labels), both))
    return days


def totals(days: Sequence[DayComparison]) -> dict[str, Any]:
    def add(scores: list[ApproachScore]) -> dict[str, Any]:
        names = [item.name for item in fields(ApproachScore)]
        return {name: sum(getattr(one, name) for one in scores) for name in names}

    return {
        "days": len(days),
        "both": sum(day.both for day in days),
        "fixed": add([day.fixed for day in days]),
        "agent": add([day.agent for day in days]),
    }


_HEADER = ("Day", "Fixed", "good", "wrong", "Agent", "good", "wrong", "Both", "Fixed $", "Agent $")
_WIDTHS = (11, 6, 6, 6, 6, 6, 6, 6, 9, 9)


def _row(cells: Sequence[object]) -> str:
    first, *rest = (str(cell) for cell in cells)
    return first.ljust(_WIDTHS[0]) + "".join(
        cell.rjust(width) for cell, width in zip(rest, _WIDTHS[1:], strict=True)
    )


def _cells(label: str, fixed: ApproachScore, agent: ApproachScore, both: int) -> list[object]:
    return [
        label,
        fixed.found,
        fixed.good,
        fixed.wrongly_kept,
        agent.found,
        agent.good,
        agent.wrongly_kept,
        both,
        f"{fixed.cost_dollars:.4f}",
        f"{agent.cost_dollars:.4f}",
    ]


def table(days: Sequence[DayComparison]) -> str:
    """A row per day, then the totals. "Fixed" and "Agent" are how many each picked."""
    total = totals(days)
    lines = [_row(_HEADER), "-" * sum(_WIDTHS)]
    lines += [_row(_cells(day.day.isoformat(), day.fixed, day.agent, day.both)) for day in days]
    lines.append(
        _row(
            _cells(
                "Total",
                ApproachScore(**total["fixed"]),
                ApproachScore(**total["agent"]),
                total["both"],
            )
        )
    )
    return "\n".join(lines)


async def runs_from_database(database_url: str) -> list[RunPicks]:
    """Every finished run, oldest first, with its picks."""
    engine = create_engine(database_url)
    try:
        async with create_session_factory(engine)() as session:
            runs = (
                await session.scalars(
                    select(CollectionRun)
                    .where(CollectionRun.finished_at.is_not(None))
                    .order_by(CollectionRun.started_at)
                )
            ).all()
            picks: list[RunPicks] = []
            for run in runs:
                if run.kind == "fixed":
                    query = select(LibraryDocument.url).where(
                        LibraryDocument.run_id == run.id, LibraryDocument.kept.is_(True)
                    )
                else:
                    query = select(AgentNewsItem.url).where(AgentNewsItem.run_id == run.id)
                urls = frozenset((await session.scalars(query)).all())
                finished = run.finished_at or run.started_at
                picks.append(
                    RunPicks(
                        day=run.started_at.astimezone(dt.UTC).date(),
                        kind="fixed" if run.kind == "fixed" else "agent",
                        urls=urls,
                        cost_dollars=float(run.cost_dollars),
                        seconds=(finished - run.started_at).total_seconds(),
                    )
                )
            return picks
    finally:
        await engine.dispose()


def main() -> int:  # pragma: no cover - reads Ryan's local database, run by hand
    settings = get_settings()
    if make_url(settings.database_url).host not in LOCAL_HOSTS:
        print("The comparison reads the local database only. Check EMBR_DATABASE_URL.")
        return 2
    labels = {label.url: label.keep for label in load_labels()}
    days = compare(asyncio.run(runs_from_database(settings.database_url)), labels)
    if not days:
        print("No day has both a fixed and an agent run yet.")
        return 1
    print(table(days))
    path = numbered_path(f"agent-vs-fixed-{dt.date.today().isoformat()}")
    write_results(
        path,
        {
            "commit": git_commit(),
            "labelled_items": len(labels),
            "days": [
                {
                    "day": day.day.isoformat(),
                    "both": day.both,
                    "fixed": asdict(day.fixed),
                    "agent": asdict(day.agent),
                }
                for day in days
            ],
            "totals": totals(days),
        },
    )
    print(f"\nSaved to {path}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
