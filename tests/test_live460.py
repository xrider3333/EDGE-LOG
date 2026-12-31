"""Board 460 (2026-12-31): the stop watch with real money and the far-fill alert.

A real LIVE OrderAdapter with a fake Webull client (tests/test_webull_arm_live_e2e.py's wiring);
no network, no key, every path under tmp_path."""
import os
from datetime import datetime
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest

from test_webull_arm_live_e2e import LEG, _held, _live_cfg, _send, _wire  # noqa: E402  (sets sys.path)

from api import order_speed
from api import qqq_exec as qe
from api import webull_orders as WO

NOOP = lambda *a, **k: None  # noqa: E731
NY = ZoneInfo("America/New_York")
TID = "ORB_1-20261118T143500Z-L"
NOW = datetime(2026, 11, 18, 10, 1, 0)                  # a Wednesday, in session
BAR = datetime(2026, 11, 18, 9, 35, tzinfo=NY)
T = datetime(2026, 11, 18, 10, 1, 0, tzinfo=NY).timestamp()


def _cfg(on, **live):
    return {"live": dict(live, stop_watch=on), "session": {"flat_by": "15:59"},
            "orb_resting": {"mode": "off"}}


@pytest.fixture
def live(tmp_path, monkeypatch, request):
    """ORB long 3 shares held with real money, stop 498.00, and an empty watch."""
    cfg = _live_cfg(tmp_path)
    adapter, client = _wire(tmp_path, monkeypatch, cfg)
    monkeypatch.setattr(WO.OrderAdapter, "_equity_today",
                        {"day": WO._now_ny().strftime("%Y-%m-%d"), "equity": 5000.0}, raising=False)
    state = {"legs": {}, "events": [], "equity": {
        "first_net_liq_today": 5000.0, "net_liq": 5000.0, "buying_power": 10000.0,
        "day": qe._now_et().strftime("%Y-%m-%d")}}
    _send(state, "OPEN", TID)
    assert client.order_v3.place_order.call_count == 1
    if getattr(request, "param", "filled") == "filled":
        for coid, part in list(adapter._parts().items()):
            adapter.apply_order_outcome(coid, "FILLED", part["qty"])
    state["legs"][LEG] = {"leg": LEG, "trade_id": TID, "side": "long", "shares_total": 3,
                          "shares_remaining": 3, "entry_ts": "x", "entry_px": 500.0,
                          "entry_stop_px": 498.0, "entry_ref_time": BAR.isoformat()}
    watch = order_speed.StopWatch(clock=lambda: T)
    monkeypatch.setattr(qe, "_STOP_WATCH", watch)
    monkeypatch.setattr(qe, "_say", NOOP)

    class L:
        pass
    x = L()
    x.cfg, x.adapter, x.client, x.state, x.watch = cfg, adapter, client, state, watch
    x.path = str(tmp_path / "state.LIVE.json")
    x.orders = lambda: client.order_v3.place_order.call_count
    x.arm = lambda c: qe._stop_watch_arm(state, c, NOW, True)
    x.touch = lambda: watch.on_print(497.98, T, 497.97, 497.99, T)
    x.step = lambda c: qe._stop_watch_step(state, c, NOW, log=NOOP)
    return x


def test_a_touched_stop_sells_real_shares_once(live):
    c = _cfg(True)
    live.arm(c)
    assert set(live.watch.armed()) == {LEG}
    assert live.touch() == [LEG]
    live.step(c)
    assert live.orders() == 2, "one sell"
    assert _held(live.path).get(LEG) == 0
    assert live.state["legs"][LEG]["broker_closed"]["ok"] is True
    live.arm(c)
    live.touch()
    live.step(c)
    assert live.orders() == 2, "never a second one"
    assert live.state["legs"][LEG]["shares_remaining"] == 3, "the book waits for the engine's exit"


@pytest.mark.parametrize("value", [False, None, "true", "yes", 1])
def test_only_a_real_true_turns_it_on(live, value):
    c = _cfg(value)
    live.arm(c)
    assert live.watch.armed() == {}
    # and a touch collected before the switch went off sends nothing either
    live.arm(_cfg(True))
    live.touch()
    live.step(c)
    assert live.orders() == 1 and "broker_closed" not in live.state["legs"][LEG]


def test_the_default_is_off():
    assert qe.DEFAULT_CONFIG["live"]["stop_watch"] is False
    assert qe._live_cfg({})["stop_watch"] is False


def test_a_strategy_that_is_not_named_is_never_touched(live):
    live.adapter.cfg["rails"]["live_legs"] = ["NOISE"]
    c = _cfg(True)
    live.arm(c)
    assert live.watch.armed() == {}
    live.watch.arm([order_speed.watch_item(LEG, live.state["legs"][LEG])])
    live.touch()
    live.step(c)
    assert live.orders() == 1


def test_the_stop_still_sells_after_the_arm_file_is_removed(live):
    os.remove(live.cfg["arm_live_file"])
    assert live.adapter.effective_mode()[1].startswith("CLOSE-ONLY")
    c = _cfg(True)
    live.arm(c)
    live.touch()
    live.step(c)
    assert live.orders() == 2 and _held(live.path).get(LEG) == 0


def _answer(live, status, filled):
    """Webull's own record of every order from now on."""
    def detail(_acct, coid):
        r = MagicMock()
        r.status_code = 200
        r.json.return_value = {"client_order_id": coid, "orders": [{
            "client_order_id": coid, "status": status, "filled_quantity": str(filled),
            "total_quantity": "3", "filled_price": "498.0" if filled else None, "symbol": "QQQ"}]}
        return r
    live.client.order_v3.get_order_detail.side_effect = detail


@pytest.mark.parametrize("live", ["accepted only"], indirect=True)
@pytest.mark.parametrize("answer", ["REJECTED", "FILLED"])
def test_an_entry_without_a_final_answer_is_never_sold(live, monkeypatch, answer):
    """S7, 2026-12-31: entry accepted, the stop touched, then the entry REJECTED: 3 shares never
    bought were sold."""
    clock = [T]
    monkeypatch.setattr(live.watch, "_clock", lambda: clock[0])
    c = _cfg(True)
    live.arm(c)
    assert live.touch() == [LEG]
    live.step(c)
    assert live.orders() == 1 and "broker_closed" not in live.state["legs"][LEG]
    clock[0] = T + order_speed.COOLDOWN_S + 1            # a second touch, still no answer
    live.arm(c)
    assert live.watch.on_print(497.98, clock[0], 497.97, 497.99, clock[0]) == [LEG]
    live.step(c)
    assert live.orders() == 1
    said = [x for x in live.state["events"] if x["kind"] == "stop_watch"]
    assert len(said) == 1 and said[0]["text"].startswith(LEG)
    _answer(live, answer, 3 if answer == "FILLED" else 0)
    _pump(live)
    clock[0] = T + 2 * (order_speed.COOLDOWN_S + 1)
    live.arm(c)
    assert live.watch.on_print(497.98, clock[0], 497.97, 497.99, clock[0]) == [LEG]
    live.step(c)
    assert live.orders() == (2 if answer == "FILLED" else 1)
    assert _held(live.path).get(LEG) == 0


def _pump(live, n=1, back=9):
    """n rounds of the book's own re-send and fill reading, `back` s later each."""
    for _ in range(n):
        for q in ("_broker_fill_capture", "_broker_resend"):
            for it in (live.state.get(q) or {}).values():
                for k in ("first_at", "last_at"):
                    if it.get(k):
                        it[k] -= back if q == "_broker_fill_capture" else 90
        qe._order_lookup_timeout_at["t"] = 0.0
        qe._maybe_resend_broker_orders(live.state, _cfg(True), NOW, True, log=NOOP)
        qe._maybe_capture_broker_fills(live.state, _cfg(True), NOW, True, log=NOOP)


@pytest.mark.parametrize("how", ["stop watch", "engine exit"])
@pytest.mark.parametrize("armed", [True, False])
def test_a_sell_rejected_after_it_was_accepted_goes_out_once_more(live, armed, how):
    """S7, 2026-12-31: with the arm file gone the mode fell to OFF at the acceptance; the later
    rejection was never read and 3 real shares stayed without a stop or a note."""
    _answer(live, "FILLED", 3)
    _pump(live)                                          # the entry's own fill
    if not armed:
        os.remove(live.cfg["arm_live_file"])
    if how == "stop watch":
        live.arm(_cfg(True))
        live.touch()
        live.step(_cfg(True))
    else:
        _send(live.state, "CLOSE", TID)
    assert live.orders() == 2 and _held(live.path).get(LEG) == 0
    assert live.adapter.effective_mode()[0] == WO.MODE_LIVE, "no final answer yet"
    _answer(live, "REJECTED", 0)
    _pump(live)
    assert _held(live.path).get(LEG) == 3, "the books hold the shares again"
    _answer(live, "FILLED", 3)
    _pump(live, 4)
    assert live.orders() == 3 and _held(live.path).get(LEG) == 0, "exactly one more sell"
    assert live.adapter.effective_mode()[0] == (WO.MODE_LIVE if armed else WO.MODE_OFF)


def test_no_new_entry_while_an_order_waits_for_its_answer(live):
    _answer(live, "FILLED", 3)
    _pump(live)
    os.remove(live.cfg["arm_live_file"])
    _send(live.state, "CLOSE", TID)
    n = live.orders()
    _send(live.state, "OPEN", "ORB_1-20261118T150000Z-L")
    assert live.orders() == n and live.adapter.effective_mode()[1].startswith("CLOSE-ONLY")


def test_unanswered_orders_reads_the_parts():
    f = WO.OrderAdapter._unanswered_orders
    parts = {"ok": {"booked": 3, "final_status": "FILLED"}, "acked": {"booked": 3},
             "unknown": {"pending": True}, "refused": {"booked": 0, "pending": False},
             "resting": {"resting": True, "pending": True}}
    assert f({"order_parts": parts}) == ["acked", "unknown"]
    assert f({}) == [] and f(None) == ["unreadable"]


def test_legs_by_mode(live):
    f = qe._stop_watch_legs
    assert f(live.adapter, {}, WO.MODE_PAPER) == qe.STOP_WATCH_LEGS
    assert f(live.adapter, _cfg(True), WO.MODE_LIVE) == (LEG,)
    assert f(live.adapter, {}, WO.MODE_LIVE) == ()
    assert f(live.adapter, _cfg(True), WO.MODE_OFF) == ()


# -- the far-fill alert ---------------------------------------------------------------------------

@pytest.fixture
def notes(tmp_path, monkeypatch):
    monkeypatch.setattr(qe, "CONFIG_PATH", str(tmp_path / "none.json"))
    monkeypatch.setattr(qe, "_now_et", lambda: NOW)
    monkeypatch.setattr(qe, "_order_times_for", lambda item: {})
    monkeypatch.setattr(qe, "_update_broker_order_row", lambda *a, **k: True)
    out = []
    monkeypatch.setattr(qe, "_say", lambda state, key, pid, note, log=print: out.append((key, pid, note)))
    return out


def _done(px, side="long", intent="OPEN", live=True, ref=500.0, lines=None):
    item = {"leg": "ORB", "intent": intent, "side": side, "shadow_px": ref, "signal_id": "s"}
    if live:
        item["live"] = True
    qe._finish_fill_capture(item, px, None, log=(lines.append if lines is not None else NOOP), state={})


@pytest.mark.parametrize("side,intent,px", [
    ("long", "OPEN", 500.40), ("long", "CLOSE", 499.60),
    ("short", "OPEN", 499.60), ("short", "CLOSE", 500.40)])
def test_a_far_real_fill_sends_one_note(notes, side, intent, px):
    _done(px, side, intent)
    assert len(notes) == 1
    key, day, note = notes[0]
    assert key == f"far_fill:ORB:{intent}" and day == "2026-11-18"
    assert "CHECK NOW" in note["title"] and "40 cents" in note["message"]
    assert note["priority"] == "high"


@pytest.mark.parametrize("px", [500.25, 500.10, 500.0, 499.0])
def test_a_near_or_better_fill_says_nothing(notes, px):
    _done(px)
    assert notes == []


def test_paper_only_writes_a_log_line(notes):
    lines = []
    _done(500.40, live=False, lines=lines)
    assert notes == [] and any("FAR FILL paper" in x for x in lines)


def test_the_job_knows_it_was_real_money(tmp_path, monkeypatch, live):
    jobs = live.state.get("_broker_fill_capture") or {}
    assert jobs[f"{LEG}:OPEN"]["live"] is True
    st = {}
    qe._queue_broker_fill_capture(st, leg="ORB", intent="OPEN", signal_id="a", account_id="b",
                                  shadow_px=1.0, log=NOOP)
    assert "live" not in st["_broker_fill_capture"]["ORB:OPEN"], "paper jobs keep their shape"


def test_a_missing_price_never_raises(notes):
    for bad in (None, "", "x", float("nan")):
        qe._far_fill_alert({}, leg="ORB", intent="OPEN", side="long", fill_px=bad, ref_px=500.0,
                           live=True, log=NOOP)
    qe._far_fill_alert(None, leg=None, intent=None, side=None, fill_px=1, ref_px=1, live=True, log=NOOP)
    assert notes == []
