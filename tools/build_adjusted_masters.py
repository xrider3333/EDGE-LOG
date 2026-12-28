"""BUILD ROLL-CORRECTED NQ AND ES MASTERS, BESIDE THE NO-ADJUST ONES.

WHY (owner GO on ROLL_AUDIT.md decision 13, 2026-09-26). Every NQ/ES master we own is
NON-ADJUSTED: each quarterly contract change leaves a step in the price that is not a price
move. ROLL_AUDIT measured what that costs - a strategy holding across one books the step as
profit, its stops fire on it, and any indicator reading over it sees a range that never
traded. These new masters remove the steps using the committed roll table, so a re-validation
can be run on corrected data and compared against the run it is replacing.

NOTHING EXISTING IS TOUCHED. Every output is a NEW file with a NEW registry row. No master a
live or paper leg reads is modified, renamed or re-registered, and the no-adjust series stay
exactly as they are - they are still the right data for anything that wants the real tradeable
price of the front contract.

WHAT GETS BUILT, AND WHY TWO FAMILIES.
  ADJ_*  (source db_adj_<session>)  - back-adjusted. The newest segment keeps its real
         prices and history is shifted to match, so a price difference between any two bars
         is a real difference. This is the set for anything that HOLDS across a roll:
         ENGU-Q, TTM, ORB, and the books built from them.
  FADJ_* (source db_fadj_<session>) - forward-adjusted. The OLDEST segment keeps its real
         prices instead. Identical bar-to-bar differences, different absolute levels. This is
         for rules and model features keyed to a level learned from history, because
         back-adjusting moves sixteen years of history under them (ROLL_AUDIT 6.5). Built only
         for the four masters the level-based consumers actually read, listed in FADJ_ONLY
         below - building it for everything would double the Library for no reader.

MIXED BARS ARE MARKED IN THE FILE ITSELF. Twice in 2026 a switch happened INSIDE a bar, so
that bar's open is one contract and its close is another, and its high and low are a blend
that cannot be recovered. Those bars are rebuilt as a body with no wick (high and low equal
the max and min of the adjusted open and close) and carry `synthetic=1` plus
`source=roll_synthetic`, so a reader can find and exclude them without consulting a document.
`augur_engine/rolls.py` `guard_masks` exposes the same information as a no-fill mask.

THE FOUR 2026 OFFSETS ARE ESTIMATES. They were measured against the other root and against
the NinjaTrader capture, not against the raw feed, which stops 2026-06-07. This was raised as
a blocker before the work started and the owner said go, so the uncertainty is carried in the
data: the roll table marks them `status=estimated` with a range, the provenance JSON on every
master built here records how many estimated switches it contains, and this script prints it.
Replacing them with measured values needs a Databento re-pull for 2026-06..09
(docs/DATA_TAIL_2026.md). Do not quote a result spanning one of them as if it were measured.

WHAT THIS DOES NOT DO. It does not fill the 2026 summer holes in the 1-minute masters - that
is a separate decision with its own tradeoff (a different feed that disagrees with ours on 2
to 8 percent of prices; docs/DATA_TAIL_2026.md), and it is not mixed into this build so that
an ADJ master is exactly its no-adjust twin plus the table offsets and nothing else. That
property is what makes a before-and-after comparison meaningful.

    python tools/build_adjusted_masters.py                 # dry run: what would be built
    python tools/build_adjusted_masters.py --apply
    python tools/build_adjusted_masters.py --apply --only NOADJ_NQ_1m_ETH.csv
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from augur_engine import rolls  # noqa: E402
from augur_engine.master_write import write_master_csv  # noqa: E402
from augur_engine.registry_write import registry_write  # noqa: E402

def table_fingerprint(root):
    """A short hash of the roll table this master would be built from.

    WHY (2026-09-28). The table is not frozen: the September 2026 NQ offset moved from an
    estimated 295.00 to a measured 296.50 the day it was measured against the NinjaTrader
    capture, and December's switch will be appended the evening it happens. A master built
    from an older table is not wrong so much as STALE, and nothing on disk said which version
    produced it - so a re-validation could be compared against a run built on different
    numbers without anyone noticing. Recording the fingerprint makes that detectable;
    `--verify` reports it.

    Only the fields that actually change the OUTPUT are hashed: which switches are real, when
    they happen, and by how much. A re-worded note, a tightened confidence interval or a
    status upgraded from `estimated` to `measured` does not alter a single bar, so it must not
    mark every master stale - otherwise the check cries wolf and stops being read.
    """
    import csv as _csv
    p = os.path.join(ROOT, "tools", "data", "rolls_%s.csv" % root)
    try:
        with open(p, encoding="utf-8") as fh:
            rows = [(r["switch_sec"], r["kind"], r["offset_pts"])
                    for r in _csv.DictReader(fh) if r["kind"] != "not_a_roll"]
        rows.sort()
        payload = ";".join("%s,%s,%s" % r for r in rows)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]
    except Exception:
        return ""


DEFAULT_UP = os.path.join(ROOT, "augur_uploads")
DEFAULT_DB = os.path.join(ROOT, "optimizer_history.db")

TF_SECONDS = {"1m": 60, "2m": 120, "5m": 300, "15m": 900, "30m": 1800, "60m": 3600}

# The masters a level-based consumer reads, so they also get a forward-adjusted twin:
# KEEL and the NinjaTrader gate read NQ 5m, and the ENGU-Q ER gate reads the 1m 24h series.
FADJ_ONLY = {"NOADJ_NQ_5m_RTH.csv", "NOADJ_NQ_5m_ETH.csv",
             "NOADJ_NQ_1m_ETH.csv", "NOADJ_ES_1m_ETH.csv"}


def noadj_masters(conn, roots=("NQ", "ES")):
    """Every registered no-adjust master for these roots (default NQ/ES), as registry rows."""
    q = ("SELECT id,name,filename,instrument,timeframe,session,source,rows "
         "FROM csv_files WHERE is_master=1 AND source LIKE 'db_noadj%' "
         "AND instrument IN (" + ",".join("?" * len(roots)) + ") ORDER BY filename")
    return [dict(zip(("id", "name", "filename", "instrument", "timeframe",
                      "session", "source", "rows"), r)) for r in conn.execute(q, tuple(roots))]


def out_name(src_filename, method):
    """ADJ_NQ_1m_ETH.csv / FADJ_NQ_1m_ETH.csv from NOADJ_NQ_1m_ETH.csv.

    Deliberately a readable name rather than a random master_<hex>.csv: these are reference
    data a person will look for on disk, and the no-adjust masters they mirror are named the
    same way.
    """
    stem = src_filename[len("NOADJ_"):] if src_filename.startswith("NOADJ_") else src_filename
    return ("ADJ_" if method == "back" else "FADJ_") + stem


def build_one(src_path, root, timeframe, method):
    """Read a no-adjust master, apply the roll table, return (frame, stats)."""
    d = pd.read_csv(src_path)
    t = d["time"].values.astype("int64")
    tf = TF_SECONDS[timeframe]
    o, h, l, c = (d[k].values.astype("float64") for k in ("open", "high", "low", "close"))
    fn = rolls.back_adjust if method == "back" else rolls.forward_adjust
    ao, ah, al, ac, info = fn(t, o, h, l, c, root, tf)

    out = pd.DataFrame({"time": t, "open": ao, "high": ah, "low": al, "close": ac,
                        "volume": d["volume"].values})
    syn = info["synthetic"].astype(bool)
    # keep the original row provenance, but say plainly where a bar was rebuilt
    src_col = d["source"].astype(str).values if "source" in d.columns else np.array(["existing"] * len(d))
    src_col = src_col.copy()
    src_col[syn] = "roll_synthetic"
    out["source"] = src_col
    out["synthetic"] = syn.astype(int)

    # Two different questions, both worth recording. `estimated_in_series` is how many
    # estimated switches fall inside this master's own bars. `levels_rest_on_estimate` is
    # whether the SHIFT applied to it contains an estimate at all - true for every
    # back-adjusted master, because back-adjusting leans on every later switch, including the
    # 2026 ones. A reader who only sees the first number would wrongly think a pre-2026 window
    # is fully measured.
    n_est = sum(1 for r in info["switch_rows"] if r["status"] != "exact")
    stats = dict(rows=len(out), switches=info["n_switches_total"], synthetic=int(syn.sum()),
                 estimated=n_est, in_series_switches=info["n_switches"],
                 levels_rest_on_estimate=bool(info["levels_rest_on_estimate"]),
                 method=info["method"],
                 shift_oldest=float(info["shift_close"][0]) if len(out) else 0.0,
                 shift_newest=float(info["shift_close"][-1]) if len(out) else 0.0,
                 first_et=_et(t[0]) if len(t) else "", last_et=_et(t[-1]) if len(t) else "")
    return out, stats


def _et(sec):
    return str(pd.to_datetime(int(sec), unit="s", utc=True)
               .tz_convert("US/Eastern").strftime("%Y-%m-%d %H:%M"))


def register(conn, filename, src, frame, stats, method):
    """Insert or update this adjusted master's registry row. Never touches the source row."""
    sess = str(src["session"] or "").lower()
    source = ("db_adj_" if method == "back" else "db_fadj_") + (sess or "eth")
    label = "back-adjusted" if method == "back" else "forward-adjusted"
    name = "%s %s %s - %s" % (src["instrument"], src["timeframe"], sess.upper(), label)
    d_from = str(pd.to_datetime(int(frame["time"].min()), unit="s", utc=True)
                 .tz_convert("US/Eastern").date())
    d_to = str(pd.to_datetime(int(frame["time"].max()), unit="s", utc=True)
               .tz_convert("US/Eastern").date())
    prov = json.dumps(dict(
        source=source, built_at=dt.datetime.now().strftime("%Y-%m-%dT%H:%M"),
        built_by="tools/build_adjusted_masters.py",
        derived_from=src["filename"], method=method,
        roll_table="tools/data/rolls_%s.csv" % src["instrument"],
        roll_table_sha=table_fingerprint(src["instrument"]),
        switches_applied=stats["switches"], estimated_switches=stats["estimated"],
        switches_inside_this_span=stats["in_series_switches"],
        levels_rest_on_estimate=stats["levels_rest_on_estimate"],
        synthetic_bars=stats["synthetic"], total_rows=stats["rows"],
        shift_at_oldest_bar=stats["shift_oldest"], shift_at_newest_bar=stats["shift_newest"],
        caveat=("%d of the switches applied carry an ESTIMATED offset (the 2026 tail; the raw "
                "feed stops 2026-06-07)%s. See docs/ROLL_ADJUSTED_MASTERS.md and "
                "docs/DATA_TAIL_2026.md."
                % (stats["estimated"],
                   ", and because back-adjusting leans on every later switch, the price LEVELS "
                   "of this master's WHOLE history rest on them - not just its 2026 bars"
                   if stats["levels_rest_on_estimate"] and method == "back" else ""))
               if stats["estimated"] else "",
        source_csv_ids=[]))
    row = conn.execute("SELECT id FROM csv_files WHERE filename=?", (filename,)).fetchone()
    if row:
        conn.execute("UPDATE csv_files SET name=?,instrument=?,rows=?,date_from=?,date_to=?,"
                     "timeframe=?,is_master=1,source=?,provenance=?,session=? WHERE id=?",
                     (name, src["instrument"], stats["rows"], d_from, d_to,
                      src["timeframe"], source, prov, sess, row[0]))
        return "updated", row[0]
    cur = conn.execute(
        "INSERT INTO csv_files (name,filename,instrument,rows,date_from,date_to,created_at,"
        "timeframe,is_master,source,provenance,session) VALUES (?,?,?,?,?,?,?,?,1,?,?,?)",
        (name, filename, src["instrument"], stats["rows"], d_from, d_to,
         dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), src["timeframe"], source, prov, sess))
    return "inserted", cur.lastrowid


def write_atomic(path, frame):
    """Write beside the target and rename over it.

    Five runner processes read these files continuously and the refresh runs on its own
    thread, so an in-place write can be read half-finished - a backtest on a truncated master
    does not crash, it quietly answers on less data. Same reasoning as save_master_csv.
    """
    # The row guard matters here too: an adjusted master is rebuilt from its no-adjust
    # parent, so a damaged parent would otherwise shrink the twin silently and destroy
    # the one intact copy the damage could have been repaired from.
    write_master_csv(frame, path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="write the files and register them")
    ap.add_argument("--verify", action="store_true",
                    help="report which registered adjusted masters were built from an older "
                         "roll table than the one on disk now; writes nothing")
    ap.add_argument("--reregister-only", action="store_true",
                    help="refresh the registry rows from the files already on disk, without "
                         "rewriting 1.7 GB of CSV - for a provenance-only change")
    ap.add_argument("--only", default="", help="comma list of source filenames to do")
    ap.add_argument("--no-refresh", action="store_true",
                    help="do NOT top up the no-adjust parents first - re-derive from the files "
                         "exactly as they sit on disk (hand runs, and anything offline)")
    ap.add_argument("--roots", default="NQ,ES", help="comma list of roots (default NQ,ES); RTY/ZN/YM have no Yahoo top-up, pass --no-refresh")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--uploads", default=DEFAULT_UP)
    a = ap.parse_args()

    # The five runner processes poll this same sqlite file continuously, so a plain connect
    # loses the write lock and the build dies partway through with "database is locked" - which
    # is exactly what happened on the first re-registration attempt. A busy timeout waits for
    # the runner's short reads instead of giving up.
    conn = sqlite3.connect(a.db, timeout=120)
    conn.execute("PRAGMA busy_timeout = 120000")

    if a.verify:
        stale = 0
        rows = conn.execute(
            "SELECT filename,instrument,provenance FROM csv_files WHERE is_master=1 AND "
            "(source LIKE 'db_adj%' OR source LIKE 'db_fadj%') ORDER BY filename").fetchall()
        for fn, inst, prov in rows:
            try:
                built = (json.loads(prov or "{}") or {}).get("roll_table_sha", "")
            except Exception:
                built = ""
            now = table_fingerprint(inst)
            ok = bool(built) and built == now
            if not ok:
                stale += 1
            print("%-24s built from %-14s table now %-14s %s"
                  % (fn, built or "(not recorded)", now, "ok" if ok else "STALE"))
        print()
        print("%d of %d adjusted masters are stale against the current roll table."
              % (stale, len(rows)))
        if stale:
            print("Rebuild with --apply when it suits; results from a stale master are still "
                  "self-consistent, they just do not match the table on disk.")
        conn.close()
        return 1 if stale else 0
    # REFRESH THE PARENTS FIRST (MANAGER GO 2026-10-08). A twin is a faithful snapshot of its
    #   parent, so building before the day's refresh pinned a tail the feed had not finished
    #   reporting: ADJ_NQ_5m_RTH carried 10-07 15:55 at volume 2,645 against the true 14,755 -
    #   one bar out of 322,426, and the only one that disagreed. The refresh now corrects a
    #   bounded recent window (RESTATE_WINDOW_S), so running it here is what makes this work;
    #   before that change it could only append and this call would have changed nothing.
    #   Best-effort on purpose: a twin built from a slightly stale parent is exactly today's
    #   behaviour, so a refresh failure must not stop the build and make things worse.
    if a.apply and not a.no_refresh:
        try:
            import refresh_noadj_yahoo
            print("topping up the no-adjust parents before the build ...")
            refresh_noadj_yahoo.main()
        except Exception as _re:
            print("  parent refresh FAILED (%s: %s) - building from the parents as they stand; "
                  "the newest bar of each twin may be provisional"
                  % (type(_re).__name__, str(_re)[:120]))
    want = {x.strip() for x in a.only.split(",") if x.strip()}
    srcs = [m for m in noadj_masters(conn, [x.strip().upper() for x in a.roots.split(",") if x.strip()]) if not want or m["filename"] in want]
    if not srcs:
        print("no no-adjust NQ/ES masters found (registry %s)" % a.db)
        return 1

    total_est = 0
    failures = []          # (filename, reason) - reported at the end AND in the exit code
    for src in srcs:
        tf = src["timeframe"]
        if tf not in TF_SECONDS:
            print("%-24s SKIP - no bar length known for timeframe %r" % (src["filename"], tf))
            continue
        spath = os.path.join(a.uploads, src["filename"])
        if not os.path.exists(spath):
            print("%-24s SKIP - file missing" % src["filename"])
            continue
        methods = ["back"] + (["forward"] if src["filename"] in FADJ_ONLY else [])
        for method in methods:
            fn = out_name(src["filename"], method)
            frame, st = build_one(spath, src["instrument"], tf, method)
            total_est = max(total_est, st["estimated"])
            print("%-24s -> %-24s %s rows, %d switches (%d ESTIMATED), %d synthetic bar(s)"
                  % (src["filename"], fn, format(st["rows"], ","), st["switches"],
                     st["estimated"], st["synthetic"]))
            print("     %s adjust: oldest bar shifted %+.2f, newest %+.2f, span %s .. %s"
                  % (st["method"], st["shift_oldest"], st["shift_newest"],
                     st["first_et"], st["last_et"]))
            if not (a.apply or a.reregister_only):
                continue
            if a.reregister_only:
                if not os.path.exists(os.path.join(a.uploads, fn)):
                    print("     SKIP - %s is not on disk, nothing to re-register" % fn)
                    continue
            else:
                # ONE REFUSED OR LOCKED WRITE MUST NOT SKIP THE OTHER 18 (MANAGER review
                # 2026-09-30, finding 1). os.replace onto a master another process has
                # open raises PermissionError, and the write guard raises MasterShrank
                # when a parent legitimately shrank. Either used to kill the loop at the
                # first casualty - and because the '-> ADJ_' line above is printed BEFORE
                # the write, the log still read like success. Report on STDOUT (stderr is
                # thrown away by the caller), carry on, and exit non-zero at the end.
                try:
                    write_atomic(os.path.join(a.uploads, fn), frame)
                except Exception as _we:
                    failures.append((fn, "%s: %s" % (type(_we).__name__, _we)))
                    print("     FAILED %s - %s: %s. Carrying on with the next master."
                          % (fn, type(_we).__name__, _we))
                    continue
            got = []
            if not registry_write(conn, lambda c: got.append(register(c, fn, src, frame, st, method)), fn):
                failures.append((fn, "file written, registry row NOT updated - database is locked"))
                continue
            what, rid = got[-1]
            print("     %s, %s in the registry as id %s"
                  % ("re-registered" if a.reregister_only else "written", what, rid))
    conn.close()
    if failures:
        print("\n%d master(s) were NOT written or registered:" % len(failures))
        for fn, why in failures:
            print("   %s - %s" % (fn, why))
    if total_est:
        print("\nNOTE: %d of the switches applied carry an ESTIMATED offset (the 2026 tail - "
              "the raw feed stops 2026-06-07). A result that spans one is not measured data; "
              "see docs/ROLL_ADJUSTED_MASTERS.md." % total_est)
    if not (a.apply or a.reregister_only):
        print("\nDry run - nothing written. Re-run with --apply.")
    # A caller that only reads stdout lines cannot tell a partial build from a whole one,
    # so the exit code has to say. The nightly refresh keys its day marker on this.
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
