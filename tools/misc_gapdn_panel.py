"""Build the pinned side panel for augur_strategies/MISC_GAPDN_1_0.py (chat 34 STRATEGY HUNT, super dive 2026-12-19,
prereg C:/EdgeLog/manager/prereg/superdive1219-gapdn.md).

One row per session, 20 slots a row = SIPORB's in-play list for that session (the 20 highest opening-5-minute
Relative Volume names that pass SIPORB's filters 1-3; chosen by tools/rocfrontier/r5_siporb.py from data known at
09:35 ET and stored as one 1-minute file a day in C:/EdgeLog/alpaca_cache/siporb/min1_top/). Slots are in symbol order.

Fields (float64 unless said):
  dates   int64 yyyymmdd                      full   bool: some name has a 1-minute bar starting 15:55 or later
  sym     <U10, '' = empty slot               nb     int16: the name's 1-minute bar count that session (report only)
  pc      the PREVIOUS session's RAW close (siporb daily_raw.parquet; SIPORB's own filter keeps out any name with a
          split in the last 14 sessions, so yesterday's raw close and today's raw minute bars are on one basis)
  atrp    mean true range of the previous 14 sessions (raw daily bars, at least 12 present) / pc
  adv     mean raw close x raw volume of the previous 20 sessions (at least 16 present), dollars
  p930    the open of the first 1-minute bar starting 09:30 .. 09:34 ET (the opening print; none = NaN)
  p935    the open of the first 1-minute bar starting 09:35 .. 09:39 ET (the entry print; none = NaN = no trade)
  mx935   the highest 1-minute high from the 09:35 bar to the close (decides a buy stop)
  close   the session's RAW daily close (the closing-auction print); the last 1-minute close where the daily bar is
          missing
THIS SCRIPT COMPUTES NO RETURN, PNL OR STATISTIC: it stores arrays and prints shapes, coverage and the sha256.
np.savez_compressed stamps every member 1980-01-01, so unchanged inputs reproduce the file byte for byte.

    python tools/misc_gapdn_panel.py                 build -> the pinned path (refuses to overwrite a file)
    python tools/misc_gapdn_panel.py --check         sha256 of the file at the pinned path against the pin
    python tools/misc_gapdn_panel.py --out <path>    a rebuild elsewhere; prints its sha256 against the pin
A rebuild whose sha256 is not the pin is a NEW panel: re-pin it in the plugin, never copy it over the pinned file.
Memory: about 0.6 GB peak (the daily bars of the names that ever make the list).
"""
import argparse
import glob
import hashlib
import os
import sys

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

SRC = "C:/EdgeLog/alpaca_cache/siporb/min1_top"
SIP_RAW = "C:/EdgeLog/alpaca_cache/siporb/daily_raw.parquet"
OUT = "C:/EdgeLog/alpaca_cache/gapdn_panel/gapdn_panel_v1.npz"
PIN = "5b3ad076d20487eb72eae352463cbf07435f1eeaed45b4dc2a862094b6c669ab"   # secret-scan: allow (sha256 of the pinned panel file, not a secret)
SLOTS, ATR_LEN, ADV_LEN = 20, 14, 20


def _day(path):
    d = pd.read_parquet(path, columns=["symbol", "m", "o", "h", "c"])
    if not len(d):
        return None
    sy, si = np.unique(d["symbol"].to_numpy().astype(str), return_inverse=True)
    m = d["m"].to_numpy().astype(np.int64) - 570
    keep = (m >= 0) & (m < 390)
    si, m = si[keep], m[keep]
    n = len(sy)
    O = np.full((n, 390), np.nan); H = np.full((n, 390), np.nan); C = np.full((n, 390), np.nan)
    O[si, m] = d["o"].to_numpy(float)[keep]; H[si, m] = d["h"].to_numpy(float)[keep]; C[si, m] = d["c"].to_numpy(float)[keep]
    first = pd.DataFrame(O[:, 0:5]).bfill(axis=1).to_numpy()[:, 0]      # the first print 09:30 .. 09:34
    entry = pd.DataFrame(O[:, 5:10]).bfill(axis=1).to_numpy()[:, 0]     # the first print 09:35 .. 09:39
    mx = np.fmax.accumulate(H[:, ::-1], axis=1)[:, ::-1]                # highest high from each minute to the close
    last = pd.DataFrame(C).ffill(axis=1).to_numpy()[:, -1]
    return sy, first, entry, mx[:, 5], last, np.isfinite(C).sum(1), bool(m.max() >= 385)


def _lagged_mean(x, n, need):
    """mean of the previous n rows (row t reads t-n .. t-1), NaN unless at least `need` are present"""
    ok = np.isfinite(x)
    cs = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(np.where(ok, x, 0.0), 0)])
    ck = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(ok, 0)])
    out = np.full(x.shape, np.nan)
    k = ck[n:-1] - ck[:-n - 1]
    with np.errstate(invalid="ignore", divide="ignore"):
        out[n:] = np.where(k >= need, (cs[n:-1] - cs[:-n - 1]) / np.maximum(k, 1), np.nan)
    return out


def build():
    files = sorted(glob.glob(os.path.join(SRC, "*.parquet")))
    rows = []
    for f in files:
        r = _day(f)
        if r is not None:
            rows.append((os.path.basename(f)[:10],) + r)
    names = sorted({s for r in rows for s in r[1]})
    print(f"day files {len(files):,}, sessions with names {len(rows):,}, distinct names {len(names):,}", flush=True)
    t = pq.read_table(SIP_RAW, columns=["symbol", "date", "h", "l", "c", "v"], filters=[("symbol", "in", names)]).to_pandas()
    t["date"] = pd.to_datetime(t["date"])
    allc = pq.read_table(SIP_RAW, columns=["date"]).to_pandas()["date"]
    cnt = pd.to_datetime(allc).value_counts()
    days = pd.DatetimeIndex(sorted(cnt.index[cnt >= max(3, 0.25 * cnt.median())]))   # sessions = dates most names have a bar on
    di = days.get_indexer(t["date"]); si = pd.Index(names).get_indexer(t["symbol"].astype(str)); ok = (di >= 0) & (si >= 0)
    T, S = len(days), len(names)

    def fill(col):
        a = np.full((T, S), np.nan); a[di[ok], si[ok]] = t[col].to_numpy(float)[ok]; return a

    H, L, C, V = fill("h"), fill("l"), fill("c"), fill("v")
    del t, allc
    pc = np.vstack([np.full((1, S), np.nan), C[:-1]])
    with np.errstate(invalid="ignore"):
        tr = np.fmax(H - L, np.fmax(np.abs(H - pc), np.abs(L - pc)))
        tr = np.where(np.isfinite(H) & np.isfinite(L) & np.isfinite(pc), tr, np.nan)
    atr = _lagged_mean(tr, ATR_LEN, 12)
    adv = _lagged_mean(C * V, ADV_LEN, 16)
    D = len(rows)
    out = {k: np.full((D, SLOTS), np.nan) for k in ("pc", "atrp", "adv", "p930", "p935", "mx935", "close")}
    sym = np.full((D, SLOTS), "", dtype="<U10"); nb = np.zeros((D, SLOTS), np.int16)
    dates = np.zeros(D, np.int64); full = np.zeros(D, bool)
    name_ix = {s: k for k, s in enumerate(names)}
    for i, (day, sy, p930, p935, mx935, last, n, fl) in enumerate(rows):
        dates[i] = int(day.replace("-", "")); full[i] = fl
        k = min(len(sy), SLOTS)
        sym[i, :k] = sy[:k]; nb[i, :k] = n[:k]
        out["p930"][i, :k], out["p935"][i, :k], out["mx935"][i, :k] = p930[:k], p935[:k], mx935[:k]
        ti = days.get_indexer([pd.Timestamp(day)])[0]
        cols = np.array([name_ix[s] for s in sy[:k]], np.int64)
        if ti >= 0:
            with np.errstate(invalid="ignore", divide="ignore"):
                out["pc"][i, :k] = pc[ti, cols]; out["atrp"][i, :k] = atr[ti, cols] / pc[ti, cols]; out["adv"][i, :k] = adv[ti, cols]
            dc = C[ti, cols]
        else:
            dc = np.full(k, np.nan)
        out["close"][i, :k] = np.where(np.isfinite(dc), dc, last[:k])
    return dict(dates=dates, full=full, sym=sym, nb=nb, **out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        if not os.path.exists(a.out):
            sys.exit(f"{a.out} is not on this machine")
        sha = hashlib.sha256(open(a.out, "rb").read()).hexdigest()
        print(f"{a.out}: sha256 {sha}  ({'matches the pin' if sha == PIN else 'NOT the pin'})")
        sys.exit(0 if sha == PIN else 1)
    if os.path.exists(a.out):
        sys.exit(f"{a.out} exists - a rebuild goes to --out <new path>, never over a pinned file")
    p = build()
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    np.savez_compressed(a.out, **p)
    sha = hashlib.sha256(open(a.out, "rb").read()).hexdigest()
    used = p["sym"] != ""
    print(f"saved {a.out}: {p['dates'].shape[0]:,} sessions {p['dates'][0]} .. {p['dates'][-1]}, full {int(p['full'].sum()):,}, "
          f"slots used {int(used.sum()):,}; coverage pc {np.isfinite(p['pc'][used]).mean():.3f} atrp {np.isfinite(p['atrp'][used]).mean():.3f} "
          f"adv {np.isfinite(p['adv'][used]).mean():.3f} p935 {np.isfinite(p['p935'][used]).mean():.3f}", flush=True)
    print(f"sha256 {sha}  ({'matches the pin' if sha == PIN else 'NOT the pin - a new panel'})", flush=True)


if __name__ == "__main__":
    main()
