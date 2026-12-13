# AI notes

I built this with Claude Code, working from the plan in [docs/PLAN.md](docs/PLAN.md) and the rules in
[CLAUDE.md](CLAUDE.md). Below are 3 mistakes the AI made, 1 decision where I went against it, and
the raw running log. Every item points to a commit or a line in `ai-logs/`.

One thing to say up front: Claude Code spotted all three mistakes itself and reported them, rather
than hiding them. My part was reading its reports and plans, deciding what to do, and checking
the fix.

## 3 AI mistakes, caught and fixed

### 1. Generated "stuck" shipments that were really lost parcels

- **What the AI did.** In C1 (`d44bf19`), the data generator could leave any order older than 7
  days in `shipped` to make about 3% "stuck" orders for the flags. So the Flags tab listed parcels
  still in transit 85 days after the order, going back to early September. A parcel that old is
  lost, not stuck, and a support lead would see the data as fake.
- **How it was caught.** Not by a test. `test_data.py` checked totals, AWBs and dates, but not how
  old a stuck order could be. Claude Code saw it while checking the C4 page in the browser pane
  and reported it as "stuck shipments look too old" instead of quietly changing the data. I told
  it to make them recent.
- **The fix (`a7f678d`).**
  - Only orders 8–21 days old can stay in `shipped` (`STUCK_MAX_AGE` in
    `support_tool/generate_data.py`).
  - The data was regenerated with `--seed 42`, which gives 33 stuck orders, 7–20 whole days old at
    AS_OF.
  - `tests/test_data.py` now fails if a stuck order is older than 21 days.
- **What I learned.** Tests on generated data check the rules you thought of. Looking at the data
  the way a user would caught a rule nobody had written down.

### 2. A guess about caching that turned into a "fact"

- **What the AI did.** In baseline run 1, only Q4 and Q8 got a cache hit, each of exactly 1,024
  tokens (`ddfede9`).
  - Claude first offered 1,024-token blocks as a likely explanation it couldn't confirm
    (`ai-logs/02-part-b.md`).
  - In the next session's plan, it stated it as fact: "1,024 is the size of Groq's cache block",
    so my version "will probably never be cached" (`ai-logs/02-part-b5-b8.md`, line 20).
- **How it was caught.** By a number. Improved run 3 (`results/improved_r3.json`, `2c96c3d`) got
  256 cached tokens on Q7, a prompt it had already sent in runs 1 and 2. 256 isn't a multiple of
  1,024. Claude Code noticed and corrected its own note when it summarised the runs (line 745 of
  the same log).
- **The fix.** No code depended on the claim. The README reports only measured cached shares (11%,
  23% and 28% for the baseline's runs; 0, 0 and 256 tokens for mine) and makes no claim about how
  Groq's cache works inside.
- **What I learned.** A hedged guess repeated once comes back as a fact. Only measured numbers go
  in the README.

### 3. Breaking a rule that was already in CLAUDE.md

- **What the AI did.** From the first commit (`cb74a90`), CLAUDE.md has said that on Windows,
  direct Python runs need UTF-8 mode: Python's default there (cp1252) crashes on characters like
  ₹. Right after the B2 test run, Claude Code checked the results with a one-line Python command
  without UTF-8 mode. It crashed on a non-breaking hyphen in one of the answers
  (`ai-logs/02-part-b.md`, line 877).
- **How it was caught.** The command failed. Nothing was lost: the run had already written its
  results file, and the crash was only in the check.
- **The fix.** It re-ran the check with UTF-8 mode on. Measured runs never depended on anyone
  remembering: `measure.py` sets `PYTHONUTF8=1` for every script it runs (`b32a259`).
- **What I learned.** A rule in CLAUDE.md is a request, not a lock, the same as for the `.env` deny
  rule. The protection that held was the one written into the code.

## 1 decision I made against the AI

**I told Claude Code to write the code itself instead of handing parts of it to me.**

- **What it suggested.** Claude Code was running in its Learning style, which asks the user to
  write key pieces of code. In B2 it left a `TODO(human)` in `brew_buddy/llm.py`, so I would write
  `_cached_tokens(usage)`, the function behind the cached-share column and the cached pricing
  (`ai-logs/02-part-b.md`, lines 765–780).
- **What I did.** I said no. I told it to write the code itself, and said I'd optimise the
  project once it was complete (line 837).
- **Why.** I wanted the whole pipeline built and measured first, so I could spend my time reading
  and checking finished code rather than filling in pieces one at a time.
- **What came of it.**
  - Claude wrote the function (`28d0f35`). A null `prompt_tokens_details` counts as 0, and the run
    stops if `cached_tokens` is ever larger than `prompt_tokens`, because then every cost would be
    wrong.
  - "Write the code yourself, no TODO(human)" became a standing instruction for later sessions, and
    it's now in CLAUDE.md.

## Running log

Everything that went wrong, nearly went wrong, or changed from the plan, in order. Commits are on
`main`; the session logs are in `ai-logs/`.

### S1 to B4 (`ai-logs/02-part-b.md`)

- **Claude read the brief from my Downloads folder without being asked.** It found the
  assignment PDF there and copied kb-001 to kb-005 word for word from it (`ac10b9c`). It was the
  right file, but it was outside the repo.
- **The Groq SDK retries rate-limit errors twice by default, and sleeps inside the timed call.**
  That's the plan's "retries inside the timer" mistake, hidden in a library default. Claude Code
  found it before the first run. The client now runs with `max_retries=0`, and `runner.py` re-runs
  the whole question instead (`28d0f35`).
- **The given `baseline.py` crashes on ₹ under Windows' cp1252.** Its `json.dump` writes without an
  encoding, so it would have died after all 15 paid calls. Claude reproduced it before any measured
  run. `measure.py` runs scripts with `PYTHONUTF8=1`, and `baseline.py` stays as given (`b32a259`).
- **The `TODO(human)` in `_cached_tokens`:** my decision above.
- **Claude's check one-liner crashed on cp1252:** mistake 3.
- **Baseline run 1 was barely cached:** only Q4 and Q8, 1,024 tokens each, 11% of the input. That's
  far below the plan's worked example. It's recorded as seen, with no assumed cache rate
  (`ddfede9`).

### B5 to B8 (`ai-logs/02-part-b5-b8.md`)

- **Claude disclosed that it had already seen the held-out questions.** They're in PLAN.md's
  Appendix C, so it read them along with the plan. It said so up front and promised not to tune on
  them. The word map, stopwords, k and router patterns were chosen on the test set only, and H8
  stays a miss.
- **The 1,024-block claim:** mistake 2.
- **Q5 isn't fully blind.** Claude flagged that the shortcut's fixed handover gives the version
  away. The README says so.
- **Blind scoring.** The plan had me score run 1 by hand. The CSV sheet wasn't fillable for me in
  the format it came in, so I asked Claude Code to score it instead (`b556ced`).
  - It scored from the sheet alone and un-blinded only through `score.py unblind`, after every mark
    was in.
  - I read the marks afterwards and changed none.
  - This makes the official quality numbers AI scores, not hand scores. The README says so in the
    results section.

### C1 to C4 (`ai-logs/03-part-c.md`)

- **The brief's sample rows came from the assignment PDF in my Downloads folder**, the same as the
  KB in S1.
- **A change from the plan that I agreed to.** PLAN.md has the generator write into `orders.csv`
  itself. Claude proposed keeping the brief's rows in `sample_orders.csv` and `sample_tickets.csv`
  and writing `orders.csv` from them, so a second run never reads its own output (`d44bf19`).
- **Three display problems in the Streamlit page**, which Claude Code saw in the browser pane and
  fixed before committing C4 (`a6a33d1`):
  - the sidebar date was cut off
  - the stuck-shipment warning was worded for one order only
  - the reply box hid the sign-off
- **Stuck shipments up to 85 days old:** mistake 1 (`a7f678d`).
- **Left alone on purpose.** The Flags tab shows whole days, so two stuck orders that are 7 days
  and some hours old show "7" under "more than 7 days". It's correct, but could confuse a viewer.
  It's in the README's "next" list.

### C5 to D2 (`ai-logs/04-c5-d2.md`)

- **The README draft said something false about `measure.py`.** It said `measure.py` "refuses" to
  file a row from another model. It only flags the row, and still files the run. Claude caught this
  by checking the claim against `measure.py` before committing (`7cace16`).

### D3 (`ai-logs/05-d3.md`)

- **`streamlit run` stopped at an email prompt on a new machine.** C4 and the README said the page
  starts with one command. On my machine it does, only because `~/.streamlit/credentials.toml`
  already exists. The fresh-clone test caught it: Streamlit's own credentials check, run in the
  clone with an empty home folder, printed "Welcome to Streamlit!" and asked for an email before the
  app could start. Fix: `.streamlit/config.toml` turns the prompt off (`14c70a2`).
- **A number that didn't match the run.** Claude first wrote the install time into the README as
  3 min 38 s. The run had logged 221 s, which is 3 min 41 s. Caught while rereading the diff,
  before the commit (`14c70a2`).
