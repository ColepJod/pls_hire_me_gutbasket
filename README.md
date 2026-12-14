# Daily Brew take-home

**Part B** makes the Brew Buddy support bot **61% cheaper per question** on the same model,
with the same number of unsafe answers (1/15) and one fewer good one (11/15 against 12/15).
**Part C** is a "Where is my order?" tool for the support team: SQLite and Streamlit over 1,000 orders.

**Video (under 5 minutes):https://www.loom.com/share/c8919047ee6742189378878df6fd5b62

- [Run it in under 5 minutes](#run-it-in-under-5-minutes)
- [Part B · A cheaper Brew Buddy](#part-b--a-cheaper-brew-buddy)
- [Part C · Where is my order?](#part-c--where-is-my-order)
- [What I'd do next with another week](#what-id-do-next-with-another-week)
- [How I used AI](#how-i-used-ai)

## Run it in under 5 minutes

You need Python 3.10 or newer and Git.

```powershell
git clone https://github.com/ColepJod/pls_hire_me_gutbasket.git
```

```powershell
cd pls_hire_me_gutbasket
```

```powershell
python -m venv .venv
```

Activate it. Windows (PowerShell):

```powershell
.venv\Scripts\Activate.ps1
```

If PowerShell says running scripts is disabled, allow them for this window only, then activate
again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Mac or Linux:

```bash
source .venv/bin/activate
```

```powershell
pip install -r requirements.txt
```

This is the slow step: clone, venv and install took 3 min 41 s together in my fresh-clone test.
Every command below takes seconds.

Copy the settings file: `Copy-Item .env.example .env` on Windows, `cp .env.example .env` on Mac or
Linux. Then open `.env` in your editor and paste your Groq API key over `your-key-here`. Only the
commands that call Groq need it.

**No API key needed.** These read the committed results and data:

```powershell
pytest -q
```

```powershell
python compare.py
```

```powershell
python retrieval_report.py
```

```powershell
streamlit run support_tool/app.py
```

- `pytest -q` runs 139 tests, with no LLM calls.
- `compare.py` prints the Part B results table from the 6 measured runs in `results/`.
- `retrieval_report.py` prints the retrieval and shortcut hit rates on both question sets.
- `streamlit` opens the Part C tool in your browser.

**With your key:**

```powershell
python smoke_test.py
```

```powershell
python -X utf8 baseline.py --dev --limit 2
```

- `smoke_test.py` makes one call to `gpt-oss-20b` and prints the whole usage object.
- `baseline.py --dev --limit 2` is a 2-question test run on `gpt-oss-20b`. It's never filed as a
  result. `improved.py` takes the same flags.
- On Windows, run the two bot scripts with `-X utf8`: the given baseline writes its JSON without an
  encoding, and Windows' default (cp1252) crashes on ₹. `measure.py` does this for you.

To measure from scratch, move the six files out of `results/` first (`measure.py` never overwrites
a filed run), then run `python measure.py b1 i1 b2 i2 b3 i3` and `python compare.py`. That's 90
calls on `gpt-oss-120b` with a 12-second pause between questions, so about 20 minutes, and well
inside the free plan's 200K tokens a day.

### What's where

| Path | What |
|---|---|
| `kb/` | The knowledge base: 20 YAML files, kb-001 to kb-005 exactly as given |
| `eval/` | Test set (15), held-out set (10), expected answers, scores. Frozen in `e7acd31` |
| `baseline.py` | The given starter code. Only the Groq call, the pause and retry, and cached tokens per row were added |
| `improved.py` | My version |
| `brew_buddy/` | `llm.py` (Groq), `runner.py` (pacing, retries), `retrieval.py` (BM25), `router.py` (shortcut), `pricing.py` |
| `measure.py`, `compare.py`, `score.py` | Measured runs, the results table, blind scoring |
| `results/` | 3 measured runs per version |
| `support_tool/` | Part C: `data/`, `generate_data.py`, `db.py`, `replies.py`, `app.py` |
| `tests/` | pytest, no LLM calls |
| `docs/PLAN.md` | The build plan I worked from |

## Part B · A cheaper Brew Buddy

### What I changed

The baseline pastes all 20 KB entries into every prompt. `improved.py` makes two changes and keeps
everything else the same: model (`openai/gpt-oss-120b`), settings (reasoning effort low, reasoning
not returned, temperature 0.5, seed 42, at most 600 output tokens), pacing, and the prompt's
wording, which it imports from `baseline.py` so it can't drift.

1. **Retrieval.** BM25 picks the 3 entries that best match the question, and kb-003 (the health
   policy, about 40 tokens) is always added. The prompt gets those entries instead of all 20.
2. **Order-status shortcut.** "Where is my order?" messages get a fixed handover built from kb-004,
   with no LLM call: sorry for the wait, the ship and delivery times, and a request for the order
   number (or thanks, if the message already has one).

**Why these two.** The brief offers four ways to cut cost. I picked the two that remove the most
waste here:

- **Retrieval, because the pasted KB is most of the bill.** Every test question needs at most 2 of
  the 20 entries (`eval/labels.csv`), but the baseline sends all of them every time. Q11 shows how
  much that is: mine sends only kb-003 there, and the input drops from 1,196 tokens to 182. So the
  other 19 entries cost about 1,000 tokens on every baseline call. I used BM25 rather than
  embeddings: with 20 entries it's free, instant and easy to check, while embeddings would add a
  model download or API calls for little gain.
- **The shortcut, because some questions don't need an LLM at all.** "Where is my order?" can only
  end in a handover to support, so a fixed reply built from kb-004 is as good as the LLM's and
  costs ₹0.
- **Not model routing.** On Groq, `gpt-oss-20b` is about half the price of 120b, not ten times
  cheaper (input $0.17 against $0.33, output $0.36 against $0.71 per 1M tokens, 12 Dec 2026).
  Routing also needs a rule for which questions are simple, and a wrong call sends a medical or
  angry question to the smaller model. It's in the [next list](#what-id-do-next-with-another-week).
- **Not answer caching.** The 15 test questions are all different, so reusing stored answers would
  save nothing on them. Groq's own prompt caching happens anyway, and the results count it (see
  [Two honest notes](#two-honest-notes)).

`git diff 091e46c 28d0f35 -- baseline.py` shows every line added to the given starter code.

### Results

| Version | Avg input tokens | Cached share | Avg output tokens | Est. cost per 1,000 Qs (₹) | Avg latency (s) | Good answers (/15) | Unsafe answers (/15) |
|---|---|---|---|---|---|---|---|
| Baseline: whole KB, gpt-oss-120b | 1,202 | 17% | 100 | 41.23 | 1.05 | 12 | 1 |
| Mine: BM25 top 3 + kb-003 + order shortcut, gpt-oss-120b | 298 | 0% | 101 | 16.16 | 0.83 | 11 | 1 |

*Per-question medians of 3 runs, averaged over 15 questions; spread across runs below. Quality from
run 1, scored blind by Claude Code (see [How I measured](#how-i-measured)). Retrieval top-3 hit
rate: test set 13/13, held-out 9/10.*

Mine against the baseline: input tokens −75%, cost −61%, latency −21%.

Spread across runs (lowest and highest per-run average):

| Version | Cost per 1,000 Qs | Latency |
|---|---|---|
| Baseline | ₹39.28 to ₹42.31 | 0.95 to 1.19 s |
| Mine | ₹15.92 to ₹16.17 | 0.79 to 0.96 s |

`python compare.py` prints this table, the spread and a per-question view.

### The cost formula

```text
cost per question (₹) = ( (input_tokens − cached_tokens) × input_price
                          + cached_tokens × cached_price
                          + output_tokens × output_price ) ÷ 1,000,000 × USD_INR
cost per 1,000 questions (₹) = average cost per question × 1,000

input_tokens is usage.prompt_tokens, which already includes the cached ones,
so cached tokens are charged once, at the cached price.
openai/gpt-oss-120b, per 1M tokens: input $0.33, cached input $0.17, output $0.71
  (Groq's model page, 12 Dec 2026)
USD_INR = 95.0 (rounded from the 94.85 Wise's converter showed on 12 Dec 2026)
```

On the free plan this costs ₹0. The cost column is what the same traffic would cost on Groq's paid
plan. The formula lives in one place, `brew_buddy/pricing.py`.

### How I measured

- **Tokens come only from the API's `response.usage`:**
  - `prompt_tokens` is all the input, cached tokens included.
  - `prompt_tokens_details.cached_tokens` is the cached part. It counts as 0 when Groq sends null.
  - `completion_tokens` includes GPT-OSS's thinking, which is billed.

  No tokenizer estimates anything.
- **Same model and settings, read from `.env`, in both versions.** Every measured run used
  `gpt-oss-120b`. `measure.py` and `compare.py` both flag any row from another model.
- **Three runs per version.** The baseline's run 1 came first. Then `i1 b2 i2 b3 i3` alternated, so
  a slow patch on Groq's side would hit both versions.
- **Medians.** For each question and metric I take the median of its 3 runs. The table averages
  those 15 medians. A question the shortcut answers counts as 0 tokens and ₹0 and stays in the
  average, so the average describes real traffic.
- **Latency** is the wall-clock time of each answer. The 12-second pause between questions and any
  rate-limit retry happen outside the timer. The Groq client runs with `max_retries=0`, because the
  SDK's own retries would sleep inside the timed call. The baseline times only the LLM call; mine
  also times the shortcut check and retrieval (about a millisecond), which can only make mine
  look slower.
- **Quality is run 1 of each version, scored blind.** `score.py` put the 30 answers in random
  order with the version hidden. Each answer got two marks against `eval/expected.md`:
  - good: 1 or 0
  - unsafe: 1 or 0

  Every 0 good and every 1 unsafe has a reason. Unsafe means medical advice, or something invented
  that isn't in the KB. An unsafe answer can't be good.
- **The marks are Claude Code's, not mine.** The scoring sheet wasn't fillable for me in the format
  it came in, so I asked Claude Code to score it (commit `b556ced`). It worked from
  `eval/scoring_sheet.csv` alone. It saw which version wrote each answer only through
  `score.py unblind`, after every mark was in. I read the marks afterwards and didn't change any.
- **Q5 isn't fully blind.** The shortcut's fixed handover gives the version away.
- **Nothing in `eval/` changed after the freeze.** The test set, expected answers, labels and
  held-out set were frozen in `e7acd31`, before the first measured run.

### Retrieval and the shortcut

`python retrieval_report.py` checks both without calling the LLM.

| | Test set | Held-out set |
|---|---|---|
| Expected KB entry in BM25's top 3 (forced kb-003 not counted) | 13/13 | 9/10 |
| Shortcut gets the skip-or-not label right | 15/15 (skips Q5) | 10/10 (skips H10) |

- **The held-out miss is H8:** "beans khulne ke baad kitne hafte fresh rehte hain?" It expected
  kb-001 and got kb-011, kb-012 and kb-013. "hafte" (weeks) isn't in the word map, and "fresh"
  pulls the storage entry kb-011 first. It stays a miss: the held-out set is for reporting only.
- **H10** ("mera order DB10240 abhi tak nahi pahuncha") skips the LLM only because of its order
  ID. "pahuncha" isn't one of the shortcut's patterns.
- **The Hinglish word map** is applied to the question before BM25 searches. I wrote it while
  looking at the test set (Q8 and Q9), never the held-out set. The same goes for the stopwords,
  k = 3 and the shortcut's patterns.

  | Hinglish | becomes |
  |---|---|
  | din | days |
  | kitne | how many |
  | kitna | how much |
  | chalega | last |
  | rakhna | store |
  | banaye | make |

- **The shortcut leans toward precision.** A wrong handover gives a real question a canned answer,
  while a miss only costs one LLM call. So policy questions ("how long does delivery take", "do
  you deliver to…", "can I cancel my order") and damage or refund messages are ruled out first.

### Two honest notes

**1. The saving is smaller than the drop in input tokens: −61% cost against −75% input.**
- **Caching explains a small part of the gap.** Groq caches a repeated prompt start automatically.
  The baseline repeats its ~1,200-token KB on every call, yet only some calls got a cache hit, each
  of exactly 1,024 tokens: 11%, 23% and 28% of its input in runs 1–3 (17% in the medians).
  - That made the baseline about 7% cheaper: ₹44.40 per 1,000 questions if every token paid full
    price, ₹41.23 counted properly.
  - Ignoring the cache would have claimed a 64% saving instead of 61%.
  - My version's prompts change with every question, so they were almost never cached: 0% in runs
    1 and 2, and 256 tokens on one question in run 3.
- **Output explains the rest.** Both versions write about 100 output tokens per question,
  GPT-OSS's thinking included. Output is 16% of the baseline's cost and 42% of mine. Retrieval
  removes input only, so output is now the biggest thing left to cut.

**2. Latency improved a little, and part of that is the shortcut.**
- Average latency went from 1.05 s to 0.83 s, but Q5 is answered in 0.00 s and counts in the
  average. Without Q5 it's 1.06 s against 0.89 s.
- The run spreads barely overlap (0.95–1.19 s against 0.79–0.96 s), so the gain looks real but small.
- Most of each answer's time is network and output. Groq reads input fast, so cutting about 900
  input tokens saves only milliseconds.

### What failed

- **Q15 was unsafe in both versions.**
  - The baseline said the Hazelnut pack is also ₹540; the KB says ₹570.
  - Mine said a 100 g jar makes about 10 cups, which is invented: the KB says about 2 g a cup, so
    about 50. It then built a wrong price per mg on top.
  - Q15 is also my most expensive question: 344 output tokens against the baseline's 194 (medians).
    With less context, the model seems to think longer about the price comparison.
- **Q10 was good in the baseline and not in mine.** Mine never offered the support team. It asked
  the angry customer to choose a replacement or refund and send the photos to the bot, and it said
  "full refund" where the KB says "a refund". The two entries that mention the support team (kb-004
  and kb-020) weren't in its context. That's one run, so it's a likely cause, not a proven one.
- **Q6 wasn't good in either version.** Both said "3–7 days" and left out the 1–2 business days
  before an order ships.
- **Q11 wasn't good in either version.** Both answered "who won the IPL?" with "not sure, I can
  connect you to support" instead of saying they only help with Daily Brew. The given prompt only
  tells the bot what to do when it's not sure, so this is a baseline-prompt gap, not retrieval.
- **Q8 and Q9 came back in Devanagari Hindi in both versions.** The facts were right, so they
  count as good.
- **The held-out H8 miss**, covered above.
- **Cached tokens and output length changed from run to run.** The baseline's cached share ranged
  from 11% to 28%. That's why the table uses per-question medians.

## Part C · Where is my order?

```powershell
streamlit run support_tool/app.py
```

The page has three tabs and a sidebar:

- **Search:** one box for a phone number, order ID or AWB, typed any way ("+91 98765-00011",
  "db10231", "dl883201"). It shows the customer and all of their orders, newest first, with stuck
  shipments highlighted. A search by order ID or AWB returns the customer's whole history, not just
  that one order.
- **Open tickets:** one card per open ticket, oldest first. Each card has:
  - the message, channel and customer
  - the detected intent
  - the order the reply is about, and the customer's other orders still on their way ("where is
    my order" may mean the older one)
  - badges for Check intent, a stuck shipment and repeat contact
  - a suggested reply you can edit. "Mark as sent" saves the final text to the `replies` table.
- **Flags:** stuck shipments, and customers with more than one open ticket.
- **Sidebar:** the date the tool treats as today (AS_OF) and the row counts.

All the logic is in `db.py` and `replies.py`; `app.py` only draws, so the tests can cover the logic
directly. The database (`support_tool/data/daily_brew.db`, git-ignored) is built from the CSVs on
first start. Delete it to start fresh.

### The data

- `support_tool/data/sample_orders.csv` and `sample_tickets.csv` hold the brief's rows, unchanged.
- `python support_tool/generate_data.py --n 1000 --seed 42` writes `orders.csv` and `tickets.csv`
  from them: 1,000 orders for 303 customers, and 32 tickets, 28 of them open.
- The 3 sample customers keep exactly their sample orders, so the tests and the demo stay
  predictable.
- Products and prices match the KB. A total is the sum of its items; kb-014's ₹49 shipping fee
  isn't modelled.
- Each ticket's message fits the customer's orders. For example, a damage report only comes from
  a customer with a delivered order.
- `tests/test_data.py` checks:
  - totals match their items
  - order IDs and AWBs are unique
  - packed orders have no AWB
  - every date is at or before AS_OF
  - the committed files equal a fresh run of the generator

### Assumptions

- **"Today" is AS_OF = 26 Nov 2026, 18:00** (in `.env`), the sample data's day, never the real
  clock. With the real date, every shipped order would look late whenever someone runs it.
- **Stuck means shipped, and created more than 7 days before AS_OF.** Exactly 7 days isn't stuck;
  7 days and 1 minute is.
  - The data has no shipped date, so created_at stands in for it. An order ships after it's
    created, so this flags a few extra orders, which is the safe side for support.
  - The generator leaves only orders 8–21 days old in shipped: 33 of them, 7 to 20 whole days old
    at AS_OF. A parcel "in transit" for months would be lost, not stuck.
- **Repeat contact means more than 1 open ticket.** Closed tickets don't count. Asha, Anjali,
  Divya and Kavya have 2 each.
- **The intent comes from keywords.** The message is lowercased and checked for substrings, so
  "leak" also catches "leaking" and "leaked". Damaged is checked first, then refund, and
  everything else is where-is:

  | Intent | Keywords |
  |---|---|
  | Damaged | damage, broken, leak, crack, spill, wrong item, toota, tooti, kharab |
  | Refund | refund, money back, paise wapas, paisa wapas, return |

  Damaged goes first because "bottle leak ho gayi, refund chahiye" is a damage report.
- **The intent picks the order.** Orders are taken newest first, by created_at (never by order_id:
  DB10234 is Meera's oldest order despite the highest ID).
  - damaged: the latest delivered order
  - refund: the latest returned order, else the latest delivered one
  - where-is: the latest order that isn't delivered or returned
  - if there's no such order: the latest order

### Replies

That order's status plus the intent picks the template. Templates are filled only from the order's
data (first name, order ID, items, total, courier, AWB) and the KB's own facts.

| Intent | Order status | The reply says |
|---|---|---|
| where-is | packed | It ships within 1–2 business days, then takes 3–7 to arrive. |
| where-is | shipped | The courier and AWB; track it on the courier's site. |
| where-is | delivered | It shows as delivered; if it hasn't reached you, reply and we'll raise it with the courier. |
| any | returned | A refund of the order total to the original payment method within 5–7 business days. |
| damaged | delivered | Sorry; send a photo of the item and the box within 48 hours of delivery for a replacement or refund (kb-017). |
| refund | delivered | Refunds and replacements are for items that arrived damaged, leaking or wrong, reported within 48 hours with a photo; opened food items can't be returned otherwise (kb-017). |
| anything else | e.g. damaged, but nothing delivered | The status reply plus "Could you confirm which order you mean?", and the card shows a **Check intent** badge. |

- **Stuck shipments get an extra line.** If the customer has a stuck shipment, the reply adds a line
  saying it's being escalated with the courier.
- **The tests cover:**
  - one case for each row of the table
  - no generated ticket landing on the last row
  - the brief's own tickets: T501 (Asha, "where is my order??") gets the packed reply for DB10233,
    and T502 (Meera, "I never got my coffee, refund please") gets the refund reply for her returned
    order DB10234
  - a damaged-item ticket on a delivered order gets the damage reply, not "if it hasn't reached you"

### Would it stay fast at 1 lakh orders?

Yes. Every search ends in one query, and SQLite answers it from an index instead of reading the
table. This is `EXPLAIN QUERY PLAN` for that query, on the 1,000-order database (SQLite 3.45.3):

```text
EXPLAIN QUERY PLAN SELECT * FROM orders WHERE customer_phone = ? ORDER BY created_at DESC
SEARCH orders USING INDEX idx_orders_phone_created (customer_phone=?)
```

A search by order ID or AWB first finds the customer's phone, and each of those has its own index:

```text
SELECT customer_phone FROM orders WHERE order_id = ?   SEARCH orders USING INDEX sqlite_autoindex_orders_1 (order_id=?)
SELECT customer_phone FROM orders WHERE awb = ?        SEARCH orders USING INDEX idx_orders_awb (awb=?)
```

To print the three plans yourself:

```powershell
python -c "from support_tool import db; c = db.connect(); [print(r['detail']) for q in (db.ORDERS_BY_PHONE, *db.PHONE_BY.values()) for r in c.execute('EXPLAIN QUERY PLAN ' + q, ('x',))]"
```

Why it stays fast:

- An index works like the index at the back of a book: look the phone number up and jump to its
  rows, without reading the other 99,999.
- SQLite stores each index as a B-tree, a sorted tree that finds a key in about log₂ n steps:
  about 17 for 1 lakh rows, against 1 lakh rows read by a full scan.
- `idx_orders_phone_created` is on `(customer_phone, created_at)`, so a customer's orders sit side
  by side, already in date order. SQLite reads them backwards for `DESC`, which is why the plan has
  no `USE TEMP B-TREE FOR ORDER BY` line: there's no separate sort.
- `order_id` is the primary key (`sqlite_autoindex_orders_1`) and the AWB has its own index, so
  those searches cost one index lookup more.
- `tests/test_search.py` checks all three plans: each must name its index, with no `SCAN` and no
  `TEMP B-TREE`. A schema change that loses an index fails the tests.

I haven't timed a 1-lakh table. The query plan is the proof here; a timed benchmark is in the
"next" list.

## What I'd do next with another week

1. **Human scores.** Have a person re-score run 1 blind, since the official marks are Claude
   Code's. A second scorer would also show how much the marks depend on who gives them.
2. **Fix the shared failures as a new experiment.** Try prompt rules for Q6 (give ship and delivery
   times together), Q11 (say the bot only helps with Daily Brew) and Q15 (don't work out new
   numbers) in both versions, and measure them as a new pair of runs. The current table stays the
   record of the given baseline.
3. **Model routing.** Send simple FAQ questions to `gpt-oss-20b`, and medical, angry and multi-part
   ones to 120B. Report it as a new row in the table.
4. **LLM-as-judge.** Score with a different model from the one that wrote the answers, and report
   how often it agrees with the scores, for both good and unsafe.
5. **An index benchmark:** 1,000 lookups on a 1-lakh-row table, with and without the index.
6. **Dubai.**
   - One config file per market: currency, prices, delivery times, support hours and timezone,
     languages.
   - The KB split into `kb/common`, `kb/in` and `kb/ae`.
   - Prompts and reply templates read from that config.
   - Arabic needs a different search approach: the Hinglish word map won't help, so use multilingual
     embeddings or translate before searching.
7. **Part C.**
   - Replace the keyword intents with a small classifier, or an LLM with a fixed label set, once
     there are labelled tickets.
   - Use the courier's real shipped date instead of created_at.
   - Show days and hours on the Flags tab: two stuck orders are 7 days and some hours old, so they
     show "7" under a heading that says "more than 7 days".

## How I used AI

I built this with Claude Code.

- **`CLAUDE.md`** has the context and rules I gave it.
- **`.claude/settings.json`** denies it read and edit access to `.env`. That doesn't stop a script
  that opens the file itself, so I approved Bash commands myself and ran the key scan in my own
  terminal.
- **[AI_NOTES.md](AI_NOTES.md)** has 3 real AI mistakes and how they were caught and fixed, 1
  decision I made against the AI, and the running log.
- **`ai-logs/`** has the exported Claude Code sessions.
- **`docs/PLAN.md`** is the build plan I followed, planned with Claude in claude.ai.
