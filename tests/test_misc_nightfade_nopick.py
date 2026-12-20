"""MISC_NIGHTFADE_1_1: the NO-PICK Night fade (board 319, 12-20) - all 100 settings of the #616 / #615 search grid
(wide 5 x stop 5 x hold 4) as ONE position, equal risk each, nothing picked.

What these pin:
  * the trade is the average of the 100 settings: its net points over its logged stop distance (field 6) equal the
    mean, over all 100 settings of MISC_NIGHTFADE_1_0, of each setting's own net points over its own stop (a setting
    that does not trade that night counts 0);
  * its size is the share of the settings in the trade, folded per the additive size contract (trade_sizes +
    size_cost_pts), so the engine's one cost per trade charges each setting its own round trip;
  * the paper ledgers' as-if (tools/book_asif_series.py trade_rows, flag size_is_share) hands the page a risk unit that
    buys the trade's SHARE of the position, and shows the real blended exit and the real average stop.
Synthetic night bars only - no market data is read."""
import importlib.util
import os
import sys

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
COST = 0.783


def _mod(name):
    spec = importlib.util.spec_from_file_location(name.lower().replace(".", "_") + "_t",
                                                  os.path.join(REPO, "augur_strategies", name))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _night_arrays(nights=90, seed=6161):
    """A 5m night clock: 18:00 ET of the evening before each weekday session date to the 09:25 bar (186 bars)."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2024-01-02", periods=nights)
    stamps = []
    for d in days:
        start = (d - pd.Timedelta(days=1)).normalize() + pd.Timedelta(hours=18)
        stamps += [start + pd.Timedelta(minutes=5 * j) for j in range(186)]
    idx = pd.DatetimeIndex(stamps).tz_localize("US/Eastern")
    n = len(idx)
    vol = np.repeat(rng.uniform(1.0, 6.0, nights), 186)          # quiet and wild nights, so the wide levels split
    close = 20000 + (rng.normal(0, 1, n) * vol).cumsum()
    openp = np.concatenate([[close[0]], close[:-1]]) + rng.normal(0, 0.25, n)
    high = np.maximum(openp, close) + np.abs(rng.normal(0, 1, n)) * vol
    low = np.minimum(openp, close) - np.abs(rng.normal(0, 1, n)) * vol
    return {"opens": openp, "highs": high, "lows": low, "closes": close, "volumes": np.full(n, 100.0),
            "day_id": np.repeat(np.arange(nights), 186), "index": idx}


def test_the_grid_is_the_100_settings_of_the_616_search():
    m, m0 = _mod("MISC_NIGHTFADE_1_1.py"), _mod("MISC_NIGHTFADE_1_0.py")
    assert m._WIDE == (1.0, 1.25, 1.5, 1.75, 2.0)
    assert m._STOP == (0.25, 0.375, 0.5, 0.625, 0.75)
    assert m._HOLD == (30, 60, 90, 120)
    assert len(m._WIDE) * len(m._STOP) * len(m._HOLD) == 100 == m._N_SET
    assert m._COST_PTS == COST
    assert getattr(m, "ROLL_SIGNAL", None) == getattr(m0, "ROLL_SIGNAL", None) == "difference"
    # nothing to pick: the entry clock is the only knob the file has
    assert set(m.DEFAULT_PARAMS) == {"entry_min"} and m.DEFAULT_PARAMS["entry_min"]["default"] == 360
    assert abs(m._STOP_H - 5.0 / sum(1.0 / k for k in m._STOP)) < 1e-12


def test_one_trade_is_the_average_of_all_100_settings():
    m, m0 = _mod("MISC_NIGHTFADE_1_1.py"), _mod("MISC_NIGHTFADE_1_0.py")
    a = _night_arrays()
    out = m.run_backtest(**a, entry_min=360, return_trades=True)
    assert out and out["num_trades"] >= 15
    trades, sizes = out["trades"], out["trade_sizes"]
    assert len(sizes) == len(trades) and out["size_cost_pts"] == COST
    # every setting of the champion file, by entry bar: net points over its own stop distance
    per_night = {}
    for wk in m._WIDE:
        for sk in m._STOP:
            for hm in m._HOLD:
                r = m0.run_backtest(**a, entry_min=360, wide_k=wk, stop_k=sk, hold_min=hm, return_trades=True)
                for t in (r or {}).get("trades") or []:
                    per_night.setdefault(int(t[0]), []).append(((float(t[2]) - COST) / float(t[6]), int(t[3]), float(t[4]), float(t[6])))
    assert sorted(per_night) == [int(t[0]) for t in trades]            # the same nights as the widest net (wide >= 1.0)
    seen = set()
    for t, s in zip(trades, sizes):
        assert len(t) == 7
        eb, xb, pts, sd, ep, xp, dist = t
        cells = per_night[int(eb)]
        assert len(cells) % 20 == 0 and abs(s - len(cells) / 100.0) < 1e-12      # the share of the settings in the trade
        assert s in (0.2, 0.4, 0.6, 0.8, 1.0)
        seen.add(s)
        assert all(c[1] == sd and c[2] == ep for c in cells)                     # same side, same entry price
        assert dist > 0 and xb >= eb
        # engine net = pts - cost (it charges the cost once); over the logged stop = the mean of the 100 settings' own R
        mean_r = sum(c[0] for c in cells) / 100.0
        assert abs((pts - COST) / dist - mean_r) < 1e-9
        # the fold: pts = s x raw - (s - 1) x cost, and field 5 is the blended exit of one contract
        raw = (pts + (s - 1.0) * COST) / s
        assert abs(sd * (xp - ep) - raw) < 1e-9
        # the logged stop distance = the average stop of an equal-RISK split (harmonic mean of the five stops)
        stops = sorted({round(c[3], 9) for c in cells})
        assert len(stops) == 5 and abs(dist - 5.0 / sum(1.0 / x for x in stops)) < 1e-6
    assert len(seen) >= 3                                                        # the fixture splits the wide levels


def _asif():
    """The as-if tool, without leaving its own sys.path change behind (it puts the shared checkout first, which would
    make later tests of this process import api.* from there)."""
    keep = list(sys.path)
    try:
        import book_asif_series as asif
    finally:
        sys.path[:] = keep
    return asif


def _row_state(t, fs):
    idx = pd.DatetimeIndex(["2026-08-04 06:00", "2026-08-04 08:00"]).tz_localize("US/Eastern")
    return {"index": idx, "last": 1, "sess_idx": np.array(["2026-08-04", "2026-08-04"], dtype="datetime64[D]"),
            "sized": [(t, 1.0)], "file_sizes": {id(t): fs}, "mult": 20.0, "weight": 1.0}


def test_as_if_row_risk_unit_buys_the_share_of_the_position():
    asif = _asif()
    spec = dict(asif.LEG_SPECS["NIGHTFADE_nopick"])
    assert spec["strategy"] == "MISC_NIGHTFADE_1_1.py" and spec["params"] == {"entry_min": 360}
    assert spec["size_is_share"] is True and spec["run"] == 616
    s, raw, stop, ep = 0.4, -37.5, 140.0, 27000.0
    pts = s * raw - (s - 1.0) * COST                    # what the file returns
    t = (0, 1, pts - COST, 1, ep, ep + raw, stop)       # what the engine hands on: its one cost taken off
    base = {"pnl_units": "points", "cost_pts": COST, "strategy": "MISC_NIGHTFADE_1_1.py", "params": {"entry_min": 360}}
    row = asif.trade_rows(dict(base, size_is_share=True), _row_state(t, s))[0]
    assert row["size"] == 0.4 and row["side"] == "long" and row["risk_src"] == "stop"
    assert row["pnl"] == round(s * (raw - COST) * 20.0, 2)
    assert row["xp"] == round(ep + raw, 2)                          # the blended exit, exactly
    assert row["stop"] == round(ep - stop, 2)                       # the real average stop level
    assert abs(row["risk_pts"] - stop / s) < 1e-3 and abs(row["risk_usd"] - stop / s * 20.0) < 0.011
    # the page's RISK view: units = risk / risk_usd, result = units x ($ a contract) -> s x (raw - cost) / stop of the risk
    r_page = (row["pnl"] / row["size"]) / row["risk_usd"]
    assert abs(r_page - s * (raw - COST) / stop) < 1e-5
    assert abs(r_page - (t[2] / stop)) < 1e-5                       # = the file's net points over field 6: the tested series
    # a leg WITHOUT the flag keeps the old rule: one contract's risk is the stop itself
    old = asif.trade_rows(dict(base), _row_state(t, s))[0]
    assert abs(old["risk_pts"] - stop) < 1e-9 and abs(old["risk_usd"] - stop * 20.0) < 1e-9 and old["stop"] == row["stop"]


def test_champion_leg_spec_is_untouched():
    asif = _asif()
    spec = asif.LEG_SPECS["NIGHTFADE616"]
    assert spec["run"] == 616 and not spec.get("strategy") and not spec.get("size_is_share")
