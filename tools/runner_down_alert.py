r"""tools/runner_down_alert.py -- one phone note when the PC's MAIN runner stops (owner yes 2026-12-24:
"Get a phone alert when the main runner stops?").

WHY. On 2026-12-23 the main runner died at 14:18 MST and nothing told the owner. The runner cannot report
its own death, so this check lives in the 5-minute "EdgeLog PC heartbeat" task (tools/pc_heartbeat.py calls
pass_once()): no new task, no new service, and silent by itself while the PC is off.

HOW IT KNOWS. The main runner writes a line to <EDGELOG_HOME>\runner.log every minute, busy or idle. Down =
all of these, on two passes in a row:
  * no new line for QUIET_SEC (10 min);
  * no main-runner process (tools/fleet_restart.py's own inventory; "cannot tell" counts as not down);
  * no restart in the last QUIET_SEC (fleet_restart.log untouched) -- a planned restart stays silent;
  * the PC did not start or wake in the last WAKE_SEC (20 min) -- the runner gets time to start.
One note per outage, also over a night with the PC off: the state file keeps "pushed" until the log moves
again. It is saved BEFORE the push goes out, and without that save nothing is sent, so a full disk can
never make it ring every 5 minutes. A push ntfy refuses is tried again on the next pass. No "it is back" note.
Stopping the runner on purpose without tools/fleet_restart.py rings once.
NOT covered: a runner that is alive but stuck (the log keeps its watchdog lines), and the extra workers 2-5.
It reads files and the process list only. It never starts, stops or restarts anything.

  python tools/runner_down_alert.py            one pass, pushes if due
  python tools/runner_down_alert.py --dry-run  say what it sees; push nothing, save nothing
  python tools/runner_down_alert.py --test     send ONE note marked as a test
"""
import argparse
import datetime as _dt
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

QUIET_SEC = 10 * 60
WAKE_SEC = 20 * 60


def _home():
    return os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"


def _paths(home=None):
    h = home or _home()
    return {"log": os.path.join(h, "runner.log"), "restart": os.path.join(h, "fleet_restart.log"),
            "state": os.path.join(h, "pc_heartbeat", "runner_alert.json"),
            "own": os.path.join(h, "logs", "runner_down_alert.log")}


def _mtime(path):
    try:
        return os.stat(path).st_mtime
    except OSError:
        return None


def _say(home, msg):
    p = _paths(home)["own"]
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (_dt.datetime.now().isoformat(timespec="seconds"), msg))
    except OSError:
        pass


def uptime_sec():
    """Seconds since Windows started, or None."""
    try:
        import ctypes
        f = ctypes.windll.kernel32.GetTickCount64
        f.restype = ctypes.c_uint64
        return f() / 1000.0
    except Exception:
        return None


def primary_alive():
    """True / False, or None when the process list could not be read (then nobody is told anything)."""
    try:
        from tools import fleet_restart as F
        rows = F.live_rows(timeout=60)     # a jammed PC: give up, say nothing, look again in 5 minutes
        if not rows:                       # this very script is a python process: an empty list = the read failed
            return None
        return any(r["role"] == "primary" for r in F.classify(rows))
    except Exception:
        return None


def judge(now, last_line, last_restart, state, alive, back_recently):
    """(verdict, new_state). Pure except for calling alive(), and that only when the log is quiet.
    verdict: 'up' | 'unknown' | 'waiting' | 'told' | 'push'."""
    if last_line is None:
        return "unknown", state
    if now - last_line < QUIET_SEC:
        return "up", {}
    if last_restart is not None and 0 <= now - last_restart < QUIET_SEC:
        return "waiting", {}
    if state.get("pushed") and state.get("down_since") == last_line:
        return "told", state                 # before the wake test: an outage told in the evening stays told
    if back_recently:
        return "waiting", {}
    a = alive()
    if a is None:
        return "unknown", state
    if a:
        return "up", {}
    if state.get("down_since") != last_line:       # first pass that sees THIS outage
        return "waiting", {"down_since": last_line, "seen": now}
    return "push", state


def note(down_since, now, test=False):
    from api import ntfy_push as N
    if test:
        return N.simple("Test: main runner alert", "This is a test, the main runner is running",
                        trading=None, you="nothing", priority="low")
    return N.simple("Main runner stopped", "The main runner on the PC stopped at %s" % N.hhmm(down_since, now=now),
                    trading="PC paper records pause, cloud orders go on",
                    you="ask Claude to start it again", priority="high")


def _send(n, home):
    from api import ntfy_push as N
    from tools.nt_readiness import _load_ntfy_env
    _load_ntfy_env()
    ok, detail = N.push_result(n["message"], title=n["title"], priority=n["priority"])
    _say(home, "push %r -> %s %s" % (n["title"], ok, detail))
    return ok is True


def pass_once(home=None, now=None, alive=primary_alive, send=None, dry_run=False, uptime=uptime_sec):
    """One check. Returns the verdict ('sent' / 'send failed' after a push). Never raises."""
    try:
        from api import pc_heartbeat as PH
        now = time.time() if now is None else now
        p = _paths(home)
        st = PH._read(p["state"]) or {}
        up = uptime()
        back = (up is not None and up < WAKE_SEC) or PH.recently_back(now, within=WAKE_SEC,
                                                                      path=PH.pc_local_path(home))
        v, new = judge(now, _mtime(p["log"]), _mtime(p["restart"]), st, alive, back)
        if v == "push" and not dry_run:
            if not PH._write(p["state"], dict(new, pushed="trying")):
                _say(home, "not sent: the state file cannot be written")
                return "cannot save"
            st = None                               # the file changed: save the outcome below
            ok = (send or (lambda n: _send(n, home)))(note(new["down_since"], now))
            new = dict(new, pushed=bool(ok))
            v = "sent" if ok else "send failed"
        if not dry_run and new != st:
            PH._write(p["state"], new)
            _say(home, "%s %s" % (v, json.dumps(new)))
        return v
    except Exception as e:
        _say(home, "check failed: %s" % type(e).__name__)
        return "error"


def main(argv=None):
    ap = argparse.ArgumentParser(description="One phone note when the PC's main runner stops.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args(argv)
    if a.test:
        n = note(None, time.time(), test=True)
        print(n["title"], "|", n["message"].replace("\n", " / "), "| sent:", _send(n, None))
        return 0
    age = _mtime(_paths()["log"])
    print("verdict:", pass_once(dry_run=a.dry_run), "| last log line %.0f s ago" % (time.time() - age) if age else "| no log")
    return 0


if __name__ == "__main__":
    sys.exit(main())
