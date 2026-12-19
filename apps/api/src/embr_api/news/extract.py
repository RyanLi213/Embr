"""Reads a news article's title and text out of its page.

News can come from any page on the trusted sites, so there are no per-site
rules like the guides have: the text is taken from the page's `<article>`, or
else its `<main>`, or else its whole `<body>`, leaving out scripts, menus,
headers, footers, side boxes and forms. Only the reading step sees the text,
and it's never saved.
"""

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup, Tag
from bs4.element import NavigableString

from embr_api.library.extract import ExtractionError

# Fewer words than this is an error page, a cookie wall or a page of links
MIN_WORDS = 80
# About 3,500 words: plenty to judge and sum up an article, and it keeps each read cheap
MAX_CHARACTERS = 15_000
LEFT_OUT = ("script", "style", "noscript", "nav", "header", "footer", "aside", "form")
# Tags that start a new line of text; anything else (bold, links) stays inside its line
BLOCKS = (
    *("p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "div", "section", "blockquote", "pre"),
    *("ul", "ol", "table", "tr", "td", "th", "dd", "dt", "figcaption", "br"),
)
_SPACES = re.compile(r"\s+")

__all__ = ["MAX_CHARACTERS", "Article", "ExtractionError", "extract_article"]


@dataclass(frozen=True)
class Article:
    title: str
    text: str


def extract_article(html: str) -> Article:
    """The article's title and text, one paragraph a line. Raises `ExtractionError` if too short."""
    soup = BeautifulSoup(html, "html.parser")
    root = soup.find("article") or soup.find("main") or soup.body or soup
    if not isinstance(root, Tag):  # pragma: no cover - BeautifulSoup always returns a Tag here
        raise ExtractionError("no page content found")
    for tag in root.find_all(LEFT_OUT):
        tag.decompose()

    # Spaces and line breaks inside the HTML mean nothing, so each bit of text is squashed
    # to single spaces first; then lines are broken only where a block starts or ends
    for string in root.find_all(string=True):
        if type(string) is NavigableString:  # not comments, which aren't text
            string.replace_with(_SPACES.sub(" ", string))
    for block in root.find_all(BLOCKS):
        block.insert_before("\n")
        block.insert_after("\n")
    lines = [line.strip() for line in root.get_text().splitlines()]
    text = "\n".join(line for line in lines if line)
    if len(text.split()) < MIN_WORDS:
        raise ExtractionError("too little text to be an article")

    heading = root.find("h1") or soup.find("h1")
    page_title = soup.title.get_text() if soup.title else ""
    title = _clean(heading.get_text(" ")) if isinstance(heading, Tag) else _clean(page_title)
    return Article(title=title, text=text[:MAX_CHARACTERS])


def _clean(text: str) -> str:
    return _SPACES.sub(" ", text.replace(" ", " ")).strip()
