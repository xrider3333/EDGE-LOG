"""store_copy.py -- the OTHER PC's READ-ONLY copy of the Razer's store (board 411, 2026-12-28).

Applies the files tools/store_feed.py puts in the private Drive folder, in order, to a separate
SQLite file (default C:\\EdgeLog\\fs_copy\\mirror.db). The PC's own fs_mirror store is never touched.
The Razer is the only source: nothing here writes to Firestore or back to the store.

  python tools/store_copy.py             follow for ever (one instance; a second start exits at once)
  python tools/store_copy.py --once      take everything that is there, then stop
  python tools/store_copy.py --status    as of when, how far behind, last proof
  python tools/store_copy.py --speed     time one read, a list of runs, all run documents
  python tools/store_copy.py --speed --db <file>    the same on another store file (the Razer's own)
START  the full copy on Drive, then every file after its change number. In place: readers keep the
  same path and never see a half-applied file (one transaction per file).
A HOLE or a WRONG CHECKSUM: the full copy is taken again by itself, and MANAGER gets one line. What
  still differs after that is reported, not tried again until a newer full copy is on Drive.
  python tools/store_copy.py --snapshot FILE   a frozen, read-only copy for one job (a page round);
  FILE must not exist yet and lives outside the copy's folder. The job removes it when it is done.
Stdlib only.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import store_feed as F  # noqa: E402

COPY = os.environ.get("EDGELOG_STORE_COPY_DIR") or r"C:\EdgeLog\fs_copy"
DRIVES = [r"G:\My Drive\EdgeLog-data\fs_mirror", r"I:\My Drive\EdgeLog-data\fs_mirror"]
EVERY = 15.0
GAP_WAIT = 900.0                  # a missing file may still be on its way for this long


def db_path():
    return os.path.join(COPY, "mirror.db")


def drive():
    for d in ([os.environ["EDGELOG_STORE_FEED_DRIVE"]] if os.environ.get("EDGELOG_STORE_FEED_DRIVE") else DRIVES):
        if os.path.isdir(d):
            return d
    raise FileNotFoundError("the shared Drive folder EdgeLog-data\\fs_mirror is not there")


def open_rw():
    """The follower's own connection: the store's normal tables and indexes, plus copy_state."""
    import fs_mirror
    os.makedirs(COPY, exist_ok=True)
    con = fs_mirror.connect(db_path())
    con.isolation_level = None
    con.hold_limit = None                        # a private copy with one writer: a full fill takes its time
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("CREATE TABLE IF NOT EXISTS copy_state(k TEXT PRIMARY KEY, v TEXT NOT NULL)")
    return con


def state(con):
    try:
        return {k: json.loads(v) for k, v in con.execute("SELECT k,v FROM copy_state")}
    except sqlite3.OperationalError:
        return {}


def put_state(con, **kw):
    con.executemany("INSERT OR REPLACE INTO copy_state(k,v) VALUES(?,?)", [(k, json.dumps(v)) for k, v in kw.items()])


# ---- the full copy ------------------------------------------------------------------------------
def base_stamp(src):
    """Which full copy lies on Drive: [time, size]."""
    s = os.stat(os.path.join(src, "mirror.db"))
    return [round(s.st_mtime), s.st_size]


def take_base(con, src, log=print, why=None):
    """Make the copy equal to the full copy on Drive, inside one transaction. Returns its change number."""
    t0, base = time.time(), base_stamp(src)
    tmp = os.path.join(COPY, "base.db")
    shutil.copyfile(os.path.join(src, "mirror.db"), tmp)
    b = sqlite3.connect(tmp)
    try:
        if b.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
            raise ValueError("the full copy on Drive is damaged or still arriving")
        seq = int(b.execute("SELECT MAX(seq) FROM changes").fetchone()[0] or 0)
        as_of = b.execute("SELECT MAX(ts) FROM changes").fetchone()[0]
    finally:
        b.close()
    con.execute("ATTACH ? AS b", (tmp,))
    try:
        con.execute("BEGIN IMMEDIATE")
        con.execute("DELETE FROM docs WHERE path NOT IN (SELECT path FROM b.docs)")
        con.execute("INSERT OR REPLACE INTO docs(path,coll,id,data,update_time,pulled_at,dirty) "
                    "SELECT n.path,n.coll,n.id,n.data,n.update_time,n.pulled_at,0 FROM b.docs n "
                    "LEFT JOIN docs o ON o.path=n.path WHERE o.path IS NULL OR o.data<>n.data")
        con.execute("DELETE FROM pulls")
        if why:
            put_state(con, renewed={"at": time.time(), "why": why, "base": base})
        con.execute("INSERT INTO pulls(coll,at,n,mode) SELECT coll,at,n,mode FROM b.pulls")
        con.execute("DELETE FROM changes")
        con.execute("INSERT INTO changes(seq,path,op,ts) SELECT seq,path,op,ts FROM b.changes WHERE seq>?", (seq - 20000,))
        put_state(con, seq=seq, as_of=as_of, base_seq=seq, base_at=time.time(), proofs={}, bad={}, pos="")
        con.execute("COMMIT")
    except Exception:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.execute("DETACH b")
        os.remove(tmp)
    log("full copy taken: change %d, %.0f s" % (seq, time.time() - t0))
    return seq


# ---- the changes --------------------------------------------------------------------------------
def waiting(src, pos):
    """Feed files after `pos` ('<hour>/<ms>'), oldest first: [(pos, from, to, path)]. Only the hours
    not yet finished are listed, so an idle look costs one small folder."""
    root, out = os.path.join(src, "feed"), []
    try:
        hours = sorted(d for d in os.listdir(root) if len(d) == 11 and d >= pos[:11])
    except OSError:
        return []
    for h in hours:
        for f in os.listdir(os.path.join(root, h)):
            if not (f.startswith("f_") and f.endswith(".json.gz")):
                continue
            a = f[:-8].split("_")
            p = "%s/%015d" % (h, int(a[3]))
            if p > pos:
                out.append((p, int(a[1]), int(a[2]), os.path.join(root, h, f)))
    return sorted(out)


def apply(con, d, pos):
    """One file, one transaction. Returns the groups that differ (after the file's own proofs)."""
    st = state(con)
    con.execute("BEGIN IMMEDIATE")
    try:
        for p, data, ut, at in d["docs"]:
            if data is None:
                con.execute("DELETE FROM docs WHERE path=?", (p,))
            else:
                coll, i = p.rsplit("/", 1)
                con.execute("INSERT INTO docs(path,coll,id,data,update_time,pulled_at,dirty) VALUES(?,?,?,?,?,?,0) "
                            "ON CONFLICT(path) DO UPDATE SET data=excluded.data, update_time=excluded.update_time,"
                            "pulled_at=excluded.pulled_at", (p, coll, i, data, ut, at))
        con.executemany("INSERT OR REPLACE INTO changes(seq,path,op,ts) VALUES(?,?,?,?)", d["changes"])
        if "pulls" in d:
            con.execute("DELETE FROM pulls")
            con.executemany("INSERT INTO pulls(coll,at,n,mode) VALUES(?,?,?,?)", d["pulls"])
        proofs, bad = st.get("proofs") or {}, st.get("bad") or {}
        if d.get("checks"):
            rg = F.ranges(con)
            for g, (n, sha) in d["checks"].items():
                mine = F.proof(con, *rg[g]) if g in rg else [0, None]
                ok = mine[0] == n and (mine[1] == sha or n == 0)
                proofs[g] = {"at": d["as_of"], "seq": d["to"], "n": n, "ok": ok}
                if ok:
                    bad.pop(g, None)
                else:
                    bad[g] = {"razer": n, "copy": mine[0], "since": (bad.get(g) or {}).get("since") or d["as_of"]}
        put_state(con, seq=d["to"], as_of=d["as_of"], applied_at=time.time(), pos=pos, proofs=proofs, bad=bad)
        con.execute("COMMIT")
        return bad
    except Exception:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise


def side_files(src, mem):
    """Bring the inbox / board / task files over when the index changed; each is checked by its sha1."""
    ip = os.path.join(src, "files", "index.json")
    try:
        m = os.path.getmtime(ip)
    except OSError:
        return 0
    if mem.get("index") == m:
        return 0
    want, home, n, late = F.read_json(ip) or {}, os.path.join(COPY, "home"), 0, False
    have = mem.setdefault("files", F.read_json(os.path.join(COPY, "files.json"), {}) or {})
    for rel, w in want.items():
        if ".." in rel or ":" in rel or rel.startswith("/") or have.get(rel) == w["sha1"]:
            continue
        try:
            with open(os.path.join(src, "files", rel.replace("/", os.sep) + ".gz"), "rb") as f:
                raw = gzip.decompress(f.read())
        except (OSError, EOFError):
            late = True
            continue
        if hashlib.sha1(raw).hexdigest() != w["sha1"]:
            late = True                          # index and file cross on Drive: next look
            continue
        dst = os.path.join(home, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst + ".part", "wb") as f:
            f.write(raw)
        os.replace(dst + ".part", dst)
        os.utime(dst, (w["mtime"], w["mtime"]))
        have[rel] = w["sha1"]
        n += 1
    if n:
        F.write_json(os.path.join(COPY, "files.json"), have)
    if not late:
        mem["index"] = m
    return n


def catch_up(con, src, mem, log=print):
    """Apply everything that is there. Returns the number of files applied."""
    st = state(con)
    if "seq" not in st:
        take_base(con, src, log)
        st = state(con)
    n, seq = 0, st["seq"]
    todo = waiting(src, st.get("pos") or "")
    if todo and todo[-1][2] < seq and time.time() - st.get("base_at", 0) > GAP_WAIT:
        raise LookupError("the Razer's change numbers went back (%d, this copy is at %d): use --restart" % (todo[-1][2], seq))
    for k, (pos, frm, to, path) in enumerate(todo):
        if to < seq:                             # older than the full copy we started from
            continue
        if frm > seq:                            # a file in between is missing
            mem.setdefault("gap", time.time())
            if time.time() - mem["gap"] < GAP_WAIT:
                return n
            base = take_base(con, src, log, "changes %d to %d never arrived" % (seq, frm))
            mem.pop("gap", None)
            if base < frm and not any(f <= base <= t for _p, f, t, _x in todo):
                raise LookupError("changes %d to %d are missing on Drive and the full copy is older" % (seq, frm))
            return n + 1
        try:
            with open(path, "rb") as f:
                d = json.loads(gzip.decompress(f.read()).decode("utf-8", "surrogatepass"))
        except (OSError, EOFError, ValueError):  # still arriving
            return n
        t0 = time.time()
        bad = apply(con, d, pos)
        mem.pop("gap", None)
        seq, n = d["to"], n + 1
        mem.setdefault("lags", []).append(round(time.time() - d["as_of"], 1))
        del mem["lags"][:-200]
        if bad and d.get("checks") and (st.get("renewed") or {}).get("base") != base_stamp(src):
            take_base(con, src, log, "wrong checksum in %s at change %d" % (", ".join(sorted(bad)), seq))
            return n                             # the next look applies the files after it again
        if bad and d.get("checks") and bad != mem.get("said"):
            mem["said"] = json.loads(json.dumps(bad))
            log("%s DIFFERENT from the Razer: %s" % (time.strftime("%m-%d %H:%M:%S"), json.dumps(bad)))
        if k % 50 == 49:
            log("%d of %d files (last %.2f s)" % (k + 1, len(todo), time.time() - t0))
    return n


def report(con, src, mem, stopped=None):
    """back/copy_status.json: what the Razer (and MANAGER) can see of this copy."""
    st, lags = state(con) if con else {}, sorted(mem.get("lags") or [])
    pr = st.get("proofs") or {}
    F.write_json(os.path.join(src, "back", "copy_status.json"), {
        "at": time.time(), "pc": os.environ.get("COMPUTERNAME"), "seq": st.get("seq"), "as_of": st.get("as_of"),
        "behind_s": round(time.time() - st["as_of"], 1) if st.get("as_of") else None,
        "behind_median_s": lags[len(lags) // 2] if lags else None, "behind_worst_s": lags[-1] if lags else None,
        "proved": len(pr), "equal": sum(1 for p in pr.values() if p["ok"]), "bad": st.get("bad") or {},
        "renewed": st.get("renewed"), "stopped": stopped, "cpu_s": round(time.process_time(), 1), "up_s": round(time.time() - mem["t0"])})


def status_text(con, now=None):
    now, st = now or time.time(), state(con)
    if not st.get("as_of"):
        return "This PC has no copy of the Razer's data yet (start store_copy.py)."
    behind = now - st["as_of"]
    out = ["COPY of the Razer's data, read only. As of %s, %s behind."
           % (time.strftime("%H:%M:%S" if behind < 43200 else "%Y-%m-%d %H:%M", time.localtime(st["as_of"])),
              "%d s" % behind if behind < 600 else "%d min" % (behind / 60) if behind < 7200 else "%.1f h" % (behind / 3600))]
    if behind > 600:
        out.append("WARNING: more than 10 minutes behind - the Razer, Drive or the follower on this PC is not running.")
    pr = st.get("proofs") or {}
    if pr:
        out.append("Proof of a match: %d of %d parts equal to the Razer, last %s."
                   % (sum(1 for p in pr.values() if p["ok"]), len(pr),
                      time.strftime("%H:%M", time.localtime(max(p["at"] for p in pr.values())))))
        old = [g for g, p in pr.items() if now - p["at"] > 7200]
        if old:
            out.append("Not proved for over 2 hours: %s" % ", ".join(sorted(old)))
    else:
        out.append("Proof of a match: none yet.")
    for g, b in sorted((st.get("bad") or {}).items()):
        out.append("DIFFERENT: %s - Razer %s documents, copy %s, since %s"
                   % (g, b["razer"], b["copy"], time.strftime("%m-%d %H:%M", time.localtime(b["since"]))))
    for c, n, b in con.execute("SELECT coll,COUNT(*),SUM(LENGTH(data)) FROM docs WHERE coll NOT LIKE '%/%' GROUP BY coll"):
        out.append("  %-18s %6d docs %8.1f MB" % (c, n, (b or 0) / 1e6))
    return "\n".join(out)


def snapshot(dst):
    """A frozen copy of this moment in ONE file, marked read-only."""
    dst = os.path.abspath(dst)
    if os.path.exists(dst):
        raise FileExistsError("%s exists already: a snapshot is never overwritten" % dst)
    if os.path.dirname(dst).lower() == os.path.abspath(COPY).lower():
        raise ValueError("put the snapshot in the job's own folder, not in %s" % COPY)
    src, out = F.ro(db_path()), sqlite3.connect(dst + ".part")
    try:
        src.backup(out)
        out.execute("PRAGMA journal_mode=DELETE")
        st = state(out)
    finally:
        out.close()
        src.close()
    os.replace(dst + ".part", dst)
    os.chmod(dst, 0o444)
    return st


def speed(path, rounds=5):
    """Median milliseconds, each read twice as the tools do it (open, read, parse)."""
    import fs_mirror
    ids = [r[0] for r in F.ro(path).execute("SELECT id FROM docs WHERE coll='runs' ORDER BY length(data) DESC")]

    def con():
        c = F.ro(path)
        c.row_factory = sqlite3.Row
        return c

    def one():
        fs_mirror.get(con(), "runs/" + ids[len(ids) // 2])

    def runs50():
        fs_mirror.ls(con(), "runs", None, "timestamp", True, 50, ["strategy", "timestamp", "famKey", "famSeq"])

    def all_runs():
        return [json.loads(r[0]) for r in con().execute(
            "SELECT data FROM docs WHERE (path>='runs/' AND path<'runs0') OR (path>='meta/' AND path<'meta0')")]

    def disk_only():
        return [r[0] for r in con().execute(
            "SELECT data FROM docs WHERE (path>='runs/' AND path<'runs0') OR (path>='meta/' AND path<'meta0')")]
    out = {"runs": len(ids), "pc": os.environ.get("COMPUTERNAME"), "cores": os.cpu_count()}
    for name, fn, k in (("one run document", one, rounds), ("list of 50 runs", runs50, rounds),
                        ("all run + meta documents, read and unpacked", all_runs, 3),
                        ("all run + meta documents, disk part only", disk_only, 3)):
        ts = []
        for _ in range(k):
            t = time.perf_counter()
            fn()
            ts.append((time.perf_counter() - t) * 1000)
        out[name] = {"first_ms": round(ts[0], 1), "median_ms": round(sorted(ts)[k // 2], 1)}
    return out


def loop(log=print):
    lock = F.one_instance("store_copy", COPY)
    if lock is None:
        log("already running")
        return 0
    F.low_priority()
    mem, con, last_rep, last_bad, fails = {"t0": time.time()}, None, 0.0, None, 0
    while True:
        try:
            src = drive()
            con = con or open_rw()
            catch_up(con, src, mem, log)
            side_files(src, mem)
            fails = 0
            now_st = state(con)
            bad = [now_st.get("bad") or {}, now_st.get("renewed")]
            if time.time() - last_rep > 600 or bad != last_bad:
                report(con, src, mem)
                last_rep, last_bad = time.time(), bad
        except Exception as e:
            fails += 1
            if fails in (1, 20) or fails % 240 == 0:
                log("%s %s: %s" % (time.strftime("%m-%d %H:%M:%S"), type(e).__name__, e))
            if fails == 20:                      # five minutes
                try:
                    report(con, drive(), mem, "%s: %s" % (type(e).__name__, e))
                except Exception:
                    pass
            if con is not None and isinstance(e, sqlite3.Error):
                con.close()
                con = None
        time.sleep(EVERY)


def main(argv=None):
    ap = argparse.ArgumentParser()
    for f in ("once", "status", "speed", "restart"):
        ap.add_argument("--" + f, action="store_true")
    ap.add_argument("--db")
    ap.add_argument("--snapshot", metavar="FILE")
    a = ap.parse_args(argv)
    if a.status:
        if not os.path.exists(db_path()):
            print("no copy at %s" % db_path())
            return 1
        print(status_text(F.ro(db_path())))
        return 0
    if a.snapshot:
        st = snapshot(a.snapshot)
        print("%s: change %s, as of %s" % (a.snapshot, st.get("seq"), time.strftime(
            "%Y-%m-%d %H:%M:%S", time.localtime(st.get("as_of") or 0))))
        return 0
    if a.speed:
        print(json.dumps(speed(a.db or db_path()), indent=1))
        return 0
    if a.restart:                                # safe beside a running follower: one transaction
        take_base(open_rw(), drive())
        return 0
    if a.once:
        con, mem = open_rw(), {"t0": time.time()}
        n = catch_up(con, drive(), mem)
        k = side_files(drive(), mem)
        print("%d files applied, %d side files" % (n, k))
        print(status_text(con))
        return 0
    if sys.stdout is None or not sys.stdout.isatty():
        os.makedirs(COPY, exist_ok=True)
        p = os.path.join(COPY, "store_copy.log")
        if os.path.exists(p) and os.path.getsize(p) > 2e6:
            os.replace(p, p + ".1")
        sys.stdout = sys.stderr = open(p, "a", encoding="utf-8", buffering=1)
    return loop()


if __name__ == "__main__":
    sys.exit(main())
