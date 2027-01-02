"""Board 478: 5 minutes (lc.BLIND_S) without any price while a real share is held. A pretended Webull on a made-up clock, the
real order gateway, price relay, own price request, stop watch and re-send queue. No network, no order."""
import csv
import json
import os
from datetime import timedelta

import pytest

from api import live_copy as lc
from api import order_speed as osp
from api import qqq_exec as qe
from test_live_copy_kill import k, mirror, _lot  # noqa: F401

Q = lambda *a, **kw: None  # noqa: E731


@pytest.fixture
def b(k, monkeypatch, tmp_path):  # noqa: F811
    x = k
    clock = lambda: x.now[0].timestamp()  # noqa: E731
    monkeypatch.setattr(qe, "OUT_DIR", str(tmp_path))
    monkeypatch.setattr(qe, "_record_trade", lambda *a, **kw: 0.0)
    monkeypatch.setattr(qe, "_STOP_WATCH", osp.StopWatch(clock=clock))
    x.reply = lambda: (_ for _ in ()).throw(RuntimeError("HTTP Status: 429, Code: TOO_MANY_REQUESTS"))
    x.stream = lc.RelayStream(log=Q, clock=clock, slow=object())
    x.stream.slow = lc.SlowPrice(x.stream, log=Q, clock=clock, make=lambda: (lambda: x.reply()))
    x.stream.on_print = qe._STOP_WATCH.on_print
    monkeypatch.setattr(qe, "_qqq_stream_instance", lambda: x.stream)
    x.cfg = {"live": {"stop_watch": True, "sell_blind_s": lc.BLIND_S}, "session": {"flat_by": "15:59"},
             "orb_resting": {"mode": "log_only"}}
    x.pushed, x.px, x.dir = True, 600.0, tmp_path
    mirror(x, "OPEN")
    _lot(x)
    x.st["legs"]["ORB"].update(entry_stop_px=598.0, entry_ref_time=(x.now[0] - timedelta(minutes=6)).isoformat())

    def run(seconds):
        """Until sold, `seconds` at most -> seconds gone by."""
        t0 = x.now[0]
        while (x.now[0] - t0).total_seconds() < seconds and x.pos[0] == 1:
            x.now[0] += timedelta(seconds=1)
            t = clock()
            if x.pushed:
                x.stream.feed(json.dumps({"p": x.px, "t": t, "b": x.px - .01, "a": x.px + .01, "q": t, "w": t}))
            x.stream.slow.step()
            lc.watch_note(x.st, x.cfg, x.now[0], log=Q, clock=clock)
            qe._stop_watch_step(x.st, x.cfg, x.now[0], log=Q)
            qe._maybe_resend_broker_orders(x.st, x.cfg, x.now[0], True, log=Q)
            qe._stop_watch_arm(x.st, x.cfg, x.now[0], True)
        return (x.now[0] - t0).total_seconds()
    x.run, x.clock = run, clock
    run(20)
    assert x.pos[0] == 1
    return x


def rows(x):
    p = os.path.join(str(x.dir), "blind_sales.csv")
    return [r["what"] for r in csv.DictReader(open(p, encoding="utf-8"))] if os.path.exists(p) else []


def test_on_all_prices_refused_sells_once_after_5_minutes(b):
    b.pushed = False
    assert lc.BLIND_S == 300 and 299 <= b.run(600) <= 302 and b.pos[0] == 0
    b.pos[0] = 0
    lot = b.st["legs"]["ORB"]
    assert lot["broker_closed"]["ok"] and rows(b) == ["sold"]
    for _ in range(100):                                          # nobody sells it again, prices back or not
        b.now[0] += timedelta(seconds=2)
        lc.blind_sale(b.st, b.cfg, b.now[0], b.a, log=Q, clock=b.clock)
        qe._stop_watch_step(b.st, b.cfg, b.now[0], log=Q)
    qe._reduce_lot(dict(b.st, _px_source="t"), dict(qe.DEFAULT_CONFIG), "ORB", 1, None, 599.0, 0.0, "signal exit", None,
                   log=Q, nowdt=b.now[0])
    assert [o[1] for o in b.sent] == ["BUY", "SELL"] and b.pos[0] == 0
    assert len([m for _p, m in b.notes if "without prices" in m]) <= 1, b.notes


def test_off_only_writes_it_down_and_the_stop_goes_when_prices_return(b):
    b.cfg["live"]["sell_blind_s"] = 0
    b.pushed = False
    assert b.run(330) == 330 and b.pos[0] == 1 and rows(b) == ["would have sold"]
    b.pushed, b.px = True, 597.0
    assert b.run(30) <= 3 and b.pos[0] == 0 and [o[1] for o in b.sent] == ["BUY", "SELL"]


def test_own_request_or_short_gaps_never_sell(b):
    b.pushed = False
    b.reply = lambda: {"price": 600.0, "last_trade_time": b.clock() * 1000}
    assert b.run(700) == 700
    b.reply = lambda: (_ for _ in ()).throw(TimeoutError("x"))
    for _ in range(5):
        b.pushed = False
        b.run(290)
        b.pushed = True
        b.run(2)
    assert b.pos[0] == 1 and rows(b) == []


def test_halt_sends_nothing_and_a_late_but_moving_price_sells(b):
    b.pushed = False
    last = b.clock()
    b.reply = lambda: {"price": 600.0, "last_trade_time": last * 1000}
    assert b.run(400) == 400 and rows(b) == ["halted, nothing sent"]
    assert [p for p, m in b.notes if "does not trade" in m] == ["urgent"]
    b.reply = lambda: {"price": 600.0, "last_trade_time": (b.clock() - 900) * 1000}      # trades again, 15 minutes late
    assert b.run(20) < 20 and b.pos[0] == 0 and [o[1] for o in b.sent] == ["BUY", "SELL"]


def test_a_halt_ends_when_webull_stops_answering(b):
    b.pushed = False
    last = b.clock()
    b.reply = lambda: {"price": 600.0, "last_trade_time": last * 1000}
    assert b.run(330) == 330 and rows(b) == ["halted, nothing sent"]

    def silent():
        raise TimeoutError("no answer")
    b.reply = silent
    assert 50 <= b.run(300) <= 70 and b.pos[0] == 0 and [o[1] for o in b.sent] == ["BUY", "SELL"]


def test_a_halt_that_begins_in_the_blind_minutes_gets_no_order(b):
    """Webull's last trade moved for 2 minutes, then no more: at 5 minutes that is a halt, not a blind sale."""
    b.pushed, t0 = False, b.clock()
    b.reply = lambda: {"price": 600.0, "last_trade_time": (min(b.clock(), t0 + 120) - 900) * 1000}
    assert b.run(500) == 500 and rows(b) == ["halted, nothing sent"] and [o[1] for o in b.sent] == ["BUY"]


@pytest.mark.parametrize("quiet", [35, 45, 55])
@pytest.mark.parametrize("stuck", [100, 200])
def test_a_halt_is_seen_before_the_minutes_are_over(b, stuck, quiet):
    """S7, F6: a halt inside the 5 minutes, and Webull silent just before they end: no order until it has been
    silent for SILENT_S."""
    b.pushed, t0 = False, b.clock()

    def reply():
        if b.clock() >= t0 + lc.BLIND_S - quiet:
            raise TimeoutError("x")
        return {"price": 600.0, "last_trade_time": (min(b.clock(), t0 + lc.BLIND_S - stuck) - 900) * 1000}
    b.reply = reply
    sold = b.run(460)
    assert b.pos[0] == 0 and sold >= lc.BLIND_S - quiet + lc.SILENT_S - 3, sold
    assert rows(b)[0] == "halted, nothing sent" and [o[1] for o in b.sent] == ["BUY", "SELL"]


def test_a_restart_starts_the_minutes_again(b):
    b.pushed = False
    b.run(290)
    lc._MEM["sighted"] = None
    assert 299 <= b.run(600) <= 302


@pytest.mark.parametrize("what", ["unanswered", "kill", "unconfirmed", "before the open"])
def test_never_beside_another_order_or_outside_the_session(b, what, monkeypatch):
    b.pushed = False
    if what == "unanswered":
        monkeypatch.setattr(b.a, "_unanswered_orders", lambda s: ["x"])
    elif what == "kill":
        monkeypatch.setattr(lc, "kill_open", lambda kb: "open")
    elif what == "unconfirmed":
        monkeypatch.setattr(qe, "_resting_entry_confirmed", lambda *a, **kw: (False, "no answer"))
    else:
        monkeypatch.setattr(lc, "_in_session", lambda n: False)
    if what == "unanswered":                     # not by the blind sale: the closer, after two looks at the account
        assert 310 <= b.run(390) < 350 and b.pos[0] == 0 and [o[1] for o in b.sent] == ["BUY", "SELL"]
        return
    assert b.run(390) == 390 and b.pos[0] == 1


def test_a_refused_sale_goes_through_the_queue_once(b):
    b.pushed, b.refuse[0] = False, 400
    b.run(315)
    assert b.pos[0] == 1 and b.st["_broker_resend"]
    b.refuse[0] = None
    b.run(120)
    assert b.pos[0] == 0 and [o[1] for o in b.sent] == ["BUY", "SELL"]


def test_rehearsal_writes_down_and_sends_nothing(b):
    b.a._held_legs = lambda s: {}
    b.a._unanswered_orders = lambda s: []
    os.remove(b.a._arm_file())
    assert b.a.effective_mode()[0] == "OFF"
    b.pushed = False
    n = len(b.sent)
    b.run(440)
    assert len(b.sent) == n and rows(b) == ["would have sold"]


@pytest.mark.parametrize("v, ok", [(0, True), (300, True), (60, False), (True, False), ("300", False)])
def test_start_guard(v, ok):
    bad = [x for x in lc.size_refusals({"live": {"sell_blind_s": v}}) if "sell_blind_s" in x]
    assert (bad == []) is ok
