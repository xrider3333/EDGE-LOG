"""MISC BTCCROWN 1.0 - the house ENGU-Q crown engine, unchanged, on Bitcoin 1-minute bars ($100,000 a trade).

# AUGUR-SOURCE: claude

Desktop overnight hunt 2026-12-03 (owner: "search for profitable strategies ... autovalidate anything promising ...
trend following and price action based").
Pre-registration: C:/EdgeLog/manager/prereg/DESKTOP_HUNT_1203_R6_PREREG.md, cell H1 and Addendum D.
NOT A BLIND READ: the default cell (run #335's knobs, nothing tuned) was screened on 2016-07-01 .. 2025-06-30 before
this file was written. Marked daily at 4 basis points with financing: 172 legs a year, ROC 62 %/yr on $100k,
drawdown 20%, ROC@30k 33.9, 7 of 8 folds up. It is long 54% of the time on a market that rose 160-fold, so the read
that matters is against a twin that is simply long $54k every day: ROC@30k 13.8 for the twin; the excess over it is
+$214k, 6 of 8 folds up, and FLAT since 2021 (+$9k in 2021-01..2025-06). The pre-registered timing null failed on a
daily-close view (84th percentile) and passed narrowly at 1-minute resolution (95.2). 2025-07-01 .. 2026-06-30 has
never been read for this rule.

RESEARCH PROXY: the master is Bitstamp BTC/USD spot, 1-minute bars cut to the CME week (Sunday 18:00 ET to Friday
17:00 ET, the 17:00-18:00 hour dropped). It stands in for CME Bitcoin futures. A pass here is a lead on a market
the owner does not trade today, to be re-read on real futures bars.

-- What this file is ---------------------------------------------------------------------------
A units wrapper. Every trading decision is made by ENGUQ_1M_ETH_R2_1_0.py (the book's ENGUQ leg), imported from the
same folder and called untouched with the knobs below; its ranges are its own. Things the house file assumes about
NQ that are left alone and merely noted: its regime filter counts 390-bar blocks as "days", its minimum risk of 0.5
is 0.5 dollars of Bitcoin here, and its limit entry is filled inside a 1-minute bar (optimistic on the thin 2016-17
tape; on the screen, fill placement was worth about $63k of $659k before costs).

-- Sizing and costs --------------------------------------------------------------------------
Each house trade (entry bar, exit bar, entry price, exit price, long only) becomes DOLLARS on a constant $100,000:
    t[2] = notional x (exit / entry - 1) - notional x cost_bps / 10,000 - notional x carry_pct% x days held / 365
(default 4 basis points a round trip; 8% a year financing on the calendar time held, 0 inside one minute).
Costs are inside the plugin, so the job runs cost_pts 0, mult 1.
"""
import copy
import importlib.util
import os

import numpy as np
import pandas as pd

_AUGUR_PARENT = "ENGUQ_1M_ETH_R2_1_0.py"


def _load_parent():
    here = os.path.dirname(os.path.abspath(__file__))
    sp = importlib.util.spec_from_file_location("ENGUQ_1M_ETH_R2_1_0__btccrown", os.path.join(here, _AUGUR_PARENT))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


_PARENT = _load_parent()                 # tests may swap this for a stub

STRATEGY_NAME = "MISC BTCCROWN 1.0 - the ENGU-Q crown engine on Bitcoin 1m (spot proxy)"
DESCRIPTION = ("ENGUQ_1M_ETH_R2_1_0.py called unchanged on Bitcoin 1-minute CME-week bars, long only. Each trade is "
               "$100,000 at entry; 4 basis points a round trip and 8% a year financing are inside the plugin -> "
               "job cost_pts 0, mult 1.")
VERSION = "1.0"
DIRECTION = "LONG"
TIMEFRAME = "1m"

_AUGUR_MARKET = {"instrument": "BTC", "timeframe": "1m", "session": "eth", "source": "bitstamp_spot_24h"}

_KNOBS = tuple(_PARENT.DEFAULT_PARAMS)
DEFAULT_PARAMS = copy.deepcopy(dict(_PARENT.DEFAULT_PARAMS))
DEFAULT_PARAMS.update({
    "notional": {"default": 100000, "min": 100000, "max": 100000, "hard_min": 100000, "hard_max": 100000, "step": 1,
                 "type": "int", "label": "Dollars a trade", "tooltip": "Fixed: constant $100,000 notional."},
    "cost_bps": {"default": 4.0, "min": 4.0, "max": 4.0, "hard_min": 4.0, "hard_max": 4.0, "step": 1.0,
                 "type": "float", "label": "Cost (basis points a round trip)",
                 "tooltip": "Fixed: 4 basis points of notional a round trip."},
    "carry_pct": {"default": 8.0, "min": 8.0, "max": 8.0, "hard_min": 8.0, "hard_max": 8.0, "step": 1.0,
                  "type": "float", "label": "Financing (% a year on the time held)",
                  "tooltip": "Fixed: a long pays 8% a year on $100,000 for the calendar time it is held."},
})

PARAM_GRID_PRESETS = {
    "Short  (the run #335 knobs)": {k: [DEFAULT_PARAMS[k]["default"]] for k in _KNOBS},
}

PNL_UNITS = "usd"
_BARS_PER_DAY = 1380.0


def _naive_et(index):
    idx = pd.DatetimeIndex(index)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    return idx


def _days_held(index, e, x, n):
    """Calendar days between the entry bar's and the exit bar's opens (ET wall clock). Without timestamps: bars /
    1,380 a CME day x 7/5."""
    if index is not None and len(index) == n:
        idx = pd.DatetimeIndex(index)
        te = _naive_et(idx[e]); tx = _naive_et(idx[x])
        return (tx - te).total_seconds().to_numpy() / 86400.0
    return (x - e) / _BARS_PER_DAY * 7.0 / 5.0


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 notional: int = 100000, cost_bps: float = 4.0, carry_pct: float = 8.0,
                 return_trades: bool = False, _stop_event=None, _pause_event=None, **params):
    n = len(closes)
    knobs = {k: params[k] if k in params else DEFAULT_PARAMS[k]["default"] for k in _KNOBS}
    R = _PARENT.run_backtest(opens, highs, lows, closes, volumes, day_id=day_id, return_trades=True,
                             _stop_event=_stop_event, _pause_event=_pause_event, **knobs)
    tr = (R or {}).get("trades") or []
    if not tr:
        return None
    e = np.array([int(t[0]) for t in tr]); x = np.array([int(t[1]) for t in tr])
    ep = np.array([float(t[4]) for t in tr]); xp = np.array([float(t[5]) for t in tr])
    N = float(notional)
    days = _days_held(index, e, x, n)
    usd = N * (xp / ep - 1.0) - N * float(cost_bps) / 10000.0 - N * float(carry_pct) / 100.0 * days / 365.0
    trades = [(int(a), int(b), float(u), 1, float(p), float(q)) for a, b, u, p, q in zip(e, x, usd, ep, xp) if p > 0]
    return _score(trades, return_trades)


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


def mark_open_trades(trades, opens, highs, lows, closes, volumes=None, day_id=None, index=None, **params):
    """One [(bar, usd), ...] list per trade: the open trade's dollars (before cost and financing, which land on the
    exit day) at the last bar of every ET calendar day it is still open after. Units of t[2]."""
    c = np.asarray(closes, float); n = len(c)
    N = float(params.get("notional", 100000))
    if day_id is not None and len(day_id) == n:
        did = np.asarray(day_id)
    elif index is not None and len(index) == n:
        idx = _naive_et(index)
        did = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy()
    else:
        return [[] for _ in (trades or [])]
    ends = np.flatnonzero(did[1:] != did[:-1])                 # last bar of each calendar day
    out = []
    for t in trades or []:
        e, x, side, ep = int(t[0]), int(t[1]), int(t[3]), float(t[4])
        lo = int(np.searchsorted(ends, e, side="left")); hi = int(np.searchsorted(ends, x, side="left"))
        out.append([(int(b), float(N * side * (c[b] / ep - 1.0))) for b in ends[lo:hi]] if ep > 0 else [])
    return out
