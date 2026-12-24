# nt_daily_splice.py - every trading day, put NinjaTrader's NQ day-session prices into the six NQ RTH no-adjust masters
# (MANAGER #68 D, 2026-10-14; rebuilt 2026-12-24 after two reviews).
#
# WHY. Yahoo's NQ=F agrees with NinjaTrader on highs and lows but puts trades near the bar boundary into the other bar:
# since October only 38 % of the 1m opens and 56 % of the closes are right (NinjaTrader's own history: 98 %).
#
# WHAT IT DOES. The masters already hold Yahoo's bars of the day. For each session that is not NinjaTrader's yet, from
# FIRST_DAY on and at most CATCH_UP_DAYS back, it takes C:\EdgeLog\nt_hist\out\NQ_daily_<YYYYMMDD>.csv (1m, written by
# night mode at the close) and replaces open, high, low, close of exactly those bars: 1m from the file, 2/5/15/30/60m by
# the house resample rule. No bar is added or removed, volume stays, no other day is touched. Rows get the source tag
# nt_hist_splice, which the Yahoo refreshes never overwrite. Then the ADJ/FADJ twins are rebuilt.
#
# WHEN IT REFUSES (nothing is written for that day, Yahoo's bars stay, the next runs try it again):
#   - no file, or the file does not hold every minute from 09:30 to the stock close
#   - our own files do not hold the whole day yet
#   - the SAME DAY's highs and lows differ from ours: another contract (12-14: our files switched to March at 11:31,
#     281 points), another day, a shifted clock. The day before says nothing about the day being written.
#   - not exactly six files in the registry
#
# TOGETHER WITH THE OTHERS. The runner's evening refresh and the box push (14:20 Arizona, 16:20 ET in winter, 17:20 in
# summer) rewrite the same files and there is no lock. So this runs after them (task 15:05 Arizona), waits until the
# files have been still for five minutes, and reads every file back some minutes later: a day that is no longer
# NinjaTrader's is written again. The box gets the day with the next day's push.
#
# Run:  python tools/nt_daily_splice.py                      (dry run: what is open, what would be written)
#       python tools/nt_daily_splice.py --commit             (the scheduled form)
#       python tools/nt_daily_splice.py --date 2026-12-29    (one day only)
import argparse
import importlib.util
import io
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
_spec = importlib.util.spec_from_file_location("splice_nt_sessions", os.path.join(HERE, "splice_nt_sessions.py"))
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
from api import market_calendar as MC  # noqa: E402

ET = "US/Eastern"
HOME = os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"
NT_OUT = os.path.join(HOME, "nt_hist", "out")
LOG = os.path.join(HOME, "logs", "nt_daily_splice.log")
STATE = os.path.join(HOME, "logs", "nt_daily_splice_state.json")      # {"bad_since": day} while a day is refused
SOURCE, TAG = "db_noadj_rth", "nt_hist_splice"
TFS = (1, 2, 5, 15, 30, 60)
FIRST_DAY = "2026-12-28"          # owner's line: older days stay as they are
CATCH_UP_DAYS = 7
READY_ET = "16:10"                # today counts as a finished session from here on
OHLC = ["open", "high", "low", "close"]
# Highs and lows within one tick on 95 % of the minutes, none further apart than MAX_GAP. Two NQ contracts are 250 to 300
# points apart; the same contract was up to 14 (one trade of a fast minute in the next one, 2026-11-10 and 12-17).
MIN_SAME, MAX_GAP = 0.95, 60.0
STILL_S, STILL_MAX_S = 300, 2700  # files unchanged for 5 min; stop waiting for that after 45 min
VERIFY_AFTER_S, ROUNDS = 240, 3


def _log(msg):
    line = "%s %s" % (datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), msg)
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def _state(new=None):
    try:
        if new is None:
            with open(STATE, encoding="utf-8") as f:
                s = json.load(f)
            return s if isinstance(s, dict) else {}
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(new, f)
    except (OSError, ValueError):
        pass
    return new or {}


def _alert(problem, day):
    """One inbox line (TBIS) and one plain low-priority phone note per bad stretch. Never raises."""
    if _state().get("bad_since"):
        return
    _state({"bad_since": day})
    try:
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "chat_inbox.py"), "post", "TBIS", "--from",
                        "nt_daily_splice", "NQ daily NinjaTrader prices: " + problem], cwd=ROOT, timeout=60,
                       capture_output=True)
    except Exception:
        pass
    try:
        sys.path.insert(0, os.path.join(ROOT, "api"))
        import ntfy_push
        ntfy_push.send(ntfy_push.plain("NQ prices", "Yahoo's for now", problem=problem,
                                       action="nothing - it is tried again every day for a week", priority="low"))
    except Exception:
        pass


# ----------------------------------------------------------------------------- reading
def nt_file(day):
    return os.path.join(NT_OUT, "NQ_daily_%s.csv" % day.replace("-", ""))


def _epoch(day, hhmm):
    return int(pd.Timestamp("%s %s" % (day, hhmm), tz=ET).timestamp())


def session(day):
    """(first second, end) of the day session our files hold: 09:30 to the stock close."""
    return _epoch(day, "09:30"), _epoch(day, MC.session_close_et(day))


def masters(db, uploads):
    """{tf: (id, name, path, rows, provenance)} of the six NQ day-session files. Refused unless there are exactly six."""
    con = S._connect(db)
    rows = con.execute("select id, name, filename, timeframe, rows, provenance from csv_files where is_master=1 "
                       "and instrument='NQ' and source=?", (SOURCE,)).fetchall()
    con.close()
    out = {S.TF_MIN[r[3]]: (r[0], r[1], os.path.join(uploads, r[2]), r[4], r[5]) for r in rows if r[3] in S.TF_MIN}
    if len(rows) != len(TFS) or sorted(out) != sorted(TFS):
        raise S.Refused(f"expected one file each at {TFS} minutes, the registry has {sorted(r[3] for r in rows)}")
    return out


def tail(path, mb=8):
    """The newest rows of a file (8 MB = a month at 1m), without reading the years before."""
    with open(path, "rb") as f:
        head = f.readline()
        f.seek(max(len(head), os.path.getsize(path) - mb * 1024 * 1024))
        if f.tell() > len(head):
            f.readline()
        return pd.read_csv(io.BytesIO(head + f.read()), low_memory=False)


def day_rows(df, day):
    a, _ = session(day)
    return df[(df["time"] >= a) & (df["time"] < _epoch(day, "16:00"))]


def is_nt(rows):
    return len(rows) > 0 and "source" in rows.columns and rows["source"].fillna("").astype(str).str.startswith("nt_").all()


# ----------------------------------------------------------------------------- one day: check, then the new prices
def plan_day(day, nt, tails):
    """{tf: frame(time, open, high, low, close)} for every bar our files hold of `day`, or Refused."""
    a, b = session(day)
    want = list(range(a, b, 60))
    new = nt[(nt["time"] >= a) & (nt["time"] < b)].reset_index(drop=True)
    if list(new["time"]) != want:
        raise S.Refused(f"NinjaTrader's file holds {len(new)} of {len(want)} minutes")
    if new[OHLC].isna().any().any() or not ((new["low"] <= new[["open", "close"]].min(axis=1))
                                           & (new["high"] >= new[["open", "close"]].max(axis=1))).all():
        raise S.Refused("NinjaTrader's file holds a bar whose prices do not fit together")
    have = day_rows(tails[1], day)
    if list(have["time"]) != want:
        raise S.Refused(f"our 1-minute file holds {len(have)} bars of the day, not {len(want)}")
    gap = pd.concat([(new[c].values - have[c]).abs() for c in ("high", "low")], axis=1).max(axis=1)
    same = float((gap <= S.TICK + 1e-9).mean())
    if same < MIN_SAME or gap.max() > MAX_GAP:
        raise S.Refused(f"highs and lows agree on {same:.0%} of the minutes, furthest {gap.max():.2f} points apart "
                        f"- another contract or another day")
    out = {}
    for tf in TFS:
        d = S.derive(new, tf, "rth", day)
        mine = set(day_rows(tails[tf], day)["time"])
        whole = {int(t) for t in d["time"] if t + tf * 60 <= b}
        if not (whole <= mine <= set(d["time"])):
            raise S.Refused(f"our {tf}-minute file holds {len(mine)} bars of the day, not {len(d)}")
        out[tf] = d.loc[d["time"].isin(mine), ["time"] + OHLC].reset_index(drop=True)
    return out


def holds(df, rows):
    """True when `df` shows exactly these prices, tagged as NinjaTrader's."""
    x = df[df["time"].isin(rows["time"])]
    return (len(x) == len(rows) and is_nt(x)
            and bool(((x[OHLC].reset_index(drop=True) - rows[OHLC]).abs() < 1e-6).all().all()))


def patch(df, rows):
    """`df` with the prices of `rows` in the bars of the same time. Row count, order, volume, other days: unchanged."""
    out = df.copy()
    i = pd.Index(out["time"]).get_indexer(rows["time"])
    if (i < 0).any():
        raise S.Refused("a bar of the day is no longer in the file")
    for c in OHLC:
        col = out[c].astype(float).to_numpy(copy=True)
        col[i] = rows[c].values
        out[c] = col
    tag = out["source"].astype(object).to_numpy(copy=True) if "source" in out.columns else pd.Series(index=out.index, dtype=object).to_numpy()
    tag[i] = TAG
    out["source"] = tag
    return out


def write_file(tf, m, plans, files, db):
    """All planned days into one file: read, patch, install (atomic), register."""
    mid, name, path, known, _ = m
    rows = pd.concat([plans[d][tf] for d in sorted(plans)], ignore_index=True)
    before = os.stat(path)
    new = patch(pd.read_csv(path, low_memory=False), rows)
    now = os.stat(path)
    if (now.st_mtime_ns, now.st_size) != (before.st_mtime_ns, before.st_size):
        raise OSError(f"{os.path.basename(path)} changed while it was read")
    S.write_master_csv(new, path, known_rows=known)
    con = S._connect(db)
    try:
        prov = con.execute("select provenance from csv_files where id=?", (mid,)).fetchone()[0]
        entry = dict(sessions_written=sorted(plans), prices_only=True, rows_added=0,
                     nt_files={os.path.basename(p): S.sha256(p) for p in files},
                     at=datetime.now(timezone.utc).isoformat()[:19], by="tools/nt_daily_splice.py")
        S.record_splice(con, mid, prov, entry, len(new))
        con.commit()
    finally:
        con.close()


# ----------------------------------------------------------------------------- the run
def open_days(now_et, only=None):
    """Sessions this run may still have to write, oldest first."""
    today = now_et.strftime("%Y-%m-%d")
    days = [only] if only else [d.strftime("%Y-%m-%d") for d in
                                pd.date_range(pd.Timestamp(today) - pd.Timedelta(days=CATCH_UP_DAYS), today)]
    return [d for d in days if FIRST_DAY <= d <= today and MC.is_session(d)
            and (d < today or now_et.strftime("%H:%M") >= READY_ET)]


def _wait_still(paths, clock=time.time, sleep=time.sleep):
    end = clock() + STILL_MAX_S
    while clock() < end and max(os.path.getmtime(p) for p in paths) > clock() - STILL_S:
        sleep(30)


def run(days, commit=False, db=None, uploads=None, log=_log, sleep=time.sleep, wait=True):
    """-> (written days, {day: reason} refused, ids of the files written)."""
    db = db or os.path.join(ROOT, "optimizer_history.db")
    uploads = uploads or os.path.join(ROOT, "augur_uploads")
    try:
        ms = masters(db, uploads)
    except S.Refused as e:
        return [], {d: str(e) for d in days}, set()
    if commit and wait:
        _wait_still([m[2] for m in ms.values()], sleep=sleep)
    tails = {tf: tail(m[2]) for tf, m in ms.items()}
    plans, bad = {}, {}
    for d in days:
        if all(is_nt(day_rows(t, d)) for t in tails.values()):
            continue
        try:
            if not os.path.exists(nt_file(d)):
                raise S.Refused("no NinjaTrader file")
            plans[d] = plan_day(d, S.load_nt(nt_file(d)), tails)
            old = day_rows(tails[1], d)
            log(f"{d}: checked, {len(old)} minutes; opens / closes that change: "
                f"{int((old['open'].values != plans[d][1]['open'].values).sum())} / "
                f"{int((old['close'].values != plans[d][1]['close'].values).sum())}")
        except Exception as e:                       # a refusal, a malformed file - never silent, never another day's loss
            bad[d] = str(e) if isinstance(e, S.Refused) else f"{type(e).__name__}: {e}"
            log(f"{d}: REFUSED - {bad[d]}")
    if not plans or not commit:
        return sorted(plans) if not commit else [], bad, set()
    todo, ids, why = list(TFS), set(), {}
    for n in range(ROUNDS):
        for tf in list(todo):
            try:
                write_file(tf, ms[tf], plans, [nt_file(d) for d in plans], db)
                ids.add(ms[tf][0])
                why.pop(tf, None)
            except (OSError, sqlite3.Error, S.Refused, ValueError) as e:       # held open, database locked, changed meanwhile
                why[tf] = f"{type(e).__name__}: {e}"
                log(f"{tf}m: not written ({why[tf]})")
        if wait:
            sleep(VERIFY_AFTER_S)                    # another writer that had read the file before us has saved by now
        todo = [tf for tf in TFS if not all(holds(tail(ms[tf][2]), plans[d][tf]) for d in plans)]
        if not todo:
            break
        log(f"round {n + 1}: not NinjaTrader's when read back: {', '.join(f'{tf}m' for tf in todo)}")
    if todo:
        text = ", ".join(f"{tf}m ({why.get(tf, 'overwritten by another program')})" for tf in todo)
        for d in plans:
            bad[d] = f"only part of the files hold NinjaTrader's prices; missing: {text}"
            log(f"{d}: INCOMPLETE - {bad[d]}")
        return [], bad, ids
    log(f"written and read back: {', '.join(sorted(plans))} in {len(TFS)} files")
    return sorted(plans), bad, ids


def _filenames(ids, db=None):
    con = S._connect(db or os.path.join(ROOT, "optimizer_history.db"))
    out = [r[0] for r in con.execute("select filename from csv_files where id in (%s)" % ",".join("?" * len(ids)),
                                     list(ids)).fetchall()]
    con.close()
    return out


def rebuild_adjusted(ids):
    """The ADJ/FADJ twins of the files just written; a second try when a reader held one open."""
    for n in range(2):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build_adjusted_masters.py"), "--apply",
                            "--no-refresh", "--only", ",".join(_filenames(ids))], cwd=ROOT, capture_output=True,
                           text=True, timeout=3600)
        _log(f"adjusted copies: exit {r.returncode}")
        if r.returncode == 0:
            return True
        time.sleep(60)
    return False


def main(argv=None):
    ap = argparse.ArgumentParser(description="NinjaTrader's NQ day-session prices into the six NQ day files.")
    ap.add_argument("--date", help="one trade date YYYY-MM-DD (default: every open day of the last week)")
    ap.add_argument("--commit", action="store_true", help="write; the default is a dry run")
    a = ap.parse_args(argv)
    days = open_days(pd.Timestamp.now(tz=ET), a.date)
    if not days:
        _log("nothing to do (no finished session since %s in reach)" % FIRST_DAY)
        return 0
    try:
        written, bad, ids = run(days, a.commit)
        if ids and not rebuild_adjusted(ids):
            bad[days[-1]] = bad.get(days[-1], "the adjusted copies were not rebuilt")
    except Exception as e:
        _log(f"STOPPED - {type(e).__name__}: {e}")
        if a.commit:
            _alert(f"the daily step stopped with {type(e).__name__}", days[-1])
        return 1
    if a.commit:
        if bad:
            d = max(bad)
            _alert(f"{d}: {bad[d][:160]}", d)
        else:
            _state({})
    _log(f"{'written' if a.commit else 'would write'}: {', '.join(written) or 'nothing new'}; refused: {', '.join(sorted(bad)) or 'none'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
