"""return_levels on the NOISE board 293 "needs return_levels" files (size-graph backfill pass 2, 12-12).

Every NOISE run on backfill_list2's NEEDS RL list had a protective stop in its code (bandwidth, or ATR for C3N) that its
file did not report, so the size graph could not read each trade's real initial risk:
  * wrappers over NOISE_1_0 (BASE / SBA / SBS / SBS_V90 / V98 / RYR / FUNDGRID; N304 / N304C2 / C3N) now NAME
    return_levels and forward it;
  * squeeze-gate filters (SBS_V90_SQ, NOISE_1_9 HSQ243 / HSQ304 / HSQ304H / GEO304 / SQ304, CT304_OXV) filter the
    parent's rows with the very predicate the trades use;
  * tilts (SBS_V90_CT / CT15, SBS_V90_MT) forward the rows with risk in t[2]'s units (size x |entry - stop|) and
    `size` - NOT trade_sizes, which the engine would use to re-price the result (rolls.reprice_result);
    CT304H_TP forwards NOISE_1_10_TP's rows (it already returned trade_sizes);
  * own engines NOISE_1_10_TP (+ the tp_r target on the row) and NOISE_1_7_EXIT (initial stop; be / trail flagged).

HARD RULE pinned here: trades and every other output key are identical with return_levels off and on - on a synthetic
tape per file and on the real master over each run's lockbox year at its crowned params; one row per trade, entry bar
equal, a stop on every trade (every crowned config here has its stop ON).
"""
import importlib.util
import os

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pytestmark = pytest.mark.filterwarnings("ignore::RuntimeWarning")

FILES = ["NOISE_1_1_BASE.py", "NOISE_1_1_FUNDGRID.py", "NOISE_1_1_N304.py", "NOISE_1_1_N304C2.py",
         "NOISE_1_1_SBA.py", "NOISE_1_1_SBS.py", "NOISE_1_1_SBS_V90.py", "NOISE_1_1_SBS_V90_CT.py",
         "NOISE_1_1_SBS_V90_CT15.py", "NOISE_1_1_SBS_V90_MT.py", "NOISE_1_1_SBS_V90_SQ.py", "NOISE_1_1_V98.py",
         "NOISE_1_2_RYR.py", "NOISE_1_4_C3N.py", "NOISE_1_7_EXIT.py", "NOISE_1_10_TP.py", "NOISE_1_8_CT304H_TP.py",
         "NOISE_1_8_CT304_OXV.py", "NOISE_1_9_GEO304.py", "NOISE_1_9_HSQ243.py", "NOISE_1_9_HSQ304.py",
         "NOISE_1_9_HSQ304H.py", "NOISE_1_9_SQ304.py"]

# tilts that fold a size into t[2] and never returned trade_sizes: their rows carry risk in t[2]'s units
# (size x |entry - stop|) and `size`. They must NOT add trade_sizes with levels on - the engine re-prices a result
# that carries one (augur_engine/rolls.py reprice_result) and the run's stored P&L would no longer replay.
TILT_ROWS = {"NOISE_1_1_SBS_V90_CT.py", "NOISE_1_1_SBS_V90_CT15.py", "NOISE_1_1_SBS_V90_MT.py"}
EXTRA = ("levels",)

# synthetic-tape params: each file's own defaults, plus a config that exercises the own-engine devices
SYN_PARAMS = {
    "NOISE_1_10_TP.py": dict(lookback=20, band_mult_long=0.75, band_mult_short=1.0, stop_mode="bandwidth",
                             stop_k=1.0, tp_r=1.5),
    "NOISE_1_7_EXIT.py": dict(lookback=40, band_mult_long=0.75, band_mult_short=1.5, stop_mode="bandwidth",
                              stop_k=1.75, be_r=0.5, trail_frac=1.0),
    "NOISE_1_8_CT304H_TP.py": dict(tp="1.5"),
}

# crowned configs (runs/<id>.best_params, local store 12-12) - (file, instrument, tf, data_source, cost, lockbox, params)
RUNS = {
    331: ("NOISE_1_1_SBS_V90_CT.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-06-30", "2026-06-30"),
          {"tilt_mult": 2.0, "gate_tf_min": 30, "gate_len": 16, "gate_ratio": 1.15}),
    528: ("NOISE_1_9_HSQ304H.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"gate_len": 16, "gate_ratio": 1.15}),
    395: ("NOISE_1_4_C3N.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"band_mult_long": 0.75, "stop_k": 0.75, "vol_skip_pct": 96.0, "band_mult_short": 1.5, "lookback": 82,
           "confirm_bars": 3}),
    495: ("NOISE_1_8_CT304_OXV.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"gate_ratio": 1.15, "tilt_mult": 2.0, "gate_tf_min": 30, "gate_len": 16, "veto_k": 5}),
    490: ("NOISE_1_8_CT304H_TP.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"tilt_mult": 1.75, "tp": "off", "gate_len": 16, "gate_ratio": 1.15}),
    333: ("NOISE_1_1_SBS_V90_CT15.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-06-30", "2026-06-30"),
          {"gate_tf_min": 30, "gate_len": 16, "gate_ratio": 1.15}),
    327: ("NOISE_1_1_SBS_V90_MT.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-02-11", "2026-08-12"),
          {"mom_bars": 30, "tilt_x": 2.0, "mom_atr": 3.5}),
    386: ("NOISE_1_9_HSQ243.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"gate_tf_min": 30, "gate_len": 16, "gate_ratio": 1.15}),
    321: ("NOISE_1_1_SBS_V90_SQ.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-06-30", "2026-06-30"),
          {"gate_tf_min": 30, "gate_len": 16, "gate_ratio": 1.15}),
    374: ("NOISE_1_7_EXIT.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"be_r": 0.0, "daytype_lo": 0.2, "window": "all_day", "confirm_bars": 1, "daytype_mode": "skip_bot_short",
           "trail_frac": 2.75, "band_mult_long": 0.75, "vol_skip_pct": 95.0, "band_mult_short": 1.5,
           "skip_holidays": False, "stop_mode": "bandwidth", "flat_eod": True, "lookback": 40, "side": "Both",
           "daytype_hi": 0.8, "stop_k": 1.75, "exit_mode": "vwap"}),
    385: ("NOISE_1_9_SQ304.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"gate_tf_min": 30, "gate_len": 16, "gate_ratio": 1.15}),
    387: ("NOISE_1_9_HSQ304.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"gate_tf_min": 30, "gate_len": 16, "gate_ratio": 1.15}),
    398: ("NOISE_1_9_HSQ304H.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"gate_len": 20, "gate_ratio": 1.15}),
    251: ("NOISE_1_1_SBA.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-02-11", "2026-08-12"),
          {"daytype_lo": 0.2, "window": "all_day", "confirm_bars": 1, "daytype_mode": "skip_bot_all",
           "band_mult_long": 0.75, "vol_skip_pct": 0.0, "band_mult_short": 1.5, "skip_holidays": False,
           "stop_mode": "bandwidth", "flat_eod": True, "lookback": 44, "side": "Both", "daytype_hi": 0.8,
           "stop_k": 1.75, "exit_mode": "vwap"}),
    394: ("NOISE_1_1_N304C2.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"band_mult_long": 0.75, "stop_k": 1.75, "band_mult_short": 1.5, "lookback": 40, "vol_skip_pct": 95.0}),
    252: ("NOISE_1_1_SBS_V90.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-02-11", "2026-08-12"),
          {"daytype_lo": 0.2, "window": "all_day", "confirm_bars": 1, "daytype_mode": "skip_bot_short",
           "band_mult_long": 0.75, "vol_skip_pct": 90.0, "band_mult_short": 1.5, "skip_holidays": False,
           "stop_mode": "bandwidth", "flat_eod": True, "lookback": 44, "side": "Both", "daytype_hi": 0.8,
           "stop_k": 1.75, "exit_mode": "vwap"}),
    253: ("NOISE_1_1_SBS.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-02-11", "2026-08-12"),
          {"daytype_lo": 0.2, "window": "all_day", "confirm_bars": 1, "daytype_mode": "skip_bot_short",
           "band_mult_long": 0.75, "vol_skip_pct": 0.0, "band_mult_short": 1.5, "skip_holidays": False,
           "stop_mode": "bandwidth", "flat_eod": True, "lookback": 44, "side": "Both", "daytype_hi": 0.8,
           "stop_k": 1.75, "exit_mode": "vwap"}),
    256: ("NOISE_1_1_V98.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-02-11", "2026-08-12"),
          {"daytype_lo": 0.2, "window": "all_day", "confirm_bars": 1, "daytype_mode": "off",
           "band_mult_long": 0.75, "vol_skip_pct": 98.0, "band_mult_short": 1.5, "skip_holidays": False,
           "stop_mode": "bandwidth", "flat_eod": True, "lookback": 44, "side": "Both", "daytype_hi": 0.8,
           "stop_k": 1.75, "exit_mode": "vwap"}),
    254: ("NOISE_1_1_BASE.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-02-11", "2026-08-12"),
          {"daytype_lo": 0.2, "window": "all_day", "confirm_bars": 1, "daytype_mode": "off",
           "band_mult_long": 0.75, "vol_skip_pct": 0.0, "band_mult_short": 1.5, "skip_holidays": False,
           "stop_mode": "bandwidth", "flat_eod": True, "lookback": 44, "side": "Both", "daytype_hi": 0.8,
           "stop_k": 1.75, "exit_mode": "vwap"}),
    488: ("NOISE_1_1_FUNDGRID.py", "XLK", "5m", "alpaca_split_rth", 0.01, ("2025-06-30", "2026-06-30"),
          {"daytype_lo": 0.2, "window": "all_day", "confirm_bars": 1, "daytype_mode": "skip_bot_short",
           "band_mult_long": 0.75, "vol_skip_pct": 95.0, "band_mult_short": 1.25, "skip_holidays": False,
           "stop_mode": "bandwidth", "flat_eod": True, "lookback": 60, "side": "Both", "daytype_hi": 0.8,
           "stop_k": 1.75, "exit_mode": "vwap"}),
    487: ("NOISE_1_1_FUNDGRID.py", "XLK", "5m", "alpaca_split_rth", 0.02, ("2025-06-30", "2026-06-30"),
          {"daytype_lo": 0.2, "window": "all_day", "confirm_bars": 1, "daytype_mode": "skip_bot_short",
           "band_mult_long": 1.0, "vol_skip_pct": 95.0, "band_mult_short": 1.25, "skip_holidays": False,
           "stop_mode": "bandwidth", "flat_eod": True, "lookback": 60, "side": "Both", "daytype_hi": 0.8,
           "stop_k": 1.75, "exit_mode": "vwap"}),
    319: ("NOISE_1_2_RYR.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-08-12", "2026-08-12"),
          {"daytype_lo": 0.25, "window": "afternoon_block", "confirm_bars": 1, "daytype_mode": "off",
           "band_mult_long": 0.75, "vol_skip_pct": 82.0, "band_mult_short": 1.5, "skip_holidays": True,
           "stop_mode": "bandwidth", "flat_eod": True, "lookback": 24, "side": "Both", "daytype_hi": 0.7,
           "stop_k": 1.25, "exit_mode": "boundary"}),
    420: ("NOISE_1_9_GEO304.py", "NQ", "5m", "db_noadj_rth", 0.533, ("2025-07-16", "2026-07-16"),
          {"band_mult_long": 0.5, "stop_k": 2.0, "band_mult_short": 1.5, "lookback": 40, "vol_skip_pct": 97.5}),
    388: ("NOISE_1_1_N304.py", "NQ", "15m", "db_noadj_rth", 0.533, ("2025-06-30", "2026-06-30"),
          {"band_mult_long": 0.75, "stop_k": 1.5, "band_mult_short": 1.25, "lookback": 36, "vol_skip_pct": 97.5}),
}


def _load(fn, tag="syn"):
    sp = importlib.util.spec_from_file_location("_sz293rl2_%s_%s" % (tag, fn[:-3]),
                                                os.path.join(ROOT, "augur_strategies", fn))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def _fit(m, kw):
    """The data kwargs a file's run_backtest takes (the engine's own rule: named, or any with **kw)."""
    import inspect
    sp = inspect.signature(m.run_backtest).parameters
    hk = any(x.kind == x.VAR_KEYWORD for x in sp.values())
    return {k: v for k, v in kw.items() if k in sp or hk}


def _check_pair(off, on, fn):
    """off vs on: trades identical, every non-levels key identical, rows one per trade with a stop."""
    assert off is not None and on is not None, fn
    assert not any(k in off for k in ("levels",)), fn
    assert repr(off["trades"]) == repr(on["trades"]), fn
    # every other key - trade_sizes / size_cost_pts included where the file already returned them - is identical
    assert repr({k: v for k, v in on.items() if k not in EXTRA}) == \
        repr({k: v for k, v in off.items() if k not in EXTRA}), fn
    rows = on["levels"]
    assert isinstance(rows, list) and len(rows) == len(on["trades"]), fn
    for t, r in zip(on["trades"], rows):
        assert r is not None and r["entry_bar"] == int(t[0]) and r["side"] == int(t[3]), fn
        z = r.get("size", 1.0) if fn in TILT_ROWS else 1.0
        assert r["risk"] > 0 and abs(z * abs(r["entry"] - r["stop"]) - r["risk"]) < 1e-9, fn
        assert (r["stop"] < r["entry"]) if r["side"] > 0 else (r["stop"] > r["entry"]), fn
    if fn in TILT_ROWS:
        assert "trade_sizes" not in on and all(r["size"] >= 1.0 for r in rows), fn


def _bars(days=330, seed=5):
    """Synthetic 5m RTH weekdays (78 bars each) with trend days, so the band breaks, the stop trips, the vol-skip
    filter has its 60+ reference sessions and the hourly / 30-minute squeeze gates see compression."""
    import pandas as pd
    rng = np.random.default_rng(seed)
    per = 78
    dates = pd.bdate_range("2024-01-02", periods=days)
    n = days * per
    vol_day = np.repeat(rng.uniform(0.4, 1.8, days), per)
    drift = np.repeat(rng.normal(0, 1.2, days), per)
    close = 18000 + np.cumsum(rng.normal(0, 5.0, n) * vol_day + drift)
    close += np.repeat(rng.normal(0, 30.0, days), per)
    open_ = close - rng.normal(0, 2.5, n) * vol_day
    high = np.maximum(open_, close) + np.abs(rng.normal(0, 5.0, n)) * vol_day
    low = np.minimum(open_, close) - np.abs(rng.normal(0, 5.0, n)) * vol_day
    vol = np.abs(rng.normal(1500, 300, n)) + 1
    idx = pd.DatetimeIndex(np.concatenate([
        (pd.Timestamp(d) + pd.Timedelta(hours=9, minutes=30) + pd.to_timedelta(np.arange(per) * 5, "m")).values
        for d in dates]))
    day_id = np.repeat([int(d.strftime("%Y%m%d")) for d in dates], per)
    return open_, high, low, close, vol, day_id, idx


@pytest.fixture(scope="module")
def tape():
    return _bars()


def test_every_file_names_return_levels():
    from tools import run_trades_series as T
    for fn in FILES:
        assert T._wants_levels(_load(fn, "sig")), fn


@pytest.mark.parametrize("fn", FILES)
def test_synthetic_identical_off_and_on(tape, fn):
    o, h, l, c, v, did, idx = tape
    m = _load(fn)
    p = dict(SYN_PARAMS.get(fn, {}))
    kw = _fit(m, dict(volumes=v, day_id=did, index=idx, return_trades=True))
    off = m.run_backtest(o, h, l, c, **kw, **p)
    on = m.run_backtest(o, h, l, c, **kw, return_levels=True, **p)
    assert off and off["num_trades"] >= 5, "%s: too few synthetic trades to pin parity" % fn
    _check_pair(off, on, fn)
    # levels need return_trades: asked alone they add nothing
    bare = m.run_backtest(o, h, l, c, **_fit(m, dict(volumes=v, day_id=did, index=idx)), return_levels=True, **p)
    assert "levels" not in bare and "trades" not in bare
    if fn == "NOISE_1_10_TP.py":
        tp = p["tp_r"]
        assert all(abs(r["target"] - (r["entry"] + r["side"] * tp * r["risk"])) < 1e-9 for r in on["levels"])
    if fn == "NOISE_1_7_EXIT.py":
        assert all(r["trail"] and r["be_stop"] == r["entry"] for r in on["levels"])


def test_gate_rows_are_the_parents_rows_of_the_kept_trades(tape):
    # a filter keeps a subset of its parent's trades: each kept trade carries its parent's very row
    o, h, l, c, v, did, idx = tape
    sq = _load("NOISE_1_1_SBS_V90_SQ.py", "g")
    par = _load("NOISE_1_1_SBS_V90.py", "g")
    a = sq.run_backtest(o, h, l, c, volumes=v, day_id=did, index=idx, return_trades=True, return_levels=True)
    b = par.run_backtest(o, h, l, c, volumes=v, day_id=did, index=idx, return_trades=True, return_levels=True)
    byb = {int(t[0]): r for t, r in zip(b["trades"], b["levels"])}
    assert 0 < len(a["trades"]) < len(b["trades"])
    assert all(byb[int(t[0])] == r for t, r in zip(a["trades"], a["levels"]))


@pytest.fixture(scope="module")
def shared_data():
    try:
        import augur_engine.data as D
        import augur_engine.paths as Pth
        shared = os.environ.get("EDGELOG_SHARED") or r"C:\Users\xride\OneDrive\Desktop\EDGE-LOG"
        up, dbp = os.path.join(shared, "augur_uploads"), os.path.join(shared, "optimizer_history.db")
        if not (os.path.isdir(up) and os.path.isfile(dbp)):
            pytest.skip("no shared data checkout on this PC")
        mp = pytest.MonkeyPatch()                  # read-only: point the registry lookup at the shared checkout
        mp.setattr(D, "UPLOADS", up)
        mp.setattr(D, "DB_PATH", dbp)
        mp.setattr(Pth, "DB_PATH", dbp)
        yield D
        mp.undo()
    except pytest.skip.Exception:
        raise
    except Exception as e:
        pytest.skip("no data: %s" % e)


@pytest.mark.parametrize("rid", sorted(RUNS))
def test_real_tape_lockbox_identical_off_and_on(shared_data, rid):
    from augur_engine.engine import run_backtest as RB
    from tools import backfill_wf_oos as B
    from tools import run_trades_series as T
    D = shared_data
    fn, inst, tf, src, cost, (d0, d1), bp = RUNS[rid]
    m = D.find_master(inst, tf, B.SESSION[src], src)
    if m is None or not os.path.isfile(os.path.join(D.UPLOADS, m["filename"])):
        pytest.skip("%s %s %s master not on this PC" % (inst, tf, src))
    kw = dict(master=m, cost_pts=cost, date_from=d0, date_to=d1, return_trades=True)
    off = RB(fn, params=dict(bp), **kw)
    on = RB(fn, params=dict(bp, return_levels=True), **kw)
    assert off and off["num_trades"] >= 15, rid
    _check_pair(off, on, fn)
    rk = T.risk_from_levels(on["levels"], len(on["trades"]), [t[0] for t in on["trades"]])
    assert rk is not None and all(x is not None and x > 0 for x in rk), rid
    if fn in TILT_ROWS:
        assert any(r["size"] > 1.0 for r in on["levels"]), rid      # the tilt fired, and its rows say so
