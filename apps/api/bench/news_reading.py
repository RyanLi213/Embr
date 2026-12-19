"""The reading score, run by hand (about $0.05 a run): Claude reads each labelled item
again, and its calls are checked against Ryan's labels: keep or drop (share right,
plus which items were wrongly kept or dropped) and the tags (conditions, joints and
topics right, like the "about you" score). Pages that are gone are counted apart.

Downloaded pages are kept in `bench/cache/` (git ignores it), so every run reads the
same text. The age rule is left out: items are read again weeks after they came out.

    uv run python -m bench.news_reading
"""

import asyncio
import datetime as dt
import functools
import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import httpx

from bench.news_labels import NewsLabel, load_labels
from bench.runs import anthropic_client, git_commit, results_path, write_results
from embr_api.core.config import get_settings
from embr_api.library.extract import ExtractionError
from embr_api.news.collect import NEWS_USER_AGENT
from embr_api.news.extract import extract_article
from embr_api.news.fetch import Download, DownloadRefusedError, Fetch, download
from embr_api.news.pubmed import PAPER_PREFIX, PubMedError, fetch_abstracts
from embr_api.news.read import ClaudeReader, NewsForm, Reader, check_form

CACHE = Path(__file__).resolve().parent / "cache"
MODEL = "claude-haiku-5-5"


@dataclass(frozen=True)
class ReadingItem:
    label: NewsLabel
    # What Claude's form came to after our own rules; None when it wasn't read
    got_keep: bool | None
    got_form: NewsForm | None
    outcome: Literal["read", "dead", "error"]

    def record(self) -> dict[str, Any]:
        """What's saved in the results: the labels and Claude's calls, never page text."""
        form = self.got_form
        return {
            "url": self.label.url,
            "outcome": self.outcome,
            "label": self.label.model_dump(mode="json"),
            "got": None
            if form is None
            else {
                "keep": self.got_keep,
                "conditions": form.conditions,
                "joints": form.joints,
                "topics": form.topics,
            },
        }


@dataclass(frozen=True)
class ReadingScore:
    keep_right: int
    read: int
    wrongly_kept: list[str]
    wrongly_dropped: list[str]
    tags_right: int
    tags_total: int
    dead: int
    errors: int


async def cached_download(url: str, download: Download, cache: Path = CACHE) -> str:
    """The page from the cache, or downloaded and put in the cache."""
    path = cache / f"{hashlib.sha256(url.encode()).hexdigest()}.html"
    cached = _read_cache(path)
    if cached is not None:
        return cached
    html = await download(url)
    _write_cache(path, html)
    return html


async def cached_abstract(url: str, fetch: Fetch, cache: Path = CACHE) -> str:
    """A PubMed paper's title and abstract, from the cache or from PubMed's API (its page
    refuses programs). Raises DownloadRefusedError when the paper has no abstract."""
    path = cache / f"{hashlib.sha256(url.encode()).hexdigest()}.txt"
    cached = _read_cache(path)
    if cached is not None:
        return cached
    pmid = url.rstrip("/").rsplit("/", 1)[-1]
    papers = await fetch_abstracts(fetch, [pmid])
    if not papers or papers[0].text is None:
        raise DownloadRefusedError("the paper has no abstract")
    _write_cache(path, papers[0].text)
    return papers[0].text


async def _title_and_text(
    url: str, download: Download, fetch: Fetch | None, cache: Path
) -> tuple[str, str]:
    """What the job gave Claude for this address: an abstract, or the page's article."""
    if url.startswith(PAPER_PREFIX):
        if fetch is None:
            raise DownloadRefusedError("no way to ask PubMed")
        text = await cached_abstract(url, fetch, cache)
        return text.split("\n\n", 1)[0], text
    article = extract_article(await cached_download(url, download, cache))
    return article.title, article.text


# Small files read one at a time by a script, so plain (blocking) file reads are fine
def _read_cache(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.exists() else None


def _write_cache(path: Path, html: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")


async def read_all(
    labels: Sequence[NewsLabel],
    reader: Reader,
    download: Download,
    today: dt.date,
    cache: Path = CACHE,
    *,
    fetch: Fetch | None = None,
) -> list[ReadingItem]:
    """Re-reads every labelled item the way the job did; `fetch` asks PubMed's API."""
    items: list[ReadingItem] = []
    for label in labels:
        try:
            title, text = await _title_and_text(label.url, download, fetch, cache)
        except (DownloadRefusedError, ExtractionError, PubMedError):
            items.append(ReadingItem(label, None, None, "dead"))
            continue
        form, _ = await reader.read(title, label.url, text)
        if form is None:
            items.append(ReadingItem(label, None, None, "error"))
            continue
        # Judged on the day it came out, so the age rule never drops it
        verdict = check_form(
            form,
            form.published_on or today,
            require_date=not label.url.startswith(PAPER_PREFIX),
        )
        items.append(ReadingItem(label, verdict.kept, form, "read"))
    return items


def reading_score(items: Sequence[ReadingItem]) -> ReadingScore:
    keep_right = tags_right = tags_total = 0
    wrongly_kept: list[str] = []
    wrongly_dropped: list[str] = []
    read = [item for item in items if item.outcome == "read" and item.got_form is not None]
    for item in read:
        form, label = item.got_form, item.label
        assert form is not None  # noqa: S101 - filtered above, for the type checker
        if item.got_keep == label.keep:
            keep_right += 1
        elif item.got_keep:
            wrongly_kept.append(label.url)
        else:
            wrongly_dropped.append(label.url)
        fields = (
            set(form.conditions) == set(label.conditions),
            set(form.joints) == set(label.joints),
            set(form.topics) == set(label.topics),
        )
        tags_right += sum(fields)
        tags_total += len(fields)
    return ReadingScore(
        keep_right=keep_right,
        read=len(read),
        wrongly_kept=wrongly_kept,
        wrongly_dropped=wrongly_dropped,
        tags_right=tags_right,
        tags_total=tags_total,
        dead=sum(1 for item in items if item.outcome == "dead"),
        errors=sum(1 for item in items if item.outcome == "error"),
    )


async def _run(
    labels: Sequence[NewsLabel], today: dt.date
) -> list[ReadingItem]:  # pragma: no cover
    reader = ClaudeReader(anthropic_client(get_settings()), MODEL)
    async with httpx.AsyncClient(headers={"User-Agent": NEWS_USER_AGENT}) as web:
        fetch = functools.partial(download, web)
        return await read_all(labels, reader, fetch, today, fetch=fetch)


def main() -> int:  # pragma: no cover - calls Claude, run by hand
    labels = load_labels()
    if not labels:
        print("No labelled items yet. Run python -m bench.news_labels first.")
        return 2
    today = dt.date.today()
    items = asyncio.run(_run(labels, today))
    score = reading_score(items)
    path = results_path("news-reading", MODEL, "low", today)
    write_results(
        path,
        {
            "commit": git_commit(),
            "model": MODEL,
            "score": score.__dict__,
            "records": [item.record() for item in items],
        },
    )
    if score.read:
        print(f"Keep or drop right: {score.keep_right} of {score.read}")
        print(f"Wrongly kept: {len(score.wrongly_kept)}")
        print(f"Wrongly dropped: {len(score.wrongly_dropped)}")
        print(f"Tags right: {score.tags_right} of {score.tags_total}")
    print(f"Pages gone: {score.dead}, Claude errors: {score.errors}")
    print(f"Saved: {path}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
