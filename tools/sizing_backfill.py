r"""tools/sizing_backfill.py -- board 293 "Size it can carry" backfill for a list of runs (owner 12-12: "fix the desktop
code so that it can run those in the future"). The repo home of the 12-11 desktop pack (jobs_1211_sz293/run_bf2.py),
so a backfill needs no pack script and no hand edits on the PC that runs it.

PER RUN (BUILD):
  WF   tools/run_trades_series.py <id> --pin        replay (today's code, else the pinned checkout); a pin from before
       return_levels takes its stops from the LEVELS OVERLAY (<REPLAY_WT>/<sha8>_lv: the pinned engine + today's
       strategy file, every trade identical to the pinned replay), else from the current file. Local json only.
       A WF json already in --out without stops (an earlier pass) is re-read with --local (same stop fill, no replay).
  LB   tools/run_is_series.py <id> --stretch lb     [--allow-gap-tape]. Local json only.
  then the sizing sweep (tools/sizing_sweep.py) and the small doc runs/<id>/series/sizing is ADDED.
PER RUN (SWEEP): the series in --series-in are swept as they are (a missing LB is built).

WRITES: only runs/<id>/series/sizing. tools/sizing_sweep.py settle() decides, also when nothing is there, for the walk-forward and
the lockbox part alone: a part stays while it belongs to the trade list SAVED for the run now (trades_id; a list that
misses stops: the same trades), and gives way to one that does. A part made from another copy is never taken. A refused doc
gives way to a sized one, never to another refused one.
Where: --snapshot given (a PC without the store, e.g. the desktop) -> Firestore; else the PC store (the Razer: the
store is the master, Firestore follows). --no-store writes nothing. No run doc, series doc, master or registry write.

RUNS FROM ANY CLONE (the desktop's D: checkout): the tool finds its own checkout; data paths come from env or flags:
  EDGELOG_SHARED      the data checkout: augur_uploads, optimizer_history.db, the git dir --pin cuts worktrees from
  --replay-wt         pinned / overlay worktrees (EDGELOG_REPLAY_WT; default C:/EdgeLog/replay_wt; desktop D:\...)
  --tape-dirs         extra dated-tape folders (EDGELOG_TAPE_DIRS), searched before the house ones
  --snapshot          a runs_snapshot.db (copied into --out; the LB reads run docs from it, the PC store untouched)

    python tools/sizing_backfill.py --runs 335,443 --dry
    python tools/sizing_backfill.py --runs <ids> --out <folder holding series\> --sweep-only
        (the Razer's store step for a desktop pass run with --no-store: the PC store stays the master)
    python tools/sizing_backfill.py --runs <pack>\runs.json --snapshot <pack>\runs_snapshot.db --out D:\sz\out ^
           --replay-wt D:\EdgeLog\replay_wt --return-dir "I:\My Drive\EdgeLog-data\jobs_out\<job>"
--runs: comma ids, or a json {"runs": [{"run", "cls": BUILD|SWEEP, "fam", "strategy"}]} (or a plain id list).
Every run's outcome is one line in OUT/results.jsonl (a restart skips runs already there); OUT/progress.json after
each run; both plus series / logs copied to --return-dir. At most --streams (1 or 2) replays at once.
"""
import argparse
import datetime as dt
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = threading.Lock()          # results / progress / return copies
SWEEP_LOCK = threading.Lock()    # one sizing sweep at a time
RUN_SERIES = r"C:\EdgeLog\run_series"    # the saved lists of this PC (EDGELOG_RUN_SERIES_DIR when set)


def now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def say(*a):
    with LOCK:
        print("[%s]" % now(), *a, flush=True)


def load_runs(spec):
    """-> [{run, cls, fam, strategy}] from comma ids or a json file ({"runs": [...]} or a list of ids / dicts)."""
    if spec and os.path.isfile(spec):
        with open(spec, encoding="utf-8") as fh:
            d = json.load(fh)
        rows = d.get("runs") if isinstance(d, dict) else d
    else:
        rows = [x.strip() for x in str(spec or "").split(",") if x.strip()]
    out = []
    for r in rows or []:
        r = r if isinstance(r, dict) else {"run": r}
        out.append({"run": str(r["run"]), "cls": str(r.get("cls") or "BUILD").upper(), "fam": r.get("fam") or "",
                    "strategy": r.get("strategy") or ""})
    return out


def wf_needs_stops(path):
    """True when a local WF json is a pinned replay with no stop read yet (re-read it with --local)."""
    try:
        with open(path, encoding="utf-8") as fh:
            pl = json.load(fh)
    except (OSError, ValueError):
        return False
    r = (pl.get("trades") or {}).get("r") or []
    return bool(pl.get("engine_root")) and not pl.get("risk_n") and any(v is None for v in r)


def decide_store(existing, doc, saved):
    """-> the table to write, or None = leave what is there. A refused read replaces nothing. Else, also when nothing is there,
    sizing_sweep.settle decides part by part, with saved() -> {"wf": name, "lb": name} of the lists saved for the run."""
    from tools.sizing_sweep import settle
    if (doc or {}).get("state") == "refused":
        return doc if existing is None else None
    whole = lambda d: "both" in ((d or {}).get("st") or {})
    if existing and existing.get("of") and existing["of"] == (doc or {}).get("of") and existing.get("state") == "built" and whole(existing) >= whole(doc):
        return None                             # made from the same lists, nothing more in the new one
    got = settle(existing, doc, saved() or {})
    return None if got is existing else got


NOT_THIS_LIST = "not stored - made from another trade list than the saved one, or its walk-forward part is missing"
NO_NAME = "not stored - the saved list lies in Firestore in parts and without a name; run this one on the PC with the store"


class Store:
    """Where the sizing doc goes: 'firestore' (decide_store first, then create() or set()), 'pc' (the PC
    store via tools.fs_mirror, merge=False) or None (nothing). lists = the folder of the SAVED walk-forward lists (never
    this tool's own OUT/series, which main() makes the series folder of everything it starts)."""

    def __init__(self, kind, lists=RUN_SERIES):
        self.kind, self.lists = kind, lists
        self.db = None
        if kind == "firestore":
            from tools import run_trades_series as T
            self.db = T._db()

    def saved_ids(self, rid):
        """list_name of the walk-forward and lockbox lists saved for the run (None where there is none)."""
        from tools.sizing_sweep import list_name
        out = {}
        if self.kind == "pc":
            from tools import fs_mirror as M
            con = M.connect()
            try:
                out["lb"] = list_name(M.get(con, "runs/%s/series/lb" % rid))
            finally:
                con.close()
            for k in ("wf", "lb"):              # the walk-forward list is never in the PC store, 15 lockbox lists are not either
                if not out.get(k):
                    try:
                        with open(os.path.join(self.lists, "%s_%s.json" % (rid, k)), encoding="utf-8") as fh:
                            out[k] = list_name(json.load(fh))
                    except (OSError, ValueError):
                        out[k] = None
            return out
        from tools.fs_mirror import UID
        col = self.db.collection("users").document(UID).collection("runs").document(str(rid)).collection("series")
        for k in ("wf", "lb"):
            snap = col.document(k).get()
            out[k] = list_name(snap.to_dict()) if getattr(snap, "exists", False) else None
        return out

    def put(self, rid, doc):
        path = "runs/%s/series/sizing" % rid
        if self.kind is None:
            return "not stored (--no-store)"
        if self.kind == "pc":
            from tools import fs_mirror as M
            con = M.connect()
            try:
                old = M.get(con, path)
                doc = decide_store(old, doc, lambda: self.saved_ids(rid))
                if doc is None:
                    return "exists - left alone" if old else NOT_THIS_LIST
                M.put(con, path, doc, "sizing_backfill", merge=False)
                return ("ADDED " if old is None else "REPLACED ") + path + " (PC store)"
            finally:
                con.close()
        from tools.fs_mirror import UID
        ref = (self.db.collection("users").document(UID).collection("runs").document(str(rid))
               .collection("series").document("sizing"))
        for go in (1, 2):
            try:
                snap = ref.get()
                old = snap.to_dict() if getattr(snap, "exists", False) else None
                ids = self.saved_ids(rid)
                if any(ids.get(s) == "?" for s in (doc.get("st") or {})):
                    return NO_NAME                  # nobody can tell here whether the table fits: what is there, or nothing, stays
                put = decide_store(old, doc, lambda: ids)
                if put is None:
                    return "exists - left alone" if old else NOT_THIS_LIST
                if old is None:
                    ref.create(put)                 # refuses when another writer was faster: look again, once
                    return "ADDED " + path
                ref.set(put)
                return "REPLACED " + path
            except Exception as e:
                if go == 2 or not ("exist" in str(e).lower() or type(e).__name__ in ("AlreadyExists", "Conflict")):
                    return "store FAILED %s: %s" % (type(e).__name__, str(e)[:200])


def step(cmd, log_path, root):
    """One heavy step in its own process; stdout+stderr to log_path. -> (rc, last REFUSED/FAILED/VERIFIED line, s)."""
    t0 = time.time()
    with open(log_path, "a", encoding="utf-8") as lf:
        lf.write("\n=== %s %s\n" % (now(), " ".join(cmd)))
        lf.flush()
        rc = subprocess.run(cmd, cwd=root, stdout=lf, stderr=subprocess.STDOUT, env=os.environ.copy()).returncode
    with open(log_path, encoding="utf-8", errors="replace") as fh:
        txt = fh.read()
    key = [ln.strip() for ln in txt.splitlines() if re.search(r"REFUSED|FAILED|VERIFIED|Traceback|Error", ln)]
    return rc, (key[-1][:400] if key else ""), round(time.time() - t0)


def sweep(S, rid, ser):
    """-> (doc or None, label, summary)."""
    def pls_of():
        return [S.load_series(rid, s, ser) for s in ("wf", "lb") if os.path.exists(os.path.join(ser, "%s_%s.json"
                                                                                              % (rid, s)))]
    with SWEEP_LOCK:
        try:
            out = S.run_id(rid, "all", folder=ser, write=True)
            note = ""
        except S.Refused as ex:
            msg = str(ex)
            if " lb: " in msg and os.path.exists(os.path.join(ser, "%s_wf.json" % rid)):
                try:                                   # the LB alone is short / stopless: size the WF, say so
                    out = S.run_id(rid, "wf", folder=ser, write=True)
                    note = "WF only (LB: %s)" % msg.split(" lb: ", 1)[1][:160]
                except S.Refused as ex2:
                    pls = pls_of()
                    return (S.refused_doc(rid, ex2, S.stop_info(pls), S.run_strategy(rid, pls)) if pls else None,
                            "refused", str(ex2)[:300])
            else:
                pls = pls_of()
                if not pls:
                    return None, "no series", msg[:300]
                d = S.refused_doc(rid, ex, S.stop_info(pls), S.run_strategy(rid, pls))
                return d, "refused", "%s: %s" % (d.get("why"), msg[:240])
        doc = S.compact(out)
        summ = ["%s %s" % (st.upper(), S.safe_line(out["stretches"][st]["markers"]))
                for st in ("wf", "lb") if st in out["stretches"]]
        if note:
            summ.append(note)
        return doc, "sized", " | ".join(summ)[:600]


def copy_back(ret, out, rid):
    if not ret:
        return
    try:
        for sub in ("series", "logs"):
            os.makedirs(os.path.join(ret, sub), exist_ok=True)
            for f in os.listdir(os.path.join(out, sub)):
                if f.split("_")[0] == str(rid):
                    shutil.copyfile(os.path.join(out, sub, f), os.path.join(ret, sub, f))
        for f in ("results.jsonl", "progress.json"):
            if os.path.exists(os.path.join(out, f)):
                shutil.copyfile(os.path.join(out, f), os.path.join(ret, f))
    except OSError as e:
        say("  (return copy failed: %s)" % e)


def preflight(a):
    """-> list of problems (empty = go). Paths are checked, nothing is written."""
    probs = []
    for f in ("run_trades_series.py", "run_is_series.py", "sizing_sweep.py"):
        if not os.path.isfile(os.path.join(ROOT, "tools", f)):
            probs.append("tools/%s missing in %s" % (f, ROOT))
    shared = os.environ.get("EDGELOG_SHARED") or r"C:\Users\xride\OneDrive\Desktop\EDGE-LOG"
    up = os.environ.get("EDGELOG_UPLOADS") or os.path.join(shared, "augur_uploads")
    dbp = os.environ.get("EDGELOG_DB_PATH") or os.path.join(shared, "optimizer_history.db")
    if not os.path.isdir(up):
        probs.append("masters folder %s not found (set EDGELOG_SHARED / EDGELOG_UPLOADS)" % up)
    if not os.path.isfile(dbp):
        probs.append("registry %s not found (set EDGELOG_SHARED / EDGELOG_DB_PATH)" % dbp)
    r = subprocess.run(["git", "-C", shared, "rev-parse", "--verify", "origin/main"], capture_output=True, text=True)
    if r.returncode != 0:
        probs.append("%s has no origin/main for --pin (git fetch there, or set EDGELOG_SHARED)" % shared)
    wt = os.environ.get("EDGELOG_REPLAY_WT") or r"C:/EdgeLog/replay_wt"
    if not os.path.isdir(os.path.dirname(os.path.abspath(wt))):
        probs.append("replay worktree folder %s: its parent does not exist (--replay-wt)" % wt)
    if not any(os.path.isfile(os.path.join(p, "serviceAccount.json")) for p in (ROOT, shared)):
        probs.append("serviceAccount.json in neither %s nor %s (run docs are read from Firestore)" % (ROOT, shared))
    if a.snapshot and not os.path.isfile(a.snapshot):
        probs.append("snapshot %s not found" % a.snapshot)
    return probs


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sizing_backfill.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--runs", required=True, help="comma ids, or a runs json (see the docstring)")
    ap.add_argument("--out", default=r"C:\EdgeLog\sizing_backfill\out")
    ap.add_argument("--return-dir", default=None, help="copy results / progress / series / logs here after each run")
    ap.add_argument("--streams", type=int, default=1, choices=(1, 2))
    ap.add_argument("--only", default="", help="comma ids: a subset of --runs")
    ap.add_argument("--snapshot", default=None, help="runs_snapshot.db (PC without the store); sizing -> Firestore")
    ap.add_argument("--series-in", default=None, help="folder with <id>_wf/_lb.json for SWEEP runs")
    ap.add_argument("--replay-wt", default=None, help="pinned / overlay worktrees folder (EDGELOG_REPLAY_WT)")
    ap.add_argument("--tape-dirs", default=None, help="extra dated-tape folders, os.pathsep list (EDGELOG_TAPE_DIRS)")
    ap.add_argument("--allow-gap-tape", action="store_true", help="LB: pass --allow-gap-tape to run_is_series.py")
    ap.add_argument("--replace-refused", action="store_true",
                    help="accepted for old commands; a refused doc is always replaced by a sized one that fits the saved lists")
    ap.add_argument("--no-store", action="store_true", help="write no sizing doc anywhere (local json only)")
    ap.add_argument("--sweep-only", action="store_true",
                    help="no replay: sweep + store from the series already in OUT/series (e.g. a desktop pass's "
                         "returned json copied there) - the Razer's light store step after a --no-store desktop run")
    ap.add_argument("--dry", action="store_true", help="preflight + list the runs, no replay, no write")
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    ser = os.path.join(out, "series")
    for d in (out, ser, os.path.join(out, "logs")):
        os.makedirs(d, exist_ok=True)
    lists = os.environ.get("EDGELOG_RUN_SERIES_DIR") or RUN_SERIES       # the saved lists, before the next line hides them
    # env BEFORE any tools import (OUT_DIR / REPLAY_WT / the store path are read at import); children inherit it
    os.environ["EDGELOG_RUN_SERIES_DIR"] = ser
    if a.replay_wt:
        os.environ["EDGELOG_REPLAY_WT"] = a.replay_wt
    if a.tape_dirs:
        os.environ["EDGELOG_TAPE_DIRS"] = a.tape_dirs
    if a.allow_gap_tape:
        os.environ["EDGELOG_LB_ALLOW_GAP_TAPE"] = "1"
    if a.snapshot:
        snap = os.path.join(out, "runs_snapshot.db")
        if not os.path.exists(snap) and os.path.isfile(a.snapshot):
            shutil.copyfile(a.snapshot, snap)
        os.environ["EDGELOG_FS_MIRROR_DB"] = snap
    probs = preflight(a)
    for p in probs:
        say("PREFLIGHT: %s" % p)
    if probs:
        return 2
    runs = load_runs(a.runs)
    if a.only:
        keep = set(x.strip() for x in a.only.split(","))
        runs = [r for r in runs if r["run"] in keep]
    resp = os.path.join(out, "results.jsonl")
    done = set()
    if os.path.exists(resp):                    # a restart resumes: runs with a result line are skipped
        with open(resp, encoding="utf-8") as fh:
            for ln in fh:
                try:
                    done.add(json.loads(ln)["run"])
                except (ValueError, KeyError):
                    pass
    todo = [r for r in runs if r["run"] not in done]
    say("checkout %s | shared %s | replay_wt %s | series %s | %d runs, %d done, %d to go, streams %d" % (
        ROOT, os.environ.get("EDGELOG_SHARED") or "(default)", os.environ.get("EDGELOG_REPLAY_WT") or "(default)",
        ser, len(runs), len(done), len(todo), a.streams))
    for r in runs:
        if r["cls"] == "SWEEP" and a.series_in:
            for s in ("wf", "lb"):
                src = os.path.join(a.series_in, "%s_%s.json" % (r["run"], s))
                dst = os.path.join(ser, os.path.basename(src))
                if os.path.exists(src) and not os.path.exists(dst):
                    shutil.copyfile(src, dst)
    if a.dry:
        for r in todo:
            print("  %-5s %-6s %-8s %s" % (r["run"], r["cls"], r["fam"], r["strategy"]))
        return 0
    sys.path.insert(0, ROOT)
    from tools import sizing_sweep as S
    kind = None if a.no_store else ("firestore" if a.snapshot else "pc")
    store = Store(kind, lists)
    ret = a.return_dir
    prog = {"started": now(), "total": len(runs), "done": len(done), "running": {}, "counts": {}}
    q = queue.Queue()
    for r in todo:
        q.put(r)
    py = sys.executable
    rts, ris = os.path.join(ROOT, "tools", "run_trades_series.py"), os.path.join(ROOT, "tools", "run_is_series.py")

    def one(r):
        rid, t0 = r["run"], time.time()
        rec = {"run": rid, "fam": r["fam"], "cls": r["cls"], "strategy": r["strategy"], "start": now()}
        wfp, lbp = os.path.join(ser, "%s_wf.json" % rid), os.path.join(ser, "%s_lb.json" % rid)
        wlog = os.path.join(out, "logs", "%s_wf.log" % rid)
        if a.sweep_only:
            rec["wf"] = {"state": "have" if os.path.exists(wfp) else "none (sweep only)"}
        elif not os.path.exists(wfp):
            rc, line, secs = step([py, "-u", rts, rid, "--pin"], wlog, ROOT)
            if not os.path.exists(wfp) and "Traceback" in line:
                time.sleep(20)                 # one retry (e.g. two streams creating the same pinned worktree)
                rc, line, secs = step([py, "-u", rts, rid, "--pin"], wlog, ROOT)
            rec["wf"] = {"state": "built" if os.path.exists(wfp) else "refused", "rc": rc, "line": line, "s": secs}
        elif wf_needs_stops(wfp):
            rc, line, secs = step([py, "-u", rts, rid, "--local"], wlog, ROOT)
            rec["wf"] = {"state": "have, stops re-read" if not wf_needs_stops(wfp) else "have, no stop", "rc": rc,
                         "line": line, "s": secs}
        else:
            rec["wf"] = {"state": "have"}
        if a.sweep_only:
            rec["lb"] = {"state": "have" if os.path.exists(lbp) else "none (sweep only)"}
        elif not os.path.exists(lbp):
            cmd = [py, "-u", ris, rid, "--stretch", "lb"] + (["--allow-gap-tape"] if a.allow_gap_tape else [])
            rc, line, secs = step(cmd, os.path.join(out, "logs", "%s_lb.log" % rid), ROOT)
            rec["lb"] = {"state": "built" if os.path.exists(lbp) else "refused/skipped", "rc": rc, "line": line,
                         "s": secs}
        else:
            rec["lb"] = {"state": "have"}
        try:
            doc, label, summ = sweep(S, rid, ser)
        except Exception as e:
            doc, label, summ = None, "sweep FAILED", "%s: %s" % (type(e).__name__, str(e)[:300])
        try:
            where = store.put(rid, doc) if doc is not None else "nothing to store"
        except Exception as e:
            where = "store FAILED %s: %s" % (type(e).__name__, str(e)[:200])
        rec["sizing"] = {"label": label, "summary": summ, "store": where}
        rec["secs"] = round(time.time() - t0)
        rec["end"] = now()
        with LOCK:
            with open(resp, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            prog["done"] += 1
            prog["running"].pop(rid, None)
            k = "%s/%s" % (r["cls"], label)
            prog["counts"][k] = prog["counts"].get(k, 0) + 1
            prog["updated"] = now()
            with open(os.path.join(out, "progress.json"), "w") as f:
                json.dump(prog, f, indent=1)
            copy_back(ret, out, rid)
        say("#%s %s %s | wf %s | lb %s | %s | %s | %ds" % (rid, r["cls"], r["strategy"], rec["wf"]["state"],
                                                          rec["lb"]["state"], label, where, rec["secs"]))

    def worker():
        while True:
            try:
                r = q.get_nowait()
            except queue.Empty:
                return
            with LOCK:
                prog["running"][r["run"]] = now()
            try:
                one(r)
            except Exception as e:
                say("#%s CRASHED %s: %s" % (r["run"], type(e).__name__, e))

    ths = [threading.Thread(target=worker, daemon=True) for _ in range(a.streams)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    prog["finished"] = now()
    with open(os.path.join(out, "progress.json"), "w") as f:
        json.dump(prog, f, indent=1)
    if ret:
        try:
            shutil.copyfile(os.path.join(out, "progress.json"), os.path.join(ret, "progress.json"))
            with open(os.path.join(ret, "DONE.txt"), "w") as f:
                f.write("finished %s\n" % now())
        except OSError:
            pass
    say("ALL DONE: %s" % json.dumps(prog["counts"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
