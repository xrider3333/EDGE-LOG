r"""tools/pc_heartbeat.py -- the PC's ALIVE STAMP to the box, every 5 minutes (board 205).

Run by the PC scheduled task "EdgeLog PC heartbeat" (deploy/windows/EdgeLog_PC_heartbeat.xml).
One pass:
  1. writes the LOCAL stamp <EDGELOG_HOME>\pc_heartbeat\local.json (api/pc_heartbeat.record_local),
     which also keeps the recent PC-off gaps it sees on wake (read by api/delta_alarm.py and the
     ledger-pull check in tools/webull_freshness_pc.py);
  2. writes {"epoch", "at"} to the box at ~/edgelog/pc_heartbeat/stamp.json over ssh, with the
     same clients, key and options as tools/push_nq_master_to_box.py (one try; the next pass is
     5 minutes away). Written to a temp file and renamed, so the box never reads half a stamp;
  3. looks whether the PC's MAIN RUNNER has stopped (tools/runner_down_alert.py): one phone note per
     outage, silent for a planned restart. It cannot change this task's result;
  4. looks whether a NinjaTrader paper strategy has stopped (tools/nt_incomplete_alert.py): one phone note
     per outage, silent for night mode and closed markets. It cannot change this task's result either.
The box side (api/pc_heartbeat.pc_off / skip / step) treats a stamp older than 15 minutes as
"the PC is off": PC-dependent alerts fold into ONE quiet "PC is off" note, then ONE "PC is back".

Logs a line only on failure (<EDGELOG_HOME>\logs\pc_heartbeat.log). Never prints a secret.
Usage: pythonw tools\pc_heartbeat.py [--dry-run]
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

from api import pc_heartbeat  # noqa: E402
from tools import push_nq_master_to_box as P  # noqa: E402  (the ssh pattern)

REMOTE_DIR = "/home/ubuntu/edgelog/pc_heartbeat"
SSH_TIMEOUT_SEC = 60


def _log(msg):
    home = os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"
    path = os.path.join(home, "logs", "pc_heartbeat.log")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{_dt.datetime.now().isoformat(timespec='seconds')} {msg}\n")
    except OSError:
        pass


def remote_cmd(now):
    doc = json.dumps({"epoch": round(now, 1),
                      "at": _dt.datetime.fromtimestamp(now).astimezone().isoformat(timespec="seconds")})
    tmp = f"{REMOTE_DIR}/stamp.json.tmp"
    # the JSON holds only digits, letters, ':', '-', '+', '.', '"', '{', '}', ',' and spaces
    return (f"mkdir -p {REMOTE_DIR} && printf '%s' '{doc}' > {tmp} && "
            f"mv -f {tmp} {REMOTE_DIR}/stamp.json")


def run(now=None, ssh=None, dry_run=False):
    now = time.time() if now is None else now
    if not dry_run:
        pc_heartbeat.record_local(now)
    cmd = remote_cmd(now)
    if dry_run:
        print(cmd)
        return True
    try:
        r = (ssh or P._ssh)(cmd, timeout=SSH_TIMEOUT_SEC)
    except Exception as e:
        _log(f"FAIL ssh: {type(e).__name__}")
        return False
    if r.returncode != 0:
        _log(f"FAIL stamp on box: {P._describe(r)}")
        return False
    return True


def _runner_check(dry_run=False):
    try:
        from tools import runner_down_alert
        return runner_down_alert.pass_once(dry_run=dry_run)
    except Exception as e:
        _log(f"FAIL runner check: {type(e).__name__}")
        return "error"


def _strategy_check(dry_run=False):
    try:
        from tools import nt_incomplete_alert
        return nt_incomplete_alert.pass_once(dry_run=dry_run)
    except Exception as e:
        _log(f"FAIL strategy check: {type(e).__name__}")
        return "error"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write the PC alive stamp to the box.")
    ap.add_argument("--dry-run", action="store_true", help="print the remote command; write nothing")
    a = ap.parse_args(argv)
    ok = run(dry_run=a.dry_run)
    runner = _runner_check(dry_run=a.dry_run)
    strategies = _strategy_check(dry_run=a.dry_run)
    if a.dry_run:
        print("main runner:", runner)
        print("NinjaTrader strategies:", strategies)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
