"""Labelling the daily job's finds by hand, for benchmark v2: for each item a local run
found (kept or dropped), Ryan says whether it should be kept and which conditions,
joints and topics are right. The labels are the answers the reading and picks scores
are checked against.

Each answer is saved straight away to `data/news_items.jsonl` (the address and the
labels only, never the page's text), so stopping (q or Ctrl+C) loses nothing, and the
next run asks only the rest. Reads the local database only.

    uv run python -m bench.news_labels
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict
from sqlalchemy import make_url, select

from embr_api.chat.fakes import FAKE_AGENT_FIND
from embr_api.core.config import get_settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.models.agent_news import AgentNewsItem
from embr_api.models.library import LibraryDocument
from embr_api.schemas.about_you import Joint, Topic

DATA = Path(__file__).resolve().parent / "data"
LABELS_PATH = DATA / "news_items.jsonl"
LOCAL_HOSTS = {"localhost", "127.0.0.1"}

STOP = "q"
KEEP_QUESTION = "Should it be kept? (y/n, q to stop) "
TAGS_QUESTION = "Are the AI's conditions, joints and topics right? (y/n, q to stop) "


class NewsLabel(BaseModel):
    """Ryan's answer for one item. Values outside the fixed lists are refused."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    url: str
    keep: bool
    conditions: list[Literal["ra", "oa"]]
    joints: list[Joint]
    topics: list[Topic]


@dataclass(frozen=True)
class ItemToLabel:
    """An item as the job saved it: what Ryan sees while labelling."""

    url: str
    title: str
    site: str
    summary: str
    kept: bool
    reason: str
    conditions: list[str]
    joints: list[str]
    topics: list[str]


def load_labels(path: Path = LABELS_PATH) -> list[NewsLabel]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [NewsLabel.model_validate_json(line) for line in lines if line.strip()]


def label_items(items: Sequence[ItemToLabel], path: Path = LABELS_PATH) -> int:
    """Asks about each item not labelled yet, saving each answer. Gives how many it saved."""
    done = {label.url for label in load_labels(path)}
    waiting = [item for item in items if item.url not in done]
    saved = 0
    for number, item in enumerate(waiting, start=1):
        _show(item, number, len(waiting))
        label = _ask(item)
        if label is None:
            break
        with path.open("a", encoding="utf-8") as file:
            file.write(label.model_dump_json() + "\n")
        saved += 1
    return saved


def _show(item: ItemToLabel, number: int, total: int) -> None:
    print(f"\n--- Item {number} of {total} ---")
    print(item.title)
    print(f"From {item.site}: {item.url}")
    print(f"Summary: {item.summary}")
    verdict = "kept" if item.kept else "dropped"
    print(f'The AI {verdict} it ("{item.reason}")')
    for name, values in (
        ("Conditions", item.conditions),
        ("Joints", item.joints),
        ("Topics", item.topics),
    ):
        print(f"  {name}: {', '.join(values) or 'none'}")


def _ask(item: ItemToLabel) -> NewsLabel | None:
    keep = _yes_or_no(KEEP_QUESTION)
    if keep is None:
        return None
    tags_right = _yes_or_no(TAGS_QUESTION)
    if tags_right is None:
        return None
    if tags_right:
        tags = {"conditions": item.conditions, "joints": item.joints, "topics": item.topics}
    else:
        tags = {
            "conditions": _ask_list("Conditions", ("ra", "oa")),
            "joints": _ask_list("Joints", get_args(Joint)),
            "topics": _ask_list("Topics", get_args(Topic)),
        }
    return NewsLabel.model_validate({"url": item.url, "keep": keep, **tags})


def _yes_or_no(question: str) -> bool | None:
    """True for y, False for n, None to stop."""
    while True:
        try:
            typed = input(question).strip().lower()
        except (KeyboardInterrupt, EOFError):
            print()
            return None
        if typed in ("y", "n"):
            return typed == "y"
        if typed == STOP:
            return None


def _ask_list(name: str, allowed: Sequence[str]) -> list[str]:
    """Values typed with commas between them, asked again until every one is allowed."""
    while True:
        typed = input(f"{name} ({', '.join(allowed)}; blank for none): ")
        values = [value.strip() for value in typed.split(",") if value.strip()]
        unknown = [value for value in values if value not in allowed]
        if not unknown:
            return values
        print(f"Not on the list: {', '.join(unknown)}")


async def _items_from_database(database_url: str) -> list[ItemToLabel]:
    """Every news item a real run read (not the ones it couldn't download), oldest first,
    then the agent's own finds that the fixed job never read (step 3)."""
    engine = create_engine(database_url)
    try:
        async with create_session_factory(engine)() as session:
            rows = await session.scalars(
                select(LibraryDocument)
                .where(
                    LibraryDocument.kind == "news",
                    LibraryDocument.summary != "",
                    # Only real runs: fake mode's made-up test item has none
                    LibraryDocument.run_id.is_not(None),
                )
                .order_by(LibraryDocument.created_at)
            )
            items = [
                ItemToLabel(
                    url=row.url,
                    title=row.title,
                    site=row.source,
                    summary=row.summary or "",
                    kept=bool(row.kept),
                    reason=row.reason or "",
                    conditions=list(row.conditions),
                    joints=list(row.joints),
                    topics=list(row.topics),
                )
                for row in rows
            ]
            agent_rows = await session.scalars(
                select(AgentNewsItem)
                # Fake mode's made-up find, as above
                .where(AgentNewsItem.url != FAKE_AGENT_FIND)
                .order_by(AgentNewsItem.created_at)
            )
            seen = {item.url for item in items}
            for row in agent_rows:
                if row.url in seen:
                    continue
                seen.add(row.url)
                items.append(
                    ItemToLabel(
                        url=row.url,
                        title=row.title,
                        site=row.site,
                        summary=row.summary,
                        kept=True,
                        reason="Saved by the agent.",
                        conditions=list(row.conditions),
                        joints=list(row.joints),
                        topics=list(row.topics),
                    )
                )
            return items
    finally:
        await engine.dispose()


def main() -> int:  # pragma: no cover - asks a person, run by hand
    settings = get_settings()
    if make_url(settings.database_url).host not in LOCAL_HOSTS:
        print("Labelling reads the local database only. Check EMBR_DATABASE_URL.")
        return 2
    items = asyncio.run(_items_from_database(settings.database_url))
    saved = label_items(items)
    print(f"\nSaved {saved} labels. {len(load_labels())} items are labelled in all.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
