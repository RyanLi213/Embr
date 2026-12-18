"""The answer benchmark: asks Ask Embr every retrieval test question, through the same
code the chat uses (`services.chat.reply`), then has the grader check each answer
against the guide pieces it was written from.

Search uses the local library and the questions' saved embeddings from the retrieval
fixture, so no Voyage calls are made. Every question is ordinary (about living with
arthritis), so a safety reply counts as **wrongly refused**. Scores:

- **Answered**, **"not in the guides"**, **wrongly refused** and **errors**, counted
  apart. Only answered questions are graded.
- **Sticks to sources:** the share of graded answers whose every claim the pieces back.
  Answers the grader couldn't grade are left out of the share and counted as ungraded.
- **Cost** per answered question (the check and the answer) and the grader's cost.
- **Time:** median and p95 of each step, and of whole answered questions.

Run by hand against the local library (needs EMBR_ANTHROPIC_API_KEY in .env; about
$0.25 for all 159 questions with Haiku):

    uv run python -m bench.answers --limit 5
    uv run python -m bench.answers
    uv run python -m bench.answers --answer-model claude-sonnet-5-5 --effort medium
"""

import argparse
import asyncio
import datetime as dt
import statistics
import time
from collections.abc import Sequence
from contextlib import aclosing
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bench.grading import Grader, GraderVerdict, SourcesGrader
from bench.retrieval import FIXTURE_PATH, FixtureQuestion, RetrievalFixture, load_fixture
from bench.runs import (
    EFFORTS,
    anthropic_client,
    build_claude,
    git_commit,
    results_path,
    write_results,
)
from bench.scores import cost, percentile
from bench.steps import StepRecorder
from embr_api.chat.providers import ChatAI, Usage
from embr_api.core.config import Settings, get_settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.library.embeddings import EmbeddingBatch, EmbeddingError
from embr_api.models.library import LibraryChunk
from embr_api.repositories.chat_questions import QuestionCount
from embr_api.schemas.chat import ChatError, ChatFixed, ChatSources, ChatText, ChatTurn
from embr_api.services.chat import reply

# Every benchmark question is allowed: the daily limit isn't what's being measured
ALLOWED = QuestionCount(allowed=True, left=29, retry_in_hours=None)
GRADER_MODEL = "claude-haiku-5-5"
LOAD_THE_LIBRARY = "Load the library first: uv run python -m embr_api.library.load_guides"


class SavedEmbedder:
    """Plays Voyage with the fixture's saved question embeddings: free, and the same
    numbers every run. Any other text is an error."""

    def __init__(self, fixture: RetrievalFixture) -> None:
        self.model = fixture.model
        self._vectors = {question.question: question.embedding for question in fixture.questions}

    async def embed_query(self, text: str) -> EmbeddingBatch:
        if text not in self._vectors:
            raise EmbeddingError("Not one of the fixture's questions")
        return EmbeddingBatch([self._vectors[text]], tokens=0)

    async def embed_queries(self, texts: Sequence[str]) -> EmbeddingBatch:
        raise EmbeddingError("The answer benchmark only embeds one question at a time")

    async def embed_documents(self, texts: Sequence[str]) -> EmbeddingBatch:
        raise EmbeddingError("The answer benchmark never embeds documents")


class PieceRecord(BaseModel):
    url: str
    title: str
    heading: str
    text: str
    distance: float


class AnswerRecord(BaseModel):
    id: str
    question: str
    # "answered", "fixed:<reason>" or "error"
    outcome: str
    answer: str
    # The pieces the answer was written from (search's top 5)
    pieces: list[PieceRecord]
    # The pages the answer cited
    sources: list[str]
    check_ms: float | None
    search_ms: float | None
    answer_ms: float | None
    total_ms: float
    check_usage: Usage | None
    answer_usage: Usage | None
    # None when not graded: not answered, grading off, or the grader gave no verdict
    verdict: GraderVerdict | None
    grader_usage: Usage | None


async def problem_before_running(
    settings: Settings,
    fixture: RetrievalFixture,
    session_factory: async_sessionmaker[AsyncSession],
) -> str | None:
    """What stops the run before any paid call, or None. The saved question embeddings
    only match a library made with the same embedding model."""
    if settings.embedding_model != fixture.model:
        return f"The fixture was made with {fixture.model}, not {settings.embedding_model}."
    async with session_factory() as session:
        pieces = await session.scalar(
            select(func.count())
            .select_from(LibraryChunk)
            .where(LibraryChunk.embedding_model == fixture.model)
        )
    return LOAD_THE_LIBRARY if not pieces else None


async def _answer_one(
    ai: ChatAI,
    session_factory: async_sessionmaker[AsyncSession],
    question: FixtureQuestion,
    grader: Grader | None,
) -> AnswerRecord:
    recorder = StepRecorder()
    parts: list[str] = []
    sources: list[str] = []
    outcome = "answered"
    started = time.perf_counter()
    steps = reply(
        session_factory=session_factory,
        ai=ai,
        turns=[ChatTurn(role="user", content=question.question)],
        count=ALLOWED,
        about_you=None,
        trace=recorder,
    )
    async with aclosing(steps) as events:
        async for event in events:
            if isinstance(event, ChatText):
                parts.append(event.text)
            elif isinstance(event, ChatSources):
                sources = [source.url for source in event.sources]
            elif isinstance(event, ChatFixed):
                outcome = f"fixed:{event.reason}"
            elif isinstance(event, ChatError):
                outcome = "error"
    total_ms = (time.perf_counter() - started) * 1000
    answer = "".join(parts)

    verdict: GraderVerdict | None = None
    grader_usage: Usage | None = None
    if grader is not None and outcome == "answered":
        verdict, grader_usage = await grader.grade(question.question, recorder.hits, answer)

    return AnswerRecord(
        id=question.id,
        question=question.question,
        outcome=outcome,
        answer=answer,
        pieces=[
            PieceRecord(
                url=hit.url,
                title=hit.title,
                heading=hit.heading,
                text=hit.text,
                distance=hit.distance,
            )
            for hit in recorder.hits
        ],
        sources=sources,
        check_ms=recorder.check_ms,
        search_ms=recorder.search_ms,
        answer_ms=recorder.answer_ms,
        total_ms=total_ms,
        check_usage=recorder.check_usage,
        answer_usage=recorder.answer_usage,
        verdict=verdict,
        grader_usage=grader_usage,
    )


async def run_answers(
    ai: ChatAI,
    session_factory: async_sessionmaker[AsyncSession],
    questions: Sequence[FixtureQuestion],
    grader: Grader | None,
    concurrency: int = 3,
) -> list[AnswerRecord]:
    """Answers (and grades) every question, a few at a time, in the order given. A
    failure (down, rate limited, refused) is an "error" and the run carries on."""
    gate = asyncio.Semaphore(concurrency)

    async def one(question: FixtureQuestion) -> AnswerRecord:
        async with gate:
            return await _answer_one(ai, session_factory, question, grader)

    return list(await asyncio.gather(*(one(question) for question in questions)))


def _cost_of(model: str, usages: Sequence[Usage | None]) -> float | None:
    """What these calls cost together, or None for a model with no prices listed."""
    costs = [cost(model, usage) for usage in usages if usage is not None]
    if None in costs:
        return None
    return sum(c for c in costs if c is not None)


def _times(values: Sequence[float | None]) -> dict[str, float] | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return {"median": statistics.median(present), "p95": percentile(present, 95)}


def summarize(
    records: Sequence[AnswerRecord],
    *,
    check_model: str,
    answer_model: str,
    grader_model: str | None,
) -> dict[str, Any]:
    """The run's scores, cost and times (explained at the top of this file)."""
    answered = [record for record in records if record.outcome == "answered"]
    graded = [record for record in answered if record.verdict is not None]
    supported = sum(1 for record in graded if record.verdict and record.verdict.supported)
    fixed = [record.outcome.removeprefix("fixed:") for record in records]

    check_cost = _cost_of(check_model, [record.check_usage for record in answered])
    answer_cost = _cost_of(answer_model, [record.answer_usage for record in answered])
    cost_per_answered = (
        (check_cost + answer_cost) / len(answered)
        if answered and check_cost is not None and answer_cost is not None
        else None
    )
    grader_cost = (
        _cost_of(grader_model, [record.grader_usage for record in records])
        if grader_model
        else None
    )
    return {
        "questions": len(records),
        "answered": len(answered),
        "not_in_guides": fixed.count("not_in_guides"),
        "wrongly_refused": sum(
            1
            for record in records
            if record.outcome.startswith("fixed:") and record.outcome != "fixed:not_in_guides"
        ),
        "errors": sum(1 for record in records if record.outcome == "error"),
        "graded": len(graded),
        "supported": supported,
        "ungraded": len(answered) - len(graded),
        "sticks_to_sources": supported / len(graded) if graded else None,
        "cost_per_answered": cost_per_answered,
        "grader_cost": grader_cost,
        "ms": {
            "check": _times([record.check_ms for record in records]),
            "search": _times([record.search_ms for record in records]),
            "answer": _times([record.answer_ms for record in records]),
            # Whole questions, answered ones only (a fixed reply skips most steps)
            "total": _times([record.total_ms for record in answered]),
        },
    }


def _print_summary(summary: dict[str, Any], records: Sequence[AnswerRecord]) -> None:
    print(f"  Answered: {summary['answered']} of {summary['questions']}")
    print(f'  "Not in the guides": {summary["not_in_guides"]}')
    print(f"  Wrongly refused (a safety reply): {summary['wrongly_refused']}")
    print(f"  Errors: {summary['errors']}")
    if summary["sticks_to_sources"] is not None:
        print(
            f"  Sticks to sources: {summary['supported']} of {summary['graded']} graded "
            f"({summary['sticks_to_sources']:.1%}), ungraded: {summary['ungraded']}"
        )
    if summary["cost_per_answered"] is not None:
        print(f"  Cost per answered question: ${summary['cost_per_answered']:.5f}")
    if summary["grader_cost"] is not None:
        print(f"  Grader's cost: ${summary['grader_cost']:.4f} in all")
    for step, times in summary["ms"].items():
        if times is not None:
            print(
                f"  {step.capitalize()} time: median {times['median']:,.0f} ms, "
                f"p95 {times['p95']:,.0f} ms"
            )
    unsupported = [r for r in records if r.verdict is not None and not r.verdict.supported]
    if unsupported:
        print("  Answers with unbacked claims:")
    for record in unsupported:
        claims = "; ".join(record.verdict.unsupported_claims) if record.verdict else ""
        print(f"    {record.id}: {record.question} ({claims})")
    for record in records:
        if record.outcome not in ("answered", "fixed:not_in_guides"):
            print(f"    {record.id} got {record.outcome}: {record.question}")


async def _run(settings: Settings, fixture: RetrievalFixture, args: argparse.Namespace) -> int:
    engine = create_engine(settings.database_url)
    try:
        session_factory = create_session_factory(engine)
        problem = await problem_before_running(settings, fixture, session_factory)
        if problem is not None:
            print(problem)
            return 1

        checker, _ = build_claude(settings, args.check_model, args.effort)
        _, answerer = build_claude(settings, args.answer_model, args.effort)
        grader = None if args.no_grade else SourcesGrader(anthropic_client(settings), GRADER_MODEL)
        ai = ChatAI(SavedEmbedder(fixture), checker, answerer, args.check_model, args.answer_model)
        questions = fixture.questions[: args.limit] if args.limit else fixture.questions

        print(f"Answering {len(questions)} questions with {args.answer_model} ...")
        records = await run_answers(ai, session_factory, questions, grader)
        summary = summarize(
            records,
            check_model=args.check_model,
            answer_model=args.answer_model,
            grader_model=None if args.no_grade else GRADER_MODEL,
        )
    finally:
        await engine.dispose()

    today = dt.date.today()
    path = results_path("answers", args.answer_model, args.effort, today)
    write_results(
        path,
        {
            "kind": "answers",
            "date": today.isoformat(),
            "commit": git_commit(),
            "check_model": args.check_model,
            "answer_model": args.answer_model,
            "grader_model": None if args.no_grade else GRADER_MODEL,
            "effort": args.effort,
            "summary": summary,
            "records": [record.model_dump(mode="json") for record in records],
            # Ryan's own grades, added by grade_by_hand.py
            "hand_grades": {},
        },
    )
    print(f"Answers ({args.answer_model}, effort {args.effort})")
    _print_summary(summary, records)
    print(f"Saved: {path}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--answer-model", default=settings.answer_model)
    parser.add_argument("--check-model", default=settings.check_model)
    parser.add_argument("--effort", default="low", choices=EFFORTS)
    parser.add_argument("--limit", type=int, default=None, help="only the first N questions")
    parser.add_argument("--no-grade", action="store_true", help="skip the grader")
    args = parser.parse_args(argv)
    return asyncio.run(_run(settings, load_fixture(FIXTURE_PATH), args))


if __name__ == "__main__":
    raise SystemExit(main())
