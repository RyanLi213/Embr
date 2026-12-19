"""The search step: Claude's web search tool, on the trusted sites only.

The real Anthropic SDK runs against a pretend server, so nothing is paid for.
"""

import asyncio
import datetime as dt
from typing import Any

from embr_api.news.search import ClaudeSearcher, Found, SearchResult
from embr_api.news.sources import SearchTopic
from tests.fakes import PretendAnthropic, Respond, claude_error, claude_message, in_turn

TOPIC = SearchTopic("kitchen and household tools for people with arthritis", ("gadgets_tools",))
SITES = ("arthritis.org", "sciencedaily.com/news/health_medicine/arthritis")
TODAY = dt.date(2026, 12, 18)

THINKING = {"type": "thinking", "thinking": "", "signature": "sig"}
TEXT = {"type": "text", "text": "Done."}


def _search_use(number: int) -> dict[str, Any]:
    return {
        "type": "server_tool_use",
        "id": f"srvtoolu_{number}",
        "name": "web_search",
        "input": {"query": "arthritis kitchen tools"},
    }


def _results(number: int, *pages: tuple[str, str, str | None]) -> dict[str, Any]:
    return {
        "type": "web_search_tool_result",
        "tool_use_id": f"srvtoolu_{number}",
        "content": [
            {
                "type": "web_search_result",
                "url": url,
                "title": title,
                "page_age": age,
                "encrypted_content": "secret",
            }
            for url, title, age in pages
        ],
    }


def _search_error(number: int, code: str) -> dict[str, Any]:
    return {
        "type": "web_search_tool_result",
        "tool_use_id": f"srvtoolu_{number}",
        "content": {"type": "web_search_tool_result_error", "error_code": code},
    }


def _usage(searches: int) -> dict[str, Any]:
    return {
        "input_tokens": 2000,
        "output_tokens": 50,
        "server_tool_use": {"web_search_requests": searches, "web_fetch_requests": 0},
    }


OPENER = ("https://www.arthritis.org/news/jar-opener", "A jar opener", "December 15, 2026")
PEELER = ("https://www.arthritis.org/news/peeler", "An easy peeler", None)


def _search(respond: Respond) -> tuple[SearchResult, PretendAnthropic]:
    pretend = PretendAnthropic(respond)
    searcher = ClaudeSearcher(pretend.client())
    return asyncio.run(searcher.search(TOPIC, SITES, TODAY)), pretend


def test_the_request_has_the_allowed_sites_and_a_search_limit() -> None:
    _, pretend = _search(claude_message(TEXT))

    request = pretend.requests[0]
    assert request["model"] == "claude-haiku-5-5"
    assert request["tools"] == [
        {
            "type": "web_search_20250305",
            "name": "web_search",
            "allowed_domains": list(SITES),
            "max_uses": 2,
        }
    ]
    prompt = request["messages"][0]["content"]
    assert TOPIC.query in prompt
    assert "December 18, 2026" in prompt
    assert "past 7 days" in prompt


def test_results_are_read_from_result_blocks_only() -> None:
    reply = claude_message(
        THINKING,
        _search_use(1),
        _results(1, OPENER, PEELER),
        {"type": "text", "text": "See https://www.arthritis.org/news/made-up"},
        usage=_usage(1),
    )

    result, _ = _search(reply)

    assert result.found == [
        Found("https://www.arthritis.org/news/jar-opener", "A jar opener", "December 15, 2026"),
        Found("https://www.arthritis.org/news/peeler", "An easy peeler", None),
    ]
    assert result.searches == 1
    assert result.usage.input_tokens == 2000
    assert result.error is None


def test_two_searches_count_as_two() -> None:
    reply = claude_message(
        _search_use(1),
        _results(1, OPENER),
        _search_use(2),
        _results(2, PEELER, OPENER),
        TEXT,
        usage=_usage(2),
    )

    result, _ = _search(reply)

    assert result.searches == 2
    # The same page found twice is listed once
    assert [found.url for found in result.found] == [OPENER[0], PEELER[0]]


def test_searches_are_counted_from_the_blocks_when_usage_does_not_say() -> None:
    reply = claude_message(_search_use(1), _results(1, OPENER), _search_use(2), _results(2))

    result, _ = _search(reply)

    assert result.searches == 2


def test_a_paused_turn_is_sent_back_unchanged_and_continued() -> None:
    paused = claude_message(
        THINKING, _search_use(1), _results(1, OPENER), stop_reason="pause_turn", usage=_usage(1)
    )
    finished = claude_message(_search_use(2), _results(2, PEELER), TEXT, usage=_usage(1))

    result, pretend = _search(in_turn(paused, finished))

    assert len(pretend.requests) == 2
    first, second = pretend.requests
    assert second["messages"][0] == first["messages"][0]
    assert second["messages"][1]["role"] == "assistant"
    assert [block["type"] for block in second["messages"][1]["content"]] == [
        "thinking",
        "server_tool_use",
        "web_search_tool_result",
    ]
    assert [found.url for found in result.found] == [OPENER[0], PEELER[0]]
    assert result.searches == 2
    assert result.usage.input_tokens == 4000


def test_a_turn_paused_too_often_stops_with_what_it_found() -> None:
    paused = claude_message(_search_use(1), _results(1, OPENER), stop_reason="pause_turn")

    result, pretend = _search(paused)

    assert len(pretend.requests) == 4  # the first try and 3 continues
    assert [found.url for found in result.found] == [OPENER[0]]
    assert result.error == "still paused after 3 continues"


def test_a_search_error_inside_the_reply_is_noted() -> None:
    reply = claude_message(_search_use(1), _search_error(1, "too_many_requests"), TEXT)

    result, _ = _search(reply)

    assert result.found == []
    assert result.error == "web search error: too_many_requests"


def test_an_api_error_is_noted_and_never_raised() -> None:
    result, _ = _search(claude_error(429))

    assert result.found == []
    assert result.searches == 0
    assert result.error == "search failed (RateLimitError)"


def test_a_refusal_is_noted() -> None:
    result, _ = _search(claude_message(stop_reason="refusal"))

    assert result.found == []
    assert result.error == "Claude refused the search"
