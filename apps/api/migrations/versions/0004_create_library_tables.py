"""Create the library tables Ask Embr answers from.

`library_documents` holds one row per trusted page, saved once by its address.
`kind` says whether it's a guide we picked or (later) news, and the database
refuses anything else. `conditions`, `joints` and `topics` say who the page is
for, using the "about you" values; empty means everyone.

`library_chunks` holds the small pieces each page is cut into, each with 1,024
numbers (an embedding) that place it by meaning, and the name of the model that
made them. A page's pieces are deleted with it. The HNSW index finds the pieces
closest to a question fast, by cosine distance.

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMBEDDING_DIMENSIONS = 1024


def upgrade() -> None:
    op.create_table(
        "library_documents",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        *(
            sa.Column(
                name, postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'"), nullable=False
            )
            for name in ("conditions", "joints", "topics")
        ),
        *(
            sa.Column(
                name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
            )
            for name in ("created_at", "updated_at")
        ),
        sa.PrimaryKeyConstraint("id", name="library_documents_pkey"),
        sa.UniqueConstraint("url", name="library_documents_url_key"),
        sa.CheckConstraint("kind IN ('guide', 'news')", name="library_documents_kind_check"),
    )
    op.create_table(
        "library_chunks",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("heading", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(EMBEDDING_DIMENSIONS), nullable=False),
        sa.Column("embedding_model", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="library_chunks_pkey"),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["library_documents.id"],
            name="library_chunks_document_id_fkey",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "document_id", "position", name="library_chunks_document_id_position_key"
        ),
    )
    op.create_index(
        "library_chunks_embedding_idx",
        "library_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_table("library_chunks")
    op.drop_table("library_documents")
