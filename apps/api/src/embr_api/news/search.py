"""The search step: Claude's web search tool, limited to the trusted sites.

What's found is read only from the tool's own result blocks, never from what
Claude writes, so a link Claude made up can't get in. This uses the basic
search tool (`web_search_20250305`) because the newer one can filter results
with code before they come back, and the job wants every result as found.
Search costs $10 per 1,000 searches on top of tokens.

Failures never raise: they come back in `SearchResult.error`, so one topic's
failure doesn't stop the others.
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import anthropic
from anthropic import AsyncAnthropic
from anthropic.types import Message, MessageParam

from embr_api.chat.providers import Usage
from embr_api.news.sources import SearchTopic
from embr_api.schemas.about_you import Topic

SEARCH_MAX_TOKENS = 2048
# Claude's web search costs $10 per 1,000 searches
SEARCH_FEE_DOLLARS = 0.01
# At most 2 searches per topic, so a day of 10 topics costs at most 20 searches ($0.20)
MAX_SEARCHES = 2
# A long search can pause its turn; it's continued at most this many times
MAX_CONTINUES = 3

SEARCH_PROMPT = """Today is {today}. Search the web for news from the past 7 days about:
{query}

Search once or twice, then reply with only the word "done". Don't list or describe what \
you found: only the search results are used."""


@dataclass(frozen=True)
class Found:
    url: str
    title: str
    # How old the page is, as the search says it, e.g. "December 15, 2026"; often missing
    page_age: str | None
    # Text that came with the address (a PubMed abstract), so the page isn't downloaded
    text: str | None = None
    # The day it was published, when the source says so (feeds, PubMed)
    published_on: dt.date | None = None
    # The "about you" topics the source found it for
    topics: tuple[Topic, ...] = ()
    # The source only lists new items (PubMed's last 2 days), so it needs no date to count
    # as new; anything else without a date is dropped
    new_by_source: bool = False


@dataclass(frozen=True)
class SearchResult:
    found: list[Found]
    # Searches made, which are paid for one by one
    searches: int
    usage: Usage
    error: str | None = None


class Searcher(Protocol):
    async def search(
        self, topic: SearchTopic, sites: Sequence[str], today: dt.date
    ) -> SearchResult: ...


class Finder(Protocol):
    """A source that lists new items by itself, with no search to pay for: a news feed,
    PubMed's search API. Like a search, it never raises: failures come back in `error`."""

    # Names it in the run's notes, e.g. "ScienceDaily"
    name: str

    async def find(self, today: dt.date) -> SearchResult: ...


class ClaudeSearcher:
    def __init__(self, client: AsyncAnthropic, model: str = "claude-haiku-5-5") -> None:
        self._client = client
        self.model = model

    async def search(
        self, topic: SearchTopic, sites: Sequence[str], today: dt.date
    ) -> SearchResult:
        prompt = SEARCH_PROMPT.format(
            today=f"{today:%B} {today.day}, {today.year}", query=topic.query
        )
        messages: list[MessageParam] = [{"role": "user", "content": prompt}]
        found: dict[str, Found] = {}
        searches = input_tokens = output_tokens = 0
        error: str | None = None

        for attempt in range(MAX_CONTINUES + 1):
            try:
                response = await self._client.messages.create(
                    model=self.model,
                    max_tokens=SEARCH_MAX_TOKENS,
                    messages=messages,
                    tools=[
                        {
                            "type": "web_search_20250305",
                            "name": "web_search",
                            "allowed_domains": list(sites),
                            "max_uses": MAX_SEARCHES,
                        }
                    ],
                    output_config={"effort": "low"},
                )
            except anthropic.APIError as failure:
                error = f"search failed ({type(failure).__name__})"
                break
            input_tokens += response.usage.input_tokens
            output_tokens += response.usage.output_tokens
            searches += searches_made(response)
            error = read_results(response, found) or error
            if response.stop_reason == "refusal":
                error = "Claude refused the search"
                break
            if response.stop_reason != "pause_turn":
                break
            if attempt == MAX_CONTINUES:
                error = f"still paused after {MAX_CONTINUES} continues"
                break
            # A paused turn is sent back exactly as it came, and Claude carries on from there
            messages = [messages[0], {"role": "assistant", "content": response.content}]

        return SearchResult(
            list(found.values()), searches, Usage(input_tokens, output_tokens), error
        )


def searches_made(response: Message) -> int:
    """Searches paid for in this reply: as the bill counts them, or else by the blocks."""
    server_use = response.usage.server_tool_use
    if server_use is not None:
        return server_use.web_search_requests
    return sum(
        1
        for block in response.content
        if block.type == "server_tool_use" and block.name == "web_search"
    )


def read_results(response: Message, found: dict[str, Found]) -> str | None:
    """Adds each result to `found` (once per address); returns a search's error, if any."""
    error = None
    for block in response.content:
        if block.type != "web_search_tool_result":
            continue
        if isinstance(block.content, list):
            for result in block.content:
                found.setdefault(result.url, Found(result.url, result.title, result.page_age))
        else:
            error = f"web search error: {block.content.error_code}"
    return error
