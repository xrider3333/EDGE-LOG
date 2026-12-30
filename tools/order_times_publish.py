"""tools/order_times_publish.py -- the real order times of every closed Webull paper trade, from the
nightly box backup, for the ledger's LAT column (owner 2026-12-30; MANAGER GO the same day).

Writes users/{uid}/meta/webull_order_times through the PC's store (tools/fs_mirror.py):

    {"as_of", "n", "trades": {trade_id: {"en": SIDE | null, "ex": SIDE | null}}}
    SIDE = {"bar", "sent", "filled", "kind", "src"}; times are New York ISO with milliseconds

  bar     the close of the signal bar; for kind "eod" the planned flatten time. Null for a stop (the
          touch time is not known), an owner close, and DIP (decided at the close of the day before).
  sent    our order leaving: broker_orders.csv send_ts (from 2026-11-24), before that the "ts" of
          the same order in webull_orders/state.json.
  filled  Webull's own filled_time (from 2026-11-24).
  kind    signal, stop, eod or owner.
Anything unknown is null; nothing is estimated.

READS only the backup folder. The box's files are cumulative, so a missed night is caught up by the
next backup. A trade that has rolled out of the box's files, and a time known before, are kept.
REFUSES, leaving the old document as it is: a missing file, no trade at all, a backup older than the
published one, a document over the status doc's size budget.

Usage:  python tools/order_times_publish.py [--run-dir DIR] [--write]
Without --write it only prints. pull_box_ledgers.py calls publish() after each good backup.
"""
import argparse
import csv
import datetime as _dt
import json
import os
import sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.shadow_history_publish import DEFAULT_DEST, RUN_RE, Refused  # noqa: E402

DOC_PATH = "meta/webull_order_times"
NY = ZoneInfo("America/New_York")
TRADES = ("qqq_exec", "trades.csv")
ORDERS = ("qqq_exec", "broker_orders.csv")
SENDS = ("webull_orders", "state.json")
SIGNALS = ("cloud_signal", "signals.csv")
FILES = (TRADES, ORDERS, SENDS, SIGNALS)
TIMES = ("bar", "sent", "filled")


def newest_run(dest=DEFAULT_DEST):
    runs = sorted(d for d in os.listdir(dest) if RUN_RE.match(d)
                  and all(os.path.isfile(os.path.join(dest, d, *f)) for f in FILES))
    if not runs:
        raise Refused(f"no backup with the order files under {dest}")
    return os.path.join(dest, runs[-1])


def _iso(t):
    return t.astimezone(NY).isoformat(timespec="milliseconds")


def _epoch(s):
    return _iso(_dt.datetime.fromtimestamp(float(s), NY))


def _rows(run_dir, name):
    with open(os.path.join(run_dir, *name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _planned_flatten(exit_ts):
    """The planned flatten time of an EOD exit, or None when the exit was not in that minute."""
    from api import market_calendar as mc, qqq_exec as qe
    day, hhmm = exit_ts[:10], exit_ts[11:16]
    close = str(mc.session_close_et(_dt.date.fromisoformat(day)) or "")[:5]
    if not close:
        return None
    plan = qe._hhmm_minus(close, 1 if close == "16:00" else 3)
    if hhmm != plan:
        return None
    return _iso(_dt.datetime.fromisoformat(f"{day} {plan}").replace(tzinfo=NY))


def _bar(trade, intent, sig):
    """(kind, bar or None, source words)"""
    why = str(trade.get("exit_reason") or "") if intent == "CLOSE" else ""
    if why.startswith("EOD"):
        plan = _planned_flatten(trade["exit_ts"])
        return "eod", plan, "bar: planned time" if plan else ""
    if why.startswith("OWNER"):
        return "owner", None, ""
    if trade["leg"].startswith("DIP"):
        return "signal", None, "bar: none, decided at the close of the day before for the 09:30 open"
    if not sig:
        return "signal", None, ""
    if sig.get("dec_rule") == "low<=stop":
        return "stop", None, ""
    if sig.get("dec_bar_end"):
        return "signal", _iso(_dt.datetime.fromisoformat(sig["dec_bar_end"])), "bar: signals.csv dec_bar_end"
    ref = _dt.datetime.fromisoformat(sig["ref_time"])
    if "decide_at_close" in str(sig.get("reason") or ""):
        return "signal", _iso(ref), "bar: signals.csv ref_time"
    width = 60 if trade["leg"] == "ENGUQ" else 300
    return "signal", _iso(ref + _dt.timedelta(seconds=width)), "bar: signals.csv ref_time + bar length"


def _side(trade, intent, by_base, sends, sigs):
    from api import qqq_exec as qe
    row = qe._broker_order_for(trade["trade_id"], intent, by_base)
    if row is None:
        return None
    kind, bar, src = _bar(trade, intent, sigs.get((trade["trade_id"], "ENTRY" if intent == "OPEN" else "EXIT")))
    out, src = {"bar": bar, "sent": None, "filled": None, "kind": kind}, [src] if src else []
    if str(row.get("sent")) == "True" and str(row.get("ok")) == "True":
        if row.get("send_ts"):
            out["sent"] = _epoch(row["send_ts"])
            src.append("sent: broker_orders.csv send_ts")
        elif sends.get(row.get("client_order_id")):
            out["sent"] = _epoch(sends[row["client_order_id"]])
            src.append("sent: webull_orders/state.json ts")
        if row.get("fill_ts"):
            out["filled"] = _epoch(row["fill_ts"])
            src.append("filled: Webull filled_time")
    out["src"] = "; ".join(src) or None
    return out


def build(run_dir):
    """The document for one backup folder alone. Raises Refused."""
    from api import qqq_exec as qe
    name = os.path.basename(os.path.normpath(run_dir))
    if not RUN_RE.match(name):
        raise Refused(f"{name} is not a backup folder name")
    try:
        by_base = qe._broker_orders_by_base(_rows(run_dir, ORDERS))
        with open(os.path.join(run_dir, *SENDS), encoding="utf-8") as f:
            sends = {o.get("client_order_id"): o["ts"] for o in (json.load(f).get("orders") or {}).values()
                     if o.get("ts")}
        sigs = {(e["trade_id"], e["event"]): e for e in _rows(run_dir, SIGNALS)
                if e.get("trade_id") and e["event"] in ("ENTRY", "EXIT")}
        trades = [t for t in _rows(run_dir, TRADES) if t.get("trade_id")]
    except (OSError, ValueError) as e:
        raise Refused(f"an order file is missing or unreadable ({type(e).__name__})")
    out = {}
    for t in trades:
        sides = {"en": _side(t, "OPEN", by_base, sends, sigs), "ex": _side(t, "CLOSE", by_base, sends, sigs)}
        if sides["en"] or sides["ex"]:
            out[t["trade_id"]] = sides
    if not out:
        raise Refused("no trade with an order in the backup")
    as_of = _dt.datetime.strptime(name, "%Y-%m-%d_%H%M").astimezone().isoformat()
    return {"as_of": as_of, "n": len(out), "trades": out}


def merge(doc, old):
    """`doc` plus what only the published `old` still knows. Raises Refused for an older backup."""
    from api import qqq_exec as qe
    trades = dict(doc["trades"])
    if old:
        if _dt.datetime.fromisoformat(doc["as_of"]) < _dt.datetime.fromisoformat(old["as_of"]):
            raise Refused(f"the published times are newer ({old['as_of']})")
        for tid, was in (old.get("trades") or {}).items():
            now = trades.get(tid) or {}
            sides = {}
            for k in ("en", "ex"):
                a, b = now.get(k), was.get(k)
                lost = bool(b) and (not a or any(b.get(c) and not a.get(c) for c in ("sent", "filled")))
                sides[k] = b if lost else a
            trades[tid] = sides
    out = {"as_of": doc["as_of"], "n": len(trades), "trades": trades}
    if qe._fs_size(out) > qe.FS_DOC_BUDGET_BYTES or qe._fs_leaves(out) > qe.FS_DOC_BUDGET_LEAVES:
        raise Refused(f"{len(trades)} trades are too big for one document; nothing cut, nothing written")
    return out


def publish(run_dir, con=None):
    """Build, join with the published one and store; returns the document. Raises Refused."""
    from tools import fs_mirror
    doc = build(run_dir)
    con = fs_mirror.connect() if con is None else con
    doc = merge(doc, fs_mirror.get(con, DOC_PATH))
    fs_mirror.put(con, DOC_PATH, doc, "order_times_publish", merge=False)
    return doc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", default=None, help="one backup folder (default: the newest)")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    try:
        run = a.run_dir or newest_run()
        doc = publish(run) if a.write else build(run)
    except Refused as e:
        print(f"REFUSED: {e}")
        return 1
    sides = [s for t in doc["trades"].values() for s in t.values() if s]
    print(f"{'WRITTEN' if a.write else 'NOT WRITTEN (no --write)'}: {doc['n']} trades, as of {doc['as_of']}; "
          + ", ".join(f"{c} {sum(1 for s in sides if s[c])}/{len(sides)}" for c in TIMES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
