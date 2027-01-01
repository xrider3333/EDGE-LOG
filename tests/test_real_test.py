"""Board 460: the real 1-share test (api/real_test.py) against a real LIVE OrderAdapter with a fake
Webull client (tests/test_webull_arm_live_e2e.py's wiring). No network, no key, no order."""
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from test_webull_arm_live_e2e import _live_cfg, _wire  # noqa: E402  (sets sys.path)

from api import live_copy as lc
from api import qqq_exec as qe
from api import real_test as rt
from api import webull_orders as WO

NY = ZoneInfo("America/New_York")
T0 = datetime(2026, 11, 18, 10, 0, 30, tzinfo=NY)            # a Wednesday, 30 s after a bar's close
CFG = {"live": {}, "session": {"flat_by": "15:59"}}


class W:
    """One run: clock, account and Webull's answers."""


@pytest.fixture
def w(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_QQQ_ROLE", "live_copy")
    cfg = _live_cfg(tmp_path)
    cfg["rails"]["live_legs"] = ["REALTEST"]
    cfg["rails"]["max_shares_per_leg"] = cfg["rails"]["max_total_position_shares"] = 1
    x = W()
    x.threads = []
    monkeypatch.setattr(rt, "_spawn", x.threads.append)
    x.adapter, x.client = _wire(tmp_path, monkeypatch, cfg)
    x.now, x.held, x.notes, x.saved = [T0], [0.0], [], []
    monkeypatch.setattr(qe.time, "time", lambda: x.now[0].timestamp())
    monkeypatch.setattr(qe, "_now_et", lambda: x.now[0])
    monkeypatch.setattr(WO, "_now_ny", lambda: x.now[0])
    monkeypatch.setattr(WO.OrderAdapter, "_equity_today", {"day": "2026-11-18", "equity": 5000.0},
                        raising=False)
    monkeypatch.setattr(qe, "OUT_DIR", str(tmp_path))
    monkeypatch.setattr(qe, "save_state", lambda s, **k: x.saved.append(json.loads(json.dumps(s))) or True)
    monkeypatch.setattr(qe, "_positions_with_timeout", lambda a, log=print: {
        "broker": None if x.held[0] is None else {"QQQ": x.held[0]}})
    stream = type("S", (), {"is_fresh": lambda s: True, "last_trade": lambda s: {"price": 600.0}})()
    monkeypatch.setattr(qe, "_qqq_stream_instance", lambda: stream)
    monkeypatch.setattr(lc, "_tell", lambda st, key, problem, prio, log: x.notes.append((key, prio)))

    def fill(adapter, sid, account_id=None, log=print, outcome=None):
        if x.answer[0] is None:
            return None, "no answer"
        for coid, part in list(adapter._parts().items()):
            if part.get("leg") == "REALTEST" and coid in adapter._unanswered_orders(adapter._state):
                adapter.apply_order_outcome(coid, "FILLED", part["qty"])
        x.held[0] = float(rt._booked(adapter))
        return x.answer[0], None
    x.answer = [600.0]
    monkeypatch.setattr(qe, "_query_broker_fill", fill)
    x.state = {"legs": {}, "events": [], "equity": {
        "first_net_liq_today": 5000.0, "net_liq": 5000.0, "buying_power": 10000.0,
        "day": "2026-11-18", "_epoch": T0.timestamp()}}
    x.file = tmp_path / "REAL_TEST"
    x.file.write_text("2026-11-18")
    x.orders = lambda: x.client.order_v3.place_order.call_count
    x.lines, x.fresh_balance = [], False

    def go(sec=5, n=1, kill=False):
        for _ in range(n):
            if x.fresh_balance:                                 # the program reads it every 60 s
                x.state["equity"]["_epoch"] = x.now[0].timestamp()
            rt.step(x.state, CFG, x.now[0], kill=kill, log=x.lines.append)
            x.now[0] += timedelta(seconds=sec)
    x.go = go
    x.phase = lambda: (x.state.get("real_test") or {}).get("phase")
    return x


def test_buys_one_sells_one_and_reads_zero(w):
    w.fresh_balance = True
    w.go()
    assert w.orders() == 1 and w.phase() == "opening", w.lines
    assert w.saved[0]["real_test"]["phase"] == "opening"
    w.go(n=300)                                                 # long, then short, then nothing more
    assert w.phase() == "done" and w.orders() == 4, w.lines
    assert w.held[0] == 0 and w.notes == [("test_done_long", "default"), ("test_done_short", "default")]
    sides = [c.args[1][0]["side"] for c in w.client.order_v3.place_order.call_args_list]
    assert sides == ["BUY", "SELL", "SHORT", "BUY"]


def test_no_short_unless_the_long_part_was_clean(w):
    w.answer[0] = None
    w.state["real_test"] = {"day": "2026-11-18", "part": "long", "phase": "done", "ended": 0,
                            "result": "no share was opened"}
    w.go(n=300)
    assert w.orders() == 0


def test_no_file_other_day_or_paper_program_does_nothing(w, monkeypatch):
    w.file.write_text("2026-11-17")
    w.go(n=3)
    w.file.write_text("2026-11-18")
    monkeypatch.delenv("EDGELOG_QQQ_ROLE")
    w.go(n=3)
    assert w.orders() == 0 and "real_test" not in w.state


@pytest.mark.parametrize("how", ["held", "unread", "no_equity", "old_balance", "small_power", "legs", "unarmed"])
def test_no_buy_unless_everything_is_there(w, how, tmp_path):
    if how == "held":
        w.held[0] = 3.0
    elif how == "unread":
        w.held[0] = None
    elif how == "no_equity":
        w.state["equity"]["day"] = "2026-11-17"
    elif how == "old_balance":
        w.state["equity"]["_epoch"] -= 600
    elif how == "small_power":
        w.state["equity"]["buying_power"] = 100.0
    elif how == "legs":
        w.adapter.cfg["rails"]["live_legs"] = ["ORB"]
    else:
        import os
        os.remove(w.adapter.cfg["arm_live_file"])
    w.go(n=5)
    assert w.orders() == 0


def test_restart_after_the_save_never_buys_again(w):
    w.state["real_test"] = {"day": "2026-11-18", "part": "long", "phase": "opening", "open_id": "qxREALTEST261118LO",
                            "at": T0.timestamp(), "sales": 0}
    w.answer[0] = None
    w.go(n=40)
    assert w.orders() == 0 and w.phase() == "done"


def test_a_share_the_owner_sold_is_not_sold_again(w):
    w.go(n=3)
    assert w.phase() == "held"
    w.held[0] = 0.0
    w.go(n=46)
    assert w.orders() == 1 and w.phase() == "done" and rt._booked(w.adapter) == 0


def test_kill_leaves_the_share_to_the_kill_sale(w):
    w.go(n=3)
    w.go(n=20, kill=True)
    assert w.orders() == 1 and w.phase() == "held"
    w.held[0] = 0.0
    w.go(n=24)
    assert w.orders() == 1 and w.phase() == "done" and w.state["real_test"]["result"].startswith("somebody")


def test_one_wrong_zero_does_not_lose_the_share(w):
    w.go(n=3)
    w.go(n=22)
    w.held[0], right = 0.0, w.held[0]
    w.go(n=3)                                                   # wrong for 15 s
    w.held[0] = right
    w.go(n=60)
    assert w.orders() == 2 and w.held[0] == 0 and w.notes[0] == ("test_done_long", "default"), w.lines


def test_errors_while_holding_ring(w, monkeypatch):
    w.go(n=3)
    monkeypatch.setattr(rt, "_manage", lambda *a: 1 / 0)
    w.go(n=1)
    assert w.notes == []
    monkeypatch.setattr(rt, "_manage", lambda *a: None)          # a pass that only waits forgets nothing
    w.go(n=3)
    monkeypatch.setattr(rt, "_manage", lambda *a: 1 / 0)
    w.go(n=1)
    assert set(w.notes) == {("test_error", "urgent")} and w.phase() == "held"


def test_orb_opens_nothing_on_the_test_day(w):
    ok = {"shares": {"ORB": 1}, "broker_open_resend_window_min": 1, **lc.LIMITS,
          "live": {"base_shares": {"ORB": 1}, "max_shares": {"ORB": 1}, "daily_loss_pct": 0, "weekly_loss_pct": 0}}
    assert lc.block_entries({}, ok, T0, log=w.lines.append) == lc.NOT_NAMED
    lc.entry_lost({}, [{"leg": "ORB", "event": "ENTRY"}], lc.NOT_NAMED, log=w.lines.append)
    assert w.notes == []


# -- how long until the account shows the share ---------------------------------------------------------
class Clock:
    def __init__(self):
        self.t = 50.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def test_count_delay_finds_the_first_answer_that_shows_it_and_keeps_the_limit():
    c, asked = Clock(), []

    def read():
        asked.append(c.t)
        c.t += 0.3
        if len(asked) == 2:
            raise TimeoutError("no answer")
        return 1.0 if c.t - 50.0 > 9 else 0.0
    seen, reads, failed = rt.count_delay(read, lambda q: q >= 1, 50.0, c, c.sleep)
    assert 8.4 <= seen <= 10.8 and failed == 1 and reads == len(asked)
    assert min(b - a for a, b in zip(asked, asked[1:])) >= 2.0
    assert rt.count_delay(lambda: 0.0, lambda q: q >= 1, c.t, c, c.sleep)[0] is None


def test_every_order_of_the_test_gets_one_line_and_no_order_waits_for_it(w, monkeypatch, tmp_path):
    import csv
    w.fresh_balance = True
    w.go(n=300)
    assert w.orders() == 4 and len(w.threads) == 4
    counts = iter([0.0, 1.0, 1.0, 0.0, 0.0, -1.0, -1.0, 0.0])
    monkeypatch.setattr(lc, "_read_account", lambda a: next(counts))
    monkeypatch.setattr(rt, "COUNT_EVERY_S", 0.0)
    monkeypatch.setattr(rt, "COUNT_FOR_S", 1e6)
    for work in w.threads:
        work()
    with open(tmp_path / "share_delay.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [(r["part"], r["order"], r["reads"]) for r in rows] == [
        ("long", "OPEN", "2"), ("long", "CLOSE", "2"), ("short", "OPEN", "2"), ("short", "CLOSE", "2")]
    assert all(float(r["seen_after_send_s"]) >= float(r["seen_after_answer_s"]) for r in rows)


def test_a_measuring_thread_that_fails_harms_nothing(w, monkeypatch):
    monkeypatch.setattr(rt, "_spawn", lambda work: (_ for _ in ()).throw(RuntimeError("no thread")))
    w.fresh_balance = True
    w.go(n=300)
    assert w.orders() == 4 and w.held[0] == 0 and w.phase() == "done"
