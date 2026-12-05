"""MISC BTCNQDRIVE 1.0 - Bitcoin follows the Nasdaq future's first-hour move to the close ($100,000 a trade).

# AUGUR-SOURCE: claude

Desktop overnight hunt 2026-12-03 (owner: "search for profitable strategies ... autovalidate anything promising ...
trend following and price action based").
Pre-registration: C:/EdgeLog/manager/prereg/DESKTOP_HUNT_1203_R7_PREREG.md, cell X1 (written before any run).
NOT A BLIND READ: the default cell was screened on 2016-07-01 .. 2025-06-30 before this file was written
(119 trades a year, 7 of 8 folds up, random-side control 100th percentile, ten best trades 70% of net, ROC@30k 12.5 -
a near miss on the hunt's own 15 line, a pass on the house loose screen). 2025-07-01 .. 2026-06-30 has never been read
for this rule. Daily P&L correlation on the screen window: 0.24 with MISC BTCDRIVE, 0.22 with MISC BTCEXPAND.
Most of the screen's money is 2021 and 2022, the years Bitcoin traded most like a technology share.

RESEARCH PROXY: the master is Bitstamp BTC/USD spot cut to weekdays 09:30-16:00 ET. It stands in for CME Bitcoin
futures or a spot fund. A pass here is a lead on a market the owner does not trade today, to be re-read on real bars.

-- The rule ------------------------------------------------------------------------------
For each weekday the Nasdaq future (NQ) opens a 09:30 ET session:
  * NQ ATR = the mean of (session high - low), in points, over NQ's previous 20 FULL 09:30-16:00 sessions
    (strictly earlier days);
  * at `sig_minutes` after 09:30 (default 60 = 10:30), M = the open of NQ's bar at that minute minus NQ's 09:30 open;
  * if |M| >= move_k x NQ ATR, enter Bitcoin at the open of ITS bar at that minute, with sign(M);
  * exit at the open of Bitcoin's 15:55 bar. No stop. One trade a day, never overnight.

SECOND MARKET: NQ comes from the house 5-minute RTH master on disk, augur_uploads/NOADJ_NQ_5m_RTH.csv (source
db_noadj_rth), read once per process and cached - a plain local file read, the same pattern as ENGUQ_1M_CTX_1_0.py's
context files. If the file is missing the strategy returns no trades. Contract rolls sit between NQ sessions, so the
09:30 -> signal-minute move never spans one.

INFORMATION TIMES: the NQ ATR reads earlier sessions. M reads NQ's 09:30 open and the open print of NQ's signal bar;
Bitcoin is bought or sold at the open print of its own bar at the same clock minute. The two prints carry the same
timestamp; a live order would trail the NQ print by a moment, which the cost stress has to cover. Nothing after the
entry print selects a trade.

-- Sizing and costs --------------------------------------------------------------------------
t[2] is DOLLARS: notional x side x (exit / entry - 1) - notional x cost_bps / 10,000 (default 4 basis points a round
trip). Costs are inside the plugin, so the job runs cost_pts 0, mult 1.
"""
import os

import numpy as np
import pandas as pd

STRATEGY_NAME = "MISC BTCNQDRIVE 1.0 - Bitcoin follows the Nasdaq future's first-hour move (spot proxy)"
DESCRIPTION = ("At 10:30 ET, if the Nasdaq future has moved at least move_k x its average session range from its 09:30 "
               "open, trade Bitcoin in that direction to 15:55. No stop. $100,000 a trade, costs inside the plugin -> "
               "job cost_pts 0, mult 1. Reads the house NQ 5m RTH master for the signal.")

_AUGUR_MARKET = {"instrument": "BTC", "timeframe": "5m", "session": "rth", "source": "bitstamp_spot_rth"}

DEFAULT_PARAMS = {
    "sig_minutes": {"default": 60, "min": 30, "max": 120, "step": 30, "hard_min": 5, "type": "int",
                    "label": "Decision time (minutes after 09:30)",
                    "tooltip": "60 = read the Nasdaq move and enter Bitcoin at 10:30 ET."},
    "move_k": {"default": 0.25, "min": 0.15, "max": 0.50, "step": 0.05, "type": "float",
               "label": "Minimum Nasdaq move (x its average session range)",
               "tooltip": "Trade only if NQ has moved at least this many average session ranges from its 09:30 open."},
    "notional": {"default": 100000, "min": 100000, "max": 100000, "hard_min": 100000, "hard_max": 100000, "step": 1,
                 "type": "int", "label": "Dollars a trade", "tooltip": "Fixed: constant $100,000 notional."},
    "cost_bps": {"default": 4.0, "min": 4.0, "max": 4.0, "hard_min": 4.0, "hard_max": 4.0, "step": 1.0,
                 "type": "float", "label": "Cost (basis points a round trip)",
                 "tooltip": "Fixed: 4 basis points of notional a round trip."},
}

PARAM_GRID_PRESETS = {
    "Short  (the prereg default)": {"sig_minutes": [60], "move_k": [0.25]},
    "Medium (prereg ranges)": {"sig_minutes": [30, 60, 90, 120], "move_k": [0.15, 0.25, 0.35, 0.50]},
}

PNL_UNITS = "usd"

_OPEN_MIN = 570
_CLOSE_MIN = 960
_STEP = 5
_ATR_LEN = 20
_NQ_FILE = "NOADJ_NQ_5m_RTH.csv"
_NQ_TABLE = None             # cached {yyyymmdd: (o930, atr_pts, {minute: open})}; tests may set it directly
_NQ_TRIED = False


def _nq_path():
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(here), "augur_uploads", _NQ_FILE)


def _build_nq_table(ts, o, h, l):
    """{yyyymmdd: (09:30 open, ATR in points from EARLIER full sessions, {minute: bar open})} from NQ 5m bars.
    ts: epoch seconds (UTC) of each bar start."""
    idx = pd.to_datetime(np.asarray(ts), unit="s", utc=True).tz_convert("US/Eastern").tz_localize(None)
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy()
    o = np.asarray(o, float); h = np.asarray(h, float); l = np.asarray(l, float)
    ok = np.flatnonzero((minute >= _OPEN_MIN) & (minute < _CLOSE_MIN))
    out = {}
    if not len(ok):
        return out
    cut = np.flatnonzero(np.diff(date[ok]) != 0) + 1
    full_bars = (_CLOSE_MIN - _OPEN_MIN) // _STEP
    hist = []
    for bars in np.split(ok, cut):
        m = minute[bars]
        if len(hist) >= _ATR_LEN and m[0] == _OPEN_MIN:
            out[int(date[bars[0]])] = (float(o[bars[0]]), float(np.mean(hist[-_ATR_LEN:])),
                                       {int(mm): float(o[b]) for mm, b in zip(m, bars)})
        if m[0] == _OPEN_MIN and m[-1] == _CLOSE_MIN - _STEP and len(bars) >= full_bars - 2:
            hist.append(float(h[bars].max() - l[bars].min()))
    return out


def _nq_table():
    global _NQ_TABLE, _NQ_TRIED
    if _NQ_TABLE is not None or _NQ_TRIED:
        return _NQ_TABLE
    _NQ_TRIED = True
    p = _nq_path()
    if os.path.exists(p):
        df = pd.read_csv(p, usecols=["time", "open", "high", "low"])
        df = df.sort_values("time")
        _NQ_TABLE = _build_nq_table(df["time"].to_numpy(), df["open"].to_numpy(), df["high"].to_numpy(), df["low"].to_numpy())
    return _NQ_TABLE


def _sessions(index):
    idx = pd.DatetimeIndex(index)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy()
    ok = np.flatnonzero((minute >= _OPEN_MIN) & (minute < _CLOSE_MIN) & (idx.dayofweek.to_numpy() < 5))
    if not len(ok):
        return minute, date, []
    cut = np.flatnonzero(np.diff(date[ok]) != 0) + 1
    return minute, date, np.split(ok, cut)


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 sig_minutes: int = 60, move_k: float = 0.25,
                 notional: int = 100000, cost_bps: float = 4.0,
                 return_trades: bool = False, _stop_event=None, _pause_event=None, **_ignore):
    n = len(closes)
    if n < 500 or index is None or len(index) != n:
        return None
    nq = _nq_table()
    if not nq:
        return None
    o = np.asarray(opens, float)
    minute, date, sessions = _sessions(index)
    sig_at = _OPEN_MIN + int(sig_minutes)
    trades = []
    for bars in sessions:
        if _stop_event is not None and _stop_event.is_set():
            return None
        m = minute[bars]
        row = nq.get(int(date[bars[0]]))
        if row is None or m[0] != _OPEN_MIN:
            continue
        nq_open, nq_atr, nq_bars = row
        nq_sig = nq_bars.get(sig_at)
        if nq_sig is None or not nq_atr > 0:
            continue
        mv = nq_sig - nq_open
        if mv == 0 or abs(mv) < float(move_k) * nq_atr:
            continue
        e = bars[m == sig_at]; x = bars[m == _CLOSE_MIN - _STEP]
        if not (len(e) and len(x)) or int(x[0]) <= int(e[0]):
            continue
        e = int(e[0]); x = int(x[0])
        side = 1 if mv > 0 else -1
        ep = float(o[e]); xp = float(o[x])
        if not ep > 0:
            continue
        usd = float(notional) * side * (xp / ep - 1.0) - float(notional) * float(cost_bps) / 10000.0
        trades.append((e, x, float(usd), side, ep, xp))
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
