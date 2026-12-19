"""Benchmark v2's pieces: the labelled news items, labelling them by hand, and the
reading score, all without Claude or the internet."""

import asyncio
import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from bench.news_labels import ItemToLabel, NewsLabel, label_items, load_labels
from bench.news_reading import ReadingItem, cached_download, read_all, reading_score
from embr_api.chat.fakes import FakeReader
from embr_api.news.fetch import DownloadRefusedError
from embr_api.news.read import NewsForm

TODAY = dt.date(2026, 12, 18)
WORDS = " ".join(["word"] * 100)


def _label(url: str, keep: bool = True, **tags: list[str]) -> NewsLabel:
    return NewsLabel.model_validate(
        {
            "url": url,
            "keep": keep,
            "conditions": tags.get("conditions", []),
            "joints": tags.get("joints", []),
            "topics": tags.get("topics", []),
        }
    )


def _form(keep: bool = True, **changes: Any) -> NewsForm:
    return NewsForm.model_validate(
        {
            "keep": keep,
            "reason": "Useful.",
            "summary": "A short summary.",
            "published_on": None,
            "kind": "gadget",
            "conditions": [],
            "joints": [],
            "topics": [],
            "claims_cure_or_treatment_change": False,
        }
        | changes
    )


def test_labels_load_from_their_file(tmp_path: Path) -> None:
    path = tmp_path / "labels.jsonl"
    path.write_text(_label("https://a.org/1", topics=["gadgets_tools"]).model_dump_json() + "\n")

    assert load_labels(path) == [_label("https://a.org/1", topics=["gadgets_tools"])]


def test_a_label_with_an_unknown_tag_is_refused() -> None:
    with pytest.raises(ValidationError):
        _label("https://a.org/1", topics=["diet"])


def test_labels_hold_no_page_text() -> None:
    assert set(NewsLabel.model_fields) == {"url", "keep", "conditions", "joints", "topics"}


def _item(url: str) -> ItemToLabel:
    return ItemToLabel(
        url=url,
        title="A jar opener",
        site="Arthritis Foundation",
        summary="A short summary.",
        kept=True,
        reason="Useful.",
        conditions=["oa"],
        joints=[],
        topics=["gadgets_tools"],
    )


def _typing(monkeypatch: pytest.MonkeyPatch, *answers: str) -> list[str]:
    """Plays someone typing `answers` in order; gives back the questions asked."""
    asked: list[str] = []
    waiting = list(answers)

    def fake_input(question: str = "") -> str:
        asked.append(question)
        return waiting.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)
    return asked


def test_labelling_saves_after_each_answer_and_stops_on_q(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "labels.jsonl"
    # First: keep it, and the AI's tags are right. Second: stop
    _typing(monkeypatch, "y", "y", "q")

    label_items([_item("https://a.org/1"), _item("https://a.org/2")], path)

    assert load_labels(path) == [
        _label("https://a.org/1", conditions=["oa"], topics=["gadgets_tools"])
    ]


def test_labelling_takes_new_tags_when_the_ai_s_are_wrong(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "labels.jsonl"
    # Drop it; the tags are wrong; then a misspelt joint is asked again
    asked = _typing(monkeypatch, "n", "n", "ra", "kneez", "knees, hips", "")

    label_items([_item("https://a.org/1")], path)

    assert load_labels(path) == [
        _label("https://a.org/1", keep=False, conditions=["ra"], joints=["knees", "hips"])
    ]
    assert sum("Joints" in question for question in asked) == 2


def test_labelling_carries_on_where_it_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "labels.jsonl"
    path.write_text(_label("https://a.org/1").model_dump_json() + "\n")
    asked = _typing(monkeypatch, "y", "y")

    label_items([_item("https://a.org/1"), _item("https://a.org/2")], path)

    assert [label.url for label in load_labels(path)] == ["https://a.org/1", "https://a.org/2"]
    assert len(asked) == 2


def test_a_downloaded_page_is_cached_and_read_from_the_cache_next_time(tmp_path: Path) -> None:
    downloads: list[str] = []

    async def download(url: str) -> str:
        downloads.append(url)
        return "<html>page</html>"

    first = asyncio.run(cached_download("https://a.org/1", download, tmp_path))
    second = asyncio.run(cached_download("https://a.org/1", download, tmp_path))

    assert first == second == "<html>page</html>"
    assert downloads == ["https://a.org/1"]


def test_the_reading_score_counts_right_and_wrong_calls(tmp_path: Path) -> None:
    labels = [
        _label("https://a.org/right", keep=True, joints=["knees"], topics=["exercise_movement"]),
        _label("https://a.org/wrongly-kept", keep=False),
        _label("https://a.org/wrongly-dropped", keep=True),
        _label("https://a.org/dead", keep=True),
        _label("https://a.org/error", keep=True),
    ]
    reader = FakeReader(
        {
            "https://a.org/right": _form(joints=["knees"], topics=["sleep_energy"]),
            "https://a.org/wrongly-kept": _form(keep=True),
            "https://a.org/wrongly-dropped": _form(keep=False),
            "https://a.org/error": None,
        }
    )

    async def download(url: str) -> str:
        if url.endswith("dead"):
            raise DownloadRefusedError("the site answered 404")
        return f"<html><body><article><p>{WORDS}</p></article></body></html>"

    items = asyncio.run(read_all(labels, reader, download, TODAY, tmp_path))
    score = reading_score(items)

    assert (score.keep_right, score.read) == (1, 3)
    assert score.wrongly_kept == ["https://a.org/wrongly-kept"]
    assert score.wrongly_dropped == ["https://a.org/wrongly-dropped"]
    # The right item: conditions and joints match, topics don't. The other two: all match
    assert (score.tags_right, score.tags_total) == (8, 9)
    assert (score.dead, score.errors) == (1, 1)


def test_a_cure_claim_counts_as_dropped_even_if_claude_kept_it(tmp_path: Path) -> None:
    labels = [_label("https://a.org/cure", keep=False)]
    reader = FakeReader({"https://a.org/cure": _form(claims_cure_or_treatment_change=True)})

    async def download(url: str) -> str:
        return f"<html><body><article><p>{WORDS}</p></article></body></html>"

    items = asyncio.run(read_all(labels, reader, download, TODAY, tmp_path))

    assert items == [
        ReadingItem(labels[0], got_keep=False, got_form=items[0].got_form, outcome="read")
    ]
    assert reading_score(items).keep_right == 1


def test_an_old_item_is_judged_by_claude_not_by_its_age(tmp_path: Path) -> None:
    labels = [_label("https://a.org/old", keep=True)]
    reader = FakeReader({"https://a.org/old": _form(published_on="2026-10-01")})

    async def download(url: str) -> str:
        return f"<html><body><article><p>{WORDS}</p></article></body></html>"

    items = asyncio.run(read_all(labels, reader, download, TODAY, tmp_path))

    assert items[0].got_keep is True


def test_reading_records_hold_no_page_text(tmp_path: Path) -> None:
    labels = [_label("https://a.org/1")]

    async def download(url: str) -> str:
        return f"<html><body><article><p>SECRET {WORDS}</p></article></body></html>"

    items = asyncio.run(read_all(labels, FakeReader(), download, TODAY, tmp_path / "cache"))

    assert "SECRET" not in json.dumps(items[0].record())
