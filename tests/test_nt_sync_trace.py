"""Board 210 (2026-12-01): NinjaTrader drops a REAL fill it cannot name (expired live token);
nt_sync recovers it from the NT8 trace. Pins the trace parser, the name maps, the settle/cutoff
rules, the fills_trace.csv sidecar and the duplicate guard against an imported broker trade."""
import os
import types
from datetime import datetime

from api import nt_sync as N


def _block(label, name, ts, action, qty, px, exec_type="Trade", acct=1676735, contract=4470324):
    extra = ('  "lastQty": %d,\n  "lastPx": %s,\n' % (qty, px)) if exec_type == "Trade" else ""
    return ("2026-11-30 13:50:11:364 (%s) Tradovate.Adapter.ProcessExecutionReportEntity data='{\n"
            '  "id": 1,\n  "name": "%s",\n  "accountId": %d,\n  "contractId": %d,\n'
            '  "timestamp": "%s",\n  "tradeDate": {\n    "year": 2026,\n    "month": 11,\n    "day": 30\n  },\n'
            '  "orderId": 77,\n  "execType": "%s",\n  "action": "%s",\n%s'
            '  "providerOrderId": "x"\n}\'\n') % (label, name, acct, contract, ts, exec_type, action, extra)


TEXT = ("2026-11-30 13:50:11:215 (Live) Tradovate.Adapter.GetContractSymbol1 resp='Expired Access Token'\n"
        + _block("Live", "B1", "2026-11-30T20:50:11.176Z", "Buy", 1, "27192.25", exec_type="New")
        + _block("Live", "B1", "2026-11-30T20:50:11.176Z", "Buy", 1, "27192.25")
        + _block("Live", "B1", "2026-11-30T20:50:11.176Z", "Buy", 1, "27192.25")      # logged twice
        + _block("Simulation", "S1", "2026-11-30T20:51:00.000Z", "Sell", 11, "27190.0", acct=46113909)
        + _block("Live", "X1", "2026-11-30T20:50:31.596Z", "Sell", 1, "27195.25"))


def test_parser_keeps_trades_once_and_skips_non_trades():
    reps = N.parse_trace_text(TEXT)
    assert [(r["label"], r["name"]) for r in reps] == [("Live", "B1"), ("Simulation", "S1"), ("Live", "X1")]
    b1 = reps[0]
    assert b1["ts"] == datetime(2026, 11, 30, 20, 50, 11) and b1["action"] == "BUY"
    assert b1["qty"] == 1 and b1["price"] == 27192.25 and b1["contractId"] == "4470324"


def test_parser_skips_a_block_cut_off_mid_write():
    cut = _block("Live", "Z9", "2026-11-30T21:00:00.000Z", "Buy", 1, "1.0").split("\n")
    reps = N.parse_trace_text(TEXT + "\n".join(cut[:8]))
    assert "Z9" not in [r["name"] for r in reps]


def _csv_fill(eid, account, inst):
    return {"exec_id": eid, "account": account, "instrument": inst}


def test_maps_learn_from_written_fills_account_only_from_live():
    reps = N.parse_trace_text(TEXT)
    maps = N.learn_trace_maps(reps, [_csv_fill("S1", "DEMO7240108", "MNQ 12-26")])
    assert maps["contract"] == {"4470324": "MNQ 12-26"}
    assert maps["account"] == {}          # a sim fill never names the live account
    maps = N.learn_trace_maps(reps, [_csv_fill("X1", "1810769", "MNQ 12-26")], maps)
    assert maps["account"] == {"1676735": "1810769"}


MAPS = {"contract": {"4470324": "MNQ 12-26"}, "account": {"1676735": "1810769"}}
NOW = datetime(2026, 12, 1, 0, 0, 0)


def test_candidates_live_only_unknown_ids_settled_and_after_cutoff():
    reps = N.parse_trace_text(TEXT)
    rows, un = N.trace_candidates(reps, {"X1"}, MAPS, now_utc=NOW, since=datetime(2026, 11, 1), settle=180)
    assert [r["ExecutionId"] for r in rows] == ["B1"] and un == []
    r = rows[0]
    assert (r["Account"], r["Instrument"], r["Action"], r["Qty"], r["Price"], r["Time"]) == \
        ("1810769", "MNQ 12-26", "BUY", "1", "27192.25", "2026-11-30 20:50:11")
    # before the cutoff: left alone
    assert N.trace_candidates(reps, set(), MAPS, now_utc=NOW, since=datetime(2026, 12, 1))[0] == []
    # too fresh: the AddOn may still write it
    fresh = datetime(2026, 11, 30, 20, 51, 0)
    assert [r["ExecutionId"] for r in N.trace_candidates(reps, set(), MAPS, now_utc=fresh, since=datetime(2026, 11, 1))[0]] == []


def test_unknown_contract_is_counted_not_guessed():
    reps = N.parse_trace_text(TEXT)
    rows, un = N.trace_candidates(reps, set(), {"contract": {}, "account": MAPS["account"]},
                                  now_utc=NOW, since=datetime(2026, 11, 1))
    assert rows == [] and [r["name"] for r in un] == ["B1", "X1"]


def test_merge_writes_sidecar_once_and_fills_csv_wins(tmp_path):
    tdir = tmp_path / "trace"
    tdir.mkdir()
    (tdir / "trace.20261130.00000.txt").write_text(TEXT, encoding="utf-8")
    fp = str(tmp_path / "fills.csv")
    open(fp, "w").write("ExecutionId,Time,Account,Instrument,Action,Qty,Price,Commission,OrderId,SignalName\n"
                        "S1,2026-11-30 20:51:00,DEMO7240108,MNQ 12-26,SELL,11,27190.0,0,1,\n")
    csv_fills = N.parse_fills(fp)
    st = {"trace_maps": {"account": {"1676735": "1810769"}}}
    old = N.TRACE_FROM
    N.TRACE_FROM = datetime(2026, 11, 1)
    try:
        extra, info = N.merge_trace_fills(csv_fills, fp, st, log=lambda *a: None, trace_dir=str(tdir), now_utc=NOW)
        assert info["trace_adopted"] == 2 and [f["exec_id"] for f in extra] == ["B1", "X1"]
        assert all(f["trace"] for f in extra) and st["trace_maps"]["contract"] == {"4470324": "MNQ 12-26"}
        extra2, info2 = N.merge_trace_fills(csv_fills, fp, st, log=lambda *a: None, trace_dir=str(tdir), now_utc=NOW)
        assert info2["trace_adopted"] == 0 and len(extra2) == 2
        assert open(N._trace_path(fp)).read().count("\n") == 3          # header + 2, never re-appended
        # the AddOn later writes X1 itself: fills.csv wins, the sidecar copy is dropped
        csv_fills2 = csv_fills + [{"exec_id": "X1", "account": "1810769", "instrument": "MNQ 12-26"}]
        extra3, _ = N.merge_trace_fills(csv_fills2, fp, st, log=lambda *a: None, trace_dir=str(tdir), now_utc=NOW)
        assert [f["exec_id"] for f in extra3] == ["B1"]
    finally:
        N.TRACE_FROM = old


def test_trade_built_from_trace_fills_is_marked():
    fills = [
        {"exec_id": "B1", "dt": datetime(2026, 11, 30, 20, 50, 11), "account": "1810769", "instrument": "MNQ 12-26",
         "action": "BUY", "qty": 1, "price": 27192.25, "commission": 0.0, "order_id": "77", "_i": 1000000, "trace": True},
        {"exec_id": "X1", "dt": datetime(2026, 11, 30, 20, 50, 31), "account": "1810769", "instrument": "MNQ 12-26",
         "action": "SELL", "qty": 1, "price": 27195.25, "commission": 0.0, "order_id": "78", "_i": 5},
        {"exec_id": "B2", "dt": datetime(2026, 11, 30, 21, 0, 0), "account": "1810769", "instrument": "MNQ 12-26",
         "action": "BUY", "qty": 1, "price": 27200.0, "commission": 0.0, "order_id": "79", "_i": 6},
        {"exec_id": "X2", "dt": datetime(2026, 11, 30, 21, 1, 0), "account": "1810769", "instrument": "MNQ 12-26",
         "action": "SELL", "qty": 1, "price": 27201.0, "commission": 0.0, "order_id": "80", "_i": 7},
    ]
    t1, t2 = N.build_trades(fills)
    assert t1["doc_id"] == "nt_X1" and t1.get("_trace") is True and t1["pnl"] == 4.12
    assert "_trace" not in t2           # the next round trip used only fills.csv fills


class _Snap:
    def __init__(self, i, d):
        self.id, self._d = i, d

    def to_dict(self):
        return dict(self._d)


class _Col:
    def __init__(self, docs):
        self.docs = docs

    def where(self, *a, filter=None):
        d = filter.value if filter is not None else a[2]
        return types.SimpleNamespace(stream=lambda: [_Snap(i, v) for i, v in self.docs.items() if v["date"] == d])


def test_duplicate_guard_finds_an_imported_broker_trade():
    t = {"doc_id": "nt_206811034880", "date": "2026-11-19", "symbol": "MNQ", "size": 1,
         "entry": 26642.25, "exit": 26609.0}
    col = _Col({"9bzpQ0dNCgkIBvP0cmd4": {"date": "2026-11-19", "symbol": "MNQ", "size": 1,
                                         "entry": 26642.25, "exit": 26609}})
    assert N.trace_trade_covered(col, t) == "9bzpQ0dNCgkIBvP0cmd4"
    assert N.trace_trade_covered(_Col({"nt_206811034880": dict(t)}), t) is None   # its own doc is not a duplicate
    assert N.trace_trade_covered(_Col({"a": {**t, "exit": 26610}}), t) is None
