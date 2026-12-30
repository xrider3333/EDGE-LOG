"""Unit tests for api.webull_sync.build_trades — Webull fills -> round-trip trades.

Shares the FIFO open->flat pairing (and the position-flip splitter) with nt_sync, but
with stock P&L and the full symbol kept. These pin the basic round-trip and the flip
fix from issue #7 (a single fill overshooting flat becomes a close + a new open).
"""
from datetime import datetime

from api import webull_sync as W


def _fill(action, qty, price, dt, *, account="Main", symbol="AAPL", exec_id="x", fee=0.0):
    return {"account": account, "symbol": symbol, "action": action, "qty": qty,
            "price": price, "dt": dt, "exec_id": exec_id, "fee": fee}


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

def _sync(tmp_path, monkeypatch, history, held, days, wide_fails=False, wide_gap=False, gap=False,
          hour=17):
    """sync_trades once per day in `days` (ages in days: 0 = today) with a stand-in Webull that
    answers a history request like the real one: only the fills inside the window asked for."""
    import sys
    import types
    from datetime import timedelta
    from unittest.mock import MagicMock
    monkeypatch.setitem(sys.modules, "webull", types.ModuleType("webull"))
    now0, asked, out = datetime(2026, 12, 30, hour, 0), [], []
    clock = {"t": now0}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["t"]
    monkeypatch.setattr(W, "datetime", Clock)
    monkeypatch.setattr(W, "_ny_now", lambda: clock["t"])
    monkeypatch.setattr(W, "load_keys", lambda p: {"backfill_days": 180})
    monkeypatch.setattr(W, "fetch_balance", lambda keys, log=print: None)
    monkeypatch.setattr(W, "fetch_positions", lambda keys, log=print: dict(held))

    def fetch(keys, start, end, log=print, gaps=None):
        span = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).days
        asked.append(span)
        if wide_fails and span > 30:
            raise RuntimeError("busy")
        if gap or (wide_gap and span > 30):
            gaps.append("full")
        return [f for f in history if start <= f["dt"].strftime("%Y-%m-%d") < end]
    monkeypatch.setattr(W, "fetch_fills", fetch)
    state = tmp_path / ".webull_sync_state.json"
    if not state.exists():
        state.write_text('{"written": {}, "last_run_day": "2026-12-01"}')
    db = MagicMock()
    for age in days:
        clock["t"] = now0 - timedelta(days=age)
        lines = []
        W.sync_trades(db, "u", keys_path=str(tmp_path / "k.json"), log=lines.append, force=True)
        out.append([x for x in lines if "drift" in x])
    return out, asked, state, db


OLD = _fill("BUY", 1, 2.5, datetime(2026, 9, 30, 15, 0), symbol="CNTB", exec_id="old", account="Webull-9999")


def test_a_share_bought_months_ago_is_no_drift_and_is_asked_for_once(tmp_path, monkeypatch):
    out, asked, state, db = _sync(tmp_path, monkeypatch, [OLD], {"CNTB": 1.0}, [2, 1, 0])
    assert out == [[], [], []]
    assert asked == [8, 181, 8, 8]                    # the long window once, then never again
    assert "9999" not in state.read_text()            # no account in the saved list
    assert not db.batch.return_value.set.called       # an old fill never reaches the journal


def test_a_real_mismatch_still_warns_and_asks_once_a_day(tmp_path, monkeypatch):
    out, asked, *_ = _sync(tmp_path, monkeypatch, [OLD], {"CNTB": 1.0, "QQQ": 6.0}, [1, 0, 0])
    assert out == [["  [webull] WARNING reconcile drift: QQQ Webull 6 vs journal 0"]] * 3
    assert asked == [8, 181, 8, 181, 8]


def test_the_sale_of_the_old_share_ends_flat(tmp_path, monkeypatch):
    _sync(tmp_path, monkeypatch, [OLD], {"CNTB": 1.0}, [1])
    sale = _fill("SELL", 1, 3.0, datetime(2026, 12, 30, 15, 0), symbol="CNTB", exec_id="new")
    out, *_ = _sync(tmp_path, monkeypatch, [OLD, sale], {}, [0])
    assert out == [[]]


def _page(db):
    """What the page shows: the recon block of meta/webull_sync, None = no badge."""
    calls = db.collection.return_value.document.return_value.collection.return_value \
        .document.return_value.set.call_args_list
    return calls[-1].args[0].get("recon")


import json

import pytest  # noqa: E402


@pytest.mark.parametrize("kw", [dict(wide_fails=True), dict(wide_gap=True), dict(gap=True),
                                dict(hour=11)])
def test_an_incomplete_list_gives_no_comparison_and_no_badge(tmp_path, monkeypatch, kw):
    """Long read failed / full / the daily pull full / before the close (not asked yet)."""
    out, asked, _, db = _sync(tmp_path, monkeypatch, [OLD], {"CNTB": 1.0}, [0], **kw)
    assert out == [[]] and _page(db) is None
    if kw.get("hour") == 11:
        assert asked == [8]                         # the long question never in market hours


def test_a_known_mismatch_still_warns_in_the_morning(tmp_path, monkeypatch):
    _sync(tmp_path, monkeypatch, [OLD], {"QQQ": 6.0}, [1])
    out, asked, _, db = _sync(tmp_path, monkeypatch, [OLD], {"QQQ": 6.0}, [0], hour=11)
    assert out == [["  [webull] WARNING reconcile drift: QQQ Webull 6 vs journal 0"]] and asked == [8]
    assert _page(db)["ok"] is False


def test_a_part_fill_that_grows_counts_once():
    a, b = dict(OLD, qty=1.0), dict(OLD, qty=3.0)
    assert W._open_positions(W.merge_saved(W.merge_saved({}, [a]), [b]).values()) == {"CNTB": 3.0}


def test_half_a_trade_in_the_long_answer_is_no_open_share(tmp_path, monkeypatch):
    """Webull's long answer left out the sale of XRX (closed the same day): not a drift."""
    half = _fill("BUY", 50, 3.5, datetime(2026, 7, 30, 9, 31), symbol="XRX", exec_id="half")
    out, *_ = _sync(tmp_path, monkeypatch, [OLD, half], {"CNTB": 1.0}, [1, 0])
    assert out == [[], []]


def test_the_list_of_the_first_version_is_dropped(tmp_path, monkeypatch):
    import json
    bad = {"half": {"dt": "2026-07-30T09:31:00", "symbol": "XRX", "action": "BUY", "qty": 50.0}}
    (tmp_path / ".webull_sync_state.json").write_text(json.dumps(
        {"written": {}, "last_run_day": "2026-12-29", "saved_fills": bad, "wide_day": "2026-12-29"}))
    out, _, state, _ = _sync(tmp_path, monkeypatch, [OLD], {"CNTB": 1.0}, [0])
    assert out == [[]] and "XRX" not in state.read_text()


def test_a_sale_missing_in_our_own_list_still_warns(tmp_path, monkeypatch):
    buy = _fill("BUY", 5, 3.5, datetime(2026, 12, 29, 9, 31), symbol="ABC", exec_id="b")
    out, asked, *_ = _sync(tmp_path, monkeypatch, [buy], {}, [0])
    assert out == [["  [webull] WARNING reconcile drift: ABC Webull 0 vs journal 5"]] and asked == [8]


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


# -- a sale whose buy is older than the 7-day pull ----------------------------------------------

def test_a_sale_after_more_than_a_week_is_settled_by_the_long_read(tmp_path, monkeypatch):
    sale = _fill("SELL", 1, 3.0, datetime(2026, 12, 30, 15, 0), symbol="CNTB", exec_id="new")
    out, asked, *_ = _sync(tmp_path, monkeypatch, [OLD, sale], {}, [0, 0])
    assert out == [[], []] and asked == [8, 181, 8]


def test_a_sale_without_any_buy_still_warns(tmp_path, monkeypatch):
    sale = _fill("SELL", 3, 3.0, datetime(2026, 12, 30, 15, 0), symbol="CNTB", exec_id="new")
    out, *_ = _sync(tmp_path, monkeypatch, [OLD, sale], {}, [0])
    assert out == [["  [webull] WARNING reconcile drift: CNTB Webull 0 vs journal -3"]]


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


def _written(db):
    return [c.args[1] for c in db.batch.return_value.set.call_args_list]


def test_a_trade_saved_before_fees_were_read_keeps_its_figures(tmp_path, monkeypatch):
    old, = W.build_trades(_day_trip(0.0))
    (tmp_path / ".webull_sync_state.json").write_text(json.dumps(
        {"written": {old["doc_id"]: W._trade_hash(old)}, "last_run_day": "2026-12-29"}))
    _, _, state, db = _sync(tmp_path, monkeypatch, _day_trip(0.24), {}, [0, 0])
    assert not _written(db)
    assert json.loads(state.read_text())["no_fee_ids"] == [old["doc_id"]]


def test_a_new_trade_gets_a_fee_that_webull_adds_later(tmp_path, monkeypatch):
    (tmp_path / ".webull_sync_state.json").write_text(json.dumps(
        {"written": {}, "last_run_day": "2026-12-28"}))
    _, _, _, db = _sync(tmp_path, monkeypatch, _day_trip(0.0), {}, [1])
    assert [(d["fees"], d["pnl"]) for d in _written(db)] == [(0.0, 10.0)]
    _, _, _, db = _sync(tmp_path, monkeypatch, _day_trip(0.24), {}, [0])
    assert [(d["fees"], d["pnl"]) for d in _written(db)] == [(0.24, 9.76)]
