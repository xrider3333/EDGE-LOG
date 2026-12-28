"""Walk-forward stretches that start a trading day (12-27, auto.wf_fold_specs index=...).

Two promises: without the setting nothing moves (every stored run was cut by bar count), and with it no test
stretch opens inside a trading day, the saved run says which cut it has, and a new job is not taken for a repeat
of a run with the old cut."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]

from api import dupe_guard as DG  # noqa: E402
from augur_engine.auto import run_auto, session_starts, wf_cut_used, wf_fold_specs  # noqa: E402
from test_wf_oos_block import _patched_data_layer, _wfoos_pipeline_strategy  # noqa: E402,F401
from test_wf_parallel import _arrays, strat_path  # noqa: E402,F401


def _old(n, wf_folds=0, rolling=False):
    """wf_fold_specs as every stored run was cut (main 51b07c08), copied."""
    req = int(wf_folds or 0)
    n_folds = (max(2, min(8, req)) if req >= 2 else min(8, max(2, n // 3000)))
    init = int(n * 0.40)
    tsize = max(1, (n - init) // n_folds)
    out = []
    for f in range(n_folds):
        tr_end = init + f * tsize
        tr_start = max(0, tr_end - init) if rolling else 0
        te_e = n if f == n_folds - 1 else tr_end + tsize
        out.append((f, tr_start, tr_end, tr_end, te_e))
    return out


def _rth(days=400, step=5, start="2023-01-02"):
    d = pd.bdate_range(start, periods=days)
    m = pd.timedelta_range("9h30min", "15h55min", freq="%dmin" % step)
    return pd.DatetimeIndex([a + b for a in d for b in m]).tz_localize("US/Eastern")


def _eth(start="2024-01-01", end="2024-12-01", step=5):
    """24-hour futures bars: Sunday 18:00 to Friday 17:00, closed 17:00-18:00, over both clock changes."""
    t = pd.date_range(start, end, freq="%dmin" % step, tz="UTC").tz_convert("US/Eastern")
    h, w = t.hour, t.dayofweek
    return t[(h != 17) & (w != 5) & ~((w == 4) & (h >= 17)) & ~((w == 6) & (h < 18))]


@pytest.mark.parametrize("rolling", [False, True])
def test_without_bar_times_every_layout_is_the_old_one(rolling):
    rng = np.random.default_rng(3)
    for n, k in zip(rng.integers(4000, 6_000_000, 400), rng.integers(0, 12, 400)):
        assert wf_fold_specs(int(n), int(k), rolling) == _old(int(n), int(k), rolling)


@pytest.mark.parametrize("ix,clock", [(_rth()[:-41], "09:30"), (_eth(), "18:00"), (_eth(step=60)[:-103], "18:00")])
@pytest.mark.parametrize("rolling", [False, True])
def test_every_test_stretch_opens_a_trading_day(ix, clock, rolling):
    n = len(ix)
    a, b = _old(n, 8, rolling), wf_fold_specs(n, 8, rolling, ix)
    assert [ix[s[3]].strftime("%H:%M") for s in b] == [clock] * 8
    assert any(x[3] != y[3] for x, y in zip(a, b)), "the old cuts already sat on day starts: nothing exercised"
    starts = session_starts(ix)
    for (_, _, _, old, _), (f, tr_s, tr_e, ts, te) in zip(a, b):
        assert ts == starts[starts >= old][0]                         # the NEXT day start, never an earlier one
        assert tr_e == ts < te <= n and tr_s == ((ts - b[0][3]) if rolling else 0)
        assert te == (b[f + 1][3] if f < 7 else n)                    # no gap, no overlap
    assert wf_cut_used(b, ix) == "session" and wf_cut_used(a, ix) == "bar" and wf_cut_used(b, None) == "bar"


def test_a_hole_inside_a_day_is_not_a_day_start():
    ix = _eth("2024-01-01", "2024-03-01")
    k = int(np.flatnonzero((ix.hour == 11) & (ix.minute == 0))[5])
    holed = ix[:k].append(ix[k + 30:])                                # two and a half hours missing from 11:00
    assert k not in set(session_starts(holed))
    assert len(session_starts(holed)) == len(session_starts(ix))


def test_daily_bars_and_bars_without_a_zone():
    d = pd.date_range("2005-01-01", periods=6000, freq="D", tz="UTC").tz_convert("US/Eastern")   # midnight UTC stamps
    assert len(session_starts(d)) == len(d)
    assert wf_fold_specs(len(d), 8, False, d) == _old(len(d), 8)
    ix = _rth(60)
    assert list(session_starts(ix.tz_localize(None))) == list(session_starts(ix)) == list(range(0, len(ix), 78))


def test_too_few_days_keep_the_old_cut_and_say_so():
    ix = pd.date_range("2024-03-04 09:30", periods=5000, freq="5s", tz="US/Eastern")               # one day of seconds
    got = wf_fold_specs(5000, 8, False, ix)
    assert got == _old(5000, 8) and wf_cut_used(got, ix) == "bar"


KW = dict(method="walkforward", wf_folds=4, n_trials=12, seed=11, min_trades=5, cost_pts=0.1, oos=True,
          auto_expand=False, workers=1)


def _day_arrays():
    a = _arrays(with_index=False)
    a["index"] = _rth(200)[:len(a["close"])]
    a["day_id"] = pd.factorize(pd.Series(a["index"]).dt.date)[0].astype("int64")
    return a


def test_the_search_uses_the_cut_and_reports_it(strat_path):  # noqa: F811
    none, bar = run_auto(strat_path, arrays=_day_arrays(), **KW), run_auto(strat_path, arrays=_day_arrays(), wf_cut="bar", **KW)
    new = run_auto(strat_path, arrays=_day_arrays(), wf_cut="session", **KW)
    n, ix = 9000, _day_arrays()["index"]
    assert none["wf_cut"] == bar["wf_cut"] == "bar" and new["wf_cut"] == "session"
    assert [dict(r) for r in none["top"]] == [dict(r) for r in bar["top"]]
    assert [(r["test_start"], r["test_end"]) for r in none["top"]] == [s[3:] for s in _old(n, 4)]
    assert [(r["test_start"], r["test_end"]) for r in new["top"]] == [s[3:] for s in wf_fold_specs(n, 4, False, ix)]
    assert [r["train_bars"] for r in new["top"]] == [r["test_start"] for r in new["top"]]
    with pytest.raises(ValueError):
        run_auto(strat_path, arrays=_day_arrays(), wf_cut="day", **KW)


@pytest.mark.parametrize("cut", ["bar", "session"])
@pytest.mark.parametrize("mode", ["anchored", "rolling"])
def test_the_saved_rows_give_the_stretches_back(strat_path, mode, cut):  # noqa: F811
    """What every later reader of a saved run does (tools/backfill_wf_oos, run_trades_series, mae_backfill)."""
    from tools.backfill_wf_oos import fold_bounds_from_rows
    out = run_auto(strat_path, arrays=_day_arrays(), wf_mode=mode, wf_cut=cut, **KW)
    bounds, n, why = fold_bounds_from_rows(out["top"])
    assert why is None and n == 9000
    assert [(b["te_s"], b["te_e"]) for b in bounds] == [(r["test_start"], r["test_end"]) for r in out["top"]]


def test_a_file_without_bar_times_says_bar(strat_path):  # noqa: F811
    out = run_auto(strat_path, arrays=_arrays(), wf_cut="session", **KW)
    assert out["wf_cut"] == "bar" and [r["test_start"] for r in out["top"]] == [s[3] for s in _old(9000, 4)]


def test_validate_saves_which_cut_it_had(_patched_data_layer):  # noqa: F811
    from augur_engine.validate import run_validate
    kw = dict(instrument="SYN_WFOOS", timeframe="5m", session="rth", source=None, cost_pts=0.0, min_trades=1,
              n_trials=6, wf_folds=3, seed=42, lockbox_months=0.2, equity_points=200, select_oos_topk=0)
    got = {c: run_validate(_wfoos_pipeline_strategy(), **kw, **({"wf_cut": c} if c else {}))["validate"]["windows"]["wf_cut"]
           for c in (None, "bar", "session")}
    assert got == {None: "bar", "bar": "bar", "session": "session"}


def test_a_new_job_gets_the_new_cut_and_is_no_repeat_of_an_old_one():
    from api.runner import stamp_wf_cut
    old = {"type": "validate", "strategy": "ORB_3_6.py", "instrument": "NQ", "timeframe": "5m", "n_trials": 900, "wf_folds": 8}
    before = DG.job_fingerprint(old)
    new = dict(old)
    assert stamp_wf_cut(new) == {"wf_cut": "session"} and new["wf_cut"] == "session"
    assert stamp_wf_cut(new) == {}                                    # a second look changes nothing
    assert DG.job_fingerprint(new) != before == DG.job_fingerprint(old)
    replay = dict(old, wf_cut="bar")
    assert stamp_wf_cut(replay) == {} and replay["wf_cut"] == "bar"
    assert DG.job_fingerprint(replay) == before                       # a replay with the old cut IS a repeat
    for t in ("book", "grid", "auto", "gate_validate", None):
        j = {"type": t}
        assert stamp_wf_cut(j) == {} and "wf_cut" not in j


def test_an_old_job_keeps_its_fingerprint():
    """Pinned: the digest this job had before wf_cut joined the list (main 51b07c08)."""
    job = {"type": "validate", "strategy": "NOISE_1_8_CT304H.py", "instrument": "NQ", "timeframe": "5m", "source": "noadj_rth",
           "session": "rth", "n_trials": 900, "wf_folds": 8, "lockbox_months": 12, "cost_pts": 0.533, "mult": 20}
    assert DG.job_fingerprint(job) == "a0e2bd79150bf77b"
