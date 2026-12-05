"""MISC BTCDRIVE 1.0 - ride the first-hour move of Bitcoin's US session to the close ($100,000 a trade).

# AUGUR-SOURCE: claude

Desktop overnight hunt 2026-12-03 (owner: "search for profitable strategies ... autovalidate anything promising ...
trend following and price action based"; MANAGER go on the validate, board row 236).
Pre-registration: C:/EdgeLog/manager/prereg/DESKTOP_HUNT_1203_R2_PREREG.md, cell B3 (written before any run).
NOT A BLIND READ: the default cell was screened on 2016-07-01 .. 2025-06-30 before this file was written
(74 trades a year, 6 of 8 folds up, random-side control 97th percentile, ROC@30k 12.2 - a near miss on the hunt's own
15 line, a pass on the house loose screen). 2025-07-01 .. 2026-06-30 has never been read for this rule.

RESEARCH PROXY: the master is Bitstamp BTC/USD spot cut to weekdays 09:30-16:00 ET. It stands in for CME Bitcoin
futures or a spot fund. A pass here is a lead on a market the owner does not trade today, to be re-read on real bars.

-- The rule ------------------------------------------------------------------------------
For each weekday session (09:30-16:00 ET):
  * ATR = today's 09:30 open x the mean of (session high - low) / session open over the previous 20 FULL sessions
    (strictly earlier days);
  * at `sig_minutes` after the open (default 60 = 10:30), M = that bar's open minus the 09:30 open;
  * if |M| >= move_k x ATR, enter at that bar's open with sign(M);
  * `use_stop`: stop at the 09:30 open price (a touch inside any bar from the entry bar on; a bar that opens beyond
    it fills at its open);
  * otherwise exit at the open of the 15:55 bar. One trade a day, never overnight.

INFORMATION TIMES: ATR reads earlier sessions and today's 09:30 open. M reads the 09:30 open and the entry bar's own
open, which is the entry price. Nothing after the entry print selects a trade.

-- Sizing and costs --------------------------------------------------------------------------
t[2] is DOLLARS: notional x side x (exit / entry - 1) - notional x cost_bps / 10,000 (default 4 basis points a round
trip: a full-size CME contract or a spot fund with one tick each way). Costs are inside the plugin, so the job runs
cost_pts 0, mult 1. The screen's stress line was 8 basis points; 10 is the Micro contract with its fixed fee.
"""
import numpy as np
import pandas as pd

STRATEGY_NAME = "MISC BTCDRIVE 1.0 - first-hour drive of Bitcoin's US session (spot proxy)"
DESCRIPTION = ("At 10:30 ET, if Bitcoin has moved at least move_k x its average US-session range from the 09:30 open, "
               "ride that direction to 15:55 with a stop at the 09:30 open. $100,000 a trade, costs inside the plugin "
               "-> job cost_pts 0, mult 1. Bitstamp spot stands in for CME Bitcoin futures.")

_AUGUR_MARKET = {"instrument": "BTC", "timeframe": "5m", "session": "rth", "source": "bitstamp_spot_rth"}

DEFAULT_PARAMS = {
    "sig_minutes": {"default": 60, "min": 30, "max": 120, "step": 30, "hard_min": 5, "type": "int",
                    "label": "Decision time (minutes after 09:30)",
                    "tooltip": "60 = decide and enter at 10:30 ET."},
    "move_k": {"default": 0.25, "min": 0.15, "max": 0.50, "step": 0.05, "type": "float",
               "label": "Minimum move (x average session range)",
               "tooltip": "Trade only if the move from the 09:30 open is at least this many average session ranges."},
    "use_stop": {"default": True, "type": "bool", "label": "Stop at the 09:30 open",
                 "tooltip": "Exit if price trades back through the session's opening price."},
    "notional": {"default": 100000, "min": 100000, "max": 100000, "hard_min": 100000, "hard_max": 100000, "step": 1,
                 "type": "int", "label": "Dollars a trade", "tooltip": "Fixed: constant $100,000 notional."},
    "cost_bps": {"default": 4.0, "min": 4.0, "max": 4.0, "hard_min": 4.0, "hard_max": 4.0, "step": 1.0,
                 "type": "float", "label": "Cost (basis points a round trip)",
                 "tooltip": "Fixed: 4 basis points of notional a round trip."},
}

PARAM_GRID_PRESETS = {
    "Short  (the prereg default)": {"sig_minutes": [60], "move_k": [0.25], "use_stop": [True]},
    "Medium (prereg ranges)": {"sig_minutes": [30, 60, 90, 120], "move_k": [0.15, 0.25, 0.35, 0.50],
                               "use_stop": [True, False]},
}

PNL_UNITS = "usd"

_OPEN_MIN = 570
_CLOSE_MIN = 960
_STEP = 5
_ATR_LEN = 20


def _sessions(index):
    idx = pd.DatetimeIndex(index)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy()
    ok = np.flatnonzero((minute >= _OPEN_MIN) & (minute < _CLOSE_MIN) & (idx.dayofweek.to_numpy() < 5))
    if not len(ok):
        return minute, []
    cut = np.flatnonzero(np.diff(date[ok]) != 0) + 1
    return minute, np.split(ok, cut)


def _ride(o, h, l, side, e, x, ep, stop):
    """(exit bar, exit price) holding from bar e (entered at ep) to the open of bar x."""
    if stop is not None:
        for j in range(e, x):
            if side > 0 and l[j] <= stop:
                return j, (min(stop, o[j]) if j > e else stop)
            if side < 0 and h[j] >= stop:
                return j, (max(stop, o[j]) if j > e else stop)
    return x, o[x]


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 sig_minutes: int = 60, move_k: float = 0.25, use_stop: bool = True,
                 notional: int = 100000, cost_bps: float = 4.0,
                 return_trades: bool = False, _stop_event=None, _pause_event=None, **_ignore):
    n = len(closes)
    if n < 500 or index is None or len(index) != n:
        return None
    o = np.asarray(opens, float); h = np.asarray(highs, float); l = np.asarray(lows, float)
    minute, sessions = _sessions(index)
    full_bars = (_CLOSE_MIN - _OPEN_MIN) // _STEP
    sig_at = _OPEN_MIN + int(sig_minutes)
    hist = []
    trades = []
    for bars in sessions:
        if _stop_event is not None and _stop_event.is_set():
            return None
        m = minute[bars]
        a = int(bars[0])
        if len(hist) >= _ATR_LEN and m[0] == _OPEN_MIN:
            e = bars[m == sig_at]; x = bars[m == _CLOSE_MIN - _STEP]
            if len(e) and len(x) and int(x[0]) > int(e[0]):
                e = int(e[0]); x = int(x[0])
                atr = float(np.mean(hist[-_ATR_LEN:])) * o[a]
                mv = o[e] - o[a]
                if mv != 0 and abs(mv) >= float(move_k) * atr:
                    side = 1 if mv > 0 else -1
                    ep = float(o[e])
                    xb, xp = _ride(o, h, l, side, e, x, ep, float(o[a]) if use_stop else None)
                    usd = float(notional) * side * (float(xp) / ep - 1.0) - float(notional) * float(cost_bps) / 10000.0
                    trades.append((e, int(xb), float(usd), side, ep, float(xp)))
        if m[0] == _OPEN_MIN and m[-1] == _CLOSE_MIN - _STEP and len(bars) >= full_bars - 2 and o[a] > 0:
            hist.append(float((h[bars].max() - l[bars].min()) / o[a]))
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
    """Every trade enters and leaves inside one US session."""
    return [[] for _ in (trades or [])]
