"""api/fs_local.py (runner write-through + unchanged-write filter) and tools/fs_mirror_server.py,
against the real Firestore SDK classes with the network commit replaced - no network, no real store."""
import json
import os
import sys
import threading
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fs_mirror  # noqa: E402
import fs_mirror_server  # noqa: E402
from api import fs_local  # noqa: E402

firestore = pytest.importorskip("google.cloud.firestore")
from google.auth.credentials import AnonymousCredentials  # noqa: E402
from google.cloud.firestore_v1 import batch as _batch, document as _doc, transaction as _txn  # noqa: E402

U = "users/%s/" % fs_mirror.UID


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "m.db"))
    monkeypatch.setenv("EDGELOG_FS_MIRROR", "1")
    sent = []

    def fake_commit(self, *a, **k):
        sent.append(len(self._write_pbs))
        if getattr(self, "_boom", False):
            raise RuntimeError("commit failed")
        self._write_pbs = []
        self.write_results = ["ok"] * sent[-1]
        return self.write_results
    monkeypatch.setattr(_batch.WriteBatch, "commit", fake_commit)
    monkeypatch.setattr(_txn.Transaction, "_commit", fake_commit)
    monkeypatch.setattr(_doc.DocumentReference, "delete", lambda self, *a, **k: sent.append(1))
    fs_local._tl.__dict__.pop("con", None)
    db = firestore.Client(project="t", credentials=AnonymousCredentials())
    yield db, sent
    fs_local.uninstall()
    con = fs_local._tl.__dict__.pop("con", None)
    if con is not None:
        con.close()


def _trade(db, i):
    return db.document(U + "paper_trades/t%d" % i)


def _pass(db, n=3, pnl=1.0, boom=False):
    b = db.batch()
    for i in range(n):
        b.set(_trade(db, i), {"leg": "ORB", "pnl": pnl if i == 0 else 5.0,
                              "createdAt": firestore.SERVER_TIMESTAMP}, merge=True)
    if boom:
        b._boom = True
    return b.commit()


def test_off_by_default_changes_nothing(env):
    db, sent = env
    assert fs_local.config() == {"server": False, "publish": False, "write_through": False, "dedupe": False, "live": False, "local_reads": False,
                                 "standalone": False, "throttle": {}}
    fs_local.install(log=lambda m: None)
    _pass(db)
    _pass(db)
    assert sent == [3, 3] and not os.path.exists(fs_mirror.db_path())


def test_write_through_keeps_local_store_current(env):
    db, sent = env
    fs_local.install({"write_through": True}, log=lambda m: None)
    _pass(db)
    _pass(db)                                            # no dedupe: both passes go out in full
    assert sent == [3, 3]
    con = fs_mirror.connect()
    d = fs_mirror.get(con, "paper_trades/t0")
    assert d["leg"] == "ORB" and d["pnl"] == 1.0 and d["createdAt"]["__fs__"] == "ts"
    _trade(db, 0).update({"pnl": 2.5, "x.y": 1, "gone": firestore.DELETE_FIELD})
    _trade(db, 1).set({"only": True})                    # full replace
    _trade(db, 2).delete()
    assert fs_mirror.get(con, "paper_trades/t0")["pnl"] == 2.5
    assert fs_mirror.get(con, "paper_trades/t0")["x"] == {"y": 1}
    assert fs_mirror.get(con, "paper_trades/t1") == {"only": True}
    assert fs_mirror.get(con, "paper_trades/t2") is None
    assert fs_mirror.pending(con) == []                  # write-through never queues a push
    db.document("other/x").set({"a": 1})                 # outside users/{uid}: passes, not stored
    assert sent[-1] == 1
    con.close()


def test_dedupe_skips_unchanged_batched_sets_only(env, monkeypatch):
    db, sent = env
    fs_local.install({"write_through": True, "dedupe": True}, log=lambda m: None)
    _pass(db)
    assert _pass(db) == [] and sent == [3]               # identical pass: nothing sent, no commit
    _pass(db, pnl=9.0)                                   # one doc changed -> one write
    assert sent == [3, 1]
    con = fs_mirror.connect()
    assert fs_mirror.get(con, "paper_trades/t0")["pnl"] == 9.0
    _trade(db, 1).set({"leg": "ORB", "pnl": 5.0, "createdAt": firestore.SERVER_TIMESTAMP}, merge=True)
    assert sent == [3, 1, 1]                             # a single doc.set() is never filtered
    t = db.transaction()
    t.set(_trade(db, 1), {"leg": "ORB", "pnl": 5.0}, merge=True)
    t._commit()
    assert sent[-1] == 1                                 # nor is a transaction
    monkeypatch.setattr(fs_local, "DEDUPE_MAX_AGE", 0.0)
    _pass(db, pnl=9.0)
    assert sent[-1] == 3                                 # older than the re-send age: all go again
    con.close()


def test_a_doc_written_twice_in_one_batch_keeps_the_last(env):
    """Board 417 (12-28): two DIP trades share a doc. The second was skipped as 'unchanged' and the first stayed."""
    db, sent = env
    fs_local.install({"write_through": True, "dedupe": True}, log=lambda m: None)
    con = fs_mirror.connect()
    for _ in range(3):                                   # the same evening pass, run again and again
        b = db.batch()
        for pnl in (1.0, 2.0):
            b.set(_trade(db, 0), {"leg": "DIP", "pnl": pnl}, merge=True)
        b.set(_trade(db, 1), {"leg": "ORB", "pnl": 5.0}, merge=True)
        b.commit()
        assert fs_mirror.get(con, "paper_trades/t0")["pnl"] == 2.0
    assert sent == [3, 2, 2]                             # an unchanged single doc is still skipped
    con.close()


def test_failed_commit_records_nothing(env):
    db, sent = env
    fs_local.install({"write_through": True, "dedupe": True}, log=lambda m: None)
    with pytest.raises(RuntimeError):
        _pass(db, boom=True)
    con = fs_mirror.connect()
    assert fs_mirror.get(con, "paper_trades/t0") is None
    con.close()
    _pass(db)
    assert sent == [3, 3]                                # the retry sends everything


def _http(port, method, path, body=None, headers=None):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers=dict({"Content-Type": "application/json"}, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode() or "null") if "json" in r.headers.get("Content-Type", "") else r.read().decode(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "null"), e.headers


def test_server_reads_writes_feed_and_guards(env):
    con = fs_mirror.connect()
    with con:
        fs_mirror._upsert(con, "runs/1", {"name": "NOISE one", "famKey": "NOISE"})
        fs_mirror._upsert(con, "runs/2", {"name": "ORB two", "famKey": "ORB"})
    srv = fs_mirror_server.make_server(0)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert _http(port, "GET", "/v1/doc/runs/1")[1]["data"]["name"] == "NOISE one"
        assert _http(port, "GET", "/v1/doc/runs/9")[0] == 404
        code, out, _ = _http(port, "GET", "/v1/coll/runs?fields=name&where=%5B%5B%22famKey%22%2C%22%3D%3D%22%2C%22ORB%22%5D%5D")
        assert out == {"docs": [{"id": "2", "data": {"name": "ORB two"}}]}
        seq = _http(port, "GET", "/v1/changes?since=0")[1]["seq"]
        assert _http(port, "PUT", "/v1/doc/meta/note?from=T", {"a": 1})[0] == 200
        ch = _http(port, "GET", "/v1/changes?since=%d&wait=2" % seq)[1]["changes"]
        assert [c["path"] for c in ch] == ["meta/note"]
        assert fs_mirror.get(con, "meta/note") == {"a": 1} and len(fs_mirror.pending(con)) == 1
        assert _http(port, "PUT", "/v1/doc/backtests/j?from=T", {"a": 1})[0] == 403        # live path
        assert _http(port, "PUT", "/v1/doc/meta/x", {"a": 1})[0] == 400                     # no sender
        site = {"Origin": "https://xrider3333.github.io"}
        code, _, hdr = _http(port, "GET", "/v1/doc/runs/1", headers=site)
        assert code == 200 and hdr["Access-Control-Allow-Origin"] == site["Origin"]
        assert _http(port, "GET", "/v1/doc/runs/1", headers={"Origin": "https://evil.example"})[0] == 403
        assert _http(port, "PUT", "/v1/doc/meta/x?from=T", {"a": 1}, {"Origin": "https://evil.example"})[0] == 403
        assert _http(port, "GET", "/v1/doc/runs/1", headers={"Host": "evil.example"})[0] == 403
        assert "runs" in _http(port, "GET", "/v1/status")[1]
    finally:
        srv.shutdown()
        srv.server_close()
        con.close()


def test_a_refused_write_still_gets_its_answer(env):
    """The refusal comes before the body is read; it must arrive all the same, every time."""
    srv = fs_mirror_server.make_server(0)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    big = {"a": "x" * 900000}
    try:
        for _ in range(15):
            assert _http(port, "PUT", "/v1/doc/meta/x?from=T", big, {"Origin": "https://evil.example"})[0] == 403
            assert _http(port, "PUT", "/v1/nothing", big)[0] == 404
            assert _http(port, "POST", "/v1/cmd/nothing", big)[0] == 404
            assert _http(port, "PUT", "/v1/doc/meta/x?from=T", big, {"Content-Type": "text/plain"})[0] == 415
    finally:
        srv.shutdown()
        srv.server_close()


def test_local_first_status_doc(env, monkeypatch):
    db, sent = env
    rule = {"meta/pc_load": {"every": 170, "ignore": ["ts"]}}
    fs_local.install({"write_through": True, "throttle": rule}, log=lambda m: None)
    ref = db.document(U + "meta/pc_load")
    con = fs_mirror.connect()
    ref.set({"cpu": 10, "ts": 1})
    assert sent == [1]
    ref.set({"cpu": 10, "ts": 2})                     # only the clock moved: local only
    assert sent == [1] and fs_mirror.get(con, "meta/pc_load")["ts"] == 2
    b = db.batch()
    b.set(ref, {"cpu": 10, "ts": 3})
    b.commit()
    assert sent == [1] and fs_mirror.get(con, "meta/pc_load")["ts"] == 3
    ref.set({"cpu": 55, "ts": 4})                     # real content changed: sent at once
    assert sent == [1, 1]
    real = fs_mirror.time.time
    monkeypatch.setattr(fs_mirror.time, "time", lambda: real() + 200)
    ref.set({"cpu": 55, "ts": 5})                     # `every` seconds passed: sent again
    assert sent == [1, 1, 1]
    monkeypatch.setattr(fs_mirror.time, "time", real)
    db.document(U + "meta/other").set({"a": 1})
    db.document(U + "meta/other").set({"a": 1})       # a doc with no rule always goes through
    assert sent == [1, 1, 1, 1, 1]
    assert fs_local.STATS["throttled"] >= 2
    con.close()


def test_home_page_and_its_data(env):
    con = fs_mirror.connect()
    try:
        fs_mirror._upsert(con, "runs/1", {"name": "NOISE one"})
        fs_mirror._upsert(con, "meta/watch", {"v": 1})
        con.commit()
        h = fs_mirror_server.home_data(con)
        ids = fs_mirror_server.ids_data(con, "meta")
    finally:
        con.close()
    page = fs_mirror_server.home_html()
    assert "EDGE LOG" in page and "RESEARCH" in page and "/v1/home" in page
    assert {"coll": "runs", "name": "Runs (backtests / validates)"}.items() <= [x for x in h["held"] if x["coll"] == "runs"][0].items()
    assert h["waiting"] == 0 and h["last"]
    assert [d["id"] for d in ids["docs"]] == ["watch"] and ids["docs"][0]["ts"]


def test_live_feed_snapshot_is_stored_and_listed(env):
    S = fs_mirror_server
    con = fs_mirror.connect()
    try:
        fs_mirror._upsert(con, "board/old", {"t": 1})
        fs_mirror._upsert(con, "board/keep", {"t": 1})
        fs_mirror._upsert(con, "control/quiet_status", {"local": 1})
        con.commit()
        n = S.apply_live(con, "board", "full", ["keep", "new"],
                         [("ADDED", "keep", {"t": 2}, None), ("ADDED", "new", {"t": 3}, None)], True)
        assert n == 3 and fs_mirror.get(con, "board/old") is None      # gone upstream: removed here
        assert fs_mirror.get(con, "board/keep") == {"t": 2} and fs_mirror.get(con, "board/new") == {"t": 3}
        S.apply_live(con, "board", "full", [], [("REMOVED", "new", None, None)], False)
        assert fs_mirror.get(con, "board/new") is None
        # a doc this PC writes first is never replaced by the older copy coming back
        S.apply_live(con, "control", "full", ["quiet_status"], [("ADDED", "quiet_status", {"old": 1}, None)],
                     True, skip={"control/quiet_status"})
        assert fs_mirror.get(con, "control/quiet_status") == {"local": 1}
        # a window keeps what leaves it; a job that leaves the live-status query is read once more
        fs_mirror._upsert(con, "paper_trades/p1", {"x": 1})
        fs_mirror._upsert(con, "backtests/a", {"status": "running"})
        fs_mirror._upsert(con, "backtests/b", {"status": "queued"})
        con.commit()
        S.apply_live(con, "paper_trades", "window", [], [("REMOVED", "p1", None, None)], False)
        assert fs_mirror.get(con, "paper_trades/p1") == {"x": 1}
        S.apply_live(con, "backtests", "status", ["b"], [("ADDED", "b", {"status": "queued"}, None)], True,
                     fetch=lambda i: {"status": "done", "id": i})
        assert fs_mirror.get(con, "backtests/a") == {"status": "done", "id": "a"}
        assert fs_mirror.get(con, "backtests/b") == {"status": "queued"}
        # the page may read a collection here only while its feed is attached
        S.LIVE.clear()
        assert "board" not in S.local_colls(con)
        S.LIVE["board"] = {"ok": True}
        assert "board" in S.local_colls(con)
    finally:
        S.LIVE.clear()
        con.close()


def test_strict_order_leaves_out_docs_without_the_field(env):
    con = fs_mirror.connect()
    try:
        fs_mirror._upsert(con, "trades/a", {"date": "2026-01-02"})
        fs_mirror._upsert(con, "trades/b", {"x": 1})
        fs_mirror._upsert(con, "trades/c", {"date": "2026-01-01"})
        con.commit()
        assert [i for i, _ in fs_mirror.ls(con, "trades", order_by="date", strict=True)] == ["c", "a"]
        assert len(fs_mirror.ls(con, "trades", order_by="date")) == 3
    finally:
        con.close()


def test_doc_read_can_ask_for_some_fields(env):
    con = fs_mirror.connect()
    try:
        fs_mirror._upsert(con, "runs/7", {"regime": {"a": 1, "b": 2}, "multiplier": 20, "points": [1, 2]})
        con.commit()
        assert fs_mirror_server.doc_fields(con, "runs/7", ["regime.a", "multiplier", "nope"]) == \
            {"regime": {"a": 1}, "multiplier": 20}
        assert fs_mirror_server.doc_fields(con, "runs/8", ["multiplier"]) is None
    finally:
        con.close()


def test_runner_reads_come_from_the_pc_only_while_the_feed_is_stamped_healthy(env, tmp_path):
    import time

    class Real(object):                     # the Firestore side: only its references are used
        def __init__(self, p="users"):
            self.p = p

        def collection(self, n):
            return Real(self.p + "/" + n)

        def document(self, n):
            return Real(self.p + "/" + n)

        def get(self):
            return "FIRESTORE:" + self.p

    db, uid = Real(""), fs_mirror.UID
    con = fs_mirror.connect()
    fs_mirror._upsert(con, "backtests/a", {"status": "running", "n": 1}, update_time="2026-11-29T10:00:00+00:00")
    fs_mirror._upsert(con, "backtests/b", {"status": "queued"})
    fs_mirror._upsert(con, "control/quiet", {"on": True})
    con.commit()
    fs_local._CFG_AT[1] = None
    fs_local._RD.__dict__.pop("con", None)
    fs_local._RD_NEXT.clear()
    assert fs_local.coll(db, uid, "backtests") is None                     # switch off: Firestore
    (tmp_path / "config.json").write_text(json.dumps({"local_reads": True}))
    fs_local._CFG_AT[1] = None
    assert fs_local.coll(db, uid, "backtests") is None                     # feed not stamped: Firestore
    assert fs_local.doc_get(db, uid, "control", "quiet")[1] is False
    S = fs_mirror_server
    S.LIVE.clear()
    S.LIVE.update({"backtests": {"ok": True}, "control": {"ok": True}, "board": {"ok": False}})
    feed = S.LiveFeed(None, log=lambda m: None)
    feed.check(con)
    assert fs_local.coll(db, uid, "board") is None                         # that feed is not healthy
    assert fs_local.coll(db, "someone-else", "backtests") is None
    lc = fs_local.coll(db, uid, "backtests")
    got = list(lc.where("status", "==", "running").stream())
    assert [g.id for g in got] == ["a"] and got[0].to_dict() == {"status": "running", "n": 1}
    assert got[0].reference.p.endswith("/backtests/a") and got[0].update_time.year == 2026
    snap, pc = fs_local.doc_get(db, uid, "control", "quiet")
    assert pc and snap.to_dict() == {"on": True}
    snap, pc = fs_local.doc_get(db, uid, "control", "missing")           # not held here: ask Firestore
    assert pc is False and str(snap).startswith("FIRESTORE:")
    con.execute("UPDATE live SET at=?", (time.time() - 600,))             # stamp gone stale: Firestore
    con.commit()
    assert fs_local.coll(db, uid, "backtests") is None
    feed.check(con)
    fs_local._RD_NEXT[("backtests", "t")] = 0.0                            # the periodic real read
    assert fs_local.coll(db, uid, "backtests", tag="t") is None
    assert fs_local.coll(db, uid, "backtests", tag="t") is not None
    S.LIVE.clear()
    fs_local._CFG_AT[1] = None
    fs_local._RD.__dict__.pop("con", None)
    con.close()
