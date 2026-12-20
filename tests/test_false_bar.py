"""A 10 s capture bar that carries the whole session so far is caught at import; a news bar is left alone (2026-12-20)."""
import json

import numpy as np
import pandas as pd

from augur_engine import false_bar as F
from tools import import_nt_ohlc as I
from tools import repair_10s_from_replay as R

T0 = 1797345000 // 60 * 60
COLS = "time,open,high,low,close,volume,delta,buy_vol,sell_vol,tick_count,rt".split(",")


def frame(n=240):
    rows = []
    for i in range(n):
        o = 7075 + (i % 4) * 0.25
        rows.append([T0 + 10 * (i + 1), o, o + 1, o - 1, o + 0.25, 1000, 0, 500, 500, 900, 1])
    return pd.DataFrame(rows, columns=COLS).astype({c: float for c in ("open", "high", "low", "close")})


def minutes(d):
    g = d.groupby((d["time"] - 1) // 60 * 60)
    return pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                         "close": g["close"].last(), "volume": g["volume"].sum()}).reset_index()


def spoil(d, i, h=7126.0, lo=7038.75, v=726079):
    d.loc[i, ["high", "low"]] = [h, lo]
    d.loc[i, "volume"] = v
    return d


def test_a_news_bar_backed_by_trades_is_not_touched():
    d = spoil(frame(), 120, v=60000)
    d.loc[120, "tick_count"] = 30000
    assert not F.flag(d).any()
    d.loc[120, "tick_count"] = 0                              # tick-dead session: 60x the volume still happens for real
    assert not F.flag(d).any()


def test_the_minute_overrules_a_tick_poor_bar_and_catches_a_small_false_one():
    real = spoil(frame(), 120, 7090.0, 7060.0, 90000)
    real.loc[120, "tick_count"] = 10
    assert F.flag(real).any() and not F.flag(real, "ES", minutes(real)).any()
    good = frame()
    small = spoil(good.copy(), 120, 7085.0, 7066.0, 15000)
    small.loc[120, "tick_count"] = 900
    assert not F.flag(small).any()
    assert list(np.flatnonzero(F.flag(small, "ES", minutes(good)))) == [120]


def test_rebuilt_from_the_minute():
    good = frame()
    good.loc[120, "high"] = 7080.0                            # this bar made the minute's high
    fixed, log = F.rebuild(spoil(good.copy(), 120), "ES", minutes(good))
    assert fixed.loc[120, ["high", "volume"]].tolist() == [7080.0, 1000]
    assert fixed.loc[120, "low"] == min(good.loc[120, "open"], good.loc[120, "close"]) and log[0]["low_could_be"] is not None
    pd.testing.assert_frame_equal(fixed.drop(index=120), good.drop(index=120), check_dtype=False)


def test_newest_bar_without_a_minute_or_on_another_contract_gets_no_invented_wick():
    good = frame()
    bad = spoil(good.copy(), 239)
    other = minutes(good)
    other[["open", "high", "low", "close"]] += 68             # next contract
    for one in (None, other):
        fixed, log = F.rebuild(bad, "ES", one)
        o, c = good.loc[239, "open"], good.loc[239, "close"]
        assert fixed.loc[239, ["high", "low", "volume"]].tolist() == [max(o, c), min(o, c), 1000]
        assert log[0]["source"] == "open/close only"


def test_import_cleans_the_frame_and_the_capture_file(tmp_path, monkeypatch):
    monkeypatch.setattr(I, "UP", str(tmp_path))
    monkeypatch.setattr(I, "log", lambda m: None)
    good = frame()
    minutes(good).to_csv(tmp_path / "NOADJ_ES_1m_ETH.csv", index=False)
    p = tmp_path / "ES_10s.csv"
    spoil(good.copy(), 120).to_csv(p, index=False)
    before = p.read_bytes().splitlines()
    out = I.fix_false_bars(pd.read_csv(p), str(p), "ES", "10s")
    assert not F.flag(out).any() and out.loc[120, "volume"] == 1000
    after = p.read_bytes().splitlines()
    assert [i for i, (a, b) in enumerate(zip(before, after)) if a != b] == [121] and len(before) == len(after)
    assert json.loads((tmp_path / "_false_bars.jsonl").read_text())["before"] == [7126.0, 7038.75, 726079.0]
    assert I.fix_false_bars(pd.read_csv(p), str(p), "ES", "10s")["volume"].max() == 1000      # second run: nothing left
    assert len((tmp_path / "_false_bars.jsonl").read_text().splitlines()) == 1


def test_patch_leaves_a_row_that_no_longer_holds_the_false_values(tmp_path):
    p = tmp_path / "ES_10s.csv"
    frame().to_csv(p, index=False)
    raw = p.read_bytes()
    st = R.patch_false_bars(str(p), [{"time": T0 + 10, "before": [1, 1, 1], "after": [2, 2, 2]}])
    assert st["patched"] == 0 and p.read_bytes() == raw
