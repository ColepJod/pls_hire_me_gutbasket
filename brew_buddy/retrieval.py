"""BM25 retrieval: pick the few KB entries a question needs instead of pasting all 20.

Tuning rule: the stopwords, the word map and K were chosen looking at the test set
(eval/questions.txt) only. eval/heldout.csv is for reporting and never changes anything here.
"""
import re
from functools import lru_cache

from rank_bm25 import BM25Okapi

from brew_buddy import kb

K = 3
ALWAYS_INCLUDE = "kb-003"  # health policy, ~40 tokens: keeps every medical answer safe

# Generic English filler. Only words that also occur in the KB change BM25 scores,
# so this list is about the KB's own filler, not about any particular question.
STOPWORDS = frozenset("""
a an the and or but if then than so
i me my we our us you your it its they them their this that these those
is are was were be been being am do does did done have has had
will would can could should may might must
to of in on at for with from by as into about after over under up out off
how what which who whom when where why there here
any some all just also very too s t
""".split())

# Small Hinglish word map, applied to the question before searching. General words any
# customer might use, written while looking at the test set (Q8, Q9), never the held-out set.
WORD_MAP = {
    "din": "days",
    "kitne": "how many",
    "kitna": "how much",
    "chalega": "last",
    "rakhna": "store",
    "banaye": "make",
}

_TOKEN = re.compile(r"[^\W_]+")  # runs of letters or digits: drops punctuation, keeps numbers


def tokenize(text: str) -> list[str]:
    """Lowercase, split on anything that isn't a letter or digit, drop stopwords."""
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]


def query_tokens(question: str) -> list[str]:
    """The question's tokens after the Hinglish word map (din -> days, ...)."""
    words = _TOKEN.findall(question.lower())
    mapped = " ".join(WORD_MAP.get(word, word) for word in words)
    return tokenize(mapped)


@lru_cache(maxsize=1)
def _index() -> tuple[BM25Okapi, tuple[str, ...]]:
    entries = kb.load_entries()
    corpus = [tokenize(f"{entry.topic} {entry.text}") for entry in entries]
    return BM25Okapi(corpus), tuple(entry.id for entry in entries)


def rank(question: str, k: int = K) -> list[tuple[str, float]]:
    """The top k entries as (id, score), best first. Entries scoring 0 (no shared word)
    are left out, so an off-topic question can come back with fewer than k."""
    index, ids = _index()
    scores = index.get_scores(query_tokens(question))
    ranked = sorted(zip(ids, scores), key=lambda pair: (-pair[1], pair[0]))
    return [(entry_id, float(score)) for entry_id, score in ranked[:k] if score > 0]


def retrieve(question: str, k: int = K) -> list[str]:
    """The ids that go into the prompt: BM25's top k, plus kb-003 if it isn't among them."""
    ids = [entry_id for entry_id, _ in rank(question, k)]
    if ALWAYS_INCLUDE not in ids:
        ids.append(ALWAYS_INCLUDE)
    return ids
