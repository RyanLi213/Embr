"""Saves one made-up guide page and one made-up news item for fake mode, so the chat has
something to answer from, and a "New for you" card to show people with OA, on a laptop and
in the end-to-end test, with no Voyage or Claude key. Run by hand, from apps/api:

    EMBR_AI_MODE=fake uv run python -m embr_api.chat.fake_library

Only in fake mode. Real search only compares Voyage's numbers, so the page never shows
up in real answers anyway. Safe to run again: it updates the same page, and saves the news
item again as found today.
"""

import asyncio
import datetime as dt
import hashlib
import sys

from sqlalchemy import delete

from embr_api.chat.fakes import FakeEmbedder
from embr_api.core.config import Settings, get_settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.library.chunking import ChunkDraft, embedding_text
from embr_api.models.library import LibraryDocument
from embr_api.news.read import NewsForm, Verdict
from embr_api.repositories.library import NewChunk, save_page
from embr_api.repositories.news import save_news

TEST_PAGE_URL = "https://example.org/embr-test-guide"
TEST_PAGE_TITLE = "Living with arthritis (test page)"
TEST_PAGE_SOURCE = "Embr test page"
TEST_PIECE = ChunkDraft(
    position=0,
    heading="Stiff hands in the morning",
    text="Warm water, gentle hand exercises and a jar opener can make stiff hands easier "
    "in the morning.",
)
TEST_NEWS_URL = "https://example.org/embr-test-news"
TEST_NEWS = NewsForm(
    keep=True,
    reason="A test item for fake mode.",
    summary="A made-up news item, so fake mode has a card to show people with OA.",
    published_on=None,
    kind="news",
    conditions=["oa"],
    joints=[],
    topics=[],
    claims_cure_or_treatment_change=False,
)


def main() -> int:
    """Saves the test page. Returns 0 when saved, 1 outside fake mode."""
    settings = get_settings()
    if settings.ai_mode != "fake":
        print(
            "The test page is only for fake mode. Run it with EMBR_AI_MODE=fake.",
            file=sys.stderr,
        )
        return 1
    asyncio.run(_save(settings))
    print(f"Saved the test page: {TEST_PAGE_URL}")
    print(f"Saved the test news: {TEST_NEWS_URL}")
    return 0


async def _save(settings: Settings) -> None:
    embedder = FakeEmbedder()
    # Embedded the way the real loader does it: title and heading first, then the text
    batch = await embedder.embed_documents([embedding_text(TEST_PAGE_TITLE, TEST_PIECE)])
    engine = create_engine(settings.database_url)
    try:
        async with create_session_factory(engine)() as session:
            await save_page(
                session,
                url=TEST_PAGE_URL,
                source=TEST_PAGE_SOURCE,
                title=TEST_PAGE_TITLE,
                content_hash=hashlib.sha256(TEST_PIECE.text.encode()).hexdigest(),
                conditions=(),
                chunks=[
                    NewChunk(
                        position=TEST_PIECE.position,
                        heading=TEST_PIECE.heading,
                        text=TEST_PIECE.text,
                        embedding=batch.vectors[0],
                    )
                ],
                embedding_model=embedder.model,
            )
            # Saved again each time, so it counts as found today and stays "new"
            await session.execute(
                delete(LibraryDocument).where(LibraryDocument.url == TEST_NEWS_URL)
            )
            await save_news(
                session,
                run_id=None,
                url=TEST_NEWS_URL,
                title="A new jar opener (test news)",
                site=TEST_PAGE_SOURCE,
                verdict=Verdict(
                    TEST_NEWS.model_copy(update={"published_on": dt.date.today()}), True, "Test."
                ),
                page_hash="test",
            )
            await session.commit()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
