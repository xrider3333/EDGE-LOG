r"""tools/sizing_autofill.py -- give every new run its 1F "Size it can carry" read without anyone asking.

Owner 2026-12-13 (note on run 590: "1f broke"): 1F read "Size chart building - queued" forever. Nothing was queued:
the sizing read (runs/<id>/series/sizing) has only ever been made by a hand-started backfill (board 293,
tools/sizing_backfill.py), so every run finished after the last backfill had no 1F - 21 of runs 553..592.

This pass finds the newest runs that have a walk-forward but no sizing doc and hands them to sizing_backfill.py
(newest first, at most --max a pass, one replay at a time). It is scheduled daily after the close
("EdgeLog sizing autofill", 14:30 MST, see --install). sizing_backfill writes only runs/<id>/series/sizing (add;
what may replace a doc: its decide_store) and records every outcome in OUT/results.jsonl, so a run that failed or was refused is not
retried every day; delete its line there to retry it.

    python tools/sizing_autofill.py --dry            list what the next pass would build
    python tools/sizing_autofill.py                  build (blocks; the scheduled task runs this)
    python tools/sizing_autofill.py --install        create / update the daily scheduled task
"""
import argparse
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import fs_mirror as F  # noqa: E402

HOME = r"C:\EdgeLog\sizing_autofill"
OUT = os.path.join(HOME, "out")
LOCK = os.path.join(HOME, "lock.json")
TASK = "EdgeLog sizing autofill"


def _done_ids():
    p = os.path.join(OUT, "results.jsonl")
    ids = set()
    if os.path.exists(p):
        for ln in open(p, encoding="utf-8"):
            try:
                ids.add(str(json.loads(ln).get("run")))
            except Exception:
                pass
    return ids


def candidates(look=60, mx=8):
    con = F.connect()
    rows = F.ls(con, "runs", order_by="id", desc=True, limit=look,
                fields=["id", "strategy", "validate.n_folds", "validate.wf_ran"])
    done = _done_ids()
    out = []
    for rid, r in rows:
        if not r.get("validate.n_folds"):
            continue                      # no walk-forward: nothing to size
        if F.get(con, "runs/%s/series/sizing" % rid):
            continue                      # built or refused already
        if str(rid) in done:
            continue                      # tried by an earlier pass (see results.jsonl)
        out.append((str(rid), r.get("strategy")))
    return out[:mx]


def extras(look=60, mx=8):
    """Run-report pieces that were ALSO only ever built by hand batches (owner 12-13, run #590 audit): the config ids
    (tools/config_ids.py, every 1E row's id) and the IS / LB daily series (tools/run_is_series.py --stretch both).
    18 / 19 of the newest 40 validated runs had neither. A refused series leaves an <x>_status doc, so it is not retried."""
    con = F.connect()
    rows = F.ls(con, "runs", order_by="id", desc=True, limit=look,
                fields=["id", "validate.n_folds", "config_ids.v"])
    cfg, ser = [], []
    for rid, r in rows:
        if not r.get("validate.n_folds"):
            continue
        if not r.get("config_ids.v"):
            cfg.append(str(rid))
        if not any(F.get(con, "runs/%s/series/%s" % (rid, x)) for x in ("is", "is_status")) or \
           not any(F.get(con, "runs/%s/series/%s" % (rid, x)) for x in ("lb", "lb_status")):
            ser.append(str(rid))
    return cfg[:mx * 4], ser[:mx]


def _audit(py, log):
    """End of every pass: tools/report_audit.py lists any run whose report still has a hole (owner 12-13, run #590)."""
    log.write("--- report audit\n"); log.flush()
    subprocess.run([py, "-u", os.path.join(ROOT, "tools", "report_audit.py"), "--look", "40"],
                   cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)


def _locked():
    try:
        d = json.load(open(LOCK, encoding="utf-8"))
        if time.time() - float(d.get("t", 0)) < 8 * 3600:
            return d
    except Exception:
        pass
    return None


def install():
    py = sys.executable.replace("python.exe", "pythonw.exe")
    cmd = ['schtasks', '/create', '/f', '/tn', TASK, '/sc', 'daily', '/st', '14:30',
           '/tr', '"%s" "%s"' % (py, os.path.abspath(__file__))]
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())
    return r.returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--max", type=int, default=8, help="runs per pass (each is a 4-12 minute replay)")
    ap.add_argument("--look", type=int, default=60, help="how many of the newest runs to check")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--install", action="store_true")
    a = ap.parse_args()
    if a.install:
        return install()
    os.makedirs(OUT, exist_ok=True)
    c = candidates(a.look, a.max)
    cfg, ser = extras(a.look, a.max)
    print("sizing autofill: %d to build: %s" % (len(c), ", ".join("#%s %s" % x for x in c) or "none"), flush=True)
    print("config ids: %s | IS / LB series: %s" % (",".join(cfg) or "none", ",".join(ser) or "none"), flush=True)
    if a.dry:
        return 0
    lk = _locked()
    if lk:
        print("another pass is running (pid %s) - skipped" % lk.get("pid"))
        return 0
    json.dump({"pid": os.getpid(), "t": time.time(), "runs": [x[0] for x in c]}, open(LOCK, "w", encoding="utf-8"))
    try:
        log = open(os.path.join(HOME, "autofill.log"), "a", encoding="utf-8")
        log.write("\n=== %s pass: %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), ",".join(x[0] for x in c)))
        log.flush()
        py = sys.executable.replace("pythonw.exe", "python.exe")
        if ser:   # IS / LB series first: the size chart reads the LB series when it exists
            log.write("--- IS / LB series: %s\n" % ",".join(ser)); log.flush()
            subprocess.run([py, "-u", os.path.join(ROOT, "tools", "run_is_series.py")] + ser
                           + ["--stretch", "both", "--write", "--skip-built"],
                           cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        # 2B / 2C excursions saved on roll-adjusted prices (before v96.16): re-measure on the raw tape (tools/mae_backfill.py)
        log.write("--- excursion repair\n"); log.flush()
        subprocess.run([py, "-u", os.path.join(ROOT, "tools", "mae_backfill.py"), "--bad", "--look", str(a.look), "--write"],
                       cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        for rid in cfg:
            log.write("--- config ids #%s\n" % rid); log.flush()
            subprocess.run([py, "-u", os.path.join(ROOT, "tools", "config_ids.py"), rid, "--write"],
                           cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        if not c:
            _audit(py, log)
            return 0
        r = subprocess.run([py, "-u",
                            os.path.join(ROOT, "tools", "sizing_backfill.py"),
                            "--runs", ",".join(x[0] for x in c), "--out", OUT, "--streams", "1"],
                           cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        # the WF replay lands in OUT/series; the house series folder (trade rows, stops, the sizing sweep) needs it too
        import shutil
        for rid, *_ in c:
            src = os.path.join(OUT, "series", "%s_wf.json" % rid); dst = os.path.join("C:/EdgeLog/run_series", "%s_wf.json" % rid)
            if os.path.exists(src) and not os.path.exists(dst):
                try:
                    shutil.copy2(src, dst)
                except Exception as e:
                    log.write("copy %s failed: %s\n" % (src, e))
        _audit(py, log)
        return r.returncode
    finally:
        try:
            os.remove(LOCK)
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main() or 0)
