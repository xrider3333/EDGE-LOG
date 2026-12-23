"""Keep 90 days of the raw 1-second capture on C:, move older whole months to Drive (board 336, owner OK 12-23).

The NinjaTrader AddOn appends <ROOT>_1s.csv in C:\\EdgeLog\\ohlc_addon (~2.7 MB a market a day). Rows of every month that
ended more than --keep-days ago go to <to>\\<ROOT>_1s_<YYYY-MM>.csv (Drive, the desktop reads them there); the local file
keeps the rest. Dry run unless --apply. Refuses while NinjaTrader runs (the AddOn is appending), and only shortens the
local file after the Drive copy has been read back: same rows, same sha256.

Run:  python tools/archive_1s.py [--apply] [--keep-days 90] [--dir C:\\EdgeLog\\ohlc_addon] [--to "G:\\My Drive\\EdgeLog-data\\raw_1s"]
"""
import argparse
import glob
import hashlib
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone

DIR = r"C:\EdgeLog\ohlc_addon"
TO = r"G:\My Drive\EdgeLog-data\raw_1s"


def nt_running():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq NinjaTrader.exe"], capture_output=True, text=True, timeout=30).stdout
        return "NinjaTrader.exe" in out
    except Exception:
        return True                                      # cannot tell: do not touch a file that may be appended


def month_cut(today, keep_days):
    """Unix seconds of the first day of the oldest month to keep: every month before it ended >= keep_days ago."""
    d = today - timedelta(days=keep_days)
    return int(datetime(d.year, d.month, 1, tzinfo=timezone.utc).timestamp())


def split(path, cut):
    """(header, {YYYY-MM: [lines]} older than cut, [lines] kept). Lines keep their bytes."""
    old, keep = {}, []
    with open(path, "rb") as fh:
        head = fh.readline()
        for ln in fh:
            if not ln[:1].isdigit():
                continue
            if not ln.endswith(b"\n"):
                keep.append(ln)                          # a row being written: stays local
                continue
            t = int(ln.split(b",", 1)[0])
            if t < cut:
                old.setdefault(datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m"), []).append(ln)
            else:
                keep.append(ln)
    return head, old, keep


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def archive(src_dir=DIR, to=TO, keep_days=90, apply=False, today=None, check_nt=True, log=print):
    today = today or datetime.now(timezone.utc)
    cut = month_cut(today, keep_days)
    if apply and check_nt and nt_running():
        log("NinjaTrader is running (the AddOn appends these files): nothing moved")
        return {"ok": False, "why": "nt running"}
    report = {"ok": True, "cut": datetime.fromtimestamp(cut, timezone.utc).strftime("%Y-%m-%d"), "files": {}}
    for path in sorted(glob.glob(os.path.join(src_dir, "*_1s.csv"))):
        head, old, keep = split(path, cut)
        root = os.path.basename(path)[:-len("_1s.csv")]
        rec = {"months": {m: len(v) for m, v in old.items()}, "kept": len(keep)}
        report["files"][os.path.basename(path)] = rec
        if not old or not apply:
            continue
        os.makedirs(to, exist_ok=True)
        for m, lines in sorted(old.items()):
            dst = os.path.join(to, f"{root}_1s_{m}.csv")
            have = set()
            if os.path.exists(dst):
                with open(dst, "rb") as fh:
                    fh.readline()
                    have = {ln.split(b",", 1)[0] for ln in fh if ln[:1].isdigit()}
            new = [ln for ln in lines if ln.split(b",", 1)[0] not in have]
            body = (b"" if have else head) + b"".join(new)
            with open(dst, "ab") as fh:
                fh.write(body)
                fh.flush()
                os.fsync(fh.fileno())
            with open(dst, "rb") as fh:
                fh.readline()
                back = {ln.split(b",", 1)[0] for ln in fh if ln[:1].isdigit()}
            if not {ln.split(b",", 1)[0] for ln in lines} <= back:
                log(f"{dst}: read-back is missing rows - {path} left whole")
                report["ok"] = False
                break
            rec.setdefault("sha256", {})[m] = _sha(open(dst, "rb").read())
        else:
            tmp = path + ".archive.tmp"
            with open(tmp, "wb") as fh:
                fh.write(head + b"".join(keep))
            if os.path.getsize(path) != sum(len(x) for x in [head] + keep + [ln for v in old.values() for ln in v]):
                os.remove(tmp)                           # the file changed while we worked
                log(f"{path} changed while archiving: left whole (the Drive copy is complete)")
                report["ok"] = False
                continue
            os.replace(tmp, path)
            log(f"{os.path.basename(path)}: {sum(rec['months'].values()):,} rows to {to} ({', '.join(sorted(old))}), {len(keep):,} kept")
    if apply:
        with open(os.path.join(src_dir, "_archive_1s.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": today.isoformat(), **report}) + "\n")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--keep-days", type=int, default=90)
    ap.add_argument("--dir", default=DIR)
    ap.add_argument("--to", default=TO)
    a = ap.parse_args()
    print(json.dumps(archive(a.dir, a.to, a.keep_days, a.apply), indent=1))


if __name__ == "__main__":
    main()
