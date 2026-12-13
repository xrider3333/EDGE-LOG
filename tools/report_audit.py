"""tools/report_audit.py - is every validated run's report COMPLETE? (owner 12-13, run #590: "dont want this to happen again")

Run #590 shipped with five holes nobody saw until the owner opened it: no size chart (1F), no IS / LB daily series, no config
ids, a one-knob search (no 2E surface / 2F parallel coordinates) and 2B / 2C excursions measured on roll-adjusted prices.
Each piece is built by a different step, and three of them only ever ran as hand batches. This audit reads the PC store (no
Firestore reads) and lists, per run, every piece that is missing or broken, with the step that builds it.

    python tools/report_audit.py              # the newest 40 validated runs
    python tools/report_audit.py --look 80 --json
Exit 0 = clean, 1 = holes found.
"""
import argparse
import json
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import fs_mirror as F  # noqa: E402

SKIP_KEYS = {"pnl", "dd", "pf", "trades", "wr", "sharpe"}


def excursions_bad(mm):
    """True when 2B / 2C were measured against a shifted price: on honest data |MAE| <= MFE - MAE (the trade's own range),
    on roll-adjusted highs / lows both sit near the roll gap and |MAE| dwarfs the range."""
    try:
        mae, mfe = mm["mae"], mm["mfe"]
        if not mae:
            return False
        rng = statistics.median([abs(b - a) for a, b in zip(mae, mfe)]) or 1e-9
        return statistics.median([abs(a) for a in mae]) > 2.0 * rng
    except Exception:
        return False


def moving_knobs(doc):
    pts = doc.get("points") or []
    if len(pts) < 2:
        return []
    return [k for k in (pts[0] or {}) if k not in SKIP_KEYS and len({json.dumps(p.get(k)) for p in pts}) > 1]


def audit_run(con, rid, doc):
    holes = []
    has = lambda *names: any(F.get(con, "runs/%s/series/%s" % (rid, n)) for n in names)
    if not has("sizing"):
        gone = not os.path.exists(os.path.join(ROOT, "augur_strategies", str(doc.get("strategy") or "")))
        holes.append(("1F size chart" + (" (strategy file not on this PC)" if gone else ""),
                      "sizing_autofill / sizing_backfill", "known" if gone else "open"))
    if not has("is", "is_status"):
        holes.append(("IS daily series", "run_is_series --stretch is"))
    if not has("lb", "lb_status"):
        holes.append(("LB daily series", "run_is_series --stretch lb"))
    if not doc.get("config_ids"):
        holes.append(("config ids", "config_ids --write"))
    n = int(doc.get("n_evaluated") or 0)
    mk = moving_knobs(doc)
    if n > 1 and (len(doc.get("points") or []) < 6 or len(mk) < 2):
        holes.append(("thin landscape (%d configs, knobs moving: %s)" % (n, ",".join(mk) or "none"),
                      "re-run with two open knobs", "known"))   # the runner refuses these since v96.16; the page says why
    mm = doc.get("mae_mfe")
    if not mm:
        holes.append(("2B / 2C excursions missing", "re-run"))
    tried = ((doc.get("mae_mfe_fix") or {}).get("refused") or {})
    for fld, lab in (("mae_mfe", "whole run"), ("mae_mfe_wf", "WF"), ("mae_mfe_lb", "LB"), ("mae_mfe_is", "IS")):
        if (doc.get(fld) or {}).get("mae") and excursions_bad(doc[fld]):
            if fld in tried:   # mae_backfill could not reproduce the trades; the page flags the card
                holes.append(("2B / 2C %s on roll-adjusted prices, cannot be rebuilt" % lab, "re-run", "known"))
            else:
                holes.append(("2B / 2C %s on roll-adjusted prices" % lab, "mae_backfill"))
    v = doc.get("validate") or {}
    if not (v.get("lockbox") or {}).get("trades"):
        holes.append(("lockbox", "re-run"))
    return holes


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--look", type=int, default=40)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("runs", nargs="*")
    a = ap.parse_args(argv)
    con = F.connect()
    if a.runs:
        rows = [(r, F.get(con, "runs/%s" % r)) for r in a.runs]
    else:
        rows = F.ls(con, "runs", order_by="id", desc=True, limit=a.look * 2)
    out, seen = {}, 0
    for rid, doc in rows:
        if not doc or not (doc.get("validate") or {}).get("n_folds"):
            continue
        seen += 1
        if seen > a.look and not a.runs:
            break
        h = [x if len(x) == 3 else x + ("open",) for x in audit_run(con, str(rid), doc)]
        if h:
            out[str(rid)] = h
    # OPEN = a tool can fix it now (exit 1). KNOWN = the page already explains it and only a re-run fixes it (exit 0).
    opn = {r: [x for x in h if x[2] == "open"] for r, h in out.items()}
    opn = {r: h for r, h in opn.items() if h}
    kno = {r: [x for x in h if x[2] == "known"] for r, h in out.items()}
    kno = {r: h for r, h in kno.items() if h}
    if a.json:
        print(json.dumps({"checked": seen, "open": opn, "known": kno}))
    else:
        print("report audit: %d validated runs checked, %d with open holes, %d with known (re-run only) gaps"
              % (min(seen, a.look) if not a.runs else seen, len(opn), len(kno)))
        for rid, h in opn.items():
            print("  OPEN  #%s  %s" % (rid, " | ".join("%s -> %s" % x[:2] for x in h)))
        for rid, h in kno.items():
            print("  known #%s  %s" % (rid, " | ".join(x[0] for x in h)))
    return 1 if opn else 0


if __name__ == "__main__":
    sys.exit(main())
