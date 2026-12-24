"""tools/nt_incomplete_alert.py -- one push when NinjaTrader's strategies stay down 15+ minutes in the cash
session, and one more when they are back.

12-23 (TBIS, MANAGER): from 12-22 07:51 MST NOISE and ENGU-Q were not running in NinjaTrader for two sessions.
C:/EdgeLog/nt_recover.ps1 logged "INCOMPLETE: still not Realtime" about 1,300 times but never pushed. This reads
that log (read-only) from where it stopped last time (byte offset in the state file) and walks the lines:
  - "not Realtime" / "INCOMPLETE" lines open an outage (its first time is KEPT in the state file);
  - a "healthy: bridge up" line ends it; a "night mode until" line ends it too (NinjaTrader is shut on purpose),
    and so does 30+ minutes with no failing line (NinjaTrader or the PC off);
  - the DOWN push goes once the outage is 15+ minutes old at a failing line inside the cash session
    (09:30 ET to the day's close, America/New_York, trading days from api/market_calendar);
  - the BACK push goes when a healthy line ends an outage that was pushed.
A push counts as sent only when ntfy says so; a failed DOWN push is tried again at the next failing line.
Not covered here: "bridge unreachable" (NinjaTrader fully down) and "OUT OF SYNC" lines - those are other
failures with other alerts (nt_readiness); this tool is only for "running but strategies not Realtime".
It never touches NinjaTrader, the bridge or any order.

  python tools/nt_incomplete_alert.py                 check and push if due
  python tools/nt_incomplete_alert.py --dry-run       say what it would push; push nothing, save nothing
  python tools/nt_incomplete_alert.py --replay        walk the WHOLE log from the start, list every push it
                                                      would have sent (the test on the real log); push nothing
Proposal (not wired): run it from the watchdog's scheduled task after each recover pass.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

HOME = os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"
LOG = os.path.join(HOME, "nt_recover.log")
STATE = os.path.join(HOME, "nt_incomplete_alert.json")
MIN_OUTAGE = dt.timedelta(minutes=15)
SILENCE = dt.timedelta(minutes=30)   # no failing line for this long (NT off, PC off) = the old outage is over
FIRST_RUN_BYTES = 400_000          # first run only: read this much of the log silently to learn the current state
LOCAL = ZoneInfo("America/Phoenix")   # the PC's log clock (MST, no daylight saving)
ET = ZoneInfo("America/New_York")

_TS = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})  (.*)$")
_BAD = re.compile(r"^(?:INCOMPLETE: still not Realtime -> |bridge up but not Realtime: )(.*)$")
_GOOD = "healthy: bridge up"
_NIGHT = "night mode until"


def parse_line(ln):
    m = _TS.match(ln.rstrip("\r\n"))
    if not m:
        return None
    return dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"), m.group(2)


def in_session(t_local):
    """t_local = naive log time (MST). True inside 09:30 ET .. the day's close ET on a trading day."""
    et = t_local.replace(tzinfo=LOCAL).astimezone(ET)
    try:
        from api import market_calendar
        if not market_calendar.is_session(et.date()):
            return False
        close = market_calendar.session_close_et(et.date())
    except Exception:
        if et.weekday() >= 5:
            return False
        close = "16:00"
    ch, cm = (int(x) for x in close.split(":"))
    m = et.hour * 60 + et.minute
    return 9 * 60 + 30 <= m < ch * 60 + cm


def step(st, t, text):
    """Advance the state on one log line. -> ("down"|"back", message) or None. Pure: no I/O.
    st keys: start (iso or None), names, pushed (bool)."""
    if text.startswith(_GOOD) or text.startswith(_NIGHT):
        was = st.get("start") and st.get("pushed")
        start = st.get("start")
        st.update(start=None, names="", pushed=False)
        if was and text.startswith(_GOOD):
            s = dt.datetime.fromisoformat(start)
            mins = int((t - s).total_seconds() // 60)
            return "back", "NinjaTrader strategies running again at %s MST (were down %d min)." % (t.strftime("%a %H:%M"), mins)
        return None
    m = _BAD.match(text)
    if not m:
        return None
    last = st.get("last")
    if st.get("start") and last and t - dt.datetime.fromisoformat(last) > SILENCE:
        st.update(start=None, pushed=False)            # the watchdog was silent: count a fresh outage from here
    st["last"] = t.isoformat()
    if not st.get("start"):
        st["start"] = t.isoformat()
    st["names"] = m.group(1).strip()
    s = dt.datetime.fromisoformat(st["start"])
    if st.get("pushed") or t - s < MIN_OUTAGE or not in_session(t):
        return None
    mins = int((t - s).total_seconds() // 60)
    return "down", ("%s not running in NinjaTrader for %d min (since %s MST); the watchdog cannot start them. "
                    "Paper trades are being missed. Check the NinjaTrader Strategies tab."
                    % (st["names"], mins, s.strftime("%a %H:%M")))


def walk(lines, st, send):
    """Feed lines through step(); send(kind, msg) -> bool (True = delivered). Returns the list of events."""
    events = []
    for ln in lines:
        p = parse_line(ln)
        if not p:
            continue
        ev = step(st, *p)
        if ev:
            ok = send(*ev)
            events.append((p[0], ev[0], ev[1], ok))
            if ev[0] == "down":
                st["pushed"] = bool(ok)        # not delivered -> tried again at the next failing line
    return events


def _push(kind, msg):
    from api import ntfy_push
    title = "NinjaTrader: strategies not running" if kind == "down" else "NinjaTrader: strategies back"
    ok, _ = ntfy_push.push_result(msg, title=title, priority="high" if kind == "down" else "default")
    return bool(ok)


def _read_from(path, offset):
    with open(path, "rb") as f:
        f.seek(0, 2)
        end = f.tell()
        if offset is None or offset > end:            # first run, or the log was rotated
            offset = max(0, end - FIRST_RUN_BYTES)
            first = True
        else:
            first = False
        f.seek(offset)
        data = f.read()
    cut = data.rfind(b"\n") + 1                       # only whole lines; the rest is read next time
    return data[:cut].decode("utf-8", "replace").splitlines(), offset + cut, first


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--replay", action="store_true")
    a = ap.parse_args(argv)
    if a.replay:
        st = {}
        with open(LOG, encoding="utf-8", errors="replace") as f:
            ev = walk(f, st, lambda k, m: True)
        for t, k, m, _ in ev:
            print(t.strftime("%Y-%m-%d %H:%M:%S"), k.upper(), m)
        print("%d pushes (%d down, %d back)" % (len(ev), sum(e[1] == "down" for e in ev), sum(e[1] == "back" for e in ev)))
        return 0
    try:
        st = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    lines, new_off, first = _read_from(LOG, st.get("offset"))
    if first:
        send = lambda k, m: True if k == "down" else False   # learn the state only: an old outage counts as told
        walk(lines, st, send)
        ev = []
        print("first run: state learned from the log tail, nothing pushed")
    elif a.dry_run:
        ev = walk(lines, dict(st), lambda k, m: True)
    else:
        ev = walk(lines, st, _push)
    for t, k, m, ok in ev:
        print(("DRY RUN " if a.dry_run else "") + k.upper(), "sent" if ok else "NOT sent", m)
    if not ev and not first:
        print("nothing to push")
    if not a.dry_run:
        st["offset"] = new_off
        with open(STATE + ".tmp", "w", encoding="utf-8") as f:
            json.dump(st, f)
        os.replace(STATE + ".tmp", STATE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
