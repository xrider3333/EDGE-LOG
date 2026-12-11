r"""tools/run_rows_series.py -- one run's 1E ROWS as FULL DAILY SERIES (owner 12-11).

WHY (owner 12-11: "remove the 300pt limit ... i want to see proper equity on 482"). Every GATE / TILT / HYBRID / KEEL
row of a run is saved on the run doc as ONE 300-point stride sample of its curve (augur_engine/ml_gate.py,
downsample_curve cap=300) - the run doc has a 1 MiB cap and ~50 rows x ~5,000 trades do not fit. So RESULTS 1A could
only draw a picked row as a smooth 300-point line, while the champion (whose trade list is replayable) gets one point
per trading day. The points beyond 300 were never stored anywhere, so they are REPLAYED here - the champion book on
the run's own pinned window, then the same gate bake-off - and each row's full one-step-per-trade curve is summed by
exit day and written to a SIDE doc next to series/wf. The run doc is never touched.

NOTHING IS WRITTEN ON TRUST (the tools/backfill_lb_tails.py discipline, whose plan / reproduction helpers this reuses):
  * book      the replayed champion book must have the doc's trade count and (0.5 %) net;
  * ungated   the replayed ungated pre-lockbox and lockbox blocks must match the doc's;
  * each row  the replayed 300-point curve must equal the SAVED 300-point curve point for point (whole points, +-1
              for rounding), the full curve must end on the saved final value, and the daily series must sum to it.
              A row that fails is left out and named in `refused`; the others are still written.

TAPES (12-11, run 482): a master gets bars restored / spliced after a run, and then the champion book no longer has the
run's trade count (482: 4,906 trades on today's file, 4,902 saved). So the book is tried on today's master first and then
on every dated backup of it (newest first, the tools/run_trades_series.py list), or only on the files given with --tape;
the first tape whose book reproduces is the one the rows are rebuilt on, and it is named in the index doc.

DAILY: a trade is dated by its EXIT bar on the New York session day (ETH: an exit at or after 18:00 ET belongs to the
next session) - the run_trades_series convention. Values are POINTS at the run's own 1-contract unit, after the row's
own sizes (a tilt / hybrid / KEEL row trades more or less than one contract); the page multiplies by the run's
multiplier exactly as it does for the saved curves.

WHERE IT GOES
  local    C:/EdgeLog/run_series/<run>_rows.json   (always)
  --write  Firestore users/<uid>/runs/<run>/series/rows  {v, run, at, tool, unit, dates, keys: {key: {c, n, net}},
           refused: {key: why}} and rows_1 .. rows_k  {i, rows: {key: "v,v,,v,..."}}. Each row is ONE comma string
           aligned with `dates` (an empty slot = 0) so a doc stays far under Firestore's 40,000 index-entry cap.
  keys     candidates:<i> / tilts:<i> / hybrids:<i> = the row's index in the SAVED gate_validate array; keel.

    python tools/run_rows_series.py 482                 dry: replay, verify, write the local json only
    python tools/run_rows_series.py 482 --write         ...and publish to Firestore
    python tools/run_rows_series.py 482 --write --gated  wait for the close first (see below)

--gated (owner 12-02: no heavy python on the trading-day PC before 14:00 MST): on a weekday between 05:30 and 14:05
Denver time the tool sleeps - before anything heavy is imported - until 14:05, then runs.

Run it from the SHARED checkout (master registry + serviceAccount.json). Heavy: it re-walks every gate model - minutes
per run, after the close only. Never prints serviceAccount.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

TOOL = "tools/run_rows_series.py v1"
OUT_DIR = os.environ.get("EDGELOG_RUN_SERIES_DIR", r"C:\EdgeLog\run_series")
DOC_BUDGET = 200_000          # bytes of JSON per rows_k doc (Firestore cap 1 MiB)
TAPE_DIRS = (r"C:\EdgeLog\_research_cache", r"C:\EdgeLog\_anatomy_cache\prefill",
             r"C:\EdgeLog\manager\paperwb_1007")      # = tools/run_trades_series.TAPE_DIRS
PT_TOL = 1.0                  # saved curves are whole points: a replayed point may round the other way
ETH_ROLL_H = 18


def _say(*a):
    print(*a, flush=True)


def session_day(ts, eth=False):
    """New York session date of a bar time (tools/run_trades_series.session_day)."""
    import pandas as pd
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        t = t.tz_localize("US/Eastern")
    t = t.tz_convert("US/Eastern")
    d = t.normalize()
    if eth and t.hour >= ETH_ROLL_H:
        d = d + pd.Timedelta(days=1)
        while d.weekday() >= 5:
            d = d + pd.Timedelta(days=1)
    return d.strftime("%Y-%m-%d")


def same_curve(a, b, tol=PT_TOL):
    """Two saved-shape curves, point for point."""
    if not (isinstance(a, list) and isinstance(b, list)) or len(a) != len(b) or not a:
        return False
    try:
        return all(abs(float(x) - float(y)) <= tol for x, y in zip(a, b))
    except Exception:
        return False


APPROX_TOL = 0.10          # --nearest: a row's rebuilt end must sit within 10% of its saved end


def full_for(rows_full, kind, rebuilt_cum):
    """The full curve the engine handed out for one replayed row: by identity of its saved-shape list, else by value."""
    hit = [f for k, c, f in rows_full if k == kind and c is rebuilt_cum]
    if not hit:
        hit = [f for k, c, f in rows_full if k == kind and c == rebuilt_cum]
    return hit[0] if hit else None


def daily_points(full, exit_days):
    """{day: points}: the curve's step at each trade, summed by that trade's exit day."""
    acc, prev = {}, 0.0
    for v, d in zip(full, exit_days):
        st = float(v) - prev
        prev = float(v)
        if st:
            acc[d] = acc.get(d, 0.0) + st
    return acc


def verify_row(saved_row, rebuilt_row, rows_full, kind, exit_days, approx=False):
    """-> ({day: points}, None) or (None, why). approx (a --nearest rebuild): the replayed curve need not be the saved one point for
    point - it must end within APPROX_TOL of the saved curve's end, and the row is published as approximate."""
    s_eq = saved_row.get("equity") if isinstance(saved_row, dict) else None
    r_eq = rebuilt_row.get("equity") if isinstance(rebuilt_row, dict) else None
    s_cum = s_eq.get("cum") if isinstance(s_eq, dict) else None
    r_cum = r_eq.get("cum") if isinstance(r_eq, dict) else None
    if not isinstance(s_cum, list) or not s_cum:
        return None, "the saved row has no curve"
    if not isinstance(r_cum, list):
        return None, "the replay built no curve for this row"
    if approx:
        full = full_for(rows_full, kind, r_cum)
        if full is None:
            return None, "the engine handed out no full curve for this row"
        if len(full) != len(exit_days):
            return None, "full curve has %d steps, the book has %d trades" % (len(full), len(exit_days))
        gap = abs(float(full[-1]) - float(s_cum[-1]))
        if gap > APPROX_TOL * max(1.0, abs(float(s_cum[-1]))):
            return None, "approximate rebuild ends on %.1f, the saved curve on %.1f (more than %d%% apart)" % (
                float(full[-1]), float(s_cum[-1]), int(APPROX_TOL * 100))
        return daily_points(full, exit_days), None
    if not same_curve(s_cum, r_cum):
        n_bad = sum(1 for x, y in zip(s_cum, r_cum) if abs(float(x) - float(y)) > PT_TOL) if len(s_cum) == len(r_cum) else -1
        return None, ("the replayed 300-point curve is not the saved one (%s)"
                      % ("%d of %d points differ" % (n_bad, len(s_cum)) if n_bad >= 0 else
                         "%d points vs %d saved" % (len(r_cum), len(s_cum))))
    full = full_for(rows_full, kind, r_cum)
    if full is None:
        return None, "the engine handed out no full curve for this row"
    if len(full) != len(exit_days):
        return None, "full curve has %d steps, the book has %d trades" % (len(full), len(exit_days))
    if abs(float(full[-1]) - float(s_cum[-1])) > PT_TOL:
        return None, "full curve ends on %.1f, the saved curve on %.1f" % (float(full[-1]), float(s_cum[-1]))
    days = daily_points(full, exit_days)
    if abs(sum(days.values()) - float(full[-1])) > 0.01:
        return None, "daily series does not sum to the curve"
    return days, None


def enc_row(days, dates):
    """One comma string aligned with `dates`; an empty slot is a zero day. 2 decimals, trailing zeros trimmed."""
    out = []
    for d in dates:
        v = days.get(d)
        if not v or abs(v) < 0.005:
            out.append("")
        else:
            out.append(("%.2f" % v).rstrip("0").rstrip("."))
    return ",".join(out)


def build_docs(run_id, rows, refused, dates, meta):
    """-> [(doc_id, body)]: 'rows' (index) + rows_1..rows_k (row strings, <= DOC_BUDGET each)."""
    chunks, cur, size, keys = [], {}, 0, {}
    for key, days in rows.items():
        s = enc_row(days, dates)
        if cur and size + len(s) > DOC_BUDGET:
            chunks.append(cur)
            cur, size = {}, 0
        cur[key] = s
        size += len(s) + len(key) + 8
        keys[key] = {"c": len(chunks) + 1, "n": sum(1 for v in days.values() if abs(v) >= 0.005),
                     "net": round(sum(days.values()), 2)}
    if cur:
        chunks.append(cur)
    head = dict(meta, v=1, run=str(run_id), tool=TOOL, unit="pts", dates=",".join(dates), keys=keys,
                refused=refused, chunks=len(chunks),
                at=dt.datetime.now(dt.timezone.utc).isoformat())
    return [("rows", head)] + [("rows_%d" % (i + 1), {"run": str(run_id), "i": i + 1, "rows": c})
                               for i, c in enumerate(chunks)]


def candidate_tapes(master, explicit=None):
    """Today's master, then every dated backup carrying its file name, newest first; or only the files given."""
    import glob
    import augur_engine.data as _data
    if explicit:
        return [("given", p) for p in explicit]
    out = [("today", os.path.join(_data.UPLOADS, master["filename"]))]
    stem = os.path.splitext(master["filename"])[0]
    seen, found = set(), []
    for d in TAPE_DIRS:
        for p in glob.glob(os.path.join(d, "**", stem + "*.csv"), recursive=True):
            rp = os.path.normcase(os.path.abspath(p))
            if rp not in seen:
                seen.add(rp)
                found.append(p)
    found.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return out + [("backup", p) for p in found]


def replay(plan, log=_say, tapes=None, nearest=False):
    """The champion book and the gate bake-off on the pinned window, with the full curves. -> (gv, full_out, exit_days)."""
    import backfill_lb_tails as B
    from augur_engine.data import find_master, load_master_arrays
    from augur_engine.engine import run_backtest
    from augur_engine.ml_gate import gate_validate
    master = find_master(plan["instrument"], plan["timeframe"], plan["session"], plan["source"])
    if master is None:
        raise B.ReplaySkip("no master for %s %s %s %s (the master registry lives in the shared checkout)"
                           % (plan["instrument"], plan["timeframe"], plan["session"], plan["source"]))
    arr = trades = None
    best = None                                           # --nearest: the closest price file seen (trade count first, then net)
    for kind, path in candidate_tapes(master, tapes):
        try:
            a2 = load_master_arrays(dict(master, filename=os.path.abspath(path)),
                                    date_from=plan["date_from"], date_to=plan["date_to"])
            res = run_backtest(plan["strategy"], arrays=a2, params=plan["params"],
                               cost_pts=plan["cost_pts"], return_trades=True)
        except Exception as e:
            log("  tape %s %s: %s: %s" % (kind, path, type(e).__name__, str(e)[:120]))
            continue
        t2 = list((res or {}).get("trades") or [])
        ok, msg = B.check_trade_book(plan, t2)
        log("  tape %s %s: %s%s" % (kind, path, msg, "" if ok else "  <- MISMATCH"))
        if ok:
            arr, trades = a2, t2
            plan["tape"] = None if kind == "today" else os.path.abspath(path)
            break
        if nearest and t2:
            net = float(sum(float(t[2]) for t in t2 if len(t) >= 3))
            score = (abs(len(t2) - int(plan["expect_n"])), abs(net - float(plan["expect_net"])))
            if best is None or score < best[0]:
                best = (score, a2, t2, kind, path, net)
    if arr is None and nearest and best is not None:
        _sc, arr, trades, kind, path, net = best
        plan["tape"] = None if kind == "today" else os.path.abspath(path)
        plan["approx"] = {"trades": [len(trades), int(plan["expect_n"])], "net": [round(net, 1), round(float(plan["expect_net"]), 1)]}
        log("  NEAREST (owner 12-11): no price file reproduces the book exactly - using %s (%d vs %d trades, net %.1f vs %.1f pts); every row is written as APPROXIMATE"
            % (path, len(trades), int(plan["expect_n"]), net, float(plan["expect_net"])))
    if arr is None:
        raise B.ReplaySkip("the champion book does not reproduce on today's master or any backup of it")
    full_out = {}
    gv = gate_validate(arr, trades, full_out=full_out, **plan["kwargs"])
    idx = arr["index"]
    nb = len(idx)
    eth = plan["session"] == "eth"
    exit_days = [session_day(idx[min(int(x), nb - 1)], eth) for _e, x in (full_out.get("T") or [])]
    return gv, full_out, exit_days


def build(doc, run_id, log=_say, replay_fn=None, tapes=None, nearest=False):
    """-> (docs, summary) ; raises backfill_lb_tails.ReplaySkip when the run cannot be replayed faithfully."""
    import backfill_lb_tails as B
    plan, why = B.rebuild_plan(doc)
    if plan is None:
        raise B.ReplaySkip(why)
    saved = doc["gate_validate"]
    gv, full_out, exit_days = replay_fn(plan, log) if replay_fn else replay(plan, log, tapes, nearest)
    approx = bool(plan.get("approx"))
    ok, lines = B.check_reproduction(saved, gv)
    for ln in lines:
        log("  " + ln)
    if not ok and not approx:
        raise B.ReplaySkip("the ungated blocks do not reproduce")
    rows_full = full_out.get("rows") or []
    rows, refused = {}, {}
    for kind in B.ROW_KINDS:
        s_rows = saved.get(kind) if isinstance(saved.get(kind), list) else []
        r_rows = gv.get(kind) if isinstance(gv.get(kind), list) else []
        r_map = {}
        for r in r_rows:
            r_map.setdefault(B.row_key(kind, r), []).append(r)
        for i, s in enumerate(s_rows):
            key = "%s:%d" % (kind, i)
            twins = r_map.get(B.row_key(kind, s)) or []
            if B.row_key(kind, s) is None or len(twins) != 1:
                refused[key] = "no single replayed twin for this row"
                continue
            days, why = verify_row(s, twins[0], rows_full, kind, exit_days, approx)
            if days is None:
                refused[key] = why
            else:
                rows[key] = days
    sk, rk = saved.get("keel"), gv.get("keel")
    if isinstance(sk, dict) and not sk.get("error") and isinstance(sk.get("equity"), dict):
        days, why = verify_row(sk, rk if isinstance(rk, dict) else {}, rows_full, "keel", exit_days, approx)
        if days is None:
            refused["keel"] = why
        else:
            rows["keel"] = days
    dates = sorted(set(exit_days))
    meta = {"trades": len(exit_days), "window": [plan["date_from"], plan["date_to"]],
            "multiplier": plan["multiplier"], "tape": plan.get("tape")}
    if approx:
        meta["approx"] = plan["approx"]
    docs = build_docs(run_id, rows, refused, dates, meta)
    return docs, {"built": len(rows), "refused": refused, "days": len(dates), "trades": len(exit_days)}


def publish(db, run_id, docs, log=_say):
    import backfill_lb_tails as B
    col = B._run_ref(db, run_id).collection("series")
    for doc_id, body in docs[1:]:
        col.document(doc_id).set(body)
    col.document(docs[0][0]).set(docs[0][1])          # the index last: a reader never sees it before its chunks
    log("  published users/<uid>/runs/%s/series/{%s}" % (run_id, ",".join(d for d, _ in docs)))


def one(db, run_id, write=False, log=_say, tapes=None, nearest=False):
    import backfill_lb_tails as B
    snap = B._run_ref(db, run_id).get()
    if not snap.exists:
        log("run %s: no such run doc" % run_id)
        return False
    doc = snap.to_dict()
    log("run %s: replaying ..." % run_id)
    try:
        docs, summ = build(doc, run_id, log, tapes=tapes, nearest=nearest)
    except B.ReplaySkip as e:
        log("run %s: REFUSED - %s" % (run_id, e))
        return False
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, "%s_rows.json" % run_id)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({d: b for d, b in docs}, fh, separators=(",", ":"))
    log("run %s: %d rows built, %d refused, %d days, %d trades -> %s (%d docs, %d bytes)"
        % (run_id, summ["built"], len(summ["refused"]), summ["days"], summ["trades"], path, len(docs),
           sum(len(json.dumps(b, separators=(",", ":"))) for _d, b in docs)))
    for k, why in summ["refused"].items():
        log("    refused %s: %s" % (k, why))
    if write and summ["built"]:
        publish(db, run_id, docs, log)
    elif write:
        log("run %s: nothing verified - nothing written" % run_id)
    return summ["built"] > 0


def wait_for_close(log=_say, now=None, sleep=None):
    """Sleep until 14:05 Denver on a weekday morning / session (05:30-14:05). Stdlib only. -> seconds slept."""
    import time
    import zoneinfo
    tz = zoneinfo.ZoneInfo("America/Denver")
    n = now or dt.datetime.now(tz)
    if n.weekday() >= 5:
        return 0
    lo = n.replace(hour=5, minute=30, second=0, microsecond=0)
    hi = n.replace(hour=14, minute=5, second=0, microsecond=0)
    if not (lo <= n < hi):
        return 0
    secs = int((hi - n).total_seconds()) + 1
    log("gated: trading day - sleeping %d min until 14:05 Denver" % (secs // 60))
    (sleep or time.sleep)(secs)
    return secs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--gated", action="store_true")
    ap.add_argument("--tape", action="append", help="try ONLY this price file (repeatable), in the order given")
    ap.add_argument("--nearest", action="store_true",
                    help="owner 12-11: when no price file reproduces the book exactly, rebuild on the closest one and publish every row as approximate")
    a = ap.parse_args(argv)
    if a.gated:
        wait_for_close()
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import backfill_lb_tails as B
    db = B._db()
    ok = True
    for rid in a.runs:
        try:
            ok = one(db, rid, write=a.write, tapes=a.tape, nearest=a.nearest) and ok
        except Exception as e:                       # one run never takes the batch down
            ok = False
            _say("run %s: FAILED - %s: %s" % (rid, type(e).__name__, e))
    _say("ROWSDONE ok=%s" % ok)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
