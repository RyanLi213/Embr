"""News feeds (RSS): sites' own lists of new stories, made for programs to read.

A feed gives each story's address, title and day, so nothing is searched or paid
for; the stories' pages are then downloaded and read like any other. Feeds come
from outside, so they're read with defusedxml, which refuses the XML tricks
(entity expansion, outside references) the standard library would follow.
"""

import datetime as dt
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

from embr_api.chat.providers import Usage
from embr_api.news.fetch import XML_TYPES, DownloadRefusedError, Fetch
from embr_api.news.read import MAX_AGE_DAYS
from embr_api.news.search import Found, SearchResult
from embr_api.schemas.about_you import Topic

# Stories older than the reader's age rule are left out before anything is downloaded.
# The feeds post about twice a month, and repeats are skipped, so this costs nothing extra
MAX_FEED_AGE_DAYS = MAX_AGE_DAYS


@dataclass(frozen=True)
class Feed:
    # Names it in the run's notes
    name: str
    url: str
    # The "about you" topics every story in it is for (Claude adds its own)
    topics: tuple[Topic, ...]


# Ryan checks this list; change it here and nowhere else
FEEDS: tuple[Feed, ...] = (
    Feed(
        "ScienceDaily",
        "https://www.sciencedaily.com/rss/health_medicine/arthritis.xml",
        ("research_news",),
    ),
    Feed("CreakyJoints", "https://creakyjoints.org/feed/", ()),
)


class FeedFinder:
    """Lists one feed's stories from the last 14 days."""

    def __init__(self, fetch: Fetch, feed: Feed) -> None:
        self.fetch = fetch
        self.feed = feed
        self.name = feed.name

    async def find(self, today: dt.date) -> SearchResult:
        try:
            body = await self.fetch(self.feed.url, kinds=XML_TYPES)
        except DownloadRefusedError as error:
            return _failed(str(error))
        try:
            root = fromstring(body)
        except (ParseError, DefusedXmlException):
            return _failed("the feed couldn't be read")
        oldest = today - dt.timedelta(days=MAX_FEED_AGE_DAYS)
        found = [
            story
            for item in root.iter("item")
            if (story := self._story(item)) is not None
            and story.published_on is not None
            and story.published_on >= oldest
        ]
        return SearchResult(found, 0, Usage(0, 0))

    def _story(self, item: Element) -> Found | None:
        link = (item.findtext("link") or "").strip()
        if urlsplit(link).scheme not in ("http", "https"):
            return None
        try:
            published = parsedate_to_datetime((item.findtext("pubDate") or "").strip())
        except (TypeError, ValueError):
            return None
        title = " ".join((item.findtext("title") or "").split())
        return Found(link, title, None, published_on=published.date(), topics=self.feed.topics)


def _failed(error: str) -> SearchResult:
    return SearchResult([], 0, Usage(0, 0), error)
