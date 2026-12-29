"""api/leg_memo.py (board 203): the NOISE legs share identical work inside one bar pass, and no
decision may differ from the plain path. (The same comparison ran over the box's real 5m tape with
its live KEEL states before the deploy -- C:/EdgeLog/manager/board203_1218.)"""
import numpy as np
import pandas as pd
import pytest

from api import cloud_signal as cs
from api import cloud_signal_stream as css
from api import leg_memo
from augur_engine import ml_keel

LEGS = ("ORB_R6", "NOISE_382", "NOISE_555", "NOISE_545")
QUIET = lambda *a, **k: None  # noqa: E731


def _tape(sessions=75, seed=7):
    rng = np.random.default_rng(seed)
    rows, px = [], 600.0
    for d in pd.bdate_range("2026-03-02", periods=sessions):
        drift = rng.normal(0, 0.06)
        px += rng.normal(0, 2.0)
        for i in range(78):
            t = pd.Timestamp(f"{d.date()} 09:30", tz=cs.TZ) + pd.Timedelta(minutes=5 * i)
            o = px
            px = o + drift + rng.normal(0, 0.45)
            rows.append({"time": int(t.timestamp()), "open": round(o, 2),
                         "high": round(max(o, px) + abs(rng.normal(0, 0.2)), 2),
                         "low": round(min(o, px) - abs(rng.normal(0, 0.2)), 2),
                         "close": round(px, 2), "volume": float(rng.integers(2e5, 9e5))})
    return pd.DataFrame(rows)


def _decide(df, paths):
    now = css._effective_now_for_bar(int(df["time"].iloc[-1]) + 300, cs.CLOSE_GRACE_SECONDS)
    memo = {}
    return {k: css._dry_run_decision(k, cs.CROWN_LEGS[k], df, now, {"trades": {}}, "ownbar", QUIET,
                                     paths=paths, arrays_memo=memo)[0] for k in LEGS}


def _strip(d):
    return {k: [{a: b for a, b in e.items() if a != "emitted_at"} for e in (v or [])]
            for k, v in d.items()}


def test_every_leg_decides_the_same_inside_a_shared_pass(tmp_path, monkeypatch):
    paths = cs._paths(home=str(tmp_path))
    df = _tape()
    ends = [len(df) - 78 + i for i in (3, 9, 14, 26, 40, 55, 70, 77)]
    plain = [_strip(_decide(df.iloc[:n + 1].reset_index(drop=True), paths)) for n in ends]
    leg_memo.prepare([cs.CROWN_LEGS[k]["strategy"] for k in LEGS], log=print)
    walks = {"n": 0}
    real = leg_memo._through

    def counting(tag, items, run):
        def r():
            walks["n"] += tag.startswith("walk")
            return run()
        return real(tag, items, r)
    monkeypatch.setattr(leg_memo, "_through", counting)
    shared = []
    for n in ends:
        with leg_memo.shared_pass():
            shared.append(_strip(_decide(df.iloc[:n + 1].reset_index(drop=True), paths)))
    n_shared, walks["n"] = walks["n"], 0
    again = [_strip(_decide(df.iloc[:n + 1].reset_index(drop=True), paths)) for n in ends]
    assert shared == plain and again == plain
    assert sum(len(v) for d in plain for v in d.values()) > 0, "the tape must trade"
    assert 0 < n_shared < walks["n"]           # it did share, and only inside the block


def test_different_inputs_never_share_and_results_are_private():
    calls = []

    def walk(x, k=1.0):
        calls.append(k)
        return {"trades": [float(x.sum()) * k]}
    w = leg_memo._wrap_walk(walk, "t")
    x = np.arange(5.0)
    with leg_memo.shared_pass():
        a = w(x, k=1.0)
        a["trades"].append("scribble")
        assert w(x, k=1.0) == {"trades": [10.0]} and calls == [1.0]
        assert w(x, k=2.0) == {"trades": [20.0]}
        x[0] = 1.0                              # the same array object, new contents
        assert w(x, k=1.0) == {"trades": [11.0]}
        assert w(x.astype(np.float32), k=1.0) and len(calls) == 4
    w(x, k=1.0), w(x, k=1.0)
    assert len(calls) == 6                      # outside a pass: always run


def test_an_input_that_cannot_be_hashed_just_runs():
    calls = []
    w = leg_memo._wrap_walk(lambda cb: calls.append(1) or 5, "t")
    with leg_memo.shared_pass():
        assert w(object()) == 5 and w(object()) == 5
    assert len(calls) == 2


def test_one_row_forest_read_equals_sklearn():
    sk = pytest.importorskip("sklearn.ensemble")
    rng = np.random.default_rng(1)
    x = rng.normal(size=(400, 7))
    m = sk.ExtraTreesRegressor(n_estimators=60, min_samples_leaf=5, random_state=0).fit(
        x, x[:, 0] * x[:, 1] + rng.normal(size=400))
    q = rng.normal(size=(300, 7))
    assert [leg_memo._forest_one_row(m, r[None, :]) for r in q] == [m.predict(r[None, :])[0] for r in q]
    with pytest.raises(ValueError):
        leg_memo._forest_one_row(m, q[:2])


def test_prepare_wraps_once():
    leg_memo.prepare([cs.CROWN_LEGS["NOISE_382"]["strategy"]], log=print)
    a, b = ml_keel.keel_features, ml_keel._predict_z
    leg_memo.prepare([cs.CROWN_LEGS["NOISE_382"]["strategy"]], log=print)
    assert (ml_keel.keel_features, ml_keel._predict_z) == (a, b) and a._leg_memo and b._leg_memo


def test_fixed_tilts_from_one_column_equal_the_full_table():
    """board 203 (12-28): the sizing reads sq60_on alone; built on its own it must be the table's."""
    leg_memo.prepare([], log=print)
    f = ml_keel.fixed_tilt_sizes_v12
    assert f._leg_memo and f.__wrapped__ is not f
    df, ones = _tape(), 0
    for n in (len(df), len(df) - 31, len(df) - 60):
        now = css._effective_now_for_bar(int(df["time"].iloc[n - 1]) + 300, 1)
        a = cs.closed_arrays(df.iloc[:n].reset_index(drop=True), now, "5m",
                             cs.leg_warmup_sessions(cs.CROWN_LEGS["NOISE_555"]))
        bars = np.arange(len(a["close"]))
        want = f.__wrapped__(a, bars)
        with leg_memo.shared_pass():
            got = f(a, bars)
        assert np.array_equal(np.asarray(want), np.asarray(got), equal_nan=True)
        ones += len(set(np.asarray(want).tolist())) > 1
    assert ones, "the tape must reach both sizes"
