"""Reading a news feed: the last 14 days' items become addresses to read, and a broken or
unsafe feed is noted instead of stopping the run. Feeds are strings here, so nothing
touches the internet."""

import asyncio
import datetime as dt

import pytest

from embr_api.news.feeds import FEEDS, Feed, FeedFinder
from embr_api.news.fetch import HTML_TYPES, XML_TYPES, DownloadRefusedError
from embr_api.news.search import Found, SearchResult

TODAY = dt.date(2026, 12, 18)
FEED = Feed("ScienceDaily", "https://www.sciencedaily.com/rss/arthritis.xml", ("research_news",))


def _item(link: str | None, title: str, published: str | None) -> str:
    parts = [f"<title>{title}</title>"]
    if link is not None:
        parts.append(f"<link>{link}</link>")
    if published is not None:
        parts.append(f"<pubDate>{published}</pubDate>")
    return f"<item>{''.join(parts)}</item>"


def _rss(*items: str) -> str:
    return (
        '<?xml version="1.0"?><rss version="2.0"><channel><title>Arthritis News</title>'
        "<link>https://www.sciencedaily.com/news/health_medicine/arthritis/</link>"
        f"{''.join(items)}</channel></rss>"
    )


NEW = _item(
    "https://www.sciencedaily.com/releases/2026/12/a.htm",
    "Walking eases knee pain",
    "Tue, 15 Dec 2026 08:24:02 EST",
)
OLD = _item(
    "https://www.sciencedaily.com/releases/2026/11/b.htm",
    "An older story",
    "Tue, 10 Nov 2026 08:00:00 EST",
)


def _find(body: str | Exception, feed: Feed = FEED) -> tuple[SearchResult, list[str]]:
    asked: list[str] = []

    async def fetch(url: str, *, kinds: frozenset[str] = HTML_TYPES) -> str:
        assert kinds == XML_TYPES
        asked.append(url)
        if isinstance(body, Exception):
            raise body
        return body

    return asyncio.run(FeedFinder(fetch, feed).find(TODAY)), asked


def test_the_feeds_are_sciencedaily_and_creakyjoints() -> None:
    assert [(feed.name, feed.url) for feed in FEEDS] == [
        ("ScienceDaily", "https://www.sciencedaily.com/rss/health_medicine/arthritis.xml"),
        ("CreakyJoints", "https://creakyjoints.org/feed/"),
    ]


def test_a_finder_is_named_after_its_feed() -> None:
    async def fetch(url: str, *, kinds: frozenset[str] = HTML_TYPES) -> str:
        return ""

    assert FeedFinder(fetch, FEED).name == "ScienceDaily"


def test_a_new_item_becomes_an_address_with_its_day_and_topics() -> None:
    result, asked = _find(_rss(NEW))

    assert asked == [FEED.url]
    assert result == SearchResult(
        [
            Found(
                "https://www.sciencedaily.com/releases/2026/12/a.htm",
                "Walking eases knee pain",
                None,
                published_on=dt.date(2026, 12, 15),
                topics=("research_news",),
            )
        ],
        0,
        result.usage,
    )
    assert (result.usage.input_tokens, result.usage.output_tokens) == (0, 0)


def test_items_older_than_14_days_are_left_out() -> None:
    two_weeks = _item(
        "https://www.sciencedaily.com/e.htm", "Two weeks old", "Fri, 04 Dec 2026 09:00:00 EST"
    )

    result, _ = _find(_rss(NEW, OLD, two_weeks))

    assert [found.title for found in result.found] == ["Walking eases knee pain", "Two weeks old"]


def test_the_feed_s_own_link_is_never_an_item() -> None:
    result, _ = _find(_rss())

    assert result.found == []
    assert result.error is None


@pytest.mark.parametrize(
    "item",
    [
        _item(None, "No link", "Tue, 15 Dec 2026 08:24:02 EST"),
        _item("https://www.sciencedaily.com/c.htm", "No date", None),
        _item("https://www.sciencedaily.com/d.htm", "A broken date", "someday"),
        _item("mailto:news@example.org", "Not a web address", "Tue, 15 Dec 2026 08:24:02 EST"),
    ],
)
def test_an_item_without_a_web_link_or_a_date_is_skipped(item: str) -> None:
    result, _ = _find(_rss(item, NEW))

    assert [found.title for found in result.found] == ["Walking eases knee pain"]


def test_a_feed_that_cannot_be_downloaded_gives_an_error() -> None:
    result, _ = _find(DownloadRefusedError("the site answered 503"))

    assert result.found == []
    assert result.error == "the site answered 503"


def test_broken_xml_gives_an_error() -> None:
    result, _ = _find("<rss><channel><item>")

    assert result.found == []
    assert result.error == "the feed couldn't be read"


def test_a_feed_that_expands_entities_is_refused() -> None:
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;">]>'
        "<rss><channel><item><title>&b;</title></item></channel></rss>"
    )

    result, _ = _find(bomb)

    assert result.found == []
    assert result.error == "the feed couldn't be read"
