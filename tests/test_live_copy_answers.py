"""Board 460, S7's table: every order step (S1 to S11) times every kind of answer of Webull (A1 to A13), the clean KILL
(K1 to K5), what can cross a waiting order (C1 to C14) and a sale that lands late after all (N3), long and short.
Every cell ends with the same checks: E1 account, E2 books and orders, E3 money, E4 the next trade and its KILL in the
same tick, E5 no note to sell by hand while the program sells itself.

A normal run takes a choice of the cells; EDGELOG_ALL_CELLS=1 takes all of them (use -n)."""
import os
import re
import time
import zlib
from datetime import timedelta

import pytest

from live_copy_world import DAY, Http, Q, World, lc, qe

ALL = os.environ.get("EDGELOG_ALL_CELLS") == "1"


def some(cells, one_in):
    """All cells, or the same small part of them every time."""
    cells = list(cells)
    return cells if ALL else [c for c in cells if zlib.crc32(repr(c).encode()) % one_in == 0]


def cut(exc):
    return lambda s: lambda w: setattr(w, "down", (w.wall + s, exc))


def odd(change, s=60):
    return lambda w: setattr(w, "odd", (w.wall + s, change))


def without(key):
    return lambda line: line.pop(key, None)


def works(kind, how, s=400):
    """R1: the order still works, the open list is unreadable or empty and the cancel does nothing."""
    def go(w):
        w.list_bad, w.cancel_bad = (w.wall + s, how), "deaf"
        w.answer(kind)
    return go


def landed_unknown(s, how):
    """R2: the order filled at once, its record says "not found" and the open list shows nothing."""
    def go(w):
        w.list_bad, w.unknown_till = (w.wall + s, how), w.wall + s
        w.answer(("lost", 0))
    return go


login, net = cut(Http(401, "UNAUTHORIZED")), cut(ConnectionError("no network"))
DOUBLE = Http(417, "OPENAPI_ORDER_RISK_RULE_DUPLICATE_ORDER_CHECK")
A = {   # a list = how the orders are answered; a function = what is wrong with Webull from then on
    "A1": [("ok", 0)],
    "A2_5": [("ok", 5)], "A2_60": [("ok", 60)], "A2_400": [("ok", 400)],
    "A3_5": [("dies", 5)], "A3_60": [("dies", 60)],
    "A4_400": [("refuse", Http(400))], "A4_417": [("refuse", DOUBLE)],
    "A5": [("refuse", Http(429))] * 3,
    "A6_3": login(3), "A6_20": login(20), "A6_900": login(900),
    "A7_0": [("lost", 0)], "A7_90": [("lost", 90)], "A7_900": [("lost", 900)], "A7_day": [("lost", 3600)],
    "A8_0": [("never", 0)], "A8_90": [("never", 90)], "A8_day": [("never", 3600)],
    "A8_twice": [("never", 0), ("never", 0)],
    "A9_20": net(20), "A9_200": net(200),
    "A10_25": [("hang", 25, True)], "A10_25n": [("hang", 25, False)],
    "A10_100": [("hang", 100, True)], "A10_100n": [("hang", 100, False)],
    "A11_5": lambda w: setattr(w, "lag", 5), "A11_20": lambda w: setattr(w, "lag", 20),
    "A11_60": lambda w: setattr(w, "lag", 60),
    "A12_e70": lambda w: setattr(w, "pos_bad", (w.wall + 70, "empty")),
    "A12_e200": lambda w: setattr(w, "pos_bad", (w.wall + 200, "empty")),
    "A12_r200": lambda w: setattr(w, "pos_bad", (w.wall + 200, "raise")),
    "A14_raise": works(("ok", 100), "raise"), "A14_empty": works(("ok", 100), "empty"),
    "A14_dead_r": works(("dies", 100), "raise"), "A14_dead_e": works(("dies", 100), "empty"),
    "A15_60": landed_unknown(60, "empty"), "A15_400": landed_unknown(400, "empty"),
    "A15_400r": landed_unknown(400, "raise"),
    "A13_nostatus": odd(without("status")), "A13_word": odd(lambda line: line.update(status="WHAT")),
    "A13_noqty": odd(without("filled_quantity")), "A13_nopx": odd(without("filled_price"), 200),
}


def arm(w, a):
    if callable(A[a]):
        A[a](w)
    else:
        w.answer(*A[a])


def after_refusal(w, a, step):
    """The first try is clearly refused; `a` answers the second one."""
    w.answer(("refuse", Http(400)))
    if not callable(A[a]):
        w.answer(*A[a])
    step()
    if callable(A[a]):
        A[a](w)


def opened(w):
    w.enter()
    w.run(60)


def s1(w, a):
    arm(w, a)
    w.enter()
    w.run(420)
    w.touch()
    w.run(30)


def s2(w, a):
    after_refusal(w, a, w.enter)
    w.run(420)
    w.touch()
    w.run(30)


def s3(w, a):
    opened(w)
    arm(w, a)
    w.touch()
    w.run(300)


def s4(w, a):
    opened(w)
    arm(w, a)
    w.leave()


def s5(w, a):
    opened(w)
    after_refusal(w, a, w.leave)


def s6(w, a):
    opened(w)
    w.stream.gone, w.stream.fresh = w.wall, False
    if callable(A[a]):
        w.run(55)
    arm(w, a)
    w.run(120)
    w.stream.fresh = True


def s7(w, a):
    w.answer(("lost", 60))
    w.enter()
    w.run(20)
    if not callable(A[a]):
        w.answer(*A[a])
    w.leave()
    w.run(20)
    if callable(A[a]):
        A[a](w)


def s8(w, a):
    opened(w)
    arm(w, a)
    w.price = 573.0 if w.side == "long" else 627.0
    qe._STOP_WATCH.arm([])                                   # the loss limit itself must sell, not the stop
    w.tick()


def s9(w, a):
    opened(w)
    arm(w, a)
    w.make_kill()
    w.run(120)


def s10(w, a):
    w.at(15, 40)
    w.enter()
    w.at(15, 58, 55)
    arm(w, a)
    w.run(20)


STEPS = {"S1 entry": s1, "S2 entry again": s2, "S3 stop": s3, "S4 bar exit": s4, "S5 sale again": s5,
         "S6 blind sale": s6, "S7 orphan": s7, "S8 loss limit": s8, "S9 KILL": s9, "S10 day end": s10}
SIDES = ("long", "short")


def up(w):
    return 1 if w.side == "long" else -1


def path(w):
    return [p for _t, p in w.pos_log]


def next_morning(w):
    w.wall = (DAY + timedelta(days=1, hours=9, minutes=31)).timestamp()


def to_day_end(w):
    """Whatever never got a record stays unclear until the account is empty after the close (one rule, 2)."""
    if w.unanswered() or w.state.get("_share_gone"):
        assert lc.block_entries(w.state, w.cfg, w.now, log=Q)
        w.at(16, 5)
        next_morning(w)
        w.run(120)


def clean(w):
    """E1, E2, E3."""
    to_day_end(w)
    p = path(w)
    assert all(x * up(w) in (0, 1) for x in p), f"E1 the account went {p}"
    assert w.pos == 0 and not w.books() and not w.unanswered() and not w.state.get("_broker_resend"), \
        f"E1 E2 account {w.pos} books {w.books()} open {w.unanswered()} queue {w.state.get('_broker_resend')}"
    counted(w)


def counted(w):
    trades = w.trades()
    assert len(trades) == sum(1 for a, b in zip(path(w), path(w)[1:]) if b and not a), "E3 a trade is not counted"
    assert all(t["closed"] and t["sure"] and t["paid"] for t in trades), f"E3 a price is not Webull's: {trades}"


def next_trade(w):
    """E4: Webull is well again; the next entry is taken and KILL closes it in the tick that sees the file."""
    if os.path.exists(w.kill):
        w.drop_kill()
    w.plan.clear()
    w.price, w.lag, w.odd, w.pos_bad = 600.0, 0, None, None
    w.list_bad, w.cancel_bad, w.unknown_till = None, None, 0.0
    w.tick()
    if w.now.hour >= 15:
        w.at(16, 5)
        next_morning(w)
        w.run(240)
    if w.state.get("_no_more_entries") == w.now.strftime("%Y-%m-%d"):      # one entry without a clear answer: no other today
        assert "no clear answer" in lc.block_entries(w.state, w.cfg, w.now, log=Q)
        next_morning(w)
        w.run(60)
    if w.state.get("breaker_tripped"):                       # a loss limit: until the next day
        next_morning(w)
        w.run(60)
    w.state["breaker_tripped"] = False
    w.run((5 - w.now.minute % 5) * 60 - w.now.second + 2)
    w.enter()
    w.run(30)
    assert w.pos == up(w), f"E4 no next entry: {lc.block_entries(w.state, w.cfg, w.now, log=Q)}"
    w.make_kill()
    w.tick()
    assert w.pos == 0, "E4 KILL did not close the next trade in its first tick"


def no_hand_note(w, step, a):
    asks = [n for n in w.notes if "by hand" in n[2] and "not sell" not in n[2] and "nothing by hand" not in n[2]]
    if step.startswith("S10") and a in ("A2_400", "A12_r200"):
        asks = [n for n in asks if n[0] < "16:00:00"]        # after the close only a person can sell: right
    if a == "A12_e200":                                      # 200 s of 0 look like a sale by hand; taken back later
        assert not asks or w.told("again")
        asks = [n for n in asks if "closed by hand" not in n[2]]
    assert not asks, f"E5 {asks}"


@pytest.mark.parametrize("step,a,side", some(((s, a, x) for s in STEPS for a in A for x in SIDES), 18))
def test_step_times_answer(tmp_path, monkeypatch, step, a, side):
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    end = step.startswith("S10")
    STEPS[step](w, a)
    if w.state["legs"] and not end:
        w.leave()
    w.run(60 if end else 1000)
    if end:
        w.at(16, 10)
    over = bool(w.told("nothing more today"))
    if over:                                                 # the owner was told to close it: nothing after that
        assert end and not [t for t, _s, _c in w.sent if t > w.told("nothing more today")[0][0]], w.sent
    if a.endswith("day") or over or (end and a.endswith("900")):
        w.look_from = w.wall                                 # Webull's order record can be read again
        w.run(120)
        if end:
            next_morning(w)
            w.run(180)
    clean(w)
    next_trade(w)
    no_hand_note(w, step, a)


@pytest.mark.parametrize("k,side", [(k, x) for k in ("K1", "K2 slow", "K2 unreadable", "K2 login", "K4") for x in SIDES])
def test_clean_kill_sells_in_its_first_tick(tmp_path, monkeypatch, k, side):
    """The owner's rule, no order over a second: no account look, no sign-in and no wait before the sale."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    w.enter()
    w.run(90)
    sent = len(w.sent)
    if k == "K2 slow":
        w.slow = 25
    elif k == "K2 unreadable":
        w.pos_bad = (w.wall + 300, "raise")
    elif k == "K2 login":
        w.pos_bad = (w.wall + 300, "login")
    elif k == "K4":
        lc._MEM["acct"] = {"at": w.wall, "mark": [up(w), 0]}
        lc._MEM["answers"].update(look={"at": w.wall}, look_at=w.wall, job={"at": w.wall, "coid": "x"})
    w.make_kill()
    wall, real, reads = w.wall, time.perf_counter(), len(w.reads)
    w.tick()
    assert len(w.sent) == sent + 1
    at, clock, looked = w.sent_at[-1]
    assert (at, looked) == (wall, reads) and clock - real < 1.0
    w.slow = 0
    w.run(400)
    clean(w)
    next_trade(w)


@pytest.mark.parametrize("side", SIDES)
def test_kill_after_a_final_sale_sends_nothing(tmp_path, monkeypatch, side):
    """K3: the sale is FILLED, Webull's position still shows the share for a minute."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    opened(w)
    w.lag = 60
    w.leave()
    w.pass_time(2)
    sent = len(w.sent)
    w.make_kill()
    w.tick()
    w.run(200)
    assert len(w.sent) == sent
    clean(w)
    next_trade(w)


@pytest.mark.parametrize("side", SIDES)
def test_kill_while_a_sale_is_unclear(tmp_path, monkeypatch, side):
    """K5: the sale did land, so two looks show 0 and KILL sends nothing; one note says it is unclear."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    opened(w)
    w.answer(("lost", 90))
    w.leave()
    w.run(10)
    sent = len(w.sent)
    w.make_kill()
    w.run(200)
    assert len(w.sent) == sent and len(w.told("no clear answer")) == 1
    clean(w)
    next_trade(w)


# -- what crosses a waiting order -------------------------------------------------------------------------
def by_hand(w, n):
    w._fill()
    w.hand_at = len(w.pos_log)
    w.pos_log.append((w.wall, w.pos_log[-1][1] + n))


def kill_now(w):
    if not os.path.exists(w.kill):
        w.make_kill()
    w.tick()


def kill_and_back(w):
    kill_now(w)
    w.run(20)
    w.drop_kill()


def to_1559(w):
    w.at(15, 58, 58)
    w.run(70)


def to_1600(w):
    w.at(15, 59, 30)
    w.at(16, 6)


def over_night(w):
    w.at(16, 6)
    next_morning(w)
    w.run(180)


def second_signal(w):
    w.run(20)
    w.tick([dict(w.row("ENTRY"))])


CROSS = {
    "C1 restart": lambda w: w.boot(), "C2 book file lost": lambda w: w.boot(lose=("state",)),
    "C3 order file lost": lambda w: w.boot(lose=("orders",)),
    "C4 its own exit": lambda w: w.leave() if w.state["legs"] else w.tick(), "C5 stop": lambda w: w.touch(),
    "C6 KILL": kill_now, "C7 KILL taken away": kill_and_back, "C8 15:59": to_1559, "C9 16:00": to_1600,
    "C10 next morning": over_night, "C11 sold by hand": lambda w: by_hand(w, -up(w)) if w.pos else None,
    "C12 bought by hand": lambda w: by_hand(w, 1), "C13 next signal": second_signal,
    "C14 ARM_LIVE gone": lambda w: os.remove(w.wo_cfg["arm_live_file"]),
}
WAITS = ("A7_90", "A7_day", "A8_90", "A8_day", "A10_100", "A10_100n", "A2_400")


@pytest.mark.parametrize("cross,step,a,side", some(
    ((c, s, a, x) for c in CROSS for s in ("S1", "S4", "S9") for a in WAITS for x in SIDES), 16))
def test_something_crosses_a_waiting_order(tmp_path, monkeypatch, cross, step, a, side):
    c = cross.split()[0]
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(*((15, 55) if c in ("C8", "C9") else (10, 5)))
    if step == "S1":
        arm(w, a)
        w.enter()
    else:
        opened(w)
        arm(w, a)
        w.leave() if step == "S4" else kill_now(w)
    w.run(10)
    CROSS[cross](w)
    w.run(600)
    if a.endswith("day"):
        w.look_from = w.wall
        w.run(420)
    if c in ("C8", "C9"):
        next_morning(w)
        w.run(180)
    if w.state["legs"]:
        w.leave()
        w.run(150)
    if c == "C14":
        open(w.wo_cfg["arm_live_file"], "w").close()         # armed again: what was open is settled first
        w.run(180)
    if c == "C12":      # a share the owner buys there: never more than the account shows, never through zero
        if w.pos and w.unanswered():                          # the entry has no record: he is told to close it himself
            assert w.told("close QQQ by hand") and len(w.sent) == 1
            by_hand(w, -w.pos)
        if w.pos == 0:
            to_day_end(w)
        assert w.pos in (0, 1) and min(path(w)) >= min(0, up(w)) and not w.books() and not w.unanswered()
        return
    if c == "C11" and hasattr(w, "hand_at"):
        # two sellers at once: it can end on the wrong side only when our own order fills after the hand sale
        if w.pos == 0:
            to_day_end(w)
        assert not w.books() and not w.unanswered()
        assert w.pos in (0, -up(w)) and (w.pos == 0 or w.told("in the Webull app"))
        assert w.told("Webull app") or w.told("too many")
        return
    clean(w)
    next_trade(w)


@pytest.mark.parametrize("step,late,side", some(
    ((s, t, x) for s in list(STEPS)[2:] for t in (20, 37, 45, 70, 200) for x in SIDES), 8))
def test_a_sale_unknown_to_webull_lands_late(tmp_path, monkeypatch, step, late, side):
    """N3: nobody knows the first sale, the second one is sent after two looks, then the first fills after all. Two
    orders on the market cannot be taken back: no third order, the phone rings at once, both are booked as they were."""
    monkeypatch.setitem(A, "late", [("late", late)])
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    end = step.startswith("S10")
    STEPS[step](w, "late")
    if w.state["legs"] and not end:
        w.leave()
    w.run(60 if end else 700)
    if end:
        w.at(16, 10)
        next_morning(w)
        w.run(180)
    assert all(abs(p) <= 1 for p in path(w)) and not w.unanswered()
    assert not w.books() or (w.pos and w.books() == {"ORB": w.pos}), w.books()
    if w.pos:                                                # both filled
        assert w.pos == -up(w) and path(w)[-3:] == [up(w), 0, -up(w)], path(w)
        went = w.pos_log[-1][0]
        assert not [t for t, _p, _n in w.sent_at if t > went], "a third order"
        rang = [n for n in w.notes if ("is short 1 QQQ, buy back 1" if up(w) > 0 else "1 QQQ too many, sell 1") in n[2]]
        assert len(rang) == 1 and rang[0][1] == "urgent", w.notes
        if not end:
            h, m, s = map(int, rang[0][0].split(":"))
            assert 0 <= (DAY + timedelta(hours=h, minutes=m, seconds=s)).timestamp() - went <= 75
        assert [t["closed"] for t in w.trades()] == [True, False] and w.trades()[1]["paid"]
        assert lc.block_entries(w.state, w.cfg, w.now, log=Q)
        kill_now(w)                                          # KILL sends nothing either
        w.run(60)
        assert not [t for t, _p, _n in w.sent_at if t > went], "KILL sent an order"
        w.drop_kill()
        by_hand(w, up(w))                                    # the owner does what the note says
        w.run(200)
        with open(os.path.join(qe.OUT_DIR, "SALE_PRICE"), "w", encoding="utf-8") as f:
            f.write(f"{w.price}")
        w.run(120)
        assert not w.state.get("_sold_ahead") and not w.books() and not w.unanswered()
    counted(w)
    next_trade(w)


# -- the 1-share test and the hand sale ----------------------------------------------------------------------
@pytest.mark.parametrize("part,order,a", some(
    ((p, o, a) for p in SIDES for o in ("open", "close") for a in A), 10))
def test_real_one_share_test_times_answer(tmp_path, monkeypatch, part, order, a):
    """S11: whatever Webull answers, the test ends, holds nothing and bought each part once at most."""
    w = World(tmp_path, monkeypatch, "long")
    for cfg in (w.adapter.cfg, w.wo_cfg):
        cfg["rails"]["live_legs"] = ["REALTEST"]
    with open(os.path.join(qe.OUT_DIR, "REAL_TEST"), "w", encoding="utf-8") as f:
        f.write("2026-11-18")
    w.tick()

    def at():
        t = w.state.get("real_test") or {}
        return t.get("part"), t.get("phase")
    w.at(10, 0, 10)
    if part == "short":
        w.run(1500, lambda: at()[0] == "short" or (at() == ("long", "done") and w.now.minute % 5 == 4
                                                    and w.now.second > 40))
    if order == "close":
        w.run(1200, lambda: at() == (part, "held"))
        w.run(100)
    arm(w, a)
    w.run(1500, lambda: at() == ("short", "done"))
    if a.endswith("day"):
        w.look_from = w.wall
    w.run(700)
    assert w.pos == 0 and not w.books() and not w.unanswered() and at()[1] == "done"
    assert path(w) in ([0, 1, 0, -1, 0], [0, 1, 0], [0, -1, 0], [0])


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("a", ["A1", "A6_20", "A9_20", "A11_20", "A12_r200"])
def test_hand_sale_is_found_and_never_sold_again(tmp_path, monkeypatch, side, a):
    """S12: exit, KILL and day end after it send nothing; no new entry until the price is known."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    opened(w)
    sent = len(w.sent)
    by_hand(w, -up(w))
    if callable(A[a]):
        A[a](w)
    w.run(330)
    w.leave()
    w.make_kill()
    w.run(120)
    w.drop_kill()
    w.at(15, 59, 30)
    assert w.state["_share_gone"] and lc.block_entries(w.state, w.cfg, w.now, log=Q)
    to_day_end(w)
    assert len(w.sent) == sent and w.pos == 0 and not w.books() and not w.state.get("_share_gone")
    assert w.told("tell Claude the price")
    assert "not known" in str(lc.block_entries(w.state, w.cfg, w.now, log=Q))


def test_one_place_writes_the_final_answer():
    """Condition 6: a part's final_status is set in _mark_final alone (resting orders have their own record)."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    found = []
    for name in ("webull_orders.py", "qqq_exec.py", "live_copy.py", "real_test.py"):
        with open(os.path.join(here, "api", name), encoding="utf-8") as f:
            found += [(name, line.strip()) for line in f
                      if re.search(r"""final_status["']?\]? *(=[^=]|:)|final_status=[^=]""", line)
                      and "settled_at" not in line]
    assert found == [("webull_orders.py", 'part["final_status"] = status')], found


@pytest.mark.parametrize("a", ["A7_0", "A8_0", "A2_60"])
def test_busy_books_only_delay_the_end_of_a_kill(tmp_path, monkeypatch, a):
    w = World(tmp_path, monkeypatch)
    w.tick()
    w.at(10, 5)
    opened(w)
    arm(w, a)
    real, calls = w.adapter.apply_unacked_close_fill, []
    monkeypatch.setattr(w.adapter, "apply_unacked_close_fill",
                        lambda *x, **k: calls.append(1) if len(calls) < 4 else real(*x, **k))
    w.make_kill()
    w.run(400)
    clean(w)
    next_trade(w)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("bad", [None, "lost", "deaf", "slow", "fills", "refused", "notfound"])
@pytest.mark.parametrize("kill_after", [0, 27])
@pytest.mark.parametrize("step", ["S3 stop", "S4 bar exit", "S9 KILL"])
def test_a_sale_that_still_works_is_taken_back_first(tmp_path, monkeypatch, step, bad, side, kill_after):
    """MANAGER: cancel, wait for Webull's word, look, sell what is left. A cancel that did nothing rings."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    opened(w)
    w.cancel_bad = bad
    w.answer(("ok", 400))
    w.touch() if step.startswith("S3") else w.leave() if step.startswith("S4") else kill_now(w)
    t0 = w.wall
    w.run(kill_after)
    if kill_after and not step.startswith("S9"):
        kill_now(w)                                          # W5: KILL while the cancel is on its way
    w.run(500)
    assert w.cancels and bool(w.told("taking it back")) == (bad == "deaf")      # lost: settled by the next look
    shut = w.pos_log[-1][0] - t0
    stays = bad in ("deaf", "refused", "notfound")           # it goes on working: nothing on top of it
    assert len(w.sent) == (2 if stays or bad == "fills" else 3), w.sent
    assert shut > 300 if stays else shut <= (100 if bad == "slow" else 75), (shut, w.sent)
    w.cancel_bad = None
    if w.state["legs"]:
        w.leave()
        w.run(60)
    clean(w)
    next_trade(w)


@pytest.mark.parametrize("side", SIDES)
def test_clean_kill_of_a_share_without_a_trade(tmp_path, monkeypatch, side):
    """S7: a late buy is in the gateway's books, no trade is open: KILL sells it in its first tick, without a look."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    opened(w)
    w.state["legs"].clear()
    reads = len(w.reads)
    w.make_kill()
    w.tick()
    assert w.pos == 0 and len(w.reads) - reads <= 1 and len(w.sent) == 2
    w.run(200)
    clean(w)
    next_trade(w)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("a", ["A7_day", "A8_day", "A8_0", "A2_400", "A10_100n"])
@pytest.mark.parametrize("ss", [0, 20, 40, 50])
def test_unclear_in_the_last_minute(tmp_path, monkeypatch, a, ss, side):
    """From 15:55 the note names the last call; 15 s before the close one seller only: the owner."""
    w = World(tmp_path, monkeypatch, side)
    w.cfg["session"]["flat_by"] = "16:00"
    w.tick()
    w.at(15, 40)
    opened(w)
    w.at(15, 59, ss)
    arm(w, a)
    w.leave()
    w.at(16, 0, 1)
    held, late = w.pos != 0, [t for t, _s, _c in w.sent if "15:59:46" <= t < "16:00:00"][1 if ss > 46 else 0:]
    assert not late, w.sent
    if held:
        assert w.told("nothing more today") and w.told("no clear answer"), w.notes
        said = w.told("nothing more today")[0][2]
        assert ("LIMIT order" in said) == (side == "long") and ("next open at 9:30" in said) == (side == "short")
        sent = len(w.sent)
        w.make_kill()
        w.at(16, 12)
        assert len(w.sent) == sent, w.sent                   # no KILL sale, no re-send, no sale after the close
        w.drop_kill()
        w.look_from = w.wall
        next_morning(w)
        w.run(300)
        assert w.pos == 0 and not w.books() and not w.unanswered()


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("a", ["A1", "A7_0", "A7_90", "A2_60", "A3_5", "A8_0"])
def test_kills_own_order_counts_exactly_once(tmp_path, monkeypatch, a, side):
    """_ask_kill keeps its own record: row, loss and books follow once."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    opened(w)
    w.state["legs"].clear()                                  # KILL's own order sells, not the book
    w.price = 590.0 if side == "long" else 610.0
    arm(w, a)
    w.make_kill()
    w.run(400)
    clean(w)
    assert [round(lc._result(t), 2) for t in w.trades()] == [-10.0]
    assert lc.realized("2026-01-01", ("LIVE",))[:2] == (-10.0, 1)
    next_trade(w)


@pytest.mark.parametrize("side", SIDES)
def test_the_day_limit_counts_a_trade_without_a_buy_price(tmp_path, monkeypatch, side):
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    line = w._line
    monkeypatch.setattr(w, "_line", lambda c: {k: v for k, v in line(c).items() if k != "filled_price"})
    opened(w)
    assert w.pos == up(w) and not [r for r in lc._rows() if r.get("broker_fill_px")]
    qe._STOP_WATCH.arm([])
    w.price = 600 - 24 * up(w)
    w.tick()
    assert w.pos == up(w)
    qe._STOP_WATCH.arm([])
    w.price = 600 - 26 * up(w)
    w.tick()
    assert w.pos == 0 and w.state.get("breaker_tripped")


@pytest.mark.parametrize("side", SIDES)
def test_an_account_on_the_other_side_gets_no_order(tmp_path, monkeypatch, side):
    """D1: books 1, the sale never landed, the owner sold two by hand: nothing is sent on a guess."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    opened(w)
    arm(w, "A8_0")
    w.leave()
    sent = len(w.sent)
    by_hand(w, -2 * up(w))
    w.run(900)
    assert len(w.sent) == sent and w.pos == -up(w)
    assert lc.block_entries(w.state, w.cfg, w.now, log=Q)
    assert w.told("is short 1 QQQ" if up(w) > 0 else "1 QQQ too many"), w.notes


def test_the_hours_after_the_close_are_right_in_arizona():
    assert "From 2 PM to 6 PM Arizona (4 PM to 8 PM New York)" in lc._after_hours(DAY.replace(hour=15))
    assert "From 1 PM to 5 PM Arizona" in lc._after_hours(DAY.replace(month=7, day=8, hour=15))
    assert lc._after_hours(DAY.replace(day=27, hour=12)).startswith("After the close")       # 1 PM close


@pytest.mark.parametrize("lag", [0, 20, 60])
@pytest.mark.parametrize("side", SIDES)
def test_a_normal_trade_rings_nothing(tmp_path, monkeypatch, side, lag):
    """P2: a position that lags a minute is no share without a stop."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    w.lag = lag
    w.enter()
    w.run(300)
    w.leave()
    w.run(300)
    assert not [n for n in w.notes if n[1] == "urgent" and "STILL HELD" not in n[2]], w.notes
    clean(w)
    next_trade(w)


@pytest.mark.parametrize("seen", [True, False])
@pytest.mark.parametrize("n", [1, 2])
@pytest.mark.parametrize("a", ["A1", "A7_0", "A7_90", "A8_0", "A8_90", "A10_100", "A14_raise", "A15_400"])
@pytest.mark.parametrize("step", ["S3 stop", "S4 bar exit", "S10 day end", "S9 KILL"])
@pytest.mark.parametrize("side", SIDES)
def test_shares_of_the_owner_are_not_sold(tmp_path, monkeypatch, side, step, a, n, seen):
    """Decision 1: exit and day end sell our share only, with the owner's own QQQ beside it. KILL sells everything."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(*((15, 50) if "S10" in step else (10, 5)))
    w.enter()
    w.run(120 if seen else 40)
    if seen:
        by_hand(w, n * up(w))
        w.run(100)
    else:
        by_hand(w, n * up(w))
    if "S10" in step:
        w.at(15, 58, 55)
    arm(w, a)
    {"S3 stop": w.touch, "S4 bar exit": w.leave, "S9 KILL": w.make_kill, "S10 day end": lambda: None}[step]()
    w.run(60 if "S10" in step else 900)
    if "S10" in step:
        w.lag, w.list_bad, w.cancel_bad, w.unknown_till = 0, None, None, 0.0
        next_morning(w)
        w.run(400)
    assert all(p * up(w) >= 0 for p in path(w)), path(w)
    if "KILL" in step:
        assert w.pos == 0, (path(w), w.sent)
        return
    if not seen and a == "A15_400":
        # bought less than a minute before, sold, and Webull does not know the sale: the account looks the same as with a
        # sale that never landed. One of the owner's shares can go, never more, and the note says so.
        assert w.pos in (n * up(w), (n - 1) * up(w)) and w.told("Webull app"), (path(w), w.sent)
        return
    assert w.pos == n * up(w), (path(w), w.sent)
    assert not w.books() and not w.unanswered(), (w.books(), w.unanswered())


@pytest.mark.parametrize("how", ["stop", "exit", "day end", "kill"])
@pytest.mark.parametrize("after", [5, 20, 60, 200, 700])
@pytest.mark.parametrize("lst", ["raise", "empty"])
@pytest.mark.parametrize("side", SIDES)
def test_a_share_without_an_order_record_keeps_its_seller(tmp_path, monkeypatch, side, lst, after, how):
    """Decision 3: the buy landed, Webull does not know the order for an hour. Stop, exit, day end and KILL sell it."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(*((15, 58, 55 - min(after, 50)) if how == "day end" else (10, 5)))
    landed_unknown(3600, lst)(w)
    w.enter()
    w.run(after if how != "day end" else min(after, 50))
    {"stop": w.touch, "exit": w.leave, "kill": w.make_kill, "day end": lambda: None}[how]()
    w.run(400 if how != "day end" else 63)
    assert all(0 <= p * up(w) <= 1 for p in path(w)), path(w)
    if how == "day end" and w.pos:
        assert w.told("QQQ still open"), w.notes
        return
    assert w.pos == 0, (path(w), w.sent, w.notes)


@pytest.mark.parametrize("how", ["stop", "exit"])
@pytest.mark.parametrize("gap", [60, 90, 300, 900])
@pytest.mark.parametrize("side", SIDES)
def test_a_wrong_zero_never_hides_the_share(tmp_path, monkeypatch, side, gap, how):
    """F1: the sale never arrived and the account answers "empty" for a while. The share is sold again, or it rings."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    opened(w)
    w.run(60)
    w.answer(("never", 0))
    w.pos_bad = (w.wall + gap, "empty")
    (w.touch if how == "stop" else w.leave)()
    w.run(gap + 400)
    assert all(0 <= p * up(w) <= 1 for p in path(w)), path(w)
    if gap <= 300:
        assert w.pos == 0 and not w.books(), (path(w), w.sent)
    else:                                                    # later than BACK_S: the owner is told
        assert w.pos == 0 or any(n[1] == "urgent" and "without a stop" in n[2] for n in w.notes), w.notes


@pytest.mark.parametrize("own", [1, -1])
@pytest.mark.parametrize("a", ["A1", "A8_0", "A15_400"])
@pytest.mark.parametrize("side", SIDES)
def test_no_entry_on_an_old_look(tmp_path, monkeypatch, side, a, own):
    """F2: the owner trades QQQ two minutes before the signal: seen in time, no entry goes out."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 13, 5)
    by_hand(w, own)
    w.at(10, 15)
    arm(w, a)
    w.enter()
    w.run(120)
    assert not w.sent and w.pos == own, w.sent


@pytest.mark.parametrize("side", SIDES)
def test_no_entry_when_the_account_is_unread(tmp_path, monkeypatch, side):
    """F2: no look for a minute = no entry. Looks are back = the next signal is taken."""
    w = World(tmp_path, monkeypatch, side)
    w.tick()
    w.at(10, 5)
    w.pos_bad = (w.wall + 200, "raise")
    w.run(100)
    w.enter()
    w.run(20)
    assert not w.sent
    w.leave()
    w.run(200)
    next_trade(w)
