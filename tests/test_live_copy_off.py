"""S7's break attempts on the repaired real-money copy (board 460). Made-up account, no order."""
import json
import os
from datetime import timedelta
import pytest
from test_live_copy_kill import k, mirror, T0  # noqa
from api import live_copy as lc, qqq_exec as qe, webull_orders as WO, order_speed as osp

def lot(x):
    x.st["legs"]["ORB"] = {"leg": "ORB", "trade_id": "ORB_1-20261118T143500Z-L", "side": "long", "shares_remaining": 1, "shares": 1, "entry_px": 600.0,
        "entry_stop_px": 598.0, "entry_ts": "x", "entry_ref_time": T0.replace(hour=10, minute=35).isoformat()}

@pytest.mark.parametrize("arm", [True, False])
def test_key_gone_stop_touched(k, monkeypatch, arm, tmp_path):
    x = k; mirror(x, "OPEN"); lot(x); assert x.pos[0] == 1
    w = osp.StopWatch(clock=lambda: x.now[0].timestamp()); monkeypatch.setattr(qe, "_STOP_WATCH", w)
    if arm: monkeypatch.setattr(WO, "load_live_keys", lambda *a, **kw: None)
    else: os.remove(x.a._arm_file())
    x.now[0] += timedelta(minutes=5); lines = []
    cfg = {"live": {"stop_watch": True}, "session": {"flat_by": "15:59"}, "orb_resting": {"mode": "log_only"}}
    for i in range(24):
        qe._stop_watch_arm(x.st, cfg, x.now[0], True); ts = x.now[0].timestamp(); w.on_print(597.0, ts, 596.99, 597.01, ts)
        qe._stop_watch_step(x.st, cfg, x.now[0], log=lambda *a: lines.append(" ".join(map(str, a)))); lc.watch_note(x.st, cfg, x.now[0], log=lambda *a: None, clock=lambda: x.now[0].timestamp())
        x.now[0] += timedelta(seconds=5)
    if arm:                                                     # nothing can go out, the phone rings
        assert any(p == "urgent" for p, _m in x.notes), x.notes
        assert x.pos[0] == 1 and x.a.effective_mode()[0] == "OFF"
    else:                                                       # ARM_LIVE taken away: closes still go out
        assert x.pos[0] == 0 and len(x.sent) == 2

def test_bar_exit_key_gone(k, monkeypatch):
    keys = WO.load_live_keys
    x = k; mirror(x, "OPEN"); lot(x); monkeypatch.setattr(WO, "load_live_keys", lambda *a, **kw: None)
    x.now[0] += timedelta(minutes=5); mirror(x, "CLOSE")
    q = x.st.get("_broker_resend") or {}
    assert x.pos[0] == 1 and [i["why"] for i in q.values()] == ["close_retry"] and x.notes, (q, x.notes)
    assert "was not sent" in x.notes[0][1] and x.notes[0][0] == "urgent", x.notes
    assert x.a._held_legs(x.a._state) == {"ORB": 1}
    monkeypatch.setattr(WO, "load_live_keys", keys)             # readable again: the queue sells it, once
    for _ in range(12):
        x.now[0] += timedelta(seconds=5)
        qe._maybe_resend_broker_orders(x.st, {"session": {}}, x.now[0], True, log=lambda *a: None)
    assert x.pos[0] == 0 and [o[1] for o in x.sent] == ["BUY", "SELL"] and not x.st.get("_broker_resend")

def test_refused_note(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_QQQ_ROLE", "live_copy"); d = tmp_path / "qqq_live"; d.mkdir(); out = []
    send = lambda n, log=None: out.append(n) or True
    lc.tell_refused(str(tmp_path), ["wrong folder"], send=send); lc.tell_refused(str(tmp_path), ["wrong folder"], send=send)
    (d / "orders_state.LIVE.json").write_text(json.dumps({"broker_sent_positions": {"ORB": {"qty": 1}}})); lc.tell_refused(str(tmp_path), ["wrong folder"], send=send)
    assert [n["priority"] for n in out] == ["default", "urgent"]

@pytest.mark.parametrize("b", [{}, [], None, {"data": []}, {"data": None}, {"code": "X", "msg": "later"}, {"data": {"items": []}}, [{"symbol": "QQQ"}], [{"symbol": "QQQ", "quantity": "1"}], [{"symbol": "QQQ", "quantity": ""}]])
def test_shapes(b):
    try: r = WO._positions_strict(type("R", (), {"json": lambda s: b, "status_code": 200})())
    except Exception as ex: r = f"raises {type(ex).__name__}"
    good = {str([]): {}, str({"data": []}): {}, str([{"symbol": "QQQ", "quantity": "1"}]): {"QQQ": 1.0}}
    assert r == good.get(str(b), r) and (str(b) in good or str(r).startswith("raises")), (b, r)
