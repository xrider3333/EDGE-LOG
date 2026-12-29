"""255 (MANAGER 12-04): alert when Sim101 holds a position while NinjaTrader is OFF.

Sim101 is NT's local simulator: its stops exist only while NT runs. 11-23 evening to 11-25 07:09 NT was
off with ENGU-Q long 1 NQ; the stop at 25824 could not fire and filled at 25450.5 on relaunch (-1,211 pts).

Reads the last positions tools/nt_stranded_guard.py saw (C:/EdgeLog/nt_last_positions.json). If NT is not
running and that snapshot holds any position, push once per snapshot. Alert only - never touches orders.
Run from nt_recover's pre-launch hook (NT is off there) or any time with --check.
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

SNAPSHOT = os.environ.get("EDGELOG_NT_POS_SNAPSHOT", r"C:\EdgeLog\nt_last_positions.json")
MARKER = SNAPSHOT + ".alerted"


def nt_running():
    try:
        out = subprocess.run(["tasklist"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        return True          # cannot tell -> say nothing (no false alarm)
    return "NinjaTrader.exe" in out


def load(path=None):
    try:
        with open(path or SNAPSHOT, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def message(snap):
    """-> (title, text) or None. Pure."""
    pos = [p for p in snap.get("positions") or [] if int(p.get("qty") or 0) != 0]
    if not pos:
        return None
    when = dt.datetime.fromtimestamp(float(snap.get("saved") or 0)).strftime("%m-%d %H:%M")
    lines = []
    for p in pos:
        lines.append(f"position {str(p.get('side', '')).lower()} {p.get('qty')} {p.get('instrument')} "
                     f"@ {p.get('avg_price')} has no stop while NT is off")
    text = ("\n".join(lines) + f"\nLast seen {when}. Sim101 stops only work while NinjaTrader runs. "
            "Do: start NinjaTrader, or accept the gap risk.")
    return "NT paper: position with NT OFF", text


def run(check_only=False):
    if nt_running():
        print("NinjaTrader is running - nothing to check")
        return 0
    snap = load()
    msg = message(snap)
    if not msg:
        print("NT off, no open position in the last snapshot")
        return 0
    key = str(snap.get("saved"))
    try:
        if open(MARKER, encoding="utf-8").read().strip() == key:
            print("already alerted for this snapshot")
            return 0
    except OSError:
        pass
    print(msg[0] + ": " + msg[1])
    if check_only:
        return 1
    try:
        from api import ntfy_push
        from tools.nt_readiness import _load_ntfy_env
        _load_ntfy_env()                        # its caller has no phone topic in its environment (found 2026-12-29)
        ntfy_push.push(msg[1], title=msg[0], priority="high")
        with open(MARKER, "w", encoding="utf-8") as f:
            f.write(key)
    except Exception as e:
        print(f"push failed: {e}")
    return 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="print only, no push")
    a = ap.parse_args()
    sys.exit(run(a.check))
