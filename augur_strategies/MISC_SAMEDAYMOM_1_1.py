"""MISC SAMEDAYMOM 1.0 - same-weekday momentum on the NQ cash session.

# AUGUR-SOURCE: claude

Provenance: DISCOVER sweep 2026-12-11, prereg C:/EdgeLog/manager/prereg/discover-samedaymom-20261211.md
(locked ea9a3d1d5f28 before any return was read). Source idea: Keloharju, Linnainmaa, Nyberg "Return
seasonalities" (JF 2016) and the same-weekday momentum line that follows it: weekly-periodic flows make
a weekday's return recur.

-- The rule -----------------------------------------------------------------------------
At 09:30 ET on a regular session:
  * signal = mean open->close return of the NQ cash session on the SAME weekday over the last K
    such sessions (strictly earlier days);
  * signal > 0 -> BUY the 09:30 open; signal < 0 -> SELL it (side 'long' skips the sells);
  * stop = `stop_atr` x the mean cash-session high-low range of the previous `atr_len` sessions,
    measured from the entry; filled at the stop, or at the bar's open when the bar opens through it;
  * exit = close of the session's last cash bar (15:55 bar on 5m; the last bar of a half day).
One trade a day at most, never overnight.

Fenced search (the prereg's six cells and nothing else): K in {10, 20, 52} x side in {both, long}.
`k_pick` indexes the K list so the engine search cannot step outside it.

INFORMATION TIMES: the signal and the stop distance read completed EARLIER sessions only. Returns and
ranges are differences inside one session, so a no-adjust master and a back-adjusted one give the same
signal, and no price is compared across a contract roll.

-- Costs ----------------------------------------------------------------------------------
PnL is NQ points in the trade tuple; the job charges the house round trip (cost_pts 0.533, mult 20).
"""

# RE-RUN FILE (owner 12-13: re-run the thin runs so the report has a full landscape): 1.0 searched 6 cells (look-back x side); 1.1 also searches the stop size (0.5..2.0 x average range). 1.0 = the 1.0 file.
_AUGUR_PARENT = "MISC_SAMEDAYMOM_1_0.py"
import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC SAMEDAYMOM 1.1 · same-weekday momentum (NQ 09:30 -> close)'
DESCRIPTION = ("At 09:30 ET, trade the NQ cash session in the direction of the average open-to-close "
               "return of the same weekday over the last K weeks; stop one average daily range away; "
               "flat at the close.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m", "session": "rth", "source": "db_noadj_rth"}

_K_LIST = (10, 20, 52)

DEFAULT_PARAMS = {
    "k_pick": {"hard_min": 0, "default": 1, "min": 0, "max": 2, "step": 1, "type": "int",
               "label": "Look-back (0 = 10 weeks, 1 = 20, 2 = 52)",
               "tooltip": "How many earlier sessions of the same weekday are averaged: 10, 20 or 52."},
    "side": {"default": "both", "options": ["both", "long"], "type": "str",
             "label": "Side",
             "tooltip": "both = buy on a positive weekday average and sell on a negative one; long = buys only."},
    "stop_atr": {"default": 1.0, "min": 0.5, "max": 2.0, "step": 0.25, "type": "float",
                 "label": "Stop (x average daily range)",
                 "tooltip": "Stop distance from the entry, in average cash-session ranges. Fixed by the prereg."},
    "atr_len": {"hard_min": 5, "default": 20, "min": 20, "max": 20, "step": 5, "type": "int",
                "label": "Average-range window (sessions)",
                "tooltip": "Sessions in the average daily range, ending the session before. Fixed by the prereg."},
}

PARAM_GRID_PRESETS = {
    "Short  (prereg centre: 20 weeks, both sides)": {"k_pick": [1], "side": ["both"], "stop_atr": [1.0], "atr_len": [20]},
    "Medium (the six prereg cells)": {"k_pick": [0, 1, 2], "side": ["both", "long"], "stop_atr": [1.0], "atr_len": [20]},
}

PNL_UNITS = "points"

_OPEN_MIN = 570      # 09:30 ET
_CLOSE_MIN = 960     # 16:00 ET


def _levels_row(entry_bar, side, entry, risk, stop):
    return {"entry_bar": int(entry_bar), "side": int(side), "entry": float(entry), "risk": float(risk),
            "stop": float(stop), "target": None, "be_trigger": None, "be_stop": None, "be_bar": None,
            "trail": False, "partial": False}


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 k_pick: int = 1, side: str = "both", stop_atr: float = 1.0, atr_len: int = 20,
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
    wday = idx.dayofweek.to_numpy()
    cut = np.flatnonzero(np.diff(date) != 0) + 1
    starts = np.concatenate([[0], cut]); ends = np.concatenate([cut, [n]])
    k = int(_K_LIST[max(0, min(len(_K_LIST) - 1, int(k_pick)))])
    long_only = (str(side) == "long")
    stop_mult = float(stop_atr); alen = int(atr_len)
    by_wd = [[] for _ in range(7)]       # open->close returns of earlier sessions, per weekday
    ranges = []                          # cash-session ranges of earlier sessions
    trades = []; levels = []
    for a, b in zip(starts, ends):
        if _stop_event is not None and _stop_event.is_set():
            return None
        m = minute[a:b]
        rth = np.flatnonzero((m >= _OPEN_MIN) & (m < _CLOSE_MIN)) + a
        if len(rth) < 2 or minute[rth[0]] != _OPEN_MIN:
            continue
        eb = int(rth[0]); xb = int(rth[-1])
        wd = int(wday[eb])
        ep = float(o[eb]); day_close = float(c[xb])
        hist = by_wd[wd]
        # ---- today's trade: earlier sessions only
        if len(hist) >= k and len(ranges) >= alen and ep > 0:
            sig = float(np.mean(hist[-k:]))
            sd = 1 if sig > 0 else (-1 if sig < 0 else 0)
            if sd == -1 and long_only:
                sd = 0
            risk = stop_mult * float(np.mean(ranges[-alen:]))
            if sd and risk > 0:
                stop = ep - sd * risk
                xp = day_close; xbar = xb
                for i in rth:
                    if sd == 1 and l[i] <= stop:
                        xp = min(float(o[i]), stop) if i != eb else stop
                        xbar = int(i); break
                    if sd == -1 and h[i] >= stop:
                        xp = max(float(o[i]), stop) if i != eb else stop
                        xbar = int(i); break
                trades.append((eb, xbar, float(sd * (xp - ep)), sd, ep, float(xp)))
                if return_levels:
                    levels.append(_levels_row(eb, sd, ep, risk, stop))
        # ---- after the session: add it to the histories
        if ep > 0:
            hist.append(day_close / ep - 1.0)
            ranges.append(float(h[rth].max() - l[rth].min()))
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
    """Every trade enters at 09:30 and leaves the same session: no trade is held through a close."""
    return [[] for _ in (trades or [])]
