import datetime as dt

from tools import nt_incomplete_alert as A

BAD = "INCOMPLETE: still not Realtime -> EdgeLogNOISE, EdgeLogENGUQ1m"
GOOD = "healthy: bridge up, all expected strategies Realtime (EdgeLogNOISE, EdgeLogENGUQ1m)"


def run(lines, st=None, ok=True):
    st = {} if st is None else st
    ev = A.walk(lines, st, lambda k, m: ok)
    return [e[1] for e in ev], st


def every3(day, h0, m0, n, text=BAD):
    t = dt.datetime.strptime("%s %02d:%02d:00" % (day, h0, m0), "%Y-%m-%d %H:%M:%S")
    return ["%s  %s" % ((t + dt.timedelta(minutes=3 * i)).strftime("%Y-%m-%d %H:%M:%S"), text) for i in range(n)]


def test_two_session_outage_pushes_once_per_session_not_every_pass():
    # 12-22 07:53 -> 14:15 failing, night mode, 12-23 07:31 -> 14:15 failing (the real outage, ~250 lines)
    lines = (every3("2026-12-22", 7, 50, 1, GOOD) + every3("2026-12-22", 7, 53, 127)
             + ["2026-12-22 14:17:03  night mode until Wed 05:45 - not touching NinjaTrader"]
             + every3("2026-12-23", 7, 31, 135))
    kinds, _ = run(lines)
    assert kinds == ["down", "down"]


def test_back_push_when_it_recovers():
    kinds, st = run(every3("2026-12-22", 7, 53, 8) + every3("2026-12-22", 8, 20, 1, GOOD))
    assert kinds == ["down", "back"] and st["start"] is None


def test_quiet_before_15_minutes_and_on_a_short_blip():
    assert run(every3("2026-12-22", 7, 53, 4) + every3("2026-12-22", 8, 5, 1, GOOD))[0] == []


def test_quiet_outside_the_session_and_on_a_holiday():
    assert run(every3("2026-12-22", 5, 0, 20))[0] == []          # 07:00-08:00 ET, before the open
    assert run(every3("2026-12-25", 8, 0, 20))[0] == []          # Christmas
    assert run(every3("2026-12-24", 11, 30, 20))[0] == []        # after the 13:00 ET half-day close


def test_summer_time_uses_new_york_clock():
    # 2027-06-15 07:00 MST = 10:00 EDT (inside); the old +2 h rule would say 09:00 (outside)
    assert run(every3("2027-06-15", 6, 45, 10))[0] == ["down"]


def test_silence_starts_a_fresh_outage():
    # failing at 16:23 after the close, nothing logged overnight, failing again next morning
    lines = every3("2026-12-17", 16, 23, 3) + every3("2026-12-18", 7, 38, 7)
    kinds, st = run(lines)
    assert kinds == ["down"] and st["start"].startswith("2026-12-18T07:38")


def test_failed_push_is_retried_at_the_next_failing_line():
    lines = every3("2026-12-22", 7, 53, 7)
    kinds, st = run(lines, ok=False)
    assert kinds == ["down", "down"] and st["pushed"] is False


def test_state_survives_between_runs_so_a_long_outage_is_not_re_pushed():
    lines = every3("2026-12-22", 7, 53, 127)
    st = {}
    out = []
    for i in range(0, len(lines), 10):                     # the tool runs every ~30 min on new lines only
        out += run(lines[i:i + 10], st)[0]
    assert out == ["down"]
