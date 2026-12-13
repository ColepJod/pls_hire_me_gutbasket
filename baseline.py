# baseline.py: the naive version. Sends the WHOLE knowledge base every time.
import glob, time, json
from brew_buddy import llm, runner

MODEL = runner.model_from_argv()  # added: MODEL_BIG, or MODEL_DEV with --dev

def load_kb():
    text = ""
    for path in sorted(glob.glob("kb/*")):
        text += open(path, encoding="utf-8").read() + "\n"
    return text

SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew coffee.
Answer ONLY using the knowledge base below. If the answer is not in it, say you
are not sure and offer to connect the customer to the support team.
Never give medical advice.

KNOWLEDGE BASE:
{kb}
"""

def call_llm(system, user):
    """Plug in your provider here (Claude, OpenAI, Gemini, Groq...).
    Must return: (answer_text, input_tokens, output_tokens).
    Most provider responses include token usage; use those numbers."""
    # added: Groq via brew_buddy/llm.py; also returns cached_tokens, the cached part of input_tokens
    return llm.call_llm(system, user, MODEL)

def answer(question):
    kb = load_kb()
    start = time.time()
    text, tok_in, tok_cached, tok_out = call_llm(SYSTEM_PROMPT.format(kb=kb), question)
    return {"question": question, "answer": text,
            "input_tokens": tok_in, "cached_tokens": tok_cached, "output_tokens": tok_out,
            "latency_s": round(time.time() - start, 2), "model": MODEL}

if __name__ == "__main__":
    questions = [q.strip() for q in open("eval/questions.txt", encoding="utf-8") if q.strip()]
    questions = runner.limit_from_argv(questions)  # added: --limit N for smoke tests
    results = runner.run_paced(answer, questions)  # added: pauses + 429 retries, outside the timer
    json.dump(results, open("results_baseline.json", "w"), indent=2, ensure_ascii=False)
    print("done:", len(results), "questions")
