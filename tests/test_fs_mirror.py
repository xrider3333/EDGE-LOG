"""tools/fs_mirror.py + tools/fs_mirror_mcp.py against an in-memory fake Firestore (no network)."""
import datetime
import io
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fs_mirror  # noqa: E402
import fs_mirror_mcp  # noqa: E402


class Snap:
    def __init__(self, id_, data):
        self.id, self._d, self.update_time = id_, data, None

    def to_dict(self):
        return dict(self._d)


class Ref:
    def __init__(self, store, path, flt=None):
        self.store, self.path, self.flt = store, path, flt

    def collection(self, n):
        return Ref(self.store, self.path + "/" + n)

    def document(self, n):
        return Ref(self.store, self.path + "/" + n)

    def where(self, f, op, val):
        assert op == ">"
        return Ref(self.store, self.path, (f, val))

    def stream(self):
        self.store.reads.append(self.path)
        for p, d in sorted(self.store.docs.items()):
            if p.rsplit("/", 1)[0] == self.path and (not self.flt or d.get(self.flt[0], 0) > self.flt[1]):
                yield Snap(p.rsplit("/", 1)[1], d)


class Batch:
    def __init__(self, store):
        self.store, self.ops = store, []

    def set(self, ref, data, merge=False):
        self.ops.append((ref.path, data, merge))

    def commit(self):
        for p, d, merge in self.ops:
            self.store.docs[p] = fs_mirror.deep_merge(self.store.docs.get(p, {}), d) if merge else d
            self.store.writes.append(p)


class Fake:
    def __init__(self):
        self.docs, self.reads, self.writes = {}, [], []

    def collection(self, n):
        return Ref(self, n)

    def batch(self):
        return Batch(self)

    def seed(self, path, data):
        self.docs["users/%s/%s" % (fs_mirror.UID, path)] = data

    def at(self, path):
        return self.docs.get("users/%s/%s" % (fs_mirror.UID, path))


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "m.db"))
    monkeypatch.setattr(fs_mirror, "_usage", lambda: None)
    db = Fake()
    db.seed("runs/1", {"name": "NOISE one", "famKey": "NOISE", "timestamp": 10, "s": {"pf": 1.5}})
    db.seed("runs/2", {"name": "ORB two", "famKey": "ORB", "timestamp": 20,
                       "at": datetime.datetime(2026, 11, 1, tzinfo=datetime.timezone.utc)})
    db.seed("meta/watch", {"runs": [1], "v": 1})
    con = fs_mirror.connect()
    yield con, db
    con.close()


def quiet(*a):
    pass


def test_pull_then_reads_are_local(env):
    con, db = env
    res = fs_mirror.pull(con, db, ["runs", "meta"], log=quiet)
    assert res["runs"]["n"] == 2 and res["meta"]["n"] == 1
    n = len(db.reads)
    assert fs_mirror.get(con, "runs/1")["s"]["pf"] == 1.5
    assert fs_mirror.get(con, "users/%s/runs/2" % fs_mirror.UID)["at"]["__fs__"] == "ts"
    assert [i for i, _ in fs_mirror.ls(con, "runs", [("famKey", "==", "ORB")])] == ["2"]
    assert [i for i, _ in fs_mirror.ls(con, "runs", order_by="timestamp", desc=True)] == ["2", "1"]
    assert fs_mirror.ls(con, "runs", fields=["s.pf"], limit=1) == [("1", {"s.pf": 1.5})]
    assert len(db.reads) == n


def test_incremental_pull_and_upstream_delete(env):
    con, db = env
    fs_mirror.pull(con, db, ["runs", "meta"], log=quiet)
    db.seed("runs/3", {"name": "new", "timestamp": 30})
    del db.docs["users/%s/meta/watch" % fs_mirror.UID]
    res = fs_mirror.pull(con, db, ["runs", "meta"], log=quiet)
    assert res["runs"] == {"n": 1, "mode": "new", "note": ""}
    assert fs_mirror.get(con, "runs/3")["name"] == "new"
    assert fs_mirror.get(con, "meta/watch") is None
    assert fs_mirror.pull(con, db, ["runs"], full=True, log=quiet)["runs"]["n"] == 3


def test_put_coalesces_into_one_write_and_survives_pull(env):
    con, db = env
    fs_mirror.pull(con, db, ["meta"], log=quiet)
    fs_mirror.put(con, "meta/watch", {"v": 2, "m": {"a": 1}}, "NOISE")
    fs_mirror.put(con, "meta/watch", {"m": {"b": 2}}, "ORB")
    assert fs_mirror.get(con, "meta/watch") == {"runs": [1], "v": 2, "m": {"a": 1, "b": 2}}
    assert db.at("meta/watch") == {"runs": [1], "v": 1}            # nothing sent yet
    fs_mirror.pull(con, db, ["meta"], log=quiet)                   # must not undo the local change
    assert fs_mirror.get(con, "meta/watch")["v"] == 2
    assert fs_mirror.push(con, db, dry=True, log=quiet) == 0 and not db.writes
    assert fs_mirror.push(con, db, log=quiet) == 1 and len(db.writes) == 1
    assert db.at("meta/watch") == {"runs": [1], "v": 2, "m": {"a": 1, "b": 2}}
    assert fs_mirror.pending(con) == [] and fs_mirror.push(con, db, log=quiet) == 0


def test_replace_and_timestamp_round_trip(env):
    con, db = env
    t = datetime.datetime(2026, 11, 29, 12, 0, tzinfo=datetime.timezone.utc)
    fs_mirror.put(con, "meta/new_doc", {"when": t}, "X", merge=False)
    fs_mirror.push(con, db, log=quiet)
    assert db.at("meta/new_doc") == {"when": t}


@pytest.mark.parametrize("path", ["backtests/j1", "commands/c", "control/quiet", "paper_trades/t",
                                  "meta/qqq_exec", "meta/books_toggle", "meta/run_counter",
                                  "meta/book_asif_req", "meta/trades_index_3"])
def test_live_paths_refused(env, path):
    con, _ = env
    with pytest.raises(fs_mirror.MirrorError):
        fs_mirror.put(con, path, {"a": 1}, "X")


@pytest.mark.parametrize("path", ["runs", "", "runs/../x", "a//b", "__x__/y"])
def test_bad_doc_paths(path):
    with pytest.raises(fs_mirror.MirrorError):
        fs_mirror.doc_path(path)


def test_read_cap_marks_partial(env):
    con, db = env
    res = fs_mirror.pull(con, db, ["runs"], max_reads=1, log=quiet)
    assert res["runs"]["n"] == 1 and "PARTIAL" in res["runs"]["note"]
    assert con.execute("SELECT COUNT(*) FROM pulls").fetchone()[0] == 0


def _call(lines):
    out = io.BytesIO()
    fs_mirror_mcp.serve(io.BytesIO(("\n".join(json.dumps(x) for x in lines) + "\n").encode()), out)
    return [json.loads(x) for x in out.getvalue().decode().splitlines() if x.strip()]


def test_mcp_wire(env, monkeypatch):
    con, db = env
    fs_mirror.pull(con, db, ["runs", "meta"], log=quiet)
    monkeypatch.setattr(fs_mirror, "firestore_client", lambda: db)

    def tc(i, name, args):
        return {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}
    msgs = _call([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        tc(3, "data_get", {"path": "runs/1", "fields": ["name", "s.pf"]}),
        tc(4, "data_list", {"collection": "runs", "where": [["famKey", "==", "ORB"]], "fields": ["name"]}),
        tc(5, "data_put", {"path": "backtests/x", "data": {"a": 1}, "from": "T"}),
        tc(6, "data_put", {"path": "meta/watch", "data": {"v": 9}, "from": "T"}),
    ])
    by = {m["id"]: m for m in msgs if "id" in m}
    assert {t["name"] for t in by[2]["result"]["tools"]} == set(fs_mirror_mcp.HANDLERS)
    assert json.loads(by[3]["result"]["content"][0]["text"]) == {"name": "NOISE one", "s.pf": 1.5}
    assert by[4]["result"]["content"][0]["text"].startswith("2 ")
    assert by[5]["result"]["isError"] and "REFUSED" in by[5]["result"]["content"][0]["text"]
    assert not by[6]["result"]["isError"] and db.at("meta/watch")["v"] == 1
    msgs = _call([tc(7, "data_sync", {"push": True}), tc(8, "data_status", {})])
    by = {m["id"]: m for m in msgs if "id" in m}
    assert "1 doc(s) written" in by[7]["result"]["content"][0]["text"] and db.at("meta/watch")["v"] == 9
    assert "outbox: 0" in by[8]["result"]["content"][0]["text"]


def test_reader_and_write_through(env, monkeypatch):
    con, db = env
    assert fs_mirror.reader("board", log=quiet) is None            # tests default: mirror off
    monkeypatch.setenv("EDGELOG_FS_MIRROR", "1")
    assert fs_mirror.reader("runs", log=quiet) is None             # never pulled -> read Firestore
    fs_mirror.pull(con, db, ["runs", "meta"], log=quiet)
    n = len(db.reads)
    m = fs_mirror.reader("runs", log=quiet)
    user = m.collection("users").document(fs_mirror.UID)
    assert user.collection("runs").document("1").get().to_dict()["name"] == "NOISE one"
    assert not user.collection("runs").document("99").get().exists
    assert sorted(s.id for s in user.collection("runs").stream()) == ["1", "2"]
    assert isinstance(user.collection("runs").document("2").get().to_dict()["at"], datetime.datetime)
    assert not hasattr(user.collection("runs").document("1"), "set")
    assert fs_mirror.record("users/%s/meta/watch" % fs_mirror.UID, {"v": 7})
    assert m.collection("users").document(fs_mirror.UID).collection("meta").document("watch").get().to_dict() == {"v": 7}
    assert fs_mirror.pending(con) == [] and len(db.reads) == n
    assert fs_mirror.reader("runs", max_age_h=0, log=quiet) is None


def test_backup_verify_and_change_feed(env, tmp_path):
    con, db = env
    fs_mirror.pull(con, db, ["runs", "meta"], log=quiet)
    assert fs_mirror.last_backup_age_h() is None
    out = fs_mirror.backup(con, log=quiet)
    assert os.path.getsize(out) > 0 and fs_mirror.last_backup_age_h() < 1
    import sqlite3
    c2 = sqlite3.connect(out)
    assert c2.execute("SELECT COUNT(*) FROM docs").fetchone()[0] == 3
    c2.close()
    for d in ("20200101", "20200102", "20200103", "20200104"):       # only the newest 3 are kept
        open(os.path.join(os.path.dirname(out), "mirror_%s.db" % d), "w").close()
    fs_mirror.backup(con, keep=3, log=quiet)
    assert len(os.listdir(os.path.dirname(out))) == 3
    assert "backup:" in fs_mirror.status(con)
    seq, rows = fs_mirror.changes_since(con, 0, 10)
    assert seq >= len(rows) > 0
    assert "no usage tally" in fs_mirror.usage("1999-01-01") or "1999-01-01" in fs_mirror.usage("1999-01-01")


def test_drive_copy_and_adopt(env, tmp_path, monkeypatch):
    con, db = env
    fs_mirror.pull(con, db, ["runs"], log=quiet)
    drive = tmp_path / "drive"
    drive.mkdir()
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DRIVE", str(drive))
    dst = fs_mirror.export_drive(fs_mirror.backup(con, log=quiet), log=quiet)
    assert os.path.getsize(dst) > 0 and not os.path.exists(dst + ".part")
    assert fs_mirror.adopt(log=quiet) is False                    # local is as new as the copy
    other = tmp_path / "other" / "m.db"                           # the other PC: no store yet
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(other))
    assert fs_mirror.adopt(log=quiet) is True
    c2 = fs_mirror.connect()
    assert fs_mirror.get(c2, "runs/1")["name"] == "NOISE one"
    c2.close()
    assert fs_mirror.adopt(log=quiet) is False                    # same content: nothing to take
    (tmp_path / "other" / "config.json").write_text('{"publish": true}')
    with pytest.raises(fs_mirror.MirrorError):                     # the master never adopts
        fs_mirror.adopt(log=quiet)


def test_mcp_reads_say_how_old_the_data_is(env):
    con, _db = env
    now = time.time()
    iso = lambda ago: datetime.datetime.fromtimestamp(now - ago, datetime.timezone.utc).isoformat()   # noqa: E731
    day = 86400

    def doc(i, pulled, stamp):
        con.execute("INSERT INTO docs(path,coll,id,data,update_time,pulled_at) VALUES(?,?,?,?,?,?)",
                    ("board/" + i, "board", i, '{"v": 1}', stamp, pulled))
    with con:
        con.execute("INSERT INTO pulls(coll,at,n,mode) VALUES('board',?,5,'full')", (now - 3600,))
        doc("a_pulled", now - 3600, iso(10 * day + 60))       # re-pulled an hour ago, changed 10 days ago
        doc("b_local", now - 120, iso(20 * day + 60))         # written here since, Firestore stamp left behind
        doc("c_nostamp", now - 2 * 3600 - 60, None)
        doc("d_unknown", None, None)
        doc("e_put", now - 3600, iso(9 * day))
    fs_mirror.put(con, "board/e_put", {"v": 2}, "T")          # data_put moves neither stored time

    def call(name, args):
        return _call([{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": name, "arguments": args}}])[0]["result"]["content"]
    got = call("data_list", {"collection": "board", "fields": ["v"]})
    assert got[0]["text"].splitlines()[0] == 'a_pulled {"v": 1}'           # rows as before
    ages = dict(ln.split(" ", 1) for ln in got[1]["text"].splitlines())
    assert ages["a_pulled"].endswith("MST, 10 days ago")
    assert "MST, 2 minutes ago (saved on this PC; Firestore's own stamp: updated" in ages["b_local"]
    assert "20 days ago)" in ages["b_local"]
    assert ages["c_nostamp"].endswith("MST, 2 hours ago")
    assert ages["d_unknown"] == "age unknown"
    assert "just now" in ages["e_put"]
    one = call("data_get", {"path": "board/a_pulled"})
    assert json.loads(one[0]["text"]) == {"v": 1} and one[1]["text"] == ages["a_pulled"]
