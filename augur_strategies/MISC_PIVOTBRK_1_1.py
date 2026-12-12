"""MISC PIVOTBRK 1.1 - floor-pivot breakout on the NQ cash session, wide-band days skipped.

# AUGUR-SOURCE: claude

Provenance: MISC_PIVOTBRK_1_0 (run 581, 2026-12-11, PASS) plus ONE new knob, `band_pick`. Run 581's
walk-forward trades, cut by the stop's size against the 20 trades before it, earned +0.22 R a trade in the
narrowest quarter and -0.01 R in the widest (1,209 trades). 1.1 tests that as a rule fixed in advance.
Prereg: C:/EdgeLog/manager/prereg/hunt1211-pivotbrk11.md. NOT A BLIND READ: the hypothesis comes from run
581's own walk-forward chain, and run 581's lockbox year (2025-12-05..2026-12-04) was already read.
band_pick 0 is MISC_PIVOTBRK_1_0 trade for trade.

-- The rule -----------------------------------------------------------------------------
From the PREVIOUS cash session's high, low and close:
    P = (H + L + C) / 3,   R1 = 2P - L,   S1 = 2P - H,   band = R1 - P.
Today, the first 5-minute bar that CLOSES at or above R1 -> BUY the next bar's open; the first that closes
at or below S1 -> SELL it (side 'long' skips the sells). Signals count only up to `cutoff_min` minutes
after 09:30. Stop = `stop_frac` x band from the entry (filled at the stop, or at the bar's open when the
bar opens through it). Exit = close of the session's last cash bar. One trade a day, never overnight.
NEW IN 1.1: no trade on a day whose band is wider than `band_pick` -> (off, 2.0, 1.5, 1.25, 1.0) x the
median band of the 20 cash sessions before it (fewer than 20 on record = no filter).

INFORMATION TIMES: levels read the completed previous session; the band median reads the bands of the 20
sessions before today (each known before its own open); the signal is a completed bar's close and the fill
is the next bar's open. The stop is checked from the entry bar on.

MASTER: the back-adjusted cash master (db_adj_rth). Levels, the band and P&L are sums and differences of
prices on one continuous tape, so a contract roll between yesterday and today cannot move a level.

-- Costs ----------------------------------------------------------------------------------
PnL is NQ points in the trade tuple; the job charges the house round trip (cost_pts 0.533, mult 20).
"""
import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC PIVOTBRK 1.1 · floor-pivot breakout, wide-band days skipped (NQ cash session)'
DESCRIPTION = ("Buy the first 5-minute close above yesterday's R1 pivot, sell the first close below S1; "
               "stop a fraction of the pivot band away; flat at the close. One trade a day. "
               "Days with an unusually wide pivot band are skipped.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m", "session": "rth", "source": "db_adj_rth"}

DEFAULT_PARAMS = {
    "stop_frac": {"default": 1.0, "min": 0.5, "max": 1.5, "step": 0.25, "type": "float",
                  "label": "Stop (x pivot band)",
                  "tooltip": "Stop distance from the entry as a multiple of the R1 - P band."},
    "cutoff_min": {"hard_min": 30, "default": 385, "min": 60, "max": 385, "step": 65, "type": "int",
                   "label": "Last signal (minutes after 09:30)",
                   "tooltip": "Breakout bars count only up to this many minutes after the open. 385 = all day."},
    "side": {"default": "both", "options": ["both", "long"], "type": "str",
             "label": "Side",
             "tooltip": "both = buy R1 breaks and sell S1 breaks; long = R1 breaks only."},
    "band_pick": {"hard_min": 0, "default": 0, "min": 0, "max": 4, "step": 1, "type": "int",
                  "label": "Skip wide-band days (0 = off, 1 = over 2.0x, 2 = 1.5x, 3 = 1.25x, 4 = 1.0x)",
                  "tooltip": "No trade when today's pivot band is wider than this multiple of the median band "
                             "of the 20 sessions before. 0 = trade every day (MISC PIVOTBRK 1.0)."},
}

PARAM_GRID_PRESETS = {
    "Short  (run 581 crown, filter off / 1.5x)": {"stop_frac": [0.5], "cutoff_min": [255], "side": ["long"],
                                                   "band_pick": [0, 2]},
    "Medium (neighbours)": {"stop_frac": [0.5, 0.75, 1.0, 1.25, 1.5], "cutoff_min": [60, 125, 190, 255, 320, 385],
                            "side": ["both", "long"], "band_pick": [0, 1, 2, 3, 4]},
}

PNL_UNITS = "points"

_OPEN_MIN = 570      # 09:30 ET
_CLOSE_MIN = 960     # 16:00 ET
_BAND_MAX = (0.0, 2.0, 1.5, 1.25, 1.0)   # band_pick -> widest band traded, x the 20-session median (0 = off)
_BAND_LEN = 20


def _levels_row(entry_bar, side, entry, risk, stop):
    return {"entry_bar": int(entry_bar), "side": int(side), "entry": float(entry), "risk": float(risk),
            "stop": float(stop), "target": None, "be_trigger": None, "be_stop": None, "be_bar": None,
            "trail": False, "partial": False}


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 stop_frac: float = 1.0, cutoff_min: int = 385, side: str = "both", band_pick: int = 0,
                 return_trades: bool = False, return_levels: bool = False,
                 _stop_event=None, _pause_event=None, **_ignore):
    n = len(closes)
    if n < 500 or index is None or len(index) != n:
        return None
    o = np.asarray(opens, float); h = np.asarray(highs, float)
    l = np.asarray(lows, float); c = np.asarray(closes, float)
    idx = pd.DatetimeIndex(index)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy()
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    cut = np.flatnonzero(np.diff(date) != 0) + 1
    starts = np.concatenate([[0], cut]); ends = np.concatenate([cut, [n]])
    long_only = (str(side) == "long")
    sf = float(stop_frac); last_sig = _OPEN_MIN + int(cutoff_min)
    band_max = _BAND_MAX[min(max(int(band_pick), 0), len(_BAND_MAX) - 1)]
    bands = []                            # the band of every earlier session, oldest first
    prev = None                           # (high, low, close) of the previous cash session
    trades = []; levels = []
    for a, b in zip(starts, ends):
        if _stop_event is not None and _stop_event.is_set():
            return None
        m = minute[a:b]
        rth = np.flatnonzero((m >= _OPEN_MIN) & (m < _CLOSE_MIN)) + a
        if len(rth) < 2:
            continue
        if prev is not None:
            ph, pl, pc = prev
            P = (ph + pl + pc) / 3.0
            r1 = 2.0 * P - pl; s1 = 2.0 * P - ph; band = r1 - P
            wide = (band_max > 0 and len(bands) >= _BAND_LEN
                    and band > band_max * float(np.median(bands[-_BAND_LEN:])))
            if band > 0:
                bands.append(band)
            if band > 0 and not wide:
                for q in range(len(rth) - 1):
                    k = int(rth[q])
                    if minute[k] > last_sig:
                        break
                    sd = 1 if c[k] >= r1 else (-1 if c[k] <= s1 else 0)
                    if sd == 0:
                        continue
                    if sd == -1 and long_only:
                        break                 # the day's first break was a sell: no trade today
                    eb = int(rth[q + 1]); ep = float(o[eb])
                    risk = sf * band; stop = ep - sd * risk
                    xp = float(c[rth[-1]]); xb = int(rth[-1])
                    for j in rth[q + 1:]:
                        if sd == 1 and l[j] <= stop:
                            xp = min(float(o[j]), stop) if j != eb else stop
                            xb = int(j); break
                        if sd == -1 and h[j] >= stop:
                            xp = max(float(o[j]), stop) if j != eb else stop
                            xb = int(j); break
                    trades.append((eb, xb, float(sd * (xp - ep)), sd, ep, float(xp)))
                    if return_levels:
                        levels.append(_levels_row(eb, sd, ep, risk, stop))
                    break
        prev = (float(h[rth].max()), float(l[rth].min()), float(c[rth[-1]]))
    out = _score(trades, return_trades)
    if out is not None and return_trades and return_levels:
        out["levels"] = levels
    return out


def _score(trades, return_trades):
    if not trades:
        return None
    p = np.array([t[2] for t in trades], float)
    w = p[p > 0]; ls = p[p < 0]
    gw = float(w.sum()); gl = float(-ls.sum())
    cum = np.cumsum(p); peak = np.maximum.accumulate(np.maximum(cum, 0.0))
    out = {"total_pnl": float(p.sum()), "num_trades": int(len(p)),
           "win_rate": float(100.0 * len(w) / len(p)),
           "profit_factor": (gw / gl) if gl > 1e-9 else (float("inf") if gw > 0 else 0.0),
           "max_drawdown": float(min(0.0, (cum - peak).min())),
           "avg_pnl": float(p.mean()), "wins": int(len(w)), "losses": int(len(ls))}
    if return_trades:
        out["trades"] = trades
    return out


def mark_open_trades(trades, opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                     **params):
    """Every trade leaves in the session it entered: no trade is held through a close."""
    return [[] for _ in (trades or [])]
