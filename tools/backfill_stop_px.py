"""backfill_stop_px.py - board 202 (11-30): recover the engine's initial stop for old Webull
ENTRY rows that were written before the leg logged stop_px (NOISE_382 before 2026-11-02).

READ-ONLY / LOG-ONLY. It never touches signals.csv, state, orders or Firestore. For each
ENTRY row of `--leg` with an empty stop_px it replays the leg exactly as cloud_signal does
live (same CROWN_LEGS cfg, return_levels on, window = the leg's warm-up sessions ending on
that trade's own session, from the box's QQQ bar cache) and keeps the engine trade whose
entry_time AND side equal the row's ref_time / side. No exact match -> the row stays blank
(never guessed). Output: a CSV (leg, trade_id, ref_time, side, entry_px, stop_px, risk_ps,
match) for PNL Blotter to read beside the trade rows.

Run on the box:  ~/edgelog/venv/bin/python tools/backfill_stop_px.py --leg NOISE_382 \
    --signals ~/edgelog/cloud_signal/signals.csv --out /tmp/stop_backfill_NOISE_382.csv
"""
import argparse
import csv
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

FIELDS = ["leg", "trade_id", "ref_time", "side", "entry_px", "stop_px", "risk_ps", "match"]


def missing_rows(signals_path, leg):
    with open(signals_path, newline="") as fh:
        return [r for r in csv.DictReader(fh)
                if r.get("leg") == leg and r.get("event") == "ENTRY"
                and not (r.get("stop_px") or "").strip()]


def match_stop(trades, ref_time, side):
    """The engine trade with this exact entry time and side -> its cent stop, else None."""
    want = pd.Timestamp(ref_time)
    for t in trades:
        if t.get("side") != side:
            continue
        if pd.Timestamp(t["entry_time"]) != want:
            continue
        lv = t.get("levels") or {}
        return lv.get("stop_px")
    return None


def run(leg, signals_path, out_path, log=print, json_path=None):
    import api.cloud_signal as cs
    cfg = cs.CROWN_LEGS.get(leg) or getattr(cs, "SHADOW_LEGS", {}).get(leg)
    if cfg is None:
        raise SystemExit(f"unknown leg {leg}")
    if not (cfg.get("resting_levels") and cs._leg_accepts_return_levels(cfg["strategy"])):
        raise SystemExit(f"{leg}: strategy {cfg['strategy']} does not report levels")
    rows = missing_rows(signals_path, leg)
    log(f"{leg}: {len(rows)} ENTRY row(s) without stop_px")
    df = cs.historical_bars(cfg["timeframe"])
    warm = int(cfg.get("warmup_sessions") or cs.DEFAULT_WARMUP_SESSIONS)
    cache = {}
    out = []
    for r in rows:
        ref = pd.Timestamp(r["ref_time"])
        day = ref.tz_convert("US/Eastern").date()
        if day not in cache:
            now = pd.Timestamp(f"{day} 16:10", tz="US/Eastern")
            arrays = cs.closed_arrays(df, now, cfg["timeframe"], warm)
            cache[day] = cs.run_leg_trades(cfg, arrays, leg_key=leg, log=lambda *_: None) \
                if arrays is not None else []
        stop = match_stop(cache[day], r["ref_time"], r["side"])
        px = float(r["ref_price"])
        out.append({"leg": leg, "trade_id": r["trade_id"], "ref_time": r["ref_time"],
                    "side": r["side"], "entry_px": px,
                    "stop_px": "" if stop is None else stop,
                    "risk_ps": "" if stop is None else round(abs(px - float(stop)), 2),
                    "match": "exact" if stop is not None else "none"})
    with open(os.path.abspath(out_path), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(out)
    n = sum(1 for o in out if o["match"] == "exact")
    log(f"{leg}: {n} of {len(out)} matched -> {os.path.abspath(out_path)}")
    if json_path:
        write_json(json_path, out)
        log(f"merged {n} exact stop(s) into {os.path.abspath(json_path)}")
    return out


def write_json(json_path, rows):
    """Merge the EXACT rows into {trade_id: {stop_px, risk_ps}} (api/qqq_exec publishes it as
    meta/qqq_exec.stop_backfill). Other legs' entries are kept; atomic replace."""
    import json
    path = os.path.abspath(os.path.expanduser(json_path))
    cur = {}
    if os.path.exists(path):
        with open(path) as fh:
            cur = json.load(fh) or {}
    for o in rows:
        if o["match"] == "exact":
            cur[o["trade_id"]] = {"stop_px": float(o["stop_px"]), "risk_ps": float(o["risk_ps"])}
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(cur, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)
    return cur


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--leg", required=True)
    ap.add_argument("--signals", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--json", default=None,
                    help="also merge exact rows into this JSON (box: ~/edgelog/cloud_signal/stop_backfill.json)")
    a = ap.parse_args(argv)
    run(a.leg, os.path.expanduser(a.signals), os.path.expanduser(a.out), json_path=a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
