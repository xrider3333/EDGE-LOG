"""MANAGER #251 (12-04): ETH holes over 30 min that do not resume at 18:00 ET, and late Sunday opens, are flagged."""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from augur_engine import data_quality as DQ  # noqa: E402


def _frame(stamps):
    t = pd.DatetimeIndex(stamps).tz_localize("US/Eastern").tz_convert("UTC")
    n = len(t)
    return pd.DataFrame({"time": (t.asi8 // 10**9), "open": [1.0] * n, "high": [1.0] * n, "low": [1.0] * n,
                         "close": [1.0] * n, "volume": [1] * n})


def test_overnight_hole_and_late_sunday_open_warn():
    s = list(pd.date_range("2026-11-29 18:10", "2026-11-29 21:44", freq="1min"))       # Sunday opens 18:10
    s += list(pd.date_range("2026-11-30 08:30", "2026-11-30 16:59", freq="1min"))      # 10.8 h hole
    s += list(pd.date_range("2026-11-30 18:00", "2026-11-30 19:00", freq="1min"))      # normal 18:00 reopen
    r = DQ.structural_report(_frame(s), timeframe="1m", source="db_noadj_eth", session="eth")
    assert r["checks"]["eth_holes_30m"] == 1
    assert r["checks"]["late_sunday_open"] == 1
    assert r["verdict"] == "WARN"


def test_clean_week_does_not_flag():
    s = list(pd.date_range("2026-11-29 18:00", "2026-11-30 16:59", freq="1min"))
    s += list(pd.date_range("2026-11-30 18:00", "2026-11-30 19:00", freq="1min"))
    r = DQ.structural_report(_frame(s), timeframe="1m", source="db_noadj_eth", session="eth")
    assert r["checks"]["eth_holes_30m"] == 0 and r["checks"]["late_sunday_open"] == 0
    assert r["verdict"] == "PASS"


def test_rth_masters_are_not_checked():
    s = list(pd.date_range("2026-11-30 09:30", "2026-11-30 15:59", freq="1min"))
    r = DQ.structural_report(_frame(s), timeframe="1m", source="db_noadj_rth", session="rth")
    assert "eth_holes_30m" not in r["checks"]
