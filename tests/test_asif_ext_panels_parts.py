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
