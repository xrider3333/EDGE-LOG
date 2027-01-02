"""sweep_log_feed.py -- the log of the sweeps for BUILDER > SWEEPS (board 503, 2027-01-02).

The desktop appends one JSON line per event to rounds.jsonl on Drive; the newest good line of an id wins.
tools/store_feed.py calls step() every 2 minutes on a thread of its own. It writes meta/sweep_log
{updated, rows (newest 400, newest first), skipped: {bad, private}} into the local store, whose own push
carries it to the online copy.

WRITES   none when the file's time and size are unchanged, none when the rows are the same, and at most one
         per 5 minutes when only `done` moved.
CHECKS   known fields only, every length cut. A line that does not parse, or is no round, counts as `bad`. A
         line with a money amount, an account number or ACCT counts as `private` and nothing of it is used: the
         round then shows its last clean line.
NO DRIVE the old doc stays, no error.

  python tools/sweep_log_feed.py --dry     what would be written, nothing is written
Stdlib only.
"""
import datetime
import hashlib
import json
import os
import re
import sys
import time

SRC = os.environ.get("EDGELOG_SWEEP_LOG") or r"G:\My Drive\EdgeLog-data\sweeps\sweep_log\rounds.jsonl"
DOC = "meta/sweep_log"
ROWS = 400
FINDS = 60                        # finds kept per round
COUNT_EVERY = 300.0               # only `done` moved: at most one write in this time
MAX_READ = 16 * 1024 * 1024       # the end of the file that is read
MAX_DOC = 700000                  # bytes; the oldest rows go first
SWEEPS = ("Charts", "Explore", "Other tabs", "Local AI")
STATUS = ("running", "clean", "finds", "stopped")
VERDICT = ("open", "real", "check", "meant")

MONEY = re.compile(r"[$€£]\s*[-+]?[\d.,]*\d|\b\d[\d.,]*\s*[kKmM]?\s?(?:USD|EUR|dollars?)\b", re.I)
ACCOUNT = re.compile(r"ACCT|\bDEMO\d{4,}\b|\bWebull-(?=\w*\d)\w{3,}\b|\b[A-Z]{1,5}\d{5,}[A-Z0-9]*\b"
                     r"|\b(?!20\d{6}(?:\d{4}|\d{6})?\b)\d{7,}\b")


def strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from strings(v)


def private(o):
    """Looked for in EVERY text of the line, also in fields that would not be kept."""
    return any(MONEY.search(s) or ACCOUNT.search(s) for s in strings(o))


def _txt(v, n):
    ok = isinstance(v, (str, int, float)) and not isinstance(v, bool)
    return re.sub(r"\s+", " ", str(v)).strip()[:n] if ok else ""


def _num(v):
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e12      # NaN fails this too
    return max(0, min(10 ** 7, int(v))) if ok else None


def _when(v):
    """A time as it came: ISO text or seconds. None when it is neither."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v if 1e9 < v < 1e11 else None
    return v.strip()[:40] if isinstance(v, str) and re.match(r"20\d\d-\d\d-\d\d", v.strip()) else None


def _epoch(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def clean(o):
    """The known fields of one parsed line, or None when it is no round."""
    if not isinstance(o, dict) or not _txt(o.get("id"), 80) or o.get("status") not in STATUS:
        return None
    r = {"id": _txt(o["id"], 80), "t": _when(o.get("t")), "end": _when(o.get("end")),
         "sweep": o["sweep"] if o.get("sweep") in SWEEPS else "",
         "round": _num(o.get("round")), "page": _txt(o.get("page"), 80), "done": _num(o.get("done")),
         "parts": _num(o.get("parts")), "status": o["status"], "streak": _num(o.get("streak")),
         "note": _txt(o.get("note"), 400), "finds": []}
    for f in (o.get("finds") if isinstance(o.get("finds"), list) else [])[:FINDS]:
        if isinstance(f, dict):
            x = f.get("fixed")
            r["finds"].append({"where": _txt(f.get("where"), 120), "what": _txt(f.get("what"), 300),
                               "verdict": f["verdict"] if f.get("verdict") in VERDICT else "open",
                               "fixed": x if isinstance(x, bool) else _txt(x, 80)})
    return r


def rows_of(raw):
    """(rows newest first, {bad, private}) of the file's bytes."""
    best, skipped = {}, {"bad": 0, "private": 0}
    for i, line in enumerate(raw.split(b"\n")):
        if not line.strip():
            continue
        try:
            o = json.loads(line.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            skipped["bad"] += 1
            continue
        if private(o):
            skipped["private"] += 1
            continue
        r = clean(o)
        if r is None:
            skipped["bad"] += 1
            continue
        best[r["id"]] = (_epoch(r["t"]), i, r)
    rows = [x[2] for x in sorted(best.values(), key=lambda x: x[:2], reverse=True)[:ROWS]]
    size = [len(json.dumps(r).encode()) + 2 for r in rows]
    while sum(size) > MAX_DOC:
        rows.pop()
        size.pop()
    return rows, skipped


def _sha(o):
    return hashlib.sha1(json.dumps(o, sort_keys=True).encode()).hexdigest()


def store_put(doc):
    import fs_mirror                             # beside this file; only loaded when there is something to write
    con = fs_mirror.connect()
    try:
        fs_mirror.put(con, DOC, doc, "SWEEPLOG", merge=False)
    finally:
        con.close()


def step(st, src=None, put=store_put, now=None):
    """One look. `st` is moved on only after a write that worked. Returns what it did, for the log."""
    now, src = now or time.time(), src or SRC
    try:
        s = os.stat(src)
        sig = [s.st_mtime_ns, s.st_size]
        if sig == st.get("sig"):
            return "same file"
        with open(src, "rb") as f:
            if s.st_size > MAX_READ:
                f.seek(s.st_size - MAX_READ)
                f.readline()
            raw = f.read()
    except OSError:
        return "no file"
    rows, skipped = rows_of(raw)
    if not rows and st.get("full"):
        return "no good line"                    # a file cut short or half synced never empties the page
    full = _sha([rows, skipped])
    if full == st.get("full"):
        st["sig"] = sig
        return "same rows"
    core = _sha([[dict(r, done=None) for r in rows], skipped])
    if core == st.get("core") and now - st.get("at", 0) < COUNT_EVERY:
        return "only counting"                   # sig stays old: the next look comes back to it
    put({"updated": datetime.datetime.fromtimestamp(now, datetime.timezone.utc).isoformat(timespec="seconds"),
         "rows": rows, "skipped": skipped})
    st.update(sig=sig, full=full, core=core, at=now)
    return "written: %d rows, %d bad and %d private lines left out" % (len(rows), skipped["bad"], skipped["private"])


if __name__ == "__main__":
    if "--dry" not in sys.argv:
        sys.exit("only --dry by hand: tools/store_feed.py does the writing")
    sys.stdout.reconfigure(encoding="utf-8")
    print(step({}, put=lambda d: print(json.dumps(d, ensure_ascii=False, indent=1)[:4000])))
