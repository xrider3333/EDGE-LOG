"""tools/fs_mirror.py push(): one package Firestore refuses must never hold up the others (12-30). Stand-in database only."""
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fs_mirror as M  # noqa: E402
import fs_mirror_server as S  # noqa: E402


class InvalidArgument(Exception):
    pass


class Unavailable(Exception):
    pass


class Ref:
    def __init__(self, path):
        self.path = path

    def collection(self, n):
        return Ref(self.path + "/" + n)

    document = collection


class Batch:
    def __init__(self, db):
        self.db, self.ops = db, []

    def set(self, ref, data, merge=False):
        if data.get("unreadable"):
            raise ValueError("client cannot take this")
        self.ops.append((ref.path.split("/", 2)[2], data, merge))

    def commit(self):
        db = self.db
        db.tries.append(len(self.ops))
        if db.down:
            raise Unavailable("no network")
        if sum(d.get("w", 1) for _p, d, _m in self.ops) > db.limit or any(p in db.bad for p, _d, _m in self.ops):
            raise InvalidArgument("400 Transaction too big. Decrease transaction size.")
        db.packages.append([p for p, _d, _m in self.ops])
        for p, d, merge in self.ops:
            db.docs[p] = M.deep_merge(db.docs.get(p, {}), d) if merge else d


class Fake:
    def __init__(self, limit=10 ** 9, bad=()):
        self.limit, self.bad, self.down = limit, set(bad), False
        self.docs, self.tries, self.packages = {}, [], []

    def collection(self, n):
        return Ref(n)

    def batch(self):
        return Batch(self)


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "m.db"))
    monkeypatch.setattr(M, "_usage", lambda: None)
    monkeypatch.setattr(M, "_REFUSED", {})
    monkeypatch.setattr(M, "_PAUSE", {"until": 0.0})
    c = M.connect()
    yield c
    c.close()


def put(con, n, **kw):
    for i in range(n):
        M.put(con, "runs/%d" % i, dict({"v": i}, **kw), "T", merge=False)


def waiting(con):
    return [p[0] for p in M.pending(con)]


def quiet(*a):
    pass


def test_a_package_is_cut_by_size_and_by_count(con):
    put(con, 30, text="x" * 100000)
    db = Fake()
    assert M.push(con, db, log=quiet) == 30 and waiting(con) == []
    assert max(map(len, db.packages)) <= 15 and len(db.packages) >= 2
    assert [p for k in db.packages for p in k] == ["runs/%d" % i for i in range(30)]        # order kept


def test_many_fields_count_more_than_their_bytes(con):
    put(con, 6, f={str(i): 1 for i in range(8000)})
    db = Fake()
    assert M.push(con, db, log=quiet) == 6 and len(db.packages) >= 3


def test_small_docs_still_go_in_one_package(con):
    put(con, 300)
    db = Fake()
    assert M.push(con, db, log=quiet) == 300 and db.tries == [300]


def test_a_package_that_is_refused_is_halved_until_it_goes_through(con):
    put(con, 40)
    db = Fake(limit=7)
    assert M.push(con, db, log=quiet) == 40 and waiting(con) == []
    assert max(map(len, db.packages)) <= 7 and [p for k in db.packages for p in k] == ["runs/%d" % i for i in range(40)]


def test_one_bad_doc_is_named_kept_and_does_not_stop_the_others(con):
    put(con, 20)
    db, said = Fake(bad=["runs/3"]), []
    assert M.push(con, db, log=said.append) == 19
    assert waiting(con) == ["runs/3"] and "runs/3" not in db.docs
    assert len([x for x in said if "REFUSED runs/3" in x]) == 1
    assert con.execute("SELECT dirty FROM docs WHERE path='runs/3'").fetchone()[0] == 1


def test_a_refused_doc_rests_then_comes_again_and_a_change_wakes_it_at_once(con, monkeypatch):
    put(con, 4)
    db, said = Fake(bad=["runs/3"]), []
    M.push(con, db, log=said.append)
    n = len(db.tries)
    assert M.push(con, db, log=said.append) == 0 and len(db.tries) == n                     # resting: nothing is sent
    M.put(con, "runs/9", {"v": 9}, "T")
    assert M.push(con, db, log=quiet) == 1 and waiting(con) == ["runs/3"]                   # the others go on
    M.put(con, "runs/3", {"v": "small"}, "T")
    db.bad.clear()
    assert M.push(con, db, log=quiet) == 1 and db.docs["runs/3"] == {"v": "small"} and M._REFUSED == {}
    db.bad.add("runs/0")
    M.put(con, "runs/0", {"v": 1}, "T")
    M.push(con, db, log=quiet)
    db.bad.clear()
    now = time.time()
    monkeypatch.setattr(M.time, "time", lambda: now + M.REFUSED_REST + 1)
    assert M.push(con, db, log=quiet) == 1 and waiting(con) == []


def test_a_doc_the_client_cannot_take_is_skipped_too(con):
    put(con, 5)
    M.put(con, "runs/2", {"unreadable": 1}, "T", merge=False)
    db = Fake()
    assert M.push(con, db, log=quiet) == 4 and waiting(con) == ["runs/2"]


def test_no_network_is_not_a_refusal(con):
    put(con, 8)
    db = Fake()
    db.down = True
    with pytest.raises(Unavailable):
        M.push(con, db, log=quiet)
    assert db.tries == [8] and len(waiting(con)) == 8 and M._REFUSED == {}


def test_two_writes_to_one_doc_keep_their_order(con):
    M.put(con, "runs/1", {"a": 1, "b": 1}, "T", merge=False)
    put(con, 1)
    M.put(con, "runs/1", {"b": 2}, "T")
    db = Fake(limit=1)
    assert M.push(con, db, log=quiet) == 2 and db.docs["runs/1"] == {"a": 1, "b": 2}


def test_the_write_caps_stay(con, monkeypatch):
    put(con, 20)
    db = Fake()
    assert M.push(con, db, max_writes=5, log=quiet) == 5 and len(waiting(con)) == 15
    monkeypatch.setattr(M, "_room", lambda kind: 10)
    db = Fake(limit=1)                                    # every halving is counted: it stops inside the day's room
    M.push(con, db, log=quiet)
    assert sum(db.tries) <= 10


def test_late_is_said_once_and_its_end_once(con):
    said, now = [], time.time()
    put(con, 2)
    assert S._late_note(con, False, said.append) is False and said == [] and S.whoami(con)["late_n"] == 0
    con.execute("UPDATE outbox SET ts=?", (now - 1200,))
    con.commit()
    S._WHO.clear()
    late = S._late_note(con, False, said.append)
    assert late is True and "LATE: 2 doc(s)" in said[0] and "20 min" in said[0] and S.whoami(con)["late_min"] == 20 and S.whoami(con)["late_n"] == 2
    assert S._late_note(con, True, said.append) is True and len(said) == 1
    M.push(con, Fake(), log=quiet)
    S._WHO.clear()
    assert S._late_note(con, True, said.append) is False and len(said) == 2 and S.whoami(con)["late_min"] == 0


def test_the_publisher_says_late_even_when_the_send_fails(con):
    said, stop = [], S.threading.Event()
    put(con, 1)
    con.execute("UPDATE outbox SET ts=ts-2000")
    con.commit()
    db = Fake()
    db.down = True

    def log(m):
        said.append(m)
        if "LATE" in m:
            stop.set()
    t = S.threading.Thread(target=S.publish_loop, args=(db,), kwargs={"stop": stop, "every": 0.01, "log": log}, daemon=True)
    t.start()
    t.join(20)
    assert not t.is_alive() and any("LATE: 1 doc(s)" in m for m in said)


def test_a_refused_doc_does_not_hide_the_next_stop(con):
    said, db = [], Fake(bad=["runs/0"])
    put(con, 1)
    M.push(con, db, log=quiet)
    con.execute("UPDATE outbox SET ts=ts-90000")
    con.commit()
    assert S._late_note(con, False, said.append) is False and said == []                    # it has its REFUSED line
    put(con, 3)
    con.execute("UPDATE outbox SET ts=ts-2000 WHERE path<>'runs/0'")
    con.commit()
    assert S._late_note(con, False, said.append) is True and "LATE: 2 doc(s)" in said[0]


def test_a_refused_doc_that_keeps_changing_costs_one_write_a_pass(con):
    put(con, 60)
    db = Fake(bad=["runs/3"])
    M.push(con, db, log=quiet)
    for turn in range(3):
        put(con, 60)
        del db.tries[:]
        assert M.push(con, db, log=quiet) == 59 and db.tries == [59, 1]


def test_a_malformed_stored_value_is_skipped_too(con):
    put(con, 6)
    M.put(con, "runs/2", {"when": {"__fs__": "ts"}}, "T", merge=False)
    M.put(con, "runs/4", {"at": {"__fs__": "geo", "v": [1]}}, "T", merge=False)
    db = Fake()
    assert M.push(con, db, log=quiet) == 4 and waiting(con) == ["runs/2", "runs/4"]


def test_when_everything_is_refused_it_stops_says_so_and_pauses(con, monkeypatch):
    put(con, 200)
    db = Fake(limit=0)
    with pytest.raises(InvalidArgument):
        M.push(con, db, log=quiet)
    assert len([n for n in db.tries if n == 1]) == M.REFUSED_STOP and len(waiting(con)) == 200
    n, now = len(db.tries), time.time()
    db.limit = 10 ** 9
    assert M.push(con, db, log=quiet) == 0 and len(db.tries) == n                           # paused: costs nothing
    monkeypatch.setattr(M.time, "time", lambda: now + M.REFUSED_REST + 5)
    assert M.push(con, db, log=quiet) == 200 and waiting(con) == []                         # and it comes back by itself


def test_a_change_made_while_a_package_is_sent_goes_with_the_next_one(con):
    M.put(con, "runs/1", {"v": 1}, "T", merge=False)
    db = Fake()
    real = Batch.commit

    def commit(self):
        real(self)
        if len(db.packages) == 1:
            M.put(con, "runs/1", {"v": 2}, "T")
    Batch.commit = commit
    try:
        M.push(con, db, log=quiet)
        assert db.docs["runs/1"] == {"v": 1} and waiting(con) == ["runs/1"]
        M.push(con, db, log=quiet)
    finally:
        Batch.commit = real
    assert db.docs["runs/1"] == {"v": 2} and waiting(con) == []
