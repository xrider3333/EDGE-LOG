"""S7's points 2 and 3 (31 December): a real buy whose answer was lost and that Webull confirms later. Its share is
never left without a seller and its loss counts. Real gateway, real reconcile, made-up account, no network."""
import os
from datetime import timedelta

import pytest

from api import live_copy as lc, qqq_exec as qe
from test_live_copy_limits import CFG
from test_live_copy_kill import _lot, k, mirror  # noqa: F401

Q = lambda *a, **kw: None  # noqa: E731


class NotFound(Exception):
    http_status = 404


def _res(coid):
    return type("R", (), {"json": lambda s: {"orders": [{"client_order_id": coid, "status": "FILLED",
                                                         "filled_quantity": "1", "filled_price": "600.5"}]}})()


@pytest.fixture
def x(k, monkeypatch):  # noqa: F811
    monkeypatch.setattr(qe, "_record_trade", lambda *a, **kw: 0.0)
    k.t0, k.silent, k.lost = k.now[0], 0, True

    def place(acct, orders):
        o = orders[0]
        k.pos[0] += 1 if o["side"] == "BUY" else -1
        k.sent.append((o["side"], o["client_order_id"]))
        if o["side"] == "BUY" and k.lost:
            raise TimeoutError("read timed out")
        return _res(o["client_order_id"])

    def look(acct, coid, *a):
        if (k.now[0] - k.t0).total_seconds() < k.silent:
            raise TimeoutError("no answer")
        return _res(coid)
    k.c.order_v3.place_order.side_effect = place
    k.c.order_v3.get_order_detail.side_effect = look
    _lot(k)
    k.st["legs"]["ORB"]["entry_ref_time"] = (k.t0 - timedelta(seconds=306)).isoformat()
    return k


def ticks(x, seconds):
    for i in range(int(seconds / 5)):
        x.now[0] += timedelta(seconds=5)
        lc.watch_note(x.st, {"session": {"flat_by": "15:59"}}, x.now[0], log=Q, clock=lambda: x.now[0].timestamp())
        qe._maybe_resend_broker_orders(x.st, {"session": {}}, x.now[0], True, log=Q)
        qe._maybe_capture_broker_fills(x.st, {}, x.now[0], True, log=Q)
        if i % 6 == 0:
            x.st["_reconcile_due"], x.st["_last_broker_send_at"] = True, 0
            qe._maybe_run_broker_reconcile(x.st, {}, x.a, x.now[0], True, log=Q)


def leave(x):
    """The trade's own exit in the book."""
    x.st.update(_px_source="t")
    qe._reduce_lot(x.st, dict(qe.DEFAULT_CONFIG), "ORB", 1, None, 599.0, 0.0, "signal exit", None, log=Q, nowdt=x.now[0])
    x.st["legs"].pop("ORB", None)


def held(x):
    return x.a._held_legs(x.a._state)


def test_confirmed_before_the_exit_its_loss_counts(x):
    x.silent = 60
    mirror(x, "OPEN"); ticks(x, 145)
    row = [r for r in lc._rows() if r["intent"] == "OPEN"]
    assert [(r["ok"], r["broker_fill_px"]) for r in row] == [("True", "600.5")]
    leave(x); ticks(x, 60)
    assert x.pos[0] == 0 and [s for s, _ in x.sent] == ["BUY", "SELL"]
    assert lc.realized("2026-01-01", ("LIVE",))[1] == 1 and lc.result_block(x.st, x.a, log=Q) is None


def test_confirmed_after_the_exit_is_sold_once_and_counts(x):
    x.silent = 300
    mirror(x, "OPEN"); ticks(x, 145); leave(x)
    assert x.pos[0] == 0 and [s for s, _ in x.sent] == ["BUY", "SELL"]   # the share is ours by the count: its exit sells
    ticks(x, 60)
    assert lc.block_entries(x.st, CFG, x.now[0], log=Q)
    ticks(x, 500)
    assert x.pos[0] == 0 and [s for s, _ in x.sent] == ["BUY", "SELL"] and held(x) == {}
    assert lc.realized("2026-01-01", ("LIVE",))[1] == 1
    said = [m for p, m in x.notes if p == "urgent" and "no clear answer" in m]
    assert len(said) == 1 and not any("sell any" in m or "landed at Webull after" in m for _p, m in x.notes)


def test_sold_by_hand_meanwhile_is_not_sold_again(x):
    x.silent = 300
    mirror(x, "OPEN"); ticks(x, 145)
    x.pos[0] = 0
    ticks(x, 60)
    assert x.st["_share_gone"]
    leave(x); ticks(x, 900)
    assert x.pos[0] == 0 and [s for s, _ in x.sent] == ["BUY"] and x.st["_share_gone"]   # unclear until the close
    assert lc.block_entries(x.st, CFG, x.now[0], log=Q)
    x.now[0] += timedelta(days=1)
    ticks(x, 120)
    assert x.pos[0] == 0 and [s for s, _ in x.sent] == ["BUY"] and held(x) == {} and "_share_gone" not in x.st


def test_an_unreadable_account_holds_the_sale_up_for_a_minute_only(x):
    x.silent = 300
    mirror(x, "OPEN"); ticks(x, 145); leave(x)
    x.unread = True
    ticks(x, 260)
    assert x.pos[0] == 0 and [s for s, _ in x.sent] == ["BUY", "SELL"]


def test_a_refused_sale_goes_through_the_queue_once(x):
    x.silent = 300
    mirror(x, "OPEN"); ticks(x, 145)
    place = x.c.order_v3.place_order.side_effect
    n = [0]

    def refuse(acct, orders):
        n[0] += 1
        if n[0] <= 3:
            raise type("R", (Exception,), {"http_status": 400})("HTTP Status: 400")
        return place(acct, orders)
    x.c.order_v3.place_order.side_effect = refuse
    leave(x); ticks(x, 400)
    assert x.pos[0] == 0 and [s for s, _ in x.sent] == ["BUY", "SELL"] and n[0] == 4


def test_a_row_that_was_never_written_is_added(x):
    x.lost = False
    mirror(x, "OPEN")
    os.remove(qe.BROKER_ORDERS_CSV)
    x.st.pop("_settled_rows", None)
    ticks(x, 10)
    assert [(r["intent"], r["ok"], r["mode"]) for r in lc._rows()] == [("OPEN", "True", "LIVE")]


def test_the_paper_program_keeps_its_note(x, monkeypatch):
    assert lc.orphan_sold_here("ORB", x.now[0]) and not lc.orphan_sold_here("NOISE", x.now[0])
    assert not lc.orphan_sold_here("ORB", x.now[0].replace(hour=16, minute=30))
    monkeypatch.delenv("EDGELOG_QQQ_ROLE")
    assert not lc.orphan_sold_here("ORB", x.now[0])


# -- a SALE whose answer was lost (S7's probes 17 and 18) ----------------------------------------------
class _Now:
    """threading.Thread that runs at once: the look at an order is part of the tick here."""

    def __init__(self, target, **_kw):
        self.start = target


def unclear_sale(x, monkeypatch, silent_s):
    """Trade 1 is bought; its sale lands, the answer is lost and the lookups fail for silent_s."""
    monkeypatch.setattr(lc, "threading", type("T", (), {"Thread": _Now}))
    x.lost = False
    mirror(x, "OPEN"); ticks(x, 145)
    place, look, t = x.c.order_v3.place_order.side_effect, x.c.order_v3.get_order_detail.side_effect, x.now[0]

    def lost(acct, orders):
        place(acct, orders)
        raise TimeoutError("read timed out")

    def late(acct, coid, *a):
        if (x.now[0] - t).total_seconds() < silent_s:
            raise TimeoutError("no answer")
        return look(acct, coid, *a)
    x.c.order_v3.place_order.side_effect, x.c.order_v3.get_order_detail.side_effect = lost, late
    leave(x); ticks(x, 15)
    x.c.order_v3.place_order.side_effect = place


@pytest.mark.parametrize("silent_s", [30, 90, 400])
def test_an_unclear_sale_ends_final_and_its_loss_counts(x, monkeypatch, silent_s):
    unclear_sale(x, monkeypatch, silent_s)
    ticks(x, 900)
    assert x.pos[0] == 0 and held(x) == {} and [s for s, _ in x.sent] == ["BUY", "SELL"]
    assert x.a._unanswered_orders(x.a._state) == []
    assert [(r["intent"], r["ok"], r["broker_fill_px"]) for r in lc._rows() if r["ok"] == "True"] == [
        ("OPEN", "True", "600.5"), ("CLOSE", "True", "600.5")]
    assert lc.realized("2026-01-01", ("LIVE",)) == (0.0, 1, True) and lc.result_block(x.st, x.a, log=Q) is None


def test_kill_sells_the_next_trade_after_an_unclear_sale(x, monkeypatch, tmp_path):
    unclear_sale(x, monkeypatch, 90)
    ticks(x, 1800)
    tid = "ORB_1-20261118T160000Z-L"
    _lot(x)
    x.st["legs"]["ORB"]["trade_id"] = tid
    qe._mirror_to_broker(x.st, leg="ORB", side="long", shares=1, shadow_px=600.0, intent="OPEN", ts="x", trade_id=tid,
                         nowdt=x.now[0], log=Q)
    ticks(x, 60)
    assert x.pos[0] == 1
    kf = tmp_path / "BK"
    kf.write_text("")
    for _ in range(12):
        x.now[0] += timedelta(seconds=5)
        qe.kill_from_broker(x.st, {"kill_file": str(kf), "session": {"flat_by": "15:59"}}, x.now[0], log=Q)
    assert x.pos[0] == 0 and [s for s, _ in x.sent] == ["BUY", "SELL", "BUY", "SELL"]


def test_kill_asks_about_an_open_order_itself(x, monkeypatch, tmp_path):
    """KILL right after an unclear sale: the queue's looks stand still, so KILL asks itself."""
    unclear_sale(x, monkeypatch, 60)
    kf = tmp_path / "BK"
    kf.write_text("")
    for _ in range(40):
        x.now[0] += timedelta(seconds=5)
        qe.kill_from_broker(x.st, {"kill_file": str(kf), "session": {"flat_by": "15:59"}}, x.now[0], log=Q)
    assert x.a._unanswered_orders(x.a._state) == [] and x.pos[0] == 0 and [s for s, _ in x.sent] == ["BUY", "SELL"]


def test_an_accepted_order_that_nobody_followed_up_is_asked_again(x, monkeypatch):
    """The fill look gave up and the record has no final answer: asked again after ten seconds."""
    monkeypatch.setattr(lc, "threading", type("T", (), {"Thread": _Now}))
    x.lost = False
    mirror(x, "OPEN")
    part = next(iter(x.a._state["order_parts"].values()))
    part.pop("final_status", None)
    x.st["_broker_fill_capture"] = {}
    asks = []
    look = x.a._lookup_order
    monkeypatch.setattr(x.a, "_lookup_order", lambda *a, **kw: asks.append(x.now[0]) or look(*a, **kw))
    for _ in range(40):
        x.now[0] += timedelta(seconds=5)
        lc.late_answers(x.st, x.a, log=Q, clock=lambda: x.now[0].timestamp())
    assert len(asks) == 1 and (asks[0] - x.t0).total_seconds() == 10 and part["final_status"] == "FILLED"


def test_an_accepted_sale_that_died_is_sold_again_without_a_note_to_sell_by_hand(x, monkeypatch):
    monkeypatch.setattr(lc, "threading", type("T", (), {"Thread": _Now}))
    x.lost = False
    mirror(x, "OPEN"); ticks(x, 145)
    place, look = x.c.order_v3.place_order.side_effect, x.c.order_v3.get_order_detail.side_effect
    dead = []

    def dies(acct, orders):
        coid = orders[0]["client_order_id"]
        if dead:
            return place(acct, orders)
        dead.append(coid)
        return type("R", (), {"json": lambda s: {"orders": [{"client_order_id": coid, "status": "SUBMITTED"}]}})()

    def tell(acct, coid, *a):
        if coid in dead:
            return type("R", (), {"json": lambda s: {"orders": [{"client_order_id": coid, "status": "REJECTED",
                                                                 "filled_quantity": "0"}]}})()
        return look(acct, coid, *a)
    x.c.order_v3.place_order.side_effect, x.c.order_v3.get_order_detail.side_effect = dies, tell
    leave(x)
    x.st["_broker_fill_capture"], x.st["_broker_close_ctx"] = {}, {}          # nobody follows it up
    ticks(x, 600)
    assert x.pos[0] == 0 and held(x) == {} and [s for s, _ in x.sent] == ["BUY", "SELL"]
    assert not any("sell them by hand" in m or "nobody will sell" in m for _p, m in x.notes)
