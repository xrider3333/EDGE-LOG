"""MISC ORHOLDX 1.0 - ORHOLD 1.0 taken only when the OTHER index confirms (NQ trades, ES confirms).

Prereg: C:/EdgeLog/manager/prereg/hunt1212-orhold-reserve.md (arm R3). Code = ORHOLD 1.0 plus ONE gate:
the trade is taken only if ES, on the bar that closes at the same decision instant, has ALSO closed outside ITS
OWN opening range on the same side. Reason fixed before any run: the family's money is index-wide trend days;
an NQ-only break is more often a megacap push that fades. New information (a second market), not a re-tune.

SECOND MARKET: ES comes from the house 5-minute cash master on disk, augur_uploads/NOADJ_ES_5m_RTH.csv (source
db_noadj_rth), read once per process and cached - a plain local file read, the same pattern as
MISC_BTCNQDRIVE_1_0.py. File missing, or no ES bar at the decision minute = no trade that day.
INFORMATION TIMES of the gate: ES's range ends with the NQ range; ES's decision bar closes at the same instant
as the NQ decision bar, before the fill bar opens. `x_mode` is NOT searched: 1 = need agreement (the run),
0 = gate off (reproduces ORHOLD 1.0 exactly), -1 = mirror control (trade only when ES does NOT agree).
Text below is ORHOLD 1.0's.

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
import os

import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC ORHOLDX 1.0 · timed entry outside the opening range, confirmed by ES (NQ cash session)'
DESCRIPTION = ("At a fixed time after the open, buy if price has closed above the opening range, sell if "
               "below; stop a fraction of the 20-session range away; flat at the close. One trade a day. Taken only when ES is also outside its own range, same side.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m", "session": "rth", "source": "db_noadj_rth"}

DEFAULT_PARAMS = {
    "entry_min": {"hard_min": 15, "default": 60, "min": 30, "max": 120, "step": 15, "type": "int",
                  "label": "Decision time (minutes after 09:30)",
                  "tooltip": "The trade is taken at the open of the bar that starts this many minutes after 09:30."},
    "stop_atr": {"default": 0.25, "min": 0.15, "max": 0.75, "step": 0.1, "type": "float",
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
                            "stop_atr": [0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75], "or_min": [15, 30]},
}

PNL_UNITS = "points"

_OPEN_MIN = 570      # 09:30 ET
_CLOSE_MIN = 960     # 16:00 ET
_ATR_LEN = 20
_FULL_LAST_MIN = 950  # a session whose last cash bar starts at or after 15:50 counts as full
_X_FILE = "NOADJ_ES_5m_RTH.csv"
_X_TABLE = None      # cached {yyyymmdd: (minute[], high[], low[], close[])}, cash bars only; tests may set it
_X_TRIED = False


def _x_path():
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(here), "augur_uploads", _X_FILE)


def _build_x_table(ts, h, l, c):
    """{yyyymmdd: (minute, high, low, close)} of the other market's cash bars. ts = bar-start epoch seconds, UTC."""
    idx = pd.to_datetime(np.asarray(ts), unit="s", utc=True).tz_convert("US/Eastern").tz_localize(None)
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy()
    h = np.asarray(h, float); l = np.asarray(l, float); c = np.asarray(c, float)
    ok = np.flatnonzero((minute >= _OPEN_MIN) & (minute < _CLOSE_MIN))
    out = {}
    if not len(ok):
        return out
    cut = np.flatnonzero(np.diff(date[ok]) != 0) + 1
    for bars in np.split(ok, cut):
        out[int(date[bars[0]])] = (minute[bars].copy(), h[bars].copy(), l[bars].copy(), c[bars].copy())
    return out


def _x_table():
    global _X_TABLE, _X_TRIED
    if _X_TABLE is not None or _X_TRIED:
        return _X_TABLE
    _X_TRIED = True
    p = _x_path()
    if os.path.exists(p):
        df = pd.read_csv(p, usecols=["time", "high", "low", "close"]).sort_values("time")
        _X_TABLE = _build_x_table(df["time"].to_numpy(), df["high"].to_numpy(), df["low"].to_numpy(),
                                  df["close"].to_numpy())
    return _X_TABLE


def _x_side(tab, day, t_or_end, k_minute):
    """+1 / -1 / 0 = where the other market's bar starting at k_minute closed against ITS OWN opening range
    (bars starting before t_or_end). None = no usable bars that day."""
    row = tab.get(day) if tab else None
    if row is None:
        return None
    m, h, l, c = row
    if not len(m) or m[0] != _OPEN_MIN:
        return None
    orb = m < t_or_end
    pos = int(np.searchsorted(m, k_minute))
    if pos >= len(m) or m[pos] != k_minute or not orb.any():
        return None
    hi = float(h[orb].max()); lo = float(l[orb].min())
    return 1 if c[pos] > hi else (-1 if c[pos] < lo else 0)


def _levels_row(entry_bar, side, entry, risk, stop):
    return {"entry_bar": int(entry_bar), "side": int(side), "entry": float(entry), "risk": float(risk),
            "stop": float(stop), "target": None, "be_trigger": None, "be_stop": None, "be_bar": None,
            "trail": False, "partial": False}


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 entry_min: int = 60, stop_atr: float = 0.25, or_min: int = 30, x_mode: int = 1,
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
    xm = int(x_mode)
    xtab = _x_table() if xm != 0 else None
    if xm != 0 and not xtab:
        return None                       # no second market on disk = no trades (never an ungated run)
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
                if sd != 0 and xm != 0:
                    xs = _x_side(xtab, int(date[k]), t_or_end, int(minute[k]))
                    if xs is None or (xm == 1 and xs != sd) or (xm == -1 and xs == sd):
                        sd = 0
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
