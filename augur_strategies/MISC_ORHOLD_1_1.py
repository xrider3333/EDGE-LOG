"""MISC ORHOLD 1.1 - ORHOLD 1.0 with a stop floor of 0.25 x the 20-session range (NQ cash session).

ARM C of prereg C:/EdgeLog/manager/prereg/hunt1212-orhold-arms.md. Code identical to 1.0; the only change is
the searched stop range, 0.25..0.75 instead of 0.15..0.75. Reason fixed before the run: a stop under 0.25 x
the range is about one 5-minute bar at 10:30, so its fills depend on the order of prices inside a bar, and
a yearly re-pick on the Razer always chose the tightest stop. SECOND LOOK at the same lockbox year: the book
bar is doubled (see the prereg). Text below is 1.0's.

# AUGUR-SOURCE: claude

Provenance: the round-3 price-action map of 2026-12-12 (prereg hunt1212-r3-pamap, 8,624 stop-defined cells on
NQ + ES, 0 survivors). Its only repeat cluster was this rule. NOT A BLIND READ: the default point below is the
best cell of that map on 2016-07..2025-06 (1,016 trades, +0.176 R a trade). It is a challenger inside the
known continuation family (ORB / NOISE), sent to the engine on the loose screen.
Prereg: C:/EdgeLog/manager/prereg/hunt1212-orhold.md.

-- The rule -----------------------------------------------------------------------------
Opening range = high and low of the first `or_min` minutes of the cash session (09:30 on).
At `entry_min` minutes after 09:30: if the last finished 5-minute bar closed ABOVE the range high -> BUY the
next bar's open; if it closed BELOW the range low -> SELL it; inside the range -> no trade today.
Stop = `stop_atr` x ATR from the entry, ATR = mean cash-session range (high - low) of the 20 FULL sessions
before today (fewer than 20 on record = no trade). Filled at the stop, or at the bar's open when a later bar
opens through it. Exit = close of the session's last cash bar. One trade a day, never overnight.
`or_min` above `entry_min` is read as `entry_min` (the range cannot outlast the decision bar).

INFORMATION TIMES: the range and the decision close are finished before the fill bar opens; ATR reads
completed earlier sessions only. The stop is checked from the entry bar on.

MASTER: the unadjusted cash master (db_noadj_rth). Every level is same-day and ATR is a range, so a
contract roll cannot move a level or a P&L.

-- Costs ----------------------------------------------------------------------------------
PnL is NQ points in the trade tuple; the job charges the house round trip (cost_pts 0.533, mult 20).
"""
import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC ORHOLD 1.1 · timed entry outside the opening range, stop floor 0.25 (NQ cash session)'
DESCRIPTION = ("At a fixed time after the open, buy if price has closed above the opening range, sell if "
               "below; stop a fraction of the 20-session range away; flat at the close. One trade a day.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m", "session": "rth", "source": "db_noadj_rth"}

DEFAULT_PARAMS = {
    "entry_min": {"hard_min": 15, "default": 60, "min": 30, "max": 120, "step": 15, "type": "int",
                  "label": "Decision time (minutes after 09:30)",
                  "tooltip": "The trade is taken at the open of the bar that starts this many minutes after 09:30."},
    "stop_atr": {"default": 0.25, "min": 0.25, "max": 0.75, "step": 0.1, "type": "float",
                 "label": "Stop (x 20-session range)",
                 "tooltip": "Stop distance from the entry as a multiple of the mean cash-session range of the "
                            "20 full sessions before today."},
    "or_min": {"hard_min": 5, "default": 30, "min": 15, "max": 30, "step": 15, "type": "int",
               "label": "Opening range (minutes)",
               "tooltip": "High and low of the first this-many minutes of the cash session."},
}

PARAM_GRID_PRESETS = {
    "Short  (map cell)": {"entry_min": [60], "stop_atr": [0.25], "or_min": [30]},
    "Medium (neighbours)": {"entry_min": [30, 45, 60, 75, 90, 105, 120],
                            "stop_atr": [0.25, 0.35, 0.45, 0.55, 0.65, 0.75], "or_min": [15, 30]},
}

PNL_UNITS = "points"

_OPEN_MIN = 570      # 09:30 ET
_CLOSE_MIN = 960     # 16:00 ET
_ATR_LEN = 20
_FULL_LAST_MIN = 950  # a session whose last cash bar starts at or after 15:50 counts as full


def _levels_row(entry_bar, side, entry, risk, stop):
    return {"entry_bar": int(entry_bar), "side": int(side), "entry": float(entry), "risk": float(risk),
            "stop": float(stop), "target": None, "be_trigger": None, "be_stop": None, "be_bar": None,
            "trail": False, "partial": False}


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 entry_min: int = 60, stop_atr: float = 0.25, or_min: int = 30,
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
    em = int(entry_min); om = min(int(or_min), em); sk = float(stop_atr)
    t_entry = _OPEN_MIN + em; t_or_end = _OPEN_MIN + om
    ranges = []                           # cash range of every earlier FULL session, oldest first
    trades = []; levels = []
    for a, b in zip(starts, ends):
        if _stop_event is not None and _stop_event.is_set():
            return None
        m = minute[a:b]
        rth = np.flatnonzero((m >= _OPEN_MIN) & (m < _CLOSE_MIN)) + a
        if len(rth) < 2:
            continue
        mr = minute[rth]
        atr = float(np.mean(ranges[-_ATR_LEN:])) if len(ranges) >= _ATR_LEN else None
        if atr is not None and atr > 0 and sk > 0 and mr[0] == _OPEN_MIN:
            q = int(np.searchsorted(mr, t_entry))          # position of the fill bar inside the session
            orb = rth[mr < t_or_end]
            if 0 < q < len(rth) and mr[q] == t_entry and len(orb) > 0:
                k = int(rth[q - 1])                        # the last finished bar before the fill bar
                hi = float(h[orb].max()); lo = float(l[orb].min())
                sd = 1 if c[k] > hi else (-1 if c[k] < lo else 0)
                if sd != 0:
                    eb = int(rth[q]); ep = float(o[eb])
                    risk = sk * atr; stop = ep - sd * risk
                    xp = float(c[rth[-1]]); xb = int(rth[-1])
                    for j in rth[q:]:
                        if sd == 1 and l[j] <= stop:
                            xp = min(float(o[j]), stop) if j != eb else stop
                            xb = int(j); break
                        if sd == -1 and h[j] >= stop:
                            xp = max(float(o[j]), stop) if j != eb else stop
                            xb = int(j); break
                    trades.append((eb, xb, float(sd * (xp - ep)), sd, ep, float(xp)))
                    if return_levels:
                        levels.append(_levels_row(eb, sd, ep, risk, stop))
        if mr[0] == _OPEN_MIN and mr[-1] >= _FULL_LAST_MIN:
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
    """Every trade leaves in the session it entered: no trade is held through a close."""
    return [[] for _ in (trades or [])]
