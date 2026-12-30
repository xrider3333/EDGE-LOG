"""Store scope 12-15: the 8791 speedups must answer exactly what the old code answered.

  * fs_mirror.ls with a limit and no filter is ordered + limited by SQLite (_ls_sql); every result is
    compared with the old whole-collection scan (_ls_sql forced off) - rows, order and values.
  * the server's pooled read-only connections never serve an old snapshot.
  * /v1/home reuses its whole-store size scan for HELD_TTL; whoami's pulled/local for WHO_TTL.

Temp stores only (tmp_path); the server binds port 0, never 8791. EDGELOG_STORE_COPY=<a COPY of
mirror.db> additionally runs the equivalence over the real collections (skipped when unset)."""
import itertools
import json
import os
import shutil
import sys
import threading
import time
import urllib.request

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fs_mirror  # noqa: E402
import fs_mirror_server as S  # noqa: E402


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "m.db"))
    con = fs_mirror.connect()
    yield con
    con.close()
    S.close_readers()
    S._HELD.clear()
    S._WHO.clear()


def _old(con, *a, **k):
    real = fs_mirror._ls_sql
    fs_mirror._ls_sql = lambda *x, **y: None
    try:
        return fs_mirror.ls(con, *a, **k)
    finally:
        fs_mirror._ls_sql = real


TS = lambda s: {"__fs__": "ts", "v": s}  # noqa: E731
VALUES = [None, 3, -1.5, 2, 2.0, True, False, 0, 1e300, "b", "a", "", "\u00e9t\u00e9", "Z", "10", "9",
          TS("2026-12-15T10:00:00+00:00"), TS("2026-01-01T00:00:00+00:00"), {"__fs__": "ref", "v": "x/y"},
          float("inf"), float("-inf"), 12345678901234567891]


def _fill(con, coll, n=60):
    with con:
        for i in range(n):
            v = VALUES[i % len(VALUES)]
            d = {"name": "doc %d" % i, "n": (i * 7) % 11, "s": "k%02d" % ((i * 5) % 13), "mixed": v,
                 "nested": {"x": (i * 3) % 7, "y": [i]}, "tie": 1, "uni": "\u00fc%d" % (i % 4)}
            if i % 4 == 0:
                d.pop("n")
            if i % 9 == 0:
                d["ts"] = TS("2026-%02d-01T00:00:00+00:00" % (1 + i % 12))
            else:
                d["ts"] = "2026-%02d-15" % (1 + i % 12)
            fs_mirror._upsert(con, "%s/%s" % (coll, "id%03d" % ((i * 37) % 101)), d)


ORDERS = [None, "__id__", "n", "s", "mixed", "nested.x", "missing", "tie", "ts", "uni", "name"]
FIELDS = [None, ["name"], ["name", "nested.x", "mixed", "missing"], ["nested"]]


def test_limit_pushed_into_sql_matches_the_scan(store):
    _fill(store, "runs")
    calls = []
    real = fs_mirror._ls_sql
    fs_mirror._ls_sql = lambda *a, **k: calls.append(1) or real(*a, **k)
    try:
        for ob, desc, strict, lim, fl in itertools.product(ORDERS, (False, True), (False, True),
                                                           (0, 1, 7, 500), FIELDS):
            new = fs_mirror.ls(store, "runs", order_by=ob, desc=desc, limit=lim, fields=fl, strict=strict)
            old = _old(store, "runs", order_by=ob, desc=desc, limit=lim, fields=fl, strict=strict)
            assert json.dumps(new) == json.dumps(old), (ob, desc, strict, lim, fl)
    finally:
        fs_mirror._ls_sql = real
    assert calls                                    # the SQL path really ran


def test_values_sql_cannot_order_exactly_go_to_the_scan(store):
    with store:
        fs_mirror._upsert(store, "board/a", {"o": {"k": 2}})
        fs_mirror._upsert(store, "board/b", {"o": [1, 2]})
        fs_mirror._upsert(store, "board/c", {"o": "x"})
        fs_mirror._upsert(store, "board/d", {"o": {"__fs__": "bytes", "v": "AA=="}})
    sql = fs_mirror._ls_sql(store, "board", "o", False, 2, None, False)
    assert sql is None                              # a map / list order value: the scan answers
    assert fs_mirror.ls(store, "board", order_by="o", limit=2) == _old(store, "board", order_by="o", limit=2)


def test_nan_docs_match_the_scan(store):
    with store:
        fs_mirror._upsert(store, "runs/a", {"v": float("nan"), "w": 1})
        fs_mirror._upsert(store, "runs/b", {"v": 2.0, "w": float("nan")})
        fs_mirror._upsert(store, "runs/c", {"v": 1.0, "w": 3})
    for ob, lim, fl in itertools.product((None, "w"), (1, 3), (None, ["w"])):
        new, old = (f(store, "runs", order_by=ob, limit=lim, fields=fl) for f in (fs_mirror.ls, _old))
        assert json.dumps(new) == json.dumps(old), (ob, lim, fl)


def test_filters_still_use_the_scan(store):
    _fill(store, "trades", 30)
    w = [["tie", "==", 1]]
    assert fs_mirror.ls(store, "trades", where=w, order_by="n", limit=5) == \
        _old(store, "trades", where=w, order_by="n", limit=5)


def _get(port, path):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=30) as r:
        return r.read()


@pytest.fixture
def server(store):
    srv = S.make_server(0)                          # never 8791
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def test_http_answers_are_byte_identical(store, server):
    _fill(store, "runs")
    for q, kw in [("limit=5", dict(limit=5)),
                  ("order_by=ts&desc=1&limit=7&fs=1", dict(order_by="ts", desc=True, limit=7, strict=True)),
                  ("order_by=n&limit=4&fields=name,nested.x", dict(order_by="n", limit=4, fields=["name", "nested.x"]))]:
        body = _get(server, "/v1/coll/runs?" + q)
        old = _old(store, "runs", **kw)
        assert body == S._json({"docs": [{"id": i, "data": d} for i, d in old]}).encode("utf-8"), q


def test_pooled_readers_never_serve_an_old_snapshot(store, server):
    with store:
        fs_mirror._upsert(store, "meta/x", {"v": 1})
    for want in range(1, 6):
        if want > 1:
            with store:
                fs_mirror._upsert(store, "meta/x", {"v": want})
        assert json.loads(_get(server, "/v1/doc/meta/x"))["data"] == {"v": want}
        got = json.loads(_get(server, "/v1/coll/meta?limit=1"))["docs"]
        assert got == [{"id": "x", "data": {"v": want}}]
    end = time.time() + 20                         # the server answers first and gives the connection back after that:
    while not S._POOL["idle"] and time.time() < end:   # on a busy PC the reply was here before the pool had it (12-27)
        time.sleep(0.01)
    assert S._POOL["idle"] and len(S._POOL["idle"]) <= S.POOL_IDLE
    with pytest.raises(Exception):                  # the pool's connections are read-only
        S._POOL["idle"][0].execute("DELETE FROM docs")


def test_home_size_scan_is_reused_and_whoami_stays_fresh(store, server, monkeypatch):
    with store:
        fs_mirror._upsert(store, "runs/1", {"a": 1})
    h1 = json.loads(_get(server, "/v1/home"))
    with store:
        fs_mirror._upsert(store, "runs/2", {"a": 2})
    h2 = json.loads(_get(server, "/v1/home"))
    assert [x["n"] for x in h2["held"] if x["coll"] == "runs"] == [1]      # reused inside HELD_TTL
    assert h2["last"] > h1["last"]                                         # the rest is fresh
    monkeypatch.setattr(S, "HELD_TTL", 0.0)
    h3 = json.loads(_get(server, "/v1/home"))
    assert [x["n"] for x in h3["held"] if x["coll"] == "runs"] == [2]
    w1 = json.loads(_get(server, "/v1/whoami"))
    assert list(w1) == ["uid", "pulled", "now", "local", "late_n", "late_min", "seq"]
    with store:
        fs_mirror._upsert(store, "runs/3", {"a": 3})
    w2 = json.loads(_get(server, "/v1/whoami"))
    assert w2["seq"] > w1["seq"] and w2["now"] >= w1["now"]               # seq is never cached


def test_changes_long_poll_wakes_on_a_change(store, server):
    seq = json.loads(_get(server, "/v1/changes?since=0"))["seq"]
    t0 = time.time()
    assert json.loads(_get(server, "/v1/changes?since=%d&wait=1" % seq))["changes"] == []
    assert time.time() - t0 < 2.5
    def write():
        c = fs_mirror.connect()
        with c:
            fs_mirror._upsert(c, "meta/y", {"v": 1})
        c.close()
    threading.Timer(0.3, write).start()
    ch = json.loads(_get(server, "/v1/changes?since=%d&wait=10" % seq))["changes"]
    assert [c["path"] for c in ch] == ["meta/y"]


@pytest.mark.skipif(not os.environ.get("EDGELOG_STORE_COPY"), reason="set EDGELOG_STORE_COPY to a COPY of mirror.db")
def test_real_store_copy_equivalence(tmp_path, monkeypatch):
    src = os.environ["EDGELOG_STORE_COPY"]
    assert os.path.abspath(src).lower() != os.path.abspath(r"C:\EdgeLog\fs_mirror\mirror.db").lower()
    dst = tmp_path / "copy.db"
    shutil.copyfile(src, dst)
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(dst))
    con = fs_mirror.connect()
    import re
    html = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "index.html"), encoding="utf-8").read()
    lite = re.search(r"const RUNS_LITE_FIELDS='([^']*)'", html).group(1).split(",")
    try:
        cases = [("runs", dict(limit=5)), ("runs", dict(limit=5, desc=True)),
                 # BUILDER 'Latest result' / run list (index.html _runsLiteFetch): newest 10 / 75 lite runs, + the
                 # 3-run Firestore check that _elRestLocal answers here (fs=1)
                 ("runs", dict(order_by="timestamp", desc=True, limit=10, fields=lite)),
                 ("runs", dict(order_by="timestamp", desc=True, limit=75, fields=lite)),
                 ("runs", dict(order_by="timestamp", desc=True, limit=3, fields=lite, strict=True)),
                 ("backtests", dict(order_by="createdAt", desc=True, limit=12)),
                 ("runs", dict(order_by="timestamp", desc=True, limit=75)),
                 ("runs", dict(order_by="timestamp", desc=True, limit=75, fields=["name", "famKey", "timestamp"])),
                 ("runs", dict(order_by="id", desc=True, limit=40)),
                 ("trades", dict(order_by="entryTime", desc=True, limit=20, strict=True)),
                 ("backtests", dict(order_by="createdAt", desc=True, limit=50, strict=True)),
                 ("board", dict(order_by="updatedAt", desc=True, limit=30, strict=True)),
                 ("paper_trades", dict(order_by="entryTime", desc=True, limit=40, strict=True)),
                 ("meta", dict(limit=10))]
        for coll, kw in cases:
            t0 = time.time()
            new = fs_mirror.ls(con, coll, **kw)
            t1 = time.time()
            old = _old(con, coll, **kw)
            t2 = time.time()
            assert S._json(new) == S._json(old), (coll, kw)
            print("%-12s %-70s new %.3fs old %.3fs rows %d" % (coll, kw, t1 - t0, t2 - t1, len(new)))
    finally:
        con.close()


def test_a_second_server_cannot_share_the_port(store):
    a = S.make_server(0)                            # never 8791
    try:
        with pytest.raises(OSError):
            S.make_server(a.server_address[1])
    finally:
        a.server_close()
