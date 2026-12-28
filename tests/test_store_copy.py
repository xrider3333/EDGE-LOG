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
    monkeypatch.setattr(F, "STATE_DIR", str(tmp_path / "state"))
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
    yield {"con": con, "drv": drv, "st": {}, "ds": {}, "told": told, "tmp": tmp_path, "t": [1.8e9]}
    con.close()


def feed(r, step=60):
    r["t"][0] += step
    p = F.one_pass(r["st"], drive=str(r["drv"]), now=r["t"][0], log=lambda m: None)
    F.drive_work(r["ds"], drive=str(r["drv"]), now=r["t"][0], log=lambda m: None)
    return p.replace(F.queue_dir(), str(r["drv"] / "feed"))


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


def quiet(m):
    pass


def test_a_wrong_checksum_takes_one_fresh_full_copy_and_tells(rig):
    con, mem = rig["con"], {"t0": 0}
    cp = C.open_rw()
    feed(rig)
    C.catch_up(cp, str(rig["drv"]), mem, log=quiet)
    cp.execute("UPDATE docs SET data='{}' WHERE path='meta/x'")     # damage on the copy's side
    feed(rig, 3700)
    C.catch_up(cp, str(rig["drv"]), mem, log=quiet)
    C.catch_up(cp, str(rig["drv"]), mem, log=quiet)
    assert docs(cp) == docs(con) and C.state(cp)["bad"] == {}
    C.report(cp, str(rig["drv"]), mem)
    feed(rig)
    feed(rig)
    assert len(rig["told"]) == 1 and "fresh full copy" in rig["told"][0] and "meta" in rig["told"][0]
    with con:                                                    # a write that skipped the change list:
        con.execute("UPDATE docs SET data='{}' WHERE path='meta/x'")   # the same full copy cannot help
    feed(rig, 3700)
    before = C.state(cp)["renewed"]
    C.catch_up(cp, str(rig["drv"]), mem, log=quiet)
    assert set(C.state(cp)["bad"]) == {"meta"} and C.state(cp)["renewed"] == before
    C.report(cp, str(rig["drv"]), mem)
    feed(rig)
    feed(rig)
    assert len(rig["told"]) == 2 and "STILL DIFFERS" in rig["told"][1]
    cp.close()


def test_a_night_without_the_razer_is_caught_up_in_order(rig):
    con, mem = rig["con"], {"t0": 0}
    cp = C.open_rw()
    feed(rig)
    C.catch_up(cp, str(rig["drv"]), mem, log=quiet)
    rig["t"][0] += 14 * 3600
    for i in range(3):
        with con:
            fs_mirror._upsert(con, "meta/x", {"a": 20 + i})
        feed(rig)
    assert C.catch_up(cp, str(rig["drv"]), mem, log=quiet) == 3
    assert docs(cp) == docs(con) and not C.state(cp).get("renewed")
    cp.close()


def test_only_own_old_files_go(rig):
    drv = rig["drv"]
    os.utime(drv / "mirror.db", (1.8e9, 1.8e9))
    for h in (49, 47, -1):
        d = drv / "feed" / F.hour_dir(1.8e9 - h * 3600)
        d.mkdir(parents=True)
        (d / "f_1_2_3.json.gz").write_text("x")
    old = drv / "feed" / F.hour_dir(1.8e9 - 49 * 3600)
    (old / "notes.txt").write_text("not ours")
    (drv / "feed" / "20200101_00").mkdir()
    (drv / "feed" / "20200101_00" / "f_1_2_3.json.gz").write_text("x")
    assert F.trim(str(drv)) == 2
    assert [p.name for p in old.iterdir()] == ["notes.txt"] and not (drv / "feed" / "20200101_00").exists()
    assert len(list((drv / "feed").glob("*/f_*.gz"))) == 2
    os.remove(drv / "mirror.db")
    assert F.trim(str(drv)) == 0


def test_a_snapshot_stays_as_it_was(rig):
    con, mem, dst = rig["con"], {"t0": 0}, rig["tmp"] / "round1.db"
    cp = C.open_rw()
    feed(rig)
    C.catch_up(cp, str(rig["drv"]), mem, log=quiet)
    C.snapshot(str(dst))
    old = docs(cp)
    with con:
        fs_mirror._upsert(con, "meta/x", {"a": 99})
    feed(rig)
    C.catch_up(cp, str(rig["drv"]), mem, log=quiet)
    s = F.ro(str(dst))
    assert docs(s) == old != docs(cp)
    s.close()
    with pytest.raises(FileExistsError):
        C.snapshot(str(dst))
    with pytest.raises(ValueError):
        C.snapshot(os.path.join(C.COPY, "x.db"))
    os.chmod(dst, 0o666)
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
    assert docs(cp) == docs(con) and "never arrived" in C.state(cp)["renewed"]["why"]
    cp.close()


def test_drive_away_keeps_the_rhythm_and_the_order(rig, monkeypatch):
    con, drv, said = rig["con"], str(rig["drv"]), []
    feed(rig)
    cp, mem = C.open_rw(), {"t0": 0}
    C.catch_up(cp, drv, mem, log=quiet)
    real = F.shutil.copyfile

    def gone(*a):
        raise OSError("drive away")
    monkeypatch.setattr(F.shutil, "copyfile", gone)
    for i in range(3):
        with con:
            fs_mirror._upsert(con, "meta/x", {"a": 30 + i})
        rig["t"][0] += 60
        F.one_pass(rig["st"], drive=drv, now=rig["t"][0], log=quiet)
        with pytest.raises(OSError):
            F.send(drv, quiet)
    assert len(F.queued()) == 3
    monkeypatch.setattr(F.shutil, "copyfile", real)
    monkeypatch.setattr(F, "SLOW_SEND", -1.0)
    sent = F.send(drv, said.append)
    assert [f for f, _s in sent] == sorted(f for f, _s in sent) and len(sent) == 3 == len(said)
    assert "SLOW" in said[0] and F.queued() == []
    assert C.catch_up(cp, drv, mem, log=quiet) == 3 and docs(cp) == docs(con)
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
