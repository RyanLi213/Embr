"""Loads the guide pages into the library: fetch, read, cut into pieces, embed, save.

Built to be run again and again safely:
- A page whose text hasn't changed (and was embedded by the current model) is skipped,
  so it costs nothing.
- A page that can't be fetched or read, or comes back with too little text (the site
  probably changed its layout), is reported and its stored copy is kept.
- Pages dropped from the list are only removed when every listed page loaded, so a
  network hiccup never empties the library.
"""

import hashlib
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from embr_api.library.chunking import chunk_page, embedding_text
from embr_api.library.embeddings import Embedder, EmbeddingError
from embr_api.library.extract import ExtractedPage, ExtractionError, extract_page
from embr_api.library.pages import GuidePage
from embr_api.repositories.library import (
    NewChunk,
    guide_state,
    remove_guides_except,
    save_guide,
)

# Gets a page's HTML by its address
Fetch = Callable[[str], Awaitable[str]]

# Says what's asking without naming the project or anyone in it
USER_AGENT = "Mozilla/5.0 (compatible; library-loader/0.1)"
# Fewer words than this means the page wasn't read properly, so it's refused
MIN_PAGE_WORDS = 100


def make_fetch(client: httpx.AsyncClient) -> Fetch:
    """A `Fetch` that downloads pages with `client`. Fails on any answer other than 2xx."""

    async def fetch(url: str) -> str:
        response = await client.get(url, timeout=20, follow_redirects=True)
        response.raise_for_status()
        return response.text

    return fetch


@dataclass(frozen=True)
class LoadReport:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    removed: int = 0
    # Page address → a short reason
    failed: dict[str, str] = field(default_factory=dict)
    # Voyage tokens used (what it charges for)
    tokens: int = 0


async def load_guides(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    pages: Sequence[GuidePage],
    fetch: Fetch,
    embedder: Embedder,
) -> LoadReport:
    """Brings the library in line with `pages`. Each page is saved in its own transaction."""
    added: list[str] = []
    updated: list[str] = []
    unchanged: list[str] = []
    failed: dict[str, str] = {}
    tokens = 0

    for page in pages:
        try:
            extracted = extract_page(await fetch(page.url), page.site)
        except ExtractionError as error:
            failed[page.url] = str(error)
            continue
        except httpx.HTTPError as error:
            failed[page.url] = f"couldn't download it ({type(error).__name__})"
            continue
        if extracted.word_count < MIN_PAGE_WORDS:
            failed[page.url] = (
                f"only {extracted.word_count} words found (at least {MIN_PAGE_WORDS} expected)"
            )
            continue

        content_hash = _fingerprint(extracted)
        async with session_factory() as session:
            state = await guide_state(session, page.url)
            if (
                state is not None
                and state.content_hash == content_hash
                and state.embedding_models == {embedder.model}
            ):
                unchanged.append(page.url)
                continue

            drafts = chunk_page(extracted)
            try:
                batch = await embedder.embed_documents(
                    [embedding_text(extracted.title, draft) for draft in drafts]
                )
            except EmbeddingError as error:
                failed[page.url] = str(error)
                continue
            tokens += batch.tokens
            await save_guide(
                session,
                page=page,
                title=extracted.title,
                content_hash=content_hash,
                chunks=[
                    NewChunk(draft.position, draft.heading, draft.text, vector)
                    for draft, vector in zip(drafts, batch.vectors, strict=True)
                ],
                embedding_model=embedder.model,
            )
            await session.commit()
        (added if state is None else updated).append(page.url)

    removed = 0
    if not failed:
        async with session_factory() as session:
            removed = await remove_guides_except(session, [page.url for page in pages])
            await session.commit()

    return LoadReport(added, updated, unchanged, removed, failed, tokens)


def _fingerprint(page: ExtractedPage) -> str:
    """SHA-256 of the title and every heading and paragraph: changes when the text does."""
    parts = [page.title]
    for section in page.sections:
        parts.append(section.heading)
        parts.extend(section.paragraphs)
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()
