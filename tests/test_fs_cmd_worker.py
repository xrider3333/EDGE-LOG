"""12-15 (ledger repro): the standalone store runs /v1/cmd chart lookups in a worker process so 3 chart
opens cannot stall whoami. The reply bytes must be the ones the in-process path writes.

Real spawned worker (no store data needed: answers that need no price file). Servers bind port 0,
never 8791; temp stores only."""
import json
import os
import sys
import threading
import urllib.request

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fs_mirror_server as S  # noqa: E402


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "m.db"))
    srv = S.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()
    S.CMD_WORKER["on"] = False
    pool = S.CMD_WORKER["pool"]
    S.CMD_WORKER["pool"] = None
    if pool is not None:
        pool.shutdown(wait=True, cancel_futures=True)
    S.close_readers()


def _post(port, action, payload):
    req = urllib.request.Request("http://127.0.0.1:%d/v1/cmd/%s" % (port, action), data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.status, r.headers.get("Content-Type"), r.read()


def _strip_ms(body):
    d = json.loads(body)
    assert d["served_by"] == "local" and isinstance(d["served_ms"], int)
    d["served_ms"] = 0
    return json.dumps(d, ensure_ascii=False)


def test_the_splice_writes_the_same_bytes_as_the_in_process_reply():
    for res in ({"ok": True, "bars": [{"t": "2026-12-15 09:30", "o": 1.25, "v": 3}], "meta": {"n": 1, "x": None}},
                {"ok": False, "error": "café – not found"},
                {"ok": True, "v": float("nan"), "w": [float("inf")]},
                {"bars": []}):
        text, back = S._cmd_encode(res)
        assert back is None
        r = dict(res)
        r.setdefault("ok", False)
        spliced = text[:-1] + ', "served_by": "local", "served_ms": %d}' % 17
        r["served_by"] = "local"
        r["served_ms"] = 17
        assert spliced == S._json(r)


def test_worker_reply_equals_in_process_reply(server):
    payloads = [("get_bars", {}), ("get_bars", {"instrument": "ES"}),
                ("get_bars", {"instrument": "ZZ_NO_SUCH", "entry_time": "2026-12-15 10:00", "timeframe": "5m"})]
    here = [_post(server, a, p) for a, p in payloads]
    assert S.start_cmd_worker(lambda *a: None)
    there = [_post(server, a, p) for a, p in payloads]
    assert S.CMD_WORKER["pool"] is not None
    for (s1, c1, b1), (s2, c2, b2) in zip(here, there):
        assert s1 == s2 == 200 and c1 == c2 == "application/json; charset=utf-8"
        assert _strip_ms(b1) == _strip_ms(b2)
    pids = list(S.CMD_WORKER["pool"]._processes)
    assert pids and os.getpid() not in pids                 # it really ran in another process


def test_a_dead_worker_is_replaced_and_the_request_still_answered(server):
    assert S.start_cmd_worker(lambda *a: None)
    _post(server, "get_bars", {})
    pool = S.CMD_WORKER["pool"]
    for p in list(pool._processes.values()):
        p.kill()
        p.join(10)
    st, _c, body = _post(server, "get_bars", {})            # broken pool: answered in-process
    assert st == 200 and json.loads(body)["ok"] is False
    st, _c, body = _post(server, "get_bars", {})            # and a fresh worker after that
    assert st == 200 and S.CMD_WORKER["pool"] is not None and S.CMD_WORKER["pool"] is not pool


def test_answers_that_carry_the_stores_keys_stay_dicts():
    assert S._cmd_encode({"ok": True, "served_ms": 3}) == (None, {"ok": True, "served_ms": 3})


def test_off_by_default_outside_the_standalone_store():
    assert S.CMD_WORKER["on"] is False and S.cmd_in_worker("get_bars", {}) == (None, None)


@pytest.mark.skipif(os.name != "nt", reason="tasklist")
def test_the_worker_exits_when_the_store_process_is_killed(tmp_path):
    import subprocess
    import time
    code = ("import sys, time; sys.path.insert(0, %r); import fs_mirror_server as S; "
            "S.CMD_WORKER['on'] = True; S._cmd_pool().submit(S._cmd_encode, {}).result(120); "
            "print(list(S.CMD_WORKER['pool']._processes), flush=True); time.sleep(120)") % os.path.dirname(S.__file__)
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True,
                         env=dict(os.environ, EDGELOG_FS_MIRROR_DB=str(tmp_path / "m.db")))
    try:
        pid = json.loads(p.stdout.readline())[0]
    finally:
        p.kill()
        p.wait(30)

    def alive(x):
        r = subprocess.run(["tasklist", "/FI", "PID eq %d" % x, "/NH"], capture_output=True, text=True)
        return str(x) in r.stdout
    end = time.time() + 20
    while alive(pid) and time.time() < end:
        time.sleep(0.5)
    assert not alive(pid)
