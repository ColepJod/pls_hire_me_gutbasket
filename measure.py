"""Run baseline.py (b) or improved.py (i) once per label and file each run's results in results/.

    python measure.py b1                  -> results/baseline_r1.json
    python measure.py i1 b2 i2 b3 i3      alternating, so a slow patch on Groq's side hits both

The scripts keep their own file handling: each writes results_<version>.json, which is moved here.
Measured runs never get --dev, so they always use MODEL_BIG. A filed run is never overwritten.
"""
import json
import os
import re
import shutil
import subprocess
import sys

from brew_buddy import config

VERSIONS = {"b": "baseline", "i": "improved"}
RESULTS_DIR = config.ROOT / "results"
QUESTIONS = config.ROOT / "eval" / "questions.txt"


def parse_label(label: str) -> tuple[str, int]:
    match = re.fullmatch(r"([bi])([1-9]\d*)", label)
    if not match:
        sys.exit(f"bad label {label!r}: use b1, i2 ... (b = baseline, i = improved)")
    return VERSIONS[match[1]], int(match[2])


def target_path(version: str, run: int):
    return RESULTS_DIR / f"{version}_r{run}.json"


def run_one(version: str, run: int) -> list[dict]:
    produced = config.ROOT / f"results_{version}.json"
    produced.unlink(missing_ok=True)  # never file a stale file, e.g. from a --dev smoke test
    print(f"\n=== {version} run {run} on {config.MODEL_BIG} ===", flush=True)
    # PYTHONUTF8=1: the given code writes JSON with the platform's default encoding,
    # which on Windows (cp1252) can't encode ₹ and would crash after the last question.
    env = {**os.environ, "PYTHONUTF8": "1"}
    subprocess.run([sys.executable, f"{version}.py"], cwd=config.ROOT, env=env, check=True)
    target = target_path(version, run)
    RESULTS_DIR.mkdir(exist_ok=True)
    shutil.move(produced, target)
    print(f"filed {target.relative_to(config.ROOT)}")
    return json.loads(target.read_text(encoding="utf-8"))


def check_rows(rows: list[dict]) -> list[str]:
    """Problems that would make this run unusable as a measured run."""
    n_questions = sum(1 for line in QUESTIONS.open(encoding="utf-8") if line.strip())
    problems = [] if len(rows) == n_questions else [f"{len(rows)} rows, expected {n_questions}"]
    for i, row in enumerate(rows, 1):
        if not row.get("answer", "").strip():
            problems.append(f"Q{i}: empty answer")
        if "cached_tokens" not in row:
            problems.append(f"Q{i}: no cached_tokens recorded")
        if row.get("route") == "skip":  # improved.py's order shortcut: no LLM call, 0 tokens
            continue
        if row.get("model") != config.MODEL_BIG:
            problems.append(f"Q{i}: model {row.get('model')!r}, not {config.MODEL_BIG}")
        if not (row.get("input_tokens", 0) > 0 and row.get("output_tokens", 0) > 0):
            problems.append(f"Q{i}: input or output tokens are 0")
    return problems


def summarise(rows: list[dict]) -> None:
    """A quick look at one run. compare.py does the real table (medians over 3 runs)."""
    n = len(rows)
    total_in = sum(r["input_tokens"] for r in rows)
    total_cached = sum(r.get("cached_tokens", 0) for r in rows)
    print(f"avg input {total_in / n:.0f} | avg cached {total_cached / n:.0f} "
          f"({total_cached / total_in:.0%} of input) | "
          f"avg output {sum(r['output_tokens'] for r in rows) / n:.0f} | "
          f"avg latency {sum(r['latency_s'] for r in rows) / n:.2f} s")
    print("cached per question:", [r.get("cached_tokens", 0) for r in rows])


def main(labels: list[str]) -> None:
    if not labels:
        sys.exit(__doc__)
    runs = [parse_label(label) for label in labels]
    for version, run in runs:  # check every label before spending any tokens
        if target_path(version, run).exists():
            sys.exit(f"{target_path(version, run).name} already exists; not overwriting a measured run")
        if not (config.ROOT / f"{version}.py").exists():
            sys.exit(f"{version}.py doesn't exist yet")
    if len(set(runs)) != len(runs):
        sys.exit("the same label appears twice")
    for version, run in runs:
        rows = run_one(version, run)
        summarise(rows)
        problems = check_rows(rows)
        print("CHECK FAILED:\n  " + "\n  ".join(problems) if problems else "check ok: all rows complete")


if __name__ == "__main__":
    main(sys.argv[1:])
