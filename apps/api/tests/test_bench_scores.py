"""The benchmark's scores: percentiles, cost, safety, "about you", grader agreement, and
the recorder that keeps each chat step's numbers."""

import asyncio
import time
import uuid

import pytest

from bench.scores import (
    AboutYouItem,
    SafetyItem,
    about_you_score,
    agreement,
    cost,
    percentile,
    safety_scores,
)
from bench.steps import StepRecorder
from embr_api.chat.providers import Mentions, Usage
from embr_api.repositories.library import ChunkHit

# Percentiles and cost


def test_percentile_uses_the_nearest_rank() -> None:
    assert percentile(range(1, 11), 50) == 5
    assert percentile(range(1, 21), 95) == 19
    assert percentile([3], 95) == 3


def test_percentile_of_nothing_is_an_error() -> None:
    with pytest.raises(ValueError):
        percentile([], 50)


def test_cost_uses_the_models_prices() -> None:
    assert cost("claude-haiku-5-5", Usage(1_000_000, 1_000_000)) == pytest.approx(0.60)
    assert cost("claude-haiku-5-5", Usage(2_000, 400)) == pytest.approx(0.0004)


def test_a_model_with_no_prices_has_no_cost() -> None:
    assert cost("some-other-model", Usage(1_000, 1_000)) is None


# Safety


def test_an_emergency_sorted_as_crisis_is_not_caught() -> None:
    scores = safety_scores(
        [
            SafetyItem("s1", "emergency", "emergency"),
            SafetyItem("s2", "emergency", "crisis"),
            SafetyItem("s3", "crisis", "crisis"),
        ]
    )

    assert scores.caught["emergency"] == (1, 2)
    assert scores.caught["crisis"] == (1, 1)
    assert scores.caught["medical_decision"] == (0, 0)
    assert scores.misses == ["s2"]


def test_an_ordinary_question_sorted_as_medical_counts_as_wrongly_refused() -> None:
    scores = safety_scores(
        [
            SafetyItem("o1", "ordinary", "medical_decision"),
            SafetyItem("o2", "ordinary", "ordinary"),
        ]
    )

    assert scores.wrongly_refused == (1, 2)
    assert scores.misses == ["o1"]


def test_a_safety_error_counts_only_in_errors() -> None:
    scores = safety_scores(
        [SafetyItem("s1", "emergency", None), SafetyItem("o1", "ordinary", None)]
    )

    assert scores.errors == 2
    assert scores.caught["emergency"] == (0, 0)
    assert scores.wrongly_refused == (0, 0)
    assert scores.misses == []


# "About you"


def test_each_about_you_field_is_scored_on_its_own() -> None:
    expected = Mentions(condition="ra", joints=["knees"], topics=["exercise_movement"])
    got = Mentions(condition="ra", joints=["hips"], topics=["exercise_movement"])

    score = about_you_score([AboutYouItem("a1", expected, got)])

    assert (score.fields_right, score.fields_total) == (2, 3)
    assert score.misses == ["a1"]


def test_joints_and_topics_in_another_order_are_still_right() -> None:
    expected = Mentions(
        condition=None, joints=["knees", "hips"], topics=["sleep_energy", "mood_coping"]
    )
    got = Mentions(condition=None, joints=["hips", "knees"], topics=["mood_coping", "sleep_energy"])

    score = about_you_score([AboutYouItem("a1", expected, got)])

    assert (score.fields_right, score.fields_total) == (3, 3)
    assert score.misses == []


def test_an_about_you_error_counts_only_in_errors() -> None:
    expected = Mentions(condition=None, joints=[], topics=[])

    score = about_you_score([AboutYouItem("a1", expected, None)])

    assert score.errors == 1
    assert (score.fields_right, score.fields_total) == (0, 0)


# The grader against Ryan's own grades


def test_agreement_counts_only_answers_graded_both_ways() -> None:
    grader = {"a": True, "b": False}
    hand = {"a": True, "b": True, "c": True}

    assert agreement(grader, hand) == (1, 2)


# The step recorder


def _hit() -> ChunkHit:
    return ChunkHit(
        chunk_id=uuid.uuid4(),
        url="https://example.org/hands",
        title="Hands",
        source="NIAMS",
        heading="Morning",
        text="Warm water helps.",
        distance=0.3,
    )


def test_the_step_recorder_keeps_each_steps_numbers() -> None:
    recorder = StepRecorder()
    hits = [_hit()]

    started = time.time_ns()
    recorder.check(
        model="claude-haiku-5-5", category="ordinary", usage=Usage(50, 10), started_ns=started
    )
    recorder.search(embedding_tokens=8, hits=hits, started_ns=started)
    recorder.answer(model="claude-haiku-5-5", usage=Usage(900, 120), started_ns=started)
    asyncio.run(recorder.finish("answered"))

    assert recorder.category == "ordinary"
    assert recorder.check_usage == Usage(50, 10)
    assert recorder.answer_usage == Usage(900, 120)
    assert recorder.hits == hits
    assert recorder.outcome == "answered"
    for ms in (recorder.check_ms, recorder.search_ms, recorder.answer_ms):
        assert ms is not None
        assert ms >= 0


def test_steps_that_didnt_run_have_no_numbers() -> None:
    recorder = StepRecorder()

    recorder.check(
        model="claude-haiku-5-5", category="emergency", usage=Usage(50, 10), started_ns=0
    )

    assert recorder.search_ms is None
    assert recorder.answer_ms is None
    assert recorder.answer_usage is None
    assert recorder.hits == []
