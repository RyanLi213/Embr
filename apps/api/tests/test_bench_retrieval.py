"""The retrieval benchmark's scores: recall at k, and reciprocal rank.

Each search result is a (page address, section heading) pair. A question can have
more than one right answer; finding any of them counts.
"""

from bench.make_fixtures import bad_labels
from bench.retrieval import recall_at_k, reciprocal_rank

A = ("https://example.org/a", "Overview")
B = ("https://example.org/b", "Symptoms")
C = ("https://example.org/c", "Treatment")
D = ("https://example.org/d", "Causes")


def test_recall_counts_a_hit_in_the_top_k() -> None:
    assert recall_at_k([A, B, C], {C}, k=3) == 1.0


def test_recall_misses_beyond_k() -> None:
    assert recall_at_k([A, B, C], {C}, k=2) == 0.0


def test_reciprocal_rank_of_third_place_is_a_third() -> None:
    assert reciprocal_rank([A, B, C], {C}) == 1 / 3


def test_reciprocal_rank_is_zero_past_the_cutoff() -> None:
    assert reciprocal_rank([A, B, C], {C}, cutoff=2) == 0.0


def test_any_listed_answer_counts() -> None:
    ranked = [A, B, C, D]

    assert recall_at_k(ranked, {D, B}, k=2) == 1.0
    assert reciprocal_rank(ranked, {D, B}) == 1 / 2


def test_every_piece_counts_as_a_place_even_from_the_same_section() -> None:
    assert reciprocal_rank([A, A, B], {B}) == 1 / 3


def test_labels_missing_from_the_library_are_found() -> None:
    questions = [
        {"id": "q001", "answers": [list(A)]},
        {"id": "q002", "answers": [list(B), ["https://example.org/a", "Old heading"]]},
    ]

    assert bad_labels(questions, library={A, B}) == [
        ("q002", ("https://example.org/a", "Old heading"))
    ]
