"""tools/refresh_resampled_masters.py re-derives the 15m/30m/60m/2m non-adjusted masters from
their 5m/1m parents, and must never write a bucket that isn't fully closed out yet -- the same
"never save a still-forming bar" hazard tools/refresh_noadj_yahoo.py already had to guard
against (see that file's own header and tests/test_refresh_noadj_yahoo.py). This file tests the
pure bucketing/aggregation functions directly on small synthetic 5m/1m frames: no network, no
real master files, no sqlite. It covers both resample methods the module uses (GRID for
15m/30m/60m, ROW-COUNT for 2m -- see refresh_resampled_masters.py's module docstring for why
there are two), the open=first/volume=sum aggregation rule, and the drop-incomplete-tail rule
on both a full 09:30-16:00 session and a short (early-close) session.
"""
import os
import importlib.util

import numpy as np
import pandas as pd
import pytest

# Load THIS checkout's file by path (matches tests/test_refresh_noadj_yahoo.py's own
# convention) so an earlier test's `tools` package left in sys.modules never shadows it.
_SPEC = importlib.util.spec_from_file_location(
    "_refresh_resampled_masters_under_test",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "refresh_resampled_masters.py"))
R = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(R)


ET = "US/Eastern"


def _epoch(date_str, hh, mm):
    return int(pd.Timestamp(f"{date_str} {hh:02d}:{mm:02d}:00", tz=ET).timestamp())


def _session_5m_bars(date_str, start_hm, n_bars, base_price=100.0):
    """n_bars consecutive 5m bars starting at start_hm=(hh,mm) on date_str. Each bar's open
    equals its own sequence number (so "open is the first bar's open" is easy to assert),
    high = open+1, low = open-1, close = open+0.5, volume = 10 per bar (so a full 6-bar 30m
    bucket sums to 60, a full 12-bar 60m bucket sums to 120)."""
    hh, mm = start_hm
    rows = []
    for i in range(n_bars):
        t_min = hh * 60 + mm + 5 * i
        h, m = divmod(t_min, 60)
        t = _epoch(date_str, h, m)
        o = base_price + i
        rows.append({"time": t, "open": o, "high": o + 1, "low": o - 1, "close": o + 0.5, "volume": 10})
    return pd.DataFrame(rows)


def _session_1m_bars(date_str, start_hm, n_bars, base_price=100.0):
    hh, mm = start_hm
    rows = []
    for i in range(n_bars):
        t_min = hh * 60 + mm + i
        h, m = divmod(t_min, 60)
        t = _epoch(date_str, h, m)
        o = base_price + i
        rows.append({"time": t, "open": o, "high": o + 1, "low": o - 1, "close": o + 0.5, "volume": 1})
    return pd.DataFrame(rows)


# ── GRID method (15m/30m/60m) ─────────────────────────────────────────────────────────
def test_full_session_30m_buckets_and_aggregation():
    """A full 09:30-16:00 RTH session (78 5m bars) resamples to 13 clean 30m buckets. Each
    bucket's open is its first sub-bar's open, its volume is the sum of its 6 sub-bars."""
    day = _session_5m_bars("2026-01-05", (9, 30), 78)
    out = R.resample_grid(day, 30)
    assert len(out) == 13
    # first bucket: sub-bars 0..5, open = bar0's open (100), volume = 6*10
    first = out.iloc[0]
    assert first["time"] == _epoch("2026-01-05", 9, 30)
    assert first["open"] == 100.0
    assert first["volume"] == 60
    assert first["high"] == day.iloc[0:6]["high"].max()
    assert first["low"] == day.iloc[0:6]["low"].min()
    assert first["close"] == day.iloc[5]["close"]     # last sub-bar's close
    # a middle bucket lines up on the fixed 09:30-anchored grid
    third = out.iloc[2]
    assert third["time"] == _epoch("2026-01-05", 10, 30)


def test_full_session_60m_buckets_and_aggregation():
    day = _session_5m_bars("2026-01-05", (9, 30), 78)
    out = R.resample_grid(day, 60)
    assert len(out) == 7   # 78 bars / 12 per 60m bucket, with a short last bucket (6 bars)
    first = out.iloc[0]
    assert first["time"] == _epoch("2026-01-05", 9, 30)
    assert first["open"] == 100.0
    assert first["volume"] == 120        # 12 sub-bars * 10


def test_short_early_close_session_keeps_its_own_partial_last_bucket():
    """A short session (early close) that is NOT the last day in the file still gets its own
    trailing partial bucket -- that bucket already has every bar the parent will ever give it
    for that day, so it is a legitimate historical bucket, not an "incomplete" one."""
    full_day = _session_5m_bars("2026-01-05", (9, 30), 78)
    short_day = _session_5m_bars("2026-01-06", (9, 30), 20)   # ends well before 16:00
    parent = pd.concat([full_day, short_day], ignore_index=True)
    out = R.resample_grid(parent, 30)
    # short day: 20 bars -> 3 full 30m buckets (18 bars) + 1 partial (2 bars)
    short_day_buckets = out[out["time"] >= _epoch("2026-01-06", 9, 30)]
    assert len(short_day_buckets) == 4
    last = short_day_buckets.iloc[-1]
    assert last["volume"] == 20          # only 2 sub-bars in the last, partial bucket


def test_drop_incomplete_tail_grid_trims_the_still_forming_bucket():
    """The LAST day in the file only has 3 of the 6 5m bars a 30m bucket needs -- that bucket
    is still forming (the parent simply hasn't produced the rest of it yet) and must be
    dropped, unlike the short-session case above which already has all its data."""
    full_day = _session_5m_bars("2026-01-05", (9, 30), 78)
    live_day = _session_5m_bars("2026-01-06", (9, 30), 3)   # only 09:30,09:35,09:40 so far
    parent = pd.concat([full_day, live_day], ignore_index=True)
    out = R.resample_grid(parent, 30)
    parent_last_t = int(parent["time"].max())
    trimmed = R._drop_incomplete_tail(out, 30, parent_last_t, parent_tf_seconds=300)
    assert trimmed["time"].max() < _epoch("2026-01-06", 9, 30)   # the 01-06 bucket is gone
    assert len(trimmed) == len(out) - 1


def test_drop_incomplete_tail_is_a_no_op_when_the_last_bucket_is_actually_closed():
    full_day = _session_5m_bars("2026-01-05", (9, 30), 78)
    out = R.resample_grid(full_day, 30)
    parent_last_t = int(full_day["time"].max())
    trimmed = R._drop_incomplete_tail(out, 30, parent_last_t, parent_tf_seconds=300)
    assert len(trimmed) == len(out)   # nothing trimmed -- the parent's last 5m bar closes the window


def test_an_rth_sessions_last_60m_bucket_is_closed_at_the_1600_close():
    """15:30-16:00 is the whole last 60m bucket of an RTH day. With the session close it is complete once the
    15:55 bar is in; without it (an ETH-style grid) it would wait for 16:30 and be held back (TBIS 10-15)."""
    day = _session_5m_bars("2026-01-05", (9, 30), 78)
    out = R.resample_grid(day, 60)
    last_t = int(day["time"].max())
    assert len(R._drop_incomplete_tail(out, 60, last_t, 300, session_close=R.RTH_CLOSE)) == len(out) == 7
    assert len(R._drop_incomplete_tail(out, 60, last_t, 300)) == 6
    live = R.resample_grid(day[day["time"] < _epoch("2026-01-05", 15, 50)], 60)   # 15:50 bar still to come
    assert len(R._drop_incomplete_tail(live, 60, _epoch("2026-01-05", 15, 45), 300, session_close=R.RTH_CLOSE)) == 6


def test_a_cme_holiday_sessions_last_60m_bucket_is_closed_at_the_1300_halt():
    """Thanksgiving 2026-11-26: the CME halts at 13:00 ET and the 5m parent ends 12:55. Its 12:30 60m bucket is
    complete (it used to "run to 13:30" and be dropped); one bar earlier it is still forming. Before 2012-09-03 the
    halt was 11:30 ET, on the 60m grid, so 2011-11-24's 10:30 bucket is complete once the 11:25 bar is in (review
    10-19)."""
    day = _session_5m_bars("2026-11-26", (9, 30), 42)
    out = R.resample_grid(day, 60)
    assert len(out) == 4
    assert len(R._drop_incomplete_tail(out, 60, int(day["time"].max()), 300, session_close=R.RTH_CLOSE)) == 4
    assert len(R._drop_incomplete_tail(out, 60, _epoch("2026-11-26", 12, 50), 300, session_close=R.RTH_CLOSE)) == 3
    assert len(R._drop_incomplete_tail(R.resample_grid(day, 30), 30, int(day["time"].max()), 300,
                                       session_close=R.RTH_CLOSE)) == 7
    old = _session_5m_bars("2011-11-24", (9, 30), 24)                  # 09:30-11:25: 11:30 sits on the 09:30 grid
    out = R.resample_grid(old, 60)
    kept = R._drop_incomplete_tail(out, 60, int(old["time"].max()), 300, session_close=R.RTH_CLOSE)
    assert len(kept) == len(out) == 2
    # the day after (13:15 early close, NYSE open) is NOT a holiday session: its 12:30 bucket still runs to 13:30
    fri = _session_5m_bars("2026-11-27", (9, 30), 45)
    out = R.resample_grid(fri, 60)
    assert len(R._drop_incomplete_tail(out, 60, int(fri["time"].max()), 300, session_close=R.RTH_CLOSE)) == len(out) - 1


def test_the_coarse_pass_keeps_a_holiday_60m_bar_the_daily_splice_already_wrote(tmp_path):
    """End to end (process_one + apply_one): the 16:15 ET daily NT splice writes Thanksgiving's four 60m bars (09:30 ..
    12:30) into the RTH 60m master; the 17:25 ET coarse pass re-derives the unsettled days from the 5m parent ending
    12:55 and must keep all four - it used to drop 12:30 and refuse with MasterShrank, every pass that evening."""
    import sqlite3
    days = list(pd.bdate_range("2026-11-12", "2026-11-26").strftime("%Y-%m-%d"))
    p5 = pd.concat([_session_5m_bars(d, (9, 30), 42 if d == "2026-11-26" else 78, 100.0 + 10 * i)
                    for i, d in enumerate(days)], ignore_index=True)
    m60 = pd.concat([R.resample_grid(p5[_et_date(p5) == d], 60) for d in days], ignore_index=True)
    m60 = m60[["time", "open", "high", "low", "close", "volume"]]
    assert len(m60) == 10 * 7 + 4
    p5.to_csv(tmp_path / "P5.csv", index=False)
    m60.to_csv(tmp_path / "M60.csv", index=False)
    con = sqlite3.connect(":memory:")
    con.execute("create table csv_files (id, rows, date_to)")
    con.execute("insert into csv_files values (1, ?, '2026-11-26')", (len(m60),))
    mrow = dict(id=1, filename="M60.csv", instrument="NQ", timeframe="60m", session="rth", source="db_noadj_rth",
                rows=len(m60), date_to="2026-11-26")
    info, existing, new_rows = R.process_one(str(tmp_path), mrow, dict(filename="P5.csv", timeframe="5m"), "grid")
    assert info["check_result"].startswith("PASS")
    R.apply_one(con, str(tmp_path), info, existing, new_rows)                     # raised MasterShrank before
    got = pd.read_csv(tmp_path / "M60.csv")
    assert len(got) == len(m60) and (got["time"].values == m60["time"].values).all()


def _et_date(df):
    return pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_convert(ET).dt.strftime("%Y-%m-%d").values


# ── ROW-COUNT method (2m) ─────────────────────────────────────────────────────────────
def test_rowcount_2m_from_1m_aggregation():
    day = _session_1m_bars("2026-01-05", (9, 30), 40)
    out = R.resample_rowcount(day, 2, 1)
    assert len(out) == 20   # 40 1m bars / 2 per 2m bucket
    first = out.iloc[0]
    assert first["time"] == _epoch("2026-01-05", 9, 30)
    assert first["open"] == 100.0        # first sub-bar's open
    assert first["volume"] == 2          # 2 sub-bars * 1
    assert first["_n"] == 2


def test_rowcount_drop_incomplete_tail():
    """Only 1 of the 2 rows the final 2m bucket needs has arrived -- drop it."""
    day = _session_1m_bars("2026-01-05", (9, 30), 41)   # odd count -> last bucket has 1 row
    out = R.resample_rowcount(day, 2, 1)
    assert int(out.iloc[-1]["_n"]) == 1
    trimmed = R._drop_incomplete_tail(out, 2, int(day["time"].max()), parent_tf_seconds=60, ratio=2)
    assert len(trimmed) == len(out) - 1
    assert int(trimmed.iloc[-1]["_n"]) == 2


def test_rowcount_full_bucket_not_dropped():
    day = _session_1m_bars("2026-01-05", (9, 30), 40)    # even count -> last bucket is full
    out = R.resample_rowcount(day, 2, 1)
    trimmed = R._drop_incomplete_tail(out, 2, int(day["time"].max()), parent_tf_seconds=60, ratio=2)
    assert len(trimmed) == len(out)


def test_rowcount_restarts_each_session_day():
    """A new day always starts a fresh group, regardless of how the previous day's row count
    ended -- an odd-length day must not bleed its leftover row into the next day's first
    bucket."""
    day1 = _session_1m_bars("2026-01-05", (9, 30), 3)     # 1 full bucket + 1 leftover row
    day2 = _session_1m_bars("2026-01-06", (9, 30), 2, base_price=200.0)
    parent = pd.concat([day1, day2], ignore_index=True)
    out = R.resample_rowcount(parent, 2, 1)
    day2_bucket = out[out["time"] == _epoch("2026-01-06", 9, 30)].iloc[0]
    assert day2_bucket["open"] == 200.0   # not contaminated by day1's leftover row
    assert day2_bucket["_n"] == 2


# ------------------------------------------------------------- the contract-roll guard

def test_a_coarse_bucket_does_not_catch_a_carry_sized_jump_on_its_own():
    """WHY the resample tool asks the PARENT instead of testing its own output.

    The roll guard's "is this an extreme move for this bar size" test loses its bite as bars
    get coarser: a 30-minute bar's ordinary body is already large enough that a carry-sized
    jump no longer stands ten standard deviations clear of it. This is the real 2026-09-14 NQ
    30m bucket, and it is NOT flagged - which is exactly why the tool tests the 5m parent.
    """
    import datetime as dt
    from augur_engine import roll_guard as rg
    st = int(dt.datetime(2026, 9, 14, 11, 30,
                         tzinfo=dt.timezone(dt.timedelta(hours=-4))).timestamp())
    tf = 1800
    # Ordinary NQ 30m bodies run from about 20 to about 200 points. The guard measures the
    # spread of the PRECEDING bodies in absolute terms, so it is that range - not the
    # alternating sign - that sets the floor: a spread this wide puts ten sigma above 400
    # points, and the splice bucket's body is 377.50.
    t, o, c, v = [], [], [], []
    px = 29080.0
    for i in range(200):
        mag = 20.0 + 180.0 * ((i * 37) % 100) / 99.0
        b = mag * (1.0 if i % 2 else -1.0)
        t.append(st - (200 - i) * tf); o.append(px); px += b; c.append(px); v.append(30000)
    t.append(st); o.append(29077.00); c.append(29454.50); v.append(18996)
    splice_index = len(c) - 1
    flagged = [h["index"] for h in rg.suspect_bars(t, o, c, volumes=v)]
    assert splice_index not in flagged, "the 30m bucket was flagged; this test's premise is gone"
    # (the earliest filler bars can be flagged: they have too few predecessors to measure a
    #  spread from, and that fallback deliberately errs towards refusing. Not the point here.)


def test_the_parent_bar_that_carries_the_splice_is_caught_at_5m():
    """The same jump, on the 5m parent, IS caught - so the parent is the right thing to ask."""
    import datetime as dt
    from augur_engine import roll_guard as rg
    st = int(dt.datetime(2026, 9, 14, 11, 30,
                         tzinfo=dt.timezone(dt.timedelta(hours=-4))).timestamp())
    tf = 300
    t, o, c, v = [], [], [], []
    px = 29080.0
    for i in range(200):
        b = 18.0 * (1.0 if i % 2 else -1.0)
        t.append(st - (200 - i) * tf); o.append(px); px += b; c.append(px); v.append(700)
    t.append(st); o.append(29077.00); c.append(29454.50); v.append(18996)
    hits = rg.suspect_bars(t, o, c, volumes=v)
    assert len(hits) == 1 and hits[0]["time"] == st


def test_the_cutoff_keeps_only_buckets_that_END_before_the_flagged_parent_bar():
    """A bucket stamped 11:00 on a 30m master covers 11:00-11:29 and is clean; the 11:30
    bucket contains the splice minute and must be held back, along with everything after."""
    import datetime as dt
    st = int(dt.datetime(2026, 9, 14, 11, 30,
                         tzinfo=dt.timezone(dt.timedelta(hours=-4))).timestamp())
    tf_minutes = 30
    cutoff = st - tf_minutes * 60 + 1          # the rule the tool applies
    assert st - 1800 < cutoff                  # the 11:00 bucket is kept
    assert not st < cutoff                     # the 11:30 bucket is not
    assert not st + 1800 < cutoff              # and nothing after it either


def test_rowcount_2m_accepts_a_session_regridded_on_the_0930_grid_and_appends_by_grid(tmp_path):
    """Item 251 (12-04): a 2m session repaired on the 09:30 even grid (a 1m minute missing) failed the row-count
    reproduction check, so the nightly pass froze NQ 2m RTH from 11-25. Rows matching EITHER rule pass; the new
    tail is built by grid, so a gap day stays on even minutes."""
    days = list(pd.bdate_range("2026-11-12", "2026-11-26").strftime("%Y-%m-%d"))
    p1 = pd.concat([_session_1m_bars(d, (9, 30), 390, 100.0 + 10 * i) for i, d in enumerate(days)], ignore_index=True)
    gap_day, new_gap = days[1], days[-2]
    for d in (gap_day, new_gap):
        p1 = p1[p1["time"] != _epoch(d, 10, 1)]                                 # 10:01 missing
    p1 = p1.reset_index(drop=True)
    hist = [d for d in days if d < days[-3]]
    parts = [R.resample_grid(p1[_et_date(p1) == d], 2) if d == gap_day else R.resample_rowcount(p1[_et_date(p1) == d], 2, 1)
             for d in hist]
    m2 = pd.concat(parts, ignore_index=True)[["time", "open", "high", "low", "close", "volume"]]
    p1.to_csv(tmp_path / "P1.csv", index=False)
    m2.to_csv(tmp_path / "M2.csv", index=False)
    mrow = dict(id=1, filename="M2.csv", instrument="NQ", timeframe="2m", session="rth", source="db_noadj_rth")
    info, existing, new_rows = R.process_one(str(tmp_path), mrow, dict(filename="P1.csv", timeframe="1m"), "rowcount")
    assert info["check_result"].startswith("PASS"), info["check_result"]
    assert "on the 09:30 grid" in info["check_result"]
    odd = pd.to_datetime(new_rows["time"], unit="s", utc=True).dt.tz_convert("US/Eastern").dt.minute % 2
    assert len(new_rows) and (odd == 0).all()                                   # gap day stays even


def test_apply_one_prunes_only_its_own_dated_backups(tmp_path):
    """12-04: the keep-3 pruner deleted hand-named same-day safety copies (.bak-oddgrid-...). Only .bak-YYYYMMDD count."""
    import sqlite3
    m = tmp_path / "M.csv"
    base = pd.DataFrame({"time": [1, 2], "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1})
    base.to_csv(m, index=False)
    named = ["M.csv.bak-oddgrid-20261204", "M.csv.bak-orig-1030", "M.csv.bak-repair-20261030"]
    dated = ["M.csv.bak-20261101", "M.csv.bak-20261102", "M.csv.bak-20261103", "M.csv.bak-20261104"]
    for n in named + dated:
        (tmp_path / n).write_text("x")
    con = sqlite3.connect(":memory:")
    con.execute("create table csv_files (id, rows, date_to)")
    con.execute("insert into csv_files values (1, 2, '1970-01-01')")
    info = {"mpath": str(m), "master_id": 1, "filename": "M.csv"}
    R.apply_one(con, str(tmp_path), info, base, base.assign(time=[3, 4]))
    left = {p.name for p in tmp_path.iterdir()}
    assert set(named) <= left
    assert len([n for n in left if n.startswith("M.csv.bak-2")]) == R.KEEP_BACKUPS


@pytest.mark.parametrize("changed, stops", [("2026-12-23", False), ("2026-12-15", False), ("2026-12-14", True)])
def test_days_off_do_not_settle_a_bar_that_changed_after_the_last_build(tmp_path, changed, stops):
    """Built on 24 December, next on 5 January, the 5m file topped up first: a bar less than ten days old at the last
    build is taken over as it stands now, one that was older then still stops the file."""
    days = list(pd.bdate_range("2026-12-01", "2027-01-05").strftime("%Y-%m-%d"))
    p5 = pd.concat([_session_5m_bars(d, (9, 30), 78, 100.0 + i) for i, d in enumerate(days)], ignore_index=True)
    stored = R.resample_grid(p5[p5["time"] < _epoch("2026-12-24", 23, 0)], 15).drop(columns="_grid_key")
    stored.to_csv(tmp_path / "M15.csv", index=False)
    p5.loc[p5["time"] == _epoch(changed, 11, 0), "volume"] = 99
    p5.to_csv(tmp_path / "P5.csv", index=False)
    mrow = dict(id=1, filename="M15.csv", instrument="NQ", timeframe="15m", session="rth", source="db_noadj_rth")
    info, existing, new_rows = R.process_one(str(tmp_path), mrow, dict(filename="P5.csv", timeframe="5m"), "grid")
    assert info["check_result"].startswith("FAIL" if stops else "PASS"), info["check_result"]
    if not stops:
        got = pd.concat([existing, new_rows]).set_index("time")
        assert len(got) == len(days) * 26 and got.loc[_epoch(changed, 11, 0), "volume"] == 119


def test_a_master_held_back_by_a_contract_switch_still_settles_by_its_last_build(tmp_path, monkeypatch):
    """Held at the switch, the master's own last bar stands still while its parent runs on: the age of a bar at the last
    build then comes from the note beside the master, not from that last bar."""
    import sqlite3
    days = list(pd.bdate_range("2026-12-01", "2026-12-24").strftime("%Y-%m-%d"))
    p5 = pd.concat([_session_5m_bars(d, (9, 30), 78, 100.0 + i) for i, d in enumerate(days)], ignore_index=True)
    p5.to_csv(tmp_path / "P5.csv", index=False)
    held = _epoch("2026-12-16", 9, 30)
    R.resample_grid(p5[p5["time"] < held], 30).drop(columns="_grid_key").to_csv(tmp_path / "M30.csv", index=False)
    monkeypatch.setattr(R.roll_guard, "first_suspect_after", lambda *a, **k: {"time": held})
    con = sqlite3.connect(":memory:")
    con.execute("create table csv_files (id, rows, date_to)")
    mrow = dict(id=1, filename="M30.csv", instrument="NQ", timeframe="30m", session="rth", source="db_noadj_rth")
    prow = dict(filename="P5.csv", timeframe="5m")
    R.apply_one(con, str(tmp_path), *R.process_one(str(tmp_path), mrow, prow, "grid"))
    p5.loc[p5["time"] == _epoch("2026-12-10", 11, 0), "volume"] = 99          # 14 days old at that build
    p5.to_csv(tmp_path / "P5.csv", index=False)
    assert R.process_one(str(tmp_path), mrow, prow, "grid")[0]["check_result"].startswith("FAIL")
