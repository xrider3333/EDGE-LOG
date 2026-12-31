"""board 451: every as-if line says when the last price bar it used ended; nothing else about the line may move."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import book_asif_series as b  # noqa: E402


def test_bar_end_is_the_end_of_the_bar_in_new_york():
    utc = pd.DatetimeIndex(["2026-12-30T15:45:00Z", "2026-12-30T20:55:00Z"])
    assert b.bar_end(utc, 0, "5m") == "2026-12-30T10:50:00-05:00"
    assert b.bar_end(utc, 1, "5m") == "2026-12-30T16:00:00-05:00"
    assert b.bar_end(pd.DatetimeIndex(["2026-07-01T15:30"]), 0, "30m") == "2026-07-01T16:00:00-04:00"
    assert b.bar_end(utc, 0, "1d") is None and b.bar_end(None, 0, "5m") is None and b.bar_end(utc, 9, "5m") is None


@pytest.mark.parametrize("panel_end,want", [(None, "2026-12-30T16:00:00-05:00"), ("2026-12-28", None)])
def test_build_leg_adds_only_the_time(monkeypatch, tmp_path, panel_end, want):
    import augur_engine.book as eb
    idx = pd.DatetimeIndex(["2026-12-29T14:30:00Z", "2026-12-29T20:55:00Z", "2026-12-30T14:30:00Z", "2026-12-30T20:55:00Z"])
    st = {"sized": [((0, 1, 10.0), 1.0)], "mult": 20.0, "weight": 1.0, "last": 3, "days_idx": None, "file_sizes": None, "index": idx,
          "sess_idx": np.array(["2026-12-29", "2026-12-29", "2026-12-30", "2026-12-30"], dtype="datetime64[D]")}
    spec = {"strategy": "X.py", "params": {}, "params_run": 1, "params_from": "t", "instrument": "NQ", "timeframe": "5m", "session": "rth",
            "source": None, "cost_pts": 0.0, "mult": 20.0, "weight": 1.0, "pnl_units": "points"}
    if panel_end:
        spec["panel_ext"] = {"env": "MISC_T", "path": "C:/x/p.npz", "sha12": "0", "end": panel_end}
    monkeypatch.setattr(b, "OUT_DIR", str(tmp_path))
    monkeypatch.setattr(b, "leg_spec", lambda *a: dict(spec))
    monkeypatch.setattr(b, "leg_kind", lambda *a: "futures")
    monkeypatch.setattr(b, "master_end", lambda s: ({"rows": 4}, "2026-12-30"))
    monkeypatch.setattr(b, "qqq_block", lambda *a, **k: {})
    monkeypatch.setattr(b, "trade_rows", lambda *a: [])
    monkeypatch.setattr(eb, "_leg_trades", lambda *a, **k: ([], {"_state": dict(st), "master": "m"}))
    new, _ = b.build_leg("NOISE422", {}, force=True, say=lambda *a: None)
    assert new.get("last_bar_at") == want and new["intraday"] is True
    again, built = b.build_leg("NOISE422", {}, say=lambda *a: None)
    assert not built and again.get("last_bar_at") == want           # a saved line keeps its own time
    monkeypatch.setattr(b, "bar_end", lambda *a: None)
    old, _ = b.build_leg("NOISE422", {}, force=True, say=lambda *a: None)
    skip = {"last_bar_at", "built_at", "secs"}
    assert {k: v for k, v in new.items() if k not in skip} == {k: v for k, v in old.items() if k not in skip}
    assert "intraday" not in b.build_leg("OPUS107a", {}, force=True, say=lambda *a: None)[0]      # evening run only
