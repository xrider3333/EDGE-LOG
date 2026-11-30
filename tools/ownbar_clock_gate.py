"""ownbar_clock_gate.py - board 203 BAR FINAL GATE for the CLOCK-CLOSE shadow bar.

Reads logs/ownbar_clock_shadow.jsonl (api/webull_stream.py, shadow only) and the REST final
5m QQQ bars (api/cloud_signal.load_cached_bars), and per session counts: bars the clock path
could close, why it could not, and OHLC mismatches > 1 cent vs the REST final bar. A bar
whose OHLC equals REST to the cent cannot change a decision; every mismatch is listed so it
can be explained (late print) or replayed. Read-only.

Run on the box:  ~/edgelog/venv/bin/python tools/ownbar_clock_gate.py [--days 10]
"""
import argparse
import collections
import json
import os
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

TOL = 0.01 + 1e-9
ET = ZoneInfo("America/New_York")


def compare(recs, rest_by_time):
    """-> (per-day summary dict, mismatch list). Pure."""
    days = collections.OrderedDict()
    mism = []
    for r in recs:
        d = datetime.fromtimestamp(int(r["bar_start"]), ET).date().isoformat()
        s = days.setdefault(d, {"bars": 0, "clock_ok": 0, "own_ok": 0, "rescued": 0,
                                "mismatch": 0, "no_rest": 0, "reasons": collections.Counter()})
        s["bars"] += 1
        s["own_ok"] += bool(r.get("own_ok"))
        if not r.get("clock_ok"):
            s["reasons"][str(r.get("clock_reason"))[:40]] += 1
            continue
        s["clock_ok"] += 1
        s["rescued"] += not r.get("own_ok")
        rest = rest_by_time.get(int(r["bar_start"]))
        if rest is None:
            s["no_rest"] += 1
            continue
        cb = r["clock_bar"]
        diff = {k: round(float(cb[k]) - float(rest[k]), 4) for k in ("open", "high", "low", "close")}
        if any(abs(v) > TOL for v in diff.values()):
            s["mismatch"] += 1
            mism.append({"bar_start": r["bar_start"], "et": datetime.fromtimestamp(
                int(r["bar_start"]), ET).strftime("%m-%d %H:%M"), "diff": diff,
                "own_ok": r.get("own_ok"), "print_gap_max_s": r.get("print_gap_max_s")})
    return days, mism


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--file", default=os.path.expanduser("~/edgelog/logs/ownbar_clock_shadow.jsonl"))
    ap.add_argument("--days", type=int, default=10)
    a = ap.parse_args(argv)
    import api.cloud_signal as cs
    recs = [json.loads(x) for x in open(a.file) if x.strip()]
    df = cs.load_cached_bars("5m")
    rest = {int(t): row for t, row in zip(df["time"], df.to_dict("records"))}
    days, mism = compare(recs, rest)
    for d in list(days)[-a.days:]:
        s = days[d]
        print(d, f"bars {s['bars']} clock_ok {s['clock_ok']} own_ok {s['own_ok']} "
                 f"rescued {s['rescued']} MISMATCH {s['mismatch']} no_rest {s['no_rest']}",
              dict(s["reasons"]))
    for m in mism:
        print("MISMATCH", m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
