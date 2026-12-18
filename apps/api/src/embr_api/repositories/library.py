"""Database code for the library: saving guide pages with their pieces, and search.

The library is the same for everyone and holds no personal data.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from embr_api.library.pages import SOURCE_NAMES, GuidePage
from embr_api.models.library import LibraryChunk, LibraryDocument

# The "each page saved once" rule in the database (migration 0004)
_ONE_PER_URL = "library_documents_url_key"


@dataclass(frozen=True)
class NewChunk:
    position: int
    heading: str
    text: str
    embedding: list[float]


@dataclass(frozen=True)
class GuideState:
    """What's stored for a page: its text's fingerprint, and the models its pieces came from."""

    content_hash: str
    embedding_models: frozenset[str]


@dataclass(frozen=True)
class ChunkHit:
    chunk_id: uuid.UUID
    url: str
    title: str
    source: str
    heading: str
    text: str
    # Cosine distance from the question: 0 is the same meaning, larger is further away
    distance: float


async def guide_state(session: AsyncSession, url: str) -> GuideState | None:
    """The stored page's fingerprint and embedding models, or None if it isn't stored."""
    rows = (
        await session.execute(
            select(LibraryDocument.content_hash, LibraryChunk.embedding_model)
            .outerjoin(LibraryChunk, LibraryChunk.document_id == LibraryDocument.id)
            .where(LibraryDocument.url == url)
            .distinct()
        )
    ).all()
    if not rows:
        return None
    models = frozenset(model for _, model in rows if model is not None)
    return GuideState(content_hash=rows[0][0], embedding_models=models)


async def save_guide(
    session: AsyncSession,
    *,
    page: GuidePage,
    title: str,
    content_hash: str,
    chunks: Sequence[NewChunk],
    embedding_model: str,
) -> None:
    """Saves the page (adding it, or updating the one with the same address) and replaces
    all its pieces with `chunks`. Doesn't commit: the caller does, so it's all or nothing."""
    values = {
        "kind": "guide",
        "source": SOURCE_NAMES[page.site],
        "title": title,
        "content_hash": content_hash,
        "conditions": list(page.conditions),
    }
    document_id = await session.scalar(
        insert(LibraryDocument)
        .values(url=page.url, **values)
        .on_conflict_do_update(constraint=_ONE_PER_URL, set_={**values, "updated_at": func.now()})
        .returning(LibraryDocument.id)
    )
    await session.execute(delete(LibraryChunk).where(LibraryChunk.document_id == document_id))
    session.add_all(
        LibraryChunk(
            document_id=document_id,
            position=chunk.position,
            heading=chunk.heading,
            text=chunk.text,
            embedding=chunk.embedding,
            embedding_model=embedding_model,
        )
        for chunk in chunks
    )
    await session.flush()


async def remove_guides_except(session: AsyncSession, urls: Collection[str]) -> int:
    """Deletes guide pages (and their pieces) whose address isn't in `urls`. Gives how many."""
    removed = await session.scalars(
        delete(LibraryDocument)
        .where(LibraryDocument.kind == "guide", LibraryDocument.url.not_in(list(urls)))
        .returning(LibraryDocument.id)
    )
    return len(removed.all())


async def search_chunks(
    session: AsyncSession, *, embedding: Sequence[float], model: str, limit: int = 5
) -> list[ChunkHit]:
    """The `limit` pieces closest in meaning to `embedding`, closest first.

    Only pieces embedded by `model` are compared: numbers from two different models
    don't mean the same thing.
    """
    distance = LibraryChunk.embedding.cosine_distance(list(embedding)).label("distance")
    rows = (
        await session.execute(
            select(
                LibraryChunk.id,
                LibraryDocument.url,
                LibraryDocument.title,
                LibraryDocument.source,
                LibraryChunk.heading,
                LibraryChunk.text,
                distance,
            )
            .join(LibraryDocument, LibraryDocument.id == LibraryChunk.document_id)
            .where(LibraryChunk.embedding_model == model)
            .order_by(distance)
            .limit(limit)
        )
    ).all()
    return [
        ChunkHit(
            chunk_id=row[0],
            url=row[1],
            title=row[2],
            source=row[3],
            heading=row[4],
            text=row[5],
            distance=float(row[6]),
        )
        for row in rows
    ]
