"""Board 460: the real-money copy (api/live_copy.py). No network but loopback, no key, no order."""
import json
import os
import socket
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from api import live_copy as lc
from api import order_speed
from api import ownbar
from api import qqq_exec as qe
from api import webull_orders as WO

NOOP = lambda *a, **k: None  # noqa: E731
NY = ZoneInfo("America/New_York")
NOW = datetime(2026, 11, 18, 10, 1, 0, tzinfo=NY)            # a Wednesday, in session
T = NOW.timestamp()
ENTRY = {"leg": "ORB_R6", "event": "ENTRY"}         # the name in the signal program's own rows


@pytest.fixture
def copy_env(monkeypatch):
    monkeypatch.setenv("EDGELOG_QQQ_ROLE", "live_copy")
    clean = {"since": None, "book_ok": False, "book_at": 0.0, "unwatched": None, "login": None, "login_at": 0,
             "blind": None, "close_only": None, "sale": False, "sale_tries": [], "sighted": None}
    lc._MEM.update(clean)
    monkeypatch.setattr("api.first_bar.why_not", lambda *a: None)       # tests/test_first_bar.py
    yield
    lc._MEM.update(clean)


def _good(home):
    d = os.path.join(str(home), "qqq_live")
    os.makedirs(d, exist_ok=True)
    cfg = {"shares": {"ORB": 1, "NOISE": 0, "DIP_RSI": 0}, "kill_file": os.path.join(d, "KILL"),
           "broker_open_resend_window_min": 1, **lc.LIMITS,
           "live": {"base_shares": {"ORB": 1}, "max_shares": {"ORB": 1}, "daily_loss_pct": 0, "weekly_loss_pct": 0}}
    orders = {"mode": "LIVE", "state_path": os.path.join(d, "orders_state.json"),
              "kill_file": os.path.join(d, "ORDERS_KILL"), "arm_live_file": os.path.join(d, "ARM_LIVE"),
              "rails": {"max_shares_per_leg": 1, "max_total_position_shares": 1, "live_legs": []}}
    return [str(home), d, cfg, orders, os.path.join(d, "orders_config.json"), lc.WAKE_PORT, "local"]


def test_guard_accepts_only_its_own_settings(tmp_path):
    a = _good(tmp_path)
    assert lc.refusals(*a) == []
    a[3]["rails"]["live_legs"] = ["ORB"]
    assert lc.refusals(*a) == []


def _set(path, value):
    def go(a):
        d = a[path[0]]
        for k in path[1:-1]:
            d = d[k]
        if len(path) == 1:
            a[path[0]] = value
        else:
            d[path[-1]] = value
    return go


@pytest.mark.parametrize("change", [
    _set((2, "shares", "NOISE"), 10), _set((2, "shares", "ORB"), 2), _set((2, "shares", "ORB"), True),
    _set((2, "shares", "ORB"), 1.0), _set((2, "live", "base_shares"), {}),
    _set((2, "live", "max_shares"), {"ORB": 3}), _set((2, "size_mode"), "nt_notional"),
    _set((2, "signal_source"), "ninjatrader"), _set((2, "broker_open_resend_window_min"), 10), _set((3, "mode"), "PAPER"), _set((3, "mode"), "OFF"),
    _set((3, "rails", "max_shares_per_leg"), 60), _set((3, "rails", "max_total_position_shares"), 85),
    _set((3, "rails", "live_legs"), ["ORB", "NOISE"]), _set((3, "rails", "live_legs"), ["ORB", "REALTEST"]), _set((5,), 47616), _set((6,), "firestore")])
def test_guard_refuses_every_other_setting(tmp_path, change):
    a = _good(tmp_path)
    change(a)
    assert lc.refusals(*a)


@pytest.mark.parametrize("which", ["state_path", "kill_file", "arm_live_file"])
def test_guard_refuses_a_folder_of_the_paper_program(tmp_path, which):
    a = _good(tmp_path)
    a[3][which] = str(tmp_path / "webull_orders" / "x")
    assert any("is not inside" in x for x in lc.refusals(*a))
    b = _good(tmp_path)
    b[1] = str(tmp_path / "qqq_exec")
    assert lc.refusals(*b)
    c = _good(tmp_path)
    c[2]["kill_file"] = str(tmp_path / "qqq_live" / ".." / "qqq_exec" / "KILL")
    assert lc.refusals(*c)


def test_paper_program_refuses_real_orders(tmp_path, monkeypatch):
    monkeypatch.delenv("EDGELOG_QQQ_ROLE", raising=False)
    monkeypatch.setattr(WO, "load_config", lambda path=None: {"mode": "LIVE"})
    lines = []
    monkeypatch.setattr(qe, "_enter_host_slot", lambda **k: pytest.fail("started"))
    qe.qqq_exec_thread(None, ["u"], log=lines.append)
    assert any("never sends real orders" in x for x in lines)
    monkeypatch.setattr(WO, "load_config", lambda path=None: {"mode": "PAPER"})
    assert lc.start_refusals(str(tmp_path), str(tmp_path / "qqq_exec"), dict, "local") == []
    assert lc.start_refusals(str(tmp_path), str(tmp_path / "qqq_live"), dict, "local")


def test_copy_without_its_settings_files_does_not_start(tmp_path, copy_env, monkeypatch):
    monkeypatch.setattr(WO, "DEFAULT_CONFIG_PATH", str(tmp_path / "qqq_live" / "orders_config.json"))
    bad = lc.start_refusals(str(tmp_path), str(tmp_path / "qqq_live"), lambda: pytest.fail("read"), "local")
    assert bad and "missing" in bad[0]


# -- prices and wake-up ---------------------------------------------------------------------------
def _port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class _Slow:
    start = stop = lambda self: None  # noqa: E731

    def __init__(self, ok=False):
        self.ok = ok

    def works(self):
        return self.ok


def test_relay_over_the_real_ports(tmp_path, monkeypatch):
    p, w = _port(), _port()
    monkeypatch.setattr(lc, "PRICE_PORT", p)
    monkeypatch.setattr(lc, "WAKE_PORT", w)
    got = []
    s = lc.RelayStream(["QQQ"], log=NOOP, port=p, slow=_Slow())
    s.on_print = lambda *a: got.append(a)
    s.start()
    woken = ownbar.WakeSocket(w)
    try:
        now = time.time()
        off = lc.Relay(str(tmp_path))
        off.price(500.0, now, 499.99, 500.01, now)               # no copy installed: nothing sent
        off.wake(b"ORB:1")
        assert woken.wait(0.2) is None and s.age() is None and not s.is_fresh()
        (tmp_path / "qqq_live").mkdir()
        (tmp_path / "qqq_live" / "config.json").write_text("{}")
        r = lc.Relay(str(tmp_path))
        r.price(500.0, now, 499.99, 500.01, now)
        r.wake(b"ORB:1")
        assert woken.wait(1.0) == b"ORB:1"
        end = time.time() + 2
        while not got and time.time() < end:
            time.sleep(0.01)
        assert got == [(500.0, now, 499.99, 500.01, now)]
        assert s.is_fresh() and s.last_trade()["price"] == 500.0 and s.last_quote()["bid"] == 499.99
    finally:
        woken.close()
        s.stop()


def test_quotes_keep_the_prices_fresh_and_bad_messages_do_not():
    clock = [1000.0]
    s = lc.RelayStream(log=NOOP, clock=lambda: clock[0], slow=_Slow())
    s.feed(json.dumps({"p": 500.0, "t": 1000.0, "w": 1000.0}))
    clock[0] = 1006.0
    assert not s.is_fresh()
    s.feed(json.dumps({"p": 501.0, "t": 1000.0, "w": 1000.0}))   # a message that waited too long
    assert not s.is_fresh() and s.last_trade()["price"] == 500.0
    s.feed(json.dumps({"b": 500.0, "a": 500.02, "q": 1006.0, "w": 1006.0}))
    assert s.is_fresh() and s.last_trade()["age"] == 6.0
    s.feed(json.dumps({"p": float("nan"), "t": 1006.0, "w": 1006.0}))
    assert s.last_trade()["price"] == 500.0


def test_attach_feeds_the_stop_watch_first_and_survives_its_fault(tmp_path, monkeypatch):
    monkeypatch.delenv("EDGELOG_QQQ_ROLE", raising=False)
    seen = []
    monkeypatch.setitem(lc._RELAY, "r", type("R", (), {
        "price": lambda self, *a: seen.append("relay"), "quote": NOOP})())

    class S:
        pass
    s = S()
    lc.attach(s, lambda *a: seen.append("watch"), str(tmp_path))
    s.on_print(500.0, 1.0)
    assert seen == ["watch", "relay"]
    lc.attach(s, lambda *a: 1 / 0, str(tmp_path))
    with pytest.raises(ZeroDivisionError):
        s.on_print(500.0, 1.0)
    assert seen[-1] == "relay"


# -- the copy's own slower price ----------------------------------------------------------------------
def test_slow_price_closes_the_gap_only_when_needed():
    clock, prints, asked = [T], [], []
    watch = order_speed.StopWatch(clock=lambda: clock[0])
    s = lc.RelayStream(log=NOOP, clock=lambda: clock[0], slow=_Slow())
    s.on_print = lambda *a: prints.append(watch.on_print(*a))
    snap = {"price": "497.90", "last_trade_time": T * 1000}

    def ask():
        asked.append(1)
        return dict(snap, last_trade_time=(clock[0] - snap.get("age", 0.0)) * 1000)
    p = lc.SlowPrice(s, log=NOOP, clock=lambda: clock[0], make=lambda: ask,
                     watched=lambda: bool(watch.armed()))
    assert p.step() is False and not asked                       # nothing is watched
    watch.arm([{"leg": "ORB", "trade_id": "t", "long": True, "stop": 498.0, "target": None,
                "from_epoch": T - 60}])
    s.feed(json.dumps({"p": 499.0, "t": T, "w": T}))
    assert p.step() is False and not asked                       # the passed-on prices are fresh
    clock[0] = T + 4
    s.feed(json.dumps({"b": 489.9, "a": 490.1, "q": T + 4, "w": T + 4}))
    assert s.is_fresh()                                          # quotes run, trades stopped (S7)
    snap["age"] = 3.5
    assert p.step() is False and not p.works() and asked         # too old for the stop watch: no price
    snap["age"] = 0.0
    assert p.step() is True and prints[-1] == []                 # one print alone is no touch
    clock[0] = T + 5
    assert p.step() is True and prints[-1] == ["ORB"] and p.works()


def test_slow_price_backs_off_after_a_failure_or_a_hang(monkeypatch):
    monkeypatch.setattr(lc, "SLOW_TIMEOUT_S", 0.05)
    clock, n = [T], []
    s = lc.RelayStream(log=NOOP, clock=lambda: clock[0], slow=_Slow())

    def hang():
        n.append(1)
        time.sleep(0.5)
    p = lc.SlowPrice(s, log=NOOP, clock=lambda: clock[0], make=lambda: hang, watched=lambda: True)
    assert p.step() is False and p.step() is False and len(n) == 1
    clock[0] += lc.SLOW_BACKOFF_S + 1
    p.step()
    assert len(n) == 2


def test_slow_price_signs_in_again_only_when_webull_refused_it():
    clock, made, err = [T], [], ["connection reset"]
    s = lc.RelayStream(log=NOOP, clock=lambda: clock[0], slow=_Slow())

    def ask():
        raise RuntimeError(err[0])

    def go(n, make):
        p = lc.SlowPrice(s, log=NOOP, clock=lambda: clock[0], make=make, watched=lambda: True)
        for _ in range(n):
            assert p.step() is False
            clock[0] += lc.SLOW_BACKOFF_S + 1
        return p
    good = lambda: made.append(1) or ask  # noqa: E731
    assert go(9, good).failed == 9 and len(made) == 1             # no network: the client stays
    made.clear()
    err[0] = "HTTP Status: 401 UNAUTHORIZED"
    go(9, good)
    assert len(made) == 2                                         # refused: twice in 10 minutes at most
    made.clear()

    def hung():
        made.append(1)
        raise TimeoutError("no answer within 18 s")
    go(9, hung)
    assert len(made) == 2


def test_kill_file_removed_with_a_final_order_compares_again(copy_env, monkeypatch):
    kb = {"last_try": T, "last_order": {"client_order_id": "x", "final": "REJECTED"}}
    lc._MEM["book_ok"] = True
    assert lc.keep_kill(kb) == {} and lc._MEM["book_ok"] is False
    lc._MEM["book_ok"] = True
    monkeypatch.delenv("EDGELOG_QQQ_ROLE")
    assert lc.keep_kill(kb) == {} and lc._MEM["book_ok"] is True


def test_snapshot_fields():
    assert lc.read_snapshot({"close": "500.1", "last_trade_time": 1.7e12, "bid": "500", "ask": "500.2",
                             "quote_time": 1.7e12}) == (500.1, 1.7e9, 500.0, 500.2, 1.7e9)
    assert lc.read_snapshot(None)[0] is None and lc.read_snapshot({"price": 0})[0] is None


# -- in the tick -----------------------------------------------------------------------------------------
OK = {"shares": {"ORB": 1}, "broker_open_resend_window_min": 1, **lc.LIMITS,
      "live": {"base_shares": {"ORB": 1}, "max_shares": {"ORB": 1}, "daily_loss_pct": 0, "weekly_loss_pct": 0}}


@pytest.fixture
def told(monkeypatch):
    out = []
    monkeypatch.setattr(lc, "_tell", lambda state, key, problem, prio, log: out.append((key, prio)))
    return out


def _stream(monkeypatch, fresh, slow=False):
    s = type("S", (), {"is_fresh": lambda self: fresh[0], "slow": _Slow(slow)})()
    monkeypatch.setattr(qe, "_qqq_stream_instance", lambda: s)


def test_old_prices_block_entries_and_tell_after_30_s(copy_env, monkeypatch, told):
    fresh, clock = [True], [T]
    _stream(monkeypatch, fresh)
    ask = lambda st: lc.block_entries(st, OK, NOW, log=NOOP, clock=lambda: clock[0])  # noqa: E731
    assert ask({}) is None
    fresh[0] = False
    assert "older than 5 s" in ask({}) and told == []
    clock[0] += 31
    assert ask({}) and told == [("prices", "high")]
    lc.entry_lost({}, [ENTRY], "x", log=NOOP)
    assert told[-1] == ("entry", "high")
    fresh[0] = True
    assert ask({}) is None and lc._MEM["since"] is None


def test_held_trade_without_trade_prices_rings_although_quotes_run(copy_env, monkeypatch, told):
    watch = order_speed.StopWatch(clock=lambda: T)
    monkeypatch.setattr(qe, "_STOP_WATCH", watch)
    watch.arm([{"leg": "ORB", "trade_id": "t", "long": True, "stop": 498.0, "target": None, "from_epoch": T}])
    age, slow = [1.0], _Slow()
    slow.last_ok = None
    s = type("S", (), {"trade_age": lambda self: age[0], "is_fresh": lambda self: True, "slow": slow})()
    monkeypatch.setattr(qe, "_qqq_stream_instance", lambda: s)
    go = lambda dt: lc.watch_note({"legs": {"ORB": _lot()}}, {"session": {}}, NOW, log=NOOP,  # noqa: E731
                                  clock=lambda: T + dt)
    go(0)
    age[0] = 9.0
    go(10), go(39)
    assert told == []
    slow.last_ok = T + 35                                         # the slow price reached the watch
    go(41), go(64)
    assert told == []
    go(66)
    assert told == [("held_blind", "urgent")]


def test_changed_size_blocks_entries_and_the_paper_program_is_never_blocked(copy_env, monkeypatch, told):
    _stream(monkeypatch, [True])
    assert lc.block_entries({}, dict(OK, shares={"ORB": 2}), NOW, log=NOOP) and told
    monkeypatch.delenv("EDGELOG_QQQ_ROLE")
    assert lc.block_entries({}, dict(OK, shares={"ORB": 10}), NOW, log=NOOP) is None


def test_no_block_before_the_open(copy_env, monkeypatch, told):
    _stream(monkeypatch, [False])
    assert lc.block_entries({}, OK, NOW.replace(hour=9, minute=27), log=NOOP) is None


def _lot():
    return {"leg": "ORB", "trade_id": "t1", "side": "long", "shares_remaining": 1, "entry_px": 500.0,
            "entry_stop_px": 498.0, "entry_ref_time": NOW.replace(hour=9, minute=35, second=0).isoformat()}


def test_rehearsal_writes_the_stop_down_once_and_sends_nothing(copy_env, tmp_path, monkeypatch):
    watch = order_speed.StopWatch(clock=lambda: T)
    monkeypatch.setattr(qe, "_STOP_WATCH", watch)
    monkeypatch.setattr(qe, "OUT_DIR", str(tmp_path))
    monkeypatch.setattr(qe, "_mirror_to_broker", lambda *a, **k: pytest.fail("an order in the rehearsal"))
    cfg = {"live": {"stop_watch": True}, "session": {"flat_by": "15:59"}, "orb_resting": {"mode": "log_only"}}
    state = {"legs": {"ORB": _lot()}}
    qe._stop_watch_arm(state, cfg, NOW, True)
    assert watch.on_print(497.98, T, 497.97, 497.99, T) == ["ORB"]
    qe._stop_watch_step(state, cfg, NOW, log=NOOP)
    assert (tmp_path / "rehearsal_stops.csv").read_text().count("t1") == 1
    assert "broker_closed" not in state["legs"]["ORB"]
    qe._stop_watch_arm(state, cfg, NOW, True)
    assert watch.armed() == {}
    monkeypatch.delenv("EDGELOG_QQQ_ROLE")
    qe._stop_watch_arm({"legs": {"ORB": _lot()}}, cfg, NOW, True)
    assert watch.armed() == {}                                   # OFF without the role: as before


def test_rehearsal_order_is_written_with_its_times_and_not_sent(copy_env, monkeypatch, tmp_path):
    monkeypatch.setattr(qe.webull_orders, "_now_ny", lambda: NOW)    # in the session at any hour
    monkeypatch.setattr(qe, "BROKER_ORDERS_CSV", str(tmp_path / "broker_orders.csv"))
    qe._mirror_to_broker({}, leg="ORB", side="long", shares=1, shadow_px=500.0, intent="OPEN", ts="x",
                         trade_id="ORB_1-20261118T143500Z-L", log=NOOP)
    row = (tmp_path / "broker_orders.csv").read_text().splitlines()
    d = dict(zip(row[0].split(","), row[1].split(",")))
    assert d["mode"] == "OFF" and d["sent"] == "False" and float(d["send_ts"]) > 0


def test_phone_in_the_rehearsal_only_its_own_notes(copy_env):
    assert lc.mute("QQQ fill: ORB bought", "OFF") and not lc.mute("QQQ real money: rehearsal", "OFF")
    assert not lc.mute("QQQ fill: ORB bought", "LIVE")


def test_copy_listens_and_uses_the_relay(copy_env, monkeypatch):
    monkeypatch.setenv("EDGELOG_OWNBAR_DECIDE", "1")
    assert qe._ownbar_active_cached() is True


def test_keel_never_learns_from_the_copy(copy_env, monkeypatch):
    monkeypatch.setattr(qe, "_all_broker_orders_from_csv", lambda *a, **k: pytest.fail("read"))
    qe._maybe_emit_keel_closes({"_keel_closes": [{"x": 1}]}, log=NOOP)


# -- real money: book, watch, login, KILL -----------------------------------------------------------
class _Adapter:
    """Only what the checks read."""

    def __init__(self, booked=0, mode="LIVE", unanswered=(), order="FILLED"):
        self.cfg, self._state, self._clients = {"rails": {"live_legs": ["ORB"]}}, {}, {mode: "signed in"}
        self.booked, self.mode, self.unanswered, self.order = booked, mode, list(unanswered), order
        self.order_v3 = self
        self.arm = ""
        self.placed = 0
        self._lock, self.saved, self.busy = threading.RLock(), 0, False

    def _save_state(self):
        self.saved += 1

    def apply_unacked_close_fill(self, leg, qty):
        if self.busy:
            return None
        self.booked -= qty if self.booked > 0 else -qty
        return {"sent": qty}

    def effective_mode(self):
        return self.mode, ""

    def _arm_file(self):
        return self.arm

    def _held_legs(self, state):
        return {"ORB": self.booked} if self.booked else {}

    def status(self):
        return {"broker_sent_positions": {"ORB": {"symbol": "QQQ", "qty": self.booked}}}

    def _unanswered_orders(self, state):
        return self.unanswered

    def _client(self, mode):
        return self

    def _account_id(self, mode, client):
        return "ACCT1"

    def get_order_detail(self, account, coid):
        if self.order is None:
            raise RuntimeError("not found")
        return {"client_order_id": coid, "orders": [{"client_order_id": coid, "status": self.order}]}

    def place_order(self, account, orders):
        self.placed += 1
        return {}


@pytest.fixture
def real(copy_env, monkeypatch, told):
    at = [0.0]
    a = _Adapter()
    monkeypatch.setattr(qe, "_get_broker_adapter", lambda log=print: a)
    monkeypatch.setattr(qe, "_positions_with_timeout", lambda x, log=print: {
        "broker": None if at[0] is None else {"QQQ": at[0]}})
    a.at = at
    return a


@pytest.mark.parametrize("at,booked,lots,ok", [
    (0, 0, 0, True), (1, 1, 1, True), (3, 0, 0, False), (1, 1, 0, False), (0, 1, 1, False),
    (0, 0, 1, False), (None, 0, 0, False)])
def test_no_entry_until_account_gateway_and_book_agree(real, told, at, booked, lots, ok):
    real.at[0], real.booked = at, booked
    real._state["believed_positions"] = {"ORB": {"qty": booked}}
    state = {"legs": {"ORB": _lot()} if lots else {}}
    why = lc.book_check(state, real, log=NOOP, clock=lambda: T)
    assert (why is None) == ok and lc._MEM["book_ok"] == ok
    assert bool(told) == (at is None or (not ok and bool(at or booked)))
    if not ok:                                                    # looks again after 30 s, not before
        real.at[0], real.booked = 0, 0
        assert lc.book_check({}, real, log=NOOP, clock=lambda: T + 5)
        assert lc.book_check({}, real, log=NOOP, clock=lambda: T + 31) is None


def test_open_trade_without_a_live_watch_rings_after_a_minute(real, told, monkeypatch):
    monkeypatch.setattr(qe, "_STOP_WATCH", order_speed.StopWatch(clock=lambda: T))
    cfg, state = {"session": {"flat_by": "15:59"}}, {"legs": {"ORB": _lot()}}
    lc.watch_note(state, cfg, NOW, log=NOOP, clock=lambda: T)
    lc.watch_note(state, cfg, NOW, log=NOOP, clock=lambda: T + 59)
    assert told == []
    lc.watch_note(state, cfg, NOW, log=NOOP, clock=lambda: T + 61)
    assert told == [("unwatched", "urgent")]


def test_unconfirmed_entry_rings_although_the_watch_is_armed(real, told, monkeypatch):
    monkeypatch.setattr(qe, "_STOP_WATCH", type("W", (), {"armed": lambda self: ["ORB"]})())
    monkeypatch.setattr(lc, "_blind_note", NOOP)
    sure = [True]
    monkeypatch.setattr(qe, "_resting_entry_confirmed", lambda a, lot, leg=None: (sure[0], "x"))
    state, go = {"legs": {"ORB": _lot()}}, lambda dt: lc.watch_note(  # noqa: E731
        state, {"session": {}}, NOW, log=NOOP, clock=lambda: T + dt)
    go(0), go(99)
    assert told == []
    sure[0] = False
    go(100), go(159)
    assert told == []
    go(161)
    assert told == [("unwatched", "urgent")]


def test_rehearsal_trade_left_in_the_gateway_is_forgotten(real, told):
    real._state.update(believed_positions={"ORB": {"qty": 1}}, open_legs={"ORB": True})
    assert lc.book_check({"legs": {"ORB": _lot()}}, real, log=NOOP, clock=lambda: T)     # still open in the book
    assert real._state["open_legs"]
    assert lc.book_check({"legs": {}}, real, log=NOOP, clock=lambda: T + 31) is None
    assert not real._state["open_legs"] and not real._state["believed_positions"] and real.saved == 1


def test_sign_in_at_most_twice_in_ten_minutes():
    clock, n, tries = [T], [0], []

    def build(err="ERROR_INIT_TOKEN"):
        n[0] += 1
        if err:
            raise RuntimeError(err)
        return "client"
    go = lambda b=build: lc.sign_in(b, tries, clock=lambda: clock[0])  # noqa: E731
    for _ in range(9):
        with pytest.raises(RuntimeError):
            go()
        clock[0] += 5
    assert n[0] == 2
    clock[0] = T + 601
    assert go(lambda: build(None)) == "client" and n[0] == 3
    tries.clear()
    for _ in range(5):                                            # no network: not a sign-in
        with pytest.raises(RuntimeError):
            go(lambda: build("connection timed out"))
    assert n[0] == 8 and tries == []


def test_refused_login_signs_in_again_once(real, told, monkeypatch):
    bad = {"ok": False, "http_status": 401, "reason": "x"}
    assert lc.login_check(real, {"ok": False, "http_status": 417}, clock=lambda: T, log=NOOP) is False
    assert lc.login_check(real, bad, clock=lambda: T, log=NOOP) is True and real._clients == {}
    real._clients["LIVE"] = "again"
    assert lc.login_check(real, bad, clock=lambda: T + 60, log=NOOP) is False and real._clients
    lc.watch_note({}, {}, NOW, log=NOOP)
    assert told == [("login", "urgent")]
    monkeypatch.delenv("EDGELOG_QQQ_ROLE")
    assert lc.login_check(real, bad, clock=lambda: T + 9999, log=NOOP) is False


def test_armed_but_off_is_real_and_rings(real, told, monkeypatch, tmp_path):
    real.mode = "OFF"
    assert lc.rehearsing("OFF") and lc.mute("QQQ fill: ORB", "OFF") and not lc.at_stake()
    real.arm = str(tmp_path)                                      # ARM_LIVE is there, the key is not
    assert lc.at_stake() and not lc.rehearsing("OFF") and not lc.mute("QQQ book: sell failed", "OFF")
    lc.watch_note({}, {}, NOW, log=NOOP)
    assert told == [("armed_off", "urgent")]
    real.arm, real.booked = "", 1                                 # or a real share is booked
    assert lc.at_stake() and not lc.mute("QQQ book: sell failed", "OFF")


def _files(tmp_path, monkeypatch, shares, orders_state):
    a = _good(tmp_path)
    a[2]["shares"]["ORB"] = shares
    monkeypatch.setattr(WO, "DEFAULT_CONFIG_PATH", a[4])
    monkeypatch.setattr(WO, "load_config", lambda path=None: a[3])
    monkeypatch.setattr(ownbar, "exec_port", lambda: lc.WAKE_PORT)
    for p in (a[4], os.path.join(a[1], "config.json")):
        with open(p, "w", encoding="utf-8") as f:
            f.write("{}")
    if orders_state is not None:
        with open(os.path.join(a[1], "orders_state.LIVE.json"), "w", encoding="utf-8") as f:
            f.write(orders_state)
    return a, lambda: lc.start_refusals(a[0], a[1], lambda: a[2], "local")


HOLDS = json.dumps({"broker_sent_positions": {"ORB": {"symbol": "QQQ", "qty": 1}}})


@pytest.mark.parametrize("orders_state", [None, "{}", HOLDS, "broken"])
def test_wrong_size_with_a_real_share_starts_for_closes_only(copy_env, told, tmp_path, monkeypatch, orders_state):
    share = orders_state in (HOLDS, "broken")
    a, start = _files(tmp_path, monkeypatch, 2, orders_state)
    assert (start() == []) == share and bool(lc._MEM["close_only"]) == share
    if share:
        assert "not 1" in lc.block_entries({}, OK, NOW, log=NOOP) and told == [("close_only", "urgent")]
        a[3]["mode"] = "PAPER"                                    # wrong place or mode: never
        assert start()


def test_a_refused_start_rings_once_a_day(copy_env, tmp_path):
    (tmp_path / "qqq_live").mkdir()
    out = []
    send = lambda note, log=None: out.append(note) or True  # noqa: E731
    for _ in range(3):
        lc.tell_refused(str(tmp_path), ["wrong size"], log=NOOP, send=send)
    assert len(out) == 1 and out[0]["priority"] == "default"
    (tmp_path / "qqq_live" / "orders_state.LIVE.json").write_text(HOLDS)
    lc.tell_refused(str(tmp_path), ["other"], log=NOOP, send=send)
    assert len(out) == 2 and out[1]["priority"] == "urgent" and "REAL share" in out[1]["title"] + out[1]["message"]


def test_unknown_position_answer_is_not_zero(copy_env, monkeypatch):
    r = lambda x: type("R", (), {"json": lambda self: x})()  # noqa: E731
    line = {"symbol": "QQQ", "quantity": "1", "side": "SHORT"}
    assert WO._positions_strict(r([])) == {} and WO._positions_strict(r({"data": []})) == {}
    assert WO._positions_strict(r([line])) == WO._positions_strict(r({"data": [line]})) == {"QQQ": -1.0}
    for bad in (None, "x", {}, {"code": "X", "msg": "later"}, [{"code": "X"}], [{"symbol": "QQQ"}], {"data": None}):
        with pytest.raises((ValueError, TypeError)):
            WO._positions_strict(r(bad))
        assert WO._positions_from_response(r(bad)) == {}          # the paper program reads as before
    cfg = {"mode": "OFF"}
    assert WO.OrderAdapter(config=dict(cfg), log=NOOP)._read_positions is WO._positions_strict
    monkeypatch.delenv("EDGELOG_QQQ_ROLE")
    assert WO.OrderAdapter(config=dict(cfg), log=NOOP)._read_positions is WO._positions_from_response


def _kill(real, monkeypatch, tmp_path):
    kill = tmp_path / "KILL"
    kill.write_text("")
    clock = [T]
    monkeypatch.setattr(qe.time, "time", lambda: clock[0])
    monkeypatch.setattr(qe, "BROKER_ORDERS_CSV", str(tmp_path / "broker_orders.csv"))
    monkeypatch.setattr(qe, "save_state", lambda s, **k: True)
    monkeypatch.setattr(qe, "_say", NOOP)
    state = {"events": []}

    def go():
        clock[0] += 31
        from datetime import timedelta
        return qe.kill_from_broker(state, {"kill_file": str(kill)}, NOW + timedelta(seconds=clock[0] - T), log=NOOP)
    return state, go


def test_kill_never_sends_a_second_order_over_an_open_one(real, told, monkeypatch, tmp_path):
    state, go = _kill(real, monkeypatch, tmp_path)
    real.at[0], real.order = 1.0, "SUBMITTED"
    assert go() == "armed" and go() == "sent" and real.placed == 1
    assert [go() for _ in range(3)] == ["order open"] * 3 and real.placed == 1
    assert ("kill_waits", "urgent") in told
    real.order = "FILLED"
    assert go() == "order open"                                   # final: the position is read next time
    real.at[0] = 0.0
    assert go() == "zero once"
    real.at[0] = 1.0                                              # the 0 was wrong: the share is there
    assert go() == "sent" and real.placed == 2
    real.at[0] = 0.0
    assert [go() for _ in range(4)] == ["order open", "zero once", "flat", "confirmed"] and real.placed == 2
    real.at[0] = 1.0                                              # a late fill after "flat"
    assert go() == "sent" and real.placed == 3


def test_kill_books_what_it_sold_and_sells_alone(real, told, monkeypatch, tmp_path):
    state, go = _kill(real, monkeypatch, tmp_path)
    real.at[0] = real.booked = 1
    q = {"ORB:CLOSE:t": {"intent": "CLOSE"}}
    assert go() == "armed" and lc.one_seller(state, q) is False   # until its own order the queue may sell
    assert go() == "sent" and lc.one_seller(state, q) is True and q == {}
    real.at[0], real.busy = 0.0, True
    assert go() == "order open" and real.booked == 1              # books busy: asked again
    real.busy = False
    assert go() == "order open" and real.booked == 0
    assert [go(), go()] == ["zero once", "flat"] and real.placed == 1


def test_kill_file_removed_and_put_back_keeps_the_open_order(real, told, monkeypatch, tmp_path):
    state, go = _kill(real, monkeypatch, tmp_path)
    real.at[0], real.order = 1.0, "SUBMITTED"
    assert go() == "armed" and go() == "sent"
    (tmp_path / "KILL").unlink()
    assert go() is None and go() is None and lc.kill_open(state["_kill_broker"])
    q = {"k": {"intent": "CLOSE"}}
    assert lc.one_seller(state, q) is True and q                  # held back, not dropped
    monkeypatch.setattr(lc, "size_refusals", lambda cfg: [])
    ask = lambda dt: lc.block_entries(state, {}, NOW, log=NOOP, clock=lambda: T + dt)  # noqa: E731
    assert "kill order" in ask(0) and ("kill_waits", "urgent") in told
    (tmp_path / "KILL").write_text("")
    assert go() == "armed" and go() == "order open" and real.placed == 1
    real.order = "FILLED"
    assert go() == "order open" and go() == "sent" and real.placed == 2
    monkeypatch.delenv("EDGELOG_QQQ_ROLE")                        # the paper program forgets as before
    assert lc.keep_kill(state["_kill_broker"]) == {} and lc.one_seller(state, q) is False


def test_kill_waits_for_a_queued_close(real, told, monkeypatch, tmp_path):
    state, go = _kill(real, monkeypatch, tmp_path)
    real.at[0], real.unanswered = 1.0, ["c1"]
    assert go() == "armed" and go() == "order open" and real.placed == 0
    real.unanswered = []
    assert go() == "sent" and real.placed == 1


def test_close_goes_out_without_a_price(copy_env, monkeypatch):
    sent = []
    monkeypatch.setattr(qe, "_exit_price_for_leg", lambda leg, log=print: (None, None))
    monkeypatch.setattr(qe, "_reduce_lot", lambda *a, **k: sent.append(a))
    monkeypatch.setattr(qe, "_cancel_resting_for_flatten", NOOP)
    monkeypatch.setattr(qe, "_internal_cross_for_flatten", lambda *a, **k: {})
    monkeypatch.setattr(qe, "_qqq_stream_instance", lambda: None)
    state = {"legs": {"ORB": dict(_lot(), nq_qty_remaining=1)}}
    qe._close_all(state, {}, "EOD", None, None, log=NOOP, nowdt=NOW)
    assert len(sent) == 1 and sent[0][5] == 500.0
    monkeypatch.delenv("EDGELOG_QQQ_ROLE")
    qe._close_all(state, {}, "EOD", None, None, log=NOOP, nowdt=NOW)
    assert len(sent) == 1                                         # paper program: as before


# -- tools ----------------------------------------------------------------------------------------------
def test_deploy_sees_the_copy(monkeypatch):
    from tools import box_deploy as bd
    files, says = {}, [0, "none"]
    monkeypatch.setattr(bd, "_ssh", lambda *a, **k: type("R", (), {"returncode": says[0], "stdout": says[1]})())
    monkeypatch.setattr(bd, "_read_remote_json", lambda p: files.get(os.path.basename(p)))
    assert bd._copy_check() == (False, [])
    says[:] = [255, ""]                                           # ssh failed: not "not installed"
    assert bd._copy_check()[1]
    says[:] = [0, "there"]
    files.update({"config.json": {"x": 1}, "state.json": {"legs": {"ORB": _lot()}},
                  "orders_state.LIVE.json": {"broker_sent_positions": {"ORB": {"symbol": "QQQ", "qty": 1}}}})
    there, why = bd._copy_check()
    assert there and why
    files["state.json"], files["orders_state.LIVE.json"] = {"legs": {}}, {"broker_sent_positions": {}}
    assert bd._copy_check() == (True, [])
    files["orders_state.LIVE.json"] = None
    assert bd._copy_check()[1]


def test_monitor_tells_when_the_copy_stops():
    from tools import webull_freshness as wf
    snap = {"live_copy": {"epoch": T - 30, "armed": True, "held": ["ORB"]}}
    assert wf.check_live_copy({}, NOW) is None
    assert wf.check_live_copy(snap, NOW)[0]["ok"] is True
    snap["live_copy"]["epoch"] = T - 300
    v = wf.check_live_copy(snap, NOW)[0]
    assert v["ok"] is False and v["severity"] == wf.URGENT and "REAL share" in v["plain"]["affects"]


def test_monitor_sees_shares_the_book_does_not():
    from tools import webull_freshness as wf
    assert wf.copy_held({"legs": {}}, {}, True) == [] == wf.copy_held({"legs": {}}, None, False)
    assert wf.copy_held({"legs": {}, "real_test": {"phase": "held"}}, {}, True) == ["REALTEST"]
    assert wf.copy_held({"legs": {}}, json.loads(HOLDS), True) == ["ORB"]
    assert wf.copy_held({"legs": {}}, {"order_parts": {"c": {"leg": "ORB", "pending": True}}}, True) == ["ORB"]
    assert wf.copy_held(None, None, True) == ["unreadable"]


def test_unit_reads_its_own_folders_last():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "deploy", "cloud", "edgelog-qqq-live.service"), encoding="utf-8") as f:
        lines = [x.strip() for x in f]
    env = [x for x in lines if x.startswith("EnvironmentFile=")]
    assert env == ["EnvironmentFile=__EDGELOG_HOME__/edgelog.env",
                   "EnvironmentFile=__EDGELOG_HOME__/qqq_live/live_copy.env"]
    assert not [x for x in lines if x.startswith("Environment=")]


def test_server_silent_note_is_pushed_back_and_taken_back(tmp_path):
    from tools import server_silent as ss
    sent, back, mem = [], [], {}

    def go(at, copy, session=True, ok=True):
        return ss.step(copy, str(tmp_path), at, "2026-11-18", session, mem, log=NOOP,
                       send=lambda armed: sent.append(armed) or (ok, "x"),
                       cancel=lambda: back.append(1) or (ok, "x"))
    alive = lambda at: {"epoch": at - 5, "armed": True}  # noqa: E731
    assert go(T, None) is None and go(T, alive(T), session=False) is None
    assert go(T, alive(T)) == "sent" and go(T + 120, alive(T + 120)) == "waiting"
    assert go(T + 240, alive(T + 240)) == "sent" and sent == [True, True]
    assert go(T + 480, alive(T + 240)) == "silent" and len(sent) == 2    # a dead copy lets it ring
    assert go(T + 600, alive(T + 600), ok=False) == "failed"
    assert go(T + 720, alive(T + 720)) == "sent"
    assert go(T + 840, alive(T + 840), session=False, ok=False) == "failed" and mem["waiting"]
    assert go(T + 960, alive(T + 960), session=False) == "taken back" and not mem
    (tmp_path / "PLANNED_STOP").write_text("2026-11-18")          # a planned stop: no note ...
    assert go(T + 961, alive(T + 961)) is None
    held = dict(alive(T + 962), held=["ORB"])
    assert go(T + 962, held) == "sent"                            # ... but never over a real share
    assert go(T + 1202, dict(alive(T + 1202), held=["ORB"]), session=False) == "sent"
    assert go(T + 1300, alive(T + 1300)) == "taken back"
    (tmp_path / "SILENT_TEST").write_text("2026-11-18")
    assert go(T + 1999, alive(T + 1999), session=False) == "sent"


def test_server_silent_uses_the_fixed_name_and_hides_the_address(monkeypatch):
    from tools import server_silent as ss
    seen = []

    class R:
        status = 200
        __enter__ = lambda self: self  # noqa: E731
        __exit__ = lambda self, *a: False  # noqa: E731
    monkeypatch.setenv("NTFY_TOPIC", "made-up")
    monkeypatch.setenv("NTFY_SERVER", "http://127.0.0.1:9")
    monkeypatch.delenv("NTFY_TOKEN", raising=False)
    monkeypatch.setattr(ss.urllib.request, "urlopen", lambda q, timeout: seen.append(q) or R())
    assert ss.push_back(True) == (True, "HTTP 200") and ss.take_back()[0]
    assert [q.get_method() for q in seen] == ["POST", "DELETE"]
    assert all(q.full_url.endswith("/made-up/" + ss.NAME) for q in seen)
    assert seen[0].get_header("In") == "600s"

    def boom(q, timeout):
        raise OSError("http://x/made-up")
    monkeypatch.setattr(ss.urllib.request, "urlopen", boom)
    assert "made-up" not in ss.push_back(True)[1]

@pytest.mark.parametrize("orders,real", [
    ({"broker_sent_positions": {"ORB": {"qty": 1}}}, True),
    ({"order_parts": {"c": {"leg": "ORB", "pending": True}}}, True),
    ({"broker_sent_positions": {"ORB": {"qty": 0}}, "believed_positions": {"ORB": {"qty": 1}}}, False)])
def test_arm_file_away_with_a_real_share_stays_a_real_alarm(tmp_path, orders, real):
    from tools import server_silent as ss, webull_freshness as wf
    d = tmp_path / "qqq_live"; d.mkdir()
    for name, body in (("config.json", {}), ("state.json", {"legs": {"ORB": {}}}), ("orders_state.LIVE.json", orders)):
        (d / name).write_text(json.dumps(body))
    (d / "PLANNED_STOP").write_text("2026-11-18")
    paths = wf.default_paths(str(tmp_path))
    copy = wf.collect(paths, lambda *a, **k: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())["live_copy"]
    assert copy["armed"] is False and copy["real"] is real and copy["held"] == ["ORB"]
    sent = []
    for session in (True, False):
        got = ss.step(dict(copy, epoch=T), str(d), T + 1, "2026-11-18", session, {}, log=NOOP,
                      send=lambda a: sent.append(a) or (True, ""), cancel=lambda: (True, ""))
        assert got == ("sent" if real else None)
    assert sent == ([True, True] if real else [])
    v = wf.check_live_copy({"live_copy": dict(copy, epoch=T - 300)}, NOW)[0]
    assert (v["severity"] == wf.URGENT and "REAL share" in v["plain"]["affects"]) is real
