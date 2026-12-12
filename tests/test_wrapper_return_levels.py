"""return_levels on four WRAPPER files (board 293 size-graph backfill, 12-11).

ORB_3_6_R6_M4 / ORB_3_6_R6_M4F / ORB_3_6_R6_TD wrap ORB_3_6_R6 (a lock / a decaying trail that only MOVES EXITS) and
NOISE_1_8_CT422V wraps NOISE_1_0 (a size tilt). Their bases already report each trade's INITIAL stop; the wrappers
swallowed the flag in **kw, so tools/run_trades_series.py sized runs 482 / 493 / 499 / 501 on the median losing trade.
Now each wrapper takes return_levels and hands the base's rows through, one per trade, same order.

HARD RULE pinned here: trades and every headline number are byte-identical with return_levels off and on, on the real
NQ 5m RTH master over the lockbox year, at each run's own crowned params; one row per trade, entry bar / side equal.
"""
import os

import pytest

RUNS = {
    482: ("NOISE_1_8_CT422V.py", {"vol_skip_pct": 97.5, "vol_ref_sessions": 160}),
    493: ("ORB_3_6_R6_TD.py", {"close_confirm": True, "td_k_start": 8.0, "vpace_filter": 0.8, "be_after_R": 0.5,
                               "stop_frac": 2.5, "target_R": 5.0, "atr_filter": 0.75, "skip_holidays": True,
                               "td_atr_len": 40, "td_k_end": 1.75, "td_shape": "square", "breakout_buf": 0.25,
                               "flat_eod": True, "or_bars": 2, "trail_bars": 0, "partial_exit_R": 0.0,
                               "trade_mode": "First-candle dir", "td_start_min": 390}),
    499: ("ORB_3_6_R6_M4F.py", {"m4_arm_R": 1.0, "close_confirm": True, "vpace_filter": 0.8, "be_after_R": 0.75,
                                "stop_frac": 2.75, "target_R": 5.5, "atr_filter": 0.75, "skip_holidays": True,
                                "breakout_buf": 0.25, "flat_eod": True, "m4_or_bars": 6, "or_bars": 2,
                                "trail_bars": 0, "partial_exit_R": 0.0, "trade_mode": "First-candle dir"}),
    501: ("ORB_3_6_R6_M4.py", {"m4_arm_R": 0.75, "close_confirm": True, "vpace_filter": 0.8, "be_after_R": 1.0,
                               "stop_frac": 2.5, "target_R": 5.0, "atr_filter": 0.75, "skip_holidays": True,
                               "breakout_buf": 0.25, "flat_eod": True, "m4_or_bars": 6, "or_bars": 2,
                               "trail_bars": 0, "partial_exit_R": 0.0, "trade_mode": "First-candle dir"}),
}


@pytest.fixture(scope="module")
def nq5_master():
    try:
        import augur_engine.data as D
        import augur_engine.paths as Pth
        from tools import backfill_wf_oos as B
        shared = os.environ.get("EDGELOG_SHARED") or r"C:\Users\xride\OneDrive\Desktop\EDGE-LOG"
        up, dbp = os.path.join(shared, "augur_uploads"), os.path.join(shared, "optimizer_history.db")
        if not (os.path.isdir(up) and os.path.isfile(dbp)):
            pytest.skip("no shared data checkout on this PC")
        mp = pytest.MonkeyPatch()                  # read-only: point the registry lookup at the shared checkout
        mp.setattr(D, "UPLOADS", up)
        mp.setattr(D, "DB_PATH", dbp)
        mp.setattr(Pth, "DB_PATH", dbp)
        m = D.find_master("NQ", "5m", B.SESSION["db_noadj_rth"], "db_noadj_rth")
        if m is None or not os.path.isfile(os.path.join(D.UPLOADS, m["filename"])):
            pytest.skip("NQ 5m db_noadj_rth master not on this PC")
        yield m
        mp.undo()
        return
    except pytest.skip.Exception:
        raise
    except Exception as e:
        pytest.skip("no master: %s" % e)


def test_wrappers_ask_for_levels():
    import importlib.util
    from tools import run_trades_series as T
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for rid, (fn, _) in RUNS.items():
        sp = importlib.util.spec_from_file_location("_wrl_%d" % rid, os.path.join(root, "augur_strategies", fn))
        m = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(m)
        assert T._wants_levels(m), fn


@pytest.mark.parametrize("rid", sorted(RUNS))
def test_real_tape_lockbox_year_identical_off_and_on(nq5_master, rid):
    from augur_engine.engine import run_backtest as RB
    from tools import run_trades_series as T
    strat, bp = RUNS[rid]
    kw = dict(master=nq5_master, cost_pts=0.533, date_from="2025-06-30", date_to="2026-06-30", return_trades=True)
    off = RB(strat, params=dict(bp), **kw)
    on = RB(strat, params=dict(bp, return_levels=True), **kw)
    assert off["num_trades"] > 20
    assert "levels" not in off
    assert repr(off["trades"]) == repr(on["trades"])
    assert {k: v for k, v in on.items() if k != "levels"} == off
    rows = on["levels"]
    assert len(rows) == len(on["trades"])
    assert all(r is not None and r["entry_bar"] == int(t[0]) for t, r in zip(on["trades"], rows))
    rk = T.risk_from_levels(rows, len(on["trades"]), [t[0] for t in on["trades"]])
    assert rk is not None and sum(1 for x in rk if x) >= 0.95 * len(rk)
