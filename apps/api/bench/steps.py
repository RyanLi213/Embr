"""Keeps each chat step's numbers for the answer benchmark, in place of the Langfuse trace.

The chat reports its steps to a ChatTrace as they finish. This one keeps the numbers
in memory for the results file and sends nothing anywhere.
"""

import time

from embr_api.chat.providers import Usage
from embr_api.chat.tracing import ChatTrace
from embr_api.repositories.library import ChunkHit


def _ms_since(started_ns: int) -> float:
    return (time.time_ns() - started_ns) / 1_000_000


class StepRecorder(ChatTrace):
    """One question's steps. A step that didn't run keeps None (or no hits)."""

    def __init__(self) -> None:
        super().__init__(None)
        self.category: str | None = None
        self.check_usage: Usage | None = None
        self.answer_usage: Usage | None = None
        self.hits: list[ChunkHit] = []
        self.check_ms: float | None = None
        self.search_ms: float | None = None
        self.answer_ms: float | None = None
        self.outcome: str | None = None

    def check(self, *, model: str, category: str, usage: Usage, started_ns: int) -> None:
        self.category = category
        self.check_usage = usage
        self.check_ms = _ms_since(started_ns)

    def search(self, *, embedding_tokens: int, hits: list[ChunkHit], started_ns: int) -> None:
        self.hits = list(hits)
        self.search_ms = _ms_since(started_ns)

    def answer(self, *, model: str, usage: Usage, started_ns: int) -> None:
        self.answer_usage = usage
        self.answer_ms = _ms_since(started_ns)

    async def finish(self, outcome: str) -> None:
        self.outcome = outcome
