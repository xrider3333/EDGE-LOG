"""Check the 10-second capture against NinjaTrader's OWN 1-minute bars (owner 12-13, PAPER-NT8 #622).

Every 10 s bar the capture holds - live, rebuilt from NinjaTrader tick history (rt=4), or taken from bar history
with no ticks (rt=3) - is summed into minutes (backfill_1m_from_10s.aggregate, END-stamp aware) and compared with
NinjaTrader's 1-minute bars for the same contract and the full ETH session. Same feed, same contract, so a
back-filled minute should match to the tick and to the contract; a mismatch is a capture problem, not a feed one.

The reference bars come from the EdgeLogHistFetch add-on (minute history goes back years, unlike ticks):

  python tools/check_10s_vs_1m.py queue  [--since 2026-06-23]   # one 1-minute ETH request per symbol per week
  python tools/check_10s_vs_1m.py check  [--since ...] [--json] # compare what has arrived; writes the report

Report: C:\\EdgeLog\\nt_hist\\check_10s_vs_1m.json - per symbol and per class (live / tick back-fill / bar
history): minutes compared, OHLC exact, volume exact, and the worst mismatches. The 1m master NOADJ_*_1m_ETH is
NOT the yardstick: since 10-01 its recent rows come from another feed (exact-OHLC agreement falls from ~97% in
September to under 50% in December on NQ) - comparing against it measures the feed difference, not the capture.
"""
import argparse
import datetime as dt
import glob
import json
import os
import sys
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
EL = os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"
ET = ZoneInfo("America/New_York")
SYMS = ("NQ", "ES")
SINCE = "2026-06-23"
TICK = 0.25
CLASSES = {"live": (1, 2), "tick_backfill": (4,), "bar_history": (0, 3)}


def ref_dir():
    return os.path.join(EL, "nt_hist", "out", "ref1m")


def _segments(sym, since, now, contract):
    """(label, contract, from_utc, to_utc): trading weeks from `since`, split where the front contract rolls so
    each request names the contract the capture was on. Session D = D-1 18:00 ET .. D 17:00 ET. Only stretches
    that closed an hour+ before `now` (a closed week is asked for once)."""
    d = dt.datetime.strptime(since, "%Y-%m-%d").date()
    end = now.astimezone(ET).date()
    seg = None
    while d <= end + dt.timedelta(days=1):
        if d.weekday() < 5:
            a = dt.datetime.combine(d - dt.timedelta(days=1), dt.time(18), ET)
            b = dt.datetime.combine(d, dt.time(17), ET)
            c = contract(sym, d)
            if seg and (seg[1] != c or d.weekday() == 0):
                yield seg
                seg = None
            if b > now - dt.timedelta(hours=1):
                break
            seg = (seg[0], c, seg[2], b) if seg else (d, c, a, b)
        d += dt.timedelta(days=1)
    if seg:
        yield seg


def queue(since=SINCE, now=None, log=print, dry_run=False):
    import nt_hist_backfill as H
    H.EL = EL
    now = now or dt.datetime.now(ET)
    os.makedirs(ref_dir(), exist_ok=True)
    made = []
    for sym in SYMS:
        for d0, instr, a, b in _segments(sym, since, now, H.front_contract):
            tag = f"{d0:%Y%m%d}_{instr.replace(' ', '').replace('-', '')}"
            name = f"bars_ref1m_{sym}_{tag}"
            out = os.path.join(ref_dir(), f"{sym}_1m_eth_{tag}.csv")
            if os.path.exists(out) or H._already(name):
                continue
            au, bu = a.astimezone(dt.timezone.utc), b.astimezone(dt.timezone.utc)
            fields = {"instrument": instr, "kind": "bars", "period": "Minute", "value": "1",
                      "from": au.strftime("%Y-%m-%dT%H:%M:%SZ"), "to": bu.strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "hours": H.ETH_HOURS, "out": out}
            log(("would queue " if dry_run else "queued ") + f"{name}: {instr} {fields['from']}..{fields['to']}")
            if not dry_run:
                H.write_req(name, fields)
            made.append(name)
    return made


def _load_ref(sym):
    """NinjaTrader 1m bars, END-stamped -> START-stamped (the library convention aggregate() also returns)."""
    files = sorted(glob.glob(os.path.join(ref_dir(), f"{sym}_1m_eth_*.csv")))
    if sym == "NQ":                                              # the daily RTH pulls the night job already makes
        files += sorted(glob.glob(os.path.join(EL, "nt_hist", "out", "NQ_daily_*.csv")))
    parts = []
    for f in files:
        try:
            d = pd.read_csv(f, usecols=["time", "open", "high", "low", "close", "volume"])
        except (ValueError, OSError, pd.errors.EmptyDataError):
            continue
        parts.append(d)
    if not parts:
        return None
    r = pd.concat(parts, ignore_index=True).drop_duplicates("time", keep="last")
    r["time"] = r["time"].astype("int64") - 60
    return r


def compare(d10, ref):
    """Return (summary dict, mismatch frame). d10 = 10 s rows (END-stamped), ref = START-stamped 1m bars."""
    from backfill_1m_from_10s import aggregate
    d10 = d10.drop_duplicates("time", keep="last").copy()
    a = aggregate(d10)
    d10["min"] = ((d10["time"] - 1) // 60) * 60
    rts = d10.groupby("min")["rt"].agg(lambda s: set(int(x) for x in s))

    def cls(s):
        if s & {1, 2}:
            return "live"
        if 4 in s:
            return "tick_backfill"
        return "bar_history"
    a = a.merge(rts.map(cls).rename("cls"), left_on="time", right_index=True, how="left")
    j = a.merge(ref, on="time", suffixes=("", "_r"))
    if j.empty:
        return {}, j
    px = ["open", "high", "low", "close"]
    diff_ticks = (j[px].values - j[[p + "_r" for p in px]].values) / TICK
    j["ohlc_ok"] = (abs(diff_ticks) < 1e-6).all(axis=1)
    j["max_tick_diff"] = abs(diff_ticks).max(axis=1)
    j["vol_diff"] = j["volume"] - j["volume_r"]
    j["vol_ok"] = j["vol_diff"] == 0
    out = {}
    for c, g in j.groupby("cls"):
        out[c] = {"minutes": int(len(g)), "ohlc_exact": round(float(g["ohlc_ok"].mean()), 4),
                  "vol_exact": round(float(g["vol_ok"].mean()), 4),
                  "ohlc_off_gt_1_tick": int((g["max_tick_diff"] > 1).sum()),
                  "vol_off_gt_2pct": int((g["vol_diff"].abs() > 0.02 * g["volume_r"].clip(lower=1)).sum()),
                  "from": dt.datetime.fromtimestamp(int(g["time"].min()), ET).strftime("%Y-%m-%d"),
                  "to": dt.datetime.fromtimestamp(int(g["time"].max()), ET).strftime("%Y-%m-%d")}
    bad = j[~(j["ohlc_ok"] & j["vol_ok"])].copy()
    bad["score"] = bad["max_tick_diff"] + bad["vol_diff"].abs() / bad["volume_r"].clip(lower=1) * 100
    return out, bad.sort_values("score", ascending=False)


def check(since=SINCE, capture_dir=None, as_json=False, report_path=None):
    capture_dir = capture_dir or os.path.join(EL, "ohlc")
    since_ts = int(dt.datetime.strptime(since, "%Y-%m-%d").replace(tzinfo=ET).timestamp())
    report = {"generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "since": since,
              "yardstick": "NinjaTrader 1-minute bars, same contract, ETH", "symbols": {}}
    for sym in SYMS:
        ref = _load_ref(sym)
        p = os.path.join(capture_dir, f"{sym}_10s.csv")
        if ref is None or not os.path.exists(p):
            report["symbols"][sym] = {"note": "no reference 1m bars yet - run `queue` and let NinjaTrader answer"}
            continue
        d10 = pd.read_csv(p)
        d10 = d10[d10["time"] >= since_ts]
        summ, bad = compare(d10, ref[ref["time"] >= since_ts])
        worst = [{"minute_et": dt.datetime.fromtimestamp(int(r.time), ET).strftime("%Y-%m-%d %H:%M"),
                  "class": r.cls, "ticks_off": float(r.max_tick_diff), "vol": int(r.volume),
                  "vol_nt": int(r.volume_r)} for r in bad.head(15).itertuples()]
        report["symbols"][sym] = {"by_class": summ, "worst": worst}
    report_path = report_path or os.path.join(EL, "nt_hist", "check_10s_vs_1m.json")
    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    os.replace(report_path + ".tmp", report_path)
    if as_json:
        print(json.dumps(report, indent=1))
    else:
        for sym, r in report["symbols"].items():
            if "note" in r:
                print(f"{sym}: {r['note']}")
                continue
            for c, s in r["by_class"].items():
                print(f"{sym} {c:13s} {s['minutes']:7,d} min  OHLC exact {s['ohlc_exact']:.1%}  volume exact "
                      f"{s['vol_exact']:.1%}  >1 tick off {s['ohlc_off_gt_1_tick']}  vol >2% off "
                      f"{s['vol_off_gt_2pct']}  ({s['from']}..{s['to']})")
        print("report:", report_path)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["queue", "check"])
    ap.add_argument("--since", default=SINCE)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "queue":
        queue(since=a.since, dry_run=a.dry_run)
    else:
        check(since=a.since, as_json=a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
