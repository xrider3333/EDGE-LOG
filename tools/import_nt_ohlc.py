# import_nt_ohlc.py — pull NinjaTrader OHLC+order-flow exports
# (C:\EdgeLog\ohlc\*.csv, written by the EdgeLogOHLCExport indicator) into the
# AUGUR library as masters tagged 'nt_noadj_<session>', PRESERVING the order-flow
# columns (delta/buy_vol/sell_vol/tick_count/rt) that the generic TradingView
# watch-folder ingest would silently drop.
#
# Mirrors the refresh_noadj_yahoo.py pattern: talks to optimizer_history.db +
# augur_uploads directly via sqlite3/pandas — it does NOT import the Streamlit app.
# Idempotent + additive: re-running EXTENDS the matching master (dedupe by time,
# existing rows win on overlap - except a no-split row loses to a back-filled row
# with the buy/sell split, see merge_prefer_split).
#
# Run:  python tools/import_nt_ohlc.py
import os, sys, sqlite3, glob, uuid, re, json
from datetime import datetime
import pandas as pd

ROOT    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from augur_engine.data_quality import structural_report   # per-pull gate (stack pill 2.2)
UP      = os.path.join(ROOT, "augur_uploads")
DB      = os.path.join(ROOT, "optimizer_history.db")

from augur_engine.master_write import write_master_csv  # noqa: E402
from augur_engine import false_bar  # noqa: E402
from tools import repair_10s_from_replay as RP  # noqa: E402
SRC_DIR = os.environ.get("EDGELOG_NT_OHLC", r"C:\EdgeLog\ohlc")
# Board 336 (owner OK 12-23): the 1-second capture. The AddOn writes <ROOT>_1s.csv here; it stays a RAW file the chart
# reads one day at a time (api/bars.py raw_1s_master). It is never registered as a master, or every 10 s rule would
# cover it. The importer only runs the false-bar guard over its newest rows.
RAW_1S_DIRS = [d for d in os.environ.get("EDGELOG_NT_1S", r"C:\EdgeLog\ohlc_addon").split(os.pathsep) if d]
RAW_1S_TAIL_BYTES = 6 << 20      # ~100k rows, about two sessions: the importer runs every 15 minutes
LOG     = os.path.join(os.path.dirname(os.path.abspath(__file__)), "import_nt_ohlc.log")


def log(msg):
    """Print AND append to import_nt_ohlc.log (so the scheduled task is debuggable
    even when run windowless via pythonw)."""
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line)
    try:
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def _root(fn):
    m = re.match(r"([A-Za-z]+)_", os.path.basename(fn))
    return m.group(1).upper() if m else ""


def _tf(fn):
    m = re.search(r"_(\d+)\s*([smhdSMHD])", os.path.basename(fn))
    return (m.group(1) + m.group(2).lower()) if m else ""


def _stamp_shift_secs(tf):
    """Seconds to subtract from a NinjaTrader export stamp to reach the bar's START.

    NinjaTrader stamps EVERY exported bar at its END: the row stamped 09:31:00 on a
    1-minute chart covers 09:30:00-09:31:00. The rest of this library stamps a bar at its
    OPEN, so an aggregated series has to be converted here or it lands a whole bar late.
    Measured 2026-09-09 on the 5,670 NQ 1m rows this importer had already merged: against
    the Databento 1m ETH master the open disagreed on 4,933 of 5,249 overlapping bars as
    stored, and on 55 once shifted back 60 s.

    SUB-MINUTE SERIES ARE LEFT ALONE ON PURPOSE. The 10s and 1s captures are raw material,
    not bars anyone charts: api/paper.py::_resample and backfill_1m_from_10s.aggregate both
    read the END stamp themselves (stamp="end") when they build minutes out of them, so
    shifting here as well would double-count and move every rebuilt bar a further 10 s.
    Returning 0 for those keeps exactly one place responsible for the convention.
    """
    m = re.fullmatch(r"(\d+)([smhd])", str(tf or "").lower())
    if not m:
        return 0
    n, unit = int(m.group(1)), m.group(2)
    if unit == "s":
        return 0                      # raw capture - the consumer applies the shift
    return n * {"m": 60, "h": 3600, "d": 86400}[unit]


def _session(df):
    """24h capture -> 'eth'; a 09:30-16:00 ET-only file -> 'rth'."""
    et = pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_convert("US/Eastern")
    mins = et.dt.hour * 60 + et.dt.minute
    inside = ((mins >= 9 * 60 + 30) & (mins < 16 * 60)).mean()
    return "rth" if inside > 0.98 else "eth"


STALE_MIN  = 20                                # capture is "stale" if no bar in this many min
STALE_FLAG = os.path.join(os.path.dirname(SRC_DIR), "ohlc", "_STALE.flag")


def _market_open(now_utc):
    """Approx CME ES/NQ Globex hours: Sun 18:00 ET -> Fri 17:00 ET, minus the daily
    17:00-18:00 ET maintenance break. Good enough to decide if staleness is alarming."""
    et = now_utc.tz_convert("US/Eastern")
    wd, h = et.weekday(), et.hour + et.minute / 60.0   # Mon=0 .. Sun=6
    if wd == 5:  return False                            # Saturday
    if wd == 6:  return h >= 18                          # Sunday opens 18:00
    if wd == 4:  return h < 17                           # Friday closes 17:00
    return not (17 <= h < 18)                            # Mon-Thu: daily break 17-18


def _health_check(fresh):
    """Warn (log + _STALE.flag) if capture has gone stale DURING market hours —
    i.e. NT is off or the charts/AddOn aren't running. Clears the flag when healthy."""
    now = pd.Timestamp.now(tz="UTC")
    if not fresh or not _market_open(now):
        try: os.remove(STALE_FLAG)
        except OSError: pass
        return
    stale = []
    for name, t in fresh.items():
        age = (now - pd.to_datetime(t, unit="s", utc=True)).total_seconds() / 60.0
        if age > STALE_MIN:
            stale.append(f"{name} ({age:.0f} min old)")
    if stale:
        msg = "STALE during market hours — capture may be down (NT off / charts closed): " + ", ".join(stale)
        log("  ⚠ " + msg)
        try:
            with open(STALE_FLAG, "w", encoding="utf-8") as fh:
                fh.write(f"{now:%Y-%m-%d %H:%M:%S}Z  {msg}\n")
        except OSError: pass
    else:
        try: os.remove(STALE_FLAG)
        except OSError: pass


# Only the EdgeLogOHLCExport capture writes these columns. C:\EdgeLog\ohlc also holds the QQQ live services' own
# bar cache (QQQ_1m.csv / QQQ_5m.csv: start-stamped Webull/Alpaca bars, no order flow); this importer took them for
# NinjaTrader exports from 09-01, registered them as 'QQQ 1m/5m (NT non-adj RTH)' (masters 49/50) and shifted every
# bar a whole bar EARLY by the END->START rule below (MANAGER #152, 2026-10-10). A file without them is not ours.
NT_CAPTURE_COLS = ("delta", "buy_vol", "sell_vol", "tick_count", "rt")


def is_nt_capture(columns):
    return all(c in columns for c in NT_CAPTURE_COLS)


def _no_split(df):
    """Rows that traded but carry no buy/sell split: rt=3 bars NinjaTrader rebuilt from bar history while
    the capture was off (PC off / night mode), and pre-v2 zero-flow rows."""
    vol = pd.to_numeric(df.get("volume"), errors="coerce").fillna(0)
    flow = (pd.to_numeric(df.get("buy_vol"), errors="coerce").fillna(0)
            + pd.to_numeric(df.get("sell_vol"), errors="coerce").fillna(0))
    return (vol > 0) & (flow == 0)


def _split_rank(df):
    """0 = the split is fine, 1 = buy + sell is not the volume (counted twice; same rule and start date as the night
    repair), 2 = no split."""
    c = lambda k: pd.to_numeric(df[k], errors="coerce").fillna(0) if k in df else 0
    vol, flow = c("volume"), c("buy_vol") + c("sell_vol")
    off = ((c("time") >= RP.ADDS_UP_SINCE) & (c("rt") != RP.RT_REPLAY) & (vol > 0) & (flow > 0)
           & ((flow - vol).abs() > RP.ADDS_UP_TOL * vol))
    return _no_split(df).astype(int) * 2 + off.astype(int)


def merge_prefer_split(cur, new):
    """Merge the capture into the master. Existing rows win on overlap, EXCEPT a master row with no buy/sell
    split, or a split that is not its volume, loses to a capture row for the same bar that has a better one.

    WHY (owner 12-13, PAPER-NT8 #622). Until today existing rows won outright. The capture is repaired after
    the fact - EdgeLogHistFetch rebuilds the nights the PC was off from NinjaTrader tick history (rt=4) and
    tools/repair_10s_from_replay.py rewrites the capture's rt=3 rows - but the master had already taken the
    rt=3 rows 15 minutes after they were written, so no repair ever reached it: on 12-13 the NQ master held
    225,526 rt=3 rows against 23,246 left in the capture (06-23..12-11). Returns (merged, n_upgraded)."""
    a = cur.assign(_new=0, _ns=_split_rank(cur))
    b = new.assign(_new=1, _ns=_split_rank(new))
    cat = pd.concat([a, b], ignore_index=True)
    cat = cat.sort_values(["time", "_ns", "_new"], kind="mergesort")
    merged = cat.drop_duplicates(subset="time", keep="first")
    cur_t = set(cur["time"].tolist())
    upgraded = int(((merged["_new"] == 1) & merged["time"].isin(cur_t)).sum())
    merged = merged.drop(columns=["_new", "_ns"]).reset_index(drop=True)
    return merged, upgraded


def fix_false_bars(new, path, inst, tf):
    """Take out bars that carry the session so far instead of 10 seconds (augur_engine/false_bar.py), before they
    reach the master, and in the capture file itself because api/paper.py reads that directly. Originals go to
    _false_bars.jsonl. A failure to rewrite the capture never stops the import: the frame is already clean."""
    period = {"10s": 10, "1s": 1}.get(tf)
    if period is None or not false_bar.flag(new, period=period).any():
        return new
    one, p1 = None, os.path.join(UP, f"NOADJ_{inst}_1m_ETH.csv")
    if os.path.exists(p1):
        one = pd.read_csv(p1, usecols=["time", "open", "high", "low", "close", "volume"])
        one = one[one["time"] >= int(new["time"].min()) - 60]
    fixed, changed = false_bar.rebuild(new, inst, one, period=period)
    if not changed:
        return new
    for c in changed:
        log(f"  FALSE BAR {os.path.basename(path)} {pd.Timestamp(c['time'], unit='s', tz='UTC').tz_convert('US/Eastern'):%Y-%m-%d %H:%M:%S} ET: "
            f"high / low / volume {c['before']} -> {c['after']} ({c['source']})")
    try:
        from tools import repair_10s_from_replay as R
        with open(os.path.join(os.path.dirname(path), "_false_bars.jsonl"), "a", encoding="utf-8") as fh:
            fh.writelines(json.dumps({"file": os.path.basename(path), **c}) + "\n" for c in changed)
        log(f"  {os.path.basename(path)}: {R.patch_false_bars(path, changed)['patched']} row(s) corrected in the capture")
    except Exception as e:
        log(f"  capture file not corrected, master is: {type(e).__name__}: {e}")
    return fixed


def _tail_rows(path, nbytes=RAW_1S_TAIL_BYTES):
    """The newest rows of a capture file (header kept), as a frame."""
    import io
    with open(path, "rb") as fh:
        head = fh.readline()
        size = fh.seek(0, 2)
        start = max(len(head), size - nbytes)
        fh.seek(start)
        raw = fh.read()
    if start > len(head):
        raw = raw.split(b"\n", 1)[1] if b"\n" in raw else b""
    if raw and not raw.endswith(b"\n"):
        raw = raw.rsplit(b"\n", 1)[0] + b"\n" if b"\n" in raw else b""    # a row being written right now
    return pd.read_csv(io.BytesIO(head + raw))


def guard_raw_1s(dirs=None):
    """False-bar guard over the 1-second capture files (no master, board 336). Returns {basename: rows fixed}."""
    out = {}
    for d in (RAW_1S_DIRS if dirs is None else dirs):
        for f in sorted(glob.glob(os.path.join(d, "*_1s.csv"))):
            inst = _root(f)
            if os.path.getmtime(f) < datetime.now().timestamp() - 2 * 86400:
                continue                                # not being written (e.g. the 08-09 NQ test)
            try:
                new = _tail_rows(f)
                if new.empty or not is_nt_capture(new.columns):
                    continue
                before = new[["high", "low", "volume"]].to_numpy().copy()
                fixed = fix_false_bars(new, f, inst, "1s")
                out[os.path.basename(f)] = int((fixed[["high", "low", "volume"]].to_numpy() != before).any(axis=1).sum())
            except Exception as e:
                log(f"  1s guard skipped {os.path.basename(f)}: {type(e).__name__}: {e}")
    return out


def main():
    files = sorted(glob.glob(os.path.join(SRC_DIR, "*.csv")))
    if not files:
        log(f"No CSVs in {SRC_DIR} — apply the EdgeLogOHLCExport indicator first.")
        return
    conn = sqlite3.connect(DB, timeout=30)
    fresh = {}                                          # basename -> newest bar unix-sec (health-check)
    for f in files:
        inst, tf = _root(f), _tf(f)
        if not inst or not tf:
            log(f"  skip (can't parse name): {os.path.basename(f)}"); continue
        if tf == "1s":
            continue                                    # raw only, never a master (board 336): guard_raw_1s below
        new = pd.read_csv(f)
        if "time" not in new.columns or new.empty:
            log(f"  skip (no rows): {os.path.basename(f)}"); continue
        if not is_nt_capture(new.columns):
            log(f"  skip (not a NinjaTrader capture - no order-flow columns): {os.path.basename(f)}"); continue
        fresh[os.path.basename(f)] = int(new["time"].max())
        _shift = _stamp_shift_secs(tf)
        if _shift:
            new["time"] = new["time"].astype("int64") - _shift
            log(f"  {os.path.basename(f)}: NT stamps at bar END - shifted {_shift}s "
                f"to bar START ({tf})")
        new = fix_false_bars(new, f, inst, tf)
        sess = _session(new)
        src  = f"nt_noadj_{sess}"

        # ── data-quality gate (stack 2.2): structural asserts on the INCOMING frame.
        # Impossible prices/volume -> refuse to merge (source CSV stays put; next run
        # retries after it's fixed). Duplicate/unsorted timestamps only warn — the
        # merge below dedupes+sorts them away.
        rep = structural_report(new, timeframe=tf, source=src, session=sess)
        ck = rep.get("checks", {})
        hard = (ck.get("bad_hl", 0) + ck.get("bad_range", 0)
                + ck.get("neg_volume", 0) + ck.get("nonpos_price", 0))
        if hard:
            log(f"  DATA-QUALITY FAIL {os.path.basename(f)}: "
                f"{ {k: v for k, v in ck.items() if v} } — NOT merged")
            continue
        if rep["verdict"] != "PASS" or ck.get("dup_ts") or ck.get("unsorted_ts"):
            log(f"  data-quality warn {os.path.basename(f)}: "
                f"{ {k: v for k, v in ck.items() if v} }")

        row = conn.execute(
            "SELECT id, filename FROM csv_files WHERE is_master=1 AND instrument=? "
            "AND timeframe=? AND source=?", (inst, tf, src)).fetchone()

        if row:
            mid, fn = row
            cur = pd.read_csv(os.path.join(UP, fn))
            merged, upgraded = merge_prefer_split(cur, new)
            if upgraded:
                log(f"  {os.path.basename(f)}: {upgraded:,} master rows had no buy/sell split or a wrong one - "
                    f"replaced by the back-filled row (rt=4) for the same bar")
        else:
            mid, fn = None, f"master_{uuid.uuid4().hex[:8]}.csv"
            merged = new.drop_duplicates(subset="time").sort_values("time").reset_index(drop=True)

        write_master_csv(merged, os.path.join(UP, fn))
        d0 = str(pd.to_datetime(merged["time"].min(), unit="s", utc=True).tz_convert("US/Eastern").date())
        d1 = str(pd.to_datetime(merged["time"].max(), unit="s", utc=True).tz_convert("US/Eastern").date())

        if mid:
            conn.execute("UPDATE csv_files SET rows=?, date_from=?, date_to=?, session=? WHERE id=?",
                         (len(merged), d0, d1, sess, mid))
            log(f"  extended {inst} {tf} ({src}): -> {len(merged):,} rows, {d0}..{d1}")
        else:
            name = f"{inst} {tf} (NT non-adj {sess.upper()})"
            conn.execute(
                "INSERT INTO csv_files (name,filename,instrument,timeframe,rows,date_from,"
                "date_to,created_at,is_master,source,provenance,session) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (name, fn, inst, tf, len(merged), d0, d1, datetime.now().isoformat(),
                 1, src, "", sess))
            log(f"  NEW master {name}: {len(merged):,} rows, {d0}..{d1} -> {fn}")
    conn.commit(); conn.close()
    guard_raw_1s([SRC_DIR] + RAW_1S_DIRS)
    _health_check(fresh)
    log("Done.")


if __name__ == "__main__":
    main()
