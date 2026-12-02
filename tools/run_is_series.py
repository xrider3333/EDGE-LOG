"""tools/run_is_series.py -- the IS daily P&L series of a run (owner 12-01, board 214 "Tearsheet migration", decision 4).

The walk-forward series (tools/run_trades_series.py) only covers WF days, so the tearsheet's daily bars were empty over IS.
This replays the run's CROWNED config (best_params) on the IS stretch - the optimize window start to validate.windows.wf_split
- with the run's own cost and warm-up, and keeps the series only when it reproduces the run's own IS figure for that config
(validate.gate_bakeoff.ungated_is: trade count exactly, net within a cent). A run that does not reproduce gets nothing.

Stored at users/<uid>/runs/<id>/series/is (one small doc: daily {d, p, n} in dollars, plus verify), and locally at
C:/EdgeLog/run_series/<id>_is.json. The run doc is read from the PC store (no Firestore read).

    python tools/run_is_series.py 511 555 [--write] [--skip-built]
    python tools/run_is_series.py --all [--write] [--skip-built]   # every validated run in the PC store

Heavy: one backtest per run. Run it after 14:00 MST on the Razer (owner rule 12-02), or on the desktop.
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import run_trades_series as T  # noqa: E402

TOOL = "tools/run_is_series.py v1"


def _say(*a):
    print(*a, flush=True)


def store_doc(rid):
    from tools import fs_mirror as M
    con = M.connect()
    try:
        return M.get(con, "runs/%s" % rid)
    finally:
        con.close()


def store_ids():
    from tools import fs_mirror as M
    con = M.connect()
    try:
        rows = M.ls(con, "runs", fields=["validate.wf_ran"], limit=100000)  # -> [(id, data)]
    finally:
        con.close()
    out = []
    for r in rows or []:
        rid = r[0] if isinstance(r, (tuple, list)) else (r.get("id") if isinstance(r, dict) else None)
        try:
            out.append(int(rid))
        except (TypeError, ValueError):
            pass
    return sorted(set(out))


def build_is(doc, log=_say):
    """-> payload dict, or raises T.Refused(why)."""
    import pandas as pd
    from tools import backfill_wf_oos as B
    from augur_engine.strategies import load_strategy
    from augur_engine.data import find_master
    V = doc.get("validate") or {}
    G = V.get("gate_bakeoff") or {}
    U = G.get("ungated_is") or {}
    if U.get("num_trades") is None or U.get("total_pnl") is None:
        raise T.Refused("no gate_bakeoff.ungated_is on the run - nothing to check an IS replay against")
    win = V.get("windows") or {}
    if not win.get("wf_split"):
        raise T.Refused("no validate.windows.wf_split")
    bp = doc.get("best_params")
    if not isinstance(bp, dict) or not bp:
        raise T.Refused("no best_params on the run")
    plan, reason = B.rebuild_plan(doc)
    if reason:
        raise T.Refused(reason)
    plan.setdefault("timestamp", doc.get("timestamp"))
    mult = float(doc.get("multiplier") or 0.0)
    if mult <= 0:
        raise T.Refused("no multiplier on the doc")
    mod = load_strategy(plan["strategy"])
    master = find_master(plan["instrument"], plan["timeframe"], plan["session"], plan["source"])
    if master is None:
        raise T.Refused("no master for %s %s %s %s" % (plan["instrument"], plan["timeframe"], plan["session"], plan["source"]))
    eth = str(plan["session"]).lower() == "eth"
    want_n, want_p = int(U["num_trades"]), float(U["total_pnl"])
    primary = plan.get("warm_days")
    if primary is None:
        primary = 300 if str(plan.get("timestamp") or "")[:10] >= T.WARM_STARTS_FROM else 0
    primary = int(primary or 0)
    tried = []
    for kind, path in T.candidate_tapes(master, None):
        from augur_engine.data import load_master_arrays
        try:
            arrays = load_master_arrays(dict(master, filename=os.path.abspath(path)),
                                        date_from=plan["date_from"], date_to=plan["date_to"])
        except Exception as e:
            tried.append("%s: load failed %s" % (kind, e))
            continue
        idx = pd.DatetimeIndex(arrays["index"])
        n = len(arrays["close"])
        sp = pd.Timestamp(win["wf_split"])
        if idx.tz is not None and sp.tzinfo is None:
            sp = sp.tz_localize(idx.tz)
        ws = int(idx.searchsorted(sp))
        if not (0 < ws < n):
            tried.append("%s: wf_split outside the tape" % kind)
            continue
        for wd in [primary, 0 if primary else 300]:
            ev = T._evaluator(mod, arrays, plan["cost_pts"], wd)
            if ev is None:
                continue
            om = ev(0, ws, dict(bp), keep_trades=True, warm=True) if wd else ev(0, ws, dict(bp), keep_trades=True)
            tl = list((om or {}).get("trades") or [])
            got = sum(float(t[2]) for t in tl)
            log("  %s tape, %s: %d trades $%.3f | run %d trades $%.3f" % (kind, ("warm %d" % wd) if wd else "cold",
                                                                         len(tl), got * mult, want_n, want_p * mult))
            if len(tl) != want_n or abs(got - want_p) * mult > 0.01:
                continue
            days, usd = [], []
            for t in tl:
                xt = pd.Timestamp(idx[min(int(t[1]), n - 1)])
                days.append(T.session_day(xt, eth))
                usd.append(float(t[2]) * mult)
            f0 = days[0] if days else str(idx[0].date())
            f1 = str((sp - pd.Timedelta(days=1)).date())
            daily = T.daily_from_trades(days, usd, min(f0, f1), f1)
            return {"v": 1, "run": int(doc.get("id")), "tool": TOOL,
                    "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "what": "crowned config (best_params) on IS, the optimize start to wf_split",
                    "tape": None if kind == "today" else path, "arm": ("warm %d" % wd) if wd else "cold",
                    "mult": mult, "from": daily["d"][0] if daily["d"] else None, "to": daily["d"][-1] if daily["d"] else None,
                    "n_trades": len(tl),
                    "verify": {"against": "validate.gate_bakeoff.ungated_is", "trades": want_n,
                               "replay_usd": round(got * mult, 2), "doc_usd": round(want_p * mult, 2)},
                    "daily": daily}
        tried.append("%s (%s): replay did not reproduce ungated_is" % (kind, path))
    raise T.Refused("no tape reproduces the IS figure | " + " | ".join(tried[-4:]))


def publish(db, rid, payload, log=_say):
    T._run_ref(db, rid).collection("series").document("is").set(payload)
    try:
        from tools import fs_mirror as M
        M.record("runs/%s/series/is" % rid, payload)
    except Exception:
        pass
    log("  published users/<uid>/runs/%s/series/is" % rid)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="run_is_series.py")
    ap.add_argument("runs", nargs="*", type=int)
    ap.add_argument("--all", action="store_true", help="every validated run in the PC store, newest first")
    ap.add_argument("--write", action="store_true", help="publish to Firestore (default: local json only)")
    ap.add_argument("--skip-built", action="store_true", help="skip runs whose local <id>_is.json exists")
    a = ap.parse_args(argv)
    T._setup_data_env()
    runs = list(a.runs)
    if a.all:
        runs += [r for r in sorted(store_ids(), reverse=True) if r not in runs]
    db = T._db() if a.write else None
    os.makedirs(T.OUT_DIR, exist_ok=True)
    tally = {"built": [], "refused": {}, "skipped": [], "failed": {}}
    for rid in runs:
        p = os.path.join(T.OUT_DIR, "%s_is.json" % rid)
        if a.skip_built and os.path.exists(p):
            tally["skipped"].append(rid)
            continue
        doc = store_doc(rid)
        if not doc:
            tally["refused"][rid] = "not in the PC store"
            continue
        if not ((doc.get("validate") or {}).get("gate_bakeoff") or {}).get("ungated_is"):
            tally["skipped"].append(rid)
            continue
        doc.setdefault("id", rid)
        t0 = time.time()
        _say("#%s %s %s %s" % (rid, doc.get("strategy"), doc.get("instrument"), doc.get("timeframe")))
        try:
            pay = build_is(doc)
        except T.Refused as e:
            _say("  REFUSED: %s" % e)
            tally["refused"][rid] = str(e)[:300]
            continue
        except Exception as e:
            _say("  FAILED %s: %s" % (type(e).__name__, e))
            tally["failed"][rid] = "%s: %s" % (type(e).__name__, e)
            continue
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(pay, f, separators=(",", ":"))
        os.replace(p + ".tmp", p)
        _say("  VERIFIED %d trades $%.2f, %d days, %.0f s" % (pay["n_trades"], pay["verify"]["replay_usd"],
                                                          len(pay["daily"]["d"]), time.time() - t0))
        if db is not None:
            publish(db, rid, pay)
        tally["built"].append(rid)
    _say("ISDONE built %d refused %d failed %d skipped %d" % (len(tally["built"]), len(tally["refused"]),
                                                             len(tally["failed"]), len(tally["skipped"])))
    json.dump(tally, open(os.path.join(T.OUT_DIR, "_is_result.json"), "w", encoding="utf-8"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
