"""Every table model. Importing this package puts all of them on `Base.metadata`,
which is what Alembic compares against when it writes a migration."""

from embr_api.models.about_you import AboutYou
from embr_api.models.agent_news import AgentNewsItem
from embr_api.models.base import Base
from embr_api.models.chat_question import ChatQuestion
from embr_api.models.check_in import CheckIn
from embr_api.models.collection_runs import CollectionRun
from embr_api.models.library import LibraryChunk, LibraryDocument
from embr_api.models.user import User

__all__ = [
    "AboutYou",
    "AgentNewsItem",
    "Base",
    "ChatQuestion",
    "CheckIn",
    "CollectionRun",
    "LibraryChunk",
    "LibraryDocument",
    "User",
]
