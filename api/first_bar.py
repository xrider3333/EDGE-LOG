"""FIRST BAR OF THE DAY (board 460, part A point 19): which source each session's 09:30 bar came from.

Yahoo's first 5-minute bar carries the whole pre-market volume (04:00 to 09:30), about twice Webull's
figure or more, and ORB's volume rule divides by a 20-session average that holds every session's
first bar. The bar cache has no source column, so the signal program writes one small file beside
it, first_bar_source.json, with every good 5m write of the cache:

    {"sessions": the last KEEP session dates in the cache, "src": {date: [source, volume]},
     "yahoo_day": the last date whose own 09:30 bar came from Yahoo first}

It records only; the paper program reads nothing here. The real-money copy (api/live_copy.py) opens
no ORB trade unless today's bar and the 20 before it are all marked Webull (why_not). No mark, an
unreadable file, a bar changed since its mark = not known = no entry.

START: `python -m api.first_bar --seed 2026-12-02 2026-12-31` (outside the session, once) marks
days checked by hand against a second source; a bar whose prices have Yahoo's long decimals is
never marked."""
import datetime as _dt
import json
import os
import time
from zoneinfo import ZoneInfo

FILE = "first_bar_source.json"
BEFORE = 20                      # ORB_3_6's V-PACE look-back in sessions
KEEP = BEFORE + 5
TAIL = KEEP * 78 + 78
GOOD = "webull"
SLOW_S = 0.1
NY = ZoneInfo("America/New_York")
READY_AT = "09:37"               # the 09:30 bar closes 09:35 and is in the cache some seconds later


def path_in(ohlc_dir):
    return os.path.join(ohlc_dir, FILE)


def read(ohlc_dir):
    try:
        with open(path_in(ohlc_dir), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get("src"), dict) else {}
    except (OSError, ValueError):
        return {}


def _firsts(frame):
    """[(date, 09:30 volume or None)] of `frame`'s last sessions, oldest first. None = that session
    has no 09:30 bar. The cache holds regular hours only, so a session's UTC date is its own date.
    Plain numbers, no pandas dates: this runs in the signal program at every fetch."""
    if frame is None or not len(frame):
        return []
    bars = {}
    for t, v in zip(frame["time"].to_numpy()[-TAIL:].tolist(), frame["volume"].to_numpy()[-TAIL:].tolist()):
        bars[int(t)] = float(v)
    out = []
    for n in sorted({t // 86400 for t in bars}):
        day = _dt.date(1970, 1, 1) + _dt.timedelta(days=n)
        first = _dt.datetime(day.year, day.month, day.day, 9, 30, tzinfo=NY)
        out.append((day.isoformat(), bars.get(int(first.timestamp()))))
    return out


def _write(ohlc_dir, rec):
    """One try, no wait: this runs in the signal program, and the next fetch writes it again."""
    tmp = path_in(ohlc_dir) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rec, f)
    os.replace(tmp, path_in(ohlc_dir))


def record(fresh, merged, source, ohlc_dir, log=print):
    """After a good 5m cache write: `fresh` = the rows this fetch really brought in. Never raises,
    never waits; the log says so when it took longer than SLOW_S."""
    t0 = time.perf_counter()
    try:
        old = read(ohlc_dir)
        src, yahoo_day = dict(old.get("src") or {}), old.get("yahoo_day")
        now = _firsts(merged)
        for day, vol in _firsts(fresh):
            if vol is not None:
                src[day] = [source, vol]
                if source != GOOD:
                    yahoo_day = max(day, yahoo_day or day)
        days = [d for d, _v in now][-KEEP:]
        rec = {"sessions": days, "src": {d: src[d] for d in days if d in src}, "yahoo_day": yahoo_day}
        for d, v in now:                         # changed by another writer since its mark
            if d in rec["src"] and rec["src"][d][1] != v:
                del rec["src"][d]
        if rec != old:
            _write(ohlc_dir, rec)
    except Exception as e:
        log(f"[cloud-signal] first bar source not recorded ({type(e).__name__}: {e})")
    took = time.perf_counter() - t0
    if took > SLOW_S:
        log(f"[cloud-signal] first bar source took {took * 1000:.0f} ms")


def why_not(ohlc_dir, nowdt):
    """None when today's 09:30 bar and the BEFORE sessions before it are all Webull's, else why."""
    today = nowdt.strftime("%Y-%m-%d")
    rec = read(ohlc_dir)
    days = [d for d in rec.get("sessions") or [] if d <= today]
    if not days or days[-1] != today:
        return "the source of today's first bar is not known"
    if rec.get("yahoo_day") == today:
        return "today's first bar came from Yahoo first (its volume is too large)"
    if len(days) < BEFORE + 1:
        return f"only {len(days) - 1} of the {BEFORE} days before are known"
    bad = [d for d in days[-BEFORE - 1:] if (rec["src"].get(d) or [None])[0] != GOOD]
    if bad:
        return f"the first bar of {bad[-1]} did not come from Webull or is not known ({len(bad)} day(s))"
    return None


def seed(ohlc_dir, first, last, log=print):
    """Mark the unmarked sessions first..last as Webull's: checked by hand against a second source."""
    import csv
    import pandas as pd
    path = os.path.join(ohlc_dir, "QQQ_5m.csv")
    frame = pd.read_csv(path)
    with open(path, encoding="utf-8", newline="") as f:
        raw = {str(int(float(r["time"]))): r for r in csv.DictReader(f)}
    long_form = set()
    for t, r in raw.items():
        if any(len(r[k].partition(".")[2]) > 4 for k in ("open", "high", "low", "close")):
            ts = pd.Timestamp(int(t), unit="s", tz="UTC").tz_convert("America/New_York")
            if ts.strftime("%H:%M") == "09:30":
                long_form.add(ts.strftime("%Y-%m-%d"))
    rec, now = read(ohlc_dir), _firsts(frame)
    src, done = dict(rec.get("src") or {}), []
    for d, v in now:
        if first <= d <= last and v is not None and d not in src and d not in long_form:
            src[d] = [GOOD, v]
            done.append(d)
    days = [d for d, _v in now][-KEEP:]
    _write(ohlc_dir, {"sessions": days, "src": {d: src[d] for d in days if d in src},
                      "yahoo_day": rec.get("yahoo_day")})
    log(f"marked {len(done)} day(s): {', '.join(done)}; not marked (Yahoo form): {sorted(long_form & set(days))}")
    return done


if __name__ == "__main__":
    import argparse
    from api import cloud_signal as cs
    p = argparse.ArgumentParser()
    p.add_argument("--seed", nargs=2, metavar=("FIRST", "LAST"), required=True)
    a = p.parse_args()
    seed(cs.DEFAULT_PATHS["ohlc_dir"], *a.seed)
