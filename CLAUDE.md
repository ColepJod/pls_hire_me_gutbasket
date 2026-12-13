# CLAUDE.md: Daily Brew take-home

## The plan

**Full build plan: [docs/PLAN.md](docs/PLAN.md)** (markdown version of
[docs/Daily_Brew_Build_Plan_v3.pdf](docs/Daily_Brew_Build_Plan_v3.pdf)). Read the matching task there
before starting any work. Each task (S1, B1–B8, C1–C5, D1–D5) has its steps, a "Done when" line and a
"Watch for" line.

### Summary

Take-home for a tech intern role. "Daily Brew" is a made-up D2C coffee brand.

- **Part B (mandatory):** make the Brew Buddy support bot cheaper without worse answers, and prove it.
  The given `baseline.py` pastes the whole 20-entry KB into every prompt. The improved version sends
  only the BM25 top 3 entries plus kb-003 (health policy), and skips the LLM entirely for order-status
  questions. Measured honestly: tokens from `response.usage` only, cached tokens priced at the cached
  rate, 3 runs per version with per-question medians, blind hand scoring of run 1 (good + unsafe), and
  the retrieval hit rate on a frozen test set (15 questions) and a held-out set (10 questions).
- **Part C:** a "Where is my order?" tool. About 1,000 generated orders in SQLite with indexes. Search
  by phone, order ID or AWB returns the customer's whole history, newest first. Flags for stuck
  shipments and repeat contacts. Suggested replies are picked by order status + keyword intent
  (damaged → refund → where-is). A Streamlit page shows it all, and EXPLAIN QUERY PLAN proves it
  scales to 1 lakh rows.
- **Docs and submission:** README, AI_NOTES.md (3 real AI mistakes + 1 decision against the AI),
  `ai-logs/`, a secret scan, a fresh-clone test and a video under 5 minutes.

**Stack:** Python 3.10+, Groq `openai/gpt-oss-120b` for every measured run (`gpt-oss-20b` only for
dev runs), reasoning_effort low, include_reasoning off, temperature 0.5, seed 42, max 600 output
tokens. Also rank-bm25, SQLite, Streamlit and pytest. `AS_OF = 2026-11-26T18:00:00` stands in for "today".

**Build order:** S1 → B1–B8 (finish and push Part B first) → C1–C5 → D1–D5.

### Rules that matter most

- Never read, print, log or commit secrets. `.env` is git-ignored and denied in `.claude/settings.json`.
- Never change `baseline.py`'s prompt or logic, the 5 given KB entries or the given sample rows.
- `eval/` is frozen after the "Freeze test set and held-out set" commit. `eval/heldout.csv` is for
  reporting only, never for tuning.
- Token counts come only from `response.usage`, never from a tokenizer. Pauses and retries stay outside the timer.
- Use `AS_OF`, never `datetime.now()`. Sort orders by `created_at`, never by `order_id`.

> S1 step 5: replace this file with the full CLAUDE.md draft from PLAN.md section 8, in your own words.
