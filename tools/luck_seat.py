"""tools/luck_seat.py -- the family-seat luck table (augur_engine/luck_seat.py) and its one-off backfill.

  python tools/luck_seat.py build <result_art.json> [--built YYYY-MM-DD]   write augur_engine/luck_seats.json
  python tools/luck_seat.py backfill <result_art.json> [--commit]          the eight book champions, PC store

`build` takes the desktop job's output (CML_R7 / art_test.py), whole-seat scope. `backfill` reuses the weekly
Sharpe that job already measured (no backtest) and writes ONLY validate.luck_seat, through the store's own put
(Firestore follows). Without --commit it prints what it would write."""
import argparse
import hashlib
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)
from augur_engine import luck_seat as LS  # noqa: E402

INDEX = ["NQ", "ES", "YM", "RTY", "QQQ"]
MARKETS = {"PICK6": ["SPY"]}


def table_from(path, built):
    raw = open(path, "rb").read()
    res, seats = json.loads(raw), {}
    for run in res.values():
        s = run["seat"]
        seats[s["fam"]] = {"instruments": MARKETS.get(s["fam"], INDEX), "weeks": s["T"], "tries": s["K_full"],
                           "sampled": s["K_rerun"], "r_min": round(s["r_min"], 2), "n95": round(s["n95"], 2)}
    return {"built": built, "data_to": "2025-06-30", "method": "famdsr1222 1ea847bb88be",
            "source_sha256": hashlib.sha256(raw).hexdigest(), "seats": seats}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("build", "backfill"))
    ap.add_argument("result")
    ap.add_argument("--built", default=time.strftime("%Y-%m-%d"))
    ap.add_argument("--commit", action="store_true")
    a = ap.parse_args(argv)
    if a.what == "build":
        with open(LS.TABLE, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(table_from(a.result, a.built), fh, indent=1)
            fh.write("\n")
        print("wrote", LS.TABLE)
        return 0
    import fs_mirror as M
    con, tab = M.connect(), LS.load_table()
    for rid, run in json.load(open(a.result)).items():
        s, doc = run["seat"], M.get(con, "runs/%s" % rid)
        row = LS.seat_of(tab, (doc or {}).get("famKey"), (doc or {}).get("instrument"))
        if row is None or not isinstance(doc.get("validate"), dict):
            print(rid, "SKIPPED: no validate block or no seat row")
            continue
        out = LS.reading(tab, doc["famKey"], row, s["sharpe"], s["T"],
                         LS.tries_in_store(doc["famKey"], row["instruments"]))
        print(rid, doc["famKey"], json.dumps(out))
        if a.commit:
            M.put(con, "runs/%s" % rid, {"validate": {"luck_seat": out}}, "S8 ML")
    print("written" if a.commit else "DRY RUN, nothing written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
