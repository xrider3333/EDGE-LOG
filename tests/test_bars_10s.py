"""api/bars.py serves sub-minute (10s) candles: seconds kept, NT bar-END stamp -> bar START, pad 0 honoured."""
import pandas as pd

from api import bars


def _fake(monkeypatch, source):
    idx = pd.date_range("2026-12-10 09:30:10", periods=6, freq="10s", tz="US/Eastern")
    idx = idx.append(pd.date_range("2026-12-11 09:30:10", periods=6, freq="10s", tz="US/Eastern"))
    arr = {"index": idx, "open": [1.0] * 12, "high": [2.0] * 12, "low": [0.5] * 12, "close": [1.5] * 12, "volume": [3] * 12}
    monkeypatch.setattr(bars, "find_master", lambda *a, **k: {"name": "ES 10s", "source": source, "instrument": "ES"})
    monkeypatch.setattr(bars, "load_master_arrays", lambda m, date_from=None, date_to=None: arr)


def test_10s_keeps_seconds_and_shifts_nt_end_stamp(monkeypatch):
    _fake(monkeypatch, "nt_noadj_eth")
    r = bars.load_session_bars(".", {"instrument": "ES", "timeframe": "10s", "session": "eth",
                                     "entry_time": "2026-12-11 12:00", "pad_sessions": 0}, log=lambda *a: None)
    assert r["ok"]
    assert r["meta"]["sessions"] == ["2026-12-11"]
    assert [b["t"] for b in r["bars"][:2]] == ["2026-12-11 09:30:00", "2026-12-11 09:30:10"]


def test_minute_sizes_unchanged(monkeypatch):
    _fake(monkeypatch, "db_noadj_eth")
    r = bars.load_session_bars(".", {"instrument": "ES", "timeframe": "1m", "session": "eth",
                                     "entry_time": "2026-12-11 12:00", "pad_sessions": 0}, log=lambda *a: None)
    assert r["ok"] and r["meta"]["sessions"] == ["2026-12-10", "2026-12-11"]   # 0 still means the default 1
    assert r["bars"][0]["t"] == "2026-12-10 09:30"
