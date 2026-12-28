"""Item 179: inside health_batch() the _data_health.json cache is loaded once and written at most once."""
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from augur_engine import data_quality as DQ  # noqa: E402


def _master(tmp_path, name):
    t = pd.date_range("2026-11-30 09:30", periods=50, freq="5min", tz="US/Eastern").tz_convert("UTC")
    pd.DataFrame({"time": t.asi8 // 10**9, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0,
                  "volume": 1}).to_csv(tmp_path / name, index=False)
    return {"filename": name, "timeframe": "5m", "source": "db_noadj_rth", "session": "rth"}


def test_one_load_one_write(tmp_path, monkeypatch):
    ms = [_master(tmp_path, "a.csv"), _master(tmp_path, "b.csv")]
    loads, writes = [], []
    real_load, real_dump = json.load, json.dump
    monkeypatch.setattr(DQ.json, "load", lambda fh, *a, **k: loads.append(1) or real_load(fh, *a, **k))
    monkeypatch.setattr(DQ.json, "dump", lambda o, fh, *a, **k: writes.append(1) or real_dump(o, fh, *a, **k))
    with DQ.health_batch():
        for m in ms:
            DQ.check_master_cached(m, str(tmp_path))
    assert len(loads) <= 1 and len(writes) == 1          # no cache file yet: 0 loads
    cache = real_load(open(tmp_path / DQ.CACHE_FILE))
    assert set(cache) == {"a.csv", "b.csv"}
    loads.clear(); writes.clear()
    with DQ.health_batch():                       # all hits: no write at all
        for m in ms:
            DQ.check_master_cached(m, str(tmp_path))
    assert len(loads) == 1 and writes == []
    assert DQ._BATCH is None


def test_outside_batch_unchanged(tmp_path):
    m = _master(tmp_path, "c.csv")
    DQ.check_master_cached(m, str(tmp_path))
    assert "c.csv" in json.load(open(tmp_path / DQ.CACHE_FILE))


def test_cached_only_opens_no_file_and_says_from_when(tmp_path, monkeypatch):
    old, new = _master(tmp_path, "a.csv"), _master(tmp_path, "b.csv")
    monkeypatch.setattr(DQ, "_find_sibling", lambda m: None)
    monkeypatch.setattr(DQ, "_outlier_scan", lambda *a: {})
    DQ.health_summary(old, str(tmp_path)); DQ.profile_master(old, str(tmp_path))
    first = DQ.check_master_cached(old, str(tmp_path))
    os.utime(tmp_path / "a.csv", (1, 1))                              # changed since its check
    before = (tmp_path / DQ.CACHE_FILE).read_bytes()
    hold, read = [True], DQ.pd.read_csv
    opened = []
    monkeypatch.setattr(DQ.pd, "read_csv", lambda *a, **k: opened.append(a[0]) or read(*a, **k))
    with DQ.health_batch(cached_only=lambda: hold[0]) as hb:
        h, p = DQ.health_summary(old, str(tmp_path)), DQ.profile_master(old, str(tmp_path))
        h2, p2 = DQ.health_summary(new, str(tmp_path)), DQ.profile_master(new, str(tmp_path))
    assert opened == [] and hb.put_off == {"a.csv", "b.csv"} and (tmp_path / DQ.CACHE_FILE).read_bytes() == before
    assert h["verdict"] == first["verdict"] and h["checked_at"] == first["checked_at"]
    assert h["notes"][0].startswith("State of ") and p["bars"] == 50
    assert h2["verdict"] is None and "error" in p2
    hold[0] = False
    with DQ.health_batch(cached_only=lambda: hold[0]) as hb:          # after the close: checked, no old-state note
        h = DQ.health_summary(old, str(tmp_path))
    assert opened and not hb.put_off and not any(n.startswith("State of") for n in h["notes"])
