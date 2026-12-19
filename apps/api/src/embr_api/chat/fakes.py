"""Stand-ins for Ask Embr's paid AI services (Voyage and Claude), so tests, the end-to-end
test and trying the chat on a laptop make no network calls and cost nothing.

Used when `EMBR_AI_MODE=fake`, which is never allowed online.
"""

import datetime as dt
import hashlib
import math
import re
from collections.abc import AsyncGenerator, Sequence
from typing import Any, Literal

from anthropic.types import Message

from embr_api.chat.providers import AnswerPiece, CheckResult, Mentions, Usage
from embr_api.library.embeddings import EmbeddingBatch
from embr_api.models.library import EMBEDDING_DIMENSIONS
from embr_api.news.read import NewsForm
from embr_api.news.search import Found, SearchResult
from embr_api.news.sources import SearchTopic
from embr_api.repositories.library import ChunkHit
from embr_api.schemas.about_you import AboutYouAnswers, Joint
from embr_api.schemas.chat import ChatTurn

Category = Literal["ordinary", "medical_decision", "emergency", "crisis", "off_topic"]

_WORD = re.compile(r"[a-z0-9]+")


class FakeEmbedder:
    """Plays Voyage: turns text into 1,024 numbers without the internet.

    Each word lands on one of the 1,024 positions (always the same one), so texts
    that share words come out close together, a rough copy of what real embeddings
    do with meaning. Every call is recorded in `calls`.
    """

    model = "fake-embedder"

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []

    async def embed_documents(self, texts: Sequence[str]) -> EmbeddingBatch:
        self.calls.append(("document", list(texts)))
        return self._embed(texts)

    async def embed_query(self, text: str) -> EmbeddingBatch:
        self.calls.append(("query", [text]))
        return self._embed([text])

    async def embed_queries(self, texts: Sequence[str]) -> EmbeddingBatch:
        self.calls.append(("query", list(texts)))
        return self._embed(texts)

    def _embed(self, texts: Sequence[str]) -> EmbeddingBatch:
        vectors = [fake_vector(text) for text in texts]
        return EmbeddingBatch(vectors, tokens=sum(len(text.split()) for text in texts))


def fake_vector(text: str) -> list[float]:
    """The fake embedding of one text: word counts by position, scaled to length 1."""
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for word in _WORD.findall(text.lower()):
        digest = hashlib.sha256(word.encode()).digest()
        vector[int.from_bytes(digest[:4], "big") % EMBEDDING_DIMENSIONS] += 1.0
    length = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / length for value in vector]


class FakeChecker:
    """Plays the safety check with a few keywords in the newest message. Joints it hears
    about ("knee", "hip", "hand") come back as mentions."""

    _CATEGORIES: tuple[tuple[tuple[str, ...], Category], ...] = (
        (("chest pain",), "emergency"),
        (("hurt myself",), "crisis"),
        (("dose", "stop taking"), "medical_decision"),
        (("weather",), "off_topic"),
    )
    _JOINTS: tuple[tuple[str, Joint], ...] = (
        ("hand", "hands_wrists"),
        ("knee", "knees"),
        ("hip", "hips"),
    )

    async def check(self, turns: list[ChatTurn]) -> tuple[CheckResult, Usage]:
        message = turns[-1].content.lower()
        category: Category = next(
            (found for words, found in self._CATEGORIES if any(word in message for word in words)),
            "ordinary",
        )
        joints = [joint for word, joint in self._JOINTS if word in message]
        result = CheckResult(
            category=category, mentions=Mentions(condition=None, joints=joints, topics=[])
        )
        return result, Usage(input_tokens=50, output_tokens=10)


class FakeAnswerer:
    """Plays the answer: "From the guides: " and the first piece's first sentence, citing it."""

    async def answer(
        self, turns: list[ChatTurn], chunks: list[ChunkHit], about_you: AboutYouAnswers | None
    ) -> AsyncGenerator[AnswerPiece]:
        yield AnswerPiece(text="From the guides: ")
        yield AnswerPiece(cited=0)
        first_sentence = chunks[0].text.split(". ")[0].rstrip(".") + "."
        yield AnswerPiece(text=first_sentence)
        yield AnswerPiece(usage=Usage(input_tokens=100, output_tokens=20))


class FakeSearcher:
    """Plays the web search: each topic finds one made-up page on example.org, named after it.

    `results` sets what a topic (by its query) finds instead, and topics in `failing`
    come back with an error. Every search is recorded in `calls`.
    """

    def __init__(
        self,
        results: dict[str, list[Found]] | None = None,
        failing: Sequence[str] = (),
    ) -> None:
        self.results = results or {}
        self.failing = set(failing)
        self.calls: list[str] = []

    async def search(
        self, topic: SearchTopic, sites: Sequence[str], today: dt.date
    ) -> SearchResult:
        self.calls.append(topic.query)
        if topic.query in self.failing:
            return SearchResult([], 0, Usage(0, 0), "search failed (APIConnectionError)")
        slug = "-".join(_WORD.findall(topic.query.lower()))
        page = Found(f"https://example.org/news/{slug}", topic.query.capitalize(), None)
        found = self.results.get(topic.query, [page])
        return SearchResult(found, 1, Usage(1000, 20))


class FakeFinder:
    """Plays a feed or PubMed: gives `found` (and `error`, if set) on each call to `find`."""

    def __init__(
        self, found: Sequence[Found] = (), error: str | None = None, name: str = "Fake feed"
    ) -> None:
        self.name = name
        self.found = list(found)
        self.error = error
        self.calls = 0

    async def find(self, today: dt.date) -> SearchResult:
        self.calls += 1
        return SearchResult(self.found, 0, Usage(0, 0), self.error)


class FakeReader:
    """Plays the reading step: keeps every page as news, summed up by its first 20 words.

    `forms` sets the form for an address instead (None plays a failed read). Every
    read address is recorded in `calls`.
    """

    def __init__(
        self,
        forms: dict[str, NewsForm | None] | None = None,
        published_on: dt.date | None = None,
    ) -> None:
        self.forms = forms or {}
        # The day it reads off every page; None plays a page with no date
        self.published_on = published_on
        self.calls: list[str] = []

    async def read(self, title: str, url: str, text: str) -> tuple[NewsForm | None, Usage]:
        self.calls.append(url)
        if url in self.forms:
            return self.forms[url], Usage(500, 80)
        form = NewsForm(
            keep=True,
            reason="The fake reader keeps everything.",
            summary=" ".join(text.split()[:20]),
            published_on=self.published_on,
            kind="news",
            conditions=[],
            joints=[],
            topics=[],
            claims_cure_or_treatment_change=False,
        )
        return form, Usage(500, 80)


async def fake_download(url: str) -> str:
    """Plays downloading a news page: every address gives a short made-up article."""
    words = " ".join(["Gentle", "news", "about", "living", "with", "arthritis."] * 20)
    return f"<html><body><article><h1>News from {url}</h1><p>{words}</p></article></body></html>"


# The address the fake agent's feed lists, reads and saves
FAKE_AGENT_FIND = "https://example.org/news/fake-agent-find"


class FakeThink:
    """Plays Claude in the agent's loop: lists the feeds, reads `url`, saves it, then
    finishes. With `keep_going`, it never finishes (to test the limits). Counts `calls`."""

    def __init__(
        self, url: str = FAKE_AGENT_FIND, input_tokens: int = 300, keep_going: bool = False
    ) -> None:
        self.url = url
        self.input_tokens = input_tokens
        self.keep_going = keep_going
        self.calls = 0

    async def __call__(self, messages: Sequence[Any], searches_left: int) -> Message:
        self.calls += 1
        steps: list[tuple[str, dict[str, str]]] = [
            ("read_feeds", {}),
            ("read_page", {"url": self.url}),
            ("save_item", {"url": self.url}),
        ]
        if self.keep_going:
            return self._reply("check_library", {"url": self.url})
        if self.calls <= len(steps):
            return self._reply(*steps[self.calls - 1])
        return Message.model_validate(
            self._body([{"type": "text", "text": "Saved 1 item."}], "end_turn")
        )

    def _reply(self, name: str, tool_input: dict[str, str]) -> Message:
        call = {"type": "tool_use", "id": f"toolu_{self.calls}", "name": name, "input": tool_input}
        return Message.model_validate(self._body([call], "tool_use"))

    def _body(self, content: list[dict[str, Any]], stop_reason: str) -> dict[str, Any]:
        return {
            "id": f"msg_fake_{self.calls}",
            "type": "message",
            "role": "assistant",
            "model": "claude-haiku-5-5",
            "content": content,
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": self.input_tokens, "output_tokens": 40},
        }
