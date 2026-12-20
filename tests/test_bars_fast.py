"""12-15 (ledger repro): 3 chart get_bars (ES 5m, pad 150) + 30 whoami made 8791 refuse connections.

  * the store queues connections (listen backlog 128, not socketserver's 5).
  * the candle build without a pandas Timestamp per bar gives the same answer as the old loop.
  * a window older than the cached tail reads the whole (small) master once and keeps it; same bars
    as the old full load.
  * the same request asked again while it is being built waits for it (built once).

Temp files only; servers bind port 0, never 8791."""
import json
import os
import sys
import threading
import time

import numpy as np
import pandas as pd
import pytest

from api import bars

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import fs_mirror_server as S  # noqa: E402

Q = lambda *a: None  # noqa: E731


def test_store_queues_connections_instead_of_refusing():
    srv = S.make_server(0)
    try:
        assert srv.request_queue_size >= 128
    finally:
        srv.server_close()


def _old_loop(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("forced: the old loop")
    monkeypatch.setattr(bars, "_build_fast", boom)


def _arrays(n_days=12, per_day=40, freq="5min", vol="float", start="2026-11-20 08:00", tz="US/Eastern"):
    idx = None
    for d in range(n_days):
        day = pd.Timestamp(start) + pd.Timedelta(days=d)
        if day.weekday() >= 5:
            continue
        r = pd.date_range(day, periods=per_day, freq=freq, tz=tz)
        idx = r if idx is None else idx.append(r)
    n = len(idx)
    rng = np.random.default_rng(7)
    c = 6000 + np.cumsum(rng.normal(0, 1.7, n)).round(2) + 0.125
    o = c + rng.normal(0, 0.9, n)
    h = np.maximum(o, c) + np.abs(rng.normal(0, 1.3, n))
    lo = np.minimum(o, c) - np.abs(rng.normal(0, 1.3, n))
    v = rng.integers(0, 900, n)
    v[:per_day] = 0                                          # a session with no volume: VWAP None
    if vol == "float":
        v = v.astype(float)
    elif vol == "none":
        v = None
    elif vol == "list":
        v = v.tolist()
    return {"index": idx, "open": o, "high": h, "low": lo, "close": c, "volume": v}


@pytest.mark.parametrize("tf,source,vol,pad,entry", [
    ("5m", "db_noadj_eth", "float", 1, "2026-11-25 10:07"),
    ("5m", "db_noadj_eth", "int", 150, "2026-11-25 10:07"),
    ("5m", "db_noadj_eth", "none", 3, "2026-11-27 09:00"),
    ("5m", "db_noadj_eth", "list", 2, "2026-11-24 23:59"),
    ("30m", "db_rth", "float", 40, "2026-12-01 12:00"),
    ("10s", "nt_noadj_eth", "float", 0, "2026-11-26 08:01"),
    ("10s", "db_noadj_eth", "int", 1, "2026-11-26 08:01"),
    ("5m", "db_noadj_eth", "float", 1, "2026-11-22 10:00"),       # a weekend: not in the master
])
def test_fast_build_equals_the_old_loop(monkeypatch, tf, source, vol, pad, entry):
    arr = _arrays(freq="10s" if tf == "10s" else "5min", vol=vol)
    monkeypatch.setattr(bars, "find_master", lambda *a, **k: {"name": "ES x", "source": source, "instrument": "ES"})
    monkeypatch.setattr(bars, "load_master_arrays", lambda m, date_from=None, date_to=None: arr)
    monkeypatch.setattr(bars, "_contract_gaps", lambda *a, **k: {})
    p = {"instrument": "ES", "timeframe": tf, "session": "eth", "entry_time": entry,
         "exit_time": entry[:11] + "15:00", "pad_sessions": pad}
    used = []
    real = bars._build_fast
    monkeypatch.setattr(bars, "_build_fast", lambda *a, **k: (used.append(1), real(*a, **k))[1])
    new = bars._load_session_bars(".", dict(p), Q)
    assert used
    _old_loop(monkeypatch)
    old = bars._load_session_bars(".", dict(p), Q)
    assert json.dumps(new) == json.dumps(old)
    assert ("not found in master" in new.get("error", "")) == (entry.startswith("2026-11-22"))


def _write_master(path, days=420):
    t0 = int(pd.Timestamp("2025-06-02 09:30", tz="US/Eastern").timestamp())
    rows = []
    rng = np.random.default_rng(3)
    for d in range(days):
        if (pd.Timestamp("2025-06-02") + pd.Timedelta(days=d)).weekday() >= 5:
            continue
        for k in range(78):
            t = t0 + d * 86400 + k * 300
            c = round(5000 + float(rng.normal(0, 20)), 2)
            rows.append("%d,%.2f,%.2f,%.2f,%.2f,%d" % (t, c - 1, c + 2, c - 2, c, int(rng.integers(1, 500))))
    path.write_text("time,open,high,low,close,volume\n" + "\n".join(rows) + "\n")
    return len(rows)


def test_old_window_reads_only_that_stretch(monkeypatch, tmp_path):
    """Chart sweep 12-20: a window older than the cached tail reads just its stretch of the file (bisected on
    byte offsets), never the whole master, and the bars are the ones the full load gives."""
    import augur_engine.data as data
    n = _write_master(tmp_path / "es5.csv")
    m = {"name": "ES 5m", "source": "db_noadj_rth", "instrument": "ES", "filename": "es5.csv", "timeframe": "5m",
         "session": "rth", "rows": n * 6}                    # rows over-stated: the tail read is short on purpose
    monkeypatch.setattr(data, "UPLOADS", str(tmp_path))
    monkeypatch.setattr(bars, "find_master", lambda *a, **k: m)
    full = []
    real_full = bars.load_master_arrays
    monkeypatch.setattr(bars, "load_master_arrays", lambda *a, **k: (full.append(1), real_full(*a, **k))[1])
    bars._TAIL.clear()
    tail = bars._tail_frame(m, Q)
    assert not tail.attrs["whole"]
    p = {"instrument": "ES", "timeframe": "5m", "session": "rth", "entry_time": "2025-09-10 10:00", "pad_sessions": 20}
    assert pd.Timestamp("2025-08-01", tz="US/Eastern") < tail.index[0]     # the window is older than the tail
    new = [bars._load_session_bars(".", dict(p, pad_sessions=k), Q) for k in (20, 60, 0)]
    new.append(bars._load_session_bars(".", dict(p, entry_time="2025-06-02 10:00", pad_sessions=3), Q))   # the first day
    assert all(r["ok"] for r in new) and full == []                         # no full load
    assert not bars._TAIL[os.path.join(str(tmp_path), "es5.csv")][1].attrs["whole"]
    monkeypatch.setattr(bars, "_range_frame", lambda *a, **k: None)         # the old way: the full load
    old = [bars._load_session_bars(".", dict(p, pad_sessions=k), Q) for k in (20, 60, 0)]
    old.append(bars._load_session_bars(".", dict(p, entry_time="2025-06-02 10:00", pad_sessions=3), Q))
    assert len(full) == 4
    assert [json.dumps(x) for x in new] == [json.dumps(x) for x in old]
    bars._TAIL.clear()


def test_range_frame_equals_the_full_load(monkeypatch, tmp_path):
    import augur_engine.data as data
    _write_master(tmp_path / "es5.csv")
    m = {"name": "ES 5m", "filename": "es5.csv", "timeframe": "5m", "session": "rth"}
    monkeypatch.setattr(data, "UPLOADS", str(tmp_path))
    full = data.load_master_arrays(m)
    ix = full["index"]
    T = lambda s: pd.Timestamp(s, tz="US/Eastern")
    for lo, hi in ((None, None), (T("2025-07-01"), T("2025-07-09")), (None, T("2025-06-03")), (T("2026-07-01"), None),
                   (T("2025-06-07"), T("2025-06-09")), (T("2025-06-02 09:30"), T("2025-06-02 09:35")), (T("2024-01-01"), T("2024-02-01"))):
        w = bars._range_frame(m, lo, hi)
        k = np.ones(len(ix), bool)
        if lo is not None:
            k &= ix >= lo
        if hi is not None:
            k &= ix < hi
        assert len(w) == k.sum() and (w.index == ix[k]).all()
        for c in ("open", "high", "low", "close", "volume"):
            assert np.array_equal(w[c].values.astype(float), full[c][k])


def _td_page(B):
    """The page's brTd (index.html) on get_bars rows, line for line."""
    out, cur = [], None
    for b in sorted(B, key=lambda b: b["t"]):
        mm = int(b["t"][11:13]) * 60 + int(b["t"][14:16])
        d = b["t"][:10]
        if mm >= 1080:
            d = (pd.Timestamp(d) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        if not cur or cur["d"] != d:
            cur = {"d": d, "t": d + " 09:30", "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "v": b["v"] or 0,
                   "eve": mm >= 1080, "day": mm < 1080}
            out.append(cur)
        else:
            cur["h"], cur["l"], cur["c"] = max(cur["h"], b["h"]), min(cur["l"], b["l"]), b["c"]
            cur["v"] += b["v"] or 0
            cur["day"] = cur["day"] or mm < 1080
    if out and not out[0]["eve"]:
        out.pop(0)
    if out and not out[-1]["day"]:
        out.pop()
    return [{k: x[k] for k in ("t", "o", "h", "l", "c", "v")} for x in out]


@pytest.mark.parametrize("vol,pad,entry", [("float", 3, "2026-11-25 10:07"), ("int", 150, "2026-11-25 10:07"),
                                           ("list", 0, "2026-11-24 23:59"), ("float", 2, "2026-11-22 10:00")])
def test_daily_agg_equals_the_page_build(monkeypatch, vol, pad, entry):
    arr = _arrays(freq="5min", vol=vol)
    monkeypatch.setattr(bars, "find_master", lambda *a, **k: {"name": "ES x", "source": "db_noadj_eth", "instrument": "ES"})
    monkeypatch.setattr(bars, "load_master_arrays", lambda m, date_from=None, date_to=None: arr)
    monkeypatch.setattr(bars, "_contract_gaps", lambda *a, **k: {})
    p = {"instrument": "ES", "timeframe": "5m", "session": "eth", "entry_time": entry, "exit_time": None, "pad_sessions": pad}
    a = bars._load_session_bars(".", dict(p), Q)
    b = bars._load_session_bars(".", dict(p, agg="td"), Q)
    if not a["ok"]:
        assert not b["ok"] and a["error"] == b["error"]
        return
    assert b["meta"]["agg"] == "td" and json.dumps(b["bars"]) == json.dumps(_td_page(a["bars"]))


def test_the_same_request_in_flight_is_built_once(monkeypatch, tmp_path):
    import augur_engine.data as data
    (tmp_path / "es.csv").write_text("x")
    monkeypatch.setattr(data, "UPLOADS", str(tmp_path))
    monkeypatch.setattr(bars, "find_master", lambda *a, **k: {"name": "ES", "instrument": "ES", "filename": "es.csv"})
    calls = []

    def slow(root, payload, log=print):
        calls.append(1)
        time.sleep(0.4)
        return {"ok": True, "bars": [{"t": "x"}], "meta": {"n": 1}}
    monkeypatch.setattr(bars, "_load_session_bars", slow)
    bars._MEMO.clear()
    p = {"instrument": "ES", "timeframe": "5m", "session": "eth", "entry_time": "2026-12-11 12:00", "pad_sessions": 150}
    out = []
    ts = [threading.Thread(target=lambda: out.append(bars.load_session_bars(".", dict(p), Q))) for _ in range(5)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(10)
    assert len(calls) == 1 and len(out) == 5 and all(o == out[0] for o in out)
    assert bars._INFLIGHT == {}
    bars._MEMO.clear()


def test_a_failed_build_lets_the_waiters_build_their_own(monkeypatch, tmp_path):
    import augur_engine.data as data
    (tmp_path / "es.csv").write_text("x")
    monkeypatch.setattr(data, "UPLOADS", str(tmp_path))
    monkeypatch.setattr(bars, "find_master", lambda *a, **k: {"name": "ES", "instrument": "ES", "filename": "es.csv"})
    calls = []

    def flaky(root, payload, log=print):
        calls.append(1)
        time.sleep(0.2)
        if len(calls) == 1:
            raise OSError("first one fails")
        return {"ok": True, "bars": []}
    monkeypatch.setattr(bars, "_load_session_bars", flaky)
    bars._MEMO.clear()
    p = {"instrument": "ES", "timeframe": "5m", "entry_time": "2026-12-11 12:00"}
    errs, out = [], []

    def one():
        try:
            out.append(bars.load_session_bars(".", dict(p), Q))
        except OSError as e:
            errs.append(e)
    ts = [threading.Thread(target=one) for _ in range(3)]
    for t in ts:
        t.start()
        time.sleep(0.02)
    for t in ts:
        t.join(10)
    assert len(errs) == 1 and len(out) == 2 and all(o["ok"] for o in out)
    assert bars._INFLIGHT == {}
    bars._MEMO.clear()


def test_charts_find_spy_and_gld_without_a_named_source(monkeypatch):
    """The chart watchlist asks for SPY / GLD with no source; only the Alpaca split master exists.
    Other tickers and the engine's own lookup stay strict."""
    from augur_engine import data
    rows = [dict(instrument=i, timeframe="5m", session="rth", source="alpaca_split_rth", filename=i + ".csv")
            for i in ("SPY", "GLD", "NVDA")]
    monkeypatch.setattr(data, "list_masters", lambda *a, **k: rows)
    for sym in ("SPY", "GLD"):
        assert bars._chart_master(sym, "5m", "rth")["filename"] == sym + ".csv"
        assert data.find_master(sym, "5m", "rth") is None
    assert bars._chart_master("NVDA", "5m", "rth") is None
