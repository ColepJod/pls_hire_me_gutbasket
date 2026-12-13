"""The cost formula and compare.py's medians: the two places where honest numbers go wrong."""
import pytest

import compare
from brew_buddy import config, pricing


def test_plan_worked_example():
    # Section 7: 1,100 input of which 1,000 cached, 300 output -> $0.000416
    assert pricing.cost_usd(1100, 1000, 300) == pytest.approx(0.000416)


def test_cached_tokens_are_charged_once_at_the_cached_price():
    assert pricing.cost_usd(1000, 1000, 0) == pytest.approx(1000 * pricing.CACHED_INPUT_USD_PER_M / 1e6)
    assert pricing.cost_usd(1000, 0, 0) == pytest.approx(1000 * pricing.INPUT_USD_PER_M / 1e6)


def test_inr_uses_usd_inr_from_config():
    assert pricing.cost_inr(1200, 0, 100) == pytest.approx(pricing.cost_usd(1200, 0, 100) * config.USD_INR)


def test_skipped_question_costs_nothing():
    assert pricing.cost_inr(0, 0, 0) == 0


def test_more_cached_than_input_is_refused():
    with pytest.raises(ValueError):
        pricing.cost_usd(100, 200, 0)


def _row(question, tok_in, cached, out, latency):
    return {"question": question, "input_tokens": tok_in, "cached_tokens": cached,
            "output_tokens": out, "latency_s": latency,
            "cost_inr": pricing.cost_inr(tok_in, cached, out)}


def test_medians_are_per_question_then_averaged():
    runs = {
        1: [_row("a", 100, 0, 10, 1.0), _row("b", 0, 0, 0, 0.0)],
        2: [_row("a", 100, 0, 50, 9.0), _row("b", 0, 0, 0, 0.0)],   # one slow, long run
        3: [_row("a", 100, 0, 20, 2.0), _row("b", 0, 0, 0, 0.0)],
    }
    medians = compare.question_medians(runs)
    assert medians[0]["output_tokens"] == 20 and medians[0]["latency_s"] == 2.0  # not the mean (~26.7, 4.0)
    assert medians[1]["input_tokens"] == 0                                       # a skip stays in at 0
    s = compare.summary(medians)
    assert s["output_tokens"] == 10            # (20 + 0) / 2: the skipped question is in the average
    assert s["latency_s"] == 1.0


def test_cached_share_is_of_input():
    runs = {1: [_row("a", 1000, 800, 10, 1.0), _row("b", 1000, 0, 10, 1.0)]}
    assert compare.summary(compare.question_medians(runs))["cached_share"] == pytest.approx(0.4)


def test_runs_with_different_questions_are_refused():
    with pytest.raises(ValueError):
        compare.question_medians({1: [_row("a", 1, 0, 1, 1.0)], 2: [_row("b", 1, 0, 1, 1.0)]})
