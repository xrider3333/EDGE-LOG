# -*- coding: utf-8 -*-
"""api/fs_local.py -- makes a runner process keep the LOCAL store (tools/fs_mirror.py) current, and
lets it stop re-sending writes that change nothing.

Owner direction 2026-11-29: the local store on the PC is the top of the stack and Firestore follows
it. The runner has ~170 call sites that write Firestore; rather than edit each, this hooks the
Firestore SDK's own write path in this process (the same place api/fs_usage.py counts):

  WRITE-THROUGH ("write_through"): every set / merge / update / delete this process commits under
    users/{uid}/ is also applied to the local store right after the commit succeeds, so the local
    store always has what the runner wrote - with no Firestore read. Firestore gets exactly what it
    got before.

  UNCHANGED-WRITE FILTER ("dedupe"): a BATCHED set whose content is byte-for-byte what this PC last
    sent for that doc, less than 24 h ago, is not sent again. This is the 11-26 pattern: one process
    made 48.5k writes in blocks of 400 by re-sending the same docs every pass. Rules that keep it
    safe:
      * only batch.set() on a plain WriteBatch - never a transaction, never a single doc.set(),
        never update() or delete(); those always go through;
      * a doc is re-sent at least once every 24 h even if unchanged, so a field someone else removed
        is re-asserted daily (paper.py's roll-artifact mark relies on being re-asserted);
      * server-timestamp fields do not count as a change (a doc whose only difference is a fresh
        createdAt is unchanged);
      * a failed commit records nothing, so the next pass sends everything again.
    What it gives up: between two re-sends (max 24 h) the runner no longer overwrites a change made
    to that doc from somewhere else.

  LOCAL-FIRST STATUS DOCS ("throttle"): a status doc the runner rewrites every minute (a heartbeat)
    is written to the local store EVERY time, but sent to Firestore only when its real content
    changed or `every` seconds have passed since the last send. Per doc:
      "throttle": {"control/quiet_status": {"every": 150, "ignore": ["runner_seen_at"]}}
    `ignore` names the top-level fields that change on every write (clocks) and so do not count as
    a change. Only whole-doc set() outside a transaction is ever held back. Firestore is then at
    most `every` seconds behind the PC for that doc - keep `every` under each reader's stale limit.

  "server" / "publish": the primary runner also hosts the local HTTP server and the one publisher
    (tools/fs_mirror_server.py). "standalone" (store scope 12-15): the HTTP server is its own
    process instead; the runner only guards it (launches it when nothing answers 8791, serves 8791
    itself after GUARD_GRACE if it still does not). Publisher + live feed stay here either way.

SWITCHES: <EDGELOG_HOME>/fs_mirror/config.json  {"server": true, "publish": true,
  "write_through": true, "dedupe": false}  - every switch defaults to OFF, so this file is inert
  until the config says otherwise. EDGELOG_FS_LOCAL=0 turns everything off regardless.
Nothing here may ever break a write: every local step is wrapped, and on any error the original
SDK call still runs.
"""
from __future__ import annotations

import atexit
import hashlib
import json
import os
import sqlite3
import sys
import threading
import time

_TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
DEDUPE_MAX_AGE = 86400.0
STATS = {"recorded": 0, "skipped": 0, "throttled": 0, "errors": 0}
TKEY = "~throttle/"                     # fingerprint key space of the local-first status docs
_state = {"installed": False, "cfg": {}}
_tl = threading.local()


def _fm():
    if _TOOLS not in sys.path:
        sys.path.insert(0, _TOOLS)
    import fs_mirror
    return fs_mirror


def config():
    cfg = {"server": False, "publish": False, "write_through": False, "dedupe": False, "live": False,
           "local_reads": False, "standalone": False, "throttle": {}}
    if os.environ.get("EDGELOG_FS_LOCAL") == "0":
        return cfg
    if "pytest" in sys.modules and not os.environ.get("EDGELOG_FS_MIRROR_DB"):
        return cfg                      # a test never touches the real store
    try:
        p = os.path.join(os.path.dirname(_fm().db_path()), "config.json")
        with open(p, encoding="utf-8") as f:
            for k, v in (json.load(f) or {}).items():
                if k == "throttle":
                    cfg[k] = _throttle_cfg(v)
                elif k in cfg:
                    cfg[k] = bool(v)
    except Exception:
        pass
    return cfg


# ---- the runner's own READS, answered from this PC ------------------------------------------------
# coll() hands a runner read site a read-only stand-in for users/{uid}/<collection> that is served
# from the PC's data, or None - and None always means "read Firestore exactly as before". It says
# None when: the switch is off (config "local_reads"), the uid is not the owner's, the collection's
# live feed has not been stamped healthy in the last LIVE_MAX_AGE seconds (kind="live") or was last
# read whole more than max_age_h ago (kind="held"), anything at all goes wrong, or - once every
# `backstop` seconds per call site - on purpose, so each site still does a real Firestore read now
# and then and a feed that died quietly cannot hide a change for long.
LIVE_MAX_AGE = 150.0
READS = {"pc": 0, "firestore": 0}
_RD = threading.local()
_RD_NEXT = {}
_CFG_AT = [0.0, None]


def _cfg_cached(ttl=30.0):
    import time as _t
    if _CFG_AT[1] is None or _t.time() - _CFG_AT[0] > ttl:
        _CFG_AT[0], _CFG_AT[1] = _t.time(), config()
    return _CFG_AT[1]


def coll(db, uid, name, kind="live", tag="", backstop=1800.0, max_age_h=30.0):
    import time as _t
    try:
        if os.environ.get("EDGELOG_LOCAL_READS") == "0" or not _cfg_cached().get("local_reads"):
            return None
        fm = _fm()
        if uid != fm.UID:
            return None
        now = _t.time()
        if backstop:
            k = (name, tag)
            if now >= _RD_NEXT.setdefault(k, now + backstop):
                _RD_NEXT[k] = now + backstop
                READS["firestore"] += 1
                return None
        con = getattr(_RD, "con", None)
        if con is None:
            con = _RD.con = fm.connect()
        if kind == "live":
            r = con.execute("SELECT at FROM live WHERE coll=?", (name,)).fetchone()
            if not r or now - r["at"] > LIVE_MAX_AGE:
                return None
        else:
            r = con.execute("SELECT at FROM pulls WHERE coll=?", (name,)).fetchone()
            if not r or now - (r["at"] or 0) > max_age_h * 3600.0:
                return None
        READS["pc"] += 1
        return fm._Ref(con, name, db.collection("users").document(uid).collection(name))
    except Exception:
        return None


def doc_get(db, uid, name, doc_id, kind="live", tag="", absent_ok=False, **kw):
    """(snapshot, from_pc) for users/{uid}/<name>/<doc_id>. The PC answers when coll() allows it AND
    it holds the doc; a doc the PC does not hold is asked of Firestore - unless absent_ok, for a
    collection whose live feed carries EVERY doc (control, meta, board, trades, missed_trades,
    lessons): there "not on the PC" means "not in Firestore" and no read is needed to learn it."""
    lc = coll(db, uid, name, kind=kind, tag=tag or doc_id, **kw)
    if lc is not None:
        try:
            s = lc.document(doc_id).get()
            if s.exists or (absent_ok and kind == "live"):
                return s, True
        except Exception:
            pass
    return db.collection("users").document(uid).collection(name).document(doc_id).get(), False


def _throttle_cfg(v):
    """{doc path: {"every": seconds, "ignore": [top-level field, ...]}} - anything malformed is dropped."""
    out = {}
    if isinstance(v, dict):
        for p, t in v.items():
            try:
                ev = float(t.get("every", 0))
                if ev > 0 and isinstance(p, str):
                    out[p.strip("/")] = {"every": ev, "ignore": [str(x) for x in (t.get("ignore") or [])]}
            except Exception:
                pass
    return out


def _tfp(rel, e, merge):
    """(rule, fingerprint without the clock fields) for a local-first status doc, else (None, None)."""
    t = (_state["cfg"].get("throttle") or {}).get(rel)
    if not t or not isinstance(e, dict) or not isinstance(merge, bool):
        return None, None
    return t, fingerprint({k: v for k, v in e.items() if k not in t["ignore"]}, merge)


def _con():
    con = getattr(_tl, "con", None)
    if con is None:
        con = _tl.con = _fm().connect()
    return con


def _rel(reference):
    """The doc's path under users/{uid}/, or None for anything else."""
    try:
        fm = _fm()
        pre = "users/%s/" % fm.UID
        p = reference.path
        return p[len(pre):] if p.startswith(pre) else None
    except Exception:
        return None


def _strip_ts(e):
    """The enc()-ed write without its server-timestamp fields (they never count as a change)."""
    if isinstance(e, dict):
        if e.get("__fs__") == "repr" and "server timestamp" in str(e.get("v")).lower():
            return None
        return {k: _strip_ts(x) for k, x in e.items()}
    if isinstance(e, list):
        return [_strip_ts(x) for x in e]
    return e


def fingerprint(e, merge):
    blob = json.dumps(_strip_ts(e), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha1((("M" if merge else "S") + blob).encode("utf-8")).hexdigest()


def _ops(batch):
    ops = batch.__dict__.get("_fsl_ops")
    if ops is None:
        ops = batch.__dict__["_fsl_ops"] = []
    return ops


# A WRITE THE STORE DID NOT TAKE (busy for 30 s, or taken back after 10 s; board 417) used to be counted
# and forgotten: Firestore had it, this PC did not, until the collection's next whole read. It now waits
# here in order and is tried again every few seconds; later writes of this process queue behind it.
RETRY_EVERY, RETRY_MAX = 5.0, 5000
_LATE = {"ops": [], "thread": None}
_LATE_LOCK = threading.RLock()


def _late_log(text):
    try:
        fm = _fm()
        fm._log_wait(fm.db_path(), "pid %d (%s): %s" % (os.getpid(), fm._program(), text))
    except Exception:
        pass


def _names(ops):
    p = sorted({o[0] for o in ops})
    return ", ".join(p[:8]) + (" and %d more" % (len(p) - 8) if len(p) > 8 else "")


def _late_add(ops, why=None):
    """Queue ops; False = the queue was empty and `why` was not given (the caller writes them itself)."""
    with _LATE_LOCK:
        if why is None and not _LATE["ops"]:
            return False
        room = max(0, RETRY_MAX - len(_LATE["ops"]))
        if len(ops) > room:
            _late_log("LOST HERE until the next whole read (Firestore has it): %s" % _names(ops[room:]))
        _LATE["ops"].extend(tuple(o) + (time.time(),) for o in ops[:room])
        if why is not None:
            _late_log("not stored yet, tried again: %s (%s)" % (_names(ops), why))
        if _LATE["thread"] is None:
            _LATE["thread"] = threading.Thread(target=_late_loop, daemon=True, name="fs-local-late")
            _LATE["thread"].start()
        return True


def _late_try(con):
    """Store what waits, oldest first, one doc at a time. A doc someone wrote AFTER our write is left as
    it is (the live feed's copy already holds ours). True = nothing waits any more."""
    while True:
        with _LATE_LOCK:
            if not _LATE["ops"]:
                return True
            path = _LATE["ops"][0][0]
            mine = [o for o in _LATE["ops"] if o[0] == path]
        fm = _fm()
        newer = con.execute("SELECT 1 FROM changes WHERE path=? AND ts>? AND seq>(SELECT MAX(seq)-20000 FROM changes)",
                            (fm.doc_path(path), mine[-1][3])).fetchone()
        if not newer:
            fm.record_many(con, [o[:3] for o in mine])
            STATS["recorded"] += len(mine)
        with _LATE_LOCK:
            _LATE["ops"] = [o for o in _LATE["ops"] if not any(o is m for m in mine)]
        _late_log(("left as it is, a newer write is there: %s" if newer else "stored now: %s") % path)


def _late_loop():
    while True:
        time.sleep(RETRY_EVERY)
        con = None
        try:
            con = _fm().connect()
            if _late_try(con):
                with _LATE_LOCK:
                    if not _LATE["ops"]:
                        _LATE["thread"] = None
                        return
        except Exception:
            STATS["errors"] += 1
        finally:
            if con is not None:
                try:
                    con.close()
                except Exception:
                    pass


def _late_exit():
    """The program ends with writes still waiting: one last try, else their names go to the log."""
    if not _LATE["ops"]:
        return
    try:
        con = _fm().connect()
        try:
            _late_try(con)
        finally:
            con.close()
    except Exception as e:
        _late_log("LOST HERE until the next whole read (Firestore has it): %s (%s)" % (_names(_LATE["ops"]), e))


atexit.register(_late_exit)


def _after_commit(ops, tfps=None):
    """Apply committed writes to the local store and remember what was sent. Never raises."""
    if tfps:
        try:
            _fm().fp_store(_con(), tfps)
        except Exception:
            STATS["errors"] += 1
    if not ops:
        return
    cfg = _state["cfg"]
    try:
        fm, con = _fm(), _con()
        if cfg.get("write_through"):
            three = [(p, op, e) for p, op, e, _fp in ops]
            if not _late_add(three):
                try:
                    STATS["recorded"] += fm.record_many(con, three)
                except sqlite3.OperationalError as e:
                    STATS["errors"] += 1
                    _late_add(three, "%s: %s" % (type(e).__name__, e))
        fps = [(p, fp) for p, _op, _e, fp in ops if fp]
        if fps:
            fm.fp_store(con, fps)
    except Exception:
        STATS["errors"] += 1


def install(cfg=None, log=print):
    """Hook the Firestore SDK write path in this process. Idempotent. Returns the config in force."""
    cfg = dict(cfg if cfg is not None else config())
    _state["cfg"] = cfg
    if _state["installed"] or not (cfg.get("write_through") or cfg.get("dedupe") or cfg.get("throttle")):
        return cfg
    try:
        from google.cloud.firestore_v1 import base_batch, batch as _batch, document as _doc
        from google.cloud.firestore_v1 import transaction as _txn
        fm = _fm()
    except Exception as e:
        log("[mirror] write hook not installed: %s: %s" % (type(e).__name__, e))
        return cfg

    o_set, o_update, o_delete = (base_batch.BaseWriteBatch.set, base_batch.BaseWriteBatch.update,
                                 base_batch.BaseWriteBatch.delete)
    o_commit, o_tcommit, o_docset = (_batch.WriteBatch.commit, _txn.Transaction._commit,
                                     _doc.DocumentReference.set)
    o_docdel = _doc.DocumentReference.delete

    def in_batch(self, rel):
        """This batch already holds a write for that doc: the next one is never skipped. "Unchanged" compares
        with the last SAVED version, not with the write just before it: two DIP trades with one entry time
        share a doc, and on 12-28 the second was skipped, so the first stayed (board 417)."""
        return any(p == rel for p, _op, _e, _fp in self.__dict__.get("_fsl_ops") or ())

    def b_set(self, reference, document_data, merge=False):
        rel = e = fp = None
        try:
            rel = _rel(reference)
            if rel is not None:
                e = fm.enc(document_data)
                t, tfp = (None, None) if isinstance(self, _txn.Transaction) else _tfp(rel, e, merge)
                if t:
                    if (not getattr(_tl, "single", False) and not in_batch(self, rel)
                            and fm.fp_fresh(_con(), TKEY + rel, tfp, t["every"])):
                        self.__dict__["_fsl_skipped"] = self.__dict__.get("_fsl_skipped", 0) + 1
                        STATS["throttled"] += 1
                        _after_commit([(rel, "merge" if merge else "set", e, None)])    # local now
                        return None
                    self.__dict__.setdefault("_fsl_tfps", []).append((TKEY + rel, tfp))
                if isinstance(merge, bool):
                    fp = fingerprint(e, merge)
                    if (_state["cfg"].get("dedupe") and not isinstance(self, _txn.Transaction)
                            and not getattr(_tl, "single", False) and not in_batch(self, rel)
                            and fm.fp_fresh(_con(), rel, fp, DEDUPE_MAX_AGE)):
                        self.__dict__["_fsl_skipped"] = self.__dict__.get("_fsl_skipped", 0) + 1
                        STATS["skipped"] += 1
                        return None
        except Exception:
            STATS["errors"] += 1
            rel = None
        r = o_set(self, reference, document_data, merge)
        if rel is not None:
            _ops(self).append((rel, "merge" if merge else "set", e, fp))
        return r

    def b_update(self, reference, field_updates, option=None):
        r = o_update(self, reference, field_updates, option)
        try:
            rel = _rel(reference)
            if rel is not None and all(isinstance(k, str) for k in field_updates):
                _ops(self).append((rel, "update", fm.enc(field_updates), None))
        except Exception:
            STATS["errors"] += 1
        return r

    def b_delete(self, reference, option=None):
        r = o_delete(self, reference, option)
        try:
            rel = _rel(reference)
            if rel is not None:
                _ops(self).append((rel, "delete", None, None))
        except Exception:
            STATS["errors"] += 1
        return r

    def b_commit(self, *a, **k):
        ops = self.__dict__.pop("_fsl_ops", None)
        tfps = self.__dict__.pop("_fsl_tfps", None)
        skipped = self.__dict__.pop("_fsl_skipped", 0)
        if skipped and not self._write_pbs and not isinstance(self, _txn.Transaction):
            self.write_results = []                 # every set in this batch was unchanged
            return []
        res = o_commit(self, *a, **k)
        _after_commit(ops, tfps)
        return res

    def t_commit(self, *a, **k):
        ops = self.__dict__.pop("_fsl_ops", None)
        res = o_tcommit(self, *a, **k)
        _after_commit(ops)
        return res

    def d_set(self, *a, **k):
        try:                                        # a local-first status doc: local now, Firestore later
            rel = _rel(self)
            if rel is not None and (_state["cfg"].get("throttle") or {}).get(rel) and a:
                merge = k.get("merge", a[1] if len(a) > 1 else False)
                e = fm.enc(a[0])
                t, tfp = _tfp(rel, e, merge)
                if t and fm.fp_fresh(_con(), TKEY + rel, tfp, t["every"]):
                    STATS["throttled"] += 1
                    _after_commit([(rel, "merge" if merge else "set", e, None)])
                    return None
        except Exception:
            STATS["errors"] += 1
        was = getattr(_tl, "single", False)
        _tl.single = True                           # a single doc.set() is never filtered
        try:
            return o_docset(self, *a, **k)
        finally:
            _tl.single = was

    def d_delete(self, *a, **k):                    # doc.delete() commits directly, not via a batch
        r = o_docdel(self, *a, **k)
        rel = _rel(self)
        if rel is not None:
            _after_commit([(rel, "delete", None, None)])
        return r

    _doc.DocumentReference.delete = d_delete
    base_batch.BaseWriteBatch.set = b_set
    base_batch.BaseWriteBatch.update = b_update
    base_batch.BaseWriteBatch.delete = b_delete
    _batch.WriteBatch.commit = b_commit
    _txn.Transaction._commit = t_commit
    _doc.DocumentReference.set = d_set
    _state["installed"] = True
    _state["undo"] = lambda: (setattr(base_batch.BaseWriteBatch, "set", o_set),
                              setattr(base_batch.BaseWriteBatch, "update", o_update),
                              setattr(base_batch.BaseWriteBatch, "delete", o_delete),
                              setattr(_batch.WriteBatch, "commit", o_commit),
                              setattr(_txn.Transaction, "_commit", o_tcommit),
                              setattr(_doc.DocumentReference, "set", o_docset),
                              setattr(_doc.DocumentReference, "delete", o_docdel),
                              _state.update(installed=False))
    log("[mirror] runner writes: local store kept current%s"
        % (" + unchanged batched writes skipped (re-sent every 24 h)" if cfg.get("dedupe") else ""))
    return cfg


def uninstall():
    undo = _state.pop("undo", None)
    if undo:
        undo()


def launch_store():
    """Start the standalone 8791 store through C:\\EdgeLog\\detach.py (a Task Scheduler parent, so
    it outlives this runner and the Claude app). It steps aside if one is already serving."""
    import subprocess
    home = os.environ.get("EDGELOG_HOME") or r"C:\EdgeLog"
    repo = os.path.dirname(_TOOLS)
    subprocess.run([sys.executable, os.path.join(home, "detach.py"), "store8791", "--cwd", repo,
                    "--log", os.path.join(home, "store8791.log"), "--",
                    sys.executable, "-u", os.path.join("tools", "fs_mirror_server.py"), "--port", "8791", "--wait"],
                   capture_output=True, text=True, timeout=60, check=True)


def start(db, primary=True, log=print):
    """Called once by the runner after its Firestore client exists. Never raises."""
    try:
        cfg = install(log=log)
        if primary and (cfg.get("server") or cfg.get("publish")):
            if _TOOLS not in sys.path:
                sys.path.insert(0, _TOOLS)
            import fs_mirror_server as srv
            if cfg.get("server") and cfg.get("standalone"):
                srv.guard(launch_store, log=log)        # the store is its own process; the runner keeps it up
                log("[mirror] local server: standalone process (runner guard ON, fallback = serve here)")
            elif cfg.get("server"):
                srv.serve_in_thread(log=log)
            if cfg.get("publish"):
                threading.Thread(target=srv.publish_loop, args=(db,),
                                 kwargs={"log": log, "live": bool(cfg.get("live"))},
                                 daemon=True, name="fs-mirror-publish").start()
                log("[mirror] publisher: ON (changed docs only, every %gs)" % srv.PUBLISH_EVERY)
        return cfg
    except Exception as e:
        log("[mirror] not started: %s: %s" % (type(e).__name__, e))
        return {}
