r"""tools/sizing_sweep.py -- "how much size can this strategy carry" (owner 12-11): the RISK-PER-TRADE LEVERAGE CURVE.

WHAT. One run's replayed trade series (C:/EdgeLog/run_series/<id>_wf.json / <id>_lb.json, built by
tools/run_trades_series.py / tools/run_is_series.py) is re-sized at every risk per trade from 0.25 % to 20 %
(0.25 steps to 5 %, then 1 % steps). Each level compounds from a fresh $100k. Per level:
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

REFUSES (no curve) when the trades have no real stop: risk_source "median" / risk_n 0, or under 95 % of trades
carry r. The median-losing-trade proxy overstates 1 % risk ~2x (ROLL-STEP AUDIT 12-04) - a curve on it lies.

    python tools/sizing_sweep.py 575                 WF + LB + chained, JSON + markdown to C:/EdgeLog/run_series
    python tools/sizing_sweep.py 575 --stretch wf --sims 200 --cap 10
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

SERIES_DIR = "C:/EdgeLog/run_series"
TOOL = "tools/sizing_sweep.py v1"
START = 100_000.0
MICRO = 0.1
HOUSE_CAP = 10.0
RUIN_FRAC = 0.5
DD_LIMITS = (20.0, 30.0)
SIMS = 1000
SEED = 1211
MIN_STOP_COVER = 0.95
GRID = tuple([round(0.25 * k, 2) for k in range(1, 21)] + [float(k) for k in range(6, 21)])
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
        return ("no real stop: risk comes from the median losing trade (risk_source %s, risk on %d of %d trades); "
                "that proxy overstates 1%% risk ~2x, so a leverage curve on it would be wrong" % (rs, have, n))
    if have < MIN_STOP_COVER * n:
        return ("stops on only %d of %d trades (< %d%%); the rest would size off the median-loss proxy"
                % (have, n, int(MIN_STOP_COVER * 100)))
    return None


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
        self.fallback_n = int((~np.isfinite(r)).sum())
        if self.fallback_n:                       # size_chain's rule: a trade with no stop sizes off the median loss
            from augur_engine.risk_sizing import median_loss_pts
            fb = median_loss_pts(self.net_pc)
            r = np.where(np.isfinite(r), r, fb if fb else np.nan)
        self.has_r = np.isfinite(r)
        self.r = np.where(self.has_r, r, 0.0)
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
    for L in limits:
        ok = [r["risk_pct"] for r in rows if r["max_dd_pct"] <= L]
        m["max_risk_dd_under_%d" % L] = max(ok) if ok else None
        m["recommended_%d" % L] = recommend(rows, L, m["growth_optimal"])
    return m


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


def markdown(rid, out):
    L = ["## Run #%s - risk per trade sweep ($%dk start, compounding, %s)" % (
        rid, int(out["start"] / 1000), "cap %g contracts" % out["cap"] if out["cap"] else "no contract cap")]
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
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------------------------------------ main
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
            raise Refused("run #%s %s: %s" % (rid, s, why))
    out = {"v": 1, "run": int(rid), "tool": TOOL, "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "start": start, "cap": cap, "house_cap": HOUSE_CAP, "micro": MICRO, "ruin_frac": RUIN_FRAC,
           "dd_limits": list(DD_LIMITS), "grid": list(GRID), "sims": sims, "seed": seed,
           "mc_method": "outcome (net pts + own stop) reshuffled across the run's own trade slots",
           "rule": "recommended = largest risk % with MC 95th-pct DD <= limit, capped at half the WF growth-optimal",
           "strategy": (pls.get("wf") or {}).get("strategy"), "instrument": (pls.get("wf") or {}).get("instrument"),
           "stretches": {}}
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
    out["md"] = markdown(rid, out)
    if write:
        p = os.path.join(folder, "%s_sizing.json" % rid)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)
        with open(os.path.join(folder, "%s_sizing.md" % rid), "w", encoding="utf-8") as fh:
            fh.write(out["md"])
        out["_path"] = p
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
    a = ap.parse_args(argv)
    rc = 0
    for rid in a.runs:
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
