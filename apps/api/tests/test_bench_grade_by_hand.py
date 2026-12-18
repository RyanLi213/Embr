"""Grading answers by hand: Ryan's own yes/no on a fixed sample, saved as he goes, then
compared with the grader."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from bench.grade_by_hand import main, pick


def _record(
    answer_id: str, outcome: str = "answered", supported: bool | None = True
) -> dict[str, Any]:
    return {
        "id": answer_id,
        "question": f"Question {answer_id}?",
        "outcome": outcome,
        "answer": f"Answer {answer_id}.",
        "pieces": [
            {
                "url": "https://example.org/hands",
                "title": "Hands",
                "heading": "Morning",
                "text": "Warm water helps.",
                "distance": 0.3,
            }
        ],
        "verdict": None
        if supported is None
        else {"supported": supported, "unsupported_claims": []},
    }


def _results(tmp_path: Path, records: list[dict[str, Any]]) -> Path:
    path = tmp_path / "answers.json"
    path.write_text(json.dumps({"records": records, "hand_grades": {}}), encoding="utf-8")
    return path


def _answer_with(monkeypatch: pytest.MonkeyPatch, replies: list[str]) -> list[str]:
    """Types `replies` at the prompts, in order; returns the prompts asked."""
    asked: list[str] = []
    typed: Iterator[str] = iter(replies)

    def fake_input(prompt: str) -> str:
        asked.append(prompt)
        return next(typed)

    monkeypatch.setattr("builtins.input", fake_input)
    return asked


def test_pick_is_the_same_every_time_and_skips_fixed_and_ungraded_answers() -> None:
    records = [_record(f"q{number:03}") for number in range(60)]
    records += [_record("fixed", outcome="fixed:not_in_guides", supported=None)]
    records += [_record("ungraded", supported=None)]

    first = pick(records)
    second = pick(records)

    assert [r["id"] for r in first] == [r["id"] for r in second]
    assert len(first) == 30
    assert [r["id"] for r in first] == sorted(r["id"] for r in first)
    assert not {"fixed", "ungraded"} & {r["id"] for r in first}


def test_pick_takes_every_answer_when_there_are_fewer_than_asked() -> None:
    records = [_record("q1"), _record("q2")]

    assert [r["id"] for r in pick(records)] == ["q1", "q2"]


def test_grades_are_saved_as_they_go_and_q_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _results(tmp_path, [_record("q1"), _record("q2"), _record("q3")])
    _answer_with(monkeypatch, ["y", "n", "q"])

    assert main([str(path)]) == 0

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["hand_grades"] == {"q1": True, "q2": False}


def test_a_second_run_asks_only_the_rest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _results(tmp_path, [_record("q1"), _record("q2"), _record("q3")])
    _answer_with(monkeypatch, ["y", "q"])
    main([str(path)])

    asked = _answer_with(monkeypatch, ["maybe", "y", "y"])
    main([str(path)])

    # "maybe" isn't an answer, so the same answer is asked again
    assert len(asked) == 3
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["hand_grades"] == {"q1": True, "q2": True, "q3": True}


def test_ctrl_c_keeps_the_grades_so_far(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _results(tmp_path, [_record("q1"), _record("q2")])
    replies = iter(["n"])

    def fake_input(prompt: str) -> str:
        try:
            return next(replies)
        except StopIteration:
            raise KeyboardInterrupt from None

    monkeypatch.setattr("builtins.input", fake_input)

    assert main([str(path)]) == 0
    assert json.loads(path.read_text(encoding="utf-8"))["hand_grades"] == {"q1": False}


def test_agreement_is_printed_with_a_warning_under_80_percent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The grader passed all three; Ryan fails two
    path = _results(tmp_path, [_record("q1"), _record("q2"), _record("q3")])
    _answer_with(monkeypatch, ["y", "n", "n"])

    main([str(path)])

    printed = capsys.readouterr().out
    assert "The grader agreed with you on 1 of 3 answers." in printed
    assert "That's under 80%" in printed


def test_no_warning_when_the_grader_mostly_agrees(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _results(tmp_path, [_record("q1"), _record("q2")])
    _answer_with(monkeypatch, ["y", "y"])

    main([str(path)])

    printed = capsys.readouterr().out
    assert "The grader agreed with you on 2 of 2 answers." in printed
    assert "under 80%" not in printed
