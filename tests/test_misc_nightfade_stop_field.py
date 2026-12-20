"""MISC_NIGHTFADE_1_0: the trade tuple carries its own stop distance as field 6 (board 319, 12-20), so the paper
ledgers' as-if (tools/book_asif_series.py trade_rows) sizes the shadow leg off its real stop instead of calling it
stopless. Log only: the first six fields, and so the P&L, are what the file returned before.
Synthetic night bars only - no market data is read."""
import importlib.util
import os

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(REPO, "augur_strategies", "MISC_NIGHTFADE_1_0.py")


def _mod():
    spec = importlib.util.spec_from_file_location("misc_nightfade_1_0_t", PLUGIN)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _night_arrays(nights=80, seed=616):
    """A 5m night clock: 18:00 ET of the evening before each weekday session date to the 09:25 bar (186 bars)."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2024-01-02", periods=nights)
    stamps = []
    for d in days:
        start = (d - pd.Timedelta(days=1)).normalize() + pd.Timedelta(hours=18)
        stamps += [start + pd.Timedelta(minutes=5 * j) for j in range(186)]
    idx = pd.DatetimeIndex(stamps).tz_localize("US/Eastern")
    n = len(idx)
    vol = np.repeat(rng.uniform(1.0, 6.0, nights), 186)          # quiet and wild nights, so some are WIDE
    close = 20000 + (rng.normal(0, 1, n) * vol).cumsum()
    openp = np.concatenate([[close[0]], close[:-1]]) + rng.normal(0, 0.25, n)
    high = np.maximum(openp, close) + np.abs(rng.normal(0, 1, n)) * vol
    low = np.minimum(openp, close) - np.abs(rng.normal(0, 1, n)) * vol
    return {"opens": openp, "highs": high, "lows": low, "closes": close, "volumes": np.full(n, 100.0),
            "day_id": np.repeat(np.arange(nights), 186), "index": idx}


def test_field_6_is_the_stop_distance_and_the_pnl_is_untouched():
    m = _mod()
    a = _night_arrays()
    out = m.run_backtest(**a, entry_min=360, wide_k=1.0, stop_k=0.625, hold_min=90,
                         return_trades=True, return_levels=True)
    assert out and out["num_trades"] >= 10
    trades, levels = out["trades"], out["levels"]
    assert len(trades) == len(levels)
    stopped = 0
    for t, lv in zip(trades, levels):
        assert len(t) == 7
        eb, xb, pts, side, ep, xp, dist = t
        assert dist > 0 and dist == lv["risk"]                          # the logged distance is the stop the trade ran with
        assert abs(abs(ep - lv["stop"]) - dist) < 1e-9
        assert lv["stop"] == ep - side * dist                           # long: stop below, short: stop above
        assert abs(pts - side * (xp - ep)) < 1e-9                       # P&L still entry -> exit, nothing else
        assert eb == lv["entry_bar"] and xb >= eb
        if abs(xp - lv["stop"]) < 1e-9:
            stopped += 1
            assert abs(pts + dist) < 1e-9                               # a stop filled at its level loses exactly the distance
    assert stopped >= 1


def test_the_distance_scales_with_stop_k_only():
    m = _mod()
    a = _night_arrays()
    lo = m.run_backtest(**a, wide_k=1.0, stop_k=0.25, hold_min=90, return_trades=True)["trades"]
    hi = m.run_backtest(**a, wide_k=1.0, stop_k=0.75, hold_min=90, return_trades=True)["trades"]
    assert [t[0] for t in lo] == [t[0] for t in hi]                     # same nights, same entry bars
    for x, y in zip(lo, hi):
        assert abs(y[6] - 3.0 * x[6]) < 1e-9
