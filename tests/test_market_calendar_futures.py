"""api/market_calendar.futures_open: hours of the CME index futures, without the engine (the position guard calls it every 20 s)."""
import datetime as dt
import os
import subprocess
import sys

from api import market_calendar as MC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_same_holidays_as_the_engine_calendar():
    from augur_engine import session_calendar as SC
    mourning = {dt.date(2018, 12, 5), dt.date(2025, 1, 9)}          # one-off stock closures: no yearly rule knows them
    d = dt.date(2022, 1, 1)
    while d < dt.date(2041, 1, 1):
        if d.weekday() < 5 and d not in mourning:
            at = lambda h, m: MC.futures_open(dt.datetime(d.year, d.month, d.day, h, m))
            closed, short = d in SC.closed_days(d.year), SC.holiday_close(d)
            assert at(10, 0) is not closed, d
            if not closed:
                assert at(12, 59) and at(13, 5) is (short is None), d
                assert at(15, 0) is (short is None and MC.session_close_et(d) == "16:00"), d
        d += dt.timedelta(days=1)


def test_week_pause_and_reopen():
    at = lambda *t, **k: MC.futures_open(dt.datetime(*t), **k)
    assert not at(2026, 12, 19, 12, 0) and not at(2026, 12, 20, 17, 59) and at(2026, 12, 20, 18, 0)
    assert at(2026, 12, 21, 16, 59) and not at(2026, 12, 21, 17, 0) and at(2026, 12, 21, 18, 0) and not at(2026, 12, 18, 17, 0)
    assert not at(2026, 12, 21, 18, 4, reopen_minute=5) and at(2026, 12, 21, 18, 5, reopen_minute=5)
    assert at(2026, 12, 24, 13, 14) and not at(2026, 12, 24, 13, 15) and not at(2026, 12, 24, 18, 30)
    assert not at(2028, 12, 24, 18, 30)                             # Sunday evening before a Monday Christmas


def test_it_does_not_load_the_engine():
    code = ("import sys, datetime as dt; from api import market_calendar as M; M.futures_open(dt.datetime(2026, 12, 28, 10)); "
            "sys.exit(any(m.startswith(('augur_engine', 'numpy', 'pandas')) for m in sys.modules))")
    assert subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT).returncode == 0
