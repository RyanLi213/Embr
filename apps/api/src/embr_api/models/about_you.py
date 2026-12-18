"""The `about_you` table: what a person tells Ask Embr about themselves, so it can point
them to what fits. One row per person, picked from fixed lists (never free text)."""

import datetime as dt
import uuid

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Text, func
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from embr_api.models.base import Base

# The answers each field can hold, in the order screens list them. Lists are saved in this order
CONDITIONS = ("ra", "oa", "both", "other", "not_sure")
JOINTS = (
    "hands_wrists",
    "knees",
    "hips",
    "back_neck",
    "feet_ankles",
    "shoulders",
    "elbows",
)
TOPICS = (
    "gadgets_tools",
    "exercise_movement",
    "research_news",
    "sleep_energy",
    "work_travel",
    "mood_coping",
)


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


class AboutYou(Base):
    __tablename__ = "about_you"
    __table_args__ = (
        # A second safety net behind the API's own checks: only known answers
        CheckConstraint(f"condition IN ({_quoted(CONDITIONS)})", name="about_you_condition_check"),
        CheckConstraint(
            f"joints <@ ARRAY[{_quoted(JOINTS)}]::text[]", name="about_you_joints_check"
        ),
        CheckConstraint(
            f"topics <@ ARRAY[{_quoted(TOPICS)}]::text[]", name="about_you_topics_check"
        ),
    )

    # Whose answers they are. Being the key, a person can have only one row.
    # Deleting the person deletes their answers too
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Which arthritis they have (exactly one)
    condition: Mapped[str] = mapped_column(Text)
    # The joints that bother them, and what they'd like to hear about (any number, maybe none)
    joints: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sql_text("'{}'"))
    topics: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sql_text("'{}'"))
    # When they were first saved, and the last time they changed
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
