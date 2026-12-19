"""Add the agent_news_items table.

The agent version of the daily job (step 3) saves what it picks here, apart
from the library, so no one ever sees it: it's only there to be compared with
the fixed job. Each item belongs to one agent run (a `collection_runs` row with
`kind = 'agent'`) and is deleted with it. A run saves each address once.

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_news_items",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("site", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("news_kind", sa.Text(), nullable=False),
        *(
            sa.Column(
                name, postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
            )
            for name in ("conditions", "joints", "topics")
        ),
        sa.Column("published_on", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="agent_news_items_pkey"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["collection_runs.id"],
            name="agent_news_items_run_id_fkey",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("run_id", "url", name="agent_news_items_run_id_url_key"),
        sa.CheckConstraint(
            "news_kind IN ('gadget', 'research', 'product', 'news')",
            name="agent_news_items_news_kind_check",
        ),
    )


def downgrade() -> None:
    op.drop_table("agent_news_items")
