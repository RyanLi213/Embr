"""The embedding comparison's maths: ranking pieces by closeness, and scoring a model's
vectors the way the retrieval benchmark scores search."""

import pytest

from bench.embeddings import rank, score_vectors
from bench.retrieval import FixtureChunk, FixtureQuestion, RetrievalFixture


def test_rank_puts_the_closest_piece_first_whatever_the_lengths() -> None:
    labels = [("a", "1"), ("b", "2"), ("c", "3")]
    # "b" points the same way as the question but is much longer; "a" is short but off
    pieces = [[0.1, 0.1], [50.0, 0.0], [0.0, 2.0]]

    assert rank([1.0, 0.0], pieces, labels) == [("b", "2"), ("a", "1"), ("c", "3")]


def test_rank_keeps_only_the_top_ones() -> None:
    labels = [("a", "1"), ("b", "2"), ("c", "3")]
    pieces = [[1.0, 0.0], [0.7, 0.7], [0.0, 1.0]]

    assert rank([1.0, 0.0], pieces, labels, limit=2) == [("a", "1"), ("b", "2")]


def _chunk(url: str, heading: str) -> FixtureChunk:
    return FixtureChunk(
        url=url, title="T", source="NIAMS", heading=heading, position=0, text="x", embedding=[]
    )


def _question(question_id: str, answer: tuple[str, str]) -> FixtureQuestion:
    return FixtureQuestion(id=question_id, question=question_id, answers=(answer,), embedding=[])


def test_score_vectors_gives_recall_and_mrr() -> None:
    fixture = RetrievalFixture(
        model="test",
        dimensions=2,
        chunks=(_chunk("a", "1"), _chunk("b", "2"), _chunk("c", "3")),
        questions=(
            _question("q1", ("a", "1")),
            _question("q2", ("b", "2")),
            _question("q3", ("c", "3")),
        ),
    )
    pieces = [[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0]]
    questions = [
        [1.0, 0.1],  # q1: its piece first, reciprocal rank 1
        [0.9, 0.5],  # q2: its piece second (after "a"), reciprocal rank 1/2
        [0.0, 1.0],  # q3: its piece last of 3 (after "b", then "a"), reciprocal rank 1/3
    ]

    scores = score_vectors(questions, pieces, fixture)

    assert scores.questions == 3
    # Every right piece is in the top 5 (there are only 3 pieces)
    assert scores.recall_at_5 == 1.0
    assert scores.mrr_at_10 == pytest.approx((1 + 1 / 2 + 1 / 3) / 3)
    assert scores.misses == ()
