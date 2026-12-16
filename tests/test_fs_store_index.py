"""Store scope step 4 (12-15): the hot "newest first" reads use an expression index and still answer
exactly what the old code answered.

  * a fresh store gets every HOT_ORDER index on connect (the migration); a second check builds nothing.
  * the hot query reads the index (EXPLAIN QUERY PLAN), not docs_coll + a temp sort.
  * every hot order (many value types, desc / asc, strict, limits, projections) equals the old
    whole-collection scan, and the HTTP bytes equal the old answer.
  * a store without the index answers the same rows (the index is a speedup only).
  * writes of docs the index expression has to read (NaN, Infinity, odd values) still land.

Temp stores only (tmp_path); the server binds port 0, never 8791."""
import itertools
import json
import os
import sys
import threading
import urllib.request

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fs_mirror  # noqa: E402
import fs_mirror_server as S  # noqa: E402

TEST_ORDERS = ["mixed", "n", "s", "ts", "nested.x", "missing", "tie", "uni", "name"]


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "m.db"))
    monkeypatch.setattr(fs_mirror, "HOT_ORDER", fs_mirror.HOT_ORDER + tuple(("runs", f) for f in TEST_ORDERS))
    con = fs_mirror.connect()
    yield con
    con.close()
    S.close_readers()
    S._HELD.clear()
    S._WHO.clear()


def _old(con, *a, **k):
    """The pre-index answer: the whole-collection Python scan."""
    real = fs_mirror._ls_sql
    fs_mirror._ls_sql = lambda *x, **y: None
    try:
        return fs_mirror.ls(con, *a, **k)
    finally:
        fs_mirror._ls_sql = real


TS = lambda s: {"__fs__": "ts", "v": s}  # noqa: E731
VALUES = [None, 3, -1.5, 2, 2.0, True, False, 0, 1e300, "b", "a", "", "été", "Z", "10", "9",
          TS("2026-12-15T10:00:00+00:00"), TS("2026-01-01T00:00:00+00:00"), {"__fs__": "ref", "v": "x/y"},
          float("inf"), float("-inf"), 12345678901234567891]


def _fill(con, coll, n=60):
    with con:
        for i in range(n):
            v = VALUES[i % len(VALUES)]
            d = {"name": "doc %d" % i, "n": (i * 7) % 11, "s": "k%02d" % ((i * 5) % 13), "mixed": v,
                 "nested": {"x": (i * 3) % 7, "y": [i]}, "tie": 1, "uni": "ü%d" % (i % 4),
                 "timestamp": "2026-12-%02dT10:00:00" % (1 + i % 28)}
            if i % 4 == 0:
                d.pop("n")
            if i % 9 == 0:
                d["ts"] = TS("2026-%02d-01T00:00:00+00:00" % (1 + i % 12))
            else:
                d["ts"] = "2026-%02d-15" % (1 + i % 12)
            fs_mirror._upsert(con, "%s/%s" % (coll, "id%03d" % ((i * 37) % 101)), d)


def _indexes(con):
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index'")}


def _plan(con, coll, field, desc=True, strict=False):
    g, k = fs_mirror._sort_sql(field)
    d = "DESC" if desc else "ASC"
    sql = ("SELECT id FROM docs WHERE coll=%s%s ORDER BY (%s) %s, (%s) %s, id ASC LIMIT 10"
           % (fs_mirror._lit(coll), (" AND (%s) != 0" % g) if strict else "", g, d, k, d))
    return " | ".join(tuple(r)[3] for r in con.execute("EXPLAIN QUERY PLAN " + sql))


def test_fresh_store_gets_the_indexes_and_the_check_is_idempotent(store):
    want = {fs_mirror._hot_index(c, f)[0] for c, f in fs_mirror.HOT_ORDER}
    assert want <= _indexes(store)
    for c, f in (("runs", "timestamp"), ("backtests", "createdAt"), ("paper_trades", "entryTime")):
        assert fs_mirror._hot_index(c, f)[0] in want
    assert fs_mirror.ensure_indexes(store) == ([], [])          # nothing left to build
    fs_mirror._MIGRATED.discard(os.environ["EDGELOG_FS_MIRROR_DB"])
    fs_mirror.connect().close()                                  # a second migration: a no-op
    assert fs_mirror.LAST_MIGRATION["built"] == [] and fs_mirror.LAST_MIGRATION["errors"] == []


def test_the_hot_query_reads_the_index(store):
    _fill(store, "runs")
    _fill(store, "backtests")
    _fill(store, "paper_trades")
    for coll, f in (("runs", "timestamp"), ("backtests", "createdAt"), ("paper_trades", "entryTime"),
                    ("runs", "mixed")):
        name = fs_mirror._hot_index(coll, f)[0]
        for desc, strict in itertools.product((True, False), (True, False)):
            plan = _plan(store, coll, f, desc, strict)
            assert "USING INDEX %s" % name in plan or "USING COVERING INDEX %s" % name in plan, (coll, f, plan)
            assert "USE TEMP B-TREE FOR ORDER BY" not in plan, plan    # at most the id tie-break is sorted


def test_hot_orders_match_the_scan(store):
    _fill(store, "runs")
    calls = []
    real = fs_mirror._ls_sql
    fs_mirror._ls_sql = lambda *a, **k: calls.append(1) or real(*a, **k)
    try:
        for ob, desc, strict, lim, fl in itertools.product(TEST_ORDERS + ["timestamp"], (False, True), (False, True),
                                                           (0, 1, 7, 500), (None, ["name"], ["name", "nested.x", "missing"])):
            new = fs_mirror.ls(store, "runs", order_by=ob, desc=desc, limit=lim, fields=fl, strict=strict)
            old = _old(store, "runs", order_by=ob, desc=desc, limit=lim, fields=fl, strict=strict)
            assert json.dumps(new) == json.dumps(old), (ob, desc, strict, lim, fl)
    finally:
        fs_mirror._ls_sql = real
    assert calls


def test_without_the_index_the_rows_are_the_same(store):
    _fill(store, "runs")
    kw = dict(order_by="timestamp", desc=True, limit=9, fields=["name", "timestamp"], strict=True)
    with_ix = fs_mirror.ls(store, "runs", **kw)
    store.execute("DROP INDEX %s" % fs_mirror._hot_index("runs", "timestamp")[0])
    assert fs_mirror.ls(store, "runs", **kw) == with_ix == _old(store, "runs", **kw)


def test_map_or_list_order_values_still_go_to_the_scan(store):
    with store:
        fs_mirror._upsert(store, "runs/a", {"mixed": {"k": 2}})
        fs_mirror._upsert(store, "runs/b", {"mixed": [1, 2]})
        fs_mirror._upsert(store, "runs/c", {"mixed": "x"})
    assert fs_mirror._ls_sql(store, "runs", "mixed", False, 2, None, False) is None
    assert fs_mirror.ls(store, "runs", order_by="mixed", limit=2) == _old(store, "runs", order_by="mixed", limit=2)


def test_writes_the_index_has_to_read_still_land(store):
    odd = [float("nan"), float("inf"), float("-inf"), None, {"__fs__": "ts", "v": "2026-01-01"}, [1, {"a": None}],
           "it's", 10 ** 30, {"__fs__": "bytes", "v": "AA=="}]
    with store:
        for i, v in enumerate(odd):
            fs_mirror._upsert(store, "runs/w%d" % i, {"timestamp": v, "x": float("nan")})
            fs_mirror._upsert(store, "backtests/w%d" % i, {"createdAt": v})
            fs_mirror._upsert(store, "paper_trades/w%d" % i, {"entryTime": v})
    assert store.execute("SELECT COUNT(*) FROM docs WHERE coll IN ('runs','backtests','paper_trades')").fetchone()[0] \
        == 3 * len(odd)
    for coll, f in (("runs", "timestamp"), ("backtests", "createdAt"), ("paper_trades", "entryTime")):
        for lim in (1, 4, 50):
            assert json.dumps(fs_mirror.ls(store, coll, order_by=f, desc=True, limit=lim)) == \
                json.dumps(_old(store, coll, order_by=f, desc=True, limit=lim))


@pytest.fixture
def server(store):
    srv = S.make_server(0)                          # never 8791
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def test_http_answers_are_byte_identical(store, server):
    _fill(store, "runs")
    _fill(store, "backtests")
    for coll, q, kw in [
            ("runs", "order_by=timestamp&desc=1&limit=10&nest=1&fields=name,nested.x,timestamp",
             dict(order_by="timestamp", desc=True, limit=10, fields=["name", "nested.x", "timestamp"])),
            ("runs", "fs=1&order_by=timestamp&desc=1&limit=3", dict(order_by="timestamp", desc=True, limit=3, strict=True)),
            ("backtests", "fs=1&order_by=createdAt&desc=1&limit=12",
             dict(order_by="createdAt", desc=True, limit=12, strict=True))]:
        with urllib.request.urlopen("http://127.0.0.1:%d/v1/coll/%s?%s" % (server, coll, q), timeout=30) as r:
            body = r.read()
        old = _old(store, coll, **kw)
        if "nest=1" in q:
            out = []
            for i, d in old:
                n = {}
                for k, v in d.items():
                    if v is not None:
                        fs_mirror._set_path(n, k, v)
                out.append((i, n))
            old = out
        assert body == S._json({"docs": [{"id": i, "data": d} for i, d in old]}).encode("utf-8"), q


def test_standalone_migration_logs_what_it_built(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "m2.db"))
    lines = []
    S.migrate(lines.append)
    assert lines and "store indexes" in lines[0] and "FAILED" not in lines[0]
    lines.clear()
    S.migrate(lines.append)                          # already checked in this process
    assert lines and "FAILED" not in lines[0]
