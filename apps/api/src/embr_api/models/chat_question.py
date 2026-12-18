"""The `chat_questions` table: when each person asked Ask Embr a question, for the daily limit.

Only who asked and when, never what: there's no column that could hold the text.
"""

import datetime as dt
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column

from embr_api.models.base import Base


class ChatQuestion(Base):
    __tablename__ = "chat_questions"
    __table_args__ = (
        # Counting one person's questions in the last 24 hours reads only this index
        Index("chat_questions_user_id_asked_at_idx", "user_id", "asked_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    # Who asked. Deleting the person deletes their question times too
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # When they asked
    asked_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
