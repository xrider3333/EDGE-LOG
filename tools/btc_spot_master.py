"""Build and register the Bitcoin spot US-session master (desktop hunt 2026-12-03, MANAGER go, board row 236).

RESEARCH PROXY, NOT A TRADED INSTRUMENT: Bitstamp BTC/USD spot 5-minute bars (public endpoint, no key), cut to
weekdays 09:30-16:00 ET so the engine sees an ordinary RTH day (78 bars). It stands in for CME Bitcoin futures or a
spot fund during the US cash session; it has no futures basis, no exchange holidays and no contract rolls.

  --session rth   SPOT_BTC_5m_RTH.csv   instrument BTC, timeframe 5m, session rth, source bitstamp_spot_rth
  --session 24h   SPOT_BTC_5m_24H.csv   instrument BTC, timeframe 5m, session eth, source bitstamp_spot_24h
                  (the CME week: Sunday 18:00 ET to Friday 17:00 ET, each day 18:00-17:00, 276 bars)
  --session 24h1m SPOT_BTC_1m_24H.csv   instrument BTC, timeframe 1m, session eth, source bitstamp_spot_24h
                  (the same CME week on 1-minute bars, 1,380 a day; raw files `btcusd_1m*.csv`, endpoint step 60)

Input: the raw pull, one or more `btcusd_5m*.csv` files (ts,open,high,low,close,volume; ts = UTC epoch seconds of the
bar's open) in --raw. Duplicated timestamps across files are dropped. No bar is invented: an interval the venue did
not return stays missing.

Idempotent: a row whose filename is already registered is updated in place. No other row is read or written.

usage: python tools/btc_spot_master.py --raw DIR [--db PATH] [--uploads DIR] [--end 2026-06-30] [--session rth|24h] [--dry-run]
"""
import argparse
import datetime as dt
import glob
import hashlib
import json
import os
import sqlite3
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from augur_engine.master_write import write_master_csv  # noqa: E402

# session -> (filename, source, registry session, clock shift in hours, first minute, end minute, cut in words, manifest,
#             bar minutes)
SESSIONS = {
    "rth": ("SPOT_BTC_5m_RTH.csv", "bitstamp_spot_rth", "rth", 0, 570, 960,
            "weekdays 09:30-16:00 ET (bar opens 09:30 .. 15:55)", "btc_spot_master_manifest.json", 5),
    "24h": ("SPOT_BTC_5m_24H.csv", "bitstamp_spot_24h", "eth", 6, 0, 1380,
            "the CME week: Sunday 18:00 ET to Friday 17:00 ET, each day 18:00-17:00 (bar opens 18:00 .. 16:55)",
            "btc_spot_24h_master_manifest.json", 5),
    "24h1m": ("SPOT_BTC_1m_24H.csv", "bitstamp_spot_24h", "eth", 6, 0, 1380,
              "the CME week: Sunday 18:00 ET to Friday 17:00 ET, each day 18:00-17:00 (bar opens 18:00 .. 16:59)",
              "btc_spot_24h_1m_master_manifest.json", 1),
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def build(raw_dir, end, shift_h, open_min, close_min, bar_min=5):
    pattern = "btcusd_%dm*.csv" % bar_min
    files = sorted(glob.glob(os.path.join(raw_dir, pattern)))
    if not files:
        sys.exit("no %s in %s" % (pattern, raw_dir))
    df = pd.concat([pd.read_csv(f) for f in files]).drop_duplicates("ts").sort_values("ts")
    t = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert("America/New_York")
    s = t.dt.tz_localize(None) + pd.Timedelta(hours=shift_h)      # a session = one calendar day on the shifted clock
    mn = s.dt.hour * 60 + s.dt.minute
    keep = (s.dt.dayofweek < 5) & (mn >= open_min) & (mn < close_min) & (s.dt.strftime("%Y-%m-%d") <= end)
    out = df.loc[keep.values, ["ts", "open", "high", "low", "close", "volume"]].rename(columns={"ts": "time"})
    bad = out[(out.high < out.low) | (out.open <= 0) | (out.close <= 0)]
    if len(bad):
        sys.exit("bad bars in the raw pull: %d" % len(bad))
    return out, files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--db", default=os.path.join(ROOT, "optimizer_history.db"))
    ap.add_argument("--uploads", default=os.path.join(ROOT, "augur_uploads"))
    ap.add_argument("--end", default="2026-06-30")
    ap.add_argument("--session", choices=sorted(SESSIONS), default="rth")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    FILENAME, SOURCE, SESS, shift_h, open_min, close_min, cut_words, manifest, bar_min = SESSIONS[a.session]
    TF = "%dm" % bar_min
    out, files = build(a.raw, a.end, shift_h, open_min, close_min, bar_min)
    t = pd.to_datetime(out["time"], unit="s", utc=True).dt.tz_convert("America/New_York")
    first, last = t.iloc[0].strftime("%Y-%m-%d %H:%M"), t.iloc[-1].strftime("%Y-%m-%d %H:%M")
    per_day = (t.dt.tz_localize(None) + pd.Timedelta(hours=shift_h)).dt.strftime("%Y-%m-%d").value_counts()
    full = (close_min - open_min) // bar_min
    print("%s rows %d  %s .. %s  sessions %d  short sessions (<%d bars) %d  zero-volume bars %.2f%%" % (
        FILENAME, len(out), first, last, len(per_day), full - 2, int((per_day < full - 2).sum()),
        100.0 * float((out.volume == 0).mean())))
    if a.dry_run:
        return
    path = os.path.join(a.uploads, FILENAME)
    write_master_csv(out, path)                 # refuses to lose rows: a shorter --end stops here
    prov = {"source": SOURCE, "vendor": "Bitstamp BTC/USD spot, public /api/v2/ohlc, step %d" % (60 * bar_min),
            "what": "RESEARCH PROXY for CME Bitcoin futures / a spot fund; not a traded instrument",
            "session_cut": cut_words, "raw_files": [os.path.basename(f) for f in files],
            "registered_by": "tools/btc_spot_master.py", "registered_at": dt.datetime.now().strftime("%Y-%m-%dT%H:%M"),
            "columns": "time,open,high,low,close,volume", "date_from": first, "date_to": last, "total_rows": int(len(out)),
            "sha256": sha256(path), "bytes": os.path.getsize(path), "rolls_file": None}
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", manifest), "w", encoding="utf-8", newline="\n") as f:
        json.dump({k: prov[k] for k in ("source", "vendor", "what", "session_cut", "date_from", "date_to", "total_rows",
                                        "sha256", "bytes")} | {"filename": FILENAME}, f, indent=1)
        f.write("\n")
    conn = sqlite3.connect(a.db)
    try:
        now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        name = "BTC %s %s - Bitstamp spot (research proxy)" % (TF, a.session.upper()[:3])
        row = conn.execute("SELECT id FROM csv_files WHERE filename=?", (FILENAME,)).fetchone()
        if row:
            conn.execute("UPDATE csv_files SET name=?,instrument=?,rows=?,date_from=?,date_to=?,timeframe=?,is_master=1,"
                         "source=?,provenance=?,session=? WHERE id=?",
                         (name, "BTC", len(out), first[:10], last[:10], TF, SOURCE, json.dumps(prov), SESS, row[0]))
            print("updated", FILENAME, "id", row[0])
        else:
            cur = conn.execute("INSERT INTO csv_files (name,filename,instrument,rows,date_from,date_to,created_at,timeframe,"
                               "is_master,source,provenance,session) VALUES (?,?,?,?,?,?,?,?,1,?,?,?)",
                               (name, FILENAME, "BTC", len(out), first[:10], last[:10], now, TF, SOURCE, json.dumps(prov), SESS))
            print("registered", FILENAME, "id", cur.lastrowid)
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
