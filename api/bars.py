"""Per-trade session candles — serve one trade's OHLCV bars + a VWAP overlay for the
web's candle modal (docs/VISUAL_TRADE_REPORT.md §3, Phase A). No Firestore dependency
here; the caller passes the payload. Kept dependency-light like api/blotter.py."""
import json
import os
import threading
import time

import numpy as np
import pandas as pd

from augur_engine.data import find_master, load_master_arrays


def _session_date(ts):
    """A pandas Timestamp/str -> date() for grouping bars into sessions."""
    return pd.Timestamp(ts).date()


def _bar_key(ts):
    """Normalize any timestamp-ish value to the 'YYYY-MM-DD HH:MM' comparison key."""
    return str(ts)[:16]


def _sub_minute_secs(timeframe):
    """'10s' -> 10, '1s' -> 1; None for minute and longer sizes."""
    tf = str(timeframe or "")
    if tf.endswith("s") and tf[:-1].isdigit():
        return int(tf[:-1])
    return None


def _nearest_at_or_before(bars, ts):
    """Exact match on the first 16 chars of `ts` against each bar's `t`; else the
    nearest bar at-or-before it. `bars` must already be time-ascending. None if `ts`
    is falsy or every bar is after it."""
    if not ts:
        return None
    key = _bar_key(ts)
    for i, b in enumerate(bars):
        if b["t"] == key:
            return i
    best = None
    for i, b in enumerate(bars):
        if b["t"] <= key:
            best = i
        else:
            break
    return best


def _fresh_tail(timeframe, session, last_master_ts, log, instrument="NQ"):
    """Bars the master does not have yet, resampled from the live 10s feed.

    The masters currently end 2026-07-16 while PAPER trades start 2026-08-11, so a
    paper trade has NO bars in any master. api/paper.py already solves this for the
    shadow engine — reuse its exact 10s loader/resampler/RTH filter so the candles a
    paper trade draws are built from the same bars the shadow run used (the resampler
    reads the NinjaTrader stamp as bar END; see _resample). `instrument` picks the 10s
    file — NQ_10s.csv or ES_10s.csv — it used to be NQ unconditionally, which drew NQ
    candles under an ES trade. Returns a DataFrame (time/open/high/low/close/volume)
    of bars strictly AFTER `last_master_ts`, or None when there is no feed or nothing
    newer.
    """
    try:
        from api import paper as _paper
    except Exception as e:                                    # pragma: no cover
        log(f"    -> fresh tail unavailable ({type(e).__name__}: {e})")
        return None
    ticks, path = _paper._load_fresh_ticks(instrument or "NQ")
    if ticks is None:
        log(f"    -> no live 10s feed at {path}")
        return None
    try:
        tf_min = int(str(timeframe).rstrip("m") or 5)
    except Exception:
        tf_min = 5
    bars = _paper._resample(ticks, tf_min)
    if session == "rth":
        bars, _et = _paper._filter_rth(bars)
    if bars is None or bars.empty:
        return None
    et = pd.to_datetime(bars["time"], unit="s", utc=True).dt.tz_convert("US/Eastern")
    bars = bars[et > pd.Timestamp(last_master_ts)].reset_index(drop=True)
    if bars.empty:
        return None
    log(f"    -> fresh tail: {len(bars)} {timeframe} bars past the master, from {path}")
    return bars



# Board 294 (12-12): the chart platform asks for a few sessions near the END of a master many times
# a minute (every pane, every scroll back). load_master_arrays parses the WHOLE CSV each time - the
# 1-minute 24-hour NQ file is 5.5 million rows, about 6 s per request, and a 10s pane paid it twice
# (its contract check reads the 1m master too). The masters are time-ascending, so the last months
# sit in the last few MB of the file: read only that tail, keep it per (file, size, mtime), and slice
# windows from memory. A window older than the cached tail still goes to the full load.
_TAIL_DAYS = 200
_TAIL = {}            # path -> (key, DataFrame indexed by US/Eastern time)


_TAIL_LOCK = threading.Lock()


def _tail_frame(m, log=print):
    from augur_engine.data import UPLOADS
    path = os.path.join(UPLOADS, m["filename"])
    st = os.stat(path)
    key = (st.st_size, st.st_mtime)
    hit = _TAIL.get(path)
    if hit and hit[0] == key:
        return hit[1]
    with _TAIL_LOCK:                       # one parse per file state, however many panes ask at once
        hit = _TAIL.get(path)
        if hit and hit[0] == key:
            return hit[1]
        return _read_frame(m, path, st, key)


def _read_frame(m, path, st, key):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        header = f.readline()
    rows = int(m.get("rows") or 0)
    bpr = (st.st_size / rows) if rows > 0 else 60.0
    tf = str(m.get("timeframe") or "1m")
    per_day = {"1s": 50000, "10s": 8300, "1m": 1400, "5m": 280, "30m": 50}.get(tf, 1400)
    want = int(bpr * per_day * _TAIL_DAYS * 0.75) + 65536
    import io
    with open(path, "rb") as f:
        start = max(0, st.st_size - want)
        f.seek(start)
        raw = f.read().decode("utf-8", "replace")
    if start > 0:
        raw = raw.split("\n", 1)[1] if "\n" in raw else ""
        raw = header + raw
    df = pd.read_csv(io.StringIO(raw), usecols=lambda c: c in ("time", "open", "high", "low", "close", "volume"))
    df = df[pd.to_numeric(df["time"], errors="coerce").notna()]
    df.index = pd.to_datetime(df["time"].astype("int64"), unit="s", utc=True).dt.tz_convert("US/Eastern")
    df = df.drop(columns=["time"])
    df.attrs["whole"] = start == 0
    if len(_TAIL) > 12:
        _TAIL.clear()
    _TAIL[path] = (key, df)
    return df


def _cached_frame(m):
    """The tail already in memory for this exact file state, else None (never reads)."""
    path = os.path.join(_uploads(), m["filename"])
    st = os.stat(path)
    hit = _TAIL.get(path)
    return hit[1] if hit and hit[0] == (st.st_size, st.st_mtime) else None


def _range_frame(m, lo, hi):
    """The rows with lo <= time < hi (US/Eastern Timestamps, either may be None), found by bisecting the
    time-ascending CSV on byte offsets, so only that stretch is read and parsed (chart sweep 12-20: a 1m
    window older than the tail parsed the whole 330 MB file, ~10 s a request, and every other pane waited
    behind it; a price file that had just been synced re-read its whole tail, 1.7 s for 10s bars). Same
    columns and index as _tail_frame. Returns None when the file does not look as expected."""
    import io
    path = os.path.join(_uploads(), m["filename"])
    a = None if lo is None else int(lo.timestamp())
    z = None if hi is None else int(-(-hi.timestamp() // 1))
    with open(path, "rb") as f:
        head = f.readline()
        names = [c.strip().strip('"') for c in head.decode("utf-8-sig", "replace").strip().split(",")]
        if "time" not in names:
            return None
        ti, first = names.index("time"), len(head)
        size = f.seek(0, 2)

        def line_at(off):
            """(offset, time) of the first whole line at or after byte `off`; time None past the end."""
            if off > first:
                f.seek(off - 1)
                off = off - 1 + len(f.readline())      # `off` already on a line start stays there
            while off < size:
                f.seek(off)
                ln = f.readline()
                if ln.strip():
                    return off, int(float(ln.split(b",")[ti]))
                off += len(ln)
            return size, None

        def find(t):
            """Offset of the first line whose time is >= t."""
            l, h = first, size
            while h - l > 4096:
                mid = (l + h) // 2
                at, v = line_at(mid)
                if v is None or v >= t:
                    h = mid
                else:
                    l = at
            at, v = line_at(l)
            while v is not None and v < t:
                f.seek(at)
                at, v = line_at(at + len(f.readline()))
            return at

        b0 = first if a is None else find(a)
        b1 = size if z is None else find(z)
        f.seek(b0)
        raw = f.read(max(0, b1 - b0))
    df = pd.read_csv(io.BytesIO(head + raw), usecols=lambda c: c in ("time", "open", "high", "low", "close", "volume"))
    df = df[pd.to_numeric(df["time"], errors="coerce").notna()]
    df["time"] = df["time"].astype("int64")
    if not df["time"].is_monotonic_increasing:
        return None
    if len(df) and ((a is not None and df["time"].iloc[0] < a) or (z is not None and df["time"].iloc[-1] >= z)):
        return None
    df.index = pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_convert("US/Eastern")
    return df.drop(columns=["time"])


def _uploads():
    from augur_engine.data import UPLOADS
    return UPLOADS


def _window_arrays(m, date_from, date_to, log=print):
    """load_master_arrays(m, date_from, date_to) for the keys this module reads, served from the cached
    file tail when the window lies inside it, else from just that stretch of the file (identical bars:
    same CSV rows, same slicing)."""
    try:
        from augur_engine.data import window_end_ts
        lo = pd.Timestamp(date_from, tz="US/Eastern") if date_from else None
        hi = window_end_ts(m, date_to) if date_to else None
        w = _cached_frame(m)
        if w is not None and len(w.index) and (w.attrs.get("whole") or (lo is not None and w.index[0] < lo)):
            if lo is not None:
                w = w[w.index >= lo]
            if hi is not None:
                w = w[w.index < hi]
        else:
            w = _range_frame(m, lo, hi)
        if w is not None:
            return {"index": w.index, "open": w["open"].values, "high": w["high"].values, "low": w["low"].values,
                    "close": w["close"].values, "volume": w["volume"].values if "volume" in w else None}
    except Exception as e:
        log(f"    -> window read skipped ({type(e).__name__}: {e}); reading the whole master")
    return load_master_arrays(m, date_from=date_from, date_to=date_to)

# Board 294 (chart speed): the first chart request after a runner start paid for reading the price file
# tails (13.5 s for a 10s pane on 12-12). warm() reads them ahead of time; the local server calls it on a
# background thread at start. The chart's masters: 10s / 1m / 5m 24-hour and the 30m regular session
# (5m, 15m and daily panes are built from the 5m and 30m files).
WARM_SET = [(i, tf, se) for i in ("ES", "NQ") for tf, se in (("10s", "eth"), ("1m", "eth"), ("5m", "eth"), ("30m", "rth"))]


def warm(log=print, masters=None):
    """Read the tail of each chart master into the tail cache. Never raises. Returns how many were read."""
    n = 0
    for instrument, timeframe, session in (masters or WARM_SET):
        try:
            m = find_master(instrument, timeframe, session) or find_master(instrument, timeframe)
            if not m or not m.get("filename"):
                continue
            t0 = time.time()
            _tail_frame(m, log)
            n += 1
            log(f"[bars] warm: {instrument} {timeframe} tail read in {time.time() - t0:.1f}s")
        except Exception as e:
            log(f"[bars] warm: {instrument} {timeframe} skipped ({type(e).__name__}: {e})")
    return n


def _master_last_ts(m, log=print):
    """The master's LAST bar time, read from the TAIL of its CSV.

    The candle window asks for this only to know where the live-feed tail should start,
    but the obvious way to get it - loading the whole master - parses 5.5 million rows
    for the 1-minute 24-hour NQ file and cost about SIX SECONDS on every PAPER candle
    fetch (the owner's "it just says loading bars"). The file is time-ascending, so the
    last data line is the answer; seek to the end and read only that. Returns None if
    anything at all looks off, and the caller falls back to the old full load.
    """
    try:
        from augur_engine.data import UPLOADS
        path = os.path.join(UPLOADS, m["filename"])
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            header = f.readline().strip().split(",")
        ti = header.index("time")
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(max(0, size - 65536))
            tail = f.read()
        for line in reversed(tail.decode("utf-8", "replace").splitlines()):
            parts = line.strip().split(",")
            if len(parts) <= ti:
                continue
            try:
                unix = int(float(parts[ti]))
            except ValueError:
                continue                      # header row, or a half-written last line
            return pd.Timestamp(unix, unit="s", tz="UTC").tz_convert("US/Eastern")
    except Exception as e:
        log(f"    -> tail read failed ({type(e).__name__}: {e}); reading the whole master")
    return None



def _contract_gaps(instrument, bars, log=print):
    """Board 294 (owner 12-12): the NinjaTrader 10s capture follows NT's own contract rollover, which is
    not the day the 1m masters (and TradingView's continuous chart) roll. Around a roll the capture
    can record the OTHER contract for a day or two (2026-09-14 11:30 .. 09-15 and 2026-12-11 from 08:34
    ET): prices sit a roll gap (~1%) away and the volume is that contract's (12-11 NQ: ~18% of the
    front month). Flags each such bar in place with nc=1 (minutes where the 10s close is more than
    0.4% from the 1m master close, plus runs between them) and returns per-day
    {gap (median points), from (first flagged time), vol_ratio}. {} when the capture agrees."""
    try:
        m1 = _fm(instrument, "1m", "eth") or _fm(instrument, "1m")
        if not m1 or not bars:
            return {}
        days = sorted({b["t"][:10] for b in bars})
        # to the day after: the reference is read by trading day, so a calendar day's evening (18:00 on) is the next one's
        a = _window_arrays(m1, days[0], (pd.Timestamp(days[-1]) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"), log)
        if a["index"] is None or len(a["index"]) == 0:
            return {}
        ix = a["index"].tz_localize(None) if a["index"].tz is not None else a["index"]
        one = pd.DataFrame({"c1": a["close"], "v1": a["volume"]}, index=ix)
        ten = pd.DataFrame({"c": [b["c"] for b in bars], "v": [b["v"] for b in bars]},
                           index=pd.DatetimeIndex(pd.to_datetime([b["t"] for b in bars]), name="t"))
        j = ten.resample("1min", label="left").agg({"c": "last", "v": "sum"}).dropna().join(one, how="inner")
        if j.empty:
            return {}
        bad = ((j["c"] - j["c1"]).abs() / j["c1"]) > 0.004
        # a roll lasts hours: keep runs of 20+ flagged minutes (a single wild print is not a roll)
        run = bad.groupby((bad != bad.shift()).cumsum()).transform("size")
        bad = bad & (run >= 20)
        if not bad.any():
            return {}
        flagged = set(j.index[bad].strftime("%Y-%m-%d %H:%M"))
        # a minute the 1m master does not have (12-11 14:18..14:21) cannot be compared: inside a flagged stretch it is the same
        # contract as its neighbours (it was left unflagged: a false switch mark, and the volume read as comparable)
        have = set(j.index.strftime("%Y-%m-%d %H:%M"))
        keys = [b["t"][:16] for b in bars]
        n, i = len(bars), 0
        while i < n:
            if keys[i] in have:
                i += 1
                continue
            k = i
            while k < n and keys[k] not in have:
                k += 1
            left = keys[i - 1] in flagged if i > 0 else None
            right = keys[k] in flagged if k < n else None
            if (left or right) and left is not False and right is not False:
                flagged.update(keys[i:k])
            i = k
        for b in bars:
            if b["t"][:16] in flagged:
                b["nc"] = 1
        out = {}
        for d, g in j[bad].groupby(j[bad].index.strftime("%Y-%m-%d")):
            v1 = float(g["v1"].sum())
            out[d] = {"gap": round(float((g["c"] - g["c1"]).median()), 2), "from": g.index[0].strftime("%H:%M"),
                      "minutes": int(len(g)), "vol_ratio": round(float(g["v"].sum()) / v1, 3) if v1 > 0 else None}
        return out
    except Exception as e:  # never let the check break the candles
        log(f"    -> contract-gap check skipped: {e}")
        return {}


# Board 294 (chart speed): the chart asks for the SAME window again and again (every pane on open, every
# interval switch back, every re-open), and a 10s day costs ~0.2 s of Python each time. Keep the finished
# answer per (master file size + mtime, request) for a short while: a changed master or a new request
# builds it fresh. Requests that append the live tail (include_fresh) are never kept.
_MEMO = {}            # key -> (made_at, result)
_MEMO_MAX = 24
_MEMO_TTL = 120.0
_MEMO_LOCK = threading.Lock()


# Charts only: SPY and GLD have never split, so their split-adjusted Alpaca bars ARE the traded prices.
# Kept out of augur_engine.data.UNPINNED_SPLIT_ADJUSTED_OK so no strategy or live lookup changes.
CHART_SPLIT_ADJUSTED_OK = {"SPY", "GLD"}


# Chart sweep 12-20 (round 2): every find_master is one SQLite read of the master registry and a chart request
# made 3-4 of them (the memo key, the load, the 1-minute reference of a 10-second day): ~4 ms each, so even a
# memo hit cost 8 ms. The answer is kept while the registry file is unchanged (its size and mtime; the lookup
# functions are part of the key, so a replaced one is never answered from another's rows). With no registry
# file the registry is asked every time, as before. Chart path only: augur_engine.data is not touched.
_FM = {"key": None, "hit": {}}


def _fm(instrument, timeframe, session=None, source=None):
    try:
        from augur_engine import data as _D
        st = os.stat(_D.DB_PATH)
        key = (find_master, _D.list_masters, _D.DB_PATH, st.st_size, st.st_mtime_ns)
    except Exception:
        return find_master(instrument, timeframe, session, source)
    if _FM["key"] != key:
        _FM["key"], _FM["hit"] = key, {}
    hit, k = _FM["hit"], (str(instrument), str(timeframe), session, source)
    if k not in hit:
        hit[k] = find_master(instrument, timeframe, session, source)
    return hit[k]


# Board 336 (owner OK 12-23): 1-second bars. The NinjaTrader AddOn writes <ROOT>_1s.csv (config.txt "NQ 1s" / "ES 1s")
# next to its 10 s files. It is a RAW file, never a registered master (the importer only guards it), and it is read one
# day at a time by bisecting the file (_range_frame): ~50,000 bars a day, so no 200-day tail and no ready-made days
# (the file grows every second while the market is open, so its key would never settle and would stall the 10 s ones).
RAW_1S_DIR = os.environ.get("EDGELOG_NT_1S", r"C:\EdgeLog\ohlc_addon")
RAW_1S_ROOT = {"MES": "ES", "MNQ": "NQ"}        # same prices as the full-size contract


def raw_1s_master(instrument):
    """A master-shaped dict for the raw 1-second capture of `instrument` (ES / NQ, MES / MNQ read those), or None."""
    root = RAW_1S_ROOT.get(str(instrument or "").upper(), str(instrument or "").upper())
    path = os.path.join(RAW_1S_DIR, f"{root}_1s.csv")
    try:
        size = os.path.getsize(path)
    except OSError:
        return None
    return {"name": f"{root} 1s (NT capture, raw)", "filename": path, "instrument": root, "timeframe": "1s",
            "source": "nt_capture_1s", "session": "eth", "rows": max(1, size // 56)}


def _chart_master(instrument, timeframe, session, source=None):
    """The master a chart request reads: the named source, else the session's, else any session's."""
    if str(timeframe) == "1s":
        return raw_1s_master(instrument)
    m = ((_fm(instrument, timeframe, session, source) if source else None)
         or _fm(instrument, timeframe, session) or _fm(instrument, timeframe))
    if not m and str(instrument) in CHART_SPLIT_ADJUSTED_OK:
        m = _fm(instrument, timeframe, source="alpaca_split_rth")
    return m


def _memo_key(payload):
    try:
        if payload.get("include_fresh"):
            return None
        instrument = payload.get("instrument")
        timeframe = payload.get("timeframe") or "5m"
        session = payload.get("session") or "rth"
        source = payload.get("source")
        if not instrument or not payload.get("entry_time"):
            return None
        m = _chart_master(instrument, timeframe, session, source)
        if not m or not m.get("filename"):
            return None
        from augur_engine.data import UPLOADS
        st = os.stat(os.path.join(UPLOADS, m["filename"]))
        return (m["filename"], st.st_size, st.st_mtime, json.dumps(payload, sort_keys=True, default=str))
    except Exception:
        return None


_INFLIGHT = {}        # key -> Event: the same request asked again while it is being built waits for it

# Speed round 6 (12-20): ready-made 10-second days. A 10-second day is ~8,000 bars checked against the 1-minute file and
# the switch table: 90-130 ms to build, and the memo above forgets it after 120 s (it only pins ONE file, so it must).
# ready_key pins EVERYTHING such a reply is built from - the request itself, the 10-second file, the 1-minute file it is
# checked against (each by name, source, file, size and change time) and the switch table - so the store's chart worker
# can keep the finished reply for as long as none of them changes (tools/fs_mirror_server.py: _cmd_text, _cmd_ready_step).
READY_SET = [("ES", "10s", "eth"), ("NQ", "10s", "eth")]


def ready_pay(instrument, timeframe, session, day):
    """The request the chart page sends for one 10-second day (index.html browseSrc pay): same keys, same values."""
    return {"instrument": instrument, "timeframe": timeframe, "session": session, "entry_time": day + " 12:00",
            "exit_time": None, "pad_sessions": 0}


def ready_key(payload):
    """The key of a sub-minute chart reply (see above), or None: not such a read, or something cannot be pinned."""
    try:
        if not isinstance(payload, dict) or payload.get("include_fresh") or payload.get("agg"):
            return None
        timeframe = payload.get("timeframe")
        instrument = payload.get("instrument")
        if _sub_minute_secs(timeframe) is None or not instrument or not payload.get("entry_time"):
            return None
        m = _chart_master(instrument, timeframe, payload.get("session") or "rth", payload.get("source"))
        if not m or not m.get("filename"):
            return None
        inst = m.get("instrument") or instrument
        m1 = _fm(inst, "1m", "eth") or _fm(inst, "1m")
        from augur_engine.data import UPLOADS
        from augur_engine import rolls as R

        def sig(x):
            st = os.stat(os.path.join(UPLOADS, x["filename"]))
            return (x.get("name"), x.get("source"), x.get("instrument"), x["filename"], st.st_size, st.st_mtime_ns)
        root, sw = R.roll_root(inst), None
        if root:
            try:
                sw = _td_switch_sig(root)
            except FileNotFoundError:
                sw = "no table"
        return (json.dumps(payload, sort_keys=True, default=str), sig(m),
                sig(m1) if m1 and m1.get("filename") else None, root, sw)
    except Exception:
        return None


def ready_days(instrument, timeframe, session):
    """The days the price file holds, newest first (from its cached tail), [] when it cannot be read."""
    try:
        m = _chart_master(instrument, timeframe, session, None)
        f = _tail_frame(m, lambda *_a: None)
        return sorted(set(f.index.strftime("%Y-%m-%d")), reverse=True)
    except Exception:
        return []


def load_session_bars(root, payload, log=print) -> dict:
    """get_bars with a short-lived memo of finished answers (see _MEMO); the work is _load_session_bars."""
    key = _memo_key(payload)
    now = time.time()
    mine = None
    if key is not None:
        for _ in range(2):
            with _MEMO_LOCK:
                hit = _MEMO.get(key)
                if hit and time.time() - hit[0] < _MEMO_TTL:
                    return dict(hit[1])
                busy = _INFLIGHT.get(key)
                if busy is None:
                    mine = _INFLIGHT[key] = threading.Event()
                    break
            busy.wait(120)                 # then read its answer from the memo (or build it, if it failed)
    try:
        res = _load_session_bars(root, payload, log)
    finally:
        if mine is not None:
            with _MEMO_LOCK:
                if _INFLIGHT.get(key) is mine:
                    del _INFLIGHT[key]
            mine.set()
    if key is not None and isinstance(res, dict) and res.get("ok"):
        with _MEMO_LOCK:
            if len(_MEMO) >= _MEMO_MAX:
                for k in sorted(_MEMO, key=lambda k: _MEMO[k][0])[:max(1, len(_MEMO) - _MEMO_MAX + 1)]:
                    _MEMO.pop(k, None)
            _MEMO[key] = (now, res)
        return dict(res)
    return res


def _load_session_bars(root, payload, log=print) -> dict:
    """Serve one trade's session candles to the web (get_bars runner command).

    payload: instrument, timeframe (default '5m'), session (default 'rth'), source
    (optional master pin), entry_time / exit_time ('YYYY-MM-DD HH:MM'-shaped strings),
    pad_sessions (int, default 1 — how many whole sessions of context to include on
    each side of the trade's own session), agg ('td': the same sessions as one bar per CME
    trading day, meta.agg says so; a daily chart pane), include_fresh (bool — append bars the
    master does not have yet from the live 10s feed; the PAPER tab needs this because
    paper trades are newer than any master).

    Resolution mirrors api/blotter.py's champion_blotter fallback chain: a source-pinned
    master first, then the plain instrument+timeframe+session match, then
    instrument+timeframe alone. Returns a json-safe
    {ok, bars, overlays: {vwap}, entry_idx, exit_idx, meta} dict, or {ok: False, error}.
    """
    instrument = payload.get("instrument")
    timeframe = payload.get("timeframe") or "5m"
    session = payload.get("session") or "rth"
    source = payload.get("source")
    entry_time = payload.get("entry_time")
    exit_time = payload.get("exit_time")
    pad_sessions = int(payload.get("pad_sessions") or 1)
    # Sub-minute sizes (the NinjaTrader 10s capture, board 294): one session is ~8,000 bars, so
    # pad_sessions 0 is honoured here (a whole session either side would pass the result doc cap),
    # bar times carry their seconds, and the capture's bar-END stamp becomes the bar START
    # (api/paper.py _resample has the same rule) so a 10s candle sits where TradingView draws it.
    sub_s = _sub_minute_secs(timeframe)
    if sub_s is not None and payload.get("pad_sessions") is not None:
        pad_sessions = max(0, int(payload.get("pad_sessions")))

    if not instrument or not entry_time:
        return {"ok": False, "error": "instrument and entry_time are required"}

    m = _chart_master(instrument, timeframe, session, source)
    if not m:
        return {"ok": False, "error": f"no master for instrument={instrument} timeframe={timeframe}"}

    trade_date_str = str(entry_time)[:10]
    try:
        trade_date = _session_date(trade_date_str)
    except Exception:
        return {"ok": False, "error": f"could not parse entry_time date: {entry_time!r}"}

    # Pad by whole CALENDAR days (not sessions) so weekends/holidays can't starve the
    # session padding — pad_sessions+5 calendar days each side is comfortably enough
    # trading days for any pad_sessions in normal use.
    pad_days = pad_sessions + 5
    date_from = (pd.Timestamp(trade_date) - pd.Timedelta(days=pad_days)).strftime("%Y-%m-%d")
    date_to = (pd.Timestamp(trade_date) + pd.Timedelta(days=pad_days)).strftime("%Y-%m-%d")
    if str(timeframe) == "1s":
        # board 336: ONE day per load (~50,000 bars), the same calendar day a 10 s pane shows.
        pad_sessions = 0
        date_from = date_to = pd.Timestamp(trade_date).strftime("%Y-%m-%d")

    if payload.get("agg") == "td" and sub_s is None and not payload.get("include_fresh"):
        fast = _td_fast(m, instrument, trade_date, pad_sessions, date_from, date_to)
        if fast is not None:
            return fast

    a = _window_arrays(m, date_from, date_to, log)
    idx = a["index"]

    n_fresh = 0
    if payload.get("include_fresh"):
        # the whole master decides where the tail starts, not the windowed slice
        full_last = _master_last_ts(m, log)
        if full_last is None:
            full_last = load_master_arrays(m)["index"][-1]
        tail = _fresh_tail(timeframe, session, full_last, log, instrument=m.get("instrument"))
        if tail is not None:
            tail_et = pd.to_datetime(tail["time"], unit="s", utc=True).dt.tz_convert("US/Eastern")
            keep = ((tail_et >= pd.Timestamp(date_from).tz_localize("US/Eastern")) &
                    (tail_et < (pd.Timestamp(date_to) + pd.Timedelta(days=1)).tz_localize("US/Eastern")))
            tail = tail[keep.values].reset_index(drop=True)
            if not tail.empty:
                if idx is None or len(idx) == 0:      # window is entirely past the master
                    a = {"index": pd.DatetimeIndex([], tz="US/Eastern"),
                         "open": [], "high": [], "low": [], "close": [], "volume": []}
                from api import paper as _paper
                a, n_fresh = _paper._append_fresh(a, tail)
                idx = a["index"]

    if idx is None or len(idx) == 0:
        return {"ok": False,
                "error": f"master '{m.get('name')}' has no bars in the padded window "
                         f"{date_from}..{date_to} around {trade_date_str}"
                         + ("" if payload.get("include_fresh") else
                            " (this trade may be newer than the master — the PAPER tab "
                            "asks for the live tail as well)")}

    o, h, l, c = a["open"], a["high"], a["low"], a["close"]
    v = a.get("volume")
    key = _bar_key
    if sub_s is not None:
        if str(m.get("source") or "").startswith("nt_"):
            idx = pd.DatetimeIndex(idx) - pd.Timedelta(seconds=sub_s)
        key = lambda x: str(x)[:19]

    if payload.get("agg") == "td":
        try:
            rows = _daily_td(idx, o, h, l, c, v, trade_date, pad_sessions)
        except Exception as e:                 # the page then builds the days from the bars, as before
            log(f"    -> daily build skipped ({type(e).__name__}: {e})")
            rows = None
        if rows is not None and rows != "missing":
            meta = {"master": m.get("name"), "source": m.get("source"), "agg": "td",
                    "n": len(rows), "n_fresh": n_fresh, "contract_gap": {}}
            ba = _td_back_adjust(m.get("instrument") or instrument, idx, o, h, l, c, v, trade_date, pad_sessions, rows, log)
            if ba:
                meta["badj"] = ba
            return {"ok": True, "bars": rows, "overlays": {"vwap": []}, "entry_idx": None, "exit_idx": None,
                    "meta": meta}

    try:
        built = _build_fast(idx, o, h, l, c, v, sub_s is not None, trade_date, pad_sessions)
    except Exception as e:
        log(f"    -> fast bar build skipped ({type(e).__name__}: {e})")
        built = None
    if built is not None:
        if built == "missing":
            return {"ok": False,
                    "error": f"trade date {trade_date_str} not found in master '{m.get('name')}' "
                             f"(padded window {date_from}..{date_to})"}
        bars, vwaps, sessions_str = built
        return _finish(m, instrument, bars, vwaps, sessions_str, entry_time, exit_time, n_fresh, sub_s, log, timeframe)

    try:
        bar_dates = list(pd.DatetimeIndex(idx).date)      # same dates as _session_date(x) per bar, in one pass
    except Exception:
        bar_dates = [_session_date(x) for x in idx]
    # Distinct session dates in the order they first appear — the arrays are time-
    # ascending, so this IS ascending chronological order.
    distinct_dates = list(dict.fromkeys(bar_dates))

    if trade_date not in distinct_dates:
        return {"ok": False,
                "error": f"trade date {trade_date_str} not found in master '{m.get('name')}' "
                         f"(padded window {date_from}..{date_to})"}

    center_i = distinct_dates.index(trade_date)
    lo_i = max(0, center_i - pad_sessions)
    hi_i = min(len(distinct_dates) - 1, center_i + pad_sessions)
    kept_dates = distinct_dates[lo_i:hi_i + 1]
    kept_set = set(kept_dates)

    # Group kept bar positions by session date (still time-ascending within + across
    # sessions, since kept_dates and each session's own bars are both ascending).
    by_session = {}
    for pos, d in enumerate(bar_dates):
        if d in kept_set:
            by_session.setdefault(d, []).append(pos)

    bars = []
    vwaps = []
    for d in kept_dates:
        positions = by_session.get(d, [])
        session_vol_total = sum(float(v[p]) for p in positions) if v is not None else 0.0
        no_vol = (v is None) or session_vol_total <= 0
        cum_pv = cum_v = 0.0
        for p in positions:
            bars.append({
                "t": key(idx[p]),
                "o": round(float(o[p]), 2),
                "h": round(float(h[p]), 2),
                "l": round(float(l[p]), 2),
                "c": round(float(c[p]), 2),
                "v": (int(v[p]) if v is not None else 0.0),
            })
            if no_vol:
                vwaps.append(None)
            else:
                vol = float(v[p])
                typ = (float(h[p]) + float(l[p]) + float(c[p])) / 3.0
                cum_pv += typ * vol
                cum_v += vol
                vwaps.append(round(cum_pv / cum_v, 2) if cum_v > 0 else None)

    sessions_str = [d.strftime("%Y-%m-%d") for d in kept_dates]
    return _finish(m, instrument, bars, vwaps, sessions_str, entry_time, exit_time, n_fresh, sub_s, log, timeframe)


def _finish(m, instrument, bars, vwaps, sessions_str, entry_time, exit_time, n_fresh, sub_s, log, timeframe=None):
    entry_idx = _nearest_at_or_before(bars, entry_time)
    exit_idx = _nearest_at_or_before(bars, exit_time) if exit_time else None

    log(f"    -> bars served: {len(bars)} bars over sessions "
        f"{sessions_str[0]}..{sessions_str[-1]} from master '{m.get('name')}'")

    meta = {"master": m.get("name"), "source": m.get("source"),
            "sessions": sessions_str, "n": len(bars), "n_fresh": n_fresh,
            "contract_gap": (_contract_gaps(m.get("instrument") or instrument, bars, log) if sub_s is not None else {})}
    ba = chart_back_adjust(m.get("instrument") or instrument, timeframe, bars, log) if timeframe else None
    if ba:
        meta["badj"] = ba
    return {
        "ok": True,
        "bars": bars,
        "overlays": {"vwap": vwaps},
        "entry_idx": entry_idx,
        "exit_idx": exit_idx,
        "meta": meta,
    }


def _td_back_adjust(instrument, idx, o, h, l, c, v, trade_date, pad_sessions, rows, log):
    """meta.badj for the ready-made days (agg td): the same days built again from back-adjusted bars; a day whose
    open / high / low / close all move by the same points is a run, any other (a switch inside the day) goes in fix."""
    try:
        from augur_engine import rolls as R
        root = R.roll_root(instrument)
        if not root or not rows:
            return None
        try:
            R.real_switches(root)
        except FileNotFoundError:
            return None
        di = pd.DatetimeIndex(idx)
        if di.tz is not None:
            di = di.tz_localize(None)
        try:
            t = (di.tz_localize("US/Eastern", ambiguous="infer", nonexistent="shift_forward").asi8 // 10 ** 9).astype("int64")
        except Exception:
            t = (di.tz_localize("US/Eastern", ambiguous=False, nonexistent="shift_forward").asi8 // 10 ** 9).astype("int64")
        step = int(np.median(np.diff(t))) if len(t) > 1 else 60
        ao, ah, al, ac, _info = R.back_adjust(t, np.asarray(o, dtype="float64"), np.asarray(h, dtype="float64"),
                                              np.asarray(l, dtype="float64"), np.asarray(c, dtype="float64"), root, max(60, min(step, 3600)))
        adj = _daily_td(idx, ao, ah, al, ac, v, trade_date, pad_sessions)
        if not isinstance(adj, list):
            return None
        by = {r["t"]: r for r in adj}
        runs, fix = [], {}
        for i, r in enumerate(rows):
            q = by.get(r["t"])
            s = round(q["c"] - r["c"], 2) if q else 0.0
            if q and any(abs(q[k] - r[k] - s) > 1e-6 for k in ("o", "h", "l")):
                fix[str(i)] = [q["o"], q["h"], q["l"], q["c"]]
            if runs and runs[-1][1] == s:
                runs[-1][0] = i + 1
            else:
                runs.append([i + 1, s])
        rws = sorted(R.real_switches(root), key=lambda r: r["switch_sec"])
        rolls = [[r["switch_et"], r["offset_pts"], r["kind"] == "in_bar"] for r in rws if r["switch_sec"] >= int(t[0]) - 7 * 86400]
        return {"root": root, "runs": runs, "fix": fix, "rolls": rolls}
    except Exception as e:  # the days then draw at real prices
        log(f"    -> daily back-adjust skipped ({type(e).__name__}: {e})")
        return None


def _daily_td(idx, o, h, l, c, v, trade_date, pad_sessions):
    """One bar per CME trading day (18:00 ET the evening before to 17:00) from the same bars _build_fast
    would return: what the chart's brTd() makes of them in the page, so a daily pane gets ~25 KB instead of
    6 MB of 5-minute bars (chart sweep 12-20). Like brTd, a first day with no evening before it and a last
    day that is only an evening are left out. Returns the rows, "missing", or None (let the page do it)."""
    di = pd.DatetimeIndex(idx)
    if di.tz is not None:
        di = di.tz_localize(None)
    if di.hasnans or v is None or not di.is_monotonic_increasing:
        return None
    mins = di.values.astype("datetime64[m]").astype("int64")
    cal, mod = mins // 1440, mins % 1440
    days = np.unique(cal)
    td = int(np.datetime64(trade_date.isoformat(), "D").astype("int64"))
    at = int(np.searchsorted(days, td))
    if at >= len(days) or days[at] != td:
        return "missing"
    keep = (cal >= days[max(0, at - pad_sessions)]) & (cal <= days[min(len(days) - 1, at + pad_sessions)])
    O, H, L, C, V = (np.asarray(x, dtype=float)[keep] for x in (o, h, l, c, v))
    if not all(np.isfinite(x).all() for x in (O, H, L, C, V)):
        return None
    cal, mod = cal[keep], mod[keep]
    eve = mod >= 1080
    day = cal + eve
    if (np.diff(day) < 0).any():               # a clock change never reorders these; anything else: page path
        return None
    i0 = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    i1 = np.r_[i0[1:], len(day)] - 1
    hi, lo, vol = np.maximum.reduceat(H, i0), np.minimum.reduceat(L, i0), np.add.reduceat(np.trunc(V), i0)
    a, z = (0 if eve[i0[0]] else 1), (len(i0) - 1 if eve[i0[-1]:].all() else len(i0))
    names = day[i0].astype("datetime64[D]").astype(str)
    return [{"t": names[k] + " 09:30", "o": round(float(O[i0[k]]), 2), "h": round(float(hi[k]), 2),
             "l": round(float(lo[k]), 2), "c": round(float(C[i1[k]]), 2), "v": int(vol[k])} for k in range(a, z)]


# Speed sweep 12-20 round 4: a weekly / monthly chart needs the whole history as daily rows, 14 reads of ~85 ms on a
# new market, each one parsing 150 sessions of 5-minute bars again. _td_table keeps, per price file state (size,
# mtime: any change builds it again), ONE row per trading day for the whole file, raw and back-adjusted, made by the
# same steps as _daily_td / _td_back_adjust, plus what is needed to cut a request's window out of it exactly as those
# do (which calendar days are in the window, which first / last day is left out). A request it cannot answer with
# certainty (a day cut in half, another bar spacing, another roll table, the table not built yet) returns None and
# takes the old road, so the reply is the same bytes either way. Chart path only.
_TD_TAB = {}                  # path -> (key, table or None)
_TD_BUSY = set()
_TD_LOCK = threading.Lock()
_TD_MASTERS = {}              # path -> master, for the watcher below
_TD_WATCH = []
TD_WARM_SET = [(i, "5m", "eth") for i in ("ES", "NQ", "RTY", "YM")]     # the futures a daily / weekly / monthly chart reads


def _td_watch():
    """Once td_warm has run in a process: when a price file changes (a sync, a few times a day), its table is built
    again in the background right away, so the next chart does not find it out of date (it would take the old road)."""
    while True:
        time.sleep(3)
        for path, m in list(_TD_MASTERS.items()):
            try:
                _td_table(m)
            except Exception:
                pass


def _td_rows(i0, i1, day, O, H, L, C, V):
    hi, lo, vol = np.maximum.reduceat(H, i0), np.minimum.reduceat(L, i0), np.add.reduceat(np.trunc(V), i0)
    names = day[i0].astype("datetime64[D]").astype(str)
    return [{"t": names[k] + " 09:30", "o": round(float(O[i0[k]]), 2), "h": round(float(hi[k]), 2),
             "l": round(float(lo[k]), 2), "c": round(float(C[i1[k]]), 2), "v": int(vol[k])} for k in range(len(i0))]


def _td_switch_sig(root):
    from augur_engine import rolls as R
    return tuple((r["switch_sec"], r["switch_et"], r["offset_pts"], r["kind"]) for r in R.real_switches(root))


def _td_table_build(m):
    """The table for this file as it is now, or None when the file is not plain enough to be sure."""
    w = _range_frame(m, None, None)
    if w is None or not len(w.index) or "volume" not in w:
        return None
    di = pd.DatetimeIndex(w.index)
    t = (di.asi8 // 10 ** 9).astype("int64")
    nv = di.tz_localize(None)
    if nv.hasnans or not nv.is_monotonic_increasing or len(t) < 2:
        return None
    # no bar inside a repeated or skipped clock hour: every window then maps clock time to the same instants
    if not np.array_equal((nv.tz_localize("US/Eastern", ambiguous="raise", nonexistent="raise").asi8 // 10 ** 9).astype("int64"), t):
        return None
    mins = nv.values.astype("datetime64[m]").astype("int64")
    cal, mod = mins // 1440, mins % 1440
    O, H, L, C, V = (np.asarray(w[k].values, dtype=float) for k in ("open", "high", "low", "close", "volume"))
    if not all(np.isfinite(x).all() for x in (O, H, L, C, V)):
        return None
    eve = mod >= 1080
    day = cal + eve
    if (np.diff(day) < 0).any():
        return None
    i0 = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
    i1 = np.r_[i0[1:], len(day)] - 1
    ne = np.flatnonzero(~eve)                                  # first bar of each day that is not an evening bar
    k = np.searchsorted(ne, i0)
    gne = np.where(k < len(ne), ne[np.minimum(k, len(ne) - 1)], len(day))
    gne = np.where(gne > i1, i1 + 1, gne)
    ud, ds = np.unique(cal, return_index=True)
    tab = {"t": t, "cal": cal.astype("int64"), "eve": eve, "gi0": i0, "gi1": i1, "gne": gne, "ud": ud,
           "ds": np.r_[ds, len(cal)], "raw": _td_rows(i0, i1, day, O, H, L, C, V), "mode": "none", "inst": m.get("instrument")}
    from augur_engine import rolls as R
    root = R.roll_root(m.get("instrument")) if m.get("instrument") else None
    if root:
        try:
            sig = _td_switch_sig(root)
        except FileNotFoundError:
            sig = None
        if sig is not None:
            step = max(60, min(int(np.median(np.diff(t))), 3600))
            ao, ah, al, ac, _info = R.back_adjust(t, O, H, L, C, root, step)
            tab.update(mode="adj", root=root, sig=sig, step=step, adj=_td_rows(i0, i1, day, ao, ah, al, ac, V))
    return tab


def _td_table(m, wait=False):
    """The table for the file as it is on disk now, else None (and it is built in the background, once)."""
    path = os.path.join(_uploads(), m["filename"])
    st = os.stat(path)
    key = (st.st_size, st.st_mtime)
    hit = _TD_TAB.get(path)
    if hit and hit[0] == key:
        return hit[1]
    _TD_MASTERS[path] = m

    def build():
        try:
            try:
                tab = _td_table_build(m)
            except Exception:
                tab = None
            st2 = os.stat(path)
            if (st2.st_size, st2.st_mtime) == key:             # the file did not change while it was read
                if len(_TD_TAB) > 8:
                    _TD_TAB.clear()
                _TD_TAB[path] = (key, tab)
        finally:
            with _TD_LOCK:
                _TD_BUSY.discard(path)
    with _TD_LOCK:
        if path in _TD_BUSY:
            return None
        _TD_BUSY.add(path)
    if wait:
        build()
        hit = _TD_TAB.get(path)
        return hit[1] if hit and hit[0] == key else None
    threading.Thread(target=build, daemon=True, name="td-table").start()
    return None


def td_warm(masters, log=print):
    """Build the daily-row tables of these (instrument, timeframe, session) masters now. Never raises."""
    n = 0
    for instrument, timeframe, session in masters:
        try:
            m = find_master(instrument, timeframe, session) or find_master(instrument, timeframe)
            if not m or not m.get("filename"):
                continue
            t0 = time.time()
            if _td_table(m, wait=True) is not None:
                n += 1
                log(f"[bars] warm: {instrument} {timeframe} daily rows of the whole file in {time.time() - t0:.1f}s")
        except Exception as e:
            log(f"[bars] warm: {instrument} {timeframe} daily rows skipped ({type(e).__name__}: {e})")
    with _TD_LOCK:
        if not _TD_WATCH:
            _TD_WATCH.append(threading.Thread(target=_td_watch, daemon=True, name="td-watch"))
            _TD_WATCH[0].start()
    return n


def _td_fast(m, instrument, trade_date, pad_sessions, date_from, date_to):
    """The whole agg='td' reply from the table, or None = take the old road (same reply, slower)."""
    try:
        tab = _td_table(m)
        if tab is None:
            return None
        from augur_engine.data import window_end_ts
        from augur_engine import rolls as R
        lo, hi = pd.Timestamp(date_from, tz="US/Eastern"), window_end_ts(m, date_to)
        t, cal, ud, ds = tab["t"], tab["cal"], tab["ud"], tab["ds"]
        a = int(np.searchsorted(t, int(lo.timestamp()), "left"))
        b = int(np.searchsorted(t, int(-(-hi.timestamp() // 1)), "left"))
        if b - a < 2:
            return None
        j0, j1 = int(np.searchsorted(ud, cal[a])), int(np.searchsorted(ud, cal[b - 1])) + 1
        td = int(np.datetime64(trade_date.isoformat(), "D").astype("int64"))
        at = int(np.searchsorted(ud[j0:j1], td))
        if at >= j1 - j0 or ud[j0 + at] != td:
            return None
        klo, khi = j0 + max(0, at - pad_sessions), j0 + min(j1 - j0 - 1, at + pad_sessions)
        ka, kb = max(a, int(ds[klo])), min(b, int(ds[khi + 1]))
        gi0, gi1 = tab["gi0"], tab["gi1"]
        gF, gL = int(np.searchsorted(gi1, ka, "left")), int(np.searchsorted(gi0, kb, "left")) - 1
        first = gF + (0 if tab["eve"][ka] else 1)              # a first day with no evening before it is left out
        end = gL + (0 if tab["gne"][gL] >= kb else 1)          # a last day that is only an evening too
        if gL < gF or first >= end or gi0[first] < ka or gi1[end - 1] >= kb:
            return None                                        # nothing left, or a day cut in half
        rows = [dict(r) for r in tab["raw"][first:end]]
        meta = {"master": m.get("name"), "source": m.get("source"), "agg": "td",
                "n": len(rows), "n_fresh": 0, "contract_gap": {}}
        inst = m.get("instrument") or instrument
        root = R.roll_root(inst)
        if tab["mode"] == "adj":
            if not root or root != tab["root"] or _td_switch_sig(root) != tab["sig"]:
                return None
            if max(60, min(int(np.median(np.diff(t[a:b]))), 3600)) != tab["step"]:
                return None
            runs, fix = [], {}
            for i, (r, q) in enumerate(zip(rows, tab["adj"][first:end])):
                if q["t"] != r["t"]:
                    return None
                s = round(q["c"] - r["c"], 2)
                if any(abs(q[k] - r[k] - s) > 1e-6 for k in ("o", "h", "l")):
                    fix[str(i)] = [q["o"], q["h"], q["l"], q["c"]]
                if runs and runs[-1][1] == s:
                    runs[-1][0] = i + 1
                else:
                    runs.append([i + 1, s])
            rws = sorted(R.real_switches(root), key=lambda r: r["switch_sec"])
            rolls = [[r["switch_et"], r["offset_pts"], r["kind"] == "in_bar"] for r in rws if r["switch_sec"] >= int(t[a]) - 7 * 86400]
            meta.update(badj={"root": root, "runs": runs, "fix": fix, "rolls": rolls})
        else:
            if inst != tab["inst"]:
                return None
            if root:                                           # no roll table when the table was built: still none?
                try:
                    R.real_switches(root)
                    return None
                except FileNotFoundError:
                    pass
        return {"ok": True, "bars": rows, "overlays": {"vwap": []}, "entry_idx": None, "exit_idx": None, "meta": meta}
    except Exception:
        return None


# ── CHART BACK-ADJUST (owner 12-20: "keep the back adjust on", TradingView's B-ADJ) ──
# The chart masters are UNADJUSTED; the bars sent stay the real traded prices. meta.badj tells the page how to draw them
# back-adjusted (Panama, the newest contract keeps its real prices): runs = [[end index (exclusive), points to add], ...] over
# the bars in order, fix = {index: [o, h, l, c]} for a bar a switch falls inside (rebuilt from the back-adjusted 1-minute bars
# of that stretch), rolls = [[switch ET 'YYYY-MM-DD HH:MM', offset, in_bar], ...] (the switches from 7 days before the first
# bar on, so the page can shift trade prices and notes too). 10-second bars come from the NinjaTrader capture, which rolls on
# ITS OWN day: a bar _contract_gaps flagged nc=1 is already the other contract, so the nearest switch is undone for it.
# Chart path only: augur_engine.rolls is read, nothing a backtest or a strategy loads changes.
def _tf_seconds(timeframe):
    tf = str(timeframe or "").strip()
    try:
        if tf.endswith("s"):
            return int(tf[:-1])
        if tf.endswith("m"):
            return int(tf[:-1]) * 60
        if tf.endswith("h"):
            return int(tf[:-1]) * 3600
        if tf.upper() in ("D", "1D"):
            return 86400
    except ValueError:
        return None
    return None


def _bar_epochs(bars):
    ts = pd.to_datetime([b["t"] for b in bars])
    try:
        loc = ts.tz_localize("US/Eastern", ambiguous="infer", nonexistent="shift_forward")
    except Exception:
        loc = ts.tz_localize("US/Eastern", ambiguous=False, nonexistent="shift_forward")
    return (loc.asi8 // 10 ** 9).astype("int64")


def _rebuild_from_1m(root, instrument, t0, tf, log):
    """[o, h, l, c] of the bar [t0, t0 + tf) rebuilt from back-adjusted 1-minute bars, or None."""
    from augur_engine import rolls as R
    m1 = _fm(instrument, "1m", "eth") or _fm(instrument, "1m")
    if not m1:
        return None
    day = pd.Timestamp(int(t0), unit="s", tz="UTC").tz_convert("US/Eastern")
    a = _window_arrays(m1, (day - pd.Timedelta(days=1)).strftime("%Y-%m-%d"), (day + pd.Timedelta(days=1)).strftime("%Y-%m-%d"), log)
    ix = a.get("index")
    if ix is None or not len(ix):
        return None
    t1 = (pd.DatetimeIndex(ix).asi8 // 10 ** 9).astype("int64")
    sel = (t1 >= t0) & (t1 < t0 + tf)
    if not sel.any():
        return None
    o, h, l, c, _info = R.back_adjust(t1[sel], np.asarray(a["open"])[sel], np.asarray(a["high"])[sel],
                                      np.asarray(a["low"])[sel], np.asarray(a["close"])[sel], root, 60)
    return [round(float(o[0]), 2), round(float(h.max()), 2), round(float(l.min()), 2), round(float(c[-1]), 2)]


def _sub_minute_contract(root, instrument, bars, t, inst, off, shift, log):
    """10-second bars near a switch: which contract each bar is ON, bar by bar. 12-11 the NQ capture flipped between the
    two contracts minute by minute (ES held the new one from 08:34), so the nc runs of _contract_gaps miss much of it.
    Each bar within 7 days of a switch takes the shift (table, or table with that switch undone / added) that puts its
    close nearest the back-adjusted 1-minute close of its minute; no 1-minute bar -> the nc flag decides. In place.
    (Chart sweep 12-20 round 2: the same choice made for all bars at once - a Python loop with an argmin per bar was
    60-110 ms of a 10-second day near a switch.)"""
    from augur_engine import rolls as R
    t = np.asarray(t, dtype="int64")
    if not len(t) or not len(inst):
        return None
    k = np.abs(t[:, None] - inst[None, :]).argmin(axis=1)      # each bar's nearest switch (the first one on a tie)
    sel = np.abs(t - inst[k]) <= 7 * 86400
    if not sel.any():
        return None
    ref = {}
    try:
        m1 = _fm(instrument, "1m", "eth") or _fm(instrument, "1m")
        days = sorted({b["t"][:10] for b in bars})
        # chart sweep 12-20 (2): the window runs to the day after - a calendar day's evening (18:00 on) belongs to the next
        # session, so the 1-minute read ended at 16:59 and every 10-second bar of the evening went without a reference
        a = _window_arrays(m1, days[0], (pd.Timestamp(days[-1]) + pd.Timedelta(days=1)).strftime("%Y-%m-%d"), log) if m1 else None
        if a is not None and a.get("index") is not None and len(a["index"]):
            t1 = (pd.DatetimeIndex(a["index"]).asi8 // 10 ** 9).astype("int64")
            s1 = R.roll_map(t1, root, 60)["shift_close"]
            ref = dict(zip((t1 // 60).tolist(), (np.asarray(a["close"], dtype="float64") + s1).tolist()))
    except Exception as e:
        log(f"    -> back-adjust: 1m reference for 10s skipped ({type(e).__name__}: {e})")
    # chart sweep 12-20 (2): a bar whose minute the 1-minute master does not hold (a missing minute, 12-11 14:18; the evening
    # before the fix above) took the table shift unless nc was set - and nc needs that same minute, so the bar drew one whole
    # switch away from its neighbours. It now takes whichever of the two shifts leaves its close nearest the bar beside it
    # (the back-adjusted series has no step at a switch); nc decides only for a request with no reference at all.
    suf = R._suffix_sums(off)            # suf[k] = the shift of a bar on the contract before switch k, suf[k + 1] = after it
    # (speed sweep 12-20 round 2: this first pass is done for all bars at once - bar by bar it was 60-110 ms of a day)
    kk = np.where(sel, k, -1).astype("int64")
    alts = np.array(shift, dtype="float64")
    # the other contract's shift. Not "this side of the switch time": the bar the table's switch falls in (an in-bar
    # switch sits one second into its bar) already carries the later shift at its close
    alts[sel] = np.where(np.abs(shift - suf[k + 1]) < 1e-9, suf[k], suf[k + 1])[sel]
    got = [ref.get(x) for x in (t // 60).tolist()]
    has = np.array([x is not None for x in got], dtype=bool)
    r = np.array([0.0 if x is None else x for x in got], dtype="float64")
    c = np.array([b["c"] for b in bars], dtype="float64")
    known = ~sel | has
    take = sel & has & (np.abs(c + alts - r) < np.abs(c + shift - r))
    shift[take] = alts[take]
    if ref and known.all():
        pass                                                                   # every bar has its reference: nothing to hand on
    elif ref and known.any():
        for order in (range(1, len(bars)), range(len(bars) - 2, -1, -1)):      # from the bar before, then (a leading stretch) the bar after
            step = 1 if order.step > 0 else -1
            for i in order:
                j = i - step
                if known[i] or not known[j]:
                    continue
                pc = bars[j]["c"] + shift[j]
                if abs(bars[i]["c"] + alts[i] - pc) < abs(bars[i]["c"] + shift[i] - pc):
                    shift[i] = alts[i]
                known[i] = True
    else:
        for i, b in enumerate(bars):
            if kk[i] >= 0 and b.get("nc"):
                shift[i] = alts[i]
    # the capture's own switch falls inside one bar (ES 12-11 08:34:00: opens on the old contract, closes on the new one): that
    # bar's open takes the shift of the bar before it. The table's in-bar switches are the 1-minute master's, not the capture's.
    inbar = {}
    for i in (np.nonzero((kk[1:] >= 0) & (shift[1:] != shift[:-1]))[0] + 1).tolist():      # only where the shift changes
        pc = bars[i - 1]["c"] + shift[i - 1]
        if abs(bars[i]["o"] + shift[i - 1] - pc) < abs(bars[i]["o"] + shift[i] - pc):
            inbar[i] = float(shift[i - 1])
    return inbar


def chart_back_adjust(instrument, timeframe, bars, log=print):
    """meta.badj for these bars (see above), or None (not a rolled future, no table, no bars)."""
    try:
        from augur_engine import rolls as R
        root = R.roll_root(instrument)
        tf = _tf_seconds(timeframe)
        if not root or not bars or not tf:
            return None
        try:
            R.real_switches(root)
        except FileNotFoundError:
            return None
        inst, off, _ib = R._switch_arrays(root)
        if not len(inst):
            return None
        t = _bar_epochs(bars)
        rm = R.roll_map(t, root, tf)
        so, sc, mixed = rm["shift_open"], rm["shift_close"], rm["mixed"]
        shift = np.array(sc, dtype="float64")
        inbar = None
        if tf < 60:
            inbar = _sub_minute_contract(root, instrument, bars, t, inst, off, shift, log)
        if inbar is not None:
            so, sc = np.array(so, dtype="float64"), np.array(shift, dtype="float64")
            for i, v in inbar.items():
                so[i] = v
        fix = {}
        for i in (np.nonzero(mixed)[0].tolist() if inbar is None else sorted(inbar)):
            b = bars[i]
            got = None
            if tf > 60:
                try:
                    got = _rebuild_from_1m(root, instrument, int(t[i]), tf, log)
                except Exception as e:
                    log(f"    -> back-adjust: 1m rebuild of {b['t']} skipped ({type(e).__name__}: {e})")
            if got is None:     # the body on each side of the switch, no wick (augur_engine.rolls back_adjust)
                o2, c2 = b["o"] + float(so[i]), b["c"] + float(sc[i])
                got = [round(o2, 2), round(max(o2, c2), 2), round(min(o2, c2), 2), round(c2, 2)]
            fix[str(i)] = got
        runs = []
        for i, s in enumerate(shift.tolist()):
            s = round(s, 2)
            if runs and runs[-1][1] == s:
                runs[-1][0] = i + 1
            else:
                runs.append([i + 1, s])
        rows = sorted(R.real_switches(root), key=lambda r: r["switch_sec"])
        rolls = [[r["switch_et"], r["offset_pts"], r["kind"] == "in_bar"] for r in rows if r["switch_sec"] >= int(t[0]) - 7 * 86400]
        return {"root": root, "runs": runs, "fix": fix, "rolls": rolls}
    except Exception as e:  # never let the adjustment break the candles: the page then draws real prices
        log(f"    -> back-adjust skipped ({type(e).__name__}: {e})")
        return None


def _build_fast(idx, o, h, l, c, v, sub_minute, trade_date, pad_sessions):
    """The candle loop of _load_session_bars without a pandas Timestamp per bar (12-15: 60k bars of ES 5m
    pad 150 took 2-4 s, holding the GIL, while 8791 refused connections). Bar keys and session dates come
    from one numpy datetime64 -> text conversion of the local wall times (= str(ts)[:16], or [:19] for a
    sub-minute size, and pd.Timestamp(ts).date()); prices go through tolist() once. Same floats, same
    rounding, same order: the bars, VWAP and sessions are identical. Returns (bars, vwaps, sessions) or
    "missing" (the trade's session is not in the window); raises on anything unusual - the caller then
    builds the old way."""
    di = pd.DatetimeIndex(idx)
    if di.tz is not None:
        di = di.tz_localize(None)
    if di.hasnans:
        raise ValueError("NaT in the bar times")
    vals, p0, p1 = di.values, 0, len(di)
    if p1 and di.is_monotonic_increasing:
        # chart sweep 12-20: only the kept sessions become text (a 10s day read 11 calendar days, 55k bars, to keep one)
        dd = vals.astype("datetime64[D]")
        uniq = np.unique(dd)
        tdn = np.datetime64(trade_date.isoformat(), "D")
        at = int(np.searchsorted(uniq, tdn))
        if at >= len(uniq) or uniq[at] != tdn:
            return "missing"
        p0 = int(np.searchsorted(dd, uniq[max(0, at - pad_sessions)], "left"))
        p1 = int(np.searchsorted(dd, uniq[min(len(uniq) - 1, at + pad_sessions)], "right"))
        vals = vals[p0:p1]
    keys = [x.replace("T", " ") for x in
            vals.astype("datetime64[s]" if sub_minute else "datetime64[m]").astype(str).tolist()]
    if keys and len(keys[0]) != (19 if sub_minute else 16):
        raise ValueError("unexpected bar time text %r" % keys[0])
    days = [k[:10] for k in keys]
    distinct = list(dict.fromkeys(days))
    td = trade_date.isoformat()
    if td not in distinct:
        return "missing"
    center_i = distinct.index(td)
    lo_i = max(0, center_i - pad_sessions)
    hi_i = min(len(distinct) - 1, center_i + pad_sessions)
    kept = distinct[lo_i:hi_i + 1]
    kept_set = set(kept)
    by_session = {}
    for pos, d in enumerate(days):
        if d in kept_set:
            by_session.setdefault(d, []).append(pos)
    O, H, L, C = (np.asarray(x, dtype=float)[p0:p1].tolist() for x in (o, h, l, c))
    V = None if v is None else np.asarray(v)[p0:p1].tolist()
    bars, vwaps = [], []
    for d in kept:
        positions = by_session.get(d, [])
        session_vol_total = sum(float(V[p]) for p in positions) if V is not None else 0.0
        no_vol = (V is None) or session_vol_total <= 0
        cum_pv = cum_v = 0.0
        for p in positions:
            hp, lp, cp = H[p], L[p], C[p]
            bars.append({"t": keys[p], "o": round(O[p], 2), "h": round(hp, 2), "l": round(lp, 2),
                         "c": round(cp, 2), "v": (int(V[p]) if V is not None else 0.0)})
            if no_vol:
                vwaps.append(None)
            else:
                vol = float(V[p])
                cum_pv += (hp + lp + cp) / 3.0 * vol
                cum_v += vol
                vwaps.append(round(cum_pv / cum_v, 2) if cum_v > 0 else None)
    return bars, vwaps, kept
