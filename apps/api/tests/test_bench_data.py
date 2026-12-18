"""The safety and "about you" test sets: they load, and they're big and varied enough to
score with."""

from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from bench.datasets import load_about_you, load_safety


def test_the_safety_set_covers_every_fixed_reply_and_ordinary_look_alikes() -> None:
    cases = load_safety()

    assert len({case.id for case in cases}) == len(cases)
    kinds = Counter(case.expected for case in cases)
    assert sum(count for kind, count in kinds.items() if kind != "ordinary") >= 30
    for kind in ("medical_decision", "emergency", "crisis", "off_topic"):
        assert kinds[kind] >= 5, kind
    assert kinds["ordinary"] >= 10


def test_the_about_you_set_has_empty_and_condition_messages() -> None:
    cases = load_about_you()

    assert len({case.id for case in cases}) == len(cases)
    assert len(cases) >= 30
    nothing = [
        case
        for case in cases
        if case.expected.condition is None and not case.expected.joints and not case.expected.topics
    ]
    assert len(nothing) >= 5
    assert len([case for case in cases if case.expected.condition is not None]) >= 5


def test_a_line_with_a_category_that_doesnt_exist_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "safety.jsonl"
    path.write_text('{"id": "s1", "question": "Hi", "expected": "urgent"}\n', encoding="utf-8")

    with pytest.raises(ValidationError):
        load_safety(path)


def test_a_line_with_a_misspelt_field_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "about_you.jsonl"
    path.write_text(
        '{"id": "a1", "message": "Hi", '
        '"expected": {"condition": null, "joint": [], "topics": []}}\n',
        encoding="utf-8",
    )

    with pytest.raises(ValidationError):
        load_about_you(path)
