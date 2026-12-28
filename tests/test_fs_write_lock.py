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
    assert len(starts) == 6 and M.get(con, "board/r3") == {"mine": 1} and M.get(con, "board/r22") == {"n": 22}
