"""
ENGU-Q 1m ETH · SHALLOW LIMIT entry (research, LOCAL battery O part 2)
-----------------------------------------------------------------------
Fork of ENGUQ_1M_ETH_1_0.py (the certified 24h ETH engine, run #226 / #149-scaled config)
that targets the exact reason the full RETEST-entry idea (ENGUQ_1M_RT_1_0.py, entry_mode
2/3) failed: retest waited for price to return ALL THE WAY to the broken trendline, so the
fill rate was only 23-31% -- per-trade quality tripled but too few signals ever filled, so
total dollars starved. This file tests a SHALLOW limit instead: a resting limit placed only
`limit_atr` x ATR below the signal bar's close (much closer than the trendline), aiming to
fill on most signals while still buying a slightly better price than the parent's signal-
bar-close fill.

New param: `limit_atr` (float, default 0.0). At 0.0 (OFF) this file is the PARITY ANCHOR --
required to reproduce ENGUQ_1M_ETH_1_0.py's output bit-for-bit (fill immediately at the
signal bar's own close, exactly like the parent). Nothing about entry filters, stop
placement, or management (trailing / breakeven / gap-honest stop fill) is touched --
identical to the parent from the fill bar onward.

When limit_atr > 0: on a signal at bar i (same filters as the parent, evaluated on bar i),
instead of filling at c[i], place a resting limit at `c[i] - limit_atr * ATR(atr_len)[i]`
(a level BETWEEN the signal close and the trendline, not all the way back to it). Scan bars
i+1 .. i+10 (N=10, fixed): the first bar whose LOW reaches the limit fills at
min(limit, that bar's open) -- gap-honest, so a bar that opened through the limit fills at
the (worse-for-you but real) open, never at an untouchable price. If no bar in the 10-bar
window reaches the limit, NO TRADE for that signal (dropped, not carried forward -- same
convention as the RETEST file). The stop is the SAME swing-low-derived stop as the parent
(swing_low measured at the signal bar's own window, stop = fill_price - stop_mult*(fill_price
- swing_low)); all trailing/breakeven/exit management is byte-identical parent logic
starting from the bar AFTER the fill bar (mirrors the parent's convention that the entry bar
itself is never management-checked).

Pinned #226 ETH config used for the sweep (see tools/enguq_mp_bootstrap.py / battery O
driver): buf_atr=0.9, ema_len=1380, tl_len=170, stop_mult=1.0, trail_frac=2.5, min_brk=1.3,
vol_mult=0.8, atr_len=106, act_R=2.5, breakeven_R=1.5, regime_len=0.

WARNING - regime_len UNIT NOTICE, FROZEN 2026-09-07, verified by grep + measurement (do
not rescale without re-validating). `rb = int(regime_len) * 390` below counts 390-bar
BLOCKS, not calendar days, even though this file runs on the 24-hour ETH tape (~1,091
one-minute bars/day). The 2026-08-26 ETH regime rescale (commit 6da54db,
`rb = regime_len * ETH_BARS_PER_DAY`) was applied ONLY to ENGUQ_1M_ETH_1_0.py; this file
(and its ER/ERW children, forked from it) were deliberately left on the old 390 math. Run
#310 (limit_atr 0.7 / trail_frac 4.0 / regime_len 5, THIS file) and run #309
(ENGUQ_1M_ETH_ER_1_0.py, regime_len 10 - forked from this file) both depend on that
convention: #309's regime_len 10 = 3,900 bars ~= 3.6 calendar days, not 10 days.

Measured on the #309 params (same regime code as this file), one continuous run sliced by
entry time (NQ 1m ETH 2010-06-07..2026-06-30, split 2025-06-30, cost 0.533, mult 20):
  regime_len(blocks)  ~days  selection PF/net/EV R          top10%  held-out n/PF/net
  5                    1.8   1.469 / $445,967 / 0.321        84%    30 / 2.503 / $100,965
  7                    2.5   1.566 / $496,005 / 0.383        75%    32 / 4.559 / $109,295
  10 (CROWN)           3.6   1.661 / $505,756 / 0.439        53%    99 / 1.620 / $85,511
  14                   5.0   1.434 / $365,703 / 0.293        74%    97 / 1.655 / $88,410
  20                   7.1   1.322 / $281,113 / 0.215        75%    106 / 1.337 / $62,400
  28 (would-be 10-day at 1,091/day)  10.0  1.224 / $203,744 / 0.152  88%  118 / 1.238 / $45,647
  off                  -     1.284 / $446,125 / 0.189        56%    117 / 1.563 / $132,271

Reading: the crown's edge lives at ~3.6 days, not 10 - a GENUINE 10-day filter (the "28"
row) is WORSE than no filter at all. Rescaling this file to 1,091 would silently turn #309
into that worse row and change what #310's own regime_len=5 means too, and neither run
would reproduce from its own file any more - the run #198 lesson, BACKTESTING_STACK.md
2026-08-08/2026-09-05. The NinjaTrader port `EdgeLogENGUQ1m.RegimeLen` (v73.559,
tools/nt/EdgeLogENGUQ1m.cs) deliberately mirrors this same 390 math for the same reason.
DO NOT rescale `regime_len` on this file without re-validating both runs from scratch.
"""
import numpy as np

STRATEGY_NAME = "ENGU-Q 1m ETH · SHALLOW LIMIT (research)"
DESCRIPTION = ("Research variant of the certified ENGU-Q 1m ETH engine (#226 config pinned): "
               "limit_atr places a resting limit `limit_atr x ATR` below the signal bar's close "
               "(shallower than the full RETEST-to-trendline idea that starved on fill rate), "
               "scanning up to 10 bars for a gap-honest fill. limit_atr=0 is the parity anchor "
               "(parent same-bar-close fill).")
VERSION = "1.0"
DIRECTION = "LONG"
TIMEFRAME = "1m"

_N_SCAN = 10  # fixed per battery-O spec

DEFAULT_PARAMS = {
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
                             'FROZEN unit, do not rescale without re-validating. Run #310 '
                             '(this file) = 5 blocks ~= 1.8 days; run #309 (ER fork) = 10 '
                             'blocks ~= 3.6 days.) 0=off.'},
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


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None,
                 limit_atr=0.0,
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
                levels.append({"entry_bar": int(i), "side": 1, "entry": float(ep), "stop": float(ep - stop_mult * risk), "risk": float(stop_mult * risk)})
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
            levels.append({"entry_bar": int(fill_j), "side": 1, "entry": float(fill_price), "stop": float(fill_price - stop_mult * risk), "risk": float(stop_mult * risk)})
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
