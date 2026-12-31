"""Board 460 point 19: no real ORB entry on a first bar that is not Webull's. No network."""
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from api import cloud_signal as cs
from api import first_bar as fb
from api import live_copy as lc

NY = ZoneInfo("America/New_York")
LAST = datetime(2026, 11, 18, 9, 30, tzinfo=NY)
NOOP = lambda *a, **k: None  # noqa: E731


def days(n):
    out, d = [], LAST
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


def bars(which, vol=1000.0, count=3, px=600.12):
    return pd.DataFrame([{"time": int((d + timedelta(minutes=5 * i)).timestamp()), "open": px, "high": px,
                          "low": px, "close": px, "volume": vol} for d in which for i in range(count)])


NOW = LAST.replace(hour=10)


def test_all_webull_is_free_and_one_yahoo_day_blocks_until_it_leaves(tmp_path):
    d, o = days(30), str(tmp_path)
    m = bars(d)
    fb.record(m, m, "webull", o)
    assert fb.why_not(o, NOW) is None
    rec = fb.read(o)
    rec["src"][d[-21].strftime("%Y-%m-%d")][0] = "yfinance"          # the 20th day before today
    (tmp_path / fb.FILE).write_text(json.dumps(rec))
    assert "did not come from Webull" in fb.why_not(o, NOW)
    rec["src"][d[-21].strftime("%Y-%m-%d")][0] = "webull"
    rec["src"][d[-22].strftime("%Y-%m-%d")][0] = "yfinance"          # the 21st: no longer in the average
    (tmp_path / fb.FILE).write_text(json.dumps(rec))
    assert fb.why_not(o, NOW) is None


def test_yahoo_first_today_blocks_the_whole_day_even_after_webull_replaced_it(tmp_path):
    d, o = days(25), str(tmp_path)
    fb.record(bars(d[:-1]), bars(d[:-1]), "webull", o)
    assert "today's first bar is not known" in fb.why_not(o, NOW)
    fb.record(bars(d[-1:], 2500.0), pd.concat([bars(d[:-1]), bars(d[-1:], 2500.0)]), "yfinance", o)
    assert "Yahoo" in fb.why_not(o, NOW)
    fb.record(bars(d[-3:]), bars(d), "webull", o)
    assert "Yahoo" in fb.why_not(o, NOW)
    n = LAST + timedelta(days=1)                                     # tomorrow the replaced bar is good
    fb.record(bars([n]), bars(d + [n]), "webull", o)
    assert fb.why_not(o, n.replace(hour=10)) is None


def test_unknown_missing_changed_or_unreadable_is_no(tmp_path):
    d, o = days(25), str(tmp_path)
    assert fb.why_not(o, NOW)                                        # no file
    fb.record(bars(d[-3:]), bars(d), "webull", o)
    assert "18 day(s)" in fb.why_not(o, NOW)
    fb.record(bars(d), bars(d), "webull", o)
    assert fb.why_not(o, NOW) is None
    changed = bars(d)
    changed.loc[changed["time"] == int(d[-5].timestamp()), "volume"] = 9.0
    fb.record(bars(d[-1:]), changed, "webull", o)                    # another writer touched a day
    assert "(1 day(s))" in fb.why_not(o, NOW)
    fb.record(bars(d), bars(d), "webull", o)
    gone = bars(d)
    fb.record(bars(d[-1:]), gone[gone["time"] != int(d[-2].timestamp())], "webull", o)
    assert fb.why_not(o, NOW)                                        # a session without its first bar
    (tmp_path / fb.FILE).write_text("{")
    assert fb.why_not(o, NOW)
    fb.record(None, None, "webull", o, log=NOOP)                     # never raises


def test_the_fetch_writes_it(tmp_path, monkeypatch):
    d = days(25)
    paths = cs._paths(str(tmp_path))
    monkeypatch.setattr(cs, "_PROVISIONAL_GUARD_ON", False)
    monkeypatch.setattr(cs, "_wall_epoch", lambda: NOW.timestamp())
    monkeypatch.setattr(cs, "_fetch_webull", lambda tf, log=print: bars(d))
    _m, source, ok = cs.fetch_and_merge("5m", paths, log=NOOP)
    assert (source, ok) == ("webull", True) and fb.why_not(paths["ohlc_dir"], NOW) is None


def test_seed_marks_only_checked_days_without_yahoos_long_decimals(tmp_path):
    d, o = days(25), str(tmp_path)
    m = pd.concat([bars(d[:5], px=600.1199951171875), bars(d[5:])])
    m.to_csv(tmp_path / "QQQ_5m.csv", index=False)
    done = fb.seed(o, d[0].strftime("%Y-%m-%d"), d[-2].strftime("%Y-%m-%d"), log=NOOP)
    assert done == [x.strftime("%Y-%m-%d") for x in d[5:-1]]
    assert fb.why_not(o, NOW)                                        # today itself is never seeded here


@pytest.mark.parametrize("hm,rings", [((9, 33), 0), ((9, 45), 1)])
def test_the_copy_opens_nothing_and_says_it_once(tmp_path, monkeypatch, hm, rings):
    monkeypatch.setitem(cs.DEFAULT_PATHS, "ohlc_dir", str(tmp_path))
    told = []
    monkeypatch.setattr(lc, "_tell", lambda st, key, *a: told.append(key))
    why = lc.first_bar_block({}, LAST.replace(hour=hm[0], minute=hm[1]), NOOP)
    assert why.startswith(lc.FIRST_BAR) and told == ["first_bar"] * rings
    lc.entry_lost({}, [{"leg": "ORB_R6", "event": "ENTRY"}], why, log=NOOP)
    assert told == ["first_bar"] * rings


def test_a_fault_while_writing_never_stops_or_delays_the_fetch(tmp_path, monkeypatch):
    d, calls = days(25), []
    paths = cs._paths(str(tmp_path))
    monkeypatch.setattr(cs, "_PROVISIONAL_GUARD_ON", False)
    monkeypatch.setattr(cs, "_wall_epoch", lambda: NOW.timestamp())
    monkeypatch.setattr(cs, "_fetch_webull", lambda tf, log=print: bars(d))

    def locked(*a):
        calls.append(a)
        raise PermissionError("locked")
    monkeypatch.setattr(fb.os, "replace", locked)
    monkeypatch.setattr(cs.qp, "_replace_with_retry", lambda *a, **k: True)
    lines = []
    merged, source, ok = cs.fetch_and_merge("5m", paths, log=lines.append)
    assert (source, ok, len(merged)) == ("webull", True, 75) and len(calls) == 1
    assert any("not recorded" in s for s in lines) and fb.why_not(paths["ohlc_dir"], NOW)


@pytest.mark.parametrize("rec", [{"src": {}, "sessions": 5}, {"src": {"2026-11-18": 5}, "sessions": ["2026-11-18"] * 21},
                                 {"src": {}, "sessions": [1, 2]}, {"src": {}, "sessions": None}, []])
def test_an_odd_record_is_no_entry_and_never_raises(tmp_path, monkeypatch, rec):
    monkeypatch.setitem(cs.DEFAULT_PATHS, "ohlc_dir", str(tmp_path))
    monkeypatch.setattr(lc, "_tell", NOOP)
    (tmp_path / fb.FILE).write_text(json.dumps(rec))
    assert lc.first_bar_block({}, NOW, NOOP).startswith(lc.FIRST_BAR)


def test_whatever_raises_before_the_stop_watch_is_only_no_entry(monkeypatch):
    monkeypatch.setenv("EDGELOG_QQQ_ROLE", "live_copy")

    def boom(*a, **k):
        raise TypeError("odd")
    for name in ("_block_entries", "_watch_note", "_tell"):
        monkeypatch.setattr(lc, name, boom)
    lines = []
    assert "failed" in lc.block_entries({}, {}, NOW, log=lines.append)
    assert lc.watch_note({}, {}, NOW, log=lines.append) is None
    lc.entry_lost({}, [{"leg": "ORB_R6", "event": "ENTRY"}], "x", log=lines.append)
    assert len([s for s in lines if "TypeError" in s]) == 5
