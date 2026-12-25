"""A price file repaired in place (same bars, same times, other prices) must not get answers computed on the old prices:
not from the saved trials or resume saves on disk, not from the setup features in memory (2026-12-24)."""
import os

import numpy as np
import pandas as pd
import pytest

from augur_engine import data as D
from augur_engine import resume_ckpt as RC
from augur_engine import setup_kit as SK
from augur_engine import trial_cache as TC

N = 6000                                    # more than 2 x 997 bars: the old key looked at every 6th close
COLS = ("open", "high", "low", "close", "volume")


def _frame(seed=1):
    rng = np.random.default_rng(seed)
    t = pd.date_range("2026-03-02 00:00", periods=N, freq="min", tz="US/Eastern")
    c = 20000 + np.cumsum(rng.integers(-8, 9, N)) * 0.25
    o = np.r_[c[0], c[:-1]]
    hi = np.maximum(o, c) + rng.integers(0, 9, N) * 0.25
    lo = np.minimum(o, c) - rng.integers(0, 9, N) * 0.25
    return pd.DataFrame(dict(time=t.tz_convert("UTC").tz_localize(None).values.astype("datetime64[s]").astype("int64"),
                             open=o, high=hi, low=lo, close=c, volume=rng.integers(50, 500, N).astype(float)))


def _arr(f):
    ix = pd.DatetimeIndex(pd.to_datetime(f.time, unit="s", utc=True)).tz_convert("US/Eastern")
    return [f[k].to_numpy(float) for k in COLS] + [ix]


def _clear():
    del SK._PREP_CACHE[:]
    SK._ROLL_CACHE.clear()
    del SK._ROLL_ORDER[:]


@pytest.fixture
def master(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "UPLOADS", str(tmp_path))
    monkeypatch.setenv("AUGUR_TRIAL_CACHE", "1")
    monkeypatch.setenv("AUGUR_TRIAL_CACHE_DB", str(tmp_path / "t.db"))
    D._memo_clear()
    yield dict(filename="x.csv", instrument="NQ", timeframe="1m", source="copy_eth", session="eth")
    D._memo_clear()


def _write(master, f, step):
    p = os.path.join(D.UPLOADS, master["filename"])
    f.to_csv(p, index=False)
    os.utime(p, (1_790_000_000 + step,) * 2)


@pytest.mark.parametrize("col", COLS)
def test_one_changed_value_changes_the_saved_trial_key(master, col):
    f = _frame()
    _write(master, f, 0)
    a = D.load_master_arrays(master)
    g = f.copy()
    g.loc[1001, col] += 0.25                # bar 1001 is no sampled bar, bar count and times stay
    _write(master, g, 1)
    b = D.load_master_arrays(master)
    _write(master, f, 2)
    c = D.load_master_arrays(master)
    assert a["fingerprint"] != b["fingerprint"]
    assert a["fingerprint"] == c["fingerprint"]             # the same prices again give the same key
    strat = type("M", (), {"__file__": os.path.join(os.path.dirname(D.__file__), "..", "augur_strategies", "ENGU_2_0.py")})
    k = [TC.make_key(TC.build_ctx(strat, x, cost_pts=1.0), {"p": 1}) for x in (a, b, c)]
    assert k[0] != k[1] and k[0] == k[2]


@pytest.mark.parametrize("col", range(5))
def test_setup_features_are_built_again_for_repaired_prices(col):
    x = _arr(_frame())
    y = [q.copy() for q in x[:5]] + [x[5]]
    y[col][1001] += 5.0                     # one bar that the old key did not look at
    _clear()
    SK.rolling_median_abs_body_before(x[0], x[3], 10, SK.prep(*x)["fp"])
    after = SK.prep(*y)
    med = SK.rolling_median_abs_body_before(y[0], y[3], 10, after["fp"]).copy()
    _clear()
    fresh = SK.prep(*y)
    for k, v in fresh.items():
        if isinstance(v, np.ndarray):
            np.testing.assert_array_equal(after[k], v, err_msg=k)
    np.testing.assert_array_equal(med, SK.rolling_median_abs_body_before(y[0], y[3], 10, fresh["fp"]))


def test_same_prices_still_hit_the_memory():
    x = _arr(_frame())
    _clear()
    assert SK.prep(*x) is SK.prep(*[q.copy() for q in x[:5]], x[5])


@pytest.mark.parametrize("n", (1, 7, SK._KEY_BLOCK if hasattr(SK, "_KEY_BLOCK") else 8, 200_001))
def test_every_place_counts(n):
    a = np.random.default_rng(n).random(n)
    k = SK.all_values_key(a)
    for i in {0, n // 3, n // 2, n - 1}:
        b = a.copy()
        b[i] = np.nextafter(b[i], 2.0)
        assert SK.all_values_key(b) != k
    if n > 1:
        assert SK.all_values_key(a[::-1]) != k


def test_a_shift_of_a_whole_stretch_changes_the_key():
    """What a new contract switch does to a back-adjusted history. Plain odd weights cannot see these: quarter-point
    prices have 36 empty low bits."""
    p = 20000 + (np.arange(1 << 17) % 4000) * 0.25
    for start, stop, step in ((0, 1 << 16, 512.0), (0, 1 << 17, 512.0), (0, 1 << 17, 296.5), (1 << 16, 1 << 17, 0.25)):
        q = p.copy()
        q[start:stop] += step
        assert SK.all_values_key(p) != SK.all_values_key(q), (start, stop, step)


def test_same_bars_read_in_another_clock_are_another_frame():
    x = _arr(_frame())
    _clear()
    ny = SK.prep(*x)["fp"]
    assert SK.prep(*x[:5], x[5].tz_convert("UTC"))["fp"] != ny


def test_bars_added_after_a_pinned_end_keep_the_key_and_a_moved_time_does_not(master):
    f = _frame()
    end = "2026-03-04"                      # the frame runs into 6 March
    _write(master, f.iloc[:-600], 0)
    a = D.load_master_arrays(master, date_to=end)["fingerprint"]
    _write(master, f, 1)
    assert D.load_master_arrays(master, date_to=end)["fingerprint"] == a
    g = f.copy()
    g.loc[1001, "time"] += 30
    _write(master, g, 2)
    assert D.load_master_arrays(master, date_to=end)["fingerprint"] != a


def test_the_resume_saves_see_a_repaired_price(master, monkeypatch, tmp_path):
    monkeypatch.setenv("AUGUR_RESUME", "1")     # conftest turns it off; the folder stays the test's own
    monkeypatch.setattr(D, "find_master", lambda *a, **k: master)
    strat = tmp_path / "S_1_0.py"
    strat.write_text("DEFAULT_PARAMS = {}\n", encoding="utf-8")
    kw = dict(instrument="NQ", timeframe="1m", session="eth", source="copy_eth", date_from=None, date_to="2026-03-04", n_trials=5)
    f = _frame()
    _write(master, f, 0)
    a = RC.call_key(str(strat), kw)
    _write(master, f, 1)                    # written again, same prices
    assert a and RC.call_key(str(strat), kw) == a
    f.loc[1001, "high"] += 0.25
    _write(master, f, 2)
    assert RC.call_key(str(strat), kw) not in (None, a)
