"""Auto-Validate pipeline — one call runs the canonical validation sequence on a fresh
strategy and returns a report card + verdict. Pure orchestration over the existing
run_auto / run_backtest engine calls (no new backtest logic).

Sequence (all on data BEFORE the reserved lockbox, so the holdout is never seen):
  A. In-sample Auto-Optimize (single 75/25 split)  -> champion params, trades/param, DSR.
  B. Rolling walk-forward                           -> walk-forward efficiency + consistency.
  A.5 (opt-in, #88) OOS-checked champion selection  -> re-crown the IS-max champion by
      walk-forward-fold OOS PnL among the top-K IS candidates, when select_oos_topk>=2.
  C. Lockbox one-shot                               -> (crowned) champion re-tested on the
      reserved slice.
Then a PASS / WEAK / FAIL verdict against professional thresholds.
"""
import datetime as _dt
import functools as _functools
import json as _json
import random as _random
import time as _time

from .data import find_master, load_master_arrays, window_cut_rule
from .engine import run_backtest
from .auto import (run_auto, _is_real as _sel_is_real, _METRIC_KEYS as _SEL_METRIC_KEYS,
                   make_slice_evaluator, score_candidates_on_folds, WARM_DAYS,
                   EngineOutOfMemory, oom_mark as _oom_mark,
                   raise_if_oom_since as _raise_if_oom_since)
from .optimize import run_grid
from .analytics import probability_backtest_overfitting, equity_curve_from_pnls, power_stats
from .analytics import strip_lb_tails
from .analytics import overfit_summary, own_luck_mark
from .analytics import (sharpe_from_trades as _sharpe_shared,
                        sortino_from_trades as _sortino_shared,
                        avg_win_loss as _avg_wl_shared)
from .analytics import bar_date_bounds as _bar_date_bounds
from .analytics import wf_oos_block as _wf_oos_block
# RAW-tab per-slice metrics (v72, owner ask: RAW's MAR/PF/WIN%/SHARPE/$-per-trade should be
#   SAMPLE-toggle-aware like GATE/TILT/HYBRID already are). Reuse GATE's exact stats shape
#   (total_pnl/num_trades/win_rate/profit_factor/max_drawdown/avg_pnl/wins/losses) so the web
#   layer's existing `_blk()`/`_P()` machinery works unmodified on RAW candidates too.
from .ml_gate import _stats as _gate_stats
from . import stretch_dd as _SDD     # owner item 51: validate.dd_pct (valued daily DD per stretch)
import pandas as _pd


def sel_as_trades(pnls):
    """A bare PnL list dressed as (entry, exit, pnl) tuples for the analytics helpers."""
    return [(0, 0, float(x)) for x in pnls]


def _parse(d):
    try:
        return _dt.date.fromisoformat(str(d)[:10])
    except Exception:
        return None


# ── STAGE CLOCK (W46, owner 2026-10-18: "why is it taking 11 hours"). A validate printed
#    nothing between its progress ticks, so a multi-hour stall could not be placed in a
#    stage. Every stage boundary now prints one line with the wall-clock time and the
#    seconds elapsed (end lines also carry the cache-write failures and None backtests
#    counted so far, so a run killed mid-way has already logged them), and the saved
#    result carries `timings` (seconds per stage) and `code_stamps`. Metadata only -
#    nothing it records feeds back into any number. ──
def _engine_git_sha():
    """`git rev-parse HEAD` of the repo this engine was loaded from; '' on any failure."""
    try:
        import os as _os
        import subprocess as _sp
        root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        r = _sp.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True,
                    text=True, timeout=10,
                    creationflags=getattr(_sp, "CREATE_NO_WINDOW", 0))
        return (r.stdout or "").strip() if r.returncode == 0 else ""
    except Exception:
        return ""


# The commit this engine's code was LOADED from, read once at import (W46 review). The
#   runner imports augur_engine once at boot (augur_engine/__init__ imports this module
#   eagerly) and keeps running that code while `wt.py ship` fast-forwards the checkout
#   under it, so asking git again at each stage would stamp a commit that never ran.
#   Each stamp's `disk_git_sha` is the checkout's HEAD when that stage began: when it
#   differs from `git_sha`, a ship landed after this process started (Stage B's pool
#   workers, spawned fresh from disk, may then run the newer code).
_LOADED_GIT_SHA = _engine_git_sha()


def _engine_epoch():
    try:
        from . import ENGINE_CACHE_EPOCH     # deferred: package __init__ sets it last
        return ENGINE_CACHE_EPOCH
    except Exception:
        return None

# RUN PROGRESS LINE (owner 11-08 via MANAGER): the stage the validate in THIS process is in, read by
#   the runner's heartbeat and stamped on the job doc. One job per runner process, so a module-level
#   dict is enough. stage_n is the stage's place in VALIDATE_STAGES (None for a stage not in it).
VALIDATE_STAGES = ("stage_a", "stage_b", "selection", "lockbox", "whole_run", "surrogate", "gate", "pills")
#   Board 499: `done` / `of` = trials finished / trials in this stage, only in the two stages that count
#   trials (stage_a, stage_b); missing in every other stage.
CURRENT_STAGE = {}


class _StageClock:
    """begin(stage) / split(stage, part) / end(stage) -> one printed marker line each,
    `timings[...]` in seconds, and a code stamp per stage begun. `check` (optional) runs
    first at every begin / end / total - run_validate passes the out-of-memory check, so
    an EngineOutOfMemory some broad handler swallowed inside a stage still stops the job
    at that stage's boundary."""

    def __init__(self, check=None):
        self.t0 = _time.time()
        self.timings = {}
        self.code_stamps = []
        self._start = {}
        self._last = {}
        self._check = check

    def _line(self, what, now, health=False):
        try:     # a log line must never break a validate
            hl = ""
            if health:
                from . import trial_cache as _TC
                _h = _TC.health_stats()
                hl = f" [cache put_failed {_h['put_failed']} none_trials {_h['none_trials']}]"
            print(f"[validate] STAGE {what} at "
                  f"{_dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} "
                  f"(elapsed {now - self.t0:.1f} s){hl}", flush=True)
        except Exception:
            pass

    def begin(self, stage):
        if self._check is not None:
            self._check()
        now = _time.time()
        self._start[stage] = self._last[stage] = now
        try:
            CURRENT_STAGE.clear()
            CURRENT_STAGE.update({
                "stage": str(stage),
                "stage_n": (VALIDATE_STAGES.index(stage) + 1) if stage in VALIDATE_STAGES else None,
                "stage_m": len(VALIDATE_STAGES),
                "stage_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                "run_at": _dt.datetime.fromtimestamp(self.t0, _dt.timezone.utc).isoformat(timespec="seconds")})
        except Exception:
            pass
        self.code_stamps.append({"stage": stage, "git_sha": _LOADED_GIT_SHA,
                                 "disk_git_sha": _engine_git_sha(),
                                 "engine_epoch": _engine_epoch()})
        self._line(f"{stage} start", now)

    def split(self, stage, part):
        now = _time.time()
        sec = now - self._last.get(stage, now)
        self._last[stage] = now
        self.timings[part] = round(sec, 3)
        self._line(f"{stage} {part} done (+{sec:.1f} s)", now)

    def end(self, stage, tail=None):
        if self._check is not None:
            self._check()
        now = _time.time()
        part = ""
        if tail:
            tsec = now - self._last.get(stage, now)
            self.timings[tail] = round(tsec, 3)
            part = f"{tail} +{tsec:.1f} s, "
        sec = now - self._start.get(stage, now)
        self.timings[stage] = round(sec, 3)
        self._line(f"{stage} end ({part}stage +{sec:.1f} s)", now, health=True)

    def total(self):
        if self._check is not None:
            self._check()
        now = _time.time()
        self.timings["total"] = round(now - self.t0, 3)
        self._line("validate end", now, health=True)


# These three were defined here and nowhere else, which is why only an Auto-Validate run
#   could show a Sharpe, a Sortino or an average loss. They now delegate to the single
#   definition in analytics.py, which run_backtest also uses - so a local .py sweep and a
#   validate put the SAME arithmetic on the same axis. Names kept; behaviour unchanged.
def _sharpe_from_trades(trades, years):
    """Annualized Sharpe from a per-trade NET-PnL series (see analytics.sharpe_from_trades)."""
    return _sharpe_shared(trades, years)


def _sortino_from_trades(trades, years):
    """Annualized Sortino, downside dispersion only (see analytics.sortino_from_trades)."""
    return _sortino_shared(trades, years)


def _avg_wl(trades):
    """Avg win / avg loss in POINTS, net of cost; avg_loss is a POSITIVE magnitude."""
    return _avg_wl_shared(trades)

# ─────────────────────────────────────────────────────────────────────────────
# Two OPT-IN blind-spot closers (both default OFF; with both off every line below
# is dead code and a validate's saved dict is byte-identical to what it was before).
#
#   save_fold_detail  — we stored `folds_held` (a COUNT) and `wf_oos_pnl` (a TOTAL)
#       per candidate, so "did this config win in every fold or ride one lucky
#       fold?" was unanswerable after the run. This writes the PER-FOLD row that
#       was already computed (never a second pass over the folds).
#   oos_sample_k      — `points` (the searched cloud, ~250 rows) carries IN-SAMPLE
#       pnl/dd only, and out-of-sample truth existed for the ten hand-picked
#       winners alone. So "does a REGION of the space hold up out of sample?" was
#       unanswerable too. This scores a STRATIFIED sample of the cloud (deciles of
#       in-sample net, random draw inside each) on the same walk-forward folds and
#       the same lockbox slice the candidates use.
#
# HARD RULE for both: they are EVIDENCE, never SELECTION. The crown is decided in
# `_select_oos_champion` from the walk-forward folds and reads none of this; the
# oos_sample's lockbox leg runs strictly AFTER the champion is already fixed (the
# same footing as the #88b candidate carry-through and the 2K surrogate-pick lockbox
# that already exist below).
# ─────────────────────────────────────────────────────────────────────────────

# Firestore's per-doc cap is 1 MiB and this repo has been bitten by it more than once
# (docs: "Firestore doc cap + session divergence"). The fold-detail block gets a small
# slice of that budget; over it, every fold row drops to net+trades and `folds_trimmed`
# says so. Module-level so a test can shrink it.
_FOLD_DETAIL_BUDGET_BYTES = 80_000


def _anchored_fold_bounds(wf_anch):
    """(test_start, test_end) bar-index pairs for an ANCHORED walk-forward result —
    test_start == that fold's train_bars, since anchored mode's train window always
    starts at bar 0. Factored out of _select_oos_champion so the OOS-sample stage
    scores its configs on the EXACT same fold slices the crown pool was scored on."""
    out = []
    if wf_anch and wf_anch.get("ran"):
        for fr in (wf_anch.get("folds") or []):
            tb = int(fr.get("train_bars") or 0)
            te = int(fr.get("test_bars") or 0)
            if te > 0:
                out.append((tb, tb + te))
    return out


def _fold_dates(index, a, b):
    """('YYYY-MM-DD', 'YYYY-MM-DD') calendar bounds of bar slice [a, b) on `index`
    (the optimize-window bar timestamps), or (None, None) when there is no index.
    See analytics.bar_date_bounds — THE ONE DEFINITION, shared with auto.py's
    per-fold oos_from/oos_to and the walk-forward OOS block, so a bar-to-date mapping
    can never drift between the two call sites."""
    return _bar_date_bounds(index, a, b)


def _fold_detail_rows(rows, fold_bounds, arrays):
    """Per-fold OOS detail for ONE config, from the rows `score_candidates_on_folds`
    ALREADY returned for it — no fold is re-run here. Capped at the fold count, floats
    rounded, one compact row per fold:
        {"f": i, "from": d, "to": d, "trades": n, "net": pts, "pf": x, "dd": pts,
         "held": bool}"""
    index = (arrays or {}).get("index")
    out = []
    for i, r in enumerate((rows or [])[:len(fold_bounds)]):
        a, b = fold_bounds[i]
        row = {"f": i,
               "trades": int(r.get("oos_trades", 0) or 0),
               "net": round(float(r.get("oos_pnl", 0.0) or 0.0), 1),
               "pf": round(float(r.get("oos_pf", 0.0) or 0.0), 3),
               "dd": round(abs(float(r.get("oos_dd", 0.0) or 0.0)), 1),
               "held": bool(r.get("held"))}
        d0, d1 = _fold_dates(index, a, b)
        if d0:
            row["from"] = d0
            row["to"] = d1
        out.append(row)
    return out


def _apply_fold_budget(selection, budget=None):
    """Firestore guard for the fold-detail payload. Measures the serialized size of
    every `folds` block in the selection (candidates + robust + oos_sample); if it is
    over `budget` bytes, each fold row drops to net+trades only and
    `selection["folds_trimmed"]` is set True. Returns whether it trimmed."""
    if not isinstance(selection, dict):
        return False
    budget = _FOLD_DETAIL_BUDGET_BYTES if budget is None else int(budget)
    blocks = [c for grp in ("candidates", "robust", "oos_sample")
              for c in (selection.get(grp) or []) if isinstance(c, dict) and c.get("folds")]
    if not blocks:
        selection["folds_trimmed"] = False
        return False
    try:
        size = len(_json.dumps([c["folds"] for c in blocks], separators=(",", ":"), default=str))
    except Exception:
        size = budget + 1      # unmeasurable -> trim, never risk the doc cap
    if size <= budget:
        selection["folds_trimmed"] = False
        return False
    for c in blocks:
        c["folds"] = [{"f": r.get("f"), "net": r.get("net"), "trades": r.get("trades")}
                      for r in c["folds"]]
    selection["folds_trimmed"] = True
    return True


def _make_lockbox_runner(strategy, master, instrument, timeframe, session, source,
                         full_from, lb_from, date_to, cost_pts, warm_days):
    """One way to run ANY config on the lockbox slice, warm or cold (RESEARCH.md item 7).

    Cold (warm_days <= 0, and whenever the warm path cannot be set up) is the call this
    function replaced, unchanged: load the lockbox window on its own and back-test it.
    The strategy then opens the held-out stretch with every look-back empty, which is
    why a 250-day trend filter used to take almost no lockbox trades at all.

    Warm loads the WHOLE run window once, runs the config from `warm_days` sessions
    before the lockbox opens, and keeps only the trades that ENTER inside the lockbox.
    Nothing past the lockbox end is read either way, and the surviving trades' bar
    indices are rebased to the lockbox's own first bar, so every caller (the equity
    curve, the excursion charts loaded from `lb_from`) indexes them exactly as before.

    Returns `run(params) -> metrics dict | None`. The metrics always carry the trade
    list; a caller that passed return_trades=False before simply ignores it."""
    warm_days = int(warm_days or 0)
    if warm_days > 0:
        try:
            import pandas as _pd
            _arrs = load_master_arrays(master, date_from=full_from, date_to=date_to)
            _idx = _arrs.get("index")
            _n = len(_arrs["close"])
            _lb_i = int(_idx.searchsorted(_pd.Timestamp(lb_from, tz="US/Eastern"))) \
                if _idx is not None else 0
            if 0 < _lb_i < _n:
                _ev = make_slice_evaluator(strategy, _arrs, cost_pts, warm_days=warm_days)

                def _warm_run(params):
                    return _ev(_lb_i, _n, params, keep_trades=True, warm=True)
                _warm_run.roll_stamp = _ev.roll_stamp      # a slice's result carries no stamp of its own

                # item 51: the tape the lockbox trades are made on (bars, end stamps, closes), so
                #   validate.dd_pct can prove the gate-stage arrays it values them on are the same bars.
                #   An attribute only: the runner's results are untouched; any failure = no record.
                try:
                    if _SDD.enabled():
                        _warm_run.tape = _SDD.tape_of(_arrs, _lb_i)
                except Exception:
                    pass
                return _warm_run
        except Exception:
            pass      # any setup problem -> the cold path below, never a failed run

    def _cold_run(params):
        return run_backtest(strategy, instrument=instrument, timeframe=timeframe,
                            session=session, source=source, params=params,
                            cost_pts=cost_pts, date_from=lb_from, date_to=date_to,
                            return_trades=True)

    return _cold_run


def _stratified_oos_sample(strategy, arrays, points, pkeys, fold_bounds, exclude_sigs,
                           k, cost_pts=0.0, seed=42, n_bins=10, save_fold_detail=False,
                           warm_days=0):
    """`oos_sample_k` — score a STRATIFIED sample of the SEARCHED CLOUD out of sample.

    Why not the top k: the ten configs we already score out of sample are the ten the
    search liked best, so they answer "did our winners hold up?" and nothing about
    whether the NEIGHBOURHOOD they sit in holds up. Sampling across the whole in-sample
    score range instead — deciles of in-sample net, a random draw inside each, taken
    round-robin so a small k still spans the range — turns the saved landscape from
    in-sample-only into an in-sample/out-of-sample PAIR per region.

    `points`       -- A["points"], the searched cloud (param dict + pnl + dd per config,
                      in-sample only, already downsampled to <=1200 by run_auto).
    `pkeys`        -- the champion's param keys (defines a config's signature).
    `fold_bounds`  -- the SAME anchored walk-forward test slices the crown pool used.
    `exclude_sigs` -- signatures already scored out of sample as candidates/robust rows;
                      a sampled config is NEVER a duplicate of one of those.
    `seed`         -- the run's own seed, so the draw is reproducible.

    Returns a list of candidate-shaped dicts:
      {"params", "decile", "is_pnl", "is_dd",       # straight off `points` -- the SEARCH's
                                                     #   own recorded score (Stage A's 75%
                                                     #   in-sample split), NOT the whole
                                                     #   optimize window; same number the
                                                     #   2H/2I scatter plots that config at
       "metrics",                                    # optimize-window profile, one backtest,
                                                     #   same fields 2B shows per candidate
       "wf_oos_pnl", "folds_held", "n_folds",        # walk-forward, same folds as 2B
       ["folds"]}                                    # per-fold rows when save_fold_detail
    The caller attaches "lockbox" afterwards, once the champion is already crowned.

    Trial-cache note (docs/INCREMENTAL_BACKTEST_REUSE.md): the cache key includes the
    (a, b) slice bounds, so a fold-slice score here is a HIT only if that exact config
    was already run on that exact slice — which the search never does (it scores the
    75% split, the folds score their own bounds). Treat this stage as real compute, not
    a free cache read; the cost estimate in the flag's rollout notes assumes misses."""
    k = int(k or 0)
    if k <= 0 or not points or not pkeys or not fold_bounds:
        return []
    seen, pool = set(), []
    for p in points:
        if not isinstance(p, dict) or any(kk not in p for kk in pkeys):
            continue
        prm = {kk: p.get(kk) for kk in pkeys}
        sig = tuple(sorted((kk, prm[kk]) for kk in pkeys))
        if sig in seen or sig in (exclude_sigs or set()):
            continue
        seen.add(sig)
        pool.append({"params": prm, "is_pnl": float(p.get("pnl", 0) or 0),
                     "is_dd": abs(float(p.get("dd", 0) or 0))})
    if not pool:
        return []

    # rank-deciles of in-sample net: equal-count bins over the sorted cloud, so the
    # bottom and the top of the score range are both represented no matter how skewed
    # the PnL distribution is (value-width bins would put ~everything in one bucket).
    pool.sort(key=lambda r: r["is_pnl"])
    nb = max(1, min(int(n_bins), len(pool)))
    rng = _random.Random(int(seed or 0))
    bins = []
    for i in range(nb):
        lo = (i * len(pool)) // nb
        hi = ((i + 1) * len(pool)) // nb
        b = pool[lo:hi]
        rng.shuffle(b)                       # random draw WITHIN the decile
        for r in b:
            r["decile"] = i
        bins.append(b)

    picked, cursor = [], [0] * nb
    while len(picked) < k and any(cursor[i] < len(bins[i]) for i in range(nb)):
        for i in range(nb):                  # round-robin so a small k still spans deciles
            if len(picked) >= k:
                break
            if cursor[i] < len(bins[i]):
                picked.append(bins[i][cursor[i]])
                cursor[i] += 1
    if not picked:
        return []

    fold_scores = score_candidates_on_folds(strategy, arrays, [s["params"] for s in picked],
                                            fold_bounds, cost_pts=cost_pts,
                                            warm_days=warm_days)
    ev = make_slice_evaluator(strategy, arrays, cost_pts)
    n_bars = len(arrays["close"])
    out = []
    for s, rows in zip(picked, fold_scores):
        m = ev(0, n_bars, s["params"])       # optimize-window profile, same fields 2B shows
        row = {"params": dict(s["params"]), "decile": int(s.get("decile", 0)),
               "is_pnl": round(float(s["is_pnl"]), 1), "is_dd": round(float(s["is_dd"]), 1),
               "metrics": ({kk: m.get(kk) for kk in
                            ("total_pnl", "num_trades", "profit_factor", "win_rate",
                             "max_drawdown", "avg_pnl") if m.get(kk) is not None}
                           if m else None),
               "wf_oos_pnl": round(sum(r["oos_pnl"] for r in rows), 1),
               "folds_held": sum(1 for r in rows if r["held"]),
               "n_folds": len(rows)}
        if save_fold_detail:
            row["folds"] = _fold_detail_rows(rows, fold_bounds, arrays)
        out.append(row)
    return out


def _select_oos_champion(strategy, arrays, champ, bestA, A, wf_anch, cost_pts=0.0, k=5,
                         save_fold_detail=False, warm_days=0):
    """#88 OOS-checked champion selection (owner-approved 2026-07-20). Motivating
    evidence: run #167 crowned the sharpest realism-gated IN-SAMPLE config (IS
    $257,873) which then collapsed on the lockbox ($35,083, PBO gate fired, verdict
    WEAK) -- while run #165's WEAKER-IS champion had DOUBLE the lockbox PnL. A
    stronger search (steering / auto-expand) sharpens the IS optimum and widens the
    IS -> OOS gap; picking purely on IS PnL rewards exactly that overfit.

    Builds a candidate set of up to `k` distinct configs -- the realism-gated top of
    `A["top"]` (deduped by full param signature) plus `A["plateau_pick"]["params"]`
    when it's a distinct config (a reserved slot, backfilled from the ranked list if
    the plateau pick turns out to duplicate one already included) -- then scores each
    candidate's FIXED params on the SAME anchored walk-forward fold test slices
    `wf_anch` already ran (`score_candidates_on_folds`/`make_slice_evaluator` -- no
    re-optimization per fold, no duplicated kwarg-detection logic). The candidate with
    the highest summed fold-OOS PnL is crowned (ties: more folds held OOS-PF>1, then
    higher IS PnL) -- it becomes the new champion for everything downstream in
    validate.py (lockbox, transfer, KPIs, verdict); the lockbox itself is untouched
    here and still gets exactly ONE look, at whichever config this function returns.

    `arrays` MUST be the OPTIMIZE-WINDOW arrays (opt_from..opt_to, the same window
    Stage A/B already searched) -- fold bar-indices line up against it, and each
    candidate's equity curve is built ONLY over this window (never the lockbox slice).
    `wf_anch` is a walk-forward run_auto() result (method="walkforward", wf_mode=
    "anchored") -- its fold rows carry train_bars/test_bars, from which the anchored
    test-slice bounds are derived (test_start == train_bars, since anchored mode's
    train window always starts at bar 0).

    Returns (champ, bestA, selection) -- `champ`/`bestA` are the ORIGINAL inputs,
    UNCHANGED, whenever there is nothing to select from (no realism-gated candidates,
    or no anchored walk-forward folds available) or when the IS-max candidate itself
    wins the race; `selection` is always a dict:
      {"mode": "wf_oos_topk", "k": int, "is_max_crowned": bool,
       "candidates": [{"params", "is_pnl", "wf_oos_pnl", "folds_held", "crowned",
                       "equity": {"cum": [...], "final": pts}}, ...],
       "error": str}   (# "error" present only on the empty/no-fold no-op path)
    This function does not itself guard against a genuine backtest/strategy failure
    escaping make_slice_evaluator/run_backtest (those already swallow their own
    exceptions) -- an unexpected exception here is a real bug and is left to
    propagate; run_validate's own call site wraps this in a try/except and falls back
    to the untouched IS-max champion with `selection["error"]` set, per #88's hard
    rule that a selection-stage failure must never break Auto-Validate."""
    pkeys = list(champ.keys())

    def _sig(p):
        return tuple(sorted((kk, p.get(kk)) for kk in pkeys))

    top_rows = A.get("top") or []
    nb_bars = int(A.get("bars") or 0) or 10 ** 9
    gated_rows = [r for r in top_rows if _sel_is_real(r, nb_bars)] or list(top_rows)

    ppick = A.get("plateau_pick") or {}
    pp_params = ({kk: ppick["params"].get(kk) for kk in pkeys} if ppick.get("params") else None)
    pp_metrics = ({kk: ppick["metrics"].get(kk) for kk in _SEL_METRIC_KEYS if kk in ppick["metrics"]}
                  if ppick.get("metrics") else {})

    # ── candidate set (owner 2026-07-21, robustness-vs-OOS view): CROWN among the
    #    small pool (top-k IS gated + plateau) as before — a small pool keeps the WF-fold
    #    arbitration from itself overfitting — but SAVE a broader display set of up to
    #    `disp_k` (default 10) top IS-gated configs so 2A's companion chart can show how
    #    tightly the whole good-config neighbourhood holds through walk-forward (robustness).
    #    Only the crown-pool entries are `crownable`; the extras are display-only context. ──
    disp_k = max(int(k), 10)
    cands = []
    sigs = set()
    crown_sigs = set()
    budget = (int(k) - 1) if pp_params else int(k)

    def _add(row_params, row_metrics, is_pnl):
        sig = _sig(row_params)
        if sig in sigs:
            return False
        sigs.add(sig)
        cands.append({"params": row_params, "is_pnl": float(is_pnl or 0), "metrics": row_metrics})
        return True

    # crown pool first (these are the ONLY configs eligible to be crowned)
    for row in gated_rows:
        if len(cands) >= budget:
            break
        p = {kk: row.get(kk) for kk in pkeys}
        if _add(p, {kk: row.get(kk) for kk in _SEL_METRIC_KEYS if kk in row}, row.get("total_pnl", 0)):
            crown_sigs.add(_sig(p))
    if pp_params and len(crown_sigs) < int(k):
        if _add(pp_params, pp_metrics, pp_metrics.get("total_pnl", 0)):
            crown_sigs.add(_sig(pp_params))
    if len(crown_sigs) < int(k):   # plateau pick was a dup (or absent) -- backfill the crown pool
        for row in gated_rows:
            if len(crown_sigs) >= int(k):
                break
            p = {kk: row.get(kk) for kk in pkeys}
            if _add(p, {kk: row.get(kk) for kk in _SEL_METRIC_KEYS if kk in row}, row.get("total_pnl", 0)):
                crown_sigs.add(_sig(p))
    # then widen to disp_k with display-only robustness context (NOT crownable)
    for row in gated_rows:
        if len(cands) >= disp_k:
            break
        _add({kk: row.get(kk) for kk in pkeys},
             {kk: row.get(kk) for kk in _SEL_METRIC_KEYS if kk in row},
             row.get("total_pnl", 0))

    fold_bounds = _anchored_fold_bounds(wf_anch)

    if not cands or not fold_bounds:
        return champ, bestA, {
            "mode": "wf_oos_topk", "k": int(k), "candidates": [], "is_max_crowned": True,
            "error": ("no realism-gated candidates" if not cands
                      else "no anchored walk-forward folds available"),
        }

    fold_scores = score_candidates_on_folds(strategy, arrays, [c["params"] for c in cands],
                                            fold_bounds, cost_pts=cost_pts,
                                            warm_days=warm_days)
    for c, rows in zip(cands, fold_scores):
        c["wf_oos_pnl"] = sum(r["oos_pnl"] for r in rows)
        c["folds_held"] = sum(1 for r in rows if r["held"])
        c["crownable"] = (_sig(c["params"]) in crown_sigs)
        # `save_fold_detail`: keep the per-fold rows this loop is already summing, so
        # "won every fold" vs "carried by one lucky fold" stays answerable after the run.
        # No fold is re-run — `rows` is the walk-forward scoring that just happened.
        if save_fold_detail:
            c["_fold_rows"] = rows

    n_bars = len(arrays["close"])
    ev = make_slice_evaluator(strategy, arrays, cost_pts)
    # v66.7 (owner reconciliation): the bar where walk-forward testing begins. Everything
    #   before it is the stretch no fold ever tested out-of-sample; everything after it is
    #   the walk-forward years. Same cut the 2C gate matrix uses, so the two agree.
    _wfB0 = min((b[0] for b in fold_bounds), default=None)

    def _slice_pnl(trs, lo, hi):
        """Full GATE-shaped stats (total_pnl/num_trades/win_rate/profit_factor/max_drawdown/
        avg_pnl/wins/losses) for trades whose ENTRY bar falls in [lo, hi). Entry-bar sliced to
        match the gate exactly. v72 (owner ask: RAW should carry the same per-slice PF/WIN%/
        avg_pnl the GATE/TILT/HYBRID tabs already save) widened this from a total_pnl/num_trades/
        max_drawdown-only block to the full `_gate_stats` shape — same function GATE's
        is_rng/wf_rng/lockbox blocks use, so the web layer's `_blk()` reads either tab's
        candidates identically. None (not an empty dict) when the slice has no trades, so the
        client's presence-check (`is_rng != null`) still means "measured", not "measured zero"."""
        sel = [float(t[2]) for t in trs if (lo is None or int(t[0]) >= lo) and (hi is None or int(t[0]) < hi)]
        if not sel:
            return None
        s = _gate_stats(sel)
        s["total_pnl"] = round(s["total_pnl"], 4)
        s["max_drawdown"] = round(s["max_drawdown"], 4)
        # v73.7x: the block says WHEN it was measured and for how long, so the web can
        #   annualise MAR and R / YR on exactly this stretch instead of guessing the
        #   IS / WF split from trade counts - and carries the same per-trade SHARPE /
        #   SORTINO the GATE / TILT / HYBRID blocks carry, off the ONE definition in
        #   analytics.py, so the RAW tab stops reading them off a 160-point curve.
        try:
            _ix = arrays.get("index")
            if _ix is not None and len(_ix):
                _a = _ix[0 if lo is None else max(0, min(int(lo), len(_ix) - 1))]
                _b = _ix[len(_ix) - 1 if hi is None else max(0, min(int(hi), len(_ix) - 1))]
                _yrs = (_pd.Timestamp(_b) - _pd.Timestamp(_a)).total_seconds() / (365.25 * 86400.0)
                if _yrs > 0:
                    s["from"] = str(_pd.Timestamp(_a).date()); s["to"] = str(_pd.Timestamp(_b).date())
                    s["years"] = round(float(_yrs), 4)
                    _sh, _so = _sharpe_shared(sel_as_trades(sel), _yrs), _sortino_shared(sel_as_trades(sel), _yrs)
                    if _sh is not None: s["sharpe"] = round(float(_sh), 3)
                    if _so is not None: s["sortino"] = round(float(_so), 3)
        except Exception:
            pass
        return s

    for c in cands:
        m = ev(0, n_bars, c["params"], keep_trades=True)
        _tr = (m.get("trades") or []) if m else []
        pnls = [float(t[2]) for t in _tr]
        # contiguous calendar split of THIS config's own trades
        if _wfB0 is not None and _tr:
            c["cal"] = {"is": _slice_pnl(_tr, None, _wfB0),
                        "wf": _slice_pnl(_tr, _wfB0, None),
                        "pre": _slice_pnl(_tr, None, None)}
            # v72: GATE-named aliases (is_rng/wf_rng) — same blocks as cal.is/cal.wf, just under
            #   the field names the web's shared _blk()/_P() machinery already expects from the
            #   GATE/TILT/HYBRID tabs. Kept alongside `cal` rather than replacing it (cal.pre is
            #   still read by the ML-gate ground-truth reconciliation at index.html ~13687).
            c["is_rng"] = c["cal"]["is"]
            c["wf_rng"] = c["cal"]["wf"]
            # MANAGER #188 / TRADING-LOG #140 (owner GO 11-08): RAW gets wf_lb + full like the ML
            #   families. The lockbox loop below joins these optimize-window trades to each config's
            #   lockbox trades. TRANSIENT: popped before the doc is saved.
            try:
                _ix = arrays.get("index")
                import pandas as _pdx
                _xf = (lambda i: str(_pdx.Timestamp(_ix[max(0, min(int(i), len(_ix) - 1))]).date())
                       ) if (_ix is not None and len(_ix)) else (lambda i: None)
                c["_xr"] = {"wf": [float(t[2]) for t in _tr if int(t[0]) >= _wfB0],
                            "wf_from": _xf(_wfB0), "pre": list(pnls), "pre_from": _xf(0)}
            except Exception as _xe:
                c["_xr"] = None
        # exit timestamps ride along so the web can draw the candidate curves on the
        # SAME calendar axis as 1A (t[1] = exit time — the point the 1A line steps at).
        c["equity"] = equity_curve_from_pnls(pnls, cap=160, times=[t[1] for t in _tr])
        # v64.98 (owner: "2B does not have win % or PF like 2C -- trying to make these
        #   match"): the per-candidate optimize-window backtest above already produced
        #   these; they were simply never carried into the saved doc, which is why the
        #   2B matrix had to omit the PF / WIN % rows rather than show them. MEASURED
        #   over the whole optimize window (the same window MAX DD and SHARPE use there).
        c["opt_metrics"] = ({kk: m.get(kk) for kk in
                             ("total_pnl", "num_trades", "profit_factor", "win_rate",
                              "max_drawdown", "avg_pnl") if m.get(kk) is not None}
                            if m else None)

    orig_sig = _sig(champ)
    # crown ONLY among the crown-pool (the display-only robustness extras never win)
    crown_pool = [c for c in cands if c.get("crownable")] or cands
    winner = max(crown_pool, key=lambda c: (c.get("wf_oos_pnl", 0.0), c.get("folds_held", 0),
                                            c.get("is_pnl", 0.0)))
    is_max_crowned = (_sig(winner["params"]) == orig_sig)
    for c in cands:
        c["crowned"] = (c is winner)

    def _out(c):
        _o = {"params": dict(c["params"]), "is_pnl": round(float(c["is_pnl"]), 1),
                "wf_oos_pnl": round(float(c.get("wf_oos_pnl", 0.0)), 1),
                "folds_held": int(c.get("folds_held", 0)),
                "crowned": bool(c.get("crowned", False)),
                "equity": c.get("equity"),
                # v64.98: measured optimize-window profile (PF / win % / trades / drawdown)
                #   so the 2B matrix can show the same rows 2C does instead of omitting them.
                "metrics": (c.get("opt_metrics") or (c.get("metrics") or None)),
                # v66.7: contiguous IS / WF calendar slices that ADD UP to the window total,
                #   cut at the same bar 2C cuts at, so the two matrices reconcile.
                "cal": c.get("cal"),
                # v72: same field names + shape as the GATE tab's per-candidate is_rng/wf_rng
                #   (full PF/WIN%/avg_pnl blocks, not just total_pnl) — RAW's SAMPLE-toggle-aware
                #   reward/risk rows read these. `lockbox` is attached below, after the #88b
                #   forward-lockbox backtest runs (this function only has the optimize-window
                #   trades). Both are None on configs where no walk-forward fold bound existed
                #   (mirrors cal's own None case) so the client falls back cleanly.
                "is_rng": c.get("is_rng"), "wf_rng": c.get("wf_rng"),
                "_xr": c.get("_xr")}       # transient, popped in run_validate before save
        # opt-in per-fold OOS breakdown (see `save_fold_detail` above) — absent
        # entirely when the flag is off, so the saved shape is unchanged.
        if save_fold_detail and c.get("_fold_rows") is not None:
            _o["folds"] = _fold_detail_rows(c["_fold_rows"], fold_bounds, arrays)
        return _o

    # `candidates` = the CROWN POOL (the configs eligible to win — unchanged shape), and
    # `robust` = the extra top-IS configs shown only as walk-forward context (owner's
    # robustness spread). Splitting keeps the crown-pool contract (candidates == top-k)
    # while giving the companion chart up to `display_k` curves to draw.
    selection = {
        "mode": "wf_oos_topk", "k": int(k), "display_k": disp_k,
        "candidates": [_out(c) for c in cands if c.get("crownable")],
        "robust": [_out(c) for c in cands if not c.get("crownable")],
        "is_max_crowned": is_max_crowned,
    }
    return dict(winner["params"]), dict(winner.get("metrics") or {}), selection


_METHOD_ROUNDS = 3     # how often a validate may start over because its winner asks for another price method


def _price_methods(strategy, params, kw, optimize_to):
    """What the roll guard answers for these settings on the validate's search window and on its whole window: the same
    question, by the same function (rolls.plan_for), that a plain play of the run asks. None = nothing to compare (no
    contract switches here); "refused" = the guard refuses the file with these settings, so no plain play exists either."""
    from . import rolls as _R
    from .strategies import load_strategy
    mod = load_strategy(strategy) if isinstance(strategy, str) else strategy
    master = find_master(kw.get("instrument"), kw.get("timeframe", "5m"), kw.get("session", "rth"), kw.get("source"))
    if master is None:
        return None
    out = []
    for to in (optimize_to, kw.get("date_to")):
        arrays = load_master_arrays(master, date_from=kw.get("date_from"), date_to=to)
        if arrays.get("meta") is None:
            arrays = dict(arrays, meta=master)
        try:
            with _R.one_method(params):
                plan = _R.plan_for(mod, arrays, getattr(mod, "__file__", None) or str(strategy), params)
        except _R.RollGuardError:
            return "refused"
        if plan.get("root") is None:
            return None
        out.append(plan.get("method"))
    return out


def _one_method_per_run(fn):
    """One Auto-Validate, one answer from the roll guard's method test (rolls.one_method) - and, where that takes a contract
    jump out, the answer a plain play of its winner gets. The winner is not known before the search, so the run asks with
    empty settings first. When the winner's own settings then get another, jump-free answer (#269: its test read raw prices,
    its trade list did not), the whole validate is done again with that answer, and `method_params` names the settings that
    were asked. The second search may pick another winner, so that one is asked too. A winner that asks for RAW prices never
    starts a second round: that would put the jump back into the signals (board 414).
    The second round also plays every setting the first one tried, on the new prices, and its luck line counts the
    different settings of both: without that #269's second search never met the first winner, whose held-back year loses,
    and called its own draw a PASS. `also_tried` / `counted` in price_method say how many.
    Whatever does not come out even is saved in validate.price_method.note, never passed over:
      "winner reads raw" / "winner refused" / "not settled" / "second round refused" (then the last finished result stands) /
      "two windows, two methods" (the search window reads other prices than the whole one, for the winner too)."""
    @_functools.wraps(fn)
    def run(*args, **kw):
        from . import rolls as _R
        with _R.one_method():
            out = fn(*args, **kw)
        if not isinstance(out, dict):
            return out
        tried = {tuple(sorted(p.items())): p for p in out.pop("_tried", None) or ()}
        also = 0
        asked, note, rounds, evolved, err, first = {}, None, 1, out.get("evolved_file"), None, None
        strategy = evolved or (args[0] if args else kw.get("strategy"))
        while True:
            own = out.get("best_params")
            to = (((out.get("validate") or {}).get("windows") or {}).get("optimize") or [None, None])[1]
            if not own or not strategy or not to:
                break
            want = _price_methods(strategy, own, kw, to)
            have = _price_methods(strategy, asked, kw, to) if want not in (None, "refused") else None
            first = first or have                                    # what the first round read
            if want == "refused":
                note = "winner refused"
                break
            if want is None or have in (None, "refused"):
                break
            if want == have:
                note = "two windows, two methods" if len(set(have)) > 1 else None
                break
            if "raw" in want:
                note = "winner reads raw"
                break
            if rounds == _METHOD_ROUNDS:
                note = "not settled"
                break
            print("[validate] the winner's own settings ask for %s, the run read %s: validated again with the winner's method"
                  % (want, have))
            # the winner may be the plateau pick from auto-expand's widened range, which the search itself never recorded
            tried.setdefault(tuple(sorted(own.items())), dict(own))
            redo = dict(kw, also_try=list(tried.values()))
            if evolved:
                redo["discover"] = "auto"                            # the rewrite is done: judge the same file again
            try:
                with _R.one_method(own):
                    new = fn(strategy, *args[1:], **redo) if args else fn(**dict(redo, strategy=strategy))
            except _R.RollGuardError as e:                           # hours of finished work: keep it, and say what is wrong
                note, err = "second round refused", str(e)[:300]
                break
            if evolved:
                new["evolved_file"] = evolved
                new["validate"].update({k: out["validate"].get(k) for k in ("discover", "evolved_file", "discover_err")})
            also = len(tried)
            now = {tuple(sorted(p.items())): p for p in new.pop("_tried", None) or ()}
            if new.get("n_evaluated"):       # the family's luck line reads this one: too few trades now was still a try
                new["n_evaluated"] += len(tried.keys() - now.keys())
            tried.update(now)
            out, asked, rounds = new, dict(own), rounds + 1
            out["method_params"] = asked
        if rounds > 1 or note:
            out.setdefault("validate", {})["price_method"] = dict(rounds=rounds, note=note, asked=asked, want=want, have=have, first=first,
                                                                  **({"error": err} if err else {}),
                                                                  **({"also_tried": also, "counted": len(tried)} if rounds > 1 else {}))
            print("[validate] price method: %d round(s)%s" % (rounds, ", " + note.upper() if note else ""))
        return out
    return run


@_one_method_per_run
def run_validate(strategy, *, instrument=None, timeframe="5m", session="rth", source=None,
                 cost_pts=0.0, min_trades=30, n_trials=200, wf_folds=0, seed=42,
                 lockbox_months=12, date_from=None, date_to=None, progress_cb=None,
                 thresholds=None, transfer_to=None, equity_points=400,
                 discover="auto", provider="ollama", api_key=None, ai_rounds=4, save_dir=None,
                 # #88 OOS-checked champion selection is ON BY DEFAULT (owner 2026-07-23, option A).
                 # It used to default to 0/OFF "for library neutrality", so only api/runner.py's
                 # jtype=="validate" branch (which passes 5) produced a `selection` block. Every
                 # OTHER call site -- the ensemble / deploy-book path, _augur_screen.py, one-off
                 # scripts -- silently ran Stage A.5 OFF, saved `selection: null`, and therefore lost
                 # the whole crown pool downstream: run #175's report has no 👑 crown marker on 2B
                 # and its 2A degrades from CONFIG FUNNEL to a plain top-configs overlay (no doors,
                 # no crowned/IS-max traces, no lockbox endpoint pills, no gate overlay). Defaulting
                 # ON makes the crown REAL on every path instead of faking one in the UI.
                 # NOTE this also re-crowns the champion by walk-forward OOS on those paths (the
                 # #88 rule itself) -- that is the intended behaviour, not just a reporting change.
                 select_oos_topk=5, workers=None,
                 # diagnostic 'pills' (adversarial / acf / tailfit / seasonality / vif /
                 # conformal / causal / synthetic / feature_select / edge_sig / lead_lag) —
                 # informational only, never gates the verdict. Default ON (this block ran
                 # unconditionally before v73.63x); compute_feature_select is a SEPARATE
                 # switch for just the one pill measured as the dominant cost (see the block
                 # below). api/runner.py threads both from the job doc's `pills` /
                 # `pills_feature_select` fields for jtype=='validate'.
                 compute_pills=True, compute_feature_select=True,
                 # ── two opt-in blind-spot closers, both OFF by default. With both off
                 #    NOTHING below behaves differently and the saved dict is identical
                 #    to what it was before they existed (tests/test_fold_detail.py pins
                 #    that). See the block comment above `_anchored_fold_bounds`.
                 save_fold_detail=False, oos_sample_k=0,
                 # ── AUTO-EXPAND, threaded through so a FENCED file can actually stay fenced.
                 #    run_auto widens a parameter's range whenever the sampled curve's optimum
                 #    sits at an edge, and keeps widening across rounds. That is the right
                 #    default for open discovery and the WRONG one for a neighbourhood file
                 #    whose whole purpose is "search HERE and nowhere else": on run #381 it
                 #    widened thirteen parameters, never converged, and crowned a cell with a
                 #    NEGATIVE volume filter and a NEGATIVE efficiency floor - values the
                 #    strategy cannot mean - then failed that cell in the lockbox. Nothing
                 #    upstream could ask it to stop, because no caller could pass the flag.
                 #    Default stays True, so every existing call is byte-identical.
                 auto_expand=True,
                 # ── WARM STARTS (RESEARCH.md item 7, owner go-ahead 2026-09-20).
                 #    Every stretch this function SCORES out of sample - each walk-forward
                 #    fold's test leg, Stage A's 25% split, the lockbox, and every candidate
                 #    carried into the lockbox - is run from `warm_days` trading sessions
                 #    BEFORE it opens, and only the trades that ENTER inside the stretch are
                 #    kept. Nothing after a stretch's own end is ever read, so this adds no
                 #    look-ahead; what it removes is the blind opening stretch a long
                 #    look-back used to spend unable to trade (a 250-day trend filter lost
                 #    86% of its fold trades: tools/wf_coldstart_audit.py). Pass 0 to get
                 #    the old cold behaviour back, bit for bit, for a reproduction run.
                 warm_days=WARM_DAYS,
                 # ── where a walk-forward test slice starts: "session" = at a trading day's first bar,
                 #    "bar" = by bar count, as every run before 12-27 (auto.wf_fold_specs). Saved in
                 #    windows.wf_cut; api/runner.py asks for "session" on a new job.
                 wf_cut="bar",
                 # ── OWNER ITEM 51 (augur_engine/stretch_dd.py): the job's $-per-point multiplier
                 #    for validate.dd_pct. None = the house table's for a futures root; an unsized
                 #    instrument (QQQ, stocks, yahoo_adj, usd-unit files) stores no DD either way.
                 #    Changes no other value. AUGUR_STRETCH_DD=0 turns the whole block off.
                 dd_mult=None,
                 # settings the earlier round(s) of this same validate tried (_one_method_per_run). Never set by a caller.
                 also_try=None):
    # Walk-forward folds in parallel processes (augur_engine.wf_pool). The runner sets
    # EDGELOG_VALIDATE_WORKERS in its launcher; a caller may pass workers= explicitly.
    # Only Stage B uses it - Stage A is an adaptive search and stays in-line.
    import os as _os
    # W46 stage markers + result['timings'] / ['code_stamps']. Every boundary also re-raises
    #   an EngineOutOfMemory raised since this call began, even one a broad handler inside
    #   the stage swallowed: an out-of-memory backtest stops the job, it never becomes a
    #   0-trade lockbox FAIL or an in-sample-max crown.
    _oom0 = _oom_mark()
    _clk = _StageClock(check=lambda: _raise_if_oom_since(_oom0))
    try:
        _wf_workers = int(workers) if workers else int(_os.environ.get("EDGELOG_VALIDATE_WORKERS", "1") or 1)
    except Exception:
        _wf_workers = 1
    _wf_workers = max(1, _wf_workers)
    if _wf_workers > 1:
        print(f"[validate] walk-forward folds in {_wf_workers} processes")
    th = {"trades_per_param": 30, "wfe": 0.5, "fold_frac": 0.66, "dsr": 0.8}
    th.update(thresholds or {})
    _warm_days = max(0, int(warm_days or 0))
    if _warm_days:
        print(f"[validate] scored stretches warm up over {_warm_days} prior sessions")

    # ── resolve the data window + lockbox cutoff ──────────────────────────────
    master = find_master(instrument, timeframe, session, source)
    if master is None:
        raise ValueError(f"no master for {instrument} {timeframe} {session} {source}")
    full_lo = _parse(date_from) or _parse(master.get("date_from"))
    full_hi = _parse(date_to) or _parse(master.get("date_to"))
    if not full_hi:
        raise ValueError("could not determine data end date for the lockbox")
    lb_start = full_hi - _dt.timedelta(days=int(lockbox_months * 30.44))
    if full_lo and lb_start <= full_lo:
        raise ValueError("not enough history before the lockbox window — widen the data "
                         "range or shrink the lockbox months")
    opt_to = (lb_start - _dt.timedelta(days=1)).isoformat()   # optimization stops before lockbox
    lb_from = lb_start.isoformat()
    opt_from = full_lo.isoformat() if full_lo else None

    def _stage(lo, hi, part=None, parts=1):
        # the fraction goes on as it is (board 499: whole percents hid a stage that was moving);
        # `part` of `parts` = this call's share of its stage's trial count, None = no trials to count
        def cb(done, total):
            if total and part is not None:
                CURRENT_STAGE.update({"done": int(part * total + min(done, total)), "of": int(parts * total)})
            if progress_cb and total:
                progress_cb(lo + (hi - lo) * done / total, 100)
        return cb

    # ── Stage 0 (optional) — AI-evolve the strategy CODE on the pre-lockbox window,
    #    then validate the evolved strategy. The lockbox is never seen by the rewrite. ──
    evolved_file = None
    discover_err = None
    if str(discover) == "evolve":
        _clk.begin("stage_0_evolve")
        try:
            from .ai import ai_evolve
            ev = ai_evolve(strategy, instrument=instrument, timeframe=timeframe,
                           session=session, source=source, n_rounds=ai_rounds,
                           provider=provider, api_key=api_key, cost_pts=cost_pts,
                           min_trades=min_trades, date_from=opt_from, date_to=opt_to,
                           save_dir=save_dir, progress_cb=_stage(0, 30)) or {}
            evolved_file = ev.get("evolved_file")
            if evolved_file:
                strategy = evolved_file   # judge the evolved strategy from here on
        except Exception as e:
            discover_err = f"{type(e).__name__}: {e}"   # fall back to the original strategy
        _clk.end("stage_0_evolve")
    aS, aE, bS, bE = (30, 55, 55, 90) if evolved_file else (0, 40, 40, 90)

    # ── Stage A — in-sample Auto-Optimize (single 75/25 split) ────────────────
    #    The search's last progress tick (done == total) is the search/tail boundary:
    #    after it come the out-of-sample re-test, auto-expand, surrogate, neighbourhood,
    #    equity-top and DSR, none of which ticks. The wrapper only observes; it forwards
    #    every tick unchanged.
    _a_prog = _stage(aS, aE, 0)
    _a_search_done = [False]

    def _a_cb(done, total):
        if total and done >= total and not _a_search_done[0]:
            _a_search_done[0] = True
            _clk.split("stage_a", "stage_a_search")
        _a_prog(done, total)

    _clk.begin("stage_a")
    A = run_auto(strategy, instrument=instrument, timeframe=timeframe, session=session,
                 source=source, method="single", oos=True, n_trials=n_trials,
                 cost_pts=cost_pts, min_trades=min_trades, top_n=24, seed=seed,
                 compute_dsr=True, compute_neighbors=True, compute_regime=True,
                 compute_context=True, mc_sims=500,
                 compute_surrogate=True,   # #31 P1: multi-surrogate bake-off on the sampled configs
                 # #36 P2: GP-steered sampling ON for Auto-Validate — the pre-registered
                 # 2-family acceptance bar was met 2026-07-19: TTIBS A/B steered found a
                 # +8.6% better IS optimum at equal budget, ORB 3.1 A/B +66% (both 150
                 # trials, seed 42, lockbox held out, 0 GP fallbacks). run_auto's own
                 # default stays False (library neutrality); this call site is the opt-in.
                 auto_steer=True,
                 auto_expand=auto_expand,   # see the note on the signature above
                 warm_days=_warm_days, keep_tried=True, **({"also_try": also_try} if also_try else {}),
                 date_from=opt_from, date_to=opt_to, progress_cb=_a_cb) or {}
    _clk.end("stage_a", tail=("stage_a_tail" if _a_search_done[0] else None))
    # #88 (2026-07-20): `select_oos_topk` USED to follow the same "library default off,
    # production opts in at its one call site" pattern as auto_steer above. It no longer
    # does — the signature default is now 5/ON (owner 2026-07-23, option A), because every
    # call site that forgot to pass it (ensemble / deploy-book, _augur_screen.py) silently
    # saved `selection: null` and lost the crown pool in the report. The tests still pin the
    # behaviour explicitly (tests/test_selection.py passes k=0/1/3). Rationale unchanged:
    # run #167's IS-max champion (IS $257,873) collapsed
    # to a $35,083 lockbox (PBO gate fired, WEAK) while run #165's weaker-IS champion
    # had DOUBLE the lockbox PnL — see _select_oos_champion below (Stage A.5) for the
    # actual selection logic, which runs after Stage B once wf_anch's fold rows exist.
    champ = A.get("best_params") or {}
    bestA = A.get("best") or {}
    nparam = len(champ)
    is_trades = int(bestA.get("num_trades", 0) or 0)
    tpp = (is_trades / nparam) if nparam else 0.0
    dsr = A.get("dsr") or {}
    nb = A.get("neighborhood") or {}          # plateau check (param robustness)
    mc = A.get("mc") or {}                     # Monte-Carlo drawdown (sizing)
    eq_opt = list((A.get("equity") or {}).get("cum") or [])   # champion equity, optimize window (pts)
    # item 51: the walk-forward folds also carry each OOS trade's side / entry price / unrounded net
    #   (transient, popped with the other _oos_* arrays below) so the chain can be valued daily
    _dd_on = _SDD.enabled()
    _dd_wf_kw = {"keep_oos_detail": True} if _dd_on else {}

    # ── Stage B — walk-forward in BOTH windowing schemes ──────────────────────
    #    ROLLING = fixed-length in-sample window (re-optimizes on a constant recent slice);
    #    ANCHORED = expanding window (re-optimizes on ALL history up to each fold). We run
    #    both, report each, and drive the gate off the STRONGER scheme (higher fold
    #    consistency, then WFE) — the one you'd actually deploy. Ties -> rolling.
    def _run_wf(mode, c0, c1, part):
        Bm = run_auto(strategy, instrument=instrument, timeframe=timeframe, session=session,
                      source=source, method="walkforward", wf_mode=mode, oos=True,
                      wf_folds=wf_folds, n_trials=n_trials, cost_pts=cost_pts,
                      min_trades=min_trades, top_n=20, seed=seed,
                      date_from=opt_from, date_to=opt_to, progress_cb=_stage(c0, c1, part, 2),
                      warm_days=_warm_days, wf_cut=wf_cut,
                      workers=_wf_workers, **_dd_wf_kw) or {}
        ran = bool(Bm.get("wf"))
        fl = Bm.get("top") or []
        so = st = si = strn = hd = 0.0
        for r in fl:
            so += float(r.get("oos_pnl", 0) or 0); st += float(r.get("test_bars", 0) or 0)
            si += float(r.get("total_pnl", 0) or 0); strn += float(r.get("train_bars", 0) or 0)
            if float(r.get("oos_pf", 0) or 0) > 1:
                hd += 1
        nf = len(fl) if ran else 0
        return {"mode": mode, "ran": ran, "folds": fl, "n_folds": nf, "held": int(hd),
                "oos_net": so, "cut": Bm.get("wf_cut"),
                "wfe": (((so / st) / (si / strn)) if (ran and st and strn and si) else 0.0),
                "fold_frac": ((hd / nf) if nf else 0.0)}

    _bmid = (bS + bE) // 2
    _clk.begin("stage_b")
    wf_roll = _run_wf("rolling", bS, _bmid, 0)
    _clk.split("stage_b", "stage_b_rolling")
    wf_anch = _run_wf("anchored", _bmid, bE, 1)
    _clk.end("stage_b", tail="stage_b_anchored")
    # primary = the stronger scheme (fold consistency, then WFE); ties -> rolling
    _prim = (wf_anch if (wf_anch["ran"] and
                         (wf_anch["fold_frac"], wf_anch["wfe"]) > (wf_roll["fold_frac"], wf_roll["wfe"]))
             else wf_roll)
    # the NON-selected scheme's folds ride along (compact rows) so the web 1C chart can
    # flip between the two windowing schemes for comparison.
    _altw = wf_roll if _prim is wf_anch else wf_anch
    _alt_folds = [{k: r.get(k) for k in ("fold", "total_pnl", "oos_pnl", "oos_pf",
                                         "train_bars", "test_bars") if k in r}
                  for r in (_altw.get("folds") or [])] if _altw.get("ran") else []
    wf_ran = _prim["ran"]; folds = _prim["folds"]; n_folds = _prim["n_folds"]
    held = _prim["held"]; wfe = _prim["wfe"]; fold_frac = _prim["fold_frac"]; sOos = _prim["oos_net"]
    _wf_compact = lambda w: {"mode": w["mode"], "ran": w["ran"], "wfe": round(w["wfe"], 3),
                             "held": w["held"], "n_folds": w["n_folds"],
                             "fold_frac": round(w["fold_frac"], 3), "oos_net": w["oos_net"]}

    # ── Stage A.5 — OOS-checked champion selection (#88, opt-in via select_oos_topk)
    #    Motivating evidence: run #167 crowned the sharpest realism-gated IN-SAMPLE
    #    config (IS $257,873) which collapsed on the lockbox ($35,083, PBO gate fired,
    #    verdict WEAK), while run #165's WEAKER-IS champion had DOUBLE the lockbox
    #    PnL. Re-crowns `champ`/`bestA` (used by EVERYTHING below — lockbox, transfer,
    #    full-window KPIs, gate bake-off, adversarial checks, verdict) by walk-forward
    #    fold OOS PnL among the top-K IS candidates, instead of the raw IS-max. The
    #    lockbox below still gets exactly ONE look, at whichever config comes out of
    #    this. `select_oos_topk` in (0, 1) skips this block entirely (today's
    #    behavior, byte-identical) — see _select_oos_champion's docstring for the
    #    candidate-set/scoring/crowning rules. Any failure here (bad fixture, a
    #    strategy that raises somewhere unexpected) is caught and falls back to the
    #    untouched IS-max champion, with the failure logged in selection["error"]
    #    rather than breaking the run — a selection-stage bug must never sink
    #    Auto-Validate. NOTE (known scope limit, flagged honestly): `dsr`/`nb`
    #    (deflated-Sharpe / neighborhood-plateau, both computed above from the
    #    ORIGINAL IS-max winner) are NOT re-run for the crowned candidate when it
    #    differs from IS-max — checks["plateau"]/checks["luck"]/is_sharpe describe the
    #    SEARCH's own robustness/luck profile, not literally the crowned config's own
    #    neighborhood/Sharpe. Every KPI that comes from a FRESH backtest on `champ`
    #    (lockbox, transfer, total_sharpe/win_rate/dd, gate_bakeoff, adversarial,
    #    conformal, causal, synthetic) automatically reflects the crowned candidate,
    #    since those calls all run AFTER this block reassigns `champ`.
    selection = None
    _fold_detail = bool(save_fold_detail)
    _sample_k = int(oos_sample_k or 0)
    _arr_sel = None          # optimize-window arrays, loaded at most once below
    _select_k = int(select_oos_topk or 0)
    _clk.begin("selection")
    if _select_k >= 2 and champ:
        try:
            _arr_sel = load_master_arrays(master, date_from=opt_from, date_to=opt_to)
            champ, bestA, selection = _select_oos_champion(
                strategy, _arr_sel, champ, bestA, A, wf_anch, cost_pts=cost_pts, k=_select_k,
                save_fold_detail=_fold_detail, warm_days=_warm_days)
            is_trades = int(bestA.get("num_trades", 0) or 0)
            tpp = (is_trades / nparam) if nparam else 0.0
        except EngineOutOfMemory:
            # W46: #88's "a selection failure never breaks Auto-Validate" is for bugs. An
            #   out-of-memory candidate stops the job: crowning the in-sample max instead
            #   would then spend the one-shot lockbox on a config selection never chose.
            raise
        except Exception as _sel_e:
            selection = {"mode": "wf_oos_topk", "k": _select_k, "candidates": [],
                        "is_max_crowned": True,
                        "error": f"{type(_sel_e).__name__}: {_sel_e}"}

    # ── Stage A.6 (opt-in, `oos_sample_k`) — STRATIFIED out-of-sample sample of the
    #    searched cloud. `points` only ever carried IN-SAMPLE pnl/dd, and the only
    #    configs with out-of-sample truth were the ten the search already liked, so
    #    "does this REGION of the parameter space generalise?" had no answer. This
    #    scores k configs spread across the in-sample score range on the SAME anchored
    #    walk-forward folds the crown pool used. It runs AFTER the crown is decided and
    #    nothing downstream reads it — it is evidence for the report, never selection.
    #    Any failure is swallowed into `oos_sample_error`; an extra must never sink a
    #    validate. ──
    if _sample_k > 0 and champ:
        try:
            _fb_s = _anchored_fold_bounds(wf_anch)
            _pts_s = A.get("points") or []
            _pk_s = list(champ.keys())
            if _fb_s and _pts_s and _pk_s:
                if _arr_sel is None:
                    _arr_sel = load_master_arrays(master, date_from=opt_from, date_to=opt_to)
                _excl = set()
                for _c in (((selection or {}).get("candidates") or [])
                           + ((selection or {}).get("robust") or [])):
                    _cp = _c.get("params") or {}
                    _excl.add(tuple(sorted((kk, _cp.get(kk)) for kk in _pk_s)))
                _smp = _stratified_oos_sample(strategy, _arr_sel, _pts_s, _pk_s, _fb_s, _excl,
                                              _sample_k, cost_pts=cost_pts, seed=seed,
                                              save_fold_detail=_fold_detail,
                                              warm_days=_warm_days)
                if selection is None:
                    # champion selection is off on this call; give the sample the same
                    # no-op-shaped selection envelope the empty paths already produce.
                    selection = {"mode": "wf_oos_topk", "k": _select_k, "candidates": [],
                                 "is_max_crowned": True,
                                 "error": "champion selection off — oos_sample only"}
                selection["oos_sample"] = _smp
                selection["oos_sample_k"] = _sample_k
        except EngineOutOfMemory:
            raise                      # W46: stops the job, never an oos_sample_error
        except Exception as _smp_e:
            if isinstance(selection, dict):
                selection["oos_sample_error"] = f"{type(_smp_e).__name__}: {_smp_e}"
    _clk.end("selection")

    # ── Gate ──────────────────────────────────────────────────────────────────
    plateau_ran = bool(nb)
    checks = {
        "sample": tpp >= th["trades_per_param"],
        "plateau": (not plateau_ran) or nb.get("verdict") == "HIGH GROUND",
        "wfe": wf_ran and wfe >= th["wfe"],
        "consistency": wf_ran and fold_frac >= th["fold_frac"],
        "luck": (not dsr) or float(dsr.get("dsr", 1) or 1) >= th["dsr"],
    }
    # ── Stage C — lockbox one-shot (champion on the reserved slice) ───────────
    _clk.begin("lockbox")
    _lb_run = _make_lockbox_runner(strategy, master, instrument, timeframe, session,
                                   source, opt_from, lb_from, date_to, cost_pts,
                                   _warm_days)
    lb = None
    if champ:
        if progress_cb:
            progress_cb(92, 100)
        # W46: the lockbox is ONE-SHOT - never open it after an out-of-memory backtest
        #   anywhere earlier in this validate, and never record one AS the lockbox result
        #   (a 0-trade FAIL that would spend it): both stop the job instead.
        _raise_if_oom_since(_oom0)
        try:
            lb = _lb_run(champ)
        except EngineOutOfMemory:
            raise
        except Exception:
            lb = None
    # extend the equity curve through the (never-optimized) lockbox slice
    lb_idx = len(eq_opt)
    equity = list(eq_opt)
    if lb and lb.get("trades"):
        s = eq_opt[-1] if eq_opt else 0.0
        for t in lb["trades"]:
            s += float(t[2])   # lockbox trades are already NET of cost_pts (engine _apply_costs)
            equity.append(s)
    if len(equity) > 240:   # downsample for transport/plot (endpoint-pinned: keep the true final)
        step = (len(equity) - 1) / 239.0
        lb_idx = int(lb_idx / step)
        equity = [equity[round(i * step)] for i in range(240)]
    lb_pnl = float((lb or {}).get("total_pnl", 0) or 0)
    lb_pf = float((lb or {}).get("profit_factor", 0) or 0)
    lb_trades = int((lb or {}).get("num_trades", 0) or 0)
    lb_pass = lb is not None and lb_pnl > 0 and lb_pf >= 1.0

    # ── #88b forward LOCKBOX continuation for the TOP-3 WF-checked candidates (owner
    #    2026-07-21, robustness-vs-OOS view): the companion chart under 2A shows the whole
    #    top-K candidate set through walk-forward (robustness), and extends ONLY the best 3
    #    (by walk-forward-fold OOS PnL) forward through the lockbox for a limited peek at
    #    true-future behaviour. This is drawn AFTER the crown was already decided on the WF
    #    folds — it is NEVER used to pick the champion (that would be the exact look-ahead
    #    #88 exists to prevent). Only 3 configs touch the holdout; the champion's own lockbox
    #    backtest (`lb` above) is reused so it is not re-run. Each `lb_equity` continues the
    #    candidate's optimize-window equity (its `equity.final`) through the lockbox slice,
    #    in POINTS, downsampled with exit dates for the calendar axis. Any failure is
    #    swallowed — a visualization extra must never break validation. ──
    if selection and selection.get("candidates"):
        try:
            champ_sig = tuple(sorted((kk, champ.get(kk)) for kk in champ))
            # v68.1 (owner: "why only push the WF years ... I would like it to run through the LB
            #   as well to see apples to apples"). Was the top THREE crown-pool configs only, so
            #   2B could show a lockbox number for 3 of its 5 rows and nothing for the display-only
            #   robustness rows. Now EVERY config 2B lists — crown pool AND the display-only extras
            #   — carries its own lockbox slice, so the whole table reads on the same three stretches.
            #   Cost is one short backtest per config over the held-out year only; the champion's is
            #   reused, not re-run. This changes NOTHING about selection: the crown was already
            #   decided from walk-forward above, and `robust` rows were never crownable to begin with.
            _lb_rows = sorted((selection.get("candidates") or []) + (selection.get("robust") or []),
                              key=lambda c: -(c.get("wf_oos_pnl") or 0))
            for c in _lb_rows:
                base = float(((c.get("equity") or {}).get("final")) or 0.0)
                c_sig = tuple(sorted((kk, (c.get("params") or {}).get(kk)) for kk in (c.get("params") or {})))
                _cbt = lb if (c_sig == champ_sig and lb) else _lb_run(c["params"])
                _ctr = (_cbt or {}).get("trades") or []
                # v72 (owner ask: RAW's reward/risk rows should be SAMPLE-toggle-aware like
                #   GATE/TILT/HYBRID): this backtest already ran for the lb_equity curve below —
                #   no extra cost — so also save the full GATE-shaped stats block (PF/WIN%/
                #   avg_pnl/max_drawdown), named `lockbox` to match GATE's own candidate field.
                #   None (not {}) when the config took no lockbox trades, matching is_rng/wf_rng.
                _ctr_pnls = [float(t[2]) for t in _ctr]
                if _ctr_pnls:
                    _lbs = _gate_stats(_ctr_pnls)
                    _lbs["total_pnl"] = round(_lbs["total_pnl"], 4)
                    _lbs["max_drawdown"] = round(_lbs["max_drawdown"], 4)
                    # v73.7x: window + per-trade risk scalars, same as is_rng / wf_rng.
                    try:
                        _lyr = (_parse(date_to) - _parse(lb_from)).days / 365.25
                        if _lyr > 0:
                            _lbs["from"] = str(lb_from)[:10]; _lbs["to"] = str(date_to)[:10]
                            _lbs["years"] = round(float(_lyr), 4)
                            _lsh = _sharpe_shared(sel_as_trades(_ctr_pnls), _lyr)
                            _lso = _sortino_shared(sel_as_trades(_ctr_pnls), _lyr)
                            if _lsh is not None: _lbs["sharpe"] = round(float(_lsh), 3)
                            if _lso is not None: _lbs["sortino"] = round(float(_lso), 3)
                    except Exception:
                        pass
                    c["lockbox"] = _lbs
                else:
                    c["lockbox"] = None
                # MANAGER #188: wf_lb (walk-forward + lockbox) and full (whole optimize window +
                #   lockbox) blocks, same shape as `lockbox`, from trades this run already holds.
                _xr = c.get("_xr") or {}
                for _bk, _src, _fk in (("wf_lb", "wf", "wf_from"), ("full", "pre", "pre_from")):
                    try:
                        _jp = list(_xr.get(_src) or []) + _ctr_pnls
                        if not _jp or _src not in _xr:
                            c[_bk] = None
                            continue
                        _jb = _gate_stats(_jp)
                        _jb["total_pnl"] = round(_jb["total_pnl"], 4)
                        _jb["max_drawdown"] = round(_jb["max_drawdown"], 4)
                        try:
                            _jyr = (_parse(date_to) - _parse(_xr[_fk])).days / 365.25
                        except Exception:
                            _jyr = 0           # no window ends (e.g. date_to=None): stats, no years
                        if _jyr > 0:
                            _jb["from"] = str(_xr[_fk])[:10]; _jb["to"] = str(date_to)[:10]
                            _jb["years"] = round(float(_jyr), 4)
                            _jsh = _sharpe_shared(sel_as_trades(_jp), _jyr)
                            _jso = _sortino_shared(sel_as_trades(_jp), _jyr)
                            if _jsh is not None: _jb["sharpe"] = round(float(_jsh), 3)
                            if _jso is not None: _jb["sortino"] = round(float(_jso), 3)
                        c[_bk] = _jb
                    except Exception:
                        c[_bk] = None
                cum, s = [], base
                for t in _ctr:
                    s += float(t[2])   # lockbox trades already net of cost
                    cum.append(s)
                times = [str(t[1])[:10] for t in _ctr]   # same length as cum (one per trade)
                cap = 80
                if len(cum) > cap:
                    stp = len(cum) / cap
                    idx = [int(i * stp) for i in range(cap)]
                    cum = [cum[i] for i in idx]
                    times = [times[i] for i in idx]
                c["lb_equity"] = {"cum": [round(float(x), 1) for x in cum],
                                  "final": round(float(s), 1),
                                  "base": round(base, 1),
                                  "t": times}
        except EngineOutOfMemory:
            raise                      # W46: stops the job, never a silently missing row
        except Exception:
            pass

    # the transient trade lists behind RAW's wf_lb / full never reach the saved doc
    if isinstance(selection, dict):
        for _c in (selection.get("candidates") or []) + (selection.get("robust") or []):
            if isinstance(_c, dict):
                _c.pop("_xr", None)

    # ── `oos_sample_k` lockbox leg — one short backtest per sampled config on the
    #    held-out slice, on exactly the footing the 2K surrogate-pick lockbox below
    #    already stands on: the champion was crowned from the walk-forward folds long
    #    before this line, and nothing reads these numbers back into any decision.
    #    Without it a sampled region has an in-sample and a walk-forward number but no
    #    true-future one, which is the whole question the sample was added to answer. ──
    if isinstance(selection, dict) and selection.get("oos_sample"):
        for _s in selection["oos_sample"]:
            try:
                _sbt = _lb_run(_s["params"])
                _s["lockbox"] = ({kk: (round(_sbt.get(kk), 4) if isinstance(_sbt.get(kk), float)
                                       else _sbt.get(kk))     # ints (num_trades) stay ints
                                  for kk in ("total_pnl", "num_trades", "profit_factor",
                                             "win_rate", "max_drawdown", "avg_pnl")}
                                 if isinstance(_sbt, dict) else None)
            except EngineOutOfMemory:
                raise                  # W46
            except Exception:
                _s["lockbox"] = None

    # Firestore doc-cap guard for the whole opt-in fold-detail payload (candidates +
    # robust + oos_sample), applied once, after every `folds` block above exists.
    if _fold_detail and isinstance(selection, dict):
        _apply_fold_budget(selection)
    _clk.end("lockbox")
    _clk.begin("whole_run")     # lockbox/IS distributions, power, whole-window KPIs, transfer

    # ── LOCKBOX-slice distributions for the 1D/1G report tiles (owner: those charts should
    #    be viewable on the OUT-OF-SAMPLE slice, not just the whole run). win_dist = per-trade
    #    net PnLs of the lockbox backtest; mae_mfe re-derived over the lockbox window arrays. ──
    win_dist_lb = None
    mae_mfe_lb = None
    if lb and lb.get("trades"):
        try:
            win_dist_lb = [round(float(t[2]), 2) for t in lb["trades"]][:600]
            from .analytics import mae_mfe as _mmfe
            _lba = load_master_arrays(master, date_from=lb_from, date_to=date_to)
            from . import rolls as _R
            _h, _l, _s = _R.trade_prices(_lba, (lb.get("_meta") or {}).get("roll_stamp")
                                         or getattr(_lb_run, "roll_stamp", None))
            mae_mfe_lb = _mmfe(lb["trades"], _h, _l, steps=_s)
        except Exception:
            pass

    # ── #94 statistical power for the lockbox verdict (owner-approved 2026-07-20):
    #    is the lockbox big enough to actually DETECT the edge the strategy claims,
    #    or could a real (small) edge simply have gone unnoticed at this trade count?
    #    claimed_per_trade = the SAME champion's mean per-trade NET PnL over the
    #    optimize (non-lockbox) window [opt_from, opt_to] -- a fresh, explicit
    #    backtest bounded to that window (mirrors the `full`/`OV` re-backtests below,
    #    just window-clipped before the lockbox instead of spanning through it), so
    #    the "claim" is never contaminated by lockbox trades. Units: points (same as
    #    lb_pnl/lb's trades above) -- both PnL series are run_backtest's own t[2],
    #    already net of cost_pts. Only runs when the lockbox stage actually produced
    #    trades; any failure degrades to {"error": ...} and never breaks validation. ──
    power = None
    if lb and lb.get("trades"):
        try:
            lb_pnls_all = [float(t[2]) for t in lb["trades"]]
            claimed_per_trade = None
            opt_bt = run_backtest(strategy, instrument=instrument, timeframe=timeframe,
                                  session=session, source=source, params=champ,
                                  cost_pts=cost_pts, date_from=opt_from, date_to=opt_to,
                                  return_trades=True)
            opt_pnls = [float(t[2]) for t in (opt_bt or {}).get("trades") or []]
            if opt_pnls:
                claimed_per_trade = sum(opt_pnls) / len(opt_pnls)
            power = power_stats(lb_pnls_all, claimed_per_trade)
        except Exception as _pow_e:
            power = {"error": f"{type(_pow_e).__name__}: {_pow_e}"}

    # ── IN-SAMPLE slice (owner 2026-08-21: IS / WF / LB toggles on 2B / 2C): the champion run
    #    over the optimisation window only, so the web can pool IS with WF / LB or show it alone. ──
    win_dist_is = None
    mae_mfe_is = None
    _isb = None
    if champ:
        try:
            _isb = run_backtest(strategy, instrument=instrument, timeframe=timeframe,
                                session=session, source=source, params=champ,
                                cost_pts=cost_pts, date_from=opt_from, date_to=opt_to,
                                return_trades=True)
            if _isb and _isb.get("trades"):
                win_dist_is = [round(float(t[2]), 2) for t in _isb["trades"]][:600]
                from .analytics import mae_mfe as _mmfe2
                _isa = load_master_arrays(master, date_from=opt_from, date_to=opt_to)
                from . import rolls as _R
                _h, _l, _s = _R.trade_prices(_isa, (_isb.get("_meta") or {}).get("roll_stamp"))
                mae_mfe_is = _mmfe2(_isb["trades"], _h, _l, steps=_s)
        except Exception:
            pass

    # ── Board 491 (owner yes 2027-01-01): the CROWNED setting's own luck mark, from the play just above - no
    #    extra backtest. `dsr` judges the search's best setting, often another one. Report only. ──
    luck_own = None
    if champ:
        try:
            _ix = load_master_arrays(master, date_from=opt_from, date_to=opt_to)["index"]
            _key = lambda p: tuple(sorted(p.items()))
            _extra = {_key(p) for p in also_try or ()} - {_key(p) for p in A.get("_tried") or ()}   # as n_evaluated counts them
            luck_own = own_luck_mark([t[2] for t in (_isb or {}).get("trades") or []],
                                     max(0.1, (_ix[-1] - _ix[0]).days / 365.25),      # years as run_auto's own mark
                                     dsr, int(A.get("n_evaluated") or 0) + len(_extra),
                                     champ == (A.get("best_params") or {}))
        except Exception as _le:
            luck_own = {"v": 1, "err": f"{type(_le).__name__}: {str(_le)[:160]}"}

    # ── WALK-FORWARD out-of-sample distributions (1G/1H WF scope): concatenate the
    #    per-fold OOS trades of the PRIMARY (stronger) scheme — each fold's champion tested
    #    on its unseen window, so this is genuinely out-of-sample, walk-forward flavoured.
    #    Best-effort; then strip the heavy per-trade arrays off the fold rows we return so
    #    the saved doc stays light.
    win_dist_wf = None
    mae_mfe_wf = None
    try:
        _wf_pnls, _wf_mae, _wf_mfe, _wf_won = [], [], [], []
        for _fr in (folds or []):
            _wf_pnls += list(_fr.get("_oos_pnls") or [])
            _wf_mae += list(_fr.get("_oos_mae") or [])
            _wf_mfe += list(_fr.get("_oos_mfe") or [])
            _wf_won += list(_fr.get("_oos_won") or [])
        if _wf_pnls:
            win_dist_wf = [round(float(v), 2) for v in _wf_pnls][:600]
        if _wf_mae and _wf_mfe and len(_wf_mae) == len(_wf_mfe):
            mae_mfe_wf = {"mae": _wf_mae[:600], "mfe": _wf_mfe[:600],
                          "won": (_wf_won[:600] if len(_wf_won) == len(_wf_mae) else [])}
    except Exception:
        pass

    # ── WALK-FORWARD OOS BLOCK (v1, ENGINE_BRIEF.md D2-D8): the same per-fold
    #    _oos_pnls this file just pooled into win_dist_wf, stitched into ONE saved
    #    net/PF/win-rate/Sharpe/Sortino/drawdown/equity block — see
    #    analytics.wf_oos_block's docstring for the maths (shared with
    #    tools/backfill_wf_oos.py so old runs get the identical arithmetic). MUST run
    #    before the pop loop below strips _oos_pnls off every fold row, and MUST NEVER
    #    fail or slow a live validate — best-effort, PRIMARY scheme only (D1), only
    #    when walk-forward actually ran (the n>=4000 gate can silently fall back to a
    #    single split, in which case `folds` is simply empty).
    wf_oos = None
    try:
        if wf_ran and folds:
            wf_oos = _wf_oos_block(
                [{"fold": _fr.get("fold"), "pnls": list(_fr.get("_oos_pnls") or []),
                  "oos_pnl": _fr.get("oos_pnl"), "oos_trades": _fr.get("oos_trades"),
                  "oos_wins": _fr.get("oos_wins"), "oos_pf": _fr.get("oos_pf"),
                  "from": _fr.get("oos_from"), "to": _fr.get("oos_to"),
                  # the chain's own trades + the slice they were measured in, so a reader can
                  # rebuild the DAILY curve (and from it DD5 and DD% from peak) without
                  # re-running anything. See analytics.wf_oos_block.
                  "ei": list(_fr.get("_oos_ei") or []),
                  "xi": list(_fr.get("_oos_xi") or []),
                  "a": _fr.get("test_start"), "b": _fr.get("test_end"),
                  "a_ts": _fr.get("test_start_ts"), "b_ts": _fr.get("test_end_ts")}
                 for _fr in folds],
                # No `arrays=` here: the optimize-window arrays are not in scope at this
                # point in run_validate, and the fingerprint is a nice-to-have. The
                # per-fold a_ts / b_ts timestamps already give a reader what the
                # fingerprint was for - a way to notice the tape moved under the bar
                # indices after a refill.
                mode=_prim["mode"], src="validate")
    except Exception as _wf_oos_e:
        print(f"[validate] wf_oos_block failed ({type(_wf_oos_e).__name__}: {_wf_oos_e}) "
              f"— omitting validate.wf_oos")
        wf_oos = None

    # item 51: the PRIMARY chain's own trades, copied before the pop below strips them; valued at the
    #   very end (validate.dd_pct), after every existing block is built. Never fails the validate.
    _dd_chain = None
    if _dd_on and wf_ran and folds:
        try:
            _dd_chain = [_SDD.chain_fold(_fr) for _fr in folds]
        except Exception:
            _dd_chain = None

    for _rowset in (folds, (_altw.get("folds") if isinstance(_altw, dict) else None)):
        for _fr in (_rowset or []):
            for _k in ("_oos_pnls", "_oos_mae", "_oos_mfe", "_oos_won",
                       "_oos_ei", "_oos_xi", "_oos_side", "_oos_px", "_oos_pnlf", "_oos_cfp"):
                _fr.pop(_k, None)

    # ── Per-trade Win% / Sharpe so the report's KPI matrix + Past-runs columns aren't blank.
    #    Lockbox stats come from the lockbox trades we already have; the WHOLE-RUN totals come
    #    from ONE champion backtest over the full window (incl. lockbox) with trades. ──
    lb_wr = (float(lb.get("win_rate", 0) or 0) if lb else None)
    lb_sharpe = _sharpe_from_trades((lb or {}).get("trades"),
                                    max(0.05, lockbox_months / 12.0))
    lb_sortino = _sortino_from_trades((lb or {}).get("trades"),
                                      max(0.05, lockbox_months / 12.0))
    lb_aw, lb_al = _avg_wl((lb or {}).get("trades"))   # honest avg win/loss (points, net)
    lb_dd = abs(float((lb or {}).get("max_drawdown", 0) or 0))   # lockbox max drawdown magnitude (points) → MAR
    total_wr = total_sharpe = total_trades = total_dd = total_sortino = None
    total_aw = total_al = None
    # WHY THEY ARE MISSING, WHEN THEY ARE. All four whole-run figures come from the one extra
    #   full-window backtest below, so anything that stops it leaves four nulls behind. Saved on
    #   its own they are indistinguishable from a run that predates the fields, and EXPLORE can
    #   then only print a bare dash: on the ROC board 2 of 392 runs are empty this way against
    #   178 that never carried the fields at all. Recording the reason is what lets a dash say
    #   which kind it is. The backtest raising is the realistic cause - an exception here was
    #   swallowed whole, on a run whose every other stage passed.
    total_err = None
    if champ:
        try:
            full = run_backtest(strategy, instrument=instrument, timeframe=timeframe,
                                session=session, source=source, params=champ, cost_pts=cost_pts,
                                date_from=opt_from, date_to=date_to, return_trades=True)
        except Exception as _fe:
            full = None
            total_err = ("the whole-window backtest raised %s: %s"
                         % (type(_fe).__name__, str(_fe)[:160]))
            print("[validate] whole-run figures unavailable -", total_err)
        if full is not None and not full:
            total_err = "the whole-window backtest returned no result"
        if full:
            _yrs = max(0.1, ((full_hi - (full_lo or full_hi)).days) / 365.25)
            total_sharpe = _sharpe_from_trades(full.get("trades"), _yrs)
            total_sortino = _sortino_from_trades(full.get("trades"), _yrs)
            total_wr = float(full.get("win_rate", 0) or 0)
            total_trades = int(full.get("num_trades", 0) or 0)
            total_dd = float(full.get("max_drawdown", 0) or 0)
            total_aw, total_al = _avg_wl(full.get("trades"))   # honest avg win/loss (points, net)

            # ── Rebuild the 1A equity curve at a SINGLE UNIFORM resolution from the whole-window
            #    champion trades. Fixes the pre-lockbox-smooth / lockbox-jagged seam: the old curve
            #    spliced a 160-pt DECIMATED optimize segment (each dot = dozens of trades) onto a
            #    PER-TRADE lockbox segment, so the same variation looked flat pre-lockbox and choppy
            #    after. `full` spans the whole window and its trades are already NET, so accumulate
            #    directly (the old lockbox extension double-charged cost_pts). `equity_points` = the
            #    display-detail knob: same trades-per-dot everywhere, so both halves read consistently.
            _ft = full.get("trades") or []
            if _ft:
                _cum = []; _s = 0.0
                for _t in _ft:
                    _s += float(_t[2]); _cum.append(_s)
                _bnd = max(0, len(_cum) - int(lb_trades or 0))   # lockbox = the chronological tail
                _N = max(40, int(equity_points or 400))
                if len(_cum) > _N:
                    # endpoint-pinned stride — the last sample is the TRUE final, so the
                    # curve's plotted endpoint always matches the run's net total.
                    _stp = (len(_cum) - 1) / (_N - 1)
                    lb_idx = int(_bnd / _stp)
                    equity = [round(_cum[round(_i * _stp)], 1) for _i in range(_N)]
                else:
                    equity = [round(x, 1) for x in _cum]; lb_idx = _bnd

    # ── OVERALL champion behaviour for the distribution charts (1D trade-PnL, 1G MAE/MFE, 1I stress).
    #    Stage A's win_dist / mae_mfe / stress cover only the 75% in-sample tune slice; re-run the ONE
    #    champion over the ENTIRE window (in-sample + walk-forward span + lockbox) so those charts show
    #    how it actually trades. A 1-combo grid reuses the same analytics pipeline. Falls back to the
    #    in-sample values (below) if it fails, so a validate never breaks on this. ──
    OV = {}
    if champ:
        try:
            OV = run_grid(strategy, instrument=instrument, timeframe=timeframe, session=session,
                          source=source, grid={k: [v] for k, v in champ.items()},
                          cost_pts=cost_pts, min_trades=1, top_n=1,
                          compute_dsr=False, mc_sims=500, compute_regime=True,
                          compute_context=True,
                          date_from=opt_from, date_to=date_to) or {}
        except Exception:
            OV = {}

    # ── Cross-instrument transfer — re-test the CHAMPION (no re-optimization) on
    #    other instruments. Edge that only works where it was fit is a single-symbol
    #    artifact; surviving on a sibling (NQ↔ES) is structural evidence. ──────────
    tlist = (transfer_to if isinstance(transfer_to, (list, tuple))
             else ([transfer_to] if transfer_to else []))
    transfer = []
    for ti in tlist:
        if not ti or str(ti) == str(instrument):
            continue
        try:
            tb = run_backtest(strategy, instrument=ti, timeframe=timeframe, session=session,
                              source=source, params=champ, cost_pts=cost_pts,
                              date_from=opt_from, date_to=date_to)
        except Exception:
            tb = None
        if tb:
            tpnl = float(tb.get("total_pnl", 0) or 0)
            tpf = float(tb.get("profit_factor", 0) or 0)
            transfer.append({"inst": ti, "pnl": tpnl, "pf": tpf,
                             "trades": int(tb.get("num_trades", 0) or 0),
                             "pass": tpnl > 0 and tpf >= 1.0})
    if champ and tlist:
        checks["transfer"] = any(t["pass"] for t in transfer)
    _clk.end("whole_run")
    _clk.begin("surrogate")

    # ── v66.5: walk-forward the surrogate picks (2K). The models are FIT on in-sample results
    #    only, so their picks carried no out-of-sample evidence at all. Scoring them on the same
    #    anchored fold windows the crown pool uses costs one cheap pass each and makes 2K
    #    comparable with 2B. The LOCKBOX is deliberately NOT opened for them — it stays for the
    #    crowned config and the top-3 walk-forward carry-through.
    try:
        _sur = A.get("surrogate") if isinstance(A, dict) else None
        _sm = (_sur or {}).get("models") or []
        _fb2 = [(int(fr.get("train_bars") or 0),
                 int(fr.get("train_bars") or 0) + int(fr.get("test_bars") or 0))
                for fr in ((wf_anch.get("folds") or []) if wf_anch.get("ran") else [])
                if int(fr.get("test_bars") or 0) > 0]
        _picks = [m.get("predicted_best_params") for m in _sm
                  if isinstance(m, dict) and isinstance(m.get("predicted_best_params"), dict)]
        if _sm and _fb2 and _picks:
            _champ_p = {k: champ.get(k) for k in (champ or {})}
            _all = _picks + ([_champ_p] if _champ_p else [])
            _sel_arr = load_master_arrays(master, date_from=opt_from, date_to=opt_to)
            _sc = score_candidates_on_folds(strategy, _sel_arr, _all, _fb2, cost_pts=cost_pts,
                                            warm_days=_warm_days)
            # v66.8: 2K "real" came from the 75/25 TRAINING SPLIT while 2B/2C use the
            #   contiguous calendar slice before walk-forward - the same mismatch just fixed
            #   between 2B and 2C, one layer up. Slice each pick the same way so all three agree.
            _wfB0s = min((bb[0] for bb in _fb2), default=None)
            _evS = make_slice_evaluator(strategy, _sel_arr, cost_pts)
            _nS = len(_sel_arr["close"])

            def _calS(prm):
                try:
                    mm = _evS(0, _nS, prm, keep_trades=True)
                    trs = (mm.get("trades") or []) if mm else []
                    if not trs or _wfB0s is None:
                        return None

                    def _sl(lo, hi):
                        sel = [float(t[2]) for t in trs
                               if (lo is None or int(t[0]) >= lo) and (hi is None or int(t[0]) < hi)]
                        if not sel:
                            return None
                        run = 0.0; peak = 0.0; dd = 0.0
                        for v in sel:
                            run += v
                            if run > peak:
                                peak = run
                            dd = min(dd, run - peak)
                        return {"total_pnl": round(sum(sel), 4), "num_trades": len(sel),
                                "max_drawdown": round(dd, 4)}
                    return {"is": _sl(None, _wfB0s), "wf": _sl(_wfB0s, None), "pre": _sl(None, None)}
                except EngineOutOfMemory:
                    raise              # W46
                except Exception:
                    return None

            for _m2 in _sm:
                _pp3 = _m2.get("predicted_best_params")
                if isinstance(_pp3, dict):
                    _m2["cal"] = _calS(_pp3)
            if _champ_p:
                _sur["champion_cal"] = _calS(_champ_p)
            for _m, _rows in zip([m for m in _sm if isinstance(m.get("predicted_best_params"), dict)], _sc):
                _m["wf_oos_pnl"] = round(sum(r["oos_pnl"] for r in _rows), 1)
                _m["folds_held"] = sum(1 for r in _rows if r["held"])
                _m["n_folds"] = len(_rows)
            if _champ_p and len(_sc) == len(_all):
                _sur["champion_wf"] = {"params": _champ_p,
                                       "wf_oos_pnl": round(sum(r["oos_pnl"] for r in _sc[-1]), 1),
                                       "folds_held": sum(1 for r in _sc[-1] if r["held"]),
                                       "n_folds": len(_sc[-1])}
            _sur["wf_scored"] = True
            # LOCKBOX for each model pick (owner-approved): one extra backtest per pick on the
            #   held-out window, purely so 2K can be contrasted the way 2C's variants already are.
            #   Selection is finished by now and reads none of this.
            for _m in _sm:
                _pp2 = _m.get("predicted_best_params")
                if not isinstance(_pp2, dict):
                    continue
                try:
                    _lbm = _lb_run(_pp2)
                    if isinstance(_lbm, dict):
                        _m["lb"] = {k: _lbm.get(k) for k in
                                    ("total_pnl", "num_trades", "profit_factor",
                                     "win_rate", "max_drawdown", "avg_pnl")}
                except EngineOutOfMemory:
                    raise              # W46
                except Exception:
                    _m["lb"] = None
            _sur["lb_scored"] = True
    except EngineOutOfMemory:
        raise                          # W46: stops the job, never "surrogate ... skipped"
    except Exception as _se:
        import traceback as _st2
        print("[validate] surrogate walk-forward/lockbox skipped:", repr(_se)); _st2.print_exc()
    _clk.end("surrogate")
    _clk.begin("gate")          # gate bake-off + PBO

    # item 51: ONE money rule (stretch_dd.money_ctx) and the roll plan the champion's fills were priced
    #   under, read once for the gate's blocks and validate.dd_pct. Reads only; never fails the run.
    _dd_money, _dd_unsized, _dd_roll, _dd_cache, _dd_gctx = None, None, None, {}, None
    if _dd_on:
        try:
            _dd_money, _dd_unsized = _SDD.money_ctx(dd_mult, instrument or master.get("instrument"),
                                                    strategy, source=master.get("source"))
            _dd_roll = _SDD.roll_info(master, full if champ else None)
        except Exception as _dde:
            _dd_money, _dd_unsized = None, "ERROR: %s: %s" % (type(_dde).__name__, str(_dde)[:160])

    # ── Gate bake-off + PBO — both re-run the champion / candidates on already-resolved data. ──
    #    GATE BAKE-OFF: ungated (take every trade) + logistic / RF / XGB gates × cut-offs, ranked
    #    on the pre-lockbox slice by recovery factor; the winner gets ONE lockbox look (losers'
    #    lockbox numbers never leave gate_validate — no lockbox-shopping). Tells us which of the
    #    four to deploy. PBO / CSCV: how often the in-sample-best of the top candidate configs
    #    lands below the OUT-OF-SAMPLE median — the overfit-of-SELECTION governor (complements DSR).
    gate_bakeoff = pbo = None
    _full_arr = None
    # FUNCTION SCOPE ON PURPOSE. The IS|WF split date is read UNCONDITIONALLY when the
    #   report is assembled, but it was initialised inside the gate block below - which is
    #   entered only when there is a champion, the full arrays loaded, AND the whole-window
    #   backtest returned trades. Any of those failing left the name unbound and
    #   run_validate died with UnboundLocalError at the very END, after the tuning, the
    #   walk-forward, the lockbox and the gate had all been paid for. The swallowing
    #   `except` on the whole-window backtest above made that MORE likely rather than
    #   safer: it turned a backtest error into a guaranteed crash. That block's own comment
    #   says a failure there just leaves the split absent - initialising it out here is
    #   what makes that true. The reset inside the try stays, so each attempt still starts
    #   from None.
    _wfA = _wfB = None
    if champ:
        try:
            _full_arr = load_master_arrays(master, date_from=opt_from, date_to=date_to)
        except Exception:
            _full_arr = None
        if _full_arr is not None and isinstance(full, dict) and full.get("trades"):
            try:
                from .ml_gate import gate_validate as _gate_bakeoff_fn
                # v65.0 (owner: "the date range comparisons should be apples to apples"): hand the
                #   gate the WALK-FORWARD out-of-sample date range so 2C can be sliced by the same
                #   calendar stretches the 2B config matrix uses. Bar bounds come from the ANCHORED
                #   folds — the same (train_bars, train_bars+test_bars) reading score_candidates_on_
                #   folds already relies on, so the interpretation is the known-correct one — and
                #   _full_arr starts at opt_from just like the walk-forward arrays did, so the bar
                #   indices line up. Best-effort: a failure here just leaves the split absent.
                _wfA = _wfB = None
                try:
                    _fb = [(int(fr.get("train_bars") or 0),
                            int(fr.get("train_bars") or 0) + int(fr.get("test_bars") or 0))
                           for fr in ((wf_anch.get("folds") or []) if wf_anch.get("ran") else [])
                           if int(fr.get("test_bars") or 0) > 0]
                    if _fb:
                        _fidx = _full_arr.get("index")
                        _nb2 = len(_fidx)
                        _b0 = min(b[0] for b in _fb); _b1 = min(_nb2 - 1, max(b[1] for b in _fb))
                        if 0 <= _b0 < _b1 <= _nb2 - 1:
                            _wfA, _wfB = _fidx[_b0], _fidx[_b1]
                except Exception:
                    _wfA = _wfB = None
                # item 51: with a sized instrument the gate also values each stretch block daily
                #   (stretch_dd.gate_pass, after all its blocks exist); None = the call as before
                _dd_gctx = None
                if _dd_on and _dd_money is not None:
                    try:
                        _dd_gctx = _SDD.gate_ctx(_dd_money, roll=_dd_roll,
                                                 sizes=_SDD.aligned_sizes(full, full["trades"]),
                                                 sized_file=_SDD.emits_sizes(full) or None)
                        _dd_gctx["_frames"] = _dd_cache.setdefault("_frames", {})
                    except Exception:
                        _dd_gctx = None
                gate_bakeoff = _gate_bakeoff_fn(_full_arr, full["trades"],
                                                lockbox_months=lockbox_months, lb_from=lb_from,
                                                wf_from=_wfA, wf_to=_wfB,
                                                **({"mtm": _dd_gctx} if _dd_gctx is not None else {}))
            except Exception as _ge:
                import traceback as _gt
                print("[validate] gate_validate FAILED:", repr(_ge)); _gt.print_exc()
                gate_bakeoff = None
        try:
            import pandas as _pd
            from collections import defaultdict as _dd
            _pre_arr = load_master_arrays(master, date_from=opt_from, date_to=opt_to)
            _pidx = _pd.to_datetime(_pd.Series(_pre_arr.get("index")))
            _pn = len(_pidx)
            mats = []
            for row in (A.get("top") or [])[:24]:
                cfg = {k: row[k] for k in champ.keys() if k in row}
                if not cfg:
                    continue
                try:
                    _bt = run_backtest(strategy, arrays=_pre_arr, params=cfg,
                                       cost_pts=cost_pts, return_trades=True)
                except Exception:
                    continue
                mon = _dd(float)
                for t in (_bt.get("trades") or []):
                    ts = _pidx.iloc[min(int(t[0]), _pn - 1)]
                    mon[(ts.year, ts.month)] += float(t[2])   # already net of cost
                if mon:
                    mats.append(mon)
            allk = sorted(set().union(*[m.keys() for m in mats])) if mats else []
            if len(mats) >= 2 and len(allk) >= 4:
                perf = [[m.get(k, 0.0) for k in allk] for m in mats]
                pbo = probability_backtest_overfitting(perf)
        except Exception:
            pbo = None
    if pbo is not None:
        checks["pbo"] = (float(pbo.get("pbo", 1.0)) <= 0.5)   # overfit-of-selection gate
    _clk.end("gate")

    # ── Adversarial validation (board §4): is the reserved lockbox a DIFFERENT regime
    #    than the training history? Trains a classifier to tell lockbox bars from
    #    pre-lockbox bars on market-state features — high AUC = regime drift, so the
    #    lockbox verdict is weaker evidence. INFORMATIONAL (not a gate; verdict unchanged). ──
    #    Also runs three more distribution-free robustness checks on the champion's
    #    whole-history trades: conformal PnL band (§4), causal entry test (§7), and a
    #    trading-day bootstrap (§8). All INFORMATIONAL — none changes the verdict.
    # v73.63x (diagnosis 2026-09-09, "pills default off" audit): this used to be its own
    #   copy-pasted block with ONE outer try/except around all eleven checks — a single
    #   failure (e.g. a bad master on the sibling instrument) silently skipped every other
    #   pill for the whole run, and the block ran unconditionally with no way to turn it
    #   off. It now calls the SHARED analytics.run_pills() bundle (the same one Auto-Optimize
    #   uses via compute_pills), which wraps EACH pill in its own try/except, so one bad
    #   check can never suppress the rest. compute_pills defaults True (matches the always-on
    #   behavior this block already had); compute_feature_select defaults True too but can be
    #   turned off separately since gate_feature_select was measured as the single most
    #   expensive pill (~28s of a ~64s bundle on a 16-year NQ 1m window).
    adversarial = conformal = causal = synthetic = leadlag = acf = vif = featsel = edgesig = tailfit = season = None
    _clk.begin("pills")
    if compute_pills:
        try:
            from .analytics import run_pills, strategy_pnl_units
            from .strategies import load_strategy as _load_strategy
            try:
                _smod = _load_strategy(strategy) if isinstance(strategy, str) else strategy
            except Exception:
                _smod = None                 # units unknown: only the entry-timing line can drop out
            _avarr = _full_arr if _full_arr is not None else load_master_arrays(
                master, date_from=opt_from, date_to=date_to)
            _ftr = full.get("trades") if (champ and isinstance(full, dict)) else None
            # cross-instrument lead-lag (board §7): does a sibling lead this instrument?
            _sib = (tlist[0] if tlist else
                    {"NQ": "ES", "ES": "NQ", "MNQ": "MES", "MES": "MNQ"}.get(str(instrument).upper()))
            _pills = run_pills(_avarr, champ_trades=_ftr, cost_pts=cost_pts,
                               instrument=instrument, timeframe=timeframe, session=session,
                               source=source, lb_start=lb_start, sibling=_sib,
                               include_feature_select=compute_feature_select,
                               pnl_units=strategy_pnl_units(_smod),
                               trade_sizes=(full.get("trade_sizes", full.get("sizes")) if _ftr else None))
            adversarial = _pills.get("adversarial")
            acf = _pills.get("acf")
            tailfit = _pills.get("tailfit")
            season = _pills.get("seasonality")
            vif = _pills.get("vif")
            conformal = _pills.get("conformal")
            causal = _pills.get("causal")
            synthetic = _pills.get("synthetic")
            featsel = _pills.get("feature_select")
            edgesig = _pills.get("edge_sig")
            leadlag = _pills.get("lead_lag")
        except Exception:
            pass
    _clk.end("pills")

    # ── Advisory flags — shown in the checklist as context, but they do NOT hard-fail the
    #    verdict (regime drift / collinearity are caveats, not kill-switches; a gate not helping
    #    is fine — ungated is a valid deploy). The chosen gate + whether it held is headlined. ──
    flags = {}
    if gate_bakeoff is not None:
        _ch = gate_bakeoff.get("chosen")
        flags["gate"] = {
            "chosen": ((_ch.get("model") + "@" + str(int(round(_ch.get("threshold", 0) * 100))) + "%")
                       if _ch else "ungated"),
            "helped": bool((gate_bakeoff.get("lockbox") or {}).get("helped")),
            "earns_pre": bool(gate_bakeoff.get("gate_earns_pre")),
            "verdict": gate_bakeoff.get("verdict")}
    if isinstance(adversarial, dict) and adversarial.get("auc") is not None:
        flags["adversarial"] = {"pass": bool(adversarial["auc"] < 0.75),
                                "auc": adversarial["auc"], "verdict": adversarial.get("verdict")}
    if isinstance(vif, dict) and vif.get("n_high") is not None:
        flags["vif"] = {"pass": bool(vif["n_high"] == 0), "n_high": int(vif["n_high"]),
                        "verdict": vif.get("verdict")}

    n_pass = sum(1 for v in checks.values() if v)
    n_gates = len(checks)
    if progress_cb:
        progress_cb(100, 100)

    # ── Verdict ───────────────────────────────────────────────────────────────
    if n_pass == n_gates and lb_pass:
        verdict = "PASS"
    elif n_pass >= n_gates - 1 and lb_pass:
        verdict = "WEAK"
    else:
        verdict = "FAIL"

    report = {
        "verdict": verdict, "checks": checks, "n_pass": n_pass, "n_gates": n_gates,
        "discover": discover, "evolved_file": evolved_file, "discover_err": discover_err,
        "trades_per_param": round(tpp, 1), "n_params": nparam, "is_trades": is_trades,
        "plateau": ({"verdict": nb.get("verdict"), "good": nb.get("good"),
                     "tot": nb.get("tot")} if plateau_ran else None),
        "wfe": round(wfe, 3), "folds_held": int(held), "n_folds": n_folds, "wf_ran": wf_ran,
        "transfer": transfer,
        "dsr": (dsr.get("dsr") if dsr else None),
        "luck_own": luck_own,         # board 491: the same mark for the crowned setting, mild and strict (report only)
        "is_pf": float(bestA.get("profit_factor", 0) or 0),
        "is_dd": abs(float((bestA or {}).get("max_drawdown", 0) or 0)),   # in-sample champion max DD magnitude (points) → MAR
        "is_sharpe": (dsr.get("winner_sharpe") if dsr else None),
        "mc_p95": ((OV.get("mc") or mc or {}).get("p95")),   # whole-run Monte-Carlo P95 drawdown (sizing floor)
        "equity": equity, "lb_idx": lb_idx,   # PnL curve (points); lb_idx = lockbox boundary
        "total_sharpe": total_sharpe, "total_sortino": total_sortino, "total_win_rate": total_wr,
        # None when every whole-run figure above is present; otherwise WHY they are not,
        #   so a reader (and EXPLORE) can tell a failure from a run that predates the fields.
        "total_err": total_err,
        "total_trades": total_trades, "total_dd": total_dd,   # whole-run champion (incl. lockbox)
        "total_avg_win": total_aw, "total_avg_loss": total_al,   # measured (points), not derived
        "lockbox": {"pnl": lb_pnl, "pf": lb_pf, "trades": lb_trades, "pass": lb_pass,
                    "win_rate": lb_wr, "sharpe": lb_sharpe, "sortino": lb_sortino, "dd": lb_dd,

                    "avg_win": lb_aw, "avg_loss": lb_al,   # measured from lockbox trades (points)
                    "from": lb_from, "to": full_hi.isoformat()},
        "windows": {"optimize": [opt_from, opt_to], "lockbox": [lb_from, full_hi.isoformat()],
                    "cut_rule": window_cut_rule(master),   # how date_to cut this master (data.py; MANAGER #98)
                    "lockbox_months": lockbox_months,
                    # RESEARCH.md item 7: how many prior trading sessions each SCORED
                    #   out-of-sample stretch (folds, the 25% split, the lockbox) was
                    #   allowed to warm up over. 0 = the old cold behaviour, so a reader
                    #   can always tell which of the two a saved run is.
                    "warm_days": _warm_days,
                    # which cut the walk-forward slices have (None = none ran). A run without the field is "bar".
                    "wf_cut": _prim.get("cut"),
                    # v73.7x: the calendar date the optimize window splits into IS | WF -
                    #   the first anchored fold test start, the SAME bar the RAW candidate
                    #   is_rng / wf_rng blocks and the gate wf_range are cut at. Lets the
                    #   web annualise an IS-only or WF-only tick on this run. None when no
                    #   fold ran (the web then dashes those two ticks rather than guess).
                    "wf_split": (str(_pd.Timestamp(_wfA).date()) if _wfA is not None else None)},
        "adversarial": adversarial,   # §4: is the lockbox a different regime? (context)
        "conformal": conformal,       # §4: distribution-free per-trade PnL band + coverage
        "causal": causal,             # §7: does entry timing beat random-entry nulls?
        "synthetic": synthetic,       # §8: PnL spread across a trading-day bootstrap
        "lead_lag": leadlag,          # §7: does a sibling instrument lead this one?
        "acf": acf,                   # §1: serial dependence (momentum vs mean-revert)
        "vif": vif,                   # §2: collinearity of the entry features
        "feature_select": featsel,    # §2: which entry inputs a gate would keep
        "edge_sig": edgesig,          # §4: is the edge statistically significant?
        "tailfit": tailfit,           # §1: fat-tail fit of returns (Student-t df)
        "seasonality": season,        # §6: intraday / weekly seasonality
        "pbo": pbo,                   # CSCV Probability of Backtest Overfitting (selection risk)
        # C9: DSR + PBO in one place for the run report (report-only; AUGUR_OVERFIT_REPORT=0 = null)
        "overfit": overfit_summary(
            dsr, pbo, n_trials=n_trials,
            dsr_scope=("dsr: luck bar deflated by every IS trial tried; trial-Sharpe variance "
                       "from the top-40 ranked trials (narrower than all trials -> DSR leans high)"),
            pbo_scope=("pbo: CSCV over the top-24 IS configs' monthly net PnL on the pre-lockbox "
                       "window (the full trial return matrix is not stored)"),
            pbo_reason="fewer than 2 configs / 4 months of trades, or no champion"),
        # ungated + logistic/RF/XGB × cut-off bake-off (one lockbox look). A mirror of the
        #   top-level gate_validate below, minus the 1A funnel's lockbox tails (2026-09-13):
        #   the funnel reads gate_validate, and a second copy would only double the tails'
        #   bytes on a doc that already runs close to Firestore's 1 MiB cap.
        "gate_bakeoff": (strip_lb_tails(gate_bakeoff) if gate_bakeoff is not None else None),
        "wf_rolling": _wf_compact(wf_roll), "wf_anchored": _wf_compact(wf_anch),
        "wf_best_mode": _prim["mode"],   # which windowing scheme was stronger (drove the gate)
        # v1 walk-forward OOS block (ENGINE_BRIEF.md D2-D8): net/PF/win-rate/avg-win-
        # loss/drawdown/Sharpe/Sortino/equity stitched from the PRIMARY scheme's real
        # per-fold OOS trades — None on a run walk-forward didn't run on, or where the
        # reconciliation guard refused to save a mismatched block (analytics.wf_oos_block).
        "wf_oos": wf_oos,
        "flags": flags,               # advisory: gate choice · adversarial regime drift · VIF
        "champion": champ, "thresholds": th,
    }
    # ── OWNER ITEM 51: DD% from peak + the worst $ drawdown of each stretch on its VALUED daily curve
    #    (closed P&L + open positions marked at every session close; augur_engine/stretch_dd.py). Runs
    #    after everything above is built, from trades this run already holds - no backtest, no existing
    #    value touched. validate.dd_pct = {is, wf, lb, wf_lb, full: {dd_pct_peak, dd_usd, marked} | None}
    #    and validate.dd_pct_src = provenance + the reason for every null. Any failure is recorded there,
    #    never raised. The gate's per-block keys stay on the top-level gate_validate copy only: the
    #    validate.gate_bakeoff mirror is rebuilt without them (doc size, decision 2). ──
    if _dd_on:
        _dd_t0 = _time.time()
        try:
            _dd_pct, _dd_src = _SDD.validate_dd(
                _dd_money, _full_arr, full=(full if champ else None), gate=gate_bakeoff,
                wf_split=_wfA, chain=_dd_chain, lb=lb, lb_from=lb_from, roll=_dd_roll,
                cache=_dd_cache, code_sha=_LOADED_GIT_SHA, cut_rule=window_cut_rule(master),
                unsized=_dd_unsized, lb_tape=getattr(_lb_run, "tape", None))
        except Exception as _dde:
            _dd_pct = None
            _dd_src = {"src": "validate", "v": _SDD.VERSION, "status": "ERROR",
                       "error": "%s: %s" % (type(_dde).__name__, str(_dde)[:200])}
            print("[validate] stretch_dd failed -", _dd_src["error"])
        try:
            _dd_grep = (_dd_gctx or {}).get("report") if isinstance(_dd_gctx, dict) else None
            if _dd_grep is not None:
                _dd_src["gate"] = _dd_grep
            # whenever the gate was handed a ctx (even a pass that failed half way may have keyed
            #   some blocks): the mirror is the same structure, minus the three keys
            if _dd_gctx is not None and isinstance(report.get("gate_bakeoff"), dict):
                report["gate_bakeoff"] = _SDD.strip_keys(report["gate_bakeoff"])
        except Exception as _dde:
            _dd_src["gate_error"] = "%s: %s" % (type(_dde).__name__, str(_dde)[:200])
        report["dd_pct"] = _dd_pct
        report["dd_pct_src"] = _dd_src
        print("[validate] stretch_dd %s in %.1f s" % (_dd_src.get("status"), _time.time() - _dd_t0))
    _clk.total()
    # Shape stays compatible with the Runs-history saver (best / top / dsr).
    return {
        "mode": "validate", "validate": report, "_tried": A.get("_tried"),     # taken out by _one_method_per_run
        "best_params": champ, "best": bestA, "top": folds,
        "dsr": (dsr or None), "n_combos": n_trials * 2, "n_valid": A.get("n_valid"),
        "bars": A.get("bars"), "wf": True, "best_oos_pnl": sOos, "evolved_file": evolved_file,
        "dist": A.get("dist"), "points": A.get("points"),   # config SEARCH space → stays in-sample
        "equity_top": A.get("equity_top"),
        "equity_top_cap": A.get("equity_top_cap"), "n_evaluated": A.get("n_evaluated"),
        # 1D / 1G / 1I: whole-run champion behaviour when available, else the in-sample slice.
        "stress": (OV.get("stress") or A.get("stress")),
        "mae_mfe": (OV.get("mae_mfe") or A.get("mae_mfe")),
        "win_dist": (OV.get("win_dist") or A.get("win_dist")),
        "champ_dist_scope": ("overall" if OV.get("win_dist") else "in-sample"),
        # lockbox-slice versions of 1D/1G (the report's scope dropdown flips between them)
        "win_dist_lb": win_dist_lb, "mae_mfe_lb": mae_mfe_lb,
        # walk-forward out-of-sample versions of 1G/1H (WF scope in the dropdown)
        "win_dist_wf": win_dist_wf, "mae_mfe_wf": mae_mfe_wf,
        "win_dist_is": win_dist_is, "mae_mfe_is": mae_mfe_is,
        # EXACT PROFIT CONCENTRATION - the full trade list's net and its ten biggest winners.
        #   run_auto has computed this since v73.209 precisely because win_dist above is a
        #   STRIDE SAMPLE capped at 600 trades, and a share computed from a sample divides by
        #   the SAMPLE's net rather than the run's. On run #384 that read "top 5 = 1190% of
        #   net" - the sampled subset happened to net almost nothing - while the real figure
        #   measured off all 3,802 trades is 45%. The number was not describing the strategy
        #   at all. It was computed correctly upstream and simply never carried into the
        #   validate's saved dict, so every validate on the board fell back to the sample.
        "trade_conc": A.get("trade_conc"),
        # the NON-selected walk-forward scheme's folds (1C comparison toggle)
        "wf_alt_folds": _alt_folds, "wf_alt_mode": (_altw.get("mode") if _altw.get("ran") else None),
        # 1B monthly + 1F regime + §8 MC drawdown → whole-run champion when available, else in-sample.
        "mc": (OV.get("mc") or A.get("mc")), "regime": (OV.get("regime") or A.get("regime")),
        "context": (OV.get("context") or A.get("context")),   # TRADE CONTEXT (stages 1+2)
        "neighborhood": A.get("neighborhood"),
        "relationship": A.get("relationship"),   # per-param Pearson / MI / PPS (#24)
        # plateau pick + boundary-peak flags (3C.1b): forwarded from Stage A so Auto-Validate
        # run docs also carry the truncated-search detection (was previously dropped here).
        "plateau_pick": A.get("plateau_pick"),
        # #31 P1 surrogate bake-off cards (per-model CV accuracy, ground-truthed picks,
        # interactions, knob screen) — forwarded from Stage A, IS-only by construction.
        "surrogate": A.get("surrogate"),
        "auto_expand": A.get("auto_expand"), "auto_expand_summary": A.get("auto_expand_summary"),
        "auto_expand_enabled": bool(auto_expand),   # False = the file's fences were honoured
        "steering": A.get("steering"),   # #36 P2: seed/steered/fallback trial counts (badge in 2L)
        # top-level so the existing Robustness card renders the gate bake-off with no new UI.
        "gate_validate": gate_bakeoff,
        # #88: OOS-checked champion selection evidence trail — None when select_oos_topk
        # disabled (0/1); see _select_oos_champion's docstring for the schema.
        "selection": selection,
        # #94: statistical power for the lockbox verdict (MDE / achieved power vs the
        # champion's own optimize-window claim) — None when the lockbox stage didn't
        # run at all; {"error": ...} if power_stats/the optimize-window backtest failed.
        "power": power,
        # W46 (2026-10-18) metadata only: seconds per stage (see _StageClock) and, per stage,
        #   the engine commit this process LOADED, the checkout's HEAD when the stage began
        #   (they differ when a ship landed after the runner started) and the cache epoch.
        "timings": _clk.timings,
        "code_stamps": _clk.code_stamps,
    }
