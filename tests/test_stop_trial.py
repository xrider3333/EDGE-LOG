"""STOPTEST (board 460): the one paper share that proves the stop watch, through whole ticks.
Harness: tests/test_qqq_exec_combined_orders.py's Env (real PAPER adapter, FakeAccount, fake wall
clock). No network, no key."""
import datetime as dt
import os
from types import SimpleNamespace

import pytest

import test_qqq_exec_combined_orders as C
from test_qqq_exec_combined_orders import DAY, _fresh_tick_budget, at, ds, env  # noqa: F401

from api import qqq_exec as qe
from api import stop_trial as ST


@pytest.fixture
def e(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(qe, "_qqq_stream_instance", lambda: SimpleNamespace(is_fresh=lambda: True))
    monkeypatch.setattr(qe._STOP_WATCH, "_clock", lambda: env.wall[0])
    monkeypatch.setattr(qe._STOP_WATCH, "on_hit", None)
    monkeypatch.setattr(qe, "_query_broker_fill", lambda ad, sid, account_id=None, log=None, outcome=None:
                        _ask(env, ad, sid, outcome))
    qe._STOP_WATCH.arm([])
    # one watch for the whole process, and every test here opens the same made-up trade id at the same
    # made-up second: the 5 s rest after a touch (COOLDOWN_S) of the test before must not count here
    monkeypatch.setattr(qe._STOP_WATCH, "_cool", {})
    env.file = os.path.join(qe.OUT_DIR, "STOP_TRIAL")
    _start(env)
    yield env
    qe._STOP_WATCH.arm([])


def _ask(e, adapter, sid, outcome):
    """The real query without its worker thread."""
    from api import webull_orders as WO
    got = adapter.order_status(sid)
    if not got.get("ok"):
        return None, got.get("reason")
    f = WO.order_status_fields(got.get("response"), sid)
    res = adapter.apply_order_outcome(sid, f.get("status"), f.get("filled_quantity"))
    if isinstance(res, dict) and outcome is not None:
        outcome.update(res)
    return (float(f["filled_price"]), None) if f.get("status") == "FILLED" else (None, "not yet")


def _start(e, text=None):
    with open(e.file, "w", encoding="utf-8") as f:
        f.write(ds(DAY) if text is None else text)


def rows(e):
    return C._rows(os.path.join(qe.OUT_DIR, "stop_trial.csv"))


def open_one(e, h=11, m=0):
    """Opens at h:m:30 and is watched from the next tick on."""
    e.tick(at(DAY, h, m, 30))
    e.tick(at(DAY, h, m, 35))
    return e.state["stop_trial"]["lot"]


def touch(e, px):
    t = e.wall[0]
    return qe._STOP_WATCH.on_print(px, t, px - 0.01, px + 0.01, t)


def test_long_then_short_are_proven_and_it_ends_itself(e):
    lot = open_one(e)
    assert e.sent() == [("BUY", 1)] and (lot["entry_px"], lot["stop_px"]) == (700.0, 699.9)
    assert set(qe._STOP_WATCH.armed()) == {ST.LEG}
    e.at_wall(at(DAY, 11, 1, 0))
    assert touch(e, 699.95) == [], "above the stop"
    assert touch(e, 699.89) == [ST.LEG]
    e.fake.fill_px = 699.88
    e.tick(at(DAY, 11, 1, 0))
    assert e.sent() == [("BUY", 1), ("SELL", 1)] and e.fake.pos == 0
    e.tick(at(DAY, 11, 1, 5))
    assert rows(e)[0]["result"] == "PROVEN" and rows(e)[0]["exit_px"] == "699.88"
    # the short, one bar later
    e.fake.fill_px = 700.0
    lot = open_one(e, 11, 5)
    assert lot["side"] == "short" and lot["stop_px"] == 700.1
    e.at_wall(at(DAY, 11, 6, 0))
    assert touch(e, 700.12) == [ST.LEG]
    e.tick(at(DAY, 11, 6, 0))
    e.tick(at(DAY, 11, 6, 5))
    assert e.sent() == [("BUY", 1), ("SELL", 1), ("SHORT", 1), ("BUY", 1)] and e.fake.pos == 0
    assert [r["result"] for r in rows(e)] == ["PROVEN", "PROVEN"]
    # the look that nothing is left, then nothing ever again today
    e.tick(at(DAY, 11, 6, 40))
    t = e.state["stop_trial"]
    assert t["ended"] and t["clean"] and t["proven"] == ["long", "short"]
    e.tick(at(DAY, 11, 10, 30))
    assert len(e.fake.sent) == 4 and e.alarms() == []
    # nothing in the strategies' records
    assert e.broker_rows() == [] and e.state["legs"] == {} and C._rows(qe.TRADES_CSV) == []
    assert C._rows(qe.ORDERS_CSV) == []


def test_untouched_it_is_sold_before_the_next_bar_and_tried_four_times_at_most(e):
    for i in range(6):
        m = 5 * i
        e.tick(at(DAY, 11, m, 30))
        e.tick(at(DAY, 11, m, 35))
        e.tick(at(DAY, 11, m + 3, 25))
        assert e.fake.pos == (1 if i < 4 else 0)
        e.tick(at(DAY, 11, m + 3, 31))
        assert e.fake.pos == 0, "flat a minute before the next 5-minute close"
        e.tick(at(DAY, 11, m + 3, 36))
        e.tick(at(DAY, 11, m + 4, 10))
    assert len(rows(e)) == 4 and {r["result"] for r in rows(e)} == {"not proven"}
    assert e.state["stop_trial"]["ended"] and e.state["stop_trial"]["clean"]


@pytest.mark.parametrize("text", [None, "", "2026-10-12", "yes"])
def test_without_todays_date_in_the_file_nothing_happens(e, text):
    os.remove(e.file) if text is None else _start(e, text)
    before = dict(e.state)
    open_ = [e.tick(at(DAY, 11, 0, s)) for s in (25, 30, 35)]
    assert open_ and e.fake.sent == [] and "stop_trial" not in e.state and "stop_trial" not in before


def test_it_refuses_when_the_mode_is_not_paper(e, monkeypatch):
    monkeypatch.setattr(e.adapter, "effective_mode", lambda: ("LIVE", "test"))
    ST.step(e.state, e.cfg, at(DAY, 11, 0, 30), log=e.log)
    assert ST._send(e.state, e.adapter, {"side": "long"}, "OPEN", "x", e.log)["sent"] is False
    assert e.fake.sent == [] and not (e.state["stop_trial"]).get("lot")
    assert sum("refused" in x for x in e.lines) == 1


@pytest.mark.parametrize("h,m,s", [(9, 55, 30), (15, 20, 30), (11, 0, 10), (11, 1, 30), (11, 4, 30)])
def test_it_starts_only_in_its_window(e, h, m, s):
    e.at_wall(at(DAY, h, m, s))
    e.tick(at(DAY, h, m, s))
    assert e.fake.sent == []


def test_it_never_starts_beside_a_strategy(e):
    C.three_noise(e)
    n = len(e.fake.sent)
    e.tick(at(DAY, 10, 55, 30))
    assert len(e.fake.sent) == n and any("STOPTEST waits" in x for x in e.lines)


def test_it_sells_only_its_own_share(e):
    """A strategy's shares appear in the same account: the test's close still sells one."""
    open_one(e)
    with e.adapter._lock:
        e.adapter._apply_intent_to_sent("NOISE", "QQQ", "BUY", 10, "ACCT1", "OPEN")
    e.fake.pos += 10
    e.at_wall(at(DAY, 11, 1, 0))
    assert touch(e, 699.89) == [ST.LEG]
    qe._stop_watch_step(e.state, e.cfg, at(DAY, 11, 1, 0), log=e.log)
    assert e.sent()[-1] == ("SELL", 1) and e.fake.pos == 10
    assert e.books()["NOISE"] == 10 and e.books()[ST.LEG] == 0


@pytest.mark.parametrize("how", ["file", "kill"])
def test_removing_the_file_or_a_kill_sells_it_at_once(e, how):
    open_one(e)
    if how == "file":
        os.remove(e.file)
    else:
        open(e.cfg["kill_file"], "w").close()
    e.tick(at(DAY, 11, 0, 40))
    assert e.sent() == [("BUY", 1), ("SELL", 1)] and e.fake.pos == 0


def test_a_refused_sale_is_sent_again_and_never_twice(e):
    open_one(e)
    e.fake.refuse_next = [(1, "OPENAPI_TEST_REFUSAL")]
    e.at_wall(at(DAY, 11, 1, 0))
    assert touch(e, 699.89) == [ST.LEG]
    e.tick(at(DAY, 11, 1, 0))
    assert e.fake.pos == 1
    for s in range(5, 40, 5):
        e.tick(at(DAY, 11, 1, s))
    assert e.fake.pos == 0 and e.sent() == [("BUY", 1), ("SELL", 1)]
    assert rows(e)[0]["result"] == "not proven", "it needed a second order"


def test_a_sale_without_an_answer_is_never_sent_again(e, monkeypatch):
    open_one(e)
    monkeypatch.setattr(ST, "_undecided", lambda ad: True)
    monkeypatch.setattr(qe, "_query_broker_fill", lambda *a, **k: (None, "timeout"))
    calls = []
    monkeypatch.setattr(qe, "_place_stock_order_with_timeout",
                        lambda *a, **k: calls.append(k["intent"]) or
                        {"ok": False, "sent": True, "outcome": "UNKNOWN"})
    e.at_wall(at(DAY, 11, 1, 0))
    assert touch(e, 699.89) == [ST.LEG]
    for s in range(0, 55, 5):
        e.tick(at(DAY, 11, 1, s))
    e.tick(at(DAY, 11, 2, 10))
    e.tick(at(DAY, 11, 2, 20))
    assert calls == ["CLOSE"]
    assert len([p for p in e.alarms() if "test share" in p["message"]]) == 1


def _run(e, h, m, s, until, step=5, quiet=None):
    """Ticks every `step` seconds; {clock: orders sent so far} and the clocks with a hold."""
    t, end, held = at(DAY, h, m, s), at(DAY, *until), []
    while t <= end:
        if quiet is None:
            e.tick(t)
        else:
            e.at_wall(t)
            qe.tick(cfg=e.cfg, state=e.state, now=t, quiet=quiet, log=e.log)
        if e.adapter.halt_state()[0]:
            held.append(t.strftime("%H:%M:%S"))
        t += dt.timedelta(seconds=step)
    return held


def test_a_sale_refused_three_times_is_tried_until_it_is_sold(e):
    """S7, 2026-12-31: after three refusals the share stayed for the rest of the day."""
    open_one(e)
    e.fake.refuse_next = [(1, "OPENAPI_TEST_REFUSAL")] * 5
    os.remove(e.file)
    _run(e, 11, 3, 30, (11, 12, 0))
    assert e.fake.pos == 0 and len(e.fake.refused) == 5
    assert e.sent() == [("BUY", 1), ("SELL", 1)]
    assert rows(e)[0]["result"] == "not proven" and e.books()[ST.LEG] == 0
    assert len([p for p in e.alarms() if "refused the sale" in p["message"]]) == 1


@pytest.mark.parametrize("sec", [15, 40, 90, 230])
def test_a_slow_opening_fill_is_never_sold_before_it_is_there(e, sec):
    """S7: a sale beside a working buy was refused three times and the share stayed."""
    e.fake.async_fills = True
    e.fake.fill_after_sec = sec
    e.tick(at(DAY, 11, 0, 30))
    t = at(DAY, 11, 0, 35)
    while not (e.state["stop_trial"].get("lot") or {}).get("entry_px"):
        assert t < at(DAY, 11, 9, 0) and e.sent() == [("BUY", 1)]
        e.tick(t)
        t += dt.timedelta(seconds=5)
    os.remove(e.file)
    e.fake.async_fills = False
    _run(e, 11, 10, 0, (11, 12, 0))
    assert e.fake.refused == [] and e.fake.pos == 0 and e.books()[ST.LEG] == 0
    assert e.state["stop_trial"]["ended"] and e.state["stop_trial"]["clean"]


def test_it_does_not_end_while_its_opening_order_has_no_answer(e):
    """S7: the start file removed, 'ended', then the buy filled: one share stayed."""
    place, detail = e.fake.order_v3.place_order.side_effect, e.fake.order_v3.get_order_detail.side_effect

    def lost(acct, orders):
        place(acct, orders)
        raise TimeoutError("read timed out")
    e.fake.async_fills = True
    e.fake.order_v3.place_order.side_effect = lost
    e.fake.order_v3.get_order_detail.side_effect = TimeoutError("read timed out")
    e.tick(at(DAY, 11, 0, 30))
    e.fake.order_v3.place_order.side_effect = place
    os.remove(e.file)
    _run(e, 11, 0, 35, (11, 3, 0))
    assert not e.state["stop_trial"]["ended"] and len(e.fake.sent) == 1
    assert len([p for p in e.alarms() if "not answered the opening" in p["message"]]) == 1
    e.fake.order_v3.get_order_detail.side_effect = detail
    e.fake.fill_pending()
    e.fake.async_fills = False
    _run(e, 11, 3, 5, (11, 8, 0))
    assert e.sent() == [("BUY", 1), ("SELL", 1)] and e.fake.pos == 0
    assert e.state["stop_trial"]["ended"] and e.state["stop_trial"]["clean"]


def test_a_share_that_turns_up_after_the_end_is_sold(e):
    open_one(e)
    os.remove(e.file)
    _run(e, 11, 0, 40, (11, 1, 30))
    assert e.state["stop_trial"]["ended"]
    with e.adapter._lock:
        e.adapter._apply_intent_to_sent(ST.LEG, "QQQ", "BUY", 1, "ACCT1", "OPEN")
    e.fake.pos = 1
    _run(e, 11, 1, 35, (11, 2, 30))
    assert e.fake.pos == 0 and e.state["stop_trial"]["ended"]


def test_while_the_book_is_quiet_it_asks_and_sends_nothing(e, monkeypatch):
    open_one(e)
    asked = []
    monkeypatch.setattr(ST, "_ask", lambda *a: asked.append(a))
    _run(e, 11, 3, 30, (11, 4, 55), quiet=lambda: True)
    assert asked == [] and e.sent() == [("BUY", 1)]


def test_an_open_share_when_the_mode_is_no_longer_paper_is_told(e, monkeypatch):
    open_one(e)
    monkeypatch.setattr(e.adapter, "effective_mode", lambda: ("OFF", "test"))
    for s in (40, 45):
        ST.step(e.state, e.cfg, at(DAY, 11, 0, s), log=e.log)
    assert e.sent() == [("BUY", 1)]
    assert len([p for p in e.alarms() if "not on paper any more" in p["message"]]) == 1


def test_a_restart_keeps_the_open_share_watched(e):
    open_one(e)
    e.state = qe.load_state(log=e.log)
    qe._STOP_WATCH.arm([])
    e.tick(at(DAY, 11, 0, 45))
    assert set(qe._STOP_WATCH.armed()) == {ST.LEG}


def test_a_leftover_is_told(e):
    open_one(e)
    e.at_wall(at(DAY, 11, 1, 0))
    assert touch(e, 699.89) == [ST.LEG]
    e.tick(at(DAY, 11, 1, 0))
    e.tick(at(DAY, 11, 1, 5))
    e.fake.pos = 1                                # Webull holds a share nobody booked
    os.remove(e.file)
    e.tick(at(DAY, 11, 1, 40))
    assert e.state["stop_trial"]["ended"] and e.state["stop_trial"]["clean"] is False
    assert any("do not agree" in p["message"] for p in e.alarms())


def test_the_start_file_is_not_read_as_wanted_when_broken(tmp_path):
    (tmp_path / "STOP_TRIAL").write_bytes(b"\xff\xfe\x00")
    assert ST.wanted(str(tmp_path), ds(DAY)) is False
    assert ST.wanted(str(tmp_path / "none"), ds(DAY)) is False


def test_a_broken_test_share_never_takes_a_strategy_off_the_watch(e):
    C._stopped(e)
    for bad in ({"phase": "open"}, "x", {"phase": "open", "id": "i", "side": "long", "stop_px": None}):
        e.state["stop_trial"] = {"day": ds(DAY), "lot": bad}
        qe._stop_watch_arm(e.state, e.cfg, at(DAY, 10, 51, 0), True)
        assert set(qe._STOP_WATCH.armed()) == {leg for _x, leg in C.NOISES}


def test_after_a_kill_sold_the_share_it_is_never_sold_again(e):
    """S7: sale refused once, KILL, the kill order sold the share, then the trial went on selling."""
    open_one(e)
    e.fake.refuse_next = [(1, "OPENAPI_TEST_REFUSAL")]
    _run(e, 11, 3, 58, (11, 3, 58))
    assert len(e.fake.refused) == 1
    open(e.cfg["kill_file"], "w").close()
    _run(e, 11, 4, 12, (11, 9, 0))
    assert e.sent() == [("BUY", 1), ("SELL", 1)] and e.fake.sent[-1][2].startswith("qxKILL")
    assert len(e.fake.refused) == 1 and e.fake.pos == 0
    assert e.books()[ST.LEG] == 0 and rows(e)[0]["why"] == "the share was already sold at Webull"


def test_a_share_that_is_gone_at_webull_is_not_sold_again(e):
    open_one(e)
    os.remove(e.file)
    e.fake.refuse_next = [(1, "OPENAPI_TEST_REFUSAL")]
    _run(e, 11, 0, 40, (11, 0, 40))
    e.fake.pos = 0                                # sold by hand
    _run(e, 11, 0, 45, (11, 2, 0))
    assert e.sent() == [("BUY", 1)] and len(e.fake.refused) == 1 and e.books()[ST.LEG] == 0


def test_no_order_of_the_trial_after_the_bell(e):
    e.tick(at(DAY, 15, 15, 30))
    e.tick(at(DAY, 15, 15, 35))
    e.fake.refuse_next = [(1, "OPENAPI_TEST_REFUSAL")] * 60
    os.remove(e.file)
    _run(e, 15, 58, 0, (15, 59, 50), step=10)
    n = e.state["stop_trial"]["lot"]["closes"]
    assert n >= 1
    _run(e, 16, 0, 0, (16, 4, 30), step=10)
    assert e.state["stop_trial"]["lot"]["closes"] == n


@pytest.mark.parametrize("h,m,starts", [(12, 15, True), (12, 25, False), (12, 55, False), (14, 0, False)])
def test_a_half_day_has_no_late_start(e, h, m, starts):
    _start(e, "2026-11-27")
    now = dt.datetime(2026, 11, 27, h, m, 30, tzinfo=at(DAY, 9, 0).tzinfo)
    e.at_wall(now)
    ST.step(e.state, e.cfg, now, log=e.log)
    assert len(e.fake.sent) == (1 if starts else 0)


def test_the_copys_checks_raise_and_the_touched_stop_still_sells_once(e, monkeypatch):
    """S7: the real-money copy's own checks stand before the stop step of the tick. Here they run in a
    whole paper tick (only they see the copy's role) and raise: the held share is sold, once."""
    import sys

    from api import live_copy as lc
    open_one(e)
    mine, ran = ("block_entries", "watch_note"), []

    def boom(name):
        def f(*a, **k):
            ran.append(name)
            raise TypeError("odd record")
        return f
    monkeypatch.setattr(lc, "is_copy", lambda: sys._getframe(1).f_code.co_name in mine)
    monkeypatch.setattr(lc, "_block_entries", boom("block_entries"))
    monkeypatch.setattr(lc, "_watch_note", boom("watch_note"))
    monkeypatch.setattr(lc, "_tell", lambda *a: None)
    e.at_wall(at(DAY, 11, 1, 0))
    assert touch(e, 699.89) == [ST.LEG]
    e.fake.fill_px = 699.88
    for sec in (0, 5, 10):
        e.tick(at(DAY, 11, 1, sec))
    assert set(ran) == set(mine)
    assert e.sent() == [("BUY", 1), ("SELL", 1)] and e.fake.pos == 0


# -- the KILL drill: the book's kill sale has to sell, the trial itself never --------------------------
def _drill(e, h=15, m=40):
    _start(e, ds(DAY) + " KILL")
    _run(e, h, m, 15, (h, m, 50))


def test_kill_drill_the_kill_sale_sells_the_share_and_only_that_is_proven(e):
    _drill(e)
    assert e.sent() == [("BUY", 1)] and e.state["stop_trial"]["lot"]["drill"]
    assert touch(e, 600.0) == [], "the drill has no stop"
    open(e.cfg["kill_file"], "w").close()
    _run(e, 15, 41, 0, (15, 46, 0))
    assert e.sent() == [("BUY", 1), ("SELL", 1)] and e.fake.sent[-1][2].startswith("qxKILL")
    assert e.fake.pos == 0 and e.books()[ST.LEG] == 0 and e.fake.refused == []
    assert [(r["result"], r["why"]) for r in rows(e)] == [("PROVEN", "the KILL file sold the share")]
    assert e.state["stop_trial"]["ended"] and e.state["stop_trial"]["clean"]
    os.remove(e.cfg["kill_file"])                 # file gone, the word still there: no second try
    _run(e, 15, 46, 5, (15, 49, 0))
    assert len(e.fake.sent) == 2


def test_kill_drill_without_a_kill_file_sells_itself_before_the_next_bar(e):
    _drill(e)
    _run(e, 15, 41, 0, (15, 44, 0))
    assert e.sent() == [("BUY", 1), ("SELL", 1)] and e.fake.pos == 0
    assert rows(e)[0]["result"] == "not proven" and rows(e)[0]["why"] == "time is up, no KILL file"
    _run(e, 15, 45, 15, (15, 49, 0))
    assert len(e.fake.sent) == 2


def test_kill_drill_kill_taken_away_before_it_sold_leaves_no_share(e):
    _drill(e)
    open(e.cfg["kill_file"], "w").close()
    _run(e, 15, 41, 0, (15, 41, 5))
    os.remove(e.cfg["kill_file"])
    _run(e, 15, 41, 10, (15, 46, 0))
    assert e.fake.pos == 0 and e.sent() == [("BUY", 1), ("SELL", 1)] and rows(e)[0]["result"] == "not proven"


def test_kill_drill_runs_after_the_stop_trial_of_the_same_day(e):
    open_one(e)
    os.remove(e.file)
    _run(e, 11, 0, 40, (11, 3, 0))
    assert e.state["stop_trial"]["ended"]
    _drill(e)
    assert e.fake.pos == 1 and e.state["stop_trial"]["lot"]["drill"]


@pytest.mark.parametrize("h,m", [(11, 0), (15, 30), (15, 50)])
def test_kill_drill_only_in_its_window(e, h, m):
    _drill(e, h, m)
    assert e.fake.sent == []


def test_kill_drill_never_beside_a_strategy(e):
    C.three_noise(e)
    before = len(e.fake.sent)
    _start(e, ds(DAY) + " KILL")
    e.tick(at(DAY, 15, 40, 30))
    assert not (e.state.get("stop_trial") or {}).get("lot") and len(e.fake.sent) == before


@pytest.mark.parametrize("word", ["2026-10-12 KILL", "KILL", "kill", "{d} kill", "{d} KILL now", "{d}KILL"])
def test_kill_drill_needs_this_very_day_and_word(e, word):
    _start(e, word.format(d=ds(DAY)))
    _run(e, 15, 40, 15, (15, 40, 50))
    assert e.fake.sent == []


def test_kill_drill_only_on_paper(e, monkeypatch):
    monkeypatch.setattr(e.adapter, "effective_mode", lambda: ("LIVE", "test"))
    _start(e, ds(DAY) + " KILL")
    for s in (25, 30, 35):
        ST.step(e.state, e.cfg, at(DAY, 15, 40, s), log=e.log)
    assert e.fake.sent == [] and not (e.state.get("stop_trial") or {}).get("lot")


@pytest.mark.parametrize("sec", [20, 45, 75, 100, 200, 400, 560])
def test_kill_drill_a_late_fill_leaves_no_share(e, sec):
    """KILL is there 40 s after the buy, filled or not; a fill after KILL read flat is sold by the trial."""
    e.fake.async_fills, e.fake.fill_after_sec = True, sec
    _drill(e)
    e.fake.async_fills = False                    # only the buy is slow, its sale fills at once
    open(e.cfg["kill_file"], "w").close()
    _run(e, 15, 41, 0, (15, 54, 0))
    assert e.fake.pos == 0 and e.books()[ST.LEG] == 0 and e.sent() == [("BUY", 1), ("SELL", 1)]
    assert e.fake.refused == [] and e.state["stop_trial"]["ended"] and e.state["stop_trial"]["clean"]
    assert rows(e)[0]["result"] == ("PROVEN" if e.fake.sent[-1][2].startswith("qxKILL") else "not proven")
