"""improved.py differs from baseline.py only in how many KB entries go in, and in the shortcut.
No LLM calls: llm.call_llm is replaced by a fake."""
import pytest

import baseline
import improved
from brew_buddy import config, kb, llm


@pytest.fixture
def fake_llm(monkeypatch):
    calls = []

    def fake(system, user, model):
        calls.append({"system": system, "user": user, "model": model})
        return "an answer", 300, 0, 50

    monkeypatch.setattr(llm, "call_llm", fake)
    return calls


def test_same_prompt_wording_as_the_baseline():
    assert improved.SYSTEM_PROMPT is baseline.SYSTEM_PROMPT


def test_kb_block_is_formatted_exactly_like_the_baseline(monkeypatch):
    monkeypatch.chdir(config.ROOT)  # baseline.load_kb() reads kb/ relative to the working folder
    all_ids = [entry.id for entry in kb.load_entries()]
    assert kb.context_text(kb.load_entries(), all_ids) == baseline.load_kb()


def test_order_status_question_skips_the_llm(fake_llm):
    row = improved.answer("My order hasn't arrived.")
    assert fake_llm == []
    assert row["route"] == "skip" and row["retrieved"] == []
    assert (row["input_tokens"], row["cached_tokens"], row["output_tokens"]) == (0, 0, 0)
    assert row["answer"].strip()


def test_other_questions_get_only_the_retrieved_entries(fake_llm):
    row = improved.answer("How do I make cold brew at home?")
    assert row["route"] == "llm" and row["model"] == improved.MODEL == config.MODEL_BIG
    assert "kb-002" in row["retrieved"] and "kb-003" in row["retrieved"]
    system = fake_llm[0]["system"]
    for entry in kb.load_entries():
        assert (f"id: {entry.id}" in system) == (entry.id in row["retrieved"])
    assert (row["input_tokens"], row["cached_tokens"], row["output_tokens"]) == (300, 0, 50)
