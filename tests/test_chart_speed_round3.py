"""Chart speed sweep 12-20, round 3: the store answers chart reads with a few workers instead of one (same replies),
warms one price file at a time, and the page goes into a note / trade without building every chart again, stores a
workspace only after a change by hand, remembers an old "day not in the price history" answer and asks for the
next history steps of a weekly / monthly chart side by side."""
import json
import os
import threading
import urllib.request

import pytest

from tools import fs_mirror_server as S

HTML = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()


def _fn(name):
    i = HTML.index("  const %s=" % name)
    return HTML[i:HTML.index("\n  const ", i + 10)]


# ---------- store: which worker takes a read ----------
def test_worker_count_is_one_to_four_default_three(monkeypatch):
    monkeypatch.delenv("EDGELOG_CHART_WORKERS", raising=False)
    assert S._cmd_workers() == 3
    for raw, want in (("1", 1), ("2", 2), ("4", 4), ("9", 4), ("0", 1), ("-2", 1), ("x", 3), ("", 3)):
        monkeypatch.setenv("EDGELOG_CHART_WORKERS", raw)
        assert S._cmd_workers() == want, raw


def test_ten_second_reads_and_other_commands_stay_on_the_first_worker(monkeypatch):
    monkeypatch.setenv("EDGELOG_CHART_WORKERS", "3")
    monkeypatch.setitem(S.CMD_WORKER, "busy", {0: 5, 1: 0, 2: 0})
    monkeypatch.setitem(S.CMD_WORKER, "ready", {1, 2})
    assert S._cmd_pick("get_bars", {"timeframe": "10s"}) == 0
    assert S._cmd_pick("get_bars", {"timeframe": " 30S "}) == 0
    assert S._cmd_pick("something_else", {"timeframe": "5m"}) == 0
    assert S._cmd_pick("get_bars", None) == 0
    assert S._cmd_pick("get_bars", {"timeframe": "5m"}) == 1
    assert S._cmd_pick("get_bars", {}) == 1


def test_a_read_goes_to_the_least_busy_worker_first_worker_on_a_tie(monkeypatch):
    monkeypatch.setenv("EDGELOG_CHART_WORKERS", "3")
    p = {"timeframe": "1m"}
    monkeypatch.setitem(S.CMD_WORKER, "busy", {0: 3})
    monkeypatch.setitem(S.CMD_WORKER, "ready", set())           # no helper has answered yet: the first worker takes it
    assert S._cmd_pick("get_bars", p) == 0
    monkeypatch.setitem(S.CMD_WORKER, "ready", {2})
    assert S._cmd_pick("get_bars", p) == 2
    monkeypatch.setitem(S.CMD_WORKER, "ready", {1, 2})
    for busy, want in (({}, 0), ({0: 1}, 1), ({0: 1, 1: 1}, 2), ({0: 1, 1: 1, 2: 1}, 0), ({0: 2, 1: 1, 2: 1}, 1), ({0: 0, 1: 3, 2: 0}, 0)):
        monkeypatch.setitem(S.CMD_WORKER, "busy", dict(busy))
        assert S._cmd_pick("get_bars", p) == want, busy
    monkeypatch.setenv("EDGELOG_CHART_WORKERS", "1")            # one worker = the store as it was
    monkeypatch.setitem(S.CMD_WORKER, "busy", {0: 9})
    assert S._cmd_pick("get_bars", p) == 0
    assert S._cmd_helper(0) is None and S.CMD_WORKER["more"] == []


def test_warm_up_reads_one_file_a_call_and_helpers_skip_the_ten_second_files(monkeypatch):
    from api import bars
    seen = []
    monkeypatch.setattr(bars, "WARM_SET", [("ES", "10s", "eth"), ("ES", "1m", "eth"), ("NQ", "10s", "eth"), ("NQ", "5m", "eth")])
    monkeypatch.setattr(bars, "warm", lambda log=print, masters=None: seen.append(list(masters)))
    k, n = 0, 0
    while k is not None:
        k = S._cmd_warm_step(k)
        n += 1
    assert n == 4 and seen == [[m] for m in bars.WARM_SET]
    del seen[:]
    k = 0
    while k is not None:
        k = S._cmd_warm_step(k, True)
    assert seen == [[("ES", "1m", "eth")], [("NQ", "5m", "eth")]]
    monkeypatch.setattr(bars, "WARM_SET", [("ES", "10s", "eth")])
    del seen[:]
    assert S._cmd_warm_step(0, True) is None and seen == []     # nothing for a helper to warm


# ---------- store: the replies are the same whoever builds them ----------
@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "m.db"))
    monkeypatch.setenv("EDGELOG_CHART_WORKERS", "3")
    srv = S.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()
    S.stop_cmd_worker(wait=True)
    S.close_readers()


def _wait(ok, secs=90):
    import time
    t = time.time()
    while not ok():
        assert time.time() - t < secs, "timed out"
        time.sleep(0.05)


def _post(port, action, payload):
    req = urllib.request.Request("http://127.0.0.1:%d/v1/cmd/%s" % (port, action), data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read())
    d["served_ms"] = 0
    return json.dumps(d, ensure_ascii=False, sort_keys=True)


def test_many_reads_at_once_get_the_in_process_replies_and_use_the_helpers(server):
    payloads = [{"instrument": "ZZ_NO_SUCH_%d" % (i % 4), "entry_time": "2026-12-15 10:00", "timeframe": ("5m", "1m", "10s")[i % 3]}
                for i in range(18)]
    here = [_post(server, "get_bars", p) for p in payloads]
    assert S.start_cmd_worker(lambda *a: None)
    _wait(lambda: S.CMD_WORKER["ready"] == {1, 2})
    there, used, pick = [None] * len(payloads), [], S._cmd_pick

    def spy(action, payload):
        w = pick(action, payload)
        used.append((w, str((payload or {}).get("timeframe"))))
        return w
    S._cmd_pick = spy
    try:
        ts = [threading.Thread(target=lambda i=i: there.__setitem__(i, _post(server, "get_bars", payloads[i]))) for i in range(len(payloads))]
        [t.start() for t in ts]
        [t.join(120) for t in ts]
    finally:
        S._cmd_pick = pick
    assert there == here
    assert all(w == 0 for w, tf in used if tf == "10s") and len(used) == len(payloads)
    assert {w for w, tf in used} == {0, 1, 2}                   # the helpers really took some
    _wait(lambda: not any(S.CMD_WORKER["busy"].values()))
    S.stop_cmd_worker(wait=True)
    assert S.CMD_WORKER["pool"] is None and S.CMD_WORKER["more"] == [] and S.CMD_WORKER["on"] is False and S.CMD_WORKER["ready"] == set()
    assert _post(server, "get_bars", payloads[0]) == here[0]    # stopped: answered in-process again


def test_a_dead_helper_is_replaced_and_the_read_still_answered(server):
    p = {"instrument": "ZZ_NO_SUCH", "entry_time": "2026-12-15 10:00", "timeframe": "5m"}
    here = _post(server, "get_bars", p)
    assert S.start_cmd_worker(lambda *a: None)
    _wait(lambda: S.CMD_WORKER["ready"] == {1, 2} and not any(S.CMD_WORKER["busy"].values()))
    h = S._cmd_helper(0)
    assert h.submit(os.getpid).result(timeout=120) != os.getpid()
    for proc in list(h._processes.values()):
        proc.kill()
        proc.join(20)
    S.CMD_WORKER["busy"][0] = 4                                 # the first worker looks busy: the dead helper is picked
    S.CMD_WORKER["busy"][2] = 4
    assert _post(server, "get_bars", p) == here                 # answered in-process, the helper is started again
    _wait(lambda: 1 in S.CMD_WORKER["ready"] and len(S.CMD_WORKER["more"]) > 0 and S.CMD_WORKER["more"][0] not in (None, h))
    assert S._cmd_pick("get_bars", p) == 1
    assert _post(server, "get_bars", p) == here


# ---------- page ----------
def test_going_into_an_item_reuses_the_charts_only_when_the_setup_is_the_one_on_screen():
    go, swap = _fn("mcWsGo"), _fn("mcWsSwap")
    assert "if(mcWsSwap(w,kind))mcWsSwap.n=(mcWsSwap.n|0)+1;else await mcOpen(o);" in go
    assert "if(mcStab(cfg)!==mcStab(cur))return no('setup');" in swap
    assert "const cfg=mcCfg(),wsW=mcWsLoad(w);if(wsW)mcWsCfg(cfg,wsW);" in swap          # what mcOpen would open with
    assert "for(const k in MC){if(MC[k]&&!MC_WSKEEP[k]&&MC_WSDROP.indexOf(k)<0)return no('state '+k);}" in swap
    assert "MC.T||MC.libErr||MC.tool!=='cursor'||!MC.R||MC.R.on||MC.R.pick||MC.R.play" in swap
    assert swap.index("return no('setup')") < swap.index("MC.cfg=cfg;MC.ws=w;")           # nothing is touched before the last check
    assert "catch(_e){mcWsSwap.why=" in swap and "return false;}};\n  window._mcWsSwapN=" in HTML   # any surprise = build again


def test_a_fallback_to_one_minute_bars_is_not_a_change_by_hand():
    snap = _fn("mcWsSnap")
    assert "const p=W.p&&W.p[i];if(!p)return;if(Q.tfWas&&p.tf===Q.tf)p.tf=Q.tfWas;" in snap
    assert "cnSnapOf(MC.P[MC.act],true)" not in _fn("mcWsStore") and "mcWsSnap()" in _fn("mcWsStore")
    assert "w.sig0=mcWsSig(mcWsSnap());" in _fn("mcWsGo")


def test_an_old_missing_day_is_remembered_and_a_recent_one_is_not():
    get = _fn("brGet")
    assert "const brMiss=new Map(),BR_MISS_MS=600000;" in HTML
    assert "if(Date.now()-m[1]<BR_MISS_MS){brMiss.hit=(brMiss.hit|0)+1;return new Promise((_r,rej)=>setTimeout(()=>rej(new Error(m[0])),10));}brMiss.delete(k);" in get
    assert "brNotIn(e)&&" in get and "<new Date(Date.now()-7*864e5).toISOString().slice(0,10)" in get
    assert "if(brMiss.size>300)brMiss.delete(brMiss.keys().next().value);" in get


def test_weekly_history_steps_are_asked_side_by_side_on_the_pc_store_only():
    assert ("if(grp==='E'&&window._elLocal&&R.pad===150&&bk===Math.floor(R.pad*0.6)){pr.catch(()=>{});"
            "[280,560].forEach(dd=>{try{brGet(pay(addDay(e0,-dd),R),R.td).catch(()=>{});}catch(_e){}});}") in HTML
