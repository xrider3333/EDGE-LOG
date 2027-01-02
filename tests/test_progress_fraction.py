"""
Board 499: a running validate shows that it moves. Tenths of a percent, and trials done / trials in
the stage - and not one number of the result depends on whether anybody listens.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from augur_engine import auto as _auto
from test_wf_parallel import _arrays, _strip, strat_path  # noqa: F401 (fixture)
import test_tail_cache as TT


def _same(res):
    d = {k: v for k, v in res.items() if k not in ("timings", "code_stamps")}
    return json.dumps(d, sort_keys=True, default=repr)


def test_validate_is_the_same_with_and_without_progress(monkeypatch):
    V = TT._v_patch(monkeypatch)
    seen, counts = [], []

    def cb(done, total):
        seen.append(100.0 * done / total)
        c = V.CURRENT_STAGE
        if "of" in c:
            counts.append((c["stage"], c["done"], c["of"]))
    quiet = V.run_validate(TT._v_strategy(), **TT._V_KW, warm_days=0)
    loud = V.run_validate(TT._v_strategy(), **TT._V_KW, warm_days=0, progress_cb=cb)
    assert _same(quiet) == _same(loud)
    assert seen == sorted(seen) and seen[-1] == 100
    assert any(p != int(p) for p in seen), "still whole percents only"
    for stage in ("stage_a", "stage_b"):
        rows = [(d, o) for s, d, o in counts if s == stage]
        assert rows and rows[-1][0] == rows[-1][1], stage
        assert [d for d, _ in rows] == sorted(d for d, _ in rows), stage
        assert all(0 < d <= o for d, o in rows), stage
    assert "of" not in V.CURRENT_STAGE, "a stage without trials must not show an old count"


def test_pool_reports_trials_between_finished_folds(strat_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(_auto, "_WF_TALLY_S", 0.01)
    kw = dict(arrays=_arrays(), method="walkforward", wf_folds=3, n_trials=150, seed=5, min_trades=5,
              oos=True, auto_expand=False, workers=2)
    pool = {}
    real = _auto._run_folds_parallel

    def spy(*a, **k):
        pool["rows"] = None
        pool["rows"] = real(*a, **k)
        return pool["rows"]
    monkeypatch.setattr(_auto, "_run_folds_parallel", spy)
    seen = []
    loud = _auto.run_auto(strat_path, progress_cb=lambda d, t: seen.append(d), **kw)
    if not pool.get("rows"):
        pytest.skip("the fold pool could not start on this machine")
    quiet = _auto.run_auto(strat_path, **kw)
    assert _strip(loud["top"]) == _strip(quiet["top"]) and loud["best_params"] == quiet["best_params"]
    assert seen == sorted(seen) and seen[-1] == 450
    assert any(d % 150 for d in seen), "nothing was reported between two finished folds"


def test_progress_figure():
    from api.runner import progress_figure as f
    assert f(0, 100) == 0 and f(41.26, 100) == 41.3 and f(100, 100) == 100 and f(3, 2) == 100
    assert isinstance(f(41.0, 100), int) and f(0.04, 100) == 0
