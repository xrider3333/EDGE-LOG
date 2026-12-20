"""MISC NIGHTFADE 1.1 - the 06:00 ET night fade traded at ALL 100 settings at once, no setting picked (NQ).

# AUGUR-SOURCE: claude

Provenance: MISC_NIGHTFADE_1_0 (the night-map survivor) was validated twice, runs #616 (AV1) and #615 (AV2).
Both failed only the overfit check: the search picked a different setting each time. This file removes the
pick. It trades every one of the 100 settings the 1.0 file's search grid holds (wide 5 x stop 5 x hold 4) as
ONE blended position, each setting carrying the same risk. Tested as "NFGRID" on 2026-12-20 (prereg
cmlhunt1220, re-read at NOISE #422's true size in cmlhunt1220d): the book test held, with no untouched data
left, so this is a FORWARD SHADOW only (board 319). Nothing here is tuned: the 100 settings are constants.
The entry clock (06:00) is still the one the night map picked.

-- The rule (same as 1.0) ----------------------------------------------------------------
The night = the bars from 18:00 ET up to the 09:25 bar of the next session date (Sunday evening belongs to
Monday). At `entry_min` (minutes after midnight ET, default 360 = 06:00):
  range so far  = highest high minus lowest low of the night's bars before the entry bar;
  the night's width = range so far / the median range-so-far at the same clock time over the 20 nights before;
  last close ABOVE the middle of the night's range -> SELL the entry bar's open; BELOW -> BUY.
A setting = (wide, stop, hold): it trades when the width >= wide; its stop sits stop x the mean full-night
range (18:00 -> 09:25) of the 20 nights before this one away from the entry, filled at the stop, or at the
bar's open when a later bar opens through it; it leaves at the open of the bar `hold` minutes after the entry
(the 09:25 bar at the latest). A night needs its 18:00 bar, an entry bar, and at least 90 % of its bars up to
the entry.

-- No pick: how the 100 settings become one trade -------------------------------------------
wide in (1.0, 1.25, 1.5, 1.75, 2.0) x stop in (0.25, 0.375, 0.5, 0.625, 0.75) x hold in (30, 60, 90, 120).
On a night whose width clears n of the 5 wide levels, n x 20 settings trade: all the same side, all at the
same entry price. SIZE = the share of the 100 settings in the trade (0.2, 0.4, 0.6, 0.8 or 1.0 contract).
EQUAL RISK PER SETTING: inside the position a setting's contracts are in proportion to 1 / its stop distance,
so a tight-stop setting holds more contracts than a wide-stop one and each loses the same at its stop.
  points per contract = the average of the settings' points, weighted 1 / stop distance;
  exit price          = entry +/- those points (a blend of up to 20 different exits, not one print);
  exit bar            = the bar the last setting left on;
  stop distance       = the harmonic mean of the five stop distances (0.431 x the 20-night range): field 6.
With that, (the trade's net points) / (field 6) = the average over ALL 100 settings of each setting's own
result in units of its own risk, a setting that did not trade counting zero. That number is what the
2026-12-20 test read, so one percent of equity risked on field 6 gives each setting 1/100 of one percent.

INFORMATION TIMES: every level is built from bars that closed before the entry bar opens; the two 20-night
figures read earlier nights only. Each setting's stop is checked from the entry bar on.

ROLLS: every quantity is a difference of prices inside one night or a range, so the logic is point logic
(ROLL_SIGNAL = "difference"). Run on the unadjusted NQ 5m night master (db_noadj_eth).

TRADE TUPLE: (entry bar, exit bar, points, side, entry price, exit price, stop distance in points).

-- Costs and the size contract ---------------------------------------------------------------
PnL is NQ points in the trade tuple. The engine subtracts cost_pts ONCE per trade whatever its size, so a
size-s trade is handed back as s x points - (s - 1) x cost for the engine's own subtraction to land on
s x (points - cost): every setting pays its own round trip. The night cost (0.783 points) is baked in below;
`trade_sizes` + `size_cost_pts` declare the fold (the additive size contract, see NOISE_1_8_CT304.py).
Run this file on the night row only: cost_pts 0.783, mult 20.
"""
import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC NIGHTFADE 1.1 · the 06:00 ET night fade at all 100 settings at once, no setting picked (NQ night session)'
DESCRIPTION = ("On nights whose range is above normal, sell at 06:00 ET if price sits in the upper half of the "
               "night's range, buy if in the lower half. Instead of one chosen setting, all 100 settings "
               "(5 widths x 5 stops x 4 holds) trade together as one blended position, each with the same "
               "risk. One trade a night, flat before the cash open.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m", "session": "eth", "source": "db_noadj_eth"}
ROLL_SIGNAL = "difference"   # ranges and same-night price differences only: no level, no ratio

DEFAULT_PARAMS = {
    "entry_min": {"hard_min": 60, "default": 360, "min": 300, "max": 420, "step": 30, "type": "int",
                  "label": "Entry time (minutes after midnight ET)",
                  "tooltip": "The trade is taken at the open of the 5-minute bar that starts at this clock time. "
                             "360 = 06:00 ET, the clock the night map picked. The 100 settings are fixed."},
}

PARAM_GRID_PRESETS = {
    "Short  (06:00, no pick)": {"entry_min": [360]},
    "Medium (entry clocks)": {"entry_min": [300, 330, 360, 390, 420]},
}

PNL_UNITS = "points"

_WIDE = (1.0, 1.25, 1.5, 1.75, 2.0)          # the 100 settings: constants, never searched
_STOP = (0.25, 0.375, 0.5, 0.625, 0.75)
_HOLD = (30, 60, 90, 120)
_N_SET = len(_WIDE) * len(_STOP) * len(_HOLD)
_INV = tuple(1.0 / k for k in _STOP)         # a setting's contracts are in proportion to 1 / its stop
_INV_SUM = float(sum(_INV))
_STOP_H = len(_STOP) / _INV_SUM              # harmonic mean of the stop multiples (0.4310...)
_COST_PTS = 0.783                            # the night row's round trip, folded per the size contract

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


def _one_exit(nb, sl, q, eb, sd, stop, x_slot, o, h, l, c):
    """One setting's exit (bar, price): the 1.0 file's walk, unchanged."""
    xb = int(nb[-1]); xp = float(c[xb])                   # a night cut short: leave on its last bar
    for j, s in zip(nb[q:], sl[q:]):
        if s >= x_slot:
            xb = int(j); xp = float(o[j]); break
        if sd == 1 and l[j] <= stop:
            xp = min(float(o[j]), stop) if j != eb else stop
            xb = int(j); break
        if sd == -1 and h[j] >= stop:
            xp = max(float(o[j]), stop) if j != eb else stop
            xb = int(j); break
    return xb, xp


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 entry_min: int = 360,
                 return_trades: bool = False, return_levels: bool = False,
                 _stop_event=None, _pause_event=None, **_ignore):
    n = len(closes)
    if n < 2000 or index is None or len(index) != n:
        return None
    o = np.asarray(opens, float); h = np.asarray(highs, float)
    l = np.asarray(lows, float); c = np.asarray(closes, float)
    em = int(entry_min)
    if em >= _CASH_OPEN:
        return None
    e_slot = (em + 360) // 5
    if e_slot < 2 or e_slot >= _LAST_SLOT:
        return None
    x_slots = [min(e_slot + max(1, int(hm) // 5), _LAST_SLOT) for hm in _HOLD]
    so_far = []; full = []                # range-so-far at the entry clock, full-night range: earlier nights
    trades = []; levels = []; sizes = []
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
                n_wide = sum(1 for wk in _WIDE if rs >= wk * med) if (sd != 0 and natr > 0 and med > 0) else 0
                if n_wide:
                    eb = int(nb[q]); ep = float(o[eb])
                    raw = 0.0; xb_last = eb
                    for sk, inv in zip(_STOP, _INV):
                        stop = ep - sd * sk * natr
                        g = 0.0
                        for x_slot in x_slots:
                            xb, xp = _one_exit(nb, sl, q, eb, sd, stop, x_slot, o, h, l, c)
                            g += sd * (xp - ep)
                            if xb > xb_last:
                                xb_last = xb
                        raw += inv * g / len(x_slots)
                    raw /= _INV_SUM                                   # points per contract, before cost
                    s = n_wide * len(_STOP) * len(_HOLD) / float(_N_SET)   # share of the 100 settings in the trade
                    risk = _STOP_H * natr
                    pts = s * raw - (s - 1.0) * _COST_PTS             # engine then subtracts cost once -> s*(raw-cost)
                    # field 6 = the position's stop distance in points (harmonic mean of its five stops): log only
                    trades.append((eb, int(xb_last), float(pts), sd, ep, float(ep + sd * raw), float(risk)))
                    sizes.append(float(s))
                    if return_levels:
                        levels.append(_levels_row(eb, sd, ep, risk, ep - sd * risk))
            so_far.append(rs)
        if len(nb) >= _FULL_BARS and sl[-1] >= _LAST_SLOT - 1:
            full.append(float(h[nb].max() - l[nb].min()))
    out = _score(trades, return_trades)
    if out is not None and return_trades:
        # ADDITIVE SIZE CONTRACT: the share of the 100 settings each trade carries, folded into its points
        # as pts = s*raw - (s-1)*_COST_PTS; same length and order as the trades.
        out["trade_sizes"] = sizes
        out["size_cost_pts"] = _COST_PTS
        if return_levels:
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
