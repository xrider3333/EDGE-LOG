"""Build the pinned side panel for augur_strategies/MISC_OHABIT_1_0.py (BOOKOPT r2, lane STOCK_SEAM, cell OHABIT).

The lane's s10_panel.py (C:/EdgeLog/_anatomy_cache/bookopt1130/r2/STOCK_SEAM/s10_panel.py) adapted for the house: it
writes C:/EdgeLog/alpaca_cache/ohabit_panel/ohabit_panel_v1.npz and reads house data only, no lane file. The two lane
steps it stands on are kept expression for expression:
  * s01_marks.py one(), for the fields the panel needs: per name, the 1-minute Alpaca SIP split-adjusted bars
    C:/EdgeLog/alpaca_cache/pick6_1m/<NAME>.csv.gz (time = bar START, epoch s UTC -> America/New_York; bars starting
    09:30 .. 15:59 kept) on a 390-minute grid per day: o0930 / o0935 / o0945 / o1000 = the open of the first bar
    starting at or after that clock (bfill inside the day), c1600 = the close of the day's last bar (ffill), lastm =
    the last bar's start minute, nbars = the day's bar count; stored float32 / int16 as the lane's marks parquet;
  * sslib.load / members / full_session and s10's raw-close block: rows = every date any name has a bar, through
    2026-11-18 (half days included: the habit window counts them); names = every pick6_1m file (202, SPY included);
    member = the year's point-in-time top-100 list (tools/data/eodrev_universe_pit100.json, a byte copy of the hunt's
    universe_pit100.json; 2016 uses the 2017 list); full = SPY's last bar starts 15:59 and SPY has >= 380 bars;
    bars_ok = >= 300 bars; rawp = the previous session's RAW close: siporb daily_raw.parquet to 2026-06-30, the EODREV
    as-is panel (eodrev_u100_panel_asif.npz) after it, else the split-adjusted c1600 x the last known raw / adjusted
    ratio (1.0 for a name with none: BRK_B, SPY, KHC).
np.savez_compressed stamps every member 1980-01-01, so unchanged inputs reproduce the pinned file byte for byte
(sha256 3087d3a608146016f3afd76a47870e76704bfc39d30fe3745000b178e4b3ef68). THIS SCRIPT COMPUTES NO RETURN, PNL OR
STATISTIC: it stores arrays and prints shapes, coverage and the sha256.

    python tools/misc_ohabit_panel.py                        build -> the pinned path (refuses to overwrite a file)
    python tools/misc_ohabit_panel.py --out <path>           a rebuild elsewhere; prints its sha256 against the pin
    python tools/misc_ohabit_panel.py --check [--shard i/n]  rebuild in memory and compare with the pinned panel, array
                                                             by array (a shard = names i, i+n, ... plus SPY, on the
                                                             pinned panel's rows; 8 shards keep each run near a minute)
Inputs that move: the as-is panel is refreshed by the EODREV jobs, so a rebuild after a refresh can differ in rawp
after 2026-06-30 (the engine validate window ends 2026-06-30); a re-pull of pick6_1m re-adjusts splits. A rebuild
whose sha256 is not the pin is a NEW panel: re-pin it in the plugin, never copy it over the pinned file.
Memory: one name's CSV at a time (~0.2 GB peak); the panel is 2,611 rows x 202 names.
"""
import argparse
import hashlib
import io
import json
import os
import sys

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = "C:/EdgeLog/alpaca_cache/pick6_1m/"
UNIVERSE = os.path.join(REPO, "tools", "data", "eodrev_universe_pit100.json")
HUNT_UNIVERSE = "C:/EdgeLog/_anatomy_cache/opus_hunt1109/universe_pit100.json"
SIP_RAW = "C:/EdgeLog/alpaca_cache/siporb/daily_raw.parquet"
ASIF = "C:/EdgeLog/alpaca_cache/eodrev_panel/eodrev_u100_panel_asif.npz"
OUT = "C:/EdgeLog/alpaca_cache/ohabit_panel/ohabit_panel_v1.npz"
PIN = "3087d3a608146016f3afd76a47870e76704bfc39d30fe3745000b178e4b3ef68"   # secret-scan: allow (sha256 of the pinned panel file, not a secret)
LAST_DAY = 20261118                 # v1 ends on pick6_1m's last day
RAW_END = 20260630                  # siporb daily raw to here, the as-is panel after
FIELDS = ("o0930", "o0935", "o0945", "o1000", "c1600", "lastm", "nbars")
KEYS = ("dates", "names", "full", "o930", "o935", "o945", "o1000", "rawp", "member", "bars_ok")   # the lane's order


def marks(name):
    """s01_marks.one() restricted to FIELDS: same grid, same fills, same dtypes."""
    df = pd.read_csv(SRC + name + ".csv.gz", usecols=["time", "open", "close"])
    ts = pd.to_datetime(df["time"].values, unit="s", utc=True).tz_convert("America/New_York")
    mod = (ts.hour * 60 + ts.minute).values - 570
    keep = (mod >= 0) & (mod < 390)
    date = (ts.year * 10000 + ts.month * 100 + ts.day).values[keep]
    mod = mod[keep]
    o = df["open"].values[keep]
    c = df["close"].values[keep]
    days, di = np.unique(date, return_inverse=True)
    nd = len(days)
    C = np.full((nd, 390), np.nan)
    O = np.full((nd, 390), np.nan)
    C[di, mod] = c
    O[di, mod] = o
    has = ~np.isnan(C)
    lastm = np.where(has.any(axis=1), 389 - np.argmax(has[:, ::-1], axis=1), -1)
    nb = has.sum(axis=1)
    Cf = pd.DataFrame(C).ffill(axis=1).values
    Ob = pd.DataFrame(O).bfill(axis=1).values
    out = pd.DataFrame({"date": days.astype(np.int64), "name": [name] * nd,
                        "o0930": Ob[:, 0].astype(np.float32), "o0935": Ob[:, 5].astype(np.float32),
                        "o0945": Ob[:, 15].astype(np.float32), "o1000": Ob[:, 30].astype(np.float32),
                        "c1600": Cf[:, 389].astype(np.float32),
                        "lastm": lastm.astype(np.int16), "nbars": nb.astype(np.int16)})
    return out[out["date"] <= LAST_DAY]


def members(days, names, U):
    """sslib.members(): the calendar year's list (2016 -> 2017), '.' -> '_'."""
    yrs = days // 10000
    M = pd.DataFrame(False, index=days, columns=names)
    for y in np.unique(yrs):
        lst = U[str(max(int(y), 2017))]
        cols = [x.replace(".", "_") for x in lst if x.replace(".", "_") in M.columns]
        M.loc[yrs == y, cols] = True
    return M


def raw_prev_close(days, names, c1600):
    """s10's raw-close block: siporb daily raw, the as-is panel after RAW_END, else the carried ratio; shifted one row."""
    syms = [n.replace("_", ".") for n in names]
    t = pq.read_table(SIP_RAW, columns=["symbol", "date", "c"], filters=[("symbol", "in", syms)]).to_pandas()
    t["d"] = pd.to_datetime(t["date"]).dt.strftime("%Y%m%d").astype(np.int64)
    R = t.pivot_table(index="d", columns="symbol", values="c", aggfunc="last")
    R.columns = [c.replace(".", "_") for c in R.columns]
    R = R.reindex(index=days, columns=names)
    Z = np.load(ASIF)
    A = pd.DataFrame(Z["raw"], index=Z["dates"], columns=[str(x).replace(".", "_") for x in Z["names"]]).reindex(
        index=days, columns=names)
    late = days > RAW_END
    R.loc[late] = A.loc[late]
    adj = c1600
    rc = R.where(R.notna(), adj * (R / adj).ffill().fillna(1.0))
    return rc.shift(1)


def build(names, days=None):
    """The panel arrays for `names` (all pick6_1m names by default). `days` = the row set (default: every date any of
    these names has a bar)."""
    with open(UNIVERSE, "rb") as fh:
        ub = fh.read()
    if os.path.exists(HUNT_UNIVERSE):
        with open(HUNT_UNIVERSE, "rb") as fh:
            assert fh.read() == ub, "tools/data/eodrev_universe_pit100.json is not the hunt's universe_pit100.json"
    U = json.loads(ub.decode("utf-8"))
    parts = []
    for i, n in enumerate(names):
        parts.append(marks(n))
        if i % 25 == 0:
            print("parsed %d / %d (%s)" % (i + 1, len(names), n), flush=True)
    df = pd.concat(parts, ignore_index=True)
    del parts
    P = {}
    for f in FIELDS:
        P[f] = df.pivot(index="date", columns="name", values=f).sort_index()
    if days is None:
        days = P["c1600"].index.values.astype(np.int64)
    names = sorted(names)
    for f in FIELDS:
        P[f] = P[f].reindex(index=days, columns=names).astype("float64")
    RP = raw_prev_close(days, names, P["c1600"])
    M = members(days, names, U)
    full = ((P["lastm"]["SPY"] >= 389) & (P["nbars"]["SPY"] >= 380)).values
    return {"dates": np.asarray(days, np.int64), "names": np.array(names), "full": full,
            "o930": P["o0930"].values.astype("float64"), "o935": P["o0935"].values.astype("float64"),
            "o945": P["o0945"].values.astype("float64"), "o1000": P["o1000"].values.astype("float64"),
            "rawp": RP.values.astype("float64"), "member": M.values.astype(bool),
            "bars_ok": (P["nbars"].values >= 300)}


def npz_bytes(arrays):
    buf = io.BytesIO()
    np.savez_compressed(buf, **{k: arrays[k] for k in KEYS})
    return buf.getvalue()


def compare(new, pinned_path, cols=None):
    """Array-by-array equality with the pinned panel (NaN == NaN). `cols` = the pinned columns `new` holds."""
    z = np.load(pinned_path, allow_pickle=False)
    bad = []
    for k in KEYS:
        a, b = new[k], z[k]
        if cols is not None and k not in ("dates", "full"):
            b = b[:, cols] if b.ndim == 2 else b[cols]
        if k == "names" and cols is not None:          # a shard's string width can be narrower: compare the text
            same = [str(x) for x in a] == [str(x) for x in b]
        else:
            same = a.dtype == b.dtype and a.shape == b.shape and (
                np.array_equal(a, b, equal_nan=True) if a.dtype.kind == "f" else np.array_equal(a, b))
        if not same:
            nd = None
            if a.shape == b.shape and a.dtype.kind == "f":
                nd = int((~((a == b) | (np.isnan(a) & np.isnan(b)))).sum())
            bad.append("%s (dtype %s/%s, shape %s/%s, cells differing %s)" % (k, a.dtype, b.dtype, a.shape, b.shape, nd))
        print("  %-8s %s" % (k, "identical" if same else "DIFFERS"), flush=True)
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--shard", default=None, help="i/n: names i, i+n, ... plus SPY (implies --check)")
    a = ap.parse_args()
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)   # IDLE priority
    names = sorted(f[:-7] for f in os.listdir(SRC) if f.endswith(".csv.gz"))
    if "SPY" not in names:
        sys.exit("no SPY 1-minute file (the FULL-session clock) - nothing written")
    if a.shard:
        i, n = (int(x) for x in a.shard.split("/"))
        z = np.load(OUT, allow_pickle=False)
        pn = [str(x) for x in z["names"]]
        assert pn == names, "the pinned panel's names are not the pick6_1m file list"
        sub = sorted(set(names[i::n]) | {"SPY"})
        new = build(sub, days=z["dates"])
        cols = np.array([pn.index(s) for s in sub])
        print("shard %s: %d names (%s .. %s), %d rows" % (a.shard, len(sub), sub[0], sub[-1], len(new["dates"])))
        bad = compare(new, OUT, cols)
        print("SHARD %s %s" % (a.shard, "IDENTICAL to the pinned panel" if not bad else "DIFFERS: " + "; ".join(bad)))
        return 1 if bad else 0
    new = build(names)
    raw = npz_bytes(new)
    sha = hashlib.sha256(raw).hexdigest()
    print("panel rows %d (%d .. %d), names %d, full sessions %d, sha256 %s (%s the pin)"
          % (len(new["dates"]), new["dates"][0], new["dates"][-1], len(new["names"]), int(new["full"].sum()), sha,
             "=" if sha == PIN else "NOT"))
    if a.check:
        bad = compare(new, OUT)
        print("CHECK %s" % ("IDENTICAL to the pinned panel" if not bad else "DIFFERS: " + "; ".join(bad)))
        return 1 if bad else 0
    if os.path.exists(a.out):
        sys.exit("%s exists - not overwritten (a pinned panel is never replaced in place; use --out)" % a.out)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out + ".tmp", "wb") as fh:
        fh.write(raw)
    os.replace(a.out + ".tmp", a.out)
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
