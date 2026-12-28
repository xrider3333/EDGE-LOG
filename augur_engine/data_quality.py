"""Data-quality gate (Backtesting Stack pill 2.2; ROADMAP #24) — structural asserts
on OHLCV masters. Streamlit-free, numpy/pandas only.

Two-layer design (the statistical layer — IsolationForest / inverse-PCA — is pill 2.3,
not here). This module is the HARD layer: impossible-data checks that should never fire
on a healthy file:

  • bad_hl        high < low
  • bad_range     open/close outside [low, high]
  • nonpos_price  a price <= 0  (FAIL on non-adjusted sources; WARN on adjusted ones,
                  where deep-history back-adjustment can legitimately push levels low)
  • neg_volume    volume < 0
  • dup_ts        duplicate timestamps
  • unsorted_ts   timestamps not strictly increasing
  • session_gaps  intra-day holes > 1.5x the bar interval (excluding the 18:00 ET
                  futures-maintenance reopen) — WARN, not FAIL (halts happen)

Cadence (per the stack): structural_report() on the fresh frame at EVERY pull
(milliseconds — it only sees the new rows); check_master_cached() for the whole-master
scan, cached by file mtime+size so it only recomputes when the master actually changed.
"""
import json
import os
import re
import time

import numpy as np
import pandas as pd

from .paths import UPLOADS

_TF = {"s": 1, "m": 60, "h": 3600, "d": 86400}
CACHE_FILE = "_data_health.json"
_BATCH = None          # item 179: one cache load + one write per meta-sync pass (see health_batch)


def _cache_load(cpath):
    if _BATCH is not None and _BATCH["path"] == cpath:
        return _BATCH["cache"]
    try:
        cache = json.load(open(cpath, encoding="utf-8"))
    except Exception:
        cache = {}
    if _BATCH is not None and _BATCH["path"] is None:
        _BATCH.update(path=cpath, cache=cache)
    return cache


def _cache_save(cpath, cache):
    if _BATCH is not None and _BATCH["path"] == cpath:
        _BATCH["dirty"] = True
        return
    try:
        with open(cpath, "w", encoding="utf-8") as fh:
            json.dump(cache, fh)
    except OSError:
        pass


class health_batch:
    """`with health_batch():` - every check_master_cached / profile_master inside shares ONE load of
    _data_health.json and writes it ONCE on exit, only if something changed (was a 14 MB load + write per master).
    cached_only = a function asked per file: while it is true no price file is opened, only its size and date are
    looked at, and the LAST answer stands (health_summary says from when). For the trading day (tools/quiet.heavy_hold)."""

    def __init__(self, cached_only=None):
        self.cached_only = cached_only

    def __enter__(self):
        global _BATCH
        _BATCH = {"path": None, "cache": None, "dirty": False, "cached_only": self.cached_only, "put_off": set()}
        self.put_off = _BATCH["put_off"]             # files that changed since the answer that stands
        return self

    def __exit__(self, *exc):
        global _BATCH
        b, _BATCH = _BATCH, None
        if b and b["dirty"] and b["path"]:
            _cache_save(b["path"], b["cache"])
        return False


def _put_off(fn):
    """True = do not open this file now (health_batch(cached_only=...)); its last answer stands."""
    if _BATCH is None or not _BATCH.get("cached_only") or not _BATCH["cached_only"]():
        return False
    _BATCH["put_off"].add(fn)
    return True


def tf_seconds(tf):
    """'5m' -> 300, '10s' -> 10, '1h' -> 3600, '1d' -> 86400; None if unparseable."""
    m = re.match(r"(\d+)\s*([smhd])", str(tf or "").strip().lower())
    return int(m.group(1)) * _TF[m.group(2)] if m else None


def _is_adjusted(source):
    """Back-adjusted continuous data may legitimately carry tiny/negative deep-history
    prices; non-adjusted (noadj / NT / TV / yahoo raw) must not. Treat only explicit
    'noadj'/'nt_' sources as raw; anything else gets the benefit of the doubt."""
    s = str(source or "").lower()
    return not ("noadj" in s or s.startswith("nt_"))


def structural_report(df, timeframe=None, source=None, session=None, max_examples=3):
    """Vectorized impossible-data checks on an OHLCV frame with a unix-sec 'time' col.
    Returns {rows, checks:{...}, gaps:[iso strings], verdict, notes:[...]}."""
    n = int(len(df))
    out = {"rows": n, "checks": {}, "gaps": [], "notes": [], "verdict": "PASS"}
    if n == 0:
        out["notes"].append("empty frame")
        return out
    o = df["open"].to_numpy(float) if "open" in df else None
    h = df["high"].to_numpy(float) if "high" in df else None
    l = df["low"].to_numpy(float) if "low" in df else None
    c = df["close"].to_numpy(float) if "close" in df else None
    t = df["time"].to_numpy("int64") if "time" in df else None
    v = df["volume"].to_numpy(float) if "volume" in df.columns else None

    ck = out["checks"]
    if h is not None and l is not None:
        ck["bad_hl"] = int((h < l).sum())
    if all(x is not None for x in (o, h, l, c)):
        ck["bad_range"] = int(((o > h) | (o < l) | (c > h) | (c < l)).sum())
    if all(x is not None for x in (o, h, l, c)):
        ck["nonpos_price"] = int(((o <= 0) | (h <= 0) | (l <= 0) | (c <= 0)).sum())
    if v is not None:
        ck["neg_volume"] = int((v < 0).sum())
    if t is not None:
        dt = np.diff(t)
        ck["unsorted_ts"] = int((dt < 0).sum())
        ck["dup_ts"] = int((dt == 0).sum())

    # intra-day session gaps: holes within one ET calendar day, excluding resumes at
    # exactly 18:00 ET (the futures maintenance-break reopen).
    #   RTH >= 1m bars: hole > 1.5x the bar interval (liquid session -> a missing bar
    #                   is a real anomaly; this is what catches the 2020 COVID halts).
    #   ETH or sub-1m:  hole >= 2h only — no-trade bars are routine in thin overnight
    #                   liquidity (2010-era 1m ETH has tens of thousands), and old-era
    #                   CME schedule breaks (<=1h) aren't data errors either.
    # Verdict impact: gaps only WARN when RECENT (within ~30 days of the data's end,
    # i.e. still fixable / a live-collector problem). Historical halts stay visible in
    # the card but don't permanently tarnish the badge.
    secs = tf_seconds(timeframe)
    if t is not None and secs and n > 1:
        et = pd.to_datetime(pd.Series(t), unit="s", utc=True).dt.tz_convert("US/Eastern")
        thin = ("eth" in str(session or "").lower()) or (secs < 60)
        thresh = max(7200, 1.5 * secs) if thin else 1.5 * secs
        same_day = et.dt.date.values[1:] == et.dt.date.values[:-1]
        dt = np.diff(t)
        hole = same_day & (dt > thresh)
        resume = et.iloc[1:][hole]
        real = resume[~((resume.dt.hour == 18) & (resume.dt.minute == 0))]
        ck["session_gaps"] = int(len(real))
        out["gaps"] = [x.strftime("%Y-%m-%d %H:%M") for x in real.head(max_examples)]
        if len(real):
            recent_cut = et.iloc[-1] - pd.Timedelta(days=30)
            ck["recent_gaps"] = int((real >= recent_cut).sum())
        # ETH futures holes (MANAGER #251, 12-04): a whole Sunday evening (2026-06-07) and a 10.8 h overnight
        # (2025-11-27) sat in the NQ 1m masters unflagged because the check above only sees holes inside one
        # calendar day, and 19 Sunday sessions opened at 18:10 instead of 18:00. One such fill moved an ENGU-Q
        # walk 853.8 pt. Any ETH gap over 30 min that does not resume at the 18:00 ET open, or a Sunday session
        # whose first bar is after 18:00 ET, is counted; the recent ones (30 days) make the badge WARN.
        if "eth" in str(session or "").lower() and secs <= 3600:
            big = dt > 1800
            res = et.iloc[1:][big]
            eth_holes = res[~((res.dt.hour == 18) & (res.dt.minute == 0))]
            sun = et[(et.dt.dayofweek == 6) & (et.dt.hour >= 18)]
            first_sun = sun.groupby(sun.dt.date).min()
            late = first_sun[(first_sun.dt.hour > 18) | (first_sun.dt.minute > 0)]
            ck["eth_holes_30m"] = int(len(eth_holes))
            ck["late_sunday_open"] = int(len(late))
            cut = et.iloc[-1] - pd.Timedelta(days=30)
            ck["recent_eth_flags"] = int((eth_holes >= cut).sum() + (late >= cut).sum())
            out["eth_flags"] = ([x.strftime("%Y-%m-%d %H:%M") for x in eth_holes.tail(max_examples)]
                                + ["Sunday open " + x.strftime("%Y-%m-%d %H:%M") for x in late.tail(max_examples)])

    hard = (ck.get("bad_hl", 0) + ck.get("bad_range", 0) + ck.get("neg_volume", 0)
            + ck.get("dup_ts", 0) + ck.get("unsorted_ts", 0))
    npp = ck.get("nonpos_price", 0)
    if npp:
        if _is_adjusted(source):
            out["notes"].append(f"{npp} non-positive price bar(s) — likely back-adjustment artifact; "
                                "don't trust $-levels / log-returns that deep in history")
        else:
            hard += npp
            out["notes"].append(f"{npp} non-positive price bar(s) on NON-adjusted data — corrupt import?")
    if hard > 0:
        out["verdict"] = "FAIL"
    elif ck.get("recent_gaps", 0) > 0 or ck.get("recent_eth_flags", 0) > 0 or npp:
        out["verdict"] = "WARN"
    return out


def _boundary_gaps(df, timeframe=None):
    """SESSION-boundary close->open gaps in POINTS, keyed by the resume bar's unix ts:
    {'ts': [...], 'p': [point gaps], 'c': [prev closes]}.

    Boundary = wall-clock jump >= max(30 min, 3x bar). Calendar-date breaks are NOT
    used because the ETH session's real break (17:00->18:00 ET) sits INSIDE one
    calendar date — date-keying makes mid-week rolls invisible on ETH masters.
    Points (not %) on purpose: back-adjustment shifts the price LEVEL of a whole
    segment, so at a non-roll boundary the adjusted and raw point-gaps are IDENTICAL —
    their diff isolates pure roll spread. Keying by exact ts aligns siblings 1:1
    (adj / no-adj twins share the same bar grid)."""
    if df is None or len(df) < 2 or "time" not in df:
        return {"ts": [], "p": [], "c": []}
    t = df["time"].to_numpy("int64")
    o = df["open"].to_numpy(float)
    c = df["close"].to_numpy(float)
    secs = tf_seconds(timeframe) or 300
    # boundaries = wall-clock holes (session breaks / weekends) UNION UTC-day
    # crossings: the stitcher's volume-dominance roll is keyed by UTC day
    # (sec // 86400), so on ETH masters the contract switch is a MID-SESSION
    # bar-to-bar seam at 20:00/19:00 ET with no time hole at all.
    hole = np.diff(t) >= max(1800, 3 * secs)
    utc_day = (t // 86400)
    bnd = np.flatnonzero(hole | (np.diff(utc_day) != 0))
    if not len(bnd):
        return {"ts": [], "p": [], "c": []}
    p = o[bnd + 1] - c[bnd]
    ok = np.isfinite(p)
    return {"ts": [int(x) for x, k in zip(t[bnd + 1], ok) if k],
            "p": [round(float(x), 4) for x, k in zip(p, ok) if k],
            "c": [round(float(x), 4) for x, k in zip(c[bnd], ok) if k]}


def _find_sibling(master, masters=None):
    """The adj<->no-adj counterpart of a master (same instrument/timeframe/session,
    opposite adjustment class). Prefers the db_noadj_* twin for adjusted masters."""
    if masters is None:
        from .data import list_masters
        masters = list_masters()
    # Pair only true stitch twins: the adjusted stitch output <-> 'db_noadj_*' (raw
    # stitch output). The adjusted side's registered source varies by ingest path
    # (tv / yahoo / merged), so classify by exclusion: adjusted = anything that isn't
    # db_noadj_* or nt_*. Twins share the SAME bar set by construction, so row-count
    # parity (±0.5%) is the real gate — it rejects cross-feed impostors like the
    # small true-Yahoo 1m pulls, whose grids/prices would produce junk diffs.
    _is_raw = lambda s: s.startswith("db_noadj_") or s.startswith("nt_")
    src = str(master.get("source", ""))
    if src.startswith("nt_"):
        return None                                        # NT 10s feed has no stitch twin
    want = (lambda s: not _is_raw(s)) if src.startswith("db_noadj_") else _is_raw
    rows0 = float(master.get("rows") or 0)
    cand = [m for m in masters
            if str(m.get("instrument")) == str(master.get("instrument"))
            and str(m.get("timeframe")) == str(master.get("timeframe"))
            and str(m.get("session", "")).lower() == str(master.get("session", "")).lower()
            and m.get("filename") != master.get("filename")
            and want(str(m.get("source", "")))
            and rows0 and abs(float(m.get("rows") or 0) - rows0) <= 0.005 * rows0]
    return cand[0] if cand else None


def roll_seam_check(master, rep, uploads=None, max_examples=6):
    """Roll-seam / adjustment check (stack pill 2.6) — PAIRED design.

    ES/NQ roll quarterly; stitch_noadj keeps the raw front-month (a price JUMP lives
    at each roll boundary) while stitch_databento Panama-adjusts those jumps away.
    A single series can't separate roll spread from a real news gap (COVID overnights
    and weekend reopens land in roll windows too), so we DIFF the day-boundary gaps
    of the adj/no-adj SIBLINGS: market movement cancels, roll spread remains.

      seam:   |gap_noadj - gap_adj| > max(4 x robust scale of the diff, 0.15%)
              inside a quarterly roll window (Mar/Jun/Sep/Dec, day 1-25)
      no-adj master -> seams reported (expected; overnight PnL across one is fake)
      adjusted master -> rolls_removed + a MISSING-QUARTER scan: a quarter in range
              with no detected seam = a roll the adjustment may have missed -> WARN
              when >25% of quarters are missing (systematic failure).
    Masters without a stitch twin (e.g. the NT 10s feed) just record their class.
    """
    bg = rep.get("_bg") or {}
    adjusted = _is_adjusted(master.get("source"))
    out = {"adjusted": adjusted, "paired_with": None, "seams": None,
           "seam_dates": [], "max_spread_pct": None, "missing_quarters": []}
    sib = _find_sibling(master)
    if sib is None or not bg.get("ts"):
        return out
    sib_rep = check_master_cached(sib, uploads)          # cached -> cheap after 1st scan
    sbg = sib_rep.get("_bg") or {}
    if not sbg.get("ts"):
        return out
    out["paired_with"] = sib.get("name")
    sg = dict(zip(sbg["ts"], sbg["p"]))
    common = [(ts, p, sg[ts], c) for ts, p, c in zip(bg["ts"], bg["p"], bg["c"]) if ts in sg]
    if len(common) < 8:
        return out
    dd = np.array([abs(a - b) for _, a, b, _ in common])        # |points diff| = roll spread
    cc = np.array([c for _, _, _, c in common], float)
    px = float(np.median(cc)) or 1.0                             # typical price (reporting)
    mad = float(np.median(np.abs(dd - np.median(dd)))) or 1e-9
    # per-boundary floor (0.05% of THAT boundary's price): prices grow ~10x over the
    # span, so a global floor sized for late-era prices swallows early-era spreads.
    thresh = np.maximum(4 * 1.4826 * mad, 0.0005 * np.abs(cc))
    dts = pd.to_datetime(pd.Series([ts for ts, _, _, _ in common]), unit="s",
                         utc=True).dt.tz_convert("US/Eastern")
    in_win = dts.dt.month.isin([3, 6, 9, 12]).values & (dts.dt.day.values >= 1) & (dts.dt.day.values <= 25)
    seam = in_win & (dd > thresh)
    idx = np.flatnonzero(seam)
    out["seams"] = int(len(idx))
    out["seam_dates"] = [dts.iloc[i].strftime("%Y-%m-%d") for i in idx[:max_examples]]
    if len(idx):
        out["max_spread_pct"] = round(float((dd[idx] / px).max()) * 100, 2)
    # missing-quarter scan: every quarter spanned should contain >=1 seam.
    if len(common) > 60:                                  # only meaningful on long spans
        yq = list(zip(dts.dt.year.values, (dts.dt.month.values + 2) // 3))
        q = sorted(set(yq))
        hit = {yq[i] for i in idx}
        miss = [f"{y}Q{n}" for y, n in q if (y, n) not in hit]
        out["n_quarters"] = len(q)
        out["n_missing"] = len(miss)                       # FULL count (list below is capped)
        out["missing_quarters"] = miss[:8]
    return out


def _outlier_scan(df, timeframe=None, max_examples=3):
    """Statistical outlier flag (stack pill 2.3): IsolationForest on derived bar
    features (range, |return|, wicks, volume-change). FLAGS — never deletes: real
    markets produce legitimate extremes; these are 'look at me' bars, not deletions.
    Fit on a <=150k sample; scoring capped at the most recent 2M bars for speed.
    Returns {n, examples:[ts...], scored, note} or None when unavailable."""
    try:
        from sklearn.ensemble import IsolationForest
    except Exception:
        return None
    n = len(df)
    if n < 5000 or "close" not in df or "time" not in df:
        return None
    lo = max(0, n - 2_000_000)                     # score the most recent <=2M bars
    o = df["open"].to_numpy(float)[lo:]
    h = df["high"].to_numpy(float)[lo:]
    l = df["low"].to_numpy(float)[lo:]
    c = df["close"].to_numpy(float)[lo:]
    t = df["time"].to_numpy("int64")[lo:]
    v = (df["volume"].to_numpy(float)[lo:] if "volume" in df.columns
         else np.zeros(len(c)))
    with np.errstate(divide="ignore", invalid="ignore"):
        prev_c = np.concatenate([[c[0]], c[:-1]])
        ret = np.abs(c - prev_c) / np.where(prev_c == 0, np.nan, np.abs(prev_c))
        rng = (h - l) / np.where(np.abs(c) == 0, np.nan, np.abs(c))
        body_hi = np.maximum(o, c); body_lo = np.minimum(o, c)
        wick = ((h - body_hi) + (body_lo - l)) / np.where(np.abs(c) == 0, np.nan, np.abs(c))
        prev_v = np.concatenate([[v[0]], v[:-1]])
        dvol = np.log1p(v) - np.log1p(prev_v)
    X = np.column_stack([ret, rng, wick, dvol])
    ok = np.isfinite(X).all(axis=1)
    Xo = X[ok]
    if len(Xo) < 5000:
        return None
    rng_ = np.random.default_rng(42)
    fit_idx = rng_.choice(len(Xo), size=min(150_000, len(Xo)), replace=False)
    iso = IsolationForest(n_estimators=60, random_state=42, n_jobs=-1,
                          contamination=1e-4)
    iso.fit(Xo[fit_idx])
    pred = iso.predict(Xo)                          # -1 = outlier at ~1e-4 contamination
    out_idx = np.flatnonzero(ok)[pred == -1]
    ts = t[out_idx]
    ex = [pd.Timestamp(x, unit="s", tz="UTC").tz_convert("US/Eastern")
          .strftime("%Y-%m-%d %H:%M") for x in ts[-max_examples:]]
    return {"n": int(len(out_idx)), "scored": int(len(Xo)), "examples": ex}


def profile_master(master, uploads=None):
    """Input-data EDA profile (stack pill 1.1) — 'what does this data look like':
    return distribution (bp std / skew / excess kurtosis), annualized vol by year,
    |return| by ET hour, monthly bar-coverage %, price range. Cached like the health
    report (same file, key '<filename>::profile')."""
    uploads = uploads or UPLOADS
    cpath = os.path.join(uploads, CACHE_FILE)
    cache = _cache_load(cpath)
    fn = master.get("filename")
    key = f"{fn}::profile"
    try:
        st = os.stat(os.path.join(uploads, fn))
        hit = cache.get(key)
        if (hit and hit.get("file_mtime") == st.st_mtime
                and hit.get("file_size") == st.st_size and hit.get("_v") == 2):
            return hit
        if _put_off(fn):
            return hit or {"error": "not checked yet"}
        df = pd.read_csv(os.path.join(uploads, fn), usecols=lambda col: col in
                         ("time", "open", "high", "low", "close", "volume"))
        secs = tf_seconds(master.get("timeframe")) or 300
        t = df["time"].to_numpy("int64")
        c = df["close"].to_numpy(float)
        et = pd.to_datetime(pd.Series(t), unit="s", utc=True).dt.tz_convert("US/Eastern")
        # within-session bar returns (skip boundaries so gaps/seams don't pollute)
        dt = np.diff(t)
        same = dt <= 3 * secs
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.diff(c) / np.where(c[:-1] == 0, np.nan, np.abs(c[:-1]))
        r = r[same]; r = r[np.isfinite(r)]
        m1 = float(np.mean(r)) if len(r) else 0.0
        sd = float(np.std(r)) if len(r) else 0.0
        z = (r - m1) / sd if sd else r * 0
        prof = {"bars": int(len(df)),
                "ret": {"std_bp": round(sd * 1e4, 2),
                        "skew": round(float(np.mean(z ** 3)), 2) if sd else None,
                        "kurt": round(float(np.mean(z ** 4) - 3), 1) if sd else None},
                "price": {"min": round(float(np.nanmin(c)), 2),
                          "max": round(float(np.nanmax(c)), 2)}}
        # annualized vol by year (from daily closes)
        # Days and months as whole numbers, not one Python date / text per bar: on a 5.6 million bar file
        # those calls held the interpreter for seconds, and the runner's other threads (the PC store's
        # open write among them, board 417) stood still that long.
        wall = et.dt.tz_localize(None).to_numpy("datetime64[ns]")
        dnum = wall.astype("datetime64[D]").astype("int64")
        day = pd.Series(c).groupby(dnum).last()
        dret = day.pct_change().dropna()
        yrs = pd.Series(dret.values, index=pd.to_datetime(dret.index.to_numpy("datetime64[D]"))).groupby(
            lambda ix: ix.year)
        prof["vol_by_year"] = [{"y": int(y), "vol": round(float(g.std() * np.sqrt(252) * 100), 1)}
                               for y, g in yrs if len(g) > 30]
        # |return| by ET hour (activity profile, normalized 0-100)
        hr = et.dt.hour.values[1:][same]
        ar = np.abs(np.diff(c) / np.where(c[:-1] == 0, np.nan, np.abs(c[:-1])))[same]
        okh = np.isfinite(ar)
        hp = pd.Series(ar[okh]).groupby(hr[okh]).mean()
        mx = float(hp.max()) if len(hp) else 1.0
        prof["hour_profile"] = [{"h": int(h), "a": int(round(x / mx * 100))}
                                for h, x in hp.items()] if mx else []
        # monthly bar-coverage % (the at-a-glance missing-bars map, pill 2.4)
        mnum = wall.astype("datetime64[M]").astype("int64")
        bars_pm = pd.Series(mnum).groupby(mnum).size()
        days_pm = pd.Series(dnum).groupby(mnum).nunique()
        bars_pm.index = days_pm.index = [str(np.datetime64(int(m_), "M")) for m_ in bars_pm.index]
        med_daily = float((bars_pm / days_pm).median()) or 1.0
        d0, d1 = et.iloc[0].date(), et.iloc[-1].date()
        def _bdays(m_):
            # business days of month m_, clamped to the master's observed span so
            # edge months (data starts/ends mid-month) aren't scored as holes.
            lo = max(np.datetime64(m_ + "-01"), np.datetime64(d0))
            hi = min(np.datetime64((pd.Period(m_) + 1).strftime("%Y-%m-01")),
                     np.datetime64(d1) + 1)
            return float(np.busday_count(lo, hi))
        prof["coverage"] = [{"m": m_, "pct": int(min(100, round(
            bars_pm[m_] / (med_daily * max(1.0, _bdays(m_))) * 100)))}
            for m_ in bars_pm.index]
        # statistical outliers (pill 2.3) — flag, never delete
        prof["outliers"] = _outlier_scan(df, master.get("timeframe"))
        prof.update({"_v": 2, "checked_at": time.time(),
                     "file_mtime": st.st_mtime, "file_size": st.st_size})
        cache[key] = prof
        _cache_save(cpath, cache)
        return prof
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def check_master(master, uploads=None):
    """Full-file structural scan of one master registry row -> report dict."""
    uploads = uploads or UPLOADS
    path = os.path.join(uploads, master["filename"])
    st = os.stat(path)
    df = pd.read_csv(path, usecols=lambda col: col in
                     ("time", "open", "high", "low", "close", "volume"))
    rep = structural_report(df, timeframe=master.get("timeframe"),
                            source=master.get("source"), session=master.get("session"))
    # boundary gaps stored for the PAIRED roll-seam check (pill 2.6). Rolls themselves
    # are computed in health_summary() so sibling lookups can't recurse.
    rep["_bg"] = _boundary_gaps(df, timeframe=master.get("timeframe"))
    rep.update({"_v": 6, "checked_at": time.time(),
                "file_mtime": st.st_mtime, "file_size": st.st_size})
    return rep


def check_master_cached(master, uploads=None):
    """check_master() with an mtime+size cache (augur_uploads/_data_health.json), so
    the whole-master scan only re-runs when the CSV actually changed. Never raises —
    a failure comes back as {'verdict':'ERROR', 'notes':[...]}."""
    uploads = uploads or UPLOADS
    cpath = os.path.join(uploads, CACHE_FILE)
    cache = _cache_load(cpath)
    fn = master.get("filename")
    try:
        st = os.stat(os.path.join(uploads, fn))
        hit = cache.get(fn)
        if (hit and hit.get("file_mtime") == st.st_mtime
                and hit.get("file_size") == st.st_size and hit.get("_v") == 6):
            return hit
        if _put_off(fn):
            return dict(hit, stale=True) if hit else {"verdict": None, "notes": [], "checks": {}, "stale": True}
        rep = check_master(master, uploads)
        cache[fn] = rep
        _cache_save(cpath, cache)
        return rep
    except Exception as e:
        return {"verdict": "ERROR", "notes": [f"{type(e).__name__}: {e}"], "checks": {}}


def health_summary(master, uploads=None):
    """Compact per-master health blob for the runner's meta sync (small for Firestore):
    verdict + only the non-zero check counts + first gap examples."""
    rep = check_master_cached(master, uploads)
    verdict = rep.get("verdict")
    notes = list((rep.get("notes") or []))
    if rep.get("stale") and rep.get("checked_at"):
        notes.insert(0, "State of %s; the file has changed since and is checked again after the close."
                     % time.strftime("%d %b %H:%M", time.localtime(rep["checked_at"])))
    try:
        rolls = roll_seam_check(master, rep, uploads)
    except Exception:
        rolls = {"adjusted": _is_adjusted(master.get("source")), "seams": None}
    nq = rolls.get("n_quarters") or 0
    miss = rolls.get("missing_quarters") or []
    n_miss = rolls.get("n_missing", len(miss))
    if rolls.get("seams"):
        if rolls.get("adjusted"):
            notes.append(f"{rolls['seams']} quarterly rolls adjusted away "
                         f"(max spread {rolls.get('max_spread_pct')}% vs raw sibling)")
        else:
            notes.append(f"{rolls['seams']} roll seams (raw front-month, e.g. "
                         f"{', '.join(rolls.get('seam_dates', [])[:2])}) — overnight PnL "
                         "across a seam is roll spread, not a real move")
    if rolls.get("adjusted") and nq >= 8 and n_miss > 0.25 * nq:
        notes.append(f"adjustment may have MISSED rolls — no seam found in "
                     f"{n_miss}/{nq} quarters (e.g. {', '.join(miss[:3])})")
        if verdict == "PASS":
            verdict = "WARN"
    return {"verdict": verdict,
            "bad": {k: v for k, v in (rep.get("checks") or {}).items() if v},
            "gaps": (rep.get("gaps") or [])[:3],
            "notes": notes[:3],
            "adj": ("adj" if rolls.get("adjusted") else "no-adj"),
            "seams": rolls.get("seams"),
            "checked_at": rep.get("checked_at")}
