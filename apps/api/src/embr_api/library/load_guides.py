"""The command that loads the guide pages into the library, run by hand:

    uv run python -m embr_api.library.load_guides                            (local database)
    uv run --env-file .env.production python -m embr_api.library.load_guides (online database)

Safe to run again: unchanged pages are skipped and cost nothing.
"""

import asyncio

import httpx
from sqlalchemy import make_url

from embr_api.core.config import Settings, get_settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.library.embeddings import Embedder, VoyageEmbedder
from embr_api.library.loader import USER_AGENT, LoadReport, load_guides, make_fetch
from embr_api.library.pages import GUIDE_PAGES

_LOCAL_HOSTS = {"localhost", "127.0.0.1"}


def build_embedder(settings: Settings) -> Embedder:
    """Voyage, with the key and model from settings. Only called once the key is known."""
    if settings.voyage_api_key is None:
        raise ValueError("EMBR_VOYAGE_API_KEY isn't set")
    return VoyageEmbedder(settings.voyage_api_key.get_secret_value(), settings.embedding_model)


def main() -> int:
    """Loads the library. Returns 0 when every page loaded, 1 if any failed, 2 if not set up."""
    settings = get_settings()
    if settings.voyage_api_key is None:
        print("EMBR_VOYAGE_API_KEY isn't set. Add it to apps/api/.env first.")
        return 2

    where = "local" if make_url(settings.database_url).host in _LOCAL_HOSTS else "online"
    print(f"Loading the library into the {where} database...")
    report = asyncio.run(_load(settings, build_embedder(settings)))

    for label, urls in (
        ("Added", report.added),
        ("Updated", report.updated),
        ("Unchanged", report.unchanged),
    ):
        for url in urls:
            print(f"{label}: {url}")
    for url, reason in report.failed.items():
        print(f"Failed: {url} ({reason})")
    print(f"Removed: {report.removed}")
    print(f"Voyage tokens used: {report.tokens}")
    return 1 if report.failed else 0


async def _load(settings: Settings, embedder: Embedder) -> LoadReport:
    engine = create_engine(settings.database_url)
    try:
        async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT}) as client:
            return await load_guides(
                create_session_factory(engine),
                pages=GUIDE_PAGES,
                fetch=make_fetch(client),
                embedder=embedder,
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
