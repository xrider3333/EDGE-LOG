"""MISC ORHOLDL 1.0 - ORHOLD's timed entry outside the opening range, taken only when NQ leads ES.

Family LEAD, member 2 (deep dive 2026-12-12). Parent = MISC_ORHOLD_1_0.py, called unchanged:
  opening range = high / low of the first `or_min` minutes; at 09:30 + `entry_min`, if the last finished 5m
  bar closed above the range high buy the next bar's open, below the range low sell it; stop = `stop_atr` x the
  mean cash-session range of the 20 full sessions before today; exit at the session close; one trade a day.

Gate (the only change): on that same last finished bar,
  ext(X) = (X close - X 09:30 open) / X's mean cash-session range of the prior 20 full sessions
  lead   = side x (ext(NQ) - ext(ES))
and the trade is kept only when lead >= `lead_min`. The gate reads the bar before the entry on both tapes, so it
uses nothing the entry bar or any later bar knows. A trade whose gate cannot be read is dropped (never taken
ungated). The ES 5m cash-session unadjusted master is read through augur_engine.data.find_master (same helper code
as ORB_LEAD_1_0.py, loaded from that file).

Why: on the in-sample map the early ORHOLD entries (10:00 to 10:30) earn their money when NQ is ahead of ES and
lose when ES is ahead; by 11:00 the split is gone. Knob ranges are cut to the entries where the gate reads.
Twin = the parent MISC_ORHOLD_1_0 run on the same window (its validate is on file / in the queue).
"""
import importlib.util as _ilu
import os as _os

import numpy as np

_DIR = _os.path.dirname(_os.path.abspath(__file__))


def _load(tag, fn):
    spec = _ilu.spec_from_file_location(tag, _os.path.join(_DIR, fn))
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_base = _load("_orhold10_for_lead", "MISC_ORHOLD_1_0.py")
_lead = _load("_orblead10_helpers", "ORB_LEAD_1_0.py")

STRATEGY_NAME = "MISC ORHOLDL 1.0 - timed entry outside the opening range, only when NQ leads ES"
DESCRIPTION = ("ORHOLD's timed entry outside the opening range on NQ 5m, hold to the close with a stop in "
               "20-session-range units, kept only when NQ's move from the open is ahead of ES's (each measured "
               "against its own usual day range).")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m", "session": "rth", "source": "db_noadj_rth"}
_AUGUR_PARENT = "MISC_ORHOLD_1_0.py"

DEFAULT_PARAMS = {
    "entry_min": {"hard_min": 15, "default": 30, "min": 30, "max": 60, "step": 15, "type": "int",
                  "label": "Decision time (minutes after 09:30)",
                  "tooltip": "The trade is taken at the open of the bar that starts this many minutes after 09:30."},
    "stop_atr": {"default": 0.25, "min": 0.25, "max": 0.45, "step": 0.1, "type": "float",
                 "label": "Stop (x 20-session range)",
                 "tooltip": "Stop distance from the entry as a multiple of the mean cash-session range of the "
                            "20 full sessions before today."},
    "or_min": {"hard_min": 5, "default": 15, "min": 15, "max": 30, "step": 15, "type": "int",
               "label": "Opening range (minutes)",
               "tooltip": "High and low of the first this-many minutes of the cash session."},
    "lead_min": {"default": 0.0, "min": -0.10, "max": 0.10, "step": 0.10, "type": "float",
                 "label": "NQ lead over ES needed (range units)",
                 "tooltip": "NQ's move from the open minus ES's, each divided by its own 20-session range, in the "
                            "trade direction, read on the last finished bar before the entry. Kept only at or "
                            "above this."},
}

PNL_UNITS = "points"


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 entry_min: int = 30, stop_atr: float = 0.25, or_min: int = 15, lead_min: float = 0.0,
                 return_trades: bool = False, return_levels: bool = False,
                 _stop_event=None, _pause_event=None, _es_feed=None, **_ignore):
    n = len(closes)
    if index is None or len(index) != n:
        return None
    base = _base.run_backtest(opens, highs, lows, closes, volumes=volumes, day_id=day_id, index=index,
                              entry_min=entry_min, stop_atr=stop_atr, or_min=or_min,
                              return_trades=True, return_levels=True,
                              _stop_event=_stop_event, _pause_event=_pause_event)
    if base is None or not base.get("trades"):
        return None
    es = _es_feed if _es_feed is not None else _lead._es_table()
    if es is None:
        return None
    o = np.asarray(opens, float); h = np.asarray(highs, float)
    l = np.asarray(lows, float); c = np.asarray(closes, float)
    date, minute = _lead._local_parts(index)
    ext_nq = _lead._ext_series(date, minute, o, h, l, c)
    lead = _lead.lead_of(base["trades"], date, minute, ext_nq, es)
    keep = np.isfinite(lead) & (lead >= float(lead_min))
    trades = [t for t, k in zip(base["trades"], keep) if k]
    levels = [v for v, k in zip(base.get("levels") or [], keep) if k]
    out = _base._score(trades, return_trades)
    if out is None:
        return None
    if return_levels:
        out["levels"] = levels
    return out


def mark_open_trades(trades, opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                     **params):
    """Every trade leaves in the session it entered: no trade is held through a close."""
    return [[] for _ in (trades or [])]
