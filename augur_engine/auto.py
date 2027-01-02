"""Auto-Optimize + Walk-Forward (streamlit-free) — the smart-search scopes.

A faithful port of optimizer.py's `opt_mode == "auto"` path (the 🤖 AUTO-OPTIMIZE
and 🔁 Walk-Forward scopes), extracted so the EDGELOG web frontend + job runner can
drive them without importing the Streamlit app.

Two modes, same call:
  • method="single"      — seeded random/Bayesian search maximizing total PnL on the
                           first 75% of history, then RE-TEST every surviving config on
                           the held-out last 25% (out-of-sample). The headline is
                           realism-gated (enough wins AND losses, capped trade-rate/PF)
                           so a profit-factor mirage can't win.
  • method="walkforward" — anchored folds: each fold re-optimizes on all history up to
                           its test slice, crowns a champion by NET PnL (same realism
                           gate), and tests it on the next unseen slice. One row per
                           fold → param drift + per-fold OOS visible. Headline = the
                           LAST fold's champion (most recent re-optimize).

Determinism: seeded random sampler (seed=42), no optuna dependency, so results are
reproducible across machines — matching the app's _HAS_OPTUNA=False fallback path.
"""
import errno as _errno
import gc
import inspect
import math
import os
import random as _random
import threading
import time as _time

import numpy as _np

from .strategies import load_strategy, _resolve, strategy_params
from .data import find_master, load_master_arrays
from .engine import _apply_costs, keep_trades_entering_at_or_after
from .analytics import (annualized_sr, deflated_sharpe, monte_carlo_drawdown,
                        regime_report, neighborhood, downsample_pnls, downsample_points,
                        downsample_curve, mae_mfe, relationship_scores, pdp_plateau,
                        interaction_pairs, conditional_boundary_flags, bar_date_bounds)
from .context import build_context
from . import trial_cache as TC

# Realism gates — identical to optimizer.py (WF_MIN_SIDE / MAX_TRADE_RATE / MAX_PF).
# A champion/headline config must take at least this many WINNING and LOSING trades
# (not a one-sided fluke), trade no more often than MAX_TRADE_RATE per bar, and have
# a profit factor no higher than MAX_PF (above that = overfit / fill artifact).
WF_MIN_SIDE = 5
MAX_TRADE_RATE = 0.015
MAX_PF = 6.0
OOS_SPLIT = 0.75

# WARM-START (RESEARCH.md item 7, engine defect found 2026-09-15). How many TRADING
# SESSIONS of earlier bars a scored stretch (a walk-forward test fold, the single-split
# out-of-sample leg, the lockbox) may run over before its own first bar, so the
# strategy's look-backs are already filled when the stretch opens. Trades that ENTER
# before the stretch are then dropped, so no profit from outside the stretch is ever
# counted and nothing after the stretch's end is read.
#
# 300 sessions covers every look-back in the book with headroom — the longest is a
# 250-day trend filter (NQDIP 1.1 / the ETF legs), which lost 86% of its fold trades
# when folds started cold. Cost is one extra pass over the warm-up bars per SCORED
# stretch (never per training trial), which is a rounding error against n_trials.
WARM_DAYS = 300

# AUTO-EXPAND-AND-RESAMPLE (owner request 2026-07-18: "if adjusting a knob continues
# to help, push the knob further") — the follow-through on the boundary-peak detector
# (commit 5df5a76, analytics._pdp_boundary_flags): a NUMERIC knob pinned at its
# tested-range edge and still rising gets its range WIDENED and re-sampled, instead of
# just flagged. See _auto_expand_search / _expand_range below.
#
# ITERATIVE COORDINATE-DESCENT UPGRADE (owner request #30, 2026-07-18: "once a
# plateau is found, go back and re-check whether previously-settled params are
# still plateaus, since widening one param can unlock a higher peak in another").
# commit b6261de's expander was single-pass: `active` was seeded ONLY from the
# INITIAL boundary_flags, so a param that only became edge-pinned AFTER another
# param's range widened (an "unlock") was silently dropped -- observed live on
# TTIBS, where `hold_cap` emerged mid-run and was never chased. See
# _auto_expand_search's docstring for the outer coordinate-descent loop and the
# re-emergence/no-re-add policy.
AUTO_EXPAND_SPAN_FRAC = 0.5   # each round extends the flagged edge by +50% of the
                              # ORIGINAL tested width (at least one `step`)
AUTO_EXPAND_WIDTH_CAP = 2.0   # ...but the final width (measured from the ORIGINAL
                              # bounds) may never exceed this multiple of the original
                              # width, even if still rising when the cap is hit — the
                              # fallback guard when a param declares no hard_min/hard_max

_METRIC_KEYS = ("total_pnl", "num_trades", "win_rate", "profit_factor",
                "max_drawdown", "avg_pnl", "wins", "losses")

# OUT-OF-MEMORY RETRY (W46, owner 2026-10-18). A backtest that hit MemoryError used to be
# swallowed by `except Exception: return None` like any strategy bug, so a long validate
# on a memory-starved PC quietly scored real configs as "no result". Now a memory failure
# (MemoryError, or an OSError whose code says out of memory - on Windows a failed commit of
# the paging file surfaces as one) frees what it can, waits for memory to come back, and
# retries; if it still fails, the job STOPS with a clear error instead of saving a result
# built on silent gaps. Any OTHER OSError (a missing or briefly locked file) is an ordinary
# strategy failure: None for that config, counted by class, exactly as before W46.
_OOM_RETRIES = 3                          # retries after the first failure (4 attempts in all)
_OOM_MIN_AVAIL_BYTES = int(2.5 * 1024 ** 3)
_OOM_BACKOFF_S = (15, 30, 60)             # sleep steps; the last repeats while memory is short
_OOM_MAX_WAIT_S = 600                     # total waiting per evaluation, across its retries
# Windows system error codes that mean "out of memory" when they reach Python as OSError:
#   8 ERROR_NOT_ENOUGH_MEMORY, 14 ERROR_OUTOFMEMORY, 1455 ERROR_COMMITMENT_LIMIT
#   ("the paging file is too small for this operation to complete").
_OOM_WINERRORS = (8, 14, 1455)

# Every EngineOutOfMemory raised in this process, COUNTED (W46 review). Older broad
# `except Exception` handlers (validate's selection / lockbox extras, the surrogate
# bake-off's ground-truth loop) would otherwise turn the raise back into the silent gap it
# exists to prevent. run_auto and run_validate note the count when they start and re-raise
# at every stage boundary when it moved. A count rather than a flag, so nothing ever has to
# reset it and a nested call can never clear an outer caller's evidence.
_OOM_EVENTS = {"count": 0, "last": None}


class EngineOutOfMemory(RuntimeError):
    """A backtest kept running out of memory after every retry."""


def _is_oom(e):
    """True for a memory failure: MemoryError, or an OSError carrying ENOMEM or one of
    the Windows out-of-memory codes above. FileNotFoundError, PermissionError,
    TimeoutError, ... are not."""
    if isinstance(e, MemoryError):
        return True
    if isinstance(e, OSError):
        return (getattr(e, "errno", None) == _errno.ENOMEM
                or getattr(e, "winerror", None) in _OOM_WINERRORS)
    return False


def oom_mark():
    """How many EngineOutOfMemory this process has raised so far (see _OOM_EVENTS)."""
    return _OOM_EVENTS["count"]


def raise_if_oom_since(mark):
    """Re-raise EngineOutOfMemory when one was raised since `mark` (an oom_mark() value)
    - even if some broad `except Exception` swallowed it on the way up."""
    if _OOM_EVENTS["count"] != mark:
        raise EngineOutOfMemory(_OOM_EVENTS["last"] or "out of memory after retries")


def _available_memory():
    """Bytes of RAM available now, or None when psutil is missing or cannot say."""
    try:
        import psutil
    except Exception:
        return None
    try:
        return int(psutil.virtual_memory().available)
    except Exception:
        return None


def _wait_for_memory(attempt, why, waited_so_far=0.0):
    """Free memory, sleep this attempt's backoff step, then keep waiting (backing off)
    while psutil says less than _OOM_MIN_AVAIL_BYTES is available - all inside this
    evaluation's _OOM_MAX_WAIT_S budget. The first step is slept even when psutil reports
    plenty: its figure is PHYSICAL RAM, not the Windows commit limit a MemoryError usually
    means, and a spike in another process needs time to pass; back-to-back retries could
    only fail the same way. Returns (seconds slept, last available-bytes reading or None)."""
    gc.collect()
    print(f"[engine] {why} in a backtest - retry {attempt}/{_OOM_RETRIES} "
          f"after freeing memory", flush=True)
    budget = max(0.0, _OOM_MAX_WAIT_S - waited_so_far)
    slept = 0.0
    step = attempt - 1
    s = min(_OOM_BACKOFF_S[min(step, len(_OOM_BACKOFF_S) - 1)], budget)
    if s > 0:
        _time.sleep(s)
        slept += s
    gc.collect()
    avail = _available_memory()
    while avail is not None and avail < _OOM_MIN_AVAIL_BYTES:
        step += 1
        s = min(_OOM_BACKOFF_S[min(step, len(_OOM_BACKOFF_S) - 1)], budget - slept)
        if s <= 0:
            break
        _time.sleep(s)
        slept += s
        gc.collect()
        avail = _available_memory()
    return slept, avail


def make_slice_evaluator(strategy, arrays, cost_pts=0.0, cache_ctx=None, warm_days=0):
    """Factored out of run_auto's per-trial `_ev` closure (#88, OOS-checked champion
    selection) so a FIXED param set can be evaluated on an arbitrary bar-index slice
    via the EXACT kwarg-detection (volumes/day_id/index) + cost-application path every
    trial/fold in the search already goes through -- run_auto's own `_ev` below is now
    a thin call to this, and validate.py's #88 selection stage (`score_candidates_on_
    folds`) uses the identical function, so the two can never drift out of sync on how
    a slice gets evaluated.

    `strategy` may be a path/filename (loaded via `load_strategy`) or an already-loaded
    module. Returns a callable `ev(a, b, params, keep_trades=False) -> metrics dict |
    None` — None on a backtest exception (counted by class in trial_cache.health_stats).
    The one exception that is NOT swallowed: a memory failure (MemoryError, or an OSError
    whose code says out of memory - see _is_oom) is retried after freeing and waiting for
    memory, and raises EngineOutOfMemory (a RuntimeError) when every retry fails (W46) —
    an out-of-memory config is a broken run, not "no result". Every such raise is also
    counted (oom_mark / raise_if_oom_since), so a caller's broad `except Exception` cannot
    make it disappear.

    `cache_ctx` (docs/INCREMENTAL_BACKTEST_REUSE.md, PR1) — optional, per-job constant
    key material from trial_cache.build_ctx. None (the default) means "don't cache" —
    every existing caller that doesn't pass it (e.g. validate.py's _select_oos_champion)
    is unaffected. When set, `ev` reads-through the cache keyed on (cache_ctx, params,
    a, b) — the (a, b) slice bounds are part of the key precisely because this same
    function serves BOTH the IS-window evaluator and every walk-forward fold's
    differently-bounded test slice, so two different slices must never collide.
    NEVER cached when keep_trades=True (the trades-bypass guard, docs' hard rule).

    `warm_days` (RESEARCH.md item 7) — how many earlier TRADING SESSIONS a call that
    asks for it may run over before its own first bar. It changes nothing by itself:
    only a call that passes `warm=True` warms up, and with `warm_days=0` (the default)
    even those calls behave exactly as they always did, byte for byte. The warm-up
    backtest itself needs the trade list and is never cached; since W46 (2026-10-18) the
    FINAL trimmed, trades-free metrics of a warm call with keep_trades=False are cached
    under their own tag (`warm:v1|wd=<warm_days>|w=<warm start bar>`), so a warmed
    stretch and a cold slice with the same bounds still never share a key, and a strategy
    that cannot be warmed (no trade list -> the cold fallback) is never cached under it."""
    mod = load_strategy(strategy) if isinstance(strategy, str) else strategy
    fn = mod.run_backtest
    sp = inspect.signature(fn).parameters
    has_kw = any(p.kind == p.VAR_KEYWORD for p in sp.values())
    O, H, L, C = arrays["open"], arrays["high"], arrays["low"], arrays["close"]
    V, did = arrays.get("volume"), arrays.get("day_id")
    IDX = arrays.get("index")
    pass_vol = V is not None and (has_kw or "volumes" in sp)
    pass_day = did is not None and (has_kw or "day_id" in sp)
    pass_idx = IDX is not None and "index" in sp
    warm_days = int(warm_days or 0)
    # ENGINE ROLL GUARD (2026-10-08, augur_engine/rolls.py): the roll plan decides what every slice
    # sees (back-adjusted input for a shift-invariant file on an unadjusted NQ / ES master; raw with
    # the true seam calendar otherwise), and a slice of a raw-planned run whose trades held across a
    # switch REFUSES the job - re-raised, never swallowed below.
    from . import rolls as _R
    _sname = getattr(mod, "__file__", None) or str(strategy)
    _rplan = _R.plan_for(mod, arrays, _sname, {})
    arrays = _R.apply_plan(arrays, _rplan)
    O, H, L, C = arrays["open"], arrays["high"], arrays["low"], arrays["close"]
    _rmeta = arrays.get("meta") or {}
    _rtimes, _rtf = _rplan["times"], _rplan["tf"]
    _rctx = _rplan["ctx_root"]
    _rroot = _rplan["root"] if _rplan.get("refuse_crossings") else None
    if _rplan.get("trusted_path"):                            # roll-aware: the pinned file itself
        fn = _R.trusted_module(_rplan["trusted_path"]).run_backtest
    _radj = bool(_rplan.get("adjust"))                       # fills re-priced to raw (MANAGER #58)
    _rratio = _radj and _rplan.get("method") == "ratio"      # ...which re-derives P&L from trades
    _R.warn_once(_rplan, _sname)

    def warm_start_bar(a):
        """First bar of the session `warm_days` trading sessions before bar `a` — the
        bar a warmed evaluation of a stretch beginning at `a` starts from. Falls back
        to `a` itself (no warm-up) when there is no day index to count sessions with,
        so a master without day_id simply keeps today's behaviour."""
        a = int(a)
        if warm_days <= 0 or a <= 0 or did is None or len(did) == 0:
            return a
        target = int(did[a]) - warm_days
        if target <= int(did[0]):
            return 0
        return int(_np.searchsorted(did, target, side="left"))

    def ev(a, b, params, keep_trades=False, warm=False):
        w = warm_start_bar(a) if warm else int(a)
        if w >= int(a):
            return _ev_cold(a, b, params, keep_trades)
        # W46 (2026-10-18): Stage A re-tests EVERY searched config on its warmed 25% leg,
        #   and this branch never reached the cache, so each restart of a long validate
        #   re-paid all of them. The final trimmed metrics are cached under their own tag.
        wkey = None
        if cache_ctx is not None and not keep_trades:
            try:
                if TC.is_enabled():
                    wkey = TC.make_key(cache_ctx, params, a, b,
                                       tag=f"warm:v1|wd={warm_days}|w={w}")
                    cached = TC.get(wkey)
                    if cached is not None:
                        TC.record_hit()
                        return cached
                    TC.record_miss()
            except Exception:
                wkey = None   # cache machinery failed -- fall through to a normal compute
        m = _ev_cold(w, b, params, keep_trades=True)
        # A strategy that returns no trade list cannot be warmed — its numbers would
        # then include profit earned BEFORE the stretch, which is exactly the error
        # this path exists to avoid. Fall back to the plain cold evaluation instead.
        # (Never written under the warm tag: that key means "the warmed numbers".)
        if not m or m.get("trades") is None:
            return _ev_cold(a, b, params, keep_trades)
        m = keep_trades_entering_at_or_after(m, int(a) - w)
        if not keep_trades:
            m.pop("trades", None)
        if wkey is not None:
            TC.put_safe(wkey, m, cache_ctx)
        return m

    def _ev_cold(a, b, params, keep_trades=False):
        key = None
        if cache_ctx is not None and not keep_trades:
            try:
                if TC.is_enabled():
                    key = TC.make_key(cache_ctx, params, a, b)
                    cached = TC.get(key)
                    if cached is not None:
                        TC.record_hit()
                        return cached
                    TC.record_miss()
            except Exception:
                key = None   # cache machinery failed -- fall through to a normal compute
        ex = {}
        if pass_vol:
            ex["volumes"] = V[a:b]
        if pass_day:
            ex["day_id"] = did[a:b]
        if pass_idx:
            ex["index"] = IDX[a:b]
        attempt = 0
        waited = 0.0
        avail = None
        while True:
            oom = None
            try:
                with _R.roll_context(_rctx, _rtimes[a:b], _rtf, strategy=_sname):
                    if cost_pts > 0 or _rroot is not None or _rratio:
                        m = fn(O[a:b], H[a:b], L[a:b], C[a:b], return_trades=True, **ex, **params)
                    else:
                        m = fn(O[a:b], H[a:b], L[a:b], C[a:b], return_trades=keep_trades, **ex, **params)
                if m and _radj:
                    m = _R.reprice_result(m, _rplan, offset=a)
                if m and _rroot is not None:
                    _R.check_crossings(_sname, _rmeta, _rtimes[a:b], m.get("trades"), roll_aware=False)
                if m and cost_pts > 0:
                    m = _apply_costs(m, cost_pts)
                if m and not keep_trades:
                    m.pop("trades", None)
                break
            except (_R.RollGuardError, _R.RollContextMissing):
                raise
            except Exception as _e:
                if not _is_oom(_e):
                    # a strategy bug, a missing / briefly locked file, ...: None for this
                    # config, as always - but counted by class (trial_cache.health_stats)
                    TC.record_none(type(_e).__name__)
                    return None
                attempt += 1
                oom = f"{type(_e).__name__}: {_e}"
                if attempt > _OOM_RETRIES:
                    _seen = ("unknown (psutil unavailable)" if avail is None
                             else f"{avail / 1024 ** 3:.1f} GiB")
                    _msg = (f"out of memory after retries: a backtest raised {oom} on "
                            f"{attempt} attempts after {waited:.0f} s of waiting (RAM "
                            f"available before the last attempt: {_seen}; bars {a}..{b}, "
                            f"params {params}); stopping the job rather than scoring this "
                            f"config as 'no result'")
                    _OOM_EVENTS["count"] += 1
                    _OOM_EVENTS["last"] = _msg
                    raise EngineOutOfMemory(_msg) from _e
            # Outside the except block, so the failed attempt's frames (and the arrays
            # they hold) are already released before gc runs and the next attempt starts.
            _slept, avail = _wait_for_memory(attempt, oom, waited)
            waited += _slept
        if key is not None and m is not None:
            TC.put_safe(key, m, cache_ctx)
        return m
    ev.arrays = arrays           # the planned arrays the slices read, and what a run stamp would say of them
    ev.roll_stamp = {"signal_method": _rplan.get("method") if _radj else None, "calendar": _rplan.get("kind")}
    return ev


WF_CUTS = ("bar", "session")


def session_starts(index):
    """Bar numbers at which a new trading day begins: 18:00 New York belongs to the next day, so a 24-hour
    file starts its day at the evening open and a day-session file at its first bar. Times without a zone
    are read as New York times. On daily bars every bar is a start."""
    import pandas as pd
    t = pd.DatetimeIndex(index)
    if t.tz is not None:
        t = t.tz_convert("America/New_York").tz_localize(None)
    d = (t.values + _np.timedelta64(6, "h")).astype("datetime64[D]")
    return _np.r_[0, _np.flatnonzero(d[1:] != d[:-1]) + 1] if len(d) else _np.zeros(0, dtype=int)


def wf_cut_used(specs, index):
    """What a layout really is, for the saved run: "session" when every test slice opens a trading day, else "bar"."""
    if index is None or not specs:
        return "bar"
    return "session" if _np.isin([s[3] for s in specs], session_starts(index)).all() else "bar"


def wf_fold_specs(n, wf_folds=0, rolling=False, index=None):
    """Walk-forward layout over n bars: [(fold, tr_start, tr_end, te_s, te_e), ...].
    The first 40% is the initial IS window; the rest is cut into 2-8 test slices that
    tile it exactly (the last slice takes the remainder). Rolling keeps the IS window at
    `init` bars; anchored starts it at bar 0. tests/test_engine_properties.py pins this.

    index (12-27): with the bar times given, each cut moves forward to the next trading day's first bar, so no
    slice opens inside a day whose earlier bars the strategy never saw. None = the cuts by bar count alone.
    Only the test slices: a rolling training window keeps its length, so its first bar can be inside a day.
    A window with too few trading days for its slices keeps those too."""
    req = int(wf_folds or 0)
    n_folds = (max(2, min(8, req)) if req >= 2 else min(8, max(2, n // 3000)))
    init = int(n * 0.40)
    tsize = max(1, (n - init) // n_folds)
    cuts = [init + f * tsize for f in range(n_folds)]
    if index is not None:
        st = session_starts(index)
        moved = [int(st[i]) if i < len(st) else n for i in _np.searchsorted(st, cuts)]
        if moved[-1] < n and len(set(moved)) == n_folds:
            cuts = moved
    ends = cuts[1:] + [n]
    return [(f, (cuts[f] - cuts[0]) if rolling else 0, cuts[f], cuts[f], ends[f]) for f in range(n_folds)]


def score_candidates_on_folds(strategy, arrays, candidates, fold_bounds, cost_pts=0.0,
                              warm_days=0):
    """#88 (OOS-checked champion selection) -- score each candidate's FIXED params on
    the SAME walk-forward test slices the champion normally runs. Reuses
    `make_slice_evaluator` (the identical kwarg-detection + cost-apply path every
    trial/fold already goes through), so a candidate's OOS number is computed exactly
    the way a fold champion's own OOS leg already is. This is NOT a re-optimization:
    every candidate is tested on every fold's test slice with its OWN fixed params (no
    per-fold parameter search) -- the point is to see how a FIXED config would have
    performed walking forward, not to re-tune per fold.

    `candidates`  -- list of param dicts (one per candidate).
    `fold_bounds` -- list of (test_start, test_end) bar-index tuples -- e.g. the
                     ANCHORED walk-forward fold test slices (test_start == that fold's
                     train_bars, since anchored mode's train window always starts at
                     bar 0 -- see validate.py's selection stage for how these are
                     derived from a walk-forward run's own fold rows).

    Returns a list (one entry per candidate, same order/length as `candidates`) of
    lists (one row per fold, same order/length as `fold_bounds`):
      [{"oos_pnl": pts, "oos_pf": pf, "oos_trades": n, "oos_dd": pts,
        "held": bool(oos_pf > 1)}, ...]
    A fold the strategy fails on (exception / no trades / empty slice) still gets a
    zeroed row rather than shortening the list, so callers can always zip positionally.

    `oos_dd` (drawdown MAGNITUDE, engine pts) rides along for free -- the per-fold
    backtest already returned max_drawdown and it was simply being dropped on the floor.
    It is what validate.py's `save_fold_detail` block reports per fold. Nothing that
    existed before this key was added reads it, so every existing caller's numbers stay
    bit-identical; no extra backtest is run for it."""
    n = len(arrays["close"])
    mod = load_strategy(strategy) if isinstance(strategy, str) else strategy
    # PR1 (docs/INCREMENTAL_BACKTEST_REUSE.md): only cost_pts is cleanly available
    # in this scope (session/date_from/date_to/ml/sizing aren't passed to this
    # function) -- build_ctx correctly leaves those None, consistent with every
    # other ctx built for a path that has no such concept in scope.
    cache_ctx = TC.build_ctx(mod, arrays, cost_pts=cost_pts) if TC.is_enabled() else None
    ev = make_slice_evaluator(mod, arrays, cost_pts, cache_ctx=cache_ctx,
                              warm_days=warm_days)
    _warm = bool(int(warm_days or 0))
    out = []
    for params in candidates:
        rows = []
        for (a, b) in fold_bounds:
            a = max(0, int(a)); b = min(n, int(b))
            m = ev(a, b, params, warm=_warm) if b > a else None
            pnl = float(m.get("total_pnl", 0) or 0) if m else 0.0
            pf = float(m.get("profit_factor", 0) or 0) if m else 0.0
            tr = int(m.get("num_trades", 0) or 0) if m else 0
            dd = abs(float(m.get("max_drawdown", 0) or 0)) if m else 0.0
            rows.append({"oos_pnl": pnl, "oos_pf": pf, "oos_trades": tr, "oos_dd": dd,
                         "held": bool(pf > 1)})
        out.append(rows)
    return out


def _auto_space_from_params(default_params: dict) -> dict:
    """DEFAULT_PARAMS -> search space: name -> ('float'|'int', lo, hi, step) | ('cat', [..])."""
    space = {}
    for name, meta in (default_params or {}).items():
        if not isinstance(meta, dict):
            continue
        typ = meta.get("type", "float")
        if typ == "bool":
            # A bool was ALWAYS searched over both values, so `default` could not pin it
            # and a "pinned" strategy file silently kept exploring. Honour `options` the
            # way str already does; with no options it still searches both, so every
            # existing file behaves exactly as before.
            _bo = meta.get("options")
            space[name] = ("cat", list(_bo) if _bo else [True, False])
        elif typ == "str":
            opts = meta.get("options") or [meta.get("default")]
            space[name] = ("cat", list(opts))
        elif typ == "int":
            space[name] = ("int", int(meta.get("min", 0)), int(meta.get("max", 10)),
                           int(meta.get("step", 1) or 1))
        else:
            space[name] = ("float", float(meta.get("min", 0.0)),
                           float(meta.get("max", 1.0)), float(meta.get("step", 0.0) or 0.0))
    return space


class _RandomSampler:
    """Seeded random search over the space (the app's optuna-absent fallback)."""

    def __init__(self, space, seed=42):
        self.space = space
        self._rng = _random.Random(seed)

    def ask(self):
        p = {}
        for name, spec in self.space.items():
            kind = spec[0]
            if kind == "cat":
                p[name] = self._rng.choice(spec[1])
            elif kind == "int":
                _, lo, hi, step = spec
                step = max(1, int(step))
                n = (hi - lo) // step
                p[name] = lo + step * self._rng.randint(0, max(0, n))
            else:
                _, lo, hi, step = spec
                if step and step > 0:
                    n = int(round((hi - lo) / step))
                    p[name] = round(lo + step * self._rng.randint(0, max(0, n)), 6)
                else:
                    p[name] = round(self._rng.uniform(lo, hi), 6)
        return p


def _collapse(p, default_params):
    """Reset inactive conditional params (depends_on unmet) to their default."""
    pe = dict(p)
    for k, meta in (default_params or {}).items():
        if not isinstance(meta, dict):
            continue
        cond = meta.get("depends_on")
        if cond and k in pe and not all(p.get(dk) == dv for dk, dv in cond.items()):
            pe[k] = meta.get("default")
    return pe


def _is_real(r, nbars):
    """The realism gate as a predicate over a metrics dict."""
    return (int(r.get("wins", 0) or 0) >= WF_MIN_SIDE
            and int(r.get("losses", 0) or 0) >= WF_MIN_SIDE
            and (int(r.get("num_trades", 0) or 0) / max(1, nbars)) <= MAX_TRADE_RATE
            and float(r.get("profit_factor", 0) or 0) <= MAX_PF)


def _snap_to_step(value, step, kind, anchor):
    """Snap `value` onto the step-grid anchored at `anchor` (e.g. a param's ORIGINAL
    min/max), so a widened range stays aligned to the knob's declared step — hold_cap
    stays a whole number of days, ibs_entry stays a multiple of 0.05, etc. No-op when
    step is 0/None (a continuous float param)."""
    if not step:
        return value
    k = round((value - anchor) / step)
    snapped = anchor + k * step
    return int(round(snapped)) if kind == "int" else round(float(snapped), 6)


def _expand_range(lo, hi, step, kind, edge, orig_lo, orig_hi, hard_min=None, hard_max=None):
    """One AUTO-EXPAND round's outward push of a single param's range.

    Extends the FLAGGED edge outward by `expand_span = max(step, AUTO_EXPAND_SPAN_FRAC
    * (orig_hi - orig_lo))` — at least one step, else +50% of the ORIGINAL tested width
    — keeping the OTHER edge fixed at its current (possibly already-widened) value.

    HARD SAFETY BOUNDS (never crossed — the guardrail against pushing a param into a
    meaningless regime):
      - an optional per-param `hard_min`/`hard_max` (a NEW opt-in DEFAULT_PARAMS key;
        most strategies — TTIBS included — don't declare one yet, so this is None and
        only the fallback below applies);
      - else the fallback: total width measured from the ORIGINAL bounds may never
        exceed AUTO_EXPAND_WIDTH_CAP (2x) the original width. With the default
        auto_expand_max_rounds=2 and a 50%-per-round span, two un-capped rounds land
        EXACTLY on this cap (2 x 50% = +100% = 2x width) — the cap mainly guards
        oddball cases: a tiny original range where `step` forces a bigger-than-50%
        jump, or a hard bound biting before the round budget runs out.

    Returns the new (lo, hi) — unchanged (a no-op) if there is no room left to expand
    (already at a hard/fallback bound), so the caller can detect "stuck" params.
    """
    width0 = max(1e-9, orig_hi - orig_lo)
    span = max(step or 0, AUTO_EXPAND_SPAN_FRAC * width0)
    if edge == "max":
        new_hi = hi + span
        if hard_max is not None:
            new_hi = min(new_hi, hard_max)
        new_hi = min(new_hi, orig_lo + AUTO_EXPAND_WIDTH_CAP * width0)
        new_hi = max(new_hi, hi)                     # never shrink
        return lo, _snap_to_step(new_hi, step, kind, orig_lo)
    else:
        new_lo = lo - span
        if hard_min is not None:
            new_lo = max(new_lo, hard_min)
        new_lo = max(new_lo, orig_hi - AUTO_EXPAND_WIDTH_CAP * width0)
        new_lo = min(new_lo, lo)                     # never shrink
        return _snap_to_step(new_lo, step, kind, orig_hi), hi


def _emerge_suffix(emerged, cause, via=None, partner=None, slice_=None):
    """Note suffix appended to a log entry when the param was chased only because
    it EMERGED mid-run (i.e. it was not in the initial boundary_flags) -- names the
    param(s) whose expansion preceded it, per _auto_expand_search's docstring. No
    exact causal proof is attempted (that would require a counterfactual re-run) --
    this is a "here's what changed right before this showed up" breadcrumb.

    P3 (docs/SURROGATE_DISCOVERY_DESIGN.md §7): when `via == "interaction"`, this
    param wasn't unlocked by another param's WIDENING at all -- it was flagged by
    `analytics.conditional_boundary_flags` off the JOINT surface with `partner`
    (its own unconditional/marginal curve never tripped the plain 1-D detector).
    Names the pair in plain language instead of the generic "emerged" phrasing."""
    if not emerged:
        return ""
    if via == "interaction" and partner:
        level = "high" if slice_ == "high" else "low"
        return (f" (widened because the joint surface with {partner} shows the optimum "
                f"escaping this range when {partner} is {level}.)")
    who = ", ".join(cause) if cause else "another param"
    return f" (emerged mid-run after widening {who}.)"


def unbounded_widened(log, dp):
    """HARD-BOUND LINT (owner GO 11-09, MANAGER #195). Every side of a param that
    auto-expand widened past the file's declared range WITHOUT an explicit
    hard_min/hard_max on that side. The zero floor still applies; this only names
    the fences the file never wrote down. Pure; [] on any odd input."""
    out = []
    for e in log or []:
        try:
            p = e["param"]
            (olo, ohi), (flo, fhi) = e["orig_range"], e["final_range"]
            meta = (dp or {}).get(p)
            meta = meta if isinstance(meta, dict) else {}
            if flo < olo and meta.get("hard_min") is None:
                out.append({"param": p, "side": "min", "declared": olo, "reached": flo})
            if fhi > ohi and meta.get("hard_max") is None:
                out.append({"param": p, "side": "max", "declared": ohi, "reached": fhi})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def lint_hard_bounds(dp):
    """Numeric params in a DEFAULT_PARAMS dict that declare neither hard_min nor
    hard_max (auto-expand may then widen them up to the 2x-width cap). Pure."""
    out = []
    for p, meta in (dp or {}).items():
        if not isinstance(meta, dict) or meta.get("type") not in ("int", "float"):
            continue
        if meta.get("hard_min") is None and meta.get("hard_max") is None:
            out.append(p)
    return out


def _auto_expand_search(records, seen, pkeys, space, dp, ev_fn, ksplit, min_trades,
                        seed, n_trials, boundary_flags, max_rounds=2,
                        max_global_rounds=6):
    """AUTO-EXPAND-AND-RESAMPLE — ITERATIVE COORDINATE-DESCENT (owner request #30,
    2026-07-18: "once a plateau is found, go back and re-check whether previously-
    settled params are still plateaus, since widening one param can unlock a higher
    peak in another"). Builds on the single-pass expander (commit b6261de): that
    version seeded `active` ONLY from the INITIAL pdp_plateau's boundary_flags, so a
    knob that only became edge-pinned AFTER another knob's range was widened (a
    joint-surface "unlock") was silently never chased (observed live: TTIBS's
    `hold_cap` emerged mid-run and was dropped by the old single-pass code).

    ALGORITHM — an outer coordinate-descent loop, `global_round` in
    [1..max_global_rounds], each round:
      a. expand every param CURRENTLY in `active` one step outward (as the
         single-pass version did — honors hard_min/hard_max + the 2x-width
         fallback cap; a param with no room left finalizes immediately as
         "capped", no resample wasted on it).
      b. resample (seed offset by `global_round`, deterministic) + merge/dedupe
         into the running record set.
      c. recompute pdp_plateau on the FULL merged surface so far -> `flagged_now`.
      d. NEW — for every param in `flagged_now` that is NOT currently active and
         has NOT already been finalized this run, ADD it to `active` (seeded from
         its ORIGINAL search-space bounds, rounds=0, marked `emerged=True`). It
         starts expanding on the NEXT global round, same as any freshly-flagged
         param.
      e. for each param that WAS active at the top of THIS round: increment its
         own per-param `rounds` counter; if it tapered (no longer flagged) or hit
         its own `max_rounds` / a hard/width cap, FINALIZE it (tapered or capped)
         and drop it from `active`.
      f. keep going while `active` is non-empty AND global_round < max_global_rounds.

    P3 -- INTERACTION-AWARE EXPANSION (docs/SURROGATE_DISCOVERY_DESIGN.md §7 P3,
    owner-approved 2026-07-19): step (d) above only ever catches a param whose
    OWN marginal curve becomes edge-pinned. That misses a real case: a knob Y
    whose marginal curve looks perfectly fine (averaged over everything else)
    can still have its true optimum escape the tested range for a SUBSET of a
    strong partner knob X's values -- the marginal just hides it. So step (d)
    is extended: after the ordinary `flagged_now` re-emergence check, ALSO fit
    `analytics.interaction_pairs` (a small RandomForestRegressor + the same
    Friedman-H-style pair-strength statistic `surrogate.py`'s bake-off already
    uses) on the merged records-so-far, and run `analytics.
    conditional_boundary_flags` on the resulting strong pairs -- for each pair
    (X, Y), restrict to the TOP/BOTTOM tercile of X's observed values and
    re-check Y's curve WITHIN that slice with the identical edge-pinned-and-
    rising rule. Any param this flags that is not already `active` or
    `finalized` joins `active` exactly like an ordinary emerged param (rounds=0,
    seeded from its ORIGINAL space bounds), but tagged `via="interaction"` +
    `partner`/`slice` so its log entry names the pair in plain language instead
    of the generic "emerged mid-run" phrasing. The ORDINARY re-emergence check
    always runs FIRST and claims a param before P3 gets a chance to (the
    `_activate` guard is "already active or finalized -> skip"), so on any
    surface where the plain 1-D detector ALSO eventually catches a param (as it
    already did pre-P3), P3 is a complete no-op for it -- P3 only ever adds
    params the 1-D detector's own marginal view was hiding. Both `interaction_
    pairs`/`conditional_boundary_flags` are wrapped in a blanket try/except
    (see their own docstrings) and degrade to doing nothing -- an interaction-
    scan failure can never stop the plain 1-D expander from running its normal
    course. NOTE: like step (d)'s ordinary emerged params, an interaction
    unlock can only ever add a param STARTING the round after some OTHER param
    was already active (the outer `while active and ...` loop itself never
    starts from a fully empty `active` -- P3 rides on top of an already-
    running expansion, it doesn't independently trigger one).

    Two separate caps, deliberately decoupled:
      `max_rounds`        — how many times a SINGLE param may be widened (its own
                             per-param counter; unchanged meaning from the
                             single-pass version, default 2).
      `max_global_rounds` — the OUTER loop's safety cap on how many coordinate-
                             descent rounds run in total, regardless of which
                             params are active in each — the guard against
                             runaway when params keep unlocking each other
                             (default 6).

    RE-EMERGENCE / NO-RE-ADD POLICY (the safe default the owner asked to pick):
    once a param is finalized — tapered OR capped — it is NEVER re-added to
    `active` again this run, even if a LATER round's pdp_plateau shows it flagged
    again. That re-flagging is a real possibility: `cur_bounds` keeps sampling a
    finalized param from its last (possibly already-widened) range every
    subsequent round (the sampler draws every space key each round, active or
    not), and enough fresh draws can occasionally tip its marginal curve back over
    the edge-pinned threshold. Chasing it again risks an oscillation — A unlocks
    B, B's expansion makes A look edge-pinned again, A's re-expansion re-unlocks
    B, forever. A permanent `finalized` set (checked before EVERY add, initial or
    emerged) rules this out by construction: since a param can only move
    active -> finalized (never back), and `active` can only gain members that
    aren't already finalized, the tracked set is strictly monotonic in
    "finalized" and the loop provably terminates by max_global_rounds even on a
    pathological always-rising joint surface. (A bounded single-controlled-reopen
    was considered as a bonus but skipped — it would break that monotonicity
    argument for a benefit that hasn't been needed in practice.)

    Params mirror run_auto's own locals at the call site: `ev_fn` is its `_ev`
    in-sample evaluator closure, `ksplit`/`min_trades` its IS-window bound and trade
    floor, `space`/`dp` the search-space + DEFAULT_PARAMS dicts, `pkeys` the ordered
    param-name list, `seed`/`n_trials` the run's own (so expansion seeds/budgets stay
    deterministic and proportional). `boundary_flags` is the INITIAL pdp_plateau's
    flag list (numeric params only — analytics._pdp_boundary_flags never flags a
    categorical/bool param).

    Returns (pp, log, merged_records, summary):
      pp             — the LAST pdp_plateau(...) computed on the merged (original +
                       every accepted expansion round's) records, or None if
                       nothing ever expanded.
      log            — the out["auto_expand"] entries (see run_auto's docstring for
                       the schema); one dict per param that EVER entered `active`
                       (initial-flag OR emerged), appended the round it finalizes
                       (tapers, hits a hard/width cap, or the whole search hits
                       max_global_rounds while it was still active). Adds
                       `emerged: bool` — True iff this param was NOT in the initial
                       `boundary_flags` (i.e. it was only chased because another
                       param's widening unlocked it); its `note` then also names
                       the param(s) being widened the round it first showed up.
                       Empty when no numeric param was ever flagged.
      merged_records — the list `pp["index"]` refers into (== the input `records`
                       unchanged when `log` is empty).
      summary        — {global_rounds_used, n_params_expanded, n_emerged,
                       n_interaction_unlocks, converged}. `n_interaction_unlocks`
                       (P3) is how many of the log entries were activated via
                       the interaction-conditional check rather than the plain
                       1-D re-emergence path (0 when no pair ever cleared the
                       strength bar, or when only ordinary re-emergence fired —
                       it's a SUBSET count of `n_emerged`, never double-counted
                       against it). `converged` is True iff the loop ended with
                       `active` empty on its own (nothing left in OUR tracked set
                       still rising) — False iff it stopped because global_round
                       hit max_global_rounds while something was still active.
                       This is about the tracked set, not a claim that the FINAL
                       pp["search_truncated"] is False — under the no-re-add
                       policy a finalized param can in principle still show up in
                       the final surface's boundary_flags; that stays visible via
                       pp["search_truncated"] rather than being papered over here.
    """
    recs = list(records)
    seen2 = set(seen)
    cur_bounds = dict(space)
    active = {}
    finalized = set()
    log = []
    n_emerged = 0
    n_interaction_unlocks = 0

    def _activate(pname, edge, emerged, cause=None, via=None, partner=None, slice_=None):
        spec = space.get(pname)
        if not spec or spec[0] not in ("int", "float"):
            return False                              # categorical/unknown — not expandable
        _, lo, hi, step = spec
        meta = dp.get(pname)
        meta = meta if isinstance(meta, dict) else {}
        # ZERO IS A FLOOR UNLESS THE FILE SAYS OTHERWISE (2026-09-11).
        #   hard_min/hard_max are opt-in keys almost no strategy declares, so expansion used
        #   to widen a range in either direction with nothing to stop it. On run #381 that
        #   walked a VOLUME MULTIPLIER to -2.4 and an EFFICIENCY FLOOR to -0.1, then crowned
        #   a cell built on both - values that have no meaning at all (a filter cannot
        #   require less than no volume), and the run then failed its lockbox on that cell.
        #   That is not discovery escaping a too-narrow fence, it is the search leaving the
        #   domain where the parameter means anything.
        #
        #   THE RULE: if a param declares no explicit hard_min and its declared min is zero
        #   or above, zero becomes its floor. Widening UPWARD is untouched, and a param that
        #   legitimately goes negative (a declared min below zero) is untouched too - so
        #   plateau discovery keeps every bit of the room it actually needs. A file can still
        #   override with an explicit hard_min, including a negative one.
        _hmin = meta.get("hard_min")
        if _hmin is None:
            try:
                if float(meta.get("min", lo)) >= 0:
                    _hmin = 0
            except (TypeError, ValueError):
                _hmin = None
        active[pname] = {"kind": spec[0], "orig_lo": lo, "orig_hi": hi, "step": step,
                         "cur_lo": lo, "cur_hi": hi, "edge": edge, "rounds": 0,
                         "hard_min": _hmin, "hard_max": meta.get("hard_max"),
                         "emerged": emerged, "cause": list(cause or []),
                         "via": via, "partner": partner, "slice": slice_}
        return True

    def _interaction_unlocks(current_records):
        """P3 — wraps analytics.interaction_pairs/conditional_boundary_flags with
        an EXTRA guard on top of their own (never omit the "an interaction-scan
        failure must never kill a round" contract, even against a future bug in
        either function)."""
        try:
            pairs = interaction_pairs(current_records, pkeys, dp)
            if not pairs:
                return []
            return conditional_boundary_flags(current_records, pkeys, dp, pairs)
        except Exception:
            return []

    for f in (boundary_flags or []):
        _activate(f.get("param"), f["edge"], emerged=False)

    pp = None
    flagged_now = {}
    global_round = 0
    while active and global_round < max_global_rounds:
        global_round += 1
        round_pnames = list(active)                    # snapshot -- params pushed THIS round
        pushed = []
        for pname in round_pnames:
            st = active[pname]
            new_lo, new_hi = _expand_range(st["cur_lo"], st["cur_hi"], st["step"],
                                           st["kind"], st["edge"], st["orig_lo"],
                                           st["orig_hi"], st["hard_min"], st["hard_max"])
            if (new_lo, new_hi) == (st["cur_lo"], st["cur_hi"]):
                # already at a hard/fallback bound -- no point resampling
                finalized.add(pname)
                log.append({"param": pname, "orig_range": [st["orig_lo"], st["orig_hi"]],
                           "final_range": [st["cur_lo"], st["cur_hi"]], "rounds": st["rounds"],
                           "tapered": False, "emerged": st["emerged"],
                           "via": st["via"], "partner": st["partner"], "slice": st["slice"],
                           "final_peak_value": st["cur_hi"] if st["edge"] == "max" else st["cur_lo"],
                           "note": "hit a hard_min/hard_max bound with no room left to "
                                   "expand -- still rising at the bound."
                                   + _emerge_suffix(st["emerged"], st["cause"],
                                                    st["via"], st["partner"], st["slice"])})
                del active[pname]
                continue
            st["cur_lo"], st["cur_hi"] = new_lo, new_hi
            cur_bounds[pname] = (st["kind"], new_lo, new_hi, st["step"])
            pushed.append(pname)
        if not pushed:
            continue                                   # every active param was already capped

        samp = _RandomSampler(cur_bounds, seed=int(seed) + global_round)   # deterministic offset
        budget = max(1, n_trials // 2)                  # proportional cost per expansion round
        for _ in range(budget):
            pe = _collapse(samp.ask(), dp)
            m = ev_fn(0, ksplit, pe)
            if m and m.get("num_trades", 0) >= min_trades:
                sig = tuple(sorted(pe.items()))
                if sig not in seen2:                    # dedupe identical param combos
                    seen2.add(sig)
                    recs.append({**pe, **m})

        _pts = [dict({k: r.get(k) for k in pkeys},
                     pnl=round(float(r.get("total_pnl", 0) or 0), 1),
                     dd=round(abs(float(r.get("max_drawdown", 0) or 0)), 1))
                for r in recs]
        pp = pdp_plateau(_pts) or pp
        flagged_now = {f["param"]: f for f in ((pp or {}).get("boundary_flags") or [])}

        for pname in pushed:                            # finalize-check -- only params WE pushed
            st = active[pname]
            st["rounds"] += 1
            width0 = st["orig_hi"] - st["orig_lo"]
            width_now = st["cur_hi"] - st["cur_lo"]
            hit_cap = width_now >= AUTO_EXPAND_WIDTH_CAP * width0 - 1e-9
            still_flagged = pname in flagged_now and flagged_now[pname]["edge"] == st["edge"]
            if still_flagged and st["rounds"] < max_rounds and not hit_cap:
                continue                               # keep expanding this param next round
            finalized.add(pname)
            del active[pname]
            tapered = not still_flagged
            if tapered:
                note = "search widened until the curve tapered to an interior optimum."
                peak_val = (pp or {}).get("params", {}).get(pname)
            else:
                why = "hit the 2x-width safety cap" if hit_cap else "hit auto_expand_max_rounds"
                note = (f"still rising at the expanded edge ({why}) -- true optimum may "
                        f"be even further out; widen DEFAULT_PARAMS manually.")
                peak_val = flagged_now[pname]["value"]
            log.append({"param": pname, "orig_range": [st["orig_lo"], st["orig_hi"]],
                       "final_range": [st["cur_lo"], st["cur_hi"]], "rounds": st["rounds"],
                       "tapered": tapered, "emerged": st["emerged"],
                       "via": st["via"], "partner": st["partner"], "slice": st["slice"],
                       "final_peak_value": peak_val,
                       "note": note + _emerge_suffix(st["emerged"], st["cause"],
                                                     st["via"], st["partner"], st["slice"])})

        # ordinary re-emergence -- chase any param that only just showed up in
        # flagged_now, seeded from the ORIGINAL search-space bounds (not
        # `cur_bounds`, which may already carry a stale widened range for it
        # from nowhere -- an emerged param has never been touched, so its true
        # starting point is `space`).
        for pname, f in flagged_now.items():
            if pname in active or pname in finalized:
                continue                               # already tracked, or permanently retired
            if _activate(pname, f["edge"], emerged=True, cause=pushed):
                n_emerged += 1

        # P3 -- interaction-conditional re-check on the MERGED records-so-far
        # (`recs`, which by this point in the round already includes this
        # round's fresh resample). Runs AFTER the ordinary re-emergence check
        # above, so on any surface where the plain 1-D detector ALSO eventually
        # catches a param, the `_activate` "already active/finalized" guard
        # makes this a complete no-op for it -- P3 only ever adds params the
        # 1-D detector's own marginal view was hiding (see this function's
        # docstring, P3 section).
        for cf in _interaction_unlocks(recs):
            pname = cf["param"]
            if pname in active or pname in finalized:
                continue
            if _activate(pname, cf["edge"], emerged=True, cause=[cf["partner"]],
                        via="interaction", partner=cf["partner"], slice_=cf["slice"]):
                n_emerged += 1
                n_interaction_unlocks += 1

    # Loop ended -- either `active` drained naturally (converged) or global_round
    # hit the cap with something still legitimately active. Finalize any leftovers
    # so every ever-tracked param gets exactly one log entry either way.
    converged = not active
    for pname in list(active):
        st = active[pname]
        finalized.add(pname)
        peak_val = (flagged_now.get(pname) or {}).get(
            "value", st["cur_hi"] if st["edge"] == "max" else st["cur_lo"])
        note = ("hit auto_expand_max_global_rounds while still rising -- the joint "
                "search did not fully stabilize; raise auto_expand_max_global_rounds "
                "or widen DEFAULT_PARAMS manually."
                + _emerge_suffix(st["emerged"], st["cause"], st["via"], st["partner"], st["slice"]))
        log.append({"param": pname, "orig_range": [st["orig_lo"], st["orig_hi"]],
                   "final_range": [st["cur_lo"], st["cur_hi"]], "rounds": st["rounds"],
                   "tapered": False, "emerged": st["emerged"],
                   "via": st["via"], "partner": st["partner"], "slice": st["slice"],
                   "final_peak_value": peak_val, "note": note})
        del active[pname]

    summary = {"global_rounds_used": global_round, "n_params_expanded": len(log),
              "n_emerged": n_emerged, "n_interaction_unlocks": n_interaction_unlocks,
              "converged": converged,
              "unbounded_widened": unbounded_widened(log, dp)}
    return pp, log, recs, summary


def _wf_fold_row(ev, H, L, space, dp, pkeys, seed, n_trials, min_trades, cost_pts,
                 f, tr_start, tr_end, te_s, te_e, tick=None, index=None, warm=False, steps=None):
    """ONE walk-forward fold, exactly as run_auto's in-line loop did it: a fresh sampler
    from the run's seed (so no fold depends on another, or on the order they run in),
    n_trials evaluations on the training window, the realism gate, the fold champion,
    then that champion once on the test window. BOTH the in-line loop and the
    wf_pool workers call this, so the parallel path cannot drift from the sequential
    one. `tick(i)` is called after each trial when given (in-line progress). `index`
    (optional — the optimize-window's bar timestamps) adds oos_from/oos_to (ISO dates
    of the test slice's first/last bar) to the row via analytics.bar_date_bounds; the
    keys are simply OMITTED (never crash) when `index` is None or has no bars in
    range. Returns the fold row, or None when no trial cleared min_trades."""
    samp = _RandomSampler(space, seed=seed)
    recs = []
    for _i in range(n_trials):
        pe = _collapse(samp.ask(), dp)
        m = ev(tr_start, tr_end, pe)
        if m and m.get("num_trades", 0) >= min_trades:
            recs.append({**pe, **m})
        if tick is not None:
            tick(_i + 1)
    if not recs:
        return None
    gated = [r for r in recs if _is_real(r, tr_end - tr_start)]
    champ = max(gated or recs, key=lambda r: float(r.get("total_pnl", 0) or 0))
    pp = {k: champ[k] for k in pkeys if k in champ}
    # `warm` (RESEARCH.md item 7): score the TEST fold with the champion's look-backs
    # already filled, by running it from earlier bars and dropping the trades that
    # entered before the fold opened. The TRAINING loop above is untouched — it is
    # already anchored at bar 0 (or at its own rolling window start).
    om = ev(te_s, te_e, pp, keep_trades=True, warm=bool(warm))
    row = {k: champ.get(k) for k in pkeys}
    row.update({k: champ.get(k) for k in _METRIC_KEYS})
    row["fold"] = f + 1
    row["test_bars"] = te_e - te_s
    row["train_bars"] = tr_end - tr_start   # IS window length (for WFE)
    # The test slice's OWN bar bounds. test_bars/train_bars are LENGTHS, and te_s is only
    # recoverable from them in ANCHORED mode (validate._anchored_fold_bounds assumes
    # test_start == train_bars, true only because anchored training starts at bar 0). In
    # ROLLING mode -- which is the DEFAULT primary, since ties go to rolling -- train_bars is
    # the constant window length for every fold while te_s keeps advancing, so the derivation
    # is wrong. Storing the bounds is the only way a later reader gets them right.
    row["test_start"] = int(te_s)
    row["test_end"] = int(te_e)
    row["oos_pnl"] = float(om["total_pnl"]) if om else 0.0
    row["oos_trades"] = int(om["num_trades"]) if om else 0
    # OOS per-trade net PnLs + heat/reach for the report's walk-forward distribution
    # tiles (1G/1H WF scope), and the walk-forward OOS block (analytics.wf_oos_block).
    # Best-effort — never let this break a fold.
    row["_oos_pnls"] = []
    row["_oos_mae"] = []
    row["_oos_mfe"] = []
    row["_oos_won"] = []
    try:
        _tr = (om or {}).get("trades") or []
        if _tr:
            # `_tr` is om['trades'] — ev() already ran it through _apply_costs whenever
            # cost_pts>0, so t[2] is ALREADY net of cost. Re-subtracting cost_pts here
            # double-charged every OOS trade (ENGINE_BRIEF D6) — win_dist_wf and any
            # per-trade curve built from this array must read the net value straight,
            # exactly like row["oos_pnl"] (om['total_pnl']) already does.
            row["_oos_pnls"] = [round(float(t[2]), 4) for t in _tr]
            # The trades' ENTRY and EXIT bar indices, SLICE-LOCAL (0 == bar te_s). They are
            # already in the tuple -- (entry_idx, exit_idx, pnl, side, entry_px) -- and were
            # simply discarded here. Without them validate.wf_oos cannot be turned back into a
            # DAILY curve, so a walk-forward chain can carry no DD5 and no DD% from peak.
            # The warm path does NOT shift them: keep_trades_entering_at_or_after rebases every
            # surviving trade into the cold-slice frame before this row is built.
            row["_oos_ei"] = [int(t[0]) for t in _tr]
            row["_oos_xi"] = [int(t[1]) for t in _tr]
            from .analytics import mae_mfe as _mmfe_wf
            _mm = _mmfe_wf(_tr, H[te_s:te_e], L[te_s:te_e], steps=None if steps is None else steps[te_s:te_e])
            if _mm and _mm.get("mae"):
                row["_oos_mae"] = [round(float(v), 4) for v in _mm["mae"]]
                row["_oos_mfe"] = [round(float(v), 4) for v in _mm["mfe"]]
                row["_oos_won"] = list(_mm.get("won") or [])
    except Exception:
        pass
    # Owner item 51 (augur_engine/stretch_dd.py): the rest of each OOS trade - side, entry price and
    # the UNROUNDED net (`_oos_pnls` is rounded to 4 dp, which misses a chain's net by up to a dollar
    # on NQ) - so validate can value the chain's open positions at every session close. Transient like
    # the arrays above: validate pops them before the doc is built, and run_auto copies them into `top`
    # only for a caller that asks (keep_oos_detail). Own try: it can never cost the row anything above.
    try:
        _tr = (om or {}).get("trades") or []
        if _tr:
            if all(isinstance(t, (list, tuple)) and len(t) >= 5 for t in _tr):
                row["_oos_side"] = [t[3] for t in _tr]
                row["_oos_px"] = [t[4] for t in _tr]
            row["_oos_pnlf"] = [float(t[2]) for t in _tr]
    except Exception:
        for _k in ("_oos_side", "_oos_px", "_oos_pnlf"):
            row.pop(_k, None)
    row["oos_pf"] = float(om.get("profit_factor", 0)) if om else 0.0
    row["oos_wins"] = int(om.get("wins", 0) or 0) if om else 0
    row["oos_win_rate"] = float(om.get("win_rate", 0) or 0) if om else 0.0
    # oos_from/oos_to (ENGINE_BRIEF D7): the OOS test slice's calendar bounds, for the
    # web and future backfills. Omitted (never a crash, never a fake date) whenever
    # `index` isn't available on this path.
    try:
        if index is not None:
            _d0, _d1 = bar_date_bounds(index, te_s, te_e)
            if _d0:
                row["oos_from"] = _d0
                row["oos_to"] = _d1
            # The bounds' own bar TIMESTAMPS, which oos_from/oos_to (calendar DATES) cannot
            # replace. A master refill inserts bars INSIDE an optimize window and silently
            # shifts every bar index after it -- that is what made run #491 unreproducible
            # until the inserted bars were masked. A timestamp survives the refill, so a
            # reader can re-find the bound by time instead of trusting the integer.
            _n_ix = len(index)
            if _n_ix:
                row["test_start_ts"] = str(index[min(max(int(te_s), 0), _n_ix - 1)])
                row["test_end_ts"] = str(index[min(max(int(te_e) - 1, 0), _n_ix - 1)])
    except Exception:
        pass
    return row


# How long _run_folds_parallel waits for the pool to START (create the executor + submit
# every fold) before giving up. Overridable for a machine that needs more headroom.
_WF_POOL_BOOT_TIMEOUT_S = float(os.environ.get("EDGELOG_WF_POOL_TIMEOUT_S", "60"))
# How often the parent reads the workers' trial counts for the progress line (board 499).
_WF_TALLY_S = 2.0


def _boot_wf_pool(specs, nproc, strategy, master, date_from, date_to, arrays_to_send,
                  cost_pts, session, warm_days=0, tally=None):
    """Create the fold pool and submit every fold. Split out of _run_folds_parallel so it
    can be run on its own thread (see _WF_POOL_BOOT_TIMEOUT_S below) and so a test can
    swap it for a fake that never returns without touching real multiprocessing."""
    from concurrent.futures import ProcessPoolExecutor
    from . import rolls as _R
    from . import wf_pool as WP
    ex = ProcessPoolExecutor(max_workers=nproc, initializer=WP.init_worker,
                             initargs=(strategy, master, date_from, date_to, arrays_to_send,
                                       cost_pts, session, int(warm_days or 0), _R.asked_settings(), tally))
    futs = [ex.submit(WP.fold_task, s) for s in specs]
    return ex, futs


def _run_folds_parallel(strategy, master, date_from, date_to, arrays_to_send, cost_pts,
                        session, space, dp, pkeys, seed, n_trials, min_trades, fold_specs,
                        workers, progress_cb, n_total, warm_days=0, on_row=None, done0=0):
    """Drive wf_pool: one process per fold up to `workers`. Rows come back in fold order.
    Progress (board 499): the trials finished so far in ALL folds, read every _WF_TALLY_S from
    the shared array the workers count in, so a stage of hours moves between two finished folds.
    `done0` = trials of folds reused from an earlier run. Counting touches no number of a fold.

    Windows spawn note (2026-09-14). Starting a worker hands it its bootstrap data over a
    pipe (multiprocessing.reduction.dump, stdlib) with no timeout of its own. Observed on
    the owner's PC: with the live runner fleet (5+ processes) saturating the machine, the
    OS was slow enough scheduling the brand-new child that this write blocked the parent
    forever — 0% CPU, no exception, nothing for a `try` to catch. That is a gap in
    concurrent.futures/multiprocessing on Windows under heavy contention, not a defect in
    the fold logic itself (folds are still bit-identical to the sequential loop, and
    GitHub Actions forks and never hits this — ~98s for the whole suite every time).
    _WF_POOL_BOOT_TIMEOUT_S bounds ONLY the pool-creation + submit step, run on a daemon
    thread so a stall raises TimeoutError instead of hanging; run_auto already catches any
    exception out of this function and reruns the folds in-line (see the comment above its
    call site), so the caller still gets correct, identical rows, just not the parallel
    speedup for that call. See tests/test_wf_parallel.py::
    test_parallel_pool_boot_timeout_falls_back_to_sequential.
    """
    from concurrent.futures import FIRST_COMPLETED, wait
    nproc = max(1, min(int(workers), len(fold_specs)))
    specs = [(f, s0, s1, t0, t1, space, dp, pkeys, seed, n_trials, min_trades,
              int(warm_days or 0))
             for (f, s0, s1, t0, t1) in fold_specs]

    tally = None
    if progress_cb:
        try:
            from multiprocessing.sharedctypes import RawArray
            tally = RawArray("i", max(s[0] for s in specs) + 1)
        except Exception:
            tally = None                 # progress per finished fold only, as before

    boot = {}
    abandoned = threading.Event()
    from . import rolls as _R
    asked = _R.asked_settings()      # read here: the boot thread below does not see this thread's one_method

    def _boot():
        try:
            with _R.one_method(asked):
                ex, futs = _boot_wf_pool(specs, nproc, strategy, master, date_from, date_to,
                                         arrays_to_send, cost_pts, session,
                                         int(warm_days or 0), tally=tally)
        except BaseException as exc:
            boot["error"] = exc
            return
        if abandoned.is_set():
            ex.shutdown(wait=False, cancel_futures=True)   # caller already gave up
            return
        boot["ex"], boot["futs"] = ex, futs

    t = threading.Thread(target=_boot, name="wf-pool-boot", daemon=True)
    t.start()
    t.join(_WF_POOL_BOOT_TIMEOUT_S)
    if t.is_alive():
        abandoned.set()
        raise TimeoutError(
            "walk-forward pool: starting %d worker process(es) did not complete within "
            "%.0fs (Windows spawn handshake stalled -- usually OS scheduling contention, "
            "e.g. the runner fleet saturating the machine)" % (nproc, _WF_POOL_BOOT_TIMEOUT_S))
    if "error" in boot:
        raise boot["error"]
    ex, futs = boot["ex"], boot["futs"]

    rows = {}
    told = -1
    left = set(futs)
    with ex:
        try:
            while left:
                ready, left = wait(left, timeout=_WF_TALLY_S if progress_cb else None,
                                   return_when=FIRST_COMPLETED)
                for fut in ready:
                    res = fut.result()
                    f, row = res[0], res[1]
                    if len(res) > 2:
                        # W46: the worker's failed cache writes / None backtests for this fold
                        # (its own process counters never reach this one otherwise)
                        TC.merge_health(res[2])
                    rows[f] = row
                    if on_row:
                        on_row(f, row)
                if progress_cb:
                    done = int(done0) + sum(
                        n_trials if s[0] in rows else
                        (min(n_trials, max(0, tally[s[0]])) if tally is not None else 0)
                        for s in specs)
                    # called on every round, also when the count stands still: the runner's
                    # STOP / PAUSE check lives in this callback
                    told = max(told, min(done, n_total))
                    progress_cb(told, n_total)
        except BaseException:
            # a web STOP arrives as an exception out of progress_cb, a worker's own
            # failure (an out-of-memory fold included) out of fut.result(): cancel what
            # has not started AND end the folds still running, instead of draining the
            # pool on context exit or leaving them computing next to the caller's re-run
            _stop_pool(ex)
            raise
    return [rows.get(f) for (f, *_r) in fold_specs]


def _stop_pool(ex):
    """Cancel the folds that have not started and TERMINATE the worker processes still
    running one (W46 review). shutdown(wait=False, cancel_futures=True) alone only cancels
    queued folds: the running ones kept computing - each holding its own copy of the
    master - after the caller had already moved on to its in-line re-run, or to the next
    job. The process list is read BEFORE shutdown, which clears it. Best effort: a pool
    that is already gone is fine."""
    try:
        procs = list(dict(getattr(ex, "_processes", None) or {}).values())   # one C-level copy
    except Exception:
        procs = []
    try:
        ex.shutdown(wait=False, cancel_futures=True)
    except Exception:
        pass
    for p in procs:
        try:
            if p.is_alive():
                p.terminate()
        except Exception:
            pass
    for p in procs:
        try:
            p.join(5)
        except Exception:
            pass


def run_auto(strategy, **kw):
    """Smart search (the body is _run_auto_search below; its docstring has the contract).
    RESUME (owner 10-31, augur_engine/resume_ckpt): a call whose exact arguments, strategy,
    master file and engine code already finished once returns that saved result, and a
    walk-forward call reuses each fold that finished before a shutdown. AUGUR_RESUME=0 = off."""
    from . import resume_ckpt as RC
    key = RC.call_key(strategy, kw)
    if key:
        hit = RC.load(key, "result")
        if hit is not None:
            print("[resume] %s %s: reusing the saved result (%s) - nothing re-run"
                  % (kw.get("method", "single"), kw.get("wf_mode", ""), key[:8]))
            cb = kw.get("progress_cb")
            if cb:
                cb(100, 100)
            return hit
    prev = RC.current()
    RC.set_current(key)
    try:
        out = _run_auto_search(strategy, **kw)
    finally:
        RC.set_current(prev)
    if key and out:
        RC.save(key, "result", out)
    return out


def _run_auto_search(strategy, *, instrument=None, timeframe="5m", session="rth", source=None,
             master=None, arrays=None, cost_pts=0.0, min_trades=30, n_trials=200,
             top_n=10, method="single", oos=True, wf_folds=0, seed=42,
             compute_dsr=False, mc_sims=0, progress_cb=None, years=None,
             compute_regime=False, compute_neighbors=False, compute_pills=False,
             compute_context=False,
             date_from=None, date_to=None, wf_mode="anchored",
             auto_expand=True, auto_expand_max_rounds=2, auto_expand_max_global_rounds=6,
             compute_surrogate=False,
             auto_steer=False, steer_seed_frac=0.4, steer_batch_frac=0.15,
             steer_method="gp", workers=1, warm_days=0, keep_oos_detail=False, wf_cut="bar",
             also_try=None, keep_tried=False):
    """Smart search. Returns the same shape as run_grid plus OOS columns.

    also_try (board 414, run #269): settings an earlier round of the same Auto-Validate already tried. They are played
    AFTER this search, so its own draws do not move, rank with the rest, and the luck line (DSR) counts the different
    settings of both rounds - also one that has too few trades here. Single split only.
    keep_tried: the result carries `_tried`, the settings this search recorded; validate takes it out again.

    keep_oos_detail (owner item 51): False (the default) leaves every result exactly as before.
    True also carries each walk-forward fold's transient `_oos_side` / `_oos_px` / `_oos_pnlf`
    into its `top` row - validate's valued daily drawdown (stretch_dd) reads them and pops them
    before the doc is built, like the other `_oos_*` arrays.

    wf_cut (12-27): "session" starts every walk-forward test slice at a trading day's first bar
    (wf_fold_specs); "bar", the default, cuts by bar count as every run before it did. The result
    says which one was used ("wf_cut").

    workers (2026-09-08): walk-forward folds run in this many processes (see
    augur_engine.wf_pool). 1 = the in-line loop. Results are identical either way;
    only wall-clock changes. Ignored by method="single".

    warm_days (2026-09-20, RESEARCH.md item 7): warm up every SCORED out-of-sample
    stretch — each walk-forward fold's test leg, and the single-split run's 25% leg —
    over this many earlier trading sessions, keeping only the trades that ENTER inside
    the stretch. 0 (the default) is the old behaviour, bit for bit. Training windows
    are NOT touched: an anchored fold already trains from bar 0, and warming a rolling
    fold's training window would change which config is picked, which is a separate
    question. See WARM_DAYS above for why 300 and what it cost.

    compute_context (default True): TRADE CONTEXT (augur_engine.context) — see
    run_grid's docstring; identical contract here, on the same winner trade list
    regime_report uses.

    method="single" or "walkforward". Returns {mode,n_combos,n_valid,top[...],
    best_params,best,bars,master,(equity/mc/dsr)} where each top row carries
    oos_pnl/oos_trades/oos_pf (single) or fold/test_bars/oos_* (walkforward).

    auto_expand (default True, non-WF runs only): AUTO-EXPAND-AND-RESAMPLE — when the
    boundary-peak detector (analytics._pdp_boundary_flags, via plateau_pick) finds a
    NUMERIC knob pinned at its tested-range edge and still rising, widen that knob's
    range and sample more, repeating until the curve tapers to an interior peak or a
    safety cap trips (see _auto_expand_search / _expand_range). ITERATIVE coordinate-
    descent (owner request #30): every round re-checks ALL params, not just the
    initially-flagged ones — a param that only becomes edge-pinned AFTER another
    param's range is widened (an "unlock") is picked up and chased too, as
    `emerged=True`. Two caps bound the search: `auto_expand_max_rounds` (default 2)
    — how many times any ONE param may be widened — and `auto_expand_max_global_rounds`
    (default 6) — the outer loop's cap on total coordinate-descent rounds (guards
    against params unlocking each other forever). Once a param finalizes (tapers or
    caps out) it is never re-chased again this run (see _auto_expand_search's
    no-re-add policy). Fully additive + scoped to plateau_pick only — best/top/DSR/
    MC/regime/neighbors/pills always key off the ORIGINAL (unexpanded) sample.
    Set auto_expand=False to reproduce the pre-expansion behavior byte-for-byte.
    INTERACTION-AWARE EXPANSION (P3, docs/SURROGATE_DISCOVERY_DESIGN.md §7,
    owner-approved 2026-07-19): every round ALSO fits a small RandomForest +
    Friedman-H-style pair-strength scan (analytics.interaction_pairs) over the
    merged records-so-far and, for any strong pair (X, Y), checks Y's curve
    CONDITIONAL on the top/bottom tercile of X's values (analytics.
    conditional_boundary_flags) — so a knob whose own 1-D/marginal curve looks
    perfectly fine still gets widened when the JOINT surface shows its optimum
    escaping the tested range at extreme values of a strong partner knob. Such
    params carry `emerged=True` too (P3 unlocks ride the same "starts expanding
    next round" mechanics as an ordinary emerged param) plus `via="interaction"`,
    `partner`, `slice:'high'|'low'` on their log entry. The ordinary 1-D
    re-emergence check always runs first each round, so P3 is a no-op whenever
    the plain detector would have caught the param anyway — it only ever adds
    knobs the marginal view was hiding. Both P3 helpers are wrapped in their own
    try/except (never raise) — an interaction-scan failure degrades to nothing
    happening, never to a broken run.
    When it fires, `out["auto_expand"]` lists one entry per every param that ever
    entered the chase (initial-flag or emerged): {param, orig_range:[min,max],
    final_range:[min,max], rounds, tapered:bool, emerged:bool, via, partner,
    slice, final_peak_value, note} — `via`/`partner`/`slice` are None except on a
    P3 interaction unlock. `out["auto_expand_summary"]` carries
    {global_rounds_used, n_params_expanded, n_emerged, n_interaction_unlocks,
    converged:bool} — converged is True iff the joint surface fully stabilized
    (nothing left rising) before max_global_rounds; n_interaction_unlocks (P3) is
    the subset of n_emerged activated via the interaction-conditional check
    (0 when no pair ever cleared the strength bar).

    compute_surrogate (default False, non-WF runs only): opt-in MULTI-SURROGATE
    BAKE-OFF READ-OUT (#31 P1, docs/SURROGATE_DISCOVERY_DESIGN.md) — fits several
    models (quadratic response surface, Random Forest, XGBoost, Gaussian Process)
    to the SAME configs the random sampler already evaluated, cross-validates each,
    reads the best one's joint optimum + 2-way interactions, and ground-truths every
    model's proposed optimum with a real backtest on this run's own IS window. NO
    steering (P2) — the sampler above is completely untouched either way. Attaches
    `out["surrogate"]` (see augur_engine.surrogate.surrogate_bakeoff's docstring for
    the schema) or `{"error": ...}` if the bake-off itself failed — never raises.

    auto_steer (default False, non-WF runs only): P2 STEERING (#36,
    docs/SURROGATE_DISCOVERY_DESIGN.md §5/§7) — makes the ML surrogate AIM the
    search instead of only reading it out afterward (P1/`compute_surrogate` above).
    Off by default; the plain `_RandomSampler` loop above is what runs otherwise,
    byte-identical to before. When True, the single-split search loop spends its
    budget in two phases instead of one:
      1. SEED   — the first `steer_seed_frac` (default 0.4) of `n_trials`, sampled
                  and evaluated EXACTLY as the always-random path does.
      2. STEER  — repeat: fit `augur_engine.surrogate.propose_candidates` on every
                  record evaluated so far (seed + prior steered batches) and ask it
                  for a batch of `ceil(steer_batch_frac * n_trials)` (default 0.15)
                  GP-proposed configs (Upper-Confidence-Bound acquisition — exploit
                  predicted-high-PnL regions AND explore where the GP is still
                  uncertain); evaluate each with the SAME `_ev(0, ksplit, ...)` +
                  min_trades + seen-dedupe gate every random trial goes through, and
                  append to `records` just like any other point. If `propose_candidates`
                  returns nothing (too few points yet, or the GP fit itself failed —
                  wrapped in try/except so a steering failure can never kill the run),
                  that batch falls back to plain random sampling instead. Repeats
                  until `n_trials` total evaluations (seed + steered + fallback) have
                  been spent — same total trial budget as the non-steered path.
    Steered/fallback records are ORDINARY records — ranking, plateau/auto-expand,
    the surrogate P1 read-out, and every downstream analytic work on them unchanged.
    When `auto_steer` is True, `out["steering"] = {"used": True, "seed_trials": int,
    "steered_trials": int, "fallback_random": int}` is attached; absent when False.
    """
    # W46 review: any EngineOutOfMemory raised from here on - even one a broad handler
    #   below swallowed - re-raises before this call returns (raise_if_oom_since).
    _oom0 = oom_mark()
    path = _resolve(strategy) if isinstance(strategy, str) else None
    mod = load_strategy(strategy) if isinstance(strategy, str) else strategy
    dp = getattr(mod, "DEFAULT_PARAMS", {}) or {}
    space = _auto_space_from_params(dp)
    if not space:
        raise ValueError("strategy exposes no tunable DEFAULT_PARAMS for auto search")
    pkeys = list(space.keys())

    _arrays_supplied = arrays is not None
    if arrays is None:
        if master is None:
            master = find_master(instrument, timeframe, session, source)
            if master is None:
                raise ValueError(f"no master for {instrument} {timeframe} {session} {source}")
        arrays = load_master_arrays(master, date_from=date_from, date_to=date_to)
    O, H, L, C = arrays["open"], arrays["high"], arrays["low"], arrays["close"]
    V, did = arrays.get("volume"), arrays.get("day_id")
    IDX = arrays.get("index")
    # item 51 (keep_oos_detail only): the master's own closes, before any roll plan touches them, so
    #   each fold row can carry a fingerprint of the bars its trades were made on (_oos_cfp)
    _dd_raw_close = C if keep_oos_detail else None

    fn = mod.run_backtest
    sp = inspect.signature(fn).parameters
    # ENGINE ROLL GUARD (2026-10-08): the champion re-runs and report panels below call the strategy
    # directly - they see the same planned arrays as the selection (make_slice_evaluator re-plans
    # them as a no-op) and run inside the same roll context. A full-series grid is right for slice
    # calls too: seam_days maps each session by its own timestamps.
    from . import rolls as _R
    if arrays.get("meta") is None and isinstance(master, dict):
        arrays = dict(arrays, meta=master)
    _rplan = _R.plan_for(mod, arrays, getattr(mod, "__file__", None), {})
    arrays = _R.apply_plan(arrays, _rplan)
    O, H, L, C = arrays["open"], arrays["high"], arrays["low"], arrays["close"]
    # MAE / MFE IN RAW PRICES (owner note on run 590, 2026-12-13: 2C read STOP 3847p). A roll-adjusted plan
    #   re-prices every trade's entry to the RAW contract price (rolls.bind -> reprice_result), so excursions must
    #   be measured on the RAW highs / lows too - measured on the adjusted ones each trade carried the whole
    #   roll gap (3,700 NQ points in 2010, 0 today). raw_view returns the arrays untouched when nothing is adjusted.
    #   Sx keeps a contract switch a trade was held over out of its excursion (12-24).
    Hx, Lx, Sx = _R.trade_prices(arrays)
    fn = _R.bind(fn, _rplan["ctx_root"], _rplan["times"], _rplan["tf"],
                 strategy=getattr(mod, "__file__", None), plan=_rplan)
    has_kw = any(p.kind == p.VAR_KEYWORD for p in sp.values())
    pass_vol = V is not None and (has_kw or "volumes" in sp)
    pass_day = did is not None and (has_kw or "day_id" in sp)
    # Bar timestamps — mirror engine.run_backtest: only strategies that declare
    # `index` get it (TTIBS/REPLAY need real dates; without this they return None
    # on every trial and the whole search degenerates to 0 valid configs).
    pass_idx = IDX is not None and "index" in sp

    # Factored into module-level `make_slice_evaluator` (#88) so validate.py's OOS-topK
    # candidate selection can score arbitrary fixed configs via the IDENTICAL kwarg-
    # detection + cost-apply path this search loop already goes through. keep_trades=True
    # retains the per-trade list on the result (for OOS distributions); otherwise trades
    # are dropped to keep results light.
    # PR1 trial cache (docs/INCREMENTAL_BACKTEST_REUSE.md): ctx built ONCE here covers
    # every use of `_ev` below — single-split, walk-forward folds, auto-expand
    # resamples, and P2 steering all call this SAME closure, so wiring it once here
    # is sufficient (no separate wiring needed at any of those call sites).
    _cache_ctx = None
    if TC.is_enabled():
        _cache_ctx = TC.build_ctx(mod, arrays, cost_pts=cost_pts, session=session,
                                  date_from=date_from, date_to=date_to, master=master)
    _warm_days = int(warm_days or 0)
    _warm = _warm_days > 0
    _ev = make_slice_evaluator(mod, arrays, cost_pts, cache_ctx=_cache_ctx,
                               warm_days=_warm_days)

    n = len(C)
    oos_on = bool(oos) and n >= 200
    records = []   # each: {**params, **metrics, oos_*...}
    steer_info = None   # set only by the non-WF branch when auto_steer=True (#36)

    if wf_cut not in WF_CUTS:
        raise ValueError("wf_cut must be one of %s, not %r" % (", ".join(WF_CUTS), wf_cut))
    if method == "walkforward" and oos_on and n >= 4000:
        # ── Walk-forward: anchored (expanding IS from 0) or rolling (fixed-length
        #    IS window of `init` bars that slides forward — more regime-honest). ──
        rolling = str(wf_mode).lower() == "rolling"
        fold_specs = wf_fold_specs(n, wf_folds, rolling, IDX if wf_cut == "session" else None)
        _cut_used = wf_cut_used(fold_specs, IDX) if wf_cut == "session" else "bar"
        n_folds = len(fold_specs)
        n_total = n_trials * n_folds
        # RESUME: folds that finished before a shutdown come back from disk; only the rest run
        from . import resume_ckpt as _RC
        _rkey = _RC.current()
        _saved = {}
        for _spec in fold_specs:
            _hit = _RC.load(_rkey, "fold%d" % _spec[0]) if _rkey else None
            if _hit is not None:
                _saved[_spec[0]] = _hit[0]
        _all_specs = fold_specs
        if _saved:
            print("[resume] walk-forward %s: %d of %d folds reused from the last run (%s)"
                  % (wf_mode, len(_saved), n_folds, _rkey[:8]))
            fold_specs = [s for s in fold_specs if s[0] not in _saved]

        def _keep_fold(f, row):
            if _rkey:
                _RC.save(_rkey, "fold%d" % f, (row,))
        # ── PARALLEL FOLDS (2026-09-08, augur_engine.wf_pool) ──────────────────────
        #   Each fold is its own process when workers > 1. Same _wf_fold_row as the
        #   loop below, so the rows are identical; only the wall-clock differs. Any
        #   pool failure falls back to the loop. A web STOP (raised by progress_cb)
        #   is NOT an Exception and passes straight through.
        _rows = None
        if int(workers or 1) > 1 and len(fold_specs) > 1 and isinstance(strategy, str):
            try:
                _rows = _run_folds_parallel(
                    strategy, master, date_from, date_to,
                    arrays if _arrays_supplied else None, cost_pts, session,
                    space, dp, pkeys, seed, n_trials, min_trades, fold_specs,
                    int(workers), progress_cb, n_total, warm_days=_warm_days,
                    on_row=_keep_fold, done0=n_trials * len(_saved))
            except Exception as _pe:
                if isinstance(_pe, EngineOutOfMemory):
                    # W46 review: a worker that ran out of memory after every retry. Its
                    #   pool is already stopped (_stop_pool), so the in-line re-run below
                    #   holds ONE copy of the data instead of one per worker; the folds the
                    #   workers finished replay from the trial cache. If memory is still
                    #   short there, that run raises EngineOutOfMemory and the job stops.
                    print(f"[wf] a fold worker ran out of memory ({_pe}) - its pool was "
                          f"stopped; re-running the folds in-line in this one process")
                else:
                    print(f"[wf] parallel folds failed ({type(_pe).__name__}: {_pe}) - "
                          f"running the folds in-line instead")
                _rows = None
        if _rows is not None:
            records.extend(r for r in _rows if r)
        else:
            _done = [n_trials * len(_saved)]

            def _tick(_i):
                _done[0] += 1
                if progress_cb:
                    progress_cb(_done[0], n_total)
            for (f, tr_start, tr_end, te_s, te_e) in fold_specs:
                row = _wf_fold_row(_ev, Hx, Lx, space, dp, pkeys, seed, n_trials, min_trades,
                                   cost_pts, f, tr_start, tr_end, te_s, te_e, tick=_tick,
                                   index=IDX, warm=_warm, steps=Sx)
                _keep_fold(f, row)
                if row is not None:
                    records.append(row)
        if _saved:
            # fold order as before: saved + new rows re-sorted on the fold number
            _new = {r.get("fold"): r for r in records}
            records[:] = []
            for (_f, *_r) in _all_specs:
                r = _saved.get(_f) if _f in _saved else _new.get(_f + 1)
                if r:
                    records.append(r)
        if progress_cb:
            progress_cb(n_total, n_total)
        is_wf = True
    else:
        # ── Single 75/25 split (or no-OOS) ────────────────────────────────
        samp = _RandomSampler(space, seed=seed)
        ksplit = int(n * OOS_SPLIT) if oos_on else n
        seen = set()

        def _eval_one(pe):
            """Evaluate one config on the IS window; append+dedupe into
            records/seen exactly like the plain random loop always has. Shared
            by both the always-random path and the P2 steering path below so
            the two can never drift apart in gating/dedupe semantics."""
            m = _ev(0, ksplit, pe)
            if m and m.get("num_trades", 0) >= min_trades:
                sig = tuple(sorted(pe.items()))
                if sig not in seen:
                    seen.add(sig)
                    records.append({**pe, **m})

        if auto_steer:
            # P2 STEERING (#36, docs/SURROGATE_DISCOVERY_DESIGN.md §5/§7) — spend
            # the first `steer_seed_frac` of the budget exactly as random search
            # always has, then let the GP surrogate (augur_engine.surrogate.
            # propose_candidates) AIM the remaining batches via UCB acquisition,
            # falling back to random whenever it has nothing to propose. Total
            # evaluations spent == n_trials, same budget as the non-steered path.
            n_seed = max(1, min(n_trials, int(round(steer_seed_frac * n_trials))))
            batch_n = max(1, int(math.ceil(steer_batch_frac * n_trials)))
            fallback_random = 0
            done = 0
            for _ in range(n_seed):
                pe = _collapse(samp.ask(), dp)
                _eval_one(pe)
                done += 1
                if progress_cb:
                    progress_cb(done, n_trials)
            while done < n_trials:
                batch = min(batch_n, n_trials - done)
                proposals = []
                try:
                    # steer_method (#79): 'gp' = GP + Upper-Confidence-Bound (the 2-family
                    # A/B champion, default); 'tpe' = the dependency-free TPE-lite
                    # (good-vs-rest density ratio); 'qrf' = Quantile Regression Forest
                    # (tree-native quantile uncertainty, same UCB shape as the GP).
                    # Same contract, same random fallback for all three.
                    from .surrogate import (propose_candidates, propose_candidates_tpe,
                                            propose_candidates_qrf)
                    _proposer = {"tpe": propose_candidates_tpe,
                                 "qrf": propose_candidates_qrf}.get(steer_method, propose_candidates)
                    proposals = _proposer(records, pkeys, dp, space,
                                          n_propose=batch, seed=int(seed) + done)
                except Exception:
                    proposals = []
                if not proposals:
                    # nothing proposed (too few points yet, GP fit failed, or the
                    # pool was exhausted) — fall back to plain random for this
                    # whole batch, exactly the guardrail the design doc requires
                    # (a steering failure must never kill/shrink a run's budget).
                    fallback_random += batch
                    for _ in range(batch):
                        pe = _collapse(samp.ask(), dp)
                        _eval_one(pe)
                        done += 1
                        if progress_cb:
                            progress_cb(done, n_trials)
                else:
                    for pe0 in proposals:
                        pe = _collapse(dict(pe0), dp)
                        _eval_one(pe)
                        done += 1
                        if progress_cb:
                            progress_cb(done, n_trials)
                        if done >= n_trials:
                            break
            steer_info = {"used": True, "method": steer_method, "seed_trials": n_seed,
                         "steered_trials": max(0, n_trials - n_seed - fallback_random),
                         "fallback_random": fallback_random}
        else:
            for i in range(n_trials):
                pe = _collapse(samp.ask(), dp)
                _eval_one(pe)
                if progress_cb:
                    progress_cb(i + 1, n_trials)
        for pe in also_try or ():
            if tuple(sorted(pe.items())) not in seen:
                _eval_one(dict(pe))
        if oos_on:
            for rec in records:
                pp = {k: rec[k] for k in pkeys if k in rec}
                om = _ev(ksplit, n, pp, warm=_warm)
                rec["oos_pnl"] = float(om["total_pnl"]) if om else 0.0
                rec["oos_trades"] = int(om["num_trades"]) if om else 0
                rec["oos_pf"] = float(om.get("profit_factor", 0)) if om else 0.0
                rec["oos_wins"] = int(om.get("wins", 0) or 0) if om else 0
                rec["oos_win_rate"] = float(om.get("win_rate", 0) or 0) if om else 0.0
        is_wf = False

    if not records:
        raise_if_oom_since(_oom0)
        _out0 = {"mode": method, "n_combos": n_trials * (1 if not is_wf else 1),
                "n_valid": 0, "top": [], "best_params": None, "best": None,
                "bars": int(n), "master": (arrays.get("meta") or {}).get("name"),
                "no_results": True}
        if steer_info is not None:
            _out0["steering"] = steer_info
        return _out0

    # ── Rank ────────────────────────────────────────────────────────────────
    if is_wf:
        # Keep fold order; headline = last fold's champion (most recent re-optimize).
        ranked = records
        best = records[-1]
    else:
        # Realism-gated headline (enough wins AND losses, capped rate/PF) ranked
        # above the rest, then by total PnL — a few-loss PF mirage can't headline.
        ranked = sorted(records, key=lambda r: (1 if _is_real(r, n) else 0,
                                                float(r.get("total_pnl", 0) or 0)),
                        reverse=True)
        best = ranked[0]

    top = []
    for r in ranked[:top_n]:
        row = {k: r.get(k) for k in pkeys if k in r}
        row.update({k: r.get(k) for k in _METRIC_KEYS if k in r})
        for k in ("oos_pnl", "oos_trades", "oos_pf", "oos_wins", "oos_win_rate",
                  "fold", "test_bars", "train_bars", "oos_from", "oos_to",
                  "test_start", "test_end", "test_start_ts", "test_end_ts",
                  "_oos_pnls", "_oos_mae", "_oos_mfe", "_oos_won", "_oos_ei", "_oos_xi"):
            if k in r:
                row[k] = r[k]
        if keep_oos_detail:                          # item 51: validate asks, and pops them again
            for k in ("_oos_side", "_oos_px", "_oos_pnlf"):
                if k in r:
                    row[k] = r[k]
            # the fingerprint of the fold's test-slice closes: validate refuses to value the chain on
            #   a gate-stage load whose closes differ (a master restated mid-validate). Own try.
            try:
                _a, _b = int(r["test_start"]), int(r["test_end"])
                if _dd_raw_close is not None and 0 <= _a < _b <= len(_dd_raw_close):
                    from .stretch_dd import close_fp as _cfp
                    row["_oos_cfp"] = _cfp(_dd_raw_close[_a:_b])
            except Exception:
                row.pop("_oos_cfp", None)
        top.append(row)

    out = {"mode": method, "n_combos": (n_trials if not is_wf else n_trials),
           "n_valid": len(records), "top": top,
           "best_params": {k: best.get(k) for k in pkeys if k in best},
           "best": {k: best.get(k) for k in _METRIC_KEYS if k in best},
           "bars": int(n), "master": (arrays.get("meta") or {}).get("name"),
           "wf": is_wf}
    if is_wf:
        out["wf_cut"] = _cut_used
    if keep_tried:
        out["_tried"] = [{k: r[k] for k in pkeys if k in r} for r in records]
    if steer_info is not None:   # P2 steering (#36) — only ever set by the non-WF branch
        out["steering"] = steer_info
    if not is_wf:   # config-PnL spread + param points for distribution / scatter / heatmap
        out["dist"] = downsample_pnls([r.get("total_pnl", 0) for r in records])
        # pnl AND dd per config (dd = drawdown magnitude, engine pts) so the web's param
        # charts can plot risk metrics too (ORB.md item L); MAR derived client-side.
        _pts_full = [dict({k: r.get(k) for k in pkeys}, pnl=round(float(r.get("total_pnl", 0) or 0), 1),
                          dd=round(abs(float(r.get("max_drawdown", 0) or 0)), 1))
                     for r in records]
        out["points"] = downsample_points(_pts_full)
        _rel = relationship_scores(_pts_full)   # Pearson / MI / PPS per param vs PnL (ROADMAP #24)
        if _rel:
            out["relationship"] = _rel
        # 3C.1 PDP-plateau pick on the sampler's evaluated configs (ROADMAP #24a)
        _pp = pdp_plateau(_pts_full)
        _plateau_records = records
        if _pp:
            # AUTO-EXPAND-AND-RESAMPLE: a truncated search (edge-pinned + still rising
            # NUMERIC knob) gets its range widened and re-sampled instead of just
            # flagged. Scoped to plateau_pick alone — see _auto_expand_search's
            # docstring for why best/top/DSR/MC/etc. never see the expansion records.
            if auto_expand and _pp.get("search_truncated"):
                _epp, _elog, _erecs, _esummary = _auto_expand_search(
                    records, seen, pkeys, space, dp, _ev, ksplit, min_trades,
                    seed, n_trials, _pp["boundary_flags"],
                    max_rounds=auto_expand_max_rounds,
                    max_global_rounds=auto_expand_max_global_rounds)
                if _elog:
                    out["auto_expand"] = _elog
                    out["auto_expand_summary"] = _esummary
                    if _epp:
                        _pp = _epp
                        _plateau_records = _erecs
                        # The CHARTS must show the widened search too: rebuild the
                        # per-config points (2B/2C/2H/2I/2J) and the param-relationship
                        # scores from the merged records, so the taper past the original
                        # range is actually drawn instead of ending at the old edge.
                        # Selection outputs (best/top/DSR/MC) still never see these.
                        _pts_full = [dict({k: r.get(k) for k in pkeys},
                                          pnl=round(float(r.get("total_pnl", 0) or 0), 1),
                                          dd=round(abs(float(r.get("max_drawdown", 0) or 0)), 1))
                                     for r in _plateau_records]
                        out["points"] = downsample_points(_pts_full)
                        out["dist"] = downsample_pnls([r.get("total_pnl", 0) for r in _plateau_records])   # §7.10: dist follows the FINAL record set (was left at the pre-expansion sample)
                        _rel2 = relationship_scores(_pts_full)
                        if _rel2:
                            out["relationship"] = _rel2
            _pi = _pp.pop("index")
            _prow = _plateau_records[_pi]
            _bp = {k: best.get(k) for k in pkeys if k in best}
            out["plateau_pick"] = {
                "params": {k: _prow.get(k) for k in pkeys},
                "metrics": {k: _prow.get(k) for k in _METRIC_KEYS if k in _prow},
                "score": _pp["score"], "argmax_score": _pp["argmax_score"],
                "curves": _pp["curves"],
                # boundary-peak detector (3C.1b): flags knobs whose optimum is pinned
                # at the tested-range edge and still rising → search was truncated.
                # Reflects the FINAL (post-expansion) surface when auto_expand fired.
                "boundary_flags": _pp["boundary_flags"],
                "search_truncated": _pp["search_truncated"],
                "same_as_best": bool({k: _prow.get(k) for k in pkeys} == _bp),
            }
        out["n_evaluated"] = len(_plateau_records)   # §7.10: true recorded-config count (n_combos is an estimate)

        # Multi-surrogate bake-off READ-OUT (#31 P1, docs/SURROGATE_DISCOVERY_DESIGN.md).
        # Opt-in (default False) until reviewed. Fits the bake-off to the SAME configs
        # the search already evaluated (`_pts_full` — includes auto-expand resamples
        # when the range was widened, so the models see the full explored space) — no
        # steering (P2), the sampler itself is untouched. `ground_truth_fn` reuses the
        # exact IS evaluator every sampled point already went through (_ev(0, ksplit,
        # ...), same costs applied) — never a new/different backtest path. A surrogate
        # failure must never kill the run, hence the blanket try/except.
        if compute_surrogate:
            try:
                from .surrogate import surrogate_bakeoff

                # #80: build the IN-SAMPLE equity curve for a config the SAME way the winner
                #   curve (out["equity"]) is built — direct fn call on [0:ksplit], per-trade
                #   net pts cumulated, downsampled to <=80 pts. Lets 2L overlay each model
                #   pick as its own curve (the models were scored on this same window).
                def _is_curve_compute(params, cap):
                    """(curve or None, clean) - `clean` is False only when the backtest
                    raised, so a crash is never cached as "no trades"."""
                    ex = {}
                    if pass_vol:
                        ex["volumes"] = V[0:ksplit]
                    if pass_day:
                        ex["day_id"] = did[0:ksplit]
                    if pass_idx:
                        ex["index"] = IDX[0:ksplit]
                    try:
                        mm = fn(O[0:ksplit], H[0:ksplit], L[0:ksplit], C[0:ksplit],
                                return_trades=True, **ex, **params)
                    except Exception:
                        return None, False
                    if not mm or not mm.get("trades"):
                        return None, True
                    _pn = [t[2] - cost_pts for t in mm["trades"]]
                    _cum, _s = [], 0.0
                    for _x in _pn:
                        _s += _x; _cum.append(_s)
                    if len(_cum) > cap:   # endpoint-pinned: last sample = the true final
                        _stp = (len(_cum) - 1) / (cap - 1)
                        _cum = [_cum[round(_i * _stp)] for _i in range(cap)]
                    return [round(float(_x), 1) for _x in _cum], True

                def _is_curve(params, cap=80):
                    # W46 review: one IS backtest per distinct model pick (+ the sampled
                    #   best) re-paid on every restart. Its whole output is this rounded
                    #   curve, so the curve itself is cached under its own tag (the window
                    #   is the key's own a=0, b=ksplit), the same way etop entries are.
                    key = None
                    if _cache_ctx is not None:
                        try:
                            if TC.is_enabled():
                                key = TC.make_key(_cache_ctx, params, 0, ksplit,
                                                  tag=f"iscurve:v1|cap={cap}")
                                cached = TC.get(key)
                                if isinstance(cached, dict) and "curve" in cached:
                                    TC.record_hit()
                                    return cached["curve"]
                                TC.record_miss()
                        except Exception:
                            key = None
                    cv, clean = _is_curve_compute(params, cap)
                    if key is not None and clean:
                        TC.put_safe(key, {"curve": cv}, _cache_ctx)
                    return cv

                def _surrogate_ground_truth(params):
                    # an out-of-memory pick is swallowed by the bake-off's own per-pick
                    # `except Exception`; once one happened, do not pay the next picks'
                    # retry waits too - fail them fast; the raise follows right after
                    raise_if_oom_since(_oom0)
                    _m = _ev(0, ksplit, params)
                    if isinstance(_m, dict):
                        _c = _is_curve(params)
                        if _c:
                            _m = dict(_m); _m["curve"] = _c
                    return _m

                _surr = surrogate_bakeoff(_pts_full, pkeys, dp,
                                         ground_truth_fn=_surrogate_ground_truth)
                raise_if_oom_since(_oom0)      # one pick ran out of memory -> stop the job
                if _surr is not None:
                    # search-best reference curve (the brute-force winner every model pick
                    #   is trying to beat), same window + builder as the model-pick curves.
                    try:
                        if best:
                            _sbc = _is_curve({k: best.get(k) for k in pkeys if k in best})
                            if _sbc:
                                _surr["sampled_best_curve"] = _sbc
                    except Exception:
                        pass
                    out["surrogate"] = _surr
            except EngineOutOfMemory:
                raise                       # W46: never an {"error": ...} card
            except Exception as _surr_e:
                out["surrogate"] = {"error": str(_surr_e)}

    # ── Regime report card + neighborhood robustness on the winner (opt-in) ──
    if (compute_regime or compute_neighbors) and best:
        bp0 = {k: best.get(k) for k in pkeys if k in best}

        def _eval_full(pp):
            ex = {}
            if pass_vol:
                ex["volumes"] = V
            if pass_day:
                ex["day_id"] = did
            if pass_idx:
                ex["index"] = IDX
            try:
                if cost_pts > 0:
                    m = fn(O, H, L, C, return_trades=True, **ex, **pp)
                    if m:
                        m = _apply_costs(m, cost_pts)
                    return m
                return fn(O, H, L, C, return_trades=True, **ex, **pp)
            except Exception:
                return None

        def _eval_full_metrics(pp):
            """`_eval_full` minus the trade list, read through the trial cache under its
            own "full:v1" tag (W46): neighborhood() reads only each result's truthiness and
            profit_factor, so the trades are dead weight there. A None (the backtest
            raised) is never cached. The regime card needs the trades and stays on
            `_eval_full` directly."""
            key = None
            if _cache_ctx is not None:
                try:
                    if TC.is_enabled():
                        key = TC.make_key(_cache_ctx, pp, 0, n, tag="full:v1")
                        cached = TC.get(key)
                        if cached is not None:
                            TC.record_hit()
                            return cached
                        TC.record_miss()
                except Exception:
                    key = None
            m = _eval_full(pp)
            if isinstance(m, dict):
                m = dict(m)
                m.pop("trades", None)
            if key is not None and isinstance(m, dict):
                TC.put_safe(key, m, _cache_ctx)
            return m

        if compute_regime:
            wm = _eval_full(bp0)
            idx = arrays.get("index")
            if wm and wm.get("trades") and idx is not None:
                # cost_pts=0.0, NOT cost_pts: `_eval_full` already ran these trades through
                #   _apply_costs, so t[2] is net. regime_report subtracts its cost_pts from
                #   every trade again - passing the run's cost here charged it twice and left
                #   every 1F bucket, its PF and the monthly grid n*cost below the headline
                #   total_pnl. regime_report keeps its gross-in contract; this caller is net-in.
                rr = regime_report(wm["trades"], idx, H, L, C, cost_pts=0.0)
                if rr:
                    out["regime"] = rr
        if compute_neighbors:
            # No discrete grid in auto search → derive ±1 candidates from each
            # numeric param's DEFAULT_PARAMS step around the winner value.
            vopts = {}
            for k in pkeys:
                meta = dp.get(k, {})
                if not isinstance(meta, dict) or meta.get("type") not in ("int", "float"):
                    continue
                bv = bp0.get(k)
                if bv is None:
                    continue
                step = meta.get("step") or (1 if meta.get("type") == "int" else 0)
                if not step:
                    continue
                lo, hi = meta.get("min"), meta.get("max")
                cand = sorted({bv,
                               (bv - step if lo is None else max(lo, bv - step)),
                               (bv + step if hi is None else min(hi, bv + step))})
                if len(cand) > 1:
                    vopts[k] = cand
            if vopts:
                nb = neighborhood(lambda pp: _eval_full_metrics(pp), bp0, vopts)
                if nb:
                    out["neighborhood"] = nb

    # ── TRADE CONTEXT (default ON, unlike compute_regime/compute_neighbors above):
    #    which prior-day market features (this run's own bars + VIX/yield curve
    #    when reachable) plausibly explain the winner's per-trade PnL —
    #    augur_engine.context. Own winner-trade fetch (mirrors the regime block
    #    just above) so it works even when compute_regime/compute_neighbors are
    #    both off; wrapped so a context failure can NEVER break the search. ──
    if best and compute_context:
        try:
            bp_ctx = {k: best.get(k) for k in pkeys if k in best}
            ex = {}
            if pass_vol:
                ex["volumes"] = V
            if pass_day:
                ex["day_id"] = did
            if pass_idx:
                ex["index"] = IDX
            wm_ctx = fn(O, H, L, C, return_trades=True, **ex, **bp_ctx)
            idx = arrays.get("index")
            if wm_ctx and wm_ctx.get("trades") and idx is not None:
                out["context"] = build_context(wm_ctx["trades"], idx, O, H, L, C,
                                               cost_pts=cost_pts)
        except Exception:
            out["context"] = None

    # ── Winner analytics (equity + MC + DSR), same as run_grid ──────────────
    if (compute_dsr or mc_sims) and best:
        if years is None:
            try:
                idx = arrays.get("index")
                years = max(0.1, (idx[-1] - idx[0]).days / 365.25)
            except Exception:
                years = 1.0
        bp = {k: best.get(k) for k in pkeys if k in best}

        def _net_pnls_status(pp, a=0, b=n):
            """(net per-trade pnls or None, clean) - `clean` is False only when the
            backtest RAISED, so a cache never records a crash as "this config has no
            trades"."""
            ex = {}
            if pass_vol:
                ex["volumes"] = V[a:b]
            if pass_day:
                ex["day_id"] = did[a:b]
            if pass_idx:
                ex["index"] = IDX[a:b]
            try:
                m = fn(O[a:b], H[a:b], L[a:b], C[a:b], return_trades=True, **ex, **pp)
            except Exception:
                return None, False
            if not m or not m.get("trades"):
                return None, True
            return [t[2] - cost_pts for t in m["trades"]], True

        def _net_pnls(pp, a=0, b=n):
            return _net_pnls_status(pp, a, b)[0]

        # ── TOP-CONFIG ENTRIES (W46, 2026-10-18). The equity overlay below and the DSR
        #    loop after it read only two things from each config's full-window trade list:
        #    its downsampled cumulative curve (cap 110, whole ints) and the annualised
        #    Sharpe of its net pnls over `years` - plus whether it had any trades at all.
        #    That entry is the smallest exact representation, so it is what gets cached
        #    (tag "etop:v1|..."; the window is the key's own a=0, b=n) instead of up to 400
        #    full-window backtests being re-paid on every restart of a long validate. ──
        _etop_tag = f"etop:v1|years={years!r}|cap=110|ndp=None|a=0|b={n}"

        def _etop_entry(pp):
            """(entry, clean) for one config; `clean` is False only when its backtest
            raised - such an entry is neither cached nor reused by the DSR loop, which
            then re-runs it exactly as it always re-ran a config with no pnl list."""
            key = None
            if _cache_ctx is not None:
                try:
                    if TC.is_enabled():
                        key = TC.make_key(_cache_ctx, pp, 0, n, tag=_etop_tag)
                        cached = TC.get(key)
                        if isinstance(cached, dict) and "empty" in cached:
                            TC.record_hit()
                            return cached, True
                        TC.record_miss()
                except Exception:
                    key = None
            pn, clean = _net_pnls_status(pp)
            if not pn:
                ent = {"empty": True, "cum": None, "sr": None}
            else:
                cc, ss = [], 0.0
                for x in pn:
                    ss += x; cc.append(ss)
                _sr = annualized_sr(pn, years)
                ent = {"empty": False,
                       "cum": downsample_curve(cc, cap=110, ndp=None),   # map, not nested array
                       "sr": (_sr["sr"] if _sr else None)}
            if key is not None and clean:
                TC.put_safe(key, ent, _cache_ctx)
            return ent, clean

        win_pnls = _net_pnls(bp)
        if win_pnls:
            cum, s = [], 0.0
            for x in win_pnls:
                s += x; cum.append(s)
            if len(cum) > 160:   # endpoint-pinned: last sample = the true final
                st = (len(cum) - 1) / 159
                cum = [cum[round(i * st)] for i in range(160)]
            out["equity"] = {"cum": [round(float(x), 1) for x in cum],
                             "final": round(float(s), 1), "n": len(win_pnls)}
            # Winner's per-trade PnL sample (downsampled) for the trade-PnL distribution curve.
            _wd = win_pnls
            if len(_wd) > 600:
                _ds = len(_wd) / 600
                _wd = [_wd[int(i * _ds)] for i in range(600)]
            # v73.222: cap raised 400 -> 600 to match mae_mfe, so the TOTAL slice of 2B/2C can pair $ with excursions.
            out["win_dist"] = [round(float(x), 2) for x in _wd]
            # v73.209: exact profit-concentration read on the FULL trade list - win_dist above is a
            #   stride sample (400 cap), so the web top-5-share read was inflated on big runs.
            _srt = sorted((float(x) for x in win_pnls), reverse=True)
            out["trade_conc"] = {"n": len(win_pnls), "net": round(float(sum(win_pnls)), 2),
                                 "top": [round(x, 2) for x in _srt[:10]]}
            try:    # MAE/MFE (rich 5-tuple trades only; None for legacy strategies)
                _exf = {}
                if pass_vol:
                    _exf["volumes"] = V
                if pass_day:
                    _exf["day_id"] = did
                if pass_idx:
                    _exf["index"] = IDX
                _wm = fn(O, H, L, C, return_trades=True, **_exf, **bp)
                if _wm and _wm.get("trades"):
                    _mm = mae_mfe(_wm["trades"], Hx, Lx, steps=Sx)
                    if _mm:
                        out["mae_mfe"] = _mm
            except Exception:
                pass
            _pn_cache = {}   # §7.10: shared with the DSR loop below so it never re-backtests
            if not is_wf:   # top-N equity overlay (robustness of the best configs)
                etop = []
                # §7.10: FULL population, not a top-50 sample — every RECORDED config
                # (search + auto-expand probes) gets a curve, work-capped by _ETOP_MAX.
                _pop = sorted(_plateau_records, key=lambda r: (1 if _is_real(r, n) else 0,
                                                                float(r.get("total_pnl", 0) or 0)),
                              reverse=True)
                _ETOP_MAX = 400   # work cap — each curve costs one backtest; monster grids must not add hours
                for r_ in _pop[:_ETOP_MAX]:   # top config equity curves for the TOP CONFIGS PNL overlay
                    pp = {k: r_.get(k) for k in pkeys if k in r_}
                    ent, _clean = _etop_entry(pp)
                    if _clean:                   # empty ones too: a re-run would be empty again
                        _pn_cache[id(r_)] = ent
                    if ent["empty"]:
                        continue
                    etop.append({"cum": list(ent["cum"])})   # map, not nested array
                import json as _j
                _sz = len(_j.dumps(etop))
                if _sz > 400_000:
                    etop = etop[:max(50, int(len(etop) * 400_000 / _sz))]
                out["equity_top"] = etop
                out["equity_top_cap"] = {"saved": len(etop), "tested": len(_pop)}
                if len(win_pnls) >= 16:   # PnL across 8 chronological windows
                    N = 8; sz = len(win_pnls) // N
                    out["stress"] = [round(float(sum(win_pnls[i*sz:(len(win_pnls) if i == N-1 else (i+1)*sz)])), 1)
                                     for i in range(N)]
            if mc_sims:
                out["mc"] = monte_carlo_drawdown(win_pnls, n_sims=int(mc_sims))
            if compute_dsr:
                srs = []
                # an earlier round's setting that has too few trades in this one was still a try
                _have = {tuple(sorted((k, r[k]) for k in pkeys if k in r)) for r in records} if also_try else set()
                _unrecorded = len({tuple(sorted(p.items())) for p in also_try or ()} - _have)
                for r in ranked[:40]:
                    pp = {k: r.get(k) for k in pkeys if k in r}
                    ent = _pn_cache.get(id(r)) or _etop_entry(pp)[0]
                    if not ent["empty"] and ent["sr"] is not None:
                        srs.append(ent["sr"])
                out["dsr"] = deflated_sharpe(annualized_sr(win_pnls, years), srs,
                                             len(records) + _unrecorded, years)
    # MAE/MFE always (cheap winner backtest) so AI-loop diagnostics get it too.
    if best and "mae_mfe" not in out:
        try:
            _bp = {k: best.get(k) for k in pkeys if k in best}
            _exf = {}
            if pass_vol:
                _exf["volumes"] = V
            if pass_day:
                _exf["day_id"] = did
            if pass_idx:
                _exf["index"] = IDX
            _wm = fn(O, H, L, C, return_trades=True, **_exf, **_bp)
            if _wm and _wm.get("trades"):
                _mm = mae_mfe(_wm["trades"], Hx, Lx, steps=Sx)
                if _mm:
                    out["mae_mfe"] = _mm
        except Exception:
            pass

    # ── Diagnostic 'pills' (opt-in) — the same informational robustness checks
    #    Auto-Validate runs, MINUS the lockbox-specific adversarial gate (Auto-Optimize
    #    has no lockbox). Attached as top-level result keys so the report renders them
    #    exactly like a validate run. Each pill self-guards; the block never fails a run. ──
    if compute_pills and best:
        try:
            from .analytics import run_pills, strategy_pnl_units
            _cbp = {k: best.get(k) for k in pkeys if k in best}
            _cexf = {}
            if pass_vol:
                _cexf["volumes"] = V
            if pass_day:
                _cexf["day_id"] = did
            if pass_idx:
                _cexf["index"] = IDX
            _ctrades = _csizes = None
            try:
                _cwm = fn(O, H, L, C, return_trades=True, **_cexf, **_cbp)
                # `fn` is the raw strategy plugin -- GROSS trades, no cost applied (same
                #   as `_eval_full` above). run_pills' champ_trades contract is NET (see
                #   its docstring): conformal_pnl_band/edge_significance/
                #   synthetic_day_bootstrap take no cost_pts to correct for it, and
                #   causal_entry_test's real total must sit on the same net footing as
                #   its own cost_pts-charged null simulations. Net here, ONCE, exactly
                #   like `_eval_full`'s regime-report netting a few lines above --
                #   otherwise every cost-bearing Auto-Optimize pills run reads a gross
                #   real total against a net null (causal), a gross band centre
                #   (conformal) and a gross mean (edge_sig).
                if _cwm and cost_pts > 0:
                    _cwm = _apply_costs(_cwm, cost_pts)
                _ctrades = _cwm.get("trades") if _cwm else None
                _csizes = _cwm.get("trade_sizes", _cwm.get("sizes")) if _cwm else None
            except Exception:
                _ctrades = None
            _sib = {"NQ": "ES", "ES": "NQ", "MNQ": "MES", "MES": "MNQ",
                    "RTY": "M2K", "M2K": "RTY", "YM": "MYM", "MYM": "YM"}.get(
                        str(instrument or "").upper())
            _pill = run_pills(arrays, champ_trades=_ctrades, cost_pts=cost_pts,
                              instrument=instrument, timeframe=timeframe, session=session,
                              source=source, lb_start=None, sibling=_sib,
                              pnl_units=strategy_pnl_units(mod), trade_sizes=_csizes)
            for _pk, _pv in (_pill or {}).items():
                if _pv is not None:
                    out[_pk] = _pv
        except Exception:
            pass
    raise_if_oom_since(_oom0)      # W46: an out-of-memory backtest some handler swallowed
    if "overfit" not in out:       # C9 report-only: DSR (when compute_dsr) + why PBO is null
        try:
            from .analytics import overfit_summary as _ofs
            out["overfit"] = _ofs(out.get("dsr"), None, pbo_reason="per-trial return matrix is not kept by a plain auto search; PBO runs in validate only")
        except Exception:
            pass
    return out
