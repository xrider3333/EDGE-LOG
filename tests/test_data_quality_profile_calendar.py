"""profile_master counts days and months as whole numbers; the answer must be the one the dates gave."""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from augur_engine import data_quality as Q  # noqa: E402


def test_profile_by_day_and_month_is_new_york_time(tmp_path, monkeypatch):
    monkeypatch.setattr(Q, "_outlier_scan", lambda *a: {})
    t = pd.date_range("2024-12-30", "2026-02-10", freq="30min", tz="UTC").as_unit("s")
    t = t[t.dayofweek < 5]
    rng = np.random.default_rng(1)
    c = 100 + rng.normal(0, .1, len(t)).cumsum()
    pd.DataFrame(dict(time=t.astype("int64"), open=c, high=c, low=c, close=c, volume=1)).to_csv(tmp_path / "m.csv", index=False)
    p = Q.profile_master({"filename": "m.csv", "timeframe": "30m"}, uploads=str(tmp_path))
    assert "error" not in p, p
    et = t.tz_convert("US/Eastern")
    days = pd.Series(c).groupby(np.array([d.isoformat() for d in et.date])).last().pct_change().dropna()
    want = [{"y": int(y), "vol": round(float(g.std() * np.sqrt(252) * 100), 1)}
            for y, g in days.groupby(days.index.str[:4]) if len(g) > 30]
    assert p["vol_by_year"] == want and [w["y"] for w in want] == [2025, 2026]
    assert [x["m"] for x in p["coverage"]] == sorted(set(et.strftime("%Y-%m")))
