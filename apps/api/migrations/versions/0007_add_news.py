"""Add news to the library, and the collection_runs table.

The daily job saves what it finds in `library_documents` next to the guides,
as `kind = 'news'`. News rows also hold the day the article came out, a short
summary written by Claude (the article itself is never saved), what kind of
item it is, whether it was kept and why, and the run that found it. The
database refuses a news row without its summary, kind, kept and reason; guides
leave all of these empty.

`collection_runs` holds one row per run of the job: what it found, kept and
dropped, what it cost, and why it stopped early if it did. Deleting a run keeps
its items.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COUNTS = ("searches", "found", "new", "kept", "dropped", "input_tokens", "output_tokens")


def upgrade() -> None:
    op.create_table(
        "collection_runs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        *(
            sa.Column(name, sa.Integer(), server_default=sa.text("0"), nullable=False)
            for name in COUNTS
        ),
        sa.Column("cost_dollars", sa.Numeric(10, 4), server_default=sa.text("0"), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="collection_runs_pkey"),
        sa.CheckConstraint("kind IN ('fixed', 'agent')", name="collection_runs_kind_check"),
    )
    op.add_column("library_documents", sa.Column("published_on", sa.Date(), nullable=True))
    op.add_column("library_documents", sa.Column("summary", sa.Text(), nullable=True))
    op.add_column("library_documents", sa.Column("news_kind", sa.Text(), nullable=True))
    op.add_column("library_documents", sa.Column("kept", sa.Boolean(), nullable=True))
    op.add_column("library_documents", sa.Column("reason", sa.Text(), nullable=True))
    op.add_column("library_documents", sa.Column("run_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "library_documents_run_id_fkey",
        "library_documents",
        "collection_runs",
        ["run_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "library_documents_news_kind_check",
        "library_documents",
        "news_kind IN ('gadget', 'research', 'product', 'news')",
    )
    op.create_check_constraint(
        "library_documents_news_fields_check",
        "library_documents",
        "kind = 'guide' OR (summary IS NOT NULL AND news_kind IS NOT NULL"
        " AND kept IS NOT NULL AND reason IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("library_documents_news_fields_check", "library_documents", type_="check")
    op.drop_constraint("library_documents_news_kind_check", "library_documents", type_="check")
    op.drop_constraint("library_documents_run_id_fkey", "library_documents", type_="foreignkey")
    for name in ("run_id", "reason", "kept", "news_kind", "summary", "published_on"):
        op.drop_column("library_documents", name)
    op.drop_table("collection_runs")
