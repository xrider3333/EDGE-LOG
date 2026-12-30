"""Test server for the chart sweep: static files of the worktree + POST /cmd/get_bars answered by the worktree's api/bars.py
reading the price masters of the shared checkout (read only)."""
import os
import os as _os
_r=_os.path.join(_os.path.dirname(_os.path.abspath(__file__)),'raw1s')
if _os.path.isdir(_r) and not _os.environ.get('CHART_SWEEP_NO_1S'):_os.environ['EDGELOG_NT_1S']=_r   # stand-in 1s capture for the sweep
import sys, os, json, threading, faulthandler
faulthandler.dump_traceback_later(25, exit=False)
WT = sys.argv[1]; SHARED = sys.argv[2]; PORT = int(sys.argv[3])
sys.path.insert(0, WT)
os.chdir(WT)
import augur_engine.paths as P
P.UPLOADS = os.path.join(SHARED, "augur_uploads"); P.DB_PATH = os.environ.get("CHART_SWEEP_DB") or os.path.join(SHARED, "optimizer_history.db")
import augur_engine.data as D
D.UPLOADS = P.UPLOADS; D.DB_PATH = P.DB_PATH
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
LOCK = threading.Lock()
def redate(src, day):
    """the stand-in 1s files moved to another day, in their own folder beside them (the clock time of each row stays)"""
    import datetime as dt, re
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", day): raise ValueError("day")
    out = src + "_" + day
    for f in ("NQ_1s.csv", "ES_1s.csv"):
        g = os.path.join(out, f)
        if os.path.exists(g): continue
        os.makedirs(out, exist_ok=True); L = open(os.path.join(src, f)).read().split("\n")
        d0 = dt.datetime.fromtimestamp(int(L[1].split(",")[0]) - 5 * 3600, dt.timezone.utc).date(); s = (dt.date.fromisoformat(day) - d0).days * 86400
        with open(g + ".tmp", "w", newline="") as h: h.write("\n".join([L[0]] + [str(int(x.split(",", 1)[0]) + s) + "," + x.split(",", 1)[1] if x.strip() else x for x in L[1:]]))
        os.replace(g + ".tmp", g)
    return out
class H(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def end_headers(self):
        self.send_header("Cache-Control", "no-store"); super().end_headers()
    def do_GET(self):
        if self.path.split("?")[0] in ("/index.html", "/"):
            h = open(os.path.join(WT, "index.html"), encoding="utf-8", newline="").read()
            if os.environ.get("CHART_PLANT"):
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import plants; h = plants.put(h, os.environ["CHART_PLANT"])   # a known fault, in this test copy only
            k = "window._mcPickT=k=>mcPick(k);"
            assert k in h
            h = h.replace(k, k + "window._mcEval=s=>eval(s);", 1)
            i = h.rindex("</body>")
            h = h[:i] + '<script src="/_t/stub.js"></script>' + h[i:]
            out = h.encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out); return
        return super().do_GET()
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); body = json.loads(self.rfile.read(n) or b"{}")
        try:
            if self.path.startswith("/cmd/get_bars"):
                from api.bars import load_session_bars
                with LOCK:
                    res = load_session_bars(WT, body, lambda *a, **k: None)
            elif self.path.startswith("/cmd/sweep_1s"):
                # the sweep's switch: the stand-in 1s capture file on, or no 1s file at all (the state before the capture line exists)
                import api.bars as _b
                _d = os.path.dirname(os.path.abspath(__file__))
                _b.RAW_1S_DIR = "C:/EdgeLog/ohlc_addon" if body.get("real") else os.path.join(_d, "raw1s" if body.get("on") else "raw1s_none")   # real: the live capture, read only
                _day = None; _want = body.get("day")
                if _want and body.get("on") and not body.get("real"):
                    _b.RAW_1S_DIR = redate(_b.RAW_1S_DIR, _want)
                if body.get("on") and not body.get("real"):
                    import datetime as _dt
                    with open(os.path.join(_b.RAW_1S_DIR, "NQ_1s.csv")) as _f:
                        _f.readline(); _day = _dt.datetime.fromtimestamp(int(_f.readline().split(",")[0]) - 5 * 3600, _dt.timezone.utc).date().isoformat()
                res = {"ok": True, "day": _day, "dir": _b.RAW_1S_DIR, "has": sorted(x for x in os.listdir(_b.RAW_1S_DIR) if x.endswith("_1s.csv"))}
            else:
                res = {"ok": False, "error": "unsupported"}
        except Exception as e:
            import traceback; traceback.print_exc()
            res = {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}
        out = json.dumps(res, default=str).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
class S(ThreadingHTTPServer):
    request_queue_size = 128; daemon_threads = True   # six browsers load 25 files each at once: the usual queue of 5 refused some
S(("127.0.0.1", PORT), H).serve_forever()
