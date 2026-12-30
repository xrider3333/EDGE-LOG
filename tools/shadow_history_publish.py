"""tools/shadow_history_publish.py -- every CLOSED would-be trade of the Webull book's shadow
legs, from the nightly box backup, into one document of its own (board 446).

WHY. The box's status doc meta/qqq_exec carries only the newest SHADOW_TRADES_CAP shadow trades,
all legs in one list, so old ones fall out and a leg's total drifts. The box is not changed: the
PC has the whole shadow ledger in every nightly backup (tools/pull_box_ledgers.py) and publishes
it as users/{uid}/meta/webull_shadow_history (the store
keeps meta/qqq_* for documents a running program owns):

    {"as_of", "source", "base_shares", "n", "trades": [newest entry first: {leg, trade_id, side,
     entry_time, entry_px, exit_time, exit_px, size, shares, seeded, pnl_usd}]}

A trade is built by the box's OWN code (api/qqq_exec.py _parse_shadow_ledger, _shadow_trade_row),
so both lists agree field by field and to the cent. The page joins them by leg + trade_id and the
box's row wins. Open trades are left out: the box always sends those. The join is whole when
joined count = box rows + the box's "capped".

READS only the backup folder; WRITES only this one document, through the PC's store
(tools/fs_mirror.py), never meta/qqq_exec. REFUSES, leaving the old document as it is:
  * a ledger that is missing, unreadable or without one closed trade;
  * a backup older than the one already published;
  * a trade that was published before and is gone from the backup (--allow-fewer after a wanted
    correction of the ledger);
  * a document over the size budget the status doc keeps to (never a silent cut).

Usage:  python tools/shadow_history_publish.py [--run-dir DIR] [--write] [--allow-fewer]
Without --write it only prints. pull_box_ledgers.py calls publish() after each good backup.
"""
import argparse
import datetime as _dt
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

DOC_PATH = "meta/webull_shadow_history"
LEDGER = ("cloud_signal", "shadow", "signals.csv")
DEFAULT_DEST = r"C:\EdgeLog\box_backup"
RUN_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{4}$")
OPEN_ONLY = ("mark_px", "unreal_usd")     # always None on a closed trade


class Refused(Exception):
    pass


def newest_run(dest=DEFAULT_DEST):
    runs = sorted(d for d in os.listdir(dest)
                  if RUN_RE.match(d) and os.path.isfile(os.path.join(dest, d, *LEDGER)))
    if not runs:
        raise Refused(f"no backup with a shadow ledger under {dest}")
    return os.path.join(dest, runs[-1])


def build(run_dir):
    """The document for one backup folder. Raises Refused."""
    import json
    from api import cloud_signal as cs, qqq_exec as qe
    from tools import shadow_legs_report as slr
    name = os.path.basename(os.path.normpath(run_dir))
    if not RUN_RE.match(name):
        raise Refused(f"{name} is not a backup folder name")
    trades, _legs, err = qe._parse_shadow_ledger(os.path.join(run_dir, *LEDGER), slr, cs)
    if err:
        raise Refused(err)
    try:
        with open(os.path.join(run_dir, "qqq_exec", "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        raise Refused(f"the box's config is not in the backup ({type(e).__name__})")
    base = qe._shadow_base_shares(cfg, slr.BASE_SHARES)
    rows = [qe._shadow_trade_row(t, base, None, slr) for t in trades if t.get("exit_time") is not None]
    if not rows:
        raise Refused("no closed trade in the ledger")
    rows = [{k: v for k, v in r.items() if k not in OPEN_ONLY} for r in rows]
    as_of = _dt.datetime.strptime(name, "%Y-%m-%d_%H%M").astimezone().isoformat()
    doc = {"as_of": as_of, "source": f"{name}/{'/'.join(LEDGER)}", "base_shares": base,
           "n": len(rows), "trades": rows}
    if qe._fs_size(doc) > qe.FS_DOC_BUDGET_BYTES or qe._fs_leaves(doc) > qe.FS_DOC_BUDGET_LEAVES:
        raise Refused(f"{len(rows)} trades are too big for one document; nothing cut, nothing written")
    return doc


def _ids(doc):
    return {(t.get("leg"), t.get("trade_id")) for t in (doc or {}).get("trades") or []}


def check(doc, old, allow_fewer=False):
    """Raises Refused when `doc` must not replace the published `old` (None = none yet)."""
    if not old:
        return
    if _dt.datetime.fromisoformat(doc["as_of"]) < _dt.datetime.fromisoformat(old["as_of"]):
        raise Refused(f"the published list is newer ({old['as_of']})")
    gone = sorted(_ids(old) - _ids(doc))
    if gone and not allow_fewer:
        raise Refused(f"{len(gone)} published trade(s) are gone from the backup, first {gone[0][1]}")


def publish(run_dir, allow_fewer=False, con=None):
    """Build, check and store the document; returns it. Raises Refused (nothing written)."""
    from tools import fs_mirror
    doc = build(run_dir)
    con = fs_mirror.connect() if con is None else con
    check(doc, fs_mirror.get(con, DOC_PATH), allow_fewer)
    fs_mirror.put(con, DOC_PATH, doc, "shadow_history_publish", merge=False)
    return doc


def totals(trades):
    """{leg: (closed trades, sum of pnl_usd)}"""
    out = {}
    for t in trades:
        n, s = out.get(t["leg"], (0, 0.0))
        out[t["leg"]] = (n + 1, round(s + (t.get("pnl_usd") or 0.0), 2))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", default=None, help="one backup folder (default: the newest)")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--allow-fewer", action="store_true")
    a = ap.parse_args(argv)
    try:
        run = a.run_dir or newest_run()
        doc = publish(run, a.allow_fewer) if a.write else build(run)
    except Refused as e:
        print(f"REFUSED: {e}")
        return 1
    print(f"{'WRITTEN' if a.write else 'NOT WRITTEN (no --write)'}: {doc['n']} closed trades, as of {doc['as_of']}")
    for leg, (n, s) in sorted(totals(doc["trades"]).items()):
        print(f"  {leg:18s} {n:4d}  {s:+,.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
