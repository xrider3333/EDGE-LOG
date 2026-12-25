"""12-24: a strategy file's own trade size must reach a book record.

Run #556's file folds its size (0.25 to 4 contracts by stop distance) into the points and hands it back as `sizes`. The
book read only `trade_sizes`, so the record showed 1 NQ, exit prices off the market and the whole trade's loss over one
contract's stop: 64.9 / 19.0 at 1 % risk where -7.8 / 18.4 is right (ROC % a year / DD %, 1 June to 24 December 2026).
"""
import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
import augur_engine.book as eb          # noqa: E402  (before book_asif_series, which puts the shared checkout first)
import book_asif_series as b            # noqa: E402

COST = 0.783


def _record(monkeypatch, key, size, gross=30.0, side=1, share=False):
    """One trade that moves `gross` points a contract, folded by the file as size x gross - (size - 1) x cost."""
    net = size * gross - (size - 1) * COST - COST                 # the engine takes its one cost
    res = {"trades": [(1, 3, net, side, 20000.0, None, 40.0)], "num_trades": 1}
    if key:
        res[key] = [size]
    idx = pd.date_range("2026-07-01 10:00", periods=6, freq="1min", tz="America/New_York")
    arr = {k: np.full(6, 20000.0) for k in ("open", "high", "low", "close")}
    arr.update(index=idx, meta={"name": "fake"})
    monkeypatch.setattr(eb, "find_master", lambda *a, **k: {"name": "fake"})
    monkeypatch.setattr(eb, "load_master_arrays", lambda *a, **k: arr)
    monkeypatch.setattr(eb, "run_backtest", lambda *a, **k: dict(res))
    leg = {"strategy": "X.py", "params": {}, "instrument": "NQ", "timeframe": "1m", "session": "eth", "source": None,
           "cost_pts": COST, "mult": 20.0, "weight": 1.0}
    out, info = eb._leg_trades(leg, None, None, keep_state=True)
    monkeypatch.setattr(b, "WINDOW_FROM", "2026-06-01")
    row = b.trade_rows(dict(leg, pnl_units="points", size_is_share=share), info["_state"])[0]
    assert row["pnl"] == pytest.approx(20.0 * net, abs=0.01) and out[0][1] == pytest.approx(20.0 * net)   # money as before
    return row


@pytest.mark.parametrize("key", ["trade_sizes", "sizes"])
@pytest.mark.parametrize("size", [0.25, 1.0, 2.5, 4.0])
@pytest.mark.parametrize("side", [1, -1])
def test_size_and_exit_price_are_the_files_own(monkeypatch, key, size, side):
    r = _record(monkeypatch, key, size, side=side)
    assert r["size"] == size
    assert r["xp"] == pytest.approx(20000.0 + side * 30.0, abs=0.011)
    assert r["risk_usd"] == pytest.approx(40.0 * 20.0)                      # one contract's stop
    assert r["pnl"] / r["size"] == pytest.approx(20.0 * (30.0 - COST), abs=0.05)


def test_a_file_without_a_size_reads_as_before(monkeypatch):
    r = _record(monkeypatch, None, 1.0)
    assert r["size"] == 1.0 and r["xp"] == 20030.0


def test_trade_sizes_wins_and_a_wrong_length_is_not_used(monkeypatch):
    monkeypatch.setattr(eb, "find_master", lambda *a, **k: {"name": "fake"})
    idx = pd.date_range("2026-07-01 10:00", periods=6, freq="1min", tz="America/New_York")
    arr = {k: np.full(6, 20000.0) for k in ("open", "high", "low", "close")}
    arr.update(index=idx, meta={"name": "fake"})
    monkeypatch.setattr(eb, "load_master_arrays", lambda *a, **k: arr)
    leg = {"strategy": "X.py", "params": {}, "instrument": "NQ", "timeframe": "1m", "session": "eth", "source": None,
           "cost_pts": COST, "mult": 20.0, "weight": 1.0}
    t = (1, 3, 10.0, 1, 20000.0)
    for extra, want in (({"trade_sizes": [1.5], "sizes": [3.0]}, 1.5), ({"sizes": [3.0, 1.0]}, None)):
        monkeypatch.setattr(eb, "run_backtest", lambda *a, _x=extra, **k: dict({"trades": [t]}, **_x))
        fs = eb._leg_trades(leg, None, None, keep_state=True)[1]["_state"]["file_sizes"]
        assert (list(fs.values()) if fs else None) == ([want] if want else None)
