"""BOOK runs — score N strategies traded side by side as ONE strategy.

A BOOK is what the owner actually deploys: two (or more) strategies running in the same
account, 1 contract each. Until now the app could not measure one — Auto-Validate takes a
single strategy file — so book numbers were computed offline by tools/t5_runboard.py and
pasted into the web app by hand (the "BOOKS problem" in RUNBOARD.md item B).

What this does: run every leg over the SAME window with FIXED params, convert each leg's
trades to DOLLARS with that leg's own contract multiplier, pool every trade into one pile
bucketed by EXIT DATE, and score the pile as one strategy. Pooling is what makes PF and
drawdown true BOOK numbers: a day where one leg loses and the other wins nets out first,
exactly as the account would see it.

Honesty boundaries — these are deliberate, do not "improve" them without reading item B:
  * A book run is a REPLAY of already-frozen params. Nothing is tuned here, so there is no
    in-sample search and no walk-forward fold engine result to report. `top10_results` is
    left empty on purpose so the app never shows house numbers in a WF column.
  * The LOCKBOX split IS reported: the legs' params were frozen before that stretch, so the
    last `lockbox_months` are a genuine unseen-data read for the book as a whole.
  * The 8-equal-stretch consistency count rides under `book.slices` as its OWN thing. It is
    a house test, NOT the app's walk-forward, and must never be merged into a WF column.
  * Every headline figure counts a trade on the day it CLOSES. `book.mtm` is the second
    reading with open positions valued daily (see _mtm_increments); it never replaces the
    first, the same way `book.day_rule` never replaces the engine's day stamp.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import run_backtest
from .data import find_master, load_master_arrays

# contract $ per point, mirroring the web app's INSTRUMENTS table. A leg may override with
# its own "mult" — that wins, so an instrument this table has never heard of still works.
_MULT = {"ES": 50, "MES": 5, "NQ": 20, "MNQ": 2, "RTY": 50, "M2K": 5,
         "YM": 5, "MYM": 0.5, "CL": 1000, "MCL": 100, "GC": 100, "MGC": 10,
         "SI": 5000, "ZB": 1000, "ZN": 1000, "6E": 125000, "BTC": 5, "MBT": 0.1}


def _leg_mult(leg):
    m = leg.get("mult")
    try:
        if m and float(m) > 0:
            return float(m)
    except Exception:
        pass
    return float(_MULT.get(str(leg.get("instrument") or "").upper(), 20))


def _closed_series(sized, days_idx, sess_idx, last, mult, weight):
    """Each trade's closed dollars on its exit day: (UTC-truncated stamps, ET session-day stamps).
    `size` is the gate's (and, with book sizing, the book's) per-trade multiplier."""
    out, out_sess = [], []
    for t, size in sized:
        try:
            i = min(int(t[1]), last)
            usd = float(t[2]) * mult * weight * float(size)
            out.append((days_idx[i], usd))
            if sess_idx is not None:
                out_sess.append((sess_idx[i], usd))
        except Exception:
            continue
    if sess_idx is None:                     # a tz-naive master reads the same either way
        out_sess.extend(out)
    return out, out_sess


def _leg_trades(leg, date_from, date_to, keep_state=False):
    """Run ONE leg over the window; return [(exit_date, pnl_usd), ...] plus a small info dict.

    Trades are stamped by EXIT date — one uniform convention across every leg, so a trade
    that spans midnight lands in the day it was actually closed and booked.

    keep_state=True (book-level sizing only, augur_engine/book_sizing.py) also leaves in
    info["_state"] what is needed to re-price this leg's trades at other sizes without
    running the strategy again. run_book removes it before returning.
    """
    inst = leg.get("instrument")
    tf = leg.get("timeframe", "5m")
    sess = leg.get("session") or "rth"
    src = leg.get("source")
    # A saved run does not always record its SESSION, so a leg can arrive claiming "rth" while
    # its data source is an overnight (eth) master — the pair then matches nothing and the whole
    # book dies. Try the leg as given, then the session its own source name implies, then drop
    # the source pin entirely. Whatever finally matched is reported back in the leg info, so a
    # book never silently runs on data the leg did not ask for.
    tries = [(sess, src)]
    implied = "eth" if "eth" in str(src or "").lower() else ("rth" if "rth" in str(src or "").lower() else None)
    if implied and implied != sess:
        tries.append((implied, src))
    for _s in ("eth", "rth"):
        if (_s, None) not in tries:
            tries.append((_s, None))
    master = None
    for _s, _src in tries:
        master = find_master(inst, tf, _s, _src)
        if master is not None:
            sess, src = _s, _src
            break
    if master is None:
        raise ValueError(
            f"no data for leg {leg.get('strategy')} ({inst} {tf}) — tried "
            + ", ".join(f"session={a}/source={b or 'any'}" for a, b in tries))
    arr = load_master_arrays(master, date_from=date_from, date_to=date_to)
    res = run_backtest(leg["strategy"], arrays=arr, params=leg.get("params") or {},
                       cost_pts=float(leg.get("cost_pts", 0) or 0), return_trades=True)
    raw_trades = list(res.get("trades") or [])

    # ── OPTIONAL ML GATE (2026-08-27, owner: "also need a ML version with top ML's of ea") ──
    # A book leg may carry the same `gate` block a PAPER leg carries. The strategy still
    # picks its own trades; the gate scores each one from what was known at that instant
    # and either refuses it or resizes it.
    #
    # WHY IT CALLS api.paper_gate INSTEAD OF REIMPLEMENTING. api/paper_gate.py already
    # applies these gates for the live forward test, and its own docstring says it
    # deliberately does not reimplement augur_engine.ml_gate's leak rule. Writing a second
    # copy here would give the book and the paper board two things that merely RESEMBLE
    # each other, and the whole point of a gated book is to be comparable to the gated
    # paper legs. So: one implementation, imported lazily (engine -> api is the wrong
    # direction for a module-level import, and a book with no gate must not pay for it).
    #
    # A gate that cannot run degrades to the UNGATED leg, never to an empty one. An empty
    # leg would silently look like "this strategy had a quiet decade" instead of "the
    # overlay broke", so the failure is recorded in the leg info where the report shows it.
    gate_cfg = leg.get("gate")
    sized = [(t, 1.0) for t in raw_trades]
    gate_info = None
    if gate_cfg and raw_trades:
        try:
            from api import paper_gate as _pg
            sized, gate_info = _pg.apply_gate(arr, raw_trades, gate_cfg)
        except Exception as _e:
            sized = [(t, 1.0) for t in raw_trades]
            gate_info = {"ok": False, "error": "%s: %s" % (type(_e).__name__, _e),
                         "note": "gate failed - this leg ran UNGATED"}

    mult = _leg_mult(leg)
    weight = float(leg.get("weight", 1) or 1)
    idx = arr["index"]
    out = []
    out_sess = []          # the same trades stamped on the ET session day (see below)
    # exit-bar timestamps -> calendar day. astype("datetime64[D]") on the whole index once is
    # both faster and warning-free (np.datetime64(x, "D") on a tz-aware stamp warns per call).
    #
    # WHICH DAY IS THIS TRADE ON? THERE ARE TWO ANSWERS AND THEY DISAGREE (2026-09-09).
    # The masters carry a tz-aware US/Eastern index, and numpy performs this truncation in UTC.
    # So a 24-hour leg's trade exiting at or after 20:00 ET (19:00 in winter) is stamped on the
    # NEXT calendar day. The other reading is the ET session day -- the date the account would
    # write on the ticket. NET IS IDENTICAL under both; the DAILY CURVE is not, and drawdown is
    # measured on the daily curve, so the two rules can disagree about which month holds a
    # book's worst stretch. On the house baseline they do: May 2022 / $34,329 under this rule,
    # Feb-Mar 2020 / $34,903 under the session rule.
    #
    # Every stored book run uses THIS rule, so it stays the one that computes the result -- a
    # silent switch would move every recorded book drawdown at once. What changed is that the
    # alternative is now computed alongside and reported, so the choice is the owner's to make
    # in the open rather than an accident of how numpy truncates. Day-session legs are
    # unaffected: only a leg that trades past 20:00 ET can move.
    days_idx = np.asarray(idx, dtype="datetime64[D]")
    _sess_idx = None
    try:
        _di = pd.DatetimeIndex(idx)
        if _di.tz is not None:
            _sess_idx = np.asarray(_di.tz_localize(None).normalize().values, dtype="datetime64[D]")
    except Exception:
        _sess_idx = None
    last = len(days_idx) - 1
    # `size` is the gate's per-trade size multiplier (1.0 everywhere when ungated), so the
    # ungated path is bit-identical to before this feature existed.
    out, out_sess = _closed_series(sized, days_idx, _sess_idx, last, mult, weight)
    info = {"strategy": leg.get("strategy"), "instrument": inst, "timeframe": tf,
            "session": sess, "source": src, "mult": mult, "weight": weight,
            "trades": len(out), "net": round(sum(p for _, p in out), 2),
            "master": (arr.get("meta") or {}).get("name"),
            "cost_pts": float(leg.get("cost_pts", 0) or 0),
            # engine roll guard (2026-10-08): this leg's roll stamp, as the engine computed it
            "roll_stamp": (res.get("_meta") or {}).get("roll_stamp")}
    if gate_cfg:
        # Report what the overlay actually did, not just that one was configured -- a gate
        # that quietly fell back to ungated must be visible in the run report.
        info["gate"] = {"mode": gate_cfg.get("mode"), "model": gate_cfg.get("model"),
                        "threshold": gate_cfg.get("threshold"),
                        "raw_trades": len(raw_trades), "kept": len(out)}
        if gate_info:
            for k in ("ok", "error", "note", "n_skipped", "warnings", "size_norm"):
                if gate_info.get(k) is not None:
                    info["gate"][k] = gate_info[k]
    info["_session_day"] = out_sess
    # OPEN TRADES VALUED DAILY (2026-09-24) - see _mtm_increments. Reported beside the
    # closed-trade figures as book.mtm; nothing that scores the book reads it.
    _pm, _usd, _rs = None, False, None
    try:
        _pm, _usd, _pm_note = _plugin_marks(leg, arr, sized)
        from . import rolls as _R
        _rs = _R.steps_ahead(arr, info["roll_stamp"])
        _m, _mk, _um = _mtm_increments(days_idx, arr.get("close"), sized, mult, weight,
                                       plugin_marks=_pm, usd_units=_usd, roll_shift=_rs)
        info["mtm_marked"] = int(_mk)
        if _um:
            info["mtm_unmarked"] = int(_um)
        if _pm is not None:
            info["mtm_source"] = "strategy file"
        if _pm_note:
            info["mtm_note"] = _pm_note
    except Exception as _e:               # a reporting extra must never fail a book run
        _m = list(out)
        info["mtm_error"] = "%s: %s" % (type(_e).__name__, _e)
    info["_mtm_day"] = _m
    if keep_state:
        # a file that folds its own size into t[2] says so here: `trade_sizes` (NOISE's tilt), or `sizes` as the volatility
        # file of run #556 writes it. Unread, its record gave wrong exit prices and a 1 % risk figure for the wrong risk.
        _fs = res.get("trade_sizes", res.get("sizes"))
        _fs = ({id(t): float(z) for t, z in zip(raw_trades, _fs)}
               if _fs is not None and len(_fs) == len(raw_trades) else None)
        info["_state"] = {"days_idx": days_idx, "sess_idx": _sess_idx, "last": last, "index": idx,
                          "close": arr.get("close"), "sized": sized, "mult": mult,
                          "weight": weight, "plugin_marks": _pm, "usd_units": _usd, "roll_shift": _rs,
                          "mtm_failed": "mtm_error" in info, "file_sizes": _fs}
        _lv = res.get("levels")                  # each trade's own stop row, only when the leg's params ask return_levels
        _lv = ({id(t): r for t, r in zip(raw_trades, _lv)}
               if _lv is not None and len(_lv) == len(raw_trades) else None)
        info["_state"]["levels"] = _lv
    return out, info


def _plugin_marks(leg, arr, sized):
    """Open-trade values a SELF-SIZING strategy file computes for its own trades.

    WHY (2026-09-25). The generic mark below is side x (close - entry) x mult. That is right
    for a file whose P&L is in POINTS, but the DIP files (NQDIP_*, ETFDIP_*) size themselves -
    whole MNQ micros or shares for a fixed notional - and hand back DOLLARS, so a book runs
    them at mult 1 and the generic mark valued their open positions at $1 per point (DIP on
    NQ #423's pre-lockbox drawdown read $36,497 instead of $57,455). NQDIP also leaves the
    quarterly roll gap out of its P&L, which a close-minus-entry mark cannot know about.

    So a file whose P&L is not in points says so (module constant PNL_UNITS = "usd") and
    values its own open positions in `mark_open_trades` - the same arrays and params the
    backtest saw, one list of (bar, value) per trade, values in the units of t[2]. A file
    that declares dollars but has no hook, or whose hook fails, gets its multi-day trades
    booked at close and counted as unmarked: never priced at $1 a point.

    Returns (marks keyed by id(trade) or None, pnl_in_dollars, note or None).
    """
    try:
        from .strategies import load_strategy
        mod = load_strategy(leg.get("strategy"))
    except Exception:
        return None, False, None
    usd = str(getattr(mod, "PNL_UNITS", "points") or "points").lower() == "usd"
    hook = getattr(mod, "mark_open_trades", None)
    if hook is None:
        return None, usd, ("P&L is in dollars and the strategy file has no mark_open_trades(), "
                           "so its multi-day trades are booked at close" if usd else None)
    trades = [t for t, _ in sized]
    try:
        marks = hook(trades, arr["open"], arr["high"], arr["low"], arr["close"],
                     volumes=arr.get("volume"), day_id=arr.get("day_id"), index=arr.get("index"),
                     **dict(leg.get("params") or {}))
        if marks is None or len(marks) != len(trades):
            raise ValueError("returned %s marks for %d trades"
                             % ("no" if marks is None else len(marks), len(trades)))
    except Exception as _e:
        return None, usd, ("mark_open_trades failed (%s: %s); multi-day trades booked at close"
                           % (type(_e).__name__, _e) if usd else None)
    return {id(t): m for t, m in zip(trades, marks)}, usd, None


def _mtm_increments(days_idx, close, sized, mult, weight, plugin_marks=None, usd_units=False, roll_shift=None):
    """Each trade's dollars spread over the days it was OPEN, valued at each day's last close.

    A book books a trade on its EXIT day. That is exact for an intraday leg and blind for a leg
    that holds for weeks - the open position's swings never reach the daily curve, so neither
    does the drawdown they cause (book round 56: on the FRONTIER book #397 the lockbox drawdown is
    $49,855 valued daily against $25,357 at close, all of it ENGU-Q, which holds up to 143 days).

    Here a trade whose exit falls on a later day than its fill is valued at the last bar close
    of every day it is still open - `days_idx` is the book's own day stamp, so "a day" means
    exactly what it means for the closed-trade curve - and the exit day carries the remainder.
    Each trade's increments therefore sum EXACTLY to its closed dollars: the money never
    changes, only the day it is counted. A same-day trade books whole on its exit day, which
    is why an intraday-only book reads identically either way.

    Needs the trade's side (+1 / -1) at index 3 and entry price at index 4, the tuple the
    engine's strategies return. A multi-day trade without them is booked at close and counted
    in `unmarked` rather than guessed at.

    SELF-SIZING FILES (see _plugin_marks): `plugin_marks` maps id(trade) to the file's own
    [(bar, value)] list and is used instead of the price formula, scaled like t[2]. With
    `usd_units` set, a multi-day trade the file did not value is booked at close (unmarked):
    the price formula would read a dollar P&L as points and value the position at $1 a point.

    CONTRACT SWITCHES: `roll_shift` (rolls.steps_ahead) puts the close and the entry on one contract. The entry reads its
    bar's END on purpose: the engine hands back the entry of a bar a switch falls in on the new contract.

    Returns ([(day, $)], marked, unmarked).
    """
    n = len(days_idx)
    if not n:
        return [], 0, 0
    last = n - 1
    close = np.asarray(close, dtype=float) if close is not None else None
    # bar k is the last bar of its day when the next bar falls on a different day
    ends = np.flatnonzero(days_idx[1:] != days_idx[:-1])
    out, marked, unmarked = [], 0, 0
    for t, size in sized:
        try:
            e = min(max(int(t[0]), 0), last)
            x = min(int(t[1]), last)
            scale = float(mult) * float(weight) * float(size)
            usd = float(t[2]) * scale
        except Exception:
            continue
        if x <= e or days_idx[e] == days_idx[x]:
            out.append((days_idx[x], usd))
            continue
        pm = plugin_marks.get(id(t)) if plugin_marks is not None else None
        if pm is not None:
            try:
                pts = [(int(k), float(v)) for k, v in pm]
                ok = bool(pts) and all(e <= k < x and np.isfinite(v) for k, v in pts)
            except Exception:
                ok = False
            if ok:
                prev = 0.0
                for k, v in sorted(pts):
                    out.append((days_idx[k], v * scale - prev))
                    prev = v * scale
                out.append((days_idx[x], usd - prev))
                marked += 1
                continue
            unmarked += 1
            out.append((days_idx[x], usd))
            continue
        if usd_units:
            unmarked += 1
            out.append((days_idx[x], usd))
            continue
        try:
            side, px = float(t[3]), float(t[4])
            ok = close is not None and abs(side) == 1.0 and np.isfinite(px) and px > 0
        except Exception:
            ok = False
        if not ok:
            unmarked += 1
            out.append((days_idx[x], usd))
            continue
        prev = 0.0
        # the day-end bars inside [fill, exit): one mark per day the position was still open
        for k in ends[np.searchsorted(ends, e, side="left"):np.searchsorted(ends, x, side="left")]:
            step = float(roll_shift[e]) - float(roll_shift[k]) if roll_shift is not None else 0.0
            val = side * (float(close[k]) - px - step) * scale
            out.append((days_idx[k], val - prev))
            prev = val
        out.append((days_idx[x], usd - prev))
        marked += 1
    return out, marked, unmarked


def _daily(trades):
    """[(date, $)] -> (dates ascending, per-day $) — the account's daily P&L."""
    if not trades:
        return np.array([], dtype="datetime64[D]"), np.array([], dtype=float)
    d = np.array([t[0] for t in trades], dtype="datetime64[D]")
    p = np.array([t[1] for t in trades], dtype=float)
    days, inv = np.unique(d, return_inverse=True)
    tot = np.zeros(len(days), dtype=float)
    np.add.at(tot, inv, p)
    return days, tot


def _stats(trades):
    """Book metrics over whatever slice of pooled trades it is handed.

    PF is trade-level (gross wins / gross losses, every leg in one pile). Drawdown is
    measured on the DAILY account curve, not trade-by-trade, because the account only ever
    marks once a day and two legs' intraday swings are not additive in a meaningful way.
    Returned drawdown is POSITIVE dollars.
    """
    if not trades:
        return None
    p = np.array([t[1] for t in trades], dtype=float)
    wins = p[p > 0]
    losses = p[p < 0]
    gw = float(wins.sum())
    gl = float(-losses.sum())
    _, daily = _daily(trades)
    cum = np.cumsum(daily)
    dd = float((cum - np.maximum.accumulate(cum)).min()) if len(cum) else 0.0
    net = float(p.sum())
    return {
        "total_pnl": round(net, 2),
        "num_trades": int(len(p)),
        "wins": int(len(wins)),
        "losses": int(len(losses)),
        "win_rate": round(100.0 * len(wins) / len(p), 2) if len(p) else 0.0,
        "profit_factor": round(gw / gl, 4) if gl > 1e-9 else None,
        "max_drawdown": round(abs(dd), 2),
        "avg_pnl": round(net / len(p), 2) if len(p) else 0.0,
        "gross_win": round(gw, 2),
        "gross_loss": round(gl, 2),
    }


# what _axis_figures adds to a part of a book, and nothing else does
AXIS_FIGURES = ("sortino", "dd_pct_peak", "dd5_usd", "roc30", "years", "basis", "avg_win", "avg_loss", "ev_r", "r_per_year",
                "sharpe_daily")


def _axis_figures(closed, valued, first, last):
    """The figures of one part of a book that _stats does not hold (board 408): (closed block, valued-daily block).

    Two readings of the same trades, never mixed: basis "closed" books a trade on the day it closes (the headline),
    "valued_daily" values open trades every day (book.mtm). The per-trade figures (augur_engine/trade_stats.py) are
    the same in both and sit on the closed block only; no per-trade Sharpe or Sortino, because a book mixes legs of
    different size. The daily ones are drawdowns.four_numbers over EVERY calendar day
    from first to last, on a $100,000 account - the reading the board 408 backfill gives the older books.
    sharpe_daily = mean / standard deviation (n in the divisor) x sqrt(days a year) over the same days as sortino.
    These are calendar days, so days a year = their number / years, about 365.25, not 252. None when no day
    differs. Named so because every other "sharpe" here is per trade."""
    from .drawdowns import four_numbers
    from .trade_stats import trade_stats
    D = lambda x: np.datetime64(x, "D")
    days = [D(t[0]) for t in closed] + [D(t[0]) for t in valued]
    a, b = min(days + [D(first)]), max(days + [D(last)])
    years = float((b - a).astype(int)) / 365.25
    grid = np.arange(a, b + np.timedelta64(1, "D"))

    def daily(incs):
        v = np.zeros(len(grid))
        np.add.at(v, [int((D(t[0]) - a).astype(int)) for t in incs], [float(t[1]) for t in incs])
        f = four_numbers([float(x) for x in v], dates=[str(d) for d in grid], years=years)
        sd = float(v.std())
        return {"sharpe_daily": round(float(v.mean()) / sd * (len(v) / years) ** 0.5, 6) if sd > 1e-9 and years > 0 else None,
                "sortino": f["sortino"], "dd_pct_peak": f["dd_pct_peak"], "dd5_usd": f["dd5_usd"],
                "roc30": f["roc30"], "years": years}

    one = dict(daily(closed), basis="closed")
    t, _ = trade_stats([p[1] for p in closed], years)
    one.update(avg_win=t["avg_win_usd"], avg_loss=t["avg_loss_usd"],
               **{k: t[k] for k in ("ev_r", "r_per_year")})
    return one, dict(daily(valued), basis="valued_daily")


def _stretch_attribution(pooled, per_leg, leg_info):
    """The book's worst peak-to-trough stretch, decomposed leg by leg.

    The span is (peak day, trough day] — days strictly AFTER the peak — so the legs' dollars
    inside it sum to the drawdown EXACTLY. Including the peak day would double-count its P&L
    and the rows would no longer add up to the number they claim to explain.

    `days` on a leg row is how many days that leg actually booked a trade inside the stretch.
    A leg at zero was ABSENT: no weight of it can change the whole-run drawdown, which is
    precisely when a "drawdown within X percent" clause stops being a risk test.
    """
    days, daily = _daily(pooled)
    if not len(days):
        return None
    cum = np.cumsum(daily)
    ddown = cum - np.maximum.accumulate(cum)
    ti = int(np.argmin(ddown))
    depth = float(-ddown[ti])
    pi = int(np.argmax(cum[:ti + 1]))
    lo, hi = days[pi], days[ti]
    rows = []
    for tr, info in zip(per_leg, leg_info):
        inside = [p for d, p in tr if lo < d <= hi]
        rows.append({"leg": str(info.get("strategy") or "?"),
                     "instrument": info.get("instrument"), "timeframe": info.get("timeframe"),
                     "weight": info.get("weight"), "usd": round(float(sum(inside)), 2),
                     "days": int(len(set(d for d, _ in tr if lo < d <= hi)))})
    return {"peak": str(lo), "from": str(days[min(pi + 1, ti)]), "to": str(hi),
            "depth": round(depth, 2), "trading_days": int(ti - pi), "legs": rows}


def _downsample(cum, boundary_i, n_points):
    """Endpoint-pinned downsample of a cumulative curve, carrying an index with it.

    Endpoint-pinned means the LAST sample is the true final value, so the curve's plotted
    end always equals the run's net — the same rule validate.py uses for its own curves.
    """
    n = len(cum)
    if n <= n_points:
        return [round(float(x), 2) for x in cum], (int(boundary_i) if boundary_i is not None else None)
    step = (n - 1) / float(n_points - 1)
    out = [round(float(cum[int(round(i * step))]), 2) for i in range(n_points)]
    bi = None if boundary_i is None else int(boundary_i / step)
    return out, bi


def run_book(legs, *, date_from=None, date_to=None, lockbox_months=12,
             slices=8, equity_points=400, name=None, progress_cb=None, book_sizing=None):
    """Run a BOOK: every leg over one window with fixed params, pooled and scored as one.

    legs: [{strategy, params, instrument, timeframe, session, source, cost_pts, mult, weight}]
           plus an optional `gate` block per leg (same shape api/paper.py's PAPER_LEGS use:
           {mode, model, threshold, size_norm, recycle_factor, ...}). With no `gate` the leg
           runs exactly as it always has.

    The result is shaped like the other engine results so the runner can persist it as an
    ordinary run: `best` carries the PRE-LOCKBOX metrics (the same convention a validate run
    uses for best_pnl_usd — the stretch that is not the holdout), while `validate.equity`
    spans the WHOLE window with `lb_idx` marking where the lockbox starts.

    book_sizing: optional {"mode": "vt", ...} block (augur_engine/book_sizing.py). Every trade
    is then sized by a multiplier read from the UNSIZED book's valued-daily P&L strictly before
    its entry day, and every figure below is the SIZED book; the unsized raw twin is reported
    under book.book_sizing.raw_twin. None (the default) leaves the book exactly as before.
    """
    _n_given = len(legs or [])
    legs = [l for l in (legs or []) if l and l.get("strategy")]
    if not legs:
        raise ValueError("a book needs at least one leg")
    _bs_cfg = None
    if book_sizing is not None:
        from . import book_sizing as _bs
        _bs_cfg = _bs.check_config(book_sizing)
        if _n_given != len(legs) and any(isinstance(w, (int, np.integer)) and not isinstance(w, bool)
                                         for w in (_bs_cfg.get("legs") or [])):
            raise ValueError("book_sizing names legs by position, but %d leg(s) without a strategy were dropped, "
                             "which shifts every position - name the legs by strategy file instead"
                             % (_n_given - len(legs)))
        _bs.selected_legs(_bs_cfg, legs)          # a block naming a leg this book lacks fails now

    pooled = []
    pooled_sess = []      # the same trades on the ET session day - see _leg_trades
    pooled_mtm = []       # the same dollars with open trades valued daily - see _mtm_increments
    leg_info = []
    per_leg = []
    per_leg_mtm = []
    for i, leg in enumerate(legs):
        if progress_cb:
            progress_cb(int(5 + 70.0 * i / len(legs)), 100)
        if _bs_cfg is None:
            tr, info = _leg_trades(leg, date_from, date_to)
        else:
            tr, info = _leg_trades(leg, date_from, date_to, keep_state=True)
        pooled.extend(tr)
        per_leg.append(tr)
        pooled_sess.extend(info.pop("_session_day", None) or [])
        _m = info.pop("_mtm_day", None)
        _m = list(tr) if _m is None else _m          # no marks -> the closed-trade series itself
        pooled_mtm.extend(_m)
        per_leg_mtm.append(_m)
        leg_info.append(info)
    if not pooled:
        raise ValueError("the book produced no trades over this window")

    # ── BOOK-LEVEL SIZING (2026-10-03, frontier RISK r1) - see augur_engine/book_sizing.py.
    #    Everything below scores the SIZED book; the unsized pile is kept as the raw twin.
    _bs_report, _raw = None, None
    if _bs_cfg is not None:
        _raw = {"pooled": list(pooled), "mtm": list(pooled_mtm)}
        rebuilt, _bs_report = _bs.apply(_bs_cfg, legs, leg_info, per_leg_mtm, date_from, date_to)
        pooled, pooled_sess, pooled_mtm, per_leg, per_leg_mtm = [], [], [], [], []
        for k, info in enumerate(leg_info):
            st = info.pop("_state", None)
            if rebuilt[k] is None:                   # an unselected leg: re-priced at x1.0, i.e. unsized
                tr_k, sess_k, mt_k = _bs.resize(st, lambda t: 1.0)[:3]
            else:
                tr_k, sess_k, mt_k = rebuilt[k]
            info["net_unsized"] = info.get("net")
            info["net"] = round(sum(p for _, p in tr_k), 2)
            pooled.extend(tr_k)
            per_leg.append(tr_k)
            pooled_sess.extend(sess_k)
            pooled_mtm.extend(mt_k)
            per_leg_mtm.append(mt_k)
        pooled.sort(key=lambda t: t[0])

    pooled.sort(key=lambda t: t[0])
    if progress_cb:
        progress_cb(78, 100)

    days, daily = _daily(pooled)
    cum = np.cumsum(daily)

    # ── lockbox split: the last `lockbox_months` of the window. The legs' params were
    #    frozen before this stretch, so for the BOOK it is a genuine unseen-data read.
    lb_from = None
    if lockbox_months and len(days):
        lb_from = days[-1] - np.timedelta64(int(round(lockbox_months * 30.44)), "D")
    pre = [t for t in pooled if lb_from is None or t[0] < lb_from]
    lb = [t for t in pooled if lb_from is not None and t[0] >= lb_from]

    best = _stats(pre) or _stats(pooled)
    whole = _stats(pooled)
    lb_st = _stats(lb)

    # equity curve in DOLLARS over the whole window, with the lockbox door carried through
    # the downsample so the chart can shade the holdout correctly.
    bnd = int(np.searchsorted(days, lb_from)) if lb_from is not None else None
    equity, lb_idx = _downsample(cum, bnd, int(equity_points or 400))

    # ── house consistency test: the daily curve cut into `slices` equal stretches, count
    #    the profitable ones. NOT the walk-forward fold engine — see the module docstring.
    sl = []
    if len(daily) >= slices:
        for part in np.array_split(np.arange(len(daily)), slices):
            sl.append(round(float(daily[part].sum()), 2))
    held = sum(1 for x in sl if x > 0)

    if progress_cb:
        progress_cb(95, 100)

    lb_pass = bool(lb_st and lb_st["total_pnl"] > 0
                   and (lb_st["profit_factor"] or 0) >= 1.0)

    # ── WHOSE DRAWDOWN IS THIS? (2026-09-09) ────────────────────────────────────────────
    # Every book bar written in this shop used to read "whole-run drawdown within X percent
    # of the adopted book". That clause cannot bind on a leg that took no trades in the one
    # stretch which sets that number: the TTM leg was scaled from one contract to four while
    # the book drawdown stayed identical to the cent, because it sat the stretch out entirely.
    # So a book now reports WHO PAID for its worst stretch, on the whole run and again on the
    # lockbox, and names any leg that was absent. A bar can then be written on the lockbox
    # drawdown (which does move with weight) with the whole-run number carried as a check that
    # says out loud when it is inert. Pure addition: nothing above this line changed.
    # ── THE DAY-STAMPING CHOICE, MADE VISIBLE (2026-09-09) ──────────────────────────────
    # _leg_trades explains the two rules. The figures above are the UTC-truncated one, which is
    # what every stored book run has always used and what this result reports. The session-day
    # reading is scored here so a book says out loud when the two disagree, instead of the
    # disagreement living in a document. Nothing downstream reads this to make a decision -- it
    # exists so the owner can make one.
    day_rule = {"used": "utc_truncated",
                "note": ("Trades are stamped by truncating a US/Eastern index, which numpy does "
                         "in UTC, so a 24h leg exiting at or after 20:00 ET books on the NEXT "
                         "day. The alternative is the ET session day. Net is identical under "
                         "both; the daily curve, and so the drawdown, is not.")}
    try:
        alt = _stats(pooled_sess)
        alt_worst = _stretch_attribution(pooled_sess, per_leg, leg_info) if pooled_sess else None
        if alt:
            day_rule["session_day"] = {
                "total_pnl": alt["total_pnl"], "max_drawdown": alt["max_drawdown"],
                "worst_stretch": ({"from": alt_worst["from"], "to": alt_worst["to"],
                                   "depth": alt_worst["depth"]} if alt_worst else None)}
            _wd = whole["max_drawdown"] if whole else None
            day_rule["drawdown_differs"] = bool(
                _wd is not None and abs(alt["max_drawdown"] - _wd) > 0.005)
            day_rule["net_differs"] = bool(
                whole is not None and abs(alt["total_pnl"] - whole["total_pnl"]) > 0.005)
    except Exception as _e:                     # a reporting extra must never fail a book run
        day_rule["error"] = "%s: %s" % (type(_e).__name__, _e)

    # ── OPEN TRADES VALUED DAILY, MADE VISIBLE (2026-09-24, book round 56) ───────────────
    # Every figure above books a trade on the day it CLOSES. For a leg that holds for weeks
    # that hides the swings of the open position, and so part of the drawdown the account
    # would actually have lived through. The same dollars are scored here with each open
    # position valued at every day's close (_mtm_increments). Net over the whole run is the
    # same to the cent; the pre-lockbox and lockbox nets can differ by the open-trade money
    # that crosses the boundary. Same policy as day_rule: the headline stays the closed-trade
    # reading, this is the second reading, and nothing downstream decides on it.
    mtm = {"note": ("Figures above count each trade on the day it closes. This reading values "
                    "every open position at each day's last close, so a leg that holds for "
                    "weeks shows the swings the account would really have seen. Net is the "
                    "same over the whole run; only the day each dollar is counted moves.")}
    try:
        def _curve(incs):
            if not incs:
                return None
            _dd_days, _dd_p = _daily(incs)
            _c = np.cumsum(_dd_p)
            _dd = float((_c - np.maximum.accumulate(_c)).min()) if len(_c) else 0.0
            return {"total_pnl": round(float(_dd_p.sum()), 2), "max_drawdown": round(abs(_dd), 2)}
        pooled_mtm.sort(key=lambda t: t[0])
        m_pre = [t for t in pooled_mtm if lb_from is None or t[0] < lb_from]
        m_lb = [t for t in pooled_mtm if lb_from is not None and t[0] >= lb_from]
        mtm["whole"], mtm["pre_lockbox"], mtm["lockbox"] = _curve(pooled_mtm), _curve(m_pre), _curve(m_lb)
        mtm["worst_stretch"] = _stretch_attribution(pooled_mtm, per_leg_mtm, leg_info)
        mtm["worst_stretch_lockbox"] = _stretch_attribution(
            m_lb, [[t for t in tr if lb_from is not None and t[0] >= lb_from] for tr in per_leg_mtm],
            leg_info)
        mtm["marked_trades"] = int(sum(int(i.get("mtm_marked") or 0) for i in leg_info))
        mtm["multi_day_legs"] = [str(i.get("strategy") or "?") for i in leg_info if i.get("mtm_marked")]
        _um = int(sum(int(i.get("mtm_unmarked") or 0) for i in leg_info))
        if _um:
            mtm["unmarked_trades"] = _um

        def _off(a, b, k):
            return bool(a and b and abs(float(a[k]) - float(b[k])) > 0.005)
        _pre_closed = _stats(pre) if pre else None
        mtm["drawdown_differs"] = any(_off(a, b, "max_drawdown") for a, b in (
            (mtm["whole"], whole), (mtm["pre_lockbox"], _pre_closed), (mtm["lockbox"], lb_st)))
        mtm["net_differs"] = _off(mtm["whole"], whole, "total_pnl")
    except Exception as _e:                     # a reporting extra must never fail a book run
        mtm["error"] = "%s: %s" % (type(_e).__name__, _e)

    # ── THE REST OF THE FIGURES EXPLORE DRAWS (board 408) ─────────────────────────────────
    # Added to the blocks above, under new names; no figure already there changes.
    axis_error = None
    try:
        _a, _z = days[0], days[-1]
        _parts = [(whole, mtm.get("whole"), pooled, pooled_mtm, _a, _z)]
        if lb_from is not None and pre:
            _parts.append((best, mtm.get("pre_lockbox"), pre, m_pre, _a, lb_from - np.timedelta64(1, "D")))
        if lb_from is not None and lb:
            _parts.append((lb_st, mtm.get("lockbox"), lb, m_lb, lb_from, _z))
        for _blk, _mblk, _tr, _mt, _f, _l in _parts:
            _one, _two = _axis_figures(_tr, _mt, _f, _l)
            _blk.update({k: v for k, v in _one.items() if k not in _blk})
            if _mblk:
                _mblk.update({k: v for k, v in _two.items() if k not in _mblk})
    except Exception as _e:                     # a reporting extra must never fail a book run
        axis_error = "%s: %s" % (type(_e).__name__, _e)

    if _bs_report is not None:
        # The unsized raw twin on the same lockbox split, both readings, so a sized book always
        # carries the comparison it is judged against.
        def _raw_curve(incs):
            if not incs:
                return None
            _d, _p = _daily(incs)
            _c = np.cumsum(_p)
            return {"total_pnl": round(float(_p.sum()), 2),
                    "max_drawdown": round(abs(float((_c - np.maximum.accumulate(_c)).min())), 2)}
        _rc = sorted(_raw["pooled"], key=lambda t: t[0])
        _rm = sorted(_raw["mtm"], key=lambda t: t[0])
        _in_lb = lambda t: lb_from is not None and t[0] >= lb_from
        _bs_report["raw_twin"] = {
            "whole": _stats(_rc), "pre_lockbox": _stats([t for t in _rc if not _in_lb(t)]),
            "lockbox": _stats([t for t in _rc if _in_lb(t)]),
            "mtm": {"whole": _raw_curve(_rm), "pre_lockbox": _raw_curve([t for t in _rm if not _in_lb(t)]),
                    "lockbox": _raw_curve([t for t in _rm if _in_lb(t)])}}

    worst = _stretch_attribution(pooled, per_leg, leg_info)
    worst_lb = _stretch_attribution(lb, [[t for t in tr if lb_from is not None and t[0] >= lb_from]
                                         for tr in per_leg], leg_info)
    from . import rolls as _R
    return {
        "best": best,
        "best_params": {"book": [l["strategy"] for l in leg_info]},
        "equity": equity,
        "roll_stamp": _R.combine_stamps([l.get("roll_stamp") for l in leg_info]),
        "book": {
            "name": name or " + ".join(str(l.get("strategy") or "") for l in leg_info),
            "legs": leg_info,
            "whole": whole,
            "pre_lockbox": best,
            "lockbox": lb_st,
            "slices": sl,
            "slices_held": held,
            "slices_n": len(sl),
            "lockbox_from": (str(lb_from) if lb_from is not None else None),
            "date_from": (str(days[0]) if len(days) else None),
            "date_to": (str(days[-1]) if len(days) else None),
            "trading_days": int(len(days)),
            "worst_stretch": worst,
            "worst_stretch_lockbox": worst_lb,
            "inert_legs": ([l["leg"] for l in (worst or {}).get("legs") or [] if not l["days"]]
                           if worst else []),
            "day_rule": day_rule,
            "mtm": mtm,
            **({"axis_error": axis_error} if axis_error else {}),
            **({"book_sizing": _bs_report} if _bs_report is not None else {}),
        },
        # the report card the app already knows how to read. WF is deliberately absent.
        "validate": {
            "verdict": ("PASS" if lb_pass and held >= max(1, int(round(len(sl) * 0.75)))
                        else ("WEAK" if lb_pass else "FAIL")),
            "equity": equity,
            "lb_idx": lb_idx,
            "lockbox": ({"pnl": lb_st["total_pnl"], "pf": lb_st["profit_factor"] or 0,
                         "trades": lb_st["num_trades"], "pass": lb_pass} if lb_st else None),
            "book": True,
        },
        "n_combos": 1,
        "n_evaluated": 1,
        "date_from": (str(days[0]) if len(days) else None),
        "date_to": (str(days[-1]) if len(days) else None),
    }
