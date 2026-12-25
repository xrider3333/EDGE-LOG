"""api/order_speed.py (board 203, OWNER 12-18: orders inside 1 second): the pure rules, and the
wait that ends at flat_by."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from api import order_speed as osp
from api import qqq_exec as qe

NY = ZoneInfo("America/New_York")
T0 = datetime(2026, 12, 18, 10, 55, tzinfo=NY).timestamp()       # the entry bar's start


def _lot(side="long", stop=664.16, **kw):
    return dict({"trade_id": "N-1", "side": side, "entry_stop_px": stop,
                 "entry_ref_time": "2026-12-18T10:55:00-05:00"}, **kw)


def _watch(lot, leg="NOISE"):
    now = [T0 + 400.0]
    hits = []
    w = osp.StopWatch(on_hit=hits.append, clock=lambda: now[0])
    w.arm([osp.watch_item(leg, lot)])
    return w, now, hits


def test_quiet_moments():
    b = 1_800_000_000 - 1_800_000_000 % 300
    assert [osp.near_order_moment(b + s) for s in (-9, -8, -0.1, 0, 2.4, 2.6, 100)] == \
        [False, True, True, True, True, False, False]
    flat = b + 240                                        # 15:59:00
    assert [osp.near_order_moment(flat + s, flat) for s in (-8.1, -7.9, 0, 2.4, 2.6)] == \
        [False, True, True, True, False]


def test_a_level_is_live_from_the_bar_after_the_entry_bar():
    it = osp.watch_item("NOISE", _lot())
    assert it["from_epoch"] == T0 + 300 and it["stop"] == 664.16 and it["target"] is None
    w, now, hits = _watch(_lot())
    now[0] = T0 + 200
    assert w.on_print(660.0, now[0], 659.9, 660.0, now[0]) == []      # the entry bar: not checked
    now[0] = T0 + 301
    assert w.on_print(664.16, now[0], 664.15, 664.17, now[0]) == ["NOISE"] and hits == [["NOISE"]]
    assert w.on_print(663.0, now[0], 662.9, 663.0, now[0]) == []      # one hit per trade
    h, = w.take()
    assert (h["kind"], h["level"], h["px"]) == ("stop", 664.16, 664.16) and w.take() == []


def test_one_odd_print_is_not_a_touch():
    w, now, _ = _watch(_lot())
    assert w.on_print(663.0, now[0], 668.0, 668.02, now[0]) == []     # the book says 668
    now[0] += 5
    assert w.on_print(663.0, now[0], 668.0, 668.02, now[0]) == []     # alone again
    now[0] += 1
    assert w.on_print(663.5, now[0], 668.0, 668.02, now[0]) == []   # two, against a fresh quote
    assert w.on_print(663.5, now[0], 664.3, 664.32, now[0]) == ["NOISE"]   # the quote is close
    w, now, _ = _watch(_lot())
    for bid, ask, at in ((0.0, 664.0, 0), (663.0, 662.0, 0), (663.0, 669.0, 0), (663.0, 663.1, -10),
                         (None, None, 0)):
        assert w.on_print(663.0, now[0], bid, ask, now[0] + at) == []     # no usable quote: alone
        now[0] += 3
    now[0] += 1
    w.on_print(663.0, now[0])
    assert w.on_print(663.0, now[0] + 0.5) == ["NOISE"]                   # ... or a second print
    w, now, _ = _watch(_lot())
    assert w.on_print(663.0, now[0] - 10, 663.0, 663.1, now[0]) == []      # a late report
    assert w.on_print(664.17, now[0], 664.1, 664.2, now[0]) == []          # above the stop


def test_short_and_orb_levels():
    w, now, _ = _watch(_lot("short", 670.0))
    assert w.on_print(669.99, now[0], 669.98, 670.0, now[0]) == []
    assert w.on_print(670.0, now[0], 669.98, 670.0, now[0]) == ["NOISE"]
    orb = _lot(levels={"stop_px": 667.83, "target_px": 710.71}, stop=659.25)
    w, now, _ = _watch(orb, "ORB")
    assert w.on_print(710.71, now[0], 710.70, 710.72, now[0]) == ["ORB"]
    assert w.take()[0]["kind"] == "target"
    w, now, _ = _watch(orb, "ORB")
    assert w.on_print(667.80, now[0], 667.79, 667.81, now[0]) == ["ORB"]    # the breakeven stop, not 659.25
    assert w.take()[0]["level"] == 667.83


def test_nothing_to_watch():
    for lot in (None, {}, _lot(stop=None), _lot(broker_closed={"ok": True}), _lot(entry_ref_time=None),
                _lot(trade_id=None), _lot(stop="nan")):
        assert osp.watch_item("NOISE", lot) is None


def test_a_hit_dies_with_its_trade():
    w, now, _ = _watch(_lot())
    w.on_print(660.0, now[0], 660.0, 660.1, now[0])
    w.arm([osp.watch_item("NOISE", _lot(trade_id="N-2"))])
    assert w.take() == []


def test_a_touch_is_handed_over_once_then_rests():
    w, now, hits = _watch(_lot())
    for i in range(20):
        w.on_print(660.0, now[0], 660.0, 660.1, now[0])
        w.take()
        w.arm([osp.watch_item("NOISE", _lot())])         # nothing could be sent: still open
        now[0] += 0.1
    assert len(hits) == 1
    now[0] += osp.COOLDOWN_S
    assert w.on_print(660.0, now[0], 660.0, 660.1, now[0]) == ["NOISE"]


def test_the_wait_ends_at_flat_by(monkeypatch):
    wall = [1_000_000.0 + 0.3]
    slept = []
    monkeypatch.setattr(qe.time, "time", lambda: wall[0])
    monkeypatch.setattr(qe, "_signals_mtime", lambda: None)

    def sleep(s):
        slept.append(s)
        wall[0] += s
    monkeypatch.setitem(qe._FLAT_BY_AT, "wall", 1_000_002.0)
    qe._wait_next_tick_body(sleep, None, None, None, None)
    assert wall[0] >= 1_000_002.0 and sum(slept) < 1.8
    monkeypatch.setitem(qe._FLAT_BY_AT, "wall", None)
    t = wall[0]
    qe._wait_next_tick_body(sleep, None, None, None, None)
    assert abs(wall[0] - t - qe.TICK_SEC) < 1e-6


def _clock(monkeypatch, at):
    wall, slept = [at], []
    monkeypatch.setattr(qe.time, "time", lambda: wall[0])
    monkeypatch.setattr(qe, "_signals_mtime", lambda: None)

    def sleep(s):
        slept.append(s)
        wall[0] += s
    return wall, slept, sleep


@pytest.mark.parametrize("late", [0.0, 0.01, 0.1, 0.5, 2.0, 4.9])
def test_flat_by_passed_during_a_tick_is_looked_at_at_once_and_only_once(monkeypatch, late):
    """2026-12-22: a tick began just before 15:59:00 and ended just after it, so the next look came 5 seconds later."""
    wall, slept, sleep = _clock(monkeypatch, 1_000_002.0 + late)
    monkeypatch.setitem(qe._FLAT_BY_AT, "wall", 1_000_002.0)
    monkeypatch.setitem(qe._FLAT_BY_AT, "seen", None)
    assert qe._wait_next_tick_body(sleep, None, None, None, None) is False
    assert slept == [] and wall[0] == 1_000_002.0 + late
    for _ in range(3):                                      # refused, or the tick failed: the normal pace, no tight loop
        t = wall[0]
        qe._wait_next_tick_body(sleep, None, None, None, None)
        assert abs(wall[0] - t - qe.TICK_SEC) < 1e-6


def test_no_extra_look_after_a_tick_that_started_past_flat_by(monkeypatch):
    flat = datetime(2026, 12, 18, 15, 59, tzinfo=NY)
    cfg, open_lot = {"session": {"flat_by": "15:59"}}, {"legs": {"ORB": {}}}
    monkeypatch.setitem(qe._FLAT_BY_AT, "wall", None)
    monkeypatch.setitem(qe._FLAT_BY_AT, "seen", None)
    # started 0.1 s before 15:59 and took 0.3 s: the next look is at once
    qe._note_flat_by(open_lot, cfg, flat - timedelta(seconds=0.1), "2026-12-18")
    wall, slept, sleep = _clock(monkeypatch, flat.timestamp() + 0.2)
    qe._wait_next_tick_body(sleep, None, None, None, None)
    assert slept == []
    # that tick starts past 15:59 and sends the close (or it is refused): five seconds as always
    qe._note_flat_by(open_lot, cfg, flat + timedelta(seconds=0.2), "2026-12-18")
    qe._wait_next_tick_body(sleep, None, None, None, None)
    assert abs(sum(slept) - qe.TICK_SEC) < 1e-6
    # the usual day: the wait ends at 15:59:00.005, the tick after it closes, no extra round follows
    monkeypatch.setitem(qe._FLAT_BY_AT, "seen", None)
    qe._note_flat_by(open_lot, cfg, flat - timedelta(seconds=2), "2026-12-18")
    wall[0] = flat.timestamp() - 1.5
    qe._wait_next_tick_body(sleep, None, None, None, None)
    assert flat.timestamp() < wall[0] < flat.timestamp() + 0.02
    qe._note_flat_by(open_lot, cfg, flat + timedelta(seconds=0.005), "2026-12-18")
    t = wall[0]
    qe._wait_next_tick_body(sleep, None, None, None, None)
    assert abs(wall[0] - t - qe.TICK_SEC) < 1e-6
    # the next day is a new closing moment
    nxt = flat + timedelta(days=3)
    qe._note_flat_by(open_lot, cfg, nxt - timedelta(seconds=0.1), "2026-12-21")
    wall[0], n = nxt.timestamp() + 0.4, len(slept)
    qe._wait_next_tick_body(sleep, None, None, None, None)
    assert len(slept) == n


def test_flat_by_is_noted_only_while_a_lot_closes_then():
    now = datetime(2026, 12, 18, 12, 0, tzinfo=NY)
    cfg = {"session": {"flat_by": "15:59"}}
    try:
        qe._note_flat_by({"legs": {"NOISE": {}}}, cfg, now, "2026-12-18")
        assert qe._FLAT_BY_AT["wall"] == datetime(2026, 12, 18, 15, 59, tzinfo=NY).timestamp()
        qe._note_flat_by({"legs": {}}, cfg, now, "2026-12-18")
        assert qe._FLAT_BY_AT["wall"] is None
        qe._note_flat_by({"legs": {"NOISE": {}}, "flat_by_done_date": "2026-12-18"}, cfg, now, "2026-12-18")
        assert qe._FLAT_BY_AT["wall"] is None
    finally:
        qe._FLAT_BY_AT.update(wall=None, seen=None)
