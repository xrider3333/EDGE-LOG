"""Best and worst move of every trade in a saved run (2B / 2C: whole run, in-sample, walk-forward, lockbox) must not hold
the contract switch the trade was held over (12-24). Checked on what a whole Auto-Validate returns, not on the helper:
the first version of the fix was right in the helper and never reached the lockbox (a warm slice carries no roll stamp)
nor the folds of a worker process (it loads its own plain arrays).

The yardstick is not the engine: the tape holds nine contracts, and each true move is that of the ONE contract held."""
import os
import sys
import textwrap

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT]

from augur_engine import rolls as R  # noqa: E402
from augur_engine.engine import run_backtest  # noqa: E402

TF, EVERY, HOLD = 3600, 60, 40                                 # hourly bars; one trade every 60 hours, held 40
T = np.arange(int(pd.Timestamp("2024-08-01").timestamp()), int(pd.Timestamp("2026-10-01").timestamp()), TF)
IDX = pd.DatetimeIndex(pd.to_datetime(T, unit="s", utc=True)).tz_convert("US/Eastern")
_INST, _OFF, _ = R._switch_arrays("NQ")
_IN = (_INST > T[0]) & (_INST < T[-1])
SW, STEP = _INST[_IN], _OFF[_IN]
ONE = 26500.0 + np.round(np.cumsum(np.random.default_rng(9).normal(0, 6, len(T) + 1)) * 4) / 4       # one contract, no step
O = ONE[:-1] + np.array([STEP[SW <= t].sum() for t in T])                                            # what the file shows
C = ONE[1:] + np.array([STEP[SW < t + TF].sum() for t in T])
MASTER = {"id": 7, "filename": "NOADJ_NQ_60m_ETH.csv", "name": "nine contracts", "instrument": "NQ", "timeframe": "60m",
          "session": "eth", "source": "db_noadj_eth", "date_from": "2024-08-01", "date_to": "2026-09-30"}
SRC = textwrap.dedent('''
    import numpy as np
    STRATEGY_NAME = "one trade every 60 hours, held 40"
    ROLL_SIGNAL = "%s"
    DEFAULT_PARAMS = {"knob": {"type": "float", "min": 0.0, "max": 3.0, "step": 1.0, "default": 1.0}}
    def run_backtest(open_, high, low, close, index=None, knob=1.0, return_trades=False, **kw):
        s = np.asarray(index.tz_convert("UTC").tz_localize(None), dtype="datetime64[s]").astype("int64") // 3600
        t = [(int(a), int(a) + 40, (1 if (s[a] // 60) %% 2 else -1) * float(close[a + 40] - open_[a]),
              1 if (s[a] // 60) %% 2 else -1, float(open_[a])) for a in np.flatnonzero(s %% 60 == 0) if a + 40 < len(close)]
        p = np.array([x[2] for x in t]) if t else np.zeros(1)
        cum = np.cumsum(p)
        r = dict(total_pnl=float(p.sum()), num_trades=len(t), win_rate=float((p > 0).mean() * 100), profit_factor=1.1,
                 max_drawdown=float((cum - np.maximum.accumulate(cum)).min()), avg_pnl=float(p.mean()),
                 wins=int((p > 0).sum()), losses=int((p < 0).sum()))
        if return_trades:
            r["trades"] = t
        return r
''')


def _load(master=None, date_from=None, date_to=None, **k):
    m = np.ones(len(T), bool)
    if date_from:
        m &= IDX >= pd.Timestamp(date_from, tz="US/Eastern")
    if date_to:
        m &= IDX < pd.Timestamp(date_to, tz="US/Eastern") + pd.Timedelta(days=1)
    o, c, i = O[m], C[m], IDX[m]
    return dict(open=o, high=np.maximum(o, c) + 1, low=np.minimum(o, c) - 1, close=c, volume=np.ones(len(o)),
                day_id=pd.factorize(pd.Series(i).dt.date)[0].astype("int64"), index=i, meta=dict(MASTER))


def _true_moves():
    """{(worst, best)} of every trade this file can take, on one contract; and how many of them cross a switch."""
    out, crossing = [], 0
    for a in np.flatnonzero((T // TF) % EVERY == 0):
        b = a + HOLD
        if b >= len(T):
            continue
        side = 1 if (T[a] // TF // EVERY) % 2 else -1
        wick = np.array([0.0 if ((SW > t) & (SW < t + TF)).any() else 1.0 for t in T[a:b + 1]])   # no wick to trust there
        hi = (np.maximum(ONE[a:b + 1], ONE[a + 1:b + 2]) + wick).max() - ONE[a]
        lo = (np.minimum(ONE[a:b + 1], ONE[a + 1:b + 2]) - wick).min() - ONE[a]
        out.append((lo, hi) if side == 1 else (-hi, -lo))
        crossing += bool(((SW > T[a]) & (SW < T[b])).any())
    return np.array(out), crossing


def _all_true(got, tol):
    want, _n = _true_moves()
    pairs = np.array(list(zip(got["mae"], got["mfe"])))
    miss = [tuple(p) for p in pairs if np.abs(want - p).max(axis=1).min() > tol]
    return len(pairs), miss


@pytest.fixture
def tape(monkeypatch):
    import augur_engine.auto as A
    import augur_engine.data as D
    import augur_engine.engine as E
    import augur_engine.optimize as OP
    import augur_engine.validate as V
    for m in (V, A, E, OP, D):
        monkeypatch.setattr(m, "find_master", lambda *a, **k: dict(MASTER))
        monkeypatch.setattr(m, "load_master_arrays", _load)
    import augur_engine.context as CX
    monkeypatch.setattr(CX, "_fetch_one", lambda ticker: None)                 # no VIX or rates from the internet
    monkeypatch.setattr(R, "registry_check", lambda meta: (None, None))
    monkeypatch.setenv("AUGUR_RESUME", "0")


def _file(tmp_path, signal):
    p = tmp_path / ("EVERY60_%s_1_0.py" % signal)
    p.write_text(SRC % signal, encoding="utf-8")
    return str(p)


@pytest.mark.parametrize("signal, tol, warm", [("difference", 0.02, 20), ("ratio", 4.0, 20), ("difference", 0.02, 0)])
def test_every_stretch_of_a_saved_validate(tape, tmp_path, signal, tol, warm):
    """warm = 0: the lockbox runs cold and its stamp comes back with the result, not on the runner."""
    from augur_engine.validate import run_validate
    assert len(SW) >= 8 and abs(STEP).min() > 50 and _true_moves()[1] >= 4
    r = run_validate(_file(tmp_path, signal), instrument="NQ", timeframe="60m", session="eth", source="db_noadj_eth",
                     cost_pts=0.0, min_trades=1, n_trials=2, wf_folds=3, seed=1, lockbox_months=9, warm_days=warm,
                     compute_pills=False, auto_expand=False, workers=1)
    for k in ("mae_mfe", "mae_mfe_is", "mae_mfe_wf", "mae_mfe_lb"):
        n, miss = _all_true(r[k], tol)
        assert n > 20 and not miss, (k, n, miss[:3])


def test_a_grid_run(tape, tmp_path):
    from augur_engine.optimize import run_grid
    r = run_grid(_file(tmp_path, "difference"), instrument="NQ", timeframe="60m", session="eth", source="db_noadj_eth",
                 grid={"knob": [1.0]}, min_trades=1)
    n, miss = _all_true(r["mae_mfe"], 0.02)
    assert n > 200 and not miss, miss[:3]


@pytest.mark.parametrize("dsr", [False, True])
def test_the_search_itself(tape, tmp_path, dsr):
    """An Auto-Optimize saves its own list; an Auto-Validate shows the grid's, which would hide a fault here."""
    from augur_engine.auto import run_auto
    r = run_auto(_file(tmp_path, "difference"), instrument="NQ", timeframe="60m", session="eth", source="db_noadj_eth",
                 min_trades=1, n_trials=2, wf_folds=0, seed=1, auto_expand=False, compute_dsr=dsr)
    n, miss = _all_true(r["mae_mfe"], 0.02)
    assert n > 200 and not miss, miss[:3]


def test_the_repair_tool_for_saved_runs(tape, tmp_path, monkeypatch):
    """tools/mae_backfill.py writes onto stored runs: whole run and walk-forward."""
    from augur_engine.optimize import run_grid
    from tools import mae_backfill as M
    p = _file(tmp_path, "difference")
    saved = run_grid(p, instrument="NQ", timeframe="60m", session="eth", source="db_noadj_eth", grid={"knob": [1.0]},
                     min_trades=1)["mae_mfe"]
    doc = {"id": 1, "strategy": p, "instrument": "NQ", "timeframe": "60m", "session": "eth", "source": "db_noadj_eth",
           "date_from": None, "date_to": None, "best_params": {"knob": 1.0}, "mae_mfe": saved, "mae_mfe_wf": saved}
    doc["validate"] = {"windows": {"optimize": ["2024-08-01", "2026-09-30"]}}
    new, _n, _w = M.remeasure(doc)
    n, miss = _all_true(new, 0.02)
    assert n == len(saved["mae"]) > 200 and not miss, miss[:3]
    trades = run_backtest(p, arrays=_load(), params={"knob": 1.0}, return_trades=True)["trades"]

    def replay(d, log=None):                                                     # one fold over the whole tape
        M.R._tape_folds()
        M.R._trades_from([({"te_s": 0}, {"trades": trades})], None, True, None)
    monkeypatch.setattr(M.R, "_tape_folds", lambda *a, **k: (_load(), []))
    monkeypatch.setattr(M.R, "_trades_from", lambda *a, **k: None)
    monkeypatch.setattr(M.R, "replay_run", replay)
    new = M.remeasure_wf(doc)
    n, miss = _all_true(new[0] if isinstance(new, tuple) else new, 0.02)
    assert n > 200 and not miss, miss[:3]


def test_a_fold_in_a_worker_process_measures_like_the_one_in_line(tape, tmp_path, monkeypatch):
    """The worker is handed no arrays and loads the master itself (every Auto-Validate from the runner)."""
    from augur_engine import wf_pool as W
    from augur_engine.auto import _wf_fold_row
    p, n = _file(tmp_path, "difference"), len(T)
    monkeypatch.setattr(W, "_W", {})
    W.init_worker(p, MASTER, None, None, None, 0.0, "eth", warm_days=20)
    space = {"knob": ("float", 1.0, 1.0, 1.0)}
    _f, row, _h = W.fold_task((0, 0, n // 2, n // 2, n, space, {}, ["knob"], 1, 1, 1, 20))
    num, miss = _all_true({"mae": row["_oos_mae"], "mfe": row["_oos_mfe"]}, 0.02)
    assert num > 100 and not miss, miss[:3]
    h, lo, s = R.trade_prices(R.apply_plan(_load(), R.plan_for(W._W["ev"] and __import__("augur_engine.strategies", fromlist=["x"])
                                                               .load_strategy(p), _load(), p, {})))
    same = _wf_fold_row(W._W["ev"], h, lo, space, {}, ["knob"], 1, 1, 1, 0.0, 0, 0, n // 2, n // 2, n, warm=True, steps=s)
    assert (same["_oos_mae"], same["_oos_mfe"]) == (row["_oos_mae"], row["_oos_mfe"])


LEVEL = SRC.replace('ROLL_SIGNAL = "%s"\n', "").replace("knob=1.0, return", "flat=0.0, knob=1.0, return").replace(
    "if a + 40 < len(close)]", "if a + 40 < len(close) and (not flat or open_[a] > flat)]").replace("%%", "%")


def test_one_validate_asks_for_its_price_method_once(tape, tmp_path):
    """A file whose method depends on a setting: with a price level set it reads raw prices, with empty settings not. The
    parts of one Auto-Validate run different settings and must still read the same prices."""
    from augur_engine.strategies import load_strategy
    from augur_engine.validate import _one_method_per_run, run_validate
    p = tmp_path / "LEVELFILE_1_0.py"
    p.write_text(LEVEL, encoding="utf-8")
    mod, own = load_strategy(str(p)), {"flat": float(np.median(O))}
    ask = lambda: (R.plan_for(mod, _load(), str(p), own)["method"], R.plan_for(mod, _load(), str(p), {})["method"])
    R._CLASS_CACHE.clear()
    assert ask() == ("raw", "difference")
    with R.one_method():
        assert ask() == ("difference", "difference")
        with R.one_method(own):
            assert ask() == ("raw", "raw")
        assert ask() == ("difference", "difference")
    assert ask() == ("raw", "difference")                                    # and nothing is left behind
    seen = []
    with pytest.raises(ZeroDivisionError):
        _one_method_per_run(lambda: (seen.append(ask()), 1 / 0))()
    assert seen == [("difference", "difference")] and ask() == ("raw", "difference")
    assert run_validate.__wrapped__.__name__ == "run_validate"


def test_a_roll_aware_file_takes_the_steps_too(tape):
    """NQDIP takes the step out of its P&L itself and hands back raw entry prices: its best and worst move need the steps,
    the book does not (there the file values its own open trades)."""
    from augur_engine.auto import make_slice_evaluator
    from augur_engine.strategies import load_strategy
    arr, st = _load(), make_slice_evaluator(load_strategy("NQDIP_1_2.py"), _load()).roll_stamp
    assert st == {"signal_method": None, "calendar": "roll-aware strategy"}      # as a warm lockbox reads it
    assert R.steps_ahead(arr, st) is None
    h, lo, s = R.trade_prices(arr, st)
    k = int(np.searchsorted(T, SW[3], side="right")) - 1
    assert s[k - 1] - s[k + 1] == pytest.approx(STEP[3]) and np.all(h >= lo)
