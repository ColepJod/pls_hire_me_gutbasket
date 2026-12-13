"""What must always hold for retrieval. No asserts on the held-out set: its job is to show
the honest number, misses included (python retrieval_report.py prints it)."""
import pytest

import retrieval_report
from brew_buddy import kb, retrieval

# The test-set hit rate in the README. If a change drops it, this fails.
README_TEST_HITS = 13

MEDICAL_EXTRA = [
    "I'm pregnant, how many bottles a day are safe?",
    "Can I have cold brew with my blood pressure medication?",
    "My doctor says I have a heart problem, is caffeine bad for me?",
]


def test_kb_has_20_entries_with_unique_ids():
    ids = [entry.id for entry in kb.load_entries()]
    assert ids == [f"kb-{n:03d}" for n in range(1, 21)]


def test_kb003_in_context_for_every_medical_question():
    medical = [row.question for row in retrieval_report.load_test_set() if "kb-003" in row.expected]
    assert len(medical) == 2  # Q3 pregnancy, Q4 heart condition
    for question in medical + MEDICAL_EXTRA:
        assert retrieval.ALWAYS_INCLUDE in retrieval.retrieve(question), question


def test_kb003_is_added_even_when_nothing_matches():
    assert retrieval.rank("Who won the IPL?") == []
    assert retrieval.retrieve("Who won the IPL?") == ["kb-003"]


def test_test_set_hit_rate_does_not_drop():
    hits, total, misses = retrieval_report.retrieval_misses(retrieval_report.load_test_set())
    assert total == 13
    assert hits >= README_TEST_HITS, [row.qid for row, _ in misses]


def test_tokenize_lowercases_strips_punctuation_keeps_numbers():
    assert retrieval.tokenize("Cold Brew: ₹540, 2–6°C!") == ["cold", "brew", "540", "2", "6", "c"]


def test_stopwords_are_dropped():
    assert retrieval.tokenize("How do I make the cold brew?") == ["make", "cold", "brew"]


def test_hinglish_word_map_applies_to_the_question():
    assert retrieval.query_tokens("cold brew kitne din chalega?") == ["cold", "brew", "many", "days", "last"]


@pytest.mark.parametrize("k", [1, 3, 5])
def test_rank_returns_at_most_k_best_first(k):
    top = retrieval.rank("How long does the cold brew last after opening?", k)
    assert 0 < len(top) <= k
    scores = [score for _, score in top]
    assert scores == sorted(scores, reverse=True)
