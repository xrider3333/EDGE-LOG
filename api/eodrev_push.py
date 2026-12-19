"""PC -> box hand-off of the strategy 23 (#511) signal file. NO BROKER CODE, stdlib only.

    python -m api.eodrev_push [YYYY-MM-DD]      (default: today ET)

Copies <EODREV_SIGNAL_DIR>/signal_<day>.json to the box under a temporary name, then `mv -f`,
so the executor only ever sees a whole file. The mv REPLACES the file the box built itself.

NEVER PUSHED: a SKIP that only says the PC's own price data is old or missing
(own_data_skip). The box builds its own panel; on 2026-12-15, 12-16 and 12-18 the box had
written a tradable file at 15:21:07 and the PC's "stale panel" SKIP replaced it ten seconds
later. A SKIP for any other reason (half day, holiday, too few names, manual) is pushed.

Exit 0 = pushed, 1 = no usable file today, 2 = push failed after retries,
3 = held back (own-data SKIP), the box keeps its own file.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

HOST = "ubuntu@163.192.117.12"
DST = "/home/ubuntu/edgelog/eodrev"

# How a SKIP reason starts when the fault is the writer's own price data, not the market.
# api/eodrev_live.cmd_signal writes these; tests/test_eodrev_push.py pins the two together.
OWN_DATA_REASONS = ("stale panel:", "panel already holds today", "price data missing:")


def own_data_skip(sig):
    """True for a SKIP whose only cause is old or missing price data on the machine that wrote it."""
    return (isinstance(sig, dict) and str(sig.get("status")).upper() == "SKIP"
            and str(sig.get("reason") or "").startswith(OWN_DATA_REASONS))


def push(src, name):
    """scp to a temporary name + mv, four tries. 0 = pushed, 2 = failed."""
    opts = ["-i", os.path.expanduser("~/.ssh/edgelog_oracle"),
            "-o", "ConnectTimeout=20", "-o", "BatchMode=yes"]
    tmp = "%s/.%s.tmp" % (DST, name)
    for i in range(4):
        err = ""
        try:
            for cmd, limit in ((["scp", "-q"] + opts + [src, "%s:%s" % (HOST, tmp)], 90),
                               (["ssh"] + opts + [HOST, "mv -f %s %s/%s" % (tmp, DST, name)], 60)):
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=limit)
                if r.returncode != 0:
                    err = (r.stderr or "").strip() or "exit %s" % r.returncode
                    break
        except subprocess.TimeoutExpired as e:      # a hung ssh is a failed try, not a crash
            err = "timed out after %s s" % e.timeout
        if not err:
            print("push: ok %s -> %s:%s/%s" % (src, HOST, DST, name))
            return 0
        print("push: try %d failed %s" % (i + 1, err[:200]))
        if i < 3:
            time.sleep(15)
    return 2


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    day = argv[0] if argv else dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    name = "signal_%s.json" % day
    src = os.path.join(os.environ.get("EODREV_SIGNAL_DIR", r"C:/EdgeLog/eodrev_live"), name)
    if not os.path.exists(src):
        print("push: no file %s - nothing pushed, the box uses its own" % src)
        return 1
    try:
        with open(src, encoding="utf-8") as fh:
            sig = json.load(fh)
    except ValueError as e:
        print("push: unreadable %s (%s) - nothing pushed, the box uses its own" % (src, e))
        return 1
    if own_data_skip(sig):
        print("push: HELD BACK %s - SKIP only because this PC's data is bad (%s); "
              "nothing pushed, the box uses its own panel" % (src, sig.get("reason")))
        return 3
    return push(src, name)


if __name__ == "__main__":
    sys.exit(main())
