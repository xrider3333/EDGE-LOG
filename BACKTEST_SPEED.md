# BACKTEST SPEED - read this before running any backtest, validate or sweep

Owner, 2026-09-14: "add the speed changes that we did to any claude session running a backtest."
This is the one place those changes live. CLAUDE.md points here. Owner, 2027-01-02: "make sure we are
saving these to a .md ... so we can have continuity ... make sure we are fully utilizing it".

**The rule for this file:** whoever measures, ships or rejects anything about backtest speed writes one line
into the SPEED LOG (section 5) the same day: date, what, before and after, equal or not, where it is switched
on, way back. Before proposing a speed idea, read sections 3, 5 and 6. Owner of the file: chat F2 Speed.

## 0. Where backtests run now (2027-01-02)

- **All backtests, validates and sweeps run on the DESKTOP** (i7-6700K, 4 cores, 15.9 GB, small SSD C:, slow
  hard disk D:). On the Razer only with the owner's own yes (WORK_RULES.md rule 10). Section 1's "measured"
  column is from the Razer (i7-12800H, 14 cores / 20 threads, 32 GB) unless it says desktop.
- Desktop: runners 6, 7, 8 share `C:/EdgeLog/repo`; the commit they start on stands in
  `C:/EdgeLog/engine_commit.txt`, the worker count and cache path in
  `C:/EdgeLog/_run_worker.vbs`. 2 fold processes (from the
  switch to 3614813a after SOBER AV1; 1 before), not 3: memory.
- **A validate on 1-MINUTE bars over the whole history runs with 1 fold process on the desktop**: about 1.3 GB per fold process
  (ENGU-Q) up to 2-4.5 GB per trial (SUPERSCALPER), measured October 2026; two side by side can fill its 15.9 GB.
- Razer: one main runner, started with `C:\EdgeLog\_primary_only.bat` (1 fold process). Workers 2-5 are off on purpose.
- **Where the time goes** (57 validates, 146 hours): walk-forward 76 % (anchored 49, rolling 26), search 18 %, the rest 6 %.

## 1. What is already on - use it, do not undo it

| Change | Measured gain | How it is switched on | Off switch |
|---|---|---|---|
| **Compiled hot loops** (`augur_engine/fastloop.py`, Numba `@njit(cache=True)`) in the ENGU-Q 1-minute files and SUPERSCALPER (13 files on 2027-01-02) | full-history backtest **7.61 s -> 0.29 s (26x)**, **0 of 1,949 trades differ**; a 900-trial validate took 44.8 min instead of ~6 h | automatic whenever `numba` imports; the Python loop stays underneath as the fallback. Trades are equal bit for bit; totals may differ around the 15th digit (Python and numpy add up differently). Razer: installed (0.61.0). Desktop: see the log, 2027-01-02 | `EDGELOG_NO_FASTLOOP=1` (only to re-check a suspicious result) |
| **Walk-forward folds in parallel processes** (`augur_engine/wf_pool.py`) | Stage B 379 s -> 160 s with 3 processes, bit-identical rows | `EDGELOG_VALIDATE_WORKERS`: desktop 2; Razer `_primary_only.bat` 1, `_restart_runner.bat` still sets 3, so start it with the first | code default is **1** - see rule 2 |
| **ML gate + KEEL models fit on ONE thread** (`_GATE_N_JOBS=1`) | gate_validate 151 s -> 60 s, identical output | always on in code; `tests/test_gate_threads.py` fails if someone sets `n_jobs=-1` again | none - do not add one |
| **Trial cache** (#26) | a re-search of a known region is mostly cache hits (desktop, short validate: 166 s with a full cache, 431 s with an empty one) | launcher sets `AUGUR_TRIAL_CACHE=1`; file = `AUGUR_TRIAL_CACHE_DB`, belongs on a fast disk | code default is **off** - see rule 2 |
| **Trial cache keeps its file open** (commit 3614813a) | desktop, short validate: **772 s -> 431 s**, every trade and figure equal | always on in code | `AUGUR_CACHE_HOLD=0` |
| **Several job slots** (desktop: runners 6, 7, 8; the Razer's four extra workers are off) | up to 3 queued jobs at once | start-up script | each runner refuses new work under 2.5 GiB free RAM |
| **CPU Boost** (Razer Synapse -> Performance -> CPU Boost max, fans max) | idle benchmark **9.13 s -> 8.04 s (+13.5%)** | the owner set it; Synapse keeps it through reboots | the owner's machine setting - **Claude never changes system or hardware settings** |
| **900 trials by default** on Auto-Validate jobs | lower overfit probability on the ENGU-Q A/B (0.603 vs 0.802), more held-out trades | `api/runner.py` job default `n_trials` 900 | pass `n_trials` on the job |

New validates pick all of this up automatically on the runner. A session running code **locally**
only gets the parts that live in code - so follow the rules below.

## 2. Rules for a session running backtests itself (drivers, sweeps, probes, parity checks)

1. **Call the engine, never a hand-written copy of a strategy loop.** Use the strategy file's own
   functions through `run_backtest` / `run_auto` / `run_validate`. A driver that re-implements the
   walk gets none of the compiled speed and is not the parity-tested arithmetic.
2. **Set the launcher's environment before a run of your own (a pack for the desktop too):** `AUGUR_TRIAL_CACHE=1`, and
   `EDGELOG_VALIDATE_WORKERS=2` on the desktop (1 for 1-minute bars, section 0), 1 on the Razer, for a validate (or pass `workers=`). Without them a local validate is
   sequential and uncached - the slow path the runner stopped using on 2026-09-08.
3. **Run data-reading drivers from the shared checkout** (`C:\Users\xride\OneDrive\Desktop\EDGE-LOG`).
   A worktree has no master registry (`optimizer_history.db` is untracked) and no `serviceAccount.json`.
   Code changes still go through a worktree; only the run itself happens in the shared checkout.
4. **Wrap every multiprocessing caller in `if __name__ == "__main__":`.** Calling `run_validate` at
   module level breaks the spawn pool, and it silently falls back to the in-line (slow) path.
5. **Parallelise across processes, keep each process single-threaded.** `ProcessPoolExecutor`, with
   `OMP_NUM_THREADS=1`, sklearn `n_jobs=1`, XGBoost `nthread=1` inside each worker. Nested thread
   pools inside process pools were two thirds of a validate's time before 2026-09-08.
6. **Check the load first and size to what is free.** `python tools/queue_truth.py` shows the
   runner's jobs; on the desktop up to three may already be running, each validate using 2 fold processes. A busy box
   ran the same backtest at 16.2 s against 9.1 s idle, so more processes than free cores makes every
   job slower, including the owner's. Leave at least 2.5 GiB free RAM per process (the runner's own floor).
7. **Make long local runs visible.** Wrap the driver in the research beacon so it shows on the top-bar
   dials and in BUILDER instead of an idle-looking queue:
   ```python
   from research_beacon import beacon          # tools/research_beacon.py
   with beacon("ENGU-Q limit x cap grid", total=len(cells)) as b:
       for i, cell in enumerate(cells, 1):
           ...
           b.step(i)
   ```
8. **Keep research caches outside worktrees:** `C:\EdgeLog\_anatomy_cache` (or `EDGELOG_CACHE_DIR`).
   A worktree cleanup has wiped caches before.
9. **Benchmark honestly:** idle box, five repetitions, compare medians; under 3% is noise on this laptop.
10. **Do not restart the runner to "speed things up"** without checking for a job in flight (CLAUDE.md,
    runner restarts). A full restart kills every running job.

## 3. Already tested - do not propose again

| Idea | Result |
|---|---|
| GPU (3080 Ti) | no GPU code anywhere in the engine - zero gain |
| 32-bit prices ("narrow numbers") | 16.57 s vs 16.22 s = 0.98x, dead |
| Cloud compute (Modal) | assessed 2026-09-06: not worth it; job-level concurrency gave the win locally for $0 |
| Trial cache for AV2 | AV2 has another data window than AV1, so AV1's saved trials cannot help it |
| More room on the desktop's C: | makes no single test faster; it only lets a third one run beside the others |
| More trials as a speed trade | trials are a quality setting (900 default), not a speed lever |

## 4. Making another strategy fast (the compiled-loop recipe)

**New strategy files do NOT get compiled speed automatically** - the dials, beacon, fence, cache and
fold parallelism are universal; the compiled walk is per-strategy code.

Only worth doing when one backtest is slow. Measured per backtest: ENGU-Q 1-minute 7.6 s interpreted
(0.29 s compiled); ORB 0.8 s, NOISE 1.2 s, TTM 0.5 s on 5-minute / 30-minute bars - not worth it.

1. Transcribe the trade walk into `augur_engine/fastloop.py` style: line for line, keeping every
   `>=` vs `>` and `max(a, x)` exactly as written - those choices decide trades at the boundary.
2. Keep the original Python loop underneath as the fallback; take the compiled path only when the
   caller asks for nothing it cannot do (no research probes, no stop/pause events), and honour
   `EDGELOG_NO_FASTLOOP`.
3. Parity test in the pattern of `tests/test_fastloop_parity.py`: several configurations run both ways,
   requiring identical trade counts, entry bars, exit bars, entry prices and per-trade profit.
4. Before shipping, run real-data parity over the full history, trade by trade. **If a single trade
   differs, it does not ship** - every crowned run, paper leg and book card was earned by the Python loop.

## 5. SPEED LOG - one line per measurement, newest on top

| Date | What | Before -> after | Results equal? | State / way back |
|---|---|---|---|---|
| 2027-01-02 | numba 0.68.1 + llvmlite 0.50.0 on the desktop (owner: "go for numba") | one backtest, NQ 1-minute bars since 2024, beside a running SOBER: ENGU-Q ETH 9.8-13.0 s -> 0.21-0.27 s; ENGUQ VS 11.0 -> 2.03 s; ENGUQ RTH 2.7 -> 0.51 s; SUPERSCALPER 1.0 391 -> 15.8 s, 1.1 372 -> 15.5 s. Nothing for SOBER | yes, every trade in 13 of 13 files on real prices, totals within 3e-14 (pack NUMBACHECK_0102) | NOT installed yet: goes in after SOBER AV1, loops off until the check is repeated on the installed version; way back `pip uninstall numba llvmlite` or `EDGELOG_NO_FASTLOOP=1` |
| 2027-01-02 | Trial cache file from the desktop's slow D: to the SSD C: | not measured yet | cannot change results (the place is in no key) | at the same switch, sha256-checked copy of the .db and its -wal, the write log folded in on the copy only; old files stay untouched on D: |
| 2027-01-02 | Walk-forward in 2 processes on the desktop, on top of the line below | 431 s -> 366 s (walk-forward part 166 -> 106 s) | yes, every trade and field | proven (pack CACHEPROOF_0102); goes in after SOBER AV1. `EDGELOG_VALIDATE_WORKERS=1` goes back |
| 2027-01-02 | Trial cache keeps one connection open, light writes (3614813a) | 772 s -> 431 s: LEADEXT, run #591's settings, 300 trials, beside a running SOBER | yes, 828 trades, old cache readable | proven; goes in after SOBER AV1. `AUGUR_CACHE_HOLD=0` goes back. Expect less on slow-calculating strategies such as SOBER |
| 2027-01-02 | The same on the Razer | almost no gain: no validates run there | - | comes with its next restart; numba already active there |
| 2026-09-11 | Compiled ENGU-Q loops (Razer) | one backtest 7.61 s -> 0.29 s | yes, 0 of 1,949 trades differ | on |
| 2026-09-08 | One-thread ML fits | gate validate 151 s -> 60 s | yes | on |
| 2026-09-08 | Walk-forward in 3 processes (Razer) | stage B 379 s -> 160 s | yes, bit-identical rows | on |

## 6. Open ideas, sized but not started (F2, 2027-01-02)

| Idea | Expected | Why not now |
|---|---|---|
| Anchored walk-forward once over the longest window instead of per fold | ~1.6x | 2-3 days of work, highest risk of changed results |
| A compiled loop for SOBER | ~8x per setting | only worth it if the strategy is kept |
| Search itself in processes | ~1.1x | small |
| Two more 8 GB memory sticks for the desktop (two slots are free) | 3 fold processes: ~1.8x on the walk-forward instead of ~1.5x | owner's purchase |

Local AI on the desktop is measured separately: board row 508, result file `AISCOPE_0102.md` on Drive.

Sources: commits 2d0a552 (compiled loops), a953167 (parallel folds), 4bdfb63 (one-thread models),
8281313 / dd10247 (multi-worker runner); CLAUDE.md runner-restart rule.
