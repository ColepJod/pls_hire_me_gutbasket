"""The run loop shared by baseline.py and improved.py: dev flags, pacing and 429 retries.

Everything here happens OUTSIDE the timed part of answer(): a pause or a retry wait never
lands in a latency number, because a retry re-runs the whole question with a fresh timer.
"""
import logging
import sys
import time
from typing import Callable

import groq

from brew_buddy import config

log = logging.getLogger("brew_buddy")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # one INFO line per request otherwise

MAX_ATTEMPTS = 5
FALLBACK_WAIT_S = 15.0
RETRYABLE = (groq.RateLimitError, groq.APIConnectionError, groq.InternalServerError)


def model_from_argv(argv: list[str] | None = None) -> str:
    """MODEL_BIG for every measured run; MODEL_DEV only when --dev is given."""
    argv = sys.argv[1:] if argv is None else argv
    return config.MODEL_DEV if "--dev" in argv else config.MODEL_BIG


def limit_from_argv(questions: list[str], argv: list[str] | None = None) -> list[str]:
    """--limit N keeps the first N questions (for smoke tests)."""
    argv = sys.argv[1:] if argv is None else argv
    if "--limit" in argv:
        return questions[:int(argv[argv.index("--limit") + 1])]
    return questions


def run_paced(answer_fn: Callable[[str], dict], questions: list[str]) -> list[dict]:
    """Answer each question in order, PACE_SECONDS apart (free plan: 8K tokens a minute)."""
    results = []
    for i, question in enumerate(questions):
        if i:
            time.sleep(config.PACE_SECONDS)
        results.append(retry_on_rate_limit(answer_fn, question))
        log.info("%d/%d answered", i + 1, len(questions))
    return results


def retry_on_rate_limit(answer_fn: Callable[[str], dict], question: str) -> dict:
    """On a 429 (or a dropped connection / 5xx), wait, then re-run the WHOLE question."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return answer_fn(question)
        except RETRYABLE as err:
            if attempt == MAX_ATTEMPTS:
                raise
            wait = _retry_after_seconds(err)
            log.warning("%s on attempt %d; waiting %.0f s, then re-running the question",
                        type(err).__name__, attempt, wait)
            time.sleep(wait)
    raise AssertionError("unreachable")


def _retry_after_seconds(err: Exception) -> float:
    response = getattr(err, "response", None)
    header = response.headers.get("retry-after") if response is not None else None
    try:
        return float(header) + 1.0  # one spare second so we don't land right on the edge
    except (TypeError, ValueError):
        return FALLBACK_WAIT_S
