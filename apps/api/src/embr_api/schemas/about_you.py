"""Shapes of the "about you" answers the API takes in and sends back, with their rules.

Every answer is picked from a fixed list (never free text), so nothing personal beyond
the picks can be saved. The lists match the database's (`models/about_you.py`) and the
website's (`apps/web/src/lib/about-you.ts`).
"""

import datetime as dt
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict

from embr_api.models.about_you import JOINTS, TOPICS

# Python's type checker needs the values written out; a test checks they match the
# database's lists
Condition = Literal["ra", "oa", "both", "other", "not_sure"]
Joint = Literal["hands_wrists", "knees", "hips", "back_neck", "feet_ankles", "shoulders", "elbows"]
Topic = Literal[
    "gadgets_tools",
    "exercise_movement",
    "research_news",
    "sleep_energy",
    "work_travel",
    "mood_coping",
]


def _in_fixed_order(order: tuple[str, ...]) -> AfterValidator:
    """Refuses a value picked twice, then sorts the picks into the order screens list them,
    so the same picks are always saved and sent back the same way."""

    def check[T: str](values: list[T]) -> list[T]:
        if len(values) != len(set(values)):
            raise ValueError("each value can only be picked once")
        return sorted(values, key=order.index)

    return AfterValidator(check)


class AboutYouAnswers(BaseModel):
    """What a person tells Ask Embr about themselves, as the website sends it."""

    # Anything else (like someone else's user ID) is refused, not ignored. Strict, so a
    # single text like "knees" is not quietly turned into a list
    model_config = ConfigDict(extra="forbid", strict=True)

    # Which arthritis they have (exactly one)
    condition: Condition
    # The joints that bother them most, and what they'd like to hear about. May be empty
    joints: Annotated[list[Joint], _in_fixed_order(JOINTS)]
    topics: Annotated[list[Topic], _in_fixed_order(TOPICS)]


class AboutYouResponse(AboutYouAnswers):
    """Someone's saved answers, as the API sends them back."""

    model_config = ConfigDict(from_attributes=True)

    # When they last changed
    updated_at: dt.datetime
