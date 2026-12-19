"""CLOSEFETCH (api/close_fetch.py): close-anchored 1 s fetch + two-identical-reads guard.
Reads at FAST_READS_S (board 203, 12-18); a failed read is retried FAST_RETRY_S later."""
import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd

from api import close_fetch as cf
from api import market_calendar

ET = ZoneInfo("US/Eastern")
RTH_OPEN = dt.time(9, 30)


def _et(y, mo, d, h, mi, s=0.0):
    return dt.datetime(y, mo, d, h, mi, tzinfo=ET) + dt.timedelta(seconds=s)


def _sim(close, appear_at=None, fail_at=(), last_fetch_before=None, until=60.0, step=0.25,
         guard=True, change_first=False, rowfn=None):
    """Drive the clock + guard around one 5m close. Returns (clock, merged_at_s, calls, log).
    appear_at = seconds after close the bar shows in the REST reply (None = never)."""
    logs = []
    clock = cf.CloseFetchClock(RTH_OPEN, market_calendar, log=logs.append)
    cur = {"t": 0.0}
    g = cf.ProvisionalBarGuard(stable_s=5.0, clock=lambda: cur["t"])
    slot = int((close - dt.timedelta(minutes=5)).timestamp())
    base = 1_000_000.0
    if last_fetch_before is not None:
        clock.last_fetch_wall = base - last_fetch_before
    newest = slot - 300
    merged_at, fetch_times, reads = None, [], 0
    t = 0.0
    while t <= until:
        now_et = close + dt.timedelta(seconds=t)
        wall = base + t
        cur["t"] = t
        if clock.decide(now_et, wall, newest):
            fetch_times.append(t)
            if any(abs(t - f) < 1e-9 for f in fail_at):
                clock.after_fetch(False, newest, wall)
            else:
                rows = [{"time": slot - 300, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}]
                if appear_at is not None and t >= appear_at:
                    reads += 1
                    c = 2.0 if (change_first and reads == 1) else 3.0
                    v = 9
                    if rowfn is not None:
                        c, v = rowfn(t)
                    rows.append({"time": slot, "open": 1, "high": 4, "low": 1, "close": c, "volume": v})
                fresh = pd.DataFrame(rows)
                if guard:
                    fresh = g.filter("5m", fresh, newest, log=logs.append)
                if fresh["time"].max() >= slot and merged_at is None:
                    merged_at = t
                    newest = slot
                clock.after_fetch(True, newest, wall)
        t = round(t + step, 6)
    return clock, merged_at, fetch_times, logs


CLOSE = _et(2026, 11, 20, 10, 5)       # a Friday session


def test_merges_two_seconds_after_close_with_guard():
    clock, merged, calls, logs = _sim(CLOSE, appear_at=0.77)
    assert merged == 6.25                        # first read +1, identical at +3 and +6.2 -> merged
    assert calls == [1.0, 3.0, 6.25, 36.25]      # three reads, then the 30 s clock
    assert clock.state == "merged"
    assert any("CLOSEFETCH" in x and "3 fast call(s)" in x for x in logs)


def test_clock_drift_last_fetch_close_minus_1():
    _, merged, calls, _ = _sim(CLOSE, appear_at=0.77, last_fetch_before=1.0)
    assert merged == 6.25


def test_clock_drift_last_fetch_close_minus_29():
    # the 30 s clock would fire at +1 anyway; fast path merges at +6.2, not +31
    _, merged, calls, _ = _sim(CLOSE, appear_at=0.77, last_fetch_before=29.0)
    assert merged == 6.25


def test_missed_bar_falls_back_and_slow_clock_picks_it_up():
    clock, merged, calls, logs = _sim(CLOSE, appear_at=25.0, until=90.0)
    fast = [c for c in calls if 1.0 <= c <= 20.0]
    assert len(fast) <= cf.FAST_MAX_CALLS_PER_BAR
    assert not [c for c in calls if 20.0 < c < 46.0]   # back on the 30 s clock after +20
    assert merged is not None and merged > 20.0
    assert any("window closed" in x for x in logs)


def test_provisional_change_waits_for_two_identical():
    _, merged, calls, logs = _sim(CLOSE, appear_at=0.77, change_first=True)
    assert merged == 8.5                          # +1 (c=2) held, +3 (c=3) changed, stable to +8.3
    assert any("provisional bar changed" in x for x in logs)


def test_one_429_is_retried_in_the_window():
    """12-14: one failed read left every bar to the 30 s clock -> orders 38-45 s late."""
    clock, merged, calls, logs = _sim(CLOSE, appear_at=0.77, fail_at=(1.0,), until=75.0)
    assert [c for c in calls if c > 0][:2] == [1.0, 3.5]        # retried 2.5 s later
    assert clock.state == "merged" and merged == 8.5


def test_three_failed_reads_fall_back_and_still_picked_up():
    clock, merged, calls, logs = _sim(CLOSE, appear_at=0.77, fail_at=(1.0, 3.5, 6.0), until=75.0)
    assert clock.state == "fallback:fetch error"
    assert not [c for c in calls if 6.0 < c < 36.0]
    assert merged is not None and merged >= 61.0   # two slow reads 30 s apart
    assert any("fetch error" in x for x in logs)


def test_no_free_running_read_in_the_last_seconds_before_a_close():
    clock = cf.CloseFetchClock(RTH_OPEN, market_calendar, log=lambda *_: None)
    clock.last_fetch_wall = 0.0                    # long overdue
    for s, due in ((-13.0, True), (-11.9, False), (-0.1, False), (0.5, False), (1.0, True)):
        c = cf.CloseFetchClock(RTH_OPEN, market_calendar, log=lambda *_: None)
        assert c.decide(CLOSE + dt.timedelta(seconds=s), 1000.0, None) is due, s
    # the opening bell is not a 5m bar's close: nothing to wait for
    c = cf.CloseFetchClock(RTH_OPEN, market_calendar, log=lambda *_: None)
    assert c.decide(_et(2026, 11, 20, 9, 30, 0.5), 1000.0, None) is True


def test_half_day_last_bar_is_anchored():
    close = _et(2026, 11, 27, 13, 0)              # half day: closes 13:00
    clock = cf.CloseFetchClock(RTH_OPEN, market_calendar, log=lambda *_: None)
    assert clock.fast_slot(close + dt.timedelta(seconds=1)) is not None
    assert clock.fast_slot(_et(2026, 11, 27, 13, 5, 1)) is None   # after the half-day close
    _, merged, _, _ = _sim(close, appear_at=0.77)
    assert merged == 6.25


def test_no_fast_fetch_outside_session():
    clock = cf.CloseFetchClock(RTH_OPEN, market_calendar, log=lambda *_: None)
    for when in (_et(2026, 11, 20, 9, 30, 1),     # 09:25 slot is pre-open
                 _et(2026, 11, 20, 16, 5, 1),     # after the close
                 _et(2026, 11, 26, 10, 5, 1),     # Thanksgiving
                 _et(2026, 11, 21, 10, 5, 1)):    # Saturday
        assert clock.fast_slot(when) is None
    assert clock.fast_slot(_et(2026, 11, 20, 9, 35, 1)) is not None   # first bar
    assert clock.fast_slot(_et(2026, 11, 20, 16, 0, 1)) is not None   # last bar


def test_call_count_cap(monkeypatch):
    monkeypatch.setattr(cf, "FAST_MAX_CALLS_PER_BAR", 4)
    clock, merged, calls, logs = _sim(CLOSE, appear_at=None, until=19.0)
    assert clock.calls == 4 and clock.day_calls == 4
    assert any("call cap" in x for x in logs)


def test_sleep_cap_never_skips_window():
    clock = cf.CloseFetchClock(RTH_OPEN, market_calendar, log=lambda *_: None)
    assert abs(clock.sleep_cap(_et(2026, 11, 20, 10, 4, 50)) - 11.0) < 1e-6
    assert clock.sleep_cap(_et(2026, 11, 20, 10, 5, 3)) == 0.05      # window open, no read yet
    assert clock.decide(CLOSE + dt.timedelta(seconds=3.1), 1000.0, None)
    assert abs(clock.sleep_cap(CLOSE + dt.timedelta(seconds=3.2)) - 3.0) < 1e-6   # next: +6.2


def test_guard_passes_bars_already_cached():
    now = {"t": 0.0}
    g = cf.ProvisionalBarGuard(stable_s=5.0, clock=lambda: now["t"])
    fresh = pd.DataFrame([{"time": 100, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}])
    assert len(g.filter("5m", fresh, 100)) == 1
    assert len(g.filter("5m", fresh, 99)) == 0
    now["t"] = 4.9
    assert len(g.filter("5m", fresh, 99)) == 0     # identical but only 4.9 s
    now["t"] = 5.0
    assert len(g.filter("5m", fresh, 99)) == 1


def test_changes_at_2s_and_4s_not_accepted_until_stable_5s():
    # close moves at +2 and again at +4 -> the last change is read at +6.2, so merge at +11.5
    _, merged, _, logs = _sim(CLOSE, appear_at=0.77,
                              rowfn=lambda t: (3.0 if t < 2 else 3.05 if t < 4 else 3.1, 9))
    assert merged == 11.5
    assert sum("provisional bar changed" in x for x in logs) == 2


def test_volume_only_change_counts_as_changed():
    _, merged, _, logs = _sim(CLOSE, appear_at=0.77, rowfn=lambda t: (3.0, 9 if t < 3 else 12))
    assert merged == 8.5                          # volume moves at +3 -> stable to +8.3
    assert any("provisional bar changed" in x for x in logs)


def test_stable_gap_is_config(monkeypatch):
    monkeypatch.setenv("EDGELOG_BAR_STABLE_S", "8")
    assert cf.ProvisionalBarGuard().stable_s == 8.0
    monkeypatch.setenv("EDGELOG_BAR_STABLE_S", "junk")
    assert cf.ProvisionalBarGuard().stable_s == cf.STABLE_S == 5.0
    monkeypatch.setenv("EDGELOG_BAR_STABLE_S", "0.2")
    assert cf.ProvisionalBarGuard().stable_s == 5.0
