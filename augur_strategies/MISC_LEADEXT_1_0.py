"""MISC LEADEXT 1.0 - leadership extension: follow an early NQ move only when NQ is LEADING ES (NQ cash session).

# AUGUR-SOURCE: claude

Family LEAD (new, 2026-12-12 deep dive, chat "Edglogs profitable strategies analysis").
Prereg: C:/EdgeLog/manager/prereg/deepdive1212-leadext.md.

WHERE IT CAME FROM (not a blind read): ORB #546's own walk-forward trades split on NQ-vs-ES leadership at the
entry bar: NQ-led entries 753 trades, +0.122 R a trade; ES-led entries 406 trades, +0.001 R (2016-07..2025-06,
same sign in both halves). The desktop's 12-04 relative-strength grid could not see this: it discovered on
2010-06..2016-06, before intraday continuation paid at all. Probe files: C:/EdgeLog/manager/strategy_sweeps/deepdive1212/.

-- The rule -----------------------------------------------------------------------------
ext(X) = (last finished 5-minute close - today's 09:30 open) / ATR(X), ATR = mean cash-session range (high - low)
of the 20 FULL sessions before today, each instrument on its own bars.
The FIRST finished bar on which |ext(NQ)| reaches `ext_atr` decides the day (once, never again that day):
  side = sign of the NQ move;  lead = side x (ext(NQ) - ext(ES)) on that same bar.
  lead >= `lead_min` and the next bar starts no later than `cutoff_min` minutes after 09:30
      -> enter NQ at the next bar's open, on that side.   Otherwise no trade today.
Stop = `stop_atr` x ATR(NQ) from the entry (filled at the stop, or at the bar's open when a later bar opens
through it). Exit = close of the session's last cash bar. One trade a day, never overnight.

INFORMATION TIMES: the decision bar (NQ and ES) is finished before the fill bar opens; both ATRs read completed
earlier sessions only; the ES bar is matched on the same clock minute, or the latest earlier ES bar of the same
session. No ES bar for the day = no trade (never an ungated entry).

MASTERS: NQ = the job's unadjusted cash master (db_noadj_rth). ES = the registered ES 5m cash unadjusted master,
read through augur_engine.data.find_master. Every level is same-day and each ATR is a range, so a contract roll
on either tape cannot move a level, the gate or a P&L.

-- Costs ----------------------------------------------------------------------------------
PnL is NQ points in the trade tuple; the job charges the house round trip (cost_pts 0.533, mult 20).
"""
import os
import warnings

import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC LEADEXT 1.0 · early NQ extension taken only when NQ leads ES, ATR stop (NQ cash session)'
DESCRIPTION = ("When NQ's move from the open first reaches a fraction of its usual day range, buy or sell in that "
               "direction only if NQ is ahead of ES by a set margin (each measured against its own usual range); "
               "tight stop; flat at the close. One trade a day.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m", "session": "rth", "source": "db_noadj_rth"}

DEFAULT_PARAMS = {
    "ext_atr": {"default": 0.35, "min": 0.30, "max": 0.40, "step": 0.05, "type": "float",
                "label": "Extension that triggers (x 20-session range)",
                "tooltip": "The day is decided on the first finished bar whose close is this far from the 09:30 "
                           "open, as a multiple of the mean cash-session range of the 20 full sessions before."},
    "lead_min": {"default": 0.20, "min": 0.10, "max": 0.30, "step": 0.10, "type": "float",
                 "label": "NQ lead over ES needed (range units)",
                 "tooltip": "NQ's move from the open minus ES's, each divided by its own 20-session range, in the "
                            "trade direction. The trade is taken only at or above this."},
    "stop_atr": {"default": 0.25, "min": 0.15, "max": 0.35, "step": 0.10, "type": "float",
                 "label": "Stop (x 20-session range)",
                 "tooltip": "Stop distance from the entry as a multiple of NQ's mean cash-session range of the "
                            "20 full sessions before today."},
    "cutoff_min": {"hard_min": 15, "default": 270, "min": 90, "max": 270, "step": 180, "type": "int",
                   "label": "Latest entry (minutes after 09:30)",
                   "tooltip": "No entry on a bar that starts later than this many minutes after 09:30."},
}

PARAM_GRID_PRESETS = {
    "Short  (probe cell)": {"ext_atr": [0.35], "lead_min": [0.2], "stop_atr": [0.25], "cutoff_min": [270]},
    "Medium (neighbours)": {"ext_atr": [0.30, 0.35, 0.40], "lead_min": [0.1, 0.2, 0.3],
                            "stop_atr": [0.15, 0.25, 0.35], "cutoff_min": [90, 270]},
}

PNL_UNITS = "points"

_OPEN_MIN = 570      # 09:30 ET
_CLOSE_MIN = 960     # 16:00 ET
_ATR_LEN = 20
_FULL_LAST_MIN = 950  # a session whose last cash bar starts at or after 15:50 counts as full

_ES_MEMO = {}
_ES_WARNED = set()


def _local_parts(idx):
    """(yyyymmdd, minute of day) in US/Eastern for a DatetimeIndex (a naive index is already Eastern)."""
    idx = pd.DatetimeIndex(idx)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy().astype(np.int64)
    minute = (idx.hour * 60 + idx.minute).to_numpy().astype(np.int64)
    return date, minute


def _ext_series(date, minute, o, h, l, c):
    """Per bar: (close - that session's 09:30 open) / ATR and the ATR itself; nan where the session did not open
    at 09:30 or fewer than 20 full sessions precede it. ATR reads completed earlier sessions only."""
    n = len(date)
    ext = np.full(n, np.nan)
    atr_bar = np.full(n, np.nan)
    if n == 0:
        return ext, atr_bar
    cut = np.flatnonzero(np.diff(date) != 0) + 1
    starts = np.concatenate([[0], cut]); ends = np.concatenate([cut, [n]])
    ranges = []
    for a, b in zip(starts, ends):
        m = minute[a:b]
        rth = np.flatnonzero((m >= _OPEN_MIN) & (m < _CLOSE_MIN)) + a
        if len(rth) < 2 or minute[rth[0]] != _OPEN_MIN:
            continue
        if len(ranges) >= _ATR_LEN:
            atr = float(np.mean(ranges[-_ATR_LEN:]))
            if atr > 0:
                ext[rth] = (c[rth] - o[rth[0]]) / atr
                atr_bar[rth] = atr
        if minute[rth[-1]] >= _FULL_LAST_MIN:
            ranges.append(float(h[rth].max() - l[rth].min()))
    return ext, atr_bar


def _es_table():
    """ES 5m cash bars as (key = yyyymmdd * 1440 + minute, ext). None when the master is not held."""
    try:
        from augur_engine.data import find_master
        from augur_engine.paths import UPLOADS
        m = find_master("ES", "5m", "rth", "db_noadj_rth")
        if m is None:
            raise FileNotFoundError("ES 5m rth db_noadj_rth master is not registered")
        path = os.path.join(UPLOADS, m["filename"])
        st = os.stat(path)
        key = (path, st.st_mtime, st.st_size)
        hit = _ES_MEMO.get(key)
        if hit is not None:
            return hit
        df = pd.read_csv(path, usecols=["time", "open", "high", "low", "close"])
        t = df["time"].to_numpy(dtype=np.int64)
        if len(t) > 1 and np.any(np.diff(t) <= 0):
            df = df.sort_values("time").drop_duplicates("time", keep="last")
            t = df["time"].to_numpy(dtype=np.int64)
        idx = pd.DatetimeIndex(pd.to_datetime(t, unit="s", utc=True))
        out = _es_from_arrays(idx, df["open"].to_numpy(float), df["high"].to_numpy(float),
                              df["low"].to_numpy(float), df["close"].to_numpy(float))
        _ES_MEMO.clear()
        _ES_MEMO[key] = out
        return out
    except Exception as exc:
        if "es" not in _ES_WARNED:
            _ES_WARNED.add("es")
            warnings.warn("MISC_LEADEXT: ES feed unavailable (%s) - no trades" % (exc,))
        return None


def _es_from_arrays(idx, o, h, l, c):
    date, minute = _local_parts(idx)
    ext, _ = _ext_series(date, minute, o, h, l, c)
    return {"key": date * 1440 + minute, "date": date, "ext": ext}


def _es_ext_at(es, date_v, minute_v):
    """ES ext on the bar of the same clock minute, else the latest earlier ES bar of the same session; nan if none."""
    k = int(date_v) * 1440 + int(minute_v)
    p = int(np.searchsorted(es["key"], k, side="right")) - 1
    if p < 0 or es["date"][p] != date_v:
        return np.nan
    return float(es["ext"][p])


def _levels_row(entry_bar, side, entry, risk, stop):
    return {"entry_bar": int(entry_bar), "side": int(side), "entry": float(entry), "risk": float(risk),
            "stop": float(stop), "target": None, "be_trigger": None, "be_stop": None, "be_bar": None,
            "trail": False, "partial": False}


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 ext_atr: float = 0.35, lead_min: float = 0.20, stop_atr: float = 0.25, cutoff_min: int = 270,
                 return_trades: bool = False, return_levels: bool = False,
                 _stop_event=None, _pause_event=None, _es_feed=None, **_ignore):
    n = len(closes)
    if n < 500 or index is None or len(index) != n:
        return None
    o = np.asarray(opens, float); h = np.asarray(highs, float)
    l = np.asarray(lows, float); c = np.asarray(closes, float)
    date, minute = _local_parts(index)
    es = _es_feed if _es_feed is not None else _es_table()
    if es is None:
        return None
    xk = float(ext_atr); lm = float(lead_min); sk = float(stop_atr)
    if not (xk > 0 and sk > 0):
        return None
    t_last = _OPEN_MIN + int(cutoff_min)
    ext, atr_bar = _ext_series(date, minute, o, h, l, c)
    cut = np.flatnonzero(np.diff(date) != 0) + 1
    starts = np.concatenate([[0], cut]); ends = np.concatenate([cut, [n]])
    trades = []; levels = []
    for a, b in zip(starts, ends):
        if _stop_event is not None and _stop_event.is_set():
            return None
        m = minute[a:b]
        rth = np.flatnonzero((m >= _OPEN_MIN) & (m < _CLOSE_MIN)) + a
        if len(rth) < 3 or not np.isfinite(atr_bar[rth[0]]):
            continue
        e = ext[rth]
        hit = np.flatnonzero(np.abs(e) >= xk)
        if len(hit) == 0:
            continue
        q = int(hit[0])                                   # the deciding bar (finished), position in the session
        if q + 1 >= len(rth):
            continue
        k = int(rth[q]); eb = int(rth[q + 1])
        if minute[eb] > t_last:
            continue
        sd = 1 if e[q] > 0 else -1
        es_ext = _es_ext_at(es, date[k], minute[k])
        if not np.isfinite(es_ext):
            continue
        if sd * (float(e[q]) - es_ext) < lm:
            continue
        atr = float(atr_bar[k]); ep = float(o[eb])
        risk = sk * atr; stop = ep - sd * risk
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
