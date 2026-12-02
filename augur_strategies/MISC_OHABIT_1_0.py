# AUGUR-SOURCE: claude
"""MISC OHABIT 1.0 - opening-print habit on the point-in-time top 100: at the 09:30 opening print buy the k names
whose open-print -> X move (less the day's average) has been highest over the last L sessions and short the k lowest;
every position leaves at the X print (09:35, 09:45 or 10:00) by market order.

Provenance: BOOKOPT round 2, lane STOCK_SEAM, cell OHABIT (board work 207 / test 128)
(C:/EdgeLog/_anatomy_cache/bookopt1130/r2/STOCK_SEAM: PREREG.md cell 2, QUEUE.md section 1, RESULTS.md; the lane's
own implementation cells.py / sslib.py, walk-forward s07_wf.py, lockbox s08_lb.py, panel + numpy twin s10_panel.py).
The rule below is the lane's pre-registered cell, unchanged; the arithmetic is the lane's s10 numpy twin, unchanged.

NOT A BLIND READ. About 4,200 TUNE looks (2016-07 .. 2019-09) came before the pre-registration; the 36-setting grid was
fixed first, the lane read the stitched walk-forward once (2019-10-16 .. 2025-06-30, house 8 folds of run #511: +$122,488,
t 3.17, 5/7 years) and the lockbox year 2025-07-01 .. 2026-06-30 ONCE (last-fold setting +$43,850, champion +$38,261).
The validate's own 12-month lockbox (date_to - 365 days = 2025-06-30 .. 2026-06-30) is that year plus 2025-06-30, a
session the lane counted in fold 8: report only.

-- The rule -----------------------------------------------------------------------------
Session d (every row of the panel, half days included) and a name i:
  ELIGIBLE(i,d) = member of year(d)'s point-in-time top-100 list AND >= 300 one-minute bars on d (bars_ok) AND d is a
    FULL session (SPY's last 1m bar starts 15:59 and SPY has >= 380 bars) AND previous-session RAW close >= the floor.
    SPY is never traded.
  x(i,d) = o{X}(i,d) / o930(i,d) - 1, kept when ELIGIBLE and |x| < 20%; XA(i,d) = x(i,d) - the mean x of that day's
    kept names.
  HABIT H(i,d) = mean XA(i,.) over the L sessions BEFORE d (panel rows d-L .. d-1, half days count as rows; at least
    int(0.75 L) of them present). Today's own XA is never an input.
  Session d trades when >= 4 x k ELIGIBLE names have H and a fill (o930 and o{X} both printed). Long the k highest H,
  short the k lowest (ties: the alphabetically first symbol ranks first). Entry at the opening print o930 (market-on-
  open), exit at o{X} by market order. One basket = ONE trade a session.

INFORMATION TIMES (at the 09:30 entry print):
  * H averages XA of sessions before d only; a past day's XA uses that day's prints, known by its X clock;
  * the floor reads the previous session's RAW close; membership is the year's list fixed in advance (built from the
    prior year's dollar volume; 2016-07 .. 2016-12 use the 2017 list - a mild look-ahead in WHICH names, training only);
  * NOT information-time rules, kept from the lane for parity: bars_ok (>= 300 one-minute bars on d) and the FULL test
    (SPY's 15:59 bar and >= 380 bars on d) are known only after the close. FULL also drops the three 2020-03 circuit-
    breaker opens (2020-03-09 / 12 / 16 / 18) and 2019-08-12, and 19 of the 21 early closes in the panel; 2018-12-24 and
    2021-11-26 pass it (SPY printed >= 380 bars after 13:00), so those two half days can trade (review 12-02).

-- Data ---------------------------------------------------------------------------------
THE MASTER IS ONLY THE CLOCK (SPY 5m RTH, alpaca_split_rth): the trade sits on the master's 09:30 bar (entry) and the
bar that opens at X (exit; its open is SPY's X print, so the trade's price fields are SPY's, for the record only).
Prices come from the pinned side panel
    C:/EdgeLog/alpaca_cache/ohabit_panel/ohabit_panel_v1.npz   sha256 3087d3a6...b3ef68
    (byte copy of the lane's STOCK_SEAM/ohabit_panel_v1.npz; rebuild: tools/misc_ohabit_panel.py)
= 2,611 sessions 2016-07-01 .. 2026-11-18 x 202 names (every symbol of the 2017-2026 PIT top-100 lists, plus SPY):
o930 / o935 / o945 / o1000 = Alpaca SIP split-adjusted 1m opens (C:/EdgeLog/alpaca_cache/pick6_1m; o930 = the first
print at or after 09:30), rawp = previous-session RAW close (siporb daily raw to 2026-06-30, the EODREV as-is panel
after, else the split-adjusted close x the last known raw/adjusted ratio), member, bars_ok, full. No panel on the
machine (CI, the box, the desktop runner unless a Drive drop carries the folder) -> the file returns None (no trades),
never a guess.

-- Sizing and costs (INSIDE the plugin - job cost_pts 0, mult 1) --------------------------
$100,000 a side, $100,000 / k a name. Entry in the opening auction: fee only, 0.3 bp. Exit by market order: 1 cent a
share at the previous RAW close + 0.3 bp. Cost a name (fraction of its notional) = 0.01 / rawp + 2 x 0.3e-4.
Net a session = 100,000 x (mean fill return of the longs - mean of the shorts - mean cost of the longs - mean cost of
the shorts). Borrow 0 (megacaps). PnL is DOLLARS in the trade tuple's field 2 (PNL_UNITS = "usd").

-- Auto-Validate ranges = the lane's pre-registered grid, exactly (36 settings) ----------
floor_idx 0..2 -> floor $40 / $80 / $150; k 3..5 step 2 -> 3 / 5; habit_len 20..60 step 40 -> 20 / 60;
exit_idx 0..2 -> X 09:35 / 09:45 / 10:00. hard_min / hard_max = min / max on every knob, so auto-expand cannot leave
the grid. No str / bool knob; costs and size are module constants, not knobs. Defaults = the lane's last-fold pick
(floor 80, k 3, L 60, X 09:35); the lane's champion is floor 40, k 3, L 60, X 09:35 (floor_idx 0).

-- Parity (target = the lane's own series; floor 80 / k 3 / L 60 / X 09:35) --------------
Lockbox year 2025-07-01 .. 2026-06-30: +$43,850.32 over 248 sessions (LB_OHABIT_lastfold.csv); fold 8 2024-10-08 ..
2025-06-30: +$10,745.67 (series_OHABIT.csv fold 8); every day within $0.01, through the house engine
(augur_engine.run_backtest on the SPY master, and the validate's slice evaluator) - see
C:/EdgeLog/_anatomy_cache/bookopt1130/r2/OHABIT_PLUGIN/BUILD.md. The validate's lockbox 2025-06-30 .. 2026-06-30 adds
the 2025-06-30 session (-$961.37): +$42,888.95 over 249 for this setting.

-- Read before trading (lane RESULTS.md section 6) ----------------------------------------
The whole edge sits in the opening minute: the same picks entered by market order at 09:31 lost $9,971 on walk-forward
(OHABIT-D). o930 stands in for the official opening-auction price, unproven; a paper MOO test (20+ sessions) should
measure the real fill against o930 before money is committed. On TUNE the edge is mostly in Nasdaq-listed names.
2023-01-24 (NYSE opening-auction malfunction) books +$5,204 at the default setting; dropping the day RAISES the
stitched walk-forward by $1,632, so the artefact does not flatter the result (review 12-02, r1_jan24.txt).
"""
import hashlib
import io
import os

import numpy as np
import pandas as pd

STRATEGY_NAME = 'MISC OHABIT 1.0 · opening-print habit on the point-in-time top 100 (BOOKOPT r2 STOCK_SEAM)'
DESCRIPTION = ("At the 09:30 opening print buy the k names of the year's top-100 stocks whose opening-print-to-X move "
               "(less the day's average) has been highest over the last L sessions and short the k lowest, $100k a "
               "side; every position leaves at X (09:35, 09:45 or 10:00) by market order. The SPY 5m master is the "
               "clock only; prices come from a pinned side panel. Costs inside the plugin -> job cost_pts 0, mult 1.")

_AUGUR_MARKET = {"instrument": "SPY", "timeframe": "5m", "session": "rth",
                 "source": "alpaca_split_rth"}

PANEL_PATH = r"C:/EdgeLog/alpaca_cache/ohabit_panel/ohabit_panel_v1.npz"
PANEL_SHA256 = "3087d3a608146016f3afd76a47870e76704bfc39d30fe3745000b178e4b3ef68"

FLOORS = (40.0, 80.0, 150.0)            # floor_idx -> previous RAW close floor ($)
EXITS = ("o935", "o945", "o1000")       # exit_idx -> the panel field of the exit print
EXIT_MINUTE = (575, 585, 600)           # exit_idx -> the master bar that opens at X (minutes after midnight ET)
ENTRY_MINUTE = 570                      # the master bar that opens 09:30: the opening print
NOTIONAL = 100000.0                     # dollars a side
SPREAD = 0.01                           # dollars a share at the exit (market order); the opening auction pays none
FEE = 0.3e-4                            # 0.3 bp a crossing (entry and exit)
X_CAP = 0.2                             # |x| below this keeps a name-day in the habit input
MIN_FRAC = 0.75                         # share of the habit window that must be present

DEFAULT_PARAMS = {
    "floor_idx": {"hard_min": 0, "hard_max": 2, "default": 1, "min": 0, "max": 2, "step": 1, "type": "int",
                  "label": "Price floor (0 = $40, 1 = $80, 2 = $150)",
                  "tooltip": "Only names whose previous raw close is at least the floor. The lane's grid: $40 / $80 / $150."},
    "k": {"hard_min": 3, "hard_max": 5, "default": 3, "min": 3, "max": 5, "step": 2, "type": "int",
          "label": "Names a side (3 or 5)",
          "tooltip": "Buy the k highest habits, short the k lowest, $100k / k a name. A session needs 4 x k ranked names."},
    "habit_len": {"hard_min": 20, "hard_max": 60, "default": 60, "min": 20, "max": 60, "step": 40, "type": "int",
                  "label": "Habit window L (20 or 60 sessions)",
                  "tooltip": "Sessions averaged for each name's open-print-to-X habit, ending the session before (75% present)."},
    "exit_idx": {"hard_min": 0, "hard_max": 2, "default": 0, "min": 0, "max": 2, "step": 1, "type": "int",
                 "label": "Exit clock X (0 = 09:35, 1 = 09:45, 2 = 10:00)",
                 "tooltip": "The habit measures the open print to X, and every position leaves at the X print by market order."},
}

PARAM_GRID_PRESETS = {
    "Short  (the lane's last-fold pick)": {"floor_idx": [1], "k": [3], "habit_len": [60], "exit_idx": [0]},
    "Medium (the lane's pre-registered grid, 36)": {"floor_idx": [0, 1, 2], "k": [3, 5], "habit_len": [20, 60],
                                                    "exit_idx": [0, 1, 2]},
}

PNL_UNITS = "usd"

_CACHE = {}                  # per-process: the prepared panel (its per-setting daily nets live inside it)


def _prepare(dates, names, full, o930, o935, o945, o1000, rawp, member, bars_ok):
    """Everything that does not depend on a setting (the lane's s10 twin, the same expressions)."""
    names = [str(x) for x in names]
    base = np.asarray(member, bool) & np.asarray(bars_ok, bool) & np.asarray(full, bool)[:, None]
    if "SPY" in names:
        base[:, names.index("SPY")] = False          # SPY is the clock, never traded
    o0 = np.asarray(o930, np.float64)
    rp = np.asarray(rawp, np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        ret = tuple(np.asarray(f, np.float64) / o0 - 1.0 for f in (o935, o945, o1000))
        cost = SPREAD / rp + 2 * FEE                 # auction entry: fee only; market exit: 1 cent + fee
    return {"dates": np.asarray(dates, np.int64), "names": names, "base": base,
            "rp": np.nan_to_num(rp, nan=-1), "o0ok": np.isfinite(o0), "ret": ret, "cost": cost, "day": {}}


def _read_panel():
    """The pinned panel's arrays (sha-checked), or None when the file is not on this machine."""
    if not os.path.exists(PANEL_PATH):
        return None
    with open(PANEL_PATH, "rb") as fh:
        raw = fh.read()
    if hashlib.sha256(raw).hexdigest() != PANEL_SHA256:
        raise RuntimeError("MISC_OHABIT_1_0: side panel %s is not the pinned build" % PANEL_PATH)
    z = np.load(io.BytesIO(raw), allow_pickle=False)          # the bytes that were hashed are the bytes loaded
    return {key: z[key] for key in ("dates", "names", "full", "o930", "o935", "o945", "o1000", "rawp", "member",
                                    "bars_ok")}


def _panel():
    if "panel" in _CACHE:
        return _CACHE["panel"]
    a = _read_panel()
    p = None if a is None else _prepare(**a)
    _CACHE["panel"] = p
    return p


def _habit(p, elig, xi, L):
    """H(i,d): mean XA over panel rows d-L .. d-1 (at least int(MIN_FRAC x L) present). Reads no row >= d."""
    w = p["ret"][xi]
    with np.errstate(invalid="ignore"):
        okw = elig & np.isfinite(w) & p["o0ok"] & (np.abs(np.nan_to_num(w, nan=9)) < X_CAP)
        wv = np.where(okw, w, np.nan)
        cnt = okw.sum(1)
        mu = np.where(cnt > 0, np.nansum(wv, 1) / np.maximum(cnt, 1), np.nan)
        xa = wv - mu[:, None]
    D, N = xa.shape
    mp = int(L * MIN_FRAC)
    fin = np.isfinite(xa)
    cs = np.vstack([np.zeros((1, N)), np.cumsum(np.where(fin, xa, 0.0), 0)])
    cc = np.vstack([np.zeros((1, N)), np.cumsum(fin, 0)])
    H = np.full((D, N), np.nan)
    if D > 1:
        dr = np.arange(1, D)
        ar = np.maximum(0, dr - L)                   # the window before row d: rows ar .. d-1
        n = cc[dr] - cc[ar]
        with np.errstate(invalid="ignore", divide="ignore"):
            H[1:] = np.where(n >= mp, (cs[dr] - cs[ar]) / np.maximum(n, 1), np.nan)
    return H


def _daily(p, floor_idx, k, habit_len, exit_idx):
    """(dates int64 yyyymmdd, net $) of every panel session the setting trades."""
    key = (int(floor_idx), int(k), int(habit_len), int(exit_idx))
    if key in p["day"]:
        return p["day"][key]
    fi, k, L, xi = key
    elig = p["base"] & (p["rp"] >= FLOORS[fi])
    H = _habit(p, elig, xi, L)
    ret, cost = p["ret"][xi], p["cost"]
    ok = elig & np.isfinite(H) & np.isfinite(ret) & p["o0ok"]
    rows, nets = [], []
    for d in range(len(H)):
        idx = np.flatnonzero(ok[d])
        if len(idx) < 4 * k:
            continue                                  # fewer than 4 x k ranked names: no trade
        order = idx[np.argsort(-H[d, idx], kind="stable")]   # highest H first; ties -> the earlier (alphabetical) name
        lg, sg = order[:k], order[-k:]
        rows.append(d)
        nets.append((ret[d, lg].mean() - ret[d, sg].mean() - cost[d, lg].mean() - cost[d, sg].mean()) * NOTIONAL)
    out = (p["dates"][np.asarray(rows, np.int64)], np.asarray(nets, np.float64))
    p["day"][key] = out
    return out


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 floor_idx: int = 1, k: int = 3, habit_len: int = 60, exit_idx: int = 0,
                 return_trades: bool = False, _stop_event=None, _pause_event=None, **_ignore):
    n = len(closes)
    if n < 2 or index is None:
        return None
    fi, xi, k, L = int(floor_idx), int(exit_idx), int(k), int(habit_len)
    if not (0 <= fi < len(FLOORS)) or not (0 <= xi < len(EXITS)) or k < 1 or L < 1:
        return None                                   # off the rule's grid: no guess
    if _stop_event is not None and _stop_event.is_set():
        return None
    p = _panel()
    if p is None:
        return None
    dd, net = _daily(p, fi, k, L, xi)
    if len(dd) == 0:
        return None
    o = np.asarray(opens, float)
    idx = pd.DatetimeIndex(index)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy().astype(np.int64)
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    ent = np.flatnonzero(minute == ENTRY_MINUTE)
    ext = np.flatnonzero(minute == EXIT_MINUTE[xi])
    ed, ef = np.unique(date[ent], return_index=True)          # each session's first 09:30 bar
    xd, xf = np.unique(date[ext], return_index=True)          # each session's first X bar
    sess, ie, ix = np.intersect1d(ed, xd, assume_unique=True, return_indices=True)
    eb, xb = ent[ef[ie]], ext[xf[ix]]
    j = np.minimum(np.searchsorted(dd, sess), len(dd) - 1)
    hit = (dd[j] == sess) & (xb > eb)                         # a session the setting trades, with both prints
    trades = [(int(a), int(b), float(net[c]), 1, float(o[a]), float(o[b]))
              for a, b, c in zip(eb[hit], xb[hit], j[hit])]
    return _score(trades, return_trades)


def _score(trades, return_trades):
    if not trades:
        return None
    trades.sort(key=lambda t: (t[1], t[0]))
    pnl = np.array([t[2] for t in trades], float)
    w = pnl[pnl > 0]
    ls = pnl[pnl < 0]
    gw = float(w.sum())
    gl = float(-ls.sum())
    cum = np.cumsum(pnl)
    out = {"total_pnl": float(pnl.sum()), "num_trades": int(len(pnl)),
           "win_rate": float(100.0 * len(w) / len(pnl)),
           "profit_factor": (gw / gl) if gl > 1e-9 else (float("inf") if gw > 0 else 0.0),
           "max_drawdown": float((cum - np.maximum.accumulate(cum)).min()),
           "avg_pnl": float(pnl.mean()), "wins": int(len(w)), "losses": int(len(ls))}
    if return_trades:
        out["trades"] = trades
    return out


def mark_open_trades(trades, opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                     **params):
    """Every basket enters at the 09:30 opening print and leaves at that SAME session's X print (by 10:00), so no
    trade is ever held through a session close: one empty mark list per trade."""
    return [[] for _ in (trades or [])]
