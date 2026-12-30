# -*- coding: utf-8 -*-
"""fs_mirror.py -- a LOCAL mirror image of the EDGE-LOG Firestore, so chats and research tools stop
spending the free tier (50k reads / 20k writes a Pacific day) on lookups and small updates.

Owner ask 2026-11-29: "build a mirror image ... sync the EL firestore once a day or so to keep the
site up to date."

HOW IT WORKS
  * One SQLite file, <EDGELOG_HOME>/fs_mirror/mirror.db (default C:\\EdgeLog, off OneDrive, WAL).
    Every mirrored doc is one row: its path under users/{uid}/ and its fields as JSON.
  * READS (get / ls / the MCP tools) touch only that file: zero Firestore reads.
  * WRITES (put) change the local row at once and queue ONE line in an outbox. Nothing reaches
    Firestore - or the site - until `push`. Many writes to one doc collapse into ONE Firestore write.
  * `pull` refreshes the mirror from Firestore; `push` sends the outbox; `sync` = push then pull.
    Run sync once a day, after the close.

WHAT MUST NOT GO THROUGH THE MIRROR (put refuses these - see LIVE_DENY)
  The job queue, runner commands, the quiet switch, paper trades and reports, the box / executor
  docs, counters and every *_req doc are LIVE: the runner, the box or the page act on them within
  seconds. A day-late write there is a missed job or a wrong lease. Those keep writing Firestore.

BUDGET
  pull and push run under api/fs_usage.py as caller 'fs_mirror' (counted in C:/EdgeLog/fs_usage, and
  stopped by the same quota breaker as every other non-live job). A pull also refuses to start when
  the collection would take the day past the reserve, and stops at --max-reads.
  `runs` pulls only docs newer than the last pull (by `timestamp`) unless --full; other collections
  pull whole. Only a whole pull notices a doc deleted upstream.

CONFLICTS
  push is last-write-wins: `put --replace` overwrites the Firestore doc, the default (merge) changes
  only the fields given. A pull never overwrites a doc that still has unpushed local changes.

    python tools/fs_mirror.py status
    python tools/fs_mirror.py pull [meta runs ...] [--full] [--max-reads 10000]
    python tools/fs_mirror.py push [--dry] [--max-writes 2000]
    python tools/fs_mirror.py sync
    python tools/fs_mirror.py get meta/runboard_watch
    python tools/fs_mirror.py ls runs --limit 5 --fields name,famKey --where famKey == NOISE
    python tools/fs_mirror.py put meta/some_doc '{"a": 1}' --from NOISE [--replace]

Credentials: serviceAccount.json at the repo root (same lookup as tools/runboard_watch.py). Never
print, copy or commit them. The MCP face of this module is tools/fs_mirror_mcp.py.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import fnmatch
import json
import os
import re
import sqlite3
import sys
import threading
import time
import weakref

UID = "IO0K35JpLIcH9YK4C0pMNYUzZOM2"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = r"C:\Users\xride\OneDrive\Desktop\EDGE-LOG"
CALLER = "fs_mirror"

# Collections a plain `pull` / `sync` refreshes. Anything else: name it on the command line.
DEFAULT_PULL = ["meta", "runs", "board", "trades", "missed_trades", "lessons", "research_runs"]
INCREMENTAL = {"runs": "timestamp", "research_runs": "sync_at"}   # collection -> field that only grows
BACKUP_KEEP = 3
# Only the daily files count: a hand-made copy in the same folder (mirror_before_n24_1227.db, 12-27 19:25)
# passed for the day's backup, so 12-28 had none, and it took one of the three kept places.
DAILY_BACKUP = re.compile(r"mirror_\d{8}\.db$")
MAX_READS = 10000                            # per pull invocation
MAX_WRITES = 2000                            # per push invocation
HEADROOM = 2000                              # stay this far under the breaker's reserve
BATCH = 400
# PACKAGE SIZE (12-30). Firestore refuses a commit whose whole transaction is too big, and what counts is not
# only the text: every field also costs index entries, and an overwrite the entries of the old version. 63 book
# runs plus two 306 kB docs (2.4 MB of text) were refused, and as the same package came first every minute,
# nothing of any chat reached Firestore for 15 minutes. The estimate is rough on purpose: push() halves what is
# refused all the same.
PACK_COST = 1500000                          # one package holds at most this much: text bytes + FIELD_COST a field
FIELD_COST = 64
REFUSED_REST = 1800                          # a doc Firestore refuses even alone is tried again this often (s)
REFUSED_STOP = 20                            # this many refusals in a pass and nothing sent: it is not the docs
LATE_AFTER = 900                             # a change waiting longer than this is reported (s)

# Paths (fnmatch, relative to users/{uid}/) that are live and may never be written via the mirror.
LIVE_DENY = [
    "backtests/*", "commands/*", "control/*", "paper_trades/*", "paper_reports/*", "paper_bundle/*",
    "trade_bars/*", "qqq_bars/*", "familyCounters/*",
    "meta/qqq_*", "meta/books_toggle*", "meta/book_legs", "meta/nt_*", "meta/webull_sync",
    "meta/paper_state", "meta/run_counter", "meta/runner_probe", "meta/pc_load",
    "meta/trades_index*", "meta/board_index*", "meta/runs_index*", "meta/fs_usage_*",
    "meta/clients_*", "meta/*_req", "meta/strategies", "meta/masters",
]

OPS = ("==", "!=", "<", "<=", ">", ">=", "in", "contains")
LF = chr(10)
OWN_PROCESS = False                          # True in the mirror's own CLI / MCP process (see _usage)


class MirrorError(ValueError):
    """A request the mirror refuses (bad path, live path, over budget)."""


# ---- paths ------------------------------------------------------------------------------------
def home():
    return os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"


def db_path():
    return os.environ.get("EDGELOG_FS_MIRROR_DB") or os.path.join(home(), "fs_mirror", "mirror.db")


def _segments(path):
    if not isinstance(path, str):
        raise MirrorError("path must be a string")
    p = path.strip().strip("/")
    pre = "users/%s/" % UID
    if p.startswith(pre):
        p = p[len(pre):]
    segs = p.split("/")
    if not p or any((not s) or s in (".", "..") or s.startswith("__") for s in segs):
        raise MirrorError("bad path %r" % path)
    return segs


def doc_path(path):
    segs = _segments(path)
    if len(segs) % 2:
        raise MirrorError("%r is a collection, not a document (need collection/doc)" % path)
    return "/".join(segs)


def coll_path(path):
    segs = _segments(path)
    if len(segs) % 2 == 0:
        raise MirrorError("%r is a document, not a collection" % path)
    return "/".join(segs)


def is_live(path):
    return any(fnmatch.fnmatchcase(path, pat) for pat in LIVE_DENY)


# ---- Firestore value <-> JSON -----------------------------------------------------------------
def enc(v):
    if isinstance(v, dict):
        return {str(k): enc(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [enc(x) for x in v]
    if isinstance(v, datetime.datetime):
        return {"__fs__": "ts", "v": v.isoformat()}
    if isinstance(v, (bytes, bytearray)):
        return {"__fs__": "bytes", "v": base64.b64encode(bytes(v)).decode("ascii")}
    if hasattr(v, "latitude") and hasattr(v, "longitude"):
        return {"__fs__": "geo", "v": [v.latitude, v.longitude]}
    if hasattr(v, "path") and hasattr(v, "id") and not isinstance(v, (str, int, float, bool)):
        return {"__fs__": "ref", "v": v.path}
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    return {"__fs__": "repr", "v": repr(v)}


def dec(v, db=None):
    if isinstance(v, list):
        return [dec(x, db) for x in v]
    if isinstance(v, dict):
        t = v.get("__fs__")
        if t is None:
            return {k: dec(x, db) for k, x in v.items()}
        if t == "ts":
            return datetime.datetime.fromisoformat(v["v"])
        if t == "bytes":
            return base64.b64decode(v["v"])
        if t == "geo":
            from google.cloud.firestore_v1 import GeoPoint
            return GeoPoint(v["v"][0], v["v"][1])
        if t == "ref" and db is not None:
            return db.document(v["v"])
        return v["v"]
    return v


def _plain(v):
    """A comparable Python value for filters: timestamps compare as their ISO text."""
    if isinstance(v, dict) and v.get("__fs__") in ("ts", "ref", "repr"):
        return v["v"]
    return v


def deep_merge(a, b):
    """Firestore merge=True: maps merge key by key, everything else (lists too) is replaced."""
    out = dict(a)
    for k, x in b.items():
        if isinstance(x, dict) and isinstance(out.get(k), dict) and "__fs__" not in x:
            out[k] = deep_merge(out[k], x)
        else:
            out[k] = x
    return out


def field(d, name):
    cur = d
    for part in name.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


# ---- the store --------------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS docs(path TEXT PRIMARY KEY, coll TEXT NOT NULL, id TEXT NOT NULL,
  data TEXT NOT NULL, update_time TEXT, pulled_at REAL, dirty INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS docs_coll ON docs(coll);
CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL,
  op TEXT NOT NULL, data TEXT NOT NULL, sender TEXT, ts REAL NOT NULL, pushed_at REAL);
CREATE INDEX IF NOT EXISTS outbox_open ON outbox(pushed_at, id);
CREATE TABLE IF NOT EXISTS pulls(coll TEXT PRIMARY KEY, at REAL, n INTEGER, mode TEXT, cursor TEXT);
CREATE TABLE IF NOT EXISTS changes(seq INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL,
  op TEXT NOT NULL, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS fps(path TEXT PRIMARY KEY, fp TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS live(coll TEXT PRIMARY KEY, at REAL NOT NULL);
"""
CHANGES_KEEP = 200000                        # change-feed rows kept (older ones are trimmed)

# HOT ORDER FIELDS (store scope step 4, 12-15): the page's "newest first" reads - BUILDER latest-10,
# the 3-run check and lite-75 (runs by timestamp), backtests newest-12 (createdAt), the paper board's
# newest trades (paper_trades by entryTime) - order a collection by a field INSIDE docs.data, so SQLite
# parsed every doc of the collection (runs 183 MB) for each one. Each pair gets a partial expression
# index on the scan's own sort key (_SORT_G / _SORT_K below, the paths written into the SQL), and
# _ls_sql asks with the identical text, so the planner reads the newest rows straight off the index.
# The index is a speedup only: without it (an old store, a failed build) the same SQL gives the same rows.
HOT_ORDER = (("runs", "timestamp"), ("backtests", "createdAt"), ("paper_trades", "entryTime"))
_MIGRATED = set()                            # store files this process has checked the indexes of
LAST_MIGRATION = {}                          # {path, built, errors, sec} of the last check (the store logs it)


# WHO HOLDS THE WRITE LOCK (board 417, 2026-12-28). SQLite has ONE writer at a time. On 12-28 the
# restarted runner took the lock and only then unpacked 167 MB of job docs: no write from 14:23:39 to
# 14:28:27, and nothing said who it was. Every connection of connect() is now watched by one small
# thread in its own process:
#   open over HOLD_NOTE s   -> writer_hold.json beside the store: program, pid, since, the code line
#   open over HOLD_LIMIT s  -> taken back (rollback); the owner's next statement or commit raises
#                              WriteLockLost, so nothing half-done is ever stored
# and a write that waits over WAIT_NOTE s writes the holder's name to lock_waits.log (begin()).
HOLD_NOTE, HOLD_LIMIT, WAIT_NOTE = 3.0, 10.0, 5.0
_WATCH = {"cons": weakref.WeakSet(), "thread": None}
_WATCH_LOCK = threading.Lock()


class WriteLockLost(sqlite3.OperationalError):
    """This program held the store's write lock too long; its open write was undone."""


class _Con(sqlite3.Connection):
    epoch = 0                                # +1 at every commit / rollback: a new write is a new hold
    lost = False
    hold_limit = -1.0                        # -1 = HOLD_LIMIT; None = no limit (a private copy)
    store = owner = None

    def _check(self):
        if self.lost:
            raise WriteLockLost("database write lock held over %.0f s: this write was undone" % HOLD_LIMIT)

    def execute(self, *a):
        self._check()
        return super().execute(*a)

    def executemany(self, *a):
        self._check()
        return super().executemany(*a)

    def rollback(self):
        self.epoch += 1
        super().rollback()
        self.lost = False

    def commit(self):
        if self.lost:
            self.rollback()
            raise WriteLockLost("database write lock held over %.0f s: this write was undone" % HOLD_LIMIT)
        self.epoch += 1
        super().commit()

    def __exit__(self, et, ev, tb):
        if et is None:
            self.commit()
        else:
            self.rollback()
        return False


def _hold_file(store):
    return os.path.join(os.path.dirname(os.path.abspath(store)), "writer_hold.json")


def _program():
    a = [os.path.basename(x) if i == 0 else x for i, x in enumerate(sys.argv[:4])]
    return " ".join(a)[:160] or "python"


def _code_line(tid):
    """The deepest lines of our own code the thread is in right now."""
    f, out = sys._current_frames().get(tid), []
    while f is not None and len(out) < 4:
        fn = f.f_code.co_filename
        if "site-packages" not in fn and os.sep + "Lib" + os.sep not in fn:
            out.append("%s:%d %s" % (os.path.basename(fn), f.f_lineno, f.f_code.co_name))
        f = f.f_back
    return " < ".join(out)


def _log_wait(store, line):
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(store)), "lock_waits.log")
        if os.path.exists(p) and os.path.getsize(p) > 1000000:
            os.replace(p, p + ".1")
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), line))
    except OSError:
        pass


def _watch_step(seen, now=None):
    """One look at every open connection. seen: {id(con): [epoch, first seen in a write, noted, taken, store]}"""
    now, live = now or time.monotonic(), set()
    for con in list(_WATCH["cons"]):
        k = id(con)
        try:
            if not con.in_transaction:
                raise ValueError
        except Exception:                    # no write open, or closed
            h = seen.pop(k, None)
            if h and h[2]:
                _hold_done(h[4], now - h[1])
            continue
        live.add(k)
        h = seen.get(k)
        if h is None or h[0] != con.epoch:
            if h and h[2]:
                _hold_done(h[4], now - h[1])
            seen[k] = [con.epoch, now, False, False, con.store]
            continue
        held = now - h[1]
        if held > HOLD_NOTE:                 # written anew each look: an old note = its program is gone
            h[2] = True
            try:
                with open(_hold_file(con.store), "w", encoding="utf-8") as f:
                    json.dump({"pid": os.getpid(), "program": _program(), "since": time.time() - held,
                               "where": _code_line(con.owner)}, f)
            except OSError:
                pass
        limit = HOLD_LIMIT if con.hold_limit == -1.0 else con.hold_limit
        if limit is not None and held > limit and not h[3]:
            h[3] = True
            _log_wait(con.store, "TAKEN BACK after %.0f s from pid %d (%s) at %s" % (held, os.getpid(), _program(), _code_line(con.owner)))
            con.lost = True                  # first the mark, then the undo: the owner cannot write on
            try:
                sqlite3.Connection.rollback(con)
            except sqlite3.Error as e:
                _log_wait(con.store, "  could not undo it: %s" % e)
    for k in [k for k in seen if k not in live]:
        h = seen.pop(k)
        if h[2]:                             # the connection went away with its write
            _hold_done(h[4], now - h[1])


def _hold_done(store, held):
    _log_wait(store, "held %.0f s by pid %d (%s)" % (held, os.getpid(), _program()))
    try:
        os.remove(_hold_file(store))
    except OSError:
        pass


def _watch_loop():
    seen, idle, told = {}, 0, False
    while True:
        time.sleep(0.5)
        try:
            _watch_step(seen)
        except Exception as e:           # never silent: a dead watch is no watch
            if not told:
                told = True
                _log_wait(db_path(), "the write watch failed: %s: %s" % (type(e).__name__, e))
        with _WATCH_LOCK:
            idle = 0 if len(_WATCH["cons"]) else idle + 1
            if idle > 10:                    # nothing open for 5 s: the next connect() starts it again
                _WATCH["thread"] = None
                return


def _watch(con, store):
    con.store, con.owner = store, threading.get_ident()
    with _WATCH_LOCK:
        _WATCH["cons"].add(con)
        if _WATCH["thread"] is None:
            _WATCH["thread"] = threading.Thread(target=_watch_loop, name="store-write-watch", daemon=True)
            _WATCH["thread"].start()


def holder(store=None):
    """One line about who holds the write lock, from the holder's own note."""
    p = _hold_file(store or db_path())
    try:
        if time.time() - os.path.getmtime(p) > 30:
            raise ValueError("left over")
        with open(p, encoding="utf-8") as f:
            h = json.load(f)
        return "%s, pid %s, for %.0f s, at %s" % (h["program"], h["pid"], time.time() - h["since"], h["where"] or "?")
    except (OSError, ValueError, KeyError):
        return "a program that did not open the store through fs_mirror.connect()"


def connect(path=None):
    p = path or db_path()
    if p != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    # check_same_thread=False: only the watch thread uses it, to undo a write held too long.
    # IMMEDIATE: a write that begins by itself waits for the lock BEFORE it counts as open.
    con = sqlite3.connect(p, timeout=30, factory=_Con, check_same_thread=False, isolation_level="IMMEDIATE")
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    if p not in _MIGRATED:                   # the hot-field indexes: checked once per process per store
        _MIGRATED.add(p)
        t0 = time.time()
        built, errors = ensure_indexes(con)
        LAST_MIGRATION.update(path=p, built=built, errors=errors, sec=round(time.time() - t0, 2))
    if p != ":memory:":
        _watch(con, p)
    return con


def _dumps(d):
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def get(con, path):
    r = con.execute("SELECT data FROM docs WHERE path=?", (doc_path(path),)).fetchone()
    return json.loads(r["data"]) if r else None


def updated_at(con, paths):
    """{path: (unix time of the last known change or None, older Firestore stamp or None)}.

    Neither stored time is the answer alone: a local write moves pulled_at but leaves update_time (the
    Firestore stamp) where it was, and a pull moves pulled_at on docs nobody changed. So: a doc last
    stored by its collection's pull, or stored within 2 minutes of its stamp, is as old as the stamp;
    any other was saved on this PC after it, and the stamp is returned beside that time. A data_put
    moves neither, so its outbox time counts too."""
    paths, out = [doc_path(p) for p in paths], {}
    pulls = {r["coll"]: r["at"] for r in con.execute("SELECT coll, at FROM pulls")}
    for i in range(0, len(paths), _IDS_CHUNK):
        part = paths[i:i + _IDS_CHUNK]
        marks = ",".join("?" * len(part))
        puts = dict(tuple(r) for r in con.execute(
            "SELECT path, MAX(ts) FROM outbox WHERE path IN (%s) GROUP BY path" % marks, part))
        for r in con.execute("SELECT path, coll, update_time, pulled_at FROM docs WHERE path IN (%s)" % marks, part):
            w = _when(r["update_time"])
            if w is not None and w.tzinfo is None:
                w = w.replace(tzinfo=datetime.timezone.utc)
            stamp, at = w.timestamp() if w else None, r["pulled_at"]
            if stamp and (at is None or at == pulls.get(r["coll"]) or at - stamp < 120):
                at = stamp
            put_ts = puts.get(r["path"])
            if put_ts and (at is None or put_ts > at):
                at = put_ts
            out[r["path"]] = (at, stamp if stamp and at - stamp >= 120 else None)
    return out


def _match(d, did, where):
    for f, op, want in where:
        have = did if f == "__id__" else _plain(field(d, f))
        try:
            if op == "==":
                ok = have == want
            elif op == "!=":
                ok = have != want
            elif op == "in":
                ok = have in want
            elif op == "contains":
                ok = have is not None and want in have
            elif have is None:
                ok = False
            else:
                ok = {"<": have < want, "<=": have <= want, ">": have > want, ">=": have >= want}[op]
        except TypeError:
            ok = False
        if not ok:
            return False
    return True


def _sort_key(v):
    v = _plain(v)
    if v is None:
        return (0, 0, "")
    if isinstance(v, bool) or isinstance(v, (int, float)):
        return (1, float(v), "")
    return (2, 0, str(v))


def ls(con, coll, where=None, order_by=None, desc=False, limit=None, fields=None, strict=False):
    """Docs of one mirrored collection as [(id, data)], filtered and ordered in Python.
    strict=True orders the way Firestore does: a doc without the order field is left out."""
    where = [tuple(w) for w in (where or [])]
    for w in where:
        if len(w) != 3 or w[1] not in OPS:
            raise MirrorError("where items are [field, op, value] with op in %s" % (OPS,))
    cp = coll_path(coll)
    # LIMIT PUSHED INTO SQL (store scope 12-15): with no filter, SQLite orders the collection and
    # applies the limit in ONE statement, so `runs?limit=5` no longer steps through every id (one
    # GIL handoff per row in the runner process) and only the rows kept are read in full. Same rows,
    # same order, same values as the scan below; anything it cannot order exactly goes to the scan.
    if not where and limit is not None:
        try:
            got = _ls_sql(con, cp, order_by, desc, limit, fields, strict)
        except (sqlite3.Error, ValueError):
            got = None
        if got is not None:
            return got
    # FAST PATH: have SQLite pull out only the fields the filter / order / projection needs, so a
    # collection of large docs (runs = 150 MB) is not parsed in Python; whole docs are then loaded
    # only for the rows that survive the limit. Falls back to the plain scan if SQLite cannot
    # read a doc as JSON (e.g. a NaN in it).
    need = []
    for n in [w[0] for w in where] + ([order_by] if order_by else []) + list(fields or []):
        if n != "__id__" and n not in need:
            need.append(n)
    rows = None
    if need or limit is not None:
        try:
            sql = "SELECT id%s FROM docs WHERE coll=? ORDER BY id" % "".join(", data -> ?" for _ in need)
            rows = []
            for r in con.execute(sql, [_jpath(n) for n in need] + [cp]):
                d = {}
                for n, v in zip(need, tuple(r)[1:]):
                    if v is not None:
                        _set_path(d, n, json.loads(v))
                if _match(d, r["id"], where):
                    rows.append((r["id"], d))
        except (sqlite3.Error, ValueError):
            rows = None
    slim = rows is not None
    if rows is None:
        rows = []
        for r in con.execute("SELECT id, data FROM docs WHERE coll=? ORDER BY id", (cp,)):
            d = json.loads(r["data"])
            if _match(d, r["id"], where):
                rows.append((r["id"], d))
    if order_by:
        if strict and order_by != "__id__":
            rows = [x for x in rows if field(x[1], order_by) is not None]
        rows.sort(key=lambda x: _sort_key(x[0] if order_by == "__id__" else field(x[1], order_by)),
                  reverse=bool(desc))
    elif desc:
        rows.reverse()
    if limit is not None:
        rows = rows[:max(0, int(limit))]
    if fields:
        rows = [(i, {f: field(d, f) for f in fields}) for i, d in rows]
    elif slim:
        full = []
        for i, _d in rows:
            r = con.execute("SELECT data FROM docs WHERE path=?", (cp + "/" + i,)).fetchone()
            if r:
                full.append((i, json.loads(r["data"])))
        rows = full
    return rows


def _jpath(name):
    return "$" + "".join('."%s"' % p.replace('"', "") for p in name.split("."))


# The scan's _sort_key, in SQL: group 0 = missing / null, 1 = a number or bool (compared as a float),
# 2 = text (a timestamp / ref / repr compares as its "v" text); ties keep id order. Group 3 = a value
# the scan would compare by its Python repr (a map, a list, an odd marker): the query is then
# answered by the scan instead (the window flag says so before any row is used).
_SORT_G = ("CASE json_type(data, :p) WHEN 'integer' THEN 1 WHEN 'real' THEN 1 WHEN 'true' THEN 1 "
           "WHEN 'false' THEN 1 WHEN 'text' THEN 2 WHEN 'object' THEN CASE WHEN json_extract(data, :pfs) "
           "IN ('ts','ref','repr') AND json_type(data, :pv) = 'text' THEN 2 ELSE 3 END "
           "WHEN 'array' THEN 3 ELSE 0 END")
_SORT_K = ("CASE json_type(data, :p) WHEN 'text' THEN json_extract(data, :p) WHEN 'object' THEN "
           "json_extract(data, :pv) WHEN 'array' THEN NULL ELSE CAST(json_extract(data, :p) AS REAL) END")
_IDS_CHUNK = 200


def _ls_sql(con, cp, order_by, desc, limit, fields, strict):
    """ls() without a filter but with a limit, ordered and limited by SQLite. None = use the scan."""
    n = max(0, int(limit))
    if n == 0:
        return []
    if not order_by or order_by == "__id__":
        ids = [r[0] for r in con.execute("SELECT id FROM docs WHERE coll=? ORDER BY id %s LIMIT ?"
                                         % ("DESC" if desc else "ASC"), (cp, n))]
    elif (cp, order_by) in HOT_ORDER:
        # same groups, keys and order as the query below, in the exact text of the hot index
        g, k = _sort_sql(order_by)
        c, d = _lit(cp), ("DESC" if desc else "ASC")
        if con.execute("SELECT 1 FROM docs WHERE coll=%s AND (%s) = 3 LIMIT 1" % (c, g)).fetchone():
            return None
        ids = [r[0] for r in con.execute(
            "SELECT id FROM docs WHERE coll=%s%s ORDER BY (%s) %s, (%s) %s, id ASC LIMIT ?"
            % (c, (" AND (%s) != 0" % g) if strict else "", g, d, k, d), (n,))]
    else:
        p = _jpath(order_by)
        args = {"p": p, "pfs": p + '."__fs__"', "pv": p + '."v"', "c": cp, "n": n}
        d = "DESC" if desc else "ASC"
        sql = ("SELECT id, MAX(g = 3) OVER () AS odd FROM (SELECT id, %s AS g, %s AS k FROM docs WHERE coll=:c)"
               "%s ORDER BY g %s, k %s, id ASC LIMIT :n" % (_SORT_G, _SORT_K, " WHERE g != 0" if strict else "", d, d))
        rows = con.execute(sql, args).fetchall()
        if rows and rows[0][1]:
            return None
        ids = [r[0] for r in rows]
    return _rows_for(con, cp, ids, fields)


def _lit(s):
    return "'" + str(s).replace("'", "''") + "'"


def _sort_sql(order_by):
    """(_SORT_G, _SORT_K) for this field with its JSON paths written in as SQL literals: an index
    expression cannot hold a bound parameter, and the planner uses an expression index only for the
    identical expression text."""
    p = _jpath(order_by)
    out = []
    for e in (_SORT_G, _SORT_K):
        for name, path in ((":pfs", p + '."__fs__"'), (":pv", p + '."v"'), (":p", p)):   # :p last (a prefix)
            e = e.replace(name, _lit(path))
        out.append(e)
    return tuple(out)


def _hot_index(coll, order_by):
    name = "docs_ord_" + "".join(ch if ch.isalnum() else "_" for ch in "%s__%s" % (coll, order_by))
    g, k = _sort_sql(order_by)
    return name, ("CREATE INDEX IF NOT EXISTS %s ON docs(coll, (%s), (%s)) WHERE coll=%s"
                  % (name, g, k, _lit(coll)))


def ensure_indexes(con):
    """The store's migration: create any missing HOT_ORDER index (IF NOT EXISTS, idempotent; a build
    holds the write lock about 1 s per 150 MB collection). Returns ([names built], [errors]); never
    raises - a store without an index still answers the same rows, only slower."""
    try:
        have = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    except sqlite3.Error as e:
        return [], ["%s: %s" % (type(e).__name__, e)]
    built, errors, was = [], [], con.in_transaction
    for coll, f in HOT_ORDER:
        name, sql = _hot_index(coll, f)
        if name in have:
            continue
        try:
            con.execute(sql)
            if con.in_transaction and not was:
                con.commit()
            built.append(name)
        except sqlite3.Error as e:
            errors.append("%s: %s: %s" % (name, type(e).__name__, e))
    return built, errors


def _rows_for(con, cp, ids, fields):
    """[(id, data)] for these ids in this order: whole docs, or (fields) the same projection the scan
    builds - SQLite picks the fields out, a doc is not parsed here."""
    got = {}
    for i in range(0, len(ids), _IDS_CHUNK):
        part = [cp + "/" + x for x in ids[i:i + _IDS_CHUNK]]
        marks = ",".join("?" * len(part))
        if fields:
            sql = "SELECT id%s FROM docs WHERE path IN (%s)" % ("".join(", data -> ?" for _ in fields), marks)
            for r in con.execute(sql, [_jpath(f) for f in fields] + part):
                d = {}
                for f, v in zip(fields, tuple(r)[1:]):
                    if v is not None:
                        _set_path(d, f, json.loads(v))
                got[r[0]] = {f: field(d, f) for f in fields}
        else:
            for r in con.execute("SELECT id, data FROM docs WHERE path IN (%s)" % marks, part):
                got[r[0]] = json.loads(r[1])
    return [(x, got[x]) for x in ids if x in got]


def _note(con, path, op):
    con.execute("INSERT INTO changes(path,op,ts) VALUES(?,?,?)", (path, op, time.time()))


def changes_since(con, seq=0, limit=500):
    """The change feed: (last seq, [{seq, path, op, ts}]) for every doc changed after `seq`."""
    rows = con.execute("SELECT seq,path,op,ts FROM changes WHERE seq>? ORDER BY seq LIMIT ?",
                       (int(seq), int(limit))).fetchall()
    last = rows[-1]["seq"] if rows else (con.execute("SELECT MAX(seq) m FROM changes").fetchone()["m"] or 0)
    return last, [dict(r) for r in rows]


def trim_changes(con):
    with con:
        begin(con)
        con.execute("DELETE FROM changes WHERE seq <= (SELECT MAX(seq) FROM changes) - ?", (CHANGES_KEEP,))


def begin(con):
    """Take the write lock NOW (waiting up to the connection's 30 s) instead of on the first
    INSERT. A write block that reads first and writes second otherwise fails at once with
    'database is locked' whenever another connection committed in between - and with the runner,
    its workers and the live feed all writing, that is not rare."""
    if con.in_transaction:
        return
    if not isinstance(con, _Con) or not con.store:
        con.execute("BEGIN IMMEDIATE")
        return
    t0 = time.time()
    try:
        con.execute("PRAGMA busy_timeout=%d" % int(WAIT_NOTE * 1000))
        con.execute("BEGIN IMMEDIATE")
        return
    except sqlite3.OperationalError as e:
        if "locked" not in str(e) or isinstance(e, WriteLockLost):
            raise
        who = holder(con.store)
        _log_wait(con.store, "pid %d (%s) waits over %.0f s to write; held by: %s" % (os.getpid(), _program(), WAIT_NOTE, who))
    finally:
        if not con.lost:
            con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA busy_timeout=25000")
    try:
        con.execute("BEGIN IMMEDIATE")
        _log_wait(con.store, "pid %d got the lock after %.0f s" % (os.getpid(), time.time() - t0))
    finally:
        if not con.lost:
            con.execute("PRAGMA busy_timeout=30000")


def _upsert(con, p, data, pulled_at=None, update_time=None, blob=None):
    """Store one doc; add a change-feed row only when its content really changed. Returns changed.
    blob = the doc's text when the caller made it before taking the write lock."""
    segs = p.split("/")
    blob = _dumps(data) if blob is None else blob
    old = con.execute("SELECT data FROM docs WHERE path=?", (p,)).fetchone()
    con.execute("INSERT INTO docs(path,coll,id,data,update_time,pulled_at,dirty) VALUES(?,?,?,?,?,?,0) "
                "ON CONFLICT(path) DO UPDATE SET data=excluded.data, pulled_at=excluded.pulled_at,"
                "update_time=COALESCE(excluded.update_time, update_time)",
                (p, "/".join(segs[:-1]), segs[-1], blob, update_time, pulled_at or time.time()))
    if old is None or old["data"] != blob:
        _note(con, p, "set")
        return True
    return False


DROP = object()


def _set_path(d, dotted, val):
    cur = d
    parts = dotted.split(".")
    for part in parts[:-1]:
        if not isinstance(cur.get(part), dict):
            cur[part] = {}
        cur = cur[part]
    if val is DROP:
        cur.pop(parts[-1], None)
    else:
        cur[parts[-1]] = val


def localize(e, now=None):
    """An enc()-ed write as it will read back: server-timestamp sentinels become `now`, delete
    sentinels and other transforms (increment, array union) become DROP (the old value stays)."""
    now = now or datetime.datetime.now(datetime.timezone.utc).isoformat()
    if isinstance(e, list):
        return [x for x in (localize(x, now) for x in e) if x is not DROP]
    if isinstance(e, dict):
        if e.get("__fs__") == "repr":
            return {"__fs__": "ts", "v": now} if "server timestamp" in str(e.get("v")).lower() else DROP
        if "__fs__" in e:
            return e
        return {k: localize(x, now) for k, x in e.items()}
    return e


def _merge_local(old, new):
    out = dict(old)
    for k, x in new.items():
        if x is DROP:
            out.pop(k, None)
        elif isinstance(x, dict) and "__fs__" not in x:
            out[k] = _merge_local(out[k] if isinstance(out.get(k), dict) else {}, x)
        else:
            out[k] = x
    return out


def record_many(con, ops):
    """Write-through for a process that just wrote to Firestore: ops = [(path, op, enc-ed data)],
    op in set / merge / update / delete. Nothing is queued for push. The lock is taken for at most 40
    ops or half a second at a time (board 417). Every op may be applied twice with the same result, so
    a caller whose call failed simply sends the whole list again."""
    n, i = 0, 0
    ops = [(doc_path(path), op, None if op == "delete" else localize(e or {})) for path, op, e in ops]
    while i < len(ops):
        with con:
            begin(con)
            t0, j = time.time(), i
            while j < len(ops) and j - i < 40 and time.time() - t0 < 0.5:
                p, op, loc = ops[j]
                j += 1
                if op == "delete":
                    if con.execute("DELETE FROM docs WHERE path=?", (p,)).rowcount:
                        _note(con, p, "delete")
                        n += 1
                    continue
                if op == "set":
                    new = _merge_local({}, loc)
                else:
                    r = con.execute("SELECT data FROM docs WHERE path=?", (p,)).fetchone()
                    new = json.loads(r["data"]) if r else {}
                    if op == "merge":
                        new = _merge_local(new, loc)
                    else:                                   # update: keys are dotted field paths
                        for k, x in loc.items():
                            _set_path(new, k, x)
                n += 1 if _upsert(con, p, new) else 0
        i = j
    return n


def fp_fresh(con, path, fp, max_age_sec=86400.0):
    """True when exactly this write was sent for this doc less than max_age_sec ago."""
    r = con.execute("SELECT fp, at FROM fps WHERE path=?", (path,)).fetchone()
    return bool(r) and r["fp"] == fp and (time.time() - r["at"]) < max_age_sec


def fp_store(con, items):
    now = time.time()
    with con:
        begin(con)
        con.executemany("INSERT OR REPLACE INTO fps(path,fp,at) VALUES(?,?,?)", [(p, f, now) for p, f in items])


def put(con, path, data, sender, merge=True):
    """Change a doc in the mirror now and queue the same change for the next push."""
    p = doc_path(path)
    if is_live(p):
        raise MirrorError("REFUSED: %s is a live path (runner / box / page act on it within seconds); "
                          "write it to Firestore directly with its own tool" % p)
    if not isinstance(data, dict):
        raise MirrorError("data must be an object")
    if not isinstance(sender, str) or not sender.strip():
        raise MirrorError("a sender name is required (--from)")
    data = enc(data)
    segs = p.split("/")
    with con:
        begin(con)                               # read and write as one step: no other write in between
        old = get(con, p)
        new = deep_merge(old, data) if (merge and old) else data
        if len(_dumps(new).encode("utf-8")) > 1000000:
            raise MirrorError("doc would be over Firestore's 1 MiB limit")
        con.execute("INSERT INTO docs(path,coll,id,data,dirty) VALUES(?,?,?,?,1) "
                    "ON CONFLICT(path) DO UPDATE SET data=excluded.data, dirty=1",
                    (p, "/".join(segs[:-1]), segs[-1], _dumps(new)))
        cur = con.execute("INSERT INTO outbox(path,op,data,sender,ts) VALUES(?,?,?,?,?)",
                          (p, "merge" if merge else "set", _dumps(data), sender.strip(), time.time()))
        _note(con, p, "merge" if merge else "set")
    return cur.lastrowid


def pending(con):
    """Unpushed outbox, collapsed to one write per doc: [(path, op, data, [outbox ids])]."""
    out = {}
    for r in con.execute("SELECT id,path,op,data FROM outbox WHERE pushed_at IS NULL ORDER BY id"):
        d = json.loads(r["data"])
        if r["path"] not in out or r["op"] == "set":
            op, cur, ids = r["op"], d, (out[r["path"]][2] if r["path"] in out else [])
        else:
            op, cur, ids = out[r["path"]]
            cur = deep_merge(cur, d)
        out[r["path"]] = (op, cur, ids + [r["id"]])
    return [(p, op, d, ids) for p, (op, d, ids) in out.items()]


def waiting_late(con, skip=()):
    """{doc path: when its oldest unsent change was made} for docs waiting longer than LATE_AFTER."""
    return {r["path"]: r["t"] for r in con.execute(
        "SELECT path, MIN(ts) t FROM outbox WHERE pushed_at IS NULL GROUP BY path HAVING MIN(ts) < ?",
        (time.time() - LATE_AFTER,)) if r["path"] not in skip}


# ---- for other tools: read from the mirror, tell the mirror about a live write -----------------
def _when(v):
    try:
        return datetime.datetime.fromisoformat(v) if v else None
    except (TypeError, ValueError):
        return None


class _Snap(object):
    """A stored doc shaped like a Firestore snapshot. `reference` is the REAL Firestore reference
    when the reader was given one, so a caller that reads here still writes to Firestore."""

    def __init__(self, id_, data, reference=None, update_time=None):
        self.id, self._d, self.exists = id_, data, data is not None
        self.reference, self.update_time, self.create_time = reference, _when(update_time), None

    def to_dict(self):
        return dec(self._d) if self._d is not None else None


class _Ref(object):
    """Just enough of a Firestore reference for a tool's READ path: collection / document /
    where / order_by / limit / get / stream. It has no set / update / batch on purpose - a write
    through it is an error. `real` is the matching Firestore reference (optional): snapshots
    then carry it as .reference."""

    def __init__(self, con, path, real=None, q=None):
        self._con, self._path, self._real = con, path, real
        self._q = q or {"where": [], "order": None, "desc": False, "limit": None, "fields": None}
        self.is_local = True

    @property
    def id(self):
        return self._path.rsplit("/", 1)[-1]

    def collection(self, n):
        return _Ref(self._con, self._path + "/" + n, self._real.collection(n) if self._real is not None else None)

    def document(self, n):
        return _Ref(self._con, self._path + "/" + n, self._real.document(n) if self._real is not None else None)

    def _with(self, **kw):
        q = dict(self._q, where=list(self._q["where"]))
        q.update(kw)
        return _Ref(self._con, self._path, self._real, q)

    def where(self, *a, **k):
        f = k.get("filter")
        if f is not None:
            a = (f.field_path, f.op_string, f.value)
        if len(a) != 3:
            raise MirrorError("where needs field, op, value")
        op = {"array_contains": "contains"}.get(a[1], a[1])
        if op not in OPS or isinstance(a[2], (datetime.datetime, datetime.date)):
            raise MirrorError("this filter is not answered locally")
        return self._with(where=self._q["where"] + [(a[0], op, a[2])])

    def order_by(self, f, direction=None):
        return self._with(order=f, desc=str(direction or "").upper().endswith("DESCENDING"))

    def limit(self, n):
        return self._with(limit=int(n))

    def select(self, fields):
        return self._with(fields=list(fields))

    def get(self, transaction=None, **_k):
        p = doc_path(self._path)
        r = self._con.execute("SELECT data, update_time FROM docs WHERE path=?", (p,)).fetchone()
        return _Snap(p.rsplit("/", 1)[1], json.loads(r["data"]) if r else None, self._real,
                     r["update_time"] if r else None)

    def stream(self, **_k):
        q = self._q
        rows = ls(self._con, self._path, where=q["where"], order_by=q["order"], desc=q["desc"],
                  limit=q["limit"], strict=bool(q["order"]), fields=q.get("fields"))
        if q.get("fields"):                      # like Firestore: a field the doc lacks is left out
            rows = [(i, {k: v for k, v in d.items() if v is not None}) for i, d in rows]
        ut = {}
        if rows:
            ut = {r["id"]: r["update_time"] for r in self._con.execute(
                "SELECT id, update_time FROM docs WHERE coll=?", (coll_path(self._path),))}
        return iter([_Snap(i, d, self._real.document(i) if self._real is not None else None, ut.get(i))
                     for i, d in rows])


class MirrorClient(object):
    def __init__(self, con):
        self._con = con

    def collection(self, n):
        return _Ref(self._con, n)


def enabled():
    return os.environ.get("EDGELOG_FS_MIRROR", "1") != "0"


def reader(coll, max_age_h=36.0, log=None):
    """A read-only client over the mirror for `coll`, or None when the caller must read Firestore
    (mirror off, collection never pulled whole, or its last pull older than max_age_h)."""
    if not enabled() or not os.path.exists(db_path()):
        return None
    try:
        con = connect()
        r = con.execute("SELECT at FROM pulls WHERE coll=?", (coll_path(coll),)).fetchone()
        age = (time.time() - r["at"]) / 3600.0 if r else None
        if age is None or age > max_age_h:
            con.close()
            return None
        (log or (lambda m: sys.stderr.write(m + "\n")))(
            "[mirror] %s read from the local mirror (pulled %.1f h ago, plus this PC's own writes); "
            "--live reads Firestore" % (coll, age))
        return MirrorClient(con)
    except Exception:
        return None


def record(path, data):
    """Write-through: a tool that just wrote `data` to Firestore tells the mirror, so the next
    mirror read on this PC shows it. Never raises, never queues anything; tried twice, and a write
    that still did not get in is named in lock_waits.log."""
    if not enabled() or not os.path.exists(db_path()):
        return False
    for go in (1, 2):
        try:
            p = doc_path(path)
            con = connect()
            try:
                blob = _dumps(enc(data))
                with con:
                    begin(con)
                    _upsert(con, p, None, blob=blob)
            finally:
                con.close()
            return True
        except sqlite3.OperationalError as e:
            err = e
        except Exception as e:
            err = e
            break
    _log_wait(db_path(), "NOT STORED HERE (it is in Firestore): %s from pid %d (%s): %s: %s"
              % (path, os.getpid(), _program(), type(err).__name__, err))
    return False


# ---- Firestore side ---------------------------------------------------------------------------
def firestore_client():
    import firebase_admin
    from firebase_admin import credentials, firestore
    cred = os.environ.get("EDGELOG_CRED") or os.path.join(REPO, "serviceAccount.json")
    if not os.path.exists(cred):
        cred = os.path.join(SHARED, "serviceAccount.json")
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(cred))
    return firestore.client()


def _usage():
    """api/fs_usage with this process labelled 'fs_mirror', or None when it cannot be loaded."""
    try:
        if REPO not in sys.path:
            sys.path.insert(0, REPO)
        from api import fs_usage
        if OWN_PROCESS:                 # never relabel a host process (the runner is exempt as 'runner')
            fs_usage.set_caller(CALLER)
        return fs_usage
    except Exception:
        return None


def day_totals():
    u = _usage()
    try:
        return u.day_totals() if u else (None, None)
    except Exception:
        return (None, None)


def _room(kind):
    """How many more reads / writes today before the breaker's reserve, less HEADROOM (None = unknown)."""
    u = _usage()
    if not u:
        return None
    u.quota_check()
    r, w = u.day_totals()
    return (u.RESERVE_READS - r if kind == "reads" else u.RESERVE_WRITES - w) - HEADROOM


def _ref(db, path):
    ref = db.collection("users").document(UID)
    for i, s in enumerate(path.split("/")):
        ref = ref.collection(s) if i % 2 == 0 else ref.document(s)
    return ref


def _where(q, f, op, val):
    try:
        from google.cloud.firestore_v1.base_query import FieldFilter
        return q.where(filter=FieldFilter(f, op, val))
    except (ImportError, TypeError):
        return q.where(f, op, val)


def _count(q):
    try:
        return int(q.count().get()[0][0].value)
    except Exception:
        return None


PAGE = 50


def _paged(q, mode):
    """A whole-collection read in pages of PAGE docs (ordered by doc id, each page its own short
    request). One long stream of the run docs (~150 MB) died part-way, every time, with a broken
    retry inside the SDK - and the refresh then tried again a minute later: 36,692 billed reads on
    2026-11-30 for nothing stored. A page that fails now fails alone and nothing re-reads the rest.
    Incremental ('new') reads are small and keep the plain stream."""
    if mode != "full" or not hasattr(q, "order_by"):
        for s in q.stream():
            yield s
        return
    try:
        from google.cloud.firestore_v1.field_path import FieldPath
        base = q.order_by(FieldPath.document_id())
    except Exception:
        for s in q.stream():
            yield s
        return
    last = None
    while True:
        page = base.limit(PAGE)
        if last is not None:
            page = page.start_after(last)
        got = list(page.stream())
        for s in got:
            yield s
        if len(got) < PAGE:
            return
        last = got[-1]


def pull(con, db, colls=None, full=False, max_reads=MAX_READS, log=print):
    """Refresh mirrored collections from Firestore. Returns {coll: {"n", "mode", "note"}}."""
    res, left = {}, int(max_reads)
    for coll in [coll_path(c) for c in (colls or DEFAULT_PULL)]:
        room = _room("reads")
        cap = left if room is None else min(left, room)
        last = con.execute("SELECT cursor FROM pulls WHERE coll=?", (coll,)).fetchone()
        cursor = json.loads(last["cursor"]) if last and last["cursor"] else None
        inc = INCREMENTAL.get(coll)
        q, mode = _ref(db, coll), "full"
        if inc and cursor is not None and not full:
            q, mode = _where(q, inc, ">", dec(cursor, db)), "new"
        n_up = _count(q)
        if mode == "new" and n_up == 0:         # nothing new upstream: one count read, no query
            res[coll] = {"n": 0, "mode": "new", "note": ""}
            continue
        if cap <= 0 or (n_up is not None and n_up > cap):
            res[coll] = {"n": 0, "mode": "skipped",
                         "note": "%s docs upstream, %d reads left in this pull / today's reserve"
                                 % ("?" if n_up is None else n_up, max(cap, 0))}
            log("[pull] %-16s SKIPPED - %s" % (coll, res[coll]["note"]))
            continue
        now, seen, n, partial, top = time.time(), set(), 0, False, cursor
        dirty = {r["path"] for r in con.execute("SELECT path FROM docs WHERE coll=? AND dirty=1", (coll,))}
        # The stream is read into small batches and each batch is stored in its own short write,
        # so the store is never write-locked while Firestore is still sending (a whole pull of
        # the run docs used to hold the lock for its full length and stall every other writer).
        buf = []

        def flush():
            if buf:
                with con:
                    begin(con)
                    for bp, bd, but in buf:
                        _upsert(con, bp, None, pulled_at=now, update_time=but, blob=bd)
                del buf[:]

        for snap in _paged(q, mode):
            if n >= cap:
                partial = True
                break
            n += 1
            p = coll + "/" + snap.id
            seen.add(p)
            d = enc(snap.to_dict() or {})
            if inc and d.get(inc) is not None:
                if top is None or _sort_key(d[inc]) > _sort_key(top):
                    top = d[inc]
            if p in dirty:
                continue                        # unpushed local change wins until it is pushed
            ut = getattr(snap, "update_time", None)
            buf.append((p, _dumps(d), ut.isoformat() if ut else None))
            if len(buf) >= 40:
                flush()
        flush()
        with con:
            begin(con)
            gone = 0
            if mode == "full" and not partial:
                for r in con.execute("SELECT path FROM docs WHERE coll=? AND dirty=0", (coll,)).fetchall():
                    if r["path"] not in seen:
                        con.execute("DELETE FROM docs WHERE path=?", (r["path"],))
                        _note(con, r["path"], "delete")
                        gone += 1
            if not partial:
                con.execute("INSERT OR REPLACE INTO pulls(coll,at,n,mode,cursor) VALUES(?,?,?,?,?)",
                            (coll, now, n, mode, _dumps(top) if top is not None else None))
        left -= n
        note = ("stopped at the read cap - mirror of this collection is PARTIAL" if partial
                else ("%d removed (deleted upstream)" % gone if gone else ""))
        res[coll] = {"n": n, "mode": mode, "note": note}
        log("[pull] %-16s %5d docs (%s) %s" % (coll, n, mode, note))
    u = _usage()
    if u:
        u.flush()
    return res


def _fields(v):
    """How many fields and list items a stored value holds (each one costs Firestore index entries)."""
    if isinstance(v, dict):
        return 1 if "__fs__" in v else 1 + sum(_fields(x) for x in v.values())
    return 1 + sum(_fields(x) for x in v) if isinstance(v, list) else 1


def _packages(todo):
    """The queue cut into packages, order kept: at most BATCH docs and about PACK_COST each. A doc refused
    before goes last and alone, so its next refusal costs one write and not a halving of everybody."""
    out, cost = [], 0
    for it in [t for t in todo if t[0] not in _REFUSED]:
        c = len(_dumps(it[2]).encode("utf-8")) + FIELD_COST * _fields(it[2])
        if not out or len(out[-1]) >= BATCH or cost + c > PACK_COST:
            out.append([])
            cost = 0
        out[-1].append(it)
        cost += c
    return out + [[t] for t in todo if t[0] in _REFUSED]


def _is_refusal(e):
    """Firestore's 400 InvalidArgument: something IN the package is wrong or too big, so sending it again
    unchanged can never work. Every other error (no network, quota) is about the moment, not the content."""
    return any(k.__name__ == "InvalidArgument" for k in type(e).__mro__)


_PAUSE = {"until": 0.0}                      # after REFUSED_STOP this process sends nothing until then
_REFUSED = {}                                # doc path -> (its outbox ids then, try again at, logged at)


def _refuse(item, e, log):
    p, _op, _d, ids = item
    now, old = time.time(), _REFUSED.get(p)
    say = not old or now - old[2] >= REFUSED_REST
    _REFUSED[p] = (tuple(ids), now + REFUSED_REST, now if say else old[2])
    if say:
        log("[push] REFUSED %s: Firestore does not take this doc (%s: %s). It stays in the queue, the others go on"
            % (p, type(e).__name__, str(e)[:200]))


def _resting(item):
    """Refused a short while ago and not changed since."""
    r = _REFUSED.get(item[0])
    return bool(r) and r[0] == tuple(item[3]) and time.time() < r[1]


def push(con, db, max_writes=MAX_WRITES, dry=False, log=print):
    """Send the outbox to Firestore, one write per changed doc. Returns the number of docs written.
    A package Firestore refuses is halved until it goes through; a doc refused alone is skipped, stays in
    the queue and never holds up the others."""
    todo = pending(con)
    if not todo:
        log("[push] outbox empty")
        return 0
    if dry:
        for p, op, d, ids in todo:
            log("[push] DRY %-5s %s (%d queued change(s), %d bytes)" % (op, p, len(ids), len(_dumps(d))))
        return 0
    room = _room("writes")
    cap = int(max_writes) if room is None else min(int(max_writes), room)
    if cap <= 0:
        raise MirrorError("no write budget left today (reserve reached); outbox kept, push tomorrow")
    todo = [t for t in todo if not _resting(t)]
    if not todo or time.time() < _PAUSE["until"]:
        return 0
    todo, held, done, tried = todo[:cap], len(todo) - min(len(todo), cap), 0, 0
    left, refused = _packages(todo), 0
    while left:
        chunk = left.pop(0)
        if room is not None and tried + len(chunk) > room:      # a refused try is counted as writes too
            held += len(chunk) + sum(len(x) for x in left)
            break
        tried += len(chunk)
        try:
            batch = db.batch()
            for p, op, d, _ids in chunk:
                batch.set(_ref(db, p), dec(d, db), merge=(op == "merge"))
        except Exception as e:                                  # no network here: a value in it cannot be read or taken
            bad = e
        else:
            bad = None
            try:
                batch.commit()
            except Exception as e:
                if not _is_refusal(e):
                    raise
                bad = e
        if bad is not None:
            if len(chunk) == 1:
                _refuse(chunk[0], bad, log)
                refused += 1
                if refused >= REFUSED_STOP and not done:        # or every minute would cost hundreds of writes
                    _PAUSE["until"] = time.time() + REFUSED_REST
                    raise bad
            else:
                half = len(chunk) // 2
                left[:0] = [chunk[:half], chunk[half:]]
            continue
        now = time.time()
        with con:
            begin(con)
            for p, _op, _d, ids in chunk:
                con.executemany("UPDATE outbox SET pushed_at=? WHERE id=?", [(now, j) for j in ids])
                con.execute("UPDATE docs SET dirty=0 WHERE path=? AND NOT EXISTS "
                            "(SELECT 1 FROM outbox WHERE path=? AND pushed_at IS NULL)", (p, p))
        for p, _op, _d, _ids in chunk:
            _REFUSED.pop(p, None)
        done += len(chunk)
    log("[push] %d doc(s) written%s" % (done, ", %d held for the next push (write cap)" % held if held else ""))
    u = _usage()
    if u:
        u.flush()
    return done


def backup(con, keep=BACKUP_KEEP, log=print):
    """Copy the store to <store folder>/backups/mirror_<YYYYMMDD>.db (SQLite online backup, safe
    while the runner is writing) and keep the newest `keep`. Returns the file written."""
    d = os.path.join(os.path.dirname(os.path.abspath(db_path())), "backups")
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, "mirror_%s.db" % datetime.datetime.now().strftime("%Y%m%d"))
    tmp = out + ".part"
    dst = sqlite3.connect(tmp)
    try:
        con.backup(dst)
    finally:
        dst.close()
    os.replace(tmp, out)
    old = sorted(f for f in os.listdir(d) if DAILY_BACKUP.match(f))
    for f in old[:-max(1, int(keep))]:
        try:
            os.remove(os.path.join(d, f))
        except OSError:
            pass
    log("[backup] %s (%.0f MB)" % (out, os.path.getsize(out) / 1e6))
    return out


# THE OTHER PC'S COPY (owner 11-29: "both, Razer is master"). The two PCs share only the private
# Google Drive folder EdgeLog-data (no LAN). The master drops its daily backup there; the other PC
# takes it with `fs_mirror.py adopt`. One file, replaced whole - nothing ever opens the database
# inside the synced folder.
DRIVE_DIRS = [r"G:\My Drive\EdgeLog-data", r"I:\My Drive\EdgeLog-data"]


def drive_copy_path():
    for d in ([os.environ["EDGELOG_FS_MIRROR_DRIVE"]] if os.environ.get("EDGELOG_FS_MIRROR_DRIVE") else DRIVE_DIRS):
        if os.path.isdir(d):
            return os.path.join(d, "fs_mirror", "mirror.db")
    return None


def export_drive(src, log=print):
    """Copy a finished backup file to the shared Drive folder. Returns the path, or None if no Drive."""
    import shutil
    dst = drive_copy_path()
    if not dst:
        log("[backup] Drive folder not mounted - no copy for the other PC")
        return None
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst + ".part")
    os.replace(dst + ".part", dst)
    log("[backup] copy for the other PC: %s" % dst)
    return dst


def _stamp(path, ro=False):
    """When a store last changed (its newest change-feed entry or pull), 0 if it cannot be read."""
    try:
        c = (sqlite3.connect("file:%s?mode=ro&immutable=1" % path.replace(os.sep, "/"), uri=True)
             if ro else sqlite3.connect(path))
        try:
            a = c.execute("SELECT MAX(ts) FROM changes").fetchone()[0] or 0
            b = c.execute("SELECT MAX(at) FROM pulls").fetchone()[0] or 0
            return max(float(a), float(b))
        finally:
            c.close()
    except Exception:
        return 0.0


def adopt(log=print):
    """On the PC that is NOT the master: replace the local store with the master's Drive copy when
    that copy is newer. Refuses on the master itself and when local changes are waiting to be sent."""
    import shutil
    src, dst = drive_copy_path(), os.path.abspath(db_path())
    if not src or not os.path.exists(src):
        raise MirrorError("no master copy found in the Drive folder")
    master = False
    try:
        with open(os.path.join(os.path.dirname(dst), "config.json"), encoding="utf-8") as f:
            master = bool((json.load(f) or {}).get("publish"))
    except (OSError, ValueError):
        pass
    if master:
        raise MirrorError("REFUSED: this PC is the master (publish is on) - it never adopts a copy")
    if os.path.exists(dst):
        # a copy's file date is always newer than the store it was copied from, so compare what is
        # INSIDE: the time of each store's last change / last pull
        if _stamp(src, ro=True) <= _stamp(dst):
            log("[adopt] local store is already as new as the master copy")
            return False
        con = connect()
        try:
            if pending(con):
                raise MirrorError("REFUSED: local changes are waiting to be pushed - push them first")
        finally:
            con.close()
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst + ".part")
    for ext in ("-wal", "-shm"):
        try:
            os.remove(dst + ext)
        except OSError:
            pass
    try:
        os.replace(dst + ".part", dst)
    except OSError as e:
        raise MirrorError("local store is open in another program (stop the runner first): %s" % e)
    log("[adopt] local store replaced by the master copy (%.0f MB)" % (os.path.getsize(dst) / 1e6))
    return True


def last_backup_age_h():
    d = os.path.join(os.path.dirname(os.path.abspath(db_path())), "backups")
    try:
        ts = [os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d) if DAILY_BACKUP.match(f)]
    except OSError:
        ts = []
    return (time.time() - max(ts)) / 3600.0 if ts else None


def verify(con, db, colls=None, log=print):
    """Is the store whole? Compare its doc count per collection with Firestore's own count (a count
    query costs 1 read per 1,000 docs, not 1 per doc). Returns [(coll, local, upstream)] that differ."""
    colls = colls or [r["coll"] for r in con.execute("SELECT coll FROM pulls ORDER BY coll")]
    bad = []
    for coll in colls:
        local = con.execute("SELECT COUNT(*) n FROM docs WHERE coll=?", (coll,)).fetchone()["n"]
        up = _count(_ref(db, coll))
        if up is None:
            log("[verify] %-16s local %5d, Firestore count not available" % (coll, local))
        elif up != local:
            bad.append((coll, local, up))
            log("[verify] %-16s local %5d, Firestore %5d  <-- DIFFERENT (run: pull %s --full)" % (coll, local, up, coll))
        else:
            log("[verify] %-16s %5d docs, same as Firestore" % (coll, local))
    return bad


def usage(day=None):
    """Today's counted Firestore reads / writes on this PC, by caller and by runner section, from the
    local tallies api/fs_usage.py writes (no Firestore call)."""
    u = _usage()
    try:
        d = u.out_dir() if u else os.path.join(home(), "fs_usage")
        day = day or (u._quota_day() if u else None) or sorted(os.listdir(d))[-1][:10]
        rows = open(os.path.join(d, day + ".jsonl"), encoding="utf-8").read().splitlines()
    except Exception as e:
        return "no usage tally: %s: %s" % (type(e).__name__, e)
    by, sec, tot = {}, {}, [0, 0]
    for ln in rows:
        try:
            x = json.loads(ln)
        except ValueError:
            continue
        r = int(x.get("reads", 0) or 0) + int(x.get("listen_reads", 0) or 0)
        w = int(x.get("writes", 0) or 0)
        c = by.setdefault(x.get("caller") or "?", [0, 0])
        c[0] += r
        c[1] += w
        tot[0] += r
        tot[1] += w
        for n, v in (x.get("sections") or {}).items():
            s = sec.setdefault(n, [0, 0])
            s[0] += int(v.get("reads", 0) or 0) + int(v.get("listen_reads", 0) or 0)
            s[1] += int(v.get("writes", 0) or 0)
    out = ["firestore usage counted on this PC, quota day %s: %d reads / %d writes (free tier 50,000 / 20,000)"
           % (day, tot[0], tot[1]), "by caller:"]
    out += ["  %-26s %7d reads %7d writes" % (n, v[0], v[1])
            for n, v in sorted(by.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:15]]
    if sec:
        out.append("by job part (plain name) or, where no part claimed it, by what was read (~name):")
        out += ["  %-26s %7d reads %7d writes" % (n, v[0], v[1])
                for n, v in sorted(sec.items(), key=lambda kv: -(kv[1][0] + kv[1][1]))]
    return LF.join(out)


def status(con):
    lines = ["mirror: %s" % db_path()]
    r, w = day_totals()
    if r is not None:
        lines.append("firestore today (counted, this PC): %d reads / %d writes of 50,000 / 20,000" % (r, w))
    pulls = {x["coll"]: x for x in con.execute("SELECT * FROM pulls")}
    counts = con.execute("SELECT coll, COUNT(*) n, SUM(dirty) d, SUM(LENGTH(data)) b FROM docs "
                         "GROUP BY coll ORDER BY coll").fetchall()
    if not counts:
        lines.append("mirror is EMPTY - run: python tools/fs_mirror.py pull")
    for c in counts:
        p = pulls.get(c["coll"])
        age = "never pulled whole" if not p else "pulled %.1f h ago (%s)" % ((time.time() - p["at"]) / 3600.0, p["mode"])
        lines.append("  %-18s %6d docs %8.1f MB  %s%s" % (c["coll"], c["n"], (c["b"] or 0) / 1e6, age,
                                                           "  [%d unpushed]" % c["d"] if c["d"] else ""))
    age = last_backup_age_h()
    lines.append("backup: %s" % ("none yet" if age is None else "%.1f h ago" % age))
    todo = pending(con)
    lines.append("outbox: %d doc(s) waiting for push" % len(todo))
    for p, op, _d, ids in todo[:20]:
        lines.append("  %-5s %s (%d change(s))" % (op, p, len(ids)))
    return "\n".join(lines)


# ---- CLI --------------------------------------------------------------------------------------
def _parse_where(items):
    out = []
    for f, op, v in items or []:
        try:
            v = json.loads(v)
        except ValueError:
            pass
        out.append((f, op, v))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Local mirror of the EDGE-LOG Firestore")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    p = sub.add_parser("pull")
    p.add_argument("colls", nargs="*")
    p.add_argument("--full", action="store_true")
    p.add_argument("--max-reads", type=int, default=MAX_READS)
    p = sub.add_parser("push")
    p.add_argument("--dry", action="store_true")
    p.add_argument("--max-writes", type=int, default=MAX_WRITES)
    p = sub.add_parser("sync")
    p.add_argument("--full", action="store_true")
    p = sub.add_parser("get")
    p.add_argument("path")
    p = sub.add_parser("ls")
    p.add_argument("coll")
    p.add_argument("--where", nargs=3, action="append", metavar=("FIELD", "OP", "VALUE"))
    p.add_argument("--order-by")
    p.add_argument("--desc", action="store_true")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--fields")
    p = sub.add_parser("backup")
    p.add_argument("--drive", action="store_true", help="also drop the copy for the other PC in the Drive folder")
    sub.add_parser("adopt")
    p = sub.add_parser("verify")
    p.add_argument("colls", nargs="*")
    p = sub.add_parser("usage")
    p.add_argument("day", nargs="?")
    p = sub.add_parser("changes")
    p.add_argument("--since", type=int, default=0)
    p.add_argument("--limit", type=int, default=50)
    p = sub.add_parser("put")
    p.add_argument("path")
    p.add_argument("json")
    p.add_argument("--from", dest="sender", required=True)
    p.add_argument("--replace", action="store_true")
    a = ap.parse_args(argv)
    global OWN_PROCESS
    OWN_PROCESS = True
    con = connect()
    try:
        if a.cmd == "status":
            print(status(con))
        elif a.cmd == "pull":
            pull(con, firestore_client(), a.colls or None, full=a.full, max_reads=a.max_reads)
        elif a.cmd == "push":
            push(con, None if a.dry else firestore_client(), max_writes=a.max_writes, dry=a.dry)
        elif a.cmd == "sync":
            db = firestore_client()
            push(con, db)
            pull(con, db, full=a.full)
        elif a.cmd == "get":
            d = get(con, a.path)
            print("(not in the mirror)" if d is None else json.dumps(d, indent=1, ensure_ascii=False))
        elif a.cmd == "ls":
            for i, d in ls(con, a.coll, _parse_where(a.where), a.order_by, a.desc, a.limit,
                           a.fields.split(",") if a.fields else None):
                print(i, _dumps(d)[:300] if a.fields else "(%d fields)" % len(d))
        elif a.cmd == "backup":
            out = backup(con)
            if a.drive:
                export_drive(out)
        elif a.cmd == "adopt":
            con.close()
            adopt()
            con = connect()
        elif a.cmd == "verify":
            verify(con, firestore_client(), a.colls or None)
        elif a.cmd == "usage":
            print(usage(a.day))
        elif a.cmd == "changes":
            seq, rows = changes_since(con, a.since, a.limit)
            for r in rows:
                print(r["seq"], time.strftime("%m-%d %H:%M:%S", time.localtime(r["ts"])), r["op"], r["path"])
            print("last seq", seq)
        elif a.cmd == "put":
            n = put(con, a.path, json.loads(a.json), a.sender, merge=not a.replace)
            print("queued #%d for the next push (mirror updated now)" % n)
    except MirrorError as e:
        print(str(e), file=sys.stderr)
        return 1
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
