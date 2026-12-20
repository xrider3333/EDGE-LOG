# AUGUR-SOURCE: claude
"""MISC GAPDN 1.0 - short the day's in-play stocks that opened sharply lower, from 09:35 ET to the close, real stop.

Provenance: chat 34 STRATEGY HUNT, super dive 2026-12-19 (owner: "keep huting. do a super deep dive and create a good
stratgy ... keep going until you find something that passes the test and potentially raises the book"; earlier the same
day: "prefere price action base"). Pre-registration + results + addendum A:
C:/EdgeLog/manager/prereg/superdive1219-gapdn.md (locked v1 ee5709d6b416 before any sized read, v2 f6b7b8db8d6d).
Research code: C:/EdgeLog/manager/strategy_sweeps/superdive1219/ (sipmap.py, weak935.py, gapdn.py, gapdn2.py).

NOT A BLIND READ. The idea is the best cluster of a 6,332-cell map of intraday rules on the in-play list (0 cells cleared
the map's own bar), read on 2016-01-26 .. 2025-06-30 with both halves seen. In-sample at measured costs (addendum A,
one basket a session): names under the short-sale restriction OUT 6.5 R a year (t 1.86); IN 11.2 R a year (t 2.84);
stop 2 ATR IN 8.4 R a year (t 3.92). The year 2025-07-01 .. 2026-06-30 has never been read for this rule: the validate's
lockbox is its first and only confirmatory read.

-- The rule ------------------------------------------------------------------------------
The day's IN-PLAY LIST is SIPORB's (tools/rocfrontier/r5_siporb.py): US common stocks with a raw open above $5, a
14-session mean volume of 1,000,000+ shares, a 14-session ATR above $0.50 and no split in the last 14 sessions, ranked by
Relative Volume (the 09:30-09:35 volume over its mean on the previous 14 sessions); the 20 highest. Known at 09:35:00.
A name on the list is SHORTED when, on a full session:
  * previous RAW close >= $10; 20-session mean dollar volume >= $50,000,000; ATR% (14-session mean true range / previous
    close) >= 0.5%;
  * GAP = opening print / previous close - 1 is <= -gap_min_pct AND <= -gap_atr x ATR%;
  * GAP > -10%: a name that opens 10%+ down trades under the short-sale restriction all day, where a short cannot
    fill at the bid. This file leaves those names out (the pre-registered primary). MISC_GAPDN_1_0R.py is this file
    with them in (run_backtest's restricted_in argument; not a knob here, so a search never flips it).
Entry: short at the first print 09:35 .. 09:39 (none = no trade). Stop: a buy stop at entry x (1 + stop_atr x ATR%); a 1-minute high at
or above it fills at the stop. Exit: the session's closing print (market-on-close). No target, nothing held overnight.
One BASKET = ONE trade a session: equal dollars a name.

INFORMATION TIMES (at the 09:35 entry): the list reads volume to 09:35 and earlier sessions; the previous close, ATR% and
dollar volume end the session before; GAP reads the 09:30 opening print. The full-session flag (a 1-minute bar starting
15:55 or later exists) is the exchange calendar, known in advance. Nothing after the fill selects a name.

-- Data ---------------------------------------------------------------------------------
THE MASTER IS ONLY THE CLOCK (SPY 5m RTH, alpaca_split_rth): the trade sits on the master's 09:35 bar (entry) and the
session's last bar (exit); the trade's price fields are SPY's, for the record only. Prices come from the pinned side panel
    C:/EdgeLog/alpaca_cache/gapdn_panel/gapdn_panel_v1.npz       (build: tools/misc_gapdn_panel.py)
= every session 2016-01-26 .. 2026-06-30 x 20 slots (Alpaca SIP raw 1-minute bars of the list + siporb raw daily bars).
The same file may instead sit in the private Drive folder EdgeLog-data/gapdn_panel/ (G: on the Razer, I: on the
desktop); whichever copy is found must have the pinned sha256. No panel on the machine (CI, the box, a runner without
the drop) -> the file returns None (no trades), never a guess.

-- Sizing and costs (INSIDE the plugin - job cost_pts 0, mult 1) --------------------------
$100,000 a basket, $100,000 / n a name (n = names that session). Cost a name, as a fraction of its notional, MEASURED on
real quotes (Alpaca SIP bid / ask in the 10 seconds from 09:35:00 on 708 random signal name-days, 2016-2025: quoted
spread median 14.1 bp, mean 20.4 bp; the panel's entry print sits at the quote mid, median 0.0 bp). Spreads on these
names have widened year by year, so the entry half spread is charged by 20-session dollar volume AND period
(under $100M / $100-250M / $250M-1B / over $1B):
  2016-2018   9 /  7 / 5   / 3   bp        2019-2021  15 / 10 / 8 / 3 bp        2022 on  20 / 13 / 9.5 / 4.5 bp
  + 1.5 bp fees and closing-auction slip; + 5 bp more on a stopped name (a buy stop is a market order).
Borrow: an intraday short pays no overnight fee; AVAILABILITY is not modelled (no point-in-time borrow data - most
bad-news gap-downs in $50M+ names are easy to borrow; a paper line must confirm). PnL is DOLLARS in the trade tuple's
field 2 (PNL_UNITS = "usd"); return_levels gives each basket's risk in dollars = $100,000 x the mean stop distance.

-- Auto-Validate ranges --------------------------------------------------------------------
stop_atr 0.5 .. 3.0 step 0.5, gap_atr 1.5 .. 3.0 step 0.5, gap_min_pct 2 .. 5 step 1 are OPEN and fenced (hard_min /
hard_max = min / max): 96 settings. Price floor, dollar-volume floor, the entry clock, the restricted-names rule and
every cost are module constants, not knobs. Defaults = the pre-registered primary (stop 1 ATR, gap 2 ATR and 3%).

-- Read before trading ---------------------------------------------------------------------
The edge is small next to its cost: in-sample gross about 31 bp a name against 10-20 bp of measured cost; +5 bp more
cost removes this (restricted-names-out) version. 2020 lost in every cell. Fills are 1-minute prints, not quotes; a stop inside
a fast minute can fill worse than the level.
"""
import hashlib
import io
import os

import numpy as np
import pandas as pd

STRATEGY_NAME = "MISC GAPDN 1.0 · short in-play stocks that gap down on news, 09:35 -> close, real stop"
DESCRIPTION = ("At 09:35 ET short the day's in-play stocks (20 highest opening relative volume) that opened 3%+ and "
               "2+ ATR below the prior close, $100k a basket in equal dollars; buy stop stop_atr x ATR above each "
               "entry; exit at the closing print. The SPY 5m master is the clock only; prices come from a pinned side "
               "panel. Measured spread costs inside the plugin -> job cost_pts 0, mult 1.")

_AUGUR_MARKET = {"instrument": "SPY", "timeframe": "5m", "session": "rth",
                 "source": "alpaca_split_rth"}

PANEL_PATHS = (r"C:/EdgeLog/alpaca_cache/gapdn_panel/gapdn_panel_v1.npz",
               r"I:/My Drive/EdgeLog-data/gapdn_panel/gapdn_panel_v1.npz",
               r"G:/My Drive/EdgeLog-data/gapdn_panel/gapdn_panel_v1.npz")
PANEL_SHA256 = "5b3ad076d20487eb72eae352463cbf07435f1eeaed45b4dc2a862094b6c669ab"

ENTRY_MINUTE = 575                      # the master bar that opens 09:35 ET
LAST_MINUTE = 950                       # the session's last master bar must open 15:50 or later (a full session)
NOTIONAL = 100000.0                     # dollars a basket, split equally
PRICE_MIN = 10.0                        # previous RAW close floor ($)
ADV_MIN = 50e6                          # 20-session mean dollar volume floor ($)
ATR_MIN = 0.005                         # ATR% floor
RESTRICT = 0.10                         # an open 10%+ under the prior close = short-sale restriction all day
ADV_TIERS = (1e8, 2.5e8, 1e9)           # dollar-volume tier edges ($)
HALF_SPREAD = ((2018, (9e-4, 7e-4, 5e-4, 3e-4)),          # sessions to this year -> entry half spread by tier
               (2021, (15e-4, 10e-4, 8e-4, 3e-4)),
               (9999, (20e-4, 13e-4, 9.5e-4, 4.5e-4)))
FEES = 1.5e-4                           # fees + closing-auction slip, every name
STOP_SLIP = 5e-4                        # more on a stopped name

DEFAULT_PARAMS = {
    "stop_atr": {"hard_min": 0.5, "hard_max": 3.0, "default": 1.0, "min": 0.5, "max": 3.0, "step": 0.5, "type": "float",
                 "label": "Stop distance (x ATR%)",
                 "tooltip": "Buy stop this many 14-session ATRs above each name's 09:35 entry."},
    "gap_atr": {"hard_min": 1.5, "hard_max": 3.0, "default": 2.0, "min": 1.5, "max": 3.0, "step": 0.5, "type": "float",
                "label": "Gap size (x ATR%)",
                "tooltip": "The opening print must be at least this many ATRs under the prior close."},
    "gap_min_pct": {"hard_min": 2.0, "hard_max": 5.0, "default": 3.0, "min": 2.0, "max": 5.0, "step": 1.0,
                    "type": "float", "label": "Gap size floor (%)",
                    "tooltip": "The opening print must also be at least this many percent under the prior close."},
}

PARAM_GRID_PRESETS = {
    "Short  (the prereg primary)": {"stop_atr": [1.0], "gap_atr": [2.0], "gap_min_pct": [3.0]},
    "Medium (prereg cells)": {"stop_atr": [0.5, 1.0, 2.0], "gap_atr": [2.0], "gap_min_pct": [3.0]},
}

PNL_UNITS = "usd"

_CACHE = {}                  # per-process: the prepared panel (its per-setting daily results live inside it)


def _prepare(dates, full, pc, atrp, adv, p930, p935, mx935, close):
    """Everything that does not depend on a setting."""
    pc = np.asarray(pc, np.float64); atrp = np.asarray(atrp, np.float64); adv = np.asarray(adv, np.float64)
    p930 = np.asarray(p930, np.float64); p935 = np.asarray(p935, np.float64)
    mx = np.asarray(mx935, np.float64); cl = np.asarray(close, np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        gap = p930 / pc - 1.0
        fall = 1.0 - cl / p935                       # a short's return held to the close
        run = mx / p935 - 1.0                        # the worst move against the short after the entry
    base = (np.asarray(full, bool)[:, None] & np.isfinite(gap) & np.isfinite(fall) & np.isfinite(run)
            & np.isfinite(atrp) & np.isfinite(adv))
    with np.errstate(invalid="ignore"):
        base &= (pc >= PRICE_MIN) & (adv >= ADV_MIN) & (atrp >= ATR_MIN) & (p935 > 0)
    year = np.asarray(dates, np.int64) // 10000
    era = np.searchsorted(np.array([e[0] for e in HALF_SPREAD]), year)          # 0 / 1 / 2 = the period of each session
    table = np.array([e[1] for e in HALF_SPREAD], np.float64)                    # period x tier
    with np.errstate(invalid="ignore"):
        tier = np.searchsorted(np.array(ADV_TIERS), np.nan_to_num(adv, nan=0.0), side="right")
    half = table[np.minimum(era, len(HALF_SPREAD) - 1)[:, None], tier]
    return {"dates": np.asarray(dates, np.int64), "base": base, "gap": np.nan_to_num(gap, nan=0.0),
            "atrp": np.nan_to_num(atrp, nan=1.0), "fall": np.nan_to_num(fall, nan=0.0),
            "run": np.nan_to_num(run, nan=0.0), "half": half, "day": {}}


def _read_panel():
    """The pinned panel's arrays (sha-checked), or None when the file is not on this machine."""
    path = next((q for q in PANEL_PATHS if os.path.exists(q)), None)
    if path is None:
        return None
    with open(path, "rb") as fh:
        raw = fh.read()
    if hashlib.sha256(raw).hexdigest() != PANEL_SHA256:
        raise RuntimeError("MISC_GAPDN_1_0: side panel %s is not the pinned build" % path)
    z = np.load(io.BytesIO(raw), allow_pickle=False)          # the bytes that were hashed are the bytes loaded
    return {key: z[key] for key in ("dates", "full", "pc", "atrp", "adv", "p930", "p935", "mx935", "close")}


def _panel():
    if "panel" in _CACHE:
        return _CACHE["panel"]
    a = _read_panel()
    p = None if a is None else _prepare(**a)
    _CACHE["panel"] = p
    return p


def _daily(p, stop_atr, gap_atr, gap_min_pct, restricted_in):
    """(dates int64 yyyymmdd, net $ a basket, risk $ a basket, names) of every panel session the setting trades."""
    key = (round(float(stop_atr), 6), round(float(gap_atr), 6), round(float(gap_min_pct), 6), bool(restricted_in))
    if key in p["day"]:
        return p["day"][key]
    s, ga, gm, rin = key
    gap, atrp = p["gap"], p["atrp"]
    sig = p["base"] & (gap <= -gm / 100.0) & (gap <= -ga * atrp)
    if not rin:
        sig &= gap > -RESTRICT
    dist = s * atrp
    hit = p["run"] >= dist                            # a 1-minute high reached the buy stop
    r = np.where(hit, -dist, p["fall"]) - p["half"] - FEES - np.where(hit, STOP_SLIP, 0.0)
    n = sig.sum(1)
    rows = np.flatnonzero(n > 0)
    net = np.where(sig, r, 0.0).sum(1)[rows] / n[rows] * NOTIONAL
    risk = np.where(sig, dist, 0.0).sum(1)[rows] / n[rows] * NOTIONAL
    out = (p["dates"][rows], net.astype(np.float64), risk.astype(np.float64), n[rows].astype(np.int64))
    p["day"][key] = out
    return out


def run_backtest(opens, highs, lows, closes, volumes=None, day_id=None, index=None,
                 stop_atr: float = 1.0, gap_atr: float = 2.0, gap_min_pct: float = 3.0, restricted_in: bool = False,
                 return_trades: bool = False, _stop_event=None, _pause_event=None, return_levels: bool = False,
                 **_ignore):
    n = len(closes)
    if n < 2 or index is None:
        return None
    if not (float(stop_atr) > 0 and float(gap_atr) >= 0 and float(gap_min_pct) >= 0):
        return None                                   # off the rule's grid: no guess
    if _stop_event is not None and _stop_event.is_set():
        return None
    p = _panel()
    if p is None:
        return None
    dd, net, risk, _names = _daily(p, stop_atr, gap_atr, gap_min_pct, restricted_in)
    if len(dd) == 0:
        return None
    o = np.asarray(opens, float); c = np.asarray(closes, float)
    idx = pd.DatetimeIndex(index)
    if idx.tz is not None:
        idx = idx.tz_convert("US/Eastern").tz_localize(None)
    date = (idx.year * 10000 + idx.month * 100 + idx.day).to_numpy().astype(np.int64)
    minute = (idx.hour * 60 + idx.minute).to_numpy()
    cut = np.flatnonzero(np.diff(date) != 0) + 1
    starts = np.concatenate([[0], cut]); ends = np.concatenate([cut, [n]])
    trades, levels = [], []
    for a, b in zip(starts, ends):
        d = int(date[a])
        j = int(np.searchsorted(dd, d))
        if j >= len(dd) or int(dd[j]) != d:
            continue
        m = minute[a:b]
        e = np.flatnonzero(m == ENTRY_MINUTE)
        if len(e) == 0 or m[-1] < LAST_MINUTE or (b - 1) <= a + int(e[0]):
            continue                                  # no 09:35 bar, or the session's close is not in the bars yet
        eb = a + int(e[0]); xb = b - 1
        trades.append((int(eb), int(xb), float(net[j]), -1, float(o[eb]), float(c[xb])))
        levels.append({"entry_bar": int(eb), "side": -1, "entry": float(o[eb]),
                       "stop": float(o[eb]) * (1.0 + float(risk[j]) / NOTIONAL),
                       "risk": float(risk[j]), "risk_units": "usd"})
    out = _score(trades, return_trades)
    if out is not None and return_trades and return_levels:
        out["levels"] = levels
    return out


def _score(trades, return_trades):
    if not trades:
        return None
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
    """Every basket enters at 09:35 and leaves at that SAME session's closing print, so no trade is ever held through
    a session close: one empty mark list per trade."""
    return [[] for _ in (trades or [])]
