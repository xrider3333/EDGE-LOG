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

WRITES: only runs/<id>/series/sizing. Default = add. A sizing doc that is there is replaced only when (1) the new one
was made from the trade lists SAVED for the run now (their trades_id) and the old one was not, (2) it covers more
stretches than the old one (e.g. the walk-forward too, not only the lockbox), or (3) with --replace-refused: a 'refused'
doc by a SIZED one (never by another refused doc). In all three a doc made from another copy of a saved list is kept
out: with every stop saved the list must be the same one, with stops missing it must hold the same trades.
Where: --snapshot given (a PC without the store, e.g. the desktop) -> Firestore; else the PC store (the Razer: the
store is the master, Firestore follows). --no-store writes nothing. No run doc, series doc, master or registry write.

RUNS FROM ANY CLONE (the desktop's D: checkout): the tool finds its own checkout; data paths come from env or flags:
  EDGELOG_SHARED      the data checkout: augur_uploads, optimizer_history.db, the git dir --pin cuts worktrees from
  --replay-wt         pinned / overlay worktrees (EDGELOG_REPLAY_WT; default C:/EdgeLog/replay_wt; desktop D:\...)
  --tape-dirs         extra dated-tape folders (EDGELOG_TAPE_DIRS), searched before the house ones
  --snapshot          a runs_snapshot.db (copied into --out; the LB reads run docs from it, the PC store untouched)

    python tools/sizing_backfill.py --runs 335,443 --dry
    python tools/sizing_backfill.py --runs <ids> --out <folder holding series\> --sweep-only --replace-refused
        (the Razer's store step for a desktop pass run with --no-store: the PC store stays the master)
    python tools/sizing_backfill.py --runs <pack>\runs.json --snapshot <pack>\runs_snapshot.db --out D:\sz\out ^
           --replay-wt D:\EdgeLog\replay_wt --return-dir "I:\My Drive\EdgeLog-data\jobs_out\<job>" --replace-refused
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


def decide_store(existing, doc, replace_refused, saved=None):
    """-> 'add' | 'replace' | 'keep': add when nothing is there; replace a REFUSED doc by a SIZED one only with
    --replace-refused; replace a doc made from an older trade list only by one made from the lists saved for the run
    now. saved() -> {"wf": id, "lb": id} of those lists as Store.saved_ids names them. Whatever the reason to replace: a doc
    made from another copy than a saved list never replaces anything (12-24 review)."""
    if existing is None:
        return "add"
    was, now = existing.get("of") or {}, (doc or {}).get("of") or {}
    have, new = set(existing.get("st") or {}), set((doc or {}).get("st") or {})
    from augur_engine.risk_sizing import same_trades
    sized = (doc or {}).get("state") != "refused"
    up = replace_refused and existing.get("state") == "refused" and sized
    # an LB-only read (written by the IS / LB series step before the WF replay existed) is replaced by a read that
    # also covers WF: owner 12-13, runs 595-600 kept a 1F with no walk-forward because the full read was 'left alone'
    wider = existing.get("state") != "refused" and sized and have < new
    newer = bool(saved and now and have <= new and any(was.get(k) != v for k, v in now.items()))
    if not (up or wider or newer):
        return "keep"
    ids = (saved() or {}) if saved and now else {}
    for k, v in now.items():
        i = ids.get(k)
        if i and not (same_trades(v, i) if i.endswith("-") else v == i):
            return "keep"
    return "replace" if up or wider or all(ids.get(k) == v for k, v in now.items()) else "keep"


def list_name(d):
    """The name of a saved list, worked out from its trades (lists saved before 12-24 carry none). A list that misses a stop
    gives "<trades>-": a table can only come from another replay of the same trades. None = no list, or not known."""
    from augur_engine.risk_sizing import trades_id
    d = d or {}
    tr = d.get("trades") or {}
    if tr.get("p"):
        r = tr.get("r") or []
        i, full = trades_id(tr), len(r) == len(tr["p"]) and all(v is not None and float(v) > 0 for v in r)
    else:                                       # a list saved in parts: its head carries the name and the counts
        i, full = d.get("trades_id"), (d.get("risk_n") or 0) >= (d.get("n_trades") or 0)
    return i if full or not i else i.split("-")[0] + "-"


class Store:
    """Where the sizing doc goes: 'firestore' (create(); a doc that is there replaced only by decide_store), 'pc' (the PC
    store via tools.fs_mirror, merge=False) or None (nothing). lists = the folder of the SAVED walk-forward lists (never
    this tool's own OUT/series, which main() makes the series folder of everything it starts)."""

    def __init__(self, kind, replace_refused, lists=RUN_SERIES):
        self.kind, self.replace, self.lists = kind, replace_refused, lists
        self.db = None
        if kind == "firestore":
            from tools import run_trades_series as T
            self.db = T._db()

    def saved_ids(self, rid):
        """list_name of the walk-forward and lockbox lists saved for the run (None where there is none)."""
        out = {}
        if self.kind == "pc":
            from tools import fs_mirror as M
            con = M.connect()
            try:
                out["lb"] = list_name(M.get(con, "runs/%s/series/lb" % rid))
            finally:
                con.close()
            try:                                # the walk-forward list is not in the PC store: its file is the copy
                with open(os.path.join(self.lists, "%s_wf.json" % rid), encoding="utf-8") as fh:
                    out["wf"] = list_name(json.load(fh))
            except (OSError, ValueError):
                out["wf"] = None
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
                act = decide_store(M.get(con, path), doc, self.replace, lambda: self.saved_ids(rid))
                if act == "keep":
                    return "exists - left alone"
                M.put(con, path, doc, "sizing_backfill", merge=False)
                return ("ADDED " if act == "add" else "REPLACED ") + path + " (PC store)"
            finally:
                con.close()
        from tools.fs_mirror import UID
        ref = (self.db.collection("users").document(UID).collection("runs").document(str(rid))
               .collection("series").document("sizing"))
        try:
            ref.create(doc)
            return "ADDED " + path
        except Exception as e:
            if not ("exist" in str(e).lower() or type(e).__name__ in ("AlreadyExists", "Conflict")):
                return "store FAILED %s: %s" % (type(e).__name__, str(e)[:200])
        snap = ref.get()
        act = decide_store(snap.to_dict() if getattr(snap, "exists", False) else None, doc, self.replace,
                           lambda: self.saved_ids(rid))
        if act != "replace":
            return "exists - left alone"
        ref.set(doc)
        return "REPLACED " + path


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
                    help="replace an existing REFUSED sizing doc with a SIZED one (default: add only)")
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
    store = Store(kind, a.replace_refused, lists)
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
