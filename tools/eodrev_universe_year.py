"""PICK6 #511: make next year's name list (top 100 stocks by the year's median daily dollar volume).

The tested strategy uses one list per calendar year, made from the year before (rule of
C:/EdgeLog/_anatomy_cache/opus_hunt1109/s23_universe.py): raw close x volume, median over the year's days;
at least 200 days; median raw close at least $10; the 100 largest. The lists 2017 .. 2026 are pinned in
tools/data/eodrev_universe_pit100.json (byte-equal to the research file, never written here). Later years go
to tools/data/eodrev_universe_live.json, which only api/eodrev_live.py reads.

  python tools/eodrev_universe_year.py --year 2027            shows the list, writes nothing
  python tools/eodrev_universe_year.py --year 2027 --write    writes the live file and the new exchanges

Before anything else it rebuilds the newest pinned list from the same data and stops if one name differs.
Stored daily bars end 2026-12-03; the --top-up largest names get the missing days from Alpaca (data only).
A list made before the last session of the year is marked "provisional": run it again after that close.
"""
import argparse
import datetime as dt
import json
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
CACHE = r"C:/EdgeLog/alpaca_cache"
STORED = (CACHE + "/siporb/daily_raw.parquet", CACHE + "/siporb_fwd_20261204/daily_raw.parquet")
ASSETS = CACHE + "/siporb/assets.csv"
PINNED = os.path.join(ROOT, "tools", "data", "eodrev_universe_pit100.json")
LIVE = os.path.join(ROOT, "tools", "data", "eodrev_universe_live.json")
EXCHANGES = os.path.join(ROOT, "tools", "data", "eodrev_exchanges.json")
N, MIN_DAYS, MIN_PX = 100, 200, 10.0


def rank_year(bars, year, asof=None, n=N):
    """bars: symbol / date / c (raw close) / v. -> frame of the n largest, biggest first (index = symbol)."""
    x = bars[bars["date"].dt.year == int(year)]
    if asof is not None:
        x = x[x["date"] <= pd.Timestamp(asof)]
    x = x.assign(dv=x["c"] * x["v"])
    g = x.groupby("symbol").agg(dv=("dv", "median"), n=("dv", "size"), px=("c", "median"))
    return g[(g["n"] >= MIN_DAYS) & (g["px"] >= MIN_PX)].nlargest(n, "dv")


def stored_bars(first_year):
    t0 = pd.Timestamp("%d-01-01" % first_year)
    out = [pd.read_parquet(p, columns=["symbol", "date", "c", "v"], filters=[("date", ">=", t0)]) for p in STORED]
    x = pd.concat(out, ignore_index=True)
    x["date"] = pd.to_datetime(x["date"])
    return x.drop_duplicates(["symbol", "date"], keep="last")


def top_up(bars, symbols, last_day):
    """Add the sessions after the stored data, up to last_day (complete sessions only)."""
    from api import eodrev_live as L
    first = bars["date"].max() + pd.Timedelta(days=1)
    if first > pd.Timestamp(last_day):
        return bars
    end = pd.Timestamp(last_day) + pd.Timedelta(days=1)
    got = L.fetch_bars(list(symbols), "1Day", first.strftime("%Y-%m-%dT00:00:00Z"), end.strftime("%Y-%m-%dT00:00:00Z"),
                       adjustment="raw")
    rows = [pd.DataFrame({"symbol": s, "date": pd.to_datetime(d["t"], utc=True).dt.tz_convert("America/New_York").dt.normalize()
                          .dt.tz_localize(None), "c": d["c"], "v": d["v"]}) for s, d in got.items() if len(d)]
    if not rows:
        raise SystemExit("Alpaca returned no bars for %s .. %s" % (first.date(), last_day))
    new = pd.concat(rows, ignore_index=True)
    return pd.concat([bars, new[new["date"] <= pd.Timestamp(last_day)]], ignore_index=True)


def lacking(bars, symbols, had, last):
    """{name: sessions missing} over the topped-up stretch (after `had`, up to `last`)."""
    from api import market_calendar as M
    days = [d for d in pd.date_range(had + pd.Timedelta(days=1), last) if M.is_session(d.date().isoformat())]
    got = bars[bars["date"] > had].groupby("symbol")["date"].agg(set).to_dict()
    n = {s: sum(d not in got.get(s, ()) for d in days) for s in symbols}
    return {s: k for s, k in n.items() if k}


def last_complete_session(now=None):
    from api import market_calendar as M
    from zoneinfo import ZoneInfo
    now = now or dt.datetime.now(ZoneInfo("America/New_York"))
    d = now.date() if now.hour >= 20 else now.date() - dt.timedelta(days=1)   # a daily bar is final after 20:00
    while not M.is_session(d.isoformat()):
        d -= dt.timedelta(days=1)
    return d


def last_session_of(year):
    from api import market_calendar as M
    d = dt.date(int(year), 12, 31)
    while not M.is_session(d.isoformat()):
        d -= dt.timedelta(days=1)
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--top-up", type=int, default=250)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--allow-gaps", default="", help="comma list of names that may lack a session (checked by hand)")
    a = ap.parse_args(argv)
    pinned = json.load(open(PINNED, encoding="utf-8"))
    if str(a.year) in pinned:
        raise SystemExit("%d is a pinned research list" % a.year)
    base = max(int(y) for y in pinned)
    src = a.year - 1
    bars = stored_bars(min(base - 1, src))
    if list(rank_year(bars, base - 1).index) != pinned[str(base)]:
        raise SystemExit("STOP: this data and rule do not give the pinned %d list back" % base)
    print("check: the pinned %d list comes back name for name" % base)
    last = min(last_complete_session(), last_session_of(src))
    if not len(bars[bars["date"].dt.year == src]):
        raise SystemExit("STOP: no stored daily bars of %d - pull the year first and add the file to STORED" % src)
    cand, had = rank_year(bars, src, n=a.top_up).index, bars["date"].max()
    bars = top_up(bars, cand, last)
    gaps = lacking(bars, cand, had, last)
    if gaps:
        print("names without every session since %s: %s" % (had.date(), gaps))
        if a.write and set(gaps) - set(a.allow_gaps.split(",")):
            raise SystemExit("STOP, nothing written: these would be ranked on other days than the rest. "
                             "Check each (renamed? delisted?), then --allow-gaps A,B")
    top = rank_year(bars, src, asof=last, n=N + 5)
    names = list(top.index[:N])
    final = last == last_session_of(src)
    old = pinned[str(base)] if a.year == base + 1 else None
    print("list %d from %d, data to %s, %s" % (a.year, src, last, "FINAL" if final else "PROVISIONAL (year not over)"))
    if old:
        print("in: ", " ".join(sorted(set(names) - set(old))), "\nout:", " ".join(sorted(set(old) - set(names))))
    print("the edge (rank, name, $m a day):", ", ".join("%d %s %.0f" % (i + 1, s, r.dv / 1e6)
                                                         for i, (s, r) in enumerate(top.iterrows()) if i >= N - 5))
    ex = json.load(open(EXCHANGES, encoding="utf-8"))
    assets = pd.read_csv(ASSETS).set_index("symbol")["exchange"]
    assets = assets[~assets.index.duplicated()]
    new_ex = {s: str(assets[s]) for s in names if s not in ex and s in assets.index}
    no_ex = [s for s in names if s not in ex and s not in new_ex]
    print("new exchange entries:", new_ex, "| without one:", no_ex)
    if not a.write:
        return 0
    try:
        live = json.load(open(LIVE, encoding="utf-8"))
    except FileNotFoundError:
        live = {}
    live[str(a.year)] = names
    live["_made"] = dict(live.get("_made") or {}, **{str(a.year): {"data_to": str(last), "final": final}})
    for path, doc in ((LIVE, live), (EXCHANGES, dict(sorted({**ex, **new_ex}.items())))):
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=0)                 # one entry a line, as the exchange file has it
    print("written:", LIVE, "and", EXCHANGES)
    return 0


if __name__ == "__main__":
    sys.exit(main())
