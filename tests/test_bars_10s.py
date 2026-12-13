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


def test_memo_serves_the_same_answer_until_the_master_file_changes(monkeypatch, tmp_path):
    """Board 294: a repeated get_bars is answered from the memo; a changed master file or the live tail is not."""
    import os
    import augur_engine.data as data
    _fake(monkeypatch, "nt_noadj_eth")
    f = tmp_path / "es10.csv"
    f.write_text("x")
    monkeypatch.setattr(data, "UPLOADS", str(tmp_path))
    monkeypatch.setattr(bars, "find_master", lambda *a, **k: {"name": "ES 10s", "source": "nt_noadj_eth", "instrument": "ES", "filename": "es10.csv"})
    bars._MEMO.clear()
    calls = []
    real = bars._load_session_bars
    monkeypatch.setattr(bars, "_load_session_bars", lambda *a, **k: (calls.append(1), real(*a, **k))[1])
    p = {"instrument": "ES", "timeframe": "10s", "session": "eth", "entry_time": "2026-12-11 12:00", "pad_sessions": 0}
    r1 = bars.load_session_bars(".", dict(p), log=lambda *a: None)
    r2 = bars.load_session_bars(".", dict(p), log=lambda *a: None)
    assert r1["ok"] and r1["bars"] == r2["bars"] and r1["meta"] == r2["meta"] and len(calls) == 1
    r2["served_by"] = "local"                                   # a caller's own keys do not leak into the memo
    assert "served_by" not in bars.load_session_bars(".", dict(p), log=lambda *a: None)
    f.write_text("xx")                                          # the master grew: built fresh
    os.utime(str(f), (1, 1))
    bars.load_session_bars(".", dict(p), log=lambda *a: None)
    assert len(calls) == 2
    bars.load_session_bars(".", dict(p, pad_sessions=1), log=lambda *a: None)      # another request: its own answer
    assert len(calls) == 3
    bars._MEMO.clear()


def test_warm_reads_each_chart_master_tail_and_never_raises(monkeypatch):
    """Board 294: warm() fills the tail cache for the chart's masters; a missing or broken one is skipped."""
    seen = []
    monkeypatch.setattr(bars, "find_master", lambda i, tf, se=None, *a, **k: None if i == "NQ" else {"filename": i + tf + ".csv", "name": i + tf})

    def tail(m, log=print):
        if m["filename"].startswith("ES5m"):
            raise OSError("gone")
        seen.append(m["filename"])
    monkeypatch.setattr(bars, "_tail_frame", tail)
    n = bars.warm(log=lambda *a: None)
    assert n == 3 and seen == ["ES10s.csv", "ES1m.csv", "ES30m.csv"]


def test_warm_thread_runs_beside_the_caller(monkeypatch):
    import threading
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
    import fs_mirror_server as srv
    done = threading.Event()
    monkeypatch.setattr(bars, "warm", lambda log=print: done.set())
    t = srv.warm_bars(log=lambda *a: None, delay=0)
    assert t.daemon and done.wait(10)
