# Board 294 (12-12): chart lookups answered by the PC's local server, and the runner's
# commands watches no longer waking a full queued-docs poll for chart traffic.
import json
import os
import sys
import threading
import urllib.request
import urllib.error
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)

import fs_mirror_server as S  # noqa: E402
from api import runner as R  # noqa: E402


def _srv(monkeypatch, fake):
    monkeypatch.setattr(S, "run_cmd", fake)
    srv = S.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def _post(url, body, origin="https://xrider3333.github.io"):
    # a refused request carries no body: the server answers before reading one
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else b"", method="POST",
                                 headers={"Content-Type": "application/json", "Origin": origin})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_cmd_route_serves_get_bars_with_the_runner_payload(monkeypatch):
    seen = []

    def fake(action, payload, **k):
        seen.append((action, payload))
        return {"ok": True, "bars": [{"time": 1, "open": 1, "high": 2, "low": 0.5, "close": 1.5, "nc": 1}]}
    srv, base = _srv(monkeypatch, fake)
    try:
        p = {"instrument": "NQ", "timeframe": "1m", "session": "eth", "entry_time": "2026-12-11 12:00", "pad_sessions": 1}
        code, j = _post(base + "/v1/cmd/get_bars", p)
        assert code == 200 and j["ok"] and j["served_by"] == "local"
        assert j["bars"][0]["nc"] == 1
        assert seen == [("get_bars", p)]
    finally:
        srv.shutdown()


def test_cmd_route_refuses_other_actions_and_foreign_origins(monkeypatch):
    srv, base = _srv(monkeypatch, lambda *a, **k: {"ok": True})
    try:
        assert _post(base + "/v1/cmd/delete_file", None)[0] == 404
        assert _post(base + "/v1/cmd/get_bars", None, origin="https://evil.example")[0] == 403
    finally:
        srv.shutdown()


def test_run_cmd_dispatches_to_the_same_module_as_the_runner(monkeypatch):
    import api.bars as B
    monkeypatch.setattr(B, "load_session_bars", lambda root, p, log: {"ok": True, "root": root, "p": p})
    r = S.run_cmd("get_bars", {"a": 1}, root="X")
    assert r == {"ok": True, "root": "X", "p": {"a": 1}}
    assert S.run_cmd("nope", {})["ok"] is False


def _ch(kind, action):
    return SimpleNamespace(type=SimpleNamespace(name=kind),
                           document=SimpleNamespace(to_dict=lambda: {"action": action}))


def test_snapshot_wake_rules():
    W = R._snapshot_wants_wake
    assert W([]) and W(None)                                   # initial attach / reconnect
    assert not W([_ch("REMOVED", "get_bars")])                 # a doc leaving the queue
    assert W([_ch("ADDED", "get_bars")])                       # CommandThread: a new lookup
    ro = R.READONLY_ACTIONS
    assert not W([_ch("ADDED", "get_bars")], ro)               # main loop: chart traffic
    assert not W([_ch("ADDED", "get_bars"), _ch("REMOVED", "sync_trades")], ro)
    assert W([_ch("ADDED", "get_bars"), _ch("ADDED", "sync_trades")], ro)


def test_command_thread_ignores_removed_only_snapshots(monkeypatch):
    ct = R.CommandThread(db=None, allow_uids=("u1",), root=".", log=lambda *_: None)
    ct._on_snapshot(_col_snapshot=[], _changes=[_ch("REMOVED", "get_bars")], _read_time=None)
    assert not ct.wake.is_set()
    ct._on_snapshot(_col_snapshot=[], _changes=[_ch("ADDED", "get_bars")], _read_time=None)
    assert ct.wake.is_set()
