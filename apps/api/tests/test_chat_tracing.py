"""Ask Embr's traces for Langfuse: one per question, numbers only (models, tokens, cost,
how close the search came), and never in the way of the answer when Langfuse is down.

Spans are caught in memory here; one test sends them to a pretend Langfuse on this
computer to check the headers.
"""

import asyncio
import json
import threading
import time
from collections.abc import Iterator, Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import SecretStr

from embr_api.chat.fakes import FakeAnswerer, FakeChecker, FakeEmbedder, fake_vector
from embr_api.chat.providers import ChatAI, Usage, get_chat_ai
from embr_api.chat.tracing import ChatTrace, create_tracer_provider, get_tracer_provider
from embr_api.core.config import Settings
from tests.conftest import FakeClerk, read_events, run_sql, signed_in

HAIKU = "claude-haiku-5-5"
PAGE_TEXT = "Warm water helps stiff hands every morning."
QUESTION = "What helps stiff hands every morning?"

# Every attribute a trace may carry. Anything else (like the text of a message) is a leak
ALLOWED_KEYS = {
    "langfuse.trace.name",
    "langfuse.trace.metadata.outcome",
    "langfuse.observation.type",
    "gen_ai.request.model",
    "langfuse.observation.usage_details",
    "langfuse.observation.cost_details",
    "langfuse.observation.metadata.category",
    "langfuse.observation.metadata.embedding_tokens",
    "langfuse.observation.metadata.best_distance",
    "langfuse.observation.metadata.chunk_ids",
}


def _settings(**changes: Any) -> Settings:
    return Settings(_env_file=None, **changes)


def _memory() -> tuple[TracerProvider, InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


def _ai() -> ChatAI:
    return ChatAI(FakeEmbedder(), FakeChecker(), FakeAnswerer(), HAIKU, HAIKU)


@pytest.fixture
def library(database_url: str) -> None:
    """One guide page, embedded by the fake embedder, close to QUESTION."""

    async def add() -> None:
        await run_sql(
            database_url,
            "DELETE FROM library_documents WHERE url LIKE 'https://example.org/trace-test/%'",
        )
        rows = await run_sql(
            database_url,
            """
            INSERT INTO library_documents (url, kind, source, title, content_hash)
            VALUES ('https://example.org/trace-test/hands', 'guide', 'NIAMS', 'Hands', 'hash')
            RETURNING id
            """,
        )
        vector = "[" + ",".join(str(value) for value in fake_vector(PAGE_TEXT)) + "]"
        await run_sql(
            database_url,
            """
            INSERT INTO library_chunks
                (document_id, position, heading, text, embedding, embedding_model)
            VALUES (:document_id, 0, 'Mornings', :text, CAST(:embedding AS vector), 'fake-embedder')
            """,
            {"document_id": rows[0][0], "text": PAGE_TEXT, "embedding": vector},
        )

    asyncio.run(add())


def _ask(
    client: TestClient,
    fake_clerk: FakeClerk,
    provider: TracerProvider | None,
    *messages: str,
) -> list[dict[str, Any]]:
    app = cast(FastAPI, client.app)
    app.dependency_overrides[get_chat_ai] = _ai
    app.dependency_overrides[get_tracer_provider] = lambda: provider
    turns = [
        {"role": "user" if number % 2 == 0 else "assistant", "content": message}
        for number, message in enumerate(messages or (QUESTION,))
    ]
    response = client.post("/v1/chat", json={"messages": turns}, headers=signed_in(fake_clerk))
    return read_events(response)


def _by_name(spans: Sequence[ReadableSpan]) -> dict[str, ReadableSpan]:
    return {span.name: span for span in spans}


def _attribute(span: ReadableSpan, key: str) -> Any:
    assert span.attributes is not None
    return span.attributes[key]


# ---- What a trace holds ----


@pytest.mark.usefixtures("library")
def test_one_trace_per_question_with_its_steps(client: TestClient, fake_clerk: FakeClerk) -> None:
    provider, exporter = _memory()

    _ask(client, fake_clerk, provider)

    spans = _by_name(exporter.get_finished_spans())
    assert sorted(spans) == ["answer", "chat", "check", "search"]
    root = spans["chat"]
    assert _attribute(root, "langfuse.trace.name") == "chat"
    assert _attribute(root, "langfuse.trace.metadata.outcome") == "answered"
    for name in ("check", "search", "answer"):
        parent = spans[name].parent
        assert parent is not None
        assert parent.span_id == root.context.span_id
        assert spans[name].context.trace_id == root.context.trace_id

    check = spans["check"]
    assert _attribute(check, "langfuse.observation.type") == "generation"
    assert _attribute(check, "gen_ai.request.model") == HAIKU
    assert _attribute(check, "langfuse.observation.metadata.category") == "ordinary"
    assert json.loads(_attribute(check, "langfuse.observation.usage_details")) == {
        "input": 50,
        "output": 10,
    }
    answer = spans["answer"]
    assert json.loads(_attribute(answer, "langfuse.observation.usage_details")) == {
        "input": 100,
        "output": 20,
    }
    search = spans["search"]
    assert _attribute(search, "langfuse.observation.metadata.embedding_tokens") == 6
    assert 0 <= _attribute(search, "langfuse.observation.metadata.best_distance") < 0.72
    assert _attribute(search, "langfuse.observation.metadata.chunk_ids")


@pytest.mark.usefixtures("library")
def test_a_safety_reply_traces_only_the_check(client: TestClient, fake_clerk: FakeClerk) -> None:
    provider, exporter = _memory()

    _ask(client, fake_clerk, provider, "What dose should I take?")

    spans = _by_name(exporter.get_finished_spans())
    assert sorted(spans) == ["chat", "check"]
    assert _attribute(spans["chat"], "langfuse.trace.metadata.outcome") == "fixed:medical"
    assert _attribute(spans["check"], "langfuse.observation.metadata.category") == (
        "medical_decision"
    )


@pytest.mark.usefixtures("library")
def test_traces_carry_numbers_only(client: TestClient, fake_clerk: FakeClerk) -> None:
    answers = {"condition": "both", "joints": ["knees"], "topics": ["sleep_energy"]}
    saved = client.put("/v1/me/about-you", json=answers, headers=signed_in(fake_clerk))
    assert saved.status_code == 200
    provider, exporter = _memory()
    conversation = ("I had a rough week.", "Sorry to hear that.", QUESTION)

    _ask(client, fake_clerk, provider, *conversation)

    spans = exporter.get_finished_spans()
    attributes = [
        (key, str(value)) for span in spans for key, value in (span.attributes or {}).items()
    ]
    assert {key for key, _ in attributes} <= ALLOWED_KEYS
    private = [*conversation, "rough", "both", "knees", "sleep_energy", "user_test123", "alex@"]
    leaks = [(key, word) for key, value in attributes for word in private if word in value]
    assert leaks == []


def test_cost_comes_from_haikus_prices() -> None:
    provider, exporter = _memory()
    trace = ChatTrace(provider)

    trace.answer(model=HAIKU, usage=Usage(1_000_000, 1_000_000), started_ns=time.time_ns())
    asyncio.run(trace.finish("answered"))

    answer = _by_name(exporter.get_finished_spans())["answer"]
    assert json.loads(_attribute(answer, "langfuse.observation.cost_details")) == {
        "input": 0.1,
        "output": 0.5,
        "total": 0.6,
    }


def test_a_model_without_known_prices_gets_no_cost() -> None:
    provider, exporter = _memory()
    trace = ChatTrace(provider)

    trace.answer(model="fake-answerer", usage=Usage(100, 20), started_ns=time.time_ns())
    asyncio.run(trace.finish("answered"))

    answer = _by_name(exporter.get_finished_spans())["answer"]
    assert "langfuse.observation.cost_details" not in (answer.attributes or {})


# ---- Turning tracing on ----


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"langfuse_secret_key": SecretStr("sk-lf-made-up")},
        {"langfuse_project_id": "made-up-project"},
        {"langfuse_secret_key": SecretStr(""), "langfuse_project_id": "made-up-project"},
    ],
    ids=["neither", "key only", "project only", "empty key"],
)
def test_no_tracing_without_both_langfuse_settings(changes: dict[str, Any]) -> None:
    assert create_tracer_provider(_settings(**changes)) is None


@pytest.fixture
def a_laptops_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An apps/api/.env with Langfuse's settings in it, as on a laptop set up for tracing."""
    (tmp_path / ".env").write_text(
        "EMBR_LANGFUSE_SECRET_KEY=sk-lf-made-up\nEMBR_LANGFUSE_PROJECT_ID=made-up-project\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)


def test_tests_never_send_traces_from_a_laptops_env_file(
    a_laptops_env_file: None, client: TestClient
) -> None:
    assert cast(FastAPI, client.app).state.tracer_provider is None


class _PretendLangfuse(BaseHTTPRequestHandler):
    """Answers every POST with 200, noting its path and headers."""

    received: list[tuple[str, dict[str, str]]] = []

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        headers = {key.lower(): value for key, value in self.headers.items()}
        self.received.append((self.path, headers))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 (the base class's name)
        """Quiet: no request lines in the test output."""


@pytest.fixture
def pretend_langfuse() -> Iterator[tuple[str, list[tuple[str, dict[str, str]]]]]:
    _PretendLangfuse.received = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _PretendLangfuse)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    yield f"http://{host!s}:{port}/api/public/otel/v1/traces", _PretendLangfuse.received
    server.shutdown()


def test_the_exporter_sends_langfuses_headers(
    pretend_langfuse: tuple[str, list[tuple[str, dict[str, str]]]],
) -> None:
    endpoint, received = pretend_langfuse
    settings = _settings(
        langfuse_secret_key=SecretStr("sk-lf-made-up"),
        langfuse_project_id="made-up-project",
        langfuse_otel_endpoint=endpoint,
    )
    provider = create_tracer_provider(settings)
    assert provider is not None
    trace = ChatTrace(provider)

    trace.check(model=HAIKU, category="ordinary", usage=Usage(50, 10), started_ns=time.time_ns())
    asyncio.run(trace.finish("answered"))
    provider.shutdown()

    assert len(received) == 1
    path, headers = received[0]
    assert path == "/api/public/otel/v1/traces"
    assert headers["authorization"] == "Bearer sk-lf-made-up"
    assert headers["langfuse-project-id"] == "made-up-project"
    assert headers["x-langfuse-ingestion-version"] == "4"


# ---- Langfuse down or slow ----


class _BrokenExporter(SpanExporter):
    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        raise RuntimeError("Langfuse is down")


class _HangingExporter(SpanExporter):
    """Waits until the test lets it go (or 30 seconds)."""

    def __init__(self) -> None:
        self.release = threading.Event()

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        self.release.wait(30)
        return SpanExportResult.SUCCESS


class _FlushFails(TracerProvider):
    def force_flush(self, timeout_millis: int = 30000) -> bool:
        raise RuntimeError("couldn't flush")


@pytest.mark.usefixtures("library")
@pytest.mark.parametrize("trouble", ["down", "hangs", "flush fails"])
def test_langfuse_down_or_slow_never_stops_the_answer(
    client: TestClient, fake_clerk: FakeClerk, trouble: str
) -> None:
    hanging = _HangingExporter()
    provider = _FlushFails() if trouble == "flush fails" else TracerProvider()
    exporter = hanging if trouble == "hangs" else _BrokenExporter()
    provider.add_span_processor(BatchSpanProcessor(exporter))
    try:
        started = time.monotonic()
        events = _ask(client, fake_clerk, provider)
        took = time.monotonic() - started
    finally:
        hanging.release.set()

    assert [event["type"] for event in events] == ["remaining", "text", "text", "sources", "done"]
    # Sending waits at most 2 seconds after `done`
    assert took < 4
