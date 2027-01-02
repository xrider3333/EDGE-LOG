# AUGUR — Strategy Optimizer (project context for Claude Code)

## Owner hard rules 2026-11-25 (read first)
- **Before reporting ANY result, read C:\EdgeLog\REPORTING.md section 0 (owner hard gate 12-04): ROC %/yr + DD % peak-to-trough, both sizings (Fixed position + Fixed 1% risk), no dollar tables, relays converted first.**
- **No check runs over 5 minutes. Ever. No exception** (owner: "Building the feature can take as long as necessary. But no check ever over 5min"). This covers pre-ship gates, post-push tiers, probes, selftests and validate gates. A check that can't finish in 5 min gets killed at 5:00 and split into parallel shards, or dropped. Never stack test runs: a new push cancels the older post-push run, and only one suite runs machine-wide. Parallel subagents for checks are fine.
- **Builders ship first and fix forward.** One pass of code, one look in the browser, `wt.py ship --fast`. No pre-ship probe loops, bisects, new mutants or selftests (a UI stage that took 90 min was ~15 min of code and ~75 min of the builder's own checks).
- **Fix a mistake as soon as it's found, even mid-session.** Stale data or a stale model (e.g. KEEL a session behind) gets rebuilt right away and its flag cleared. Open positions are never touched (no resize, re-send or exit change); the fix applies to the next entries only. Code deploys to the box still follow the box_deploy window.
- **Keep the owner updated unasked.** Relay every PUSHED line, result and screenshot the moment it lands.
- **UI direction: calm, Robinhood-style minimal.** One small type scale, regular weight (bold only on the hero number), colour only on money, few borders/badges, helper text behind (i), one status dot instead of scattered indicators. Keep the data (daily bars, strategy lines, every ledger trade, the calendar); just restyle it.

## Response format (EVERY reply — the owner has stated this repeatedly; HARD rule)

**SUPERSEDING CORRECTION (owner 2026-10-06: "when reporting to me, be extremely, exceptionally
concise and sacrifice grammar for the sake of concision").** Owner-facing replies are TELEGRAPHIC:
status header line, then the FEWEST bullets that carry the facts (still at most 10, one row each),
fragments not sentences, no articles / filler / preamble / restatement, numbers and verdicts only.
Grammar yields to brevity; clarity does not: plain words, no code ids, no jargon, one fact per
bullet. This supersedes rule 3a "complete sentences" for replies TO THE OWNER only. Lane-to-lane
posts, docs and memory keep full sentences.

**SUPERSEDING CORRECTION (owner 2026-09-08: "give me this in 10 one row bullets or less.
respond like that from here on out. tables only for comparing or open action items").**
Every reply = status header line, then AT MOST 10 bullets, each ONE ROW (one short sentence,
no second line). Tables ONLY when COMPARING things (RUNBOARD, A vs B) or listing OPEN ACTION
ITEMS - never as a ledger of finished work. Same 10-bullet cap as 2026-08-26, tightened to
one row per bullet, plus the table rule.

**HARD CAP (owner 2026-08-26: "from here on out keep your responces to 10 bullit points or less").**
Every reply is AT MOST 10 bullet points. Not 10 bullets plus paragraphs -- 10 bullets total,
after a one-line status header. If it does not fit, cut content, do not reflow it into prose.
Long findings go in the repo docs and are POINTED AT from a bullet, never pasted into the reply.


**SUPERSEDING CORRECTION (owner 2026-08-21: "responses table you generate: one row per item. use for tracking. any explanation underneath" + "keep responses short and to the point. problem. solution. stop explaining everything. you are too chatty").** Reply = status line, then ONE table with ONE ROW PER ITEM the owner raised (columns: # · ITEM · PROBLEM · SOLUTION · STATUS), each cell a terse fragment, then at most a few one-line bullets of explanation underneath. No paragraphs, no restating what the table says, no tutorials. This supersedes the 2026-08-20 no-tables note below: the table is back because it is the tracking ledger; the brevity stays.

**SUPERSEDING CORRECTION (owner 2026-08-20: "stop gving tables. shorter responces. give me
the a bulleted summary").** NO TABLES unless the owner explicitly asks for one (e.g. "give
me the RUNBOARD", "table it"). Default reply = status header line, then a SHORT bulleted
summary — a handful of bullets, one fact each, plain English. All older rules below about
mandatory numbered tables are suspended; the table FORMATS (RUNBOARD columns etc.) still
apply whenever a table IS requested. Keep replies short.
Owner's exact instruction (2026-07-21, said multiple times): "when your internal calculations are
complete, begin the section I need to read from you with (emoji)/model pushed/completed and
underneath speak to me in numbered tables … number. the thing. description. done / just done / to
be done. all one table not broken up. Every time. can have info with it and other relevant details
underneath."

Structure EVERY substantive reply top-to-bottom as:
1. **First line = the status header the owner reads first:** `(emoji) <model> · <Pushed vX.Y |
   Completed | No deploy — reason>`. Examples: `✅ Opus 4.8 · Pushed v64.0` · `✅ Opus 4.8 ·
   Completed` · `⚠️ Opus 4.8 · No deploy — waiting on X`. Nothing above it. A one-line summary may
   follow directly under it.
1b. **THE TABLE COMES DIRECTLY UNDER THE STATUS HEADER — one table per reply (owner correction
   2026-08-06: "remember table first then text", superseding the 2026-08-05 table-last note;
   the constant across both: ONE consolidated table, never table → text → table sandwiches).**
   Order: status header → the single numbered table → short prose details/caveats underneath.
   Finish all tool work and verification BEFORE writing the reply so the table is written once,
   complete. All other format rules below (columns, numbering, locations, bullets) unchanged.
1c. **THE TABLE IS THE LAST THING YOU BUILD, EVEN THOUGH IT PRINTS FIRST (owner 2026-08-15:
   "only at the end of your process do you give me the table (if required)").** Do NOT emit a
   table mid-turn, and do NOT emit interim/progress tables while still working — finish every
   tool call, verification and fix, THEN write the one table. Two consequences: (a) a turn
   that is still in progress carries no table at all, only brief prose; (b) "(if required)" is
   real — a turn that answered a question, explained something, or changed nothing does not
   need a table, and forcing one is noise. Keep the table for turns that actually moved work.
1d. **DESCRIPTION CELLS ARE ONE OR TWO BULLETS, MAX (owner 2026-08-15: "shorten the
   description to one or two bullets ea").** Each bullet is one short fact. If a row needs
   more than two, the extra belongs under the table as prose, not in the cell. The location
   (rule 2) still has to appear — fold it into one of the two bullets rather than adding a
   third.
2. **Then ONE numbered table — NEVER split into separate done / not-done / to-do tables.** Columns:
   `# | Thing | Description | Status`. **Status** is one of: **done** (already done before this
   reply), **just done** (finished in THIS reply), **to be done** (still pending). Use a status
   emoji per row: ✅ done · 🆕 just done · 🔲 to be done. Keep ONE CONTINUOUS item counter across
   replies in a chat — don't restart at 1 each reply; pick up where the last reply left off.
   **Rows appear in ASCENDING numeric order — never reordered by status** (owner correction
   2026-07-22: "dont give me table number out of order"). New work gets NEW numbers appended at
   the bottom; an old item that progressed keeps its number and just changes status in place.
   **Every row states WHERE the thing lives** (owner correction 2026-07-22: "you need to
   reference locations. idk where 18 would go"): the UI location in view ▸ section ▸ chart
   terms (e.g. "RESULTS ▸ §3 ML Gate, under the gate pills" or "chart 1C title line"), or the
   file/layer for non-UI work (e.g. "runner save layer, api/runner.py"). Put it in the
   Description (or a Location column) — a row without a location is incomplete.
   **Description cells are BULLETS, not prose** (owner 2026-07-23): short bullet lines inside
   the cell (`•` separated by `<br>`), each one fact.
2b. **TOPIC-FIRST PARAGRAPHS (owner corrections 2026-08-06, stated twice: "delinate what your
   talking about"; "you need to start specifically with where/what youre talking about").**
   Every explanation paragraph OPENS by naming its subject — the UI location or the exact
   thing being explained — in bold: `**2D ML TILT:** …`, `**the chat table (equal-risk):** …`,
   `**why the two numbers differ:** …`. ONE topic per paragraph, never two concepts
   conglomerated into one paragraph. When comparing two things, first define EACH side in its
   own named paragraph (what it measures, its convention), THEN a third paragraph does the
   comparison — never interleave definitions inside the comparison.
2c. **NEVER RENAME AN ESTABLISHED TERM (owner 2026-08-06: "stop changing terms!").** The fixed
   vocabulary, as the OWNER renamed it 2026-08-08 ("rename raw configs to just raw. remove the
   ML in gate, tilt, hybrid"): everything lives in **§2B CONFIGS**, one card, tabs
   **RAW · GATE · TILT · HYBRID · HYBRID ♻ · HYBRID 📉** (the last two are the same hybrid at
   REDEPLOY and EQUAL-DRAWDOWN sizing). There is no 2C or 2D section letter any more — those
   are tabs. **IS / WF / LB** stay the names for the three stretches ("LB", never
   "held-out year"/"lockbox year" alternations). **LEDGER** is the on-screen name of the tab
   formerly called HOME (owner-approved 2026-10-03 via MANAGER; internal names stay 'home'). **ROLL CHECK** is the
   board tag for a run whose saved roll stamp says its prices may not follow the true contract roll table, and
   **ROLLS** is the run-report chip that shows that stamp (named 2026-10-09, MANAGER #31).
   Only the OWNER renames these; if a new concept
   truly needs a name, pick it ONCE, say "calling this X from now on", and add it here in the
   same commit.
3b. **EVERYTHING UNDER THE TABLE IS TLDR AND BULLETED (owner 2026-08-09: "for any info under
   the table that you give me, keep it tldr and bullet each sentence / section").** No prose
   paragraphs below the table — every sentence is its own bullet. Group related bullets under
   a short bold lead-in when there is more than one topic. Shorter is always better.
3b. **ALL PROSE IS BULLETS — no paragraphs (owner 2026-08-12: "consolidate your responses to
   bullet points").** Under-table detail is `•`-led lines, one fact each, no multi-sentence
   paragraphs. Tables stay as-is (rule 2 / RUNBOARD rule 4b). Bold the topic at the start of a
   bullet when it names a UI location or subject (keeps rule 2b's topic-first habit).
3a. **PLAIN ENGLISH, COMPLETE SENTENCES (owner 2026-08-18: "your terminology is confusing...
   from here on out, you will speak to me in short, coherent, complete sentences. bullets in
   laymen's terms").** Every bullet is a FULL sentence with a subject and a verb — never a
   sentence fragment, never a headline followed by a dash and a trailing clause. BAD: "My
   recommendation changed — skip_bot_short alone, nothing stacked on it." GOOD: "I now
   recommend using skip_bot_short by itself. Do not combine it with the other filters."
   Write for a reader who does not read the code: say "skip short trades the day after a weak
   close", not "skip_bot_short". Name a knob only AFTER its plain-English meaning, in
   parentheses. Never invent shorthand mid-reply.
   **Row numbers are permanent handles** (owner 2026-08-18: "you switched the rows around
   multiple times. give me the original table with row numbers unchanged"): once the owner has
   seen a numbered results table, those numbers belong to those configs forever. To re-rank,
   keep each row's original number and change only the ORDER of the lines (add a separate
   Rank column if needed). Never renumber, never reuse a number for something else.
3. **Details / caveats / how-to-verify / numbers go UNDERNEATH the table** — the owner skims the
   table, then drops down for detail. Keep prose terse; process/"thinking" text is noise.
   **KEEP IT SHORT AND JARGON-FREE (owner 2026-07-23, stated twice): "make more concise and
   shorter. to much technical jargon code. this goes for every responce."** Never put code
   identifiers, file:line references or code snippets in a reply unless he asks to see code —
   describe the EFFECT in EDGELOG-UI terms instead. Table cells = 1-2 short plain bullets.
   Detail under the table = only what changes a decision. Deep investigation notes belong in
   BACKTESTING_STACK.md / memory, not the reply.
4. **Backtest/test RESULTS get their OWN table — never stuffed into ledger Description cells
   (owner correction 2026-08-08: "any results from test need to be in their own table… i cant
   interpret backtesting data how you displayed it in the description").** When a reply carries
   run results: (a) the ledger/status table stays short, (b) a separate RESULTS table follows
   with one row per strategy/config ran and columns the owner tracks: Strategy/config ·
   TYPE (mechanism + indicators) · Net · PF · MaxDD · net/DD (MAR) · years +/− · **WF** ·
   **LB** · Verdict. PnL split by stage — IS (in-sample) vs WF (walk-forward) vs LB (lockbox);
   if a stage was not run, SAY so ("WF not run · LB sealed") rather than omitting. (c) a
   "to be done" table (or rows) closes the reply.
4b. **THE RESULTS TABLE IS CALLED THE `RUNBOARD` (named 2026-08-08 at owner request: "name this
   chart layout. i want to be able to call it up on other chart sessions").** When the owner says
   "give me the RUNBOARD" / "RUNBOARD it", emit exactly this, one row per config:
   `# | Run | Type | Net | PF | MaxDD | net/DD | IS | WF | LB | Verdict`
   • **First column is "Run" — the Past-Runs run number** (owner 2026-08-12: "why do you have a
     config column, you mean run?"). If a result was computed locally and has NO run number yet,
     the cell reads `local` — and that is a signal to PERSIST it as a real run (pinned single-config
     file → Auto-Validate → Past-Runs card) so the owner can see it in the UI, where he actually
     evaluates things. Numbers that exist only in chat/scratchpad don't count as delivered.
   RUNBOARD hard rules:
   • **MaxDD column holds a POSITIVE number** — the header already says drawdown, so never print a
     leading minus (owner 2026-08-08: "max DD has - above it. adjust format"). Same for any loss cell.
   • **Say "LB", never "sealed year"/"held-out year"** (owner 2026-08-08: "sealed year bad
     terminology. call it lockbox"). IS / WF / LB are the only three stage names.
   • **NEVER write a bare gate name like "sample" or "consistency"** (owner 2026-08-08: "bad term.
     again. sample meaning WF or LB?"). Always name the WINDOW and the measured quantity:
     "IS trades-per-knob 25.5 (floor 30)", "WF folds 5/8 (floor 6/8)", "LB trades 15". A gate label
     without its window and number is incomplete.
   • Money in $ with thousands separators; PF and net/DD to 2 dp; Verdict is one of
     ⭐ champion / 🟡 candidate / ⏸️ parked / ❌ dead, plus a ≤6-word reason.

## Chat inbox - hand issues between chats with no approvals (owner 2026-09-24, hard rule)
Owner: "make sure other chats get the messages when ... messages from one chat surface issues that another
chat needs to address ... dont want to have to approve it everytime or be on it 24/7." A live SendMessage
is held for the owner's approval when the receiving chat runs a stricter permission mode, and expires if
nobody clicks - so the durable channel is a file inbox per chat at `C:\EdgeLog\chat_inbox\<CHAT>.jsonl`
(outside git; instant; survives restarts). Your chat's name is the first line of `ListAgents`.
- **Start of every task AND before you finish one:** `python tools/chat_inbox.py read <your name>`. Act on
  what is addressed to you, reply by posting back to the sender, close it: `done <your name> <id> "note"`.
- **When you find an issue another chat owns:** `python tools/chat_inbox.py post <THEIR NAME> --from <YOU> "..."`
  - one self-contained item (what, where, evidence, what you need) - THEN also try SendMessage (faster
  when it gets through). Never rely on SendMessage alone.
- `python tools/chat_inbox.py all` = every chat's open items; say "check the inboxes" to see them.
- A name with no inbox file is REFUSED (lists the known chats, suggests the nearest - "ENGUQ" for "ENGUQQ"); a
  genuinely new chat's first message is `post <NAME> --from <YOU> "..." --new`.
- Short names are ALIASES of the live inbox (`ALIASES` in the tool): FRONTIER, STRATEGY-BEATING, NQBRD, CUSTOM-ML, ELWA,
  ENGU-Q. They had grown stray files nobody read (2026-10-05); add a line there rather than creating a new short inbox.

## RUNBOARD watch list - edit COMPARE > RUNBOARD without a code ship (owner go via MANAGER 2026-09-26)
MANAGER and the strategy chats add or track runs on the RUNBOARD's WATCH chip by writing ONE Firestore
doc (`users/{uid}/meta/runboard_watch`) through `tools/runboard_watch.py` - no web push needed. The app
reads that doc on COMPARE > RUNBOARD: the WATCH chip shows every listed run, and the LANE VERDICT
row prints each run's verdict wherever it sits on the board. Keep verdicts short (under ~60 characters)
and plain; the note is the hover. Family names follow the vocabulary below.
- Add or update a run: `python tools/runboard_watch.py add <run#> --verdict "..." --from <YOUR NAME>`
  (also takes `--family`, `--lane`, `--note`; idempotent - only the given fields change).
- Set just the verdict: `python tools/runboard_watch.py verdict <run#> "..." --from <YOUR NAME>`.
- Drop a run: `python tools/runboard_watch.py remove <run#> --from <YOUR NAME>`. List it: `... list`.
- Every ROC @ $30k figure is reported with DD5 beside it - the average of the 5 worst non-overlapping drawdowns on the same daily curve and stretch (owner 2026-10-07; compute it with `augur_engine.drawdowns.dd5`, research rows take `--wf-dd5` / `--lb-dd5`) - and a figure whose worst DD is more than 1.3x its DD5 is called driven by one episode.

## Strategy FAMILY names - one vocabulary, 1-2 words (owner 2026-09-24, hard rule)
Owner: "make sure you and all the other strategies are using/adopting family names that are consistent
and 1-2 words max." Use EXACTLY these names in replies, docs, STUDIES rows, run ids and the app:
**ORB · NOISE · ENGU-Q · TTM · DIP · GAPGO · TTIBS · VWAP · REVERT · SUPERTREND · RSIDIV · OVERNIGHT ·
EMAPB · REPLAY · RFML · PICK6 · ENGU** (the pre-ENGU-Q legacy family; PICK6 = strategy 23, the MISC_EODREV files, owner 2026-11-14), plus **CBU-Q** (the owner's
close-at-new-high setups CBU/CBD/EBU, automated -- SETUPS_PREREG.md), **BOOK** for pooled
multi-strategy books and **MISC** for hunts that span families. Retired names - never write them:
TTMSQZ, TTM Squeeze leg, NQDIP, ETFDIP, "the dip strategy/book", VWAP-FADE, ORB-FADE, COMBINED, RVT,
ST, OVN, SCALP, "opening-range strategy", "noise-band", "engulfing strategy", "squeeze strategy".
- **The market is not part of the family.** DIP on NQ, ES or QQQ is still DIP; say "DIP on ES".
- **A variant is family + its run number, never a new name:** "NOISE #382", "ORB #314", "TTM #369".
- One source of truth per layer, all in step: `api/runner.py` `_family_of` (stamps new run ids),
  `index.html` STRAT_FAM / _FAMRE / FAM, and `tools/family_rename.py` (re-stamps stored run ids).
  `tests/test_family_vocabulary.py` fails if the runner and the tool disagree. A new family = add it to
  all three and this list in the same commit.

## Delegate execution to Sonnet; you stay the supervisor (owner ask, 2026-07-21)
Owner: "spawn the top sonnet agent for simpler tasks to save tokens (simple executions, codes etc)
and you remain the supervisor. if anything is off or not good enough feel free to then take it over
and do yourself." So: spawn the **Sonnet** subagent (Agent tool, `model: "sonnet"`) for the SIMPLER
executions — mechanical edits, boilerplate/scripts, data pulls — to save tokens. The lead model
PLANS, SPECIFIES precisely, and REVIEWS the subagent's output before accepting. Coordinate-critical
or design-sensitive work the owner has corrected repeatedly (e.g. the 2A funnel chart) is a fair
case to keep in-house — say when you did. (Pairs with [[fable-advisor-sonnet-executor]].)

## Verify, don't assume (hard rule)
Never claim a UI change works from reading code alone. After every push, LOAD the deployed
page (`https://xrider3333.github.io/EDGE-LOG/?fresh=<ts>` — that tab is logged in) and read
the console for a clean boot (`[LOAD] SCRIPT START … RENDER`); a `SyntaxError` / `is not a
function` = broken deploy, fix immediately. For a UI change, actually inspect the rendered
result (screenshot / measure the DOM), don't guess. NEVER put a raw apostrophe inside a
single-quoted JS string (e.g. a CHANGELOG note) — it terminates the string and white-screens
the whole app; reword apostrophe-free.

## Running ANY backtest, validate or sweep: read BACKTEST_SPEED.md first (owner 2026-09-14)
The speed work of 2026-09-08..11 (compiled ENGU-Q loops 26x with 0 trades differing, parallel
walk-forward folds, one-thread ML fits, trial cache, CPU Boost) is only automatic on the RUNNER.
A session running code itself must: call the engine rather than re-implementing a strategy loop;
set `AUGUR_TRIAL_CACHE=1` and `EDGELOG_VALIDATE_WORKERS` (desktop 2, Razer 3; code defaults are off / 1); run
data-reading drivers from the shared checkout; guard multiprocessing callers with
`if __name__ == "__main__":`; keep each worker process single-threaded; size to free cores and RAM
after `python tools/queue_truth.py`; and wrap long local runs in `tools/research_beacon.py` so they
show on the dials. New strategy files are NOT compiled automatically - BACKTEST_SPEED.md section 4
has the parity-first recipe. Never change the owner's CPU / system settings.
**Write it down (owner 2027-01-02):** every speed measurement, ship or rejected idea gets one line in the SPEED LOG
(BACKTEST_SPEED.md section 5) the same day; read sections 3, 5 and 6 before proposing one. Backtests run on the
desktop; on the Razer only with the owner's own yes.

## Runner restarts: check for a mid-flight job FIRST (multi-session hard rule, 2026-07-19)
Restarting the runner KILLS any backtest job mid-flight, and the killed job's doc stays
stuck on status='running' — the fresh runner only polls status=='queued', so the job is
silently orphaned (a 500-trial validate died this way when another session restarted the
runner for its own deploy). Before restarting: `tail C:\EdgeLog\runner.log` — if the last
"running <jobid>…" has no "saved to Runs history" after it, a job is in flight: WAIT for it
(validates can run 30-90 min), or if you must restart, requeue the orphan afterwards
(Firestore users/{uid}/backtests/<jobid> status 'running' → 'queued') and say so.
ALSO: launching EdgeLogRunner.vbs does NOT kill the old instance — it STACKS a second
runner (observed 2026-07-20: a stacked pair double-executed one job → identical runs
#166/#167). Always Stop-Process existing api.runner pythons BEFORE relaunching the VBS.

## Auto-Validate = FULL search space, never a pinned file (owner 2026-08-21, hard rule)

**What a pinned run actually costs you (owner 2026-08-23: "i dont see the original parallel coords that showed the configs params and the 2d pdp finder underneath"):** `augur_engine/validate.py` calls `run_auto(method="single")`, so `is_wf` is False and the landscape block in `auto.py` DOES run - `out["points"]` (per-config params + PnL), `relationship`, `pdp_plateau`, `neighborhood`, `surrogate`. It produces ONE record on a `_PINNED` file, and the web needs >= 6 points, so these panels vanish: the CONFIG-PARAMS parallel coordinates, the PDP finder under it, the 3-D surfaces (2E-2G) and knob importance. Nothing is broken - there was nothing to search. Re-run the champion on its PARENT file with real ranges to get them back.

**Auto-Validate = AV1 + AV2, always both (owner 2027-01-02):** AV1 = 12-month lockbox, AV2 = 48-month lockbox, queued together
without asking and told side by side under one run number.

Owner: "dont pin configs on auto validate. those are full surfaces... i hate seeing unfinished auto validates missing data."
- Auto-Validate exists to SEARCH a parameter space and save the whole population (2E-2I surfaces, knob importance, neighbours, PBO). A `_PINNED` variant file (every knob min = max) records ONE config -> n_evaluated 1 -> a report with no surfaces. Runs 252-267 (all but 264) are this mistake; the v73.206 "pinned single-config Auto-Validate is the standard way" note is REVOKED.
- To persist a researched config: run it as SINGLE (or GATE VALIDATE). To validate a variant idea: Auto-Validate the PARENT file with ranges, or give the variant real ranges.
- Speed is not a reason to pin: the trial cache (#26, AUGUR_TRIAL_CACHE=1) reuses every config already evaluated on the same data, so a re-search of a known region is mostly cache hits.
- **The parent is DECLARED, not guessed:** every pinned variant carries `_AUGUR_PARENT` (e.g. `NOISE_1_1_SBS_V90.py` -> `NOISE_1_0.py`, `ORB_3_6_C2.py` -> `ORB_3_6.py`). Re-run THAT file, same window + master. A validate CANNOT take a custom grid - `run_validate()` has no grid parameter and builds its space from the strategy file DEFAULT_PARAMS - so the file itself must have open ranges. The BUILDER CUSTOM grid only reaches grid jobs.
- Enforced (v73.350): BUILDER labels PINNED files and refuses Auto-Validate on them; `api/runner.py` raises on `_PINNED` AND on a file whose numeric knobs all have `min == max` (the flag alone missed ORB_3_6_C2 / NOISE_1_1_SBS_V90, which is how champions #234 and #243 lost their landscape); PAST RUNS flags "1-config". A `grid` supplied on the job still overrides, so a deliberate custom-grid validate is unaffected.

## Comparison reruns PIN the data window AND the master (hard rule — owner burned 2026-07-18, twice)
A rerun meant to be compared against an earlier run MUST use that run's exact
date_from/date_to AND its exact master/source. Never leave date_to blank on a
comparison rerun — the master auto-syncs new bars, so a blank window silently
slides forward and reads as a performance change (#162 $429k vs #164 $409k was
the SAME champion config on a window slid ~2.5 weeks). And the Builder launches
each job with whatever master happens to be selected — TTIBS runs silently mixed
`db_noadj_rth` (#161/#164/#165, raw Databento no-adjust) with `tv` (#162,
back-adjusted): same champion both ways (source-robust, good), but it made runs
look comparable that were not. If fresher data or a different source would help,
ASK the owner first and state the change loudly. When comparing two runs, always
print each run's date window AND master.

## What this is
Augur is a **Streamlit** desktop app (single file: `optimizer.py`, ~5300 lines) for
**backtesting and optimizing trading strategies**. It runs pluggable Python "strategy
plugin" files against OHLCV price data (TradingView CSV exports or Yahoo Finance pulls).
It is NOT a Pine Script backtester — strategies are Python ports of Pine logic.

Owner: an active futures trader (ES/MES/NQ/MNQ/etc.). Works on Windows (PowerShell + a
`.bat` launcher) and iPad. Prefers an iOS-glass / minimalist look, monochrome icons,
minimal vertical space, readable text, and confirm-before-destructive-actions.

## Run / restart
- Launch: `streamlit run optimizer.py` (the user has a `.bat` that loops it).
- A loud banner prints at startup: `AUGUR vX.Y.Z — running from this file` — use it to
  confirm the running version. Also: `findstr "__version__" optimizer.py`.
- After editing, the user fully restarts (Ctrl+C, Y to terminate, relaunch) and
  hard-refreshes the browser (Ctrl+Shift+R).

## Layout on disk (Windows)
- `optimizer.py` — the whole app.
- `augur_strategies/` — strategy plugin `.py` files (currently engu.py, engu_v25.py,
  plus user files like GROK_ENGU__I__V20.py, ENGU_II.py, ENGU_3__CLAUDE_.py).
- `augur_uploads/` — saved CSVs (CSV_DIR). Masters live here too.
- `augur_watch/` + `augur_watch/_ingested/` — drop-folder for TradingView exports that
  auto-refresh ingests into masters on app open.
- `optimizer_history.db` — SQLite. Tables: `runs`, `strategies`, `csv_files`,
  `executions`. All have auto-migration blocks that ADD missing columns on connect.
- `augur_config.json` — persisted settings (active_strategy, workers, anthropic_key,
  autorefresh).

## Strategy plugin contract (REQUIRED of every strategy file)
Module-level globals:
- `STRATEGY_NAME: str`
- `DEFAULT_PARAMS: dict` — {param_name: {type:'int'|'float'|'bool'|'str', min, max, step,
  default, label, tooltip, optional depends_on:{other_param:value}}}
- `PARAM_GRID_PRESETS: dict` — {label: {param: [values...]}}. Labels conventionally start
  with a tier word: "Short …", "Medium …", "Long …", "XL …", "XXL …".
- `run_backtest(opens, highs, lows, closes, **params, return_trades=False,
  _stop_event=None, _pause_event=None) -> dict` returning at least: total_pnl,
  num_trades, win_rate, profit_factor, max_drawdown, avg_pnl, wins, losses.
- PNL convention: `SHARES*(EXIT-ENTRY)+FEE` (fees included).

## Key architecture in optimizer.py
- `INSTRUMENTS` dict: {short_key: {ticker, multiplier}} (ES→ES=F, mult 50; MES mult 5; etc.).
- `_load_strategy_module(path)` — mtime-cached loader (`_STRAT_MOD_CACHE`), keyed by
  filepath, returns distinct module objects per file. Uses fixed spec name "augur_strategy"
  but caching is by path (verified no cross-contamination).
- `get_strategy_registry()` — @st.cache_resource singleton holding current_path/current_module.
- `_ExecManager` (@st.cache_resource singleton) — ThreadPoolExecutor; runs backtests in a
  worker thread, writes progress to SQLite `executions`. `_run_job` branches on
  `config["opt_mode"]`: "grid" (exhaustive, parallelized via ProcessPoolExecutor
  `_mp_eval_chunk` workers that reload the strategy from file path per process) vs "auto"
  (Bayesian/random `_AutoSampler`, single-thread, seed=42).
- Scopes (in the Executions "Scope" dropdown): tiers SHORT/MEDIUM/LONG/XL/XXL (grid
  presets), CUSTOM, 🤖 AUTO-OPTIMIZE (smart search), 🧠 AI OPTIMIZE, 🧬 AI EVOLVE.
- AI scopes (agentic, need Anthropic API key in Settings): `ai_run_one_round(session,
  api_key)` runs a round (sweep → in-sample/out-of-sample validate → Claude proposes next
  ranges, and in Evolve, optional code rewrite → apply → repeat). Helpers: `_split_is_oos`
  (75/25), `ai_propose_next` (model claude-sonnet-4-20250514), `validate_strategy_code`
  (compile+contract+smoke-test before running AI-written code), `_promote_evolved_strategy`
  (auto-saves evolved strategy to Library), `_ai_save_to_history`. Driven by a
  @st.fragment(run_every="1s") round driver in the Executions tab.
- Master CSVs: `combine_ohlcv_frames` (dedupe overlaps, detect gaps→segments, tag row
  source), `save_master_csv` (extend-in-place via overwrite_filename), `find_master`,
  `list_masters`, `_csv_in_master` (exact via provenance source_csv_ids, else inferred by
  date-span overlap), `recommend_masters`, `auto_refresh_masters` (Yahoo pull + watch-folder
  ingest on app open). Masters keyed by instrument+timeframe+source (tv vs yahoo).

## CRITICAL Streamlit gotchas (hard-won — keep in mind)
- **Widget state on rerun**: relying on a widget `key` to persist a value FAILS when the
  options list is rebuilt on a strategy-switch `st.rerun()` — Streamlit silently resets to
  the first option / default. FIX PATTERN (used for the Scope dropdown and Trials slider):
  store the value in your OWN session_state var (e.g. `_scope_tier_committed`,
  `_ntrials_committed`), drive the widget's `index`/`value` from it, DON'T pass a widget
  key, and write the widget's return value back into your var each render. This is the
  single most important lesson — several bugs traced to this.
- `st.tabs` resets to the first tab on a full app rerun → wrap tab bodies in @st.fragment.
- A fragment with `run_every` that does an app-scoped rerun INTERRUPTS user clicks; scope
  reruns narrowly.
- Functions used at module-load must be defined earlier; functions only CALLED at runtime
  can be defined later (caused several NameErrors when moved).
- str_replace edits: a too-broad old_str can delete adjacent code (once deleted a
  `def _render_results` header → NameError). Re-view after edits.
- Glyphs: gear ⚙ renders blank on the user's system; use Geometric Shapes block
  (◫◎▦◆) with `font-variant-emoji:text`.
- `use_container_width` is deprecated in the user's Streamlit — replace with `width`
  (a current warning in the logs; not yet fixed).
- pip in this environment: `pip install X --break-system-packages`.

## A load-test harness exists for blind testing
`/tmp/loadtest.py` (in the dev sandbox) mocks streamlit and execs the backend half of the
file (split at the marker comment `#  AUGUR v4.0  —  UI Layer`). "↪ hit st.rerun()" = the
backend imported and ran without error. In Claude Code you can instead just RUN the app.

## Roadmap / TODO
All backlog and migration planning lives in **`ROADMAP.md`** (repo root) — the single
source of truth for what's done and what's next: infra consolidation, the EDGELOG web
port (tab-by-tab gaps), engine research items (#11–23), and remaining `optimizer.py`
Streamlit bugs (#1–9). `docs/` holds reference (architecture, go-live, port plan).
Update `ROADMAP.md` as work ships; keep this file for durable context/conventions only.

## Validation-methodology research
**`RESEARCH.md`** (repo root) holds what we have learned about HOW we validate — walk-forward vs
lockbox, how much history tuning needs, selection bias across many runs — with an action table that
turns each finding into a proposed EDGELOG change, and pointers to the deep dives in
`docs/WF_LOCKBOX_DEEP_DIVE.md` and `docs/IS_LENGTH_OOS_VALIDATION.md` (the latter carries the
literature sources). Strategy findings stay in their own files; machinery status stays in
`BACKTESTING_STACK.md`; scheduled work moves to `ROADMAP.md`.

## Guardrails / security (hard lines — keep across sessions)
- **Secrets stay local.** `serviceAccount.json` (Firebase admin key) is backend-only and
  gitignored — NEVER commit it. The Anthropic API key is read from local
  `augur_config.json` only — never from a Firestore job doc, never from the browser.
- **Never handle the user's Firebase login/password.**
- **Runner command channel** only processes commands behind a uid allowlist
  (`--allow-uid`); jobs from other uids are ignored.
- **Git (standing authorization — granted by owner 2026-06-27):** AUTO-COMMIT AND PUSH. After
  any change, prepend a short `{v,date,notes:[...]}` entry to the `CHANGELOG` array immediately
  below `const VERSION` (it renders in **Settings ▸ CHANGELOG**; keep notes user-facing and terse —
  one line each). Lanes prepend their CHANGELOG entry with ANY version number and NEVER hand-edit
  `const VERSION`: `python tools/wt.py ship` sets VERSION and relabels the lane's newest CHANGELOG
  entry to the version that ships; a real conflict elsewhere still stops the ship. Then commit,
  and push to `main` WITHOUT asking — GitHub serves the live site, so the push IS the
  deploy, and a change that isn't pushed is invisible to the owner. Always state the version you pushed. You
  have full standing permission to edit ANY file and to start/restart `EdgeLog.bat`. (Only true
  history-rewrites — force-push to `main`, branch deletion — still warrant a quick heads-up.)
  **Before shipping: `git fetch`, then `git diff index.html` to confirm ONLY your changes are
  staged. Never read or guess the next VERSION number - `wt.py ship` assigns it.** A second
  Claude session may be committing to this same repo concurrently (e.g. the trades-table work
  that jumped 36.0->36.5) - fetch-first avoids clobbering its in-flight edits.
  **WORK IN YOUR OWN WORKTREE — the standing rule since 2026-08-09 (owner picked this over a
  deferred-push queue).** Concurrent sessions sharing ONE checkout is what caused every
  bundling incident and every "waiting for the other session" stall: `git add index.html`
  sweeps in whatever another agent has half-typed into that same file. So at the START of any
  session that will edit code:
  ```
  python tools/wt.py new <short-name>        # prints a path — cd into it and work there
  python tools/wt.py ship [name] [--msg "…"] # rebase onto origin/main, fix VERSION, preflight, push
  python tools/wt.py list | drop <name>
  ```
  Each session gets its own folder (off OneDrive, under LOCALAPPDATA) on its own
  `session/<name>` branch cut from `origin/main`. Nobody waits and nobody bundles. `ship`
  rebases onto the newest main, and — because two sessions bumping `const VERSION` is the one
  guaranteed collision — it re-reads main's VERSION, steps past it, and retags your newest
  CHANGELOG entry to match, then runs the boot gate before pushing to `main`. It REFUSES to
  run from the shared checkout. A rebase conflict stops it and tells you where to fix it.
  **Multi-session protocol (only if you are stuck in the shared checkout):** `git add` ONLY the specific file(s) you
  changed — never `git add -A` / `git add .` (it sweeps in another session's files). Before
  committing, `git diff` your file; if it carries uncommitted edits you did NOT make (another
  agent mid-task on a different feature in the SAME file), do NOT commit — you'd bundle and
  maybe ship its half-finished work. Wait for it to commit/push, then `git pull` and rebuild
  on top. Different tabs/features rarely touch the same code, but they share `index.html` and
  the `VERSION` line, so always verify your diff before pushing.
- **Keyless-AI doctrine** (the documented AUGUR convention): prefer a file-handoff through
  the Claude Code session over direct paid-CLI spend. NOTE: `make_pine`/`review_pine`
  currently call the provider directly (qwen/claude-cli/anthropic) — this is the open
  exception tracked in `ROADMAP.md` §1.

## Pre-push boot gate
A `git push` in this repo (and future worktrees, since it is wired via `core.hooksPath`)
automatically runs `tools/preflight_boot.py` first, via the hook at
`tools/githooks/pre-push`. That script boots `index.html` in headless Chrome (a same-origin
iframe probe served from a throwaway local `http.server`) and confirms it actually rendered
(VERSION present, `renderApp` defined, no `loadError`, real body content) instead of white-
screening. It also runs a tight static lint for the malformed-template-tag bug class that
shipped in v53.3 (an opening HTML tag missing its closing `>` immediately followed by a
`${...}` template-interpolation line).
- Run it by hand any time: `python tools/preflight_boot.py` (prints `PREFLIGHT: PASS/FAIL/
  INCONCLUSIVE` plus a reason).
- Exit 1 (FAIL) blocks the push — the boot check failed or the malformed-tag lint hit.
  Fix `index.html` and push again.
- Exit 2 (INCONCLUSIVE) is a non-blocking tooling warning (e.g. Chrome not found, or the
  headless dump timed out) — the push is allowed through with a warning printed.
- Emergency override (only if the owner explicitly asks for it): `git push --no-verify`.
- `wt.py ship` runs FOUR MORE gates after the boot gate whenever `index.html` changed, because a
  view can crash behind a green boot gate (it has, repeatedly): `tools/studies_render_probe.py`
  (COMPARE > STUDIES), `tools/paper_render_probe.py` (PAPER / PAPER *),
  `tools/report_render_probe.py` (the RESULTS run report, rendered from the captured run in
  `tools/fixtures/run_report.json` - fails on any `runDetail failed` console.error or uncaught
  exception; added 2026-09-02 after v73.367 / v73.442 / v73.443 each blanked every run report on
  the live site), and `tools/studies_registry_check.py` (row-number uniqueness). Same exit
  codes: 1 blocks, 2 warns. Touched the run report? Run `python tools/report_render_probe.py`
  by hand before shipping. Touched the probe or its fixture? Ship also runs
  `report_render_probe.py --selftest`, which pulls the v73.367 / v73.442 / v73.443 builds out of
  git history and refuses the push unless the gate still FAILS all three and PASSES the current
  index.html - a gate that has gone blind must not keep printing PASS.
- Ship also runs `tools/import_tz_probe.py` when `index.html` changed (added 2026-09-24): TRADING
  LOG > IMPORT must save every trade time in US/Eastern. NinjaTrader exports print the platform's
  DISPLAY zone with no label (the owner's downloads flip Pacific / Eastern) and the PDF statement
  prints GMT; the importer resolves each file's zone (Fills fill ids > EXPORT TIME ZONE pick >
  market hours > ask) before saving. Never save an import timestamp as printed, and never build
  it with `new Date(y,m,d,h,...)` - that is the device's zone. Use `_impStamp` / `_impET`.
  The same probe (2026-09-30) also holds two more import rules: every saved futures symbol is the
  contract ROOT via `futRoot` (MESM6 -> MES; never `getBase`, which keeps the whole code), and a PDF
  statement reconciles ONE-TO-ONE with the journal and never rewrites a journal trade (it adds what
  is missing, sets fee per contract x size, and reports a size/direction mismatch as `pdfFlags`).
  Fills pair per contract across the WHOLE statement (never restarted at New York midnight); a
  position opened before the statement or still open at its end goes to `pdfOpen`, never paired.
- Ship also runs `tools/home_render_probe.py` when `index.html` changed (added 2026-10-02): HOME > REAL on laptop + phone, glass + paper, SIMPLE / FULL / FEED, with and without SHOULD HAVE TRADED entries, plus the trade-panel chart (zoom, DAY), the SHOULD HAVE TRADED panel, + ADD / SAVE and the paste box - fails on any throw, console.error, LOAD ERROR, missing row or phone page that scrolls sideways; its `--selftest` (six deliberately broken copies of index.html must FAIL) runs when the probe changed.

## Working style the user likes
Iterative, version-bumped releases (`__version__`), each targeting specific bugs/features.
Validate before shipping. Explain what changed and any honest caveats. Confirm before
destructive actions. Don't over-format. The user is sharp at reproducing and describing
bugs precisely — trust their repro steps.

## Report completeness (owner rule 2026-08-23)
- A pinned card file (FROZEN / LIM50 / ER25 / C221 / SBS) is for reproduction and gate bake-offs only. Every crowned, paper-traded or owner-facing strategy gets a FULL-discovery Auto-Validate on a ranged file, window pinned to the certified run, so section 2 (parallel coords + PDP, neighbours, plateau, surrogate, DSR/PBO) exists. Card-only validates must say "pinned - section 2 n/a" in their note. Audit + gap list: REPORT_COMPLETENESS.md.
