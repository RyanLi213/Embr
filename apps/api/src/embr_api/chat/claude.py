"""Ask Embr's two Claude steps, through Anthropic's official SDK: the safety check and the
streamed answer.

Claude Haiku 5.5 rejects `temperature`, `top_p` and `top_k`, so none are sent. Its replies
can start with "thinking" blocks, so content is read by type, never by position.
Failures of any kind become AIUnavailableError, whose message never repeats what was asked.
"""

from collections.abc import AsyncGenerator
from typing import Literal

import anthropic
from anthropic import AsyncAnthropic
from anthropic.types import (
    MessageParam,
    SearchResultBlockParam,
    TextBlockParam,
)

from embr_api.chat.prompts import ANSWER_SYSTEM, CHECK_SYSTEM, about_the_person
from embr_api.chat.providers import AIUnavailableError, AnswerPiece, CheckResult, Usage
from embr_api.repositories.library import ChunkHit
from embr_api.schemas.about_you import AboutYouAnswers
from embr_api.schemas.chat import ChatTurn

# Thinking counts toward these, so they leave room for it; answers are a few sentences
CHECK_MAX_TOKENS = 2048
ANSWER_MAX_TOKENS = 4096
# How hard Claude thinks. The chat uses "low"; the benchmark can try the others
Effort = Literal["low", "medium", "high", "xhigh", "max"]


def _plain(turns: list[ChatTurn]) -> list[MessageParam]:
    """Earlier turns, as plain text."""
    messages: list[MessageParam] = []
    for turn in turns:
        if turn.role == "user":
            messages.append({"role": "user", "content": turn.content})
        else:
            messages.append({"role": "assistant", "content": turn.content})
    return messages


class ClaudeChecker:
    """Sorts the newest message into a safety category, with Claude's structured output,
    so the reply always fits CheckResult."""

    def __init__(self, client: AsyncAnthropic | None, model: str, effort: Effort = "low") -> None:
        self._client = client
        self.model = model
        self.effort: Effort = effort

    async def check(self, turns: list[ChatTurn]) -> tuple[CheckResult, Usage]:
        if self._client is None:
            raise AIUnavailableError("Anthropic's key isn't set")
        try:
            response = await self._client.messages.parse(
                model=self.model,
                max_tokens=CHECK_MAX_TOKENS,
                system=CHECK_SYSTEM,
                messages=_plain(turns),
                output_format=CheckResult,
                output_config={"effort": self.effort},
            )
        except anthropic.APIError as error:
            raise AIUnavailableError(f"Claude's check failed ({type(error).__name__})") from error
        except ValueError as error:  # the reply didn't fit CheckResult
            raise AIUnavailableError("Claude's check came back in the wrong shape") from error
        if response.stop_reason == "refusal" or response.parsed_output is None:
            raise AIUnavailableError(f"Claude's check gave no verdict ({response.stop_reason})")
        usage = Usage(response.usage.input_tokens, response.usage.output_tokens)
        return response.parsed_output, usage


class ClaudeAnswerer:
    """Writes the answer from the library's pieces, streamed, citing the pieces it used.

    The pieces go in as `search_result` blocks with citations on, so each part of the
    answer points at the piece it came from, and the sources shown are the ones used.
    """

    def __init__(self, client: AsyncAnthropic | None, model: str, effort: Effort = "low") -> None:
        self._client = client
        self.model = model
        self.effort: Effort = effort

    async def answer(
        self, turns: list[ChatTurn], chunks: list[ChunkHit], about_you: AboutYouAnswers | None
    ) -> AsyncGenerator[AnswerPiece]:
        if self._client is None:
            raise AIUnavailableError("Anthropic's key isn't set")
        try:
            async with self._client.messages.stream(
                model=self.model,
                max_tokens=ANSWER_MAX_TOKENS,
                system=ANSWER_SYSTEM,
                messages=[*_plain(turns[:-1]), _question(turns[-1], chunks, about_you)],
                output_config={"effort": self.effort},
            ) as stream:
                async for event in stream:
                    if event.type == "text":
                        yield AnswerPiece(text=event.text)
                    elif (
                        event.type == "citation" and event.citation.type == "search_result_location"
                    ):
                        yield AnswerPiece(cited=event.citation.search_result_index)
                final = await stream.get_final_message()
        except anthropic.APIError as error:
            raise AIUnavailableError(f"Claude's answer failed ({type(error).__name__})") from error
        if final.stop_reason == "refusal":
            raise AIUnavailableError("Claude declined to answer")
        yield AnswerPiece(usage=Usage(final.usage.input_tokens, final.usage.output_tokens))


def _question(
    turn: ChatTurn, chunks: list[ChunkHit], about_you: AboutYouAnswers | None
) -> MessageParam:
    """The newest message: what the person has shared, the library's pieces, then the question."""
    person: TextBlockParam = {"type": "text", "text": about_the_person(about_you)}
    results: list[SearchResultBlockParam] = [
        {
            "type": "search_result",
            "source": chunk.url,
            "title": f"{chunk.title} · {chunk.heading}",
            "content": [{"type": "text", "text": chunk.text}],
            "citations": {"enabled": True},
        }
        for chunk in chunks
    ]
    question: TextBlockParam = {"type": "text", "text": turn.content}
    return {"role": "user", "content": [person, *results, question]}
