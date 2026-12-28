r"""tools/nt_incomplete_alert.py -- one phone note when a NinjaTrader paper strategy that should run does not
(owner yes 2026-12-24 11:58: "Phone alert when a NinjaTrader paper strategy stops running?").

WHY. From 2026-12-22 07:51 MST NOISE and ENGU-Q could not be found in NinjaTrader. The NT8 sweep's note said "down
since 11:09" (it reads only the last 400 log lines, so the start slides forward), repeated daily, and did not say what
to do. "Cannot be found" is not "deleted": the tools see the strategies only while the Control Center shows its
Strategies tab (adding them twice would trade twice), and opening it lets the watchdog start them: the note says to
tell MANAGER first. This is now the ONE phone
owner of that problem: the sweep keeps it in its result file and inbox post, off the phone
(tools/nt8_freshness_sweep.push_items).

HOW IT KNOWS. The watchdog (nt_recover.ps1) writes to <EDGELOG_HOME>\nt_recover.log every 3 minutes. This tool reads
the new lines (byte offset in its state file) and walks them:
  * "INCOMPLETE" / "bridge up but not Realtime" / "bridge unreachable" / "RUNNING but the bridge is dead" = down;
  * "healthy: bridge up", "RECOVERED:" and "OUT OF SYNC - running" = every strategy that should run is running:
    the outage is over;
  * "night mode until" and "breaker is TRIPPED" = stopped on purpose; 30 min without a down line = PC or watchdog off.
    Both restart the 15-minute count of an outage nobody was told about. They do NOT end one that was told, so an
    outage over nights, weekends and holidays is one outage and rings once.
The note goes when the outage is MIN_OUTAGE old, at a down line inside the cash session (09:30 New York to that day's
close, api/market_calendar) that is at most FRESH old. The state is saved BEFORE the note goes out and nothing is
sent without that save, so a full disk cannot make it ring every pass. A note ntfy refuses is tried again at the next
pass. No "it is back" note. First run: the whole log is read silently and an open outage counts as told.
Not covered: "OUT OF SYNC" (runs, but not what was tested), a strategy taken off the roster by hand, and the night:
ENGU-Q can trade outside the cash session, but a stop there rings only from 09:30 New York on the next session day.
It only reads the log and sends. It never touches NinjaTrader, the bridge, a strategy or an order.

Called by the 5-minute "EdgeLog PC heartbeat" task (tools/pc_heartbeat.py): no new task, silent while the PC is off.

  python tools/nt_incomplete_alert.py            one pass, pushes if due
  python tools/nt_incomplete_alert.py --dry-run  say what it sees; push nothing, save nothing
  python tools/nt_incomplete_alert.py --replay   walk the WHOLE log and list every note it would have sent
  python tools/nt_incomplete_alert.py --test     send ONE note marked as a test
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

MIN_OUTAGE = dt.timedelta(minutes=15)
SILENCE = dt.timedelta(minutes=30)
FRESH = dt.timedelta(minutes=30)
GONE_WITHIN = dt.timedelta(minutes=10)
LOCAL = ZoneInfo("America/Phoenix")   # the log's clock (MST, no daylight saving)
ET = ZoneInfo("America/New_York")

_TS = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})  (.*)$")
_STRAT = re.compile(r"^(?:INCOMPLETE: still not Realtime -> |bridge up but not Realtime: )(.*)$")
_NT = ("bridge unreachable", "NinjaTrader is RUNNING but the bridge is dead")
_GONE = "no reachable strategy named"
_HELD = ("HELD BACK for a person:", "STOP: the account is holding a position")
_GOOD = ("healthy: bridge up", "RECOVERED:", "OUT OF SYNC - running")
_ZONE = "TIME ZONE: "                         # the watchdog holds back because of the PC's clock (not its "noted only" line)
_PLANNED = ("night mode until", "breaker is TRIPPED")
# Opening the tab makes the rows visible to the watchdog, which starts every strategy on its list within minutes, also one
# the owner is about to switch off (S9 review 12-24). So the note never sends him there alone.
ASK_FIRST = "tell MANAGER before you open the Strategies tab in NinjaTrader"
WORDS = {"EdgeLogNOISE": "NOISE", "EdgeLogENGUQ1m": "ENGU-Q"}


def _home():
    return os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"


def _paths(home=None):
    h = home or _home()
    return {"log": os.path.join(h, "nt_recover.log"), "state": os.path.join(h, "nt_incomplete_alert.json"),
            "own": os.path.join(h, "logs", "nt_incomplete_alert.log")}


def parse_line(ln):
    m = _TS.match(ln.lstrip("\ufeff").rstrip("\r\n"))
    if not m:
        return None
    return dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"), m.group(2)


def in_session(t_local):
    """t_local = naive log time (MST). True inside 09:30 New York .. the day's close on a trading day."""
    et = t_local.replace(tzinfo=LOCAL).astimezone(ET)
    try:
        from api import market_calendar
        if not market_calendar.is_session(et.date().isoformat()):
            return False
        close = market_calendar.session_close_et(et.date().isoformat())
    except Exception:
        if et.weekday() >= 5:
            return False
        close = "16:00"
    ch, cm = (int(x) for x in close.split(":"))
    m = et.hour * 60 + et.minute
    return 9 * 60 + 30 <= m < ch * 60 + cm


def _iso(s):
    return dt.datetime.fromisoformat(s) if s else None


def _forget(st):
    st.update(start=None, names="", nt=False, gone_at=None, held_at=None, zone_at=None, zone_pc=False, zone_sure=False,
              pushed=False)


def step(st, t, text):
    """Advance the state on one log line. -> True when a note is due at this line. Pure: no I/O.
    st: start / last (first and newest down line), names, nt (NinjaTrader itself is down), gone_at, held_at, pushed."""
    if text.startswith(_GOOD):
        _forget(st)
        return False
    if text.startswith(_PLANNED):
        if not st.get("pushed"):
            _forget(st)
        return False
    if _GONE in text:
        st["gone_at"], st["zone_at"] = t.isoformat(), None      # the pass got past the zone check: the newest reason wins
        return False
    if text.startswith(_HELD):
        st["held_at"], st["zone_at"] = t.isoformat(), None
        return False
    if text.startswith(_ZONE):
        why = text[len(_ZONE):]
        st["zone_at"], st["zone_pc"] = t.isoformat(), why.startswith(("the PC is on ", "the PC's time zone cannot"))
        st["zone_sure"] = why.startswith(("the PC is on ", "NinjaTrader was started in the zone"))
        return False
    m = _STRAT.match(text)
    if not m and not text.startswith(_NT):
        return False
    last = _iso(st.get("last"))
    if st.get("start") and last and t - last > SILENCE and not st.get("pushed"):
        _forget(st)
    st["last"] = t.isoformat()
    st["start"] = st.get("start") or t.isoformat()
    st["nt"] = not m
    if not m and not st.get("zone_pc"):
        st["zone_at"] = None                    # started in the wrong zone, but it is closed now: nothing left to close
    if m:
        st["names"] = m.group(1).strip()
        if text.startswith("INCOMPLETE"):
            st["zone_at"] = None
    return not st.get("pushed") and t - _iso(st["start"]) >= MIN_OUTAGE and in_session(t)


def _names(raw):
    n = [WORDS.get(x.strip(), x.strip()) for x in (raw or "").split(",") if x.strip()]
    return " and ".join([", ".join(n[:-1])] * (len(n) > 1) + n[-1:]) or "A strategy"


def note(st, test=False):
    """The one phone note, in the plain three-line format of api/ntfy_push."""
    from api import ntfy_push as N
    if test:
        return N.plain("NinjaTrader alert", "TEST", "not affected (test)",
                       "This is a test of the new message for a stopped paper strategy", "nothing", priority="default")
    last, who, start = _iso(st["last"]), _names(st.get("names")), _iso(st["start"])
    since = start.strftime("%a %H:%M")
    recent = lambda k: st.get(k) and abs(last - _iso(st[k])) <= GONE_WITHIN
    many = " and " in who
    if recent("zone_at"):
        if st.get("nt"):
            from api import nt_preflight
            who = _names(",".join((nt_preflight._expected_roster()[0] or nt_preflight._expected_roster(whole=True)[0])))
            many = " and " in who
        sure = st.get("zone_sure")
        problem = ("The PC's clock %s on the wrong time zone" % ("is" if sure else "may be") if st.get("zone_pc") else
                   "NinjaTrader %s started while the PC's clock was on the wrong time zone" % ("was" if sure else "may have been"))
        if recent("held_at"):
            problem += ", and a paper position is open"
        do = "set the PC to Arizona time, do not open NinjaTrader yourself" if st.get("zone_pc") else "close NinjaTrader once, it is started again by itself" + (" (no stop until then)" if recent("held_at") else "")
    elif st.get("nt"):
        problem, do = "NinjaTrader is closed or not answering since %s" % since, "open NinjaTrader"
        from api import nt_preflight                      # the watchdog's own list: one strategy or two
        who = _names(",".join((nt_preflight._expected_roster()[0] or nt_preflight._expected_roster(whole=True)[0])))
        many = " and " in who
    elif recent("held_at"):
        problem = "%s stopped %s and %s for you: a paper position is open" % (who, since, "wait" if many else "waits")
        do = "open NinjaTrader and look at the open position"
    elif recent("gone_at"):
        problem = "%s cannot be found in NinjaTrader since %s" % (who, since)
        do = ASK_FIRST
    else:
        problem = "%s stopped %s and %s not start again by %s" % (who, since, "do" if many else "does", "themselves" if many else "itself")
        do = ASK_FIRST
    return N.plain("NinjaTrader paper", "strategy down", "%s %s not trading on paper" % (who, "are" if many else "is"),
                   problem, do)


def _read_from(path, offset):
    """(whole new lines, new offset, first run?)."""
    with open(path, "rb") as f:
        f.seek(0, 2)
        end = f.tell()
        first = offset is None or offset > end            # never ran, or the log was rotated
        f.seek(0 if first else offset)
        data = f.read()
    cut = data.rfind(b"\n") + 1                           # a half-written line is read next time
    return data[:cut].decode("utf-8", "replace").splitlines(), (0 if first else offset) + cut, first


def _save(path, st):
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(st, f)
        os.replace(path + ".tmp", path)
        return True
    except OSError:
        return False


def _say(home, msg):
    try:
        p = _paths(home)["own"]
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))
    except OSError:
        pass


def _send(n, home):
    from api import ntfy_push as N
    from tools.nt_readiness import _load_ntfy_env
    _load_ntfy_env()                                      # the scheduled task has no phone channel in its environment
    ok, detail = N.push_result(n["message"], title=n["title"], priority=n["priority"])
    _say(home, "push %r -> %s %s" % (n["title"], ok, detail))
    return ok is True


def verdict(st):
    return "running" if not st.get("start") else "down since %s, %s" % (st["start"], "told" if st.get("pushed") else "not told")


def pass_once(home=None, now=None, dry_run=False, send=None):
    """One look at the new log lines. -> 'running' | 'down since ...' | 'sent' | 'send failed' | 'not saved' | 'error: ..'.
    Never raises."""
    home = home or _home()
    now = now or dt.datetime.now()
    p = _paths(home)
    try:
        try:
            st = json.load(open(p["state"], encoding="utf-8"))
        except (OSError, ValueError):
            st = {}
        lines, off, first = _read_from(p["log"], st.get("offset"))
        if first:
            st = {}
        due = False
        for ln in lines:
            x = parse_line(ln)
            if x:
                d = step(st, *x)
                if d and first:
                    st["pushed"] = True                   # history: keeps the true start over the nights since
                due = bool(st.get("start")) and not st.get("pushed") and (due or (d and now - x[0] <= FRESH))
        st["offset"] = off
        if first:
            due = False
            st["pushed"] = bool(st.get("start"))          # an outage already running counts as told
        if dry_run:
            return "would send: %r" % (note(st),) if due else verdict(st)
        if not due:
            return verdict(st) if _save(p["state"], st) else "not saved"
        if not _save(p["state"], dict(st, pushed="trying")):
            return "not saved"
        st["pushed"] = (send or _send)(note(st), home)
        _save(p["state"], st)
        return "sent" if st["pushed"] else "send failed"
    except Exception as e:
        _say(home, "FAIL %s: %s" % (type(e).__name__, e))
        return "error: %s" % type(e).__name__


def replay(path):
    """Every note the tool would have sent on this log -> [(time, note)], final state."""
    st, out = {}, []
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            x = parse_line(ln)
            if x and step(st, *x):
                out.append((x[0], note(st)))
                st["pushed"] = True
    return out, st


def main(argv=None):
    ap = argparse.ArgumentParser(description="One phone note when a NinjaTrader paper strategy stops running.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--replay", action="store_true")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args(argv)
    if a.replay:
        ev, st = replay(_paths()["log"])
        for t, n in ev:
            print(t.strftime("%Y-%m-%d %a %H:%M"), "|", n["title"], "|", n["message"].replace("\n", " / "))
        print("%d notes; now: %s" % (len(ev), verdict(st)))
        return 0
    if a.test:
        ok = _send(note({}, test=True), _home())
        print("test note", "sent" if ok else "NOT sent")
        return 0 if ok else 1
    print(pass_once(dry_run=a.dry_run))
    return 0


if __name__ == "__main__":
    sys.exit(main())
