"""Unit tests for api.webull_sync.build_trades — Webull fills -> round-trip trades.

Shares the FIFO open->flat pairing (and the position-flip splitter) with nt_sync, but
with stock P&L and the full symbol kept. These pin the basic round-trip and the flip
fix from issue #7 (a single fill overshooting flat becomes a close + a new open).
"""
import json
from datetime import datetime, timedelta

from api import webull_sync as W


def _fill(action, qty, price, dt, *, account="Main", symbol="AAPL", exec_id="x", fee=0.0, short=False):
    return {"account": account, "symbol": symbol, "action": action, "qty": qty,
            "price": price, "dt": dt, "exec_id": exec_id, "fee": fee, "short": short}


T0 = datetime(2026, 3, 2, 15, 0, 0)
T1 = datetime(2026, 3, 2, 15, 5, 0)
T2 = datetime(2026, 3, 2, 15, 10, 0)


def test_simple_long_round_trip_stock_pnl():
    trades = W.build_trades([_fill("BUY", 10, 100, T0, exec_id="a"),
                             _fill("SELL", 10, 110, T1, exec_id="b")])
    assert len(trades) == 1
    t = trades[0]
    assert (t["type"], t["entry"], t["exit"], t["size"]) == ("LONG", 100.0, 110.0, 10)
    assert t["grossPnl"] == 100.0                 # (110-100) * 10 shares


def test_position_flip_splits_into_close_and_new_open():
    trades = W.build_trades([_fill("BUY", 10, 100, T0, exec_id="a"),
                             _fill("SELL", 20, 110, T1, exec_id="b"),
                             _fill("BUY", 10, 120, T2, exec_id="c")])
    assert len(trades) == 2
    assert (trades[0]["type"], trades[0]["entry"], trades[0]["exit"], trades[0]["size"]) == \
           ("LONG", 100.0, 110.0, 10)
    assert (trades[1]["type"], trades[1]["entry"], trades[1]["exit"], trades[1]["size"]) == \
           ("SHORT", 110.0, 120.0, 10)


# -- reconcile log line: ASCII on a cp1252 console (MANAGER #128, 2026-10-11) ----------------

def _cp1252_log(lines):
    """The PC runner's console: a line that cp1252 cannot encode raises, as print() did."""
    def log(msg):
        msg.encode("cp1252")
        lines.append(msg)
    return log


def test_a_reconcile_drift_is_logged_in_ascii_and_never_reads_as_failed(monkeypatch):
    monkeypatch.setattr(W, "fetch_positions", lambda keys, log=print: {"QQQ": 6.0})
    lines = []
    recon = W.reconcile_and_log([], {"app_key": "k"}, log=_cp1252_log(lines))
    assert recon is not None and recon["ok"] is False
    assert recon["mismatches"] == [{"symbol": "QQQ", "broker": 6.0, "log": 0.0}]
    assert lines == ["  [webull] WARNING reconcile drift: QQQ Webull 6 vs journal 0"]
    assert not any("reconcile failed" in x for x in lines)


def test_a_log_that_cannot_print_keeps_the_reconcile_result(monkeypatch):
    monkeypatch.setattr(W, "fetch_positions", lambda keys, log=print: {"QQQ": 6.0})

    def bad_log(msg):
        raise UnicodeEncodeError("charmap", "x", 0, 1, "boom")
    recon = W.reconcile_and_log([], {}, log=bad_log)
    assert recon is not None and recon["ok"] is False


def test_a_position_read_failure_logs_failed_and_returns_none(monkeypatch):
    def boom(keys, log=print):
        raise RuntimeError("no positions")
    monkeypatch.setattr(W, "fetch_positions", boom)
    lines = []
    assert W.reconcile_and_log([], {}, log=_cp1252_log(lines)) is None
    assert lines == ["  [webull] reconcile failed: RuntimeError: no positions"]


def test_flat_and_matching_logs_nothing(monkeypatch):
    monkeypatch.setattr(W, "fetch_positions", lambda keys, log=print: {})
    lines = []
    recon = W.reconcile_and_log([], {}, log=_cp1252_log(lines))
    assert recon["ok"] is True and recon["flat"] is True and lines == []


def test_every_log_line_in_webull_sync_is_ascii():
    """Every source line that logs or prints is plain ASCII, so the runner's cp1252 console
    can always print it."""
    import inspect
    bad = [(i, ln) for i, ln in enumerate(inspect.getsource(W).splitlines(), 1)
           if ("log(" in ln or "print(" in ln) and not ln.isascii()]
    assert bad == []


# -- holdings against ALL saved fills, not the last 7 days (CNTB warned for ever, 2026-12-30) --

NOW = datetime(2026, 12, 30, 17, 0)


def _sync(tmp_path, monkeypatch, history, held, days, wide=None, gap=(), full=(), hour=17, last="2026-12-27"):
    """sync_trades once per day in `days` (ages in days: 0 = 30 December, negative = later) with a
    stand-in Webull that answers a history request like the real one: only the fills inside the
    window asked for. history / held may be functions of the day. wide: 'fails' | 'gap' for the
    long read; gap = ages whose pull is incomplete; full = [account, day] too full to read."""
    import sys
    import types
    from unittest.mock import MagicMock
    monkeypatch.setitem(sys.modules, "webull", types.ModuleType("webull"))
    asked, out, clock = [], [], {"t": NOW.replace(hour=hour), "age": 0}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["t"]
    monkeypatch.setattr(W, "datetime", Clock)
    monkeypatch.setattr(W, "_ny_now", lambda: clock["t"])
    monkeypatch.setattr(W, "load_keys", lambda p: {"backfill_days": 180})
    monkeypatch.setattr(W, "fetch_balance", lambda keys, log=print: None)
    at = lambda x: x(clock["t"]) if callable(x) else x
    monkeypatch.setattr(W, "fetch_positions", lambda keys, log=print: at(held))

    def fetch(keys, start, end, log=print, gaps=None, full=None):
        span = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).days
        asked.append(span)
        if wide == "fails" and span > 30:
            raise RuntimeError("busy")
        if (wide == "gap" and span > 30) or (span <= 30 and clock["age"] in gap):
            gaps.append("piece not read")
        full.extend(x for x in full_ if start <= x[1] < end)
        return [dict(f) for f in at(history)
                if start <= f["dt"].strftime("%Y-%m-%d") < end and f["dt"] <= clock["t"]]
    full_ = [list(x) for x in full]
    monkeypatch.setattr(W, "fetch_fills", fetch)
    state = tmp_path / ".webull_sync_state.json"
    if not state.exists():
        state.write_text(json.dumps({"written": {}, "last_run_day": last}))
    db = MagicMock()
    for age in days:
        clock.update(t=NOW.replace(hour=hour) - timedelta(days=age), age=age)
        lines = []
        W.sync_trades(db, "u", keys_path=str(tmp_path / "k.json"), log=lines.append, force=True)
        out.append([x for x in lines if "drift" in x])
    return out, asked, state, db


OLD = _fill("BUY", 1, 2.5, datetime(2026, 9, 30, 15, 0), symbol="CNTB", exec_id="old", account="Webull-9999")
SOLD = _fill("SELL", 1, 3.0, datetime(2026, 12, 30, 15, 0), symbol="CNTB", exec_id="new", account="Webull-9999", fee=0.01)


def _written(db):
    return [c.args[1] for c in db.batch.return_value.set.call_args_list]


def _saved(db):
    """What the journal holds in the end: {close order id: (type, size, entry, exit, pnl)}."""
    return {d["wbOrderId"]: (d["type"], d["size"], d["entry"], d["exit"], d["pnl"]) for d in _written(db)}


def _page(db):
    """What the page shows: the recon block of meta/webull_sync, None = no badge."""
    calls = db.collection.return_value.document.return_value.collection.return_value \
        .document.return_value.set.call_args_list
    return calls[-1].args[0].get("recon")


import pytest  # noqa: E402


def test_a_share_bought_months_ago_is_no_drift_and_is_asked_for_once(tmp_path, monkeypatch):
    out, asked, state, db = _sync(tmp_path, monkeypatch, [OLD], {"CNTB": 1.0}, [2, 1, 0])
    assert out == [[], [], []] and _page(db)["ok"]
    assert asked == [8, 181, 8, 8]                    # the long window once, then never again
    assert not _written(db)                           # an old fill never reaches the journal


def test_a_real_mismatch_still_warns(tmp_path, monkeypatch):
    out, asked, *_ = _sync(tmp_path, monkeypatch, [OLD], {"CNTB": 1.0, "QQQ": 6.0}, [1, 0, 0])
    assert out == [["  [webull] WARNING reconcile drift: QQQ Webull 6 vs journal 0"]] * 3
    assert asked == [8, 181, 8, 8]


@pytest.mark.parametrize("kw", [dict(wide="fails"), dict(wide="gap"), dict(gap=[0]), dict(hour=11),
                                dict(full=[["Main", "2026-10-20"]])])
def test_an_incomplete_list_gives_no_comparison_and_no_badge(tmp_path, monkeypatch, kw):
    """Long read failed / with a gap / the daily pull with one / before the close (not asked yet) /
    a day too full to read. The page is told so."""
    held = {"CNTB": 1.0, "QQQ": 6.0} if "full" in kw else {"CNTB": 1.0}
    out, asked, _, db = _sync(tmp_path, monkeypatch, [OLD], held, [0], **kw)
    calls = db.collection.return_value.document.return_value.collection.return_value \
        .document.return_value.set.call_args_list
    assert out == [[]] and calls[-1].args[0]["compare"] == "not complete"
    assert not isinstance(_page(db), dict)
    if kw.get("hour") == 11:
        assert asked == [8]                         # the long question never in market hours


def test_the_long_read_is_tried_once_a_day_until_it_is_whole(tmp_path, monkeypatch):
    assert _sync(tmp_path, monkeypatch, [OLD], {"CNTB": 1.0}, [2, 2, 1], wide="gap")[1] == [8, 181, 8, 8, 181]
    assert _sync(tmp_path, monkeypatch, [OLD], {"CNTB": 1.0}, [0, 0])[1] == [8, 181, 8]


def test_a_known_mismatch_still_warns_in_the_morning(tmp_path, monkeypatch):
    _sync(tmp_path, monkeypatch, [OLD], {"QQQ": 6.0}, [1])
    out, asked, _, db = _sync(tmp_path, monkeypatch, [OLD], {"QQQ": 6.0}, [0], hour=11)
    assert out == [["  [webull] WARNING reconcile drift: QQQ Webull 6 vs journal 0"]] and asked == [8]
    assert _page(db)["ok"] is False


def test_a_part_fill_that_grows_counts_once():
    a, b = dict(OLD, qty=1.0), dict(OLD, qty=3.0)
    assert W._open_positions(W.keep(W.keep({}, [a], True), [b], True).values()) == {"CNTB": 3.0}


def test_half_a_trade_in_the_long_answer_is_no_open_share(tmp_path, monkeypatch):
    """Webull's long answer left out the sale of XRX: not a drift, and gone after a week."""
    half = _fill("BUY", 50, 3.5, datetime(2026, 7, 30, 9, 31), symbol="XRX", exec_id="half")
    out, _, state, _ = _sync(tmp_path, monkeypatch, [OLD, half], {"CNTB": 1.0}, [1, 0, -7])
    assert out == [[], [], []] and set(json.loads(state.read_text())["kept"]) == {"old"}


def test_one_wrong_empty_answer_does_not_lose_the_share(tmp_path, monkeypatch):
    held = lambda t: {} if t.day == 29 or t >= SOLD["dt"] else {"CNTB": 1.0}
    out, _, _, db = _sync(tmp_path, monkeypatch, [OLD, SOLD], held, [2, 1, 0])
    assert out == [[], [], []] and _saved(db) == {"new": ("LONG", 1, 2.5, 3.0, 0.49)}


def test_the_lists_of_the_first_versions_are_dropped(tmp_path, monkeypatch):
    bad = {"half": {"dt": "2026-07-30T09:31:00", "symbol": "XRX", "action": "BUY", "qty": 50.0}}
    (tmp_path / ".webull_sync_state.json").write_text(json.dumps(
        {"written": {}, "last_run_day": "2026-12-29", "saved_fills": bad, "seen_fills": bad,
         "wide_day": "2026-12-29"}))
    out, _, state, _ = _sync(tmp_path, monkeypatch, [OLD], {"CNTB": 1.0}, [0])
    assert out == [[]] and "XRX" not in state.read_text()


def test_a_sale_missing_in_our_own_list_warns_for_its_week_then_rests(tmp_path, monkeypatch):
    """It also blocks the name's next trades no longer than that."""
    buy = _fill("BUY", 5, 3.5, datetime(2026, 12, 29, 9, 31), symbol="ABC", exec_id="b")
    later = [_fill("BUY", 2, 3.0, datetime(2027, 1, 12, 10, 0), symbol="ABC", exec_id="b2"),
             _fill("SELL", 2, 4.0, datetime(2027, 1, 12, 11, 0), symbol="ABC", exec_id="s2")]
    out, _, _, db = _sync(tmp_path, monkeypatch, [buy] + later, {}, [0, -6, -8, -13])
    warn = ["  [webull] WARNING reconcile drift: ABC Webull 0 vs journal 5"]
    assert out == [warn, warn, [], []]
    assert _saved(db) == {"s2": ("LONG", 2, 3.0, 4.0, 2.0)}


# -- trades from the kept list, not from the last 7 days (readers of cb0740ac, 2026-12-30) -------

@pytest.mark.parametrize("days", [[1, 0], [0], [0, -1]])
def test_a_share_held_for_months_gets_its_trade_when_sold(tmp_path, monkeypatch, days):
    out, _, _, db = _sync(tmp_path, monkeypatch, [OLD, SOLD], lambda t: {} if t >= SOLD["dt"] else {"CNTB": 1.0}, days)
    assert _saved(db) == {"new": ("LONG", 1, 2.5, 3.0, 0.49)} and out[-1] == []


def test_sold_in_the_morning_before_the_first_long_read(tmp_path, monkeypatch):
    """Nothing false in the morning, the trade in the evening."""
    held = {}
    early = dict(SOLD, dt=datetime(2026, 12, 30, 10, 0))
    _, _, _, db = _sync(tmp_path, monkeypatch, [OLD, early], held, [0], hour=11)
    assert not _written(db)
    _, _, _, db = _sync(tmp_path, monkeypatch, [OLD, early], held, [0])
    assert _saved(db) == {"new": ("LONG", 1, 2.5, 3.0, 0.49)}


def test_a_sale_whose_buy_nobody_knows_makes_no_trade(tmp_path, monkeypatch):
    again = [_fill("BUY", 1, 6.5, datetime(2026, 12, 30, 15, 30), symbol="CNTB", exec_id="b2", account="Webull-9999"),
             _fill("SELL", 1, 7.0, datetime(2026, 12, 30, 15, 40), symbol="CNTB", exec_id="s2", account="Webull-9999")]
    _, _, _, db = _sync(tmp_path, monkeypatch, [SOLD] + again, {}, [0, -1, -9])
    assert _saved(db) == {"s2": ("LONG", 1, 6.5, 7.0, 0.5)}      # no short 3.0 -> 6.5


D = lambda d, h=15: datetime(2026, 12, d, h, 0)
HELD_OVER = [_fill("BUY", 100, 5.0, D(14), exec_id="B1"), _fill("SELL", 100, 6.0, D(17, 10), exec_id="S1"),
             _fill("BUY", 100, 6.5, D(17, 11), exec_id="B2"), _fill("SELL", 100, 7.0, D(17, 12), exec_id="S2")]
ADDED_TO = [_fill("BUY", 100, 5.0, D(14), exec_id="B1"), _fill("BUY", 50, 6.5, D(17, 10), exec_id="B2"),
            _fill("SELL", 150, 7.0, D(17, 12), exec_id="S1")]


@pytest.mark.parametrize("fills,want", [
    (HELD_OVER, {"S1": ("LONG", 100, 5.0, 6.0, 100.0), "S2": ("LONG", 100, 6.5, 7.0, 50.0)}),
    (ADDED_TO, {"S1": ("LONG", 150, 5.5, 7.0, 225.0)})])
@pytest.mark.parametrize("wide", [None, "gap"])
def test_a_buy_that_leaves_the_7_days_changes_nothing(tmp_path, monkeypatch, fills, want, wide):
    held = lambda t: {k: v for k, v in W._open_positions([f for f in fills if f["dt"] <= t]).items()}
    _, _, _, db = _sync(tmp_path, monkeypatch, fills, held, list(range(16, -1, -1)), wide=wide, last="2026-12-12")
    assert _saved(db) == want and len(_written(db)) == len(want)


@pytest.mark.parametrize("wide", ["gap", None])
def test_first_run_in_the_middle_of_a_position(tmp_path, monkeypatch, wide):
    """The list starts on 23 December: the buy of 14 December is older. Without the long read
    list and holdings do not agree, so nothing is saved rather than 50 at 6.5."""
    fills = [_fill("BUY", 100, 5.0, D(14), exec_id="B1"), _fill("BUY", 50, 6.5, D(29, 10), exec_id="B2"),
             _fill("SELL", 50, 7.0, D(29, 12), exec_id="S1"), _fill("SELL", 100, 7.0, D(30, 12), exec_id="S2")]
    held = lambda t: W._open_positions([f for f in fills if f["dt"] <= t])
    _, _, _, db = _sync(tmp_path, monkeypatch, fills, held, [1, 0], wide=wide)
    assert _saved(db) == ({"S2": ("LONG", 150, 5.5, 7.0, 225.0)} if wide is None else {})


def test_an_incomplete_pull_saves_nothing_and_is_made_up_for(tmp_path, monkeypatch):
    """Ten days of incomplete pulls: the next whole one reaches back to the last whole one."""
    ages = list(range(0, -11, -1))
    trip = [_fill("BUY", 10, 2.0, NOW + timedelta(days=1), exec_id="b"), _fill("SELL", 10, 3.0, NOW + timedelta(days=1, minutes=-0) , exec_id="s")]
    trip[0]["dt"] -= timedelta(minutes=5)
    _, asked, state, db = _sync(tmp_path, monkeypatch, trip, {}, ages[:-1], gap=ages[1:-1])
    assert not _written(db) and json.loads(state.read_text())["last_run_final"] is False
    _, asked, state, db = _sync(tmp_path, monkeypatch, trip, {}, ages[-1:])
    assert asked == [12] and _saved(db) == {"s": ("LONG", 10, 2.0, 3.0, 10.0)}
    assert json.loads(state.read_text())["last_run_final"] is True


def test_a_day_too_full_to_read_stops_only_that_day(tmp_path, monkeypatch):
    d = lambda day, m: datetime(2026, 12, day, 15, m)
    fills = [_fill("BUY", 5, 2.0, d(28, 1), exec_id="b1"), _fill("SELL", 5, 9.0, d(28, 9), exec_id="s1"),
             _fill("BUY", 5, 2.0, d(29, 1), exec_id="b2"), _fill("SELL", 5, 3.0, d(29, 2), exec_id="s2")]
    _, _, state, db = _sync(tmp_path, monkeypatch, fills, {}, [1, 0], full=[["Main", "2026-12-28"]])
    assert _saved(db) == {"s2": ("LONG", 5, 2.0, 3.0, 5.0)}
    assert json.loads(state.read_text())["last_run_final"] is True


def test_a_real_short_sale_is_a_short_trade(tmp_path, monkeypatch):
    f = W._order_to_fill(_real_sale(side="SHORT"))
    assert (f["action"], f["short"]) == ("SELL", True)
    fills = [_fill("SELL", 10, 5.0, D(29, 10), exec_id="o", short=True), _fill("BUY", 10, 4.0, D(29, 11), exec_id="c")]
    _, _, _, db = _sync(tmp_path, monkeypatch, fills, {}, [0])
    assert _saved(db) == {"c": ("SHORT", 10, 5.0, 4.0, 10.0)}


def test_a_trade_already_in_the_journal_is_left_alone(tmp_path, monkeypatch):
    """The state file is lost: the 180-day import meets the saved trades again."""
    (tmp_path / ".webull_sync_state.json").write_text("{}")
    monkeypatch.setattr(W, "owner_safe", lambda db, col, items: [
        (i, {k: v for k, v in d.items() if k != "createdAt"}) for i, d in items])
    _, _, state, db = _sync(tmp_path, monkeypatch, [OLD, SOLD], {}, [0, 0])
    assert not _written(db) and json.loads(state.read_text())["frozen"] == ["wb_new"]


def test_a_position_read_that_fails_for_one_account_is_not_flat(monkeypatch):
    from types import SimpleNamespace as NS

    def pos(aid):
        if aid == "B":
            raise RuntimeError("busy")
        return NS(json=lambda: [])
    monkeypatch.setattr(W.time, "sleep", lambda s: None)
    monkeypatch.setattr(W, "_client", lambda keys: NS(account_v2=NS(
        get_account_list=lambda: NS(json=lambda: [{"account_id": "A"}, {"account_id": "B"}]),
        get_account_position=pos)))
    assert W.fetch_positions({}, log=lambda m: None) is None


@pytest.mark.parametrize("list_fails, b_fails, want, asked", [
    (0, 0, {"CNTB": 3.0}, ["A", "B"]),
    (1, 1, {"CNTB": 3.0}, ["A", "B", "B"]),        # one busy answer each: asked again, not doubled
    (0, 2, None, ["A", "B", "B"]),                 # twice: unknown, and no third try
    (2, 0, None, []),
])
def test_a_holdings_read_is_repeated_once(monkeypatch, list_fails, b_fails, want, asked):
    from types import SimpleNamespace as NS
    fails, seen, slept = {"list": list_fails, "B": b_fails}, [], []

    def answer(name, rows):
        if fails.get(name, 0) > 0:
            fails[name] -= 1
            raise RuntimeError("busy")
        return NS(json=lambda: rows)

    def pos(aid):
        seen.append(aid)
        return answer(aid, [{"symbol": "CNTB", "quantity": "1" if aid == "A" else "2"}])
    monkeypatch.setattr(W.time, "sleep", slept.append)
    monkeypatch.setattr(W, "_client", lambda keys: NS(account_v2=NS(
        get_account_list=lambda: answer("list", [{"account_id": "A"}, {"account_id": "B"}]),
        get_account_position=pos)))
    assert W.fetch_positions({}, log=lambda m: None) == want
    assert seen == asked and slept.count(4.0) == min(list_fails, 1) + min(b_fails, 1)


# -- a full answer is asked again in halves ---------------------------------------------------

def _broker(monkeypatch, per_day, cap=100):
    """A Webull that answers with at most `cap` orders, leaving out every other fill beyond it.
    per_day: {date: number of cancelled orders}; each such day also has a buy and a sell."""
    import sys
    import types
    from datetime import timedelta
    from types import SimpleNamespace as NS
    mods = {n: types.ModuleType(n) for n in ("webull", "webull.core", "webull.core.exception",
                                             "webull.core.exception.exceptions")}

    class ServerException(Exception):
        pass
    mods["webull.core.exception.exceptions"].ServerException = ServerException
    for n, m in mods.items():
        monkeypatch.setitem(sys.modules, n, m)
    monkeypatch.setattr(W.time, "sleep", lambda s: None)
    asked = []

    def history(acct, page_size, start_date, end_date):
        asked.append((start_date, end_date))
        out = []
        for d, n in per_day.items():
            if start_date <= d < end_date:
                out += [{"status": "CANCELLED", "symbol": "ZZZ"}] * n
                out += [{"status": "FILLED", "symbol": "AB", "side": side, "filled_quantity": "5",
                         "filled_price": "2.0", "filled_time": f"{d}T15:0{m}:00Z", "order_id": d + side}
                        for m, side in ((1, "BUY"), (2, "SELL"))]
        return NS(json=lambda: out[:cap])
    monkeypatch.setattr(W, "_client", lambda keys: NS(
        account_v2=NS(get_account_list=lambda: NS(json=lambda: [{"account_id": "A1"}])),
        order_v2=NS(get_order_history=history)))
    return asked


def test_a_busy_week_is_read_whole(monkeypatch):
    asked = _broker(monkeypatch, {"2026-12-2%d" % i: 30 for i in range(1, 6)})
    gaps = []
    fills = W.fetch_fills({}, "2026-12-20", "2026-12-28", log=lambda m: None, gaps=gaps)
    assert len(fills) == 10 and gaps == [] and len(asked) > 1
    assert W._open_positions(fills) == {}


def test_a_quiet_week_is_one_question(monkeypatch):
    asked = _broker(monkeypatch, {"2026-12-21": 20})
    assert len(W.fetch_fills({}, "2026-12-20", "2026-12-28", log=lambda m: None)) == 2
    assert asked == [("2026-12-20", "2026-12-28")]


def test_a_single_day_that_is_full_is_named_as_a_gap(monkeypatch):
    _broker(monkeypatch, {"2026-12-21": 150})
    gaps = []
    W.fetch_fills({}, "2026-12-20", "2026-12-28", log=lambda m: None, gaps=gaps)
    assert gaps == ["2026-12-21 full (100 orders)"]
    gaps, full = [], []
    W.fetch_fills({}, "2026-12-20", "2026-12-28", log=lambda m: None, gaps=gaps, full=full)
    assert gaps == [] and full == [["Webull", "2026-12-21"]]


def test_a_pull_stops_asking_after_its_time(monkeypatch):
    asked = _broker(monkeypatch, {"2026-12-2%d" % i: 150 for i in range(1, 6)})
    t = {"s": 0.0}
    monkeypatch.setattr(W.time, "monotonic", lambda: t.update(s=t["s"] + 50) or t["s"])
    gaps = []
    W.fetch_fills({}, "2026-12-20", "2026-12-28", log=lambda m: None, gaps=gaps)
    assert len(asked) == 2 and gaps and all("time limit" in g for g in gaps)


# -- fees as Webull really sends them (a sale of 4 September 2026, ids and account taken out) ---

def _real_sale(**kw):
    return dict({"side": "SELL", "status": "FILLED", "symbol": "CDTG", "filled_quantity": "1000",
                 "filled_price": "1.53", "filled_time": "2026-09-04T14:56:00.000Z",
                 "instrument_type": "EQUITY", "order_id": "masked", "commission": {},
                 "fees": [{"type": "SEC_FEE", "actual_value": "0.04", "receivable_value": "0.04"},
                          {"type": "FINRA_FEE", "actual_value": "0.2", "receivable_value": "0.2"}]}, **kw)


@pytest.mark.parametrize("kw,fee", [
    ({}, 0.24), ({"fees": []}, 0.0), ({"fees": None, "commission": None}, 0.0), ({"fees": "0.05"}, 0.05),
    ({"commission": {"actual_commission": "1.00", "receivable_commission": "1.00"}}, 1.24),
    ({"fees": [{"type": "SEC_FEE", "receivable_value": "0.04"}]}, 0.04), ({"fees": ["?"]}, 0.0)])
def test_fees_are_read_from_webulls_list(kw, fee):
    assert W._order_to_fill(_real_sale(**kw))["fee"] == fee


def test_the_fee_reaches_the_trade():
    buy = W._order_to_fill(_real_sale(side="BUY", fees=[], order_id="b", filled_time="2026-09-04T14:55:00.000Z"))
    t, = W.build_trades([buy, W._order_to_fill(_real_sale())])
    assert (t["grossPnl"], t["fees"], t["pnl"]) == (0.0, 0.24, -0.24)


def _day_trip(fee, **kw):
    d = datetime(2026, 12, 29, 15, 0)
    return [_fill("BUY", 10, 2.0, d, exec_id="b1", **kw),
            _fill("SELL", 10, 3.0, d.replace(minute=5), exec_id="s1", fee=fee, **kw)]


def test_a_trade_saved_before_fees_were_read_keeps_its_figures(tmp_path, monkeypatch):
    old, = W.build_trades(_day_trip(0.0))
    (tmp_path / ".webull_sync_state.json").write_text(json.dumps(
        {"written": {old["doc_id"]: W._trade_hash(old)}, "last_run_day": "2026-12-29"}))
    _, _, state, db = _sync(tmp_path, monkeypatch, _day_trip(0.24), {}, [0, 0])
    assert not _written(db)
    assert json.loads(state.read_text())["frozen"] == [old["doc_id"]]


def test_a_new_trade_gets_a_fee_that_webull_adds_later(tmp_path, monkeypatch):
    (tmp_path / ".webull_sync_state.json").write_text(json.dumps(
        {"written": {}, "last_run_day": "2026-12-28"}))
    _, _, _, db = _sync(tmp_path, monkeypatch, _day_trip(0.0), {}, [1])
    assert [(d["fees"], d["pnl"]) for d in _written(db)] == [(0.0, 10.0)]
    _, _, _, db = _sync(tmp_path, monkeypatch, _day_trip(0.24), {}, [0])
    assert [(d["fees"], d["pnl"]) for d in _written(db)] == [(0.24, 9.76)]


@pytest.mark.parametrize("at, waits", [("10:04:44", False), ("10:04:46", True), ("10:05:00", True), ("10:06:29", True),
                                       ("10:06:31", False), ("16:10:00", False), ("09:25:10", False)])
def test_a_pull_keeps_away_from_the_end_of_a_bar(at, waits):
    assert W._bar_end_now(datetime.strptime("2026-12-30 " + at, "%Y-%m-%d %H:%M:%S")) is waits
