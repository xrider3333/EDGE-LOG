"""tools/nt_incomplete_alert.py -- push ONCE when the NT watchdog stays INCOMPLETE for 15+ minutes in the session.

12-23 (TBIS, MANAGER): from 12-22 07:51 MST NOISE and ENGU-Q were not running in NinjaTrader for two sessions.
C:/EdgeLog/nt_recover.ps1 logged "INCOMPLETE: still not Realtime" about 1,300 times but never pushed, so
nobody was told. This reads that log (read-only), finds the current not-running streak (the first
"not Realtime" / "INCOMPLETE" line after the last "healthy" line) and, when the streak is 15+ minutes old,
still going, and inside the cash session (Mon-Fri 09:30-16:00 ET), pushes one high notification. One push per
streak (state file). It never touches NinjaTrader, the bridge or any order.

  python tools/nt_incomplete_alert.py            check and push if due
  python tools/nt_incomplete_alert.py --dry-run  print what it would push, push nothing, write no state
Proposal (not wired): run it from the watchdog's scheduled task after each recover pass.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

HOME = os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"
LOG = os.path.join(HOME, "nt_recover.log")
STATE = os.path.join(HOME, "nt_incomplete_alert.json")
MIN_STREAK = dt.timedelta(minutes=15)
STALE = dt.timedelta(minutes=10)          # the newest failing line must be this recent (watchdog still trying)
TAIL_BYTES = 400_000

_TS = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})  (.*)$")
_BAD = re.compile(r"^(INCOMPLETE: still not Realtime -> |bridge up but not Realtime: )(.*)$")
_GOOD = "healthy: bridge up"


def parse(lines):
    """-> [(local datetime, text)] for timestamped watchdog lines."""
    out = []
    for ln in lines:
        m = _TS.match(ln.rstrip("\r\n"))
        if m:
            out.append((dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"), m.group(2)))
    return out


def streak(rows):
    """-> (start, last, names) of the not-running streak still open at the end of the log, or None."""
    start = last = None
    names = ""
    for t, text in rows:
        if text.startswith(_GOOD):
            start = last = None
            continue
        m = _BAD.match(text)
        if m:
            if start is None:
                start = t
            last, names = t, m.group(2).strip()
    return (start, last, names) if start else None


def in_session(local_now, et_offset_h=2):
    """Cash session Mon-Fri 09:30-16:00 ET. Log times are MST; ET = MST + 2 h."""
    et = local_now + dt.timedelta(hours=et_offset_h)
    if et.weekday() >= 5:
        return False
    m = et.hour * 60 + et.minute
    return 9 * 60 + 30 <= m < 16 * 60


def decide(rows, now, state):
    """-> (message or None, new_state). Pure: no I/O."""
    s = streak(rows)
    if not s:
        return None, state
    start, last, names = s
    key = start.isoformat()
    if state.get("pushed_for") == key:
        return None, state
    if now - start < MIN_STREAK or now - last > STALE or not in_session(now):
        return None, state
    mins = int((now - start).total_seconds() // 60)
    msg = ("%s not running in NinjaTrader for %d min (since %s MST); the watchdog cannot start them. "
           "Paper trades are being missed. Check the NinjaTrader Strategies tab." % (names, mins, start.strftime("%a %H:%M")))
    return msg, dict(state, pushed_for=key, pushed_at=now.isoformat())


def _tail(path):
    with open(path, "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - TAIL_BYTES))
        return f.read().decode("utf-8", "replace").splitlines()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        state = json.load(open(STATE, encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    msg, new = decide(parse(_tail(LOG)), dt.datetime.now(), state)
    if not msg:
        print("nothing to push")
        return 0
    print(("DRY RUN would push: " if a.dry_run else "push: ") + msg)
    if a.dry_run:
        return 0
    from api import ntfy_push
    ntfy_push.push(msg, title="NinjaTrader: strategies not running", priority="high")
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(new, f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
