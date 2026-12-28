"""tools/store_feed.py (Razer) + tools/store_copy.py + store_copy_mcp.py (other PC): small stores in
a temp folder, no Drive, no network."""
import json
import os
import shutil
import subprocess
import sys

import pytest

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)
import fs_mirror  # noqa: E402
import store_copy as C  # noqa: E402
import store_feed as F  # noqa: E402


@pytest.fixture
def rig(tmp_path, monkeypatch):
    home, drv = tmp_path / "razer", tmp_path / "drive"
    store = home / "fs_mirror" / "mirror.db"
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(store))
    monkeypatch.setenv("EDGELOG_STORE_FEED_DRIVE", str(drv))
    monkeypatch.setattr(F, "HOME", str(home))
    monkeypatch.setattr(F, "STORE", str(store))
    monkeypatch.setattr(F, "DRIVE", str(drv))
    monkeypatch.setattr(C, "COPY", str(tmp_path / "copy"))
    told = []
    monkeypatch.setattr(F, "tell_manager", told.append)
    con = fs_mirror.connect()
    with con:
        for i in range(8):
            fs_mirror._upsert(con, "runs/%d" % i, {"n": i, "t": "é" * i})
        fs_mirror._upsert(con, "runs/3/series/a", {"x": [1, 2]})
        fs_mirror._upsert(con, "meta/x", {"a": 1})
    box = home / "chat_inbox"
    box.mkdir()
    (box / "MANAGER.jsonl").write_text('{"id": 1, "at": "2026-12-28 10:00", "from": "A", "text": "hello", "status": "open"}\n', encoding="utf-8")
    drv.mkdir()
    b = fs_mirror.backup(con, log=lambda m: None)
    shutil.copyfile(b, drv / "mirror.db")
    yield {"con": con, "drv": drv, "st": {}, "told": told, "tmp": tmp_path, "t": [1.8e9]}
    con.close()


def feed(r, step=60):
    r["t"][0] += step
    return F.one_pass(r["st"], drive=str(r["drv"]), now=r["t"][0], log=lambda m: None)


def docs(con):
    return {a: b for a, b in con.execute("SELECT path,data FROM docs")}


def test_the_copy_follows_and_is_proved_equal(rig):
    con, mem = rig["con"], {"t0": 0}
    cp = C.open_rw()
    feed(rig)
    with con:
        fs_mirror._upsert(con, "runs/5", {"n": 55})
        fs_mirror._upsert(con, "board/new", {"t": "row"})
        con.execute("DELETE FROM docs WHERE path='runs/2'")
        fs_mirror._note(con, "runs/2", "delete")
    feed(rig)
    feed(rig)
    assert C.catch_up(cp, str(rig["drv"]), mem, log=lambda m: None) == 3
    assert docs(cp) == docs(con) and "runs/2" not in docs(cp)
    s = C.state(cp)
    assert s["bad"] == {} and set(s["proofs"]) == {"runs#1", "runs#2", "meta", "board", "backtests#1", "backtests#2"}
    assert C.catch_up(cp, str(rig["drv"]), mem) == 0            # nothing twice
    C.side_files(str(rig["drv"]), mem)
    assert "hello" in open(os.path.join(C.COPY, "home", "chat_inbox", "MANAGER.jsonl"), encoding="utf-8").read()
    txt = C.status_text(cp, now=rig["t"][0] + 5)
    assert "5 s behind" in txt and "6 of 6 parts equal" in txt
    cp.close()


def test_a_difference_is_reported_once_and_not_repaired(rig):
    con, mem = rig["con"], {"t0": 0}
    cp = C.open_rw()
    feed(rig)
    C.catch_up(cp, str(rig["drv"]), mem, log=lambda m: None)
    with con:                                                    # a write that skipped the change list
        con.execute("UPDATE docs SET data='{\"a\": 2}' WHERE path='meta/x'")
    feed(rig, 3700)
    C.catch_up(cp, str(rig["drv"]), mem, log=lambda m: None)
    assert set(C.state(cp)["bad"]) == {"meta"} and json.loads(docs(cp)["meta/x"]) == {"a": 1}
    C.report(cp, str(rig["drv"]), mem)
    feed(rig)
    feed(rig)
    assert len(rig["told"]) == 1 and "meta" in rig["told"][0]
    with con:                                                    # it goes away only when the Razer sends the doc
        fs_mirror._upsert(con, "meta/x", {"a": 3})
    feed(rig, 3700)
    C.catch_up(cp, str(rig["drv"]), mem, log=lambda m: None)
    assert C.state(cp)["bad"] == {}
    cp.close()


def test_a_missing_file_stops_the_copy_then_the_full_copy_is_taken(rig):
    con, mem = rig["con"], {"t0": 0}
    cp = C.open_rw()
    feed(rig)
    C.catch_up(cp, str(rig["drv"]), mem, log=lambda m: None)
    before = docs(cp)
    paths = []
    for i in (1, 2):
        with con:
            fs_mirror._upsert(con, "meta/x", {"a": 10 + i})
        paths.append(feed(rig))
    os.remove(paths[0])
    assert C.catch_up(cp, str(rig["drv"]), mem, log=lambda m: None) == 0 and docs(cp) == before
    shutil.copyfile(fs_mirror.backup(con, log=lambda m: None), rig["drv"] / "mirror.db")
    mem["gap"] -= C.GAP_WAIT + 1
    C.catch_up(cp, str(rig["drv"]), mem, log=lambda m: None)
    assert docs(cp) == docs(con)
    cp.close()


def test_a_file_that_could_not_be_written_is_sent_again(rig, monkeypatch):
    con = rig["con"]
    feed(rig)
    with con:
        fs_mirror._upsert(con, "meta/x", {"a": 7})
    seq = rig["st"]["seq"]
    real = os.replace
    monkeypatch.setattr(F.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("drive away")))
    with pytest.raises(OSError):
        feed(rig)
    assert rig["st"]["seq"] == seq
    monkeypatch.setattr(F.os, "replace", real)
    feed(rig)
    cp = C.open_rw()
    C.catch_up(cp, str(rig["drv"]), {"t0": 0}, log=lambda m: None)
    assert docs(cp) == docs(con)
    cp.close()


def ask(rig, which, *calls):
    env = dict(os.environ, EDGELOG_STORE_COPY_DIR=C.COPY)
    env.pop("EDGELOG_FS_MIRROR_DB", None)
    msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}]
    msgs += [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}}
             for i, (n, a) in enumerate(calls)]
    p = subprocess.run([sys.executable, os.path.join(TOOLS, "store_copy_mcp.py"), which], env=env, timeout=60,
                       input="\n".join(json.dumps(m) for m in msgs) + "\n", capture_output=True, text=True, encoding="utf-8")
    got = {r["id"]: r.get("result") for r in map(json.loads, p.stdout.splitlines()) if "id" in r}
    return [got[i + 1] for i in range(len(calls))]


def test_the_tools_read_the_copy_and_refuse_to_write(rig):
    cp = C.open_rw()
    feed(rig)
    C.catch_up(cp, str(rig["drv"]), {"t0": 0}, log=lambda m: None)
    C.side_files(str(rig["drv"]), {})
    before = docs(cp)
    r = ask(rig, "data", ("data_get", {"path": "runs/4"}), ("data_list", {"collection": "runs", "limit": 3, "fields": ["n"]}),
            ("data_status", {}), ("data_put", {"path": "meta/x", "data": {"a": 9}, "from": "T"}),
            ("data_sync", {"push": True}), ("data_changes", {"since": 0}))
    assert '"n": 4' in r[0]["content"][0]["text"] and not r[1].get("isError")
    assert "read only" in r[2]["content"][0]["text"]
    assert r[3]["isError"] and "REFUSED" in r[3]["content"][0]["text"] and r[4]["isError"]
    assert "runs/4" in r[5]["content"][0]["text"]
    e = ask(rig, "edgelog", ("inbox_read", {"lane": "MANAGER"}), ("inbox_post", {"to": "MANAGER", "text": "x"}))
    assert "hello" in e[0]["content"][0]["text"]
    assert e[1]["isError"] and "REFUSED" in e[1]["content"][0]["text"]
    assert docs(cp) == before
    cp.close()
