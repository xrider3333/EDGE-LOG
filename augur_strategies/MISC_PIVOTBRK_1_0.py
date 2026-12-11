"""MISC PIVOTBRK 1.0 - floor-pivot breakout on the NQ cash session.

# AUGUR-SOURCE: claude

Provenance: MISC round 16 (2026-08-24, tools/r16_misc_triage.py run_pivot mode 'brk'; MISC_SWEEP.md). The
cell was closed under the old strict bar (PF >= 1.25 and net/DD >= 8) with PF 1.16-1.19 and was never
re-scored under the owner's 11-14 loose screen (STATE_MAP section 17, "old near-misses never re-scored").
Prereg: C:/EdgeLog/manager/prereg/hunt1211-pivotbrk.md. NOT A BLIND READ: 2010-06..2025-06 was seen in
round 16; the engine's walk-forward and lockbox judge it here.

-- The rule -----------------------------------------------------------------------------
From the PREVIOUS cash session's high, low and close:
    P = (H + L + C) / 3,   R1 = 2P - L,   S1 = 2P - H,   band = R1 - P.
Today, the first 5-minute bar that CLOSES at or above R1 -> BUY the next bar's open; the first that closes
at or below S1 -> SELL it (side 'long' skips the sells). Signals count only up to `cutoff_min` minutes
after 09:30. Stop = `stop_frac` x band from the entry (filled at the stop, or at the bar's open when the
bar opens through it). Exit = close of the session's last cash bar. One trade a day, never overnight.

INFORMATION TIMES: levels read the completed previous session; the signal is a completed bar's close and
the fill is the next bar's open. The stop is checked from the entry bar on.

MASTER: the back-adjusted cash master (db_adj_rth). Levels, the band and P&L are sums and differences of
prices on one continuous tape, so a contract roll between yesterday and today cannot move a level.

-- Costs ----------------------------------------------------------------------------------
PnL is NQ points in the trade tuple; the job charges the house round trip (cost_pts 0.533, mult 20).
"""
import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC PIVOTBRK 1.0 · floor-pivot breakout (NQ cash session)'
DESCRIPTION = ("Buy the first 5-minute close above yesterday's R1 pivot, sell the first close below S1; "
               "stop a fraction of the pivot band away; flat at the close. One trade a day.")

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
}

PARAM_GRID_PRESETS = {
    "Short  (round-16 cell: stop 1.0, all day, both)": {"stop_frac": [1.0], "cutoff_min": [385], "side": ["both"]},
    "Medium (neighbours)": {"stop_frac": [0.5, 0.75, 1.0, 1.25, 1.5], "cutoff_min": [60, 125, 190, 255, 320, 385],
                            "side": ["both", "long"]},
}

PNL_UNITS = "points"

_OPEN_MIN = 570      # 09:30 ET
_CLOSE_MIN = 960     # 16:00 ET


def _levels_row(entry_bar, side, entry, risk, stop):
    return {"entry_bar": int(entry_bar), "side": int(side), "entry": float(entry), "risk": float(risk),
            "stop": float(stop), "target": None, "be_trigger": None, "be_stop": None, "be_bar": None,
            "trail": False, "partial": False}


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 stop_frac: float = 1.0, cutoff_min: int = 385, side: str = "both",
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
            if band > 0:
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
