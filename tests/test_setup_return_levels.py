"""return_levels on the SETUPS family (board 249, owner 12-11: "they probably had a stop of some sort").

CBUQ_1M / CBDQ_1M / EBUQ_1M / ENGU_2_0 / ENGU_2_0_D / CBUQ_PTS / CBDQ_PTS / CBUQ_2_0 / DISC_OPENLONGS now report each
trade's INITIAL stop (setup_kit.levels_row) so tools/run_trades_series.py can fill trades.r and size them at Fixed 1 %
risk on the real stop instead of the median losing trade.

HARD RULE pinned here: trades, fills, exits and P&L are byte-identical with return_levels off and on.
  * synthetic tape (always): every file x a spread of knobs, off vs on, plus the row contract (one row per trade,
    entry_bar / side / entry equal the trade's own, risk = |entry - stop| > 0, stop on the losing side).
  * real NQ 1m ETH tape (skipped when the master is not on this PC): the four board-249 runs' crowned configs
    (576 CBDQ_PTS, 577 ENGU_2_0_D, 578/579 DISC_OPENLONGS) over the lockbox year, off vs on, through the engine.
"""
import importlib.util
import os

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STRAT_DIR = os.path.join(ROOT, "augur_strategies")
LONG = ["CBUQ_1M_1_0", "EBUQ_1M_1_0", "ENGU_2_0", "CBUQ_PTS_1_0", "CBUQ_2_0", "DISC_OPENLONGS_1_0"]
SHORT = ["CBDQ_1M_1_0", "ENGU_2_0_D", "CBDQ_PTS_1_0"]


def _load_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _load(name):
    return _load_path("_rl_" + name, os.path.join(STRAT_DIR, name + ".py"))


@pytest.fixture(scope="module")
def tape():
    t = _load_path("_rl_tape", os.path.join(ROOT, "tests", "test_setups_round1.py"))
    return t.build_tape(n_sessions=24, seed=7)


KNOBS = {
    "CBUQ_1M_1_0": [{}, {"exit_mode": "trail", "trail_bars": 10, "be_R": 0.5}, {"exit_mode": "target", "target_R": 3.0},
                    {"stop_buf_atr": 0.25, "min_risk_atr": 0.5, "end_min": 300}],
    "CBDQ_1M_1_0": [{}, {"exit_mode": "trail", "trail_bars": 10}, {"exit_mode": "target", "target_R": 3.0},
                    {"stop_buf_atr": 0.25, "end_min": 300}],
    "EBUQ_1M_1_0": [{}, {"exit_mode": "target"}, {"end_min": 360, "brk_n": 5}],
    "ENGU_2_0": [{}, {"exit_mode": "trail"}, {"body_mult": 1.0, "body_frac": 0.4, "end_min": 380}],
    "ENGU_2_0_D": [{}, {"exit_mode": "target", "target_R": 5.0}, {"body_mult": 1.0, "body_frac": 0.4, "end_min": 380}],
    "CBUQ_PTS_1_0": [{}, {"exit_mode": "target"}, {"min_win": 10, "stop_buf_atr": 0.25}],
    "CBDQ_PTS_1_0": [{}, {"exit_mode": "target"}, {"min_win": 10, "stop_buf_atr": 0.25}],
    "CBUQ_2_0": [{"window": "day"}, {"window": "day", "exit_mode": "be2r", "vol_mult": 1.0, "range_atr": 0.8}],
    "DISC_OPENLONGS_1_0": [{}, {"window_min": 90}],
}


def _cases():
    return [(n, k) for n in LONG + SHORT for k in range(len(KNOBS[n]))]


@pytest.mark.parametrize("name,ki", _cases())
def test_levels_do_not_change_trades_and_match_them(tape, name, ki):
    o, h, l, c, v, idx = tape
    m = _load(name)
    kw = dict(KNOBS[name][ki])
    off = m.run_backtest(o, h, l, c, volumes=v, index=idx, return_trades=True, **kw)
    on = m.run_backtest(o, h, l, c, volumes=v, index=idx, return_trades=True, return_levels=True, **kw)
    if off is None:
        assert on is None
        pytest.skip("no trades on the synthetic tape for %s %s" % (name, kw))
    assert repr(off["trades"]) == repr(on["trades"])                     # byte-identical trade list
    assert {k: v_ for k, v_ in on.items() if k != "levels"} == off       # and every headline number
    rows = on["levels"]
    assert len(rows) == len(on["trades"])
    for t, r in zip(on["trades"], rows):
        assert r["entry_bar"] == int(t[0])
        assert r["side"] == int(t[3])
        assert r["entry"] == pytest.approx(float(t[4]), abs=1e-9)
        assert r["risk"] > 0
        assert r["risk"] == pytest.approx(abs(r["entry"] - r["stop"]), abs=1e-9)
        assert (r["stop"] < r["entry"]) if r["side"] == 1 else (r["stop"] > r["entry"])
        # a trade can never lose more than its stop distance plus an opening gap through it
        assert float(t[2]) >= -r["risk"] - (abs(float(o[int(t[1])]) - r["stop"]) + 1e-9)


@pytest.mark.parametrize("name", LONG + SHORT)
def test_off_by_default_and_without_trades(tape, name):
    o, h, l, c, v, idx = tape
    m = _load(name)
    kw = dict(KNOBS[name][0])
    r = m.run_backtest(o, h, l, c, volumes=v, index=idx, return_trades=True, **kw)
    assert r is None or "levels" not in r
    r2 = m.run_backtest(o, h, l, c, volumes=v, index=idx, return_levels=True, **kw)   # no trades asked: no rows
    assert r2 is None or "levels" not in r2


def test_short_rows_are_the_long_rows_mirrored(tape):
    """ENGU_2_0_D's rows equal ENGU_2_0's rows on the inverted tape, prices negated back, side -1."""
    o, h, l, c, v, idx = tape
    lo = _load("ENGU_2_0").run_backtest(-o, -l, -h, -c, volumes=v, index=idx, return_trades=True,
                                        return_levels=True, body_mult=1.0, body_frac=0.4, end_min=380)
    sh = _load("ENGU_2_0_D").run_backtest(o, h, l, c, volumes=v, index=idx, return_trades=True,
                                          return_levels=True, body_mult=1.0, body_frac=0.4, end_min=380)
    assert lo is not None and sh is not None and len(lo["levels"]) == len(sh["levels"]) > 0
    for a, b in zip(lo["levels"], sh["levels"]):
        assert b["side"] == -1 and b["risk"] == a["risk"] and b["entry_bar"] == a["entry_bar"]
        assert b["entry"] == -a["entry"] and b["stop"] == -a["stop"] and b["be_trigger"] == -a["be_trigger"]


def test_disc_rows_follow_their_own_leg(tape):
    """DISC_OPENLONGS keeps each leg's own row through the window filter and the (stable) sort."""
    o, h, l, c, v, idx = tape
    d = _load("DISC_OPENLONGS_1_0")
    on = d.run_backtest(o, h, l, c, volumes=v, index=idx, return_trades=True, return_levels=True, window_min=90)
    if on is None:
        pytest.skip("no DISC trades on the synthetic tape")
    legs = {}
    for fn, kw in d._LEGS:
        m = d._sub(fn)
        p = d._defaults(m)
        p.update(kw)
        r = m.run_backtest(o, h, l, c, volumes=v, index=idx, return_trades=True, return_levels=True, **p) or {}
        for t, row in zip(r.get("trades") or [], r.get("levels") or []):
            legs.setdefault((int(t[0]), int(t[1]), float(t[2])), []).append(row)
    for t, row in zip(on["trades"], on["levels"]):
        assert row in legs[(int(t[0]), int(t[1]), float(t[2]))]


def test_run_trades_series_reads_the_rows(tape):
    """The consumer: tools/run_trades_series sees return_levels in the signature and turns the rows into r."""
    from tools import run_trades_series as T
    o, h, l, c, v, idx = tape
    m = _load("CBDQ_PTS_1_0")
    assert T._wants_levels(m)
    on = m.run_backtest(o, h, l, c, volumes=v, index=idx, return_trades=True, return_levels=True)
    if on is None:
        pytest.skip("no trades")
    rk = T.risk_from_levels(on["levels"], len(on["trades"]), [t[0] for t in on["trades"]])
    assert rk == [pytest.approx(r["risk"]) for r in on["levels"]]


# ── real tape: the four board-249 runs' own crowned configs ─────────────────────────────────────────────
RUNS = {
    576: ("CBDQ_PTS_1_0.py", {"stop_buf_atr": 0.0, "filt": "none", "exit_mode": "ride", "min_win": 10}),
    577: ("ENGU_2_0_D.py", {"vol_mult": 2.0, "eng_n": 2, "exit_mode": "ride", "body_frac": 0.5, "pb_atr": 0.0,
                            "end_min": 90, "stop_buf_atr": 0.0, "trail_bars": 25, "target_R": 5.0, "be_R": 1.5,
                            "min_risk_atr": 1.0, "body_mult": 2.0}),
    578: ("DISC_OPENLONGS_1_0.py", {"window_min": 30}),
}


@pytest.fixture(scope="module")
def nq_master():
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
        m = D.find_master("NQ", "1m", B.SESSION["db_fadj_eth"], "db_fadj_eth")
        if m is None or not os.path.isfile(os.path.join(D.UPLOADS, m["filename"])):
            pytest.skip("NQ 1m db_fadj_eth master not on this PC")
        yield m
        mp.undo()
        return
    except pytest.skip.Exception:
        raise
    except Exception as e:                       # registry / db missing on a CI-like box
        pytest.skip("no master: %s" % e)


@pytest.mark.parametrize("rid", sorted(RUNS))
def test_real_tape_lockbox_year_identical_off_and_on(nq_master, rid):
    from augur_engine.engine import run_backtest as RB
    strat, bp = RUNS[rid]
    kw = dict(master=nq_master, cost_pts=0.783, date_from="2025-06-30", date_to="2026-06-30", return_trades=True)
    off = RB(strat, params=dict(bp), **kw)
    on = RB(strat, params=dict(bp, return_levels=True), **kw)
    assert off["num_trades"] > 20
    assert repr(off["trades"]) == repr(on["trades"])
    assert off["total_pnl"] == on["total_pnl"]
    rows = on["levels"]
    assert len(rows) == len(on["trades"])
    assert all(r["risk"] > 0 and r["entry_bar"] == int(t[0]) for t, r in zip(on["trades"], rows))


def test_lb_stops_keep_two_legs_on_one_entry_bar_apart():
    """run_is_series.build_lb matches stops to engine trades on (entry, exit) bars, one per trade in order - two DISC
    legs filling on the same bar keep their own stops (it was an entry-bar dict: the later leg's stop won both)."""
    from tools import run_is_series as S
    tl = [(10, 20, 1.0), (10, 35, -2.0), (40, 41, 0.5), (40, 41, 0.7)]
    rmap = S.stops_by_trade(tl, [5.0, 9.0, 3.0, 4.0])
    assert [S.take_stop(rmap, t) for t in tl] == [5.0, 9.0, 3.0, 4.0]
    assert S.take_stop(rmap, (40, 41, 0.0)) is None and S.take_stop(rmap, (99, 100, 0.0)) is None
