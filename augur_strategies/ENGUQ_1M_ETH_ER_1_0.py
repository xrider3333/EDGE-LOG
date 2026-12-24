"""
ENGU-Q 1m ETH - EFFICIENCY GATE (research -> candidate, battery V/W 2026-08-21)
--------------------------------------------------------------------------------
Fork of ENGUQ_1M_ETH_LIM_1_0.py (the shallow-limit engine) adding a MOMENTUM-QUALITY
gate: Kaufman efficiency ratio of the last `er_len` one-minute closes must be at least
`er_th` on the signal bar. ER = |close[i] - close[i-er_len]| / sum(|bar-to-bar moves|),
i.e. how DIRECTLY price traveled versus how much it wandered - 1.0 is a straight line,
0 is pure churn. Trailing data through bar i only; same causality convention as every
parent filter (all read the signal bar's own close).

er_th = 0 is the PARITY ANCHOR: bit-identical to ENGUQ_1M_ETH_LIM_1_0 (and with
limit_atr = 0, to the certified #226 engine: n=2843 / $434,721.12).

Battery V/W evidence (2010-06-07..2026-06-30, NQ 1m ETH, 0.533 x $20, entry-sliced LB):
  er(60)>=0.25 on the RAW entry: n 2843->1336, net $434,721->$486,413, PF 1.332->1.597,
  LB $98,488->$146,231 (67 tr), LB PF 1.493->2.645, top-10 share 0.78->0.70.
  PF gain holds in ALL FOUR eras (1.50-1.67 gated vs 1.31-1.37 control) and wins 96.4%
  of 5,000 paired block bootstraps (CI [-0.018, +0.534] - just touches zero).
  Caveats recorded: the l50 pairing is weaker (84.5%); er(60)>=0.30 collapses the
  lockbox, so the threshold plateau is one-sided - do not push er_th above 0.25.

WARNING - regime_len UNIT NOTICE, FROZEN 2026-09-07, verified by grep + measurement (do
not rescale without re-validating). `rb = int(regime_len) * 390` below counts 390-bar
BLOCKS, not calendar days, even though this file runs on the 24-hour ETH tape (~1,091
one-minute bars/day). The 2026-08-26 ETH regime rescale (commit 6da54db,
`rb = regime_len * ETH_BARS_PER_DAY`) was applied ONLY to ENGUQ_1M_ETH_1_0.py; this file
(and its LIM parent and ERW child) were deliberately left on the old 390 math. Run #309 -
the ENGU-Q family crown since 2026-09-05, THIS file with er_th=0.0 - was validated with
regime_len=10, i.e. 3,900 bars ~= 3.6 calendar days, not 10 days.

Measured on the #309 params, one continuous run sliced by entry time (NQ 1m ETH
2010-06-07..2026-06-30, split 2025-06-30, cost 0.533, mult 20):
  regime_len(blocks)  ~days  selection PF/net/EV R          top10%  held-out n/PF/net
  5                    1.8   1.469 / $445,967 / 0.321        84%    30 / 2.503 / $100,965
  7                    2.5   1.566 / $496,005 / 0.383        75%    32 / 4.559 / $109,295
  10 (CROWN)           3.6   1.661 / $505,756 / 0.439        53%    99 / 1.620 / $85,511
  14                   5.0   1.434 / $365,703 / 0.293        74%    97 / 1.655 / $88,410
  20                   7.1   1.322 / $281,113 / 0.215        75%    106 / 1.337 / $62,400
  28 (would-be 10-day at 1,091/day)  10.0  1.224 / $203,744 / 0.152  88%  118 / 1.238 / $45,647
  off                  -     1.284 / $446,125 / 0.189        56%    117 / 1.563 / $132,271

Reading: the crown's edge lives at ~3.6 days, not 10 - a GENUINE 10-day filter (the "28"
row) is WORSE than no filter at all. Rescaling this file to 1,091 would silently turn the
crown into that worse row, and run #309 (plus #310 on the LIM file and the queued ERW
validate) would stop reproducing from their own files - the run #198 lesson,
BACKTESTING_STACK.md 2026-08-08/2026-09-05. The NinjaTrader port
`EdgeLogENGUQ1m.RegimeLen` (v73.559, tools/nt/EdgeLogENGUQ1m.cs) deliberately mirrors this
same 390 math for the same reason. DO NOT rescale `regime_len` on this file without
re-validating run #309 from scratch.
"""
import numpy as np

STRATEGY_NAME = "ENGU-Q 1m ETH · EFFICIENCY GATE (research)"
DESCRIPTION = ("The shallow-limit ENGU-Q engine plus a momentum-quality gate: the Kaufman "
               "efficiency ratio of the last er_len minutes must reach er_th at the signal. "
               "er_th=0 = parity with ENGUQ_1M_ETH_LIM_1_0; battery-W champion cell is "
               "er_len 60, er_th 0.25 on the raw entry.")
VERSION = "1.0"
DIRECTION = "LONG"
TIMEFRAME = "1m"

_N_SCAN = 10  # fixed per battery-O spec

DEFAULT_PARAMS = {
    'er_len': {'default': 60, 'min': 20, 'max': 120, 'step': 10, 'type': 'int',
               'label': 'Efficiency Lookback (min)',
               'tooltip': 'Bars in the efficiency-ratio window (net move / path length).'},
    'er_th': {'default': 0.0, 'min': 0.0, 'max': 0.5, 'step': 0.05, 'type': 'float',
              'label': 'Efficiency Floor (0=off)',
              'tooltip': '0 = OFF / parity anchor. >0 = the signal bar must show at least '
                         'this efficiency ratio; 0.25 is the battery-W champion. Do not '
                         'push above 0.25 - the 0.30 cell collapses the lockbox.'},
    'limit_atr': {'default': 0.0, 'min': 0.0, 'max': 1.0, 'step': 0.05, 'type': 'float',
                  'label': 'Shallow Limit Depth (x ATR)',
                  'tooltip': '0 = OFF / parity anchor (fill at signal-bar close, identical to '
                             'ENGUQ_1M_ETH_1_0). >0 = place a resting limit this many ATR below '
                             'the signal close; scans up to 10 bars for a gap-honest fill, else '
                             'no trade.'},
    'tl_len': {'default': 170, 'min': 50, 'max': 300, 'step': 4, 'type': 'int',
              'label': 'Trendline Length (bars)',
              'tooltip': 'Bars of highs the descending trendline is fit to (must slope down).'},
    'vol_mult': {'default': 0.8, 'min': 0.0, 'max': 5.0, 'step': 0.1, 'type': 'float',
                'label': 'Volume Spike (x avg)',
                'tooltip': 'Breakout candle volume must exceed its 20-bar average x this. 0=off.'},
    'stop_mult': {'default': 1.0, 'min': 0.3, 'max': 2.0, 'step': 0.1, 'type': 'float',
                 'label': 'Stop (x risk-to-swing-low)',
                 'tooltip': 'Initial stop distance as a fraction of entry-to-swing-low.'},
    'act_R': {'default': 2.5, 'min': 0.0, 'max': 3.0, 'step': 0.5, 'type': 'float',
             'label': 'Trail Activation (R)',
             'tooltip': 'Start trailing once the trade is this many R in profit.'},
    'trail_frac': {'default': 2.5, 'min': 0.5, 'max': 4.0, 'step': 0.5, 'type': 'float',
                  'label': 'Trail Width (x risk)',
                  'tooltip': 'Trailing stop rides this far (in risk units) below the running high.'},
    'buf_atr': {'default': 0.9, 'min': 0.0, 'max': 1.0, 'step': 0.05, 'type': 'float',
               'label': 'Breakout Buffer (x ATR)',
               'tooltip': 'Close must clear the trendline by this x ATR.'},
    'min_brk': {'default': 1.3, 'min': 0.0, 'max': 3.0, 'step': 0.1, 'type': 'float',
               'label': 'Breakout Decisiveness (x ATR)',
               'tooltip': 'Close-minus-trendline must be at least this x ATR (a decisive break).'},
    'ema_len': {'default': 1380, 'min': 100, 'max': 1600, 'step': 40, 'type': 'int',
               'label': 'Trend EMA Length',
               'tooltip': 'Only take longs with close above this EMA (uptrend filter).'},
    'atr_len': {'default': 106, 'min': 20, 'max': 180, 'step': 4, 'type': 'int',
               'label': 'ATR Length',
               'tooltip': 'Lookback for ATR (buffer/decisiveness/limit depth).'},
    'regime_len': {'default': 0, 'min': 0, 'max': 100, 'step': 5, 'type': 'int',
                  'label': 'Regime SMA (390-bar blocks, 0=off)',
                  'tooltip': 'Only go long when close is above its N-BLOCK simple average '
                             '(1 block = 390 bars -- NOT a calendar day on this ETH file; '
                             'FROZEN unit, do not rescale without re-validating. Run #309 '
                             'crown = 10 blocks ~= 3.6 calendar days.) 0=off.'},
    'breakeven_R': {'default': 1.5, 'min': 0.0, 'max': 3.0, 'step': 0.5, 'type': 'float',
                   'label': 'Breakeven (R, 0=off)',
                   'tooltip': 'Once the trade is this many R in profit, raise the stop to entry. 0=off.'},
}

PARAM_GRID_PRESETS = {
    'Limit depth sweep (research)': {'limit_atr': [0.0, 0.10, 0.20, 0.35, 0.50]},
}


def _ema(a, n):
    k = 2.0 / (n + 1.0); out = np.empty_like(a); out[0] = a[0]
    for i in range(1, len(a)): out[i] = k * a[i] + (1 - k) * out[i - 1]
    return out


def _lv_row(bar, ep, sd):
    """board 293 (12-12): one initial-stop row (risk = |entry - initial stop| = stop_mult x risk, points)."""
    return {"entry_bar": int(bar), "side": 1, "entry": float(ep), "stop": float(ep) - float(sd), "risk": float(sd)}


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None,
                 er_len=60, er_th=0.0, limit_atr=0.0,
                 tl_len=170, vol_mult=0.8, stop_mult=1.0, act_R=2.5, trail_frac=2.5,
                 buf_atr=0.9, min_brk=1.3, ema_len=1380, atr_len=106, regime_len=0,
                 breakeven_R=1.5,
                 return_trades=False, _stop_event=None, _pause_event=None,
                 _signal_probe=None, _fill_probe=None, return_levels=False, phantom_safe=False, **_ignore):
    """_signal_probe / _fill_probe: optional lists (research instrumentation only, not part
    of the strategy contract). _signal_probe gets one entry appended per bar that clears
    every entry filter (a "signal"), regardless of whether limit_atr fills it -- lets a
    driver compute an exact fill-rate. _fill_probe gets (signal_close - fill_price)
    appended per ACTUAL fill when limit_atr > 0 -- lets a driver compute the average entry
    improvement in points.
    phantom_safe: for growing reads only (paper / live, api/live_safety.py forces it True there). Default
    False keeps every backtest unchanged. Same rule as ENGUQ_1M_ETH_R2_1_0.py; not a tunable knob."""
    o = np.asarray(opens, float); h = np.asarray(highs, float)
    l = np.asarray(lows, float);  c = np.asarray(closes, float)
    n = len(c)
    if n < tl_len + 5:
        return None
    tl_len = int(tl_len)
    limit_atr = float(limit_atr)

    ema = _ema(c, int(ema_len))
    reg = None
    if int(regime_len) > 0:
        rb = int(regime_len) * 390
        if rb < n:
            reg = np.full(n, np.nan)
            rc = np.cumsum(c)
            reg[rb - 1:] = (rc[rb - 1:] - np.concatenate([[0], rc[:-rb]])) / rb

    tr = np.empty(n); tr[0] = h[0] - l[0]
    for i in range(1, n):
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    atr = np.full(n, np.nan); al = int(atr_len)
    csum = np.cumsum(tr)
    atr[al - 1:] = (csum[al - 1:] - np.concatenate([[0], csum[:-al]])) / al
    atr = np.where(np.isnan(atr), tr, atr)

    # efficiency-ratio gate (er_th=0 -> gate off = parity). Trailing er_len bars only.
    er_ok = None
    if float(er_th) > 0:
        L = int(er_len)
        chg = np.abs(c - np.concatenate([np.full(L, np.nan), c[:-L]]))
        ad = np.abs(np.diff(c, prepend=c[0]))
        cs2 = np.cumsum(ad)
        vsum = cs2 - np.concatenate([np.zeros(L), cs2[:-L]])
        er = np.where(vsum > 0, chg / np.maximum(vsum, 1e-9), 0.0)
        er_ok = np.nan_to_num(er) >= float(er_th)

    have_vol = volumes is not None and len(volumes) == n and np.nansum(volumes) > 0
    if have_vol:
        vv = np.asarray(volumes, float)
        vavg = np.full(n, np.nan); w = 20
        vc = np.cumsum(vv); vavg[w - 1:] = (vc[w - 1:] - np.concatenate([[0], vc[:-w]])) / w

    x = np.arange(tl_len); xm = x.mean(); xd = x - xm; xss = (xd ** 2).sum()

    pnl_list, trade_log = [], []
    levels = [] if (return_trades and return_levels) else None   # board 293: initial stop per trade (logging only)
    pos = None
    i = tl_len + 1
    while i < n:
        if _stop_event is not None and _stop_event.is_set():
            break

        if pos is not None:
            if h[i] - pos["ep"] >= act_R * pos["risk"]:
                pos["act"] = True
            if pos["act"]:
                pos["sl"] = max(pos["sl"], h[i] - trail_frac * pos["risk"])
            if breakeven_R > 0 and (h[i] - pos["ep"]) >= breakeven_R * pos["risk"]:
                pos["sl"] = max(pos["sl"], pos["ep"])
            if l[i] <= pos["sl"]:
                fill = o[i] if o[i] < pos["sl"] else pos["sl"]
                pnl = fill - pos["ep"]
                pnl_list.append(pnl)
                if return_trades:
                    trade_log.append((pos["bar"], i, pnl, 1, pos["ep"]))
                pos = None
            i += 1
            continue

        # ── signal detection (identical filters to the parent, on bar i) ──
        if c[i] <= o[i] or not c[i] > ema[i]:
            i += 1; continue
        if reg is not None and (np.isnan(reg[i]) or c[i] <= reg[i]):
            i += 1; continue
        if vol_mult > 0 and have_vol and not (not np.isnan(vavg[i]) and vv[i] >= vol_mult * vavg[i]):
            i += 1; continue
        hw = h[i - tl_len:i]
        slope = (xd * (hw - hw.mean())).sum() / xss
        if slope >= 0:
            i += 1; continue
        tl_now = hw.mean() + slope * (tl_len - xm)
        a = atr[i] if not np.isnan(atr[i]) else tr[i]
        if not (c[i] > tl_now + buf_atr * a and c[i] > h[i - 1]):
            i += 1; continue
        if (c[i] - tl_now) / max(a, 0.25) < min_brk:
            i += 1; continue
        if er_ok is not None and not er_ok[i]:
            i += 1; continue
        swing_low = l[i - tl_len:i + 1].min()
        if _signal_probe is not None:
            _signal_probe.append(1)

        if limit_atr <= 0:
            risk = c[i] - swing_low
            if risk < max(0.25, 0.5):
                i += 1; continue
            ep = c[i]
            pos = {"bar": i, "ep": ep, "risk": risk, "sl": ep - stop_mult * risk, "act": False}
            if levels is not None:
                levels.append(_lv_row(pos["bar"], pos["ep"], stop_mult * pos["risk"]))
            i += 1
            continue

        # ── SHALLOW LIMIT: rest at c[i] - limit_atr*ATR, scan up to _N_SCAN bars ──
        limit = c[i] - limit_atr * a
        jmax = min(i + _N_SCAN, n - 1)
        fill_j, fill_price = None, None
        for j in range(i + 1, jmax + 1):
            if l[j] <= limit:
                fill_price = min(limit, o[j])  # gap-honest: open if the bar gapped through
                fill_j = j
                break
        if fill_j is None:
            if phantom_safe and jmax < i + _N_SCAN:
                break         # the data ended before the 10 bars did: not known yet, wait for more bars
            i += 1; continue  # no fill within the window -> setup dropped, no trade
        if _fill_probe is not None:
            _fill_probe.append(c[i] - fill_price)  # limit touched -> counts as a FILL regardless of risk floor
        risk = fill_price - swing_low
        if risk < max(0.25, 0.5):
            i = fill_j + 1; continue
        pos = {"bar": fill_j, "ep": fill_price, "risk": risk, "sl": fill_price - stop_mult * risk, "act": False}
        if levels is not None:
            levels.append(_lv_row(pos["bar"], pos["ep"], stop_mult * pos["risk"]))
        i = fill_j + 1  # management starts the bar AFTER the fill bar (parent convention)
        continue

    if pos is not None:
        pnl = c[-1] - pos["ep"]; pnl_list.append(pnl)
        if return_trades:
            trade_log.append((pos["bar"], n - 1, pnl, 1, pos["ep"]))

    if not pnl_list:
        return None
    p = np.array(pnl_list); wins = p[p > 0]; losses = p[p < 0]
    cum = np.cumsum(p)
    out = {
        "total_pnl":     round(float(p.sum()), 2),
        "num_trades":    int(len(p)),
        "win_rate":      round(len(wins) / len(p) * 100, 1),
        "profit_factor": round(float(wins.sum()) / max(abs(float(losses.sum())), 1e-9), 2),
        "max_drawdown":  round(float((cum - np.maximum.accumulate(cum)).min()), 2),
        "avg_pnl":       round(float(p.mean()), 2),
        "wins":          int(len(wins)), "losses": int(len(losses)),
    }
    if return_trades:
        out["trades"] = trade_log
        if levels is not None:
            out["levels"] = levels         # one row per trade, same order (every position becomes one trade)
    return out
