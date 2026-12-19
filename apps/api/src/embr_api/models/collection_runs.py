"""The `collection_runs` table: one row for each time the daily news job ran.

It says how much the run found, kept and dropped, what it cost, and why it
stopped early when it did, so a bad day can be looked up later.
"""

import datetime as dt
import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Integer, Numeric, Text, func
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Mapped, mapped_column

from embr_api.models.base import Base


class CollectionRun(Base):
    __tablename__ = "collection_runs"
    __table_args__ = (
        CheckConstraint("kind IN ('fixed', 'agent')", name="collection_runs_kind_check"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    # "fixed" (the same searches every day) or "agent" (the agent picks its own, step 3)
    kind: Mapped[str] = mapped_column(Text)
    started_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Empty while the run is still going, or if it crashed before saving its counts
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    # Web searches made, links found, links not seen before, and what was kept or dropped
    searches: Mapped[int] = mapped_column(Integer, server_default=sql_text("0"))
    found: Mapped[int] = mapped_column(Integer, server_default=sql_text("0"))
    new: Mapped[int] = mapped_column(Integer, server_default=sql_text("0"))
    kept: Mapped[int] = mapped_column(Integer, server_default=sql_text("0"))
    dropped: Mapped[int] = mapped_column(Integer, server_default=sql_text("0"))
    # What Claude read and wrote, and what the whole run cost in US dollars
    input_tokens: Mapped[int] = mapped_column(Integer, server_default=sql_text("0"))
    output_tokens: Mapped[int] = mapped_column(Integer, server_default=sql_text("0"))
    cost_dollars: Mapped[Decimal] = mapped_column(Numeric(10, 4), server_default=sql_text("0"))
    # Why the run stopped early, if it did
    error: Mapped[str | None] = mapped_column(Text)
