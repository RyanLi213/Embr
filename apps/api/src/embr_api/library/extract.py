"""Reads a guide page's main text from its HTML, section by section.

Each site lays its pages out differently, so each has its own rules for where
the main text is and where it ends. Menus, link lists and footers are skipped.
"""

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup, Tag

from embr_api.library.pages import Site

# NIAMS ends each page with link lists under these headings: everything after is skipped
NIAMS_STOP_HEADINGS = {"Learn About Research", "Related Information"}

# Curly quotes and non-breaking spaces, made plain so text matches what people type
_PLAIN_CHARACTERS = str.maketrans({" ": " ", "‘": "'", "’": "'", "“": '"', "”": '"'})
_WHITESPACE = re.compile(r"\s+")


class ExtractionError(Exception):
    """The page's main text couldn't be found, e.g. because the site changed its layout."""


@dataclass(frozen=True)
class Section:
    heading: str
    paragraphs: tuple[str, ...]


@dataclass(frozen=True)
class ExtractedPage:
    title: str
    sections: tuple[Section, ...]

    @property
    def word_count(self) -> int:
        """Words in the page's text (headings not counted)."""
        return sum(
            len(paragraph.split()) for section in self.sections for paragraph in section.paragraphs
        )


def extract_page(html: str, site: Site) -> ExtractedPage:
    """The page's title and its sections of text. Raises `ExtractionError` if there's none."""
    soup = BeautifulSoup(html, "html.parser")
    if site == "niams":
        root = soup.find("main")
        section_headings = {"h2", "h3"}
    else:
        root = soup.find(id="topic-summary")
        section_headings = {"h3"}
    if not isinstance(root, Tag):
        raise ExtractionError("no main content found")

    title_tag = soup.find("h1")
    title = _clean(title_tag.get_text(" ")) if isinstance(title_tag, Tag) else ""

    sections: list[Section] = []
    heading = title
    paragraphs: list[str] = []
    for element in root.find_all(["h2", "h3", "h4", "p", "li"]):
        if _in_menu(element):
            continue
        text = _clean(_own_text(element))
        if element.name in section_headings:
            sections.append(Section(heading, tuple(paragraphs)))
            heading, paragraphs = text, []
        elif element.name == "h4":
            if site == "niams" and text in NIAMS_STOP_HEADINGS:
                break
        elif element.name == "p" and text:
            paragraphs.append(text)
        elif element.name == "li" and text:
            paragraphs.append(f"- {text}")
    sections.append(Section(heading, tuple(paragraphs)))

    return ExtractedPage(title, tuple(section for section in sections if section.paragraphs))


def _own_text(element: Tag) -> str:
    """The element's text, leaving out any list inside it (its items are read on their own)."""
    if element.name != "li":
        return element.get_text(" ")
    return " ".join(
        str(string)
        for string in element.find_all(string=True)
        if string.find_parent("li") is element
    )


def _in_menu(element: Tag) -> bool:
    """Whether the element sits in a menu or a row of tabs rather than the page's text."""
    return element.find_parent("nav") is not None or (
        element.find_parent(attrs={"role": ["tablist", "navigation"]}) is not None
    )


def _clean(text: str) -> str:
    return _WHITESPACE.sub(" ", text.translate(_PLAIN_CHARACTERS)).strip()
