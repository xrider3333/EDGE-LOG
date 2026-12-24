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
    def __init__(self, monkeypatch, switches, seed=5, tf=TF):
        rng = np.random.default_rng(seed)
        self.tf, self.t = tf, T0 + np.arange(N) * tf
        path = np.r_[26500.0, 26500.0 + np.cumsum(np.round(rng.normal(0, 12, 2 * N) * 4) / 4)]
        self.o, self.c = path[0:2 * N:2], path[1:2 * N + 1:2]          # the FIRST contract, never switched
        inst = np.array([s for s, _ in switches], dtype="int64")
        off = np.array([x for _, x in switches], dtype="float64")
        self.inst, self.off = inst, off
        monkeypatch.setattr(R, "_switch_arrays", lambda root, table_dir=None: (inst, off, np.zeros(len(inst), bool)))
        O = self.o + np.array([off[inst <= x].sum() for x in self.t])         # what the raw file shows
        C = self.c + np.array([off[inst < x + tf].sum() for x in self.t])
        self.ao, _h, _l, self.ac, m = R.ratio_adjust(self.t, O, np.maximum(O, C) + 3, np.minimum(O, C) - 3, C, "NQ", tf)
        self.plan = dict(adjust=True, method="ratio", times=self.t, tf=tf, root="NQ", kc=m["kc"], sc=None,
                         close_ref=self.ac)

    def points(self, ei, xi, side, at="oc", width=6, size=None, offset=0):
        """-> (what reprice_result books, what one contract really moved), cost taken off both"""
        E = (self.ao if at[0] == "o" else self.ac)[ei]
        X = (self.ao if at[1] == "o" else self.ac)[xi]
        true = side * ((self.o if at[1] == "o" else self.c)[xi] - (self.o if at[0] == "o" else self.c)[ei])
        s = size or 1.0
        row = (ei - offset, xi - offset, s * side * (X - E) - s * COST, side, E, X)[:width]
        res = {"trades": [row], "num_trades": 1, "total_pnl": row[2]}
        if size:
            res.update(trade_sizes=[s], size_cost_pts=COST)
        got = R.reprice_result(res, self.plan, offset)["trades"][0]
        if width >= 5:                                             # the entry comes back in the contract of its bar's END
            end = sum(x for q, x in zip(self.inst, self.off) if q < self.t[ei] + self.tf)
            assert got[4] == pytest.approx((self.o if at[0] == "o" else self.c)[ei] + end, abs=4.0)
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


@pytest.mark.parametrize("tf", [60, 900, 1800])
@pytest.mark.parametrize("offset", [0, 5])
def test_other_bar_sizes_and_a_walk_forward_slice(monkeypatch, tf, offset):
    """One switch one second into bar 10, one on the start of bar 14; bars counted from the slice's first bar."""
    w = World(monkeypatch, [(T0 + BAR * tf + 1, STEP), (T0 + 14 * tf, -190.5)], tf=tf)
    for ei, xi, side, at in itertools.product(range(5, N), range(5, N), (1, -1), ("oc", "oo", "cc", "co")):
        if xi > ei or (xi == ei and at == "oc"):
            got, true = w.points(ei, xi, side, at, offset=offset)
            assert got[2] == pytest.approx(true, abs=TOL), (ei, xi, side, at)


def test_a_stop_on_the_switch_bar_is_put_back_with_that_bars_factor(monkeypatch):
    w = World(monkeypatch, [(IN_BAR[0], STEP), (T0 + 14 * TF, -190.5)])
    k = float(w.plan["kc"][BAR])
    assert abs(k - 1.0) > 0.005
    e = float(w.ao[BAR])
    got = R.reprice_result({"trades": [(BAR, BAR, -400.0 * k, 1, e, e - 400.0 * k)]}, w.plan)["trades"][0]
    assert got[2] == pytest.approx(-400.0, abs=0.01)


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


def test_a_fourth_field_that_is_not_a_side_multiplies_nothing(monkeypatch):
    """(entry bar, exit bar, points, ENTRY PRICE), as CBUQ_2_0 keeps it inside: +30 points stay about +30, not -2504."""
    w = World(monkeypatch, [(T0 + BAR * TF, STEP)])
    row, true = w.points(BAR - 3, BAR + 3, 1, "cc", 4)
    pts = 30.0 * float(w.plan["kc"][BAR - 3])
    out = R.reprice_result({"trades": [(BAR - 3, BAR + 3, pts, 26500.0)]}, w.plan)["trades"][0]
    assert out[2] == pytest.approx(30.0, abs=0.01) and out[3] == 26500.0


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


def _switch_day(sign=1):
    """A day of 5-minute NQ bars around a committed switch that falls inside bar 60 -> (arrays, 60, the step)."""
    inst, off, _ = R._switch_arrays("NQ")
    k = [i for i in range(len(inst)) if inst[i] % 300 and abs(off[i]) > 50 and pd.Timestamp(inst[i], unit="s").year >= 2026][-1]
    sw, step = int(inst[k]), float(off[k])
    t = sw // 300 * 300 + np.arange(-60, 60) * 300
    old = 26500.0 + sign * np.round(np.sin(np.arange(121) / 5.0) * 160) / 4
    o = old[:-1] + np.where(t >= sw, step, 0.0)
    c = old[1:] + np.where(t + 300 > sw, step, 0.0)
    idx = pd.DatetimeIndex(pd.to_datetime(t, unit="s", utc=True)).tz_convert("America/New_York")
    return dict(open=o, high=np.maximum(o, c) + 1, low=np.minimum(o, c) - 1, close=c, volume=np.ones(120),
                day_id=np.zeros(120, dtype=int), index=idx, one_contract=old,
                meta=dict(instrument="NQ", source="db_noadj_eth", timeframe="5m", name="two contracts")), 60, step


@pytest.mark.parametrize("side", [1, -1])
def test_through_the_engine_on_a_real_switch(tmp_path, side):
    import augur_engine as ae
    arr, _bar, _step = _switch_day()
    old = arr.pop("one_contract")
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


@pytest.mark.parametrize("source", ["db_noadj_rth", "db_noadj_eth", "db_adj_rth", "db_fadj_eth"])
@pytest.mark.parametrize("signal", ["ratio", "difference", "raw"])
def test_the_engine_stamp_and_the_stop_tool_agree(tmp_path, source, signal):
    """On an adjusted master the engine stamps 'difference' while the stop tool says 'raw': the same prices, no refusal."""
    import augur_engine as ae
    from augur_engine.strategies import load_strategy
    adjusted = source.startswith(("db_adj", "db_fadj"))
    if adjusted and signal != "difference":
        pytest.skip("the engine refuses a percent file on a difference-adjusted master")
    p = tmp_path / "HOLD_1_0.py"
    p.write_text(HOLD.replace('ROLL_SIGNAL = "ratio"', 'ROLL_SIGNAL = "%s"' % signal), encoding="utf-8")
    arr = _arrays(source)
    T.fresh_plans()
    r = ae.run_backtest(str(p), arrays=arr, params={"a": 5}, cost_pts=0.0, return_trades=True)
    stamp = r["_meta"]["roll_stamp"]
    basis = T.stop_basis(load_strategy(str(p)), arr, params={"a": 5})
    assert stamp["signal_method"] == signal and basis["method"] == ("raw" if adjusted else signal)
    assert T.same_prices(stamp, basis) is None
    wrong = "raw" if basis["method"] != "raw" else "ratio"
    assert "ran on" in T.same_prices(stamp, dict(basis, method=wrong))


def test_no_stamp_and_an_unread_plan(tmp_path):
    assert T.same_prices(None, {"method": "raw"}) is None                       # stocks, crypto, engines before 2026-10-08
    assert T.same_prices({"signal_method": "raw"}, {"method": "raw (plan not read: X)"}) is None
    assert T.same_prices({"signal_method": "ratio", "calendar": "ratio-adjusted signals"}, {"method": "raw (plan not read: X)"})


def test_a_sweep_with_workers_prices_rows_without_an_entry_price_alike(tmp_path):
    """The plan a worker process gets must hold the closes too, else it falls back to the rougher sum."""
    from augur_engine.optimize import run_grid
    p = tmp_path / "HOLD_1_0.py"
    p.write_text(HOLD.replace("(k, k + 1, side * float(close[k + 1] - open_[k]), side, float(open_[k]))",
                              "(k, n - 3, side * float(close[n - 3] - close[k]), side)"), encoding="utf-8")
    arr = _arrays("db_noadj_rth")
    up = np.arange(len(arr["close"])) * 0.5                          # a real move, so that the rough sum shows
    arr.update({k: arr[k] + up for k in ("open", "high", "low", "close")})
    got = [run_grid(str(p), arrays=arr, grid={"a": [5, 6]}, min_trades=1, workers=w)["best"]["total_pnl"] for w in (1, 2)]
    assert got[0] == got[1]
    sw = R.epoch_seconds([pd.Timestamp("2016-03-10 19:00", tz="US/Eastern")])[0]
    step = arr["close"][R.epoch_seconds(arr["index"]) > sw][0] - arr["close"][R.epoch_seconds(arr["index"]) <= sw][-1] - 0.51
    assert got[0] == pytest.approx(arr["close"][-3] - arr["close"][5] - step, abs=0.05)


STOPS = textwrap.dedent('''
    STRATEGY_NAME = "one trade a session, with its stop"
    %s
    def run_backtest(open_, high, low, close, return_trades=False, return_levels=False, flat=0.0, pct=0.00043, dist=0.0, **kw):
        t, lv = [], []
        for a in range(0, len(close) - 77, 78):
            width = high[a] - low[a]
            if width / close[a] > pct and (not flat or width < flat):
                e = float(close[a])
                t.append((a, a + 77, float(close[a + 77] - close[a]), 1, e))
                lv.append(dict(entry_bar=a, entry=e, stop=e - (dist or 0.002 * e)))
        r = dict(total_pnl=sum(q[2] for q in t), num_trades=len(t), win_rate=0.0, profit_factor=1.0, max_drawdown=0.0)
        if return_trades:
            r["trades"] = t
        if return_levels:
            r["levels"], r["trade_sizes"] = lv, [1.5] * len(t)
        return r
''')


def _lockbox(monkeypatch, path, source, params):
    """run_is_series.build_lb on the real engine and a made-up tape; only the file look-ups are replaced."""
    import augur_engine.data as D
    import augur_engine.engine as E
    import augur_engine.strategies as ST
    from tools import backfill_wf_oos as B, run_is_series as S
    real, mod = E.run_backtest, ST.load_strategy(str(path))
    monkeypatch.setattr(D, "find_master", lambda *a: {"filename": "X.csv"})
    monkeypatch.setattr(D, "load_master_arrays", lambda *a, **k: _arrays(source))
    monkeypatch.setattr(E, "run_backtest", lambda strategy, params=None, cost_pts=0.0, **k: real(
        str(path), arrays=_arrays(source), params=params, cost_pts=cost_pts, return_trades=True))
    monkeypatch.setattr(ST, "load_strategy", lambda name: mod)
    monkeypatch.setattr(B, "rebuild_plan", lambda doc: ({"strategy": str(path), "instrument": "NQ", "timeframe": "5m",
                                                         "session": "rth", "source": source, "cost_pts": 0.0,
                                                         "date_from": "2016-02-29", "date_to": "2016-03-18"}, None))
    monkeypatch.setattr(S.T, "candidate_tapes", lambda master, explicit=None: [("today", "X.csv")])
    first = R.epoch_seconds([pd.Timestamp("2016-03-08", tz="US/Eastern")])[0]
    tape = _arrays(source)
    T.fresh_plans()
    full = real(str(path), arrays=tape, params=params, cost_pts=0.0, return_trades=True)
    lb = [t for t in full["trades"] if R.epoch_seconds(tape["index"])[t[0]] >= first]
    doc = {"id": 1, "date_to": "2016-03-18", "multiplier": 20.0, "best_params": params,
           "validate": {"windows": {"optimize": ["2016-02-29", "2016-03-07"], "lockbox": ["2016-03-08", "2016-03-18"]},
                        "gate_bakeoff": {"lockbox_from": "2016-03-08", "ungated_lockbox": {
                            "num_trades": len(lb), "total_pnl": sum(t[2] for t in lb)}}}}
    # window_g: the list starts the day AFTER lockbox_from
    return S, doc, [t for t in lb if tape["index"][t[0]].date() > pd.Timestamp("2016-03-08").date()]


@pytest.mark.parametrize("source,signal,dist", [("db_noadj_rth", "ratio", 0.0), ("db_noadj_rth", "difference", 12.0),
                                                ("db_adj_rth", "difference", 12.0), ("db_fadj_rth", "difference", 12.0)])
def test_the_lockbox_list_keeps_its_stops(tmp_path, monkeypatch, source, signal, dist):
    p = tmp_path / "STOPS_1_0.py"
    p.write_text(STOPS % ('ROLL_SIGNAL = "%s"' % signal), encoding="utf-8")
    S, doc, lb = _lockbox(monkeypatch, p, source, {"dist": dist, "pct": 0.0})
    got = S.build_lb(doc, lambda *a: None)["trades"]
    assert len(got["r"]) == len(lb) > 5
    assert got["r"] == pytest.approx([dist or 0.002 * t[4] for t in lb], abs=1e-6)
    assert set(got["z"]) == {1.5}


def test_the_lockbox_list_does_not_take_over_an_earlier_runs_prices(tmp_path, monkeypatch):
    """#405 / #505: the same file ran before in this process with other settings and left 'ratio' behind."""
    p = tmp_path / "STOPS_1_0.py"
    p.write_text(STOPS % "", encoding="utf-8")
    own = {"flat": 2.5}
    S, doc, lb = _lockbox(monkeypatch, p, "db_noadj_rth", own)
    from augur_engine.strategies import load_strategy
    T.fresh_plans()
    assert T.stop_basis(load_strategy(str(p)), _arrays("db_noadj_rth"))["method"] == "ratio"        # the other run
    got = S.build_lb(doc, lambda *a: None)["trades"]
    assert got["r"] == pytest.approx([0.002 * t[4] for t in lb], abs=1e-6)
    assert T.stop_basis(load_strategy(str(p)), _arrays("db_noadj_rth"), params=own)["method"] == "raw"


def test_a_stop_ties_when_the_trade_enters_at_the_open_of_the_switch_bar(tmp_path):
    from augur_engine.strategies import load_strategy
    p = tmp_path / "HOLD_1_0.py"
    p.write_text(HOLD, encoding="utf-8")
    arr, a, _step = _switch_day(-1)                                            # the price falls inside that bar
    raw_open = float(arr["open"][a])
    T.fresh_plans()
    basis = T.stop_basis(load_strategy(str(p)), arr, params={"a": a})
    entry = raw_open + _step                                                    # as reprice_result hands it back
    assert entry > arr["high"][a] + T.BAR_TOL
    k = float(basis["k"][a])
    row = dict(entry=entry * k, stop=(entry - 40.0) * k, risk=40.0 * k)
    risks, untied = T.real_risks([row], [(a, a + 3, 0.0, 1, entry)], [40.0 * k], basis)
    assert untied == 0 and risks[0] == pytest.approx(40.0, abs=1e-6)


def test_a_new_run_does_not_inherit_the_last_answer(tmp_path):
    R._CLASS_CACHE["left by another run"] = {"shift": 0.0, "scale": 1.0, "trades": 3}
    T.fresh_plans()
    assert not R._CLASS_CACHE


def test_a_result_stored_before_the_fix_does_not_answer(tmp_path):
    """The key of a stored trial on an unadjusted futures file carries v5, so a v4 row is never found."""
    from augur_engine import trial_cache as TC
    p = tmp_path / "HOLD_1_0.py"
    p.write_text(HOLD, encoding="utf-8")
    from augur_engine.strategies import load_strategy
    ctx = TC.build_ctx(load_strategy(str(p)), dict(_arrays("db_noadj_rth"), fingerprint="x"))
    assert ctx["roll_guard"].startswith("v5|")
    assert TC.make_key(ctx, {}, 0, 10) != TC.make_key(dict(ctx, roll_guard="v4" + ctx["roll_guard"][2:]), {}, 0, 10)
