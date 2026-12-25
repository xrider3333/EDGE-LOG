# nt_daily_splice.py - every trading evening, NinjaTrader's NQ day session into the six NQ RTH no-adjust masters
# (MANAGER #68 D, 2026-10-14; rebuilt 2026-12-24 after three reviews).
#
# WHY. Yahoo's NQ=F agrees with NinjaTrader on highs and lows but puts trades near the bar boundary into the other bar:
# since October only 38 % of the 1m opens and 56 % of the closes are right (NinjaTrader's own history: 98 %).
#
# WHAT IT DOES. The 1m and 5m masters already hold Yahoo's bars of the day. For each session that is not NinjaTrader's
# yet, from FIRST_DAY on and at most CATCH_UP_DAYS back, it puts NinjaTrader's 1m bars (NQ_daily_<YYYYMMDD>.csv, written
# by night mode at the close; every file also holds the session before) into the 1m master and the same bars at 5m into
# the 5m master. A few minutes Yahoo left out are added; no other day is touched. The rows get the source tag
# nt_hist_splice, which the Yahoo refresh never overwrites. Then 2/15/30/60m are rebuilt from those two by the house tool
# (tools/refresh_resampled_masters.py) and compared, and the ADJ/FADJ twins are rebuilt.
#
# WHEN IT REFUSES (nothing is written for that day, Yahoo's bars stay, the next runs try it again):
#   - no NinjaTrader file that holds every minute from 09:30 to the stock close
#   - our own 1m / 5m file does not hold the end of the day yet, or lacks more than MAX_MISSING minutes
#   - the SAME DAY's highs and lows differ from ours: another contract (12-14: our files switched to March at 11:31,
#     281 points), another day, a shifted clock. The day before says nothing about the day being written.
#   - one of NinjaTrader's 5-minute bars reaches more than MAX_REACH points past ours: a wild price in its file; a
#     negative volume, or a day's volume less than half or more than twice ours
#   - not exactly six files in the registry
#
# TOGETHER WITH THE OTHERS. The runner's evening refresh and the box push (14:20 Arizona, 16:20 ET in winter, 17:20 in
# summer) rewrite the same files and there is no lock. So this runs after them (task 15:05 Arizona), never starts to write
# between 08:45 and 16:10 ET, waits until the files have been still for five minutes, and reads both files back some minutes later: a
# day that is no longer NinjaTrader's is written again. The box gets the day with the next day's push.
#
# Run:  python tools/nt_daily_splice.py                      (dry run: what is open, what would be written)
#       python tools/nt_daily_splice.py --commit             (the scheduled form)
#       python tools/nt_daily_splice.py --date 2026-12-29    (one day only)
import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _tool(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


S, R = _tool("splice_nt_sessions"), _tool("refresh_resampled_masters")
from api import market_calendar as MC  # noqa: E402

ET = "US/Eastern"
HOME = os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"
NT_OUT = os.path.join(HOME, "nt_hist", "out")
LOG = os.path.join(HOME, "logs", "nt_daily_splice.log")
STATE = os.path.join(HOME, "logs", "nt_daily_splice_state.json")      # {"told": {day: what the note said}, "named": days past the week}
SOURCE, TAG = "db_noadj_rth", "nt_hist_splice"
PARENTS, COARSE = (1, 5), (2, 15, 30, 60)
FIRST_DAY = "2026-12-28"          # owner's line: older days stay as they are
CATCH_UP_DAYS = 7                 # must stay under refresh_resampled_masters.UNSETTLED_DAYS: older 2-60m bars are frozen
CLOSED_FROM, OPEN_FROM = "16:10", "08:45"       # ET; on a session day no writing starts in between (a run takes up to 40 min)
OHLC, BAR = ["open", "high", "low", "close"], ["open", "high", "low", "close", "volume"]
MAX_MISSING = 20                  # minutes of the day Yahoo may have left out
# Highs and lows within one tick on 95 % of the bars, and no bar with BOTH its high and its low further away than MAX_GAP.
# Another contract moves both, by 250 to 300 points (2026-12-14). On the other 43 sessions since 10-19 both were never more
# than 1.75 off; one of the two alone was up to 62 (11-19 12:37: trades of a hole in Yahoo's file sit in the next minute).
MIN_SAME, MAX_GAP = 0.95, 20.0
# A wild price in NinjaTrader's file reaches out on ONE side only. At 5m its bar never reached past ours and the two next
# to it on 49 sessions, not by a tick. Where minutes are missing in our file our 5m bar is short as well (12-11 14:20 by 38
# points, 11-19 12:30 by 58; there the bar next to it covered the move, which need not be so): the wide limit.
MAX_REACH, MAX_REACH_HOLE = 10.0, 100.0
MAX_VOLUME = 2.0                  # day's volume, one over the other; 0.998 to 1.23 so far (1.23 in the switch week)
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


# ----------------------------------------------------------------------------- one note per day and reason
def _state():
    try:
        with open(STATE, encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def _keep(**new):
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        s = dict(_state(), **new)
        with open(STATE + ".tmp", "w", encoding="utf-8") as f:
            json.dump(s, f)
        os.replace(STATE + ".tmp", STATE)
    except OSError as e:
        _log(f"what was told is not saved ({type(e).__name__}): the next run says it again")


def _told():
    t = _state().get("told")
    return t if isinstance(t, dict) else {}


def _send(problem, action="tried again every evening for a week, a day still refused then keeps Yahoo's prices"):
    """One line in MANAGER's inbox, which is read every turn; never the phone (the owner allowed that for two other cases
    only). True when the line is there."""
    try:
        rc = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "chat_inbox.py"), "post", "MANAGER", "--from",
                             "nt_daily_splice", f"NQ daily NinjaTrader prices, not finished: {problem}. No action needed: {action}."],
                            cwd=ROOT, timeout=60, capture_output=True).returncode
    except Exception as e:
        rc = type(e).__name__
    if rc:
        _log(f"no inbox line ({rc}): the next run sends it again")
    return not rc


def tell(bad, tried=()):
    """Send what is new in `bad` ({day: reason}); True when there was something new. A reason counts as the same when
    only its numbers moved. What could not be sent is sent by the next run. `tried` = the days this run looked at: one of
    them that is not in `bad` has healed."""
    kind = {d: re.sub(r"[\d.,:]+", "#", str(r)) for d, r in bad.items()}
    told = {d: k for d, k in _told().items() if d in kind or d not in tried}
    new = sorted(d for d in kind if told.get(d) != kind[d])
    if new:
        more = f" (and {len(new) - 1} more: {', '.join(new[:-1])})" if len(new) > 1 else ""
        if _send(f"{new[-1]}: {str(bad[new[-1]])[:170]}{more}"):
            told.update({d: kind[d] for d in new})
    _keep(told=told)
    return bool(new)


def still_yahoo(first, db=None, uploads=None):
    """Sessions before `first`, from FIRST_DAY on and at most 60 days back, whose 1m bars are not NinjaTrader's."""
    rows = tail(masters(db or os.path.join(ROOT, "optimizer_history.db"), uploads or os.path.join(ROOT, "augur_uploads"))[1][2])
    lo = max(FIRST_DAY, (pd.Timestamp(first) - pd.Timedelta(days=60)).strftime("%Y-%m-%d"))
    days = [d.strftime("%Y-%m-%d") for d in pd.date_range(lo, first)] if lo < first else []
    return [d for d in days if d < first and MC.is_session(d) and not is_nt(day_rows(rows, d))]


def tell_lost(first):
    """Days before `first` stay Yahoo's for good. Each is named once in the log; one the owner has not heard of (never tried, the
    task was off for more than a week, or its note did not go out) also in a note."""
    named, told = _state().get("named"), _told()
    named = [d for d in named if isinstance(d, str)] if isinstance(named, list) else []
    lost = [d for d in still_yahoo(first) if d not in named]
    if lost:
        _log(f"older than {CATCH_UP_DAYS} days, stay Yahoo's: {', '.join(lost)}")
    new = [d for d in lost if d not in told]
    if new and not _send(f"{len(new)} session(s) not done in time, {new[0]} to {new[-1]}", action="those days stay Yahoo's"):
        lost = [d for d in lost if d in told]        # not sent: the next run names them again
    _keep(named=(named + lost)[-60:], told={d: k for d, k in told.items() if d >= first})


# ----------------------------------------------------------------------------- reading
def nt_file(day):
    return os.path.join(NT_OUT, "NQ_daily_%s.csv" % day.replace("-", ""))


def _next_session(day):
    t = pd.Timestamp(day)
    for _ in range(8):
        t += pd.Timedelta(days=1)
        if MC.is_session(t.strftime("%Y-%m-%d")):
            break
    return t.strftime("%Y-%m-%d")


def _epoch(day, hhmm):
    return int(pd.Timestamp("%s %s" % (day, hhmm), tz=ET).timestamp())


def session(day):
    """(first second, end) of the day session our files hold: 09:30 to the stock close."""
    return _epoch(day, "09:30"), _epoch(day, MC.session_close_et(day))


def nt_day(day):
    """(the whole session from NinjaTrader, the file it came from): the day's own file, else the next session's."""
    a, b = session(day)
    want, why = list(range(a, b, 60)), "no NinjaTrader file"
    for p in (nt_file(day), nt_file(_next_session(day))):
        if not os.path.exists(p):
            continue
        try:
            x = S.load_nt(p)
        except Exception as e:                       # empty, cut off, not a table
            why = f"NinjaTrader's file cannot be read ({type(e).__name__})"
            continue
        x = x[(x["time"] >= a) & (x["time"] < b)].reset_index(drop=True)
        if list(x["time"]) != want:
            why = f"NinjaTrader's file holds {len(x)} of {len(want)} minutes"
        elif x[BAR].isna().any().any() or not ((x["low"] <= x[["open", "close"]].min(axis=1))
                                               & (x["high"] >= x[["open", "close"]].max(axis=1))).all():
            why = "NinjaTrader's file holds a bar whose prices do not fit together"
        else:
            return x, p
    raise S.Refused(why)


def masters(db, uploads):
    """{tf: (id, name, path, rows)} of the six NQ day-session files. Refused unless there are exactly six."""
    con = S._connect(db)
    rows = con.execute("select id, name, filename, timeframe, rows from csv_files where is_master=1 "
                       "and instrument='NQ' and source=?", (SOURCE,)).fetchall()
    con.close()
    out = {S.TF_MIN[r[3]]: (r[0], r[1], os.path.join(uploads, r[2]), r[4]) for r in rows if r[3] in S.TF_MIN}
    if len(rows) != 6 or sorted(out) != sorted(PARENTS + COARSE):
        raise S.Refused(f"expected one file each at 1, 2, 5, 15, 30, 60 minutes, the registry has {sorted(r[3] for r in rows)}")
    return out


def tail(path, mb=8):
    """The newest rows of a file (8 MB = months at 1m), without reading the years before."""
    with open(path, "rb") as f:
        head = f.readline()
        f.seek(max(len(head), os.path.getsize(path) - mb * 1024 * 1024))
        if f.tell() > len(head):
            f.readline()
        return pd.read_csv(io.BytesIO(head + f.read()), low_memory=False)


def day_rows(df, day):
    a, _ = session(day)
    return df[(df["time"] >= a) & (df["time"] < _epoch(day, "16:00"))].reset_index(drop=True)


def is_nt(rows):
    return len(rows) > 0 and "source" in rows.columns and rows["source"].fillna("").astype(str).str.startswith("nt_").all()


def follows(rows, m1, tf, day):
    """True when `rows` (a 2-60m file's day) are the house resample of the 1m bars. A last bucket that runs past the
    close (60m on a half day) may be missing: the house tool leaves it out until the next session."""
    d = S.derive(m1, tf, "rth", day)
    _, b = session(day)
    mine = set(rows["time"])
    if not ({int(t) for t in d["time"] if t + tf * 60 <= b} <= mine <= set(d["time"])):
        return False
    d = d[d["time"].isin(mine)].reset_index(drop=True)
    return bool(((rows[OHLC] - d[OHLC]).abs() < 1e-6).all().all())


# ----------------------------------------------------------------------------- one day: check, then the new bars
def plan_day(day, new, tails):
    """{1: bars, 5: bars} of `day` (time, open, high, low, close, volume), or Refused."""
    a, b = session(day)
    out = {}
    for tf in PARENTS:
        d = S.derive(new, tf, "rth", day)[["time"] + BAR]
        have = day_rows(tails[tf], day)
        miss = sorted(set(d["time"]) - set(have["time"]))
        if set(have["time"]) - set(d["time"]):
            raise S.Refused(f"our {tf}-minute file holds bars NinjaTrader does not have")
        if not len(have) or have["time"].iloc[-1] != b - tf * 60 or len(miss) * tf > MAX_MISSING:
            raise S.Refused(f"our {tf}-minute file holds {len(have)} of {len(d)} bars of the day")
        x = have.merge(d, on="time", suffixes=("", "_nt"))
        gap = pd.concat([(x[c + "_nt"] - x[c]).abs() for c in ("high", "low")], axis=1)
        same, far = float((gap.max(axis=1) <= S.TICK + 1e-9).mean()), gap.min(axis=1).max()
        if same < MIN_SAME or not far <= MAX_GAP:
            raise S.Refused(f"highs and lows agree on {same:.0%} of the {tf}-minute bars, furthest {far:.2f} "
                            f"points apart - another contract or another day")
        if tf == 5:
            ours, m1 = have.set_index("time").reindex(d["time"]), set(day_rows(tails[1], day)["time"])
            past = np.fmax(d["high"].values - ours["high"].rolling(3, center=True, min_periods=1).max().values,
                           ours["low"].rolling(3, center=True, min_periods=1).min().values - d["low"].values)
            whole = np.array([all(t + 60 * i in m1 for i in range(5)) for t in d["time"]]) & ours["high"].notna().values
            wild = past > np.where(whole, MAX_REACH, MAX_REACH_HOLE)
            if wild.any():
                i = int(np.where(wild, past, 0).argmax())
                t = pd.Timestamp(d["time"].iloc[i], unit="s", tz="UTC").tz_convert(ET)
                raise S.Refused(f"NinjaTrader's bar of {t:%H:%M} reaches {past[i]:.2f} points past ours - a wild price in its file")
        vol = x["volume_nt"].sum() / max(float(x["volume"].sum()), 1.0)
        if (d["volume"] < 0).any() or not 1 / MAX_VOLUME <= vol <= MAX_VOLUME:
            raise S.Refused(f"NinjaTrader's volume of the day is {vol:.2f} times ours, or negative in a bar")
        out[tf] = d.reset_index(drop=True)
    return out


def holds(df, rows):
    """True when `df` shows exactly these bars, tagged as NinjaTrader's."""
    x = df[df["time"].isin(rows["time"])].reset_index(drop=True)
    return len(x) == len(rows) and is_nt(x) and bool(((x[BAR] - rows[BAR]).abs() < 1e-6).all().all())


def patch(df, rows):
    """`df` with `rows` in the bars of the same time; a bar it lacks is added. Every other row stays as it is."""
    out = df.copy()
    if "source" not in out.columns:
        out["source"] = pd.Series(index=out.index, dtype=object)
    out["source"] = out["source"].astype(object)
    at = pd.Index(out["time"]).get_indexer(rows["time"])
    old = at >= 0
    for c in BAR:
        col = out[c].to_numpy(copy=True)
        if c != "volume":
            col = col.astype(float)
        col[at[old]] = rows.loc[old, c].values
        out[c] = col
    src = out["source"].to_numpy(copy=True)
    src[at[old]] = TAG
    out["source"] = src
    if not old.all():
        add = rows.loc[~old, ["time"] + BAR].astype({c: out[c].dtype for c in ["time"] + BAR}).assign(source=TAG)
        out = pd.concat([out, add], ignore_index=True)[list(out.columns)].sort_values("time", kind="stable")
    return out.reset_index(drop=True)


def write_file(tf, m, plans, files, db):
    """All planned days into one file: read, patch, install (atomic), register."""
    mid, _, path, known = m
    rows = pd.concat([plans[d][tf] for d in sorted(plans)], ignore_index=True)
    before = os.stat(path)
    cur = pd.read_csv(path, low_memory=False)
    new = patch(cur, rows)
    now = os.stat(path)
    if (now.st_mtime_ns, now.st_size) != (before.st_mtime_ns, before.st_size):
        raise OSError(f"{os.path.basename(path)} changed while it was read")
    S.write_master_csv(new, path, known_rows=known)
    con = S._connect(db)
    try:
        prov = con.execute("select provenance from csv_files where id=?", (mid,)).fetchone()[0]
        entry = dict(sessions_written=sorted(plans), rows_added=len(new) - len(cur),
                     nt_files={os.path.basename(p): S.sha256(p) for p in files},
                     at=datetime.now(timezone.utc).isoformat()[:19], by="tools/nt_daily_splice.py")
        S.record_splice(con, mid, prov, entry, len(new))
        con.commit()
    finally:
        con.close()


def rebuild_coarse(db, uploads):
    """2/15/30/60m of the NQ day session from the 1m / 5m files, by the runner's own tool. -> {tf: why not}"""
    why = {}
    con = R.sqlite3.connect(db, timeout=120)
    try:
        for m, parent, method in R.find_masters(con):
            if m["instrument"] != "NQ" or m["source"] != SOURCE:
                continue
            tf = S.TF_MIN[m["timeframe"]]
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    info, existing, new = R.process_one(uploads, m, parent, method)
                    if new is not None:
                        R.apply_one(con, uploads, info, existing, new)
                if new is None:
                    why[tf] = info["check_result"]
            except Exception as e:                   # held open, database locked: the other files still get theirs
                why[tf] = f"{type(e).__name__}: {e}"
    finally:
        con.close()
    return why


# ----------------------------------------------------------------------------- the run
def due_days(now_et, only=None):
    """Sessions this run may still have to write, oldest first."""
    today = now_et.strftime("%Y-%m-%d")
    days = [d.strftime("%Y-%m-%d") for d in pd.date_range(pd.Timestamp(today) - pd.Timedelta(days=CATCH_UP_DAYS), today)]
    return [d for d in days if FIRST_DAY <= d and MC.is_session(d) and only in (None, d)
            and (d < today or now_et.strftime("%H:%M") >= CLOSED_FROM)]


def market_open(now):
    return MC.is_session(now.strftime("%Y-%m-%d")) and OPEN_FROM <= now.strftime("%H:%M") < CLOSED_FROM


class TooLate(Exception):
    """The wait for still files has run into the morning: nothing written, the evening run does it."""


def _wait_still(paths, clock=time.time, sleep=time.sleep):
    end = clock() + STILL_MAX_S
    while clock() < end and max(os.path.getmtime(p) for p in paths) > clock() - STILL_S:
        sleep(30)


def run(days, commit=False, db=None, uploads=None, log=_log, sleep=time.sleep, wait=True, clock=lambda: pd.Timestamp.now(tz=ET)):
    """-> (days that are now NinjaTrader's in all six files, {day: reason} of the others, ids of the files changed)."""
    db = db or os.path.join(ROOT, "optimizer_history.db")
    uploads = uploads or os.path.join(ROOT, "augur_uploads")
    try:
        ms = masters(db, uploads)
    except S.Refused as e:
        return [], {d: str(e) for d in days}, set()
    paths = [m[2] for m in ms.values()]
    if commit and wait:
        _wait_still(paths, sleep=sleep)
        if market_open(clock()):
            raise TooLate
    tails = {tf: tail(m[2]) for tf, m in ms.items()}
    plans, files, bad, behind = {}, [], {}, []
    for d in days:
        if all(is_nt(day_rows(tails[tf], d)) for tf in PARENTS):
            if not all(follows(day_rows(tails[tf], d), day_rows(tails[1], d), tf, d) for tf in COARSE):
                behind.append(d)
            continue
        try:
            new, path = nt_day(d)
            plans[d] = plan_day(d, new, tails)
            files.append(path)
            x = day_rows(tails[1], d).merge(plans[d][1], on="time", suffixes=("", "_nt"))
            log(f"{d}: checked against our {len(x)} minutes ({len(plans[d][1]) - len(x)} to add); opens / closes that "
                f"change: {int((x['open'] != x['open_nt']).sum())} / {int((x['close'] != x['close_nt']).sum())}; day's "
                f"volume ours / NinjaTrader's {x['volume'].sum() / x['volume_nt'].sum():.3f}")
        except Exception as e:                       # a refusal, a malformed file - never silent, never another day's loss
            bad[d] = str(e) if isinstance(e, S.Refused) else f"{type(e).__name__}: {e}"
            log(f"{d}: REFUSED - {bad[d]}")
    work = sorted(list(plans) + behind)
    if not work or not commit:
        return work, bad, set()
    todo, ids, why = [tf for tf in PARENTS if plans], set(), {}
    for n in range(ROUNDS):
        for tf in todo:
            try:
                write_file(tf, ms[tf], plans, files, db)
                why.pop(tf, None)
            except Exception as e:                   # held open, database locked, changed meanwhile, the write guard
                why[tf] = f"{type(e).__name__}: {e}"
                log(f"{tf}m: round {n + 1}: {why[tf]}")
            ids.add(ms[tf][0])
        if todo and wait:
            sleep(VERIFY_AFTER_S)                    # another writer that had read the file before us has saved by now
        todo = [tf for tf in todo if not all(holds(tail(ms[tf][2]), plans[d][tf]) for d in plans)]
        if not todo:
            break
        log(f"round {n + 1}: not NinjaTrader's when read back: {', '.join(f'{tf}m' for tf in todo)}")
    why = {tf: why.get(tf, "overwritten by another program") for tf in todo}
    why.update(rebuild_coarse(db, uploads))
    ids |= {ms[tf][0] for tf in COARSE}
    tails = {tf: tail(m[2]) for tf, m in ms.items()}
    for d in work:
        off = [tf for tf in PARENTS if tf in todo] + [
            tf for tf in COARSE if not follows(day_rows(tails[tf], d), day_rows(tails[1], d), tf, d)]
        if off:
            bad[d] = "only part of the files are done; open: " + ", ".join(
                f"{tf}m ({why.get(tf, 'does not follow the 1-minute file')})" for tf in off)
            log(f"{d}: INCOMPLETE - {bad[d]}")
    done = [d for d in work if d not in bad]
    if done:
        log(f"written and read back in six files: {', '.join(done)}")
    return done, bad, ids


def _filenames(ids, db=None):
    con = S._connect(db or os.path.join(ROOT, "optimizer_history.db"))
    out = [r[0] for r in con.execute("select filename from csv_files where id in (%s)" % ",".join("?" * len(ids)),
                                     list(ids)).fetchall()]
    con.close()
    return out


def rebuild_adjusted(ids):
    """The ADJ/FADJ twins of the files just written; a second try when a reader held one open."""
    if "all" in ids:
        ids = {m[0] for m in masters(os.path.join(ROOT, "optimizer_history.db"), os.path.join(ROOT, "augur_uploads")).values()}
    for _ in range(2):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build_adjusted_masters.py"), "--apply",
                            "--no-refresh", "--only", ",".join(_filenames(ids))], cwd=ROOT, capture_output=True,
                           text=True, timeout=3600)
        _log(f"adjusted copies: exit {r.returncode}")
        if r.returncode == 0:
            return True
        time.sleep(60)
    return False


def main(argv=None, now=None):
    ap = argparse.ArgumentParser(description="NinjaTrader's NQ day session into the six NQ day files.")
    ap.add_argument("--date", help="one trade date YYYY-MM-DD (default: every open day of the last week)")
    ap.add_argument("--commit", action="store_true", help="write; the default is a dry run")
    a = ap.parse_args(argv)
    now = now or pd.Timestamp.now(tz=ET)
    if a.commit and market_open(now):
        _log("the market is open or opens soon: nothing done, the evening run does it")
        return 0
    days = due_days(now, a.date)
    if not days:
        _log(f"nothing to do (no finished session since {FIRST_DAY} in the last {CATCH_UP_DAYS} days)")
        return 0
    try:
        written, bad, ids = run(days, a.commit)
        if a.commit:
            ids = set(ids) | set(_state().get("adj") or [])          # and what an earlier evening could not rebuild
            if ids:
                _keep(adj=sorted(ids, key=str))
                if rebuild_adjusted(ids):
                    _keep(adj=[])
                else:
                    bad.setdefault(days[-1], "the six files are done, their adjusted copies were not rebuilt")
    except TooLate:
        _log("the wait for still files ran into the morning: nothing done, the evening run does it")
        return 0
    except Exception as e:
        written, bad = [], {days[-1]: f"the daily step stopped with {type(e).__name__}; part of the files may be done"}
        if a.commit:
            _keep(adj=["all"])                       # which files were written is not known
        _log(f"STOPPED - {type(e).__name__}: {e}")
    _log(f"{'written' if a.commit else 'would write'}: {', '.join(written) or 'nothing new'}; "
         f"open: {', '.join(sorted(bad)) or 'none'}")
    if a.commit:
        tell(bad, days)
        try:
            if not a.date:
                tell_lost(days[0])
        except Exception as e:                       # a list of old days: never the evening's result
            _log(f"old days not looked at: {type(e).__name__}: {e}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
