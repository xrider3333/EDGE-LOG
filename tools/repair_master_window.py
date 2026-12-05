"""REPAIR A BAD STRETCH OF A FUTURES MASTER FROM THE NINJATRADER 10s CAPTURE.

WHY (2026-11-26). Every NQ master (NOADJ / ADJ / FADJ, RTH and ETH, 1m to 60m, plus the
legacy yahoo masters) carried a bad 2026-10-30 print: Yahoo's 1m NQ=F feed dropped
14:54-15:02 ET and then served a 15:03 bar with open 29562 (real ~28288) and the whole
hole's volume (25,641). The 14:53 bar was also partial (227 of 1,866 contracts). The 5m
bar at 15:00 inherited the 29562 open, which is the print NOISE trained on.

Re-pull, never hand-patch: the replacement bars are aggregated from the NT 10s capture
(C:\\EdgeLog\\ohlc\\NQ_10s.csv) with the same `aggregate()` the 1m backfill uses. Highs and
lows of the rebuilt minutes match the master to the tick on every clean neighbour.

For each file the bars touching the window are rebuilt at the file's own timeframe and
bucket anchor, and shifted by the file's own price offset (0 for NOADJ, the roll
adjustment for ADJ / FADJ). Before writing, the same rebuild is checked against the
file's CLEAN bars that day; a file that does not match there is refused.

Run:  python tools/repair_master_window.py --inst NQ --day 2026-10-30 \\
          --start 14:53 --end 15:03 [--write]        (dry run by default)
"""
import argparse
import glob
import os
import shutil
import sqlite3
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from backfill_1m_from_10s import aggregate  # noqa: E402
from augur_engine.master_write import write_master_csv  # noqa: E402

TZ = "America/New_York"
TF_SEC = {"1m": 60, "2m": 120, "5m": 300, "15m": 900, "30m": 1800, "60m": 3600}


def et_epoch(day, hhmm):
    return int(pd.Timestamp("%s %s" % (day, hhmm), tz=TZ).timestamp())


def resample(m1, sec, anchor):
    d = m1.copy()
    d["b"] = anchor + ((d["time"] - anchor) // sec) * sec
    out = d.groupby("b").agg(open=("open", "first"), high=("high", "max"),
                             low=("low", "min"), close=("close", "last"),
                             volume=("volume", "sum")).reset_index()
    return out.rename(columns={"b": "time"})


def repair_file(path, tf, m1_day, w0, w1, write, bak_tag):
    sec = TF_SEC[tf]
    df = pd.read_csv(path, low_memory=False)
    d0, d1 = int(m1_day["time"].min()), int(m1_day["time"].max())
    day = df[(df["time"] >= d0) & (df["time"] <= d1)]
    if day.empty:
        return "no rows that day"
    anchor = int(day["time"].iloc[0])
    built = resample(m1_day, sec, anchor)
    hit = built[(built["time"] + sec > w0) & (built["time"] <= w1)]
    clean = built[~built["time"].isin(hit["time"])]
    j = day.merge(clean, on="time", suffixes=("", "_b"))
    if len(j) < 5:
        return "REFUSED: only %d clean bars to check" % len(j)
    off = (j["close"] - j["close_b"]).median()
    ok = ((j["high"] - j["high_b"] - off).abs() < 0.01) & ((j["low"] - j["low_b"] - off).abs() < 0.01)
    if ok.mean() < 0.9:
        return "REFUSED: rebuild matches only %.0f%% of clean bars (offset %.2f)" % (100 * ok.mean(), off)
    new = hit.copy()
    for c in ("open", "high", "low", "close"):
        new[c] = new[c] + off
    old = df[df["time"].isin(new["time"])]
    for c in [c for c in df.columns if c not in new.columns]:
        fill = day[c].dropna()
        new[c] = fill.iloc[0] if len(fill) else None
    new = new[df.columns]
    # 12-04: an OFF-GRID bar inside the rebuilt span (the 15m RTH masters held a 15:03 bar beside the 15:00
    # one, carrying the false open) is covered by the rebuilt bars - drop it, or the bad print stays.
    span = (df["time"] >= int(new["time"].min())) & (df["time"] < int(new["time"].max()) + sec)
    offgrid = span & ((df["time"] - anchor) % sec != 0)
    out = pd.concat([df[~df["time"].isin(new["time"]) & ~offgrid], new]).sort_values("time")
    out = out.reset_index(drop=True)
    msg = "offset %+.2f, clean match %d/%d, bars replaced %d, added %d, off-grid dropped %d, rows %d -> %d" % (
        off, ok.sum(), len(j), len(old), len(new) - len(old), int(offgrid.sum()), len(df), len(out))
    if write:
        shutil.copy2(path, path + bak_tag)
        write_master_csv(out, path, allow_shrink=bool(offgrid.sum()),
                         shrink_reason="dropped %d off-grid bar(s) inside the rebuilt span" % int(offgrid.sum()))
    return msg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inst", default="NQ")
    ap.add_argument("--day")
    ap.add_argument("--start", help="first bad 1m bar, ET HH:MM")
    ap.add_argument("--end", help="last bad 1m bar, ET HH:MM")
    ap.add_argument("--one-side", choices=["before", "after"],
                    help="--fill: seam-check only this side (hole touches a session edge)")
    ap.add_argument("--fill", nargs=2, metavar=("FROM", "TO"),
                    help="insert-only fill of a hole, ET 'YYYY-MM-DD HH:MM' [FROM, TO)")
    ap.add_argument("--ten-sec", default=None,
                    help="10s capture; default C:\\EdgeLog\\ohlc\\<INST>_10s.csv (12-04: a fixed NQ default "
                         "wrote NQ prices into 19 ES masters - restored from backups the same hour)")
    ap.add_argument("--root", default=ROOT, help="checkout that holds augur_uploads + registry")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    if not a.ten_sec:
        a.ten_sec = os.path.join(r"C:\EdgeLog\ohlc", "%s_10s.csv" % a.inst)
    if os.path.basename(a.ten_sec).split("_")[0].upper() != a.inst.upper():
        sys.exit("--ten-sec %s is not a %s capture - refusing" % (a.ten_sec, a.inst))

    up = os.path.join(a.root, "augur_uploads")
    if a.fill:
        t0, t1 = (int(pd.Timestamp(x, tz=TZ).timestamp()) for x in a.fill)
        conn = sqlite3.connect(os.path.join(a.root, "optimizer_history.db"))
        reg = pd.read_sql("SELECT id, filename, name, timeframe, source, rows FROM csv_files "
                          "WHERE is_master=1 AND instrument=?", conn, params=(a.inst,))
        tag = ".bak-fill-%s" % a.fill[0][:10].replace("-", "")
        done = fill_hole(up, reg, pd.read_csv(a.ten_sec), t0, t1, a.write, tag, one_side=a.one_side)
        for mid, n in done:
            conn.execute("UPDATE csv_files SET rows=? WHERE id=?", (n, mid))
        conn.commit()
        conn.close()
        if not a.write:
            print("dry run: nothing written (add --write)")
        return
    w0, w1 = et_epoch(a.day, a.start), et_epoch(a.day, a.end)
    d10 = pd.read_csv(a.ten_sec)
    # 10s rows are stamped at bar END; keep the whole ET day for the clean-bar check
    lo, hi = et_epoch(a.day, "00:00"), et_epoch(a.day, "23:59") + 60
    m1 = aggregate(d10[(d10["time"] > lo) & (d10["time"] <= hi)])
    thin = m1[(m1["time"] >= w0) & (m1["time"] <= w1) & (m1["_n"] < 6)]
    if len(thin):
        sys.exit("10s capture is thin inside the window (%d partial minutes) - refusing" % len(thin))
    win = m1[(m1["time"] >= w0) & (m1["time"] <= w1)].drop(columns=["_n"])
    # INDEPENDENT check (12-04): the per-file "clean match" below compares the master with its OWN bars
    # outside the window, so it cannot see wrong data INSIDE it (it passed 100 pct with NQ bars in ES).
    # The 10s rebuild itself must match the instrument's 1m ETH master on the day's clean minutes.
    ref = pd.read_csv(os.path.join(up, "NOADJ_%s_1m_ETH.csv" % a.inst), usecols=["time", "high", "low"])
    ref = ref[(ref["time"] > lo) & (ref["time"] <= hi) & ((ref["time"] < w0) | (ref["time"] > w1))]
    jj = ref.merge(m1[["time", "high", "low"]], on="time", suffixes=("", "_b"))
    okr = ((jj["high"] - jj["high_b"]).abs() < 0.01) & ((jj["low"] - jj["low_b"]).abs() < 0.01)
    if len(jj) < 30 or okr.mean() < 0.9:
        sys.exit("10s rebuild matches NOADJ_%s_1m_ETH on only %d of %d clean minutes - wrong capture? refusing"
                 % (a.inst, int(okr.sum()), len(jj)))
    print("10s rebuild vs NOADJ_%s_1m_ETH clean minutes: %d/%d match" % (a.inst, int(okr.sum()), len(jj)))

    def patched_day(fname, rth=False):
        # the master's own 1m day with ONLY the bad minutes swapped for the 10s rebuild, so a
        # higher timeframe rebuilt from it matches the master's resampler bar for bar
        d = pd.read_csv(os.path.join(up, fname), usecols=["time", "open", "high", "low",
                                                           "close", "volume"])
        d = d[(d["time"] >= lo) & (d["time"] < hi) & ~d["time"].isin(win["time"])]
        d = d[(d["time"] < w0) | (d["time"] > w1)]
        w = win
        if rth:   # an RTH master only ever takes 09:30-16:00 ET minutes (board 226: overnight hole)
            w = win[(win["time"] >= et_epoch(a.day, "09:30")) & (win["time"] < et_epoch(a.day, "16:00"))]
        return pd.concat([d, w[d.columns]]).sort_values("time").reset_index(drop=True)

    bases = {"eth": patched_day("NOADJ_%s_1m_ETH.csv" % a.inst),
             "rth": patched_day("NOADJ_%s_1m_RTH.csv" % a.inst, rth=True)}

    conn = sqlite3.connect(os.path.join(a.root, "optimizer_history.db"))
    reg = pd.read_sql("SELECT id, filename, name, timeframe, source, rows FROM csv_files "
                      "WHERE is_master=1 AND instrument=?", conn, params=(a.inst,))
    tag = ".bak-repair-%s" % a.day.replace("-", "")
    for _, r in reg.iterrows():
        tf = r["timeframe"]
        if tf not in TF_SEC:
            continue
        path = None
        for cand in (r["filename"], r["name"]):
            if cand and os.path.exists(os.path.join(up, cand)):
                path = os.path.join(up, cand)
                break
        if not path:
            continue
        # the day's 1m base must cover the file's session; RTH files take only RTH minutes
        base = bases["rth" if str(r["source"]).endswith("rth") else "eth"]
        msg = repair_file(path, tf, base, w0, w1, a.write, tag)
        print("%-24s %-4s %s" % (os.path.basename(path), tf, msg))
        if a.write and msg.startswith("offset"):
            n = int(msg.rsplit("-> ", 1)[1])
            conn.execute("UPDATE csv_files SET rows=? WHERE id=?", (n, int(r["id"])))
    conn.commit()
    conn.close()
    if not a.write:
        print("\ndry run: nothing written (add --write)")



# ---- FILL MODE (board 226, 2026-12-02) -------------------------------------------------------
# A whole-day hole (NQ ETH masters stop 11-25 23:58 and resume 11-27 09:30 ET: Thanksgiving's
# Globex sessions never reached them) has no clean bars INSIDE the day to check against, so the
# check moves to the SEAMS: the 10s rebuild must match each master on the bars just before and
# just after the hole. Insert-only: a bar already in the file is never touched.
def fill_hole(up, reg, d10, t0, t1, write, tag, seam_s=3 * 3600, one_side=None):
    lo, hi = t0 - seam_s, t1 + seam_s
    m1 = aggregate(d10[(d10["time"] > lo) & (d10["time"] <= hi + 60)]).drop(columns=["_n"])
    m1 = m1[(m1["time"] >= lo) & (m1["time"] < hi)]
    hole = m1[(m1["time"] >= t0) & (m1["time"] < t1)]
    print("10s minutes in the hole: %d (%s .. %s ET)" % (
        len(hole), pd.to_datetime(hole["time"].min(), unit="s", utc=True).tz_convert(TZ),
        pd.to_datetime(hole["time"].max(), unit="s", utc=True).tz_convert(TZ)))
    out = []
    for _, r in reg.iterrows():
        tf = r["timeframe"]
        if tf not in TF_SEC:
            continue
        path = next((os.path.join(up, c) for c in (r["filename"], r["name"])
                     if c and os.path.exists(os.path.join(up, c))), None)
        if not path:
            continue
        sec = TF_SEC[tf]
        df = pd.read_csv(path, low_memory=False)
        near = df[(df["time"] >= lo) & (df["time"] < hi)]
        if near.empty:
            continue
        base = m1
        if str(r["source"]).endswith("rth"):
            et = pd.to_datetime(m1["time"], unit="s", utc=True).dt.tz_convert(TZ)
            mins = et.dt.hour * 60 + et.dt.minute
            base = m1[(mins >= 570) & (mins < 960) & (et.dt.weekday < 5)]
        anchor = int(near["time"].iloc[0])
        built = resample(base, sec, anchor)
        span_ok = (built["time"] >= t0) & (built["time"] + sec <= t1)
        new = built[span_ok & ~built["time"].isin(df["time"])]
        seam = near.merge(built[~span_ok], on="time", suffixes=("", "_b"))
        if len(seam) < 5:
            print("%-24s %-4s REFUSED: only %d seam bars" % (os.path.basename(path), tf, len(seam)))
            continue
        off = (seam["close"] - seam["close_b"]).median()
        ok = (((seam["high"] - seam["high_b"] - off).abs() < 0.01)
              & ((seam["low"] - seam["low_b"] - off).abs() < 0.01))
        before = (seam["time"] < t0).sum()
        # one_side: a hole that runs into a session open/close has bars on ONE side only
        # (06-19 Juneteenth ends at the 13:00 close); then that side must carry >= 20 bars.
        need_both = one_side is None
        side_n = before if one_side == "before" else (len(seam) - before)
        min_side = 20 if sec == 60 else 5
        if ok.mean() < 0.9 or (need_both and (before == 0 or before == len(seam))) or (
                not need_both and side_n < min_side):
            print("%-24s %-4s REFUSED: seam match %d/%d (both sides needed), offset %.2f"
                  % (os.path.basename(path), tf, ok.sum(), len(seam), off))
            continue
        new = new.copy()
        for c in ("open", "high", "low", "close"):
            new[c] = new[c] + off
        for c in [c for c in df.columns if c not in new.columns]:
            v = near[c].dropna()
            new[c] = v.iloc[-1] if len(v) else None
        new = new[df.columns]
        res = pd.concat([df, new]).sort_values("time").reset_index(drop=True)
        msg = "offset %+.2f, seam match %d/%d (before %d / after %d), rows added %d, %d -> %d" % (
            off, ok.sum(), len(seam), before, len(seam) - before, len(new), len(df), len(res))
        print("%-24s %-4s %s" % (os.path.basename(path), tf, msg))
        if write and len(new):
            shutil.copy2(path, path + tag)
            write_master_csv(res, path)
            out.append((int(r["id"]), len(res)))
    return out


if __name__ == "__main__":
    main()
