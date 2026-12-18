"""The answer grader: Claude judges whether an answer sticks to the guide pieces it was
written from. Tested against the pretend Anthropic server (no key, no cost)."""

import asyncio
import json
import uuid

from bench.grading import GraderVerdict, SourcesGrader
from embr_api.chat.providers import Usage
from embr_api.repositories.library import ChunkHit
from tests.fakes import PretendAnthropic, claude_error, claude_message

QUESTION = "What helps stiff hands in the morning?"
ANSWER = "Warm water can ease stiff hands. Gentle exercise keeps joints moving."


def _hit(heading: str, text: str) -> ChunkHit:
    return ChunkHit(
        chunk_id=uuid.uuid4(),
        url="https://example.org/hands",
        title="Hands",
        source="NIAMS",
        heading=heading,
        text=text,
        distance=0.3,
    )


PIECES = [
    _hit("Morning", "Warm water helps stiff hands."),
    _hit("Gentle moves", "Gentle exercise keeps joints moving."),
]


def _verdict(supported: bool, *claims: str) -> dict[str, str]:
    return {
        "type": "text",
        "text": json.dumps({"supported": supported, "unsupported_claims": list(claims)}),
    }


def _grade(
    server: PretendAnthropic, grader: SourcesGrader | None = None
) -> tuple[GraderVerdict | None, Usage]:
    """Grades ANSWER with the default grader, or the one given."""
    grader = grader or SourcesGrader(server.client())
    return asyncio.run(grader.grade(QUESTION, PIECES, ANSWER))


def test_a_verdict_comes_back_with_its_usage() -> None:
    server = PretendAnthropic(claude_message(_verdict(False, "Ice works better than heat")))

    verdict, usage = _grade(server)

    assert verdict == GraderVerdict(
        supported=False, unsupported_claims=["Ice works better than heat"]
    )
    assert usage == Usage(input_tokens=120, output_tokens=30)


def test_the_request_carries_the_question_every_piece_and_the_answer() -> None:
    server = PretendAnthropic(claude_message(_verdict(True)))

    _grade(server, SourcesGrader(server.client(), "claude-haiku-5-5", effort="medium"))

    [body] = server.requests
    sent = json.dumps(body["messages"])
    assert QUESTION in sent
    assert ANSWER in sent
    for piece in PIECES:
        assert piece.text in sent
    assert body["model"] == "claude-haiku-5-5"
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert "doctor, nurse or pharmacist" in body["system"]


def test_the_grader_uses_haiku_and_low_effort_unless_told_otherwise() -> None:
    server = PretendAnthropic(claude_message(_verdict(True)))

    _grade(server)

    assert server.requests[0]["model"] == "claude-haiku-5-5"
    assert server.requests[0]["output_config"]["effort"] == "low"


def test_a_refusal_gives_no_verdict_but_keeps_the_usage() -> None:
    server = PretendAnthropic(claude_message(stop_reason="refusal"))

    verdict, usage = _grade(server)

    assert verdict is None
    assert usage == Usage(input_tokens=120, output_tokens=30)


def test_a_reply_in_the_wrong_shape_gives_no_verdict() -> None:
    server = PretendAnthropic(claude_message({"type": "text", "text": '{"supported": "maybe"}'}))

    verdict, _ = _grade(server)

    assert verdict is None


def test_an_anthropic_error_gives_no_verdict_and_no_usage() -> None:
    server = PretendAnthropic(claude_error(500))

    assert _grade(server) == (None, Usage(0, 0))
