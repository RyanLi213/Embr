"""The library Ask Embr answers from: trusted pages, and the small pieces they're cut into.

`library_documents` holds one row per page: a guide we picked, or news the daily
job found. News also keeps a short summary, what kind of item it is, and whether
it was kept and why; those are empty for guides.
`library_chunks` holds each page's pieces, with the numbers (embedding) search
compares: pieces whose numbers are close in meaning to a question's come first.
"""

import datetime as dt
import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from embr_api.models.base import Base

# How many numbers each embedding has (voyage-4's default size)
EMBEDDING_DIMENSIONS = 1024


class LibraryDocument(Base):
    __tablename__ = "library_documents"
    __table_args__ = (
        UniqueConstraint("url", name="library_documents_url_key"),
        CheckConstraint("kind IN ('guide', 'news')", name="library_documents_kind_check"),
        CheckConstraint(
            "news_kind IN ('gadget', 'research', 'product', 'news')",
            name="library_documents_news_kind_check",
        ),
        # News always says what it is, sums itself up, and says whether it was kept and why
        CheckConstraint(
            "kind = 'guide' OR (summary IS NOT NULL AND news_kind IS NOT NULL"
            " AND kept IS NOT NULL AND reason IS NOT NULL)",
            name="library_documents_news_fields_check",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    # The page's address. Each page is saved once
    url: Mapped[str] = mapped_column(Text)
    # "guide" (a trusted page we picked) or "news" (found by the daily job)
    kind: Mapped[str] = mapped_column(Text)
    # Who wrote it, shown as the source, e.g. "NIAMS"
    source: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    # A fingerprint of the page's text, so an unchanged page isn't embedded again
    content_hash: Mapped[str] = mapped_column(Text)
    # Who it's for, using the "about you" values. Empty means everyone
    conditions: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sql_text("'{}'"))
    joints: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sql_text("'{}'"))
    topics: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sql_text("'{}'"))
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # News only. The day the article came out, when the page says
    published_on: Mapped[dt.date | None] = mapped_column(Date)
    # News only. At most 60 words written by Claude; the article itself is never saved
    summary: Mapped[str | None] = mapped_column(Text)
    # News only. "gadget", "research", "product" or "news"
    news_kind: Mapped[str | None] = mapped_column(Text)
    # News only. Whether it's shown to people; dropped items stay so they aren't read again
    kept: Mapped[bool | None] = mapped_column(Boolean)
    # News only. Why it was kept or dropped, in a sentence
    reason: Mapped[str | None] = mapped_column(Text)
    # News only. The daily run that found it. Deleting the run keeps the item
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("collection_runs.id", ondelete="SET NULL")
    )


class LibraryChunk(Base):
    __tablename__ = "library_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "position", name="library_chunks_document_id_position_key"),
        # Finds the closest pieces fast. Cosine distance, the measure Voyage's numbers are made for
        Index(
            "library_chunks_embedding_idx",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    # Which page it's from. Deleting the page deletes its pieces too
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("library_documents.id", ondelete="CASCADE")
    )
    # Its place in the page: 0 is the first piece
    position: Mapped[int] = mapped_column(SmallInteger)
    # The heading it sits under on the page
    heading: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    # Which model made the numbers. Search only compares numbers from the same model
    embedding_model: Mapped[str] = mapped_column(Text)
