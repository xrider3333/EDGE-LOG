# -*- coding: utf-8 -*-
"""fs_mirror_server.py -- the local EDGE-LOG store (tools/fs_mirror.py) over HTTP on this PC, plus
the ONE publisher that sends local changes on to Firestore.

Owner direction 2026-11-29: the local store is the top of the stack; Firestore / GitHub follow it
so the site still works away from the PC. This file is what the page and local tools talk to.

    GET  /v1/status                               text status (same as `fs_mirror.py status`)
    GET  /v1/doc/<collection>/<doc>               {"path", "data"}            404 when not stored
    GET  /v1/coll/<collection>?limit=&order_by=&desc=1&fields=a,b&where=<json [[f,op,v],...]>
                                                  {"docs": [{"id", "data"}]}
    PUT  /v1/doc/<collection>/<doc>?from=NAME[&replace=1]   body = JSON object
                                                  local now + queued for the publisher; live paths 403
    GET  /v1/changes?since=<seq>[&wait=25]        {"seq", "changes": [{seq, path, op, ts}]} - long poll

SAFETY: binds 127.0.0.1 only. A request must carry a Host of 127.0.0.1 / localhost (no DNS rebind)
and, when it has an Origin, one on the allow list (the site, or a localhost page) - so another web
site open in the browser can neither read the data nor queue a write. No Firestore credentials are
ever served. Values use the store's JSON form (timestamps are {"__fs__": "ts", "v": ISO}).

RUN: the primary runner starts it (api/fs_local.py, switch "server" in
<EDGELOG_HOME>/fs_mirror/config.json). By hand:  python tools/fs_mirror_server.py [--port 8791] [--publish]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fs_mirror  # noqa: E402

PORT = 8791
ORIGINS = ("https://xrider3333.github.io",)
_LOCAL = re.compile(r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$")
_HOST = re.compile(r"^(localhost|127\.0\.0\.1)(:\d+)?$")
MAX_BODY = 1100000
PUBLISH_EVERY = 60.0
PUBLISH_MAX = 500                      # docs per publisher pass
# INBOUND: what other machines (the phone, the desktop PC) wrote to Firestore reaches the local
# store by a whole re-read of the small collections, twice a day (~1,050 reads each).
REFRESH_EVERY = 24 * 3600.0
FAIL_WAIT = 6 * 3600                            # a failed / skipped read-whole waits this long
REFRESH_COLLS = ["runs", "paper_bundle", "paper_reports", "trade_bars", "qqq_bars"]
# LIVE FEED (owner 2026-11-29: the site on this PC reads everything from here): the publisher keeps
# ONE Firestore listener per small collection, so what the phone, the box or the desktop PC writes
# is here within a second or two and no browser tab has to listen to Firestore itself.
#   full   - the whole collection; the first snapshot also removes what was deleted upstream
#   window - only the newest N by a field (a doc leaving the window is kept)
#   status - backtests still queued / running / paused; a job that leaves is read once more so its
#            final state is stored
LIVE_FULL = ["meta", "board", "trades", "missed_trades", "lessons", "control"]
# qqq_bars: the BOX publishes the day chart at 16:10 and completes the older ones at 09:20 ET; with only the
# daily whole read the 12-28 chart would have reached this PC a day late (board 417).
LIVE_WINDOW = {"paper_trades": ("entryTime", 40), "qqq_bars": ("date", 4)}
BT_LIVE = ["queued", "running", "paused"]
# read whole ONCE (then this PC's own writes keep them current, REFRESH_COLLS re-reads the small ones daily)
ONCE_COLLS = ["backtests", "paper_trades", "paper_bundle", "paper_reports", "trade_bars", "qqq_bars"]
LIVE = {}                              # collection -> {"ok", "mode", "at", "n"} for this process
# NEW RUNS FROM OTHER MACHINES: a run the desktop PC's workers finished is in Firestore, not here.
# Every NEW_EVERY the publisher asks Firestore only for runs newer than the newest it holds (one
# count read when there are none) - so no machine has to reach this PC over the network.
NEW_EVERY = 600.0
NEW_COLLS = ["runs", "research_runs"]


NAMES = {"runs": "Runs (backtests / validates)", "research_runs": "Research runs", "board": "Open board",
         "trades": "Trades", "missed_trades": "Missed trades", "meta": "Status + settings",
         "control": "Controls", "backtests": "Job queue", "paper_trades": "Paper trades",
         "paper_bundle": "Paper trades (packed)", "paper_reports": "Paper daily reports",
         "trade_bars": "Trade charts", "qqq_bars": "QQQ bars", "lessons": "Lessons"}


def _ago(sec):
    sec = max(0, int(sec))
    return ("%d s" % sec if sec < 90 else "%d min" % (sec // 60) if sec < 5400 else "%.1f h" % (sec / 3600.0)) + " ago"


HOME_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fs_mirror_home.html")


def home_html():
    """The page behind the desktop icon (tabs: runs, research, board, trades, status, changes, usage).
    Read from disk on every request, so a page edit needs no runner restart. Read-only."""
    with open(HOME_FILE, encoding="utf-8") as f:
        return f.read()


HELD_TTL = 60.0                        # /v1/home's per-collection count + size (a whole-store scan) is reused this long
_HELD = {}                             # db path -> (at, rows)


def _held(con):
    key, now = fs_mirror.db_path(), time.time()
    hit = _HELD.get(key)
    if hit and now - hit[0] < HELD_TTL:
        return hit[1]
    rows = [(r["coll"], r["n"], r["b"]) for r in con.execute(
        "SELECT coll, COUNT(*) n, SUM(LENGTH(data)) b FROM docs GROUP BY coll ORDER BY n DESC")]
    _HELD.clear()
    _HELD[key] = (now, rows)
    return rows


def home_data(con):
    rows = [{"coll": c, "n": n, "b": b} for c, n, b in _held(con)]
    r, w = fs_mirror.day_totals()
    return {"now": time.time(), "last": con.execute("SELECT MAX(ts) m FROM changes").fetchone()["m"],
            "waiting": len(fs_mirror.pending(con)), "backup_h": fs_mirror.last_backup_age_h(),
            "reads": r, "writes": w,
            "held": [{"coll": c["coll"], "name": NAMES.get(c["coll"], c["coll"]), "n": c["n"],
                      "mb": (c["b"] or 0) / 1e6} for c in rows]}


def ids_data(con, coll):
    """Every doc of a collection with its size and last change - for docs that share no fields."""
    cp = fs_mirror.coll_path(coll)
    last = {r["path"]: r["ts"] for r in con.execute(
        "SELECT path, MAX(ts) ts FROM changes WHERE path LIKE ? GROUP BY path", (cp + "/%",))}
    return {"docs": [{"id": r["id"], "bytes": r["b"], "ts": last.get(cp + "/" + r["id"])}
                     for r in con.execute("SELECT id, LENGTH(data) b FROM docs WHERE coll=? ORDER BY id", (cp,))]}


def _skip_paths():
    """Docs this PC writes locally first and sends on later: the copy coming back from Firestore
    is the older one, so the live feed never applies it."""
    try:
        with open(os.path.join(os.path.dirname(fs_mirror.db_path()), "config.json"), encoding="utf-8") as f:
            return set((json.load(f) or {}).get("throttle") or {})
    except Exception:
        return set()


APPLY_BATCH, APPLY_SEC = 40, 0.5


def _live_status(con, coll):
    """Ids of the stored jobs still marked queued / running / paused. SQLite reads the one field; only
    a doc it cannot read as JSON (a NaN in it) is unpacked in Python. No write lock."""
    marks, out = ",".join("?" * len(BT_LIVE)), []
    for r in con.execute(
            "SELECT id, ok FROM (SELECT id, json_valid(data) ok, CASE WHEN json_valid(data) THEN "
            "json_extract(data,'$.status') END st FROM docs WHERE coll=?) WHERE NOT ok OR st IN (%s)" % marks,
            [coll] + BT_LIVE).fetchall():
        if not r["ok"]:
            d = fs_mirror.get(con, coll + "/" + r["id"]) or {}
            if d.get("status") not in BT_LIVE:
                continue
        out.append(r["id"])
    return out


def apply_live(con, coll, mode, docs, changes, first, skip=(), fetch=None):
    """Store one listener snapshot. docs = the ids of every doc in it, changes =
    [(kind, id, data, update_time)] with kind ADDED / MODIFIED / REMOVED. Returns docs changed."""
    now, n, gone = time.time(), 0, []
    # Everything slow happens BEFORE the write lock: the docs' text here, the job statuses in
    # _live_status(). The lock is then taken for APPLY_BATCH docs or APPLY_SEC at a time (board 417:
    # the first `backtests` snapshot after a restart held it 288 s and no other program could write).
    todo = [(kind, did, None if kind == "REMOVED" else fs_mirror._dumps(data), ut)
            for kind, did, data, ut in changes if coll + "/" + did not in skip]
    i = 0
    while i < len(todo):
        with con:
            fs_mirror.begin(con)
            t0, j = time.time(), i
            while j < len(todo) and j - i < APPLY_BATCH and time.time() - t0 < APPLY_SEC:
                kind, did, blob, ut = todo[j]
                j += 1
                p = coll + "/" + did
                r = con.execute("SELECT dirty FROM docs WHERE path=?", (p,)).fetchone()
                if r and r["dirty"]:             # a change made here waits for its push: it wins
                    continue
                if kind == "REMOVED":
                    if mode == "full":
                        if con.execute("DELETE FROM docs WHERE path=?", (p,)).rowcount:
                            fs_mirror._note(con, p, "delete")
                            n += 1
                    elif mode == "status":
                        gone.append(did)
                    continue
                n += 1 if fs_mirror._upsert(con, p, None, pulled_at=now, update_time=ut, blob=blob) else 0
        i = j
    if first:
        seen = {coll + "/" + d for d in docs}
        if mode == "status":
            gone += [d for d in _live_status(con, coll) if coll + "/" + d not in seen]
        elif mode == "full":
            with con:
                fs_mirror.begin(con)
                for r in con.execute("SELECT path FROM docs WHERE coll=? AND dirty=0", (coll,)).fetchall():
                    if r["path"] not in seen and r["path"] not in skip:
                        con.execute("DELETE FROM docs WHERE path=?", (r["path"],))
                        fs_mirror._note(con, r["path"], "delete")
                        n += 1
                con.execute("INSERT OR REPLACE INTO pulls(coll,at,n,mode,cursor) VALUES(?,?,?,?,NULL)",
                            (coll, now, len(docs), "live"))
    for did in gone:                    # left the live query: store what it became
        if not fetch:
            break
        try:
            got = fetch(did)
            with con:
                fs_mirror.begin(con)
                if got is None:
                    if con.execute("DELETE FROM docs WHERE path=?", (coll + "/" + did,)).rowcount:
                        fs_mirror._note(con, coll + "/" + did, "delete")
                else:
                    fs_mirror._upsert(con, coll + "/" + did, got, pulled_at=now)
            n += 1
        except sqlite3.Error:            # the store did not take it: the feed listens again and finds it
            raise
        except Exception:
            pass
    return n


class LiveFeed(object):
    """The Firestore listeners that keep the local store current with other machines."""

    def __init__(self, db, log=print):
        self.db, self.log, self.watches = db, log, {}

    def start(self):
        for c in LIVE_FULL:
            self._attach(c, fs_mirror._ref(self.db, c), "full")
        for c, (f, lim) in LIVE_WINDOW.items():
            self._attach(c, fs_mirror._ref(self.db, c).order_by(f, direction="DESCENDING").limit(lim), "window")
        self._attach("backtests", fs_mirror._where(fs_mirror._ref(self.db, "backtests"), "status", "in", BT_LIVE),
                     "status")
        self.log("[mirror] live feed: ON (%s)" % ", ".join(sorted(self.watches)))

    def _fetch(self, coll):
        def one(did):
            s = fs_mirror._ref(self.db, coll + "/" + did).get()
            return fs_mirror.enc(s.to_dict() or {}) if s.exists else None
        return one

    def _attach(self, coll, q, mode):
        st = LIVE[coll] = {"ok": False, "mode": mode, "at": 0.0, "n": 0}
        state = {"first": True}
        skip = _skip_paths()

        def ut(s):
            u = getattr(s, "update_time", None)
            try:
                return u.isoformat() if u else None
            except Exception:
                return None

        def on(snaps, changes, read_time):
            con = None
            try:
                con = fs_mirror.connect()
                chg = [(c.type.name, c.document.id,
                        None if c.type.name == "REMOVED" else fs_mirror.enc(c.document.to_dict() or {}),
                        ut(c.document)) for c in changes]
                for go in range(3):
                    try:
                        st["n"] += apply_live(con, coll, mode, [s.id for s in snaps], chg, state["first"], skip,
                                              self._fetch(coll))
                        break
                    except sqlite3.OperationalError:     # locked, or taken back after 10 s: the same
                        if go == 2:                      # snapshot again, from memory. Listening again
                            raise                        # reads the whole collection from Firestore.
                        con.rollback()
                        time.sleep(1.0 + go)
                state["first"] = False
                st["ok"], st["at"] = True, time.time()
            except Exception as e:                  # this snapshot was not stored: listen again
                st["ok"], st["redo"] = False, True
                self.log("[mirror] live feed %s: %s: %s" % (coll, type(e).__name__, e))
            finally:
                if con is not None:
                    con.close()

        self.watches[coll] = (q, mode, q.on_snapshot(on))

    def check(self, con=None):
        """Re-attach a listener that has closed. Called on every publisher pass. With `con`, also
        stamp each healthy feed in the `live` table: that stamp is how the runner's OTHER
        processes (workers, tools) know the PC copy of a collection is current right now."""
        for coll, (q, mode, w) in list(self.watches.items()):
            if getattr(w, "_closed", False) or LIVE[coll].get("redo"):
                LIVE[coll]["ok"] = False
                try:
                    w.unsubscribe()
                except Exception:
                    pass
                self.log("[mirror] live feed %s: attaching again" % coll)
                self._attach(coll, q, mode)
        if con is not None:
            self.stamp(con)

    def stamp(self, con):
        """Stamp each healthy feed in the `live` table (a closed listener is not healthy). The page's
        whoami reads these stamps too - the 8791 store may run in its own process (store scope
        12-15) - so they are renewed every STAMP_EVERY by their own thread, not only on a publisher
        pass that a long read-whole can hold up for minutes."""
        try:
            ok = [c for c, st in LIVE.items() if st.get("ok") and not st.get("redo")
                  and not getattr((self.watches.get(c) or (None, None, None))[2], "_closed", False)]
            with con:
                fs_mirror.begin(con)
                con.execute("DELETE FROM live")
                con.executemany("INSERT INTO live(coll, at) VALUES(?,?)", [(c, time.time()) for c in ok])
        except Exception:
            pass

    def stop(self):
        for _q, _m, w in self.watches.values():
            try:
                w.unsubscribe()
            except Exception:
                pass
        for st in LIVE.values():
            st["ok"] = False


LIVE_MAX_AGE = 150.0                   # a `live` stamp older than this = that feed is not known healthy (as api/fs_local.py)


def local_colls(con):
    """Collections a page may read from here instead of Firestore: read whole at least once, and -
    where other machines write them - with the live feed attached right now. The feed runs in the
    primary runner; this server may be its own process (store scope 12-15), where LIVE is empty -
    so a feed also counts as attached when the runner stamped it healthy in the `live` table within
    LIVE_MAX_AGE. Without that a standalone store would drop meta / board / trades / ... from
    `local` and every tab would read them from Firestore (the 50k/day quota)."""
    need = set(LIVE_FULL) | set(LIVE_WINDOW) | {"backtests"}
    have = [r["coll"] for r in con.execute("SELECT coll FROM pulls")]
    now = time.time()
    fresh = {r["coll"] for r in con.execute("SELECT coll, at FROM live") if now - (r["at"] or 0) <= LIVE_MAX_AGE}
    return sorted(c for c in have if c not in need or c in fresh or (LIVE.get(c) or {}).get("ok"))


def doc_fields(con, p, names):
    """Only the named (dotted) fields of one doc, nested - SQLite picks them out, the doc is not parsed here."""
    try:
        r = con.execute("SELECT 1%s FROM docs WHERE path=?" % "".join(", data -> ?" for _ in names),
                        [fs_mirror._jpath(n) for n in names] + [p]).fetchone()
        if r is None:
            return None
        vals = [None if v is None else json.loads(v) for v in tuple(r)[1:]]
    except (sqlite3.Error, ValueError):
        d = fs_mirror.get(con, p)
        if d is None:
            return None
        vals = [fs_mirror.field(d, n) for n in names]
    out = {}
    for n, v in zip(names, vals):
        if v is not None:
            fs_mirror._set_path(out, n, v)
    return out


def _safe(v):
    if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
        return {"__fs__": "num", "v": "NaN" if v != v else ("Infinity" if v > 0 else "-Infinity")}
    if isinstance(v, dict):
        return {k: _safe(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_safe(x) for x in v]
    return v


def _json(obj):
    """JSON a browser can parse: a NaN / Infinity (Firestore stores them) travels as
    {"__fs__": "num", "v": "NaN"}. The walk only runs for a reply that holds one."""
    try:
        return json.dumps(obj, ensure_ascii=False, allow_nan=False)
    except ValueError:
        return json.dumps(_safe(obj), ensure_ascii=False)


def origin_ok(origin):
    return (not origin) or origin in ORIGINS or bool(_LOCAL.match(origin))


# ---- READ CONNECTIONS (store scope 12-15) ---------------------------------------------------------
# A GET used to open a new connection (PRAGMA journal_mode + the whole CREATE-IF-NOT-EXISTS schema,
# ~10 statements, each a GIL handoff in the runner process). Reads now borrow a READ-ONLY connection
# from a small pool: no schema script, no write lock ever taken. WAL readers see every commit made
# before each statement, so a reused connection is never behind. Writes (PUT / POST) keep their own
# fs_mirror.connect().
POOL_IDLE = 8                          # idle read connections kept
_POOL = {"path": None, "idle": []}
_POOL_LOCK = threading.Lock()


def _open_reader(path):
    if path == ":memory:":
        return fs_mirror.connect(path)
    from urllib.request import pathname2url
    con = sqlite3.connect("file:%s?mode=ro" % pathname2url(os.path.abspath(path)), uri=True, timeout=30,
                          check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def reader():
    """A read-only connection to the store (give it back with release())."""
    path = fs_mirror.db_path()
    with _POOL_LOCK:
        if _POOL["path"] != path:              # first use, or the store moved (tests): start over
            old, _POOL["idle"], _POOL["path"] = _POOL["idle"], [], None
            for c in old:
                try:
                    c.close()
                except Exception:
                    pass
            fs_mirror.connect(path).close()    # the file and its tables exist before a read-only open
            _POOL["path"] = path
        if _POOL["idle"]:
            return _POOL["idle"].pop()
    return _open_reader(path)


def release(con):
    if con is None:
        return
    with _POOL_LOCK:
        if (_POOL["path"] == fs_mirror.db_path() and len(_POOL["idle"]) < POOL_IDLE
                and not con.in_transaction):
            _POOL["idle"].append(con)
            return
    try:
        con.close()
    except Exception:
        pass


def close_readers():
    with _POOL_LOCK:
        old, _POOL["idle"], _POOL["path"] = _POOL["idle"], [], None
    for c in old:
        try:
            c.close()
        except Exception:
            pass


WHO_TTL = 2.0                          # whoami's "pulled" + "local" are reused this long ("now" / "seq" are always fresh)
_WHO = {}


def late_min(late):
    """Whole minutes the oldest of the late docs has waited (0 = none is late)."""
    return int((time.time() - min(late.values())) // 60) if late else 0


def whoami(con):
    key, now = fs_mirror.db_path(), time.time()
    hit = _WHO.get(key)
    if not hit or now - hit[0] >= WHO_TTL:
        hit = (now, {r["coll"]: r["at"] for r in con.execute("SELECT coll, at FROM pulls")}, local_colls(con),
               fs_mirror.waiting_late(con))
        _WHO.clear()
        _WHO[key] = hit
    return {"uid": fs_mirror.UID, "pulled": dict(hit[1]), "now": time.time(), "local": list(hit[2]),
            "late_n": len(hit[3]), "late_min": late_min(hit[3]),
            "seq": con.execute("SELECT MAX(seq) m FROM changes").fetchone()["m"] or 0}


CHANGES_POLL = 1.0                     # a waiting /v1/changes looks again this often (was 0.2 s: ~5 handoffs a second per idle tab)


class Handler(BaseHTTPRequestHandler):
    server_version = "edgelog-mirror/1"
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):          # quiet: the runner log is not an access log
        pass

    def _cors(self):
        o = self.headers.get("Origin")
        if o and origin_ok(o):
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, PUT, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Access-Control-Max-Age", "600")

    def _body(self, n):
        self._body_read = True
        return self.rfile.read(n)

    def _drain(self):
        """Read (and drop) a body the answer did not need. Closing with unread bytes makes Windows abort
        the connection, and the caller then sees WinError 10053 instead of our 403 (board 411 tests)."""
        if self._body_read:
            return
        self._body_read = True
        try:
            left = min(int(self.headers.get("Content-Length") or 0), 2 * MAX_BODY)
            if left > 0:
                self.connection.settimeout(2.0)
                while left > 0:
                    got = self.rfile.read(min(left, 65536))
                    if not got:
                        break
                    left -= len(got)
        except (OSError, ValueError):
            pass

    _body_read = False

    def _send(self, code, obj, html=False, raw_json=False):
        self._drain()
        body = (obj if isinstance(obj, str) else _json(obj)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8" if html
                         else "text/plain; charset=utf-8" if isinstance(obj, str) and not raw_json
                         else "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.close_connection = True
        self._cors()
        self.end_headers()
        try:
            self.wfile.write(body)
        except (ConnectionError, OSError):      # the page closed the connection first: nothing to do
            pass

    def _guard(self):
        if not _HOST.match(self.headers.get("Host") or "") or not origin_ok(self.headers.get("Origin")):
            self._send(403, {"error": "forbidden"})
            return False
        return True

    def do_OPTIONS(self):
        if not self._guard():
            return
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.close_connection = True
        self._cors()
        self.end_headers()

    def _route(self):
        u = urlsplit(self.path)
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        parts = [unquote(x) for x in u.path.strip("/").split("/")]
        return parts, q

    def do_GET(self):
        if not self._guard():
            return
        parts, q = self._route()
        if parts == ["v1", "ping"]:                 # who serves 8791 - answered without the store
            return self._send(200, dict(SERVED, ok=True, store="edgelog"))
        con = reader()
        try:
            if parts == [""]:
                return self._send(200, home_html(), html=True)
            if parts == ["v1", "home"]:
                return self._send(200, home_data(con))
            if parts[:2] == ["v1", "ids"] and len(parts) == 3:
                return self._send(200, ids_data(con, parts[2]))
            if parts == ["v1", "recent"]:
                n = min(max(int(q.get("limit") or 100), 1), 1000)
                return self._send(200, {"changes": [dict(r) for r in con.execute(
                    "SELECT seq, path, op, ts FROM changes ORDER BY seq DESC LIMIT ?", (n,))]})
            if parts == ["v1", "usage"]:
                return self._send(200, {"text": str(fs_mirror.usage())})
            if parts == ["v1", "status"]:
                return self._send(200, fs_mirror.status(con))
            if parts == ["v1", "whoami"]:
                return self._send(200, whoami(con))
            if parts[:2] == ["v1", "doc"] and len(parts) > 2:
                p = fs_mirror.doc_path("/".join(parts[2:]))
                d = doc_fields(con, p, [f for f in q["fields"].split(",") if f]) if q.get("fields") \
                    else fs_mirror.get(con, p)
                return self._send(404, {"error": "not stored", "path": p}) if d is None \
                    else self._send(200, {"path": p, "data": d})
            if parts[:2] == ["v1", "coll"] and len(parts) > 2:
                rows = fs_mirror.ls(con, "/".join(parts[2:]),
                                    json.loads(q["where"]) if q.get("where") else None,
                                    q.get("order_by"), q.get("desc") in ("1", "true"),
                                    int(q["limit"]) if q.get("limit") else None,
                                    q["fields"].split(",") if q.get("fields") else None,
                                    strict=q.get("fs") in ("1", "true"))
                if q.get("nest") in ("1", "true"):           # dotted names back into nested objects
                    out = []
                    for i, d in rows:
                        n = {}
                        for k, v in d.items():
                            if v is not None:
                                fs_mirror._set_path(n, k, v)
                        out.append((i, n))
                    rows = out
                return self._send(200, {"docs": [{"id": i, "data": d} for i, d in rows]})
            if parts == ["v1", "changes"]:
                since = int(q.get("since") or 0)
                end = time.time() + min(max(float(q.get("wait") or 0), 0.0), 25.0)
                while True:
                    seq, rows = fs_mirror.changes_since(con, since)
                    if rows or time.time() >= end:
                        return self._send(200, {"seq": seq, "changes": rows})
                    time.sleep(min(CHANGES_POLL, max(0.0, end - time.time())))
            self._send(404, {"error": "unknown route"})
        except (fs_mirror.MirrorError, ValueError) as e:
            self._send(400, {"error": str(e)})
        except Exception as e:
            self._send(500, {"error": "%s: %s" % (type(e).__name__, e)})
        finally:
            release(con)

    def do_POST(self):
        """POST /v1/record/<doc>?op=set|merge|update|delete - a page that just wrote this to
        Firestore tells the local store. Local only: nothing is queued for the publisher.

        POST /v1/cmd/<action> (board 294) - a read-only chart lookup (get_bars, get_blotter,
        similar_setups, config_trades) answered straight from this PC, body = the same payload the
        page would put in a users/{uid}/commands doc. Same code path as the runner's CommandThread,
        so the bars, next-contract flags and meta are identical - but no Firestore read or write,
        and requests run in parallel (one thread each) instead of one at a time."""
        if not self._guard():
            return
        parts, q = self._route()
        if parts[:2] == ["v1", "cmd"] and len(parts) == 3:
            return self._cmd(parts[2])
        op = q.get("op") or "merge"
        if parts[:2] != ["v1", "record"] or len(parts) < 4 or op not in ("set", "merge", "update", "delete"):
            return self._send(404, {"error": "unknown route"})
        if "json" not in (self.headers.get("Content-Type") or "").lower():
            return self._send(415, {"error": "Content-Type must be application/json"})
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > MAX_BODY:
            return self._send(413, {"error": "body too large"})
        con = fs_mirror.connect()
        try:
            data = json.loads(self._body(n).decode("utf-8") or "null") if n else None
            if op != "delete" and not isinstance(data, dict):
                return self._send(400, {"error": "body must be a JSON object"})
            ops = [("/".join(parts[2:]), op, data)]
            try:
                got = fs_mirror.record_many(con, ops)
            except sqlite3.OperationalError:        # busy or taken back: once more, then say so
                got = fs_mirror.record_many(con, ops)
            self._send(200, {"recorded": got})
        except (fs_mirror.MirrorError, ValueError) as e:
            self._send(400, {"error": str(e)})
        except Exception as e:
            fs_mirror._log_wait(fs_mirror.db_path(), "NOT STORED HERE (it is in Firestore): %s from the page: %s: %s"
                                % ("/".join(parts[2:]), type(e).__name__, e))
            self._send(500, {"error": "%s: %s" % (type(e).__name__, e)})
        finally:
            con.close()

    def _cmd(self, action):
        if action not in CMD_ACTIONS:
            return self._send(404, {"error": "unknown action"})
        if "json" not in (self.headers.get("Content-Type") or "").lower():
            return self._send(415, {"error": "Content-Type must be application/json"})
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > MAX_BODY:
            return self._send(413, {"error": "body too large"})
        try:
            payload = json.loads(self._body(n).decode("utf-8") or "{}") if n else {}
            if not isinstance(payload, dict):
                return self._send(400, {"error": "body must be a JSON object"})
            t0 = time.time()
            text, res = cmd_in_worker(action, payload)
            if text is not None:            # built and encoded by the chart worker: add the store's two keys
                return self._send(200, text[:-1] + ', "served_by": "local", "served_ms": %d}'
                                  % int((time.time() - t0) * 1000), raw_json=True)
            if res is None:
                res = run_cmd(action, payload)
            res = dict(res or {})
            res.setdefault("ok", False)
            res["served_by"] = "local"
            res["served_ms"] = int((time.time() - t0) * 1000)
            self._send(200, res)
        except Exception as e:
            self._send(500, {"ok": False, "error": "%s: %s" % (type(e).__name__, e)})

    def do_PUT(self):
        if not self._guard():
            return
        parts, q = self._route()
        if parts[:2] != ["v1", "doc"] or len(parts) < 4:
            return self._send(404, {"error": "unknown route"})
        if "json" not in (self.headers.get("Content-Type") or "").lower():
            return self._send(415, {"error": "Content-Type must be application/json"})
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > MAX_BODY:
            return self._send(413, {"error": "body must be 1..%d bytes" % MAX_BODY})
        con = fs_mirror.connect()
        try:
            data = json.loads(self._body(n).decode("utf-8"))
            sid = fs_mirror.put(con, "/".join(parts[2:]), data, q.get("from") or "",
                                merge=q.get("replace") not in ("1", "true"))
            self._send(200, {"queued": sid})
        except fs_mirror.MirrorError as e:
            self._send(403 if str(e).startswith("REFUSED") else 400, {"error": str(e)})
        except ValueError as e:
            self._send(400, {"error": "bad JSON: %s" % e})
        except Exception as e:
            self._send(500, {"error": "%s: %s" % (type(e).__name__, e)})
        finally:
            con.close()


CMD_ACTIONS = ("get_bars", "get_blotter", "similar_setups", "config_trades")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_cmd(action, payload, root=REPO, log=None):
    """The runner CommandThread's _serve, minus Firestore: same modules, same arguments."""
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    log = log or (lambda *a, **k: None)
    if action == "get_bars":
        from api.bars import load_session_bars
        return load_session_bars(root, payload, log)
    if action == "get_blotter":
        from api.blotter import load_blotter_rows
        return load_blotter_rows(root, payload, log)
    if action == "similar_setups":
        from api.similar import find_similar_setups
        return find_similar_setups(root, payload, log)
    if action == "config_trades":
        from api.configs import load_config_trades
        return load_config_trades(root, payload, log)
    return {"ok": False, "error": "unsupported action %r" % action}


# ---- CHART LOOKUPS IN THEIR OWN PROCESS (12-15, ledger repro) ------------------------------------------
# get_bars builds tens of thousands of candles in Python (ES 5m pad 150 = 60k bars, ~0.4 s) and encodes
# 6 MB of JSON. In the store's process that holds the GIL: 3 charts opening at once pushed 30 parallel
# whoami from ~0.03 s to 1-2 s. The standalone store therefore runs the /v1/cmd lookups in ONE worker
# process (spawned at start; it keeps the chart caches and warms the price file tails). The worker sends
# back the JSON text _send would write minus the two keys the store adds, so the reply bytes are the same.
# Any trouble with the worker (it died, it cannot start): that request runs in-process, as before, and
# the next one starts a fresh worker.
#
# Speed sweep 12-20 round 3: ONE worker made every read of a chart open wait in line (a new symbol on 8 charts = 16
# reads, 1.1 s of building one after another; a weekly chart 23 reads, 2 s). Helpers now take the reads the first
# worker is too busy for: CMD_WORKERS processes in all (EDGELOG_CHART_WORKERS, 1-4, default 3). Each is its own
# single-process pool, so a read is sent to a worker we choose:
#   - the first worker when it is free, else the least busy one;
#   - 10-second (any sub-minute) reads and everything that is not get_bars ALWAYS go to the first worker: only it
#     holds the 10-second price tails (80 MB each), a helper costs about 190 MB instead of 330.
# The answer does not depend on who builds it (same code, same files): the reply bytes stay the same.
# Warm-up is sent one price file at a time, so a chart opened right after a store restart is answered between two
# files instead of behind all eight (the first open then took 6 s). A worker reading a file counts as busy, and a
# helper takes reads only once it has answered ("ready"), so no read waits for a helper that is still starting.
CMD_WORKER = {"on": False, "pool": None, "log": print, "more": [], "busy": {}, "ready": set()}
_CMD_POOL_LOCK = threading.Lock()


def _cmd_workers():
    try:
        return max(1, min(4, int(os.environ.get("EDGELOG_CHART_WORKERS") or 3)))
    except ValueError:
        return 3


def _cmd_text(action, payload):
    """In the worker: (the reply's JSON text without served_by / served_ms, None), or (None, the dict)
    when the answer carries those keys itself (the store's assignment would then keep their place).
    A 10-second chart day is kept ready-made (see _READY): the same text again while nothing it is built from changed."""
    key = _ready_key(action, payload)
    if key is not None:
        z = _READY.pop(key, None)
        if z is not None:
            _READY[key] = z                  # used again: the newest
            _READY_ST["hit"] += 1
            return zlib.decompress(z).decode("utf-8"), None
    res = run_cmd(action, payload)
    out = _cmd_encode(res)
    if key is not None and out[0] is not None and isinstance(res, dict) and res.get("ok") is True:
        _READY[key] = zlib.compress(out[0].encode("utf-8"), 1)
        while len(_READY) > _READY_MAX:
            _READY.pop(next(iter(_READY)))
    return out


# Speed round 6 (12-20): ready-made 10-second days, in the worker that answers the sub-minute reads (worker 0).
# key (api.bars.ready_key: the request + every file the reply is built from + the switch table) -> the reply text,
# zlib-packed (~0.8 MB -> ~0.1 MB). A changed price file changes the key: the old rows are dropped and built again.
_READY = {}
_READY_MAX = 420                  # 2 markets x ~155 days, and room for other sub-minute requests
_READY_ST = {"stamps": None, "todo": [], "hit": 0, "built": 0}
_READY_SETTLE = 30.0              # a file changed this recently may still be being written: wait


def _ready_key(action, payload):
    if action != "get_bars" or not isinstance(payload, dict) or os.environ.get("EDGELOG_CHART_READY") == "0":
        return None
    try:
        if REPO not in sys.path:
            sys.path.insert(0, REPO)
        from api import bars
        return bars.ready_key(payload)
    except Exception:
        return None


def _cmd_ready_step():
    """In worker 0: build ONE 10-second day that is not ready yet (newest days first). Returns how many are left
    to look at (0 = all ready), None = not now (a file is still changing, or the keys cannot be made)."""
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    from api import bars
    stamps = {}
    for ins, tf, se in bars.READY_SET:
        k = bars.ready_key(bars.ready_pay(ins, tf, se, "2000-01-03"))
        if k is None:
            continue
        if any(s and time.time() - s[5] / 1e9 < _READY_SETTLE for s in (k[1], k[2])):
            return None
        stamps[(ins, tf, se)] = k[1:]
    if not stamps:
        return None
    st = _READY_ST
    if st["stamps"] != stamps:               # first time, or a price file / the switch table changed
        cur = set(stamps.values())
        for k in [k for k in _READY if k[1:] not in cur]:
            del _READY[k]
        todo = []
        for ins, tf, se in stamps:
            todo += [(i, ins, tf, se, d) for i, d in enumerate(bars.ready_days(ins, tf, se)[:_READY_MAX // (2 * len(stamps))])]
        st.update(stamps=stamps, todo=[t[1:] for t in sorted(todo)])
    todo = st["todo"]
    while todo:
        ins, tf, se, d = todo.pop(0)
        pay = bars.ready_pay(ins, tf, se, d)
        key = bars.ready_key(pay)
        if key is None or key in _READY:
            continue
        try:
            _cmd_text("get_bars", pay)
            st["built"] += 1
        except Exception:
            pass
        return len(todo)
    return 0


def _cmd_ready_stats():
    return {"n": len(_READY), "bytes": sum(len(z) for z in _READY.values()), "hit": _READY_ST["hit"], "built": _READY_ST["built"], "todo": len(_READY_ST["todo"])}


def _cmd_ready_chain(first=20.0, idle=30.0, gap=0.05):
    """Thread in the store: keeps the 10-second days ready-made, ONE day per worker call and only while worker 0 is
    free (a chart read asked meanwhile waits for one day at most, ~0.1 s); looks again every 30 s for a changed file."""
    def run():
        time.sleep(first)
        while CMD_WORKER["on"]:
            left = None
            try:
                pool, busy = CMD_WORKER["pool"], CMD_WORKER["busy"]
                if pool is not None and not busy.get(0, 0):
                    with _CMD_POOL_LOCK:
                        busy[0] = busy.get(0, 0) + 1
                    try:
                        left = pool.submit(_cmd_ready_step).result(timeout=300)
                    finally:
                        with _CMD_POOL_LOCK:
                            if busy.get(0, 0) > 0:
                                busy[0] -= 1
                else:
                    left = 1                 # busy: try again shortly
            except Exception:
                left = None
            time.sleep(gap if left else idle)
    if os.environ.get("EDGELOG_CHART_READY") == "0":
        return None
    t = threading.Thread(target=run, daemon=True, name="chart-ready")
    t.start()
    return t


def _cmd_encode(res):
    res = dict(res or {})
    res.setdefault("ok", False)
    if "served_by" in res or "served_ms" in res:
        return None, res
    text = _json(res)
    return (text, None) if text.endswith("}") and len(text) > 2 else (None, res)


def _cmd_warm_step(k, light=False, td=False):
    """In a worker: read ONE price file tail (number k of the warm list; light = a helper, no 10-second files;
    td = this worker answers the daily-row reads: it also builds the 5-minute files' daily-row tables).
    Returns the next number, or None when the list is done."""
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    from api import bars
    todo = [m for m in bars.WARM_SET if not (light and _sub_minute(m[1]))]
    if k < len(todo):
        bars.warm(lambda m: print(time.strftime("%Y-%m-%d %H:%M:%S ") + m + " (chart worker%s)" % (" helper" if light else ""),
                                  flush=True), masters=[todo[k]])
    more = list(bars.TD_WARM_SET) if td else []
    if len(todo) <= k < len(todo) + len(more):
        bars.td_warm([more[k - len(todo)]], lambda m: print(time.strftime("%Y-%m-%d %H:%M:%S ") + m + " (chart worker%s)" % (" helper" if light else ""), flush=True))
    return k + 1 if k + 1 < len(todo) + len(more) else None


def _sub_minute(timeframe):
    return str(timeframe or "").strip().lower().endswith("s")


def _cmd_warm_chain(get_pool, light, w=0):
    """Thread in the store: warm worker w one file at a time (a chart read asked meanwhile runs between two files).
    A helper (w > 0) is marked ready for reads once it has answered."""
    def run():
        k = 0
        try:
            while k is not None and CMD_WORKER["on"]:
                pool = get_pool()
                if pool is None:
                    return
                busy = CMD_WORKER["busy"]
                with _CMD_POOL_LOCK:
                    busy[w] = busy.get(w, 0) + 1
                try:
                    if w and w not in CMD_WORKER["ready"]:
                        pool.submit(os.getpid).result(timeout=300)
                        if CMD_WORKER["on"]:
                            CMD_WORKER["ready"].add(w)
                    k = pool.submit(_cmd_warm_step, k, light, w == _cmd_td_worker()).result(timeout=300)
                finally:
                    with _CMD_POOL_LOCK:
                        if busy.get(w, 0) > 0:
                            busy[w] -= 1
        except Exception:                    # warming is optional: the first read of a file then reads its tail
            pass
    t = threading.Thread(target=run, daemon=True, name="chart-warm" + ("-helper" if light else ""))
    t.start()
    return t


def _normal_priority():
    """Windows: put THIS process back at normal CPU, disk and memory priority if it runs below that.

    The store is started by a scheduled task, and Windows runs those 'below normal' with LOW disk priority and
    memory priority 2 (measured 12-20 on the store and on its chart worker). So whenever a test run or a backtest
    loaded the PC every chart read waited behind it (a 10-second day 0.1 s -> 0.9 s, opening five panes 3 s -> 5 s),
    and the worker's memory was the first to be paged out while it sat idle. This only ever raises to what any
    program started by hand gets, never above, and leaves a process that is already there (or higher) alone.
    It also opts out of Windows background throttling (a windowless process is run slowed down, on the efficiency
    cores: the same daily-chart read took 170 ms throttled and 90 ms not, measured 12-20 on an idle PC).
    Returns what it raised ({} = nothing to do), None when it could not look. Never raises."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        nt = ctypes.WinDLL("ntdll")
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.GetPriorityClass.argtypes = [wintypes.HANDLE]
        k.GetPriorityClass.restype = wintypes.DWORD
        k.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.GetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        nt.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p]
        nt.NtSetInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG]
        h, did = k.GetCurrentProcess(), {}
        if k.GetPriorityClass(h) in (0x4000, 0x40):                      # below normal / idle -> normal
            did["cpu"] = bool(k.SetPriorityClass(h, 0x20))
        io = wintypes.ULONG(2)
        if nt.NtQueryInformationProcess(h, 33, ctypes.byref(io), 4, None) == 0 and io.value < 2:   # ProcessIoPriority: 2 = normal
            io = wintypes.ULONG(2)
            did["disk"] = nt.NtSetInformationProcess(h, 33, ctypes.byref(io), 4) == 0
        mem = wintypes.ULONG(5)
        if k.GetProcessInformation(h, 0, ctypes.byref(mem), 4) and mem.value < 5:                  # ProcessMemoryPriority: 5 = normal
            mem = wintypes.ULONG(5)
            did["memory"] = bool(k.SetProcessInformation(h, 0, ctypes.byref(mem), 4))

        class _Throttle(ctypes.Structure):                               # PROCESS_POWER_THROTTLING_STATE
            _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
        th = _Throttle(1, 0, 0)                                          # ProcessPowerThrottling = 4; bit 1 = execution speed
        if k.GetProcessInformation(h, 4, ctypes.byref(th), 12) and not (th.ControlMask & 1 and not th.StateMask & 1):
            th = _Throttle(1, 1, 0)                                      # we decide, and the answer is: never slowed down
            did["speed"] = bool(k.SetProcessInformation(h, 4, ctypes.byref(th), 12))
        return did
    except Exception:
        return None


def _cmd_worker_init():
    """In the worker: exit when the store process is gone (a hard kill - the guard's or a restart's
    taskkill - would otherwise leave an idle worker holding the chart caches; checked 12-15)."""
    _normal_priority()
    import multiprocessing
    parent = multiprocessing.parent_process()
    if parent is None:
        return

    def watch():
        try:
            parent.join()
        finally:
            os._exit(0)
    threading.Thread(target=watch, daemon=True, name="store-watch").start()


def _cmd_pool():
    with _CMD_POOL_LOCK:
        if CMD_WORKER["pool"] is None:
            import multiprocessing
            from concurrent.futures import ProcessPoolExecutor
            CMD_WORKER["pool"] = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn"),
                                                     initializer=_cmd_worker_init)
        return CMD_WORKER["pool"]


def _cmd_helper(i):
    """Helper number i (0-based) as its own one-process pool, started on first use; None = no such helper."""
    with _CMD_POOL_LOCK:
        more = CMD_WORKER["more"]
        if i < 0 or i >= _cmd_workers() - 1:
            return None
        while len(more) <= i:
            more.append(None)
        if more[i] is None:
            import multiprocessing
            from concurrent.futures import ProcessPoolExecutor
            more[i] = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn"),
                                          initializer=_cmd_worker_init)
        return more[i]


def _cmd_helper_reset(i, why):
    with _CMD_POOL_LOCK:
        more = CMD_WORKER["more"]
        pool = more[i] if i < len(more) else None
        if pool is not None:
            more[i] = None
        CMD_WORKER["ready"].discard(i + 1)
    if CMD_WORKER["on"]:                     # a new one starts now and takes reads again once it answers
        _cmd_warm_chain(lambda: _cmd_helper(i), True, i + 1)
    try:
        CMD_WORKER["log"]("[mirror] chart helper %d restarted (%s)" % (i + 1, why))
    except Exception:
        pass
    if pool is not None:
        try:
            pool.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass


def _cmd_td_worker():
    """The worker that answers the daily-row reads (agg 'td'): it alone keeps the daily-row tables of the price
    files (api/bars.py _td_table), so they are built once and not in every worker. Helper 1, else the first."""
    return 1 if _cmd_workers() > 1 else 0


def _cmd_pick(action, payload):
    """Which worker takes this read: 0 = the first worker, n = helper n. See the note above CMD_WORKER."""
    n = _cmd_workers()
    if n <= 1 or action != "get_bars" or not isinstance(payload, dict) or _sub_minute(payload.get("timeframe")):
        return 0
    busy, ready = CMD_WORKER["busy"], CMD_WORKER["ready"]
    if payload.get("agg") == "td" and _cmd_td_worker() in ready:
        return _cmd_td_worker()
    return min([i for i in range(n) if i == 0 or i in ready], key=lambda i: (busy.get(i, 0), i))


def stop_cmd_worker(wait=False):
    """Stop every chart worker (the store going down, a test cleaning up). Lookups run in-process afterwards."""
    CMD_WORKER["on"] = False
    with _CMD_POOL_LOCK:
        pools = [CMD_WORKER["pool"]] + list(CMD_WORKER["more"])
        CMD_WORKER["pool"], CMD_WORKER["more"], CMD_WORKER["busy"], CMD_WORKER["ready"] = None, [], {}, set()
    for pool in pools:
        if pool is not None:
            try:
                pool.shutdown(wait=wait, cancel_futures=True)
            except Exception:
                pass


def _cmd_pool_reset(why):
    with _CMD_POOL_LOCK:
        pool, CMD_WORKER["pool"] = CMD_WORKER["pool"], None
    try:
        CMD_WORKER["log"]("[mirror] chart worker restarted (%s)" % why)
    except Exception:
        pass
    if pool is not None:
        try:
            pool.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass


def start_cmd_worker(log=print):
    """Standalone store: from now on /v1/cmd runs in the chart worker; it warms the price file tails first."""
    CMD_WORKER.update(on=True, log=log)
    try:
        # The store's OWN process too (speed round 5, 12-20): it takes every chart read off the socket and hands it to a
        # worker, and a scheduled task starts it below normal. The call was here since round 2 and was lost when the
        # workers became a pool, so with every core busy (a test run, a backtest) four chart reads took 7.4 s at this
        # door while the workers sat idle; at normal priority the same reads take 0.5 s (measured on a 20-core load).
        did = _normal_priority()
        if did:
            log("[mirror] store back at normal priority (%s)" % ", ".join(sorted(k for k, v in did.items() if v)))
        _cmd_pool().submit(_cmd_encode, {})      # starts the worker now (raises if it cannot: in-process then)
        _cmd_warm_chain(lambda: CMD_WORKER["pool"], False)
        n = _cmd_workers()
        for i in range(n - 1):               # helpers start at once too (tried one after the other: the first open after a
            _cmd_warm_chain(lambda i=i: _cmd_helper(i), True, i + 1)   # restart then waited longer, behind one worker)
        _cmd_ready_chain()                   # 10-second days ready-made, one at a time, after the warm-up
        log("[mirror] chart lookups run in their own worker process%s" % (" (+%d helper%s)" % (n - 1, "s" if n > 2 else "") if n > 1 else ""))
        return True
    except Exception as e:
        CMD_WORKER["on"] = False
        log("[mirror] chart worker not started (%s: %s) - chart lookups stay in this process" % (type(e).__name__, e))
        return False


def cmd_in_worker(action, payload):
    """(text, None) / (None, dict) from the chart worker; (None, None) = run it here instead. An error
    raised by the lookup itself is raised here, the same as running it in-process."""
    if not CMD_WORKER["on"]:
        return None, None
    from concurrent.futures.process import BrokenProcessPool
    busy = CMD_WORKER["busy"]
    with _CMD_POOL_LOCK:
        w = _cmd_pick(action, payload)
        busy[w] = busy.get(w, 0) + 1
    reset = (lambda why: _cmd_pool_reset(why)) if w == 0 else (lambda why: _cmd_helper_reset(w - 1, why))
    try:
        try:
            pool = _cmd_pool() if w == 0 else _cmd_helper(w - 1)
            if pool is None:                # fewer workers than a moment ago
                return None, None
            fut = pool.submit(_cmd_text, action, payload)
        except Exception as e:              # shut down / broken: start over next time, answer here now
            reset("%s: %s" % (type(e).__name__, e))
            return None, None
        try:
            return fut.result(timeout=300)
        except BrokenProcessPool as e:
            reset("%s: %s" % (type(e).__name__, e))
            return None, None
    finally:
        with _CMD_POOL_LOCK:
            if busy.get(w, 0) > 0:
                busy[w] -= 1


class _Server(ThreadingHTTPServer):
    # Windows: SO_REUSEADDR lets a SECOND socket bind a port another one is listening on (checked
    # 12-15: two make_server(p) both succeeded), so two stores could share 8791 and answer at random.
    # Without it a second bind fails (WinError 10048) and a restart still binds at once.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True
    # 12-15 (ledger repro): socketserver's default listen backlog is 5. With 3 chart get_bars holding the
    # GIL, 30 parallel whoami overflowed it and Windows REFUSED the rest (17 of 30, page fell back to
    # Firestore). Queue them instead.
    request_queue_size = 128


def make_server(port=PORT):
    return _Server(("127.0.0.1", int(port)), Handler)


WARM_DELAY = 20.0     # seconds after the server starts before the price file tails are read


def warm_bars(log=print, delay=None):
    """Board 294: pre-read the chart's price file tails on a daemon thread, a little after start, so the
    first chart open is warm. Runs beside everything else (no lock taken, nothing waits for it)."""
    def _run():
        try:
            time.sleep(max(0.0, float(WARM_DELAY if delay is None else delay)))
            if REPO not in sys.path:
                sys.path.insert(0, REPO)
            from api import bars
            bars.warm(log)
        except Exception as e:            # warming is optional: never let it reach the caller
            try:
                log("[mirror] bars warm-up skipped (%s: %s)" % (type(e).__name__, e))
            except Exception:
                pass
    t = threading.Thread(target=_run, daemon=True, name="bars-warm")
    t.start()
    return t


SERVED = {"mode": "runner", "pid": os.getpid(), "since": time.time()}   # /v1/ping


def serve_in_thread(port=PORT, log=print, mode="runner"):
    """Start the server on a daemon thread. Returns it, or None when the port is taken."""
    try:
        srv = make_server(port)
    except OSError as e:
        log("[mirror] local server NOT started on 127.0.0.1:%s (%s)" % (port, e))
        return None
    SERVED.update(mode=mode, pid=os.getpid(), since=time.time())
    threading.Thread(target=srv.serve_forever, daemon=True, name="fs-mirror-server").start()
    log("[mirror] local server: ON at http://127.0.0.1:%s" % port)
    warm_bars(log)
    return srv


STAMP_EVERY = 30.0


def _stamp_loop(feed, stop, every=None):
    """Keep the `live` stamps current between publisher passes (see LiveFeed.stamp). Local only."""
    con = None
    try:
        while not stop.wait(STAMP_EVERY if every is None else every):
            try:
                if con is None:
                    con = fs_mirror.connect()
                feed.stamp(con)
            except Exception:
                if con is not None:
                    try:
                        con.close()
                    except Exception:
                        pass
                con = None
    finally:
        if con is not None:
            con.close()


def _late_note(con, late, log):
    """One line when a change has waited longer than LATE_AFTER to reach Firestore, one when that is over.
    `late` = whether the first line is out; returns the new value. A doc Firestore refuses has its own REFUSED
    line and is left out, or it would keep this note on and hide the next real stop."""
    old = fs_mirror.waiting_late(con, skip=fs_mirror._REFUSED)
    m = late_min(old)
    if m and not late:
        log("[mirror] LATE: %d doc(s) have not reached Firestore, the oldest for %d min (%s). This PC has "
            "them; the phone and other computers see the old version" % (len(old), m, min(old, key=old.get)))
    elif late and not m:
        log("[mirror] LATE is over: nothing waits longer than %d min" % (fs_mirror.LATE_AFTER // 60))
    return bool(m)


def publish_loop(db, stop=None, every=PUBLISH_EVERY, log=print, live=False):
    """THE publisher: every `every` seconds send what is waiting in the outbox (changed docs only,
    one write per doc, budgeted). Never raises; says a failure once per 10 minutes."""
    stop = stop or threading.Event()
    last_err = 0.0
    late = False
    last_new = time.time()
    feed = None
    if live:
        try:
            feed = LiveFeed(db, log)
            feed.start()
            # Stamp the feeds healthy as soon as their first snapshots are stored (a few seconds),
            # not at the first publisher pass a minute later: the runner's boot-time reads then
            # find the PC copy usable instead of reading whole collections from Firestore.
            t0 = time.time()
            while time.time() - t0 < 25.0 and not all(st.get("ok") for st in LIVE.values()):
                if stop.wait(0.5):
                    break
            c0 = fs_mirror.connect()
            try:
                feed.check(c0)
            finally:
                c0.close()
            threading.Thread(target=_stamp_loop, args=(feed, stop), daemon=True, name="fs-mirror-stamp").start()
        except Exception as e:
            log("[mirror] live feed NOT started: %s: %s" % (type(e).__name__, e))
            feed = None
    failed = {}                                 # collection -> when its last read whole failed
    while not stop.wait(every):
        con = None
        cur = None
        try:
            con = fs_mirror.connect()
            if feed:
                feed.check(con)
            if fs_mirror.pending(con):
                fs_mirror.push(con, db, max_writes=PUBLISH_MAX, log=lambda m: log("[mirror] " + m.replace("[push] ", "publish: ")))
            fs_mirror.trim_changes(con)
            age = fs_mirror.last_backup_age_h()
            if age is None or age > 24.0:
                _out = fs_mirror.backup(con, log=lambda m: log("[mirror] " + m))
                if not os.environ.get("EDGELOG_FS_MIRROR_DB"):          # the real store only
                    fs_mirror.export_drive(_out, log=lambda m: log("[mirror] " + m))
            have = {r["coll"]: r["at"] for r in con.execute("SELECT coll, at FROM pulls")}
            # A read-whole that failed or was skipped waits FAIL_WAIT before it is tried again
            # (it used to be retried on every pass, a minute apart, all day).
            rest = lambda c: time.time() - failed.get(c, 0) > FAIL_WAIT
            todo = [c for c in ONCE_COLLS if c not in have and rest(c)] if feed else []
            due = [c for c in REFRESH_COLLS if c in have and time.time() - (have[c] or 0) > REFRESH_EVERY
                   and rest(c)]
            if "runs" not in have and rest("runs"):
                due.append("runs")
            if todo:                                # one collection per pass
                cur = todo[0]
                r = fs_mirror.pull(con, db, [cur], full=True,
                                   log=lambda m: log("[mirror] " + m.replace("[pull] ", "first read: ")))
                if (r.get(cur) or {}).get("mode") == "skipped" or (r.get(cur) or {}).get("note", "").startswith("stopped"):
                    failed[cur] = time.time()
                cur = None
            elif due:
                cur = due[0]
                r = fs_mirror.pull(con, db, [cur], full=True,
                                   log=lambda m: log("[mirror] " + m.replace("[pull] ", "refresh: ")))
                if (r.get(cur) or {}).get("mode") == "skipped" or (r.get(cur) or {}).get("note", "").startswith("stopped"):
                    failed[cur] = time.time()
                cur = None
                last_new = time.time()
            elif time.time() - last_new > NEW_EVERY:
                last_new = time.time()
                fs_mirror.pull(con, db, NEW_COLLS,
                               log=lambda m: log("[mirror] " + m.replace("[pull] ", "new from other machines: ")))
        except Exception as e:
            if cur:
                failed[cur] = time.time()
            if time.time() - last_err > 600:
                last_err = time.time()
                log("[mirror] publish skipped%s: %s: %s" % (" (reading %s whole - next try in %d h)"
                                                           % (cur, FAIL_WAIT // 3600) if cur else "",
                                                           type(e).__name__, e))
        finally:
            if con is not None:
                try:
                    late = _late_note(con, late, log)
                except Exception:
                    pass
                con.close()


# ---- THE STORE IN ITS OWN PROCESS (store scope 12-15, step 3) -------------------------------------
# In the runner the server shared one GIL with boot chores, paper EOD and 11 listener streams: a
# doc read that takes ms alone took 1-30 s there. With "standalone": true in config.json the store
# runs as its own process (`--wait`, below; started at logon by Startup\EdgeLogStore8791.vbs and,
# when it is not answering, by the runner's guard through C:\EdgeLog\detach.py). The publisher and
# the live feed STAY in the primary runner (one publisher, one listener set; whoami reads their
# health from the `live` table stamps). If the standalone store does not answer, the guard serves
# 8791 from the runner as before - the site never silently loses its local data.
GUARD_EVERY = 30.0                     # the runner's guard looks this often
GUARD_GRACE = 90.0                     # standalone store missing this long -> the runner serves 8791 itself
RELAUNCH_EVERY = 300.0                 # at most one launch of the standalone store per this


def probe(port=PORT, timeout=5.0):
    """Who answers 127.0.0.1:<port>: the /v1/ping mode ('standalone', 'runner', ...), 'edgelog' for a
    store too old to have /v1/ping, 'busy' for a socket that took the connection but did not answer
    in time, or None when nothing listens."""
    import socket
    import urllib.error
    import urllib.request
    try:                                 # (a refused connect takes ~2 s on Windows: it is retried)
        socket.create_connection(("127.0.0.1", int(port)), timeout=timeout).close()
    except OSError:
        return None
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/v1/ping" % int(port), timeout=timeout) as r:
            j = json.loads(r.read().decode("utf-8") or "{}")
            return (j.get("mode") or "edgelog") if j.get("store") == "edgelog" else "other"
    except urllib.error.HTTPError as e:
        return "edgelog" if "edgelog-mirror" in (e.headers.get("Server") or "") else "other"
    except ConnectionError:
        return None
    except urllib.error.URLError as e:
        return None if isinstance(e.reason, ConnectionError) else "busy"
    except OSError:
        return "busy"


def guard(launch, log=print, stop=None, port=PORT, every=None, grace=None, probe_fn=None, serve_fn=None):
    """The primary runner's side of a standalone store: keep it answering, or serve 8791 here.
    launch() starts the standalone process (detached). Runs on a daemon thread; never raises."""
    stop = stop or threading.Event()
    probe_fn = probe_fn or probe
    serve_fn = serve_fn or (lambda: serve_in_thread(port, log=log, mode="runner-fallback"))
    st = {"srv": None, "down_since": None, "launched": 0.0, "said": 0.0}

    def one():
        if st["srv"] is not None:                        # serving 8791 here until the next runner start
            return
        who = probe_fn(port)
        now = time.time()
        if who is not None:
            if st["down_since"] is not None:
                log("[mirror] store 8791: answering again (%s)" % who)
            st["down_since"] = None
            return
        if st["down_since"] is None:
            st["down_since"] = now
        if now - st["launched"] >= RELAUNCH_EVERY:
            st["launched"] = now
            try:
                launch()
                log("[mirror] store 8791: nothing answering - standalone store launched")
            except Exception as e:
                log("[mirror] store 8791: standalone launch FAILED: %s: %s" % (type(e).__name__, e))
        if now - st["down_since"] >= (GUARD_GRACE if grace is None else grace):
            st["srv"] = serve_fn()
            if st["srv"] is not None:
                log("[mirror] store 8791: standalone store NOT answering for %d s - the RUNNER serves 8791 "
                    "(fallback, until the next runner start)" % (now - st["down_since"]))
            elif now - st["said"] > 600:
                st["said"] = now
                log("[mirror] store 8791: NOT answering and the port is held - the site reads Firestore")

    def run():
        while True:
            try:
                one()
            except Exception as e:
                try:
                    log("[mirror] store guard: %s: %s" % (type(e).__name__, e))
                except Exception:
                    pass
            if stop.wait(GUARD_EVERY if every is None else every):
                return

    t = threading.Thread(target=run, daemon=True, name="fs-mirror-guard")
    t.start()
    return t, st


def standalone(port=PORT, log=print, retry=1.0, stop=None):
    """Bind 8791 as the standalone store. While another server holds the port (the runner before
    its restart, or its fallback) wait and take it the moment it is free; when it is already a
    standalone store, step aside (exit). Returns the server, or None."""
    stop = stop or threading.Event()
    said = 0.0
    while not stop.is_set():
        try:
            srv = make_server(port)
            SERVED.update(mode="standalone", pid=os.getpid(), since=time.time())
            return srv
        except OSError as e:
            who = probe(port)
            if who == "standalone":
                log("[mirror] store 8791: another standalone store is serving - this one exits")
                return None
            if time.time() - said > 600:
                said = time.time()
                log("[mirror] store 8791: port held (%s, %s) - waiting to take it" % (who, e))
        stop.wait(retry)
    return None


def migrate(log=print):
    """The store's schema migration at start (fs_mirror.connect -> ensure_indexes): builds any missing
    hot-field index before the first request is served; logs what it built and how long it took."""
    t0 = time.time()
    try:
        fs_mirror.connect().close()
    except Exception as e:
        log("[mirror] store migration failed: %s: %s" % (type(e).__name__, e))
        return
    m = dict(fs_mirror.LAST_MIGRATION)
    if m.get("built") or m.get("errors"):
        log("[mirror] store indexes: built %s in %.2f s%s" % (", ".join(m.get("built") or []) or "none",
            m.get("sec") or 0.0, ("; FAILED " + "; ".join(m["errors"])) if m.get("errors") else ""))
    else:
        log("[mirror] store indexes: all present (%.2f s)" % (time.time() - t0))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Local EDGE-LOG store over HTTP (127.0.0.1 only)")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--publish", action="store_true", help="also run the publisher to Firestore")
    ap.add_argument("--wait", action="store_true",
                    help="the standalone store: wait for the port, step aside for another standalone store")
    a = ap.parse_args(argv)
    fs_mirror.OWN_PROCESS = True
    log = lambda m: print(time.strftime("%Y-%m-%d %H:%M:%S ") + m, flush=True)  # noqa: E731
    if a.wait:
        srv = standalone(a.port, log=log)
        if srv is None:
            return 0
        log("[mirror] standalone store at http://127.0.0.1:%d (pid %d)" % (a.port, os.getpid()))
        migrate(log)
        if not start_cmd_worker(log):
            warm_bars(log)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        return 0
    if a.publish:
        threading.Thread(target=publish_loop, args=(fs_mirror.firestore_client(),), daemon=True,
                         name="fs-mirror-publish").start()
    srv = make_server(a.port)
    print("[mirror] local server at http://127.0.0.1:%d (Ctrl+C stops)" % a.port, flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
