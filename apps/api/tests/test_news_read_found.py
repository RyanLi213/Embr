"""Reading one found item, the step the fixed job and the agent share: PubMed's
abstracts as they come, other pages after downloading them, then our own rules."""

import asyncio
import datetime as dt
from collections.abc import Iterable

from embr_api.chat.fakes import FakeReader
from embr_api.chat.providers import Usage
from embr_api.news.fetch import Download, DownloadRefusedError
from embr_api.news.read import Read, Unreadable, read_found
from embr_api.news.search import Found

TODAY = dt.date(2026, 12, 18)
WORDS = " ".join(["word"] * 100)
PAGE = f"<html><body><article><h1>A jar opener</h1><p>{WORDS}</p></article></body></html>"
URL = "https://creakyjoints.org/news/opener"
PAPER = "https://pubmed.ncbi.nlm.nih.gov/123/"


async def _page(url: str) -> str:
    return PAGE


async def _refused(url: str) -> str:
    raise DownloadRefusedError("not HTML: application/pdf")


async def _too_short(url: str) -> str:
    return "<html><body><article><p>Hello.</p></article></body></html>"


async def _no_download(url: str) -> str:
    raise AssertionError(f"downloaded {url}")


def _read(
    found: Found,
    reader: FakeReader | None = None,
    download: Download = _page,
    topics: Iterable[str] = (),
) -> Read | Unreadable:
    reader = reader or FakeReader(published_on=TODAY)
    return asyncio.run(read_found(found, reader, download, TODAY, topics))


def test_a_page_is_downloaded_then_read() -> None:
    outcome = _read(Found(URL, "From the feed", None))

    assert isinstance(outcome, Read)
    # The page's own title beats the one the source gave
    assert outcome.title == "A jar opener"
    assert outcome.verdict.kept
    assert outcome.usage == Usage(500, 80)
    assert len(outcome.page_hash) == 64


def test_an_abstract_is_read_as_it_comes_without_downloading() -> None:
    found = Found(PAPER, "A trial of hand exercise", None, text=WORDS, new_by_source=True)

    outcome = _read(found, download=_no_download)

    assert isinstance(outcome, Read)
    assert outcome.title == "A trial of hand exercise"


def test_a_refused_download_is_unreadable_and_not_tried_again() -> None:
    outcome = _read(Found(URL, "From the feed", None), download=_refused)

    assert outcome == Unreadable("couldn't download", Usage(0, 0), retry=False)


def test_a_page_with_too_little_text_is_unreadable() -> None:
    outcome = _read(Found(URL, "From the feed", None), download=_too_short)

    assert outcome == Unreadable("couldn't read the page", Usage(0, 0), retry=False)


def test_a_failed_read_by_claude_is_tried_again_next_time() -> None:
    reader = FakeReader({URL: None}, published_on=TODAY)

    outcome = _read(Found(URL, "From the feed", None), reader=reader)

    assert outcome == Unreadable("Claude couldn't read it", Usage(500, 80), retry=True)


def test_the_source_s_date_and_topics_are_added_to_the_form() -> None:
    found = Found(URL, "From the feed", None, published_on=dt.date(2026, 12, 17))

    outcome = _read(found, reader=FakeReader(published_on=None), topics={"sleep_energy"})

    assert isinstance(outcome, Read)
    assert outcome.verdict.form.published_on == dt.date(2026, 12, 17)
    assert outcome.verdict.form.topics == ["sleep_energy"]


def test_an_undated_web_page_is_dropped_but_an_undated_abstract_is_not() -> None:
    page = _read(Found(URL, "From the feed", None), reader=FakeReader())
    paper = _read(
        Found(PAPER, "A trial", None, text=WORDS, new_by_source=True), reader=FakeReader()
    )

    assert isinstance(page, Read)
    assert isinstance(paper, Read)
    assert (page.verdict.kept, page.verdict.reason) == (False, "no date, so it can't count as new")
    assert paper.verdict.kept
