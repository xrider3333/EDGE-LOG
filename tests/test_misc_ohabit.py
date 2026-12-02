"""MISC_OHABIT_1_0 (BOOKOPT r2 STOCK_SEAM, board work 207 / test 128): the defaults are the lane's last-fold pick and the
search space is exactly the lane's pre-registered 36-setting grid; the plugin gate lets it through; no panel -> no trades
and a foreign panel is refused; and, when the pinned panel is on this machine, the engine contract holds on a 2025 SPY
clock (09:30 entry, X exit, same session, truncating the tail leaves every earlier trade identical), a session's habit
never reads that session or a later one, and the daily nets match the lane's own files: lockbox year 2025-07-01 ..
2026-06-30 +$43,850.32 over 248 sessions, fold 8 +$10,745.67 over 179, champion lockbox +$38,260.69 over 248."""
import importlib.util
import os

import numpy as np
import pandas as pd
import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(REPO, "augur_strategies", "MISC_OHABIT_1_0.py")
LANE = r"C:/EdgeLog/_anatomy_cache/bookopt1130/r2/STOCK_SEAM/"
REQUIRED_KEYS = {"total_pnl", "num_trades", "win_rate", "profit_factor", "max_drawdown", "avg_pnl", "wins", "losses"}


def _fresh(name):
    spec = importlib.util.spec_from_file_location(name, PLUGIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def loaded():
    mod = _fresh("misc_ohabit_loaded")
    return mod, mod._panel()


def _clock(first, last):
    """A SPY-like 5m RTH master (09:30 .. 15:55 bars, US/Eastern) over the business days first..last. Only its clock
    matters to the plugin; prices are a seeded walk."""
    days = pd.bdate_range(first, last)
    idx = pd.DatetimeIndex([d + pd.Timedelta(minutes=570 + 5 * j) for d in days for j in range(78)]).tz_localize(
        "US/Eastern")
    rng = np.random.default_rng(128)
    close = 600 + rng.normal(0, 0.1, len(idx)).cumsum()
    return {"open": close + rng.normal(0, 0.02, len(idx)), "high": close + 0.05, "low": close - 0.05, "close": close,
            "volume": np.full(len(idx), 1000.0), "day_id": np.repeat(np.arange(len(days)), 78).astype("int64"),
            "index": idx, "meta": {"name": "SPY", "roll_mode": "none"}}


def test_defaults_are_the_last_fold_pick_and_the_space_is_the_lane_grid():
    mod = _fresh("misc_ohabit_space")
    d = {k: v["default"] for k, v in mod.DEFAULT_PARAMS.items()}
    assert d == {"floor_idx": 1, "k": 3, "habit_len": 60, "exit_idx": 0}
    assert (mod.FLOORS, mod.EXITS, mod.EXIT_MINUTE) == ((40.0, 80.0, 150.0), ("o935", "o945", "o1000"), (575, 585, 600))
    from augur_engine.auto import _auto_space_from_params
    space = _auto_space_from_params(mod.DEFAULT_PARAMS)
    grid = {n: list(range(s[1], s[2] + 1, s[3])) for n, s in space.items()}
    assert all(s[0] == "int" for s in space.values())
    assert grid == {"floor_idx": [0, 1, 2], "k": [3, 5], "habit_len": [20, 60], "exit_idx": [0, 1, 2]}
    assert mod.PARAM_GRID_PRESETS["Medium (the lane's pre-registered grid, 36)"] == grid
    for v in mod.DEFAULT_PARAMS.values():         # fenced: auto-expand has no room, and no knob is pinned
        assert (v["hard_min"], v["hard_max"]) == (v["min"], v["max"]) and v["max"] > v["min"]


def test_plugin_gate_lets_it_through():
    from augur_engine import plugin_gate as G
    with open(PLUGIN, "rb") as f:
        src = G.lf_bytes(f.read()).decode("utf-8")
    assert G.MARKER_RX.search(src).group(1) == "claude"
    assert G.lookahead_check(src) == []
    G.gate_plugin(PLUGIN)                                          # raises PluginGateError on a refusal


def test_no_panel_no_trades_and_a_foreign_panel_is_refused(tmp_path):
    arr = _clock("2025-07-07", "2025-07-11")
    mod = _fresh("misc_ohabit_nopanel")
    mod.PANEL_PATH = str(tmp_path / "absent.npz")
    assert mod.run_backtest(arr["open"], arr["high"], arr["low"], arr["close"], index=arr["index"],
                            return_trades=True) is None
    bad = tmp_path / "foreign.npz"
    np.savez(bad, dates=np.array([20250707]))
    mod2 = _fresh("misc_ohabit_foreign")
    mod2.PANEL_PATH = str(bad)
    with pytest.raises(RuntimeError, match="not the pinned build"):
        mod2.run_backtest(arr["open"], arr["high"], arr["low"], arr["close"], index=arr["index"])


def test_engine_contract_on_a_2025_clock(loaded):
    mod, p = loaded
    if p is None:
        pytest.skip("pinned panel not on this machine")
    from augur_engine import run_backtest
    arr = _clock("2025-07-01", "2025-07-31")      # 23 clock days: the 07-04 holiday and the 07-03 half day never trade
    for params, minute in ((dict(), 575), (dict(floor_idx=0, k=5, habit_len=20, exit_idx=2), 600)):
        r = run_backtest(mod, arrays=arr, params=params, return_trades=True)
        assert REQUIRED_KEYS <= set(r)
        cfg = {"floor_idx": 1, "k": 3, "habit_len": 60, "exit_idx": 0, **params}
        dd, net = mod._daily(p, **cfg)
        want = {int(x): v for x, v in zip(dd, net) if 20250701 <= x <= 20250731}
        assert 20250703 not in want and 20250704 not in want and len(want) >= 18
        idx = arr["index"]
        tr = r["trades"]
        assert len(tr) == len(want) == r["num_trades"]
        for t in tr:
            e, x = idx[t[0]], idx[t[1]]
            assert (e.hour * 60 + e.minute, x.hour * 60 + x.minute) == (570, minute)
            assert x.normalize() == e.normalize() and t[2] == want[e.year * 10000 + e.month * 100 + e.day]
        assert abs(r["total_pnl"] - sum(want.values())) < 1e-6
        cut = int((arr["day_id"] < 20).sum())     # remove the last 3 sessions: every earlier trade stays identical
        short = {k: (v[:cut] if k in ("open", "high", "low", "close", "volume", "day_id", "index") else v)
                 for k, v in arr.items()}
        r2 = run_backtest(mod, arrays=short, params=params, return_trades=True)
        assert {(t[0], t[1], t[2]) for t in r2["trades"]} == {(t[0], t[1], t[2]) for t in tr if t[1] < cut}


def test_a_sessions_habit_never_reads_that_session_or_a_later_one(loaded):
    """Scrambling every row from session T on (the X returns, the opening-print flags, the eligibility) must leave the
    habit of every session up to T unchanged; scrambling the L sessions before T must move T's habit (control)."""
    mod, p = loaded
    if p is None:
        pytest.skip("pinned panel not on this machine")
    rng = np.random.default_rng(207)
    T = int(np.flatnonzero(p["dates"] == 20250805)[0])
    for xi, L in ((0, 60), (2, 20)):
        elig = p["base"] & (p["rp"] >= mod.FLOORS[0])
        H0 = mod._habit(p, elig, xi, L)
        assert np.isfinite(H0[T]).sum() >= 40
        q = dict(p)
        ret = [r.copy() for r in p["ret"]]
        ret[xi][T:] = ret[xi][T:] * rng.lognormal(0.0, 0.5, ret[xi][T:].shape) + rng.normal(0, 0.01, ret[xi][T:].shape)
        q["ret"] = tuple(ret)
        q["o0ok"] = p["o0ok"].copy()
        q["o0ok"][T:] = rng.random(q["o0ok"][T:].shape) < 0.8
        e2 = elig.copy()
        e2[T:] = rng.random(e2[T:].shape) < 0.5
        H1 = mod._habit(q, e2, xi, L)
        assert np.array_equal(H0[:T + 1], H1[:T + 1], equal_nan=True)
        c = dict(p)
        ret = [r.copy() for r in p["ret"]]
        ret[xi][T - L:T] = ret[xi][T - L:T] + rng.normal(0, 0.01, ret[xi][T - L:T].shape)
        c["ret"] = tuple(ret)
        H2 = mod._habit(c, elig, xi, L)
        assert not np.array_equal(H0[T], H2[T], equal_nan=True)


@pytest.mark.parametrize("fn,cfg,d0,d1,fold,total,n", [
    ("LB_OHABIT_lastfold.csv", (1, 3, 60, 0), 20250701, 20260630, None, 43850.32, 248),
    ("series_OHABIT.csv", (1, 3, 60, 0), 20241008, 20250630, 8, 10745.67, 179),
    ("LB_OHABIT_champion.csv", (0, 3, 60, 0), 20250701, 20260630, None, 38260.69, 248)])
def test_daily_nets_match_the_lane(loaded, fn, cfg, d0, d1, fold, total, n):
    mod, p = loaded
    if p is None or not os.path.exists(LANE + fn):
        pytest.skip("pinned panel or the lane's files not on this machine")
    x = pd.read_csv(LANE + fn)
    x["d"] = x["date"].str.replace("-", "").astype(np.int64)
    x = x[(x.d >= d0) & (x.d <= d1) & (x.trades == 1)]
    if fold is not None:
        x = x[x.fold == fold]
    lane = dict(zip(x.d.tolist(), x.pnl.astype(float).tolist()))
    dd, net = mod._daily(p, *cfg)
    m = (dd >= d0) & (dd <= d1)
    got = dict(zip(dd[m].tolist(), net[m].tolist()))
    assert sorted(got) == sorted(lane) and len(got) == n
    assert max(abs(got[d] - lane[d]) for d in got) < 0.01
    assert round(sum(got.values()), 2) == total
