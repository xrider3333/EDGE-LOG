"""return_levels on the board 293 "needs return_levels" files (size-graph backfill follow-up, 12-11).

TTMSQZ_3_0_ES30SS (+ ES30SS20 / ES30SSF2 / ES30SSO / ES30SSOF2: runs 352 353 364 368 369), ENGUQ_RTH_1_0 (489),
ENGUQ_1M_ETH_LIM_1_0 via ENGUQ_1M_ETH_REG5 (326), ENGUQ_1M_ETH_1_0 (198) and MISC_BTCEXPAND24_1_0 (569) had a stop in
the code that their trades did not report, so the size graph read them as "no stop". Each now takes return_levels and
returns one initial-stop row per trade, same order; the TTM files also return trade_sizes (the 1.5x deep-squeeze /
open-bar tilt folded into t[2]) so a sizer reads t[2] / size per contract.

HARD RULE pinned here: trades and every headline number are byte-identical with return_levels off and on, on the real
master over the lockbox year, at each run's own crowned params; one row per trade, entry bar equal, a stop on every
trade. Plus the series-tool pieces: z (size) filled from the current file, the doc's own rounding of wf_oos.net (#545),
and knobs a pinned file never had (#198).
"""
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TTM = {"eod_cutoff": 1, "kc_mult": 1.5}
RUNS = {
    352: ("TTMSQZ_3_0_ES30SS.py", ("ES", "30m", "db_noadj_rth"), 0.363, dict(TTM, gate_len=16)),
    353: ("TTMSQZ_3_0_ES30SS20.py", ("ES", "30m", "db_noadj_rth"), 0.363, dict(TTM)),
    364: ("TTMSQZ_3_0_ES30SSF2.py", ("ES", "30m", "db_noadj_rth"), 0.363, dict(TTM)),
    368: ("TTMSQZ_3_0_ES30SSO.py", ("ES", "30m", "db_noadj_rth"), 0.363, dict(TTM)),
    369: ("TTMSQZ_3_0_ES30SSOF2.py", ("ES", "30m", "db_noadj_rth"), 0.363, dict(TTM)),
    489: ("ENGUQ_RTH_1_0.py", ("QQQ", "1m", "alpaca_split_rth"), 0.02,
          {"buf_atr": 0.3, "tl_len": 510, "atr_floor": 0.05, "trail_frac": 2.25, "ema_len": 1480, "atr_len": 96,
           "act_R": 2.0, "breakeven_R": 0.5, "limit_atr": 1.05, "er_len": 50, "risk_floor": 0.17, "stop_mult": 0.5,
           "regime_len": 2, "min_brk": 1.4, "vol_mult": 0.0, "er_th": 0.05}),
    326: ("ENGUQ_1M_ETH_REG5.py", ("NQ", "1m", "db_noadj_eth"), 0.533,
          {"buf_atr": 0.9, "breakeven_R": 1.5, "ema_len": 1380, "tl_len": 170, "vol_mult": 0.0, "stop_mult": 1.0,
           "trail_frac": 2.5, "regime_len": 5, "min_brk": 1.3, "limit_atr": 0.5, "atr_len": 106, "act_R": 2.5}),
    198: ("ENGUQ_1M_ETH_1_0.py", ("NQ", "1m", "db_noadj_eth"), 0.533,
          {"buf_atr": 0.6, "vol_mult": 0.1, "ema_len": 380, "tl_len": 238, "stop_mult": 1.0, "trail_frac": 4.0,
           "regime_len": 5, "min_brk": 1.0, "breakeven_R": 1.0, "atr_len": 108, "act_R": 2.5}),
    569: ("MISC_BTCEXPAND24_1_0.py", ("BTC", "5m", "bitstamp_spot_24h"), 0.0,
          {"break_k": 0.3, "last_entry_min": 60, "cost_bps": 4.0, "notional": 100000}),
}


def _load(fn, tag):
    import importlib.util
    sp = importlib.util.spec_from_file_location("_sz293_%s" % tag, os.path.join(ROOT, "augur_strategies", fn))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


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


def test_files_ask_for_levels():
    from tools import run_trades_series as T
    for rid, (fn, _m, _c, _p) in RUNS.items():
        assert T._wants_levels(_load(fn, rid)), fn


@pytest.mark.parametrize("rid", sorted(RUNS))
def test_real_tape_lockbox_year_identical_off_and_on(shared_data, rid):
    from augur_engine.engine import run_backtest as RB
    from tools import backfill_wf_oos as B
    from tools import run_trades_series as T
    D = shared_data
    strat, (inst, tf, src), cost, bp = RUNS[rid]
    m = D.find_master(inst, tf, B.SESSION[src], src)
    if m is None or not os.path.isfile(os.path.join(D.UPLOADS, m["filename"])):
        pytest.skip("%s %s %s master not on this PC" % (inst, tf, src))
    kw = dict(master=m, cost_pts=cost, date_from="2025-06-30", date_to="2026-06-30", return_trades=True)
    off = RB(strat, params=dict(bp), **kw)
    on = RB(strat, params=dict(bp, return_levels=True), **kw)
    assert off and off["num_trades"] >= 15, rid
    assert "levels" not in off and "trade_sizes" not in off
    assert repr(off["trades"]) == repr(on["trades"])
    assert {k: v for k, v in on.items() if k not in ("levels", "trade_sizes", "size_cost_pts")} == off
    rows = on["levels"]
    assert len(rows) == len(on["trades"])
    assert all(r is not None and r["entry_bar"] == int(t[0]) for t, r in zip(on["trades"], rows))
    rk = T.risk_from_levels(rows, len(on["trades"]), [t[0] for t in on["trades"]])
    assert rk is not None and all(x is not None and x > 0 for x in rk)
    if strat.startswith("TTMSQZ"):
        # the stop is the one the trade loop carries in field 6; sizes are the tilt the file folded into t[2]
        assert [round(r["risk"], 9) for r in rows] == [round(float(t[6]), 9) for t in on["trades"]]
        z = on["trade_sizes"]
        assert len(z) == len(on["trades"]) and set(z) <= {1.0, 1.5, 2.25} and any(v > 1 for v in z)
    elif strat.startswith("MISC_BTCEXPAND24"):
        # risk in DOLLARS (t[2]'s unit): a trade stopped at the 18:00 open loses about its risk plus the fee
        for t, r in zip(on["trades"], rows):
            assert abs(r["risk"] - 1e5 * abs(r["entry"] - r["stop"]) / r["entry"]) < 1e-6
    else:
        for t, r in zip(on["trades"], rows):
            # long-only, stop under the entry (t[4] itself can be roll re-priced by the engine; the risk is a distance)
            assert r["side"] == 1 and r["stop"] < r["entry"]


def test_open_bar_tilt_sizes_follow_the_pnl_repricing():
    # ES30SSO re-prices open-bar entries at s x 1.5: its trade_sizes must be the parent's x 1.5 on exactly those trades
    import numpy as np
    import pandas as pd
    rng = np.random.default_rng(7)
    idx = pd.date_range("2024-01-02 09:30", periods=13 * 400, freq="30min")
    idx = idx[(idx.hour * 60 + idx.minute >= 570) & (idx.hour * 60 + idx.minute < 960) & (idx.dayofweek < 5)]
    n = len(idx)
    c = 4000 + np.cumsum(rng.normal(0, 4, n))
    o = np.r_[c[0], c[:-1]] + rng.normal(0, 1, n)
    h = np.maximum(o, c) + rng.uniform(0, 4, n)
    lo = np.minimum(o, c) - rng.uniform(0, 4, n)
    did = np.array([int(d.strftime("%Y%m%d")) for d in idx.date])
    so = _load("TTMSQZ_3_0_ES30SSO.py", "so")
    off = so.run_backtest(o, h, lo, c, day_id=did, index=idx, return_trades=True, eod_cutoff=1, kc_mult=1.5)
    on = so.run_backtest(o, h, lo, c, day_id=did, index=idx, return_trades=True, return_levels=True,
                         eod_cutoff=1, kc_mult=1.5)
    if not off:
        pytest.skip("no trades on the synthetic tape")
    assert repr(off["trades"]) == repr(on["trades"])
    par = so._ss.run_backtest(o, h, lo, c, day_id=did, index=idx, return_trades=True, return_levels=True,
                              eod_cutoff=1, kc_mult=1.5, gate_len=20)
    assert [t[0] for t in par["trades"]] == [t[0] for t in on["trades"]]
    ordv = so._session_ordinal(did)
    for t, zp, z in zip(on["trades"], par["trade_sizes"], on["trade_sizes"]):
        assert z == (zp * 1.5 if ordv[int(t[0])] == 1 else zp)
        # per contract the same trade is worth the same: s*(raw - cost) / s
        tp = [x for x in par["trades"] if x[0] == t[0]][0]
        assert abs((t[2] - (z - 1) * 0.363) / z - (tp[2] - (zp - 1) * 0.363) / zp) < 1e-9


def test_apply_current_stops_fills_sizes_only_when_the_payload_has_none():
    from tools import run_trades_series as T
    pl = {"trades": {"e": [10, 20, 30, 40], "s": [1, -1, 1, 1], "r": [None] * 4, "z": [1, 1, 1, 1]}}
    cur = [{"e": 10, "s": 1, "r": 5.0, "z": 1.0}, {"e": 20, "s": -1, "r": 6.0, "z": 1.5},
           {"e": 30, "s": 1, "r": 7.0, "z": 2.25}, {"e": 40, "s": 1, "r": 8.0, "z": 1.0}]
    info = T.apply_current_stops(pl, cur, "current X")
    assert pl["trades"]["r"] == [5.0, 6.0, 7.0, 8.0]
    assert pl["trades"]["z"] == [1.0, 1.5, 2.25, 1.0] and info["sized_trades"] == 2
    # a payload with its own sizes keeps them
    pl2 = {"trades": {"e": [10, 20], "s": [1, -1], "r": [None, None], "z": [1.75, 1]}}
    T.apply_current_stops(pl2, cur[:2], "current X")
    assert pl2["trades"]["z"] == [1.75, 1]
    # a current file with no tilt leaves z alone
    pl3 = {"trades": {"e": [10, 20], "s": [1, -1], "r": [None, None], "z": [1, 1]}}
    info3 = T.apply_current_stops(pl3, [dict(c, z=1.0) for c in cur[:2]], "current X")
    assert pl3["trades"]["z"] == [1, 1] and "sized_trades" not in info3


def test_wf_net_check_reads_the_docs_own_rounding():
    # #545: eight folds replay to 39350.035 pts (the doc's own fold rows to the cent); validate.wf_oos.net is the sum
    # of the fold nets EACH rounded to 0.1 = 39350.1. That is display rounding, not a miss.
    from tools import run_trades_series as T
    nets = [410.20853505237733, 2603.922497950075, 3013.6290291936793, 5422.855734305094, 4455.0742361934035,
            9708.096142031382, 3842.979637715463, 9893.269562327665]
    m = [{"fold": i + 1, "ok": True, "oos_pnl": v, "oos_trades": 1, "saved": {"net": v, "trades": 1}}
         for i, v in enumerate(nets)]
    ok, info = T.verify_chain(m, 20.0, 39350.1)
    assert ok, info["why"]
    # a real miss still fails: 0.1 pt off both readings
    ok2, info2 = T.verify_chain(m, 20.0, 39350.3)
    assert not ok2 and "validate.wf_oos.net" in info2["why"]
    ok3, _ = T.verify_chain(m, 20.0, 39350.0)
    assert ok3


def test_knobs_the_pin_never_had(tmp_path):
    from tools import run_trades_series as T
    (tmp_path / "augur_strategies").mkdir()
    (tmp_path / "augur_strategies" / "X.py").write_text("DEFAULT_PARAMS = {'tl_len': {'default': 20}}\n")
    dp = {"tl_len": {"default": 20}, "cooldown_bars": {"default": 0}, "freeze_overnight": {"default": False}}
    rows = [{"fold": 1, "tl_len": 30}, {"fold": 2, "tl_len": 40}]
    keys = ["tl_len", "cooldown_bars", "freeze_overnight"]
    out, filled = T.knobs_the_pin_never_had({"engine_root": str(tmp_path)}, "X.py", keys, dp, rows)
    assert filled == {"cooldown_bars": 0, "freeze_overnight": False}
    assert out[0] == {"fold": 1, "tl_len": 30, "cooldown_bars": 0, "freeze_overnight": False}
    # no pinned root (today's code), or a knob the pinned file DID know: nothing filled, the refusal stands
    assert T.knobs_the_pin_never_had({}, "X.py", keys, dp, rows) == (rows, {})
    (tmp_path / "augur_strategies" / "X.py").write_text("cooldown_bars = 3\n")
    assert T.knobs_the_pin_never_had({"engine_root": str(tmp_path)}, "X.py", keys, dp, rows) == (rows, {})


def test_pinned_198_file_never_had_the_two_knobs():
    # the doc's fold rows lack cooldown_bars / freeze_overnight because the pinned code (9c9f9e19) had neither; today's
    # defaults (0 / False) are documented as the deployed / certified behaviour
    p = r"C:/EdgeLog/replay_wt/9c9f9e19/augur_strategies/ENGUQ_1M_ETH_1_0.py"
    if not os.path.isfile(p):
        pytest.skip("pinned checkout not on this PC")
    src = open(p, encoding="utf-8").read()
    assert "cooldown_bars" not in src and "freeze_overnight" not in src
    dp = _load("ENGUQ_1M_ETH_1_0.py", "e198").DEFAULT_PARAMS
    assert dp["cooldown_bars"]["default"] == 0 and dp["freeze_overnight"]["default"] is False
