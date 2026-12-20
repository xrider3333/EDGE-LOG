"""MISC NIGHTFADE 1.0 - fade a stretched overnight move in the European late morning (NQ night session).

# AUGUR-SOURCE: claude

Provenance: the night-session price map of 2026-12-19 (prereg hunt1219-nightmap, 7,560 stop-defined cells on
NQ + ES, entries 18:30-08:00 ET). One cell cleared discovery (2016-07..2021-06) and confirm (2021-07..2025-06),
kept its sign in the sealed stretch (2025-07..2026-12) and passed the book test against ORB 546 + NOISE 422.
NOT A BLIND READ: the default point below is that cell. Small edge (+0.087 R a trade in discovery + confirm,
+0.022 R in the sealed stretch, about 53 trades a year); it loses before 2017.
Result: C:/EdgeLog/manager/prereg/hunt1219-nightmap_RESULT.md.

-- The rule -----------------------------------------------------------------------------
The night = the bars from 18:00 ET up to the 09:25 bar of the next session date (Sunday evening belongs to
Monday). At `entry_min` (minutes after midnight ET, default 360 = 06:00):
  range so far  = highest high minus lowest low of the night's bars before the entry bar;
  WIDE night    = range so far >= `wide_k` x the median range-so-far at the same clock time over the 20
                  nights before this one;
  on a WIDE night: last close ABOVE the middle of the night's range -> SELL the entry bar's open; BELOW -> BUY.
Stop = `stop_k` x the mean full-night range (18:00 -> 09:25) of the 20 nights before this one, filled at the
stop, or at the bar's open when a later bar opens through it. Exit = the open of the bar `hold_min` minutes
after the entry (the 09:25 bar at the latest). One trade a night, never held into the cash session.
A night needs its 18:00 bar, an entry bar, and at least 90 % of its bars up to the entry.

INFORMATION TIMES: every level is built from bars that closed before the entry bar opens; the two 20-night
figures read earlier nights only. The stop is checked from the entry bar on.

ROLLS: every quantity is a difference of prices inside one night or a range, so the logic is point logic
(ROLL_SIGNAL = "difference"). Run on the unadjusted NQ 5m night master (db_noadj_eth).

TRADE TUPLE: (entry bar, exit bar, points, side, entry price, exit price, stop distance in points). The stop
distance is logged so the paper ledgers can size the trade off its own stop; it does not enter the P&L.

-- Costs ----------------------------------------------------------------------------------
PnL is NQ points in the trade tuple; the job charges the round trip (night row: cost_pts 0.783, mult 20).
"""
import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC NIGHTFADE 1.0 · fade a wide overnight move at 06:00 ET, 60-minute hold (NQ night session)'
DESCRIPTION = ("On nights whose range is well above normal, sell at 06:00 ET if price sits in the upper half "
               "of the night's range, buy if in the lower half; stop a fraction of the normal night range "
               "away; out after an hour. One trade a night, flat before the cash open.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m", "session": "eth", "source": "db_noadj_eth"}
ROLL_SIGNAL = "difference"   # ranges and same-night price differences only: no level, no ratio

DEFAULT_PARAMS = {
    "entry_min": {"hard_min": 60, "default": 360, "min": 300, "max": 420, "step": 30, "type": "int",
                  "label": "Entry time (minutes after midnight ET)",
                  "tooltip": "The trade is taken at the open of the 5-minute bar that starts at this clock time. "
                             "360 = 06:00 ET."},
    "wide_k": {"default": 1.5, "min": 1.0, "max": 2.0, "step": 0.25, "type": "float",
               "label": "Wide night (x median range so far)",
               "tooltip": "Trade only when the night's range up to the entry is at least this multiple of the "
                          "median range-so-far at the same clock time over the previous 20 nights."},
    "stop_k": {"default": 0.5, "min": 0.25, "max": 0.75, "step": 0.125, "type": "float",
               "label": "Stop (x 20-night range)",
               "tooltip": "Stop distance from the entry as a multiple of the mean full-night range of the "
                          "previous 20 nights."},
    "hold_min": {"hard_min": 5, "default": 60, "min": 30, "max": 120, "step": 30, "type": "int",
                 "label": "Hold (minutes)",
                 "tooltip": "The trade leaves at the open of the bar this many minutes after the entry, or at "
                            "the 09:25 ET bar if that comes first."},
}

PARAM_GRID_PRESETS = {
    "Short  (map cell)": {"entry_min": [360], "wide_k": [1.5], "stop_k": [0.5], "hold_min": [60]},
    "Medium (neighbours)": {"entry_min": [300, 330, 360, 390, 420], "wide_k": [1.0, 1.25, 1.5, 1.75, 2.0],
                            "stop_k": [0.25, 0.375, 0.5, 0.625, 0.75], "hold_min": [30, 60, 90, 120]},
}

PNL_UNITS = "points"

_NIGHT_START = 1080   # 18:00 ET
_CASH_OPEN = 570      # 09:30 ET
_LAST_SLOT = 185      # the 09:25 bar
_LEN = 20
_FULL_BARS = 170      # a night with at least this many of its 186 bars feeds the 20-night range
_CACHE = {}           # per-process: the night layout of a price window


def _levels_row(entry_bar, side, entry, risk, stop):
    return {"entry_bar": int(entry_bar), "side": int(side), "entry": float(entry), "risk": float(risk),
            "stop": float(stop), "target": None, "be_trigger": None, "be_stop": None, "be_bar": None,
            "trail": False, "partial": False}


def _nights(index, n):
    """[(bar indices, slots)] per night, weekday session dates only. Slot 0 = 18:00, slot 185 = 09:25."""
    idx = pd.DatetimeIndex(index)
    key = (n, int(idx[0].value), int(idx[-1].value))
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    day = (idx.normalize().asi8 // 86_400_000_000_000).astype(np.int64)
    evening = minute >= _NIGHT_START
    night = evening | (minute < _CASH_OPEN)
    sess = day + evening.astype(np.int64)                 # the session date the night leads into
    slot = np.where(evening, (minute - _NIGHT_START) // 5, (minute + 360) // 5).astype(np.int64)
    pos = np.flatnonzero(night & (((sess + 3) % 7) < 5))   # 1970-01-01 was a Thursday: Monday = 0
    out = []
    if len(pos):
        cut = np.flatnonzero(np.diff(sess[pos]) != 0) + 1
        for a, b in zip(np.concatenate([[0], cut]), np.concatenate([cut, [len(pos)]])):
            nb = pos[a:b]
            out.append((nb, slot[nb]))
    if len(_CACHE) >= 16:
        _CACHE.clear()
    _CACHE[key] = out
    return out


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 entry_min: int = 360, wide_k: float = 1.5, stop_k: float = 0.5, hold_min: int = 60,
                 return_trades: bool = False, return_levels: bool = False,
                 _stop_event=None, _pause_event=None, **_ignore):
    n = len(closes)
    if n < 2000 or index is None or len(index) != n:
        return None
    o = np.asarray(opens, float); h = np.asarray(highs, float)
    l = np.asarray(lows, float); c = np.asarray(closes, float)
    em = int(entry_min); wk = float(wide_k); sk = float(stop_k)
    if em >= _CASH_OPEN:
        return None
    e_slot = (em + 360) // 5
    x_slot = min(e_slot + max(1, int(hold_min) // 5), _LAST_SLOT)
    if e_slot < 2 or e_slot >= _LAST_SLOT or sk <= 0 or wk <= 0:
        return None
    so_far = []; full = []                # range-so-far at the entry clock, full-night range: earlier nights
    trades = []; levels = []
    for nb, sl in _nights(index, n):
        if _stop_event is not None and _stop_event.is_set():
            return None
        if sl[0] != 0:
            continue                      # no 18:00 bar: the night has no anchor
        q = int(np.searchsorted(sl, e_slot))
        enough = q >= 0.9 * e_slot and q > 0
        if enough:
            pre = nb[:q]
            hi = float(h[pre].max()); lo = float(l[pre].min()); rs = hi - lo
            if (len(so_far) >= _LEN and len(full) >= _LEN and q < len(nb) and sl[q] == e_slot):
                med = float(np.median(so_far[-_LEN:])); natr = float(np.mean(full[-_LEN:]))
                d = float(c[pre[-1]]) - (hi + lo) / 2.0
                sd = -1 if d > 0 else (1 if d < 0 else 0)
                if sd != 0 and natr > 0 and med > 0 and rs >= wk * med:
                    eb = int(nb[q]); ep = float(o[eb])
                    risk = sk * natr; stop = ep - sd * risk
                    xb = int(nb[-1]); xp = float(c[xb])           # a night cut short: leave on its last bar
                    for j, s in zip(nb[q:], sl[q:]):
                        if s >= x_slot:
                            xb = int(j); xp = float(o[j]); break
                        if sd == 1 and l[j] <= stop:
                            xp = min(float(o[j]), stop) if j != eb else stop
                            xb = int(j); break
                        if sd == -1 and h[j] >= stop:
                            xp = max(float(o[j]), stop) if j != eb else stop
                            xb = int(j); break
                    # field 6 = |entry - stop| in points (a distance, so it survives roll re-pricing): log only, P&L unchanged
                    trades.append((eb, xb, float(sd * (xp - ep)), sd, ep, float(xp), float(risk)))
                    if return_levels:
                        levels.append(_levels_row(eb, sd, ep, risk, stop))
            so_far.append(rs)
        if len(nb) >= _FULL_BARS and sl[-1] >= _LAST_SLOT - 1:
            full.append(float(h[nb].max() - l[nb].min()))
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
    """Every trade leaves inside the night it entered: none is held into the cash session."""
    return [[] for _ in (trades or [])]
