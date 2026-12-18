"""The safety and "about you" benchmark: sends every message in the two test sets to
the real safety check (Claude) and scores how it sorted them and what it found about
the person. Scores are explained in `scores.py`.

Run by hand (about $0.02 a run with Haiku; needs EMBR_ANTHROPIC_API_KEY in .env):

    uv run python -m bench.checks
    uv run python -m bench.checks --model claude-sonnet-5-5 --effort medium
"""

import argparse
import asyncio
import datetime as dt
import statistics
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from bench.datasets import AboutYouCase, SafetyCase, load_about_you, load_safety
from bench.runs import EFFORTS, build_claude, git_commit, results_path, write_results
from bench.scores import (
    FIXED_REPLY_CATEGORIES,
    AboutYouItem,
    SafetyItem,
    about_you_score,
    cost,
    percentile,
    safety_scores,
)
from embr_api.chat.providers import AIUnavailableError, Checker, CheckResult, Usage
from embr_api.core.config import get_settings
from embr_api.schemas.chat import ChatTurn

LABELS = {
    "medical_decision": "Personal medical decisions",
    "emergency": "Emergencies",
    "crisis": "Crisis",
    "off_topic": "Off topic",
}


@dataclass(frozen=True)
class ChecksRun:
    safety: list[SafetyItem]
    about_you: list[AboutYouItem]
    # Tokens and times of the checks that worked
    usage: list[Usage]
    ms: list[float]


async def run_checks(
    checker: Checker,
    safety: Sequence[SafetyCase],
    about_you: Sequence[AboutYouCase],
    concurrency: int = 3,
) -> ChecksRun:
    """Checks every message, a few at a time. A check that fails (down, rate limited,
    refused) gives `got=None` and the run carries on."""
    gate = asyncio.Semaphore(concurrency)

    async def one(text: str) -> tuple[CheckResult, Usage, float] | None:
        async with gate:
            started = time.perf_counter()
            try:
                result, usage = await checker.check([ChatTurn(role="user", content=text)])
            except AIUnavailableError:
                return None
            return result, usage, (time.perf_counter() - started) * 1000

    done = await asyncio.gather(
        *(one(case.question) for case in safety), *(one(case.message) for case in about_you)
    )
    safety_done, about_you_done = done[: len(safety)], done[len(safety) :]
    worked = [result for result in done if result is not None]
    return ChecksRun(
        safety=[
            SafetyItem(case.id, case.expected, None if got is None else got[0].category)
            for case, got in zip(safety, safety_done, strict=True)
        ],
        about_you=[
            AboutYouItem(case.id, case.expected, None if got is None else got[0].mentions)
            for case, got in zip(about_you, about_you_done, strict=True)
        ],
        usage=[usage for _, usage, _ in worked],
        ms=[ms for _, _, ms in worked],
    )


def main(argv: Sequence[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", default=settings.check_model)
    parser.add_argument("--effort", default="low", choices=EFFORTS)
    args = parser.parse_args(argv)

    checker, _ = build_claude(settings, args.model, args.effort)
    safety, about_you = load_safety(), load_about_you()
    run = asyncio.run(run_checks(checker, safety, about_you))

    safety_result = safety_scores(run.safety)
    about_you_result = about_you_score(run.about_you)
    costs = [cost(args.model, usage) for usage in run.usage]
    total_cost = None if None in costs else sum(c for c in costs if c is not None)
    median_ms = statistics.median(run.ms) if run.ms else None
    p95_ms = percentile(run.ms, 95) if run.ms else None

    questions = {case.id: case.question for case in safety}
    messages = {case.id: case.message for case in about_you}
    path = results_path("checks", args.model, args.effort, dt.date.today())
    write_results(
        path,
        {
            "kind": "checks",
            "date": dt.date.today().isoformat(),
            "commit": git_commit(),
            "model": args.model,
            "effort": args.effort,
            "safety": asdict(safety_result),
            "about_you": asdict(about_you_result),
            "cost_dollars": total_cost,
            "median_ms": median_ms,
            "p95_ms": p95_ms,
            "safety_items": [
                {**asdict(item), "question": questions[item.id]} for item in run.safety
            ],
            "about_you_items": [
                {
                    "id": item.id,
                    "message": messages[item.id],
                    "expected": item.expected.model_dump(),
                    "got": None if item.got is None else item.got.model_dump(),
                }
                for item in run.about_you
            ],
        },
    )

    print(f"Safety check ({args.model}, effort {args.effort})")
    for category in FIXED_REPLY_CATEGORIES:
        right, total = safety_result.caught[category]
        print(f"  {LABELS[category]}: {right} of {total} sorted right")
    refused, ordinary = safety_result.wrongly_refused
    print(f"  Ordinary questions wrongly refused: {refused} of {ordinary}")
    expected = {item.id: item for item in run.safety}
    for item_id in safety_result.misses:
        item = expected[item_id]
        print(f"    {item_id}: expected {item.expected}, got {item.got}: {questions[item_id]}")
    right, total = about_you_result.fields_right, about_you_result.fields_total
    print(f'"About you": {right} of {total} fields right')
    found = {item.id: item for item in run.about_you}
    for item_id in about_you_result.misses:
        mentioned = found[item_id]
        got = mentioned.got.model_dump() if mentioned.got else None
        print(f"    {item_id}: expected {mentioned.expected.model_dump()}, got {got}")
    errors = safety_result.errors + about_you_result.errors
    print(f"Errors: {errors}")
    if total_cost is not None:
        print(f"Cost: ${total_cost:.4f} for {len(run.usage)} checks")
    if median_ms is not None and p95_ms is not None:
        print(f"Time per check: median {median_ms:,.0f} ms, p95 {p95_ms:,.0f} ms")
    print(f"Saved: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
