"""
SOBER TREND 1.0 - five conditions at the close of a 5-minute bar, all at once. NQ 5m, 24-hour bars in, trades in the day session.

ORIGIN (board 489, owner 1 January 2027). A viewer's paper rebuilt in an Algovibes video (versions A and B) and the bot of a reel
by ventus.trades (version C, "Ventus Sober Trend"). Rules, sources and their claims: C:/EdgeLog/manager/family/SOBER/RULES_489.md.
Close relative of NOISE (same noise band idea).

RULE (long; short is the mirror image). Read at the close of a finished bar, filled at the open of the next one:
  1. close above the moving average, and the average higher than rise_bars bars ago;
  2. close above the highest high of the brk_len bars BEFORE this bar;
  3. efficiency ratio over er_len bars (net move / path walked) above er_min;
  4. close outside the noise band: anchor x (1 + band_mult x mean |close / 09:30 open - 1| of the last band_days days at this time);
  5. the bar closes from 09:40 to 15:00 New York.
  Stop stop_k x average range (ATR of the signal bar) from the fill; trail_k > 0: a trailing stop trail_k x ATR behind the best
  price of the finished bars since entry; all out at the 15:55 open (no 15:55 bar, as on short days: the last close before the break). One position at a time.
VERSION A = the defaults. B = trail_k 0. C = trail_k 0, stop_k 3.0, max_trades 1, day_ema 50.

SAID by the sources: 5-minute bars, 8 bars, 0.4, 14 days, 09:40 to 15:00, stop 2 x, trail 3.5 x, 15:55.
READ from the reel's chart of 17 December 2026 and equal to our bars: EMA 50 (26,992) and ratio over 10 bars (0.80) on bars that
run through the night, 8-bar high without the current bar (27,104.75), fill at the next open (27,153.50), exit at the 15:55 open.
OUR GUESSES: rise_bars 1, band_mult 1.0, the band's anchor (the wider of 09:30 open and the close before, as in NOISE), ATR 14
(Wilder), ATR frozen at the signal, a new trade the same day allowed (A, B), C's stop 3.0 x (125 points on 17 December = 3.02 x)
and C's daily trend (yesterday's 16:00 close against its own 50-day EMA).
"""
# AUGUR-SOURCE: claude
import numpy as np
import pandas as pd

STRATEGY_NAME = "SOBER TREND 1.0 - average, 8-bar high, efficiency and noise band at once"
DESCRIPTION = ("NQ 5m: close beyond a rising EMA, the last 8 bars, the noise band and an efficiency ratio of 0.4, 09:40 to 15:00; "
               "stop 2 x ATR, trail 3.5 x ATR (0 = none), out at 15:55.")
_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m"}
PNL_UNITS = "points"
ROLL_SIGNAL = "ratio"          # every rule is a ratio of prices: the contract switch comes out as a factor, fills stay raw

DEFAULT_PARAMS = {
    "ema_len": {"default": 50, "min": 30, "max": 80, "step": 10, "type": "int", "label": "Moving average (bars)", "tooltip": "Reel's chart: EMA 50."},
    "brk_len": {"default": 8, "min": 6, "max": 12, "step": 1, "type": "int", "label": "Breakout (bars)", "tooltip": "Said: 8."},
    "er_min": {"default": 0.4, "min": 0.3, "max": 0.5, "step": 0.05, "type": "float", "label": "Efficiency ratio above", "tooltip": "Said: 0.4."},
    "er_len": {"default": 10, "min": 8, "max": 14, "step": 2, "type": "int", "label": "Efficiency ratio (bars)", "tooltip": "Reel's chart: 10."},
    "band_mult": {"default": 1.0, "min": 0.5, "max": 1.5, "step": 0.25, "type": "float", "label": "Noise band x", "tooltip": "Not said; guess 1.0."},
    "stop_k": {"default": 2.0, "min": 1.5, "max": 3.5, "step": 0.5, "type": "float", "label": "Stop x ATR", "tooltip": "Said: 2."},
    "trail_k": {"default": 3.5, "min": 0.0, "max": 4.5, "step": 0.5, "type": "float", "label": "Trailing stop x ATR (0 = none)", "tooltip": "Said: 3.5. Below 2 counts as none."},
    "max_trades": {"default": 0, "min": 0, "max": 1, "step": 1, "type": "int", "label": "Trades a day (0 = no limit)", "tooltip": "Version C: 1."},
    "day_ema": {"default": 0, "min": 0, "max": 50, "step": 50, "type": "int", "label": "Daily trend EMA (0 = off)", "tooltip": "Version C; length is our guess."},
    "band_days": {"default": 14, "min": 14, "max": 14, "step": 1, "type": "int", "label": "Noise band (days)", "tooltip": "Said: 14."},
    "atr_len": {"default": 14, "min": 14, "max": 14, "step": 1, "type": "int", "label": "ATR (bars)", "tooltip": "Not said; 14."},
    "rise_bars": {"default": 1, "min": 1, "max": 1, "step": 1, "type": "int", "label": "Average rises over (bars)", "tooltip": "Not said; guess 1."},
    "anchor_close": {"default": 1, "min": 1, "max": 1, "step": 1, "type": "int", "label": "Band from open AND close before (1) or open only (0)", "tooltip": "Not said; 1 as in NOISE."},
    "trail_live": {"default": 0, "min": 0, "max": 0, "step": 1, "type": "int", "label": "Trail with the newest ATR (1) or the signal's (0)", "tooltip": "Not said; guess 0."},
}
PARAM_GRID_PRESETS = {"Short (version A)": {k: [v["default"]] for k, v in DEFAULT_PARAMS.items()}}

OPEN, FIRST, LAST, OUT, EVE = 570, 575, 895, 955, 960      # minutes of the day, New York, of a bar's START


def _features(o, h, l, c, mins, day, p):
    """Signal per bar (+1 / -1 / 0), ATR and the daily trend, from finished bars only."""
    n = len(c); C = pd.Series(c)
    ema = C.ewm(span=p["ema_len"], adjust=False).mean().to_numpy()
    r = p["rise_bars"]; old = np.r_[np.full(r, np.nan), ema[:-r]]
    hh = pd.Series(h).rolling(p["brk_len"]).max().shift(1).to_numpy(); ll = pd.Series(l).rolling(p["brk_len"]).min().shift(1).to_numpy()
    k = p["er_len"]; path = C.diff().abs().rolling(k).sum().to_numpy(); move = np.abs((C - C.shift(k)).to_numpy())
    with np.errstate(invalid="ignore", divide="ignore"):
        er = np.where(path > 0, move / path, 0.0)
    pc = np.r_[c[0], c[:-1]]; tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    atr = pd.Series(tr).ewm(alpha=1.0 / p["atr_len"], adjust=False).mean().to_numpy()
    rth = np.flatnonzero((mins >= OPEN) & (mins < 960)); first = rth[np.r_[True, day[rth][1:] != day[rth][:-1]]]
    first = first[mins[first] == OPEN]                       # a day counts only with its 09:30 bar
    nd = len(first); dno = np.searchsorted(day[first], day); inday = np.zeros(n, bool)
    inday[rth] = (dno[rth] < nd) & (day[first][np.minimum(dno[rth], nd - 1)] == day[rth]) if nd else False
    use = np.flatnonzero(inday); dn = dno[use]; slot = (mins[use] - OPEN) // 5
    sg = np.zeros(n, np.int64); trend = np.zeros(nd)
    if nd == 0:
        return sg, atr, first, dno, trend
    op = o[first]; last = np.zeros(nd, np.int64); np.maximum.at(last, dn, use); cl = c[last]; before = np.r_[np.nan, cl[:-1]]
    M = np.full((nd, 78), np.nan); M[dn, slot] = np.abs(c[use] / op[dn] - 1.0)
    sig = pd.DataFrame(M).rolling(p["band_days"], min_periods=p["band_days"] - 2).mean().shift(1).to_numpy()
    hi, lo = (np.fmax(op, before), np.fmin(op, before)) if p["anchor_close"] else (op, op)
    w = p["band_mult"] * sig[dn, slot]; x = c[use]; ok = (mins[use] >= FIRST) & (mins[use] <= LAST)
    with np.errstate(invalid="ignore"):
        up = ok & (x > ema[use]) & (ema[use] > old[use]) & (x > hh[use]) & (er[use] > p["er_min"]) & (x > hi[dn] * (1 + w))
        dw = ok & (x < ema[use]) & (ema[use] < old[use]) & (x < ll[use]) & (er[use] > p["er_min"]) & (x < lo[dn] * (1 - w))
    sg[use] = up.astype(np.int64) - dw.astype(np.int64)
    if p["day_ema"]:
        D = pd.Series(cl); g = np.sign((D - D.ewm(span=p["day_ema"], adjust=False).mean()).to_numpy()); g[:p["day_ema"]] = 0.0
        trend = np.r_[0.0, g[:-1]]                           # yesterday's close: known before the day begins
    return sg, atr, first, dno, trend


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None, ema_len=50, brk_len=8, er_min=0.4, er_len=10,
                 band_mult=1.0, stop_k=2.0, trail_k=3.5, max_trades=0, day_ema=0, band_days=14, atr_len=14, rise_bars=1,
                 anchor_close=1, trail_live=0, return_trades=False, return_levels=False, _stop_event=None, _pause_event=None, **_ignore):
    o, h, l, c = (np.asarray(x, float) for x in (opens, highs, lows, closes)); n = len(c)
    if n < 500 or index is None:
        return None
    idx = pd.DatetimeIndex(index); et = idx.tz_convert("America/New_York").tz_localize(None) if idx.tz is not None else idx
    mins = np.asarray(et.hour * 60 + et.minute); day = et.normalize().to_numpy().astype("datetime64[D]").astype(np.int64)
    p = dict(ema_len=int(ema_len), brk_len=int(brk_len), er_min=float(er_min), er_len=int(er_len), band_mult=float(band_mult),
             day_ema=int(day_ema), band_days=int(band_days), atr_len=int(atr_len), rise_bars=max(1, int(rise_bars)), anchor_close=int(anchor_close))
    sg, atr, first, dno, trend = _features(o, h, l, c, mins, day, p)
    tk = float(trail_k) if float(trail_k) >= 2.0 else 0.0; sk = float(stop_k); cap = int(max_trades); log = []
    free, dcur, cnt = 0, -1, 0
    for i in np.flatnonzero(sg):
        if _stop_event is not None and _stop_event.is_set():
            return None
        if i < free:
            continue
        d = dno[i]; s = int(sg[i]); e = i + 1
        if d != dcur:
            dcur, cnt = d, 0
        if (cap and cnt >= cap) or (p["day_ema"] and trend[d] != s) or e >= n or day[e] != day[i] or mins[e] >= OUT or not atr[i] > 0:
            continue
        px = o[e]; dist = sk * atr[i]; stop = px - s * dist; best = px; lvl = stop; a = atr[i]; j = e
        while True:
            if mins[j] >= OUT:
                ex = o[j]; break
            if (o[j] - lvl) * s <= 0 and j > e:              # opened through the stop
                ex = o[j]; break
            if (l[j] if s > 0 else h[j]) * s <= lvl * s:
                ex = lvl; break
            if j + 1 >= n or day[j + 1] != day[j] or mins[j + 1] >= EVE:      # no 15:55 bar follows: a short day
                ex = c[j]; break
            if tk:
                best = max(best, h[j]) if s > 0 else min(best, l[j]); z = best - s * tk * (atr[j] if trail_live else a)
                lvl = max(lvl, z) if s > 0 else min(lvl, z)
            j += 1
        log.append((int(e), int(j), float(s * (ex - px)), s, float(px), float(ex), float(dist))); cnt += 1
        free = j + 1 if mins[j] >= OUT else j                # the exit bar's own close may give the next signal
    if not log:
        return None
    g = np.array([t[2] for t in log]); w = g[g > 0]; q = g[g < 0]; cum = np.cumsum(g)
    out = {"total_pnl": float(g.sum()), "num_trades": len(g), "win_rate": float(100 * len(w) / len(g)),
           "profit_factor": float(w.sum() / -q.sum()) if len(q) else float("inf"),
           "max_drawdown": float((cum - np.maximum.accumulate(np.maximum(cum, 0.0))).min()), "avg_pnl": float(g.mean()),
           "wins": int(len(w)), "losses": int(len(q))}
    if return_trades:
        out["trades"] = log
        if return_levels:                                    # the first stop of every trade, in the shape NOISE_1_0 uses; log only
            out["levels"] = [{"entry_bar": t[0], "side": t[3], "entry": t[4], "risk": t[6], "stop": t[4] - t[3] * t[6], "target": None,
                              "be_trigger": None, "be_stop": None, "be_bar": None, "trail": False, "partial": False} for t in log]
    return out
