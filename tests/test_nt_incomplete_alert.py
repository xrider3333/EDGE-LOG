import datetime as dt

from tools import nt_incomplete_alert as A

D = "2026-12-22 "   # a Tuesday


def rows(*pairs):
    return A.parse(["%s%s  %s" % (D, t, x) for t, x in pairs])


BAD = "INCOMPLETE: still not Realtime -> EdgeLogNOISE, EdgeLogENGUQ1m"


def at(hm):
    return dt.datetime.strptime(D + hm, "%Y-%m-%d %H:%M")


def test_pushes_once_after_15_minutes_in_session():
    r = rows(("07:50:28", "healthy: bridge up, all expected strategies Realtime"),
             ("07:53:03", "bridge up but not Realtime: EdgeLogNOISE, EdgeLogENGUQ1m"),
             ("08:09:37", BAD))
    msg, st = A.decide(r, at("08:10"), {})
    assert msg and "EdgeLogNOISE, EdgeLogENGUQ1m" in msg and "16 min" in msg
    assert A.decide(r, at("08:12"), st)[0] is None          # one push per streak


def test_quiet_before_15_minutes():
    r = rows(("07:53:03", "bridge up but not Realtime: EdgeLogNOISE"), ("08:03:37", BAD))
    assert A.decide(r, at("08:05"), {})[0] is None


def test_quiet_when_healthy_again():
    r = rows(("07:00:00", BAD), ("07:40:00", "healthy: bridge up, all expected strategies Realtime"))
    assert A.decide(r, at("07:45"), {})[0] is None


def test_quiet_outside_the_session():
    r = rows(("05:00:00", BAD), ("06:00:00", BAD))           # 07:00-08:00 ET: before the cash open
    assert A.decide(r, at("06:01"), {})[0] is None


def test_quiet_when_the_watchdog_stopped_logging():
    r = rows(("07:00:00", BAD), ("07:20:00", BAD))
    assert A.decide(r, at("07:45"), {})[0] is None


def test_a_new_streak_pushes_again():
    r1 = rows(("07:53:00", BAD), ("08:10:00", BAD))
    msg, st = A.decide(r1, at("08:10"), {})
    assert msg
    r2 = rows(("07:53:00", BAD), ("08:20:00", "healthy: bridge up"), ("09:00:00", BAD), ("09:20:00", BAD))
    assert A.decide(r2, at("09:20"), st)[0]
