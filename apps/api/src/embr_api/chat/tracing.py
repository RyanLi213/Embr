"""Numbers-only traces of each chat question, sent to Langfuse through OpenTelemetry:
which models ran, how many tokens they used and what that cost, and how close the
search came. Never what the person wrote, their saved answers, or who they are.

Each step is recorded when it finishes, and the spans are built all at once after
`done`, with the times the steps really took. So no span is left open while the
answer streams, and a slow or broken Langfuse never delays the answer itself.
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import set_span_in_context

from embr_api.chat.providers import Usage
from embr_api.core.config import Settings
from embr_api.repositories.library import ChunkHit

logger = logging.getLogger(__name__)

# Dollars per million tokens (input, output). Haiku 5.5's prices for prompts up to 100K
# tokens; Ask Embr's are far shorter. A model not listed here gets no cost in its trace
PRICES: dict[str, tuple[float, float]] = {"claude-haiku-5-5": (0.10, 0.50)}

# The most `finish` waits for a trace to be sent after the answer is done (seconds)
FLUSH_TIMEOUT = 2.0
# How long one send to Langfuse may take before it gives up (seconds)
EXPORT_TIMEOUT = 5.0


def create_tracer_provider(settings: Settings) -> TracerProvider | None:
    """What sends traces to Langfuse, or None (tracing off) unless both the secret key and
    the project ID are set. Not made OpenTelemetry's global provider, so nothing else in
    the app (or its libraries) sends spans to Langfuse by accident."""
    if not (settings.langfuse_secret_key and settings.langfuse_project_id):
        return None
    exporter = OTLPSpanExporter(
        endpoint=settings.langfuse_otel_endpoint,
        headers={
            "Authorization": f"Bearer {settings.langfuse_secret_key.get_secret_value()}",
            "langfuse-project-id": settings.langfuse_project_id,
            "x-langfuse-ingestion-version": "4",
        },
        timeout=EXPORT_TIMEOUT,
    )
    provider = TracerProvider(resource=Resource.create({"service.name": "embr-api"}))
    # Batch: spans are sent from a background thread, never while a request waits
    provider.add_span_processor(BatchSpanProcessor(exporter))
    return provider


def get_tracer_provider(request: Request) -> TracerProvider | None:
    """FastAPI dependency: what sends traces to Langfuse, or None when tracing is off."""
    provider: TracerProvider | None = request.app.state.tracer_provider
    return provider


@dataclass(frozen=True)
class _Step:
    name: str
    started_ns: int
    ended_ns: int
    attributes: dict[str, Any]


def _generation(model: str, usage: Usage) -> dict[str, Any]:
    """What Langfuse shows for a Claude call: the model, its tokens and their cost."""
    attributes: dict[str, Any] = {
        "langfuse.observation.type": "generation",
        "gen_ai.request.model": model,
        "langfuse.observation.usage_details": json.dumps(
            {"input": usage.input_tokens, "output": usage.output_tokens}
        ),
    }
    if model in PRICES:
        input_price, output_price = PRICES[model]
        input_cost = round(usage.input_tokens * input_price / 1_000_000, 8)
        output_cost = round(usage.output_tokens * output_price / 1_000_000, 8)
        attributes["langfuse.observation.cost_details"] = json.dumps(
            {
                "input": input_cost,
                "output": output_cost,
                "total": round(input_cost + output_cost, 8),
            }
        )
    return attributes


class ChatTrace:
    """The record of one question's steps. With no provider (tracing off), it records
    nothing and sends nothing."""

    def __init__(self, provider: TracerProvider | None = None) -> None:
        self._provider = provider
        self._started_ns = time.time_ns()
        self._steps: list[_Step] = []

    def _record(self, name: str, started_ns: int, attributes: dict[str, Any]) -> None:
        if self._provider is not None:
            self._steps.append(_Step(name, started_ns, time.time_ns(), attributes))

    def check(self, *, model: str, category: str, usage: Usage, started_ns: int) -> None:
        """The safety check finished (it started at `started_ns`, from time.time_ns())."""
        attributes = _generation(model, usage)
        attributes["langfuse.observation.metadata.category"] = category
        self._record("check", started_ns, attributes)

    def search(self, *, embedding_tokens: int, hits: list[ChunkHit], started_ns: int) -> None:
        """Embedding the question and searching the library finished. The chunk IDs point
        at the public library, never at anything the person wrote."""
        attributes: dict[str, Any] = {
            "langfuse.observation.metadata.embedding_tokens": embedding_tokens,
            "langfuse.observation.metadata.chunk_ids": ",".join(str(hit.chunk_id) for hit in hits),
        }
        if hits:
            attributes["langfuse.observation.metadata.best_distance"] = round(hits[0].distance, 4)
        self._record("search", started_ns, attributes)

    def answer(self, *, model: str, usage: Usage, started_ns: int) -> None:
        """The answer finished streaming."""
        self._record("answer", started_ns, _generation(model, usage))

    async def finish(self, outcome: str) -> None:
        """The question is over (`answered`, `fixed:<reason>` or `error`): builds the spans
        and sends them, waiting at most FLUSH_TIMEOUT. A failure is logged by its kind
        only, and never reaches the person."""
        if self._provider is None:
            return
        try:
            self._build_spans(self._provider, outcome)
            # force_flush sends in the calling thread and may ignore its own timeout,
            # so the wait is capped here. A send still going carries on in its thread
            await asyncio.wait_for(asyncio.to_thread(self._provider.force_flush), FLUSH_TIMEOUT)
        except Exception as error:  # noqa: BLE001 (a trace must never break the chat)
            logger.warning("Couldn't send the chat's trace to Langfuse (%s)", type(error).__name__)

    def _build_spans(self, provider: TracerProvider, outcome: str) -> None:
        tracer = provider.get_tracer("embr_api.chat")
        root = tracer.start_span(
            "chat",
            start_time=self._started_ns,
            attributes={"langfuse.trace.name": "chat", "langfuse.trace.metadata.outcome": outcome},
        )
        parent = set_span_in_context(root)
        for step in self._steps:
            span = tracer.start_span(
                step.name, context=parent, start_time=step.started_ns, attributes=step.attributes
            )
            span.end(end_time=step.ended_ns)
        root.end()
