"""tools/asif_ext_panels.same_day_aside: the day that has just ended is put aside, the table gets exactly the bars it got before."""
import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from tools import asif_ext_panels as X

NY = ZoneInfo("America/New_York")
END = "2027-01-04T05:00:00Z"                       # midnight New York of 4 January


def feed(asked, refuse=False):
    def f(symbols, timeframe, start, end, **k):
        asked.append((timeframe, end, k.get("adjustment")))
        if refuse and end != END:
            raise RuntimeError("Alpaca bars HTTP 403: recent")
        days = ["2026-12-30", "2026-12-31", "2027-01-04"]
        t = [d + "T05:00:00Z" for d in days if d + "T05:00:00Z" < end]
        return {s: pd.DataFrame({"t": t, "c": [float(i) + n for n in range(len(t))], "v": [9] * len(t)})
                for i, s in enumerate(symbols)}
    return f


def at(h, m):
    return dt.datetime(2027, 1, 4, h, m, tzinfo=NY)


def frames_equal(a, b):
    assert set(a) == set(b)
    for s in a:
        pd.testing.assert_frame_equal(a[s], b[s])


def test_same_answer_as_before_and_the_day_put_aside(tmp_path):
    asked = []
    f = X.same_day_aside(feed(asked), str(tmp_path), at(16, 40))
    for adj in ("split", "raw"):
        frames_equal(f(["A", "B"], "1Day", "2026-12-01T05:00:00Z", END, adjustment=adj),
                     feed([])(["A", "B"], "1Day", "", END))
    assert len(asked) == 2                          # no request more than before
    assert asked[0][1] == "2027-01-04T21:20:00Z"     # 20 minutes back
    d = json.load(open(os.path.join(str(tmp_path), "aside", "aside_2027-01-04.json")))
    assert d["split"] == d["raw"] == {"A": ["2027-01-04T05:00:00Z", 2.0, 9.0], "B": ["2027-01-04T05:00:00Z", 3.0, 9.0]}


def test_before_the_close_and_for_other_bars_nothing_changes(tmp_path):
    for now, tf in ((at(12, 0), "1Day"), (at(16, 19), "1Day"), (at(16, 40), "10Min")):
        asked = []
        X.same_day_aside(feed(asked), str(tmp_path), now)(["A"], tf, "s", END)
        assert asked == [(tf, END, None)]
    assert not os.path.exists(os.path.join(str(tmp_path), "aside"))


def test_a_refusal_falls_back_to_the_normal_request(tmp_path):
    asked, said = [], []
    out = X.same_day_aside(feed(asked, True), str(tmp_path), at(16, 40), said.append)(["A"], "1Day", "s", END)
    frames_equal(out, feed([])(["A"], "1Day", "s", END))
    assert len(asked) == 2 and "not put aside" in said[0]


@pytest.mark.parametrize("boom", [False, True])
def test_the_real_functions_are_put_back(monkeypatch, boom):
    a, b = X.L.fetch_bars, X.L.window_bars

    def refresh(*x, **k):
        assert X.L.fetch_bars is not a
        if boom:
            raise ValueError("x")
    monkeypatch.setattr(X.L, "refresh_panel", refresh)
    if boom:
        with pytest.raises(ValueError):
            X.main(["eodrev"])
    else:
        X.main(["eodrev"])
    assert X.L.fetch_bars is a and X.L.window_bars is b
