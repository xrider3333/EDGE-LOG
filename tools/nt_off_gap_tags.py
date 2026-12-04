"""255 (MANAGER 12-04): tag Sim101 stop fills that went THROUGH their price on an NT relaunch.

Reads NinjaTrader's own logs (Documents/NinjaTrader 8/log/log.YYYYMMDD.NNNNN.txt). A stop order that
turns Working and Fills within GAP_SEC after a 'Session Break' (NT start), at a price worse than its stop,
filled late because NT was off - a broker-held stop would have filled near the stop price.
Each such fill's execution id goes into C:/EdgeLog/fill_tags.json as tag NT_OFF_GAP with stop_price and
fill_price; api/nt_sync.py keeps the trade in stats and stores both prices. Existing tags are never
overwritten. Ledger only - no order is touched. Dry run unless --write.
"""
import argparse
import datetime as dt
import glob
import json
import os
import re

NT_LOG = os.path.join(os.path.expanduser("~"), "Documents", "NinjaTrader 8", "log")
TAGS = os.environ.get("EDGELOG_FILL_TAGS", r"C:\EdgeLog\fill_tags.json")
GAP_SEC = 180

TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d):\d+\|")
ORD = re.compile(r"Order='(\w+)/(\w+)' Name='([^']*)' New state='(\w+)' Instrument='([^']*)' Action='(\w+)' "
                 r"Limit price=[\d.]+ Stop price=([\d.]+) Quantity=(\d+) Type='([^']*)'.*?Fill price=([\d.]+)")
EXE = re.compile(r"Execution='(\w+)' Instrument='([^']*)' Account='(\w+)' Exchange=\w+ Price=([\d.]+) .*?Order='(\w+)'")


def scan(lines):
    """-> list of {exec_id, order, name, instrument, account, action, stop_price, fill_price, time}. Pure."""
    last_break, working, filled, out = None, {}, {}, []
    for ln in lines:
        m = TS.match(ln)
        if not m:
            continue
        t = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
        if "Session Break" in ln:
            last_break = t
            continue
        o = ORD.search(ln)
        if o:
            oid, acct, name, state, instr, action, stop, qty, typ, fill = o.groups()
            if "stop" not in typ.lower():
                continue
            if state == "Working":
                working[oid] = t
            elif state == "Filled":
                stop, fill = float(stop), float(fill)
                worse = fill < stop if action.lower() == "sell" else fill > stop
                w = working.get(oid)
                if (worse and last_break is not None and w is not None
                        and 0 <= (w - last_break).total_seconds() <= GAP_SEC):
                    filled[oid] = dict(order=oid, name=name, instrument=instr, account=acct, action=action,
                                       stop_price=stop, fill_price=fill, time=t.strftime("%Y-%m-%d %H:%M:%S"))
            continue
        e = EXE.search(ln)
        if e and e.group(5) in filled:
            rec = dict(filled.pop(e.group(5)), exec_id=e.group(1))
            out.append(rec)
    return out


def note(r):
    return (f"NT_OFF_GAP {r['time']} MST: {r['name']} stop {r['stop_price']:g} filled at {r['fill_price']:g} "
            f"on NT relaunch ({abs(r['fill_price'] - r['stop_price']):g} pts through). NT was off, so the Sim101 "
            f"stop could not trigger; a broker-held stop would have filled near {r['stop_price']:g}.")


def merge(tags, found):
    """-> (new_tags, added ids). Never overwrites an existing tag. Pure."""
    new, added = dict(tags), []
    for r in found:
        if r["exec_id"] in new:
            continue
        new[r["exec_id"]] = {"tag": "NT_OFF_GAP", "leg": r["name"], "note": note(r),
                             "stop_price": r["stop_price"], "fill_price": r["fill_price"]}
        added.append(r["exec_id"])
    return new, added


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--since", default="", help="YYYYMMDD: only logs on/after this date")
    a = ap.parse_args(argv)
    found = []
    for p in sorted(glob.glob(os.path.join(NT_LOG, "log.*.txt"))):
        if p.endswith(".en.txt"):
            continue
        day = os.path.basename(p).split(".")[1]
        if a.since and day < a.since:
            continue
        with open(p, encoding="utf-8", errors="replace") as f:
            found += scan(f)
    try:
        with open(TAGS, encoding="utf-8") as f:
            tags = json.load(f)
    except (OSError, ValueError):
        tags = {}
    new, added = merge(tags, found)
    for r in found:
        print(("ADD " if r["exec_id"] in added else "have ") + r["exec_id"] + "  " + note(r))
    if a.write and added:
        tmp = TAGS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(new, f, indent=1)
        os.replace(tmp, TAGS)
        print(f"wrote {len(added)} tag(s) to {TAGS}")
    elif added:
        print(f"dry run: {len(added)} tag(s) would be added (--write)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
