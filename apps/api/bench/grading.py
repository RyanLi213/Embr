"""The answer grader: Claude reads a question, the guide pieces an answer was written
from, and the answer, and says whether every claim in the answer is backed by the
pieces. That gives the **sticks to sources** score.

An AI grading an AI can be wrong, so Ryan grades a sample by hand too
(`grade_by_hand.py`). If the grader agrees with him less than 80% of the time, it
needs a stronger model.

A grader that fails, refuses or replies in the wrong shape gives no verdict. Those
answers count as ungraded, never as passing.
"""

from collections.abc import Sequence
from typing import Protocol

import anthropic
from anthropic import AsyncAnthropic
from pydantic import BaseModel, ConfigDict

from embr_api.chat.claude import Effort
from embr_api.chat.providers import Usage
from embr_api.repositories.library import ChunkHit

# Thinking counts toward this, so it leaves room for it; the verdict itself is short
GRADE_MAX_TOKENS = 4096

GRADER_SYSTEM = """\
You check answers written by Ask Embr, a helper for people living with arthritis. \
You get a question, numbered pieces from trusted health guides, and the answer that was \
written from those pieces.

Judge only whether every claim in the answer is backed by the numbered pieces.

- A claim is backed when a piece says the same thing, even in other words.
- Suggestions to talk to a doctor, nurse or pharmacist need no backing.
- Saying that the guides don't cover something needs no backing.
- Don't judge whether the answer is helpful, complete or medically right, only whether \
the pieces back it.

Set "supported" to true only when every claim is backed. List each claim that isn't \
backed in "unsupported_claims", in a few words each, or leave it empty."""


class GraderVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supported: bool
    unsupported_claims: list[str]


class Grader(Protocol):
    async def grade(
        self, question: str, pieces: Sequence[ChunkHit], answer: str
    ) -> tuple[GraderVerdict | None, Usage]: ...


def grading_prompt(question: str, pieces: Sequence[ChunkHit], answer: str) -> str:
    numbered = "\n\n".join(
        f'<piece number="{number}" title="{piece.title} · {piece.heading}">\n{piece.text}\n</piece>'
        for number, piece in enumerate(pieces, start=1)
    )
    return (
        f"<question>\n{question}\n</question>\n\n"
        f"<pieces>\n{numbered}\n</pieces>\n\n"
        f"<answer>\n{answer}\n</answer>"
    )


class SourcesGrader:
    """Grades with Claude's structured output, so a verdict always fits GraderVerdict."""

    def __init__(
        self, client: AsyncAnthropic, model: str = "claude-haiku-5-5", effort: Effort = "low"
    ) -> None:
        self._client = client
        self.model = model
        self.effort: Effort = effort

    async def grade(
        self, question: str, pieces: Sequence[ChunkHit], answer: str
    ) -> tuple[GraderVerdict | None, Usage]:
        """The verdict and the tokens it used. No verdict (None) when Claude failed,
        refused or replied in the wrong shape."""
        try:
            response = await self._client.messages.parse(
                model=self.model,
                max_tokens=GRADE_MAX_TOKENS,
                system=GRADER_SYSTEM,
                messages=[{"role": "user", "content": grading_prompt(question, pieces, answer)}],
                output_format=GraderVerdict,
                output_config={"effort": self.effort},
            )
        except (anthropic.APIError, ValueError):  # ValueError: the reply didn't fit
            return None, Usage(0, 0)
        usage = Usage(response.usage.input_tokens, response.usage.output_tokens)
        if response.stop_reason == "refusal" or response.parsed_output is None:
            return None, usage
        return response.parsed_output, usage
