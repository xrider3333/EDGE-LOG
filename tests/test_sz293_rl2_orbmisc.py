"""return_levels, board 293 pass 2 (12-12): ORB / PCB / GAPGO / MISC / DIP files whose code holds a stop the trades did not
report. ORB_3_9 (AB10 #273 / AB12 #271 bind run_backtest = ORB_3_9's, so they inherit), ORB_3_6_R6_TA (#504, forwards
its parent's rows), GAPGO_C3_1_0 (#529) and PCB_1_0 (#506) (stop = prior close), MISC_BTCEXPAND_1_0 (#567, stop = the
09:30 open, risk in DOLLARS like BTCEXPAND24), NQDIP_1_4 (#451, catastrophe stop; stop_atr 0 = NO stop, rows carry
stop None - run #451's crown and WF folds 1-4 are stop_atr 0, folds 5-8 stop_atr 5).

HARD RULE pinned here: trades and every headline number byte-identical with return_levels off and on, on a synthetic
tape and on a real-master slice at each run's own params; one row per trade, same order, entry bar equal.
"""
import os

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ORB_AB = {"or_bars": 2, "trade_mode": "First-candle dir", "stop_frac": 2.0, "breakout_buf": 0.25, "close_confirm": True,
          "partial_exit_R": 0.0, "trail_bars": 0, "be_after_R": 1.0, "target_R": 5.5, "atr_filter": 0.7,
          "vpace_filter": 0.7, "reenter_stop": 0, "be_lock_frac": 0.0, "flat_eod": True, "skip_holidays": True}
NQDIP_F8 = {"notional": 100000, "cost_pts_rt": 0.783, "cost_bps": 2.0, "trend_len": 150, "rsi_len": 4, "rsi_thr": 25,
            "rsi_exit": 10, "dbl_n": 12, "pb_ema": 15, "pb_hold": 17, "cap_mult": 1.0, "cap_q": 0.2, "cap_hold": 4,
            "stop_atr": 5.0, "use_rsi": True, "use_dbl": True, "use_pb": True, "use_cap": True}
# run -> (file, (inst, tf, source), cost_pts, params, date_from, date_to). Params = the run's crown, or a WF fold row.
RUNS = {
    273: ("ORB_3_9_AB10.py", ("NQ", "5m", "db_noadj_rth"), 0.533, dict(ORB_AB, be_after_bars=10), "2025-06-30", "2026-06-30"),
    271: ("ORB_3_9_AB12.py", ("NQ", "5m", "db_noadj_rth"), 0.533, dict(ORB_AB, be_after_bars=12), "2025-06-30", "2026-06-30"),
    504: ("ORB_3_6_R6_TA.py", ("NQ", "5m", "db_noadj_rth"), 0.533,
          {"or_bars": 2, "trade_mode": "First-candle dir", "stop_frac": 2.5, "breakout_buf": 0.25, "close_confirm": True,
           "partial_exit_R": 0.0, "trail_bars": 0, "be_after_R": 0.5, "target_R": 5.5, "atr_filter": 0.75,
           "vpace_filter": 0.8, "flat_eod": True, "skip_holidays": True, "ta_arm_R": 1.0, "ta_bars": 4},
          "2025-06-30", "2026-06-30"),
    529: ("GAPGO_C3_1_0.py", ("NQ", "5m", "db_noadj_eth"), 0.783,
          {"latest_min": 675, "target_R": 6.0, "earliest_min": 595, "min_gap_atr": 0.35, "be_R": 0.75},
          "2024-06-30", "2026-06-30"),
    506: ("PCB_1_0.py", ("NQ", "5m", "db_noadj_eth"), 0.783,
          {"latest_min": 600, "target_R": 8.0, "earliest_min": 595, "be_R": 0.75}, "2025-06-30", "2026-06-30"),
    567: ("MISC_BTCEXPAND_1_0.py", ("BTC", "5m", "bitstamp_spot_rth"), 0.0,
          {"break_k": 0.4, "last_entry_min": 60, "notional": 100000, "cost_bps": 4.0}, "2025-06-30", "2026-06-30"),
    451: ("NQDIP_1_4.py", ("ES", "5m", "db_noadj_rth"), 0.0, NQDIP_F8, "2023-06-30", "2025-08-22"),
}
FILES = sorted({v[0] for v in RUNS.values()} | {"ORB_3_9.py"})


def _load(fn, tag):
    import importlib.util
    sp = importlib.util.spec_from_file_location("_sz293rl2_%s" % tag, os.path.join(ROOT, "augur_strategies", fn))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def _tape(days=320, start=570, end=960, seed=3, px=4000.0, vol=3.0):
    """5m bars start..end (minutes ET, tz-naive) on `days` weekdays from 2023-01-03, a random walk with fat days."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2023-01-03", periods=days)
    mins = np.arange(start, end, 5)
    idx = pd.DatetimeIndex([d + pd.Timedelta(minutes=int(m)) for d in dates for m in mins])
    n = len(idx)
    dayvol = np.repeat(rng.uniform(0.5, 2.5, days), len(mins))
    c = px + np.cumsum(rng.normal(0.02, vol, n) * dayvol)
    o = np.r_[c[0], c[:-1]] + rng.normal(0, 0.5, n)
    h = np.maximum(o, c) + rng.uniform(0, vol, n) * dayvol
    lo = np.minimum(o, c) - rng.uniform(0, vol, n) * dayvol
    v = rng.uniform(500, 1500, n)
    did = np.array([int(t.strftime("%Y%m%d")) for t in idx])
    return o, h, lo, c, v, did, idx


SYN = {
    "ORB_3_9.py": (dict(start=570, end=960), dict(ORB_AB, be_after_bars=10, partial_exit_R=3.0, trail_bars=3)),
    "ORB_3_9_AB10.py": (dict(start=570, end=960), dict(ORB_AB, be_after_bars=10)),
    "ORB_3_9_AB12.py": (dict(start=570, end=960), dict(ORB_AB, be_after_bars=12, reenter_stop=2)),
    "ORB_3_6_R6_TA.py": (dict(start=570, end=960), RUNS[504][3]),
    "GAPGO_C3_1_0.py": (dict(start=240, end=960), {"min_gap_atr": 0.1}),
    "PCB_1_0.py": (dict(start=240, end=960), {}),
    "MISC_BTCEXPAND_1_0.py": (dict(start=570, end=960, px=30000.0, vol=20.0), {"break_k": 0.3}),
    "NQDIP_1_4.py": (dict(start=570, end=960, days=420), dict(NQDIP_F8, trend_len=60, asset="ETF")),
}


def _ctx(idx):
    from augur_engine.rolls import roll_context
    return roll_context("NQ", idx, 300)


def test_files_ask_for_levels():
    import inspect
    for fn in FILES:
        assert "return_levels" in inspect.signature(_load(fn, "sig").run_backtest).parameters, fn


@pytest.mark.parametrize("fn", sorted(SYN))
def test_synthetic_identical_off_and_on(fn):
    tk, p = SYN[fn]
    o, h, lo, c, v, did, idx = _tape(**tk)
    m = _load(fn, "syn")
    kw = dict(volumes=v, day_id=did, index=idx, return_trades=True, **p)
    import inspect
    if "index" not in inspect.signature(m.run_backtest).parameters and fn.startswith("ORB_3_9"):
        kw.pop("index")                                            # ORB_3_9 takes no index (and no **kwargs)
    with _ctx(idx):
        off = m.run_backtest(o, h, lo, c, **kw)
        on = m.run_backtest(o, h, lo, c, return_levels=True, **kw)
        bare = m.run_backtest(o, h, lo, c, return_levels=True, **dict(kw, return_trades=False))
    assert off and off["num_trades"] >= 5, fn
    assert "levels" not in off
    assert repr(off["trades"]) == repr(on["trades"])
    assert repr({k: v for k, v in on.items() if k != "levels"}) == repr(off)
    assert "levels" not in bare                                    # levels need return_trades too
    _check_rows(fn, on)


def _check_rows(fn, res):
    rows, tr = res["levels"], res["trades"]
    assert len(rows) == len(tr)
    for t, r in zip(tr, rows):
        assert r["entry_bar"] == int(t[0]) and r["side"] == int(t[3])
        assert r["stop"] is not None and r["risk"] is not None and r["risk"] > 0
        assert int(t[3]) * (r["entry"] - r["stop"]) > 0            # the stop sits on the losing side
        if fn in ("MISC_BTCEXPAND_1_0.py", "NQDIP_1_4.py"):        # t[2] is dollars
            assert r["risk_units"] == "usd"
        else:
            assert abs(r["risk"] - abs(r["entry"] - r["stop"])) < 1e-9


def test_nqdip_stop_off_rows_say_no_stop():
    o, h, lo, c, v, did, idx = _tape(start=570, end=960, days=420)
    m = _load("NQDIP_1_4.py", "off")
    p = dict(NQDIP_F8, trend_len=60, asset="ETF", stop_atr=0.0)
    off = m.run_backtest(o, h, lo, c, volumes=v, day_id=did, index=idx, return_trades=True, **p)
    on = m.run_backtest(o, h, lo, c, volumes=v, day_id=did, index=idx, return_trades=True, return_levels=True, **p)
    assert repr(off["trades"]) == repr(on["trades"])
    assert len(on["levels"]) == len(on["trades"]) and all(r["stop"] is None and r["risk"] is None for r in on["levels"])
    from tools import run_trades_series as T
    assert T.risk_from_levels(on["levels"], len(on["trades"])) == [None] * len(on["trades"])


def test_btcexpand_stopped_trade_loses_its_risk_plus_fee():
    o, h, lo, c, v, did, idx = _tape(start=570, end=960, px=30000.0, vol=20.0)
    m = _load("MISC_BTCEXPAND_1_0.py", "btc")
    on = m.run_backtest(o, h, lo, c, day_id=did, index=idx, return_trades=True, return_levels=True, break_k=0.3)
    fee = 1e5 * 4.0 / 1e4
    hit = [(t, r) for t, r in zip(on["trades"], on["levels"]) if t[5] == r["stop"]]
    assert hit
    for t, r in hit:                                     # exit exactly at the stop -> loss = risk + fee
        assert abs(t[2] + r["risk"] + fee) < 1e-6


@pytest.fixture(scope="module")
def shared_data():
    try:
        import augur_engine.data as D
        import augur_engine.paths as Pth
        shared = os.environ.get("EDGELOG_SHARED") or r"C:\Users\xride\OneDrive\Desktop\EDGE-LOG"
        up, dbp = os.path.join(shared, "augur_uploads"), os.path.join(shared, "optimizer_history.db")
        if not (os.path.isdir(up) and os.path.isfile(dbp)):
            pytest.skip("no shared data checkout on this PC")
        mp = pytest.MonkeyPatch()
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
def test_real_tape_identical_off_and_on(shared_data, rid):
    from augur_engine.engine import run_backtest as RB
    from tools import backfill_wf_oos as B
    D = shared_data
    fn, (inst, tf, src), cost, bp, d0, d1 = RUNS[rid]
    m = D.find_master(inst, tf, B.SESSION[src], src)
    if m is None or not os.path.isfile(os.path.join(D.UPLOADS, m["filename"])):
        pytest.skip("%s %s %s master not on this PC" % (inst, tf, src))
    kw = dict(master=m, cost_pts=cost, date_from=d0, date_to=d1, return_trades=True)
    off = RB(fn, params=dict(bp), **kw)
    on = RB(fn, params=dict(bp, return_levels=True), **kw)
    assert off and off["num_trades"] >= 10, rid
    assert "levels" not in off
    assert repr(off["trades"]) == repr(on["trades"])
    assert repr({k: v for k, v in on.items() if k != "levels"}) == repr(off)
    rows = on["levels"]
    assert len(rows) == len(on["trades"])
    assert all(r["entry_bar"] == int(t[0]) for t, r in zip(on["trades"], rows))
    from tools import run_trades_series as T
    rk = T.risk_from_levels(rows, len(on["trades"]), [t[0] for t in on["trades"]])
    assert rk is not None and all(x is not None and x > 0 for x in rk)
