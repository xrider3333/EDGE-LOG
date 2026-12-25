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
    assert T.stop_basis(mod, arr, params=own)["method"] == "raw"     # its own settings, whatever was asked before


@pytest.mark.parametrize("first, then", [({}, {"flat": 2.5}), ({"flat": 2.5}, {})])
def test_the_method_belongs_to_the_settings_not_to_who_asked_first(tmp_path, first, then):
    """The engine itself, with nothing cleared in between: one process runs many jobs, and the answer for a run must not
    depend on the job before it."""
    from augur_engine.strategies import load_strategy
    p = tmp_path / "FLATSTOP_2_0.py"
    p.write_text(FLAT, encoding="utf-8")
    mod, arr = load_strategy(str(p)), _arrays("db_noadj_rth")
    want = lambda q: "raw" if q.get("flat") else "ratio"
    R._CLASS_CACHE.clear()
    for q in (first, then, first):
        assert R.plan_for(mod, arr, str(p), q)["method"] == want(q)


def test_the_same_question_is_answered_from_memory(tmp_path):
    """Same settings in another order or as a numpy number: no second test. And running the file does
    not change the hash of its code (it did: marshal marks an object once more when somebody else holds it)."""
    from augur_engine.strategies import load_strategy
    p = tmp_path / "FLATSTOP_3_0.py"
    p.write_text(FLAT, encoding="utf-8")
    mod, arr = load_strategy(str(p)), _arrays("db_noadj_rth")
    R._CLASS_CACHE.clear()
    sha = R._module_code_sha(mod)
    a = R.plan_for(mod, arr, str(p), {"flat": 2.5, "pct": 0.00043})["tests"]
    held = [mod.run_backtest.__code__, mod.run_backtest.__code__.co_consts, mod.run_backtest.__code__.co_names]
    for q in ({"pct": 0.00043, "flat": 2.5}, {"pct": 0.00043, "flat": np.float64(2.5)},
              {"flat": 2.5, "pct": 0.00043, "roll_treatment": "auto", "return_levels": True}):
        assert R.plan_for(mod, arr, str(p), q)["tests"] is a
    assert R._module_code_sha(mod) == sha and len(R._CLASS_CACHE) == 1 and held


def test_a_repaired_price_file_gets_its_own_answer(tmp_path):
    """Same first bar, last bar and bar count, other prices: the new arrays are tested themselves, and a job that still
    holds the old ones keeps the old answer, whoever asks first."""
    from augur_engine.strategies import load_strategy
    p = tmp_path / "FLATSTOP_5_0.py"
    p.write_text(FLAT, encoding="utf-8")
    mod, q = load_strategy(str(p)), {"flat": 2.5}
    old = dict(_arrays("db_noadj_rth"), fingerprint="before")
    new = dict(old, fingerprint="after", **{k: old[k] * 0.5 for k in ("open", "high", "low", "close")})
    for tapes in ((old, new, old), (new, old, new)):
        R._CLASS_CACHE.clear()
        plans = [R.plan_for(mod, a, str(p), q) for a in tapes]
        assert [x["method"] for x in plans] == ["raw" if a is old else "ratio" for a in tapes]
        assert plans[2]["tests"] is plans[0]["tests"] and len(R._CLASS_CACHE) == 2


def test_a_long_array_setting_counts_with_all_its_values():
    """repr shortens an array of more than 1,000 values: two that differ in the middle must not share an answer."""
    a = np.arange(5000.0)
    b = a.copy()
    b[2000] += 1
    key = lambda v: R._settings_key({"levels": v})
    assert key(a) != key(b) and key(a) == key(a.copy())
    assert key(pd.Series(a)) != key(pd.Series(b)) and key(np.array(["a", None], dtype=object)) != key(np.array(["b", None], dtype=object))
    assert key([a]) != key([b]) and key({"up": a}) != key({"up": b}) and key((1, [a])) == key((1, [a.copy()]))
    day = pd.date_range("2024-01-01", periods=5000)
    assert key(pd.Series(a, day)) != key(pd.Series(a, day + pd.Timedelta(days=366)))
    assert key(pd.DataFrame({"x": a})) != key(pd.DataFrame({"y": a})) and key(pd.DataFrame({"x": a})) == key(pd.DataFrame({"x": a}))
    assert R._settings_key({"x": np.int64(3), "y": {"b": 1, "a": 2}}) == R._settings_key({"y": {"a": 2, "b": 1}, "x": 3})


def test_a_setting_given_as_none_is_not_a_setting_left_out(tmp_path):
    """The engine hands None on to the file, so a file whose default is something else runs another rule with it."""
    from augur_engine.strategies import load_strategy
    p = tmp_path / "FLATSTOP_7_0.py"
    p.write_text(FLAT.replace("flat=0.0", "flat=2.5"), encoding="utf-8")
    mod, arr = load_strategy(str(p)), _arrays("db_noadj_rth")
    for order in (({}, {"flat": None}), ({"flat": None}, {})):
        R._CLASS_CACHE.clear()
        assert [R.plan_for(mod, arr, str(p), q)["method"] for q in order] == ["ratio" if q else "raw" for q in order]


def _market(monkeypatch, arr):
    """Every loader of the engine hands out these arrays."""
    from api import blotter
    from augur_engine import ai, auto, data, engine, optimize
    for m in (ai, auto, data, engine, optimize, blotter):
        monkeypatch.setattr(m, "find_master", lambda *a, **k: dict(arr["meta"], id=None))
        monkeypatch.setattr(m, "load_master_arrays", lambda *a, **k: dict(arr))


@pytest.mark.parametrize("flats", [[0.0, 2.5], [2.5, 0.0]])
def test_a_grid_job_and_what_is_replayed_from_its_winner_read_the_same_prices(tmp_path, monkeypatch, flats):
    """Through process_job and _persist_run: the grid asks with its FIRST combination and another one wins. The curve, the
    roll stamp and the saved trade list must be those of the grid's own prices, not of what the winner alone would get. The
    file stays out after a gap of 0.1 pct: raw prices show the contract step as one, ratio prices do not (14 trades or 15)."""
    from unittest import mock
    from api import blotter as BL
    from api import runner as RN
    from augur_engine.strategies import load_strategy
    arr = _arrays("db_noadj_rth")
    p = tmp_path / "FLATSTOP_6_0.py"
    win = flats[1]                                             # the second combination wins: the others' trades lose a point each
    p.write_text(FLAT.replace("float(close[a + 77] - close[a])",
                              "float(close[a + 77] - close[a]) - (0.0 if flat == %r else 1e4)" % win)
                 .replace("> pct and", "> pct and (not a or abs(open_[a] / close[a - 1] - 1) < 0.001) and"), encoding="utf-8")
    _market(monkeypatch, arr)
    R._CLASS_CACHE.clear()
    mod = load_strategy(str(p))
    alone = {q: R.plan_for(mod, arr, str(p), {"flat": q, "pct": 0.00043})["method"] for q in flats}
    assert alone == {0.0: "ratio", 2.5: "raw"}
    job = dict(type="grid", strategy=str(p), instrument="NQ", timeframe=arr["meta"]["timeframe"], session="rth",
               grid={"flat": flats, "pct": [0.00043]}, cost_pts=0.5, min_trades=1, mult=20, dsr=False, mc_sims=0,
               regime=False, neighbors=False, ensemble=False, context=False)
    out = RN.process_job(job)
    res = out["result"]
    assert res["best_params"]["flat"] == win and res["method_params"] == {"flat": flats[0], "pct": 0.00043}
    assert res["best"]["num_trades"] == {"ratio": 15, "raw": 14}[alone[flats[0]]]
    q, saved, lists = RN.FirestoreQueue.__new__(RN.FirestoreQueue), [], []
    q.db = mock.MagicMock()                                                    # nothing is written anywhere
    monkeypatch.setattr(RN, "shrink_to_fit", lambda doc, **k: saved.append(doc) or doc)
    monkeypatch.setattr(BL, "write_csv", lambda rows, *a, **k: lists.append(rows))
    for name, val in (("_next_run_id", 7), ("_assign_family", ("X", 1)), ("_master_of", None), ("_data_fp_of", None)):
        monkeypatch.setattr(RN.FirestoreQueue, name, lambda *a, _v=val, **k: _v)
    said = []
    q._persist_run("nobody", job, dict(res, equity=None), log=said.append)
    doc, net = saved[0], res["best"]["total_pnl"]
    stamp = doc["roll_stamp"]
    assert ("ratio" if stamp.get("signal_method") == "ratio" else "raw") == alone[flats[0]], stamp
    assert _last(doc["equity"]) == pytest.approx(net, abs=0.1), said
    assert len(lists[0]) == res["best"]["num_trades"]
    assert sum(r["pnl_pts"] for r in lists[0]) == pytest.approx(net, abs=0.1)
    assert doc["method_params"] == res["method_params"] == T.method_settings(mod, arr, doc, doc["best_params"])


def _last(curve):
    c = curve
    while isinstance(c, dict):
        c = next(v for v in c.values() if isinstance(v, (list, dict)))
    return c[-1][1] if isinstance(c[-1], (list, tuple)) else c[-1]


def test_the_code_hash_is_the_same_in_a_new_process(tmp_path):
    import subprocess
    import sys
    p = tmp_path / "FLATSTOP_4_0.py"
    p.write_text(FLAT, encoding="utf-8")
    code = ("import sys; sys.path.insert(0, %r); from augur_engine import rolls as R; from augur_engine.strategies import "
            "load_strategy as L; m = L(%r); print(R._module_code_sha(m)); m.run_backtest([], [], [], []); "
            "c = m.run_backtest.__code__; held = [c, c.co_consts, c.co_names]; "       # held elsewhere: marshal marks it
            "print(R._module_code_sha(m))" % (ROOT, str(p)))
    out = [subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120).stdout.split()
           for _ in range(2)]
    assert [len(o) for o in out] == [2, 2] and len({h for o in out for h in o}) == 1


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


@pytest.mark.parametrize("older_engine", [False, True])
def test_the_lockbox_list_does_not_take_over_an_earlier_runs_prices(tmp_path, monkeypatch, older_engine):
    """#405 / #505: the same file ran before in this process with other settings and left 'ratio' behind."""
    p = tmp_path / "STOPS_1_0.py"
    p.write_text(STOPS % "", encoding="utf-8")
    own = {"flat": 2.5}
    S, doc, lb = _lockbox(monkeypatch, p, "db_noadj_rth", own)
    from augur_engine.strategies import load_strategy
    if older_engine:                                        # one answer per file, as before 12-24: the tool must clear it
        monkeypatch.setattr(R, "_settings_key", lambda params: "")
    T.fresh_plans()
    assert T.stop_basis(load_strategy(str(p)), _arrays("db_noadj_rth"))["method"] == "ratio"        # the other run
    got = S.build_lb(doc, lambda *a: None)["trades"]
    assert got["r"] == pytest.approx([0.002 * t[4] for t in lb], abs=1e-6)
    assert T.stop_basis(load_strategy(str(p)), _arrays("db_noadj_rth"), params=own)["method"] == "raw"


@pytest.mark.parametrize("stamp, method", [("ratio", "ratio"), ("raw", "raw"), (None, "raw"), ("difference", "raw")])
def test_the_lockbox_list_reads_the_prices_the_run_was_stamped_with(tmp_path, monkeypatch, stamp, method):
    """An Auto-Validate asks for its method with empty settings, so a run of this file is stamped 'ratio' although its own
    settings give 'raw'. The replay must follow the stamp; a stamp neither gives leaves the run's own settings."""
    p = tmp_path / "STOPS_1_0.py"
    p.write_text(STOPS % "", encoding="utf-8")
    S, doc, lb = _lockbox(monkeypatch, p, "db_noadj_rth", {"flat": 2.5})
    if stamp:
        doc["roll_stamp"] = {"signal_method": stamp}
    from augur_engine import engine as E
    seen, real, basis = [], E.run_backtest, []
    monkeypatch.setattr(E, "run_backtest", lambda *a, **k: (lambda r: (seen.append(r["_meta"]["roll_stamp"]["signal_method"]), r)[1])(real(*a, **k)))
    plain = S.T.stop_basis
    monkeypatch.setattr(S.T, "stop_basis", lambda *a, **k: (lambda b: (basis.append(b["method"]), b)[1])(plain(*a, **k)))
    got = S.build_lb(doc, lambda *a: None)["trades"]
    assert seen == [method] and basis == [method]
    assert got["r"] == pytest.approx([0.002 * t[4] for t in lb], abs=1e-6)


def test_a_run_whose_file_refuses_its_own_settings_is_still_replayed(tmp_path, monkeypatch):
    """The file declares 'ratio', its flat filter breaks that promise: asked with the run's own settings the roll guard
    refuses. The Auto-Validate asked with empty ones and ran, so its lockbox list must come back too."""
    p = tmp_path / "STOPS_1_0.py"
    p.write_text(STOPS % 'ROLL_SIGNAL = "ratio"', encoding="utf-8")
    own = {"flat": 2.5}
    from augur_engine.strategies import load_strategy
    with pytest.raises(R.RollGuardError):
        R.plan_for(load_strategy(str(p)), _arrays("db_noadj_rth"), str(p), own)
    with R.one_method():
        S, doc, lb = _lockbox(monkeypatch, p, "db_noadj_rth", own)
    doc["roll_stamp"] = {"signal_method": "ratio"}
    got = S.build_lb(doc, lambda *a: None)["trades"]
    assert len(got["r"]) == len(lb) > 5 and got["r"] == pytest.approx([0.002 * t[4] for t in lb], abs=1e-6)


@pytest.mark.parametrize("stamp, method", [("ratio", "ratio"), ("raw", "raw"), (None, "raw")])
def test_the_in_sample_list_reads_the_prices_the_run_was_stamped_with(tmp_path, monkeypatch, stamp, method):
    p = tmp_path / "STOPS_1_0.py"
    p.write_text(STOPS % "", encoding="utf-8")
    S, doc, _lb = _lockbox(monkeypatch, p, "db_noadj_rth", {"flat": 2.5})
    from augur_engine import engine as E
    real, seen, tape = E.run_backtest, [], _arrays("db_noadj_rth")
    split = R.epoch_seconds([pd.Timestamp("2016-03-04", tz="US/Eastern")])[0]
    before = [t for t in real(str(p), params={"flat": 2.5})["trades"] if R.epoch_seconds(tape["index"])[t[0]] < split]
    doc["validate"]["windows"]["wf_split"] = "2016-03-04"
    doc["validate"]["gate_bakeoff"]["ungated_is"] = {"num_trades": len(before), "total_pnl": sum(t[2] for t in before)}
    if stamp:
        doc["roll_stamp"] = {"signal_method": stamp}
    monkeypatch.setattr(E, "run_backtest", lambda *a, **k: (lambda r: (seen.append(r["_meta"]["roll_stamp"]["signal_method"]), r)[1])(real(*a, **k)))
    got = S.build_is(doc, lambda *a: None)
    assert got["n_trades"] == len(before) > 2 and got["arm"] == "cold" and seen == [method]


def test_the_saved_stamp_names_the_method_the_run_used(monkeypatch):
    """api/runner.py stamps a run from one backtest of its winner, and draws its curve from another: both asked the way the
    run itself asked."""
    from api import runner as RN
    from unittest import mock
    from api import blotter as BL
    seen, ran, q = [], [], RN.FirestoreQueue.__new__(RN.FirestoreQueue)
    monkeypatch.setattr(RN.ae, "run_backtest", lambda *a, **k: (seen.append(getattr(R._CTX, "method_params", None)),
                                                                ran.append(k.get("params")))[0])
    for kind in ("validate", "auto", "walkforward", "backtest"):
        q._roll_stamp_of({"type": kind, "strategy": "X_1_0.py"}, {"best_params": {"flat": 2.5}})
        q._winner_equity({"type": kind, "strategy": "X_1_0.py"}, {"flat": 2.5})
    assert seen == [{}] * 6 + [None] * 2
    del seen[:]
    for kind in ("ai_optimize", "ai_evolve", "grid"):                          # these bring back what they asked with
        q._roll_stamp_of({"type": kind, "strategy": "X_1_0.py"}, {"best_params": {"flat": 2.5}, "method_params": {"flat": 1.0}})
        q._winner_equity({"type": kind, "strategy": "X_1_0.py"}, {"flat": 2.5}, {"flat": 1.0})
    assert seen == [{"flat": 1.0}] * 6
    del seen[:]
    # the trade list saved beside the run, and a gate run, which carries its settings on the job and not on the result
    got = []
    monkeypatch.setattr(BL, "champion_blotter", lambda *a, **k: got.append(getattr(R._CTX, "method_params", None)) or 1 / 0)
    for name, val in (("_next_run_id", 7), ("_assign_family", ("X", 1)), ("_master_of", None), ("_run_window", ("a", "b", 1)),
                      ("_data_fp_of", None)):
        monkeypatch.setattr(RN.FirestoreQueue, name, lambda *a, _v=val, **k: _v)
    del seen[:], ran[:]
    q.db = mock.MagicMock()                                                    # nothing is written anywhere
    for kind in ("validate", "grid", "gate_validate"):
        job = {"type": kind, "strategy": "X_1_0.py", "instrument": "NQ", "params": {"flat": 2.5}}
        q._persist_run("nobody", job, {"best_params": {"flat": 2.5}, **({"method_params": {}} if kind == "grid" else {})}
                       if kind != "gate_validate" else {"gate_validate": {}}, log=lambda *_a: None)
    assert got == [{}, {}, None]
    assert seen == [{}, {}, {}, {}, None, None] and all(p == {"flat": 2.5} for p in ran)
    del ran[:]
    q._persist_run("nobody", dict(job, type="auto"), {"n_valid": 0}, log=lambda *_a: None)      # a search without a winner
    assert ran == [{}, {}]                                                      # borrows nothing from its job


def test_the_rows_of_an_overfit_check_share_one_method(monkeypatch):
    from tools import pbo_probe as PP
    seen, ask = [], lambda *a, **k: seen.append(getattr(R._CTX, "method_params", None)) or 1 / 0
    monkeypatch.setattr(PP, "run_backtest", ask)
    assert PP.month_rows([{"flat": 2.5}, {}], {}, [], "X_1_0.py", 0.0, "x") == []
    assert seen == [{}] * 2 and getattr(R._CTX, "method_params", None) is None


@pytest.mark.parametrize("kind", ["ai_optimize", "ai_evolve"])
def test_all_rounds_of_an_ai_job_read_the_prices_its_first_combination_asks_for(tmp_path, monkeypatch, kind):
    """Round 2 starts with a setting that would get another method, and the file's own default takes no trade at all, so
    empty settings would leave it untested. A file the model rewrites asks anew, with its own first combination."""
    from augur_engine import ai
    p = tmp_path / "FLATSTOP_8_0.py"
    code = FLAT.replace("pct=0.00043", "pct=0.5") + "DEFAULT_PARAMS = {'flat': {'default': 0.0}, 'pct': {'default': 0.5}}\n"
    p.write_text(code, encoding="utf-8")
    arr, real, seen = _arrays("db_noadj_rth"), R.plan_for, []
    _market(monkeypatch, arr)

    def spy(mod, arrays, name, params=None, *a, **k):
        plan = real(mod, arrays, name, params, *a, **k)
        seen.append((dict(R.asked_settings(params)), plan.get("method")))
        return plan
    monkeypatch.setattr(R, "plan_for", spy)
    monkeypatch.setattr(ai, "validate_strategy_code", lambda c: (ai.load_strategy(str(p)), None))
    edit = ', "code_edit": "%s"' % ("#" * 200) if kind == "ai_evolve" else ""
    replies = ['{"next_ranges": {"flat": [2.5]}}', '{"next_ranges": {"flat": [2.5], "pct": [0.00043]}%s}' % edit, '{"stop": true}']
    monkeypatch.setattr(ai, "call_llm", lambda *a, **k: (replies.pop(0), None))
    R._CLASS_CACHE.clear()
    kw = dict(save_dir=str(tmp_path)) if kind == "ai_evolve" else {}
    first = {"flat": 0.0, "pct": 0.00043}
    out = getattr(ai, kind)(str(p), instrument="NQ", grid={"flat": [0.0], "pct": [0.00043]}, n_rounds=3, min_trades=1, **kw)
    assert len(out["rounds"]) == 3 and not any(r.get("error") or r.get("code_error") for r in out["rounds"]), out["rounds"]
    assert out["method_params"] == first and getattr(R._CTX, "method_params", None) is None
    n = 6 if kind == "ai_optimize" else 4                                       # a grid and its out-of-sample run per round
    assert seen[:n] == [(first, "ratio")] * n
    assert seen[n:] == ([] if kind == "ai_optimize" else [({"flat": 2.5, "pct": 0.00043}, "raw")] * 2)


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
    """The key of a stored trial on an unadjusted futures file carries v5, so a v4 row is never found. A key built before
    planning (walk-forward folds) names no price method; it carries v6, because a v5 row could hold another run's."""
    from augur_engine import trial_cache as TC
    p = tmp_path / "HOLD_1_0.py"
    p.write_text(HOLD, encoding="utf-8")
    from augur_engine.strategies import load_strategy
    mod, arr = load_strategy(str(p)), dict(_arrays("db_noadj_rth"), fingerprint="x")
    planned = R.apply_plan(arr, R.plan_for(mod, arr, str(p), {"a": 5}))
    for tape, says in ((arr, "v6|unplanned|"), (dict(planned, fingerprint="x"), "v5|ratio-adjusted signals|")):
        ctx = TC.build_ctx(mod, tape)
        assert ctx["roll_guard"].startswith(says)
        older = "v%d%s" % (int(says[1]) - 1, ctx["roll_guard"][2:])
        assert TC.make_key(ctx, {}, 0, 10) != TC.make_key(dict(ctx, roll_guard=older), {}, 0, 10)
