"""The agent's loop (a LangGraph graph), with a scripted Claude and pretend tools, so
nothing here costs money. It must end on its own: when Claude finishes, or at its
search, step or cost limit, keeping what it saved so far."""

import asyncio
import datetime as dt
from collections.abc import Sequence
from typing import Any

import httpx2
import pytest
from anthropic import APIConnectionError
from anthropic.types import Message, MessageParam

from embr_api.chat.providers import Usage
from embr_api.news.agent.graph import (
    AGENT_SYSTEM,
    AgentLimits,
    AgentReport,
    ClaudeThink,
    run_agent,
)
from embr_api.news.search import Found
from embr_api.news.sources import ALLOWED_SITES
from tests.fakes import PretendAnthropic, claude_message

TODAY = dt.date(2026, 12, 18)
OPENER = "https://creakyjoints.org/news/opener"


def _reply(
    *content: dict[str, Any],
    stop_reason: str = "tool_use",
    searches: int = 0,
    usage: dict[str, Any] | None = None,
) -> Message:
    return Message.model_validate(
        {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "claude-haiku-5-5",
            "content": list(content),
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": usage
            or {
                "input_tokens": 100,
                "output_tokens": 20,
                "server_tool_use": {"web_search_requests": searches, "web_fetch_requests": 0},
            },
        }
    )


def _use(number: int, name: str, **tool_input: Any) -> dict[str, Any]:
    return {"type": "tool_use", "id": f"toolu_{number}", "name": name, "input": tool_input}


def _search(number: int, url: str = OPENER) -> list[dict[str, Any]]:
    return [
        {
            "type": "server_tool_use",
            "id": f"srvtoolu_{number}",
            "name": "web_search",
            "input": {"query": "arthritis jar opener"},
        },
        {
            "type": "web_search_tool_result",
            "tool_use_id": f"srvtoolu_{number}",
            "content": [
                {
                    "type": "web_search_result",
                    "url": url,
                    "title": "A jar opener",
                    "page_age": "December 15, 2026",
                    "encrypted_content": "secret",
                }
            ],
        },
    ]


DONE = {"type": "text", "text": "Saved 1 item."}


class ScriptedThink:
    """Plays Claude: gives the next reply each time (the last one again once they run
    out), and records what it was sent."""

    def __init__(self, *replies: Message | Exception) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[list[MessageParam], int]] = []

    async def __call__(self, messages: list[MessageParam], searches_left: int) -> Message:
        self.calls.append((list(messages), searches_left))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


class PretendTools:
    """Plays the agent's tools: every call works; `save_item` counts a save."""

    def __init__(self, reading: Usage | None = None) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.registered: list[Found] = []
        self.saved = 0
        self.read = 0
        self.reading_usage = reading or Usage(0, 0)

    @property
    def found(self) -> int:
        return len(self.registered)

    def register(self, found: Found) -> None:
        self.registered.append(found)

    async def run(self, name: str, tool_input: dict[str, Any]) -> tuple[str, bool]:
        self.calls.append((name, tool_input))
        if name == "save_item":
            self.saved += 1
        return f"{name} done", False


def _run(
    think: ScriptedThink, tools: PretendTools | None = None, limits: AgentLimits | None = None
) -> AgentReport:
    return asyncio.run(run_agent(think, tools or PretendTools(), TODAY, limits or AgentLimits()))


def _tool_results(messages: Sequence[MessageParam]) -> list[Any]:
    last = messages[-1]
    assert last["role"] == "user"
    return list(last["content"])


def test_search_check_read_save_then_finish() -> None:
    think = ScriptedThink(
        _reply(*_search(1), _use(1, "check_library", url=OPENER), searches=1),
        _reply(_use(2, "read_page", url=OPENER)),
        _reply(_use(3, "save_item", url=OPENER)),
        _reply(DONE, stop_reason="end_turn"),
    )
    tools = PretendTools()

    report = _run(think, tools)

    assert (report.saved, report.searches, report.stopped_by, report.error) == (1, 1, None, None)
    assert [name for name, _ in tools.calls] == ["check_library", "read_page", "save_item"]
    assert [found.url for found in tools.registered] == [OPENER]
    # Each tool's result goes back with the ID of the call it answers
    assert _tool_results(think.calls[1][0]) == [
        {"type": "tool_result", "tool_use_id": "toolu_1", "content": "check_library done"}
    ]
    assert len(think.calls) == 4


def test_the_first_message_gives_the_day_and_the_starting_points() -> None:
    think = ScriptedThink(_reply(DONE, stop_reason="end_turn"))

    _run(think)

    first = think.calls[0][0][0]
    assert first["role"] == "user"
    assert isinstance(first["content"], str)
    assert "December 18, 2026" in first["content"]
    assert "new assistive devices" in first["content"]


def test_a_tool_error_goes_back_marked_as_an_error() -> None:
    class FailingTools(PretendTools):
        async def run(self, name: str, tool_input: dict[str, Any]) -> tuple[str, bool]:
            return "read it with read_page first", True

    think = ScriptedThink(
        _reply(_use(1, "save_item", url=OPENER)), _reply(DONE, stop_reason="end_turn")
    )

    _run(think, FailingTools())

    assert _tool_results(think.calls[1][0]) == [
        {
            "type": "tool_result",
            "tool_use_id": "toolu_1",
            "content": "read it with read_page first",
            "is_error": True,
        }
    ]


def test_a_paused_turn_is_sent_back_unchanged() -> None:
    paused = _reply(*_search(1)[:1], stop_reason="pause_turn", searches=1)
    think = ScriptedThink(paused, _reply(DONE, stop_reason="end_turn"))

    report = _run(think)

    sent_again = think.calls[1][0]
    assert sent_again[-1] == {"role": "assistant", "content": paused.content}
    assert report.stopped_by is None


def test_a_claude_that_never_stops_ends_at_the_step_limit() -> None:
    think = ScriptedThink(_reply(_use(1, "check_library", url=OPENER)))

    report = _run(think, limits=AgentLimits(steps=6))

    assert report.stopped_by == "steps"
    assert report.error is None
    assert 2 <= len(think.calls) <= 3


def test_searches_end_the_run_at_the_limit_and_never_go_past_it() -> None:
    think = ScriptedThink(_reply(*_search(1), _use(1, "check_library", url=OPENER), searches=3))

    report = _run(think)

    assert report.stopped_by == "searches"
    assert report.searches == 15
    # Each call may only search as much as is left, at most 3 at a time
    assert [left for _, left in think.calls] == [15, 12, 9, 6, 3]


def test_the_cost_limit_ends_the_run() -> None:
    expensive = {"input_tokens": 4_000_000, "output_tokens": 20}
    think = ScriptedThink(_reply(_use(1, "check_library", url=OPENER), usage=expensive))

    report = _run(think)

    assert report.stopped_by == "cost"
    assert len(think.calls) == 1


def test_reading_counts_toward_the_cost_limit() -> None:
    think = ScriptedThink(_reply(_use(1, "read_page", url=OPENER)))

    report = _run(think, PretendTools(reading=Usage(4_000_000, 0)))

    assert report.stopped_by == "cost"
    assert len(think.calls) == 1


def test_the_cost_counts_tokens_cache_searches_and_reading() -> None:
    usage = {
        "input_tokens": 1000,
        "output_tokens": 100,
        "cache_creation_input_tokens": 2000,
        "cache_read_input_tokens": 10_000,
        "server_tool_use": {"web_search_requests": 2, "web_fetch_requests": 0},
    }
    think = ScriptedThink(_reply(DONE, stop_reason="end_turn", usage=usage))

    report = _run(think, PretendTools(reading=Usage(500, 80)))

    # Haiku: $0.10 in, $0.50 out per million; cache writes 1.25x and reads 0.1x the input
    # price; $0.01 a search
    thinking = (1000 * 0.10 + 2000 * 0.125 + 10_000 * 0.01 + 100 * 0.50) / 1_000_000
    reading = (500 * 0.10 + 80 * 0.50) / 1_000_000
    assert report.cost_dollars == pytest.approx(thinking + 0.02 + reading)
    assert (report.input_tokens, report.output_tokens) == (13_500, 180)


def test_claude_failing_mid_run_keeps_what_was_saved() -> None:
    failure = APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com"))
    think = ScriptedThink(_reply(_use(1, "save_item", url=OPENER)), failure)

    report = _run(think)

    assert report.saved == 1
    assert report.error == "Claude failed (APIConnectionError)"
    assert report.stopped_by is None


def test_a_refusal_ends_the_run_with_an_error() -> None:
    think = ScriptedThink(_reply(DONE, stop_reason="refusal"))

    report = _run(think)

    assert report.error == "Claude refused"


def test_claude_think_asks_with_the_tools_caching_and_low_effort() -> None:
    pretend = PretendAnthropic(claude_message({"type": "text", "text": "Done."}))
    think = ClaudeThink(pretend.client())

    asyncio.run(think([{"role": "user", "content": "Go."}], 2))

    [request] = pretend.requests
    assert request["model"] == "claude-haiku-5-5"
    assert request["system"] == AGENT_SYSTEM
    assert request["cache_control"] == {"type": "ephemeral"}
    assert request["output_config"] == {"effort": "low"}
    names = [tool["name"] for tool in request["tools"]]
    assert names == [
        "check_library",
        "search_pubmed",
        "read_feeds",
        "read_page",
        "save_item",
        "web_search",
    ]
    search = request["tools"][-1]
    assert search["type"] == "web_search_20250305"
    assert search["allowed_domains"] == list(ALLOWED_SITES)
    assert search["max_uses"] == 2
