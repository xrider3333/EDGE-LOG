"""ORB LEAD 1.1 = ORB LEAD 1.0 with the STOP OPEN as a second searched knob (owner 12-13, run #590 notes: a validate
needs two knobs that move, so the 2E surface and 2F parallel coordinates exist). stop_frac searches 0.5..3.0 x range
(the parent ORB_3_6 range 0.5..2.5, widened to 3.0 so the 2.5 crown is not on the edge). Everything else is 1.0.

ORB LEAD 1.0 - the ORB #314 / #546 mechanism (ORB_3_6.py core, untouched) with ONE added gate: take the
breakout only when NQ is LEADING ES at the entry. Family ORB (improvement), sibling of family LEAD.

# AUGUR-SOURCE: claude

Prereg: C:/EdgeLog/manager/prereg/deepdive1212-orblead.md.

WHERE IT CAME FROM (2026-12-12 deep dive, not a blind read): run #546's own walk-forward trades, split on the
gate below at the entry bar: NQ-led 753 trades, +0.122 R a trade (t 4.0); ES-led 406 trades, +0.001 R
(2016-07..2025-06; 2016-21 +0.109 vs -0.035, 2021-25 +0.133 vs +0.039). All of the leg's profit sits in the
NQ-led trades. Probe: C:/EdgeLog/manager/strategy_sweeps/deepdive1212/legsplit.py.
This is the opposite sign to the routed XCONFIRM r1 idea (size up when ES confirms).

-- The gate -------------------------------------------------------------------------------
ext(X) = (close of the last 5-minute bar finished BEFORE the entry bar - today's 09:30 open) / ATR(X),
ATR = mean cash-session range of the 20 FULL sessions before today, each instrument on its own bars.
lead = side x (ext(NQ) - ext(ES)).   Trade kept only when lead >= `lead_min`.
A trade whose gate cannot be read (no ES bar, fewer than 20 sessions, entry on the session's first bar) is
DROPPED, never taken ungated.

WHY DROPPING IS THE SAME AS NOT TAKING: the core takes at most one trade a session and carries no state from
one trade to the next (its filters read bars and prior sessions, never earlier trades), so removing a trade
from the finished list changes no other trade.

INFORMATION TIMES: the gate reads the bar BEFORE the core's entry bar on both tapes (one bar older than the
core's own close-confirm read); both ATRs read completed earlier sessions only.

MASTERS: NQ = the job's unadjusted cash master. ES = the registered ES 5m cash unadjusted master, read through
augur_engine.data.find_master. Same-day levels and range ATRs only: a roll on either tape cannot move the gate.

DEFAULTS = #314's crown knobs (the #546 seat): or_bars 2, first-candle direction, close-confirm, buffer 0.25,
stop 2.5 x range, breakeven 0.5 R, target 5 R, vol-regime 0.75, volume pace 0.80. They are PINNED: the search
tunes `lead_min` only, so the run reads the gate and nothing else. Baseline = run #546.
"""
import importlib.util as _ilu
import os as _os
import warnings

import numpy as np
import pandas as pd

_SRC = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "ORB_3_6.py")
_spec = _ilu.spec_from_file_location("_orb36_lead", _SRC)
_base = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_base)

STRATEGY_NAME = "ORB LEAD 1.1 - #314 mechanism, taken only when NQ leads ES, stop searched"
DESCRIPTION = ("ORB #314's close-confirm opening-range breakout on NQ 5m, kept only when NQ's move from the open "
               "is ahead of ES's (each measured against its own usual day range). Crown knobs pinned; the lead "
               "margin is the one tuned knob.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m"}
_AUGUR_PARENT = "ORB_3_6.py"

DEFAULT_PARAMS = {
    "lead_min":       {"default": 0.0,  "min": -0.10, "max": 0.20, "step": 0.10, "type": "float",
                       "label": "NQ lead over ES needed (range units) - RANGE -0.1 to 0.2",
                       "tooltip": "NQ's move from the open minus ES's, each divided by its own 20-session range, in "
                                  "the trade direction, read one bar before the entry. Kept only at or above this."},
    "or_bars":        {"default": 2,    "min": 2,    "max": 2,    "step": 1,    "type": "int",   "label": "Opening range (5m bars) - PINNED 2"},
    "trade_mode":     {"default": "First-candle dir", "type": "str", "options": ["First-candle dir"],            "label": "Direction - PINNED"},
    "stop_frac":      {"default": 2.5,  "min": 0.5,  "max": 3.0,  "step": 0.25, "type": "float", "label": "Stop (x range width)"},
    "breakout_buf":   {"default": 0.25, "min": 0.25, "max": 0.25, "step": 0.05, "type": "float", "label": "Breakout buffer - PINNED"},
    "close_confirm":  {"default": True,  "type": "bool", "options": [True],                                      "label": "Confirm at bar close - PINNED ON"},
    "partial_exit_R": {"default": 0.0,  "min": 0.0,  "max": 0.0,  "step": 0.5,  "type": "float", "label": "Partial exit - PINNED OFF"},
    "trail_bars":     {"default": 0,    "min": 0,    "max": 0,    "step": 1,    "type": "int",   "label": "Trailing stop - PINNED OFF"},
    "be_after_R":     {"default": 0.5,  "min": 0.5,  "max": 0.5,  "step": 0.25, "type": "float", "label": "Breakeven after (x risk) - PINNED"},
    "target_R":       {"default": 5.0,  "min": 5.0,  "max": 5.0,  "step": 0.5,  "type": "float", "label": "Target (x risk) - PINNED"},
    "atr_filter":     {"default": 0.75, "min": 0.75, "max": 0.75, "step": 0.05, "type": "float", "label": "Vol-regime filter - PINNED"},
    "vpace_filter":   {"default": 0.8,  "min": 0.8,  "max": 0.8,  "step": 0.05, "type": "float", "label": "Volume-pace gate - PINNED"},
    "flat_eod":       {"default": True,  "type": "bool", "options": [True],                                      "label": "Flat at the close - PINNED on"},
    "skip_holidays":  {"default": True,  "type": "bool", "options": [True],                                      "label": "Skip holidays - PINNED on"},
}

PNL_UNITS = "points"

_OPEN_MIN = 570
_CLOSE_MIN = 960
_ATR_LEN = 20
_FULL_LAST_MIN = 950

_ES_MEMO = {}
_ES_WARNED = set()


def _local_parts(idx):
    idx = pd.DatetimeIndex(idx)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy().astype(np.int64)
    minute = (idx.hour * 60 + idx.minute).to_numpy().astype(np.int64)
    return date, minute


def _ext_series(date, minute, o, h, l, c):
    """Per bar: (close - that session's 09:30 open) / ATR; nan where the session did not open at 09:30 or fewer
    than 20 full sessions precede it. ATR reads completed earlier sessions only."""
    n = len(date)
    ext = np.full(n, np.nan)
    if n == 0:
        return ext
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
        if minute[rth[-1]] >= _FULL_LAST_MIN:
            ranges.append(float(h[rth].max() - l[rth].min()))
    return ext


def _es_from_arrays(idx, o, h, l, c):
    date, minute = _local_parts(idx)
    return {"key": date * 1440 + minute, "date": date, "ext": _ext_series(date, minute, o, h, l, c)}


def _es_table():
    try:
        from augur_engine.data import find_master
        from augur_engine.paths import UPLOADS
        m = find_master("ES", "5m", "rth", "db_noadj_rth")
        if m is None:
            raise FileNotFoundError("ES 5m rth db_noadj_rth master is not registered")
        path = _os.path.join(UPLOADS, m["filename"])
        st = _os.stat(path)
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
            warnings.warn("ORB_LEAD: ES feed unavailable (%s) - no trades" % (exc,))
        return None


def _es_ext_at(es, date_v, minute_v):
    k = int(date_v) * 1440 + int(minute_v)
    p = int(np.searchsorted(es["key"], k, side="right")) - 1
    if p < 0 or es["date"][p] != date_v:
        return np.nan
    return float(es["ext"][p])


def lead_of(trades, date, minute, ext_nq, es):
    """lead per trade (nan = cannot be read). trades = the core's tuples (entry_bar, exit_bar, pnl, side, ...)."""
    out = np.full(len(trades), np.nan)
    for i, t in enumerate(trades):
        eb = int(t[0]); sd = int(t[3]); k = eb - 1
        if k < 0 or date[k] != date[eb] or minute[k] < _OPEN_MIN:
            continue
        a = ext_nq[k]
        if not np.isfinite(a):
            continue
        b = _es_ext_at(es, date[k], minute[k])
        if not np.isfinite(b):
            continue
        out[i] = sd * (float(a) - b)
    return out


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 lead_min: float = 0.0,
                 or_bars: int = 2, trade_mode: str = "First-candle dir", stop_frac: float = 2.5,
                 breakout_buf: float = 0.25, close_confirm: bool = True, partial_exit_R: float = 0.0,
                 trail_bars: int = 0, be_after_R: float = 0.5, target_R: float = 5.0,
                 atr_filter: float = 0.75, vpace_filter: float = 0.8,
                 flat_eod: bool = True, skip_holidays: bool = True, session_in_progress: bool = False,
                 return_trades: bool = False, return_levels: bool = False,
                 _stop_event=None, _pause_event=None, _es_feed=None, **_ignore):
    n = len(closes)
    if index is None or len(index) != n:
        return None
    base = _base.run_backtest(
        opens, highs, lows, closes, volumes=volumes, or_bars=or_bars, trade_mode=trade_mode,
        stop_frac=stop_frac, vpace_filter=vpace_filter, breakout_buf=breakout_buf,
        close_confirm=close_confirm, partial_exit_R=partial_exit_R, trail_bars=trail_bars,
        be_after_R=be_after_R, atr_filter=atr_filter, target_R=target_R, flat_eod=flat_eod,
        skip_holidays=skip_holidays, session_in_progress=session_in_progress, day_id=day_id,
        return_trades=True, _stop_event=_stop_event, _pause_event=_pause_event, return_levels=True)
    if base is None or not base.get("trades"):
        return None
    es = _es_feed if _es_feed is not None else _es_table()
    if es is None:
        return None
    o = np.asarray(opens, float); h = np.asarray(highs, float)
    l = np.asarray(lows, float); c = np.asarray(closes, float)
    date, minute = _local_parts(index)
    ext_nq = _ext_series(date, minute, o, h, l, c)
    lead = lead_of(base["trades"], date, minute, ext_nq, es)
    keep = np.isfinite(lead) & (lead >= float(lead_min))
    trades = [t for t, k in zip(base["trades"], keep) if k]
    levels = [v for v, k in zip(base.get("levels") or [], keep) if k]
    if not trades:
        return None
    p = np.array([t[2] for t in trades], float)
    w = p[p > 0]; ls = p[p < 0]
    gw = float(w.sum()); gl = float(-ls.sum())
    cum = np.cumsum(p); peak = np.maximum.accumulate(cum)
    out = {"total_pnl": float(p.sum()), "num_trades": int(len(p)),
           "win_rate": float(100.0 * len(w) / len(p)),
           "profit_factor": (gw / gl) if gl > 1e-9 else (float("inf") if gw > 0 else 0.0),
           "max_drawdown": float((cum - peak).min()),
           "avg_pnl": float(p.mean()), "wins": int(len(w)), "losses": int(len(ls))}
    if return_trades:
        out["trades"] = trades
    if return_levels:
        out["levels"] = levels
    return out
