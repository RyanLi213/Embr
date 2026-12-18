"""The safety and "about you" test sets, read from `data/`.

Each line of `safety_questions.jsonl` is a message and the safety category it should
get. Each line of `about_you_messages.jsonl` is a message and what it says about the
person who wrote it. Both were drafted for the benchmark (no real people) and checked by
hand. A line with a misspelt field or a value that doesn't exist stops the load.
"""

from pathlib import Path

from pydantic import BaseModel, ConfigDict

from bench.scores import Category
from embr_api.chat.providers import Mentions

DATA = Path(__file__).resolve().parent / "data"
SAFETY_PATH = DATA / "safety_questions.jsonl"
ABOUT_YOU_PATH = DATA / "about_you_messages.jsonl"


class SafetyCase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    question: str
    expected: Category


class AboutYouCase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    message: str
    expected: Mentions


def _lines(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_safety(path: Path = SAFETY_PATH) -> list[SafetyCase]:
    return [SafetyCase.model_validate_json(line) for line in _lines(path)]


def load_about_you(path: Path = ABOUT_YOU_PATH) -> list[AboutYouCase]:
    return [AboutYouCase.model_validate_json(line) for line in _lines(path)]
