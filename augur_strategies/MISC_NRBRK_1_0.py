"""MISC NRBRK 1.0 - narrow-range-day breakout on the NQ cash session.

# AUGUR-SOURCE: claude

Provenance: MISC round 16 (2026-08-24, tools/r16_misc_triage.py run_nrx; MISC_SWEEP.md). The NR4 cell was
closed under the old strict bar (PF >= 1.25 and net/DD >= 8) at PF 1.22 and was never re-scored under the
owner's 11-14 loose screen (STATE_MAP section 17). Prereg: C:/EdgeLog/manager/prereg/hunt1211-nrbrk.md.
NOT A BLIND READ: 2010-06..2025-06 was seen in round 16; the engine's walk-forward and lockbox judge it.

-- The rule -----------------------------------------------------------------------------
If YESTERDAY's cash-session range was the narrowest of the last `nr_len` sessions (4 = Crabel's NR4,
7 = NR7), today rests a buy stop one tick above yesterday's high and a sell stop one tick below its low.
The first one touched is the trade (filled at the level, or at the bar's open when the bar opens through
it); a bar that touches both is skipped and the day is over. Stop = the opposite trigger. Exit = the close
of the session's last cash bar, or a 2R target when exit_mode is '2R'. One trade a day, never overnight.

INFORMATION TIMES: the setup reads completed earlier sessions only. Inside a bar the stop is taken before
the target.

MASTER: the back-adjusted cash master (db_adj_rth): yesterday's high / low and today's prices sit on one
continuous tape, so a contract roll between the two days cannot move a trigger.

-- Costs ----------------------------------------------------------------------------------
PnL is NQ points in the trade tuple; the job charges the house round trip (cost_pts 0.533, mult 20).
"""
import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC NRBRK 1.0 · narrow-range-day breakout (NQ cash session)'
DESCRIPTION = ("After the narrowest day of the last N, buy a break of yesterday's high or sell a break of "
               "its low; stop at the other side; flat at the close (or a 2R target). One trade a day.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m", "session": "rth", "source": "db_adj_rth"}

DEFAULT_PARAMS = {
    "nr_len": {"hard_min": 2, "default": 4, "min": 3, "max": 7, "step": 1, "type": "int",
               "label": "Narrowest of the last N sessions",
               "tooltip": "Yesterday's range must be the smallest of this many sessions (4 = NR4, 7 = NR7)."},
    "exit_mode": {"default": "close", "options": ["close", "2R"], "type": "str",
                  "label": "Exit",
                  "tooltip": "close = hold to the session close; 2R = also take profit at twice the initial risk."},
    "side": {"default": "both", "options": ["both", "long"], "type": "str",
             "label": "Side",
             "tooltip": "both = take whichever trigger is touched first; long = upside breaks only."},
}

PARAM_GRID_PRESETS = {
    "Short  (round-16 cell: NR4, close)": {"nr_len": [4], "exit_mode": ["close"], "side": ["both"]},
    "Medium (neighbours)": {"nr_len": [3, 4, 5, 6, 7], "exit_mode": ["close", "2R"], "side": ["both", "long"]},
}

PNL_UNITS = "points"

_OPEN_MIN = 570      # 09:30 ET
_CLOSE_MIN = 960     # 16:00 ET
_TICK = 0.25


def _levels_row(entry_bar, side, entry, risk, stop, target):
    return {"entry_bar": int(entry_bar), "side": int(side), "entry": float(entry), "risk": float(risk),
            "stop": float(stop), "target": (float(target) if target is not None else None),
            "be_trigger": None, "be_stop": None, "be_bar": None, "trail": False, "partial": False}


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 nr_len: int = 4, exit_mode: str = "close", side: str = "both",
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
    N = int(nr_len); long_only = (str(side) == "long"); two_r = (str(exit_mode) == "2R")
    hist = []                             # (high, low) of earlier cash sessions
    trades = []; levels = []
    for a, b in zip(starts, ends):
        if _stop_event is not None and _stop_event.is_set():
            return None
        m = minute[a:b]
        rth = np.flatnonzero((m >= _OPEN_MIN) & (m < _CLOSE_MIN)) + a
        if len(rth) < 2:
            continue
        if len(hist) >= max(N, 8):
            rngs = [x[0] - x[1] for x in hist[-N:]]
            yh, yl = hist[-1]
            if rngs[-1] > 0 and rngs[-1] == min(rngs):
                up = yh + _TICK; dn = yl - _TICK
                sd = 0; eb = -1; ep = 0.0
                for k in rth:
                    hit_up = h[k] >= up; hit_dn = l[k] <= dn
                    if hit_up and hit_dn:
                        break                                 # both touched in one bar: skip the day
                    if hit_up:
                        sd, ep, eb = 1, max(float(o[k]), up), int(k); break
                    if hit_dn:
                        sd, ep, eb = -1, min(float(o[k]), dn), int(k); break
                if sd == -1 and long_only:
                    sd = 0
                if sd:
                    stop = dn if sd > 0 else up
                    risk = abs(ep - stop)
                    tgt = ep + sd * 2.0 * risk if two_r else None
                    xp = float(c[rth[-1]]); xb = int(rth[-1])
                    for j in rth[rth > eb]:
                        if sd > 0:
                            if l[j] <= stop:
                                xp = min(float(o[j]), stop); xb = int(j); break
                            if tgt is not None and h[j] >= tgt:
                                xp = tgt; xb = int(j); break
                        else:
                            if h[j] >= stop:
                                xp = max(float(o[j]), stop); xb = int(j); break
                            if tgt is not None and l[j] <= tgt:
                                xp = tgt; xb = int(j); break
                    if risk > 0:
                        trades.append((eb, xb, float(sd * (xp - ep)), sd, ep, float(xp)))
                        if return_levels:
                            levels.append(_levels_row(eb, sd, ep, risk, stop, tgt))
        hist.append((float(h[rth].max()), float(l[rth].min())))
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
