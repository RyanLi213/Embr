"""The `agent_news_items` table: what the agent version of the daily job picked.

It sits apart from the library and is never shown to anyone: it's only there
to be compared with the fixed job (step 3's benchmark). Each item belongs to
one agent run and is deleted with it.
"""

import datetime as dt
import uuid

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from embr_api.models.base import Base


class AgentNewsItem(Base):
    __tablename__ = "agent_news_items"
    __table_args__ = (
        UniqueConstraint("run_id", "url", name="agent_news_items_run_id_url_key"),
        CheckConstraint(
            "news_kind IN ('gadget', 'research', 'product', 'news')",
            name="agent_news_items_news_kind_check",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    # The agent run that picked it (a `collection_runs` row with kind "agent")
    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("collection_runs.id", ondelete="CASCADE", name="agent_news_items_run_id_fkey")
    )
    url: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    # Who published it, e.g. "PubMed" or "CreakyJoints"
    site: Mapped[str] = mapped_column(Text)
    # Claude's plain summary (at most 60 words), the same form the fixed job saves
    summary: Mapped[str] = mapped_column(Text)
    # "gadget", "research", "product" or "news"
    news_kind: Mapped[str] = mapped_column(Text)
    # Who it's for, using the "about you" values. Empty means everyone
    conditions: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sql_text("'{}'"))
    joints: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sql_text("'{}'"))
    topics: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sql_text("'{}'"))
    published_on: Mapped[dt.date | None] = mapped_column(Date)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
