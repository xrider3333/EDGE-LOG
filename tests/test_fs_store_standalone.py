"""Store scope 12-15 step 3: the 8791 store as its own process, guarded by the primary runner.

  * whoami "local" in a process WITHOUT the live feed reads the runner's `live` table stamps, so a
    standalone store keeps the page local (no Firestore fallback = no quota burn) - and drops a feed
    whose stamp went stale.
  * the runner's guard launches the standalone store when nothing answers, and serves 8791 itself
    after the grace; it does nothing while a store answers.
  * a waiting standalone store takes the port the moment it is free, and steps aside for another one.

Temp stores, free ports only - never 8791, never the live mirror.db."""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request

import pytest

from _threadwait import join_done

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import fs_mirror  # noqa: E402
import fs_mirror_server as S  # noqa: E402


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "m.db"))
    con = fs_mirror.connect()
    yield con
    con.close()
    S.close_readers()
    S._WHO.clear()
    S._HELD.clear()
    S.LIVE.clear()


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    assert p != 8791
    return p


def _pulled(con, colls):
    with con:
        for c in colls:
            con.execute("INSERT OR REPLACE INTO pulls(coll,at,n,mode,cursor) VALUES(?,?,?,?,NULL)",
                        (c, time.time(), 1, "live"))


def _stamp(con, colls, age=0.0):
    with con:
        con.execute("DELETE FROM live")
        con.executemany("INSERT INTO live(coll, at) VALUES(?,?)", [(c, time.time() - age) for c in colls])


def test_local_reads_the_runner_stamps_when_this_process_has_no_feed(store):
    S.LIVE.clear()
    _pulled(store, ["meta", "board", "trades", "runs"])
    assert S.local_colls(store) == ["runs"]                         # no feed known: only held colls
    _stamp(store, ["meta", "board", "trades"])
    assert S.local_colls(store) == ["board", "meta", "runs", "trades"]
    _stamp(store, ["meta", "board", "trades"], age=S.LIVE_MAX_AGE + 5)
    assert S.local_colls(store) == ["runs"]                         # stale stamps: back to Firestore


def test_stamp_skips_closed_or_broken_feeds(store):
    class W:
        def __init__(self, closed):
            self._closed = closed
    feed = S.LiveFeed(db=None, log=lambda m: None)
    feed.watches = {"meta": (None, "full", W(False)), "board": (None, "full", W(True)),
                    "trades": (None, "full", W(False))}
    S.LIVE.update({"meta": {"ok": True}, "board": {"ok": True}, "trades": {"ok": True, "redo": True}})
    feed.stamp(store)
    assert [r["coll"] for r in store.execute("SELECT coll FROM live")] == ["meta"]


def test_stamp_loop_renews_between_publisher_passes(store):
    feed = S.LiveFeed(db=None, log=lambda m: None)
    S.LIVE.update({"meta": {"ok": True}})
    stop = threading.Event()
    t = threading.Thread(target=S._stamp_loop, args=(feed, stop, 0.05), daemon=True)
    t.start()
    time.sleep(0.4)
    stopped = time.time()
    stop.set()
    assert join_done(t), "the stamp loop must end when it is told to stop"
    r = store.execute("SELECT at FROM live WHERE coll='meta'").fetchone()
    assert r and stopped - r["at"] < 2                              # from the stop, so a slow join is not a stale stamp


def test_probe_and_ping(store):
    assert S.probe(_free_port(), timeout=3) is None                 # nothing listens
    srv = S.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_address[1]
        assert S.probe(port) == S.SERVED["mode"]
        with urllib.request.urlopen("http://127.0.0.1:%d/v1/ping" % port, timeout=5) as r:
            j = json.loads(r.read())
        assert j["ok"] and j["store"] == "edgelog" and j["pid"] == os.getpid()
    finally:
        srv.shutdown()
        srv.server_close()


def test_guard_launches_then_falls_back_and_leaves_a_live_store_alone(store):
    said, launched, served = [], [], []
    stop = threading.Event()
    answers = iter([None, None, None] + ["standalone"] * 1000)
    t, st = S.guard(lambda: launched.append(1), log=said.append, stop=stop, port=1, every=0.02, grace=0.05,
                    probe_fn=lambda p: next(answers), serve_fn=lambda: served.append(1) or object())
    time.sleep(0.5)
    stop.set()
    assert join_done(t), "the guard must end when it is told to stop"
    assert launched == [1]                                          # once per RELAUNCH_EVERY
    assert served == [1] and st["srv"] is not None                  # then the runner serves 8791
    assert any("RUNNER serves 8791" in m for m in said)
    # a store that answers: the guard neither launches nor serves
    launched2, served2, stop2 = [], [], threading.Event()
    t2, st2 = S.guard(lambda: launched2.append(1), log=lambda m: None, stop=stop2, port=1, every=0.02,
                      grace=0.0, probe_fn=lambda p: "standalone", serve_fn=lambda: served2.append(1))
    time.sleep(0.2)
    stop2.set()
    assert join_done(t2), "the guard must end when it is told to stop"
    assert launched2 == [] and served2 == [] and st2["srv"] is None


def test_waiting_store_takes_the_port_when_it_is_free(store):
    holder = S.make_server(0)
    port = holder.server_address[1]
    threading.Thread(target=holder.serve_forever, daemon=True).start()
    got = {}
    t = threading.Thread(target=lambda: got.update(srv=S.standalone(port, log=lambda m: None, retry=0.05)))
    t.start()
    time.sleep(0.3)
    assert t.is_alive()                                             # held by a runner-mode server: waits
    holder.shutdown()
    holder.server_close()
    t.join(10)
    assert got["srv"] is not None and S.SERVED["mode"] == "standalone"
    got["srv"].server_close()
    S.SERVED["mode"] = "runner"


def test_standalone_process_serves_whoami_locally(tmp_path):
    db = tmp_path / "m.db"
    env = dict(os.environ, EDGELOG_FS_MIRROR_DB=str(db), PYTHONIOENCODING="utf-8")
    con = fs_mirror.connect(str(db))
    with con:
        for c in ("meta", "board", "runs"):
            con.execute("INSERT INTO pulls(coll,at,n,mode,cursor) VALUES(?,?,?,?,NULL)", (c, time.time(), 1, "live"))
        con.execute("INSERT INTO live(coll, at) VALUES('meta', ?)", (time.time(),))
        con.execute("INSERT INTO docs(path,coll,id,data,dirty) VALUES('meta/board_index','meta','board_index','{\"a\":1}',0)")
    con.close()
    port = _free_port()
    p = subprocess.Popen([sys.executable, "-u", os.path.join(REPO, "tools", "fs_mirror_server.py"), "--port",
                          str(port), "--wait"], env=env, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        t0 = time.time()
        while time.time() - t0 < 30 and S.probe(port, timeout=1) is None:
            time.sleep(0.2)
        assert S.probe(port) == "standalone"
        get = lambda u: json.loads(urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, u), timeout=10).read())  # noqa: E731
        w = get("/v1/whoami")
        assert w["local"] == ["meta", "runs"]                       # meta stamped by "the runner"; board not
        assert get("/v1/doc/meta/board_index")["data"] == {"a": 1}
        # a second standalone store steps aside
        p2 = subprocess.run([sys.executable, "-u", os.path.join(REPO, "tools", "fs_mirror_server.py"), "--port",
                             str(port), "--wait"], env=env, cwd=REPO, capture_output=True, text=True, timeout=60)
        assert p2.returncode == 0 and "another standalone store is serving" in p2.stdout
    finally:
        p.kill()
        p.wait(10)
