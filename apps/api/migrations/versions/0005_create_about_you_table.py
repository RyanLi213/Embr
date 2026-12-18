"""Create the about_you table.

What a person tells Ask Embr about themselves, so it can point them to what
fits: which arthritis they have, the joints that bother them, and the topics
they'd like to hear about. Answers come from fixed lists, never free text, and
the database refuses anything not on them. The person's id is the key, so each
person has at most one row, and it's deleted with them.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The same lists as models/about_you.py, copied so this migration never changes
CONDITIONS = ("ra", "oa", "both", "other", "not_sure")
JOINTS = ("hands_wrists", "knees", "hips", "back_neck", "feet_ankles", "shoulders", "elbows")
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


def upgrade() -> None:
    op.create_table(
        "about_you",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("condition", sa.Text(), nullable=False),
        *(
            sa.Column(
                name, postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
            )
            for name in ("joints", "topics")
        ),
        *(
            sa.Column(
                name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
            )
            for name in ("created_at", "updated_at")
        ),
        sa.PrimaryKeyConstraint("user_id", name="about_you_pkey"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="about_you_user_id_fkey", ondelete="CASCADE"
        ),
        sa.CheckConstraint(
            f"condition IN ({_quoted(CONDITIONS)})", name="about_you_condition_check"
        ),
        sa.CheckConstraint(
            f"joints <@ ARRAY[{_quoted(JOINTS)}]::text[]", name="about_you_joints_check"
        ),
        sa.CheckConstraint(
            f"topics <@ ARRAY[{_quoted(TOPICS)}]::text[]", name="about_you_topics_check"
        ),
    )


def downgrade() -> None:
    op.drop_table("about_you")
