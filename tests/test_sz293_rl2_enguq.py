"""return_levels on the ENGU-Q "needs return_levels" files, board 293 backfill pass 2 (12-12).

ENGUQ_1M_1_0 (+ ENGUQ_1M_ALT_1_0, run 232), ENGUQ_1M_ETH_ER_1_0 (309; ER25 265 and ER_RYR 320 inherit),
ENGUQ_1M_ETH_ERW_1_0 (328), _HC_ (491), _NBO_ (235), _R3_ (384 / 383), _R4_ (380), _R62_ (500),
ENGUQ_1M_ETH_R2_EARLY_1_0 (497, forwards the R2 parent's rows + its early-window trade_sizes) and MISC_ESALONE_1_0
(531) each had a stop in the code (fill - stop_mult x risk-to-swing-low) that their trades did not report. Each now
names return_levels and returns one initial-stop row per trade, same order.

HARD RULE pinned here: trades and every other output key are byte-identical with return_levels off and on - on a
synthetic tape (both the compiled walk and the interpreted walk for the fastloop files) and on the real master over a
lockbox slice at each run's own crowned params; one row per trade, entry bar equal, a positive stop on every trade.
"""
import os
import threading

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FILES = ["ENGUQ_1M_1_0.py", "ENGUQ_1M_ALT_1_0.py", "ENGUQ_1M_ETH_ER_1_0.py", "ENGUQ_1M_ETH_ER25_1_0.py",
         "ENGUQ_1M_ETH_ER_RYR.py", "ENGUQ_1M_ETH_ERW_1_0.py", "ENGUQ_1M_ETH_HC_1_0.py",
         "ENGUQ_1M_ETH_NBO_1_0.py", "ENGUQ_1M_ETH_R2_EARLY_1_0.py", "ENGUQ_1M_ETH_R3_1_0.py",
         "ENGUQ_1M_ETH_R4_1_0.py", "ENGUQ_1M_ETH_R62_1_0.py", "MISC_ESALONE_1_0.py"]
FAST = {"ENGUQ_1M_ETH_HC_1_0.py", "ENGUQ_1M_ETH_R3_1_0.py", "ENGUQ_1M_ETH_R4_1_0.py", "ENGUQ_1M_ETH_R62_1_0.py"}
EXTRA = ("levels", "trade_sizes", "size_cost_pts")

# run -> (file, (instrument, tf, data_source), cost_pts, crowned params) - read off runs/<id> 12-12
RUNS = {
    232: ("ENGUQ_1M_ALT_1_0.py", ("NQ", "1m", "db_noadj_rth"), 0.533,
          {"buf_atr": 0.4, "vol_mult": 0.7, "ema_len": 90, "tl_len": 72, "stop_mult": 1.9, "trail_frac": 4.0,
           "regime_len": 0, "min_brk": 1.6, "breakeven_R": 2.5, "atr_len": 18, "act_R": 2.5}),
    309: ("ENGUQ_1M_ETH_ER_1_0.py", ("NQ", "1m", "db_noadj_eth"), 0.533,
          {"buf_atr": 0.3, "tl_len": 206, "trail_frac": 2.5, "ema_len": 220, "atr_len": 52, "act_R": 1.5,
           "breakeven_R": 3.0, "limit_atr": 0.55, "er_len": 100, "stop_mult": 1.3, "regime_len": 10, "min_brk": 1.6,
           "vol_mult": 1.1, "er_th": 0.0}),
    265: ("ENGUQ_1M_ETH_ER25_1_0.py", ("NQ", "1m", "db_noadj_eth"), 0.533,
          {"buf_atr": 0.9, "tl_len": 170, "trail_frac": 2.5, "ema_len": 1380, "atr_len": 106, "act_R": 2.5,
           "breakeven_R": 1.5, "limit_atr": 0.0, "er_len": 60, "stop_mult": 1.0, "regime_len": 0, "min_brk": 1.3,
           "vol_mult": 0.8, "er_th": 0.25}),
    320: ("ENGUQ_1M_ETH_ER_RYR.py", ("NQ", "1m", "db_noadj_eth"), 0.783,
          {"buf_atr": 0.85, "tl_len": 198, "trail_frac": 4.5, "ema_len": 1300, "atr_len": 136, "act_R": 1.0,
           "breakeven_R": 1.5, "limit_atr": 0.35, "er_len": 30, "stop_mult": 0.5, "regime_len": 85, "min_brk": 0.3,
           "vol_mult": 0.4, "er_th": 0.5}),
    328: ("ENGUQ_1M_ETH_ERW_1_0.py", ("NQ", "1m", "db_noadj_eth"), 0.533,
          {"buf_atr": 0.9, "tl_len": 226, "trail_frac": 5.5, "ema_len": 1380, "atr_len": 172, "act_R": 3.5,
           "breakeven_R": 1.5, "limit_atr": 0.3, "er_len": 80, "stop_mult": 1.8, "regime_len": 5, "min_brk": 0.0,
           "vol_mult": 0.1, "er_th": 0.1}),
    491: ("ENGUQ_1M_ETH_HC_1_0.py", ("NQ", "1m", "db_adj_eth"), 0.783,
          {"buf_atr": 0.85, "max_hold_bars": 4440, "tl_len": 222, "trail_frac": 4.0, "ema_len": 700, "atr_len": 136,
           "act_R": 0.0, "limit_atr": 0.65, "breakeven_R": 1.0, "er_len": 30, "stop_mult": 1.4, "regime_len": 10,
           "min_brk": 0.4, "vol_mult": 0.2, "er_th": 0.15}),
    235: ("ENGUQ_1M_ETH_NBO_1_0.py", ("NQ", "1m", "db_noadj_eth"), 0.533,
          {"buf_atr": 0.9, "vol_mult": 0.8, "ema_len": 1380, "tl_len": 170, "stop_mult": 1.0, "trail_frac": 2.5,
           "regime_len": 0, "min_brk": 1.3, "breakeven_R": 1.5, "atr_len": 106, "act_R": 2.5}),
    497: ("ENGUQ_1M_ETH_R2_EARLY_1_0.py", ("NQ", "1m", "db_noadj_eth"), 0.783,
          {"buf_atr": 0.85, "tl_len": 222, "trail_frac": 4.0, "t_end_min": 660, "ema_len": 700, "atr_len": 136,
           "act_R": 0.0, "breakeven_R": 1.0, "limit_atr": 0.65, "er_len": 30, "stop_mult": 1.4, "regime_len": 10,
           "min_brk": 0.4, "vol_mult": 0.2, "er_th": 0.15}),
    384: ("ENGUQ_1M_ETH_R3_1_0.py", ("NQ", "1m", "db_noadj_eth"), 0.533,
          {"buf_atr": 0.9, "max_hold_bars": 9600, "tl_len": 178, "trail_frac": 2.0, "ema_len": 580, "atr_len": 120,
           "act_R": 2.5, "limit_atr": 0.75, "breakeven_R": 0.0, "er_len": 80, "stop_mult": 0.9, "regime_len": 0,
           "min_brk": 0.0, "vol_mult": 0.3, "er_th": 0.0}),
    383: ("ENGUQ_1M_ETH_R3_1_0.py", ("NQ", "1m", "db_noadj_eth"), 0.533,
          {"buf_atr": 1.0, "max_hold_bars": 7760, "tl_len": 186, "trail_frac": 3.5, "ema_len": 500, "atr_len": 28,
           "act_R": 0.5, "limit_atr": 0.45, "breakeven_R": 1.0, "er_len": 80, "stop_mult": 2.0, "regime_len": 0,
           "min_brk": 1.8, "vol_mult": 0.2, "er_th": 0.15}),
    380: ("ENGUQ_1M_ETH_R4_1_0.py", ("NQ", "1m", "db_noadj_eth"), 0.533,
          {"buf_atr": 0.25, "tl_len": 262, "trail_frac": 1.5, "ema_len": 580, "atr_len": 84, "act_R": 0.5,
           "breakeven_R": 2.0, "limit_atr": 0.6, "er_len": 20, "stop_mult": 1.4, "regime_len": 0, "min_brk": 2.5,
           "vol_mult": 0.4, "er_th": 0.05}),
    500: ("ENGUQ_1M_ETH_R62_1_0.py", ("NQ", "1m", "db_adj_eth"), 0.783,
          {"buf_atr": 0.65, "sess_to": 2310, "tl_len": 294, "trail_frac": 2.0, "ema_len": 340, "atr_len": 20,
           "act_R": 2.0, "breakeven_R": 2.0, "limit_atr": 0.45, "er_len": 50, "stop_mult": 1.2, "regime_len": 10,
           "min_brk": 2.0, "vol_mult": 1.0, "er_th": 0.25, "sess_from": 40}),
    531: ("MISC_ESALONE_1_0.py", ("ES", "1m", "db_adj_eth"), 0.61,
          {"buf_atr": 0.5, "tl_len": 246, "trail_frac": 3.0, "breakeven_R": 2.0, "atr_len": 52, "act_R": 1.0,
           "limit_atr": 0.4, "ema_len": 240, "er_len": 100, "stop_mult": 0.9, "regime_len": 0, "min_brk": 1.8,
           "nq_gate": 0, "er_th": 0.0, "vol_mult": 1.2}),
}


def _load(fn, tag):
    import importlib.util
    sp = importlib.util.spec_from_file_location("_sz293rl2_%s" % tag, os.path.join(ROOT, "augur_strategies", fn))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def _check_rows(off, on):
    assert "levels" not in off and "trade_sizes" not in off
    assert repr(off["trades"]) == repr(on["trades"])
    assert {k: v for k, v in on.items() if k not in EXTRA} == off
    rows = on["levels"]
    assert len(rows) == len(on["trades"])
    for t, r in zip(on["trades"], rows):
        assert r is not None and r["entry_bar"] == int(t[0]) and r["side"] == 1
        assert r["risk"] > 0 and abs((r["entry"] - r["stop"]) - r["risk"]) < 1e-6


def test_files_ask_for_levels():
    from tools import run_trades_series as T
    for fn in FILES:
        assert T._wants_levels(_load(fn, "ask_" + fn[:-3])), fn


@pytest.fixture(scope="module")
def tape():
    # a trending 1m tape with pullbacks: enough descending-trendline breaks to fill trades on every file
    import pandas as pd
    rng = np.random.default_rng(11)
    n = 9000
    idx = pd.date_range("2024-01-02 00:00", periods=n, freq="1min", tz="America/New_York")
    drift = 0.03 * np.sin(np.arange(n) / 700.0) + 0.01
    c = 15000 + np.cumsum(rng.normal(drift, 1.6, n))
    o = np.r_[c[0], c[:-1]] + rng.normal(0, 0.3, n)
    h = np.maximum(o, c) + rng.uniform(0, 1.5, n)
    lo = np.minimum(o, c) - rng.uniform(0, 1.5, n)
    v = rng.uniform(100, 1000, n)
    did = np.array([int(d.strftime("%Y%m%d")) for d in idx])
    return o, h, lo, c, v, did, idx


SYN = {"tl_len": 30, "ema_len": 60, "atr_len": 14, "vol_mult": 0.0, "min_brk": 0.2, "buf_atr": 0.05,
       "stop_mult": 1.2, "act_R": 1.5, "trail_frac": 2.0, "breakeven_R": 1.0, "regime_len": 0}
PINNED = {"ENGUQ_1M_ALT_1_0.py", "ENGUQ_1M_ETH_ER25_1_0.py"}   # pass their own pinned config through as-is


@pytest.mark.parametrize("fn", FILES)
def test_synthetic_identical_off_and_on(tape, fn):
    o, h, lo, c, v, did, idx = tape
    m = _load(fn, "syn_" + fn[:-3])
    p = {} if fn in PINNED else dict(SYN)
    if fn == "ENGUQ_1M_ETH_ER_RYR.py":
        p.update(er_th=0.0, regime_len=0, limit_atr=0.3)
    kw = dict(volumes=v, day_id=did, index=idx, return_trades=True)
    paths = [{}]
    if fn in FAST:
        paths.append({"_pause_event": threading.Event()})    # an unset event forces the interpreted walk
    got = 0
    for extra in paths:
        off = m.run_backtest(o, h, lo, c, **dict(kw, **extra), **p)
        on = m.run_backtest(o, h, lo, c, **dict(kw, **extra), return_levels=True, **p)
        if not off:
            continue
        got += 1
        _check_rows(off, on)
        # return_levels without return_trades: nothing added
        bare = m.run_backtest(o, h, lo, c, volumes=v, day_id=did, index=idx, return_levels=True, **extra, **p)
        assert bare is not None and not any(k in bare for k in EXTRA + ("trades",))
    if got == 0:
        pytest.skip("no trades on the synthetic tape at %s" % fn)


def test_early_tilt_sizes_follow_the_pnl():
    # R2_EARLY re-sizes t[2] = s*raw - (s-1)*cost: per contract the trade equals the parent's
    import pandas as pd
    rng = np.random.default_rng(3)
    n = 9000
    idx = pd.date_range("2024-01-02 00:00", periods=n, freq="1min", tz="America/New_York")
    c = 15000 + np.cumsum(rng.normal(0.02, 1.6, n))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.uniform(0, 1.5, n)
    lo = np.minimum(o, c) - rng.uniform(0, 1.5, n)
    m = _load("ENGUQ_1M_ETH_R2_EARLY_1_0.py", "tilt")
    on = m.run_backtest(o, h, lo, c, index=idx, return_trades=True, return_levels=True, t_end_min=660, **SYN)
    if not on:
        pytest.skip("no trades")
    par = m._P.run_backtest(o, h, lo, c, return_trades=True, **SYN)
    assert len(on["trade_sizes"]) == len(on["trades"]) == len(par["trades"])
    cst = on["size_cost_pts"]
    for t, z, tp in zip(on["trades"], on["trade_sizes"], par["trades"]):
        assert t[0] == tp[0] and abs((t[2] + (z - 1) * cst) / z - tp[2]) < 1e-9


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
def test_real_tape_lockbox_slice_identical_off_and_on(shared_data, rid):
    # lockbox year's back half (2025-12-31..2026-06-30): long enough for the 1380-bar EMAs to warm and trade
    from augur_engine.engine import run_backtest as RB
    from tools import backfill_wf_oos as B
    from tools import run_trades_series as T
    D = shared_data
    strat, (inst, tf, src), cost, bp = RUNS[rid]
    m = D.find_master(inst, tf, B.SESSION[src], src)
    if m is None or not os.path.isfile(os.path.join(D.UPLOADS, m["filename"])):
        pytest.skip("%s %s %s master not on this PC" % (inst, tf, src))
    kw = dict(master=m, cost_pts=cost, date_from="2025-12-31", date_to="2026-06-30", return_trades=True)
    off = RB(strat, params=dict(bp), **kw)
    on = RB(strat, params=dict(bp, return_levels=True), **kw)
    if not off:
        pytest.skip("run %d: no trades in the slice" % rid)
    assert off["num_trades"] >= 3, rid
    assert repr(off["trades"]) == repr(on["trades"])
    assert {k: v for k, v in on.items() if k not in EXTRA} == off
    rows = on["levels"]
    assert len(rows) == len(on["trades"])
    assert all(r is not None and r["entry_bar"] == int(t[0]) for t, r in zip(on["trades"], rows))
    rk = T.risk_from_levels(rows, len(on["trades"]), [t[0] for t in on["trades"]])
    assert rk is not None and all(x is not None and x > 0 for x in rk)
    for r in rows:
        assert r["side"] == 1 and r["stop"] < r["entry"]
