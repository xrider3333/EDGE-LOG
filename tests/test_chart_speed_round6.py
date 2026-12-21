"""Chart speed 12-21, round 6: ready-made 10-second days. The store's chart worker keeps the finished reply of a
10-second chart read for as long as nothing it is built from changes (the request, the 10-second file, the 1-minute
file it is checked against, the switch table), and builds the days ahead of time, one at a time, newest first."""
import json
import os
import time

import pytest

from api import bars as B
from tools import fs_mirror_server as F


@pytest.fixture
def files(tmp_path, monkeypatch):
    import augur_engine.data as D
    from augur_engine import rolls as R
    monkeypatch.setattr(D, "UPLOADS", str(tmp_path))
    (tmp_path / "ten.csv").write_text("a" * 100)
    (tmp_path / "one.csv").write_text("b" * 100)
    old = time.time() - 3600
    for f in ("ten.csv", "one.csv"):
        os.utime(tmp_path / f, (old, old))
    ten = {"name": "ES 10s", "source": "nt_noadj_eth", "instrument": "ES", "filename": "ten.csv"}
    one = {"name": "ES 1m", "source": "db", "instrument": "ES", "filename": "one.csv"}
    monkeypatch.setattr(B, "_chart_master", lambda i, tf, se, src=None: ten if i == "ES" else None)
    monkeypatch.setattr(B, "_fm", lambda i, tf, se=None, src=None: one)
    sw = {"v": (("s", 1),)}
    monkeypatch.setattr(R, "roll_root", lambda i: "ES")
    monkeypatch.setattr(B, "_td_switch_sig", lambda root: sw["v"])
    return tmp_path, sw


def test_key_only_for_a_plain_sub_minute_chart_read(files):
    pay = B.ready_pay("ES", "10s", "eth", "2026-12-10")
    assert pay == {"instrument": "ES", "timeframe": "10s", "session": "eth", "entry_time": "2026-12-10 12:00", "exit_time": None, "pad_sessions": 0}
    assert B.ready_key(pay) is not None and B.ready_key(pay) == B.ready_key(dict(pay))
    assert B.ready_key(dict(pay, timeframe="30s")) not in (None, B.ready_key(pay))
    for other in (dict(pay, timeframe="1m"), dict(pay, timeframe="5m"), dict(pay, include_fresh=True), dict(pay, agg="td"),
                  dict(pay, instrument="QQQ"), dict(pay, entry_time=None), None, "x"):
        assert B.ready_key(other) is None, other


def test_key_changes_with_either_file_and_with_the_switch_table(files):
    tmp, sw = files
    pay = B.ready_pay("ES", "10s", "eth", "2026-12-10")
    k0 = B.ready_key(pay)
    assert B.ready_key(dict(pay, entry_time="2026-12-11 12:00")) != k0
    assert B.ready_key(dict(pay, exit_time="2026-12-10 13:00")) != k0
    (tmp / "ten.csv").write_text("a" * 101)                       # the 10-second file grew
    k1 = B.ready_key(pay)
    assert k1 != k0
    t = time.time() - 1800
    os.utime(tmp / "one.csv", (t, t))                             # the 1-minute file was written again, same size
    k2 = B.ready_key(pay)
    assert k2 != k1
    sw["v"] = (("s", 2),)                                         # the switch table changed
    assert B.ready_key(pay) != k2
    os.remove(tmp / "one.csv")                                    # a file that cannot be looked at: no key, the reply is built
    assert B.ready_key(pay) is None


@pytest.fixture
def worker(monkeypatch):
    calls = []

    def run(action, payload, **k):
        calls.append(payload)
        if payload.get("entry_time", "").startswith("2026-01-01"):
            return {"ok": False, "error": "not found in master"}
        return {"ok": True, "bars": [{"t": payload["entry_time"], "o": 1.0}] * 50, "meta": {"n": 50}}
    monkeypatch.setattr(F, "run_cmd", run)
    stamp = {"v": ("f", 1)}
    monkeypatch.setattr(F, "_ready_key", lambda a, p: (json.dumps(p, sort_keys=True), stamp["v"]) if a == "get_bars" and p.get("timeframe") == "10s" else None)
    monkeypatch.setattr(F, "_READY", {})
    monkeypatch.setattr(F, "_READY_ST", {"stamps": None, "todo": [], "hit": 0, "built": 0})
    return calls, stamp


def test_same_text_again_without_building(worker):
    calls, stamp = worker
    pay = B.ready_pay("ES", "10s", "eth", "2026-12-10")
    a = F._cmd_text("get_bars", pay)
    b = F._cmd_text("get_bars", dict(pay))
    assert a == b and a[1] is None and json.loads(a[0])["meta"]["n"] == 50
    assert len(calls) == 1 and F._READY_ST["hit"] == 1
    stamp["v"] = ("f", 2)                                         # a file changed: built again
    assert F._cmd_text("get_bars", pay) == a and len(calls) == 2
    F._cmd_text("get_bars", dict(pay, timeframe="5m"))            # not a ready read: built every time
    F._cmd_text("get_bars", dict(pay, timeframe="5m"))
    assert len(calls) == 4
    n = len(F._READY)
    r = F._cmd_text("get_bars", dict(pay, entry_time="2026-01-01 12:00"))   # a failed read is not kept
    assert json.loads(r[0])["ok"] is False and len(F._READY) == n
    F._cmd_text("get_bars", dict(pay, entry_time="2026-01-01 12:00"))
    assert len(calls) == 6


def test_kept_replies_are_bounded_and_the_oldest_used_goes_first(worker, monkeypatch):
    monkeypatch.setattr(F, "_READY_MAX", 3)
    pays = [B.ready_pay("ES", "10s", "eth", "2026-12-%02d" % d) for d in (1, 2, 3, 4)]
    for p in pays[:3]:
        F._cmd_text("get_bars", p)
    F._cmd_text("get_bars", pays[0])                              # used again
    F._cmd_text("get_bars", pays[3])
    kept = [json.loads(k[0])["entry_time"][:10] for k in F._READY]
    assert kept == ["2026-12-03", "2026-12-01", "2026-12-04"]


def test_builder_makes_one_day_a_call_newest_first_and_starts_over_when_a_file_changes(worker, monkeypatch):
    calls, stamp = worker
    now = {"ns": int((time.time() - 3600) * 1e9)}
    monkeypatch.setattr(B, "READY_SET", [("ES", "10s", "eth"), ("NQ", "10s", "eth")])
    monkeypatch.setattr(B, "ready_key", lambda p: (json.dumps(p, sort_keys=True), ("n", "s", "i", "f", 1, now["ns"]), None, stamp["v"]))
    monkeypatch.setattr(F, "_ready_key", lambda a, p: B.ready_key(p))
    monkeypatch.setattr(B, "ready_days", lambda i, tf, se: ["2026-12-18", "2026-12-17", "2026-12-16"])
    left = [F._cmd_ready_step() for _ in range(7)]
    assert left == [5, 4, 3, 2, 1, 0, 0]
    assert [(p["instrument"], p["entry_time"][:10]) for p in calls] == [("ES", "2026-12-18"), ("NQ", "2026-12-18"), ("ES", "2026-12-17"), ("NQ", "2026-12-17"), ("ES", "2026-12-16"), ("NQ", "2026-12-16")]
    assert len(F._READY) == 6 and all(p["pad_sessions"] == 0 and p["exit_time"] is None for p in calls)
    assert F._cmd_text("get_bars", B.ready_pay("ES", "10s", "eth", "2026-12-17"))[0] and len(calls) == 6     # the page's read: ready
    stamp["v"] = ("f", 2)                                         # a price file changed: old rows dropped, built again
    assert F._cmd_ready_step() == 5 and len(F._READY) == 1 and len(calls) == 7
    now["ns"] = int(time.time() * 1e9)                            # still being written: wait
    assert F._cmd_ready_step() is None and len(calls) == 7


def test_switch_and_wiring(monkeypatch):
    monkeypatch.setenv("EDGELOG_CHART_READY", "0")
    assert F._ready_key("get_bars", B.ready_pay("ES", "10s", "eth", "2026-12-10")) is None
    assert F._cmd_ready_chain() is None
    monkeypatch.delenv("EDGELOG_CHART_READY")
    assert F._ready_key("get_blotter", {}) is None
    import inspect
    assert "_cmd_ready_chain()" in inspect.getsource(F.start_cmd_worker)
    src = inspect.getsource(F._cmd_ready_chain)
    assert "not busy.get(0, 0)" in src and "pool.submit(_cmd_ready_step)" in src       # only while worker 0 is free, one day a call
    html = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()
    # the page's own request for a 10-second day is the one the builder makes
    assert "pay=(day,R)=>({instrument:M()[0],timeframe:R.tf,session:R.sess,entry_time:day+' 12:00',exit_time:null,pad_sessions:R.pad})" in html
    assert "grp==='S'?{tf:'10s',sess:'eth',pad:0}" in html
