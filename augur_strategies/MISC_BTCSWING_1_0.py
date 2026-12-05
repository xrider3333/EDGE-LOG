"""MISC BTCSWING 1.0 - stop-and-reverse on the daily range-expansion breakout of Bitcoin's 24-hour day ($100,000 a leg).

# AUGUR-SOURCE: claude

Desktop overnight hunt 2026-12-03, round 4 (owner: "search for profitable strategies ... autovalidate anything
promising ... trend following and price action based"; board rows 236/237).
Pre-registration: C:/EdgeLog/manager/prereg/DESKTOP_HUNT_1203_R4_PREREG.md, cell V5 (written before any run).
NOT A BLIND READ: the default cell was screened on 2016-07-01 .. 2025-06-30 before this file was written (83 legs a
year, 8 of 8 folds up, random-side control 100th percentile, ten best legs 50% of net, ROC@30k 25.1 with open legs
valued daily). 2025-07-01 .. 2026-06-30 has never been read for this rule.

KNOWN WEAKNESSES, said first:
  * ALL of the screen's money is in the long legs (+$655k; the short legs lost $31k). On that window Bitcoin rose
    about 150-fold, so this is a long trend-timing system that also carries a short side. Its nearest relative, the
    daily Donchian long/flat cell B5, passed the same screen and LOST in its lockbox year (-$9.5k, spot -44%).
  * 2021-07 .. 2025-06 alone is ROC@30k 13.5; the first half of 2025 lost $47k. The lead is decaying.
  * Positions are held overnight and over the weekend with no stop.

RESEARCH PROXY: the master is Bitstamp BTC/USD spot cut to the CME week (Sunday 18:00 ET to Friday 17:00 ET, each day
18:00-17:00). It stands in for CME Bitcoin futures: no basis, no contract rolls, and the weekend gap is the spot gap.

-- The rule ------------------------------------------------------------------------------
For each 24-hour day (18:00 ET to 17:00 ET the next afternoon, Sunday evening to Friday):
  * ATR = the day's 18:00 open x the mean of (day high - low) / day open over the previous `atr_len` FULL days;
  * levels at the 18:00 open + break_k x ATR (buy) and - break_k x ATR (sell), live from the second bar until
    `last_entry_min` minutes before 17:00;
  * the first bar that touches a level acts, at the level or at that bar's open if it opens beyond: a buy touch makes
    the position LONG, a sell touch makes it SHORT (closing the opposite position at the same price); a touch on the
    side already held does nothing; a bar that touches both levels is ignored; one action a day at most;
  * no other exit: the position is held, overnight and over the weekend, until the opposite level of a later day fills.
A leg still open on the last bar is closed at that bar's close.

INFORMATION TIMES: the levels read earlier days and today's 18:00 open only. Nothing after a fill selects it.

-- Sizing and costs --------------------------------------------------------------------------
t[2] is DOLLARS for one leg: notional x side x (exit / entry - 1) - notional x cost_bps / 10,000 (4 basis points a
round trip) - for LONG legs, notional x carry_pct% a year x calendar days held (futures basis / financing; shorts earn
nothing). Costs are inside the plugin, so the job runs cost_pts 0, mult 1. The screen kept 95% of its net at 8 basis
points and with every fill delayed one bar. mark_open_trades() values an open leg at each calendar day's last bar.
"""
import numpy as np
import pandas as pd

STRATEGY_NAME = "MISC BTCSWING 1.0 - stop-and-reverse on Bitcoin's daily range-expansion breakout (spot proxy)"
DESCRIPTION = ("Long after a break of the 18:00 ET open + break_k x the average 24-hour range, short after a break "
               "below; held until the opposite break. $100,000 a leg, costs and long financing inside the plugin -> "
               "job cost_pts 0, mult 1. Bitstamp spot stands in for CME Bitcoin futures.")

_AUGUR_MARKET = {"instrument": "BTC", "timeframe": "5m", "session": "eth", "source": "bitstamp_spot_24h"}

DEFAULT_PARAMS = {
    "break_k": {"default": 0.50, "min": 0.30, "max": 0.75, "step": 0.05, "type": "float",
                "label": "Breakout distance (x average 24-hour range)",
                "tooltip": "Levels sit this many average 24-hour ranges above and below the 18:00 open."},
    "atr_len": {"default": 20, "min": 10, "max": 30, "step": 10, "hard_min": 5, "type": "int",
                "label": "Days in the average range", "tooltip": "Full 24-hour days averaged for the range."},
    "last_entry_min": {"default": 60, "min": 60, "max": 60, "step": 30, "hard_min": 10, "type": "int",
                       "label": "Last action (minutes before 17:00)",
                       "tooltip": "Fixed at the prereg value: no action inside the last 60 minutes."},
    "notional": {"default": 100000, "min": 100000, "max": 100000, "hard_min": 100000, "hard_max": 100000, "step": 1,
                 "type": "int", "label": "Dollars a leg", "tooltip": "Fixed: constant $100,000 notional."},
    "cost_bps": {"default": 4.0, "min": 4.0, "max": 4.0, "hard_min": 4.0, "hard_max": 4.0, "step": 1.0,
                 "type": "float", "label": "Cost (basis points a round trip)",
                 "tooltip": "Fixed: 4 basis points of notional a round trip."},
    "carry_pct": {"default": 8.0, "min": 8.0, "max": 8.0, "hard_min": 8.0, "hard_max": 8.0, "step": 1.0,
                  "type": "float", "label": "Long financing (% a year)",
                  "tooltip": "Fixed: long legs pay 8% a year for the calendar days held."},
}

PARAM_GRID_PRESETS = {
    "Short  (the prereg default)": {"break_k": [0.50], "atr_len": [20], "last_entry_min": [60]},
    "Medium (ranges)": {"break_k": [0.30, 0.40, 0.50, 0.60, 0.75], "atr_len": [10, 20, 30], "last_entry_min": [60]},
}

PNL_UNITS = "usd"

_OPEN_MIN = 0            # minutes on the SHIFTED clock: 18:00 ET = 00:00
_CLOSE_MIN = 1380        # 17:00 ET = 23:00
_SHIFT_H = 6
_STEP = 5


def _naive_et(index):
    idx = pd.DatetimeIndex(index)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    return idx


def _sessions(index):
    idx = _naive_et(index) + pd.Timedelta(hours=_SHIFT_H)     # one CME day = one shifted calendar day (Mon..Fri)
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy()
    ok = np.flatnonzero((minute >= _OPEN_MIN) & (minute < _CLOSE_MIN) & (idx.dayofweek.to_numpy() < 5))
    if not len(ok):
        return minute, []
    cut = np.flatnonzero(np.diff(date[ok]) != 0) + 1
    return minute, np.split(ok, cut)


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 break_k: float = 0.50, atr_len: int = 20, last_entry_min: int = 60,
                 notional: int = 100000, cost_bps: float = 4.0, carry_pct: float = 8.0,
                 return_trades: bool = False, _stop_event=None, _pause_event=None, **_ignore):
    n = len(closes)
    if n < 500 or index is None or len(index) != n:
        return None
    o = np.asarray(opens, float); h = np.asarray(highs, float); l = np.asarray(lows, float)
    c = np.asarray(closes, float)
    minute, sessions = _sessions(index)
    stamp = _naive_et(index).asi8                              # ns; calendar days held = difference / 86400e9
    full_bars = (_CLOSE_MIN - _OPEN_MIN) // _STEP
    cutoff = _CLOSE_MIN - int(last_entry_min)
    alen = int(atr_len)
    N = float(notional); cost = N * float(cost_bps) / 10000.0; carry = float(carry_pct) / 100.0
    hist = []
    trades = []
    pos = 0; ep = 0.0; eb = -1

    def close_leg(xb, xp):
        days = (stamp[xb] - stamp[eb]) / 86400e9
        usd = N * pos * (xp / ep - 1.0) - cost - (N * carry * days / 365.0 if pos > 0 else 0.0)
        trades.append((int(eb), int(xb), float(usd), int(pos), float(ep), float(xp)))

    for bars in sessions:
        if _stop_event is not None and _stop_event.is_set():
            return None
        m = minute[bars]
        a = int(bars[0])
        if len(hist) >= alen and m[0] == _OPEN_MIN:
            x = bars[m == _CLOSE_MIN - _STEP]
            if len(x):
                x = int(x[0])
                O = float(o[a]); atr = float(np.mean(hist[-alen:])) * O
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
                        if side != pos:
                            px = float(max(up, o[j]) if tu else min(dn, o[j]))
                            if pos != 0:
                                close_leg(j, px)
                            pos, ep, eb = side, px, j
                        break
        if m[0] == _OPEN_MIN and m[-1] == _CLOSE_MIN - _STEP and len(bars) >= full_bars - 2 and o[a] > 0:
            hist.append(float((h[bars].max() - l[bars].min()) / o[a]))
    if pos != 0 and n - 1 > eb:
        close_leg(n - 1, float(c[n - 1]))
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
    """One [(bar, usd), ...] list per leg: the open leg's dollars (before cost and financing, which land on the exit
    day) at the last bar of every ET calendar day it is still open after. Units of t[2]."""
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
