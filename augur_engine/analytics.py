"""Research analytics (streamlit-free) — Phase 4 of the EDGELOG port.

Faithful ports of the optimizer's Monte-Carlo drawdown and Deflated-Sharpe panels:
  • monte_carlo_drawdown — block-shuffle the trade order N times, report the drawdown
    distribution (p50..p99). "Size to p95" is the practical risk number.
  • deflated_sharpe — Bailey/Lopez de Prado: haircut the winner's Sharpe by the best
    Sharpe expected from pure luck across N searched configs (PSR vs that luck bar).
Both are seeded (rng=42) → reproducible, matching the app.
"""
import datetime as _dt
import math

import numpy as np
from scipy import stats as _sst

try:
    from .trade_stats import sharpe_from_pnls, sortino_from_pnls   # the one definition of both (board 408)
except ImportError:
    # tools/backfill_wf_oos.py loads this FILE by its path while an older engine is the package: take the file beside it
    import importlib.util as _ilu
    import os as _os
    _sp = _ilu.spec_from_file_location("_trade_stats_beside_analytics", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "trade_stats.py"))
    _ts = _ilu.module_from_spec(_sp)
    _sp.loader.exec_module(_ts)
    sharpe_from_pnls, sortino_from_pnls = _ts.sharpe_from_pnls, _ts.sortino_from_pnls

_GAMMA = 0.5772156649   # Euler-Mascheroni


def downsample_pnls(pnls, cap=4000):
    """Sorted (desc) list of config PnLs, downsampled to <=cap — feeds the web's
    PnL-distribution / plateau-vs-isolated-spike panel."""
    out = sorted((float(x or 0) for x in pnls), reverse=True)
    if len(out) > cap:
        step = len(out) / cap
        out = [out[int(i * step)] for i in range(cap)]
    return [round(x, 1) for x in out]


def mae_mfe(trades, highs, lows, cap=600, steps=None):
    """Per-trade Maximum Adverse / Favorable Excursion (in points) from rich trades
    (entry_idx, exit_idx, pnl, side, entry_px); side = +1 long / -1 short. MAE = worst
    move against the trade, MFE = best move in favour, while open. Returns
    {mae:[...], mfe:[...], won:[...]} or None if trades lack side/entry_px (legacy 3-tuples).
    `steps` (rolls.trade_prices) keeps a contract switch the trade was held over out of both."""
    n = len(highs)
    mae, mfe, won = [], [], []
    for t in trades:
        if not isinstance(t, (list, tuple)) or len(t) < 5:
            return None
        ei, xi, pnl, side, epx = t[0], t[1], t[2], t[3], t[4]
        a = max(0, int(min(ei, xi))); b = min(n - 1, int(max(ei, xi)))
        if b < a:
            continue
        off = 0.0 if steps is None else np.asarray(steps[a:b + 1]) - steps[a]
        hi = float(np.max(highs[a:b + 1] + off)); lo = float(np.min(lows[a:b + 1] + off))
        if side >= 0:                       # long: adverse = down, favourable = up
            mae.append(round(lo - epx, 2)); mfe.append(round(hi - epx, 2))
        else:                               # short: adverse = up, favourable = down
            mae.append(round(epx - hi, 2)); mfe.append(round(epx - lo, 2))
        won.append(1 if pnl > 0 else 0)
    if not mae:
        return None
    if len(mae) > cap:
        step = len(mae) / cap
        idx = [int(i * step) for i in range(cap)]
        mae = [mae[i] for i in idx]; mfe = [mfe[i] for i in idx]; won = [won[i] for i in idx]
    return {"mae": mae, "mfe": mfe, "won": won}


def downsample_points(points, cap=1200):
    """Stride-sample a list of per-config {param:..., pnl} dicts to <=cap — feeds the
    web's scatter (param vs PnL) and heatmap (param X×Y → PnL) panels."""
    if len(points) > cap:
        step = len(points) / cap
        return [points[int(i * step)] for i in range(cap)]
    return list(points)


def downsample_curve(cum, cap=300, ndp=1):
    """Downsample a cumulative curve to <= cap points for Firestore-safe storage.
    ALWAYS keeps the last point (the final total). Returns a flat list of rounded
    floats — never nested (Firestore rejects nested arrays). Shared by the gate
    equity overlay (stack §7 item 8) and the model-picks overlay (§7 item 7).
    ndp=None -> whole-int values (full-population 2A curves, stack §7 item 10)."""
    xs = [float(x) for x in (cum if cum is not None else [])]
    n = len(xs)
    if n == 0:
        return []
    if n <= int(cap):
        return [int(round(x)) for x in xs] if ndp is None else [round(x, ndp) for x in xs]
    st = n / float(cap)
    out = [xs[int(i * st)] for i in range(int(cap))]
    out[-1] = xs[-1]
    return [int(round(x)) for x in out] if ndp is None else [round(x, ndp) for x in out]


# ── LOCKBOX TAIL (the 1A funnel's held-out year, drawn from real trades) ────────
#    Owner (2026-09-13): the lockbox on the 1A CONFIG FUNNEL "still shows as stretched".
#    Every ML line (gate, tilt, KEEL, hybrid) saves ONE 300-point curve over the whole
#    run, a stride sample. On #384 that is 4,075 trades, so the held-out year's 273
#    trades get about 20 of those points - and once the funnel gives the lockbox a
#    quarter of the width, 20 points are drawn as long straight strokes. The RAW config
#    lines look fine because they save their lockbox stretch separately.
#
#    The fix is additive: alongside the untouched 300-point curve, each ML row carries a
#    denser sample of JUST the lockbox stretch - real per-trade cumulative values, never
#    interpolated. The web keeps the saved points before the door, then the last
#    pre-lockbox value, then this tail. The 300-point curve itself is never edited, so
#    every existing reader (pills, 1E, gateEquityHtml) sees exactly what it saw before.
LB_TAIL_CAP = 80              # lockbox points per ML line - about the RAW lockbox density
LB_TAIL_POINT_BUDGET = 3200   # all tails on one run together; ~25 KB on the doc


def lb_tail_line_cap(n_lines, cap=LB_TAIL_CAP):
    """Lockbox points per ML line when one run carries n_lines of them. A HARD budget: the
    lines together never pass LB_TAIL_POINT_BUDGET, however wide the gate / cut-off grid.
    There is no density floor - a grid wide enough to push the share below the saved curve's
    own lockbox points simply gets no tails (lockbox_tail refuses a tail that adds nothing),
    which is better than quietly growing a doc that already sits near Firestore's 1 MiB cap.
    Shared by the engine and tools/backfill_lb_tails.py so the two can never disagree."""
    try:
        return max(0, min(int(cap), LB_TAIL_POINT_BUDGET // max(1, int(n_lines))))
    except Exception:
        return 0


def lb_tail_adds_points(tail_len, saved_len, j0):
    """True when a tail of tail_len points draws the lockbox with MORE points than the saved
    curve already does. The stitched line keeps saved[:j0], then the door value, then the
    tail - so it has tail_len + 1 points from the door on, against saved_len - j0 on the saved
    curve. On a short run, or one whose lockbox is a big share of its trades (over about 27%
    of them at 80 points), the 300-point sample already holds more lockbox points than any
    tail, including every real high and low it happened to land on; stitching would draw
    that lockbox with FEWER real points than before. The web's funnel applies the same rule."""
    try:
        return int(tail_len) + 1 > int(saved_len) - int(j0)
    except Exception:
        return False


def lockbox_tail(cum_full, i0, saved_len, cap=LB_TAIL_CAP, ndp=None, only_if_denser=True):
    """Dense lockbox sample of a FULL per-trade cumulative curve, stitched by the web
    onto the saved downsample_curve(cum_full, cap=saved_len, ndp) points.

    cum_full  : the whole per-trade cumulative curve the saved points came from (the
                SAME array, so the tail's last value is the saved curve's last value).
    i0        : number of pre-lockbox trades = the index of the first lockbox trade.
    saved_len : length of the saved curve (its cap) - used to replay the saved index rule.

    Returns {v, cum, base, i0, j0, pts} as plain Python numbers, or None when there is no
    honest door to draw (fewer than 3 points, under 2 pre-lockbox trades, an empty
    lockbox, no saved point before the door) or - with only_if_denser (the default) - when
    the tail would not add points to the lockbox (lb_tail_adds_points):
      base = value after the last pre-lockbox trade (index i0-1) - where the tail starts;
      cum  = m = min(cap, lockbox trades) real values at evenly spread offsets, ending
             on the final trade;
      j0   = how many saved points sit strictly before index i0-1 (the web keeps those).
             It can be saved_len-1 - a lockbox so small only the final saved point is past
             the door, the most stretched line of all - and the stitch is still exact there;
      pts  = saved_len, so the web can refuse a tail that no longer matches its curve.
    only_if_denser=False skips the density rule (tests and probes that need a tail the web
    must refuse); the engine never passes it."""
    try:
        xs = [float(x) for x in (cum_full if cum_full is not None else [])]
        n = len(xs)
        i0 = int(i0); saved_len = int(saved_len); cap = int(cap)
    except Exception:
        return None
    if n < 3 or i0 < 2 or n - i0 < 1 or saved_len < 2 or cap < 1:
        return None
    # Replay downsample_curve's OWN index rule on the trade numbers rather than copying
    #   its arithmetic here - a second copy is how the two would drift apart one day.
    idx = downsample_curve(np.arange(n), cap=saved_len, ndp=None)
    j0 = sum(1 for v in idx[:-1] if v < i0 - 1)
    if j0 < 1:
        return None
    L = n - i0
    m = min(cap, L)
    if only_if_denser and not lb_tail_adds_points(m, saved_len, j0):
        return None                                      # the saved curve already draws it denser
    offs = [((k + 1) * L) // m for k in range(m)]       # strictly increasing, ends at L

    def rnd(x):                                          # the exact rounding the curve uses
        return int(round(x)) if ndp is None else round(x, ndp)

    return {"v": 1, "cum": [rnd(xs[i0 - 1 + o]) for o in offs], "base": rnd(xs[i0 - 1]),
            "i0": int(i0), "j0": int(j0), "pts": int(saved_len)}


def strip_lb_tails(gv):
    """A copy of a gate_validate block with every lb_tail* key removed from its candidate,
    tilt, hybrid and KEEL rows and from the chosen gate's equity dict. For the
    validate.gate_bakeoff mirror: the funnel reads the top-level gate_validate, so the
    mirror would only double the tails' bytes on the doc. Shallow - the original block is
    never mutated (validate reads it again after the mirror is built)."""
    if not isinstance(gv, dict):
        return gv

    def _eq(e):
        return ({k: v for k, v in e.items() if not str(k).startswith("lb_tail")}
                if isinstance(e, dict) else e)

    def _row(r):
        if not isinstance(r, dict):
            return r
        o = {k: v for k, v in r.items() if not str(k).startswith("lb_tail")}
        if "equity" in o:
            o["equity"] = _eq(o["equity"])
        return o

    out = {k: v for k, v in gv.items() if not str(k).startswith("lb_tail")}
    for k in ("candidates", "tilts", "hybrids"):
        if isinstance(out.get(k), list):
            out[k] = [_row(r) for r in out[k]]
    if isinstance(out.get("keel"), dict):
        out["keel"] = _row(out["keel"])
    if "equity" in out:
        out["equity"] = _eq(out["equity"])
    return out


def equity_curve_from_pnls(pnls, cap=160, times=None):
    """Cumulative equity curve from a per-trade NET-PnL series, downsampled to <=cap
    points — the same accumulate-then-index-stride pattern already used ad hoc in a
    few places (run_auto's winner equity / top-config overlays, validate.py's champion
    curve). Factored out for #88 (OOS-topK candidate selection) so every candidate's
    optimize-window equity curve is built identically instead of yet another inline
    copy. `times` (optional, same length as pnls — trade EXIT timestamps, matching the
    1A/blotter convention that the curve steps at exit): when given, the SAME sampled
    indices also return "t": ["YYYY-MM-DD", ...] so the web can place the curve on a
    real calendar axis (owner ask 2026-07-21: align the selection overlay with 1A).
    Returns {"cum": [...], "final": pts[, "t": [...]]} — empty-series → {"cum": [],
    "final": 0.0}."""
    cum, s = [], 0.0
    for x in (pnls or []):
        s += float(x)
        cum.append(s)
    ts = [str(t)[:10] for t in times] if (times is not None and len(times) == len(cum)) else None
    if len(cum) > cap:
        step = len(cum) / cap
        idx = [int(i * step) for i in range(cap)]
        cum = [cum[i] for i in idx]
        if ts is not None:
            ts = [ts[i] for i in idx]
    out = {"cum": [round(float(x), 1) for x in cum], "final": round(float(s), 1)}
    if ts is not None:
        out["t"] = ts
    return out


# ── THE PER-TRADE RISK FIGURES, defined ONCE ────────────────────────────────────
#    Sharpe, Sortino and the average win / average loss pair were written out twice:
#    validate.py had its own copy, and nothing else had any, which is why a local .py
#    sweep could never show a Sharpe on the STUDIES board. They live here now, validate
#    calls them, and run_backtest attaches them to EVERY result - so a sweep and an
#    Auto-Validate now put the SAME arithmetic on the same axis. That is the whole point:
#    two definitions of Sharpe sharing one axis is precisely the silent blending this
#    project keeps guarding against.
#
#    Trades arrive NET (run_backtest already subtracted cost_pts) - never re-subtract.
#    Dispersion uses the POPULATION deviation, matching what validate has always saved.
def trade_pnls(trades):
    """The per-trade NET PnL series from a trade list, or [] when there is none."""
    return [float(t[2]) for t in (trades or []) if len(t) >= 3]


def sharpe_from_trades(trades, years):
    """Annualized Sharpe of a trade list - see sharpe_from_pnls."""
    return sharpe_from_pnls(trade_pnls(trades), years)


def sortino_from_trades(trades, years):
    """Annualized Sortino of a trade list - see sortino_from_pnls. It is here beside
    MAR on purpose: a max drawdown is ONE worst event, and this project measured its
    confidence interval to be wider than the statistic itself."""
    return sortino_from_pnls(trade_pnls(trades), years)


def avg_win_loss(trades):
    """(avg win, avg loss) in POINTS, net of cost. avg_loss is a POSITIVE magnitude.
    (None, None) sides where there were no wins / no losses to average."""
    p = trade_pnls(trades)
    wins = [x for x in p if x > 0]
    losses = [-x for x in p if x < 0]
    return ((sum(wins) / len(wins)) if wins else None,
            (sum(losses) / len(losses)) if losses else None)


def expectancy_r(trades):
    """Expectancy in R, where R is the AVERAGE LOSING TRADE - the only risk unit this
    project actually stores. It is LEVERAGE-BLIND, which raw dollar expectancy is not:
    a config trading one contract and one trading ten land on the same number."""
    p = trade_pnls(trades)
    if not p:
        return None
    _, al = avg_win_loss(trades)
    return (sum(p) / len(p)) / al if (al and al > 1e-12) else None

def annualized_sr(pnls, years):
    """{sr, n, tpy, skew, kurt} annualized Sharpe of a per-trade PnL series (None if
    too few trades / zero variance). Same formula as optimizer._ann_sr."""
    p = np.asarray(pnls, float)
    if len(p) < 3 or not years or years <= 0:
        return None
    sd = p.std(ddof=1)
    if sd <= 0:
        return None
    tpy = len(p) / years
    sr = (p.mean() / sd) * np.sqrt(tpy)
    z = (p - p.mean()) / sd
    return dict(sr=float(sr), n=int(len(p)), tpy=float(tpy),
                skew=float((z ** 3).mean()), kurt=float((z ** 4).mean()))


def _max_dd(arr, peak_from_flat=False):
    """Most negative (cum - running peak) of a per-trade pnl array (<= 0).

    peak_from_flat=False (the default, every pre-existing caller: monte_carlo_drawdown,
    the ensemble `_st`) seeds the running peak at the FIRST trade's cumulative value.
    peak_from_flat=True seeds it at 0.0 - a flat account before the first trade, the
    definition engine._apply_costs and ml_gate._stats use - so a sequence that opens
    with losses reports the drawdown from the starting balance, not from wherever the
    first losing trade left it. wf_oos_block uses True; the default is left alone so
    no already-saved Monte-Carlo or ensemble figure changes meaning."""
    cum = np.cumsum(arr)
    if peak_from_flat:
        peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    else:
        peak = np.maximum.accumulate(cum)
    return float((cum - peak).min())


def bar_date_bounds(index, a, b):
    """('YYYY-MM-DD', 'YYYY-MM-DD') calendar bounds of bar slice [a, b) on `index`
    (a bar-timestamp array/DatetimeIndex over the SAME window the slice's a/b bar
    indices are relative to), or (None, None) when there is no index or it is empty.

    THE ONE DEFINITION — validate.py's `_fold_dates` (save_fold_detail's per-fold
    rows) and auto.py's `_wf_fold_row` (a fold's oos_from/oos_to, feeding
    `wf_oos_block` below) both delegate here so a bar-to-date mapping can never
    drift between the two call sites."""
    try:
        if index is None or not len(index):
            return None, None
        import pandas as _pd
        lo = max(0, min(int(a), len(index) - 1))
        hi = max(0, min(int(b) - 1, len(index) - 1))
        return str(_pd.Timestamp(index[lo]).date()), str(_pd.Timestamp(index[hi]).date())
    except Exception:
        return None, None


def _wf_oos_parse_date(d):
    try:
        return _dt.date.fromisoformat(str(d)[:10])
    except Exception:
        return None


def _wf_oos_fold_start_index(idx_map, offset):
    """First position `j` in a downsampled index map (see `wf_oos_block`'s `equity`
    below) whose original-array position is >= `offset` — i.e. the earliest point in
    the DOWNSAMPLED curve that already reflects this fold's first trade. Falls back
    to the last position when `offset` is past everything the downsample kept (a
    fold so small it has no point of its own — the closest one wins)."""
    for j, v in enumerate(idx_map):
        if v >= offset:
            return j
    return (len(idx_map) - 1) if idx_map else 0


# ── WALK-FORWARD OUT-OF-SAMPLE BLOCK (owner-approved 2026-09-15, ENGINE_BRIEF.md) ──
#    Today no run saves a walk-forward Sharpe, Sortino or drawdown — every fold's
#    real per-trade OOS pnls exist transiently inside auto.py's `_wf_fold_row` but are
#    pooled into one capped, unlabeled distribution and discarded (validate.py:969-993)
#    before the saved doc is built. This stitches the PRIMARY walk-forward scheme's
#    per-fold OOS trades into ONE small saved block — net/PF/win-rate/avg-win-loss/
#    drawdown/Sharpe/Sortino/equity over every fold's real OOS trades, in fold order —
#    computed HERE, in the ONE place, so a live Auto-Validate (validate.py, reading the
#    transient arrays before they are popped) and tools/backfill_wf_oos.py (re-running
#    each fold's OOS slice against that fold's saved params) can never compute this
#    differently.
def wf_oos_block(folds, *, mode, dp=1, cap=200, src="validate", arrays=None,
                 trade_budget=40000):
    """Stitch walk-forward per-fold OOS trades into the saved `validate.wf_oos` block.

    `folds` — list of dicts, ONE per fold, IN FOLD ORDER (the PRIMARY scheme's folds —
    the alt scheme's rows carry no params and cannot be rebuilt, see ENGINE_BRIEF D1):
        {"fold": int, "pnls": [per-trade NET pts, in trade order], "oos_pnl": pts,
         "oos_trades": int, "oos_wins": int|None, "oos_pf": float,
         "from": "YYYY-MM-DD"|None, "to": "YYYY-MM-DD"|None,
         # optional, all five together or not at all (2026-10-16):
         "ei": [entry bar index], "xi": [exit bar index],   # SLICE-LOCAL: 0 == bar `a`
         "a": int, "b": int,                                 # the test slice's bar bounds
         "a_ts": str|None, "b_ts": str|None}                 # those bounds' bar timestamps

    THE CHAIN'S TRADES (`ei`/`xi`/`a`/`b`) - why they are here. Without bar indices the saved
    chain is a list of P&Ls with no time attached, so no DAILY equity curve can be built from
    it, so a walk-forward chain carries NO DD5 and NO "DD% from peak" - two of the house's four
    numbers. Runs #489 and #491 both had to be reported with '-' in those columns.
    Rebuilding instead was tried and rejected: it needs the bounds, the scored params AND the
    warm convention, and even with all three it was not bit-exact, because a master refill can
    insert bars INSIDE an optimize window and silently shift every later bar index (TTM traced
    exactly this on #491 - masking the 740 inserted bars made all 8 folds reproduce).
    `a_ts`/`b_ts` and `fp` exist for that failure: a timestamp and a fingerprint survive a
    refill, an integer index does not.
    FRAME: `ei`/`xi` are relative to `a`, and the WARM path does not shift them (auto.py's
    keep_trades_entering_at_or_after rebases trades into the cold-slice frame first).

    `arrays` - optional; the optimize-window arrays the indices were measured against. Only
    its length and endpoints are read, to store a `fp` fingerprint so a later reader can tell
    whether the tape still matches.
    `trade_budget` - drop `ei`/`xi` (keeping bounds, P&L and everything else) once the chain
    exceeds this many trades, so the Firestore 1 MiB document cap can never be reached through
    this field. At ~25 bytes a trade the default is about 1 MB of indices; folds are capped at
    8 by auto.py, so the realistic chain is ~1,400 trades / ~36 KB and never trims.
    `mode`  — "rolling" | "anchored": which walk-forward scheme this is (the run's
              wf_best_mode / PRIMARY scheme).
    `dp`    — decimal places for the rounded points figures (net, gross_win,
              gross_loss, avg_win, avg_loss, max_drawdown) and the equity curve's own
              values (passed straight through as `downsample_curve`'s `ndp`).
    `cap`   — equity curve cap: <= this many points, endpoint-pinned (downsample_curve).
    `src`   — "validate" (built live, Stage B) or "backfill" (tools/backfill_wf_oos.py
              re-running each fold's OOS slice against its saved params).

    RECONCILIATION GUARD — never save a block that disagrees with the fold figures the
    app already shows: for EVERY fold, len(pnls) must equal oos_trades and
    |sum(pnls) - oos_pnl| must be within 1e-3 * max(1, oos_trades) points, and every
    pnl and oos_pnl must be a FINITE number (a NaN passes a tolerance comparison
    silently; an inf poisons every pooled figure). Any disagreement logs why and
    returns None instead of saving. Because of this guard,
    the returned block's net/trades/profit_factor equal the pooled fold figures by
    construction — they are read straight off the SAME per-trade data that already
    reconciled against them.

    Units — engine POINTS, net of costs (the caller applies the contract multiplier).
    `max_drawdown` / `gross_loss` / `avg_loss` are POSITIVE MAGNITUDES; `max_drawdown`
    is peak-to-trough over the stitched per-trade cumulative net with the running peak
    starting at 0.0 (flat before the first walk-forward trade); `win_rate` is a
    percent (0-100), like `validate.total_win_rate`. `years` (for sharpe/sortino) is
    the TRUE stitched calendar span — first fold's `from` to last fold's `to`,
    days/365.25, floored at 0.1 (the validate.py `total_sharpe` precedent) — None
    when either date is missing, in which case sharpe/sortino come back None too
    rather than annualising on a made-up span.

    Returns the block dict (v=1, mode, n_folds, from, to, years, trades, wins,
    win_rate, net, gross_win, gross_loss, profit_factor, avg_win, avg_loss,
    max_drawdown, sharpe, sortino, equity, equity_n, fold_idx, folds, src), or None
    (no folds, or a reconciliation mismatch)."""
    folds = list(folds or [])
    if not folds:
        return None

    pnls_all = []
    offsets = []          # each fold's first-trade position (0-based) in pnls_all
    fold_rows = []
    for fr in folds:
        offsets.append(len(pnls_all))
        try:
            pnls = [float(x) for x in (fr.get("pnls") or [])]
            oos_pnl = float(fr.get("oos_pnl"))
        except (TypeError, ValueError):
            print(f"[wf_oos_block] fold {fr.get('fold')}: a pnl or oos_pnl is not a number "
                  f"(oos_pnl={fr.get('oos_pnl')!r}) — refusing to save the block")
            return None
        # NaN slips straight through the tolerance check below (abs(nan - x) > tol is
        # False), and one inf pnl would turn net/PF/Sharpe/equity into inf/NaN that the
        # runner's json_safe then saves as null — a block that LOOKS reconciled but is
        # not. Refuse any non-finite value outright.
        if not math.isfinite(oos_pnl):
            print(f"[wf_oos_block] fold {fr.get('fold')}: oos_pnl={oos_pnl!r} is not finite "
                  f"— refusing to save the block")
            return None
        _bad = next((i for i, x in enumerate(pnls) if not math.isfinite(x)), None)
        if _bad is not None:
            print(f"[wf_oos_block] fold {fr.get('fold')}: trade {_bad} pnl={pnls[_bad]!r} is "
                  f"not finite — refusing to save the block")
            return None
        oos_trades = int(fr.get("oos_trades") or 0)
        if len(pnls) != oos_trades:
            print(f"[wf_oos_block] fold {fr.get('fold')}: len(pnls)={len(pnls)} != "
                  f"oos_trades={oos_trades} — refusing to save the block")
            return None
        tol = 1e-3 * max(1, oos_trades)
        disagree = abs(sum(pnls) - oos_pnl)
        if disagree > tol:
            print(f"[wf_oos_block] fold {fr.get('fold')}: sum(pnls)={sum(pnls):.4f} "
                  f"disagrees with oos_pnl={oos_pnl:.4f} by {disagree:.4f} (tol "
                  f"{tol:.4f}) — refusing to save the block")
            return None
        # The new index arrays get the SAME treatment as pnls: a short or long one would
        # otherwise produce a block that LOOKS reconciled while mapping trades to the wrong
        # bars - silently wrong is the one outcome this guard exists to prevent.
        _ei = list(fr.get("ei") or [])
        _xi = list(fr.get("xi") or [])
        if _ei or _xi:
            if len(_ei) != oos_trades or len(_xi) != oos_trades:
                print(f"[wf_oos_block] fold {fr.get('fold')}: len(ei)={len(_ei)} "
                      f"len(xi)={len(_xi)} != oos_trades={oos_trades} — refusing to save "
                      f"the block")
                return None
            try:
                _ei = [int(v) for v in _ei]
                _xi = [int(v) for v in _xi]
            except (TypeError, ValueError):
                print(f"[wf_oos_block] fold {fr.get('fold')}: a bar index is not an integer "
                      f"— refusing to save the block")
                return None
        pnls_all.extend(pnls)
        _row = {"f": fr.get("fold"), "from": fr.get("from"), "to": fr.get("to"),
                "trades": oos_trades, "net": round(oos_pnl, dp)}
        # the slice bounds travel even when the indices are trimmed - they are 4 values a
        # fold and they are what makes the fold auditable at all
        for _k_src, _k_dst in (("a", "a"), ("b", "b"), ("a_ts", "a_ts"), ("b_ts", "b_ts")):
            _v = fr.get(_k_src)
            if _v is not None:
                _row[_k_dst] = int(_v) if _k_dst in ("a", "b") else str(_v)
        if _ei:
            _row["ei"] = _ei
            _row["xi"] = _xi
        fold_rows.append(_row)

    # FIRESTORE 1 MiB GUARD. Bounds and P&L always stay; only the per-trade index arrays
    # are droppable, and dropping them costs DD5/DD% from peak, not correctness - the block
    # still reconciles. `chain_trimmed` says so out loud rather than leaving a reader to
    # wonder why ei is missing.
    chain_trimmed = False
    if trade_budget and len(pnls_all) > int(trade_budget):
        for _r in fold_rows:
            _r.pop("ei", None)
            _r.pop("xi", None)
        chain_trimmed = True
        print(f"[wf_oos_block] chain of {len(pnls_all)} trades is over the {trade_budget} "
              f"budget — dropped the per-trade bar indices (bounds and P&L kept)")

    # A FINGERPRINT OF THE TAPE THE INDICES MEAN SOMETHING ON. Bar indices are only valid
    # against the exact array they were measured in; a refill that inserts bars inside the
    # window shifts everything after it. Length plus the two endpoint timestamps is enough for
    # a reader to notice the tape moved.
    fp = None
    try:
        _ix = (arrays or {}).get("index")
        if _ix is not None and len(_ix):
            fp = {"n": int(len(_ix)), "first": str(_ix[0]), "last": str(_ix[-1])}
    except Exception:
        fp = None

    trades = len(pnls_all)
    wins = sum(1 for x in pnls_all if x > 0)
    win_rate = round(100.0 * wins / trades, 2) if trades else 0.0
    net = float(sum(pnls_all))
    gross_win = float(sum(x for x in pnls_all if x > 0))
    gross_loss = float(-sum(x for x in pnls_all if x < 0))      # positive magnitude
    profit_factor = (gross_win / gross_loss) if gross_loss > 0 else None
    win_list = [x for x in pnls_all if x > 0]
    loss_list = [-x for x in pnls_all if x < 0]
    avg_win = (sum(win_list) / len(win_list)) if win_list else None
    avg_loss = (sum(loss_list) / len(loss_list)) if loss_list else None
    # peak seeded at 0.0 (flat account before the first walk-forward trade), like
    # engine._apply_costs / ml_gate._stats — a stitched sequence that opens with losses
    # would otherwise measure its drawdown from the first losing trade and understate
    # it, inflating any walk-forward MAR built on this figure.
    max_drawdown = (abs(_max_dd(np.asarray(pnls_all, float), peak_from_flat=True))
                    if pnls_all else 0.0)

    d0 = _wf_oos_parse_date(folds[0].get("from"))
    d1 = _wf_oos_parse_date(folds[-1].get("to"))
    years = max(0.1, (d1 - d0).days / 365.25) if (d0 and d1) else None
    sharpe = sharpe_from_pnls(pnls_all, years) if years else None
    sortino = sortino_from_pnls(pnls_all, years) if years else None

    cum, s = [], 0.0
    for x in pnls_all:
        s += x
        cum.append(s)
    equity = downsample_curve(cum, cap=cap, ndp=dp)
    idx_map = downsample_curve(list(range(trades)), cap=cap, ndp=None) if trades else []
    fold_idx = ([_wf_oos_fold_start_index(idx_map, off) for off in offsets] if trades
                else [0] * len(folds))

    return {
        "v": 1, "mode": mode, "n_folds": len(folds),
        "from": folds[0].get("from"), "to": folds[-1].get("to"),
        "years": (round(years, 3) if years is not None else None),
        "trades": trades, "wins": wins, "win_rate": win_rate,
        "net": round(net, dp), "gross_win": round(gross_win, dp),
        "gross_loss": round(gross_loss, dp),
        "profit_factor": (round(profit_factor, 3) if profit_factor is not None else None),
        "avg_win": (round(avg_win, dp) if avg_win is not None else None),
        "avg_loss": (round(avg_loss, dp) if avg_loss is not None else None),
        "max_drawdown": round(max_drawdown, dp),
        "sharpe": sharpe, "sortino": sortino,
        "equity": equity, "equity_n": trades, "fold_idx": fold_idx,
        "folds": fold_rows, "src": src, "chain_trimmed": chain_trimmed, "fp": fp,
    }


def monte_carlo_drawdown(pnls, n_sims=1000, block=1, seed=42):
    """Block-shuffle the trade PnL series n_sims times; return the drawdown
    distribution (same units as pnls). p95 = "size your account to survive this"."""
    arr = np.asarray(pnls, float)
    n = len(arr)
    if n < 2:
        return None
    dd_obs = _max_dd(arr)
    rng = np.random.default_rng(seed)
    bs = max(1, int(block))
    nblk = math.ceil(n / bs)
    blocks = [arr[i * bs:(i + 1) * bs] for i in range(nblk)]
    dds = np.empty(int(n_sims))
    for s in range(int(n_sims)):
        order = rng.permutation(nblk)
        dds[s] = _max_dd(np.concatenate([blocks[b] for b in order]))
    pct = {p: float(np.percentile(dds, 100 - p)) for p in (50, 75, 90, 95, 99)}
    return dict(as_traded=dd_obs, p50=pct[50], p75=pct[75], p90=pct[90],
                p95=pct[95], p99=pct[99],
                pct_worse=float((dds < dd_obs).mean() * 100),
                n_sims=int(n_sims), block=bs)


def _luck_bar(sr_var, n_cfg):
    """The Sharpe the best of n_cfg settings without an edge is expected to show (annualised)."""
    return (math.sqrt(sr_var) * ((1 - _GAMMA) * _sst.norm.ppf(1 - 1.0 / n_cfg)
                                 + _GAMMA * _sst.norm.ppf(1 - 1.0 / (n_cfg * math.e))))


def _mark_against(winner, sr0, years):
    """P(true Sharpe > the bar sr0) for an annualized_sr() dict."""
    sr, T = winner["sr"], winner["n"]
    tpy = T / years
    sr_t, sr0_t = sr / math.sqrt(tpy), sr0 / math.sqrt(tpy)      # per-trade units
    den = math.sqrt(max(1e-9, 1 - winner["skew"] * sr_t
                        + ((winner["kurt"] - 1) / 4.0) * sr_t ** 2))
    return float(_sst.norm.cdf(((sr_t - sr0_t) * math.sqrt(T - 1)) / den))


def own_luck_mark(pnls, years, dsr, n_all, same_setting):
    """Board 491: the luck mark of the setting a validate CROWNED. The saved `dsr` judges the best setting of the
    first search, which is often another one. REPORT ONLY - no gate, check or verdict reads it.
      pnls   the crowned setting's net trades over the whole search window (everything before the held-back part)
      dsr    the run's saved mark: its bar and the spread of Sharpes behind it
      n_all  every setting tried, auto-expand's widened ranges and earlier rounds too
    mark / luck_bar / n_first = against the saved bar (mild); mark_all / luck_bar_all / n_all = the same bar with every
    setting counted (strict; it keeps the spread of the first search). {"err": why} when it cannot be worked out."""
    if not isinstance(dsr, dict) or dsr.get("luck_bar") is None:
        return {"v": 1, "err": "the run has no luck mark"}
    w = annualized_sr(pnls, years)
    if w is None:
        return {"v": 1, "err": "fewer than 3 trades, or all alike, in the search window"}
    n_first = int(dsr["n_cfg"])
    n_all = max(n_first, int(n_all or 0))
    bar_all = dsr["luck_bar"] if n_all == n_first else _luck_bar(dsr["sr_var"], n_all)
    return {"v": 1, "sharpe": w["sr"], "n_obs": w["n"], "skew": w["skew"], "kurt": w["kurt"], "years": float(years),
            "luck_bar": dsr["luck_bar"], "n_first": n_first, "mark": _mark_against(w, dsr["luck_bar"], years),
            "luck_bar_all": float(bar_all), "n_all": n_all, "mark_all": _mark_against(w, bar_all, years),
            "same_setting": bool(same_setting)}


def deflated_sharpe(winner, sample_srs, n_cfg, years):
    """Deflated Sharpe of the grid winner vs the best-of-N luck bar.
    winner: an annualized_sr() dict; sample_srs: annualized SRs across sampled configs;
    n_cfg: total configs searched. Returns {winner_sharpe, luck_bar, dsr, verdict}."""
    srs = [s for s in sample_srs if s is not None]
    # n_cfg < 2 makes the luck bar norm.ppf(1 - 1/n_cfg) degenerate (-inf at n_cfg=1),
    # so any strategy trivially "beats" it — a one-config search can't be deflated.
    if winner is None or len(srs) < 8 or not n_cfg or n_cfg < 2:
        return None
    vsr = float(np.var(srs, ddof=1))
    sr0 = _luck_bar(vsr, n_cfg)
    sr, T = winner["sr"], winner["n"]
    dsr = _mark_against(winner, sr0, years)
    return dict(winner_sharpe=float(sr), luck_bar=float(sr0), dsr=dsr, n_cfg=int(n_cfg),
                # C9 (report-only additions): the inputs, so a reader can audit the haircut
                sr_var=vsr, n_sr=len(srs), skew=float(winner["skew"]),
                kurt=float(winner["kurt"]), n_obs=int(T),
                verdict=("beats the luck bar" if dsr >= 0.95
                         else "uncertain — may not beat luck" if dsr >= 0.80
                         else "does NOT beat the luck bar"))


OVERFIT_VERSION = 1


def overfit_enabled():
    """C9 kill switch: AUGUR_OVERFIT_REPORT=0 drops the report-only overfit block."""
    import os
    return str(os.environ.get("AUGUR_OVERFIT_REPORT", "1")).strip().lower() not in (
        "0", "false", "no", "off")


def overfit_summary(dsr=None, pbo=None, n_trials=None, dsr_scope=None, pbo_scope=None,
                    pbo_reason=None):
    """C9: one small, json-safe block with the two overfit numbers of a run.

    Pure bookkeeping over ALREADY-COMPUTED dicts (deflated_sharpe / probability_backtest_
    overfitting) - no backtest, no randomness, so it cannot move any other number.
      dsr      Deflated Sharpe = P(true SR > 0 | best-of-N luck bar), 0..1, higher = better
      dsr_p    1 - dsr: probability the champion's Sharpe is luck (a p-value)
      n_trials configs the DSR luck bar was deflated by
      sr_hat   champion annualised Sharpe; sr0 = expected max Sharpe of n_trials pure-noise
               configs; sr_var = variance of the sampled trial Sharpes (annualised)
      pbo      CSCV probability the in-sample-best config lands below the OOS median
    Returns None when the kill switch is off."""
    if not overfit_enabled():
        return None
    notes = []

    def _r(x, k=4):
        try:
            x = float(x)
            return round(x, k) if math.isfinite(x) else None
        except (TypeError, ValueError):
            return None

    d = dsr if isinstance(dsr, dict) and dsr.get("dsr") is not None else None
    out = {"v": OVERFIT_VERSION, "method": "DSR Bailey-LdP 2014; PBO CSCV Bailey et al. 2017",
           "dsr": None, "dsr_p": None, "n_trials": None, "sr_hat": None, "sr0": None,
           "sr_var": None, "skew": None, "kurt": None, "n_obs": None, "n_sr": None,
           "pbo": None, "pbo_n_configs": None, "pbo_n_splits": None, "pbo_n_blocks": None}
    if d is not None:
        out.update(dsr=_r(d["dsr"]), dsr_p=_r(1.0 - float(d["dsr"])),
                   n_trials=int(d.get("n_cfg") or n_trials or 0) or None,
                   sr_hat=_r(d.get("winner_sharpe")), sr0=_r(d.get("luck_bar")),
                   sr_var=_r(d.get("sr_var")), skew=_r(d.get("skew")),
                   kurt=_r(d.get("kurt")), n_obs=d.get("n_obs"), n_sr=d.get("n_sr"))
        if d.get("sr_var") is None and d.get("luck_bar") is not None and d.get("n_cfg"):
            # older dict: back the trial-Sharpe variance out of the luck bar
            n = float(d["n_cfg"])
            c = ((1 - _GAMMA) * _sst.norm.ppf(1 - 1.0 / n)
                 + _GAMMA * _sst.norm.ppf(1 - 1.0 / (n * math.e)))
            if c > 0:
                out["sr_var"] = _r((float(d["luck_bar"]) / c) ** 2)
        if dsr_scope:
            notes.append(dsr_scope)
    else:
        notes.append("dsr: not computed (needs >=8 trial Sharpes, >=2 configs, a champion)")
    if isinstance(pbo, dict) and pbo.get("pbo") is not None:
        out.update(pbo=_r(pbo["pbo"], 3), pbo_n_configs=pbo.get("n_configs"),
                   pbo_n_splits=pbo.get("n_splits"), pbo_n_blocks=pbo.get("n_blocks"))
        if pbo_scope:
            notes.append(pbo_scope)
    else:
        notes.append("pbo: " + (pbo_reason or "not computed"))
    out["notes"] = notes
    return out


def probability_backtest_overfitting(perf_matrix, s_blocks=10, metric="sharpe"):
    """Probability of Backtest Overfitting via CSCV (Bailey, Borwein, Lopez de Prado,
    Zhu 2017) — the complement to Deflated Sharpe.

    perf_matrix: N candidate configs x T equal-length periods of performance (e.g. each
    config's per-month net PnL over the pre-lockbox window). The method chops the T periods
    into S disjoint blocks and, over EVERY way to pick S/2 blocks as in-sample (the rest
    out-of-sample), asks: does the config that looked BEST in-sample land BELOW the median
    out-of-sample? PBO = that failure rate. <0.5 = the winner you'd pick usually stays
    above median on unseen periods; ->1.0 = your selection is picking overfit noise.

    Returns a json-safe dict, or None when there isn't enough data (need >=2 configs and
    enough periods for >=4 blocks).
    """
    import itertools
    M = np.asarray(perf_matrix, dtype=float)
    if M.ndim != 2:
        return None
    N, T = M.shape
    S = int(s_blocks)
    if S % 2:
        S -= 1
    S = min(S, T - (T % 2))                  # even, <= T
    while S >= 4 and (T // S) < 1:
        S -= 2
    if N < 2 or S < 4 or T < S:
        return None
    bs = T // S
    M = M[:, :S * bs]                        # drop the ragged tail
    blocks = [list(range(i * bs, (i + 1) * bs)) for i in range(S)]

    def _perf(cols):
        sub = M[:, cols]                     # N x |cols|
        mu = sub.mean(axis=1)
        if metric == "sharpe":
            sd = sub.std(axis=1)
            return np.where(sd > 1e-12, mu / sd, mu)
        return mu

    lambdas = []
    n_below = 0
    for isb in itertools.combinations(range(S), S // 2):
        is_cols = [c for b in isb for c in blocks[b]]
        oos_cols = [c for b in range(S) if b not in isb for c in blocks[b]]
        n_star = int(np.argmax(_perf(is_cols)))          # in-sample best config
        oos = _perf(oos_cols)
        rank = int(np.argsort(np.argsort(oos))[n_star]) + 1   # 1=worst .. N=best OOS
        w = min(max(rank / (N + 1.0), 1e-6), 1 - 1e-6)        # relative OOS rank in (0,1)
        lam = math.log(w / (1 - w))                           # logit; <0 => below OOS median
        lambdas.append(lam)
        n_below += int(lam < 0)
    n_c = len(lambdas)
    if not n_c:
        return None
    lam = np.asarray(lambdas)
    hist, edges = np.histogram(np.clip(lam, -6.0, 6.0), bins=11, range=(-6.0, 6.0))
    pbo = n_below / n_c
    return {"pbo": round(float(pbo), 3), "n_configs": int(N), "n_blocks": int(S),
            "n_splits": int(n_c), "lambda_median": round(float(np.median(lam)), 3),
            "lambda_mean": round(float(lam.mean()), 3),
            "hist": [int(x) for x in hist],
            "hist_edges": [round(float(x), 1) for x in edges],
            "verdict": ("robust selection" if pbo <= 0.3
                        else "some overfit risk" if pbo <= 0.5
                        else "likely overfit selection")}


def _bucket(usd_by_group, order):
    """One regime table: [{bucket,n,pnl,pf,avg}] in `order`, pnl/avg in trade units."""
    out = []
    for b in order:
        v = usd_by_group.get(b)
        if v is None or len(v) == 0:
            continue
        v = np.asarray(v, float)
        gw = float(v[v > 0].sum()); gl = float(-v[v < 0].sum())
        pf = (gw / gl) if gl > 0 else (float("inf") if gw > 0 else 0.0)
        out.append({"bucket": b, "n": int(len(v)), "pnl": float(v.sum()),
                    "pf": (99.0 if pf == float("inf") else round(pf, 2)),
                    "avg": float(v.mean()),
                    "wr": round(float((v > 0).sum()) / len(v) * 100.0, 1)})
    return out


def regime_report(trades, index, highs, lows, closes, cost_pts=0.0):
    """REGIME REPORT CARD (TODO #13): slice a config's trades by the market regime
    on each ENTRY day — volatility tercile (rolling-20 ATR), trend-vs-chop (efficiency
    ratio), day-of-week — plus a monthly PnL grid. PnL is in POINTS (net of cost_pts);
    the caller multiplies by the contract multiplier. Faithful port of the app's
    _render_regime_panel. Returns None if there isn't enough warm-up history.

    COST CONTRACT: each trade's t[2] is taken as GROSS and `t[2] - cost_pts` is what
    gets bucketed. A caller whose trades already went through engine._apply_costs
    (optimize.run_grid's and auto.run_auto's regime blocks both do) must pass
    cost_pts=0.0 — passing the run's cost again double-charged every trade.
    """
    import pandas as pd
    if not trades:
        return None
    eix = pd.to_datetime(pd.Series(index))
    dts = eix.dt.date.values
    H, L, C = np.asarray(highs, float), np.asarray(lows, float), np.asarray(closes, float)
    day = pd.DataFrame({"d": dts, "h": H, "l": L, "c": C}).groupby("d").agg(
        hi=("h", "max"), lo=("l", "min"), cl=("c", "last"))
    day["pc"] = day["cl"].shift(1)
    tr = np.maximum(day["hi"] - day["lo"],
                    np.maximum((day["hi"] - day["pc"]).abs(),
                               (day["lo"] - day["pc"]).abs()))
    day["atr20"] = tr.rolling(20).mean()
    dmv = day["cl"].diff()
    day["er20"] = (day["cl"].diff(20).abs() / dmv.abs().rolling(20).sum()).clip(0, 1)
    q1, q2 = day["atr20"].quantile([1 / 3, 2 / 3])
    erm = float(day["er20"].median())

    vol_g, trend_g, dow_g, tod_g = {}, {}, {}, {}
    # Full breakdown (owner 2026-11-26): hourly ET slice, long/short, hold time, month, year.
    hour_g, side_g, hold_g, mon_g, year_g = {}, {}, {}, {}, {}
    monthly = {}   # (year, month) -> sum pnl
    n_used = 0
    for t in trades:   # trades may be 3- or 5-tuples (entry_i, exit_i, pnl[, side, entry_px])
        eb, xb, pnl = t[0], t[1], t[2]
        if eb < 0 or eb >= len(dts):
            continue
        d = dts[eb]
        if d not in day.index:
            continue
        drow = day.loc[d]
        if pd.isna(drow["atr20"]):
            continue
        usd = float(pnl) - cost_pts
        vb = "Low vol" if drow["atr20"] <= q1 else "High vol" if drow["atr20"] > q2 else "Mid vol"
        tb = "Trend" if drow["er20"] > erm else "Chop"
        ts = eix.iloc[eb]
        db = ts.strftime("%a")
        vol_g.setdefault(vb, []).append(usd)
        trend_g.setdefault(tb, []).append(usd)
        dow_g.setdefault(db, []).append(usd)
        # Time-of-day (1F): ET session bucket by entry hour (the index is treated as ET, same as by_hour).
        #   Lets the report show WHEN the edge lives — gating time-sensitive setups (e.g. ORB at the open).
        _hb = ts.hour + ts.minute / 60.0
        _tob = ("Open" if 9.5 <= _hb < 10.5 else "Late AM" if 10.5 <= _hb < 12.0
                else "Midday" if 12.0 <= _hb < 14.0 else "Close" if 14.0 <= _hb < 16.0 else "ETH")
        tod_g.setdefault(_tob, []).append(usd)
        hour_g.setdefault("%02d:00" % ts.hour, []).append(usd)
        mon_g.setdefault(ts.strftime("%b"), []).append(usd)
        year_g.setdefault(str(ts.year), []).append(usd)
        if len(t) >= 4 and t[3] is not None:
            sd = t[3]
            if isinstance(sd, str):
                sb = "Long" if sd[:1].upper() in ("L", "B") else "Short" if sd[:1].upper() == "S" else None
            else:
                try:
                    sb = "Long" if float(sd) > 0 else "Short" if float(sd) < 0 else None
                except (TypeError, ValueError):
                    sb = None
            if sb:
                side_g.setdefault(sb, []).append(usd)
        if 0 <= xb < len(eix):
            hm = (eix.iloc[xb] - ts).total_seconds() / 60.0
            hb = ("<5m" if hm < 5 else "5-15m" if hm < 15 else "15-30m" if hm < 30 else
                  "30-60m" if hm < 60 else "1-2h" if hm < 120 else "2-4h" if hm < 240 else
                  "Same day 4h+" if eix.iloc[xb].date() == ts.date() else "Overnight+")
            hold_g.setdefault(hb, []).append(usd)
        monthly[(ts.year, ts.month)] = monthly.get((ts.year, ts.month), 0.0) + usd
        n_used += 1
    if n_used == 0:
        return None

    years = sorted({y for (y, m) in monthly})
    mrows = [{"year": y, "months": [round(monthly.get((y, m), 0.0), 1) if (y, m) in monthly
                                    else None for m in range(1, 13)]} for y in years]
    vol_t = _bucket(vol_g, ["Low vol", "Mid vol", "High vol"])
    worst = min(vol_t, key=lambda r: r["pnl"])["bucket"] if vol_t else None
    return {"vol": vol_t,
            "trend": _bucket(trend_g, ["Trend", "Chop"]),
            "dow": _bucket(dow_g, ["Mon", "Tue", "Wed", "Thu", "Fri"]),
            "tod": _bucket(tod_g, ["Open", "Late AM", "Midday", "Close", "ETH"]),
            "hour": _bucket(hour_g, sorted(hour_g)),
            "side": _bucket(side_g, ["Long", "Short"]),
            "hold": _bucket(hold_g, ["<5m", "5-15m", "15-30m", "30-60m", "1-2h", "2-4h",
                                     "Same day 4h+", "Overnight+"]),
            "month": _bucket(mon_g, ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug",
                                     "Sep", "Oct", "Nov", "Dec"]),
            "year": _bucket(year_g, sorted(year_g)),
            "monthly": {"years": years, "rows": mrows},
            "n_trades": int(n_used), "worst_vol": worst}


def neighborhood(evalfn, best_params, value_options):
    """NEIGHBORHOOD ROBUSTNESS (TODO #12): for each numeric param, re-run the winner
    with that one param shifted to its ±1-step grid value and record the neighbor's
    profit factor. A real optimum sits on high ground (profitable neighbors); a winner
    whose neighbor falls off a cliff is curve-fit luck.

    evalfn(params)->metrics ; value_options={param: sorted candidate values}.
    Returns {verdict, good, tot, rows:[{param, minus, winner, plus}]} (each cell
    {val, pf} or None at a grid edge).
    """
    rows, good, tot = [], 0, 0
    wpf = None
    try:
        wm = evalfn(dict(best_params))
        wpf = float(wm.get("profit_factor", 0) or 0) if wm else 0.0
    except Exception:
        wpf = 0.0
    for p, vals in value_options.items():
        vals = sorted(v for v in vals if v is not None)
        bv = best_params.get(p)
        if len(vals) < 2 or bv not in vals:
            continue
        ix = vals.index(bv)
        cells = {}
        for off, key in ((-1, "minus"), (1, "plus")):
            j = ix + off
            if 0 <= j < len(vals):
                try:
                    m = evalfn({**best_params, p: vals[j]})
                except Exception:
                    m = None
                if m:
                    pf = float(m.get("profit_factor", 0) or 0)
                    tot += 1
                    if pf > 1.0:
                        good += 1
                    cells[key] = {"val": vals[j], "pf": round(min(pf, 99), 2)}
                else:
                    cells[key] = None
            else:
                cells[key] = None
        rows.append({"param": p, "minus": cells.get("minus"),
                     "winner": {"val": bv, "pf": round(min(wpf, 99), 2)},
                     "plus": cells.get("plus")})
    if not rows:
        return None
    ok = (good >= tot * 0.7) if tot else False
    return {"verdict": ("HIGH GROUND" if ok else "CHECK NEIGHBORS"),
            "good": int(good), "tot": int(tot), "rows": rows}


def relationship_scores(points, target="pnl", max_rows=4000):
    """RELATIONSHIP SCORING (ROADMAP #24): per-parameter relationship to PnL across the
    searched configs, three measures of increasing power:
      • Pearson r            — linear correlation only,
      • Mutual Information    — ANY dependency, linear or not (sklearn's
        mutual_info_regression, which uses the Kraskov-Stogbauer-Grassberger k-NN estimator),
      • PPS-style score       — a depth-4 decision tree's cross-validated MAE vs the naive
        median baseline (1 - MAE_model/MAE_naive, clipped to 0..1) — catches non-linear
        predictive power (inverted-U / threshold relationships Pearson misses).
    `points` = [{param:val, ..., target:val}, ...] (the same shape synced for the scatter).
    Returns [{param, r, mi, pps}, ...] sorted by pps -> mi -> |r|, or None when there isn't
    enough numeric variation / rows. Never raises — an unavailable piece comes back as None.
    """
    try:
        pts = [p for p in (points or []) if isinstance(p, dict) and target in p]
        if len(pts) < 30:
            return None
        if len(pts) > max_rows:                      # cap for speed; stride-sample
            step = len(pts) / max_rows
            pts = [pts[int(i * step)] for i in range(max_rows)]
        cols = {}
        for k in pts[0].keys():
            if k == target or k == "dd":     # dd = per-config drawdown metric (item L), not a param
                continue
            v0 = pts[0][k]
            if isinstance(v0, bool) or not isinstance(v0, (int, float)):
                continue                             # numeric params only
            try:
                col = [float(p[k]) for p in pts]
            except (KeyError, TypeError, ValueError):
                continue
            if len(set(col)) > 1:                    # needs variation to score
                cols[k] = col
        if not cols:
            return None
        knames = list(cols.keys())
        X = np.column_stack([cols[k] for k in knames]).astype(float)
        y = np.asarray([float(p[target]) for p in pts], float)
        try:
            from sklearn.feature_selection import mutual_info_regression
            mi = mutual_info_regression(X, y, random_state=42)
        except Exception:
            mi = [None] * len(knames)
        tree = None
        try:
            from sklearn.tree import DecisionTreeRegressor
            from sklearn.model_selection import cross_val_score
            tree = DecisionTreeRegressor
            naive = float(np.mean(np.abs(y - np.median(y)))) or 1e-9
            cv = max(2, min(5, len(pts) // 10))
        except Exception:
            tree = None
        rows = []
        for i, k in enumerate(knames):
            xi = X[:, i]
            dx = xi - xi.mean(); dy = y - y.mean()
            den = float(np.sqrt((dx * dx).sum() * (dy * dy).sum()))
            r = float((dx * dy).sum() / den) if den else 0.0
            pps = None
            if tree is not None:
                try:
                    mae = -cross_val_score(tree(max_depth=4, random_state=42),
                                           xi.reshape(-1, 1), y, cv=cv,
                                           scoring="neg_mean_absolute_error").mean()
                    pps = max(0.0, 1.0 - mae / naive)
                except Exception:
                    pps = None
            rows.append({"param": k, "r": round(r, 3),
                         "mi": (round(float(mi[i]), 3) if (i < len(mi) and mi[i] is not None) else None),
                         "pps": (round(float(pps), 3) if pps is not None else None)})
        rows.sort(key=lambda d: ((d["pps"] or 0), (d["mi"] or 0), abs(d["r"])), reverse=True)
        return rows or None
    except Exception:
        return None


# 3C.1b — boundary-peak detector threshold: an edge-pinned PDP optimum is only
# flagged as a TRUNCATED search when the last smoothed step toward that edge is at
# least this fraction of the curve's mean level. Below this, a "rising" edge is
# just noise on an effectively flat plateau — not a truncated search — so we say
# nothing rather than false-positive on every grid.
PDP_EDGE_SLOPE_MIN = 0.02


def pdp_plateau(points, pnl_key="pnl", min_points=12):
    """3C.1 — PDP-plateau winner pick (ROADMAP #24a; board 3C.1).

    GOAL: pick the config sitting on a broad, HIGH region of the param→PnL
    surface — a plateau — instead of the raw argmax spike, because a lone spike
    is usually luck while a plateau survives live drift.

    ENGINE (GAM-style, native — no pyGAM dependency): for each varying param,
    the partial-dependence curve = mean PnL of all evaluated configs grouped by
    that param's value, lightly kernel-smoothed (a GAM is exactly a sum of
    smooth per-param curves). Each config is then scored ADDITIVELY:
        score(c) = mean_pnl + Σ_k [ smoothed_curve_k(c[k]) − mean_pnl ]
    A spike scores low because its neighbours on every axis drag its curves
    down; a plateau member scores high because the whole ridge supports it.

    points : [{param: value, ..., pnl: float}, ...] — every VALID evaluated
             config (grid combos or auto samples). Returns None when the
             surface is too thin to say anything (< min_points or no varying
             numeric/categorical params).

    Also returns (3C.1b) `boundary_flags` — a possibly-empty list flagging any
    NUMERIC param whose smoothed curve peaks at the first/last TESTED value while
    still sloping toward that edge, i.e. the search range was too narrow and the
    real optimum likely lies outside it (see `_pdp_boundary_flags`), plus a
    top-level `search_truncated` bool for a quick check. Both are pure additions —
    every previously-returned key is unchanged.
    """
    if not points or len(points) < int(min_points):
        return None
    import numpy as np
    keys = [k for k in points[0] if k != pnl_key and k != "dd"]   # dd = risk metric (item L), not a param
    vary = [k for k in keys if len({str(p.get(k)) for p in points}) > 1]
    if not vary:
        return None
    pnls = np.array([float(p.get(pnl_key, 0) or 0) for p in points])
    mu = float(pnls.mean())
    contrib = np.zeros(len(points))
    curves = {}
    numeric_of = {}
    for k in vary:
        groups = {}
        for p, y in zip(points, pnls):
            groups.setdefault(p.get(k), []).append(y)
        numeric = all(isinstance(v, (int, float)) and not isinstance(v, bool)
                      for v in groups)
        numeric_of[k] = numeric
        order = sorted(groups) if numeric else sorted(groups, key=str)
        means = np.array([float(np.mean(groups[v])) for v in order])
        sm = means.copy()
        if numeric and len(order) >= 3:            # 1-2-1 kernel + softened ends
            sm[1:-1] = 0.25 * means[:-2] + 0.5 * means[1:-1] + 0.25 * means[2:]
            sm[0] = 0.6 * means[0] + 0.4 * means[1]
            sm[-1] = 0.6 * means[-1] + 0.4 * means[-2]
        curve = {v: float(s) for v, s in zip(order, sm)}
        # list of dicts, NOT list of lists — Firestore rejects nested arrays
        curves[k] = [{"v": v, "mean": round(float(m), 1), "smooth": round(float(s), 1)}
                     for v, m, s in zip(order, means, sm)]
        contrib += np.array([curve[p.get(k)] - mu for p in points])
    score = mu + contrib
    i = int(np.argmax(score))
    boundary_flags = _pdp_boundary_flags(curves, numeric_of)
    return {"index": i,
            "params": {k: points[i][k] for k in keys},
            "score": round(float(score[i]), 1),
            "argmax_index": int(np.argmax(pnls)),
            "argmax_score": round(float(score[int(np.argmax(pnls))]), 1),
            "curves": curves,
            "boundary_flags": boundary_flags,
            "search_truncated": len(boundary_flags) > 0}


def _pdp_fmt(x):
    """Compact display string for a PDP param value in a boundary-flag message:
    10.0 -> '10' (whole-number floats read as ints), 0.4 -> '0.4', else str(x)."""
    if isinstance(x, float):
        return str(int(x)) if x == int(x) else f"{x:g}"
    return str(x)


def _pdp_boundary_flags(curves, numeric_of):
    """3C.1b — boundary-peak detector (ROADMAP #24a follow-up; the owner's concern:
    a truncated param search silently picks the edge of the tested range instead of
    being flagged).

    For every NUMERIC varying param with >=3 distinct tested values, check whether
    the SMOOTHED PDP curve (built in `pdp_plateau`, just above) peaks at the first
    or last TESTED value while still sloping toward that edge. If so, the true
    optimum likely sits OUTSIDE the tested range — the grid/auto search stopped at
    its own boundary rather than at a real optimum — so we flag it instead of
    silently reporting the edge value as "the" answer. No flag when: the peak is
    interior; an edge peak has already turned over (flat or falling one step in,
    i.e. properly captured); or the edge slope is too small to matter (see
    PDP_EDGE_SLOPE_MIN). Categorical params are never flagged — there's no ordered
    edge for them to be pinned against.

    Returns a list of dicts (possibly empty):
        {param, edge:'max'|'min', value, rel_slope, tested_min, tested_max,
         n_values, msg}
    `rel_slope` is the last smoothed step toward the edge, normalized by the
    curve's own mean level (so it reads as "% of mean" and is comparable across
    params with very different PnL scales).
    """
    flags = []
    for k, curve in curves.items():
        if not numeric_of.get(k) or len(curve) < 3:
            continue                                     # categorical, or too few tested values
        smooth = [float(d["smooth"]) for d in curve]
        values = [d["v"] for d in curve]
        argmax_idx = int(np.argmax(smooth))
        mean_level = float(np.mean(smooth))
        if argmax_idx == len(smooth) - 1 and smooth[-1] > smooth[-2]:
            edge, delta = "max", smooth[-1] - smooth[-2]
        elif argmax_idx == 0 and smooth[0] > smooth[1]:
            edge, delta = "min", smooth[0] - smooth[1]
        else:
            continue                                     # interior peak, or edge already turned over
        rel_slope = delta / (abs(mean_level) + 1e-9)
        if rel_slope <= PDP_EDGE_SLOPE_MIN:
            continue                                     # dead-flat edge — not a truncation signal
        v_star = values[argmax_idx]
        v_str = _pdp_fmt(v_star)
        pct = round(rel_slope * 100)
        if edge == "max":
            msg = (f"{k} peaked at the range edge {v_str} and is still climbing "
                   f"(slope +{pct}% of mean) — the search was truncated; "
                   f"widen {k} above {v_str} to find the true peak.")
        else:
            msg = (f"{k} peaked at the range edge {v_str} (the lowest tested value) "
                   f"and is still climbing toward lower values (slope +{pct}% of mean) "
                   f"— the search was truncated; widen {k} below {v_str} to find the true peak.")
        flags.append({"param": k, "edge": edge, "value": v_star,
                      "rel_slope": round(float(rel_slope), 3),
                      "tested_min": values[0], "tested_max": values[-1],
                      "n_values": len(values), "msg": msg})
    return flags


# ─────────────────────────────────────────────────────────────────────────────
# P3 — INTERACTION-AWARE EXPANSION (docs/SURROGATE_DISCOVERY_DESIGN.md §7 P3,
# owner-approved 2026-07-19). The plain boundary-peak detector above
# (_pdp_boundary_flags/pdp_plateau) only ever looks at a param's OWN marginal
# (averaged-over-everything-else) curve. That can hide a real edge problem: a
# knob Y whose marginal curve looks perfectly interior can still have its TRUE
# optimum escape the tested range for a SUBSET of a strong partner knob X's
# values — the marginal just averages that subset's pull away with the rest of
# the sample. `interaction_pairs` finds which knob-pairs have a strong enough
# joint (non-additive) effect to be worth checking this way; `conditional_
# boundary_flags` does the actual conditional check — restrict to the TOP and
# BOTTOM terciles of X's observed values and re-run the SAME edge-pinned-and-
# rising test (_pdp_boundary_flags) on Y's curve within each slice. Both are
# pure additions: neither is called anywhere except auto.py's
# `_auto_expand_search`, and both degrade to `[]` on any failure — an
# interaction-scan hiccup must never keep the plain 1-D expander from running.
# ─────────────────────────────────────────────────────────────────────────────
INTERACTION_MIN_POINTS = 30      # below this the joint surface is too thin to fit an honest RF
INTERACTION_STRENGTH_MIN = 0.10  # Friedman-H-style strength floor -- below this, "interaction"
                                  # is noise, not signal (matches surrogate.py's own WEAK_NORM_THRESH
                                  # order of magnitude, kept as its own constant since this is a
                                  # DIFFERENT statistic — pair strength, not a knob-vs-noise-probe verdict)
MIN_SLICE_RECORDS = 12           # a conditional slice (tercile) needs at least this many DISTINCT
                                  # sampled configs before its own PDP curve means anything
MIN_SLICE_Y_VALUES = 3           # ...and Y must vary across at least this many distinct values
                                  # within the slice (same floor _pdp_boundary_flags itself uses)


def _curve_for_param(records, param, pnl_key):
    """Build ONE param's smoothed PDP-style curve (mean PnL per observed value,
    1-2-1-kernel smoothed) over an arbitrary subset of records — the exact same
    construction `pdp_plateau` uses per-param, factored out here so P3 can build
    the identical curve on a conditional SLICE of records (a tercile) without
    duplicating pdp_plateau's own (already-tested) per-param loop inline.

    Returns (curve, is_numeric) — `curve` in the same `[{"v","mean","smooth"},...]`
    shape pdp_plateau/`_pdp_boundary_flags` use — or (None, None) if `param`
    doesn't vary across at least 3 distinct values in `records` (too thin to
    judge an edge either way)."""
    groups = {}
    for r in records:
        v = r.get(param)
        y = r.get(pnl_key)
        if v is None or y is None:
            continue
        groups.setdefault(v, []).append(float(y))
    if len(groups) < 3:
        return None, None
    numeric = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in groups)
    order = sorted(groups) if numeric else sorted(groups, key=str)
    means = np.array([float(np.mean(groups[v])) for v in order])
    sm = means.copy()
    if numeric and len(order) >= 3:
        sm[1:-1] = 0.25 * means[:-2] + 0.5 * means[1:-1] + 0.25 * means[2:]
        sm[0] = 0.6 * means[0] + 0.4 * means[1]
        sm[-1] = 0.6 * means[-1] + 0.4 * means[-2]
    curve = [{"v": v, "mean": round(float(m), 1), "smooth": round(float(s), 1)}
             for v, m, s in zip(order, means, sm)]
    return curve, numeric


def _edge_flag_for_curve(param, curve):
    """One-param convenience wrapper over `_pdp_boundary_flags` (reuses its
    exact PDP_EDGE_SLOPE_MIN threshold/logic — no threshold duplicated here) —
    returns that single param's flag dict, or None if it isn't edge-pinned-and-
    rising."""
    flags = _pdp_boundary_flags({param: curve}, {param: True})
    return flags[0] if flags else None


def interaction_pairs(records, pkeys, dp, top_k=4, seed=42, pnl_key="total_pnl"):
    """P3 pair selection — fit ONE small RandomForestRegressor on the encoded
    `records` and score every numeric-param pair with the SAME Friedman-H-style
    2-way-PD-variance-ratio statistic `augur_engine.surrogate` already computes
    for its own bake-off `top_interactions` cards (`_all_pair_strengths` /
    `_pair_strength`) — reused here rather than re-derived, so P3's notion of
    "strong pair" is identical to the one the surrogate bake-off (#31) already
    shows the owner. `surrogate.py` never imports this module, so importing it
    here (lazily, inside the try/except) is not circular.

    Returns up to `top_k` pairs `{param_a, param_b, strength}` with
    strength >= INTERACTION_STRENGTH_MIN, strongest first, or `[]` whenever
    there isn't enough signal (< INTERACTION_MIN_POINTS usable records, or
    fewer than 2 varying numeric params) or the fit itself fails for ANY
    reason — wrapped in a blanket try/except by design: an interaction-scan
    failure must never keep the plain 1-D auto-expand round from running.
    """
    try:
        from .surrogate import _Encoder, _all_pair_strengths
        from sklearn.ensemble import RandomForestRegressor

        recs = [r for r in (records or []) if isinstance(r, dict) and r.get(pnl_key) is not None]
        if len(recs) < INTERACTION_MIN_POINTS:
            return []
        numeric_pkeys = [k for k in pkeys
                        if isinstance(dp.get(k), dict) and dp[k].get("type") in ("int", "float")]
        varying = [k for k in numeric_pkeys if len({r.get(k) for r in recs}) > 1]
        if len(varying) < 2:
            return []

        pts = [dict(r, pnl=float(r.get(pnl_key, 0) or 0)) for r in recs]
        enc = _Encoder(pkeys, dp, pts)
        X = enc.transform(pts)
        y = np.array([p["pnl"] for p in pts], dtype=float)

        rf = RandomForestRegressor(n_estimators=100, max_depth=5, random_state=int(seed), n_jobs=1)
        rf.fit(X, y)

        ranked = _all_pair_strengths(rf, varying, pts, enc, seed)
        out = [{"param_a": a, "param_b": b, "strength": round(float(s), 3)}
               for (a, b, s, _av, _bv, _pd2d) in ranked if s >= INTERACTION_STRENGTH_MIN]
        return out[:max(0, int(top_k))]
    except Exception:
        return []


def conditional_boundary_flags(records, pkeys, dp, pairs, pnl_key="total_pnl"):
    """P3 — interaction-aware conditional boundary flags (docs/
    SURROGATE_DISCOVERY_DESIGN.md §7 P3): the follow-through on `interaction_pairs`
    above. For each strong pair (X, Y) (tried in BOTH directions — either knob
    can be the one whose range is truncated), restrict `records` to the TOP and
    BOTTOM terciles of X's observed values (sorted by X, top/bottom third of
    the ROWS, not distinct values) and, within EACH slice, build Y's smoothed
    1-D curve (`_curve_for_param`, the identical construction `pdp_plateau`
    itself uses) and test it with the SAME edge-pinned-and-rising rule
    `_pdp_boundary_flags` applies everywhere else (includes its >=2%-of-mean
    "still rising" floor and its own >=3-distinct-value floor).

    A flag is only emitted for Y when:
      - Y is numeric (a categorical/bool knob is never "widened"), AND
      - Y's UNCONDITIONAL curve (over ALL of `records`, not just the slice) is
        NOT already flagged — if it is, the plain 1-D boundary detector already
        owns that param; P3 only adds knobs the 1-D detector's own marginal
        view is hiding, AND
      - the slice clears both size guards (>= MIN_SLICE_RECORDS DISTINCT
        param-signature rows, >= MIN_SLICE_Y_VALUES distinct Y values), AND
      - Y is edge-pinned-and-rising in EITHER the high or the low slice (if
        both are, the slice with the larger `rel_slope` wins — one flag per
        (X, Y) direction, not two).

    Each param Y is flagged AT MOST ONCE overall (first — i.e. strongest-pair —
    hit wins; `pairs` is expected pre-sorted strongest-first, e.g.
    `interaction_pairs`'s own output), so the caller never has to reconcile two
    different partners' conflicting claims about the same knob.

    Returns a list of dicts (possibly empty):
        {param, partner, slice:'high'|'low', edge:'max'|'min', value,
         rel_slope, msg}
    `msg` names the pair in plain language, e.g. "y widened because the joint
    surface with x shows the optimum escaping this range when x is high — ...".
    Wrapped in a blanket try/except returning `[]` — same "never kill a round"
    contract as `interaction_pairs`.
    """
    try:
        recs = [r for r in (records or []) if isinstance(r, dict) and r.get(pnl_key) is not None]
        if not recs:
            return []
        numeric_pkeys = {k for k in pkeys
                         if isinstance(dp.get(k), dict) and dp[k].get("type") in ("int", "float")}

        out = []
        seen_targets = set()
        for pair in (pairs or []):
            a, b = pair.get("param_a"), pair.get("param_b")
            if a not in numeric_pkeys or b not in numeric_pkeys:
                continue
            for X, Y in ((a, b), (b, a)):
                if Y in seen_targets:
                    continue
                uncurve, unum = _curve_for_param(recs, Y, pnl_key)
                if uncurve is None or not unum:
                    continue
                if _edge_flag_for_curve(Y, uncurve):
                    continue          # already caught by the plain 1-D detector -- P3 stays out of its way
                try:
                    xs = sorted(recs, key=lambda r: float(r.get(X)))
                except (TypeError, ValueError):
                    continue
                n = len(xs)
                tercile = n // 3
                if tercile < 1:
                    continue
                slices = {"low": xs[:tercile], "high": xs[-tercile:]}
                candidates = []
                for slice_name, slice_recs in slices.items():
                    sig_set = {tuple(sorted((k, r.get(k)) for k in pkeys)) for r in slice_recs}
                    if len(sig_set) < MIN_SLICE_RECORDS:
                        continue
                    ycurve, ynum = _curve_for_param(slice_recs, Y, pnl_key)
                    if ycurve is None or not ynum or len(ycurve) < MIN_SLICE_Y_VALUES:
                        continue
                    flag = _edge_flag_for_curve(Y, ycurve)
                    if flag:
                        candidates.append((slice_name, flag, slice_recs))
                if not candidates:
                    continue
                slice_name, flag, slice_recs = max(candidates, key=lambda c: c[1]["rel_slope"])
                seen_targets.add(Y)
                level = "high" if slice_name == "high" else "low"
                msg = (f"{Y} widened because the joint surface with {X} shows the optimum "
                       f"escaping this range when {X} is {level} — {flag['msg']}")
                out.append({"param": Y, "partner": X, "slice": slice_name,
                            "edge": flag["edge"], "value": flag["value"],
                            "rel_slope": flag["rel_slope"], "msg": msg})
        return out
    except Exception:
        return []


def ensemble_blend(bar_pnls, buckets=50):
    """Equal-weight top-K ensemble (board §6 · Carl §7.1).

    `bar_pnls` = list of K aligned per-bar NET-PnL arrays (one per config, length =
    #bars). Allocating 1/K of capital to each config gives a portfolio whose per-bar
    PnL is the mean of the K series: its total PnL is the average of the K totals
    (so LOWER than the rank-1 config by construction), but its drawdown is usually
    SHALLOWER because the configs don't all dip at once — that's the whole point.
    The honest verdict is on RECOVERY (profit ÷ drawdown), not raw $.

    Returns the blend vs the single best (rank-1) config, the diversification
    (avg pairwise correlation of the configs on chronological buckets — lower = more
    diversified), and downsampled equity curves for the web. None if < 2 configs.
    """
    A = np.asarray(bar_pnls, float)
    if A.ndim != 2 or A.shape[0] < 2:
        return None
    k, nb = A.shape

    def _dscurve(inc, n=100):
        cum = np.cumsum(inc)
        if len(cum) > n:
            step = len(cum) / n
            cum = [cum[int(i * step)] for i in range(n)]
        return [round(float(x), 1) for x in cum]

    def _st(inc):
        cum = np.cumsum(inc)
        tot = float(cum[-1]); dd = _max_dd(inc)
        return {"total_pnl": round(tot, 1), "max_drawdown": round(dd, 1),
                "recovery": (round(tot / abs(dd), 2) if dd < -1e-9
                             else (999.0 if tot > 0 else 0.0))}

    ens_inc = A.mean(axis=0)                       # equal-weight portfolio
    blend, best = _st(ens_inc), _st(A[0])

    # diversification: correlate the configs on ~`buckets` chronological chunks
    # (per-bar PnL is too sparse — mostly zeros — to correlate directly).
    bsz = max(1, nb // int(buckets))
    B = np.array([A[:, i:i + bsz].sum(axis=1) for i in range(0, nb, bsz)]).T
    cors = []
    for i in range(k):
        for j in range(i + 1, k):
            a, b = B[i], B[j]
            if a.std() > 1e-9 and b.std() > 1e-9:
                cors.append(float(np.corrcoef(a, b)[0, 1]))
    avg_cor = round(float(np.mean(cors)), 3) if cors else None

    return {
        "k": int(k), "blend": blend, "best": best,
        "avg_corr": avg_cor,
        "recovery_gain": round(blend["recovery"] - best["recovery"], 2),
        "pnl_kept_pct": (round(100.0 * blend["total_pnl"] / best["total_pnl"], 1)
                         if best["total_pnl"] else None),
        "blend_curve": _dscurve(ens_inc), "best_curve": _dscurve(A[0]),
        "improved": bool(blend["recovery"] > best["recovery"]),
    }


def conformal_pnl_band(pnls, alpha=0.2, cal_frac=0.5, seed=42):
    """Split-conformal prediction interval for a single trade's NET PnL (board §4).

    Distribution-free: split the trades into calibration/test, build a symmetric
    interval around the calibration median whose half-width is the conformal quantile
    of |pnl − median|, then MEASURE the coverage on the untouched test split. The
    self-check is the point — a valid 80% band should actually cover ~80% of held-out
    trades. Units are POINTS (the web multiplies by the contract value)."""
    p = np.asarray([float(x) for x in pnls], float)
    n = len(p)
    if n < 60:
        return None
    rng = np.random.RandomState(int(seed))
    perm = rng.permutation(n)
    ncal = max(20, int(n * cal_frac))
    cal, test = p[perm[:ncal]], p[perm[ncal:]]
    med = float(np.median(cal))
    scores = np.abs(cal - med)
    lvl = min(1.0, np.ceil((ncal + 1) * (1 - alpha)) / ncal)
    q = float(np.quantile(scores, lvl, method="higher"))
    lo, hi = med - q, med + q
    cov = float(np.mean((test >= lo) & (test <= hi))) if len(test) else None
    return {"alpha": round(float(alpha), 2), "coverage_target": round(1 - float(alpha), 2),
            "coverage_measured": (round(cov, 3) if cov is not None else None),
            "lo": round(lo, 2), "hi": round(hi, 2), "median": round(med, 2),
            "half_width": round(q, 2), "n": int(n),
            "calibrated": bool(cov is not None and abs(cov - (1 - alpha)) <= 0.07)}


def strategy_pnl_units(mod):
    """What a strategy file says its trade results are in: "usd", "points", or None when it says nothing
    (module constant PNL_UNITS, see docs in book.py)."""
    u = str(getattr(mod, "PNL_UNITS", "") or "").strip().lower()
    return u if u in ("usd", "points") else None


_UNITS_MIN_CORR = 0.97      # files that trade their own chart: 0.99 and more; stock baskets: 0.73 and less (12-24)


def _usd_price_link(T):
    """(kind, slope, intercept) that prices a move of the chart in the file's own dollars, or None.

    Fitted on the file's own trades: result = intercept + slope * move, with the move either as a share of the
    entry price (fixed money per trade) or in points (fixed contracts), whichever fits better. A file whose
    result does not follow the chart it runs on (a basket of other stocks) has no such link."""
    if any(len(t) < 6 or t[4] is None or t[5] is None or not float(t[4]) > 0 for t in T):
        return None
    y = np.array([float(t[2]) for t in T])
    ep = np.array([float(t[4]) for t in T])
    mv = np.array([1.0 if float(t[3]) > 0 else -1.0 for t in T]) * (np.array([float(t[5]) for t in T]) - ep)
    best = None
    for kind, x in (("share", mv / ep), ("points", mv)):
        if not (np.std(x) > 0 and np.std(y) > 0):
            continue
        r = float(np.corrcoef(x, y)[0, 1])
        if r >= _UNITS_MIN_CORR and (best is None or r > best[0]):
            k, a = np.polyfit(x, y, 1)
            best = (r, kind, float(k), float(a))
    return best[1:] if best else None


def _looks_like_points(T, highs, lows, cost_pts, sizes):
    """For a file that does not name its units: per contract, a result in points can never be more than the high-low
    range while the trade was open, plus cost. 158 judged runs: at most 0.12 % of the trades over. The same trades at
    2 dollars a point: 11 % or more. Limit 2 %. A file with its own size rule that does not hand the sizes back gets no line."""
    if highs is None or lows is None:
        return False
    H, L = np.asarray(highs, float), np.asarray(lows, float)
    over = 0
    for t, z in zip(T, sizes):
        a, b = max(0, int(t[0]) - 1), min(len(H), int(t[1]) + 1)
        reach = float(H[a:b].max() - L[a:b].min()) if b > a else 0.0
        over += abs(float(t[2])) > z * (reach + abs(float(cost_pts))) + 1e-9
    return over <= 0.02 * len(T)


def causal_entry_test(trades, closes, cost_pts=0.0, n_sims=1000, seed=42, units="points", highs=None, lows=None,
                      sizes=None):
    """Does the ENTRY RULE carry signal, or is the edge just market exposure? (board §7)

    Randomization test: keep each trade's direction (side) and holding length, but move
    every entry to a RANDOM bar; exit at the close that many bars later. Repeat n_sims
    times to build a null of 'same bets, random timing', then read where the real total
    sits. High percentile → entry timing has genuine predictive content. Needs 5-tuple
    trades (side at t[3]). CAVEAT: random trades exit at close, not the strategy's
    stop/target — so this isolates entry-timing/direction skill, not the exit logic.

    UNITS (2026-12-24). The random trades are priced from the chart, in points. A file that reports dollars was
    compared with those points and read 100 on every run. `units` says what t[2] is: "points" = as before;
    "usd" = the random trades are priced in the file's own dollars (see _usd_price_link), and there is no
    answer when the file does not trade this chart; None = the file does not say, so the trades must look like
    points or there is no answer. No answer = None, and the card shows no line."""
    C = np.asarray(closes, float)
    nb = len(C)
    T = [t for t in trades if len(t) >= 4]
    if len(T) < 30 or nb < 50:
        return None
    z = np.ones(len(T))
    if sizes is not None and len(sizes) == len(T) == len(trades):
        own = np.array([float(v) if v is not None else np.nan for v in sizes])
        if np.isfinite(own).all() and (own > 0).all():
            z = own                                      # contracts per trade, so the random trades carry the same size
    durs = np.array([max(1, int(t[1]) - int(t[0])) for t in T])
    sides = np.array([1.0 if float(t[3]) > 0 else -1.0 for t in T])
    m = len(T)
    maxd = int(durs.max())
    if nb - maxd - 1 <= 0:
        return None
    link = None
    if units == "usd":
        link = _usd_price_link(T)
        if link is None:
            return None
    elif units != "points" and not _looks_like_points(T, highs, lows, cost_pts, z):
        return None
    real = float(sum(float(t[2]) for t in T))           # NET (costs already in t[2])
    rng = np.random.RandomState(int(seed))
    nulls = np.empty(int(n_sims))
    for s in range(int(n_sims)):
        e = rng.randint(0, nb - maxd - 1, size=m)
        move = sides * (C[e + durs] - C[e])
        if link is None:
            nulls[s] = float(np.sum(z * move)) - float(z.sum()) * float(cost_pts)
        else:                                            # the intercept is in `real` too, so it cancels out
            nulls[s] = float(np.sum(link[1] * (move / C[e] if link[0] == "share" else move))) + m * link[2]
    pct = float((nulls < real).mean()) * 100.0
    return {"real_total_pts": round(real, 1),
            "null_median_pts": round(float(np.median(nulls)), 1),
            "null_p95_pts": round(float(np.percentile(nulls, 95)), 1),
            "percentile": round(pct, 1), "n_sims": int(n_sims), "n_trades": m,
            "verdict": ("entry timing carries real signal" if pct >= 95 else
                        ("modest signal" if pct >= 80 else
                         "weak / none — edge ≈ market exposure"))}


def synthetic_day_bootstrap(trades, index, n_sims=800, seed=42):
    """Alternate-history stress via a trading-DAY bootstrap (board §8).

    Group trades into trading days (by entry date), then resample whole days WITH
    REPLACEMENT to build n_sims synthetic histories of the same length. Unlike the
    Monte-Carlo pill (which reorders the exact realized trades), this changes the
    COMPOSITION of days — some days repeat, some drop — so it answers 'how would a
    different mix of market days have gone'. Reports the PnL spread + a bad-case
    drawdown + how often the run stays profitable. CAVEAT: treats days as exchangeable
    (ignores regime persistence across days). Points; web ×contract value."""
    import pandas as pd
    T = [t for t in trades if len(t) >= 3]
    if len(T) < 40 or index is None:
        return None
    ts = pd.DatetimeIndex(index)
    if ts.tz is not None:
        ts = ts.tz_localize(None)
    day_pnls = {}
    for t in T:
        d = ts[min(int(t[0]), len(ts) - 1)].date()
        day_pnls[d] = day_pnls.get(d, 0.0) + float(t[2])
    days = sorted(day_pnls)
    vals = np.array([day_pnls[d] for d in days], float)
    nd = len(vals)
    if nd < 30:
        return None
    rng = np.random.RandomState(int(seed))
    tot = np.empty(int(n_sims)); mdd = np.empty(int(n_sims))
    for s in range(int(n_sims)):
        seq = vals[rng.randint(0, nd, size=nd)]
        cum = np.cumsum(seq); peak = np.maximum.accumulate(cum)
        tot[s] = float(cum[-1]); mdd[s] = float((cum - peak).min())
    return {"n_days": int(nd), "n_sims": int(n_sims),
            "real_total_pts": round(float(vals.sum()), 1),
            "p05_total_pts": round(float(np.percentile(tot, 5)), 1),
            "p50_total_pts": round(float(np.percentile(tot, 50)), 1),
            "p95_total_pts": round(float(np.percentile(tot, 95)), 1),
            "worst5_maxdd_pts": round(float(np.percentile(mdd, 5)), 1),
            "prob_profit": round(float((tot > 0).mean()) * 100.0, 1)}


def lead_lag(arrays_a, arrays_b, name_a="A", name_b="B", max_lag=6):
    """Cross-instrument lead-lag (board §7): does A lead B (or B lead A) at the bar scale?

    Aligns the two closes on common timestamps, takes log returns, and reports:
      • cross-correlation at lags −max..+max (lag k>0 = A's move at t predicts B's at t+k,
        i.e. A LEADS B) — the peak nonzero lag + its correlation, and the contemporaneous r;
      • a native Granger F-test each direction (do A's lagged returns improve the prediction
        of B's next return beyond B's own lags? and vice-versa) — numpy OLS, no statsmodels;
      • a plain verdict. At 5-min bars on efficient index futures the honest answer is often
        'contemporaneous — no usable lead-lag' (it lives at the tick scale) — that's a real,
        useful finding, not a failure. numpy/scipy-only. None if the series barely overlap.
    """
    import pandas as pd
    ia = pd.DatetimeIndex(arrays_a["index"]); ib = pd.DatetimeIndex(arrays_b["index"])
    if ia.tz is not None:
        ia = ia.tz_localize(None)
    if ib.tz is not None:
        ib = ib.tz_localize(None)
    ca = pd.Series(np.asarray(arrays_a["close"], float), index=ia)
    cb = pd.Series(np.asarray(arrays_b["close"], float), index=ib)
    df = pd.concat([ca.rename("a"), cb.rename("b")], axis=1, join="inner").dropna()
    if len(df) < 500:
        return None
    ra = np.log(df["a"].to_numpy())
    rb = np.log(df["b"].to_numpy())
    ra = np.diff(ra); rb = np.diff(rb)
    n = len(ra)

    def _xc(x, y, k):
        if k > 0:
            xa, ya = x[:-k], y[k:]
        elif k < 0:
            xa, ya = x[-k:], y[:k]
        else:
            xa, ya = x, y
        if len(xa) < 30 or xa.std() < 1e-12 or ya.std() < 1e-12:
            return 0.0
        return float(np.corrcoef(xa, ya)[0, 1])

    lags = list(range(-int(max_lag), int(max_lag) + 1))
    xc = [{"lag": k, "corr": round(_xc(ra, rb, k), 4)} for k in lags]
    contemp = next(d["corr"] for d in xc if d["lag"] == 0)
    peak = max((d for d in xc if d["lag"] != 0), key=lambda d: abs(d["corr"]))

    def _granger(src, tgt, L):
        N = len(tgt); rows = N - L
        if rows < 60:
            return None
        Yt = tgt[L:]
        own = np.column_stack([tgt[L - i - 1:N - i - 1] for i in range(L)])
        srl = np.column_stack([src[L - i - 1:N - i - 1] for i in range(L)])
        X0 = np.column_stack([np.ones(rows), own])
        X1 = np.column_stack([X0, srl])

        def _rss(X, y):
            beta, *_ = np.linalg.lstsq(X, y, rcond=None)
            r = y - X @ beta
            return float(r @ r)
        rss0, rss1 = _rss(X0, Yt), _rss(X1, Yt)
        if rss1 <= 1e-18 or rss0 <= rss1:
            F = 0.0
        else:
            F = ((rss0 - rss1) / L) / (rss1 / (rows - X1.shape[1]))
        try:
            p = float(_sst.f.sf(F, L, rows - X1.shape[1]))
        except Exception:
            p = None
        return {"F": round(float(F), 2), "p": (round(p, 4) if p is not None else None)}

    L = min(int(max_lag), 5)
    g_ab = _granger(ra, rb, L)
    g_ba = _granger(rb, ra, L)

    tradeable = abs(peak["corr"]) >= 0.05
    if not tradeable:
        verdict = "contemporaneous — no usable lead-lag at this timeframe (it lives at the tick scale)"
    elif peak["lag"] > 0:
        verdict = f"{name_a} leads {name_b} by {peak['lag']} bar(s)"
    else:
        verdict = f"{name_b} leads {name_a} by {abs(peak['lag'])} bar(s)"
    gsig = ((g_ab and (g_ab.get("p") or 1) < 0.05) or (g_ba and (g_ba.get("p") or 1) < 0.05))
    note = ("Granger tests 'significant' here (p≈0) — but that's the huge sample, not an "
            "edge: the lag correlations are tiny, so it's statistically real, not tradeable."
            if (gsig and not tradeable) else "")
    return {"a": name_a, "b": name_b, "n": int(n), "bars": int(len(df)),
            "contemp_corr": round(float(contemp), 3),
            "peak_lag": int(peak["lag"]), "peak_corr": round(float(peak["corr"]), 4),
            "tradeable": bool(tradeable),
            "xcorr": xc, "granger_a_to_b": g_ab, "granger_b_to_a": g_ba,
            "verdict": verdict, "note": note}


def serial_dependence(arrays, max_lag=10):
    """Serial dependence of returns (board §1): momentum, mean-reversion, or random walk?

    ACF of bar log-returns at lags 1..max_lag (with the ±1.96/√n significance band) + a
    variance-ratio test (VR(q) = Var(q-bar return) / q·Var(1-bar return): >1 trending,
    <1 mean-reverting, ≈1 random). Tells you which strategy FAMILY the data structurally
    supports before you fit anything. numpy-only. None if too few bars.
    """
    c = np.asarray(arrays["close"], float)
    r = np.diff(np.log(c))
    r = r[np.isfinite(r)]
    n = len(r)
    if n < 500:
        return None
    r = r - r.mean()
    var = float((r * r).mean())
    acf = []
    for k in range(1, int(max_lag) + 1):
        if k >= n:
            break
        a = float((r[:-k] * r[k:]).mean() / var) if var > 0 else 0.0
        acf.append({"lag": k, "acf": round(a, 4)})
    band = round(1.96 / math.sqrt(n), 4)

    def _vr(q):
        if q >= n or var <= 0:
            return None
        m = (n // q) * q
        agg = np.add.reduceat(r[:m], np.arange(0, m, q))
        return round(float(agg.var() / (q * var)), 3)

    lag1 = acf[0]["acf"] if acf else 0.0
    if abs(lag1) < band:
        verdict = "≈ random walk — weak serial dependence (both momentum & fade edges are thin here)"
    elif lag1 > 0:
        verdict = "momentum — positive autocorrelation (breakouts have structural support)"
    else:
        verdict = "mean-reverting — negative autocorrelation (fades have structural support)"
    return {"n": int(n), "lag1_acf": round(float(lag1), 4), "sig_band": band,
            "vr5": _vr(5), "vr10": _vr(10), "acf": acf, "verdict": verdict}


def vif_collinearity(X, names, sample=20000, seed=42, high=5.0):
    """Variance Inflation Factor per feature (board §2): VIF_j = 1/(1−R²_j), where R²_j is
    from regressing feature j on all the others. VIF ≳ 5 = that input is largely a linear
    combo of the rest (redundant) — it muddies gate importance + calibration. numpy-only."""
    X = np.asarray(X, float)
    if X.ndim != 2 or X.shape[0] < 50 or X.shape[1] < 2:
        return None
    if len(X) > int(sample):
        rng = np.random.RandomState(int(seed))
        X = X[rng.choice(len(X), int(sample), replace=False)]
    Xs = (X - X.mean(0)) / (X.std(0) + 1e-12)
    p = Xs.shape[1]
    out = []
    for j in range(p):
        y = Xs[:, j]; A = np.delete(Xs, j, axis=1)
        A1 = np.column_stack([np.ones(len(A)), A])
        beta, *_ = np.linalg.lstsq(A1, y, rcond=None)
        resid = y - A1 @ beta
        ss_res = float(resid @ resid); ss_tot = float(((y - y.mean()) ** 2).sum())
        r2 = (1 - ss_res / ss_tot) if ss_tot > 0 else 0.0
        vif = 1.0 / max(1e-6, 1 - r2)
        out.append({"name": names[j], "vif": round(float(min(vif, 999.0)), 2)})
    out.sort(key=lambda d: d["vif"], reverse=True)
    n_high = sum(1 for d in out if d["vif"] >= float(high))
    return {"features": out, "n_high": int(n_high), "high_threshold": float(high),
            "verdict": (f"{n_high} feature(s) collinear (VIF ≥ {high:.0f}) — candidates to drop"
                        if n_high else "no collinearity — the entry inputs are independent")}


def ensemble_ccmp(bar_pnls, train_frac=0.7, iters=80):
    """Stacking / convex-combination (CCMP · hillclimbers, board §6): instead of the
    equal-weight 1/K blend, greedily hill-climb weights on a TRAIN split (Caruana et al.
    ensemble selection — repeatedly add, with replacement, the config that most improves
    the blend's recovery), then test the weighted blend vs equal-weight on a held-out TEST
    split. Weights = normalized selection counts. If the weighted blend doesn't beat
    equal-weight OUT-OF-SAMPLE, the configs are too correlated to reweight — equal-weight
    wins (the honest, common outcome). numpy-only. None if too few bars."""
    A = np.asarray(bar_pnls, float)
    if A.ndim != 2 or A.shape[0] < 2:
        return None
    k, nb = A.shape
    cut = int(nb * float(train_frac))
    if cut < 50 or nb - cut < 50:
        return None
    tr, te = A[:, :cut], A[:, cut:]

    def _rec(inc):
        cum = np.cumsum(inc); tot = float(cum[-1])
        peak = np.maximum.accumulate(cum); dd = float((cum - peak).min())
        return (tot / abs(dd)) if dd < -1e-9 else (999.0 if tot > 0 else 0.0)

    counts = np.zeros(k); cur = np.zeros(cut)
    for _ in range(int(iters)):
        best_j, best_m = 0, -1e18
        for j in range(k):
            m = _rec(cur + tr[j])
            if m > best_m:
                best_m, best_j = m, j
        cur = cur + tr[best_j]; counts[best_j] += 1
    w = counts / counts.sum() if counts.sum() else np.full(k, 1.0 / k)
    rw = _rec((w[:, None] * te).sum(0))     # weighted blend, OOS
    re = _rec(te.mean(0))                    # equal-weight blend, OOS
    improved = bool(rw > re + 1e-9)
    return {"k": int(k), "weights": [round(float(x), 3) for x in w],
            "oos_weighted_recovery": round(rw, 2), "oos_equal_recovery": round(re, 2),
            "improved": improved,
            "verdict": (f"stacking beats equal-weight out-of-sample ({rw:.2f} vs {re:.2f})"
                        if improved else
                        f"equal-weight wins out-of-sample — configs too correlated to reweight "
                        f"({re:.2f} vs {rw:.2f})")}


def edge_significance(pnls, n_boot=1000, seed=42):
    """Is the edge statistically real? (board §4, Carl §10 hypothesis testing)

    One-sample test on per-trade NET PnL: is the mean > 0? Reports the t-stat + two-sided
    p-value, a 95% t-CI and a bootstrap 95% CI on the mean, and the share of bootstrap
    resamples that stay profitable. Complements the Deflated Sharpe (which haircuts for
    multiple testing) with a plain, direct significance read. Units: points (web ×contract).
    numpy/scipy-only. None if too few trades / zero variance."""
    p = np.asarray([float(x) for x in pnls], float)
    n = len(p)
    if n < 30:
        return None
    mean = float(p.mean()); sd = float(p.std(ddof=1))
    if sd <= 0:
        return None
    se = sd / math.sqrt(n)
    t = mean / se
    pval = float(2 * _sst.t.sf(abs(t), n - 1))
    tcrit = float(_sst.t.ppf(0.975, n - 1))
    ci = (mean - tcrit * se, mean + tcrit * se)
    rng = np.random.RandomState(int(seed))
    bmeans = p[rng.randint(0, n, size=(int(n_boot), n))].mean(axis=1)
    bci = (float(np.percentile(bmeans, 2.5)), float(np.percentile(bmeans, 97.5)))
    sig = bool(pval < 0.05 and mean > 0)
    return {"n": int(n), "mean_pnl": round(mean, 3), "t_stat": round(float(t), 2),
            "p_value": round(pval, 5),
            "ci95": [round(ci[0], 3), round(ci[1], 3)],
            "boot_ci95": [round(bci[0], 3), round(bci[1], 3)],
            "boot_prob_profit": round(float((bmeans > 0).mean()) * 100.0, 1),
            "significant": sig,
            "verdict": (f"edge is significant (p={pval:.4f}, mean > 0)" if sig else
                        (f"mean not significantly > 0 (p={pval:.3f})" if mean > 0
                         else "mean per-trade PnL is negative"))}


def power_stats(pnls, claimed_per_trade=None, alpha=0.05, target_power=0.80):
    """#94 statistical power for the lockbox verdict — is the lockbox big enough to
    actually DETECT the edge the strategy claims, or could a real (small) edge simply
    have gone unnoticed at this sample size? A lockbox that PASSES (PnL>0, PF>=1) can
    still be underpowered -- complements edge_significance (which asks "is THIS edge
    significant") by asking "how big an edge could this many trades even detect".

    pnls              : per-trade PnLs from the lockbox. Units: same as everywhere
                        else in this module -- points, or the caller's own scale.
    claimed_per_trade : the edge under test (e.g. the SAME champion's mean per-trade
                        PnL over the optimize/in-sample window, in the SAME units as
                        `pnls`) -- optional; when given, computes achieved_power/
                        powered for THIS claim at THIS lockbox's sample size.
    alpha / target_power : labels the returned significance/power bar (default
                        one-sided 0.05 / 80% power) -- the z-values used below
                        (z_alpha=1.6449, z_power=0.8416) are the fixed one-sided
                        critical values for exactly those defaults (see module-level
                        note below); they are not recomputed from these two args.

    n < 3 or zero-variance PnLs -> {"error": "insufficient lockbox trades", "n": n}
    (can't estimate a standard error at all).

    mde_per_trade  : the minimum per-trade edge this lockbox's sample size COULD
                     detect at `target_power` power / `alpha` significance (one-sided
                     z-approximation: (z_alpha + z_power) * se) -- an edge smaller
                     than this would likely go undetected even if it were real.
    achieved_power : power (one-sided z-test) to detect `claimed_per_trade` at THIS
                     lockbox's se, via the normal CDF Phi(x) = 0.5*(1+erf(x/sqrt(2)))
                     -- math.erf only, no scipy.
    powered        : achieved_power >= target_power.

    Pure stdlib math (no scipy, no numpy) -- deliberately dependency-light so a
    validate.py call site can compute this with zero new imports.
    """
    n = len(pnls or [])
    if n < 3:
        return {"error": "insufficient lockbox trades", "n": int(n)}
    vals = [float(x) for x in pnls]
    mean = sum(vals) / n
    var = sum((x - mean) ** 2 for x in vals) / (n - 1)   # sample variance, ddof=1
    sd = math.sqrt(var)
    if sd == 0:
        return {"error": "insufficient lockbox trades", "n": int(n)}
    se = sd / math.sqrt(n)
    # One-sided critical values for the DEFAULT alpha=0.05 / target_power=0.80 (no
    # scipy/inverse-normal solver available -- see docstring: these are fixed
    # constants, not a function of the `alpha`/`target_power` arguments above).
    z_alpha = 1.6449
    z_power = 0.8416
    mde = (z_alpha + z_power) * se
    out = {"n": int(n), "sd": round(sd, 4), "se": round(se, 4),
           "mde_per_trade": round(mde, 4), "claimed_per_trade": claimed_per_trade,
           "achieved_power": None, "powered": None,
           "alpha": alpha, "target_power": target_power}
    if claimed_per_trade is not None:
        z = float(claimed_per_trade) / se - z_alpha
        phi = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
        out["achieved_power"] = round(phi, 4)
        out["powered"] = bool(phi >= target_power)
    return out


def _within_session_mask(arrays, m):
    """Boolean mask (length m = #returns) keeping only WITHIN-session returns — drops the
    overnight / session-boundary jump between the last bar of one day and the first of the
    next (those fake extreme tails and inflate open-bar vol). Uses day_id if present, else
    the index date; all-True fallback."""
    did = arrays.get("day_id")
    if did is not None:
        did = np.asarray(did)
        if len(did) >= m + 1:
            return did[1:m + 1] == did[:m]
    idx = arrays.get("index")
    if idx is not None:
        import pandas as pd
        dn = pd.DatetimeIndex(idx).normalize().asi8
        if len(dn) >= m + 1:
            return dn[1:m + 1] == dn[:m]
    return np.ones(m, dtype=bool)


def return_tailfit(arrays, sample=40000, seed=42):
    """Fat-tail fit of returns (board §1, Carl §13 finance): fit a Student-t to bar
    log-returns and report the degrees of freedom (lower = fatter tails; <~4 = extreme),
    excess kurtosis, and the empirical 1%/99% tail moves (a per-bar VaR read) vs what a
    Normal would predict. Fat tails = the Monte-Carlo / tail-VaR sizing actually matters.
    scipy-only. None if too few bars."""
    c = np.asarray(arrays["close"], float)
    r = np.diff(np.log(c))
    r = r[_within_session_mask(arrays, len(r))]   # drop overnight/session-boundary jumps
    r = r[np.isfinite(r)]
    n = len(r)
    if n < 500:
        return None
    mu = float(r.mean()); sd = float(r.std())
    kurt = float(_sst.kurtosis(r))
    rf = r
    if n > int(sample):
        rng = np.random.RandomState(int(seed))
        rf = r[rng.choice(n, int(sample), replace=False)]
    try:
        df, _loc, _scale = _sst.t.fit(rf)
    except Exception:
        return None
    q01 = float(np.percentile(r, 1)); q99 = float(np.percentile(r, 99))
    norm_q01 = mu - 2.326 * sd
    ratio = round(q01 / norm_q01, 2) if abs(norm_q01) > 1e-12 else None
    if df < 4:
        verdict = f"extreme fat tails (Student-t df {df:.1f}) — size for shocks, not the normal case"
    elif df < 8:
        verdict = f"fat tails (Student-t df {df:.1f}) — heavier than normal; MC / tail-VaR sizing matters"
    else:
        verdict = f"near-normal tails (Student-t df {df:.1f})"
    return {"n": int(n), "excess_kurtosis": round(kurt, 2), "student_df": round(float(df), 2),
            "tail_1pct_bp": round(q01 * 1e4, 1), "tail_99pct_bp": round(q99 * 1e4, 1),
            "vs_normal_1pct": ratio, "verdict": verdict}


def seasonality(arrays):
    """Intraday + weekly seasonality (board §6): mean return and volatility by ET hour and
    by day-of-week — where in the session/week the action (and risk) concentrate. A clean
    seasonal profile that complements the regime report card. numpy/pandas-only."""
    idx = arrays.get("index")
    c = np.asarray(arrays["close"], float)
    if idx is None or len(c) < 500:
        return None
    import pandas as pd
    ts = pd.DatetimeIndex(idx)
    if ts.tz is not None:
        ts = ts.tz_localize(None)
    r = np.diff(np.log(c))
    m = _within_session_mask(arrays, len(r))       # drop overnight/session-boundary jumps
    r = r[m]; ts2 = ts[1:][m]
    d = pd.DataFrame({"r": r, "hour": ts2.hour, "dow": ts2.dayofweek})
    byh = d.groupby("hour")["r"].agg(["mean", "std", "count"])
    byd = d.groupby("dow")["r"].agg(["mean", "std"])
    hours = [{"hour": int(h), "mean_bp": round(float(row["mean"]) * 1e4, 2),
              "vol_bp": round(float(row["std"]) * 1e4, 1), "n": int(row["count"])}
             for h, row in byh.iterrows()]
    _wd = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    dows = [{"dow": _wd[int(dd)], "mean_bp": round(float(row["mean"]) * 1e4, 2),
             "vol_bp": round(float(row["std"]) * 1e4, 1)} for dd, row in byd.iterrows()]
    peakh = max(hours, key=lambda x: x["vol_bp"]) if hours else None
    besth = max(hours, key=lambda x: x["mean_bp"]) if hours else None
    return {"by_hour": hours, "by_dow": dows,
            "peak_vol_hour": (peakh["hour"] if peakh else None),
            "best_ret_hour": (besth["hour"] if besth else None),
            "verdict": (f"vol peaks {peakh['hour']:02d}:00 ET · best avg return {besth['hour']:02d}:00"
                        if (peakh and besth) else "")}


def run_pills(arrays, *, champ_trades=None, cost_pts=0.0,
              instrument=None, timeframe="5m", session="rth", source=None,
              lb_start=None, sibling=None, include_feature_select=True, pnl_units=None,
              trade_sizes=None):
    """Shared 'method pill' bundle — the distribution-free robustness + diagnostic
    checks that Auto-Validate layers on top of a search, so Auto-Optimize can run the
    SAME set (board §1/§2/§4/§6/§7/§8). Every entry is INFORMATIONAL — none is a gate.

    `arrays`      the loaded optimize-window master arrays (open/high/low/close/index…).
    `champ_trades` the champion config's whole-window trades (rich tuples), ALREADY NET
                  of cost_pts (i.e. run through engine._apply_costs, or returned by
                  engine.run_backtest itself, which applies costs internally) — enables
                  the trade-level pills (conformal / causal / synthetic / feature-select
                  / edge-sig). COST CONTRACT (the opposite of analytics.regime_report /
                  context.build_context, which are GROSS-in): conformal_pnl_band,
                  edge_significance and synthetic_day_bootstrap take no cost_pts at all
                  and score t[2] as-is, so GROSS trades silently inflate their band
                  centre / mean / totals; causal_entry_test DOES take cost_pts, but only
                  to charge its own random-entry null simulations (built from raw
                  bar-to-bar closes, so they start gross by construction) — its `real`
                  total is summed straight from t[2], so it must already be net to sit
                  on the same footing as the nulls it's compared against. GROSS trades
                  here can also flip a near-breakeven trade's win/loss LABEL (sign of
                  t[2]) in gate_feature_select. Pass None (Auto-Optimize has no lockbox)
                  to skip the trade-level pills entirely.
    `cost_pts`    used ONLY inside causal_entry_test (to charge its null simulations —
                  see above); it is NOT applied to `champ_trades`, which must already be
                  net before this call.
    `pnl_units`   what t[2] is, from strategy_pnl_units(module); used only by causal_entry_test.
    `lb_start`    lockbox boundary — enables the lockbox-vs-history adversarial check.
                  Pass None (Auto-Optimize has no lockbox) to skip it.
    `sibling`     a cross-instrument sibling ticker for the lead-lag / Granger check.
    `include_feature_select` set False to skip gate_feature_select — measured (2026-09-09,
                  NQ 1m/16yr window) as the single most expensive pill (~28s of a ~64s total
                  bundle on that window, vs adversarial ~15s and lead_lag ~13s incl. sibling
                  load). Kept ON by default (matches prior behavior); a caller under time
                  pressure (many concurrent validates) can turn just this one off.

    Each pill is wrapped in its own try/except so one failure never suppresses the rest.
    Returns a dict of the keys that succeeded (matches the validate.py report shape):
    adversarial · acf · tailfit · seasonality · vif · conformal · causal · synthetic ·
    feature_select · edge_sig · lead_lag."""
    out = {}
    try:
        from .data import load_master_arrays, find_master
        from .ml_gate import adversarial_validation, entry_features, gate_feature_select
    except Exception:
        return out
    # ── whole-array diagnostics (cheap; no champion trades required) ──
    try:
        out["acf"] = serial_dependence(arrays)          # §1 momentum vs mean-revert
    except Exception:
        pass
    try:
        out["tailfit"] = return_tailfit(arrays)         # §1 fat-tail fit
    except Exception:
        pass
    try:
        out["seasonality"] = seasonality(arrays)        # §6 intraday/weekly seasonality
    except Exception:
        pass
    try:
        _Xf, _nf = entry_features(arrays)
        out["vif"] = vif_collinearity(_Xf, _nf)         # §2 collinearity of inputs
    except Exception:
        pass
    # ── lockbox-vs-history regime drift (Auto-Validate only) ──
    if lb_start is not None:
        try:
            out["adversarial"] = adversarial_validation(arrays, lb_start)
        except Exception:
            pass
    # ── champion trade-level robustness ──
    if champ_trades:
        try:
            out["conformal"] = conformal_pnl_band([t[2] for t in champ_trades])   # §4
        except Exception:
            pass
        try:
            out["causal"] = causal_entry_test(champ_trades, arrays.get("close"), cost_pts=cost_pts,
                                              units=pnl_units, highs=arrays.get("high"),
                                              lows=arrays.get("low"), sizes=trade_sizes)              # §7
        except Exception:
            pass
        try:
            out["synthetic"] = synthetic_day_bootstrap(champ_trades, arrays.get("index"))  # §8
        except Exception:
            pass
        if include_feature_select:
            try:
                out["feature_select"] = gate_feature_select(arrays, champ_trades)     # §2
            except Exception:
                pass
        try:
            out["edge_sig"] = edge_significance([t[2] for t in champ_trades])     # §4
        except Exception:
            pass
    # ── cross-instrument lead-lag / Granger (§7) ──
    if sibling and str(sibling).upper() != str(instrument or "").upper():
        try:
            _sm = find_master(sibling, timeframe, session, source)
            if _sm:
                out["lead_lag"] = lead_lag(arrays, load_master_arrays(_sm),
                                           name_a=str(instrument), name_b=str(sibling))
        except Exception:
            pass
    return out
