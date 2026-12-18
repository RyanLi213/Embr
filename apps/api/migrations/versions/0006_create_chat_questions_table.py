"""Create the chat_questions table.

When each person asked Ask Embr a question, so the chat can allow at most 30
in any 24 hours. It holds times only: there's no column for what was asked.
Rows older than 24 hours are deleted the next time that person asks, and all
of a person's rows are deleted with them.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chat_questions",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "asked_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="chat_questions_pkey"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="chat_questions_user_id_fkey", ondelete="CASCADE"
        ),
    )
    op.create_index(
        "chat_questions_user_id_asked_at_idx", "chat_questions", ["user_id", "asked_at"]
    )


def downgrade() -> None:
    op.drop_index("chat_questions_user_id_asked_at_idx", table_name="chat_questions")
    op.drop_table("chat_questions")
