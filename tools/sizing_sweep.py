r"""tools/sizing_sweep.py -- "how much size can this strategy carry" (owner 12-11): the RISK-PER-TRADE LEVERAGE CURVE.

WHAT. One run's replayed trade series (C:/EdgeLog/run_series/<id>_wf.json / <id>_lb.json, built by
tools/run_trades_series.py / tools/run_is_series.py) is re-sized at every risk per trade from 0.1 % to 20 %
(0.1 steps to 4 %, then 0.5 % steps; board 293 fine grid). Each level compounds from a fresh $100k. Per level:
CAGR %/yr, max DD % peak-to-trough (with dates), the gain needed to climb back out of that DD, end equity, trades
taken / skipped, the most contracts used, and RUIN (equity ever under 50 % of the start, or under zero).
The curve is a hump: growth rises with risk up to the growth-optimal (Kelly-like) point, then falls.

THE SIZING RULE IS augur_engine.risk_sizing.size_chain's, bit for bit (the r1 / r2 / r3 columns agree):
  equity at entry = start + every trade that EXITED at or before that entry (realized only);
  contracts = floor(equity x pct / (r x mult)) in 0.1 micro steps (0 -> skipped); a same-bar trade is banked as
  soon as it is sized. Only the house 10-contract cap is OFF by default (--cap 10 puts it back): a cap flattens
  the right side of the curve into a cap artefact. Each row says how many trades went over 10 contracts.

THE HONEST VERSION (Monte Carlo). The trade OUTCOMES (net points + their own stop) are reshuffled across the
run's own trade slots (entry / exit times kept, so overlap and the calendar stay real) 1000 times (seeded).
Per level: median CAGR, 5th-pct CAGR, median and 95th-pct max DD, ruin probability.
  growth-optimal = the risk % with the highest CAGR on the WF trades in their real order.
  RECOMMENDED (per house DD limit 20 % and 30 %) = the largest risk % whose MC 95th-pct DD <= the limit, and never
  above HALF the growth-optimal risk. Fitted on WF only, then re-read on the lockbox (out of sample).
  SAFE SIZE (board 293, per stretch): the INTERPOLATED risk % where (a) the real-order max DD (safe_real_20 / _30) and
  (b) the bad-luck MC 95th-pct DD (safe_bad_20 / _30) cross 20 % and 30 %, capped at half the growth-optimal risk.
  The WF safe sizes are re-read on the lockbox at exactly those risks (lb_at: CAGR %/yr + DD %).

REFUSES (no curve) unless EVERY trade carries its real stop (owner question 13 D, 12-24; until then 95 % was enough and
the rest took the median losing trade, which overstates 1 % risk ~2x, ROLL-STEP AUDIT 12-04). The doc names the trade
lists it was made from (of: {wf: id, lb: id}, augur_engine.risk_sizing.trades_id), so the run page can say when a list
has changed since.
Owner rule (12-11): a strategy with no stop IN ITS CODE is never considered - its refusal reads "no stop - not
eligible", and only for a file listed in tools/data/stopless_strategies.json (read in the code). A run whose FILE has a
stop it does not report yet (trades without r) reads "Stop not recorded yet - sizing pending".

STORE (board 293): --store (and the post-step tools/run_trades_series.py / run_is_series.py call after they publish a
series) puts a SMALL doc in the PC store at runs/<id>/series/sizing (Firestore follows via the publisher): per stretch
the DD curve (real + MC p95) for 0.1-3 %, the growth curve (MC median) for 0.1-16 %, the safe sizes and the
growth-optimal. The run report's "Size it can carry" card draws it.

    python tools/sizing_sweep.py 575                 WF + LB + chained, JSON + markdown to C:/EdgeLog/run_series
    python tools/sizing_sweep.py 575 --stretch wf --sims 200 --cap 10
    python tools/sizing_sweep.py 575 555 557 --store  ...and put runs/<id>/series/sizing in the PC store
Output: C:/EdgeLog/run_series/<id>_sizing.json (+ <id>_sizing.md). Read-only on the series files.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from augur_engine.risk_sizing import same_trades, trades_id  # noqa: E402

SERIES_DIR = "C:/EdgeLog/run_series"
TOOL = "tools/sizing_sweep.py v2"
START = 100_000.0
MICRO = 0.1
HOUSE_CAP = 10.0
RUIN_FRAC = 0.5
DD_LIMITS = (20.0, 30.0)
SIMS = 1000
SEED = 1211
MIN_STOP_COVER = 0.95                                      # only for the wording: settings without a stop, or not saved
GRID = tuple([round(0.1 * k, 2) for k in range(1, 41)] + [round(4.0 + 0.5 * k, 2) for k in range(1, 33)])
NOT_ELIGIBLE = "no stop - not eligible"                    # the strategy's CODE has no stop (stopless list)
NOT_RECORDED = "Stop not recorded yet - sizing pending"    # the code has a stop the run's trades do not report yet
NO_STOP_TAG = "no real stop in the trades"                 # a stop_check refusal (either label, by the list)
SET_NONE_TAG = "the run's own settings set no stop"         # partial: the file's levels say no stop -> NOT_ELIGIBLE
STOPLESS_JSON = os.path.join(ROOT, "tools", "data", "stopless_strategies.json")
DOC_DD_MAX = 3.0          # store doc: DD curve 0.1 .. 3 %
DOC_G_MAX = 16.0          # store doc: growth curve 0.1 .. 16 %
TABLE_PCTS = (0.5, 1.0, 2.0, 10.0)


class Refused(Exception):
    pass


# ------------------------------------------------------------------------------------------------ input
def load_series(rid, stretch, folder=SERIES_DIR):
    p = os.path.join(folder, "%s_%s.json" % (rid, stretch))
    if not os.path.exists(p):
        raise Refused("no %s series at %s (build it with run_trades_series.py / run_is_series.py --stretch lb)"
                      % (stretch, p))
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def stop_check(payload):
    """None when the trades carry real stops, else the refusal reason."""
    tr = payload["trades"]
    n = len(tr["p"])
    have = sum(1 for v in tr["r"] if v is not None and float(v) > 0)
    rs = payload.get("risk_source") or (payload.get("sizing") or {}).get("risk_source")
    if n == 0:
        return "no trades"
    if rs == "median" or not payload.get("risk_n") or have == 0:
        return "no real stop saved (risk_source %s, stops on %d of %d trades)" % (rs, have, n)
    if have < MIN_STOP_COVER * n:                 # many without: is that the run's own settings, or stops nobody saved?
        none = set_none(payload)
        if none and have + none >= MIN_STOP_COVER * n:
            return ("stops on only %d of %d trades: %s on %d of them%s - those trades have no stop to size "
                    "off, so the run is not eligible" % (have, n, SET_NONE_TAG, none, folds_line(payload)))
    if have < n:                                  # one missing stop is enough (owner question 13 D, 12-24): no stand-in
        return "stops on only %d of %d trades: %d missing" % (have, n, n - have)
    return None


def set_none(payload):
    """Trades whose stop the strategy's OWN levels report as none (e.g. NOISE #362 / #344: folds whose crowned params
    have stop_mode 'off'), as opposed to trades whose stop was never read. risk_source 'stop' = every trade's levels
    row was read (None = the file set no stop); 'stop_from_current_file' = only the matched trades were. -> int."""
    tr = payload["trades"]
    n = len(tr["p"])
    have = sum(1 for v in tr["r"] if v is not None and float(v) > 0)
    rs = payload.get("risk_source") or (payload.get("sizing") or {}).get("risk_source")
    if rs == "stop":
        return n - have
    if rs == "stop_from_current_file":
        m = (payload.get("risk_match") or {}).get("matched")
        return max(0, int(m) - have) if m is not None else 0
    return 0


def folds_line(payload):
    """' (folds 1, 7, 8 have none)' - the walk-forward folds with no stop on any trade, else ''."""
    tr = payload["trades"]
    fs = tr.get("f") or []
    if not fs or len(fs) != len(tr["r"]):
        return ""
    tot, got = {}, {}
    for f, r in zip(fs, tr["r"]):
        tot[f] = tot.get(f, 0) + 1
        if r is not None and float(r) > 0:
            got[f] = got.get(f, 0) + 1
    empty = sorted(f for f in tot if not got.get(f))
    if not empty or len(tot) < 2:
        return ""
    return " (fold%s %s ha%s none)" % ("s" if len(empty) > 1 else "", ", ".join(str(f) for f in empty),
                                       "ve" if len(empty) > 1 else "s")


def stopless_files(path=STOPLESS_JSON):
    """{strategy file: why} - files whose code has no stop (board 293, verified in the code)."""
    try:
        with open(path, encoding="utf-8") as fh:
            return dict(json.load(fh).get("files") or {})
    except (OSError, ValueError):
        return {}


def run_strategy(rid, payloads=()):
    """The run's strategy file: off a series payload, else the run doc in the PC store (an LB payload carries none)."""
    for pl in payloads:
        if (pl or {}).get("strategy"):
            return pl["strategy"]
    try:
        from tools import fs_mirror as M
        if M.enabled() and os.path.exists(M.db_path()):
            con = M.connect()
            try:
                return (M.get(con, "runs/%s" % rid) or {}).get("strategy")
            finally:
                con.close()
    except Exception:
        pass
    return None


def stop_label(strategy):
    """NOT_ELIGIBLE only for a file whose code has no stop; anything else is a stop not recorded yet."""
    s = os.path.basename(str(strategy or ""))
    if s and not s.endswith(".py"):
        s += ".py"
    return NOT_ELIGIBLE if s in stopless_files() else NOT_RECORDED


def stop_info(payloads):
    """{with, n, median_pts}: how many trades carry a real per-trade stop (r > 0), and its median in points."""
    rs, n = [], 0
    for pl in payloads:
        tr = pl["trades"]
        n += len(tr["p"])
        rs += [float(v) for v in tr["r"] if v is not None and float(v) > 0]
    return {"with": len(rs), "n": n, "median_pts": (round(float(np.median(rs)), 2) if rs else None)}


def stops_line(si):
    if not si or not si.get("with"):
        return "Stops: none recorded (no real per-trade stop on any of %d trades)" % ((si or {}).get("n", 0))
    return "Stops: real per-trade stop on %d of %d trades (median %s pts)" % (si["with"], si["n"], _f(si["median_pts"], 2))


def chain(payloads):
    """One trade list + one day list from one or more consecutive stretches."""
    cols = {k: [] for k in ("e", "x", "p", "z", "r", "d")}
    days = []
    for pl in payloads:
        for k in cols:
            cols[k].extend(pl["trades"][k])
        days.extend(pl["daily"]["d"])
    m = {pl["mult"] for pl in payloads}
    c = {pl.get("cost_pts", 0.0) for pl in payloads}
    if len(m) != 1 or len(c) != 1:
        raise Refused("stretches disagree on mult / cost (%s / %s)" % (m, c))
    return cols, sorted(set(days)), float(m.pop()), float(c.pop() or 0.0)


# ------------------------------------------------------------------------------------------------ kernel
class Book:
    """Trade timing fixed once (entry order, exit banking schedule, exit-day buckets); outcomes come per sim."""

    def __init__(self, cols, days, mult, cost):
        e = np.asarray(cols["e"], dtype=float)
        x = np.asarray(cols["x"], dtype=float)
        self.n = n = len(e)
        z = np.array([float(v or 1.0) or 1.0 for v in cols["z"]])
        self.net_pc = np.asarray(cols["p"], dtype=float) / z
        r = np.array([float(v) if v is not None and float(v) > 0 else np.nan for v in cols["r"]])
        self.has_r = np.isfinite(r)
        if not self.has_r.all():                  # stop_check refuses such a list first; no stand-in stop here either
            raise Refused("%d of %d trades have no stop" % (int((~self.has_r).sum()), n))
        self.r = r
        self.mult, self.cost = float(mult), float(cost)
        self.order = np.argsort(e, kind="stable")                       # (e, i)
        by_exit = np.argsort(x, kind="stable")                          # (x, i)
        xs = x[by_exit]
        pos = np.empty(n, dtype=int)
        pos[self.order] = np.arange(n)
        # banking: before sizing the k-th entry, every exit with x <= e (in exit order) is banked
        cut = np.searchsorted(xs, e[self.order], side="right")
        self.bank = []
        self.passed = np.zeros(n, dtype=bool)
        prev = 0
        for k in range(n):
            js = []
            for j in by_exit[prev:cut[k]]:
                if pos[j] < k:
                    js.append(int(j))
                else:
                    self.passed[j] = True          # same-bar trade: banked the moment it is sized
            self.bank.append(js)
            prev = cut[k]
        self.tail = [int(j) for j in by_exit[prev:]]
        ds = sorted(set(days) | set(cols["d"]))
        self.days = ds
        di = {d: i for i, d in enumerate(ds)}
        self.day_idx = np.array([di[d] for d in cols["d"]], dtype=int)
        d0 = dt.date.fromisoformat(ds[0])
        d1 = dt.date.fromisoformat(ds[-1])
        self.years = max((d1 - d0).days / 365.25, 1e-9)

    def run(self, pct, perms, start=START, cap=None, micro=MICRO):
        """perms: (S, n) outcome index per slot. -> per-sim arrays (usd (n, S), taken, skipped, max_c, eq_min, over)."""
        S = perms.shape[0]
        P = np.ascontiguousarray(self.net_pc[perms].T)          # (n, S): slot i's outcome in every sim
        Rk = np.ascontiguousarray(self.r[perms].T)
        Hr = np.ascontiguousarray(self.has_r[perms].T)
        pv, cost = self.mult, self.cost
        usd = np.zeros((self.n, S))
        realized = np.zeros(S)
        eq_min = np.full(S, start)
        taken = np.zeros(S, dtype=int)
        skipped = np.zeros(S, dtype=int)
        over = np.zeros(S, dtype=int)
        max_c = np.zeros(S)
        frac = pct / 100.0
        capv = float(cap) if cap else np.inf
        for k, i in enumerate(self.order):
            for j in self.bank[k]:
                realized = realized + usd[j]
                np.minimum(eq_min, start + realized, out=eq_min)
            eq = start + realized
            rk = Rk[i]
            ok = (eq > 0) & Hr[i]
            with np.errstate(divide="ignore", invalid="ignore"):
                raw = np.where(ok, (eq * frac) / np.where(ok, rk * pv, 1.0), 0.0)
            steps = np.floor(raw / micro + 1e-9)
            c = np.round(steps * micro, 6)
            over += c > HOUSE_CAP
            c = np.minimum(c, capv)
            c = np.where(ok, c, 0.0)
            live = c > 0
            skipped += ~live
            taken += live
            gross = P[i] + cost
            u = np.where(live, gross * pv * c - cost * pv * c, 0.0)
            usd[i] = u
            np.maximum(max_c, c, out=max_c)
            if self.passed[i]:
                realized = realized + u
                np.minimum(eq_min, start + realized, out=eq_min)
        for j in self.tail:
            realized = realized + usd[j]
            np.minimum(eq_min, start + realized, out=eq_min)
        return {"usd": usd, "taken": taken, "skipped": skipped, "max_c": max_c, "eq_min": eq_min, "over": over}

    def curve(self, usd, start=START):
        """usd (n, S) -> daily equity (S, D) on the stretch's days, exit-day booked (read_chain's convention)."""
        daily = np.zeros((len(self.days), usd.shape[1]))
        np.add.at(daily, self.day_idx, usd)
        return start + np.cumsum(daily, axis=0).T


def dd_read(eq, start=START):
    """Max DD % from the running high (high-water starts at `start`), per row. -> (dd %, peak idx, trough idx)."""
    peak = np.maximum.accumulate(np.concatenate([np.full((eq.shape[0], 1), start), eq], axis=1), axis=1)[:, 1:]
    with np.errstate(divide="ignore", invalid="ignore"):
        dd = np.where(peak > 0, (peak - eq) / peak, 0.0)
    t = dd.argmax(axis=1)
    mdd = dd[np.arange(eq.shape[0]), t] * 100.0
    return mdd, t


def cagr(end, start, years):
    end = np.asarray(end, dtype=float)
    with np.errstate(invalid="ignore"):
        g = np.where(end > 0, (np.maximum(end, 1e-300) / start) ** (1.0 / years) - 1.0, -1.0)
    return g * 100.0


def recover_gain(dd_pct):
    if dd_pct is None or dd_pct >= 100.0:
        return None
    return round(100.0 * dd_pct / (100.0 - dd_pct), 2)


# ------------------------------------------------------------------------------------------------ sweep
def sweep(cols, days, mult, cost, *, grid=GRID, sims=SIMS, seed=SEED, start=START, cap=None):
    b = Book(cols, days, mult, cost)
    rng = np.random.default_rng(seed)
    ident = np.arange(b.n)[None, :]
    perms = np.vstack([ident, np.argsort(rng.random((sims, b.n)), axis=1)]) if sims > 0 else ident
    rows = []
    for pct in grid:
        o = b.run(pct, perms, start=start, cap=cap)
        eq = b.curve(o["usd"], start)
        mdd, t = dd_read(eq, start)
        end = eq[:, -1] if eq.shape[1] else np.full(perms.shape[0], start)
        g = cagr(end, start, b.years)
        ruin = (o["eq_min"] < RUIN_FRAC * start) | (eq.min(axis=1) < RUIN_FRAC * start)
        # actual order = row 0: dates of its worst fall
        t0 = int(t[0])
        pk_eq = np.concatenate([[start], eq[0, :t0 + 1]])
        p0 = int(np.argmax(pk_eq)) - 1
        row = {"risk_pct": pct, "cagr": round(float(g[0]), 2), "max_dd_pct": round(float(mdd[0]), 2),
               "dd_from": (b.days[p0] if p0 >= 0 else "start"), "dd_to": b.days[t0],
               "recover_gain_pct": recover_gain(float(mdd[0])), "end_equity": round(float(end[0]), 2),
               "trades": int(o["taken"][0]), "skipped": int(o["skipped"][0]),
               "max_contracts": round(float(o["max_c"][0]), 1), "over_house_cap_n": int(o["over"][0]),
               "ruin": bool(ruin[0])}
        if sims > 0:
            gm, dm = g[1:], mdd[1:]
            row["mc"] = {"cagr_p50": round(float(np.median(gm)), 2), "cagr_p5": round(float(np.percentile(gm, 5)), 2),
                         "dd_p50": round(float(np.median(dm)), 2), "dd_p95": round(float(np.percentile(dm, 95)), 2),
                         "ruin_prob": round(float(ruin[1:].mean()), 4)}
        rows.append(row)
    fixed = fixed_read(b, start)
    return {"n_trades": b.n, "from": b.days[0], "to": b.days[-1], "years": round(b.years, 3), "start": start,
            "cap": cap, "sims": sims, "seed": seed, "rows": rows, "markers": markers(rows), "fixed_1": fixed}


def fixed_read(b, start=START):
    """Fixed 1 contract (REPORTING.md: both sizings): ROC %/yr = yearly net / start, DD % from peak."""
    usd = (b.net_pc * b.mult)[:, None]
    eq = b.curve(usd, start)
    mdd, _ = dd_read(eq, start)
    net = float(eq[0, -1] - start)
    return {"roc_pct_yr": round(100.0 * net / start / b.years, 2), "max_dd_pct": round(float(mdd[0]), 2),
            "recover_gain_pct": recover_gain(float(mdd[0]))}


def markers(rows, limits=DD_LIMITS):
    best = max(rows, key=lambda r: r["cagr"])
    m = {"growth_optimal": (best["risk_pct"] if best["cagr"] > 0 else None),
         "growth_optimal_at_grid_edge": bool(best["risk_pct"] == rows[-1]["risk_pct"] and best["cagr"] > 0)}
    if rows and "mc" in rows[0]:
        bm = max(rows, key=lambda r: r["mc"]["cagr_p50"])
        m["growth_optimal_mc"] = bm["risk_pct"] if bm["mc"]["cagr_p50"] > 0 else None
    go = m["growth_optimal"]
    m["half_growth_optimal"] = (round(go / 2.0, 4) if go is not None else None)
    for L in limits:
        ok = [r["risk_pct"] for r in rows if r["max_dd_pct"] <= L]
        m["max_risk_dd_under_%d" % L] = max(ok) if ok else None
        m["recommended_%d" % L] = recommend(rows, L, go)
        m["safe_real_%d" % L] = safe_cross(rows, lambda r: r["max_dd_pct"], L, m["half_growth_optimal"])
        m["safe_bad_%d" % L] = (safe_cross(rows, lambda r: r["mc"]["dd_p95"], L, m["half_growth_optimal"])
                                if rows and "mc" in rows[0] else None)
    return m


def safe_cross(rows, key, limit, cap):
    """The INTERPOLATED risk % where key(row) (a DD %) first rises past `limit`, read on a line through (0, 0) and the
    grid; capped at `cap` (half the growth-optimal). Never crossing inside the grid -> the grid's last risk (capped).
    None when there is no cap (no positive growth anywhere: no size is safe)."""
    if cap is None or not rows:
        return None
    x0, y0 = 0.0, 0.0
    hit = None
    for r in rows:
        x1, y1 = float(r["risk_pct"]), float(key(r))
        if y1 > limit:
            hit = x0 + (limit - y0) * (x1 - x0) / (y1 - y0) if y1 != y0 else x0
            break
        x0, y0 = x1, y1
    if hit is None:
        hit = float(rows[-1]["risk_pct"])
    return round(min(hit, float(cap)), 2)


def recommend(rows, limit, growth_opt):
    """Largest risk % whose MC 95th-pct DD <= limit, never above half the growth-optimal risk. None when the
    strategy has no positive growth, or not even the smallest level stays inside the limit."""
    if growth_opt is None or not rows or "mc" not in rows[0]:
        return None
    half = growth_opt / 2.0
    ok = [r["risk_pct"] for r in rows if r["mc"]["dd_p95"] <= limit and r["risk_pct"] <= half + 1e-9]
    return max(ok) if ok else None


def row_at(res, pct):
    for r in res["rows"]:
        if abs(r["risk_pct"] - pct) < 1e-9:
            return r
    return None


def oos_check(wf, lb):
    """The WF-fitted choices read on the lockbox (out of sample)."""
    out = {}
    for key in ("growth_optimal", "recommended_20", "recommended_30"):
        pct = wf["markers"].get(key)
        r = row_at(lb, pct) if pct is not None else None
        out[key] = None if r is None else {
            "risk_pct": pct, "lb_cagr": r["cagr"], "lb_max_dd_pct": r["max_dd_pct"], "lb_dd_from": r["dd_from"],
            "lb_dd_to": r["dd_to"], "lb_recover_gain_pct": r["recover_gain_pct"], "lb_ruin": r["ruin"],
            "wf_cagr": row_at(wf, pct)["cagr"], "wf_max_dd_pct": row_at(wf, pct)["max_dd_pct"]}
    return out


# ------------------------------------------------------------------------------------------------ report
def _f(v, nd=1):
    return "-" if v is None else ("%.*f" % (nd, v))


def table_rows(res):
    m = res["markers"]
    want = [(0.5, "0.5%"), (1.0, "1%"), (2.0, "2%"),
            (m.get("growth_optimal"), "growth-opt"), (m.get("recommended_20"), "recommended (DD<=20)"),
            (10.0, "10%")]
    return [(lab, p, row_at(res, p) if p is not None else None) for p, lab in want]


SAFE_KEYS = ("safe_bad_20", "safe_real_20", "safe_bad_30", "safe_real_30")


def lb_at_safe(wf, lb_parts, *, start=START, cap=None):
    """The WF safe sizes (and the growth-optimal) read on the lockbox at EXACTLY those risks (real order, no MC)."""
    m = wf["markers"]
    want = {k: m.get(k) for k in SAFE_KEYS + ("growth_optimal",)}
    pcts = sorted({v for v in want.values() if v is not None and v > 0})
    if not pcts:
        return {k: None for k in want}
    cols, days, mult, cost = chain(lb_parts)
    res = sweep(cols, days, mult, cost, grid=tuple(pcts), sims=0, start=start, cap=cap)
    by = {r["risk_pct"]: r for r in res["rows"]}
    return {k: (None if v is None or v <= 0 else {"risk_pct": v, "lb_cagr": by[v]["cagr"],
                                                  "lb_max_dd_pct": by[v]["max_dd_pct"], "lb_ruin": by[v]["ruin"]})
            for k, v in want.items()}


def safe_line(m):
    return ("Safe risk/trade: DD 20 %% -> %s %% (bad luck) to %s %% (real order); DD 30 %% -> %s %% (bad luck) to %s %% "
            "(real order); capped at half the growth-optimal (%s %%)" % (
                _f(m.get("safe_bad_20"), 2), _f(m.get("safe_real_20"), 2), _f(m.get("safe_bad_30"), 2),
                _f(m.get("safe_real_30"), 2), _f(m.get("half_growth_optimal"), 2)))


def markdown(rid, out):
    L = ["## Run #%s - risk per trade sweep ($%dk start, compounding, %s)" % (
        rid, int(out["start"] / 1000), "cap %g contracts" % out["cap"] if out["cap"] else "no contract cap")]
    if out.get("stops"):
        L.append("")
        L.append(stops_line(out["stops"]))
    for st in ("wf", "lb", "both"):
        res = out["stretches"].get(st)
        if not res:
            continue
        m = res["markers"]
        L.append("")
        L.append("**%s** %s..%s (%.1f yr, %d trades). Fixed 1 contract: %s %%/yr, DD %s %%. growth-opt %s %% "
                 "(MC median peak %s %%), rec DD<=20: %s %%, DD<=30: %s %%" % (
                     st.upper(), res["from"], res["to"], res["years"], res["n_trades"],
                     _f(res["fixed_1"]["roc_pct_yr"]), _f(res["fixed_1"]["max_dd_pct"]),
                     _f(m.get("growth_optimal"), 2), _f(m.get("growth_optimal_mc"), 2),
                     _f(m.get("recommended_20"), 2), _f(m.get("recommended_30"), 2)))
        L.append("")
        L.append(safe_line(m))
        L.append("")
        L.append("| Risk/trade | CAGR %/yr | Max DD % | Gain to recover % | MC median CAGR | MC 5th-pct CAGR | "
                 "MC 95th-pct DD % | Ruin |")
        L.append("|---|---|---|---|---|---|---|---|")
        for lab, p, r in table_rows(res):
            if r is None:
                L.append("| %s | - | - | - | - | - | - | - |" % lab)
                continue
            mc = r.get("mc", {})
            L.append("| %s (%s %%) | %s | %s | %s | %s | %s | %s | %s |" % (
                lab, _f(p, 2), _f(r["cagr"]), _f(r["max_dd_pct"]), _f(r["recover_gain_pct"]),
                _f(mc.get("cagr_p50")), _f(mc.get("cagr_p5")), _f(mc.get("dd_p95")), "yes" if r["ruin"] else "no"))
    oc = out.get("oos_check")
    if oc:
        L.append("")
        L.append("**WF-fitted choice on the lockbox (out of sample)**")
        L.append("")
        L.append("| Choice | Risk % | WF CAGR | WF DD % | LB CAGR %/yr | LB DD % | LB gain to recover % |")
        L.append("|---|---|---|---|---|---|---|")
        for k, v in oc.items():
            if v:
                L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                    k, _f(v["risk_pct"], 2), _f(v["wf_cagr"]), _f(v["wf_max_dd_pct"]), _f(v["lb_cagr"]),
                    _f(v["lb_max_dd_pct"]), _f(v["lb_recover_gain_pct"])))
            else:
                L.append("| %s | - | - | - | - | - | - |" % k)
    la = out.get("lb_at")
    if la:
        L.append("")
        L.append("**WF safe sizes on the lockbox (exact risk, real order)**")
        L.append("")
        L.append("| Choice | Risk % | LB CAGR %/yr | LB DD % |")
        L.append("|---|---|---|---|")
        for k in SAFE_KEYS + ("growth_optimal",):
            v = la.get(k)
            L.append("| %s | %s | %s | %s |" % (k, _f(v and v["risk_pct"], 2), _f(v and v["lb_cagr"]),
                                               _f(v and v["lb_max_dd_pct"])))
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------------------------------------ store (board 293)
def _pts(rows, xmax, fn):
    return [fn(r) for r in rows if r["risk_pct"] <= xmax + 1e-9]


def compact(out):
    """The small doc the run report draws (runs/<id>/series/sizing): curves + safe sizes, no tables."""
    doc = {"v": 1, "state": "built", "run": out["run"], "tool": TOOL, "built_at": out["built_at"],
           "start": out["start"], "sims": out["sims"], "seed": out["seed"], "dd_limits": out["dd_limits"],
           "stops": out.get("stops"), "of": out.get("of"), "st": {}}
    for st, res in out["stretches"].items():
        rows, m = res["rows"], res["markers"]
        r1 = row_at(res, 1.0)
        doc["st"][st] = {
            "from": res["from"], "to": res["to"], "years": res["years"], "n": res["n_trades"],
            "x_dd": _pts(rows, DOC_DD_MAX, lambda r: r["risk_pct"]),
            "dd_real": _pts(rows, DOC_DD_MAX, lambda r: r["max_dd_pct"]),
            "dd_bad": _pts(rows, DOC_DD_MAX, lambda r: (r.get("mc") or {}).get("dd_p95")),
            "x_g": _pts(rows, DOC_G_MAX, lambda r: r["risk_pct"]),
            "g_mc": _pts(rows, DOC_G_MAX, lambda r: (r.get("mc") or {}).get("cagr_p50")),
            "go": m.get("growth_optimal"), "go_mc": m.get("growth_optimal_mc"), "half_go": m.get("half_growth_optimal"),
            "fixed": {"roc": res["fixed_1"]["roc_pct_yr"], "dd": res["fixed_1"]["max_dd_pct"]},
            "r1": ({"roc": r1["cagr"], "dd": r1["max_dd_pct"]} if r1 else None)}
        for k in SAFE_KEYS:
            doc["st"][st][k] = m.get(k)
    la = out.get("lb_at")
    if la:
        doc["lb_at"] = {k: (None if v is None else {"risk": v["risk_pct"], "roc": v["lb_cagr"], "dd": v["lb_max_dd_pct"]})
                        for k, v in la.items()}
    return doc


def refused_doc(rid, why, stops=None, strategy=None):
    """A stop refusal says NOT_ELIGIBLE (the code has no stop: stopless list) or NOT_RECORDED (the file's stop is not
    in the trades yet); any other refusal keeps its own reason."""
    w = str(why)
    # the run's own settings turn the stop off on part of its trades: the run has no stop there - not eligible
    lab = NOT_ELIGIBLE if SET_NONE_TAG in w else (stop_label(strategy) if NO_STOP_TAG in w else w[:300])
    return {"v": 1, "state": "refused", "run": int(rid), "tool": TOOL,
            "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "why": lab, "detail": w[:600], "strategy": strategy, "stops": stops}


def stored(rid, db=None):
    """The sizing doc the run has now, read where store() would write it. None = there is none."""
    path = "runs/%s/series/sizing" % rid
    from tools import fs_mirror as M
    if M.enabled() and os.path.exists(M.db_path()):
        con = M.connect()
        try:
            return M.get(con, path)
        finally:
            con.close()
    if db is None:
        return None
    s = (db.collection("users").document(M.UID).collection("runs").document(str(rid)).collection("series")
         .document("sizing").get())
    return s.to_dict() if s.exists else None


PARTS = ("wf", "lb")


def list_name(d):
    """The name of a saved list, worked out from its trades (lists saved before 12-24 carry none). A list that misses a stop
    gives "<trades>-": only another replay of the same trades can have made a table of it. "?" = a list is saved, but in parts
    and without a name. None = no list."""
    d = d or {}
    tr = d.get("trades") or {}
    if isinstance(tr.get("p"), list):
        i, full = trades_id(tr), stop_check(dict(d, trades=dict(tr, r=tr.get("r") or []))) is None
    elif d.get("t_chunks"):                     # saved in parts: its head carries the name and the counts
        i, full = d.get("trades_id"), (d.get("risk_n") or 0) >= (d.get("n_trades") or 1)
        if not i:
            return "?"
    else:
        return None
    return i if full else i.split("-")[0] + "-"


def rank(doc, s, ids):
    """How sure part s of a table belongs to the list saved now: 2 = made from it (or, where the list misses stops, from
    another replay of the same trades), 1 = cannot be told (no list saved, or a name is missing), 0 = no such part, a table that
    misses a stop itself, or made from another list."""
    st, si = (doc or {}).get("st") or {}, (doc or {}).get("stops") or {}
    if (doc or {}).get("state") != "built" or s not in st or not si.get("n") or si.get("with") != si["n"]:
        return 0
    i, w = ids.get(s), (doc.get("of") or {}).get(s)
    if not i or i == "?" or not w:
        return 1
    return 2 if (same_trades(w, i) if i.endswith("-") else w == i) else 0


def settle(old, new, ids, fresh=False):
    """The table to keep for a run, part by part (walk-forward, lockbox): of the stored one and the new one, each part that
    belongs to the list saved now. ids = {"wf": list_name, "lb": list_name}. A table that is right in every part stays whole, the
    stored one first (fresh=True: the new one first); where each has a part the other lacks, the two parts are put together
    and what was worked out over both (ALL, the lockbox at the walk-forward sizes) is left out; a later table that is proven in
    both parts and has ALL takes the place of such a one. None = nothing fits, or the
    run has a walk-forward list and no part for it."""
    a, b = {s: rank(old, s, ids) for s in PARTS}, {s: rank(new, s, ids) for s in PARTS}
    if any(s in ((new or {}).get("st") or {}) and not b[s] for s in PARTS):
        b = {s: v if v == 2 else 0 for s, v in b.items()}           # partly from another copy: only what is proven counts
    whole = lambda d: "both" in ((d or {}).get("st") or {})
    if all(b[s] >= a[s] for s in PARTS) and (fresh or b != a or (whole(new) and not whole(old) and min(b.values()) == 2)):
        src = {s: new for s in PARTS if b[s]}
    else:
        src = {s: new if b[s] > a[s] else old for s in PARTS if a[s] or b[s]}
    if not src or (ids.get("wf") and "wf" not in src):
        return None
    docs = list(src.values())
    if all(d is docs[0] for d in docs) and all(s in src for s in PARTS if s in docs[0]["st"]):
        return docs[0]
    n = sum(d["st"][s]["n"] for s, d in src.items())
    base = new if any(d is new for d in docs) else old
    return dict({k: v for k, v in base.items() if k != "lb_at"}, st={s: d["st"][s] for s, d in src.items()},
                of={s: d["of"][s] for s, d in src.items() if (d.get("of") or {}).get(s)},
                stops={"with": n, "n": n, "median_pts": None})


def store(rid, doc, db=None, log=print):
    """PC store first (runs/<id>/series/sizing; the publisher sends it to Firestore within a minute). A PC with no
    store (the desktop) writes Firestore directly when it was handed a client. -> where it went."""
    path = "runs/%s/series/sizing" % rid
    from tools import fs_mirror as M
    if M.enabled() and os.path.exists(M.db_path()):
        con = M.connect()
        try:
            M.put(con, path, doc, "sizing_sweep", merge=False)
        finally:
            con.close()
        log("  sizing -> PC store %s" % path)
        return "store"
    if db is not None:
        db.collection("users").document(M.UID).collection("runs").document(str(rid)).collection(
            "series").document("sizing").set(doc)
        log("  sizing -> Firestore %s" % path)
        return "firestore"
    log("  sizing: no PC store and no Firestore client - local json only")
    return None


def post_series(rid, db=None, folder=SERIES_DIR, sims=SIMS, log=print):
    """The post-step after a run's WF / LB series is (re)built: sweep the lists that have every stop, settle the result with
    the stored table part by part (settle), store the small doc. Nothing fits: a refused doc ('no stop - not eligible' only
    for a stopless file, else 'Stop not recorded yet - sizing pending'). Never raises."""
    try:
        pls = {s: load_series(rid, s, folder) for s in PARTS if os.path.exists(os.path.join(folder, "%s_%s.json" % (rid, s)))}
        if not pls:
            log("  sizing #%s skipped: no wf / lb series in %s" % (rid, folder))
            return None
        out = why = None
        try:
            out = run_id(rid, "all", sims=sims, folder=folder, write=False)
        except Refused as ex:
            why = ex
            full = [s for s in PARTS if s in pls and stop_check(pls[s]) is None]
            if full:
                out = run_id(rid, full[0], sims=sims, folder=folder, write=False)
        new = json.loads(json.dumps(compact(out))) if out else None
        old = None if new and all(s in new["st"] for s in PARTS) else stored(rid, db)
        doc = settle(old, new, {s: list_name(pl) for s, pl in pls.items()}, fresh=True)
        if doc is None:
            doc = refused_doc(rid, why or "the saved lists give no table", stop_info(pls.values()), run_strategy(rid, pls.values()))
            log("  sizing #%s: %s" % (rid, doc["why"]))
        elif doc is old:
            log("  sizing #%s: the stored table fits the saved lists - kept" % rid)
            return "kept"
        else:
            if doc is new:
                save(out, rid, folder)
            log("  sizing #%s: %s%s" % (rid, stops_line(doc["stops"]), " (%s)" % str(why)[:200] if why else ""))
            for st in PARTS:
                if out and st in out["stretches"]:
                    log("  sizing #%s %s: %s" % (rid, st.upper(), safe_line(out["stretches"][st]["markers"])))
        return store(rid, doc, db, log)
    except Exception as ex:                     # a post-step must never break the series build
        log("  sizing #%s FAILED %s: %s" % (rid, type(ex).__name__, ex))
        return None


# ------------------------------------------------------------------------------------------------ main
def save(out, rid, folder):
    """<id>_sizing.json and .md beside the lists. -> the json's path."""
    p = os.path.join(folder, "%s_sizing.json" % rid)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    with open(os.path.join(folder, "%s_sizing.md" % rid), "w", encoding="utf-8") as fh:
        fh.write(out["md"])
    return p


def run_id(rid, stretch="all", *, sims=SIMS, seed=SEED, start=START, cap=None, folder=SERIES_DIR, write=True):
    want = ("wf", "lb", "both") if stretch == "all" else (stretch,)
    need = sorted({s for w in want for s in (("wf", "lb") if w == "both" else (w,))})
    pls = {}
    for s in need:
        try:
            pls[s] = load_series(rid, s, folder)
        except Refused:
            if stretch != "all":
                raise
    if not pls:
        raise Refused("run #%s: no wf / lb series in %s" % (rid, folder))
    for s, pl in pls.items():
        why = stop_check(pl)
        if why:
            raise Refused("run #%s %s: %s - %s" % (rid, s, NO_STOP_TAG if why != "no trades" else "refused", why))
    out = {"v": 2, "run": int(rid), "tool": TOOL, "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "start": start, "cap": cap, "house_cap": HOUSE_CAP, "micro": MICRO, "ruin_frac": RUIN_FRAC,
           "dd_limits": list(DD_LIMITS), "grid": list(GRID), "sims": sims, "seed": seed,
           "mc_method": "outcome (net pts + own stop) reshuffled across the run's own trade slots",
           "rule": "recommended = largest risk % with MC 95th-pct DD <= limit, capped at half the WF growth-optimal",
           "strategy": (pls.get("wf") or {}).get("strategy"), "instrument": (pls.get("wf") or {}).get("instrument"),
           "stops": stop_info([pls[s] for s in sorted(pls)]),
           "of": {s: trades_id(pls[s]["trades"]) for s in sorted(pls)}, "stretches": {}}
    for w in want:
        parts = [pls[s] for s in (("wf", "lb") if w == "both" else (w,)) if s in pls]
        if w == "both" and len(parts) < 2:
            continue
        if not parts:
            continue
        cols, days, mult, cost = chain(parts)
        out["stretches"][w] = sweep(cols, days, mult, cost, sims=sims, seed=seed, start=start, cap=cap)
    if "wf" in out["stretches"] and "lb" in out["stretches"]:
        out["oos_check"] = oos_check(out["stretches"]["wf"], out["stretches"]["lb"])
        out["lb_at"] = lb_at_safe(out["stretches"]["wf"], [pls["lb"]], start=start, cap=cap)
    out["md"] = markdown(rid, out)
    if write:
        out["_path"] = save(out, rid, folder)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--stretch", choices=("wf", "lb", "both", "all"), default="all")
    ap.add_argument("--sims", type=int, default=SIMS)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--start", type=float, default=START)
    ap.add_argument("--cap", type=float, default=None, help="max contracts (house cap 10); default no cap")
    ap.add_argument("--folder", default=SERIES_DIR)
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--store", action="store_true",
                    help="put the small doc in the PC store at runs/<id>/series/sizing (board 293); a run with no stop "
                         "stores 'no stop - not eligible' (stopless file) or 'Stop not recorded yet - sizing pending'")
    a = ap.parse_args(argv)
    rc = 0
    for rid in a.runs:
        if a.store:
            where = post_series(rid, folder=a.folder, sims=a.sims)
            rc = rc if where else 2
            continue
        try:
            out = run_id(rid, a.stretch, sims=a.sims, seed=a.seed, start=a.start, cap=a.cap, folder=a.folder,
                         write=not a.no_write)
        except Refused as ex:
            print("REFUSED #%s: %s" % (rid, ex))
            rc = 2
            continue
        print(out["md"])
        if out.get("_path"):
            print("wrote %s" % out["_path"])
    return rc


if __name__ == "__main__":
    sys.exit(main())
