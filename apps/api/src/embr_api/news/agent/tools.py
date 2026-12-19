"""The agent's own tools (step 3), run by our code when Claude asks for them.

Safety rules the tools enforce, whatever Claude asks:
- `read_page` gives back step 2's checked form (made by the tool-less reader),
  never a page's text, so hidden instructions in a page can only affect that form.
- It only reads an address a source gave in this run (web search results,
  PubMed, the feeds), never one Claude writes itself, and never one known from an
  earlier day.
- `save_item` only saves what `read_page` read and kept in this run, and only to
  `agent_news_items`, never the library.

A tool that fails gives Claude an error result instead of stopping the run.
"""

import datetime as dt
import json
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from anthropic.types import ToolParam
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from embr_api.chat.providers import Usage
from embr_api.news.fetch import Download
from embr_api.news.read import NewsForm, Reader, Unreadable, read_found
from embr_api.news.search import Finder, Found
from embr_api.news.sources import site_name
from embr_api.repositories.agent_news import known_before_today, read_by_run, save_agent_item

# Longer search words or titles are cut to this
MAX_TERM_CHARS = 300
MAX_TITLE_CHARS = 300
MAX_URL_CHARS = 2000


def _tool(name: str, description: str, properties: dict[str, Any]) -> ToolParam:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


_URL = {"url": {"type": "string", "description": "The address, exactly as a source gave it."}}

TOOL_DEFINITIONS: list[ToolParam] = [
    _tool(
        "check_library",
        "Says whether an address is already in Embr's library from an earlier day. Known "
        "addresses can't be read again, so check before reading.",
        _URL,
    ),
    _tool(
        "search_pubmed",
        "Searches PubMed for research papers added in the last 2 days, with your own search "
        "words (PubMed's syntax works, such as OR). Gives up to 3 papers with their addresses; "
        "read them with read_page.",
        {"term": {"type": "string", "description": "What to search for."}},
    ),
    _tool(
        "read_feeds",
        "Lists the items of the last 14 days from the ScienceDaily arthritis news feed and "
        "CreakyJoints, with their addresses and dates.",
        {},
    ),
    _tool(
        "read_page",
        "Has Embr's reader read an address found in this run (by web search, search_pubmed "
        "or read_feeds) and gives its checked form: whether it was kept and why, a plain "
        "summary, its kind and tags. You never see the page itself.",
        _URL,
    ),
    _tool(
        "save_item",
        "Saves an address read_page kept, as one of today's finds. Save only what's new and "
        "useful for people living with arthritis.",
        _URL,
    ),
]


@dataclass(frozen=True)
class _Checked:
    """An address `read_page` dealt with in this run."""

    title: str
    kept: bool
    reason: str
    # The reader's form; None when the page couldn't be read at all
    form: NewsForm | None


class AgentTools:
    """The tools for one agent run. `feeds` list what's new by themselves; `pubmed`
    makes a PubMed search from Claude's search words."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        reader: Reader,
        download: Download,
        *,
        run_id: uuid.UUID,
        fixed_run_id: uuid.UUID | None,
        today: dt.date,
        feeds: Sequence[Finder],
        pubmed: Callable[[str], Finder],
    ) -> None:
        self._sessions = session_factory
        self._reader = reader
        self._download = download
        self._run_id = run_id
        self._fixed_run_id = fixed_run_id
        self._today = today
        self._feeds = feeds
        self._pubmed = pubmed
        self._found: dict[str, Found] = {}
        self._checked: dict[str, _Checked] = {}
        self._input_tokens = self._output_tokens = 0
        self.read = 0
        self.saved = 0

    @property
    def found(self) -> int:
        """Addresses the sources gave in this run."""
        return len(self._found)

    @property
    def reading_usage(self) -> Usage:
        """What the reader used in this run."""
        return Usage(self._input_tokens, self._output_tokens)

    def register(self, found: Found) -> None:
        """Adds an address a source gave (web search results come in through here)."""
        self._found.setdefault(found.url, found)

    async def run(self, name: str, tool_input: dict[str, Any]) -> tuple[str, bool]:
        """Runs one tool. Gives the result for Claude, and whether it's an error."""
        if name == "read_feeds":
            return await self._read_feeds()
        if name == "search_pubmed":
            term = tool_input.get("term")
            if not isinstance(term, str) or not term.strip():
                return "give search words", True
            return await self._search_pubmed(term.strip()[:MAX_TERM_CHARS])
        if name not in ("check_library", "read_page", "save_item"):
            return f"unknown tool: {name}", True
        url = tool_input.get("url")
        if not isinstance(url, str) or not url or len(url) > MAX_URL_CHARS:
            return "give the address as url", True
        if name == "check_library":
            return json.dumps({"url": url, "known": await self._known(url)}), False
        if name == "read_page":
            return await self._read_page(url)
        return await self._save_item(url)

    async def _known(self, url: str) -> bool:
        async with self._sessions() as session:
            return await known_before_today(
                session, url, fixed_run_id=self._fixed_run_id, agent_run_id=self._run_id
            )

    async def _read_feeds(self) -> tuple[str, bool]:
        items: list[dict[str, str | None]] = []
        errors: list[str] = []
        for feed in self._feeds:
            result = await feed.find(self._today)
            if result.error:
                errors.append(f"{feed.name}: {result.error}")
            for found in result.found:
                self.register(found)
                items.append(_listed(found))
        return json.dumps({"items": items, "errors": errors}), False

    async def _search_pubmed(self, term: str) -> tuple[str, bool]:
        # In brackets, so PubMed's own filter is added to the whole search
        result = await self._pubmed(f"({term})").find(self._today)
        if result.error and not result.found:
            return f"PubMed failed: {result.error}", True
        for found in result.found:
            self.register(found)
        answer: dict[str, Any] = {"papers": [_listed(found) for found in result.found]}
        if result.error:
            answer["error"] = result.error
        return json.dumps(answer), False

    async def _read_page(self, url: str) -> tuple[str, bool]:
        if url in self._checked:
            return _result(url, self._checked[url])
        found = self._found.get(url)
        if found is None:
            return (
                "can only read addresses that web search, search_pubmed or read_feeds gave "
                "in this run",
                True,
            )
        if await self._known(url):
            return "already in the library from an earlier day", True

        checked = await self._reused(url) or await self._read(found)
        if checked is None:
            # Claude couldn't read it: nothing is remembered, as in the fixed job
            return "the reader couldn't read it", True
        self._checked[url] = checked
        self.read += 1
        return _result(url, checked)

    async def _reused(self, url: str) -> _Checked | None:
        """What today's fixed run made of `url`, if it read it: no download, no cost."""
        if self._fixed_run_id is None:
            return None
        async with self._sessions() as session:
            row = await read_by_run(session, url, self._fixed_run_id)
        if row is None:
            return None
        reason = row.reason or ""
        if not row.summary:  # saved as dropped without being read
            return _Checked(row.title, False, reason, None)
        form = NewsForm.model_validate(
            {
                "keep": bool(row.kept),
                "reason": reason,
                "summary": row.summary,
                "published_on": row.published_on,
                "kind": row.news_kind,
                "conditions": row.conditions,
                "joints": row.joints,
                "topics": row.topics,
                "claims_cure_or_treatment_change": False,
            }
        )
        return _Checked(row.title, bool(row.kept), reason, form)

    async def _read(self, found: Found) -> _Checked | None:
        outcome = await read_found(found, self._reader, self._download, self._today)
        self._input_tokens += outcome.usage.input_tokens
        self._output_tokens += outcome.usage.output_tokens
        if isinstance(outcome, Unreadable):
            if outcome.retry:
                return None
            return _Checked(found.title, False, outcome.reason, None)
        verdict = outcome.verdict
        return _Checked(outcome.title, verdict.kept, verdict.reason, verdict.form)

    async def _save_item(self, url: str) -> tuple[str, bool]:
        checked = self._checked.get(url)
        if checked is None:
            return "read it with read_page first", True
        if checked.form is None or not checked.kept:
            return f"the reader dropped it: {checked.reason}", True
        async with self._sessions() as session:
            saved = await save_agent_item(
                session,
                run_id=self._run_id,
                url=url,
                title=checked.title,
                site=site_name(url),
                form=checked.form,
            )
            await session.commit()
        if not saved:
            return "already saved", False
        self.saved += 1
        return "saved", False


def _listed(found: Found) -> dict[str, str | None]:
    published = found.published_on.isoformat() if found.published_on else None
    return {"url": found.url, "title": found.title[:MAX_TITLE_CHARS], "published_on": published}


def _result(url: str, checked: _Checked) -> tuple[str, bool]:
    if checked.form is None:
        return f"couldn't be read: {checked.reason}", True
    form = checked.form
    return (
        json.dumps(
            {
                "url": url,
                "title": checked.title[:MAX_TITLE_CHARS],
                "kept": checked.kept,
                "reason": checked.reason,
                "summary": form.summary,
                "kind": form.kind,
                "conditions": form.conditions,
                "joints": form.joints,
                "topics": form.topics,
                "published_on": form.published_on.isoformat() if form.published_on else None,
            }
        ),
        False,
    )
