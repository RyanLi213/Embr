"""Grading answers by hand, to check the grader: shows 30 answers from an answer
benchmark run (the same 30 every time for that file), each with the pieces it was
written from, and asks whether every claim is backed by them. Grades are saved into
the results file after each answer, so stopping (q or Ctrl+C) loses nothing, and the
next run asks only the rest.

At the end it says how often the grader agreed. Under 80%, the grader needs a
stronger model.

    uv run python -m bench.grade_by_hand bench/results/answers-<date>-<model>-<effort>.json
"""

import argparse
import json
import random
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from bench.scores import GRADER_AGREEMENT_FLOOR, agreement

SAMPLE_SIZE = 30
QUESTION = "Is every claim backed by the pieces? (y/n, q to stop) "


def pick(
    records: Sequence[Mapping[str, Any]], n: int = SAMPLE_SIZE, seed: int = 0
) -> list[Mapping[str, Any]]:
    """`n` answered and graded records, the same ones every time, sorted by id."""
    graded = [r for r in records if r["outcome"] == "answered" and r["verdict"] is not None]
    # Not for security: a fixed seed just makes the sample repeatable
    chosen = random.Random(seed).sample(graded, min(n, len(graded)))  # noqa: S311
    return sorted(chosen, key=lambda record: str(record["id"]))


def _show(record: Mapping[str, Any], number: int, total: int) -> None:
    print(f"\n--- Answer {number} of {total} ({record['id']}) ---")
    print(f"Question: {record['question']}\n")
    for index, piece in enumerate(record["pieces"], start=1):
        print(f"[{index}] {piece['heading']}\n{piece['text']}\n")
    print(f"Answer: {record['answer']}\n")


def _ask() -> bool | None:
    """True for y, False for n, None to stop."""
    while True:
        try:
            typed = input(QUESTION).strip().lower()
        except (KeyboardInterrupt, EOFError):
            print()
            return None
        if typed in ("y", "n"):
            return typed == "y"
        if typed == "q":
            return None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("results", type=Path, help="an answers-*.json file from bench.answers")
    args = parser.parse_args(argv)

    path: Path = args.results
    results = json.loads(path.read_text(encoding="utf-8"))
    hand: dict[str, bool] = results.setdefault("hand_grades", {})
    picked = pick(results["records"])

    for number, record in enumerate(picked, start=1):
        if record["id"] in hand:
            continue
        _show(record, number, len(picked))
        grade = _ask()
        if grade is None:
            break
        hand[record["id"]] = grade
        path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    grader = {str(r["id"]): bool(r["verdict"]["supported"]) for r in picked}
    agreed, both = agreement(grader, hand)
    if both < len(picked):
        print(f"Graded {both} of {len(picked)}. Run it again to carry on.")
    if both:
        print(f"The grader agreed with you on {agreed} of {both} answers.")
        if agreed / both < GRADER_AGREEMENT_FLOOR:
            print(
                "That's under 80%: switch the grader to a stronger model "
                "(the design says Opus) once there's credit."
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
