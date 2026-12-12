"""return_levels on the TTM board 293 "needs return_levels" files (size-graph backfill pass 2, 12-12).

TTMSQZ_3_0.py (the ATR-stop engine: ES30 279, ES30N 299, ES15N 343, ES30T 340, ES30TOF2 479, NQ15B 280, R5NQ5 292) and
TTMSQZ_2_0.py (SQ12R 276) had a stop_atr x ATR stop the trades did not report; ES30SSOF2R (428 / 467) and its 3/4/7
contract re-size R347 (455 / 458) did not forward the ES30SSOF2 rows. Each now NAMES return_levels and returns one
initial-stop row per trade, same order; the tilt files (ES30T / TOF2 / SSOF2R / R347) also return trade_sizes (the
size folded into t[2]) so a sizer reads t[2] / size per contract - the TTMSQZ_3_0_ES30SS convention (12-11).

HARD RULE pinned here: trades and every headline number are identical with return_levels off and on - on a synthetic
tape per file and on the real master over the lockbox year at each run's crowned params (runs/<id>.best_params, local
store 12-12); one row per trade, entry bar equal, a stop on every trade (every crowned config here has stop_atr > 0).
"""
import importlib.util
import inspect
import os

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pytestmark = pytest.mark.filterwarnings("ignore::RuntimeWarning")

FILES = ["TTMSQZ_3_0.py", "TTMSQZ_2_0.py", "TTMSQZ_3_0_ES30.py", "TTMSQZ_3_0_ES30N.py", "TTMSQZ_3_0_ES15N.py",
         "TTMSQZ_3_0_ES30T.py", "TTMSQZ_3_0_ES30TOF2.py", "TTMSQZ_3_0_NQ15B.py", "TTMSQZ_3_0_R5NQ5.py",
         "TTMSQZ_2_0_SQ12R.py", "TTMSQZ_3_0_ES30SSOF2R.py", "TTMSQZ_3_0_ES30SSOF2R347.py"]
SIZED = {"TTMSQZ_3_0_ES30T.py", "TTMSQZ_3_0_ES30TOF2.py", "TTMSQZ_3_0_ES30SSOF2R.py", "TTMSQZ_3_0_ES30SSOF2R347.py"}
EXTRA = ("levels", "trade_sizes", "size_cost_pts")

_T3 = {"length": 20, "gate_mode": "sq_on", "gate_fired_k": 3, "direction": "both", "fade_bars": 1, "bb_mult": 2.0,
       "gate_len": 20, "kc_mult": 1.5, "gate_tf_min": 60, "stop_atr": 2.0, "min_sq_bars": 1, "eod_cutoff": 3}
RUNS = {   # (file, instrument, tf, data_source, cost, crowned params)
    340: ("TTMSQZ_3_0_ES30T.py", "ES", "30m", "db_noadj_rth", 0.363,
          {"gate_len": 20, "stop_atr": 1.5, "eod_cutoff": 1, "kc_mult": 1.5}),
    479: ("TTMSQZ_3_0_ES30TOF2.py", "ES", "30m", "db_adj_rth", 0.363,
          {"gate_len": 16, "stop_atr": 2.5, "eod_cutoff": 1, "kc_mult": 1.5}),
    299: ("TTMSQZ_3_0_ES30N.py", "ES", "30m", "db_noadj_rth", 0.363,
          {"gate_len": 20, "stop_atr": 1.5, "eod_cutoff": 1, "kc_mult": 1.5}),
    343: ("TTMSQZ_3_0_ES15N.py", "ES", "15m", "db_noadj_rth", 0.363,
          {"gate_len": 20, "stop_atr": 2.5, "eod_cutoff": 1, "kc_mult": 1.75}),
    279: ("TTMSQZ_3_0_ES30.py", "ES", "30m", "db_noadj_rth", 0.363,
          dict(_T3, entry_fill="open", exit_mode="fade")),
    280: ("TTMSQZ_3_0_NQ15B.py", "NQ", "15m", "db_noadj_rth", 0.533,
          dict(_T3, entry_fill="range_break", exit_mode="ride")),
    292: ("TTMSQZ_3_0_R5NQ5.py", "NQ", "5m", "db_noadj_rth", 0.533,
          {"gate_ratio": 1.15, "gate_len": 14, "length": 16, "kc_mult": 1.75}),
    276: ("TTMSQZ_2_0_SQ12R.py", "ES", "30m", "db_noadj_rth", 0.363,
          {"length": 20, "confirm_bars": 0, "direction": "both", "entry_fill": "open", "fade_bars": 1,
           "entry_dir": "mom", "bb_mult": 2.0, "target_mult": 1.0, "kc_mult": 1.5, "min_sq_bars": 12,
           "stop_atr": 2.0, "gate": "none", "eod_cutoff": 3, "exit_mode": "ride"}),
    428: ("TTMSQZ_3_0_ES30SSOF2R.py", "ES", "30m", "db_noadj_rth", 0.363, {"eod_cutoff": 5, "kc_mult": 1.5}),
    455: ("TTMSQZ_3_0_ES30SSOF2R347.py", "ES", "30m", "db_noadj_rth", 0.363, {"eod_cutoff": 5, "kc_mult": 1.5}),
}
# 467 = 428's file + params, 458 = 455's (same crowned config, same file): covered by the rows above.

SYN_PARAMS = {
    "TTMSQZ_3_0.py": [dict(entry_fill="open", exit_mode="fade"), dict(entry_fill="range_break", exit_mode="ride"),
                      dict(entry_fill="open", stop_atr=0.0)],
    "TTMSQZ_2_0.py": [dict(entry_fill="open", exit_mode="ride"), dict(entry_fill="range_break", exit_mode="target"),
                      dict(entry_fill="open", stop_atr=0.0)],
}


def _load(fn, tag="syn"):
    sp = importlib.util.spec_from_file_location("_sz293rl2ttm_%s_%s" % (tag, fn[:-3]),
                                                os.path.join(ROOT, "augur_strategies", fn))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def _tape(seed=11, days=500, minutes=30):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2023-01-02 09:30", periods=int(days * 24 * 60 / minutes), freq="%dmin" % minutes)
    mm = idx.hour * 60 + idx.minute
    idx = idx[(mm >= 570) & (mm < 960) & (idx.dayofweek < 5)]
    n = len(idx)
    c = 4000 + np.cumsum(rng.normal(0, 4, n))
    o = np.r_[c[0], c[:-1]] + rng.normal(0, 1, n)
    h = np.maximum(o, c) + rng.uniform(0, 4, n)
    lo = np.minimum(o, c) - rng.uniform(0, 4, n)
    did = np.array([int(d.strftime("%Y%m%d")) for d in idx.date])
    return o, h, lo, c, did, idx


def _check_pair(off, on, fn):
    assert off is not None and on is not None
    assert "levels" not in off and "trade_sizes" not in off
    assert repr(off["trades"]) == repr(on["trades"])
    assert {k: v for k, v in on.items() if k not in EXTRA} == off
    rows = on["levels"]
    assert len(rows) == len(on["trades"])
    for t, r in zip(on["trades"], rows):
        assert r["entry_bar"] == int(t[0]) and r["side"] == int(t[3])
        assert abs(r["entry"] - float(t[4])) < 1e-9
        if r["stop"] is not None:
            assert (r["stop"] - r["entry"]) * r["side"] < 0 and abs(r["risk"] - abs(r["entry"] - r["stop"])) < 1e-9
    if fn in SIZED:
        z = on["trade_sizes"]
        assert len(z) == len(on["trades"]) and all(v >= 1.0 for v in z)


def test_files_name_return_levels():
    from tools import run_trades_series as T
    for fn in FILES:
        m = _load(fn, "sig")
        assert "return_levels" in inspect.signature(m.run_backtest).parameters, fn
        assert T._wants_levels(m), fn


@pytest.mark.parametrize("fn", ["TTMSQZ_3_0.py", "TTMSQZ_2_0.py"])
def test_engines_synthetic_identical_off_and_on(fn):
    o, h, lo, c, did, idx = _tape()
    m = _load(fn)
    seen = 0
    for p in SYN_PARAMS[fn]:
        kw = dict(day_id=did, index=idx, return_trades=True, gate_mode="none", **p) if fn == "TTMSQZ_3_0.py" \
            else dict(day_id=did, index=idx, return_trades=True, **p)
        off = m.run_backtest(o, h, lo, c, **kw)
        on = m.run_backtest(o, h, lo, c, return_levels=True, **kw)
        if not off:
            continue
        seen += 1
        _check_pair(off, on, fn)
        stops = [r["stop"] for r in on["levels"]]
        if float(p.get("stop_atr", 2.0)) > 0:
            assert all(s is not None for s in stops)
        else:
            assert all(s is None for s in stops)     # stop off -> the row says so, never a guessed stop
        # levels only with return_trades
        bare = m.run_backtest(o, h, lo, c, **dict(kw, return_trades=False, return_levels=True))
        assert "levels" not in bare and "trades" not in bare
    assert seen >= 2


def test_tilt_sizes_match_the_folded_pnl():
    # ES30T: t[2] = s*raw - (s-1)*cost; per contract (t[2] + (s-1)*cost) / s must equal the parent's own trade
    o, h, lo, c, did, idx = _tape(seed=5)
    es30t = _load("TTMSQZ_3_0_ES30T.py")
    kw = dict(day_id=did, index=idx, return_trades=True, gate_len=20, stop_atr=1.5, eod_cutoff=1, kc_mult=1.5)
    on = es30t.run_backtest(o, h, lo, c, return_levels=True, **kw)
    if not on:
        pytest.skip("no trades on the synthetic tape")
    par = es30t._t3.run_backtest(o, h, lo, c, day_id=did, index=idx, return_trades=True,
                                 **dict(es30t._FROZEN, gate_len=20, stop_atr=1.5, eod_cutoff=1, kc_mult=1.5))
    assert [t[0] for t in par["trades"]] == [t[0] for t in on["trades"]]
    for t, tp, z in zip(on["trades"], par["trades"], on["trade_sizes"]):
        assert z in (1.0, 1.5)
        assert abs((t[2] + (z - 1) * 0.363) / z - tp[2]) < 1e-9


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
def test_real_tape_lockbox_year_identical_off_and_on(shared_data, rid):
    from augur_engine.engine import run_backtest as RB
    from tools import backfill_wf_oos as B
    from tools import run_trades_series as T
    D = shared_data
    strat, inst, tf, src, cost, bp = RUNS[rid]
    m = D.find_master(inst, tf, B.SESSION[src], src)
    if m is None or not os.path.isfile(os.path.join(D.UPLOADS, m["filename"])):
        pytest.skip("%s %s %s master not on this PC" % (inst, tf, src))
    kw = dict(master=m, cost_pts=cost, date_from="2025-06-30", date_to="2026-06-30", return_trades=True)
    off = RB(strat, params=dict(bp), **kw)
    on = RB(strat, params=dict(bp, return_levels=True), **kw)
    assert off and off["num_trades"] >= 5, rid          # SQ12R (min_sq_bars 12) trades ~8 a year
    assert "levels" not in off and "trade_sizes" not in off
    assert repr(off["trades"]) == repr(on["trades"])
    assert {k: v for k, v in on.items() if k not in EXTRA} == off
    rows = on["levels"]
    assert len(rows) == len(on["trades"])
    assert all(r is not None and r["entry_bar"] == int(t[0]) and r["stop"] is not None
               for t, r in zip(on["trades"], rows))
    rk = T.risk_from_levels(rows, len(on["trades"]), [t[0] for t in on["trades"]])
    assert rk is not None and all(x is not None and x > 0 for x in rk)
    if strat in SIZED:
        z = on["trade_sizes"]
        assert len(z) == len(on["trades"]) and any(v > 1 for v in z)
        if strat.endswith("R347.py"):
            assert set(z) <= {3.0, 4.0, 7.0}
