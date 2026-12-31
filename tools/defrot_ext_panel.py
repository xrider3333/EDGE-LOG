"""tools/defrot_ext_panel.py -- the newer ETF prices of MISC_DEFROT_1_0 (paper line OPUS107a, run #518). Board 472, the
owner's yes of 2026-12-31: free Alpaca 5-minute bars of the nine sector funds since 2026-07-01, then one day an evening.

    python tools/asif_ext_panels.py defrot      fetch what is missing, then write
                                                C:/EdgeLog/alpaca_cache/defrot_panel/defrot_panel_asif.npz

* The nine funds come from Alpaca (feed sip, split-adjusted, regular hours), one file a session in STORE. A session that
  is there is never fetched or changed again; a session is written only when it is whole. No other names are fetched.
* SPY and the list of sessions come from the SPY 5m RTH master (alpaca_split_rth) in the shared registry.
* The panel has the pinned panel's layout (S107 s107_panel.py) and holds ONLY sessions after its end. The pinned
  defrot_panel_v1.npz is never written; the strategy file reads this panel only when MISC_DEFROT_1_0_PANEL_EXT names it.
Prices only: no return, signal or P&L is computed here. Keys via augur_engine.alpaca_keys, never printed.
"""
import csv
import datetime as dt
import gzip
import hashlib
import io
import os
import sqlite3
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np

SHARED = "C:/Users/xride/OneDrive/Desktop/EDGE-LOG"
NY = ZoneInfo("America/New_York")
STORE = "C:/EdgeLog/alpaca_cache/defrot_5m_days/"
OUT = "C:/EdgeLog/alpaca_cache/defrot_panel/defrot_panel_asif.npz"
FUNDS = ["XLU", "XLP", "XLV", "XLY", "XLK", "XLI", "XLF", "XLE", "XLB"]
NAMES = ["SPY"] + FUNDS
FIRST = dt.date(2026, 7, 1)             # the pinned panel ends 2026-06-30
SLOTS = 78
URL = "https://data.alpaca.markets/v2/stocks/bars"
MAX_DAYS = 25                           # sessions fetched in one start; an evening needs one


def _minute(ts):
    z = dt.datetime.fromtimestamp(ts, NY)
    return z.date(), z.hour * 60 + z.minute


def spy_path():
    con = sqlite3.connect("file:%s/optimizer_history.db?mode=ro" % SHARED, uri=True)
    try:
        r = con.execute("select filename from csv_files where instrument='SPY' and timeframe='5m' "
                        "and source='alpaca_split_rth' and session='rth'").fetchall()
    finally:
        con.close()
    if len(r) != 1:
        raise RuntimeError("SPY 5m master: %d entries in the registry" % len(r))
    return SHARED + "/augur_uploads/" + r[0][0]


def spy_days(path=None, tail=6_000_000):
    """{session: {start minute: (open, close)}} of the SPY master since FIRST, from the end of the file only."""
    path = path or spy_path()
    n = os.path.getsize(path)
    with open(path, "rb") as fh:
        head = fh.readline()
        fh.seek(max(len(head), n - tail))
        if n - tail > len(head):
            fh.readline()
        lines = fh.read().decode().splitlines()
    cols = head.decode().strip().lower().split(",")
    it, io_, ic = (cols.index(x) for x in ("time", "open", "close"))
    a = int(dt.datetime(FIRST.year, FIRST.month, FIRST.day, tzinfo=NY).timestamp())
    if n - tail > len(head) and lines and int(float(lines[0].split(",")[it])) > a:
        raise RuntimeError("the part of the SPY master that was read starts after %s" % FIRST)
    out = {}
    for ln in lines:
        x = ln.split(",")
        t = int(float(x[it]))
        if t >= a:
            d, m = _minute(t)
            if 570 <= m < 960:
                out.setdefault(d, {})[m] = (float(x[io_]), float(x[ic]))
    return out


def _get(params, headers):
    import requests
    from augur_engine import alpaca_rate
    why = ""
    for _ in range(5):
        alpaca_rate.wait()
        try:
            r = requests.get(URL, headers=headers, params=params, timeout=60, allow_redirects=False)
        except requests.RequestException as e:
            why = type(e).__name__
            time.sleep(6)
            continue
        if r.status_code == 200:
            return r.json()
        why = "HTTP %d" % r.status_code
        if r.status_code in (400, 401, 403, 422):
            break
        time.sleep(20 if r.status_code == 429 else 6)
    raise RuntimeError("Alpaca: " + why)


def fetch(a, b, get=None):
    """{session: {fund: {minute: (time, o, h, l, c, v)}}} of the nine funds from session a to session b."""
    if get is None:
        from augur_engine import alpaca_keys
        k, s = alpaca_keys.load_keys()
        get = lambda p: _get(p, {"APCA-API-KEY-ID": k, "APCA-API-SECRET-KEY": s})     # noqa: E731
    utc = lambda d, h, m: dt.datetime(d.year, d.month, d.day, h, m, tzinfo=NY).astimezone(     # noqa: E731
        dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    p = dict(symbols=",".join(FUNDS), timeframe="5Min", start=utc(a, 9, 30), end=utc(b, 15, 55), limit=10000,
             adjustment="split", feed="sip", sort="asc")
    out = {}
    while True:
        j = get(dict(p))
        for s, bars in (j.get("bars") or {}).items():
            for x in bars:
                t = int(dt.datetime.fromisoformat(x["t"].replace("Z", "+00:00")).timestamp())
                d, m = _minute(t)
                if 570 <= m < 960:
                    out.setdefault(d, {}).setdefault(s, {})[m] = (t, x["o"], x["h"], x["l"], x["c"], x["v"])
        if not j.get("next_page_token"):
            return out
        p["page_token"] = j["next_page_token"]


def not_whole(spy, day):
    """'' or why a session is not written: SPY must have a full (78) or a half (42) session, every fund its 09:30 and
    11:55 bar and at most three bars without a trade."""
    want = set(spy)
    if len(want) not in (78, 42) or min(want) != 570:
        return "SPY has %d bars" % len(want)
    for s in FUNDS:
        have = set(day.get(s, {}))
        if 570 not in have or 715 not in have or len(want - have) > 3:
            return "%s lacks %d bars" % (s, len(want - have))
    return ""


def day_file(d, store=None):
    return (store or STORE) + d.strftime("%Y%m%d") + ".csv.gz"


def write_day(d, day, store=None):
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["name", "time", "open", "high", "low", "close", "volume"])
    for s in FUNDS:
        for m in sorted(day[s]):
            w.writerow([s, *day[s][m]])
    p = day_file(d, store)
    with open(p + ".tmp", "wb") as fh:
        fh.write(gzip.compress(f.getvalue().encode(), mtime=0))
    os.replace(p + ".tmp", p)


def read_day(d, store=None):
    out = {}
    with gzip.open(day_file(d, store), "rt") as fh:
        for r in csv.DictReader(fh):
            out.setdefault(r["name"], {})[_minute(int(r["time"]))[1]] = (float(r["open"]), float(r["close"]))
    return out


def update(spy, store=None, get=None, say=print):
    """Fetches the sessions that are not in the store (at most MAX_DAYS). Returns the ones that could not be written."""
    os.makedirs(store or STORE, exist_ok=True)
    todo = [d for d in sorted(spy) if not os.path.exists(day_file(d, store))][:MAX_DAYS]
    if not todo:
        return []
    got = fetch(todo[0], todo[-1], get)
    bad = []
    for d in todo:
        why = not_whole(spy[d], got.get(d, {}))
        if why:
            bad.append("%s: %s" % (d, why))
        else:
            write_day(d, got[d], store)
    say("sector funds: %d sessions fetched, not whole: %s" % (len(todo) - len(bad), bad or "none"))
    return bad


def arrays(spy, store=None):
    """The panel arrays of the sessions after the pinned end, up to the first session that is missing."""
    days = []
    for d in sorted(spy):
        if not os.path.exists(day_file(d, store)):
            break                       # never a hole in the middle: the fit counts sessions
        days.append(d)
    n = len(NAMES)
    o930 = np.full((len(days), n), np.nan, dtype="float32")
    cl = np.full((len(days), SLOTS, n), np.nan, dtype="float32")
    last = np.full((len(days), n), -1, dtype="int16")
    for i, d in enumerate(days):
        src = dict(read_day(d, store), SPY=spy[d])
        for j, s in enumerate(NAMES):
            for m, (o, c) in src[s].items():
                if (m - 570) % 5 == 0:
                    cl[i, (m - 570) // 5, j] = c
                    if m == 570:
                        o930[i, j] = o
            last[i, j] = max(src[s])
    return {"dates": np.array([d.year * 10000 + d.month * 100 + d.day for d in days], dtype="int64"),
            "names": np.array(NAMES), "o930": o930, "cl": cl, "last": last}


def build(out=None, store=None, spy=None, get=None, say=print):
    """Fetch + write. 0 = the panel reaches SPY's last session, 1 = it does not (it then ends where the prices end)."""
    out = out or OUT
    assert "asif" in os.path.basename(out), "never the pinned panel"
    spy = spy or spy_days()
    if not spy:
        raise RuntimeError("the SPY master has no session since %s" % FIRST)
    try:
        update(spy, store, get, say)
    except Exception as e:              # what is there already still counts
        say("sector funds: %s: %s" % (type(e).__name__, str(e)[:200]))
    a = arrays(spy, store)
    if not len(a["dates"]):
        raise RuntimeError("no session of the sector funds in the store")
    if os.path.exists(out):             # a session once in the panel never changes
        with np.load(out, allow_pickle=False) as z:
            k = len(z["dates"])
            if k > len(a["dates"]) or not all(np.array_equal(z[q], a[q][:k], equal_nan=q in ("o930", "cl"))
                                              for q in ("dates", "o930", "cl", "last")):
                raise RuntimeError("an older session differs from the panel in use: nothing written")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + ".tmp.npz"
    np.savez_compressed(tmp, **a)
    os.replace(tmp, out)
    with open(out, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    say("wrote %s  sessions %d  %s .. %s  sha256 %s" % (out, len(a["dates"]), a["dates"][0], a["dates"][-1], sha))
    return 0 if len(a["dates"]) == len(spy) else 1


if __name__ == "__main__":
    sys.path.insert(0, SHARED)
    sys.exit(build())
