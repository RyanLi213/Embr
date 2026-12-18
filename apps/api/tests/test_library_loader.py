"""Loading the guide pages into the library, on a real, throwaway Postgres.

Pages come from a pretend internet (a dict of address → HTML) and embeddings from
`FakeEmbedder`, so nothing here uses the network or costs money.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from contextlib import asynccontextmanager

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from embr_api.core.config import Settings
from embr_api.core.database import create_engine, create_session_factory
from embr_api.library import load_guides as command
from embr_api.library.embeddings import Embedder, EmbeddingBatch, EmbeddingError
from embr_api.library.loader import Fetch, LoadReport, load_guides, make_fetch
from embr_api.library.pages import GuidePage
from tests.conftest import run_sql
from tests.fakes import FakeEmbedder

PAGE_A = GuidePage("https://example.org/a", "niams", ("ra",))
PAGE_B = GuidePage("https://example.org/b", "medlineplus", ())


def _niams_html(title: str, words: int = 120, word: str = "joints") -> str:
    return f"<main><h1>{title}</h1><h2>Overview</h2><p>{' '.join([word] * words)}</p></main>"


def _medlineplus_html(title: str, words: int = 120, word: str = "pain") -> str:
    return (
        f"<h1>{title}</h1><div id='topic-summary'><h3>What is it?</h3>"
        f"<p>{' '.join([word] * words)}</p></div>"
    )


GOOD_PAGES = {PAGE_A.url: _niams_html("Page A"), PAGE_B.url: _medlineplus_html("Page B")}


def _fetch_from(pages: dict[str, str]) -> Fetch:
    """A pretend internet: known addresses answer with their HTML, others fail."""

    async def fetch(url: str) -> str:
        if url not in pages:
            raise httpx.ConnectError(f"can't reach {url}")
        return pages[url]

    return fetch


@asynccontextmanager
async def _session_factory(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_engine(database_url)
    try:
        yield create_session_factory(engine)
    finally:
        await engine.dispose()


def _load(
    database_url: str,
    pages: dict[str, str],
    embedder: Embedder,
    guide_pages: tuple[GuidePage, ...] = (PAGE_A, PAGE_B),
) -> LoadReport:
    async def run() -> LoadReport:
        async with _session_factory(database_url) as factory:
            return await load_guides(
                factory, pages=guide_pages, fetch=_fetch_from(pages), embedder=embedder
            )

    return asyncio.run(run())


def _stored(database_url: str) -> list[tuple[str, str, str]]:
    """(page address, piece text, embedding model) for every stored piece."""
    rows = asyncio.run(
        run_sql(
            database_url,
            """
            SELECT d.url, c.text, c.embedding_model
            FROM library_chunks c JOIN library_documents d ON d.id = c.document_id
            ORDER BY d.url, c.position
            """,
        )
    )
    return [(row[0], row[1], row[2]) for row in rows]


def _stored_urls(database_url: str) -> list[str]:
    rows = asyncio.run(run_sql(database_url, "SELECT url FROM library_documents ORDER BY url"))
    return [row[0] for row in rows]


@pytest.fixture(autouse=True)
def empty_library(database_url: str) -> None:
    asyncio.run(run_sql(database_url, "DELETE FROM library_documents"))


# --- Loading ---


def test_new_pages_are_added_with_their_chunks(database_url: str) -> None:
    report = _load(database_url, GOOD_PAGES, FakeEmbedder())

    assert report.added == [PAGE_A.url, PAGE_B.url]
    assert report.failed == {}
    assert report.tokens > 0
    stored = _stored(database_url)
    assert {url for url, _, _ in stored} == {PAGE_A.url, PAGE_B.url}
    assert {model for _, _, model in stored} == {"fake-embedder"}
    rows = asyncio.run(
        run_sql(
            database_url,
            "SELECT kind, source, title, conditions FROM library_documents ORDER BY url",
        )
    )
    assert rows == [
        ("guide", "NIAMS", "Page A", ["ra"]),
        ("guide", "MedlinePlus, National Library of Medicine", "Page B", []),
    ]


def test_each_piece_is_embedded_with_its_title_and_heading(database_url: str) -> None:
    embedder = FakeEmbedder()

    _load(database_url, GOOD_PAGES, embedder, guide_pages=(PAGE_A,))

    [(kind, texts)] = embedder.calls
    assert kind == "document"
    assert texts[0].startswith("Page A\nOverview\n\njoints")


def test_unchanged_pages_are_not_embedded_again(database_url: str) -> None:
    embedder = FakeEmbedder()
    _load(database_url, GOOD_PAGES, embedder)
    calls_after_first_load = len(embedder.calls)

    report = _load(database_url, GOOD_PAGES, embedder)

    assert report.unchanged == [PAGE_A.url, PAGE_B.url]
    assert report.added == report.updated == []
    assert len(embedder.calls) == calls_after_first_load


def test_changed_page_replaces_its_chunks(database_url: str) -> None:
    _load(database_url, GOOD_PAGES, FakeEmbedder())
    edited = {**GOOD_PAGES, PAGE_A.url: _niams_html("Page A", word="hands")}

    report = _load(database_url, edited, FakeEmbedder())

    assert report.updated == [PAGE_A.url]
    assert report.unchanged == [PAGE_B.url]
    texts = [text for url, text, _ in _stored(database_url) if url == PAGE_A.url]
    assert texts and all("hands" in text and "joints" not in text for text in texts)


def test_new_embedding_model_re_embeds_unchanged_pages(database_url: str) -> None:
    _load(database_url, GOOD_PAGES, FakeEmbedder())
    newer = FakeEmbedder()
    newer.model = "fake-2"

    report = _load(database_url, GOOD_PAGES, newer)

    assert report.updated == [PAGE_A.url, PAGE_B.url]
    assert {model for _, _, model in _stored(database_url)} == {"fake-2"}


# --- When things go wrong ---


def test_page_with_too_little_text_is_refused_and_kept(database_url: str) -> None:
    _load(database_url, GOOD_PAGES, FakeEmbedder())
    stored_before = _stored(database_url)
    shrunk = {**GOOD_PAGES, PAGE_A.url: _niams_html("Page A", words=20, word="menu")}

    report = _load(database_url, shrunk, FakeEmbedder())

    assert list(report.failed) == [PAGE_A.url]
    assert "20 words" in report.failed[PAGE_A.url]
    assert _stored(database_url) == stored_before


def test_page_whose_layout_changed_is_refused_and_kept(database_url: str) -> None:
    _load(database_url, GOOD_PAGES, FakeEmbedder())
    stored_before = _stored(database_url)
    no_main = {**GOOD_PAGES, PAGE_A.url: "<div>New layout</div>"}

    report = _load(database_url, no_main, FakeEmbedder())

    assert report.failed == {PAGE_A.url: "no main content found"}
    assert _stored(database_url) == stored_before


class _BrokenEmbedder(FakeEmbedder):
    """Plays Voyage refusing every request, e.g. because the key is wrong."""

    async def embed_documents(self, texts: Sequence[str]) -> EmbeddingBatch:
        raise EmbeddingError("Voyage answered 401: Provided API key is invalid.")


def test_voyage_failing_is_reported_and_the_page_is_kept(database_url: str) -> None:
    _load(database_url, GOOD_PAGES, FakeEmbedder())
    stored_before = _stored(database_url)
    edited = {**GOOD_PAGES, PAGE_A.url: _niams_html("Page A", word="hands")}

    report = _load(database_url, edited, _BrokenEmbedder())

    assert report.failed == {PAGE_A.url: "Voyage answered 401: Provided API key is invalid."}
    assert report.unchanged == [PAGE_B.url]
    assert _stored(database_url) == stored_before


def test_unlisted_pages_are_removed_when_everything_loaded(database_url: str) -> None:
    _load(database_url, GOOD_PAGES, FakeEmbedder())

    report = _load(database_url, GOOD_PAGES, FakeEmbedder(), guide_pages=(PAGE_A,))

    assert report.removed == 1
    assert _stored_urls(database_url) == [PAGE_A.url]


def test_nothing_is_removed_when_a_page_failed(database_url: str) -> None:
    _load(database_url, GOOD_PAGES, FakeEmbedder())
    page_c = GuidePage("https://example.org/c", "niams", ())

    report = _load(database_url, GOOD_PAGES, FakeEmbedder(), guide_pages=(PAGE_A, page_c))

    assert list(report.failed) == [page_c.url]
    assert report.removed == 0
    assert _stored_urls(database_url) == [PAGE_A.url, PAGE_B.url]


# --- The command ---


@pytest.fixture
def command_setup(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[dict[str, str], list[str]]]:
    """Points the command at the test database and the pretend internet.

    Gives the pretend pages (change them to make a page fail) and a list of every
    address fetched. Its settings have a made-up key; tests can remove it.
    """
    pages = dict(GOOD_PAGES)
    fetched: list[str] = []

    async def fetch(url: str) -> str:
        fetched.append(url)
        return await _fetch_from(pages)(url)

    settings = Settings(_env_file=None, database_url=database_url, voyage_api_key="pa-made-up")
    monkeypatch.setattr(command, "get_settings", lambda: settings)
    monkeypatch.setattr(command, "GUIDE_PAGES", (PAGE_A, PAGE_B))
    monkeypatch.setattr(command, "make_fetch", lambda client: fetch)
    monkeypatch.setattr(command, "build_embedder", lambda settings: FakeEmbedder())
    yield pages, fetched


def test_command_stops_without_a_voyage_key(
    command_setup: tuple[dict[str, str], list[str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    database_url: str,
) -> None:
    _, fetched = command_setup
    monkeypatch.setattr(
        command, "get_settings", lambda: Settings(_env_file=None, database_url=database_url)
    )

    assert command.main() == 2

    assert (
        "EMBR_VOYAGE_API_KEY isn't set. Add it to apps/api/.env first." in capsys.readouterr().out
    )
    assert fetched == []
    assert _stored_urls(database_url) == []


def test_command_returns_0_when_all_loaded(
    command_setup: tuple[dict[str, str], list[str]],
    capsys: pytest.CaptureFixture[str],
    database_url: str,
) -> None:
    assert command.main() == 0

    out = capsys.readouterr().out
    assert "local database" in out
    assert database_url not in out
    assert f"Added: {PAGE_A.url}" in out
    assert "Removed: 0" in out
    assert "Voyage tokens used:" in out
    assert _stored_urls(database_url) == [PAGE_A.url, PAGE_B.url]


def test_command_reports_and_returns_1_on_failure(
    command_setup: tuple[dict[str, str], list[str]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    pages, _ = command_setup
    del pages[PAGE_B.url]

    assert command.main() == 1

    out = capsys.readouterr().out
    assert f"Failed: {PAGE_B.url}" in out
    assert f"Added: {PAGE_A.url}" in out


def test_build_embedder_uses_voyage_with_the_key_and_model() -> None:
    settings = Settings(_env_file=None, voyage_api_key="pa-made-up", embedding_model="voyage-4")

    embedder = command.build_embedder(settings)

    assert embedder.model == "voyage-4"


def test_build_embedder_refuses_settings_without_a_key() -> None:
    with pytest.raises(ValueError, match="EMBR_VOYAGE_API_KEY"):
        command.build_embedder(Settings(_env_file=None))


# --- Downloading pages ---


def _client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _run_fetch(fetch: Fetch, url: str) -> str:
    async def run() -> str:
        return await fetch(url)

    return asyncio.run(run())


def test_fetch_follows_redirects_and_gives_the_html() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"Location": "https://example.org/new"})
        return httpx.Response(200, text="<main>Hello</main>")

    html = _run_fetch(make_fetch(_client(handler)), "https://example.org/old")

    assert html == "<main>Hello</main>"


def test_fetch_fails_on_an_error_answer() -> None:
    fetch = make_fetch(_client(lambda request: httpx.Response(404)))

    with pytest.raises(httpx.HTTPStatusError):
        _run_fetch(fetch, "https://example.org/missing")
