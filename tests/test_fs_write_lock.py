"""Board 417: nobody holds the store's write lock for long, and a waiting write names the holder."""
import os
import sqlite3
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fs_mirror as M  # noqa: E402
import fs_mirror_server as S  # noqa: E402


@pytest.fixture
def store(tmp_path, monkeypatch):
    p = str(tmp_path / "mirror.db")
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", p)
    con = M.connect()
    yield con, tmp_path
    con.close()


def log_text(d):
    p = d / "lock_waits.log"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def test_a_write_held_too_long_is_undone_and_the_next_one_gets_in(store, monkeypatch):
    con, d = store
    monkeypatch.setattr(M, "HOLD_NOTE", 0.3)
    monkeypatch.setattr(M, "HOLD_LIMIT", 1.5)
    monkeypatch.setattr(M, "WAIT_NOTE", 1.0)
    M.begin(con)
    M._upsert(con, "meta/half", {"a": 1})
    got = []

    def other():
        c = M.connect()
        t0 = time.time()
        M.put(c, "meta/other", {"b": 1}, "T")
        got.append(time.time() - t0)
        c.close()
    t = threading.Thread(target=other)
    t.start()
    t.join(15)
    assert got and got[0] < 8
    with pytest.raises(M.WriteLockLost):
        con.execute("INSERT INTO live(coll, at) VALUES('x', 1)")
    with pytest.raises(M.WriteLockLost):
        con.commit()
    assert M.get(con, "meta/half") is None and M.get(con, "meta/other") == {"b": 1}
    M.put(con, "meta/again", {"c": 1}, "T")                  # the connection is good again
    txt = log_text(d)
    assert "TAKEN BACK" in txt and "waits over" in txt and "test_fs_write_lock.py" in txt and "got the lock" in txt


def test_with_block_cannot_end_quietly_after_its_write_was_undone(store, monkeypatch):
    con, _d = store
    monkeypatch.setattr(M, "HOLD_LIMIT", 0.6)
    with pytest.raises(M.WriteLockLost):
        with con:
            M.begin(con)
            M._upsert(con, "meta/half", {"a": 1})
            time.sleep(2.5)
    assert M.get(con, "meta/half") is None


def test_many_short_writes_are_never_taken_back(store, monkeypatch):
    con, d = store
    monkeypatch.setattr(M, "HOLD_NOTE", 0.5)
    monkeypatch.setattr(M, "HOLD_LIMIT", 1.0)
    end, n = time.time() + 3, 0
    while time.time() < end:
        with con:
            M.begin(con)
            M._upsert(con, "meta/x", {"n": n})
            n += 1
    assert M.get(con, "meta/x") == {"n": n - 1} and "TAKEN" not in log_text(d)


def test_an_unknown_holder_is_said_to_be_unknown(store, monkeypatch):
    con, d = store
    monkeypatch.setattr(M, "WAIT_NOTE", 0.5)
    raw = sqlite3.connect(str(d / "mirror.db"), isolation_level=None, check_same_thread=False)
    raw.execute("BEGIN IMMEDIATE")
    t = threading.Timer(1.5, lambda: raw.execute("ROLLBACK"))
    t.start()
    M.put(con, "meta/x", {"a": 1}, "T")
    t.join()
    raw.close()
    assert "did not open the store through" in log_text(d)


def test_first_job_snapshot_finds_the_old_live_jobs_without_the_lock(store, monkeypatch):
    con, d = store
    with con:
        M._upsert(con, "backtests/a", {"status": "running", "v": 1})
        M._upsert(con, "backtests/b", {"status": "done"})
        M._upsert(con, "backtests/c", {"status": "queued", "v": float("nan")})     # not readable as strict JSON
        M._upsert(con, "backtests/d", {"status": "done", "v": float("nan"), "old": "queued"})
        M._upsert(con, "backtests/e", {"status": "paused"})
    assert sorted(S._live_status(con, "backtests")) == ["a", "c", "e"]
    real, inside = S._live_status, []
    monkeypatch.setattr(S, "_live_status", lambda c, k: inside.append(c.in_transaction) or real(c, k))
    asked = []

    def fetch(did):
        asked.append(did)
        return None if did == "c" else {"status": "done", "id": did}
    S.apply_live(con, "backtests", "status", ["e"], [("ADDED", "e", {"status": "running"}, None)], True, fetch=fetch)
    assert sorted(asked) == ["a", "c"] and inside == [False]
    assert M.get(con, "backtests/a")["status"] == "done" and M.get(con, "backtests/c") is None
    assert M.get(con, "backtests/e")["status"] == "running"


def test_a_big_snapshot_lets_others_write_in_between(store, monkeypatch):
    con, _d = store
    monkeypatch.setattr(S, "APPLY_BATCH", 5)
    M.put(con, "board/r3", {"mine": 1}, "T")                  # waits for its push: must survive
    starts, real = [], M.begin
    monkeypatch.setattr(M, "begin", lambda c: starts.append(1) or real(c))
    chg = [("ADDED", "r%d" % i, {"n": i}, None) for i in range(23)]
    S.apply_live(con, "board", "full", ["r%d" % i for i in range(23)], chg, True)
    assert len(starts) >= 6 and M.get(con, "board/r3") == {"mine": 1} and M.get(con, "board/r22") == {"n": 22}


@pytest.fixture
def late(store, monkeypatch):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from api import fs_local as L
    monkeypatch.setattr(L, "RETRY_EVERY", 0.3)
    monkeypatch.setattr(L, "_state", dict(L._state, cfg={"write_through": True}))
    monkeypatch.setattr(L, "_LATE", {"ops": [], "thread": None})
    monkeypatch.setattr(L, "_con", M.connect)
    return L


def _busy_first(monkeypatch, times):
    real, left = M.record_many, [times]

    def rec(con, ops):
        if left[0]:
            left[0] -= 1
            raise sqlite3.OperationalError("database is locked")
        return real(con, ops)
    monkeypatch.setattr(M, "record_many", rec)


def _until(f, sec=15):
    end = time.time() + sec
    while time.time() < end and not f():
        time.sleep(0.05)
    return f()


def test_a_write_the_store_refused_is_tried_again_in_order_and_logged(store, late, monkeypatch):
    con, d = store
    _busy_first(monkeypatch, 3)
    late._after_commit([("meta/a", "set", {"v": 1}, None), ("meta/b", "set", {"v": 1}, None)])
    late._after_commit([("meta/a", "merge", {"w": 2}, None)])            # queues behind the first
    assert _until(lambda: not late._LATE["ops"])
    assert M.get(con, "meta/a") == {"v": 1, "w": 2} and M.get(con, "meta/b") == {"v": 1}
    txt = log_text(d)
    assert "not stored yet, tried again: meta/a, meta/b" in txt and "stored now: meta/a" in txt


def test_a_late_write_never_covers_a_newer_one(store, late, monkeypatch):
    con, d = store
    _busy_first(monkeypatch, 1)
    monkeypatch.setattr(late, "RETRY_EVERY", 1.0)
    late._after_commit([("meta/a", "set", {"v": "old"}, None)])
    time.sleep(0.1)
    with con:
        M.begin(con)
        M._upsert(con, "meta/a", {"v": "new"})
    assert _until(lambda: not late._LATE["ops"])
    assert M.get(con, "meta/a") == {"v": "new"} and "newer write is there: meta/a" in log_text(d)


def test_record_says_so_when_a_write_did_not_get_in(store, monkeypatch):
    con, d = store
    monkeypatch.setattr(M, "enabled", lambda: True)
    real, n = M.begin, []

    def begin(c):
        n.append(1)
        if len(n) != 2:
            raise sqlite3.OperationalError("database is locked")
        return real(c)
    monkeypatch.setattr(M, "begin", begin)
    assert M.record("meta/x", {"a": 1}) and M.get(con, "meta/x") == {"a": 1} and "NOT STORED" not in log_text(d)
    monkeypatch.setattr(M, "begin", lambda c: (_ for _ in ()).throw(sqlite3.OperationalError("database is locked")))
    assert M.record("meta/z", {"a": 1}) is False and "NOT STORED HERE (it is in Firestore): meta/z" in log_text(d)


def test_record_many_lets_others_write_in_between(store, monkeypatch):
    con, _d = store
    starts, real = [], M.begin
    monkeypatch.setattr(M, "begin", lambda c: starts.append(1) or real(c))
    assert M.record_many(con, [("board/r%d" % i, "set", {"n": i}) for i in range(100)]) == 100 and len(starts) >= 3     # more when the PC is busy: half a second also ends a batch


def test_a_hand_made_copy_does_not_pass_for_the_daily_backup(store):
    con, d = store
    b = d / "backups"
    b.mkdir()
    (b / "mirror_before_n24_1227.db").write_bytes(b"x")
    assert M.last_backup_age_h() is None
    for day in ("20200101", "20200102", "20200103"):
        (b / ("mirror_%s.db" % day)).write_bytes(b"x")
    M.backup(con, keep=3, log=lambda m: None)
    left = sorted(p.name for p in b.iterdir() if p.suffix == ".db")
    assert "mirror_20200101.db" not in left and len(left) == 4 and "mirror_before_n24_1227.db" in left


def test_the_box_day_charts_are_listened_to(monkeypatch):
    seen = {}

    class Q(object):
        def __init__(self, name):
            self.name = name

        def order_by(self, f, direction):
            seen[self.name] = [f, direction]
            return self

        def limit(self, n):
            seen[self.name].append(n)
            return self
    monkeypatch.setattr(M, "_ref", lambda db, c: Q(c))
    monkeypatch.setattr(M, "_where", lambda q, *a: q)
    monkeypatch.setattr(S.LiveFeed, "_attach", lambda self, c, q, mode: self.watches.update({c: mode}))
    f = S.LiveFeed(None, log=lambda m: None)
    f.start()
    assert f.watches["qqq_bars"] == "window" and seen["qqq_bars"] == ["date", "DESCENDING", 4]


def test_a_refused_snapshot_is_stored_from_memory_before_listening_again(store, monkeypatch):
    con, _d = store
    from types import SimpleNamespace as N
    cb = {}
    q = N(on_snapshot=lambda f: cb.setdefault("on", f))
    monkeypatch.setattr(S.time, "sleep", lambda s: None)
    real, left = S.apply_live, [2]

    def busy(*a, **k):
        if left[0]:
            left[0] -= 1
            raise M.WriteLockLost("held over 10 s")
        return real(*a, **k)
    monkeypatch.setattr(S, "apply_live", busy)
    monkeypatch.setattr(S, "LIVE", {})
    f = S.LiveFeed(None, log=lambda m: None)
    f._attach("meta", q, "full")
    doc = N(id="x", to_dict=lambda: {"a": 1}, update_time=None)
    ch = N(type=N(name="ADDED"), document=doc)
    cb["on"]([doc], [ch], None)
    assert M.get(con, "meta/x") == {"a": 1} and S.LIVE["meta"]["ok"] and not S.LIVE["meta"].get("redo")
    left[0] = 9
    cb["on"]([doc], [ch], None)
    assert S.LIVE["meta"]["redo"] and left[0] == 6
