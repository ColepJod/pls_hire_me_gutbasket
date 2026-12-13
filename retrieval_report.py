"""Retrieval and order-shortcut hit rates on the test set and the held-out set. No LLM calls.

    python retrieval_report.py          hit rates and every miss
    python retrieval_report.py -v       also every question's top 3 with scores

A hit means every expected entry is in BM25's top 3. The kb-003 that retrieval adds to every
prompt doesn't count as a hit: this measures the search, not the safety net.
The held-out set is reported, never tuned on: its misses stay misses.
"""
import csv
import sys
from dataclasses import dataclass

from brew_buddy import config, retrieval, router

EVAL = config.ROOT / "eval"


@dataclass(frozen=True)
class Row:
    qid: str
    question: str
    expected: tuple[str, ...]  # KB ids a good answer needs; empty when the KB has no answer
    should_skip: bool          # True when the order-status shortcut should answer it


def _ids(cell: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in cell.split(";") if part.strip())


def load_test_set() -> list[Row]:
    """eval/questions.txt (one question per line) joined to eval/labels.csv by position."""
    questions = [q.strip() for q in (EVAL / "questions.txt").open(encoding="utf-8") if q.strip()]
    with (EVAL / "labels.csv").open(encoding="utf-8", newline="") as f:
        labels = list(csv.DictReader(f))
    if [label["qid"] for label in labels] != [f"Q{n}" for n in range(1, len(questions) + 1)]:
        raise ValueError("labels.csv qids don't line up with questions.txt")
    return [Row(label["qid"], question, _ids(label["expected_kb"]), label["should_skip"] == "yes")
            for label, question in zip(labels, questions)]


def load_heldout() -> list[Row]:
    with (EVAL / "heldout.csv").open(encoding="utf-8", newline="") as f:
        return [Row(r["qid"], r["question"], _ids(r["expected_kb"]), r["should_skip"] == "yes")
                for r in csv.DictReader(f)]


def retrieval_misses(rows: list[Row]) -> tuple[int, int, list[tuple[Row, list[tuple[str, float]]]]]:
    """(hits, questions with an expected entry, misses with what BM25 returned instead)."""
    scored = [row for row in rows if row.expected]
    misses = []
    for row in scored:
        top = retrieval.rank(row.question)
        if not set(row.expected) <= {entry_id for entry_id, _ in top}:
            misses.append((row, top))
    return len(scored) - len(misses), len(scored), misses


def _fmt_top(top: list[tuple[str, float]]) -> str:
    return ", ".join(f"{entry_id} ({score:.2f})" for entry_id, score in top) or "nothing above 0"


def report(sets: dict[str, list[Row]], verbose: bool = False) -> None:
    print(f"Retrieval: top-{retrieval.K} hit rate (BM25 alone; the forced kb-003 doesn't count)")
    all_misses = []
    for name, rows in sets.items():
        hits, total, misses = retrieval_misses(rows)
        print(f"  {name:<9} {hits}/{total}")
        all_misses += [(name, row, top) for row, top in misses]
    print("Misses:" if all_misses else "Misses: none")
    for name, row, top in all_misses:
        print(f"  [{name}] {row.qid} {row.question}\n"
              f"      expected {', '.join(row.expected)}; got {_fmt_top(top)}")
    print("\nOrder-status shortcut: should_skip labels it gets right")
    for name, rows in sets.items():
        wrong = [row for row in rows if router.is_order_status(row.question) != row.should_skip]
        print(f"  {name:<9} {len(rows) - len(wrong)}/{len(rows)}"
              f"  (skips {', '.join(r.qid for r in rows if router.is_order_status(r.question)) or 'none'})")
        for row in wrong:
            print(f"      wrong: {row.qid} {row.question}  (should_skip={'yes' if row.should_skip else 'no'})")
    if verbose:
        for name, rows in sets.items():
            print(f"\nTop {retrieval.K} per question, {name}:")
            for row in rows:
                print(f"  {row.qid:<4} {_fmt_top(retrieval.rank(row.question))}"
                      f"   expected {', '.join(row.expected) or '-'}")


def main(argv: list[str]) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # questions contain ₹; Windows' console default can't print it
    report({"test set": load_test_set(), "held-out": load_heldout()}, verbose="-v" in argv)


if __name__ == "__main__":
    main(sys.argv[1:])
