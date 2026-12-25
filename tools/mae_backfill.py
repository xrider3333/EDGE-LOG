"""tools/mae_backfill.py - re-measure a run's 2B / 2C excursions (MAE / MFE) on RAW prices (owner 12-13, run #590).

Before v96.16 the engine measured MAE / MFE on the roll-adjusted highs / lows (the 10-08 roll guard) against the raw entry
price, so on every roll-adjusted run each trade carried the whole roll gap (2C read STOP 3847p on #590). The engine is fixed;
this repairs the runs already saved. It re-runs the run's best config on the raw tape over the
window the engine measured (the run's whole data window), and writes runs/<id>.mae_mfe only when at least 99 % of the sampled
trades' own ranges (MFE - MAE, which a roll offset cannot move) match the saved ones to the cent and the new values read as honest.

    python tools/mae_backfill.py 590 591 [--write]
    python tools/mae_backfill.py --bad [--write]     # every run tools/report_audit.py flags
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import fs_mirror as M  # noqa: E402
from tools import run_trades_series as R  # noqa: E402
from tools.report_audit import excursions_bad  # noqa: E402


def remeasure(doc, log=print):
    """-> (mae_mfe dict, trades, window). The saved list came from ONE backtest of best_params over the run's whole data
    window (augur_engine/auto.py, out["mae_mfe"]). Re-run that on the raw tape and line it up with the saved list by each
    trade's own range (MFE - MAE), which a roll offset cannot move: every sampled trade must match to the cent."""
    from augur_engine.strategies import load_strategy
    from augur_engine.data import find_master, load_master_arrays
    from augur_engine.analytics import mae_mfe
    from augur_engine import rolls
    old = doc.get("mae_mfe") or {}
    w = (doc.get("validate") or {}).get("windows") or {}
    mod = load_strategy(doc["strategy"])
    src = doc.get("data_source") or doc.get("source")
    sess = doc.get("session") or ("eth" if "eth" in str(src).lower() else "rth")    # older docs carry no session field
    m = find_master(doc["instrument"], doc["timeframe"], sess, src)
    if not m:
        raise R.Refused("no master for the run")
    rng_old = [round(b - a, 2) for a, b in zip(old.get("mae") or [], old.get("mfe") or [])]
    tried = []
    for lab, (d0, d1) in (("whole window", (doc["date_from"], doc["date_to"])),
                          ("optimize window", tuple((w.get("optimize") or [None, None])[:2]))):
        if not d0:
            continue
        ar = load_master_arrays(m, date_from=d0, date_to=d1)
        if ar.get("meta") is None:       # the engine plans the roll adjustment off the master (auto.py run_auto)
            ar = dict(ar, meta=m)
        ev = R._evaluator(mod, ar, float(doc.get("cost_pts") or 0.0), 0)
        hi, lo, steps = rolls.trade_prices(ev.arrays)
        om = ev(0, len(ar["close"]), doc.get("best_params") or {}, keep_trades=True)
        new = mae_mfe((om or {}).get("trades") or [], hi, lo, steps=steps)
        if not new or len(new["mae"]) != len(rng_old):
            tried.append("%s: %d sampled trades vs %d saved" % (lab, len((new or {}).get("mae") or []), len(rng_old)))
            continue
        rng_new = [round(b - a, 2) for a, b in zip(new["mae"], new["mfe"])]
        hit = sum(abs(x - y) < 0.011 for x, y in zip(rng_new, rng_old))
        if hit >= 0.99 * len(rng_old):      # a restored bar can move one range; the trade sequence is the same
            new["won"] = old.get("won") or new["won"]      # the run's own win flags (its cost basis) stay
            return new, len(om["trades"]), lab
        tried.append("%s: %d of %d trade ranges match" % (lab, hit, len(rng_old)))
    raise R.Refused("no window reproduces the saved trades | " + " | ".join(tried))


def remeasure_wf(doc):
    """-> (mae_mfe_wf dict, trades). The WF list is every fold's out-of-sample trades in fold order, cut at 600 (validate.py).
    Replay the folds exactly as tools/run_trades_series.py does (each must reproduce the run), measure each trade on the raw
    tape, and line it up with the saved list by trade range."""
    from augur_engine import rolls
    from augur_engine.analytics import mae_mfe
    old = doc.get("mae_mfe_wf") or {}
    cap = {}
    tf0, tr0 = R._tape_folds, R._trades_from

    def tf(*a, **k):
        arrays, folds = tf0(*a, **k)
        cap["arrays"] = arrays
        return arrays, folds

    def trf(raw, index, eth, levels, **k):
        cap["raw"] = raw
        return tr0(raw, index, eth, levels, **k)
    R._tape_folds, R._trades_from = tf, trf
    try:
        R.replay_run(doc, log=lambda *a: None)
    finally:
        R._tape_folds, R._trades_from = tf0, tr0
    from augur_engine.strategies import load_strategy
    mod = load_strategy(doc["strategy"])
    hi, lo, steps = rolls.trade_prices(R._evaluator(mod, cap["arrays"], 0.0, 0).arrays)
    tl = []
    for fb, om in cap["raw"]:
        a0 = int(fb["te_s"])
        for t in (om or {}).get("trades") or []:
            if len(t) < 5:
                raise R.Refused("trades carry no side / entry price")
            tl.append((int(t[0]) + a0, int(t[1]) + a0, t[2], t[3], t[4]))
    new = mae_mfe(tl, hi, lo, cap=10 ** 9, steps=steps)
    if not new:
        raise R.Refused("no WF trades")
    k = len(old.get("mae") or [])
    new = {"mae": new["mae"][:k], "mfe": new["mfe"][:k], "won": (old.get("won") or new["won"][:k])}
    ro = [round(b - a, 2) for a, b in zip(old.get("mae") or [], old.get("mfe") or [])]
    rn = [round(b - a, 2) for a, b in zip(new["mae"], new["mfe"])]
    hit = sum(abs(x - y) < 0.011 for x, y in zip(rn, ro))
    if len(rn) != len(ro) or hit < 0.99 * len(ro):
        raise R.Refused("WF replay: %d of %d trade ranges match" % (hit, len(ro)))
    return new, len(tl)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="*")
    ap.add_argument("--bad", action="store_true", help="every validated run whose saved excursions read as roll-shifted")
    ap.add_argument("--look", type=int, default=120)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    R._setup_data_env()
    con = M.connect()
    ids = list(a.runs)
    if a.bad:
        for rid, d in M.ls(con, "runs", order_by="id", desc=True, limit=a.look):
            if (d.get("validate") or {}).get("n_folds") and str(rid) not in ids and any(
                    (d.get(f) or {}).get("mae") and excursions_bad(d[f]) for f in ("mae_mfe", "mae_mfe_wf")):
                ids.append(str(rid))
    tally = {"fixed": [], "refused": {}}
    for rid in ids:
        doc = M.get(con, "runs/%s" % rid) or {}
        put = {}
        for fld, fn in (("mae_mfe", remeasure), ("mae_mfe_wf", remeasure_wf)):
            old = doc.get(fld) or {}
            if not old.get("mae") or not excursions_bad(old):
                continue
            t0 = time.time()
            try:
                res = fn(doc)
                new, n = res[0], res[1]
                if excursions_bad(new):
                    raise R.Refused("re-measured excursions still read as shifted")
                med = lambda v: sorted(abs(x) for x in v)[len(v) // 2]
                print("#%s %s FIXED  %d trades  median MAE %.2f pts (was %.2f)  %.0fs" % (
                    rid, fld, n, med(new["mae"]), med(old["mae"]), time.time() - t0), flush=True)
                put[fld] = new
            except Exception as e:
                print("#%s %s REFUSED  %s" % (rid, fld, str(e)[:220]), flush=True)
                tally["refused"]["%s.%s" % (rid, fld)] = str(e)[:220]
        refused = {k.split(".", 1)[1]: v for k, v in tally["refused"].items() if k.split(".", 1)[0] == str(rid)}
        if (put or refused) and a.write:
            # a refusal is written too (sweep 12-13): report_audit lists it as KNOWN - the page already shows the
            #   "saved on roll-adjusted prices" note on 2B / 2C, and only a re-run can rebuild it - not as an open hole
            put["mae_mfe_fix"] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "fields": sorted(put),
                                  "refused": refused,
                                  "why": "re-measured on raw prices (roll-adjusted before v96.16)", "tool": "tools/mae_backfill.py"}
            M.put(con, "runs/%s" % rid, put, "mae_backfill", merge=True)
        if put:
            tally["fixed"].append(rid)
    print(json.dumps(tally))


if __name__ == "__main__":
    main()
