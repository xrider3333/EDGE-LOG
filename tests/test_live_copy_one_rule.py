"""Board 460, the one rule "whose share is it" (MANAGER and S7, 31 December): one test per point of the rule, long and
short. Made-up Webull (live_copy_world), no network, no real account."""
import json

import pytest

import test_live_copy_answers as T
from live_copy_world import DAY, Q, World, lc, qe

up = T.up
SIDES = pytest.mark.parametrize("side", ["long", "short"])
HAND = "close QQQ by hand"


@pytest.fixture
def start(tmp_path, monkeypatch):
    def go(side="long"):
        w = World(tmp_path, monkeypatch, side)
        w.tick()
        w.at(10, 5)
        return w
    return go


def blocked(w):
    return lc.block_entries(w.state, w.cfg, w.now, log=Q)


def no_record(w, s=3600):
    """The next order lands, its answer is lost and Webull's record says "not found" for s seconds."""
    w.unknown_till = w.wall + s
    w.answer(("lost", 0))


def test_an_entry_goes_out_on_a_count_of_at_most_15_seconds(start):
    """Point 1, G, F: normal entries always find a fresh count, and it is on disk before the order."""
    w = start()
    w.enter()
    assert w.sides() == ["BUY"]
    e = w.state["_entry"]
    assert e["count"] == 0 and 0 <= e["at"] - e["count_at"] <= lc.COUNT_OLD_S
    with open(w.adapter._state_path(), encoding="utf-8") as f:
        assert json.load(f)["entry_count"] == e


@SIDES
def test_no_entry_on_an_old_count_and_a_note(start, side):
    w = start(side)
    w.at(10, 14, 30)
    w.pos_bad = (w.wall + 60, "raise")
    w.at(10, 15)
    w.enter()
    assert not w.sent and w.told("not counted in the last 15 s")


def test_a_newer_count_replaces_the_0(start):
    w = start()
    w.at(10, 14, 50)
    T.by_hand(w, 1)
    w.at(10, 15)
    assert w.state["_count"]["qty"] == 1 and not lc.count_fresh(w.state) and blocked(w)
    w.enter()
    assert not w.sent


@SIDES
@pytest.mark.parametrize("how", ["stop", "exit"])
def test_an_entry_without_a_record_is_ours_and_sold_once(start, side, how):
    """Point 3: exactly our share on top of the count."""
    w = start(side)
    no_record(w)
    w.enter()
    w.run(90)
    assert w.books() == {"ORB": up(w)} and w.told("It treats the share as its own") and blocked(w)
    w.touch() if how == "stop" else w.leave()
    w.run(200)
    assert w.pos == 0 and len(w.sent) == 2 and not w.told(HAND)


@SIDES
def test_two_shares_on_top_of_the_count_are_not_sold_and_it_rings_every_minute(start, side):
    """H: the owner bought too. No sale, and the note comes again every minute with number and stop price."""
    w = start(side)
    no_record(w)
    w.enter()
    T.by_hand(w, up(w))
    w.run(300)
    w.touch()
    w.run(300)
    assert len(w.sent) == 1 and w.pos == 2 * up(w)
    rings = w.told(HAND)
    assert 8 <= len(rings) <= 11 and len({n[0][:5] for n in rings}) == len(rings), rings
    assert all("2 QQQ" in n[2] and "the stop price is" in n[2] and n[1] == "urgent" for n in rings)
    w.make_kill()                                        # the owner's own word: KILL sells all there is
    w.run(120)
    assert w.pos == 0


@SIDES
def test_a_share_that_shows_after_15_minutes_is_not_ours(start, side):
    """J."""
    w = start(side)
    w.answer(("never", 3600))
    w.enter()
    w.run(lc.OURS_S + 60)
    T.by_hand(w, up(w))
    w.run(200)
    w.leave()
    w.run(200)
    assert len(w.sent) == 1 and w.pos == up(w) and not w.books() and w.told(HAND)


@SIDES
def test_the_record_says_never_and_the_share_is_let_go(start, side):
    """Ours by the count, then Webull's record: that entry failed. Nothing more is sent."""
    w = start(side)
    no_record(w, 200)
    w.enter()
    w.run(90)
    assert w.books() == {"ORB": up(w)}
    for o in w.orders.values():
        o.update(status="FAILED", filled=0) if "filled" in o else o.update(status="FAILED")
    coid = w.sent[0][2]
    w.client.order_v3.get_order_detail = lambda *_a: type("R", (), {"json": lambda s: {"orders": [
        {"client_order_id": coid, "status": "FAILED", "filled_quantity": "0"}]}})()
    w.run(200)
    w.touch()
    w.run(200)
    assert len(w.sent) == 1 and not w.books() and w.told("entry never happened")


@SIDES
def test_an_entry_that_lands_after_its_exit_is_sold_at_once(start, side):
    """B."""
    w = start(side)
    w.answer(("late", 200))
    w.enter()
    w.run(60)
    w.leave()
    w.run(60)
    assert w.pos == 0 and len(w.sent) == 1
    w.run(300)
    assert w.pos == 0 and len(w.sent) == 2


@SIDES
@pytest.mark.parametrize("kill", [False, True])
def test_a_sale_without_a_record_waits_until_the_share_shows(start, side, kill):
    """Point 2 and I: the sale never arrived and the account wrongly reads empty; it is sold when the share shows."""
    w = start(side)
    T.opened(w)
    w.answer(("never", 0))
    w.pos_bad = (w.wall + 1800, "empty")
    w.make_kill() if kill else w.touch()
    w.run(1700)
    assert w.pos == up(w) and len(w.sent) == 2 and blocked(w)
    w.run(300)
    assert w.pos == 0 and len(w.sent) == 3 and not w.books()


@SIDES
def test_a_sale_not_found_with_the_share_there_goes_again_once(start, side):
    """A."""
    w = start(side)
    T.opened(w)
    w.answer(("never", 0))
    w.touch()
    w.run(200)
    assert w.pos == 0 and len(w.sent) == 3 and not w.books()


@SIDES
def test_a_share_gone_without_an_order_comes_back_and_keeps_its_stop(start, side):
    """C: nothing is sent while it is gone, the stop works when it shows again, however long it took."""
    w = start(side)
    T.opened(w)
    w.pos_bad = (w.wall + 1500, "empty")
    w.run(1400)
    w.touch()
    w.run(60)
    assert len(w.sent) == 1 and w.state["_share_gone"] and blocked(w)
    w.run(300)
    assert w.told("shows its share again") and w.pos == 0 and len(w.sent) == 2


@SIDES
@pytest.mark.parametrize("till", ["16:02", "next morning"])
def test_what_is_still_there_after_the_close_rings_with_the_order_number(start, side, till):
    """Point 4, E."""
    w = start(side)
    T.opened(w)
    w.at(15, 58)
    ends = (16, 2) if till == "16:02" else (20, 0)
    w.pos_bad = (DAY.replace(hour=ends[0], minute=ends[1], second=50).timestamp(), "empty")
    w.answer(("never", 0))
    w.touch()
    w.at(16, 20)
    assert bool(w.told("should not be there")) is (till != "next morning")
    if till == "next morning":
        T.next_morning(w)
        w.run(120)
    said = w.told("should not be there")
    assert w.pos == up(w) and said and w.sent[-1][2] in said[0][2], w.notes[-4:]


def test_one_unclear_entry_bars_the_day_only(start):
    w = start()
    w.answer(("never", 60))
    w.enter()
    w.run(120)
    assert blocked(w)
    w.at(16, 5)
    T.next_morning(w)
    w.run(400, until=lambda: w.wall % 300 < 10)
    assert blocked(w) is None and not w.unanswered()


# -- S7's reading of ae4bcd0a: F3 and N1 ---------------------------------------------------------------
def _f3(w, when):
    """The owner holds one of his own beside ours and sells it within 30 s of our exit, which never arrives."""
    T.opened(w)
    w.run(60)
    T.by_hand(w, up(w))
    w.run(150)
    if when < 0:
        T.by_hand(w, -up(w))
        w.run(-when)
    w.answer(("never", 0))
    w.touch()
    if when > 0:
        w.run(when)
        T.by_hand(w, -up(w))
    w.run(600)


@SIDES
@pytest.mark.parametrize("when", [-10, 25])
def test_one_share_left_that_may_be_ours_rings_every_minute_and_is_not_sold(start, side, when):
    """F3. He closes it as told: nothing is left, nothing rings after the close."""
    w = start(side)
    _f3(w, when)
    rings = w.told(HAND)
    assert w.pos == up(w) and len(rings) >= 7 and all(n[1] == "urgent" and f"{up(w)} QQQ" in n[2] for n in rings)
    assert rings[0][0] <= "10:12:30" and not w.told("its share is gone from the account"), rings[0]
    sent = len(w.sent)
    T.by_hand(w, -up(w))
    w.run(120)
    quiet = len(w.told(HAND))
    w.at(16, 10)
    assert len(w.told(HAND)) == quiet and len(w.sent) == sent and w.pos == 0 and not w.books()
    assert not w.told("should not be there") and not w.unanswered() and not w.state["_acct_base"]


@SIDES
def test_kill_sells_the_share_nobody_can_tell(start, side):
    w = start(side)
    _f3(w, 25)
    w.make_kill()
    w.run(120)
    n = len(w.told(HAND))
    w.run(120)
    assert w.pos == 0 and not w.books() and len(w.told(HAND)) == n


@SIDES
@pytest.mark.parametrize("says", ["price", "NONE"])
def test_an_entry_he_closed_as_told_asks_for_its_price(start, side, says):
    """N1: no record of the entry, closed by hand: no new trade until he says the price, and it counts."""
    import os
    w = start(side)
    no_record(w, 10 ** 7)
    w.enter()
    T.by_hand(w, up(w))
    w.run(120)
    w.leave()
    w.run(60)
    assert w.told(HAND)
    T.by_hand(w, -2 * up(w))
    w.run(300)
    w.at(16, 10)
    T.next_morning(w)
    w.run(300)
    assert not w.unanswered() and w.pos == 0 and not w.books()
    assert blocked(w) == "the result of the last real trade is not known" and w.told("what the last real share was sold at")
    entry = lc.real_trades(lc._rows(), ("LIVE",))[-1]["open"]
    path = os.path.join(lc_out(), lc.SALE_FILE)
    with open(path, "w") as f:
        f.write("NONE" if says == "NONE" else str(entry - 2 * up(w)))
    os.utime(path, (w.wall, w.wall))
    blocked(w)
    assert blocked(w) is None or "result" not in blocked(w)
    assert lc.realized("2026-01-01", ("LIVE",))[0] == (0.0 if says == "NONE" else -2.0)


@SIDES
def test_an_entry_that_never_came_and_never_rang_asks_nothing(start, side):
    w = start(side)
    w.answer(("never", 10 ** 7))
    w.enter()
    w.run(200)
    w.leave()
    w.at(16, 10)
    T.next_morning(w)
    w.run(300)
    assert not w.unanswered() and "result" not in str(blocked(w)) and not w.told("was sold at")


def lc_out():
    from api import qqq_exec as qe
    return qe.OUT_DIR


@SIDES
@pytest.mark.parametrize("when", [-10, 25])
@pytest.mark.parametrize("how", ["lost", "never_all", "two_of_his"])
def test_his_own_sold_beside_our_exit_never_says_buy_back(start, side, when, how):
    """F4: the account is empty (or one of his is left), only the old count makes it look short."""
    w = start(side)
    T.opened(w)
    w.run(60)
    T.by_hand(w, up(w) * (2 if how == "two_of_his" else 1))
    w.run(150)
    his = -up(w) * (1 if how == "lost" else 2)
    if when < 0:
        T.by_hand(w, his)
        w.run(-when)
    if how == "never_all":
        w.answer(("never", 0))
    else:
        no_record(w, 10 ** 7)
    w.leave()
    if when > 0:
        w.run(when)
        T.by_hand(w, his)
    w.run(400)
    assert w.pos == 0 and not w.told("buy back") and not w.told("too many") and len(w.sent) == 2, w.notes
    w.at(16, 10)
    assert not w.told("should not be there") and not w.unanswered() and not w.books() and not w.state["_acct_base"]


def test_what_the_account_shows_decides_the_words(start, monkeypatch):
    w = start()
    T.opened(w)
    told = []
    monkeypatch.setattr(lc, "_tell", lambda st, key, text, prio, log: told.append((key.split(":")[0], text)))
    for at, raw, key, words in ((-1, 0, "all_gone", "do not buy or sell"), (-1, 1, "hand", "close QQQ by hand"),
                                (-2, -1, "wrong_side", "short 1 QQQ, buy back 1 share"),
                                (-1, -1, "wrong_side", "short 1 QQQ, buy back 1 share")):
        told.clear()
        lc._MEM["answers"].pop("hand", None)
        assert lc._wrong_side(w.state, w.adapter, at, raw, Q, lambda: w.wall)
        assert told[0][0] == key and words in told[0][1], told
    assert not lc._wrong_side(w.state, w.adapter, 1, 2, Q, lambda: w.wall)


def test_the_pretended_world_sends_like_the_program_and_leaves_no_open_batch(tmp_path, monkeypatch):
    """An open send batch left behind makes every later order of the same process go alone."""
    w = World(tmp_path, monkeypatch)
    assert qe._SEND_BATCH == {"items": None, "state": None}
    flushed, real = [], qe._flush_send_batch
    monkeypatch.setattr(qe, "_flush_send_batch", lambda st, its, log=print: (flushed.append(len(its)), real(st, its, log=log)))
    w.enter()
    assert flushed == [1] and w.sides() == ["BUY"]
    assert qe._SEND_BATCH == {"items": None, "state": None}
