"""A contract switch INSIDE a bar must be taken out of a trade's points exactly once (12-24, run #406's trade of
14 Dec 2026: entered on the 11:30 bar, NQ moved to the new contract at 11:31, and the 278.75-point step was taken off twice).

The yardstick is not the engine: a tape of two contracts is built, and a trade's true points are the move of ONE contract."""
import itertools
import os
import sys
import textwrap

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")]

from augur_engine import rolls as R  # noqa: E402
from test_roll_calendar_guard import _arrays  # noqa: E402
from tools import run_trades_series as T  # noqa: E402

TF, N, COST, STEP = 300, 24, 0.533, 278.75
T0 = 1_790_000_100 // TF * TF
BAR = 10                                    # the bar the switch falls in (or starts)
TOL = 0.5                                   # points; ratio prices are exact up to step x move / price


class World:
    def __init__(self, monkeypatch, switches, seed=5):
        rng = np.random.default_rng(seed)
        self.t = T0 + np.arange(N) * TF
        path = np.r_[26500.0, 26500.0 + np.cumsum(np.round(rng.normal(0, 12, 2 * N) * 4) / 4)]
        self.o, self.c = path[0:2 * N:2], path[1:2 * N + 1:2]          # the FIRST contract, never switched
        inst = np.array([s for s, _ in switches], dtype="int64")
        off = np.array([x for _, x in switches], dtype="float64")
        monkeypatch.setattr(R, "_switch_arrays", lambda root, table_dir=None: (inst, off, np.zeros(len(inst), bool)))
        O = self.o + np.array([off[inst <= x].sum() for x in self.t])         # what the raw file shows
        C = self.c + np.array([off[inst < x + TF].sum() for x in self.t])
        self.ao, _h, _l, self.ac, m = R.ratio_adjust(self.t, O, np.maximum(O, C) + 3, np.minimum(O, C) - 3, C, "NQ", TF)
        self.plan = dict(adjust=True, method="ratio", times=self.t, tf=TF, root="NQ", kc=m["kc"], sc=None,
                         close_ref=self.ac)

    def points(self, ei, xi, side, at="oc", width=6, size=None):
        """-> (what reprice_result books, what one contract really moved), cost taken off both"""
        E = (self.ao if at[0] == "o" else self.ac)[ei]
        X = (self.ao if at[1] == "o" else self.ac)[xi]
        true = side * ((self.o if at[1] == "o" else self.c)[xi] - (self.o if at[0] == "o" else self.c)[ei])
        s = size or 1.0
        row = (ei, xi, s * side * (X - E) - s * COST, side, E, X)[:width]
        res = {"trades": [row], "num_trades": 1, "total_pnl": row[2]}
        if size:
            res.update(trade_sizes=[s], size_cost_pts=COST)
        got = R.reprice_result(res, self.plan)["trades"][0]
        return got, s * true - s * COST


IN_BAR = [T0 + BAR * TF + 1, T0 + BAR * TF + 60, T0 + BAR * TF + TF - 1]


@pytest.mark.parametrize("sw", IN_BAR)
@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("at", ["oc", "oo", "cc", "co"])
def test_entry_on_the_switch_bar(monkeypatch, sw, side, at):
    w = World(monkeypatch, [(sw, STEP)])
    for xi in range(BAR + 1, N):
        got, true = w.points(BAR, xi, side, at)
        assert got[2] == pytest.approx(true, abs=TOL)


@pytest.mark.parametrize("sw", IN_BAR)
@pytest.mark.parametrize("side", [1, -1])
def test_in_and_out_on_the_switch_bar_as_a_stop_does(monkeypatch, sw, side):
    w = World(monkeypatch, [(sw, STEP)])
    got, true = w.points(BAR, BAR, side)
    assert got[2] == pytest.approx(true, abs=TOL)
    # a stop 40 points away, touched after the switch: the loss is the stop distance, not the distance and a step
    E = w.ao[BAR]
    row = (BAR, BAR, -40.0 * w.plan["kc"][BAR] - COST, side, E)
    assert R.reprice_result({"trades": [row], "num_trades": 1, "total_pnl": row[2]}, w.plan)["trades"][0][2] == \
        pytest.approx(-40.0 - COST, abs=0.01)


@pytest.mark.parametrize("sw", IN_BAR)
@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("at", ["oc", "oo", "cc", "co"])
def test_exit_on_the_switch_bar(monkeypatch, sw, side, at):
    w = World(monkeypatch, [(sw, STEP)])
    for ei in range(0, BAR):
        got, true = w.points(ei, BAR, side, at)
        assert got[2] == pytest.approx(true, abs=TOL)


@pytest.mark.parametrize("side", [1, -1])
def test_a_switch_exactly_on_a_bar_start(monkeypatch, side):
    """The bar is wholly on the new contract: an entry on it holds no switch, an entry before it holds one."""
    w = World(monkeypatch, [(T0 + BAR * TF, STEP)])
    for ei, xi, at in itertools.product((BAR - 2, BAR - 1, BAR), (BAR, BAR + 1, BAR + 5), ("oc", "oo", "cc", "co")):
        if xi == ei and at != "oc":
            continue
        got, true = w.points(ei, xi, side, at)
        assert got[2] == pytest.approx(true, abs=TOL)


@pytest.mark.parametrize("width", [6, 5, 4])
def test_every_trade_on_a_tape_with_two_switches(monkeypatch, width):
    """All entries, exits, sides; also rows with no entry price (width 4), which lost the step twice whenever held across."""
    w = World(monkeypatch, [(T0 + 8 * TF + 60, STEP), (T0 + 14 * TF, -190.5)])
    n = 0
    for ei, xi, side, at in itertools.product(range(2, N), range(2, N), (1, -1), ("oc", "oo", "cc", "co")):
        if xi < ei or (xi == ei and at != "oc"):
            continue
        got, true = w.points(ei, xi, side, at, width)
        assert got[2] == pytest.approx(true, abs=TOL), (ei, xi, side, at)
        assert len(got) == width
        n += 1
    assert n > 1500


def test_a_row_without_an_entry_price_and_no_close_to_price_it_from(monkeypatch):
    w = World(monkeypatch, [(T0 + BAR * TF, STEP)])
    w.plan.pop("close_ref")
    got, true = w.points(BAR - 3, BAR + 3, 1, "cc", 4)
    assert got[2] == pytest.approx(true, abs=5.0)              # 1 pct of the move since the switch, not 278.75


@pytest.mark.parametrize("side", [1, -1])
def test_a_sized_trade_on_the_switch_bar(monkeypatch, side):
    w = World(monkeypatch, [(IN_BAR[1], STEP)])
    got, true = w.points(BAR, BAR + 4, side, "oc", 6, size=1.75)
    assert got[2] == pytest.approx(true, abs=1.0)


HOLD = textwrap.dedent('''
    STRATEGY_NAME = "percent file, one trade from bar A"
    ROLL_SIGNAL = "ratio"
    def run_backtest(open_, high, low, close, return_trades=False, a=0, b=0, side=1, **kw):
        n = len(close)
        t = [(k, k + 1, side * float(close[k + 1] - open_[k]), side, float(open_[k])) for k in
             ([a] if n > a + 1 and a else range(5, n - 2, 40))]
        r = dict(total_pnl=sum(x[2] for x in t), num_trades=len(t), win_rate=0.0, profit_factor=1.0, max_drawdown=0.0)
        if return_trades:
            r["trades"] = t
        return r
''')


@pytest.mark.parametrize("side", [1, -1])
def test_through_the_engine_on_a_real_switch(tmp_path, side):
    """A day of 5-minute bars around a committed NQ switch that falls inside a bar."""
    import augur_engine as ae
    inst, off, _ = R._switch_arrays("NQ")
    k = [i for i in range(len(inst)) if inst[i] % 300 and pd.Timestamp(inst[i], unit="s").year >= 2026][-1]
    sw, step = int(inst[k]), float(off[k])
    t = sw // 300 * 300 + np.arange(-60, 60) * 300
    old = 26500.0 + np.round(np.sin(np.arange(121) / 5.0) * 160) / 4
    o = old[:-1] + np.where(t >= sw, step, 0.0)
    c = old[1:] + np.where(t + 300 > sw, step, 0.0)
    idx = pd.DatetimeIndex(pd.to_datetime(t, unit="s", utc=True)).tz_convert("America/New_York")
    arr = dict(open=o, high=np.maximum(o, c) + 1, low=np.minimum(o, c) - 1, close=c, volume=np.ones(120),
               day_id=np.zeros(120, dtype=int), index=idx,
               meta=dict(instrument="NQ", source="db_noadj_eth", timeframe="5m", name="two contracts"))
    p = tmp_path / "HOLD_1_0.py"
    p.write_text(HOLD, encoding="utf-8")
    for a in (57, 58, 59, 60, 61, 62):                         # bar 60 holds the switch
        r = ae.run_backtest(str(p), arrays=arr, params={"a": a, "side": side}, cost_pts=0.0, return_trades=True)
        assert r["_meta"]["roll_stamp"]["signal_method"] == "ratio"
        assert r["trades"][0][2] == pytest.approx(side * (old[a + 2] - old[a]), abs=TOL), a


FLAT = textwrap.dedent('''
    STRATEGY_NAME = "percent file whose flat stop depends on the price level"
    def run_backtest(open_, high, low, close, return_trades=False, flat=0.0, pct=0.00043, **kw):
        t = []
        for a in range(0, len(close) - 77, 78):
            width = high[a] - low[a]
            if width / close[a] > pct and (not flat or width < flat):          # percent logic, plus points when flat is set
                t.append((a, a + 77, float(close[a + 77] - close[a]), 1, float(close[a])))
        r = dict(total_pnl=sum(q[2] for q in t), num_trades=len(t), win_rate=0.0, profit_factor=1.0, max_drawdown=0.0)
        if return_trades:
            r["trades"] = t
        return r
''')


def test_the_stop_tool_asks_with_the_runs_own_settings(tmp_path):
    """#405 / #505: with their flat stop the file runs on raw prices, with empty settings on ratio prices."""
    from augur_engine.strategies import load_strategy
    p = tmp_path / "FLATSTOP_1_0.py"
    p.write_text(FLAT, encoding="utf-8")
    mod, arr, own = load_strategy(str(p)), _arrays("db_noadj_rth"), {"flat": 2.5}
    T.fresh_plans()
    assert T.stop_basis(mod, arr)["method"] == "ratio"               # folds: the walk-forward asks with empty settings
    assert T.stop_basis(mod, arr, params=own)["method"] == "ratio"   # one answer per file, market and window ...
    T.fresh_plans()
    assert T.stop_basis(mod, arr, params=own)["method"] == "raw"     # ... so each run starts clean, with its own
    assert T.stop_basis(mod, arr)["method"] == "raw"


def test_a_new_run_does_not_inherit_the_last_answer(tmp_path):
    R._CLASS_CACHE["left by another run"] = {"shift": 0.0, "scale": 1.0, "trades": 3}
    T.fresh_plans()
    assert not R._CLASS_CACHE
