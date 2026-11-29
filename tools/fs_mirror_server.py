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
import sys
import threading
import time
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
REFRESH_EVERY = 12 * 3600.0
REFRESH_COLLS = ["meta", "runs", "board", "trades", "missed_trades"]
# NEW RUNS FROM OTHER MACHINES: a run the desktop PC's workers finished is in Firestore, not here.
# Every NEW_EVERY the publisher asks Firestore only for runs newer than the newest it holds (one
# count read when there are none) - so no machine has to reach this PC over the network.
NEW_EVERY = 600.0
NEW_COLLS = ["runs", "research_runs"]


NAMES = {"runs": "Runs (backtests / validates)", "research_runs": "Research runs", "board": "Open board",
         "trades": "Trades", "missed_trades": "Missed trades", "meta": "Status + settings",
         "control": "Controls"}


def _ago(sec):
    sec = max(0, int(sec))
    return ("%d s" % sec if sec < 90 else "%d min" % (sec // 60) if sec < 5400 else "%.1f h" % (sec / 3600.0)) + " ago"


def home_html(con):
    """The page behind the desktop icon: what this PC holds, in plain words. Read-only."""
    import html
    now = time.time()
    rows = con.execute("SELECT coll, COUNT(*) n, SUM(LENGTH(data)) b FROM docs GROUP BY coll ORDER BY n DESC").fetchall()
    last = con.execute("SELECT MAX(ts) m FROM changes").fetchone()["m"]
    recent = con.execute("SELECT path, op, ts FROM changes ORDER BY seq DESC LIMIT 15").fetchall()
    waiting = len(fs_mirror.pending(con))
    r, w = fs_mirror.day_totals()
    bk = fs_mirror.last_backup_age_h()
    e = html.escape
    tiles = [("LAST CHANGE", _ago(now - last) if last else "none yet"),
             ("WAITING TO REACH THE CLOUD COPY", str(waiting)),
             ("BACKUP", "none yet" if bk is None else "%.1f h ago" % bk),
             ("FIRESTORE USED TODAY", "-" if r is None else "%s reads / %s writes" % (format(r, ","), format(w, ",")))]
    out = ["<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=30><title>EDGE-LOG DATA</title>",
           "<style>body{background:#000;color:#ddd;font:14px/1.5 ui-monospace,Consolas,monospace;margin:28px;max-width:900px}"
           "h1{font-size:18px;letter-spacing:2px;color:#fff;margin:0}p{color:#888;margin:4px 0 22px}"
           ".t{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:24px}"
           ".t div{border:1px solid #333;padding:10px}.t b{display:block;color:#888;font-size:10px;letter-spacing:1px;font-weight:400}"
           ".t span{color:#fff;font-size:15px}table{border-collapse:collapse;width:100%;margin-bottom:24px}"
           "td,th{text-align:left;padding:5px 10px;border-bottom:1px solid #222}th{color:#888;font-size:10px;letter-spacing:1px;font-weight:400}"
           "td.n{text-align:right;color:#fff}a{color:#7fd}h2{font-size:11px;letter-spacing:2px;color:#888;font-weight:400}</style>",
           "<h1>EDGE-LOG DATA &middot; THIS PC</h1>",
           "<p>This PC holds the data. Firestore is the copy your phone sees. "
           "<a href='https://xrider3333.github.io/EDGE-LOG/?local=1'>Open the EDGE-LOG site</a></p>",
           "<div class=t>" + "".join("<div><b>%s</b><span>%s</span></div>" % (e(k), e(v)) for k, v in tiles) + "</div>",
           "<h2>WHAT IS HELD</h2><table><tr><th>WHAT</th><th>ITEMS</th><th>SIZE</th><th></th></tr>"]
    for c in rows:
        out.append("<tr><td>%s</td><td class=n>%s</td><td class=n>%.1f MB</td><td><a href='/v1/coll/%s?limit=50'>look</a></td></tr>"
                   % (e(NAMES.get(c["coll"], c["coll"])), format(c["n"], ","), (c["b"] or 0) / 1e6, e(c["coll"])))
    out.append("</table><h2>LATEST CHANGES</h2><table><tr><th>WHEN</th><th>WHAT</th><th></th></tr>")
    for x in recent:
        out.append("<tr><td>%s</td><td><a href='/v1/doc/%s'>%s</a></td><td>%s</td></tr>"
                   % (e(_ago(now - x["ts"])), e(x["path"]), e(x["path"]), "removed" if x["op"] == "delete" else ""))
    out.append("</table>")
    return "".join(out)


def origin_ok(origin):
    return (not origin) or origin in ORIGINS or bool(_LOCAL.match(origin))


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

    def _send(self, code, obj, html=False):
        body = (obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8" if html
                         else "text/plain; charset=utf-8" if isinstance(obj, str)
                         else "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.close_connection = True
        self._cors()
        self.end_headers()
        self.wfile.write(body)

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
        con = fs_mirror.connect()
        try:
            if parts == [""]:
                return self._send(200, home_html(con), html=True)
            if parts == ["v1", "status"]:
                return self._send(200, fs_mirror.status(con))
            if parts == ["v1", "whoami"]:
                pulls = {r["coll"]: r["at"] for r in con.execute("SELECT coll, at FROM pulls")}
                return self._send(200, {"uid": fs_mirror.UID, "pulled": pulls, "now": time.time()})
            if parts[:2] == ["v1", "doc"] and len(parts) > 2:
                p = fs_mirror.doc_path("/".join(parts[2:]))
                d = fs_mirror.get(con, p)
                return self._send(404, {"error": "not stored", "path": p}) if d is None \
                    else self._send(200, {"path": p, "data": d})
            if parts[:2] == ["v1", "coll"] and len(parts) > 2:
                rows = fs_mirror.ls(con, "/".join(parts[2:]),
                                    json.loads(q["where"]) if q.get("where") else None,
                                    q.get("order_by"), q.get("desc") in ("1", "true"),
                                    int(q["limit"]) if q.get("limit") else None,
                                    q["fields"].split(",") if q.get("fields") else None)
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
                    time.sleep(0.5)
            self._send(404, {"error": "unknown route"})
        except (fs_mirror.MirrorError, ValueError) as e:
            self._send(400, {"error": str(e)})
        except Exception as e:
            self._send(500, {"error": "%s: %s" % (type(e).__name__, e)})
        finally:
            con.close()

    def do_POST(self):
        """POST /v1/record/<doc>?op=set|merge|update|delete - a page that just wrote this to
        Firestore tells the local store. Local only: nothing is queued for the publisher."""
        if not self._guard():
            return
        parts, q = self._route()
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
            data = json.loads(self.rfile.read(n).decode("utf-8") or "null") if n else None
            if op != "delete" and not isinstance(data, dict):
                return self._send(400, {"error": "body must be a JSON object"})
            self._send(200, {"recorded": fs_mirror.record_many(con, [("/".join(parts[2:]), op, data)])})
        except (fs_mirror.MirrorError, ValueError) as e:
            self._send(400, {"error": str(e)})
        except Exception as e:
            self._send(500, {"error": "%s: %s" % (type(e).__name__, e)})
        finally:
            con.close()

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
            data = json.loads(self.rfile.read(n).decode("utf-8"))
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


def make_server(port=PORT):
    srv = ThreadingHTTPServer(("127.0.0.1", int(port)), Handler)
    srv.daemon_threads = True
    return srv


def serve_in_thread(port=PORT, log=print):
    """Start the server on a daemon thread. Returns it, or None when the port is taken."""
    try:
        srv = make_server(port)
    except OSError as e:
        log("[mirror] local server NOT started on 127.0.0.1:%s (%s)" % (port, e))
        return None
    threading.Thread(target=srv.serve_forever, daemon=True, name="fs-mirror-server").start()
    log("[mirror] local server: ON at http://127.0.0.1:%s" % port)
    return srv


def publish_loop(db, stop=None, every=PUBLISH_EVERY, log=print):
    """THE publisher: every `every` seconds send what is waiting in the outbox (changed docs only,
    one write per doc, budgeted). Never raises; says a failure once per 10 minutes."""
    stop = stop or threading.Event()
    last_err = 0.0
    last_new = time.time()
    while not stop.wait(every):
        con = None
        try:
            con = fs_mirror.connect()
            if fs_mirror.pending(con):
                fs_mirror.push(con, db, max_writes=PUBLISH_MAX, log=lambda m: log("[mirror] " + m.replace("[push] ", "publish: ")))
            fs_mirror.trim_changes(con)
            age = fs_mirror.last_backup_age_h()
            if age is None or age > 24.0:
                _out = fs_mirror.backup(con, log=lambda m: log("[mirror] " + m))
                if not os.environ.get("EDGELOG_FS_MIRROR_DB"):          # the real store only
                    fs_mirror.export_drive(_out, log=lambda m: log("[mirror] " + m))
            r = con.execute("SELECT MIN(at) m, COUNT(*) n FROM pulls WHERE coll IN (%s)"
                            % ",".join("?" * len(REFRESH_COLLS)), REFRESH_COLLS).fetchone()
            if r["n"] < len(REFRESH_COLLS) or time.time() - (r["m"] or 0) > REFRESH_EVERY:
                fs_mirror.pull(con, db, REFRESH_COLLS, full=True,
                               log=lambda m: log("[mirror] " + m.replace("[pull] ", "refresh: ")))
                last_new = time.time()
            elif time.time() - last_new > NEW_EVERY:
                last_new = time.time()
                fs_mirror.pull(con, db, NEW_COLLS,
                               log=lambda m: log("[mirror] " + m.replace("[pull] ", "new from other machines: ")))
        except Exception as e:
            if time.time() - last_err > 600:
                last_err = time.time()
                log("[mirror] publish skipped: %s: %s" % (type(e).__name__, e))
        finally:
            if con is not None:
                con.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Local EDGE-LOG store over HTTP (127.0.0.1 only)")
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--publish", action="store_true", help="also run the publisher to Firestore")
    a = ap.parse_args(argv)
    fs_mirror.OWN_PROCESS = True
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
