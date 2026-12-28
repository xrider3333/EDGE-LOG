"""One short write to the price-file registry (optimizer_history.db) that survives a busy database.

Board 417, 2026-12-28. The registry has one writer at a time. Between October and December the evening
refresh met "database is locked" 16 times (11 in the 2m-60m build): the price file was already written,
its registry row was not, and the program died there, so the files after it were not built in that pass.
The log never said who was writing. registry_write() tries again, names the EDGE-LOG programs running at
that moment, and tells the caller instead of ending the program.
"""
import os
import sqlite3
import time

TRIES, WAIT_S = 4, 40.0


def running_programs():
    """The Python scripts running now (names only, never their arguments)."""
    try:
        import psutil
        out = {}
        for p in psutil.process_iter(["pid", "name", "cmdline"]):
            if p.info["pid"] == os.getpid() or not (p.info["name"] or "").lower().startswith("python"):
                continue
            c = p.info["cmdline"] or []
            what = next((os.path.basename(a) for a in c[1:] if a.endswith(".py")), None)
            if what is None and "-m" in c[:-1]:
                what = c[c.index("-m") + 1]
            out.setdefault(what or "python", []).append(p.info["pid"])
        return ", ".join("%s (%s)" % (k, "pid %d" % v[0] if len(v) == 1 else "%d of them" % len(v))
                         for k, v in sorted(out.items())) or "no other Python program"
    except Exception:
        return "not known"


def registry_write(conn, write, label, log=print, tries=None, wait_s=None):
    """write(conn), then commit. True = stored. False = still locked after every try (undone, said in the
    log). Any other database error is raised as before."""
    tries, wait_s = tries or TRIES, WAIT_S if wait_s is None else wait_s
    old = conn.execute("PRAGMA busy_timeout").fetchone()[0]
    conn.execute("PRAGMA busy_timeout = %d" % int(wait_s * 1000))
    t0 = time.time()
    try:
        for i in range(tries):
            try:
                write(conn)
                conn.commit()
                if i:
                    log("  WARNING %s: registry row written after %.0f s of waiting" % (label, time.time() - t0))
                return True
            except sqlite3.OperationalError as e:
                conn.rollback()
                if "locked" not in str(e) and "busy" not in str(e):
                    raise
                if i == 0:
                    log("  WARNING %s: the registry is locked by another program, trying again. Running now: %s"
                        % (label, running_programs()))
        log("  FAILED %s: price file written, registry row NOT updated - locked for %.0f s"
            % (label, time.time() - t0))
        return False
    finally:
        conn.execute("PRAGMA busy_timeout = %d" % int(old))
