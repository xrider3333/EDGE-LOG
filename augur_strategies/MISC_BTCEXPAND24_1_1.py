"""MISC BTCEXPAND24 1.0 - range-expansion breakout from the 18:00 ET open of Bitcoin's 24-hour day ($100,000 a trade).

# AUGUR-SOURCE: claude

Desktop overnight hunt 2026-12-03, round 3b (owner: "search for profitable strategies ... autovalidate anything
promising ... trend following and price action based"; board rows 236/237).
Pre-registration: C:/EdgeLog/manager/prereg/DESKTOP_HUNT_1203_R3B_PREREG.md, cell R3 (written before any run).
NOT A BLIND READ: the default cell was screened on 2016-07-01 .. 2025-06-30 before this file was written
(174 trades a year, 6 of 8 folds up, random-side control 100th percentile, ten best trades 67% of net, ROC@30k 9.3 -
a NEAR MISS on the hunt's own 15 line, a pass on the house loose screen). 2025-07-01 .. 2026-06-30 has never been
read for this rule. It is MISC BTCEXPAND 1.0's rule (run #567, PASS) moved from the 09:30 open to the 18:00 open;
daily P&L correlation with it 0.19 on the screen window.

RESEARCH PROXY: the master is Bitstamp BTC/USD spot cut to the CME week (Sunday 18:00 ET to Friday 17:00 ET, each
day 18:00-17:00). It stands in for CME Bitcoin futures. A pass here is a lead on a market the owner does not trade
today, to be re-read on real bars.

-- The rule ------------------------------------------------------------------------------
For each 24-hour day (18:00 ET to 17:00 ET the next afternoon, Sunday evening to Friday):
  * ATR = the day's 18:00 open x the mean of (day high - low) / day open over the previous 20 FULL days;
  * resting stop orders at the 18:00 open + break_k x ATR (buy) and - break_k x ATR (sell), live from the second bar
    until `last_entry_min` minutes before 17:00;
  * the first bar that touches one side fills at the level, or at that bar's open if it opens beyond; a bar that
    touches both sides cancels the day;
  * stop at the 18:00 open price; a stop touched inside the entry bar counts as hit (worst case);
  * otherwise exit at the open of the 16:55 bar. One trade a day, flat through the 17:00-18:00 break and the weekend.

INFORMATION TIMES: the levels read earlier days and today's 18:00 open only, so they are known before the second
bar. Nothing after the fill selects a trade.

-- Sizing and costs --------------------------------------------------------------------------
t[2] is DOLLARS: notional x side x (exit / entry - 1) - notional x cost_bps / 10,000 (default 4 basis points a round
trip). Costs are inside the plugin, so the job runs cost_pts 0, mult 1. A stop-entry fills on momentum and half of
these fills come outside US hours, so real slippage is likely worse than a tick: the screen's 8 basis point line kept
72% of the net. No financing is charged: the position is opened and closed inside one CME trading day.
"""

# RE-RUN FILE (owner 12-13: re-run the thin runs so the report has a full landscape): 1.0 searched break_k only (10 configs); 1.1 also searches the last-entry cutoff (30..180 minutes). 60 = the 1.0 file.
_AUGUR_PARENT = "MISC_BTCEXPAND24_1_0.py"
import numpy as np
import pandas as pd

STRATEGY_NAME = "MISC BTCEXPAND24 1.1 - range-expansion breakout of Bitcoin's 24-hour day (spot proxy)"
DESCRIPTION = ("Stop-entry at the 18:00 ET open +/- break_k x the average 24-hour range, stop at the open, exit "
               "16:55 the next afternoon. $100,000 a trade, costs inside the plugin -> job cost_pts 0, mult 1. Bitstamp spot stands in "
               "for CME Bitcoin futures.")

_AUGUR_MARKET = {"instrument": "BTC", "timeframe": "5m", "session": "eth", "source": "bitstamp_spot_24h"}

DEFAULT_PARAMS = {
    "break_k": {"default": 0.50, "min": 0.30, "max": 0.75, "step": 0.05, "type": "float",
                "label": "Breakout distance (x average 24-hour range)",
                "tooltip": "Entry levels sit this many average 24-hour ranges above and below the 18:00 open."},
    "last_entry_min": {"default": 60, "min": 30, "max": 180, "step": 30, "hard_min": 10, "type": "int",
                       "label": "Last entry (minutes before 17:00)",
                       "tooltip": "Fixed at the prereg value: no new entry inside the last 60 minutes."},
    "notional": {"default": 100000, "min": 100000, "max": 100000, "hard_min": 100000, "hard_max": 100000, "step": 1,
                 "type": "int", "label": "Dollars a trade", "tooltip": "Fixed: constant $100,000 notional."},
    "cost_bps": {"default": 4.0, "min": 4.0, "max": 4.0, "hard_min": 4.0, "hard_max": 4.0, "step": 1.0,
                 "type": "float", "label": "Cost (basis points a round trip)",
                 "tooltip": "Fixed: 4 basis points of notional a round trip."},
}

PARAM_GRID_PRESETS = {
    "Short  (the prereg default)": {"break_k": [0.50], "last_entry_min": [60]},
    "Medium (prereg ranges)": {"break_k": [0.30, 0.40, 0.50, 0.60, 0.75], "last_entry_min": [60]},
}

PNL_UNITS = "usd"

_OPEN_MIN = 0            # minutes on the SHIFTED clock: 18:00 ET = 00:00
_CLOSE_MIN = 1380        # 17:00 ET = 23:00
_SHIFT_H = 6
_STEP = 5
_ATR_LEN = 20


def _sessions(index):
    idx = pd.DatetimeIndex(index)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    idx = idx + pd.Timedelta(hours=_SHIFT_H)          # one CME day = one shifted calendar day (Mon..Fri)
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy()
    ok = np.flatnonzero((minute >= _OPEN_MIN) & (minute < _CLOSE_MIN) & (idx.dayofweek.to_numpy() < 5))
    if not len(ok):
        return minute, []
    cut = np.flatnonzero(np.diff(date[ok]) != 0) + 1
    return minute, np.split(ok, cut)


def _ride(o, h, l, side, e, x, ep, stop):
    """(exit bar, exit price) holding from bar e (entered at ep) to the open of bar x."""
    for j in range(e, x):
        if side > 0 and l[j] <= stop:
            return j, (min(stop, o[j]) if j > e else stop)
        if side < 0 and h[j] >= stop:
            return j, (max(stop, o[j]) if j > e else stop)
    return x, o[x]


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 break_k: float = 0.50, last_entry_min: int = 60,
                 notional: int = 100000, cost_bps: float = 4.0,
                 return_trades: bool = False, _stop_event=None, _pause_event=None, return_levels: bool = False,
                 **_ignore):
    n = len(closes)
    if n < 500 or index is None or len(index) != n:
        return None
    o = np.asarray(opens, float); h = np.asarray(highs, float); l = np.asarray(lows, float)
    minute, sessions = _sessions(index)
    full_bars = (_CLOSE_MIN - _OPEN_MIN) // _STEP
    cutoff = _CLOSE_MIN - int(last_entry_min)
    hist = []
    trades = []
    levels = []      # board 293 (12-11): the initial stop (the 18:00 open) per trade, risk in DOLLARS (t[2]'s unit)
    for bars in sessions:
        if _stop_event is not None and _stop_event.is_set():
            return None
        m = minute[bars]
        a = int(bars[0])
        if len(hist) >= _ATR_LEN and m[0] == _OPEN_MIN:
            x = bars[m == _CLOSE_MIN - _STEP]
            if len(x):
                x = int(x[0])
                O = float(o[a]); atr = float(np.mean(hist[-_ATR_LEN:])) * O
                up = O + float(break_k) * atr; dn = O - float(break_k) * atr
                for j in bars[1:]:
                    j = int(j)
                    if j >= x or minute[j] >= cutoff:
                        break
                    tu = h[j] >= up; td = l[j] <= dn
                    if tu and td:
                        break
                    if tu or td:
                        side = 1 if tu else -1
                        ep = float(max(up, o[j]) if tu else min(dn, o[j]))
                        xb, xp = _ride(o, h, l, side, j, x, ep, O)
                        usd = float(notional) * side * (float(xp) / ep - 1.0) - float(notional) * float(cost_bps) / 10000.0
                        trades.append((j, int(xb), float(usd), side, ep, float(xp)))
                        levels.append({"entry_bar": j, "side": side, "entry": ep, "stop": O,
                                       "risk": float(notional) * abs(ep - O) / ep, "risk_units": "usd"})
                        break
        if m[0] == _OPEN_MIN and m[-1] == _CLOSE_MIN - _STEP and len(bars) >= full_bars - 2 and o[a] > 0:
            hist.append(float((h[bars].max() - l[bars].min()) / o[a]))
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


def mark_open_trades(trades, opens, highs, lows, closes, volumes=None, day_id=None, index=None, **params):
    """Every trade enters and leaves inside one 24-hour day."""
    return [[] for _ in (trades or [])]
