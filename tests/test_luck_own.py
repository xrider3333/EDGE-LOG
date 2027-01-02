"""Board 491: a validate saves the crowned setting's own luck mark beside the search's. Nothing else may move."""
import json
import math
import types

import numpy as np
import pytest

from augur_engine import analytics as A
from test_overfit_report import _srs_var_quarter, _winner
from test_wholerun_figures import _CLOSE, _KWARGS, _patched_data_layer  # noqa: F401


def _by_hand(w, bar, years):
    f = math.sqrt(w["n"] / years)
    s, b = w["sr"] / f, bar / f
    return A._sst.norm.cdf((s - b) * math.sqrt(w["n"] - 1) / math.sqrt(1 - w["skew"] * s + (w["kurt"] - 1) / 4 * s * s))


def _pnls(n=400, seed=1):
    return np.random.default_rng(seed).normal(0.1, 1.0, n).tolist()


def test_the_best_settings_own_mark_is_the_saved_one():
    p, years = _pnls(), 2.5
    d = A.deflated_sharpe(A.annualized_sr(p, years), _srs_var_quarter(), 100, years)
    o = A.own_luck_mark(p, years, d, 100, True)
    assert (o["mark"], o["sharpe"], o["n_obs"], o["skew"], o["kurt"]) == (
        d["dsr"], d["winner_sharpe"], d["n_obs"], d["skew"], d["kurt"])
    assert o["mark_all"] == o["mark"] and o["n_all"] == o["n_first"] == 100 and o["same_setting"] is True


def test_mild_and_strict_by_hand():
    d = A.deflated_sharpe(_winner(), _srs_var_quarter(), 100, 1.0)
    p, years = _pnls(seed=2), 2.5
    w = A.annualized_sr(p, years)
    o = A.own_luck_mark(p, years, d, 1000, False)
    z = A._sst.norm.ppf
    bar = 0.5 * ((1 - 0.5772156649) * z(1 - 1 / 1000) + 0.5772156649 * z(1 - 1 / (1000 * math.e)))
    assert o["luck_bar_all"] == pytest.approx(bar, abs=1e-8) and o["luck_bar"] == d["luck_bar"]
    assert o["mark"] == pytest.approx(_by_hand(w, d["luck_bar"], years), abs=1e-12)
    assert o["mark_all"] == pytest.approx(_by_hand(w, bar, years), abs=1e-8) and o["mark_all"] < o["mark"]
    assert A.own_luck_mark(p, years, d, 7, False)["n_all"] == 100       # never fewer than the first search


def test_what_cannot_be_worked_out_says_why():
    d = A.deflated_sharpe(_winner(), _srs_var_quarter(), 100, 1.0)
    assert "no luck mark" in A.own_luck_mark(_pnls(), 1.0, None, 9, True)["err"]
    assert "trades" in A.own_luck_mark([], 1.0, d, 9, True)["err"] and "alike" in A.own_luck_mark([1.0] * 9, 1.0, d, 9, True)["err"]


def _strategy():
    """Real-looking trades, a different list per knob; the best setting in sample is knob 3."""
    m = types.ModuleType("fake_luck_own")
    m.STRATEGY_NAME = "SYN LUCK OWN TEST"
    m.DEFAULT_PARAMS = {"knob": {"type": "float", "min": 0.0, "max": 10.0, "step": 0.5, "default": 5.0}}

    def run_backtest(o, h, l, c, knob=None, return_trades=False, **kw):
        k, n = float(knob or 0.0), len(c)
        bars = np.arange(0, n - 2, 40)
        p = np.random.default_rng(int(k * 2)).normal(0, 1, len(_CLOSE) // 40 + 1)[:len(bars)] + 1.0 - 0.1 * abs(k - 3.0)
        out = {"total_pnl": float(p.sum()), "num_trades": len(p), "win_rate": 60.0, "profit_factor": 2.0, "max_drawdown": -5.0,
               "avg_pnl": float(p.mean()), "wins": 1, "losses": 1}
        if return_trades:
            out["trades"] = [(int(b), int(b) + 1, float(x), 1, 100.0) for b, x in zip(bars, p)]
        return out
    m.run_backtest = run_backtest
    return m


@pytest.fixture(scope="module")
def made(_patched_data_layer):  # noqa: F811
    import augur_engine.validate as V
    kw = dict(_KWARGS, n_trials=30, cost_pts=0.25, compute_pills=False)
    got = {"plain": V.run_validate(_strategy(), **dict(kw, select_oos_topk=0))}
    got["crowned"] = V.run_validate(_strategy(), **kw)
    keep, V.own_luck_mark = V.own_luck_mark, lambda *a: 1 / 0
    try:
        got["broken"] = V.run_validate(_strategy(), **kw)
    finally:
        V.own_luck_mark = keep
    other = _strategy()
    sel, V._select_oos_champion = V._select_oos_champion, lambda s, a, c, b, *r, **k: ({"knob": 9.5}, b, None)
    try:
        got["other"] = V.run_validate(other, **kw)
    finally:
        V._select_oos_champion = sel
    return got


def test_a_validate_whose_winner_is_the_searchs_best_gives_the_saved_mark(made):
    r = made["plain"]
    o, d = r["validate"]["luck_own"], r["dsr"]
    assert o["same_setting"] is True and o["n_obs"] == d["n_obs"]
    for a, b in (("mark", "dsr"), ("sharpe", "winner_sharpe"), ("skew", "skew"), ("kurt", "kurt"), ("luck_bar", "luck_bar")):
        assert o[a] == pytest.approx(d[b], abs=1e-9)
    assert o["n_all"] == max(r["n_evaluated"], d["n_cfg"]) and len(json.dumps(o)) < 600


def test_another_winner_gets_its_own_mark(made):
    r = made["other"]
    o = r["validate"]["luck_own"]
    assert r["best_params"] == {"knob": 9.5} and o["same_setting"] is False
    assert o["sharpe"] < r["dsr"]["winner_sharpe"] and o["mark"] < r["dsr"]["dsr"]


def test_a_fault_is_named_and_moves_nothing(made):
    a, b = made["crowned"], made["broken"]
    assert "ZeroDivisionError" in b["validate"]["luck_own"]["err"] and "err" not in a["validate"]["luck_own"]

    def strip(x):
        return {k: strip(v) for k, v in x.items() if k not in ("timings", "luck_own")} if isinstance(x, dict) else x
    assert json.dumps(strip(a), sort_keys=True, default=str) == json.dumps(strip(b), sort_keys=True, default=str)


def test_no_gate_reads_it():
    import inspect
    from augur_engine import validate
    s = inspect.getsource(validate)
    verdict = s[s.index("# ── Verdict"):s.index("report = {")]
    assert "luck_own" not in verdict and "checks[\"luck_own" not in s and s.count('"luck_own"') == 1


def test_second_round_counts_the_first_ones_tries(made, _patched_data_layer):  # noqa: F811
    import augur_engine.validate as V
    kw = dict(_KWARGS, n_trials=30, cost_pts=0.25, compute_pills=False)
    r = V.run_validate.__wrapped__(_strategy(), also_try=[{"knob": 77.0}, {"knob": 78.0}], **kw)
    seen = {tuple(p.items()) for p in r["_tried"]}
    missing = len({(("knob", 77.0),), (("knob", 78.0),)} - seen)
    assert r["validate"]["luck_own"]["n_all"] == max(r["dsr"]["n_cfg"], r["n_evaluated"] + missing)
