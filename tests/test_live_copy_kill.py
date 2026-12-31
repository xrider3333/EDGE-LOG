"""S7's break attempts on the KILL order, the entry note and the login of the real-money copy (board 460),
through the real gateway and the real re-send queue. Made-up account, no network, no order."""
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from test_webull_arm_live_e2e import _live_cfg, _wire
from api import live_copy as lc, qqq_exec as qe, webull_orders as WO, order_speed as osp
NY = ZoneInfo("America/New_York"); T0 = datetime(2026, 11, 18, 11, 1, 0, tzinfo=NY)

class Refused(Exception):
    def __init__(s, code): s.http_status = code; super().__init__(f"HTTP Status: {code}")

@pytest.fixture
def k(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_QQQ_ROLE", "live_copy")
    monkeypatch.setattr("api.first_bar.why_not", lambda *a: None)
    cfg = _live_cfg(tmp_path); cfg["rails"]["live_legs"] = ["ORB"]
    a, c = _wire(tmp_path, monkeypatch, cfg)
    class X: pass
    x = X(); x.a, x.c, x.now, x.pos, x.sent, x.notes, x.refuse = a, c, [T0], [0], [], [], [None]
    monkeypatch.setattr(qe.time, "time", lambda: x.now[0].timestamp())
    monkeypatch.setattr(qe, "_now_et", lambda: x.now[0]); monkeypatch.setattr(WO, "_now_ny", lambda: x.now[0])
    monkeypatch.setattr(WO, "_sleep", lambda s: None)
    monkeypatch.setattr(WO.OrderAdapter, "_equity_today", {"day": "2026-11-18", "equity": 5000.0}, raising=False)
    monkeypatch.setattr(qe, "_notify", lambda m, t, log=print, priority=None: x.notes.append((priority, m[:110])) or True)
    monkeypatch.setattr(qe, "save_state", lambda *a, **kw: True); monkeypatch.setattr(qe, "OUT_DIR", str(tmp_path))
    monkeypatch.setattr(qe, "_positions_with_timeout", lambda ad, log=print: {"broker": {"QQQ": float(x.pos[0])} if x.pos[0] else {}})
    def place(acct, orders):
        o = orders[0]
        if x.refuse[0]: raise Refused(x.refuse[0])
        x.pos[0] += (1 if o["side"] == "BUY" else -1) * int(o["quantity"])
        x.sent.append((x.now[0].strftime("%H:%M:%S"), o["side"], o["client_order_id"]))
        m = type("R", (), {"json": lambda s: {"orders": [{"client_order_id": o["client_order_id"], "status": "FILLED", "filled_quantity": o["quantity"]}]}})()
        return m
    c.order_v3.place_order.side_effect = place
    c.order_v3.get_order_detail.side_effect = lambda acct, coid, *a: type("R", (), {"json": lambda s: {"orders": [{"client_order_id": coid, "status": "FILLED", "filled_quantity": "1"}]}})()
    lc._MEM.update(since=None, book_ok=True, unwatched=None, login=None, login_at=0, blind=None, close_only=None)
    x.st = {"legs": {}, "events": []}
    qe._inflight_send.update(future=None)
    return x

def mirror(x, intent):
    qe._mirror_to_broker(x.st, leg="ORB", side="long", shares=1, shadow_px=600.0, intent=intent, ts="x",
                         trade_id="ORB_1-20261118T143500Z-L", nowdt=x.now[0], log=lambda *a: None)

@pytest.mark.parametrize("code", [400, 401])
def test_kill_and_resend_queue(k, code, tmp_path):
    x = k; mirror(x, "OPEN"); assert x.pos[0] == 1, x.a._last_error
    x.now[0] += timedelta(minutes=5)
    kf = str(tmp_path / "BOOK_KILL"); open(kf, "w").close(); cfg = {"kill_file": kf, "session": {"flat_by": "15:59"}}
    x.refuse[0] = code; mirror(x, "CLOSE")          # KILL's own close through the book is refused
    for i in range(60):
        if i == 5: x.refuse[0] = None               # Webull takes orders again after 25 s
        qe.kill_from_broker(x.st, cfg, x.now[0], log=lambda *a: None)
        qe._maybe_resend_broker_orders(x.st, cfg, x.now[0], True, log=lambda *a: None)
        x.now[0] += timedelta(seconds=5)
        x.min = min(getattr(x, "min", 9), x.pos[0])
    assert x.min == 0 and x.pos[0] == 0, x.sent                 # never short
    assert [o[1] for o in x.sent] == ["BUY", "SELL"] and not x.st.get("_broker_resend")
    assert x.a._held_legs(x.a._state) == {}

def test_kill_off_on(k, tmp_path):
    x = k; x.pos[0] = 1; kf = str(tmp_path / "BK"); open(kf, "w").close(); cfg = {"kill_file": kf}
    x.c.order_v3.get_order_detail.side_effect = Exception("ORDER_NOT_FOUND")
    def slow(acct, orders):
        x.sent.append((x.now[0].strftime("%H:%M:%S"), orders[0]["side"])); raise TimeoutError("read timed out")
    x.c.order_v3.place_order.side_effect = slow
    def run(n):
        for _ in range(n):
            qe.kill_from_broker(x.st, cfg, x.now[0], log=lambda *a: None); x.now[0] += timedelta(seconds=5)
    run(30); a = len(x.sent); os.remove(kf); run(1); open(kf, "w").close(); run(20)
    assert a == 1 and len(x.sent) == 1, x.sent

def test_unconfirmed_entry_note(k, monkeypatch):
    x = k; w = osp.StopWatch(clock=lambda: x.now[0].timestamp()); monkeypatch.setattr(qe, "_STOP_WATCH", w)
    monkeypatch.setattr(qe, "_resting_entry_confirmed", lambda *a, **kw: (False, "no final answer"))
    x.st["legs"]["ORB"] = {"leg": "ORB", "trade_id": "t", "side": "long", "shares_remaining": 1, "entry_px": 600.0, "entry_stop_px": 598.0,
        "entry_ref_time": T0.replace(hour=10, minute=35).isoformat()}
    cfg = {"live": {"stop_watch": True}, "session": {"flat_by": "15:59"}, "orb_resting": {"mode": "log_only"}}
    for _ in range(60):
        lc.watch_note(x.st, cfg, x.now[0], log=lambda *a: None, clock=lambda: x.now[0].timestamp())
        ts = x.now[0].timestamp(); w.on_print(597.0, ts, 596.99, 597.01, ts)
        qe._stop_watch_step(x.st, cfg, x.now[0], log=lambda *a: None); qe._stop_watch_arm(x.st, cfg, x.now[0], True)
        x.now[0] += timedelta(seconds=5)
    assert x.sent == [] and any("live stop watch" in m for _p, m in x.notes), x.notes

def test_login(k, monkeypatch):
    x = k; mirror(x, "OPEN"); n = [0]
    def build(mode): n[0] += 1; raise Exception("ERROR_INIT_TOKEN init_token status not verified")
    monkeypatch.setattr(x.a, "_build_client", build)
    x.refuse[0] = 401; x.now[0] += timedelta(minutes=5); mirror(x, "CLOSE")
    for _ in range(36):
        x.now[0] += timedelta(seconds=5); qe._maybe_resend_broker_orders(x.st, {"session": {}}, x.now[0], True, log=lambda *a: None)
    assert n[0] <= 2 and x.st.get("_broker_resend"), (n, x.notes)
