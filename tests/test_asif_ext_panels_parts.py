"""tools/asif_ext_panels.window_bars_kept: same bars as one pull, goes on after a stop, reads no part of an earlier day."""
import os

import pandas as pd
import pytest

from tools import asif_ext_panels as X

DAYS = [20261200 + i for i in range(1, 12)]


def bars(symbols, days, keys=None, log=print, threads=3):
    return {s: pd.concat([pd.DataFrame({"t": [str(d)], "c": [float(d) + k]}) for d in days], ignore_index=True)
            for k, s in enumerate(symbols)}


def test_same_as_one_pull_and_goes_on_after_a_stop(tmp_path):
    asked = []

    def stops(symbols, days, **k):
        if len(asked) == 2:
            raise KeyboardInterrupt
        asked.append(list(days))
        return bars(symbols, days)

    with pytest.raises(KeyboardInterrupt):
        X.window_bars_kept(["A", "B"], DAYS, folder=str(tmp_path), fetch=stops, step=4, log=lambda *_: None)
    again = []

    def goes_on(symbols, days, **k):
        again.append(list(days))
        return bars(symbols, days)

    got = X.window_bars_kept(["A", "B"], DAYS, folder=str(tmp_path), fetch=goes_on, step=4, log=lambda *_: None)
    assert again == [DAYS[8:]]                                    # only the part that was missing
    want = bars(["A", "B"], DAYS)
    assert set(got) == set(want)
    for s in want:
        pd.testing.assert_frame_equal(got[s], want[s])


def test_parts_of_an_earlier_day_are_removed_not_read(tmp_path):
    old = tmp_path / "parts_20200101"
    old.mkdir()
    (old / "x.pkl").write_bytes(b"old")
    n = []

    def f(symbols, days, **k):
        n.append(1)
        return bars(symbols, days)

    X.window_bars_kept(["A"], DAYS, folder=str(tmp_path), fetch=f, step=4, log=lambda *_: None)
    assert len(n) == 3 and not old.exists()
    assert len([x for x in os.listdir(tmp_path) if x.startswith("parts_")]) == 1


def real(symbols, days, factor=1.0):
    rows = lambda k: [{"t": "%s-%s-%sT20:%s0:00Z" % (str(d)[:4], str(d)[4:6], str(d)[6:], m), "o": (d + k) * factor,
                       "c": (d + k + 0.5) * factor, "v": 1} for d in days for m in (1, 5)]
    return {s: pd.DataFrame(rows(k)) for k, s in enumerate(symbols)}


def test_only_new_sessions_and_the_check_are_pulled(tmp_path):
    asked = []

    def f(symbols, days, **k):
        asked.append(list(days))
        return real(symbols, days)

    go = lambda days, fetch=f, names=("A", "B"): X.window_bars_new_days(
        list(names), days, folder=str(tmp_path), fetch=fetch, step=50, log=lambda *_: None)
    first = go(DAYS[:9])
    assert asked == [DAYS[:9]]
    second = go(DAYS)
    assert asked[1] == DAYS[4:]                                   # five check sessions + the two new ones
    want = real(["A", "B"], DAYS)
    for s in want:
        pd.testing.assert_frame_equal(second[s], want[s])
        pd.testing.assert_frame_equal(first[s], real(["A", "B"], DAYS[:9])[s])


def test_a_split_shows_in_the_check_and_pulls_everything_again(tmp_path):
    X.window_bars_new_days(["A"], DAYS[:9], folder=str(tmp_path), fetch=lambda s, d, **k: real(s, d), log=lambda *_: None)
    asked = []

    def halved(symbols, days, **k):
        asked.append(list(days))
        return real(symbols, days, 0.5)

    got = X.window_bars_new_days(["A"], DAYS, folder=str(tmp_path), fetch=halved, step=50, log=lambda *_: None)
    assert asked == [DAYS[4:], DAYS]
    pd.testing.assert_frame_equal(got["A"], real(["A"], DAYS, 0.5)["A"])


def test_the_old_store_stays_when_the_full_pull_stops(tmp_path):
    X.window_bars_new_days(["A"], DAYS[:9], folder=str(tmp_path), fetch=lambda s, d, **k: real(s, d), log=lambda *_: None)
    before = (tmp_path / "window_bars_store.pkl").read_bytes()
    n = []

    def stops(symbols, days, **k):
        n.append(1)
        if len(n) > 1:
            raise KeyboardInterrupt
        return real(symbols, days, 0.5)

    with pytest.raises(KeyboardInterrupt):
        X.window_bars_new_days(["A"], DAYS, folder=str(tmp_path), fetch=stops, log=lambda *_: None)
    assert (tmp_path / "window_bars_store.pkl").read_bytes() == before
