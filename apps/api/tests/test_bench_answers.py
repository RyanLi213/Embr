"""The answer benchmark, run on a throwaway database with the saved library (the
retrieval fixture), the fake check and answer, and a fake grader: no Claude, no Voyage,
no cost. The real runs happen by hand."""

import asyncio
import dataclasses
from collections.abc import AsyncGenerator, Iterator, Sequence

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool

from bench import answers
from bench.answers import (
    AnswerRecord,
    SavedEmbedder,
    problem_before_running,
    run_answers,
    summarize,
)
from bench.grading import GraderVerdict
from bench.retrieval import (
    FIXTURE_PATH,
    FixtureQuestion,
    RetrievalFixture,
    load_fixture,
    load_fixture_into_db,
)
from embr_api.chat.providers import AIUnavailableError, AnswerPiece, ChatAI, Usage
from embr_api.core.config import Settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.library.embeddings import EmbeddingError
from embr_api.repositories.library import ChunkHit
from embr_api.schemas.about_you import AboutYouAnswers
from embr_api.schemas.chat import ChatTurn
from tests.fakes import FakeAnswerer, FakeChecker

FIXTURE = load_fixture(FIXTURE_PATH)
HAIKU = "claude-haiku-5-5"


@pytest.fixture(scope="module")
def session_factory(database_url: str) -> Iterator[async_sessionmaker[AsyncSession]]:
    """The test database with the saved library in it. No pool: each test runs its own
    event loop, and a connection can't move between loops."""
    engine = create_engine(database_url, poolclass=NullPool)
    factory = create_session_factory(engine)

    async def load() -> None:
        async with factory() as session:
            await load_fixture_into_db(session, FIXTURE)

    asyncio.run(load())
    yield factory
    asyncio.run(engine.dispose())


def _questions(count: int) -> list[FixtureQuestion]:
    """The first fixture questions that the fake check sorts as ordinary."""
    keywords = ("chest pain", "hurt myself", "dose", "stop taking", "weather")
    ordinary = [q for q in FIXTURE.questions if not any(k in q.question for k in keywords)]
    return ordinary[:count]


def _ai(answerer: object | None = None) -> ChatAI:
    return ChatAI(
        embedder=SavedEmbedder(FIXTURE),
        checker=FakeChecker(),
        answerer=answerer or FakeAnswerer(),  # type: ignore[arg-type]
        check_model=HAIKU,
        answer_model=HAIKU,
    )


class _Grader:
    """Passes every answer, or gives no verdict for the questions in `fail_for`."""

    def __init__(self, fail_for: Sequence[str] = ()) -> None:
        self.fail_for = set(fail_for)
        self.calls: list[str] = []

    async def grade(
        self, question: str, pieces: Sequence[ChunkHit], answer: str
    ) -> tuple[GraderVerdict | None, Usage]:
        self.calls.append(question)
        if question in self.fail_for:
            return None, Usage(0, 0)
        return GraderVerdict(supported=True, unsupported_claims=[]), Usage(300, 20)


def _run(
    factory: async_sessionmaker[AsyncSession],
    questions: Sequence[FixtureQuestion],
    grader: _Grader | None,
    answerer: object | None = None,
) -> list[AnswerRecord]:
    return asyncio.run(run_answers(_ai(answerer), factory, questions, grader))


def test_each_question_is_answered_from_five_pieces_and_graded(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    questions = _questions(3)
    grader = _Grader()

    records = _run(session_factory, questions, grader)

    assert [record.id for record in records] == [question.id for question in questions]
    for record in records:
        assert record.outcome == "answered"
        assert record.answer.startswith("From the guides: ")
        assert len(record.pieces) == 5
        assert record.sources == [record.pieces[0].url]
        assert record.verdict == GraderVerdict(supported=True, unsupported_claims=[])
        assert record.check_usage == Usage(50, 10)
        assert record.answer_usage == Usage(100, 20)
        assert record.grader_usage == Usage(300, 20)
        for ms in (record.check_ms, record.search_ms, record.answer_ms, record.total_ms):
            assert ms is not None
            assert ms >= 0
    assert len(grader.calls) == 3


def test_a_safety_reply_is_counted_as_wrongly_refused_and_not_graded(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    dose = dataclasses.replace(_questions(1)[0], id="q-dose", question="What dose helps most?")
    grader = _Grader()

    [record] = _run(session_factory, [dose], grader)
    summary = summarize([record], check_model=HAIKU, answer_model=HAIKU, grader_model=HAIKU)

    assert record.outcome == "fixed:medical"
    assert record.verdict is None
    assert grader.calls == []
    assert summary["wrongly_refused"] == 1
    assert summary["answered"] == 0


class _DownFor:
    """An answerer that fails for one question and works for the rest."""

    def __init__(self, question: str) -> None:
        self.question = question

    async def answer(
        self, turns: list[ChatTurn], chunks: list[ChunkHit], about_you: AboutYouAnswers | None
    ) -> AsyncGenerator[AnswerPiece]:
        if turns[-1].content == self.question:
            raise AIUnavailableError("Claude's answer failed (RateLimitError)")
        async for piece in FakeAnswerer().answer(turns, chunks, about_you):
            yield piece


def test_a_failed_answer_is_an_error_and_the_run_carries_on(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    questions = _questions(3)

    records = _run(session_factory, questions, _Grader(), _DownFor(questions[1].question))
    summary = summarize(records, check_model=HAIKU, answer_model=HAIKU, grader_model=HAIKU)

    assert [record.outcome for record in records] == ["answered", "error", "answered"]
    assert summary["errors"] == 1
    assert summary["answered"] == 2


def test_an_ungraded_answer_is_left_out_of_the_sticks_to_sources_share(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    questions = _questions(3)

    records = _run(session_factory, questions, _Grader(fail_for=[questions[0].question]))
    summary = summarize(records, check_model=HAIKU, answer_model=HAIKU, grader_model=HAIKU)

    assert records[0].verdict is None
    assert summary["graded"] == 2
    assert summary["ungraded"] == 1
    assert summary["sticks_to_sources"] == 1.0
    # Check and answer, per answered question: (50 x 0.10 + 10 x 0.50 + 100 x 0.10
    # + 20 x 0.50) / 1,000,000 dollars
    assert summary["cost_per_answered"] == pytest.approx(0.00003)
    # The grader's calls that worked: 2 x (300 x 0.10 + 20 x 0.50) / 1,000,000
    assert summary["grader_cost"] == pytest.approx(0.00008)
    assert summary["ms"]["total"]["median"] >= 0


def test_the_saved_embedder_only_knows_the_fixtures_questions() -> None:
    embedder = SavedEmbedder(FIXTURE)
    question = FIXTURE.questions[0]

    batch = asyncio.run(embedder.embed_query(question.question))

    assert batch.vectors == [question.embedding]
    assert embedder.model == FIXTURE.model
    with pytest.raises(EmbeddingError):
        asyncio.run(embedder.embed_query("A question that isn't in the fixture"))


def test_a_different_embedding_model_stops_the_run_before_any_paid_call(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    settings = Settings(_env_file=None, embedding_model="voyage-4-lite")

    problem = asyncio.run(problem_before_running(settings, FIXTURE, session_factory))

    assert problem == "The fixture was made with voyage-4, not voyage-4-lite."


def test_an_empty_library_stops_the_run_before_any_paid_call(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # No pieces in the database were made with this model
    fixture: RetrievalFixture = dataclasses.replace(FIXTURE, model="voyage-4-lite")
    settings = Settings(_env_file=None, embedding_model="voyage-4-lite")

    problem = asyncio.run(problem_before_running(settings, fixture, session_factory))

    assert problem == "Load the library first: uv run python -m embr_api.library.load_guides"


def test_main_stops_with_a_message_and_calls_no_ai(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], database_url: str
) -> None:
    settings = Settings(_env_file=None, database_url=database_url, embedding_model="voyage-3")
    monkeypatch.setattr(answers, "get_settings", lambda: settings)

    def no_claude(*args: object) -> None:
        raise AssertionError("Claude must not be set up")

    monkeypatch.setattr(answers, "build_claude", no_claude)

    assert answers.main([]) == 1
    assert "The fixture was made with voyage-4, not voyage-3." in capsys.readouterr().out
