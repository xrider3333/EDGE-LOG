"""MISC ACREG 1.0 - follow or fade the NQ morning move by the tape's intraday autocorrelation regime.

# AUGUR-SOURCE: claude

Desktop overnight hunt 2026-11-24 (owner via MANAGER: "test new strategies and autovalidate anything promising").
Pre-registration: C:/EdgeLog/manager/prereg/DESKTOP_HUNT_1124_PREREG.md (idea 1), written before any run.

-- The rule ------------------------------------------------------------------------------
For each regular session:
  * rho = lag-1 autocorrelation of 30-minute RTH returns (09:30, 10:00, ... 16:00 marks, consecutive pairs
    inside one session) pooled over the previous `ac_len` FULL sessions - strictly earlier days;
  * ATR = mean full-session (09:30-16:00) high-low range of the previous 20 full sessions;
  * at `sig_min` (minutes after midnight ET, default 660 = 11:00) M = open of the sig_min bar minus the open
    of the 09:30 bar;
  * if |M| >= move_k x ATR: rho > rho_band -> trade WITH sign(M); rho < -rho_band -> trade AGAINST it; else none.
Entry = open of the sig_min bar. Exit = open of the 15:55 bar. No stop, no target, one trade a day.

INFORMATION TIMES: rho and ATR use only earlier sessions; M uses only the 09:30 open and the sig bar's open,
which is the entry price itself. Every input is known at entry. Differences inside one session, so a roll
seam never enters a signal.

-- Costs ----------------------------------------------------------------------------------
PnL is NQ points in the trade tuple; the job charges the house round trip (cost_pts 0.533, mult 20).
"""
import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC ACREG 1.0 - autocorrelation-regime follow/fade of the NQ morning move'
DESCRIPTION = ("At 11:00 ET, follow the morning move into the close when NQ's recent 30-minute returns have been "
               "positively autocorrelated, fade it when they have been negatively autocorrelated.")

_AUGUR_MARKET = {"instrument": "NQ", "timeframe": "5m", "session": "rth", "source": "db_noadj_rth"}

DEFAULT_PARAMS = {
    "sig_min": {"hard_min": 600, "default": 660, "min": 630, "max": 690, "step": 30, "type": "int",
                "label": "Decision time (minutes after midnight ET)",
                "tooltip": "630 = 10:30, 660 = 11:00, 690 = 11:30."},
    "ac_len": {"hard_min": 20, "default": 60, "min": 40, "max": 90, "step": 25, "type": "int",
               "label": "Autocorrelation window (sessions)",
               "tooltip": "Earlier full sessions whose 30-minute returns set the regime."},
    "rho_band": {"default": 0.05, "min": 0.0, "max": 0.10, "step": 0.05, "type": "float",
                 "label": "Dead band on rho",
                 "tooltip": "No trade while |rho| is inside this band."},
    "move_k": {"default": 0.15, "min": 0.0, "max": 0.30, "step": 0.15, "type": "float",
               "label": "Minimum morning move (x ATR)",
               "tooltip": "Trade only if the move from the 09:30 open is at least this many average daily ranges."},
}

PARAM_GRID_PRESETS = {
    "Short  (the prereg default)": {"sig_min": [660], "ac_len": [60], "rho_band": [0.05], "move_k": [0.15]},
    "Medium (prereg ranges)": {"sig_min": [630, 660, 690], "ac_len": [40, 60, 90], "rho_band": [0.0, 0.05, 0.10],
                               "move_k": [0.0, 0.15, 0.30]},
}

PNL_UNITS = "points"

_OPEN_MIN = 570
_CLOSE_MIN = 960
_EXIT_MIN = 955
_ATR_LEN = 20


def _bar_minutes(idx):
    if len(idx) < 2:
        return 5
    d = np.diff(idx.asi8[: min(len(idx), 2000)]) // 60_000_000_000
    d = d[(d > 0) & (d < 120)]
    return int(np.median(d)) if len(d) else 5


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 sig_min: int = 660, ac_len: int = 60, rho_band: float = 0.05, move_k: float = 0.15,
                 return_trades: bool = False, _stop_event=None, _pause_event=None, **_ignore):
    n = len(closes)
    if n < 500 or index is None or len(index) != n:
        return None
    o = np.asarray(opens, float); h = np.asarray(highs, float)
    l = np.asarray(lows, float); c = np.asarray(closes, float)
    idx = pd.DatetimeIndex(index)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    step = _bar_minutes(idx)
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy()
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    cut = np.flatnonzero(np.diff(date) != 0) + 1
    starts = np.concatenate([[0], cut]); ends = np.concatenate([cut, [n]])
    full_bars = (_CLOSE_MIN - _OPEN_MIN) // step
    marks = list(range(_OPEN_MIN, _CLOSE_MIN, 30))                 # 09:30 .. 15:30 bar opens
    sig_min = int(sig_min)
    ranges, pairs = [], []                                          # per earlier full session
    trades = []
    for a, b in zip(starts, ends):
        if _stop_event is not None and _stop_event.is_set():
            return None
        m = minute[a:b]
        rth = np.flatnonzero((m >= _OPEN_MIN) & (m < _CLOSE_MIN)) + a
        if len(rth) == 0:
            continue
        mr = minute[rth]
        full = (mr[0] == _OPEN_MIN and mr[-1] == _CLOSE_MIN - step and len(rth) >= full_bars - 2)
        # ---- today's trade, from earlier sessions + bars up to the sig bar's open
        if len(ranges) >= _ATR_LEN and len(pairs) >= int(ac_len) and mr[0] == _OPEN_MIN:
            e = rth[mr == sig_min]; x = rth[mr == _EXIT_MIN]
            if len(e) and len(x):
                pr = np.concatenate(pairs[-int(ac_len):], axis=0)
                if len(pr) >= 30 and pr[:, 0].std() > 0 and pr[:, 1].std() > 0:
                    rho = float(np.corrcoef(pr[:, 0], pr[:, 1])[0, 1])
                    atr = float(np.mean(ranges[-_ATR_LEN:]))
                    eb = int(e[0]); xb = int(x[0])
                    mv = float(o[eb] - o[rth[0]])
                    if atr > 0 and abs(mv) >= float(move_k) * atr and mv != 0:
                        side = 0
                        if rho > float(rho_band):
                            side = 1 if mv > 0 else -1
                        elif rho < -float(rho_band):
                            side = -1 if mv > 0 else 1
                        if side:
                            ep = float(o[eb]); xp = float(o[xb])
                            trades.append((eb, xb, float(side * (xp - ep)), side, ep, xp))
        # ---- after the session: history for later days
        if full:
            ranges.append(float(h[rth].max() - l[rth].min()))
            px = []
            for mk in marks:
                j = rth[mr == mk]
                if not len(j):
                    px = None
                    break
                px.append(float(o[j[0]]))
            if px is not None:
                px.append(float(c[rth[-1]]))
                px = np.asarray(px)
                if np.all(px > 0):
                    r = np.diff(np.log(px))
                    pairs.append(np.column_stack([r[:-1], r[1:]]))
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
    """Every trade enters and leaves inside one RTH session."""
    return [[] for _ in (trades or [])]
