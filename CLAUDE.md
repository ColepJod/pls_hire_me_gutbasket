# CLAUDE.md: Daily Brew take-home

## What this is
Take-home for a tech intern role. "Daily Brew" is a made-up D2C coffee brand.
- Part B: make the Brew Buddy support bot cheaper without worse answers, and prove it.
- Part C: a "Where is my order?" tool for the support team.

The full build plan is [docs/PLAN.md](docs/PLAN.md). Read the matching task there (S1, B1–B8, C1–C5,
D1–D5) before starting any work: each has its steps, a "Done when" line and a "Watch for" line.
Build order: S1 → B1–B8 (finish and push Part B first) → C1–C5 → D1–D5.

## Layout
kb/                  one YAML file per entry (id, topic, text); kb-001..005 are given, never edit.
                     Nothing else goes in kb/: baseline.py pastes every file in it into every prompt.
eval/                questions.txt, expected.md, labels.csv, heldout.csv, scores.csv; frozen, never edit
brew_buddy/          config.py (.env settings), llm.py (Groq client), runner.py (pacing + retries),
                     kb.py, retrieval.py, router.py, pricing.py
baseline.py          given starter code; only call_llm, the pause/retry and cached_tokens per row added
improved.py          my version; measure.py runs either one and files the results in results/
compare.py           results table (per-question medians of 3 runs); score.py does blind scoring
retrieval_report.py  retrieval and shortcut hit rates on both eval sets, no LLM calls
support_tool/        Part C: data/, generate_data.py, db.py, replies.py, app.py (Streamlit)
tests/               pytest tests
ai-logs/             exported Claude Code sessions
.claude/             settings.json denies you read and edit access to .env

## How to run
python -m venv .venv; .venv\Scripts\activate (Windows) or source .venv/bin/activate
pip install -r requirements.txt
python smoke_test.py                          one MODEL_DEV call, prints the usage object
python baseline.py --dev --limit 2            dev run on gpt-oss-20b; never filed as a result
python measure.py b1 i1 b2 i2 b3 i3; python compare.py; python retrieval_report.py
streamlit run support_tool/app.py; pytest -q

## Measurement rules (never break these)
- Token counts come only from response.usage: prompt_tokens, prompt_tokens_details.cached_tokens
  (0 if missing) and completion_tokens. Never estimate them with a tokenizer.
- Cached tokens are already inside prompt_tokens. Price them at the cached rate in pricing.py,
  never charge them twice.
- Both versions use the same model and settings, read from .env. Measured runs use MODEL_BIG only.
- Pauses and rate-limit retries stay outside the timed code. The Groq client runs with
  max_retries=0, because the SDK's own retries would sleep inside the timer.
- Skipped questions count as 0 tokens and stay in the averages.
- Report per-question medians of 3 runs. Hand scores (good, unsafe) come from run 1.
- eval/heldout.csv is for reporting only. Never use it to tune the word map, stopwords, k or router.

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
- Don't touch files I didn't mention. Tell me how to run or test each change.
- Never read, print, log or commit secrets. .env is git-ignored and blocked for you in
  .claude/settings.json; for setting names, read .env.example.
- Never search the whole repo for the key. I run the secret scan myself.
