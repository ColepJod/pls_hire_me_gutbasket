# improved.py: Brew Buddy with two cost cuts on top of baseline.py.
#   1. Retrieval: only BM25's top 3 KB entries (plus kb-003) go into the prompt, not all 20.
#   2. Order-status questions get a fixed handover from kb-004 and skip the LLM.
# Everything else is the baseline's: the same prompt wording (imported from it), model,
# settings, pacing and 429 retries. Writes results_improved.json; measure.py files it.
import json
import time

from baseline import SYSTEM_PROMPT  # imported, not copied: the wording can't drift
from brew_buddy import config, kb, llm, retrieval, router, runner

MODEL = runner.model_from_argv()  # MODEL_BIG, or MODEL_DEV with --dev
ENTRIES = kb.load_entries()       # read once, before any timer (the baseline reads kb/ before its timer too)


def answer(question: str) -> dict:
    # Timed: shortcut check + retrieval + LLM call. The baseline times only its LLM call, so
    # this adds about a millisecond to every answer here: the honest direction.
    start = time.time()
    if router.is_order_status(question):
        text, tok_in, tok_cached, tok_out = router.handover_reply(question), 0, 0, 0
        route, ids, model = "skip", [], None
    else:
        ids = retrieval.retrieve(question)
        system = SYSTEM_PROMPT.format(kb=kb.context_text(ENTRIES, ids))
        text, tok_in, tok_cached, tok_out = llm.call_llm(system, question, MODEL)
        route, model = "llm", MODEL
    return {"question": question, "answer": text, "route": route, "retrieved": ids,
            "input_tokens": tok_in, "cached_tokens": tok_cached, "output_tokens": tok_out,
            "latency_s": round(time.time() - start, 2), "model": model}


if __name__ == "__main__":
    questions = [q.strip() for q in (config.ROOT / "eval" / "questions.txt").open(encoding="utf-8")
                 if q.strip()]
    questions = runner.limit_from_argv(questions)  # --limit N for smoke tests
    results = runner.run_paced(answer, questions)  # pauses + 429 retries, outside the timer
    with (config.ROOT / "results_improved.json").open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print("done:", len(results), "questions")
