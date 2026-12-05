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
