"""Cuts a page into pieces (chunks) small enough to search well.

A piece is one section when the section is short. A long section is split at
paragraph ends, and a single very long paragraph at sentence ends. Each piece
keeps its section's heading, so it still makes sense on its own.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from embr_api.library.extract import ExtractedPage

# The most words in one piece: short enough to be about one thing, long enough to answer
MAX_CHUNK_WORDS = 300

_SENTENCE_END = re.compile(r"(?<=\.) ")


@dataclass(frozen=True)
class ChunkDraft:
    # Its place in the page, counting from 0
    position: int
    heading: str
    text: str


def chunk_page(page: ExtractedPage, max_words: int = MAX_CHUNK_WORDS) -> list[ChunkDraft]:
    """The page's pieces, in page order."""
    chunks: list[ChunkDraft] = []
    for section in page.sections:
        for text in _pack(section.paragraphs, max_words):
            chunks.append(ChunkDraft(len(chunks), section.heading, text))
    return chunks


def embedding_text(title: str, chunk: ChunkDraft) -> str:
    """What gets turned into numbers: the page title and heading first, so a piece like
    "Most people take..." is still known to be about, say, rheumatoid arthritis."""
    return f"{title}\n{chunk.heading}\n\n{chunk.text}"


def _pack(paragraphs: tuple[str, ...], max_words: int) -> Iterator[str]:
    """Joins paragraphs into pieces of at most `max_words` words, splitting any paragraph
    that's too long by itself at sentence ends."""
    current: list[str] = []
    current_words = 0
    for paragraph in paragraphs:
        for part in _split_long(paragraph, max_words):
            words = len(part.split())
            if current and current_words + words > max_words:
                yield "\n\n".join(current)
                current, current_words = [], 0
            current.append(part)
            current_words += words
    if current:
        yield "\n\n".join(current)


def _split_long(paragraph: str, max_words: int) -> Iterator[str]:
    """The paragraph as is when it fits; otherwise runs of whole sentences that each fit."""
    if len(paragraph.split()) <= max_words:
        yield paragraph
        return
    run: list[str] = []
    run_words = 0
    for sentence in _SENTENCE_END.split(paragraph):
        words = len(sentence.split())
        if run and run_words + words > max_words:
            yield " ".join(run)
            run, run_words = [], 0
        run.append(sentence)
        run_words += words
    if run:
        yield " ".join(run)
