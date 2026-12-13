# CLAUDE.md: Daily Brew take-home

## What this is
Take-home for a tech intern role. "Daily Brew" is a made-up D2C coffee brand.
- Part B: make the Brew Buddy support bot cheaper without worse answers, and prove it.
- Part C: a "Where is my order?" tool for the support team.

README.md is the reviewer's entry point (run steps, results, Part C, the 1-lakh answer).
AI_NOTES.md has the AI mistakes, the decision against the AI and the running log.

The full build plan is [docs/PLAN.md](docs/PLAN.md). Read the matching task there (S1, B1–B8, C1–C5,
D1–D5) before starting any work: each has its steps, a "Done when" line and a "Watch for" line.
Build order: S1 → B1–B8 (finish and push Part B first) → C1–C5 → D1–D5.

## Layout
kb/                  one YAML file per entry (id, topic, text); kb-001..005 are given, never edit.
                     Nothing else goes in kb/: baseline.py pastes every file in it into every prompt.
eval/                questions.txt, expected.md, labels.csv, heldout.csv: frozen in e7acd31, never edit.
                     score.py writes scoring_sheet.csv, scoring_key.csv and scores.csv (run 1's marks)
results/             baseline_r1..r3.json, improved_r1..r3.json; measure.py never overwrites one
brew_buddy/          config.py (.env settings), llm.py (Groq client), runner.py (pacing + retries),
                     kb.py, retrieval.py, router.py, pricing.py
baseline.py          given starter code; only call_llm, the pause/retry and cached_tokens per row added
improved.py          my version; measure.py runs either one and files the results in results/
compare.py           results table (per-question medians of 3 runs); score.py does blind scoring
retrieval_report.py  retrieval and shortcut hit rates on both eval sets, no LLM calls
support_tool/        Part C: generate_data.py, db.py, replies.py, app.py (Streamlit, only draws)
support_tool/data/   sample_orders.csv, sample_tickets.csv: the brief's rows, never edit.
                     orders.csv, tickets.csv: written by generate_data.py --n 1000 --seed 42, never
                     hand-edit (test_data.py compares them to a fresh run).
                     daily_brew.db: git-ignored, built from the CSVs when missing; delete to rebuild
tests/               pytest tests, no LLM calls
smoke_test.py        one MODEL_DEV call (S1)
docs/                PLAN.md (the build plan) and its PDF
ai-logs/             exported Claude Code sessions
.claude/             settings.json denies you read and edit access to .env

## How to run
python -m venv .venv; .venv\Scripts\Activate.ps1 (Windows) or source .venv/bin/activate
pip install -r requirements.txt
No key needed (config falls back to .env.example):
  pytest -q; python compare.py; python retrieval_report.py; streamlit run support_tool/app.py
  python support_tool/generate_data.py --n 1000 --seed 42   rewrites the Part C CSVs
Needs the key in .env:
  python smoke_test.py                          one MODEL_DEV call, prints the usage object
  python -X utf8 baseline.py --dev --limit 2    dev run on gpt-oss-20b; never filed as a result
  python measure.py b1 i1 b2 i2 b3 i3           the measured runs (all six are already filed)

## Measurement rules (never break these)
- Token counts come only from response.usage: prompt_tokens, prompt_tokens_details.cached_tokens
  (0 if missing) and completion_tokens. Never estimate them with a tokenizer.
- Cached tokens are already inside prompt_tokens. Price them at the cached rate in pricing.py,
  never charge them twice.
- Both versions use the same model and settings, read from .env. Measured runs use MODEL_BIG only.
- Pauses and rate-limit retries stay outside the timed code. The Groq client runs with
  max_retries=0, because the SDK's own retries would sleep inside the timer.
- Skipped questions count as 0 tokens and stay in the averages.
- Report per-question medians of 3 runs. Quality scores (good, unsafe) come from run 1.
- eval/scores.csv holds Claude Code's blind scores, made at my request: they are AI scores, not
  hand scores, and the README must say so.
- eval/heldout.csv is for reporting only. Never use it to tune the word map, stopwords, k or router.
- Every number in README.md comes from a real run: take it from compare.py or retrieval_report.py,
  and check it there again after any change.

## Conventions
- Python 3.10+. Small functions with type hints. Logic separate from UI.
- Ask before adding any dependency. No vector databases.
- Dates: use AS_OF from .env, never datetime.now() in logic; never compare date strings.
- Sort orders by created_at, never by order_id.
- Replies: keyword intent (damaged, then refund, else where-is) picks the order; that order's
  status plus the intent picks the template. Keyword lists live only in replies.py.
- Windows: the given baseline writes JSON without an encoding, so Python's default (cp1252)
  crashes on ₹. measure.py runs scripts with PYTHONUTF8=1; do the same for direct runs
  (python -X utf8 baseline.py ...). Don't "fix" it inside baseline.py.

## Working style
- For anything bigger than a small fix, show a short plan and wait for my OK.
- Write the code yourself; don't hand me TODO(human) pieces. I review and optimise afterwards.
- Don't touch files I didn't mention. Tell me how to run or test each change.
- When an AI mistake happens (yours, caught by you or by me), add it to the running log at the
  bottom of AI_NOTES.md: what happened, how it was caught, the fix and the commit. Only real ones.
- Never read, print, log or commit secrets. .env is git-ignored and blocked for you in
  .claude/settings.json; for setting names, read .env.example.
- Never search the whole repo for the key. I run the secret scan myself.
