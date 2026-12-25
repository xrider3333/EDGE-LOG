#!/usr/bin/env python3
"""
tools/repair_10s_from_replay.py -- rebuild the 10-second order-flow holes from a Tick Replay sidecar.

WHY
---
The PC is switched off / put to sleep every night on purpose. While it is down nothing is captured,
and when NinjaTrader wakes it back-fills the missed 10-second bars from bar history: OHLCV is right
but there are NO ticks, so EdgeLogOHLCExport writes those bars as rt=3 ("live but no ticks") with
delta = buy = sell = 0. A zero there is UNKNOWN, not a quiet bar. The same hole exists as rt=0 rows
with no flow (a history pass with Tick Replay off), and as bars missing from the file altogether.

When the hosting chart is reloaded with TICK REPLAY on, the indicator (v2.1, staged in
C:\\EdgeLog\\_nt_staging\\EdgeLogOHLCExport.repair.cs) also writes a SIDECAR,
C:\\EdgeLog\\ohlc\\replay\\<ROOT>_10s_replay.csv: the same 11 columns, rt = 4 meaning "rebuilt from
tick replay", classified by the very same code as live bars. This tool merges that sidecar into the
live capture file C:\\EdgeLog\\ohlc\\<ROOT>_10s.csv.

MERGE RULES (per sidecar bar; `time` is the bar END in unix seconds, UTC)
------------------------------------------------------------------------
* The bar is in the master AND the master row is rt=3, or carries no flow (buy_vol + sell_vol = 0),
  AND the sidecar row has ticks (tick_count > 0 and buy_vol + sell_vol > 0)
      -> delta / buy_vol / sell_vol / tick_count come from the sidecar, rt becomes 4.
         OHLCV is replaced ONLY when the master volume is 0 (otherwise the master's bar stays).
* The bar is NOT in the master -> INSERTED in time order (rt 4; or rt 3 when the bar traded but the
  replay saw no tick, because that delta is unknown and must stay flagged INVALID downstream).
* The bar is in the master with a buy/sell split that is NOT its volume (more than 2 % off), it is from ADDS_UP_SINCE on,
  its rt is not 4, and the sidecar's split comes closer to the master's volume and within 10 % of it (the bar at the
  edge of a request is only partly there)
      -> as above. The recorder's backup line counts every trade twice (rows of 1 October 2026 on).
* Any other master row that already carries buy/sell is NEVER touched, whatever its rt (0, 1, 2 or 4).
* No row is ever deleted. A result with fewer rows than the input is refused (exit 2).
* A sidecar bar whose close is far from the master's close is skipped (wrong contract / time zone).

SAFETY
------
* Untouched rows stay byte-for-byte identical (the file is edited as bytes, not re-formatted).
* A dated backup of the file is written first (<ohlc>\\_backups\\<name>.pre-repair-YYYYMMDD-HHMMSS).
* Write = temp file in the same folder -> flush + fsync -> read back and count -> os.replace.
* CONCURRENCY. The indicator appends a row to the live file every 10 s (File.AppendAllText, which holds
  the file only for the instant of the write) and does not honour a lock file we could create - it is a
  compiled NinjaTrader DLL we do not touch. So the tool does optimistic concurrency instead:
    1. read the file, merge, write the temp file;
    2. just before the replace re-read the live file; if it only GREW (rows were appended meanwhile) the
       appended bytes are carried over to the merged result and the check repeats; if it changed in any
       other way the whole merge starts again from a fresh read;
    3. immediately before os.replace a hard link to the live file is taken (NTFS). os.replace unlinks the
       live NAME, but the hard link keeps the old data, and an append that landed in the last
       microseconds went to that old data. After the replace the link is compared with what we merged
       and any such row is re-inserted into the new file (in time order) by one more merge pass.
  os.replace fails with a sharing violation while another process holds the file open (the indicator
  mid-append, the 15-minute import task mid-read); the tool then waits and starts over.
* --dry-run reads everything, prints the full summary, writes NOTHING (no backup either).

USAGE
-----
  python tools/repair_10s_from_replay.py                  # NQ and ES from C:\\EdgeLog\\ohlc
  python tools/repair_10s_from_replay.py --dry-run
  python tools/repair_10s_from_replay.py --sym NQ --ohlc-dir D:\\copy --dry-run
  python tools/repair_10s_from_replay.py --master X.csv --sidecar Y.csv

Exit codes: 0 done (or nothing to do), 2 refused (a safety rule tripped), 3 bad / missing input, 4 the answer is from
another hour (nothing written; asking again does not help).
Stdlib only.
"""
import argparse
import bisect
import contextlib
import datetime as dt
import glob
import json
import os
import subprocess
import sys
import time

DEFAULT_OHLC_DIR = r"C:\EdgeLog\ohlc"
DEFAULT_SYMS = ("NQ", "ES")
PERIOD = "10s"
HEADER = "time,open,high,low,close,volume,delta,buy_vol,sell_vol,tick_count,rt"
NCOL = 11
RT_NO_TICKS = 3
RT_REPLAY = 4
DEFAULT_MAX_PRICE_DIFF_PCT = 0.05     # a replay bar's close may differ from the master's by this many percent
DEFAULT_MAX_INSERT = 60000            # ~7 sessions of 10 s bars; more than this is not a normal replay window
KEEP_BACKUPS = 7

# Test hooks (never set in production): called while the file is "between" two of our steps.
_hook_before_final_check = None       # after the temp file is written, before the re-read check
_hook_before_replace = None           # after the last check, right before os.replace


class Refused(Exception):
    """A safety rule tripped: nothing was written."""


class OtherHour(Refused):
    """The answer's bars are not ours: another contract, or one hour off. NinjaTrader keeps the night of 20 December 2026
    one hour early (the PC's time zone jumped on the 21st) and says the same on every request."""


class BadInput(Exception):
    """A missing or unreadable input file."""


# ---------------------------------------------------------------------------------------------
# time helpers
# ---------------------------------------------------------------------------------------------
def _et_str(t):
    """Unix seconds -> 'YYYY-MM-DD HH:MM:SS ET' (US Eastern, DST-aware)."""
    if t is None:
        return "-"
    try:
        from zoneinfo import ZoneInfo
        d = dt.datetime.fromtimestamp(int(t), ZoneInfo("America/New_York"))
    except Exception:                                   # no tzdata on this box -> pandas knows the zone
        import pandas as pd
        d = pd.Timestamp(int(t), unit="s", tz="UTC").tz_convert("US/Eastern")
    return d.strftime("%Y-%m-%d %H:%M:%S") + " ET"


# ---------------------------------------------------------------------------------------------
# parsing
# ---------------------------------------------------------------------------------------------
def _parse(line):
    """bytes line (no terminator) -> dict of the numeric fields, or None when malformed."""
    f = line.strip().split(b",")
    if len(f) != NCOL:
        return None
    try:
        return {"t": int(f[0]), "o": float(f[1]), "h": float(f[2]), "l": float(f[3]), "c": float(f[4]),
                "v": float(f[5]), "delta": float(f[6]), "buy": float(f[7]), "sell": float(f[8]),
                "ticks": int(float(f[9])), "rt": int(float(f[10])), "f": f}
    except ValueError:
        return None


def _split_lines(raw):
    """bytes -> (header_line, [data lines without terminators], eol, ends_with_newline)."""
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    ends = raw.endswith(b"\n")
    lines = raw.split(b"\n")
    if ends:
        lines.pop()                                      # the empty piece after the final newline
    lines = [x[:-1] if x.endswith(b"\r") else x for x in lines]
    if not lines:
        return b"", [], eol, ends
    return lines[0], lines[1:], eol, ends


def read_sidecar(path):
    """Sidecar -> ({time: parsed row}, malformed-row count). Later rows win on a repeated time."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as e:
        raise BadInput(f"cannot read sidecar {path}: {e}")
    head, rows, _eol, _ends = _split_lines(raw)
    if head.decode("utf-8", "replace").strip().lstrip("\ufeff") != HEADER:
        raise BadInput(f"sidecar {path}: unexpected header {head[:80]!r}")
    out, bad = {}, 0
    for ln in rows:
        if not ln.strip():
            continue
        p = _parse(ln)
        if p is None:
            bad += 1
            continue
        out[p["t"]] = p
    return out, bad


# ---------------------------------------------------------------------------------------------
# the merge (pure: bytes in, bytes out)
# ---------------------------------------------------------------------------------------------
def _fmt(x):
    """Number back to text the way the indicator formats it ('0.###' style: no trailing zeros)."""
    if float(x) == int(x):
        return str(int(x))
    return ("%.3f" % x).rstrip("0").rstrip(".")


def _needs_flow(p):
    return p["rt"] == RT_NO_TICKS or (p["buy"] + p["sell"]) == 0


# 2026-12-27 18:00 New York. Older rows that do not add up stay as they are until the owner has said yes to the past.
ADDS_UP_SINCE = 1798412400
ADDS_UP_TOL = 0.02
RECOUNT_TOL = 0.10            # 99.3 % of the 778,000 rows NinjaTrader rebuilt so far are inside it


def miscounted(t, vol, flow, rt):
    """A live row whose buy + sell is not its volume. rt 4 came from NinjaTrader's own trades: there is nothing better."""
    return t >= ADDS_UP_SINCE and rt != RT_REPLAY and vol > 0 and flow > 0 and abs(flow - vol) > ADDS_UP_TOL * vol


def _recount(p, s):
    v, old, new = p["v"], p["buy"] + p["sell"], s["buy"] + s["sell"]
    return miscounted(p["t"], v, old, p["rt"]) and abs(new - v) < abs(old - v) and abs(new - v) <= RECOUNT_TOL * v


HOUR_MIN_BARS, HOUR_MIN_SHARE = 10, 0.6


def _twice(sidecar):
    """The first hour this answer holds twice, one hour apart, or None. That is what one hour early looks like where it goes
    back to right, and it shows without a row of ours. Same volume an hour later, share of an hour's bars: 1.00 in the three
    real answers that do it, 0.10 at most in 227 others (June to December 2026)."""
    n, same = {}, {}
    for t, b in sidecar.items():
        later = sidecar.get(t + 3600)
        if later and b["v"] > 0:
            h = (t - 1) // 3600
            n[h] = n.get(h, 0) + 1
            same[h] = same.get(h, 0) + (b["v"] == later["v"])
    return min((h for h in n if n[h] >= 3 * HOUR_MIN_BARS and same[h] >= HOUR_MIN_SHARE * n[h]), default=None)


def check_hour(parsed, sidecar):
    """(sidecar without the hours that are not ours, the hours not to ask for again, words). An answer one hour off, or of
    the other contract, passes every rule for a single row on 3 to 4 % of the bars by chance, and where nothing traded with us
    its bars were added: 87 NQ rows up to 144 points off (20 December 2026), 500 of the old contract (11 December).
    All 407 answers from June to 24 December 2026, hours of 10 shared bars and more: 3,032 right ones had our volume on 82 to
    100 % of the bars, 160 wrong ones on 0 to 42 %. With a wrong hour in the answer, or an hour in it twice, only the hours
    are taken that proved right on half of their bars or more. Without one hour to judge by, nothing is added. Raises
    OtherHour when no hour is right."""
    ours, hours = set(), {}
    for p in parsed:
        if p is None:
            continue
        ours.add(p["t"])
        if p["v"] > 0 and p["t"] in sidecar:
            h = hours.setdefault((p["t"] - 1) // 3600, [0, 0])
            h[0] += 1
            h[1] += abs(sidecar[p["t"]]["v"] - p["v"]) <= RECOUNT_TOL * p["v"]
    judged = {h: k >= HOUR_MIN_SHARE * n for h, (n, k) in hours.items() if n >= HOUR_MIN_BARS}
    if not judged:
        return {t: b for t, b in sidecar.items() if t in ours}, [], ""
    twice, bars = _twice(sidecar), {}
    for t in sidecar:
        bars[(t - 1) // 3600] = bars.get((t - 1) // 3600, 0) + 1
    good = {h for h, ok in judged.items() if ok and 2 * hours[h][0] >= bars[h]}
    out = sorted(set(bars) - good)
    if all(judged.values()) and (twice is None or not out):
        return sidecar, [], ""
    kept = {t: b for t, b in sidecar.items() if (t - 1) // 3600 in good}
    wrong = [h for h, ok in judged.items() if not ok]
    bad = wrong + [h for h in out if twice is not None and h <= twice] or out
    again = [h for h in out if min(bad) <= h <= max(bad)]             # an hour outside of them may be right: nobody judged it
    why = (f"in the hour from {_et_str(min(wrong) * 3600)} only {hours[min(wrong)][1]} of {hours[min(wrong)][0]} shared bars have "
           "our volume (another hour or another contract)" if wrong else
           f"it holds the hour from {_et_str(twice * 3600)} twice, so a part of it is one hour early")
    words = f"{len(out)} of {len(bars)} hours left out, {why}"
    if not kept:
        e = OtherHour(words)
        e.hours = again
        raise e
    return kept, again, words


def beside_other_prices(parsed, sidecar, max_pct):
    """-> f(t): is this bar of the answer, missing with us, beside bars that trade at another price with us? The hour in which
    the recorder starts on the new contract holds both: rows rebuilt on the old one (they carry the hour) and live rows of the
    new one, 1 % away. On 11 December 2026 the bars missing between the live rows went in 270 points off. Asked are the three
    nearest bars on each side that traded with us and are in the answer too: most of them have to agree, on both sides."""
    near = [(p["t"], abs(p["c"] - sidecar[p["t"]]["c"]) <= max(abs(p["c"]), 1.0) * max_pct / 100.0)
            for p in parsed if p is not None and p["v"] > 0 and p["t"] in sidecar]
    times = [t for t, _ in near]

    def other(t):
        i = bisect.bisect_left(times, t)
        return any(side and 2 * sum(ok for _, ok in side) <= len(side) for side in (near[max(0, i - 3):i], near[i:i + 3]))
    return other


REFUSED_FILE = "refused_hours.json"       # in <ohlc-dir>/replay: {"told": ["NQ 2026-12-21", ...], "hours": {"NQ": [epoch hour, ...]}}


def refused_hours(ohlc_dir):
    try:
        with open(os.path.join(ohlc_dir, "replay", REFUSED_FILE), encoding="utf-8") as f:
            d = json.load(f)
        return {"told": [x for x in d["told"] if isinstance(x, str)],
                "hours": {k: [h for h in v if isinstance(h, int)] for k, v in d["hours"].items() if isinstance(v, list)}}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"told": [], "hours": {}}


def note_refused(sym, hours, words, ohlc_dir, post=None, remember=True):
    """Keep the refused hours, so that nobody asks for them again (NinjaTrader gives the same again), and put one line in
    MANAGER's inbox for each market and session day. True when the inbox has it, now or since an earlier run.
    remember=False for the reload of a chart: it may hold the old contract where a request for the new one is still right."""
    p = os.path.join(ohlc_dir, "replay", REFUSED_FILE)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    day = lambda h: _et_str(h * 3600 + 6 * 3600)[:10]                          # 18:00 starts the next session day
    try:
        with one_writer(p):
            d = refused_hours(ohlc_dir)
            had = json.dumps(d)
            new = sorted({f"{sym} {day(h)}" for h in hours} - set(d["told"]))
            if remember:
                d["hours"][sym] = sorted(set(d["hours"].get(sym, [])) | set(hours))
            ok = True
            if new:
                try:
                    ok = not (post or subprocess.run)(
                        [sys.executable, os.path.join(root, "tools", "chat_inbox.py"), "post", "MANAGER", "--from", "repair_10s",
                         f"10-second bars {', '.join(new)}: NinjaTrader's answer REFUSED. {words}. Those hours stay exactly as "
                         "they are in our file. No action needed."],
                        cwd=root, timeout=60, capture_output=True).returncode
                except Exception:
                    ok = False
                d["told"] += new if ok else []
            if json.dumps(d) != had:
                with open(p + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(d, f)
                os.replace(p + ".tmp", p)
            return ok
    except (OSError, Refused):
        return False


LOCK_WAIT_SEC = 120


@contextlib.contextmanager
def one_writer(path, wait=LOCK_WAIT_SEC, sleep=time.sleep):
    """One repair of this file at a time, over all processes. Without it the later of two merges wrote its own older copy
    over the rows of the first. An OS lock: Windows drops it when its holder ends, however it ends."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.append(here)
    from push_lock import _lock_fd, _unlock_fd
    fd = os.open(path + ".repair.lock", os.O_RDWR | os.O_CREAT)
    try:
        end = time.monotonic() + wait
        while True:
            try:
                _lock_fd(fd)
                break
            except OSError:
                if time.monotonic() >= end:
                    raise Refused(f"another repair of this file is still running after {wait} s - left for the next run")
                sleep(0.5)
        try:
            yield
        finally:
            _unlock_fd(fd)
    finally:
        os.close(fd)


def _has_ticks(p):
    return p["ticks"] > 0 and (p["buy"] + p["sell"]) > 0


def merge_bytes(raw, sidecar, max_price_diff_pct=DEFAULT_MAX_PRICE_DIFF_PCT, max_insert=DEFAULT_MAX_INSERT,
                extra_lines=None):
    """Merge `sidecar` ({time: row}) into the master bytes `raw`. Returns (new_bytes, stats).

    `extra_lines` ({time: exact line bytes}) are master rows to re-insert if (and only if) their time is
    absent - the heal pass for a row an indicator append lost to a replace race.
    """
    head, rows, eol, ends = _split_lines(raw)
    if not head:
        raise BadInput("master file is empty (no header)")
    if head.decode("utf-8", "replace").strip().lstrip("\ufeff") != HEADER:
        raise BadInput(f"master: unexpected header {head[:80]!r}")

    parsed = [(_parse(ln) if ln.strip() else None) for ln in rows]
    times = [p["t"] for p in parsed if p is not None]
    if any(b < a for a, b in zip(times, times[1:])):
        raise Refused("master is not sorted by time - fix it first (inserting into it would be a guess)")
    present = set(times)
    whole = len(sidecar)
    other_price = beside_other_prices(parsed, sidecar, max_price_diff_pct)
    sidecar, refused, words = check_hour(parsed, sidecar)

    st = {"master_rows": sum(1 for ln in rows if ln.strip()), "sidecar_bars": len(sidecar),
          "repaired": 0, "recounted": 0, "inserted": 0, "inserted_unknown_flow": 0, "skip_no_ticks": 0,
          "skip_price": 0, "skip_has_flow": 0, "still_off": 0, "repaired_times": [], "inserted_times": [],
          "vol_sum": 0.0, "flow_sum": 0.0, "reach": min(sidecar) if sidecar else None,
          "sidecar_last": max(sidecar) if sidecar else None, "healed": 0, "refused": refused, "refused_words": words,
          "left_out": 0 if refused else whole - len(sidecar), "other_price": 0}

    out = [None] * len(rows)
    for i, (ln, p) in enumerate(zip(rows, parsed)):
        out[i] = ln
        if p is None:
            continue
        s = sidecar.get(p["t"])
        if s is None:
            continue
        recount = _recount(p, s)
        if not recount and not _needs_flow(p):
            st["still_off" if miscounted(p["t"], p["v"], p["buy"] + p["sell"], p["rt"]) else "skip_has_flow"] += 1
            continue
        if not _has_ticks(s):
            st["skip_no_ticks"] += 1
            continue
        ref = max(abs(p["c"]), 1.0)
        if abs(p["c"] - s["c"]) > ref * max_price_diff_pct / 100.0:
            st["skip_price"] += 1
            continue
        f = list(p["f"])
        if p["v"] == 0:                                     # master bar had no volume: take the replayed bar whole
            f[1:6] = s["f"][1:6]
            vol = s["v"]
        else:
            vol = p["v"]
        f[6] = s["f"][6]
        f[7] = s["f"][7]
        f[8] = s["f"][8]
        f[9] = s["f"][9]
        f[10] = str(RT_REPLAY).encode()
        out[i] = b",".join(f)
        st["repaired"] += 1
        st["recounted"] += recount
        st["repaired_times"].append(p["t"])
        st["vol_sum"] += vol
        st["flow_sum"] += s["buy"] + s["sell"]

    # bars the master does not have
    new_rows = []
    for t in sorted(sidecar):
        if t in present:
            continue
        if other_price(t):
            st["other_price"] += 1
            continue
        s = sidecar[t]
        if _has_ticks(s) or s["v"] == 0:
            rt = RT_REPLAY
        else:
            rt = RT_NO_TICKS                                  # it traded, the replay saw no tick: unknown, keep it flagged
            st["inserted_unknown_flow"] += 1
        f = list(s["f"])
        f[10] = str(rt).encode()
        new_rows.append((t, b",".join(f)))
        st["inserted_times"].append(t)
    if extra_lines:
        for t, ln in extra_lines.items():
            if t not in present and t not in sidecar:
                new_rows.append((t, ln))
                st["healed"] += 1
        new_rows.sort(key=lambda x: x[0])
    st["inserted"] = len(st["inserted_times"])
    shared = {}
    for t in sidecar:
        shared[(t - 1) // 3600] = shared.get((t - 1) // 3600, 0) + (t in present)
    st["inserted_unproven"] = sum(shared[(t - 1) // 3600] < HOUR_MIN_BARS for t in st["inserted_times"])
    if st["inserted"] > max_insert:
        raise Refused(f"{st['inserted']:,} bars would be inserted (limit {max_insert:,}) - not a normal replay window; "
                      f"raise --max-insert only if you mean it")

    merged = []
    j = 0
    for ln, p in zip(out, parsed):
        if p is not None:
            while j < len(new_rows) and new_rows[j][0] < p["t"]:
                merged.append(new_rows[j][1])
                j += 1
        merged.append(ln)
    merged.extend(x[1] for x in new_rows[j:])

    if sum(1 for ln in merged if ln.strip()) < st["master_rows"]:
        raise Refused("internal check: the merged file has fewer rows than the input - refusing to write")
    new = eol.join([head] + merged) + (eol if ends else b"")    # a missing final newline stays missing
    return new, st


# ---------------------------------------------------------------------------------------------
# the atomic, race-aware file update
# ---------------------------------------------------------------------------------------------
def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _count_rows(b):
    _h, rows, _e, _n = _split_lines(b)
    return sum(1 for ln in rows if ln.strip())


def _write_tmp(tmp, data):
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    if _count_rows(_read(tmp)) != _count_rows(data):         # read back and count
        raise Refused("temp file did not read back with the same row count - nothing replaced")


def _backup(path, raw, backup_dir):
    os.makedirs(backup_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bak = os.path.join(backup_dir, os.path.basename(path) + ".pre-repair-" + stamp)
    n = 1
    while os.path.exists(bak):
        n += 1
        bak = os.path.join(backup_dir, os.path.basename(path) + ".pre-repair-" + stamp + f"-{n}")
    with open(bak, "wb") as fh:
        fh.write(raw)
        fh.flush()
        os.fsync(fh.fileno())
    old = sorted(glob.glob(os.path.join(backup_dir, os.path.basename(path) + ".pre-repair-*")))
    first = {}                                               # and the first of each of the last three days: the way back
    for p in old:
        first.setdefault(p.rsplit(".pre-repair-", 1)[1][:8], p)
    keep = {bak} | set(old[-KEEP_BACKUPS:]) | {first[d] for d in sorted(first)[-3:]}
    for stale in [p for p in old if p not in keep]:
        try:
            os.remove(stale)
        except OSError:
            pass
    return bak


def _extra_tail_ok(raw, cur):
    """True when `cur` is `raw` plus whole appended lines only."""
    return len(cur) > len(raw) and cur.startswith(raw) and cur.endswith(b"\n") and (
        raw == b"" or raw.endswith(b"\n"))


def update_file(path, sidecar, backup_dir=None, dry_run=False, *a, **kw):
    """_update_file, one process at a time."""
    with contextlib.nullcontext() if dry_run else one_writer(path):
        return _update_file(path, sidecar, backup_dir, dry_run, *a, **kw)


def _update_file(path, sidecar, backup_dir=None, dry_run=False, max_price_diff_pct=DEFAULT_MAX_PRICE_DIFF_PCT,
                 max_insert=DEFAULT_MAX_INSERT, max_attempts=8, sleep=time.sleep, merge=None):
    """Merge the sidecar into `path`. Returns the stats dict (plus 'backup' and 'wrote'). `merge`: another
    (raw bytes) -> (new bytes, stats) edit to run through the same guarded write (patch_false_bars)."""
    backup_dir = backup_dir or os.path.join(os.path.dirname(os.path.abspath(path)), "_backups")
    tmp = path + ".repair.tmp"
    bak = None
    for attempt in range(max_attempts):
        raw = _read(path)
        merged, st = merge(raw) if merge else merge_bytes(raw, sidecar, max_price_diff_pct, max_insert)
        st["wrote"] = False
        st["backup"] = None
        if dry_run or merged == raw:
            return st
        try:
            _write_tmp(tmp, merged)
            if _hook_before_final_check:
                _hook_before_final_check(path)
            # carry over rows the indicator appended while we were merging
            restart = False
            for _ in range(6):
                cur = _read(path)
                if cur == raw:
                    break
                if _extra_tail_ok(raw, cur):
                    merged = merged + cur[len(raw):]
                    raw = cur
                    _write_tmp(tmp, merged)
                    continue
                restart = True
                break
            else:
                restart = True
            if restart:
                sleep(0.2)
                continue
            if _count_rows(merged) < _count_rows(raw):
                raise Refused("result would have fewer rows than the input - nothing written")
            if bak is None:
                bak = _backup(path, raw, backup_dir)
            link = path + ".premerge"
            try:
                if os.path.exists(link):
                    os.remove(link)
                os.link(path, link)
            except OSError:
                link = None                                    # no hard links here: the carry-over loop still applies
            if _hook_before_replace:
                _hook_before_replace(path)
            try:
                os.replace(tmp, path)
            except PermissionError:
                if link:
                    _rm(link)
                sleep(0.5)
                continue
            st["wrote"] = True
            st["backup"] = bak
            if link:
                lost = _read(link)
                _rm(link)
                if len(lost) > len(raw) and lost.startswith(raw):
                    # an append landed on the old file after our last check: put those rows back
                    tail = lost[len(raw):]
                    lines = {}
                    for ln in tail.split(b"\n"):
                        ln = ln.rstrip(b"\r")
                        p = _parse(ln) if ln.strip() else None
                        if p:
                            lines[p["t"]] = ln
                    if lines:
                        # one more merge pass over the NEW file inserts them (insert-only, in time order)
                        st["healed"] = len(lines)
                        st["healed_ok"] = _heal(path, lines, max_attempts, sleep)
            return st
        finally:
            if os.path.exists(tmp):
                _rm(tmp)
    raise Refused(f"could not replace {path} after {max_attempts} attempts (file kept changing / locked) - nothing written")


def patch_false_bars(path, log, **kw):
    """Write the high / low / volume that augur_engine.false_bar.rebuild worked out into the capture file. Only a row
    that still holds the false values is touched; every other byte stays. Same guarded write as the replay merge."""
    want = {r["time"]: r for r in log}

    def edit(raw):
        head, rows, eol, ends = _split_lines(raw)
        n = 0
        for i, ln in enumerate(rows):
            r = want.get(int(ln.split(b",", 1)[0])) if ln[:1].isdigit() else None
            p = _parse(ln) if r else None
            if p and [p["h"], p["l"], p["v"]] == [float(x) for x in r["before"]]:
                f = p["f"]
                f[2], f[3], f[5] = (_fmt(x).encode() for x in r["after"])
                rows[i] = b",".join(f)
                n += 1
        return (eol.join([head] + rows) + (eol if ends else b"") if n else raw), {"patched": n}

    return update_file(path, {}, merge=edit, **kw)


def _heal(path, lines, max_attempts, sleep):
    """Insert exact master rows (time-ordered, only if absent) that a replace race lost. Returns True when done."""
    tmp = path + ".repair.tmp"
    for _ in range(max_attempts):
        raw = _read(path)
        merged, st = merge_bytes(raw, {}, extra_lines=lines)
        if merged == raw:
            return True
        _write_tmp(tmp, merged)
        cur = _read(path)
        if cur != raw:
            if _extra_tail_ok(raw, cur):
                merged = merged + cur[len(raw):]
                _write_tmp(tmp, merged)
            else:
                sleep(0.2)
                continue
        try:
            os.replace(tmp, path)
            return True
        except PermissionError:
            sleep(0.5)
        finally:
            if os.path.exists(tmp):
                _rm(tmp)
    return False


def _rm(p):
    try:
        os.remove(p)
    except OSError:
        pass


# ---------------------------------------------------------------------------------------------
# reporting + CLI
# ---------------------------------------------------------------------------------------------
def summarize(sym, st, side_bad, dry_run, sidecar_path):
    L = []
    pre = "DRY RUN  " if dry_run else ""
    L.append(f"{pre}{sym}: master {st['master_rows']:,} rows | sidecar {st['sidecar_bars']:,} bars"
             + (f" ({side_bad} malformed skipped)" if side_bad else ""))
    L.append(f"  reach (oldest sidecar bar): {_et_str(st['reach'])}   newest: {_et_str(st['sidecar_last'])}")
    L.append(f"  bars repaired: {st['repaired']:,}"
             + (f" ({st['recounted']:,} of them had a buy/sell split that was not the volume)" if st["recounted"] else "")
             + (f"   earliest {_et_str(min(st['repaired_times']))}   latest {_et_str(max(st['repaired_times']))}"
                if st["repaired_times"] else ""))
    L.append(f"  bars inserted: {st['inserted']:,}"
             + (f" ({st['inserted_unknown_flow']:,} kept as rt=3: traded, replay saw no tick)"
                if st["inserted_unknown_flow"] else "")
             + (f"   earliest {_et_str(min(st['inserted_times']))}   latest {_et_str(max(st['inserted_times']))}"
                if st["inserted_times"] else ""))
    if st["inserted_unproven"]:
        L.append(f"  {st['inserted_unproven']:,} of them in hours with nothing of ours to compare: the hours beside them were right")
    if st["other_price"]:
        L.append(f"  {st['other_price']:,} bars NOT added: our bars beside them trade at another price (another contract)")
    if st["left_out"]:
        L.append(f"  {st['left_out']:,} bars NOT added: no hour of this answer has {HOUR_MIN_BARS} bars of ours to judge it by")
    L.append(f"  left alone: {st['skip_has_flow']:,} already carry buy/sell, {st['skip_no_ticks']:,} replay bars had no ticks, "
             f"{st['skip_price']:,} price mismatch")
    if st["still_off"]:
        L.append(f"  still not the volume: {st['still_off']:,} bars, the answer does not fit them either")
    if st["refused"]:
        L.append(f"  REFUSED: {st['refused_words']}")
    if st["repaired"] and st["vol_sum"]:
        L.append(f"  repaired flow / volume: {st['flow_sum'] / st['vol_sum']:.2f} (1.00 = every contract classified)")
    if st.get("healed"):
        L.append(f"  healed: {st['healed']} row(s) an indicator append lost to the replace race were put back")
    if dry_run:
        L.append("  nothing written (dry run)")
    elif st.get("wrote"):
        L.append(f"  written. backup: {st['backup']}")
    else:
        L.append("  nothing to change - file untouched")
    return "\n".join(L)


def run_one(sym, master, sidecar_path, dry_run, backup_dir, max_pct, max_insert, out=print):
    if not os.path.exists(master):
        raise BadInput(f"master not found: {master}")
    if not os.path.exists(sidecar_path):
        raise BadInput(f"sidecar not found: {sidecar_path} - reload the chart with Tick Replay on first")
    side, bad = read_sidecar(sidecar_path)
    age_h = (time.time() - os.path.getmtime(sidecar_path)) / 3600.0
    if age_h > 36:
        out(f"  note: {sym} sidecar is {age_h:.0f} h old (merging is idempotent, but it is not from today's load)")
    st = update_file(master, side, backup_dir, dry_run, max_pct, max_insert)
    out(summarize(sym, st, bad, dry_run, sidecar_path))
    return st


def main(argv=None):
    ap = argparse.ArgumentParser(description="Merge a Tick Replay sidecar into the 10s capture files.")
    ap.add_argument("--sym", action="append", help="NQ / ES (repeatable; default both)")
    ap.add_argument("--ohlc-dir", default=DEFAULT_OHLC_DIR, help="folder holding <SYM>_10s.csv")
    ap.add_argument("--replay-dir", help="folder holding <SYM>_10s_replay.csv (default <ohlc-dir>\\replay)")
    ap.add_argument("--master", help="explicit master file (with --sidecar; overrides --sym)")
    ap.add_argument("--sidecar", help="explicit sidecar file")
    ap.add_argument("--backup-dir", help="default <ohlc-dir>\\_backups")
    ap.add_argument("--dry-run", action="store_true", help="report only; write nothing (not even a backup)")
    ap.add_argument("--max-price-diff-pct", type=float, default=DEFAULT_MAX_PRICE_DIFF_PCT)
    ap.add_argument("--max-insert", type=int, default=DEFAULT_MAX_INSERT)
    a = ap.parse_args(argv)

    jobs = []
    if a.master or a.sidecar:
        if not (a.master and a.sidecar):
            print("--master and --sidecar go together", file=sys.stderr)
            return 3
        jobs.append((os.path.basename(a.master), a.master, a.sidecar))
    else:
        replay = a.replay_dir or os.path.join(a.ohlc_dir, "replay")
        for sym in (a.sym or DEFAULT_SYMS):
            sym = sym.upper()
            jobs.append((sym, os.path.join(a.ohlc_dir, f"{sym}_{PERIOD}.csv"),
                         os.path.join(replay, f"{sym}_{PERIOD}_replay.csv")))
    rc = 0
    for sym, master, side in jobs:
        here = os.path.dirname(os.path.abspath(master))
        # A trial on a copy elsewhere tells nobody. Without the line in the inbox the answer stays open (2) for the next run.
        real = not a.dry_run and os.path.normcase(here) == os.path.normcase(os.path.abspath(DEFAULT_OHLC_DIR))
        try:
            st = run_one(sym, master, side, a.dry_run, a.backup_dir or os.path.join(here, "_backups"), a.max_price_diff_pct, a.max_insert)
            if real and st.get("refused") and not note_refused(sym[:2], st["refused"], st["refused_words"], here,
                                                                  remember=bool(a.sidecar)):
                rc = max(rc, 2)
        except OtherHour as e:
            print(f"{sym}: REFUSED - {e}")              # stdout: the watchdog stops at a line on stderr, before the next market
            rc = max(rc, 2 if real and not note_refused(sym[:2], e.hours, str(e), here, remember=bool(a.sidecar)) else 4)
        except Refused as e:
            print(f"{sym}: REFUSED - {e}")
            rc = max(rc, 2)
        except BadInput as e:
            print(f"{sym}: {e}")
            rc = max(rc, 3)
    return rc


if __name__ == "__main__":
    sys.exit(main())
