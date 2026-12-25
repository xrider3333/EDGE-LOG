"""An open trade valued every day must not count the contract switch it is held over (12-24, book runs #513 to #515:
TTIBS on the raw NQ tape, 40 trades held over a switch). The same for how far a trade ran for and against it (2B / 2C).

The engine takes the step out of the trade's points; the daily value read the raw close and kept it until the exit day.
The yardstick is not the engine: the tape holds two contracts, and the true daily value is the move of ONE of them."""
import os
import sys
import textwrap

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT]

import augur_engine.book as B  # noqa: E402
import augur_engine.book_sizing as BS  # noqa: E402
from augur_engine import rolls as R  # noqa: E402

TF, BARS = 300, 288 * 8                                         # eight days of 5-minute bars, the switch in the middle
STRAT = textwrap.dedent('''
    STRATEGY_NAME = "one trade from bar A to bar B"
    ROLL_SIGNAL = "%s"
    def run_backtest(open_, high, low, close, return_trades=False, a=0, b=0, side=1, **kw):
        n = len(close)
        t = [(k, m, side * float(close[m] - open_[k]), side, float(open_[k]))
             for k, m in ([(a, b)] if n > b else [(j, j + 1) for j in range(5, n - 2, 40)])]
        r = dict(total_pnl=sum(x[2] for x in t), num_trades=len(t), win_rate=0.0, profit_factor=1.0, max_drawdown=0.0)
        if return_trades:
            r["trades"] = t
        return r
''')


def _tape(source):
    inst, off, _ = R._switch_arrays("NQ")
    k = [i for i in range(len(inst)) if inst[i] % 300 and abs(off[i]) > 50
         and pd.Timestamp(inst[i], unit="s").year >= 2026][-1]
    sw, step = int(inst[k]), float(off[k])
    t = sw // TF * TF + (np.arange(BARS) - BARS // 2) * TF
    one = 26500.0 + np.round(np.cumsum(np.random.default_rng(3).normal(0, 6, BARS + 1)) * 4) / 4     # the old contract
    raw = source == "db_noadj_eth"
    o = one[:-1] + (np.where(t >= sw, step, 0.0) if raw else 0.0)
    c = one[1:] + (np.where(t + TF > sw, step, 0.0) if raw else 0.0)
    idx = pd.DatetimeIndex(pd.to_datetime(t, unit="s", utc=True)).tz_convert("America/New_York")
    return dict(open=o, high=np.maximum(o, c) + 1, low=np.minimum(o, c) - 1, close=c, volume=np.ones(BARS),
                day_id=np.arange(BARS) // 288, index=idx,
                meta=dict(instrument="NQ", source=source, timeframe="5m", name="two contracts")), one, step


def _leg(monkeypatch, tmp_path, a, b, side, signal="difference", source="db_noadj_eth", keep=False):
    p = tmp_path / ("HOLDDAYS_%s_1_0.py" % signal)
    p.write_text(STRAT % signal, encoding="utf-8")
    arr, one, step = _tape(source)
    monkeypatch.setattr(B, "find_master", lambda *x, **k: {"id": 1})
    monkeypatch.setattr(B, "load_master_arrays", lambda *x, **k: arr)
    out, info = B._leg_trades(dict(strategy=str(p), instrument="NQ", timeframe="5m", session="eth", source=source,
                                   params=dict(a=a, b=b, side=side), weight=1.0, cost_pts=0.0), None, None, keep_state=keep)
    return out, info, arr, one, step


def _true_days(arr, one, a, b, side, mult):
    """{day: dollars} of one contract, marked at each book day's last close, the rest on the exit day."""
    days = np.asarray(arr["index"], dtype="datetime64[D]")
    want, prev = {}, 0.0
    for d in np.unique(days[a:b + 1]):
        k = min(int(np.flatnonzero(days == d)[-1]), b)
        now = side * (one[k + 1] - one[a]) * mult
        want[d], prev = now - prev, now
    return want


@pytest.mark.parametrize("signal", ["difference", "ratio"])
@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("a, b", [(BARS // 2 - 700, BARS // 2 + 800),            # held over the switch
                                  (BARS // 2, BARS // 2 + 800),                  # entered on the bar it falls in
                                  (BARS // 2 - 700, BARS // 2),                  # closed on that bar
                                  (BARS // 2 + 1, BARS // 2 + 800),              # after it
                                  (BARS // 2 - 900, BARS // 2 - 100)])           # before it
def test_the_daily_value_is_the_move_of_one_contract(monkeypatch, tmp_path, signal, side, a, b):
    out, info, arr, one, step = _leg(monkeypatch, tmp_path, a, b, side, signal)
    assert info["roll_stamp"]["signal_method"] == signal and info["mtm_marked"] == 1 and step > 50
    want, got = _true_days(arr, one, a, b, side, info["mult"]), {}
    for d, v in info["_mtm_day"]:
        got[d] = got.get(d, 0.0) + v
    assert set(got) == set(want)
    for d in want:                                              # ratio prices are exact up to step x move / price
        assert got[d] == pytest.approx(want[d], abs=3.0 * info["mult"]), d
    assert sum(got.values()) == pytest.approx(sum(p for _, p in out), abs=0.01)          # the money never moves


def test_a_resized_leg_uses_the_same_values(monkeypatch, tmp_path):
    """Volatility sizing reads the daily values to size later trades: a step in them would change real sizes."""
    a, b = BARS // 2 - 700, BARS // 2 + 800
    _out, info, arr, one, _step = _leg(monkeypatch, tmp_path, a, b, 1, keep=True)
    _o, _s, mtm, _f = BS.resize(info["_state"], lambda t: 2.0)
    assert [v / 2 for _d, v in mtm] == pytest.approx([v for _d, v in info["_mtm_day"]])
    want = _true_days(arr, one, a, b, 1, info["mult"] * 2)
    for d, v in mtm:
        assert v == pytest.approx(want[d], abs=0.01), d


def test_the_raw_close_stays_in_the_state(monkeypatch, tmp_path):
    """tools/book_asif_series.py reads state['close'] as RAW prices for its ratio factors."""
    _o, info, arr, _one, _s = _leg(monkeypatch, tmp_path, 500, 1500, 1, keep=True)
    assert np.array_equal(info["_state"]["close"], arr["close"])


def test_an_adjusted_master_is_left_alone(monkeypatch, tmp_path):
    a, b = BARS // 2 - 700, BARS // 2 + 800
    monkeypatch.setattr(R, "label_check", lambda *x, **k: dict(adjusted_like=0, raw_like=0, eligible=0))
    _o, info, arr, one, _s = _leg(monkeypatch, tmp_path, a, b, 1, source="db_adj_eth", keep=True)
    assert info["_state"]["roll_shift"] is None
    want = _true_days(arr, one, a, b, 1, info["mult"])
    for d, v in info["_mtm_day"]:
        assert v == pytest.approx(want[d], abs=0.01), d


def test_stocks_and_raw_plans_have_no_shift():
    idx = pd.date_range("2026-01-05 09:30", periods=10, freq="5min", tz="America/New_York")
    assert R.steps_ahead({"index": idx, "meta": {"instrument": "QQQ", "source": "alpaca_split_rth"}}, {"signal_method": "ratio"}) is None
    assert R.steps_ahead({"index": idx, "meta": {"instrument": "NQ", "source": "db_noadj_rth"}}, {"signal_method": "raw"}) is None
    assert R.steps_ahead({"index": idx, "meta": {"instrument": "NQ", "source": "db_noadj_rth"}}) is None
    assert R.steps_ahead({"index": idx, "meta": {"instrument": "NQ", "source": "db_adj_rth"}}, {"signal_method": "difference"}) is None


@pytest.mark.parametrize("signal", ["difference", "ratio"])
@pytest.mark.parametrize("side", [1, -1])
@pytest.mark.parametrize("a, b", [(BARS // 2 - 700, BARS // 2 + 800), (BARS // 2, BARS // 2 + 800),
                                  (BARS // 2 + 1, BARS // 2 + 800), (BARS // 2 - 900, BARS // 2 - 100)])
@pytest.mark.parametrize("planned", [True, False])
def test_the_best_and_worst_move_are_those_of_one_contract(tmp_path, signal, side, a, b, planned):
    """`planned`: the search and the folds hold arrays the plan adjusted, validate's lockbox plain master arrays."""
    from augur_engine.analytics import mae_mfe
    from augur_engine.engine import run_backtest
    from augur_engine.strategies import load_strategy
    p = tmp_path / ("HOLDMOVE_%s_1_0.py" % signal)
    p.write_text(STRAT % signal, encoding="utf-8")
    arr, one, _step = _tape("db_noadj_eth")
    q = dict(a=a, b=b, side=side)
    r = run_backtest(str(p), arrays=arr, params=q, cost_pts=0.0, return_trades=True)
    if planned:
        h, lo, st = R.trade_prices(R.apply_plan(arr, R.plan_for(load_strategy(str(p)), arr, str(p), q)))
    else:
        h, lo, st = R.trade_prices(arr, r["_meta"]["roll_stamp"])
    got = mae_mfe(r["trades"], h, lo, steps=st)
    wick = np.ones(BARS)
    wick[BARS // 2] = 0.0                                       # the bar the switch falls in has no wick to trust
    hi = (np.maximum(one[:-1], one[1:]) + wick)[a:b + 1].max() - one[a]
    low = (np.minimum(one[:-1], one[1:]) - wick)[a:b + 1].min() - one[a]
    want = (low, hi) if side == 1 else (-hi, -low)
    assert (got["mae"][0], got["mfe"][0]) == pytest.approx(want, abs=3.0)


@pytest.mark.parametrize("side", [1, -1])
def test_the_exit_price_beside_a_real_fill_is_the_new_contracts(monkeypatch, tmp_path, side):
    """reconcile.py puts the engine's trades beside a platform's fills: the exit fill is on the contract held by then."""
    import augur_engine.data as D
    from augur_engine.reconcile import edgelog_blotter
    p = tmp_path / "HOLDFILL_1_0.py"
    p.write_text(STRAT % "difference", encoding="utf-8")
    arr, _one, step = _tape("db_noadj_eth")
    a, b = BARS // 2 - 700, BARS // 2 + 800
    monkeypatch.setattr(D, "find_master", lambda *x, **k: {"id": 1, "filename": "x.csv"})
    monkeypatch.setattr(D, "load_master_arrays", lambda *x, **k: arr)
    tr, _m = edgelog_blotter(str(p), "NQ", "5m", "eth", dict(a=a, b=b, side=side))
    assert tr[0].entry_px == arr["open"][a] and tr[0].exit_px == pytest.approx(arr["close"][b], abs=0.01) and step > 50
