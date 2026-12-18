"""Ask Embr's two Claude steps: the safety check and the answer.

The real Anthropic SDK runs, but talks to a pretend server (an `httpx2.MockTransport`)
instead of the internet. So these tests check the exact requests Embr sends and how the
SDK's own parsing of Claude's replies is used, at no cost and with no key.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx2
import pytest
from anthropic import AsyncAnthropic

from embr_api.chat.claude import ClaudeAnswerer, ClaudeChecker
from embr_api.chat.providers import AIUnavailableError, AnswerPiece, CheckResult, Usage
from embr_api.repositories.library import ChunkHit
from embr_api.schemas.about_you import AboutYouAnswers
from embr_api.schemas.chat import ChatTurn

QUESTION = "What helps stiff hands in the morning?"
TURNS = [ChatTurn(role="user", content=QUESTION)]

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


def _message(*content: dict[str, Any], stop_reason: str = "end_turn") -> Respond:
    """A whole (not streamed) reply from Claude with these content blocks."""
    body = {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": list(content),
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 120, "output_tokens": 30},
    }
    return lambda request: httpx2.Response(200, json=body)


def _check_json(category: str = "ordinary", **mentions: Any) -> dict[str, Any]:
    """The safety check's JSON reply, as a text block."""
    found: dict[str, Any] = {"condition": None, "joints": [], "topics": [], **mentions}
    return {"type": "text", "text": json.dumps({"category": category, "mentions": found})}


_THINKING = {"type": "thinking", "thinking": "", "signature": "sig"}


# The start of every streamed reply: the message, with nothing in it yet
_START = json.dumps(
    {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 900, "output_tokens": 1},
    }
)


def _stream(*events: dict[str, Any]) -> Respond:
    """A streamed reply from Claude: server-sent events, as the real API sends them."""
    start = {"type": "message_start", "message": json.loads(_START)}
    body = "".join(
        f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
        for event in (start, *events, {"type": "message_stop"})
    )
    return lambda request: httpx2.Response(
        200, content=body.encode(), headers={"content-type": "text/event-stream"}
    )


def _block_start(index: int, block: dict[str, Any]) -> dict[str, Any]:
    return {"type": "content_block_start", "index": index, "content_block": block}


def _text(index: int, text: str) -> dict[str, Any]:
    return {
        "type": "content_block_delta",
        "index": index,
        "delta": {"type": "text_delta", "text": text},
    }


def _citation(index: int, result: int) -> dict[str, Any]:
    return {
        "type": "content_block_delta",
        "index": index,
        "delta": {
            "type": "citations_delta",
            "citation": {
                "type": "search_result_location",
                "cited_text": "Warm water helps.",
                "search_result_index": result,
                "source": "https://example.org/hands",
                "title": "Hands · Morning",
                "start_block_index": 0,
                "end_block_index": 1,
            },
        },
    }


def _block_stop(index: int) -> dict[str, Any]:
    return {"type": "content_block_stop", "index": index}


def _end(stop_reason: str = "end_turn", output_tokens: int = 42) -> dict[str, Any]:
    return {
        "type": "message_delta",
        "delta": {"stop_reason": stop_reason, "stop_sequence": None},
        "usage": {"output_tokens": output_tokens},
    }


def _hit(title: str, heading: str, text: str, url: str = "https://example.org/hands") -> ChunkHit:
    return ChunkHit(
        chunk_id=uuid.uuid4(),
        url=url,
        title=title,
        source="NIAMS",
        heading=heading,
        text=text,
        distance=0.3,
    )


CHUNKS = [
    _hit("Hands", "Morning", "Warm water helps."),
    _hit(
        "Exercise", "Gentle moves", "Gentle exercise keeps joints moving.", "https://example.org/x"
    ),
]


def _check(server: PretendAnthropic, turns: list[ChatTurn] = TURNS) -> tuple[CheckResult, Usage]:
    return asyncio.run(ClaudeChecker(server.client(), "claude-haiku-5-5").check(turns))


def _answer(
    server: PretendAnthropic,
    turns: list[ChatTurn] = TURNS,
    chunks: list[ChunkHit] = CHUNKS,
    about_you: AboutYouAnswers | None = None,
) -> list[AnswerPiece]:
    async def run() -> list[AnswerPiece]:
        answerer = ClaudeAnswerer(server.client(), "claude-haiku-5-5")
        return [piece async for piece in answerer.answer(turns, chunks, about_you)]

    return asyncio.run(run())


# The safety check


def test_check_sends_haiku_low_effort_and_no_sampling_settings() -> None:
    server = PretendAnthropic(_message(_check_json()))

    _check(server)

    [body] = server.requests
    assert body["model"] == "claude-haiku-5-5"
    assert body["output_config"]["effort"] == "low"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert not {"temperature", "top_p", "top_k"} & body.keys()
    assert body["messages"] == [{"role": "user", "content": QUESTION}]
    assert "newest message" in body["system"]


def test_checker_and_answerer_send_their_effort() -> None:
    # The benchmark tries other effort levels; the chat itself keeps "low"
    check_server = PretendAnthropic(_message(_check_json()))
    answer_server = PretendAnthropic(_stream(_end()))

    async def run() -> None:
        await ClaudeChecker(check_server.client(), "claude-haiku-5-5", effort="medium").check(TURNS)
        await ClaudeChecker(check_server.client(), "claude-haiku-5-5").check(TURNS)
        for answerer in (
            ClaudeAnswerer(answer_server.client(), "claude-haiku-5-5", effort="medium"),
            ClaudeAnswerer(answer_server.client(), "claude-haiku-5-5"),
        ):
            async for _ in answerer.answer(TURNS, CHUNKS, None):
                pass

    asyncio.run(run())

    assert [body["output_config"]["effort"] for body in check_server.requests] == [
        "medium",
        "low",
    ]
    assert [body["output_config"] for body in answer_server.requests] == [
        {"effort": "medium"},
        {"effort": "low"},
    ]


def test_check_reads_the_category_and_mentions_after_thinking() -> None:
    server = PretendAnthropic(
        _message(_THINKING, _check_json("medical_decision", condition="ra", joints=["knees"]))
    )

    result, usage = _check(server)

    assert result.category == "medical_decision"
    assert result.mentions.condition == "ra"
    assert result.mentions.joints == ["knees"]
    assert usage == Usage(input_tokens=120, output_tokens=30)


def test_check_sends_the_whole_conversation() -> None:
    server = PretendAnthropic(_message(_check_json()))
    turns = [
        ChatTurn(role="user", content="What is RA?"),
        ChatTurn(role="assistant", content="RA is rheumatoid arthritis."),
        ChatTurn(role="user", content="Does it run in families?"),
    ]

    _check(server, turns)

    assert server.requests[0]["messages"] == [
        {"role": "user", "content": "What is RA?"},
        {"role": "assistant", "content": "RA is rheumatoid arthritis."},
        {"role": "user", "content": "Does it run in families?"},
    ]


def test_a_check_reply_in_the_wrong_shape_is_ai_unavailable() -> None:
    server = PretendAnthropic(_message({"type": "text", "text": '{"category": "diet"}'}))

    with pytest.raises(AIUnavailableError):
        _check(server)


# The answer


def test_answer_sends_each_chunk_as_a_search_result_with_citations() -> None:
    server = PretendAnthropic(_stream(_end()))

    _answer(server)

    [body] = server.requests
    content = body["messages"][-1]["content"]
    results = [block for block in content if block["type"] == "search_result"]
    assert results == [
        {
            "type": "search_result",
            "source": "https://example.org/hands",
            "title": "Hands · Morning",
            "content": [{"type": "text", "text": "Warm water helps."}],
            "citations": {"enabled": True},
        },
        {
            "type": "search_result",
            "source": "https://example.org/x",
            "title": "Exercise · Gentle moves",
            "content": [{"type": "text", "text": "Gentle exercise keeps joints moving."}],
            "citations": {"enabled": True},
        },
    ]
    assert content[-1] == {"type": "text", "text": QUESTION}
    assert body["model"] == "claude-haiku-5-5"
    assert body["output_config"] == {"effort": "low"}
    assert not {"temperature", "top_p", "top_k"} & body.keys()


def test_answer_sends_the_persons_answers_as_labels() -> None:
    server = PretendAnthropic(_stream(_end()))
    about_you = AboutYouAnswers(condition="both", joints=["knees", "hips"], topics=["sleep_energy"])

    _answer(server, about_you=about_you)

    first = server.requests[0]["messages"][-1]["content"][0]
    assert first["type"] == "text"
    assert "Both rheumatoid arthritis and osteoarthritis" in first["text"]
    assert "Knees, Hips" in first["text"]
    assert "Sleep and energy" in first["text"]


def test_answer_says_when_nothing_is_shared() -> None:
    server = PretendAnthropic(_stream(_end()))

    _answer(server, about_you=None)

    first = server.requests[0]["messages"][-1]["content"][0]
    assert "hasn't shared" in first["text"]


def test_answer_sends_earlier_turns_as_plain_text() -> None:
    server = PretendAnthropic(_stream(_end()))
    turns = [
        ChatTurn(role="user", content="What is OA?"),
        ChatTurn(role="assistant", content="OA is osteoarthritis."),
        ChatTurn(role="user", content=QUESTION),
    ]

    _answer(server, turns)

    messages = server.requests[0]["messages"]
    assert messages[:2] == [
        {"role": "user", "content": "What is OA?"},
        {"role": "assistant", "content": "OA is osteoarthritis."},
    ]
    assert messages[2]["role"] == "user"


def test_answer_streams_text_and_cited_results() -> None:
    server = PretendAnthropic(
        _stream(
            _block_start(0, {"type": "text", "text": "", "citations": []}),
            _citation(0, 1),
            _text(0, "Gentle exercise "),
            _text(0, "keeps joints moving."),
            _block_stop(0),
            _end(output_tokens=42),
        )
    )

    pieces = _answer(server)

    assert pieces == [
        AnswerPiece(cited=1),
        AnswerPiece(text="Gentle exercise "),
        AnswerPiece(text="keeps joints moving."),
        AnswerPiece(usage=Usage(input_tokens=900, output_tokens=42)),
    ]


def test_answer_skips_thinking_blocks() -> None:
    server = PretendAnthropic(
        _stream(
            _block_start(0, {"type": "thinking", "thinking": "", "signature": ""}),
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "signature_delta", "signature": "sig"},
            },
            _block_stop(0),
            _block_start(1, {"type": "text", "text": "", "citations": None}),
            _text(1, "Warm water helps."),
            _block_stop(1),
            _end(),
        )
    )

    texts = [piece.text for piece in _answer(server) if piece.text]

    assert texts == ["Warm water helps."]


# When Claude can't answer


@pytest.mark.parametrize("step", ["check", "answer"])
def test_a_refusal_is_ai_unavailable(step: str) -> None:
    if step == "check":
        server = PretendAnthropic(_message(stop_reason="refusal"))
        with pytest.raises(AIUnavailableError):
            _check(server)
    else:
        server = PretendAnthropic(_stream(_end(stop_reason="refusal")))
        with pytest.raises(AIUnavailableError):
            _answer(server)


def _error(status: int) -> Respond:
    body = {"type": "error", "error": {"type": "api_error", "message": "Something broke"}}
    return lambda request: httpx2.Response(status, json=body)


def _no_connection(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("no internet", request=request)


@pytest.mark.parametrize(
    "respond",
    [_error(500), _error(401), _error(429), _no_connection],
    ids=["server error", "bad key", "rate limited", "no connection"],
)
@pytest.mark.parametrize("step", ["check", "answer"])
def test_anthropic_errors_are_ai_unavailable(respond: Respond, step: str) -> None:
    server = PretendAnthropic(respond)

    with pytest.raises(AIUnavailableError) as raised:
        _check(server) if step == "check" else _answer(server)

    # The message never repeats what the person asked
    assert QUESTION not in str(raised.value)


@pytest.mark.parametrize("step", ["check", "answer"])
def test_no_key_is_ai_unavailable(step: str) -> None:
    async def run() -> None:
        if step == "check":
            await ClaudeChecker(None, "claude-haiku-5-5").check(TURNS)
        else:
            async for _ in ClaudeAnswerer(None, "claude-haiku-5-5").answer(TURNS, CHUNKS, None):
                pass

    with pytest.raises(AIUnavailableError):
        asyncio.run(run())


class _LostMidway(httpx2.AsyncByteStream):
    """A streamed reply whose connection drops after the first bytes."""

    def __init__(self, first: bytes) -> None:
        self.first = first

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield self.first
        raise httpx2.ReadError("connection lost")


def test_a_connection_lost_mid_answer_is_ai_unavailable() -> None:
    sent = (
        {"type": "message_start", "message": json.loads(_START)},
        _block_start(0, {"type": "text", "text": ""}),
        _text(0, "Warm water "),
    )
    body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in sent)
    server = PretendAnthropic(
        lambda request: httpx2.Response(
            200, stream=_LostMidway(body.encode()), headers={"content-type": "text/event-stream"}
        )
    )
    pieces: list[AnswerPiece] = []

    async def run() -> None:
        answerer = ClaudeAnswerer(server.client(), "claude-haiku-5-5")
        async for piece in answerer.answer(TURNS, CHUNKS, None):
            pieces.append(piece)

    with pytest.raises(AIUnavailableError):
        asyncio.run(run())
    # What arrived before the drop was still passed on
    assert pieces == [AnswerPiece(text="Warm water ")]
