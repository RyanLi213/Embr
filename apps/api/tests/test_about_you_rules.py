"""The rules for "about you" answers sent to the API (unit tests: no API, no database)."""

from typing import Any, get_args

import pytest
from pydantic import ValidationError

from embr_api.models.about_you import CONDITIONS, JOINTS, TOPICS
from embr_api.schemas.about_you import AboutYouAnswers, Condition, Joint, Topic

GOOD: dict[str, Any] = {
    "condition": "ra",
    "joints": ["hands_wrists", "knees"],
    "topics": ["gadgets_tools"],
}


def _answers(**changes: Any) -> AboutYouAnswers:
    return AboutYouAnswers.model_validate({**GOOD, **changes})


def test_good_answers_are_accepted() -> None:
    answers = _answers()

    assert answers.condition == "ra"
    assert answers.joints == ["hands_wrists", "knees"]
    assert answers.topics == ["gadgets_tools"]


def test_empty_joints_and_topics_are_allowed() -> None:
    answers = _answers(joints=[], topics=[])

    assert answers.joints == []
    assert answers.topics == []


def test_condition_is_required() -> None:
    with pytest.raises(ValidationError):
        AboutYouAnswers.model_validate({"joints": [], "topics": []})


@pytest.mark.parametrize(
    "changes",
    [{"condition": "lupus"}, {"joints": ["toes"]}, {"topics": ["diet"]}],
)
def test_unknown_values_are_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _answers(**changes)


@pytest.mark.parametrize(
    "changes",
    [{"joints": ["knees", "knees"]}, {"topics": ["research_news", "research_news"]}],
)
def test_the_same_value_twice_is_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="picked once"):
        _answers(**changes)


@pytest.mark.parametrize("changes", [{"joints": "knees"}, {"condition": 1}, {"topics": None}])
def test_wrong_types_are_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _answers(**changes)


def test_nothing_extra_is_accepted() -> None:
    with pytest.raises(ValidationError):
        _answers(user_id="someone-else")


def test_lists_come_back_in_the_fixed_order() -> None:
    answers = _answers(
        joints=["elbows", "knees", "hands_wrists"], topics=["mood_coping", "gadgets_tools"]
    )

    assert answers.joints == ["hands_wrists", "knees", "elbows"]
    assert answers.topics == ["gadgets_tools", "mood_coping"]


def test_the_lists_match_the_database() -> None:
    assert get_args(Condition) == CONDITIONS
    assert get_args(Joint) == JOINTS
    assert get_args(Topic) == TOPICS
