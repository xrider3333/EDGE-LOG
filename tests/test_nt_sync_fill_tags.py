import datetime as dt

from api import nt_sync as N


def test_tagged_closing_fill_marks_trade_stats_excluded(monkeypatch):
    t0 = dt.datetime(2026, 12, 3, 17, 0)
    fills = [
        {"exec_id": "e1", "dt": t0, "account": "Sim101", "instrument": "MNQ 12-26", "action": "BUY", "qty": 1,
         "price": 100.0, "commission": 0.0, "order_id": "o1", "name": "NZ", "_i": 0},
        {"exec_id": "x9", "dt": t0 + dt.timedelta(minutes=5), "account": "Sim101", "instrument": "MNQ 12-26",
         "action": "SELL", "qty": 1, "price": 90.0, "commission": 0.0, "order_id": "o2", "name": "Close", "_i": 1},
    ]
    monkeypatch.setattr(N, "FILL_TAGS", {"x9": {"tag": "WATCHDOG_ERROR", "note": "n"}})
    tr = N.build_trades(fills)
    assert tr[-1]["statsExcluded"] is True and tr[-1]["fillTag"] == "WATCHDOG_ERROR"
    monkeypatch.setattr(N, "FILL_TAGS", {})
    assert "statsExcluded" not in N.build_trades(fills)[-1]
