"""S7's break attempts on the KILL order, the entry note and the login of the real-money copy (board 460),
through the real gateway and the real re-send queue. Made-up account, no network, no order."""
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from test_webull_arm_live_e2e import _live_cfg, _wire
from api import live_copy as lc, qqq_exec as qe, webull_orders as WO, order_speed as osp
NY = ZoneInfo("America/New_York"); T0 = datetime(2026, 11, 18, 11, 1, 0, tzinfo=NY)

class Refused(Exception):
    def __init__(s, code): s.http_status = code; super().__init__(f"HTTP Status: {code}")

ASK = lc._ask_account


def _job(read):
    try:
        return {"qty": read(), "done": True}
    except Exception as e:
        return {"error": type(e).__name__, "done": True}

@pytest.fixture
def k(tmp_path, monkeypatch):
    monkeypatch.setenv("EDGELOG_QQQ_ROLE", "live_copy")
    monkeypatch.setattr("api.first_bar.why_not", lambda *a: None)
    cfg = _live_cfg(tmp_path); cfg["rails"]["live_legs"] = ["ORB"]
    a, c = _wire(tmp_path, monkeypatch, cfg)
    class X: pass
    x = X(); x.a, x.c, x.now, x.pos, x.sent, x.notes, x.refuse = a, c, [T0], [0], [], [], [None]
    monkeypatch.setattr(qe.time, "time", lambda: x.now[0].timestamp())
    monkeypatch.setattr(qe, "_now_et", lambda: x.now[0]); monkeypatch.setattr(WO, "_now_ny", lambda: x.now[0])
    monkeypatch.setattr(WO, "_sleep", lambda s: None)
    monkeypatch.setattr(WO.OrderAdapter, "_equity_today", {"day": "2026-11-18", "equity": 5000.0}, raising=False)
    monkeypatch.setattr(qe, "_notify", lambda m, t, log=print, priority=None: x.notes.append((priority, m[:110])) or True)
    monkeypatch.setattr(qe, "save_state", lambda *a, **kw: True); monkeypatch.setattr(qe, "OUT_DIR", str(tmp_path))
    monkeypatch.setattr(qe, "_positions_with_timeout", lambda ad, log=print: {"broker": {"QQQ": float(x.pos[0])} if x.pos[0] else {}})
    def place(acct, orders):
        o = orders[0]
        if x.refuse[0]: raise Refused(x.refuse[0])
        x.pos[0] += (1 if o["side"] == "BUY" else -1) * int(o["quantity"])
        x.sent.append((x.now[0].strftime("%H:%M:%S"), o["side"], o["client_order_id"]))
        m = type("R", (), {"json": lambda s: {"orders": [{"client_order_id": o["client_order_id"], "status": "FILLED", "filled_quantity": o["quantity"]}]}})()
        return m
    c.order_v3.place_order.side_effect = place
    c.order_v3.get_order_detail.side_effect = lambda acct, coid, *a: type("R", (), {"json": lambda s: {"orders": [{"client_order_id": coid, "status": "FILLED", "filled_quantity": "1"}]}})()
    lc._MEM.update(since=None, book_ok=True, unwatched=None, login=None, login_at=0, blind=None, close_only=None, result=None, late_exit=None, acct=None, acct_at=0.0, sale=False, sale_tries=[], sighted=None, orphan=None, answers={})
    x.unread = False
    def account(*_a, **_k):
        if x.unread: raise TimeoutError("no answer")
        q = x.pos[0]
        line = {"symbol": "QQQ", "quantity": str(abs(q)), "side": "SHORT" if q < 0 else "LONG"}
        return type("R", (), {"json": lambda s: [line] if q else []})()
    c.account_v2.get_account_position.side_effect = account
    monkeypatch.setattr(lc, "_ask_account", lambda ad: _job(lambda: lc._read_account(ad)))
    x.st = {"legs": {}, "events": []}
    qe._inflight_send.update(future=None)
    return x

def mirror(x, intent):
    if intent == "OPEN":                             # block_entries lets no entry out without a fresh count
        x.st["_count"] = {"at": x.now[0].timestamp(), "qty": 0}
    qe._mirror_to_broker(x.st, leg="ORB", side="long", shares=1, shadow_px=600.0, intent=intent, ts="x",
                         trade_id="ORB_1-20261118T143500Z-L", nowdt=x.now[0], log=lambda *a: None)

@pytest.mark.parametrize("code", [400, 401])
def test_kill_and_resend_queue(k, code, tmp_path):
    x = k; mirror(x, "OPEN"); assert x.pos[0] == 1, x.a._last_error
    x.now[0] += timedelta(minutes=5)
    kf = str(tmp_path / "BOOK_KILL"); open(kf, "w").close(); cfg = {"kill_file": kf, "session": {"flat_by": "15:59"}}
    x.refuse[0] = code; mirror(x, "CLOSE")          # KILL's own close through the book is refused
    for i in range(60):
        if i == 5: x.refuse[0] = None               # Webull takes orders again after 25 s
        qe.kill_from_broker(x.st, cfg, x.now[0], log=lambda *a: None)
        qe._maybe_resend_broker_orders(x.st, cfg, x.now[0], True, log=lambda *a: None)
        x.now[0] += timedelta(seconds=5)
        x.min = min(getattr(x, "min", 9), x.pos[0])
    assert x.min == 0 and x.pos[0] == 0, x.sent                 # never short
    assert [o[1] for o in x.sent] == ["BUY", "SELL"] and not x.st.get("_broker_resend")
    assert x.a._held_legs(x.a._state) == {}

def test_kill_off_on(k, tmp_path):
    x = k; x.pos[0] = 1; kf = str(tmp_path / "BK"); open(kf, "w").close(); cfg = {"kill_file": kf}
    x.c.order_v3.get_order_detail.side_effect = Exception("ORDER_NOT_FOUND")
    def slow(acct, orders):
        x.sent.append((x.now[0].strftime("%H:%M:%S"), orders[0]["side"])); raise TimeoutError("read timed out")
    x.c.order_v3.place_order.side_effect = slow
    def run(n):
        for _ in range(n):
            qe.kill_from_broker(x.st, cfg, x.now[0], log=lambda *a: None); x.now[0] += timedelta(seconds=5)
    run(30); a = len(x.sent); os.remove(kf); run(1); open(kf, "w").close(); run(20)
    # the order never landed and the share is there in two looks each time: sold again, never sooner than that
    at = [datetime.strptime(t, "%H:%M:%S") for t, _s in x.sent]
    assert a <= 2 and {s for _t, s in x.sent} == {"SELL"}
    assert all((n - m).total_seconds() >= 30 for m, n in zip(at, at[1:])), x.sent

def test_unconfirmed_entry_note(k, monkeypatch):
    x = k; w = osp.StopWatch(clock=lambda: x.now[0].timestamp()); monkeypatch.setattr(qe, "_STOP_WATCH", w)
    monkeypatch.setattr(qe, "_resting_entry_confirmed", lambda *a, **kw: (False, "no final answer"))
    x.st["legs"]["ORB"] = {"leg": "ORB", "trade_id": "t", "side": "long", "shares_remaining": 1, "entry_px": 600.0, "entry_stop_px": 598.0,
        "entry_ref_time": T0.replace(hour=10, minute=35).isoformat()}
    cfg = {"live": {"stop_watch": True}, "session": {"flat_by": "15:59"}, "orb_resting": {"mode": "log_only"}}
    for _ in range(60):
        lc.watch_note(x.st, cfg, x.now[0], log=lambda *a: None, clock=lambda: x.now[0].timestamp())
        ts = x.now[0].timestamp(); w.on_print(597.0, ts, 596.99, 597.01, ts)
        qe._stop_watch_step(x.st, cfg, x.now[0], log=lambda *a: None); qe._stop_watch_arm(x.st, cfg, x.now[0], True)
        x.now[0] += timedelta(seconds=5)
    assert x.sent == [] and any("live stop watch" in m for _p, m in x.notes), x.notes

def test_login(k, monkeypatch):
    x = k; mirror(x, "OPEN"); n = [0]
    def build(mode): n[0] += 1; raise Exception("ERROR_INIT_TOKEN init_token status not verified")
    monkeypatch.setattr(x.a, "_build_client", build)
    x.refuse[0] = 401; x.now[0] += timedelta(minutes=5); mirror(x, "CLOSE")
    for _ in range(36):
        x.now[0] += timedelta(seconds=5); qe._maybe_resend_broker_orders(x.st, {"session": {}}, x.now[0], True, log=lambda *a: None)
    assert 2 <= n[0] <= 5 and x.st.get("_broker_resend"), (n, x.notes)     # a sale waits: two at once, then one a minute

def _real(x):
    return qe._broker_realized_since("", ("LIVE",), log=lambda *a: None)


def _kill_day(x, tmp_path, price, resend=False):
    """Bought at 600 through the gateway, the book's own close refused, KILL (or the re-send) sells it."""
    monkey = {"client_order_id": None, "status": "FILLED", "filled_quantity": "1"}
    if price:
        monkey["filled_price"] = str(price)
    x.c.order_v3.get_order_detail.side_effect = lambda acct, coid, *a: type("R", (), {"json": lambda s: {"orders": [dict(monkey, client_order_id=coid, **({"filled_price": "600"} if price and coid.endswith("O") else {}))]}})()
    mirror(x, "OPEN"); x.now[0] += timedelta(minutes=5)
    kf = str(tmp_path / "BOOK_KILL"); open(kf, "w").close(); cfg = {"kill_file": kf, "session": {"flat_by": "15:59"}}
    x.refuse[0] = 400; mirror(x, "CLOSE"); x.refuse[0] = None
    for _ in range(40):
        qe.kill_from_broker(x.st, cfg, x.now[0], log=lambda *a: None)
        if resend:
            qe._maybe_resend_broker_orders(x.st, cfg, x.now[0], True, log=lambda *a: None)
        qe._maybe_capture_broker_fills(x.st, cfg, x.now[0], True, log=lambda *a: None)
        x.now[0] += timedelta(seconds=5)
    assert x.pos[0] == 0 and [o[1] for o in x.sent] == ["BUY", "SELL"] and ("KILL" in x.sent[1][2]) is not resend


def _result_block(x):
    return lc.result_block(x.st, x.a, log=lambda *a: None, clock=lambda: x.now[0].timestamp())


def test_a_kill_sale_counts_with_webulls_own_price(k, tmp_path):
    _kill_day(k, tmp_path, 590)
    assert _real(k) == (-10.0, 1) and _result_block(k) is None
    assert qe._broker_realized_today("2026-11-18", log=lambda *a: None) == (-10.0, True)      # the day limit too


def test_the_books_own_re_sent_sale_counts_too(k, tmp_path):
    _kill_day(k, tmp_path, 590, resend=True)
    assert _real(k)[1] == 1 and _result_block(k) is None


def test_a_kill_sale_without_a_price_opens_nothing_until_the_owner_says_it(k, tmp_path):
    x = k; _kill_day(x, tmp_path, None)
    assert _real(x) == (0.0, 0) and _result_block(x)
    x.now[0] += timedelta(seconds=70)
    assert _result_block(x) and any("does not know what the last" in m for _p, m in x.notes)
    f = tmp_path / "SALE_PRICE"
    for bad in ("", "59", "abc", "-590", "nan"):
        f.write_text(bad); assert _result_block(x) and f.exists() and _real(x) == (0.0, 0), bad
    f.write_text("590\n")
    assert "just written down" in _result_block(x) and not f.exists()
    assert _result_block(x) is None and _real(x) == (-10.0, 1)


def test_a_share_sold_by_hand_blocks_and_never_mixes(k, tmp_path):
    x = k; mirror(x, "OPEN"); assert _result_block(x) is None                 # held: normal
    x.pos[0] = 0; assert lc.books_flat(x.a)                                   # KILL read 0 at Webull
    assert _result_block(x) and _real(x) == (0.0, 0)
    (tmp_path / "SALE_PRICE").write_text("NONE")
    assert _result_block(x) and _result_block(x) is None and _real(x)[0] == 0.0


def _r(ts, leg, intent, side, px, fill="same", **kw):
    return dict({"ts_et": ts, "leg": leg, "intent": intent, "side": side, "shares": "1", "mode": "LIVE", "ok": "True",
                 "signal_id": ts, "shadow_px": px, "broker_fill_px": px if fill == "same" else fill}, **kw)


@pytest.mark.parametrize("rows,want", [
    ([_r("1", "ORB", "OPEN", "BUY", 600), _r("2", "KILL", "CLOSE", "SELL", 590),
      _r("3", "ORB", "OPEN", "BUY", 500), _r("4", "ORB", "CLOSE", "SELL", 501)], [-10, 1]),
    ([_r("1", "ORB", "OPEN", "BUY", 600), _r("2", "KILL", "CLOSE", "SELL", "", ""),
      _r("3", "ORB", "OPEN", "BUY", 660), _r("4", "ORB", "CLOSE", "SELL", 660)], [None, 0]),
    ([_r("1", "ORB", "OPEN", "BUY", 600), _r("3", "ORB", "OPEN", "BUY", 660), _r("4", "ORB", "CLOSE", "SELL", 660)], [None, 0]),
    ([_r("1", "ORB", "OPEN", "SELL", 600), _r("2", "KILL", "CLOSE", "BUY", 610)], [-10]),      # a short
    ([_r("1", "ORB", "OPEN", "BUY", 600), _r("2", "ORB", "CLOSE", "SELL", 599, ""),            # that sale died at Webull,
      _r("3", "KILL", "CLOSE", "SELL", "", 580)], [-20]),                                      # KILL sold it
    ([_r("1", "ORB", "OPEN", "BUY", 600), _r("2", "KILL", "CLOSE", "SELL", "", "", ok="False"),
      _r("3", "KILL", "CLOSE", "SELL", "", 580)], [-20]),
    ([_r("1", "ORB", "OPEN", "BUY", 600, sale_px="NONE"), _r("3", "ORB", "OPEN", "BUY", 500), _r("4", "ORB", "CLOSE", "SELL", 501)], [0, 1]),
    ([_r("1", "ORB", "OPEN", "BUY", 600), _r("2", "ORB", "CLOSE", "SELL", 590), _r("3", "KILL", "CLOSE", "SELL", 500)], [-10, None]),
    ([_r("1", "ORB", "OPEN", "BUY", 600), _r("2", "ORB", "CLOSE", "SELL", 590), _r("3", "KILL", "CLOSE", "SELL", 589),      # one sale
      _r("4", "KILL", "CLOSE", "BUY", 591)], [-10, -2])])                                      # too many, bought back: counted
def test_trades_never_mix(rows, want):
    assert [lc._result(t) for t in lc.real_trades(rows, ("LIVE",))] == want
    assert lc.real_trades(rows, ("PAPER",)) == []

@pytest.mark.parametrize("sec,src,taken", [(2, "ownbar", True), (30, "webull", True), (31, "ownbar", False),
                                           (42, "yfinance", False), (5, "yfinance", False), (301, "webull", False)])
def test_a_late_entry_is_not_taken(k, sec, src, taken):
    ev = {"leg": "ORB_R6", "event": "ENTRY", "ref_time": T0.replace(minute=0).isoformat(), "bar_source": src}
    now = T0.replace(minute=5) + timedelta(seconds=sec)
    assert (lc.late_entry([ev], now) is None) is taken
    assert lc.late_entry([dict(ev, event="EXIT")], now) is None and lc.late_entry([dict(ev, leg="NOISE_382")], now) is None
    assert lc.late_entry([dict(ev, ref_time="")], now)


def test_a_late_entry_is_blocked_in_the_paper_program_never(k, monkeypatch):
    monkeypatch.delenv("EDGELOG_QQQ_ROLE")
    ev = {"leg": "ORB_R6", "event": "ENTRY", "ref_time": T0.replace(minute=0).isoformat(), "bar_source": "yfinance"}
    assert lc.late_entry([ev], T0.replace(minute=30)) is None


@pytest.mark.parametrize("sold", [True, False])
def test_a_late_exit_says_held_or_closed(k, sold):
    x = k; x.st["orb_resting"] = {}; mirror(x, "OPEN")
    assert qe._late_order_alert("ORB", "EXIT", "long", 29.0) is False and lc._MEM["late_exit"] is None
    qe._late_order_alert("ORB", "EXIT", "long", 307.4)
    if sold:
        mirror(x, "CLOSE")
    note = lambda: lc.watch_note(x.st, {"session": {}}, x.now[0], log=lambda *a: None, clock=lambda: x.now[0].timestamp())
    note(); assert not any("exit went out" in m for _p, m in x.notes)
    x.now[0] += timedelta(seconds=11); note(); note()
    got = [p for p, m in x.notes if "exit went out 307 s" in m]
    assert got == ["high" if sold else "urgent"], x.notes

@pytest.mark.parametrize("sec,taken", [(1, True), (42, False)])
def test_the_signal_programs_own_row_is_recognised(k, tmp_path, monkeypatch, sec, taken):
    """A row written and read by the programs' own code: it is named ORB_R6, not ORB."""
    import csv
    from api import cloud_signal as cs
    x = k; bar = T0.replace(minute=0); now = bar + timedelta(seconds=300 + sec); p = str(tmp_path / "signals.csv")
    row = {"emitted_at": now.isoformat(), "leg": "ORB_R6", "event": "ENTRY", "side": "long", "ref_time": bar.isoformat(),
           "ref_price": "600.0", "bar_source": "ownbar", "trade_id": "ORB_R6-20261118T160000Z-L", "size": "1.0", "stop_px": "598"}
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cs.SIGNAL_COLS); w.writeheader(); w.writerow(row)
    monkeypatch.setitem(cs.DEFAULT_PATHS, "signals_path", p)
    st = dict(x.st, engine_cursor=0)
    events = qe._consume_engine_signals(st, dict(qe.DEFAULT_CONFIG, signal_source="engine"), now, log=lambda *a: None)
    assert [e["leg"] for e in events] == ["ORB_R6"]
    for clock in (now, now.replace(tzinfo=None)):
        why = lc.late_entry(events, clock)
        assert (why is None) is taken, why
    x.now[0] = now; lc.entry_lost(x.st, events, why, log=lambda *a: None)
    assert any("ORB entry was not taken" in m for _p, m in x.notes) is not taken

def _lot(x):
    x.st["legs"]["ORB"] = {"leg": "ORB", "trade_id": "ORB_1-20261118T143500Z-L", "side": "long", "shares_total": 1, "shares_remaining": 1,
                           "entry_px": 600.0, "entry_ts": "2026-11-18 11:01:00", "nq_qty_total": 1, "nq_qty_remaining": 1}


def _watch(x, seconds, each=None):
    for _ in range(int(seconds / 5)):
        x.now[0] += timedelta(seconds=5)
        lc.watch_note(x.st, {"session": {"flat_by": "15:59"}}, x.now[0], log=lambda *a: None, clock=lambda: x.now[0].timestamp())
        if each: each()


def _all_sellers(x):
    """Every way the book sells, after the share is gone."""
    lot = x.st["legs"]["ORB"]
    w = osp.StopWatch(clock=lambda: x.now[0].timestamp())
    w.take = lambda: [{"leg": "ORB", "trade_id": lot["trade_id"], "kind": "stop", "level": 598.0, "px": 597.0, "at": x.now[0].timestamp()}]
    old, qe._STOP_WATCH = qe._STOP_WATCH, w
    try:
        qe._stop_watch_step(x.st, {"live": {"stop_watch": True}, "session": {"flat_by": "15:59"}, "orb_resting": {"mode": "log_only"}}, x.now[0], log=lambda *a: None)
    finally:
        qe._STOP_WATCH = old
    qe._maybe_resend_broker_orders(x.st, {"session": {}}, x.now[0], True, log=lambda *a: None)
    x.st.update(_px_source="t")                       # exit, flat_by, loss stop and KILL all close through _reduce_lot
    qe._reduce_lot(x.st, dict(qe.DEFAULT_CONFIG), "ORB", 1, None, 599.0, 0.0, "signal exit", None, log=lambda *a: None, nowdt=x.now[0])


@pytest.mark.parametrize("queued", [False, True])
def test_sold_by_hand_is_seen_and_no_seller_sells_again(k, queued, monkeypatch):
    x = k; monkeypatch.setattr(qe, "_record_trade", lambda *a, **kw: 0.0); mirror(x, "OPEN"); _lot(x)
    _watch(x, 120); assert "broker_closed" not in x.st["legs"]["ORB"]              # held in both: nothing
    if queued:
        x.refuse[0] = 400; mirror(x, "CLOSE"); x.refuse[0] = None
        assert x.st["_broker_resend"]
    x.pos[0] = 0; _watch(x, 100)
    assert x.st["_share_gone"]["coid"] is None and any("gone from the real account" in m for _p, m in x.notes)
    assert lc.unclear(x.st, x.a) and lc.block_entries(x.st, {"shares": {"ORB": 1}}, x.now[0], log=lambda *a: None)
    _all_sellers(x)
    assert "ORB" not in x.st["legs"]                                              # the exit ran to its end
    assert x.pos[0] == 0 and [o[1] for o in x.sent] == ["BUY"], x.sent
    _watch(x, 900); assert x.st["_share_gone"]                                    # that 0 could be wrong: unclear all day
    x.now[0] += timedelta(days=1); _watch(x, 100)
    assert "_share_gone" not in x.st and not x.a._held_legs(x.a._state) and not x.st.get("_broker_resend")
    assert _result_block(x)                                                       # the price is asked for


def test_the_same_sellers_do_sell_a_held_share_once(k, monkeypatch):
    """The other side of the test above: with the share still there they are not silent."""
    x = k; monkeypatch.setattr(qe, "_record_trade", lambda *a, **kw: 0.0)
    monkeypatch.setattr(qe, "_resting_entry_confirmed", lambda *a, **kw: (True, "")); mirror(x, "OPEN"); _lot(x); _watch(x, 100)
    _all_sellers(x)
    assert "ORB" not in x.st["legs"] and x.pos[0] == 0 and [o[1] for o in x.sent] == ["BUY", "SELL"], x.sent


def test_an_unreadable_account_changes_nothing_and_the_exit_still_sells(k, monkeypatch):
    x = k; monkeypatch.setattr(qe, "_record_trade", lambda *a, **kw: 0.0); mirror(x, "OPEN"); _lot(x)
    x.unread = True; _watch(x, 400)
    assert x.a._held_legs(x.a._state) == {"ORB": 1.0} and any("cannot read the real account" in m for _p, m in x.notes)
    x.st["legs"]["ORB"].pop("broker_closed", None); mirror(x, "CLOSE")
    assert x.pos[0] == 0 and [o[1] for o in x.sent] == ["BUY", "SELL"]


def test_a_sale_in_the_gap_rings_buy_it_back(k):
    x = k; mirror(x, "OPEN"); _lot(x); _watch(x, 40); x.pos[0] = 0; x.now[0] += timedelta(seconds=5); mirror(x, "CLOSE"); x.st["legs"].clear()
    assert x.pos[0] == -1
    _watch(x, 45)
    assert [p for p, m in x.notes if "buy 1 QQQ back" in m or "short 1 QQQ" in m] == ["urgent"], x.notes
    x.pos[0] = 0; _watch(x, 100); assert "_acct_watch" not in x.st


def test_one_zero_alone_or_during_an_order_is_not_believed(k):
    x = k; mirror(x, "OPEN"); _lot(x); x.pos[0] = 0; _watch(x, 15); x.pos[0] = 1; _watch(x, 90)
    assert x.a._held_legs(x.a._state) == {"ORB": 1.0}
    part = next(iter(x.a._state["order_parts"].values())); part.pop("final_status", None); part["pending"] = True
    x.c.order_v3.get_order_detail.side_effect = TimeoutError("no answer")          # else it is asked again and settled
    x.pos[0] = 0; _watch(x, 200)
    assert x.a._held_legs(x.a._state) == {"ORB": 1.0}


def test_the_owners_answer_stays_after_the_next_order_and_an_old_file_waits(k, tmp_path):
    x = k; f = tmp_path / "SALE_PRICE"; f.write_text("600"); os.utime(f, (1, 1)); _kill_day(x, tmp_path, None)
    assert "not known" in _result_block(x) and f.exists() and _real(x) == (0.0, 0)
    f.write_text("590"); assert "written down" in _result_block(x) and _real(x) == (-10.0, 1)
    for ts, intent, side, px in (("10:00:00", "OPEN", "BUY", 600), ("11:00:00", "CLOSE", "SELL", 601)):
        qe._append_csv(qe.BROKER_ORDERS_CSV, qe.BROKER_ORDER_COLS, dict({c: "" for c in qe.BROKER_ORDER_COLS}, ts_et="2026-11-19 " + ts,
                       leg="ORB", intent=intent, side=side, shares=1, signal_id="n1" + intent, mode="LIVE", ok=True, shadow_px=px, broker_fill_px=px), qe.BROKER_ORDERS_KEEP)
    assert _real(x) == (-9.0, 2) and _result_block(x) is None


def test_a_hanging_account_read_never_holds_the_tick(k, monkeypatch):
    import threading
    import time as real
    x = k; mirror(x, "OPEN"); _lot(x); gate = threading.Event()
    monkeypatch.setattr(lc, "_ask_account", ASK)
    monkeypatch.setattr(lc, "_read_account", lambda ad: gate.wait(5) and 0.0)
    t0 = real.perf_counter(); _watch(x, 200); took = real.perf_counter() - t0
    gate.set()
    assert took < 1.0 and x.a._held_legs(x.a._state) == {"ORB": 1.0}


@pytest.mark.parametrize("code, after_s, sends", [("DUPLICATE_ORDER_CHECK", 20, 1), ("DUPLICATE_ORDER_CHECK", 45, 0), ("unclear", 20, 0)])
def test_an_entry_goes_again_only_in_time_and_after_a_clear_refusal(k, code, after_s, sends):
    x = k; _lot(x); lot = x.st["legs"]["ORB"]
    end = x.now[0]; lot["entry_ref_time"] = (end - timedelta(seconds=300)).strftime("%Y-%m-%dT%H:%M:%S")
    clear = code != "unclear"
    x.st["_broker_resend"] = {"ORB:OPEN": {"leg": "ORB", "intent": "OPEN", "side": "long", "shares": 1, "shadow_px": 600.0, "ts": lot["entry_ts"],
        "seq": 0, "trade_id": lot["trade_id"], "why": "duplicate", "tries": 0, "first_at": x.now[0].timestamp(), "last_at": 0,
        "session_date": end.strftime("%Y-%m-%d"), "sent": True, "needs_verify": not clear}}
    x.now[0] = end + timedelta(seconds=after_s)
    x.st["_count"] = {"at": x.now[0].timestamp() - 10, "qty": 0}
    for _ in range(3):
        qe._maybe_resend_broker_orders(x.st, {"session": {}, "broker_open_resend_window_min": 1}, x.now[0], True, log=lambda *a: None)
    assert [o[1] for o in x.sent] == ["BUY"] * sends
    assert len([m for _p, m in x.notes if "entry was not taken" in m]) == 1 - sends, x.notes
    assert not x.st["_broker_resend"] and (lot.get("broker_closed") is not None) == (clear and not sends)


def test_a_late_close_is_not_limited(k):
    x = k; q = {"ORB:CLOSE:t": {"leg": "ORB", "intent": "CLOSE", "needs_verify": True}}
    lc.late_resend(x.st, q, x.now[0], log=lambda *a: None); assert q


def test_the_account_check_never_signs_in(k, monkeypatch):
    x = k; mirror(x, "OPEN"); _lot(x); monkeypatch.setattr(x.a, "_build_client", lambda m: pytest.fail("signed in")); x.a._clients.clear()
    _watch(x, 120); assert x.a._held_legs(x.a._state) == {"ORB": 1.0}


@pytest.mark.parametrize("gone_s", [70, 100, 200, 900])
def test_a_wrong_zero_rings_share_without_a_stop(k, gone_s):
    x = k; mirror(x, "OPEN"); _lot(x); _watch(x, 60); x.pos[0] = 0; _watch(x, gone_s); x.pos[0] = 1; n = len(x.notes); _watch(x, 90)
    assert any("shows its share again" in m for _p, m in x.notes[n:]) and x.a._held_legs(x.a._state) == {"ORB": 1.0}
    assert "_share_gone" not in x.st and "broker_closed" not in x.st["legs"]["ORB"]


@pytest.mark.parametrize("kill", [False, True])
def test_a_refused_login_holds_a_sale_back_a_minute_not_ten(k, monkeypatch, tmp_path, kill):
    x = k; mirror(x, "OPEN"); _lot(x); x.now[0] += timedelta(minutes=5); t0 = x.now[0]; client = x.c
    def build(mode):
        if (x.now[0] - t0).total_seconds() < 20: raise Exception("HTTP Status: 401, Code: UNAUTHORIZED")
        return client
    clock = lambda: x.now[0].timestamp()
    monkeypatch.setattr(x.a, "_build_client", build); x.a._clients.clear()
    x.a._sign_ins[:] = [clock(), clock()]                         # other requests used their two up
    x.a._sign_in = lambda b, t: lc.sign_in(b, t, clock=clock)
    kf = tmp_path / "BOOK_KILL"
    if kill: kf.write_text("")
    else: mirror(x, "CLOSE")
    while x.pos[0] and (x.now[0] - t0).total_seconds() < 300:
        x.now[0] += timedelta(seconds=5)
        if kill: qe.kill_from_broker(x.st, {"kill_file": str(kf), "session": {"flat_by": "15:59"}}, x.now[0], log=lambda *a: None)
        else: qe._maybe_resend_broker_orders(x.st, {"session": {}}, x.now[0], True, log=lambda *a: None)
    assert x.pos[0] == 0 and (x.now[0] - t0).total_seconds() <= 100
    with pytest.raises(RuntimeError):                             # prices keep the old limit
        lc.sign_in(build, [clock(), clock()], clock=clock, prices=True)
