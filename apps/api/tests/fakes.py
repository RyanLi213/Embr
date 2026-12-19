"""Stand-ins for paid outside services, so tests make no network calls and cost nothing.

The AI fakes live in the app (`embr_api/chat/fakes.py`), since the fake-AI mode uses them
too. The pretend Anthropic server is for tests only: the real Anthropic SDK runs, but
talks to it instead of the internet.
"""

import json
from collections.abc import Callable
from typing import Any

import httpx2
from anthropic import AsyncAnthropic

from embr_api.chat.fakes import (
    FakeAnswerer,
    FakeChecker,
    FakeEmbedder,
    FakeReader,
    FakeSearcher,
    fake_vector,
)

__all__ = [
    "FakeAnswerer",
    "FakeChecker",
    "FakeEmbedder",
    "FakeReader",
    "FakeSearcher",
    "PretendAnthropic",
    "Respond",
    "claude_error",
    "claude_message",
    "in_turn",
    "fake_vector",
]

Respond = Callable[[httpx2.Request], httpx2.Response]


class PretendAnthropic:
    """Plays Anthropic's API: records each request body and answers with `respond`."""

    def __init__(self, respond: Respond) -> None:
        self.respond = respond
        self.requests: list[dict[str, Any]] = []

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        return self.respond(request)

    def client(self) -> AsyncAnthropic:
        return AsyncAnthropic(
            api_key="test-key",
            max_retries=0,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(self._handle)),
        )


def claude_message(
    *content: dict[str, Any], stop_reason: str = "end_turn", usage: dict[str, Any] | None = None
) -> Respond:
    """A whole (not streamed) reply from Claude with these content blocks."""
    body = {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": list(content),
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": usage or {"input_tokens": 120, "output_tokens": 30},
    }
    return lambda request: httpx2.Response(200, json=body)


def in_turn(*replies: Respond) -> Respond:
    """Answers each request with the next of `replies`, in order."""
    waiting = list(replies)
    return lambda request: waiting.pop(0)(request)


def claude_error(status: int) -> Respond:
    """An error reply from Anthropic's API, with this HTTP status."""
    body = {"type": "error", "error": {"type": "api_error", "message": "Something broke"}}
    return lambda request: httpx2.Response(status, json=body)
