"""store_feed.py -- the RAZER side of the other PC's copy of the store (board 411, 2026-12-28).

Once a minute: open the store READ-ONLY, take every doc changed since the last file (the store's own
`changes` table) and write ONE gzip JSON file to the private Drive folder. tools/store_copy.py on the
other PC applies the files in order. No Firestore, no port, no restart of the store.

A FILE   feed/<YYYYMMDD_HH utc>/f_<from>_<to>_<ms>.json.gz
  {v, from, to, as_of, changes:[[seq,path,op,ts]], docs:[[path,data|null,update_time,pulled_at]],
   pulls:[[coll,at,n,mode]]|absent, checks:{group:[n,sha1]}|absent}
  Whole docs, so applying a file twice is harmless. A file is written every minute even when nothing
  changed: its as_of is what tells the copy it is current.
PROOF    checks are computed in the SAME read snapshot as `to`, so the copy compares at exactly the
  same change number. Every group once an hour, one heavy group per minute.
START    the first file begins at the change number inside the newest full copy on Drive
  (fs_mirror.export_drive writes that one daily); a copy starts from it and catches up.
RHYTHM   a pass writes its file to a LOCAL queue (C:/EdgeLog/store_feed/out); a second thread takes the
  queue to Drive, oldest first, and removes a file only once it stands there. Drive hanging (3 minutes
  on 12-28 behind a big upload) delays the sending, never the reading. A send over 10 s is logged.
SWEEPS   a third thread looks at the sweeps' log on Drive every 2 minutes (tools/sweep_log_feed.py, board 503);
  meta/sweep_log is the only doc this program writes to the store.
FILES    chat inboxes, board.md and the Qwen tasks go to files/ (for the edgelog tools).

  python tools/store_feed.py            run for ever (one instance; a second start exits at once)
  python tools/store_feed.py --once     one pass
  python tools/store_feed.py --status   last pass, sizes, what the other PC reported
Stdlib only.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import threading
import time

HOME = os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"
STORE = os.environ.get("EDGELOG_FS_MIRROR_DB") or os.path.join(HOME, "fs_mirror", "mirror.db")
STATE_DIR = os.environ.get("EDGELOG_STORE_FEED_STATE") or os.path.join(HOME, "store_feed")
DRIVE = os.environ.get("EDGELOG_STORE_FEED_DRIVE") or r"G:\My Drive\EdgeLog-data\fs_mirror"
EVERY = 60.0
CHECK_EVERY = 3600.0
KEEP_H = 48                       # hours of feed kept BEFORE the last full copy (nothing newer is ever removed)
SLOW_SEND = 10.0                  # a Drive write longer than this is logged
SWEEP_EVERY = 120.0               # a look at the sweeps' log
STUCK = 900.0                     # the oldest unsent file this old = one line to MANAGER
BIG_FILE_EVERY = 300.0            # a side file over 1 MB goes at most this often
# (group -> cut points) a big collection is proved in parts, so no single minute is heavy
SPLITS = {"runs": ["3"], "backtests": ["V"]}


# ---- shared with store_copy.py ------------------------------------------------------------------
def ranges(con):
    """{name: (low path, high path)} covering every doc, one entry per proof group."""
    out = {}
    tops = [r[0] for r in con.execute("SELECT DISTINCT substr(path,1,instr(path,'/')-1) FROM docs")]
    for g in sorted(set(tops) | set(SPLITS)):
        cuts = [g + "/"] + [g + "/" + c for c in SPLITS.get(g, [])] + [g + "0"]
        for i in range(len(cuts) - 1):
            out[g if len(cuts) == 2 else "%s#%d" % (g, i + 1)] = (cuts[i], cuts[i + 1])
    return out


def proof(con, lo, hi):
    """[number of docs, sha1 over path + data in path order] of one range."""
    h, n = hashlib.sha1(), 0
    for p, d in con.execute("SELECT path, CAST(data AS BLOB) FROM docs WHERE path>=? AND path<? ORDER BY path",
                            (lo, hi)):
        h.update(p.encode("utf-8") + b"\0")
        h.update(d)
        h.update(b"\n")
        n += 1
    return [n, h.hexdigest()]


def read_json(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".part", "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(p + ".part", p)


def one_instance(name, folder):
    """An open, locked file handle, or None when another process holds it (freed by Windows at exit)."""
    os.makedirs(folder, exist_ok=True)
    f = open(os.path.join(folder, name + ".lock"), "a+")
    try:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def ro(path):
    con = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(path).replace(os.sep, "/"), uri=True, timeout=10,
                          isolation_level=None)
    con.execute("PRAGMA query_only=1")
    return con


# ---- one pass -----------------------------------------------------------------------------------
def base_seq(drive=None):
    """The change number inside the full copy on Drive. Read from the LOCAL backup file of the same
    size (same bytes, no 500 MB download through Drive); None when there is no full copy yet."""
    p = os.path.join(drive or DRIVE, "mirror.db")
    try:
        size = os.path.getsize(p)
    except OSError:
        return None
    d = os.path.join(os.path.dirname(STORE), "backups")
    same = [os.path.join(d, f) for f in (os.listdir(d) if os.path.isdir(d) else [])
            if f.endswith(".db") and os.path.getsize(os.path.join(d, f)) == size]
    for q in sorted(same, key=os.path.getmtime, reverse=True) or [p]:
        try:
            con = sqlite3.connect("file:%s?mode=ro&immutable=1" % q.replace(os.sep, "/"), uri=True)
            try:
                return int(con.execute("SELECT MAX(seq) FROM changes").fetchone()[0] or 0)
            finally:
                con.close()
        except sqlite3.Error:
            continue
    return None


def build(con, st, now=None):
    """The next file's content (and st moved on), from one read snapshot."""
    now = now or time.time()
    con.execute("BEGIN")
    try:
        lo, top = con.execute("SELECT COALESCE(MIN(seq),0), COALESCE(MAX(seq),0) FROM changes").fetchone()
        frm = int(st["seq"])
        if frm > top or (frm + 1 < lo and top > frm):
            raise LookupError("the store's change numbers (%d to %d) do not continue from %d" % (lo, top, frm))
        chg = [list(r) for r in con.execute("SELECT seq,path,op,ts FROM changes WHERE seq>? ORDER BY seq", (frm,))]
        docs = []
        for p in sorted({c[1] for c in chg}):
            r = con.execute("SELECT data,update_time,pulled_at FROM docs WHERE path=?", (p,)).fetchone()
            docs.append([p, r[0], r[1], r[2]] if r else [p, None, None, None])
        out = {"v": 1, "from": frm, "to": top, "as_of": now, "changes": chg, "docs": docs}
        pulls = [list(r) for r in con.execute("SELECT coll,at,n,mode FROM pulls ORDER BY coll")]
        if pulls != st.get("pulls"):
            out["pulls"] = st["pulls"] = pulls
        done = st.setdefault("checked", {})
        rg = ranges(con)
        due = [g for g in rg if now - done.get(g, 0) >= CHECK_EVERY]
        t0, checks = time.process_time(), {}
        for g in due:                            # small groups together, a heavy one ends the pass
            checks[g] = proof(con, *rg[g])
            done[g] = now
            if time.process_time() - t0 > 0.15:
                break
        if checks:
            out["checks"] = checks
            st["groups"] = len(rg)
        st["seq"] = top
        return out
    finally:
        con.execute("COMMIT")


def side_files(st, drive, now):
    """Copy the changed inbox / board / task files (gzip) and their index. Returns how many."""
    src = {}
    box = os.path.join(HOME, "chat_inbox")
    for f in (os.listdir(box) if os.path.isdir(box) else []):
        if f.endswith(".jsonl"):
            src["chat_inbox/" + f] = os.path.join(box, f)
    src["manager/open_board/board.md"] = os.path.join(HOME, "manager", "open_board", "board.md")
    q = os.path.join(HOME, "manager", "qwen_tasks")
    for f in (os.listdir(q) if os.path.isdir(q) else []):
        if f.lower().endswith((".md", ".txt")):
            src["manager/qwen_tasks/" + f] = os.path.join(q, f)
    seen, n = st.setdefault("files", {}), 0
    for rel, p in src.items():
        try:
            s = os.stat(p)
        except OSError:
            continue
        old = seen.get(rel)
        if old and old["mtime"] == s.st_mtime and old["size"] == s.st_size:
            continue
        if old and s.st_size > 1e6 and now - old["sent"] < BIG_FILE_EVERY:
            continue
        with open(p, "rb") as f:
            raw = f.read()
        dst = os.path.join(drive, "files", rel.replace("/", os.sep) + ".gz")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst + ".part", "wb") as f:
            f.write(gzip.compress(raw, 4))
        os.replace(dst + ".part", dst)
        seen[rel] = {"mtime": s.st_mtime, "size": s.st_size, "sent": now, "sha1": hashlib.sha1(raw).hexdigest()}
        n += 1
    gone = [r for r in seen if r not in src]
    for r in gone:
        seen.pop(r)
    if n or gone:
        write_json(os.path.join(drive, "files", "index.json"), seen)
    return n


def hour_dir(t):
    return time.strftime("%Y%m%d_%H", time.gmtime(t))


OWN = re.compile(r"f_\d+_\d+_\d+\.json\.gz(\.part)?")


def trim(drive):
    """Remove this program's own files from hours more than KEEP_H before the last full copy. No full
    copy = nothing goes. Any other file stays, and so does its folder. Returns the number removed."""
    root, n = os.path.join(drive, "feed"), 0
    try:
        old = hour_dir(os.path.getmtime(os.path.join(drive, "mirror.db")) - KEEP_H * 3600)
        hours = os.listdir(root)
    except OSError:
        return 0
    for d in hours:
        if not re.fullmatch(r"\d{8}_\d\d", d) or d >= old:
            continue
        p = os.path.join(root, d)
        try:
            for f in os.listdir(p):
                if OWN.fullmatch(f):
                    os.remove(os.path.join(p, f))
                    n += 1
            if not os.listdir(p):
                os.rmdir(p)
        except OSError:                          # Drive busy: the next hour tries again
            continue
    return n


def low_priority():
    """Below normal: the owner's windows and the store come first."""
    if os.name == "nt":
        try:
            import ctypes
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            return bool(k.SetPriorityClass(k.GetCurrentProcess(), 0x4000))
        except Exception:
            return False
    return False


def tell_manager(text):
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import chat_inbox
        chat_inbox.post("MANAGER", text, "T5-MCP")
    except Exception as e:
        print("could not post: %s: %s" % (type(e).__name__, e), flush=True)


def other_pc(st, drive):
    """The copy's own report. A fresh full copy taken there, a difference that is left after it,
    or a stop is one line to MANAGER, once each."""
    r = read_json(os.path.join(drive, "back", "copy_status.json"))
    if not r:
        return None
    for key in ("renewed", "bad", "stopped"):
        v = r.get(key) or None
        if v != st.get("told_" + key):
            st["told_" + key] = v
            if v:
                tell_manager({"renewed": "DESKTOP COPY took a fresh full copy by itself: %s",
                              "bad": "DESKTOP COPY STILL DIFFERS from the Razer after a fresh full copy: %s",
                              "stopped": "DESKTOP COPY STOPPED: %s"}[key]
                             % (v["why"] if key == "renewed" else json.dumps(v) if key == "bad" else v))
    return r


def queue_dir():
    return os.path.join(STATE_DIR, "out")


def queued():
    """The files not yet on Drive, oldest first: [(ms, relative path)]."""
    out, root = [], queue_dir()
    for d in (os.listdir(root) if os.path.isdir(root) else []):
        p = os.path.join(root, d)
        for f in (os.listdir(p) if os.path.isdir(p) else []):
            if OWN.fullmatch(f) and f.endswith(".gz"):
                out.append((int(f[:-8].split("_")[3]), os.path.join(d, f)))
    return sorted(out)


def send(drive=None, log=print):
    """Take the queue to Drive in order. Stops (raises) at the first file that fails: the next call
    starts with that same file, so the order on Drive never breaks. Returns [(file, seconds)]."""
    drive, out = drive or DRIVE, []
    if not os.path.isdir(drive):
        raise FileNotFoundError("Drive folder not there: %s" % drive)
    for _ms, rel in queued():
        src, dst, t0 = os.path.join(queue_dir(), rel), os.path.join(drive, "feed", rel), time.time()
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst + ".part")
        os.replace(dst + ".part", dst)
        os.remove(src)
        try:
            os.rmdir(os.path.dirname(src))       # the hour's folder, once empty
        except OSError:
            pass
        sec = time.time() - t0
        out.append((rel, round(sec, 1)))
        if sec > SLOW_SEND:
            log("%s SLOW Drive write: %.0f s for %s" % (time.strftime("%m-%d %H:%M:%S"), sec, os.path.basename(rel)))
    return out


def drive_work(ds, drive=None, now=None, log=print):
    """Everything that touches Drive, one round: queue, side files, the copy's report, clean-up."""
    drive, now = drive or DRIVE, now or time.time()
    sent = send(drive, log)
    t0 = time.time()
    nf = side_files(ds, drive, now)
    if time.time() - t0 > SLOW_SEND:
        log("%s SLOW Drive write: %.0f s for %d side files" % (time.strftime("%m-%d %H:%M:%S"), time.time() - t0, nf))
    other_pc(ds, drive)
    if now - ds.get("trimmed", 0) > 3600:
        trim(drive)
        ds["trimmed"] = now
    if sent:
        ds["last_send"] = {"at": time.time(), "files": len(sent), "slowest_s": max(s for _f, s in sent)}
    return sent


def one_pass(st, drive=None, now=None, log=print):
    """Read the store and put the next file in the local queue. Drive is needed only for the very first."""
    drive, now = drive or DRIVE, now or time.time()
    if "seq" not in st:
        b = base_seq(drive)
        if b is None:
            raise LookupError("no full copy on Drive to start from")
        st["seq"] = b
        log("start at change %d (the full copy on Drive)" % b)
    con = ro(STORE)
    keep = json.loads(json.dumps({k: st.get(k) for k in ("seq", "pulls", "checked")}))
    try:
        try:
            d = build(con, st, now)
        except LookupError as e:                 # numbers broken off (feed away for weeks, store put back)
            b = base_seq(drive)
            if b is None or b == int(st["seq"]):
                raise
            log("%s - starting again from the full copy on Drive (%d)" % (e, b))
            st["seq"] = b
            d = build(con, st, now)
    finally:
        con.close()
    try:
        raw = json.dumps(d, ensure_ascii=False).encode("utf-8", "surrogatepass")
        z = gzip.compress(raw, 4)
        p = os.path.join(queue_dir(), hour_dir(now), "f_%09d_%09d_%d.json.gz" % (d["from"], d["to"], int(now * 1000)))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".part", "wb") as f:
            f.write(z)
        os.replace(p + ".part", p)
    except Exception:                            # not written: the next pass sends the same changes again
        for k, v in keep.items():
            if v is None:
                st.pop(k, None)
            else:
                st[k] = v
        raise
    st["last"] = {"at": now, "seq": d["to"], "docs": len(d["docs"]), "bytes": len(z),
                  "checks": sorted(d.get("checks") or {})}
    return p


def state_path():
    return os.path.join(STATE_DIR, "state.json")


def send_path():
    return os.path.join(STATE_DIR, "send.json")


def sender(wake, log=print):
    """The Drive thread. A hang here blocks nobody else."""
    ds, failing = read_json(send_path(), {}) or {}, None
    while True:
        wake.wait(EVERY)
        wake.clear()
        try:
            drive_work(ds, log=log)
            write_json(send_path(), ds)
            failing = None
        except Exception as e:
            why = "%s: %s" % (type(e).__name__, e)
            if why != failing:                   # once per kind, not once a minute
                log("%s Drive not taking files (%d wait): %s" % (time.strftime("%m-%d %H:%M:%S"), len(queued()), why))
            failing = why


def sweep_log(log=print):
    """The sweeps' log, on a thread of its own: Drive hanging here delays neither the reading nor the sending."""
    p, failing = os.path.join(STATE_DIR, "sweep_log.json"), None
    st = read_json(p, {}) or {}
    while True:
        try:
            import sweep_log_feed
            was = json.dumps(st)
            sweep_log_feed.step(st)
            if json.dumps(st) != was:
                write_json(p, st)
            failing = None
        except Exception as e:
            why = "%s: %s" % (type(e).__name__, e)
            if why != failing:                   # once per kind, not every 2 minutes
                log("%s sweep log not written: %s" % (time.strftime("%m-%d %H:%M:%S"), why))
            failing = why
        time.sleep(SWEEP_EVERY)


def loop(log=print):
    lock = one_instance("store_feed", STATE_DIR)
    if lock is None:
        log("already running")
        return 0
    low_priority()
    st, bad_since, told, stuck = read_json(state_path(), {}) or {}, None, False, False
    if not os.path.exists(send_path()):          # these keys lived in state.json before
        write_json(send_path(), {k: st.pop(k) for k in ("files", "trimmed", "told_renewed", "told_bad",
                                                        "told_stopped") if k in st})
    wake = threading.Event()
    threading.Thread(target=sender, args=(wake, log), daemon=True).start()
    threading.Thread(target=sweep_log, args=(log,), daemon=True).start()
    while True:
        t0 = time.time()
        try:
            c0 = time.process_time()
            one_pass(st, log=log)
            st["last"]["cpu"] = round(time.process_time() - c0, 3)
            write_json(state_path(), st)
            bad_since, told = None, False
            wake.set()
            q = queued()
            old = time.time() - q[0][0] / 1000.0 if q else 0
            if old > STUCK and not stuck:
                tell_manager("STORE FEED: Drive has taken no file for %d minutes, %d wait on the Razer; "
                             "they follow by themselves" % (old / 60, len(q)))
            stuck = old > STUCK
        except Exception as e:
            bad_since = bad_since or t0
            log("%s pass failed: %s: %s" % (time.strftime("%m-%d %H:%M:%S"), type(e).__name__, e))
            if not told and t0 - bad_since > 900:
                told = True
                tell_manager("STORE FEED to the desktop has failed for 15 minutes: %s: %s" % (type(e).__name__, e))
        time.sleep(max(5.0, EVERY - (time.time() - t0)))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args(argv)
    if a.status:
        st = read_json(state_path(), {}) or {}
        print(json.dumps({"last": st.get("last"), "groups": st.get("groups"), "proved": len(st.get("checked") or {}),
                          "waiting": len(queued()), "last_send": (read_json(send_path(), {}) or {}).get("last_send"),
                          "other_pc": read_json(os.path.join(DRIVE, "back", "copy_status.json"))}, indent=1))
        return 0
    if a.once:
        st = read_json(state_path(), {}) or {}
        lock = one_instance("store_feed", STATE_DIR)
        if lock is None:
            print("the feed is running: --once would send the same numbers beside it")
            return 1
        print(one_pass(st))
        write_json(state_path(), st)
        ds = read_json(send_path(), {}) or {}
        print(drive_work(ds))
        write_json(send_path(), ds)
        return 0
    if sys.stdout is None or os.environ.get("EDGELOG_STORE_FEED_LOG") or not sys.stdout.isatty():
        os.makedirs(STATE_DIR, exist_ok=True)    # pythonw has no console: a small log of its own
        p = os.path.join(STATE_DIR, "store_feed.log")
        if os.path.exists(p) and os.path.getsize(p) > 2e6:
            os.replace(p, p + ".1")
        sys.stdout = sys.stderr = open(p, "a", encoding="utf-8", buffering=1)
    return loop()


if __name__ == "__main__":
    sys.exit(main())
