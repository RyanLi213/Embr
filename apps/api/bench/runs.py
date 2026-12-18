"""What the benchmark scripts that call Claude share: the Claude steps to run, where the
results go, and which version of the code made them."""

import datetime as dt
import json
import subprocess
from pathlib import Path
from typing import Any, get_args

from anthropic import AsyncAnthropic

from embr_api.chat.claude import ClaudeAnswerer, ClaudeChecker, Effort
from embr_api.core.config import Settings

RESULTS_DIR = Path(__file__).resolve().parent / "results"
EFFORTS: tuple[str, ...] = get_args(Effort)


def anthropic_client(settings: Settings) -> AsyncAnthropic:
    """Claude for a benchmark run. Stops the script (exit code 2) when there's no key."""
    if not settings.anthropic_api_key:
        print("EMBR_ANTHROPIC_API_KEY isn't set. Add it to apps/api/.env first.")
        raise SystemExit(2)
    # More retries than the chat: a run sends many questions, and a rate limit should
    # wait and try again before it counts as an error
    return AsyncAnthropic(
        api_key=settings.anthropic_api_key.get_secret_value(), timeout=60.0, max_retries=4
    )


def build_claude(
    settings: Settings, model: str, effort: Effort
) -> tuple[ClaudeChecker, ClaudeAnswerer]:
    """The real check and answer steps, on the model and effort asked for."""
    client = anthropic_client(settings)
    return ClaudeChecker(client, model, effort), ClaudeAnswerer(client, model, effort)


def numbered_path(name: str, folder: Path = RESULTS_DIR) -> Path:
    """`<name>.json`, or `<name>-2.json`, `-3` and so on when it's taken, so a second
    run the same day never overwrites the first."""
    path = folder / f"{name}.json"
    number = 2
    while path.exists():
        path = folder / f"{name}-{number}.json"
        number += 1
    return path


def results_path(
    kind: str, model: str, effort: str, today: dt.date, folder: Path = RESULTS_DIR
) -> Path:
    """`<kind>-<date>-<model>-<effort>.json`, numbered when it's taken."""
    return numbered_path(f"{kind}-{today.isoformat()}-{model}-{effort}", folder)


def git_commit() -> str:
    """The commit the code was at, ending in "-dirty" when there were uncommitted changes."""
    try:
        done = subprocess.run(
            ["git", "describe", "--always", "--dirty"],  # noqa: S607 (git from PATH)
            capture_output=True,
            text=True,
            check=True,
            cwd=Path(__file__).resolve().parent,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return done.stdout.strip()


def write_results(path: Path, results: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
