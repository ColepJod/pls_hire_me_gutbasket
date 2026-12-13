"""The results table, from every filed run in results/ and the blind scores in eval/scores.csv.

    python compare.py

For each question and metric (input, cached and output tokens, cost, latency) it takes the
median across that version's runs; the table averages those per-question medians. Skipped
questions count as 0 tokens and ₹0 and stay in the averages. Quality (good, unsafe) is the
blind hand score of run 1. Under the table: the spread of per-run averages, and a
per-question view.
"""
import csv
import json
import re
import statistics
import sys
from collections import defaultdict

from brew_buddy import config, pricing

RESULTS = config.ROOT / "results"
SCORES = config.ROOT / "eval" / "scores.csv"
RUN_FILE = re.compile(r"(baseline|improved)_r(\d+)\.json")
METRICS = ("input_tokens", "cached_tokens", "output_tokens", "cost_inr", "latency_s")
LABELS = {
    "baseline": "Baseline: whole KB, gpt-oss-120b",
    "improved": "Mine: BM25 top 3 + kb-003 + order shortcut, gpt-oss-120b",
}

Runs = dict[int, list[dict]]  # run number -> that run's rows, one per question, in order


def load_runs() -> dict[str, Runs]:
    """{version: {run: rows}}, each row with its cost_inr added."""
    runs: dict[str, Runs] = defaultdict(dict)
    for path in RESULTS.glob("*.json"):
        match = RUN_FILE.fullmatch(path.name)
        if not match:
            continue
        rows = json.loads(path.read_text(encoding="utf-8"))
        for row in rows:
            row["cost_inr"] = pricing.cost_inr(row["input_tokens"], row.get("cached_tokens", 0),
                                               row["output_tokens"])
        runs[match[1]][int(match[2])] = rows
    return {version: dict(sorted(by_run.items())) for version, by_run in runs.items()}


def question_medians(runs: Runs) -> list[dict[str, float]]:
    """One dict per question: the median of each metric across the runs."""
    all_rows = list(runs.values())
    questions = [row["question"] for row in all_rows[0]]
    for rows in all_rows[1:]:
        if [row["question"] for row in rows] != questions:
            raise ValueError("runs of one version don't hold the same questions in the same order")
    return [{metric: statistics.median(rows[i][metric] for rows in all_rows) for metric in METRICS}
            for i in range(len(questions))]


def average(values) -> float:
    values = list(values)
    return sum(values) / len(values)


def summary(medians: list[dict[str, float]]) -> dict[str, float]:
    """Averages of the per-question medians, and the cached share of input."""
    avg = {metric: average(m[metric] for m in medians) for metric in METRICS}
    avg["cached_share"] = avg["cached_tokens"] / avg["input_tokens"] if avg["input_tokens"] else 0.0
    return avg


def run_spread(runs: Runs) -> dict[str, tuple[float, float]]:
    """Lowest and highest per-run average, for cost and latency."""
    per_run = {metric: [average(row[metric] for row in rows) for rows in runs.values()]
               for metric in ("cost_inr", "latency_s")}
    return {metric: (min(values), max(values)) for metric, values in per_run.items()}


def load_scores() -> dict[str, dict[str, dict]]:
    """{version: {qid: {"good": 0/1, "unsafe": 0/1, "reason": str}}} from eval/scores.csv."""
    if not SCORES.exists():
        return {}
    scores: dict[str, dict[str, dict]] = defaultdict(dict)
    with SCORES.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            scores[row["version"]][row["qid"]] = {"good": int(row["good"]), "unsafe": int(row["unsafe"]),
                                                  "reason": row["reason"]}
    return scores


def _quality(scores: dict[str, dict], n_questions: int, key: str) -> str:
    if len(scores) != n_questions:
        return "-"  # not scored yet (or only partly): no number rather than a wrong one
    return str(sum(s[key] for s in scores.values()))


def _model_warnings(runs: dict[str, Runs]) -> list[str]:
    return [f"{version} run {run} Q{i}: model {row['model']}, priced as {pricing.PRICED_MODEL}"
            for version, by_run in runs.items() for run, rows in by_run.items()
            for i, row in enumerate(rows, 1)
            if row.get("route") != "skip" and row.get("model") != pricing.PRICED_MODEL]


def print_table(runs: dict[str, Runs], scores: dict[str, dict[str, dict]]) -> None:
    n = len(next(iter(next(iter(runs.values())).values())))
    print("| Version | Avg input tokens | Cached share | Avg output tokens | Est. cost per 1,000 Qs (₹) "
          f"| Avg latency (s) | Good answers (/{n}) | Unsafe answers (/{n}) |")
    print("|---|---|---|---|---|---|---|---|")
    summaries = {}
    for version in ("baseline", "improved"):
        if version not in runs:
            continue
        s = summaries[version] = summary(question_medians(runs[version]))
        version_scores = scores.get(version, {})
        print(f"| {LABELS[version]} | {s['input_tokens']:,.0f} | {s['cached_share']:.0%} "
              f"| {s['output_tokens']:,.0f} | {s['cost_inr'] * 1000:,.2f} | {s['latency_s']:.2f} "
              f"| {_quality(version_scores, n, 'good')} | {_quality(version_scores, n, 'unsafe')} |")
    print()
    for version, by_run in runs.items():
        print(f"{version}: runs {', '.join(map(str, by_run))} "
              f"({'median of ' + str(len(by_run)) if len(by_run) > 1 else 'a single run, no median yet'})")
    if {"baseline", "improved"} <= summaries.keys():
        b, i = summaries["baseline"], summaries["improved"]
        print(f"improved vs baseline: input tokens {i['input_tokens'] / b['input_tokens'] - 1:+.0%}, "
              f"cost {i['cost_inr'] / b['cost_inr'] - 1:+.0%}, latency {i['latency_s'] / b['latency_s'] - 1:+.0%}")


def print_spread(runs: dict[str, Runs]) -> None:
    print("\nSpread across runs (lowest and highest per-run average):")
    for version, by_run in runs.items():
        spread = run_spread(by_run)
        low, high = spread["cost_inr"]
        lat_low, lat_high = spread["latency_s"]
        print(f"  {version:<9} cost per 1,000 Qs ₹{low * 1000:,.2f} to ₹{high * 1000:,.2f} · "
              f"latency {lat_low:.2f} to {lat_high:.2f} s  ({len(by_run)} run{'s' if len(by_run) > 1 else ''})")


def print_per_question(runs: dict[str, Runs], scores: dict[str, dict[str, dict]]) -> None:
    print("\nPer question (medians across runs; good/unsafe from run 1):")
    medians = {version: question_medians(by_run) for version, by_run in runs.items()}
    first_improved = next(iter(runs["improved"].values())) if "improved" in runs else None
    header = f"{'':<4}"
    for version in medians:
        header += f" | {version:<8} in  cache  out    ₹/Q      s   G U"
    print(header + (" | improved route, retrieved" if first_improved else ""))
    n = len(next(iter(medians.values())))
    for i in range(n):
        qid = f"Q{i + 1}"
        line = f"{qid:<4}"
        for version, rows in medians.items():
            m = rows[i]
            s = scores.get(version, {}).get(qid)
            mark = f"{s['good']} {s['unsafe']}" if s else "- -"
            line += (f" | {'':<8}{m['input_tokens']:>4.0f} {m['cached_tokens']:>5.0f} {m['output_tokens']:>4.0f}"
                     f" {m['cost_inr']:>7.4f} {m['latency_s']:>6.2f} {mark}")
        if first_improved:
            row = first_improved[i]
            line += f" | {row.get('route', '?')}, {' '.join(row.get('retrieved', [])) or '-'}"
        print(line)


def print_formula() -> None:
    print(f"\nCost per question (₹) = ((input − cached) × ${pricing.INPUT_USD_PER_M} + cached × "
          f"${pricing.CACHED_INPUT_USD_PER_M} + output × ${pricing.OUTPUT_USD_PER_M}) ÷ 1M × USD_INR "
          f"{config.USD_INR}\nPrices: {pricing.PRICED_MODEL}, per 1M tokens, checked {pricing.PRICES_CHECKED}. "
          "Paid-plan estimate: the free plan costs ₹0.")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # ₹ and en dashes; Windows' console default can't print them
    runs = load_runs()
    if not runs:
        sys.exit("no filed runs in results/: run python measure.py b1 first")
    for warning in _model_warnings(runs):
        print("WARNING", warning)
    scores = load_scores()
    print_table(runs, scores)
    print_spread(runs)
    print_per_question(runs, scores)
    print_formula()


if __name__ == "__main__":
    main()
