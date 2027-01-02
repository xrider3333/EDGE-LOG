"""Local job runner — bridges a job queue to augur_engine. Compute stays on THIS PC.

The web frontend (EDGELOG) enqueues a backtest job; this runner (running on your
machine) picks it up, runs the engine against your local data, and writes the result
back. Two queue backends:

  • LocalQueue (default, no credentials) — watches augur_jobs/*.json. Lets you test
    the full enqueue -> engine -> result flow with zero setup.
  • FirestoreQueue — polls a Firestore 'backtests' collection for status=='queued'
    docs and writes results back. Needs a Firebase service-account key (download from
    the Firebase console; pass --cred path or set GOOGLE_APPLICATION_CREDENTIALS).
    THE AUTH GATE: it only runs jobs whose `uid` is in --allow-uid, so a random web
    visitor can't trigger code on your PC.

Run:  python -m api.runner                         # local test mode, one pass
      python -m api.runner --watch                 # local, keep polling
      python -m api.runner --firestore --cred sa.json --allow-uid <your-firebase-uid>

Job doc fields (in):  strategy, instrument, timeframe, session, source, params,
                      cost_pts, return_trades, status='queued'[, uid]
Result fields (out):  status='done'|'error', result{...}|error, finishedAt

FIRESTORE SELF-HEAL (2026-10-07, api/fs_heal.py). A long-lived runner can lose Firestore and
never get it back on its own (10-07: every call in all five processes failed for 3 h 20 min
with "503 failed to connect ... tcp handshaker shutdown / socket is null" while a fresh python
connected at once; a fleet restart fixed it instantly). Every Firestore call site below reports
to fs_heal.HEALTH; a monitor thread (_start_fs_heal) probes while calls fail, REBUILDS the
client after 10 min of nothing but failures (FirestoreQueue.db is an fs_heal.FirestoreHandle,
so every holder moves to the new client at once and the listeners are re-attached), and after
10 more minutes RESTARTS the process - exit 75, its replacement started first through the same
detached launchers tools/fleet_restart.py uses - but ONLY when it holds no job
(fs_heal.JOB_SLOT, held by run_once from the claim to the save) and the network itself is up.
A runner holding a job never exits: the job keeps computing (its control reads are skipped
while Firestore is down) and a result that finishes mid-outage waits up to 30 min for the
connection before the normal save. See api/fs_heal.py's docstring for every rule.
"""
import os
import sys
import json
import time
import datetime
import glob
import argparse
import random
import socket
import uuid
import threading
import collections
import numbers
try:
    import psutil as _psutil   # liveness (is the claiming runner alive?) + free-memory guard
except Exception:              # pragma: no cover - degrade to the timestamp-only rules
    _psutil = None

import augur_engine as ae
from augur_engine import trial_cache as TC
from .util import json_safe, pack_command_result
from . import dupe_guard
from . import fs_heal
try:                                    # per-stretch Firestore sub-tallies (api/fs_usage.py "sections")
    from .fs_usage import section as _fs_section
except Exception:                       # the counter must never break the runner
    import contextlib as _ctxl

    def _fs_section(_name):
        return _ctxl.nullcontext()
try:
    from . import paper as _paper
except Exception as _e:
    _paper = None
    print(f"[paper] import skipped: {type(_e).__name__}: {_e}")
try:
    from . import qqq_paper_publish as _qqq_paper
except Exception as _e:
    _qqq_paper = None
    print(f"[qqq_paper] import skipped: {type(_e).__name__}: {_e}")
try:
    from . import qqq_exec as _qqq_exec
except Exception as _e:
    _qqq_exec = None
    print(f"[qqq_exec] import skipped: {type(_e).__name__}: {_e}")
try:
    from . import cloud_signal as _cloud_signal
except Exception as _e:  # pragma: no cover
    _cloud_signal = None
    print(f"[cloud_signal] import skipped: {type(_e).__name__}: {_e}")
try:
    from . import etf_book_shadow as _etfbook
except Exception as _e:
    _etfbook = None
    print(f"[etfbook] import skipped: {type(_e).__name__}: {_e}")
try:
    from . import spy_daily as _spy_daily
except Exception as _e:
    _spy_daily = None
    print(f"[spy-daily] import skipped: {type(_e).__name__}: {_e}")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS_DIR = os.path.join(ROOT, "augur_jobs")

# Safety-backstop cadence for the Firestore queue listener (item #36, listener
# conversion): even with on_snapshot listeners live, re-run the plain queued-docs
# poll this often in case the watch channel wedges silently (this has happened
# before on the web client side — see MEMORY "EDGELOG cmd-channel lessons").
LISTENER_BACKSTOP_SEC = 600.0
# How often the data-freshness watchdog republishes meta/data_health (api/data_health.py).
HEALTH_SEC = 3600.0
# How often the PC-load chip's doc is refreshed (api/pc_load.py). A glance, not a monitor.
_PC_LOAD_SEC = 60.0
# How often the NinjaTrader bridge watchdog republishes meta/nt_bridge (api/nt_bridge_pub.py).
BRIDGE_SEC = 300.0


def _run_deferred_refresh(busy, start, tag, sleep=time.sleep, poll=15.0, max_wait=6 * 3600.0):
    """QUIET: run a deferred refresh once quiet ends. If the previous refresh is still busy,
    wait for it on a side thread instead of dropping the deferred run (the 'skipped' path)."""
    if not busy.is_set():
        start(tag)
        return

    def _wait():
        waited = 0.0
        while busy.is_set() and waited < max_wait:
            sleep(poll)
            waited += poll
        print(f"[{tag}] deferred refresh starting after the previous one finished")
        start(tag)
    threading.Thread(target=_wait, daemon=True, name="deferred-refresh").start()


def _bridge_watchdog_thread(db, uids, stop=None):
    """Publish meta/nt_bridge + its dead-man's-switch on a THREAD of their own.

    WHY (owner 2026-08-24: "says system is down" -- it was not). Both publishers used
    to sit in the runner's main poll loop, and that same loop EXECUTES backtest jobs
    inline. So a long validate pinned the loop for as long as it ran, nothing
    republished, and after 15 minutes the dead-man's switch fired CRITICAL: "NinjaTrader
    /bridge/PC may be down while a strategy is supposed to be trading live." Measured
    that morning: heartbeat 60 minutes stale while NinjaTrader was up, connected, and all
    three strategies were Realtime and flat. Nothing was wrong.

    The flaw is structural, not a tuning problem. A watchdog hosted inside the process it
    watches cannot tell "the runner died" from "the runner is busy" -- and a CRITICAL that
    fires on every long backtest is one the owner learns to ignore, which costs us the
    real alarm too. On its own thread the distinction is restored: the heartbeat only goes
    stale if the runner is genuinely dead or wedged.

    Deliberately defensive -- this must never take the runner down with it:
      * every pass is wrapped; a publish failure is printed and the loop continues.
      * daemon thread, so it can never hold up shutdown.
      * Firestore's client is thread-safe, and both publishers only write their own
        single doc, so this shares `db` with the main loop without coordination.
    """
    while stop is None or not stop.is_set():
        try:
            from api import nt_bridge_pub
            for u in uids:
                nt_bridge_pub.publish(db, u)
        except Exception as e:
            print(f"[nt-bridge] skipped: {type(e).__name__}: {e}", flush=True)
        try:
            from api import nt_heartbeat
            for u in uids:
                nt_heartbeat.publish(db, u)
        except Exception as e:
            print(f"[nt-heartbeat] skipped: {type(e).__name__}: {e}", flush=True)
        if stop is not None:
            if stop.wait(BRIDGE_SEC):
                return
        else:
            time.sleep(BRIDGE_SEC)
# How often the execution reviewer polls /executions for new fills (api/nt_exec_review.py).
# Much tighter than BRIDGE_SEC -- fills need to feel "immediate," not once-per-5-minutes.
EXEC_REVIEW_SEC = 45.0
# 9am ET roster preflight window (api/nt_preflight.py) -- one check per weekday morning.
PREFLIGHT_TZ = "America/New_York"
PREFLIGHT_START_HHMM = (9, 0)
PREFLIGHT_END_HHMM = (9, 20)
# Nightly NT backup window, LOCAL time (api/nt_backup.py) -- one snapshot per day.
BACKUP_START_HHMM = (21, 0)
BACKUP_END_HHMM = (21, 20)

# Commands the parallel CommandThread (see below) is allowed to serve WHILE a backtest
# job is running in the main loop. Only cheap/pure reads — reconcile (re-runs the engine)
# and the Library file-ops (process_command) can mutate or be heavy, so they stay on the
# main loop as before. FirestoreQueue.run_commands() skips any queued doc whose action is
# in this set so the two loops never race to claim the same doc.
# similar_setups is CPU-heavy (a chunked NxN-ish correlation pass over thousands of
# trades) but still a pure read — no engine job state touched — so it belongs here too,
# same as get_bars/get_blotter: served in parallel, never queued behind a running job.
# config_trades (api/configs.py) is the same shape again — one champion re-run + a gate
# scoring pass, no engine job state touched — the per-trade GATE/TILT/HYBRID blotter.
READONLY_ACTIONS = {"get_bars", "get_blotter", "similar_setups", "config_trades"}

# ── Firestore doc/batch size guard ──────────────────────────────────────────
# Triggered by a real production failure (2026-08-13): job doc
# 'backtests/g2iIT39Xnfuxcc69keQw' was 1,114,777 bytes -- over Firestore's hard
# 1,048,576-byte-per-document cap -- so the write at run_once()'s ref.update(patch)
# raised, the exception was swallowed by the "[queue] skipped" catch-all, and the
# job was left stuck on status='running' forever with its result never saved. A
# batched startup sync separately blew Firestore's 10 MiB per-request batch cap
# ("[sync-runs] startup skipped ... 11,534,336 bytes"). shrink_to_fit() below is
# applied to both single-doc save paths (the job doc in FirestoreQueue.run_once and
# the Runs-history doc in FirestoreQueue._persist_run); sync_runs additionally
# chunks its batch by bytes, not just doc count.
FIRESTORE_DOC_LIMIT = 1_048_576
DOC_SIZE_BUDGET = 950_000        # ~10% margin below the hard 1 MiB cap
BATCH_BYTE_BUDGET = 9_000_000    # margin below the hard 10 MiB batch-commit cap

# Field names that hold long per-bar/per-config arrays -- found anywhere in a result
# doc, at any nesting depth -- and are safe to downsample before anything else, since
# a big Auto-Validate/Book/grid result is almost entirely made of these.
_CURVE_KEYS = ("equity", "equity_top", "win_dist", "win_dist_wf", "win_dist_lb", "win_dist_is",
               "wf_alt_folds")
# Per-config population arrays: capped to the top-N configs by PnL/score (stage 2).
_POPULATION_KEYS = ("dist", "points", "top", "top10_results", "equity_top")
# Substrings of top-level keys that are NEVER trimmed by any stage -- champion
# stats/curves + WF/lockbox numbers are what a saved run is judged by.
_PROTECTED_KEY_HINTS = (
    "best", "champ", "validate", "lockbox", "book", "wf_", "wfe",
    "id", "timestamp", "strategy", "instrument", "timeframe", "scope", "status",
    "finishedAt", "elapsed_s", "error", "n_combos", "n_valid", "n_evaluated",
    "days_in_test", "dsr", "mc", "cache_reuse", "data_source", "source_name",
    "famKey", "famSeq",
)


def _is_protected_key(k) -> bool:
    kl = str(k).lower()
    return any(h in kl for h in _PROTECTED_KEY_HINTS)


# ── WEB-OWNED RUN FIELDS (confirmed live 2026-09-16) ─────────────────────────────
# The owner curates these three straight from the browser -- index.html's
# _toggleStar/_toggleArch write {starred:nv}/{archived:nv} and the note prompt writes
# {note:nv}, all via runsRef.doc(id).update({...}), i.e. Firestore is their ONLY
# source of truth. `starred` and `note` are also columns in optimizer_history.db
# (legacy: the old Streamlit app's save_run() still inserts starred=0/note='' on every
# new row and has its own local toggle-star button -- optimizer.py's save_run/around
# line 489), so a synced run doc ALWAYS carries some value for them, usually stale.
# `archived` has no local column at all -- the local doc never carries it.
#
# sync_runs() below pushes with batch.set(doc, merge=True): merge=True means a key
# ABSENT from `doc` leaves Firestore's existing value untouched, but a key PRESENT in
# `doc` overwrites it -- so shipping the local starred/note here overwrote the owner's
# web edits on every runner boot. 11 runs the owner had unstarred in the web came back
# starred this way. Dropping these keys from the outgoing doc (not just leaving them
# out of a hand-built dict, since they arrive for free via `SELECT *`) fixes it with
# ZERO extra Firestore reads -- no read-before-write needed, Firestore's merge does the
# preserving on its own once the key is simply not in the payload.
_WEB_OWNED_RUN_FIELDS = ("starred", "note", "archived")


def _corrected_run_ids():
    """Ids of stored runs whose figures were corrected or re-run later: sync_runs must never put the
    old figures of optimizer_history.db back over them (board 414: at every start #118-#121 got their
    leaked 2026-07 results back). Read from the PC's store, no Firestore read. Empty set when this
    machine keeps no store; None when it does but cannot be read - the caller then pushes nothing,
    which costs nothing: the old table has had no new run since #125."""
    from . import fs_local as _fl
    if not _fl.config().get("write_through"):
        return set()
    try:
        con = _fl._fm().connect()
        try:
            rows = con.execute("SELECT id, data FROM docs WHERE coll='runs'").fetchall()
        finally:
            con.close()
        if not rows:
            return None
        out = set()
        for rid, data in rows:
            if any(k in ("repaired", "rerun_of") or k.startswith("corrected_") for k in json.loads(data)):
                out.add(str(rid))
        return out
    except Exception:
        return None


def _fs_value_size(v) -> int:
    """Firestore's documented storage size of one value: string = UTF-8 bytes + 1,
    number / timestamp = 8, boolean / null = 1, array = sum of its elements, map = sum of
    (key UTF-8 bytes + 1 + value). numpy scalars and arrays count like their Python twins."""
    if v is None or isinstance(v, bool) or type(v).__name__ in ("bool_", "bool8"):
        return 1
    if isinstance(v, (numbers.Number, datetime.datetime, datetime.date)):
        return 8
    if isinstance(v, str):
        return len(v.encode("utf-8", "replace")) + 1
    if isinstance(v, dict):
        return sum(len(str(k).encode("utf-8", "replace")) + 1 + _fs_value_size(x) for k, x in v.items())
    if isinstance(v, (list, tuple)) or type(v).__name__ == "ndarray":
        return sum(_fs_value_size(x) for x in v)
    if isinstance(v, (bytes, bytearray)):
        return len(v)
    return len(str(v).encode("utf-8", "replace")) + 1


def _doc_size(doc) -> int:
    """Firestore-encoded size of `doc`, by Firestore's own size rules, plus a fixed
    allowance for the document name and the 32-byte per-document overhead.
    Until 2026-09-25 this was len(json.dumps(doc)), which UNDER-counts numbers: a price
    like 12.5 is 4 characters of JSON but 8 bytes in Firestore. On a numeric-heavy
    Auto-Validate (CBU-Q, burned run id #426) the JSON proxy read under the 950,000
    budget, no shrink stage ran, and Firestore refused the run doc at 1,049,722 bytes -
    the finished run never reached Runs history."""
    try:
        return _fs_value_size(doc) + 32 + 200
    except Exception:
        return 0


def _downsample_list(lst, cap):
    """Even-index stride down to <= cap elements, always keeping the first and last
    (same shape as augur_engine.history._downsample_equity, generalized to any list)."""
    if not isinstance(lst, list) or len(lst) <= cap or cap < 2:
        return lst
    step = len(lst) / (cap - 1)
    idx = sorted({min(len(lst) - 1, round(i * step)) for i in range(cap - 1)} | {len(lst) - 1})
    return [lst[i] for i in idx]


# A trade-dollar array and its excursion arrays describe THE SAME TRADES, position for
#   position, and the run report pairs them that way. _CURVE_KEYS above lists win_dist,
#   win_dist_wf, win_dist_lb and win_dist_is but no mae/mfe/won key, so stage 1 used to
#   stride the dollars down and leave the excursions where they were. On run #384 that
#   turned 600 walk-forward dollars into 400 while 600 excursions stayed 600, and the
#   report then paired position i of one with position i of the other: every dot on the
#   2B reach-vs-heat scatter for that stretch plotted one trade's money against a
#   different trade's reach and heat. The saved 'won' flag proves it - it disagreed with
#   the sign of the dollar on 34% of those trades, against 0% on the lockbox arrays that
#   were short enough to be left alone.
# They are shrunk TOGETHER now, by ONE index set, so position i stays one trade.
_PAIRED_DIST = (("win_dist", "mae_mfe"), ("win_dist_wf", "mae_mfe_wf"),
                ("win_dist_lb", "mae_mfe_lb"), ("win_dist_is", "mae_mfe_is"))
_PAIR_SUBKEYS = ("mae", "mfe", "won", "bars", "hold")


def _downsample_idx(n, cap):
    """The index set _downsample_list would keep, so several arrays can share one."""
    if n <= cap or cap < 2:
        return None
    step = n / (cap - 1)
    return sorted({min(n - 1, round(i * step)) for i in range(cap - 1)} | {n - 1})


def _shrink_paired_dists(doc, cap, hits):
    """Stage 0: shrink each (dollars, excursions) pair by one shared index set.

    Only pairs that ARRIVE the same length are touched. If they already differ the
    engine never aligned them and re-cutting either one cannot help - the report has
    its own guard for that case and refuses to pair them at all."""
    if not isinstance(doc, dict):
        return
    for dk, mk in _PAIRED_DIST:
        d, m = doc.get(dk), doc.get(mk)
        if not isinstance(d, list) or not d or not isinstance(m, dict):
            continue
        subs = [k for k in _PAIR_SUBKEYS if isinstance(m.get(k), list)]
        if not subs or any(len(m[k]) != len(d) for k in subs):
            continue                      # not aligned on arrival - leave both alone
        idx = _downsample_idx(len(d), cap)
        if idx is None:
            continue
        before = len(d)
        doc[dk] = [d[i] for i in idx]
        for k in subs:
            m[k] = [m[k][i] for i in idx]
        hits.append((dk + " + " + mk, before, len(idx)))


def _walk_shrink_curves(node, cap, hits):
    """Recursively downsample any _CURVE_KEYS array (or list-of-curves, e.g.
    equity_top) found at any depth to <= cap points. Mutates `node` in place."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in _CURVE_KEYS and isinstance(v, list):
                if v and isinstance(v[0], list):   # list of curves
                    node[k] = [_downsample_list(c, cap) if isinstance(c, list) else c for c in v]
                else:
                    before = len(v)
                    node[k] = _downsample_list(v, cap)
                    if len(node[k]) != before:
                        hits.append((k, before, len(node[k])))
            else:
                _walk_shrink_curves(v, cap, hits)
    elif isinstance(node, list):
        for item in node:
            _walk_shrink_curves(item, cap, hits)


def _population_rank_key(cfg):
    if isinstance(cfg, dict):
        for k in ("total_pnl", "pnl", "score", "net_pnl"):
            if k in cfg:
                try:
                    return float(cfg[k] or 0)
                except Exception:
                    return 0.0
    return 0.0


def _cap_population(node, n, hits):
    """Truncate any _POPULATION_KEYS list-of-configs, anywhere in the tree, to its
    top `n` entries by PnL/score. Mutates `node` in place."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in _POPULATION_KEYS and isinstance(v, list) and len(v) > n:
                before = len(v)
                try:
                    v = sorted(v, key=_population_rank_key, reverse=True)
                except Exception:
                    pass
                node[k] = v[:n]
                hits.append((k, before, n))
            else:
                _cap_population(v, n, hits)
    elif isinstance(node, list):
        for item in node:
            _cap_population(item, n, hits)


def shrink_to_fit(doc, budget=DOC_SIZE_BUDGET, log=print, label="doc", equity_points=400):
    """Shrink a result/run doc that would blow Firestore's 1 MiB per-document limit,
    in defined stages, cheapest/least-destructive first. Champion stats + WF/lockbox
    numbers (anything matching _PROTECTED_KEY_HINTS) are NEVER touched. Mutates and
    returns `doc`. Logs each stage it had to apply -- see the header comment above
    _CURVE_KEYS for the production failure this exists to fix."""
    size0 = _doc_size(doc)
    if size0 <= budget or not isinstance(doc, dict):
        return doc
    # Stage 0: dollars and their excursions first, TOGETHER, so stage 1 finds them
    #   already at cap and leaves them alone instead of cutting one and not the other.
    hits = []
    _shrink_paired_dists(doc, equity_points, hits)
    # Stage 1: downsample every equity/curve array to <= equity_points, first/last kept.
    _walk_shrink_curves(doc, equity_points, hits)
    size1 = _doc_size(doc)
    if hits:
        detail = ", ".join(f"{k} {b}->{a}" for k, b, a in hits)
        log(f"[size-guard] {label} {size0}B -> {size1}B (stage 1: downsampled {detail})")
    if size1 <= budget:
        return doc
    # Stage 2: cap per-config population arrays (dist/points/top/equity_top) to the
    # top-N configs by PnL/score, shrinking N until it fits (floor of 10 configs).
    for n in (150, 100, 60, 30, 15, 10):
        hits2 = []
        _cap_population(doc, n, hits2)
        if not hits2:
            continue
        size2 = _doc_size(doc)
        doc["population_truncated"] = True
        kept = {k: a for k, b, a in hits2}
        log(f"[size-guard] {label} {size1}B -> {size2}B (stage 2: kept top {n} configs "
            f"-- {kept})")
        size1 = size2
        if size1 <= budget:
            return doc
        # else: still oversized -- fall through and try the next, smaller n (each
        # _cap_population call further truncates the already-capped lists in place)
    if size1 <= budget:
        return doc
    # Stage 3 (last resort): drop the heaviest non-protected top-level field(s)
    # entirely until it fits. Champion stats/curves + WF/lockbox numbers are
    # protected (_is_protected_key) and are never dropped.
    dropped = []
    while _doc_size(doc) > budget:
        candidates = [(k, _doc_size(v)) for k, v in doc.items() if not _is_protected_key(k)]
        if not candidates:
            break
        k, _sz = max(candidates, key=lambda kv: kv[1])
        doc.pop(k, None)
        dropped.append(k)
    if dropped:
        doc["population_truncated"] = True
        doc["fields_dropped"] = dropped
        log(f"[size-guard] {label} -> {_doc_size(doc)}B (stage 3: dropped {dropped})")
    return doc


def _anthropic_key():
    """Read the Anthropic API key from local augur_config.json (never from a job doc)."""
    try:
        cfg = json.load(open(os.path.join(ROOT, "augur_config.json"), encoding="utf-8"))
        return cfg.get("anthropic_key") or None
    except Exception:
        return None


def _web_version():
    """EDGELOG's single version number, read off the website (index.html `const VERSION`).
    The runner reports the SAME number as the web app so they always match — deliberately
    NOT optimizer.py's legacy engine version (that file is being retired)."""
    try:
        import re
        head = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read(60000)
        m = re.search(r"const VERSION\s*=\s*'([^']+)'", head)
        return m.group(1) if m else "?"
    except Exception:
        return "?"


class _JobStopped(BaseException):
    """Raised from the progress callback to abort a running job when the web sets
    control='stop'. Subclasses BaseException so process_job's `except Exception`
    (and the engine's per-combo `except Exception`) won't swallow it."""


# identifies THIS runner process in claimedBy, so a shared queue stays auditable
_WORKER_ID = f"runner-{os.getpid()}-{uuid.uuid4().hex[:6]}"

# THE BOX THIS RUNNER IS ON (2026-11-16). A pid only means something on the machine that
#   owns it. The fleet now spans two machines (the Razer + the desktop workers 6-8), and the
#   orphan sweep was reading a DESKTOP claim's pid, failing to find it in the RAZER's process
#   table, and requeuing a healthy job every sweep - twice on GecC04RGdW while its heartbeat
#   was 0 minutes old, after which a second desktop worker claimed the same job. It cuts both
#   ways: an idle desktop sweep would have requeued the Razer's live work. Every claim now
#   stamps the host, and a claim from ANOTHER host is judged on heartbeat age alone.
try:
    _HOST = (socket.gethostname() or "").strip().lower() or None
except Exception:
    _HOST = None

# A WORKER (EDGELOG_WORKER set in its environment) drains jobs ONLY. Shared-state side
#   duties - paper EOD, QQQ paper publish - stay on the primary so two processes never
#   rewrite the same file at once. See the guards in the watch loop below.
_IS_WORKER = bool(os.environ.get("EDGELOG_WORKER"))

# BACKTESTS RUN ON THE DESKTOP (OWNER 2026-12-27: "all backtesting goes to desktop unless my
#   explicit persmion is given"). Every job kind in this queue computes a strategy, so only a
#   runner whose EDGELOG_HOST_TAG is "desktop" claims one. Any other runner leaves it QUEUED,
#   with or without a host field - a click on the site included - unless the job carries
#   ownerRazerOk: true, the owner's own yes for that job. Nothing sets that field by itself.
# HOST PIN (owner 11-20): a job may also name one host (any tag); only a runner with that tag
#   claims it. There is NO fall-back to another machine after a while (the old 6 h rule is gone):
#   the job waits, and after DESKTOP_WAIT_ALERT_MIN minutes with no such runner at work the
#   primary runner says so (_wait_mark, _push_waiting).
DESKTOP_TAG = "desktop"
DESKTOP_WAIT_ALERT_MIN = 30.0
_HOST_TAG = (os.environ.get("EDGELOG_HOST_TAG") or "").strip().lower() or None


def _wait_note(job):
    """What a job left on the queue waits for, in the words the page and the phone line use. A job
    pinned to a machine that is not the desktop is taken by nobody without the owner's yes."""
    want = str((job or {}).get("host") or DESKTOP_TAG).strip().lower()
    if want == DESKTOP_TAG or (job or {}).get("ownerRazerOk") is True:
        return "waits for the %s" % want
    return "pinned to %s, needs your OK" % want


# SITE COMMANDS THAT COMPUTE ONE SAVED STRATEGY (12-27). The page asks and waits for the answer, so
#   they are no queue jobs and the rule above does not reach them. RAZER_COMPUTE_OK is the switch:
#   take a name out and this PC answers that command at once with a plain sentence instead of
#   computing it (the page does not hang). A desktop runner is never refused.
COMPUTE_COMMANDS = frozenset({"get_blotter", "config_trades", "similar_setups", "reconcile"})
RAZER_COMPUTE_OK = frozenset({"get_blotter", "config_trades", "similar_setups", "reconcile"})


def command_refusal(action):
    """None = serve it here; else the result to send back without computing anything."""
    if action not in COMPUTE_COMMANDS or action in RAZER_COMPUTE_OK or _HOST_TAG == DESKTOP_TAG:
        return None
    return {"ok": False, "error": "This computes a strategy and is switched off on this PC."}


def host_pin_verdict(job, my_tag):
    """(claim, reason) for one queued job on this runner. Pure. Permission is the exact value
    True: a text or a 1 written by some script is not the owner's yes."""
    job = job or {}
    want = str(job.get("host") or "").strip().lower()
    mine = str(my_tag or "").strip().lower()
    if want and want != mine:
        return False, "pinned to host %r (this runner is %r)" % (want, mine or "untagged")
    if mine != DESKTOP_TAG and job.get("ownerRazerOk") is not True:
        return False, "%s (this runner is %r, no owner permission on the job)" % (
            _wait_note(job), mine or "untagged")
    return True, ""


# THE RUNNER DOES NOT RUN ON THE CLOUD BOX (2026-09-21). The Oracle box is the Webull paper
#   book's machine (owner 2026-09-20: its one core is for the adapter, not backtests), and
#   every duty a runner takes on was written for the PC. On 2026-09-21 a runner there that
#   nobody meant to start -- the healthcheck timer "restarted" the disabled unit because
#   runner.log had gone quiet, and to systemd a restart of a stopped unit is a start --
#   called itself PRIMARY, because it was the only runner on ITS machine, and for 14 hours:
#   wrote "gate down" over the PC's healthy gate status every 5 minutes (the header's GATE
#   DOWN chip); logged a false 9am NinjaTrader preflight problem; ran a second copy of the
#   cloud signal engine beside edgelog-cloud-signal.service; and claimed two re-validate
#   jobs off the PC's queue on a box that has none of their market data (the ENGU-Q one
#   failed "no master"). A runner there would also answer the web's Library commands
#   against the wrong disk. So main() refuses on EDGELOG_HOST_ROLE=cloud (deploy/cloud's
#   edgelog.env sets it; the PC never does). Backtests on the box would be a design job --
#   market data up there, host-aware claims and orphan checks -- not a switch to flip.
CLOUD_REFUSAL_EXIT = 78   # EX_CONFIG. edgelog-runner.service treats it as a clean stop.


def _cloud_runner_refusal(env=None):
    """The reason this runner must not start on this machine, or None when it may."""
    env = os.environ if env is None else env
    if str(env.get("EDGELOG_HOST_ROLE") or "").strip().lower() != "cloud":
        return None
    return ("runner: NOT starting - this is the cloud box (EDGELOG_HOST_ROLE=cloud). It runs "
            "the Webull paper book only (edgelog-qqq-exec + edgelog-cloud-signal). The job "
            "queue and every PC duty - NinjaTrader and gate status, the 9am preflight, data "
            "health, Library commands - belong to the runner on the PC.")

# ── LIVENESS + ORPHAN VERDICT (2026-09-07) ───────────────────────────────────────
# Three runner restarts on the night of 2026-09-06 (other sessions shipping) each killed
# the job in flight. The boot sweep below only trusted "no write for 60 min", and a job
# killed seconds before the boot has a FRESH doc, so two validates (70% and 44% done)
# sat on status='running' for hours, invisible to the queue. Two signals fix that:
#   * every running job now stamps heartbeat_at every HEARTBEAT_SEC from its own thread,
#     independent of how often the engine reports progress (a long surrogate fit or an
#     LLM call can legitimately go minutes without a progress write);
#   * claimedBy names the runner pid, and psutil can say whether that pid is still an
#     api.runner process on this machine - a claim by a dead process is dead NOW, no
#     waiting for a timestamp to age.
# The sweep runs at boot AND periodically, so a strand is caught without a restart.
HEARTBEAT_SEC = 60.0             # heartbeat_at cadence (each write = one web read)
ORPHAN_HB_STALE_MIN = 4.0        # heartbeat older than this and the worker is gone
ORPHAN_LEGACY_STALE_MIN = 60.0   # no heartbeat field (claim made by pre-09-07 code)
ORPHAN_SWEEP_SEC = 600.0 if _IS_WORKER else 120.0
PROGRESS_WRITE_SEC = 5.0         # at most one progress write per job in this time (board 499)
CTRL_CHECK_SEC = 3.0             # STOP/PAUSE poll cadence inside a running job
CTRL_BACKSTOP_SEC = 60.0         # with the job's listener alive, a real read only this often


class _JobCtrl:
    """The STOP / PAUSE flag of one running job, heard instead of polled (2026-11-29).

    The progress callback used to READ the job document every CTRL_CHECK_SEC to see its `control`
    flag: 1,200 billed reads an hour for every running job (six overnight validates = the whole
    50,000-read day in seven hours), and 3,600 an hour while paused. This listens to the job
    document instead and answers from memory; a real read still happens every CTRL_BACKSTOP_SEC
    in case the listener died quietly. Until the listener has delivered its first snapshot - or if
    it cannot be attached at all (EDGELOG_CTRL_LISTEN=0, an old SDK, a test double) - every call
    is a real read, exactly as before. Never raises from the listener side."""

    def __init__(self, ref):
        self.val, self.live, self.polled, self._watch = None, False, 0.0, None
        if os.environ.get("EDGELOG_CTRL_LISTEN") == "0":
            return
        try:
            self._watch = ref.on_snapshot(self._on)
        except Exception:
            self._watch = None

    def _on(self, snaps, changes=None, read_time=None):
        try:
            for s in snaps or []:
                self.val = (s.to_dict() or {}).get("control")
                self.live = True
        except Exception:
            pass

    def read(self, ref, max_age=CTRL_BACKSTOP_SEC):
        now = time.time()
        if self.live is True and now - self.polled < max_age:
            return self.val
        v = (ref.get().to_dict() or {}).get("control")
        self.polled = now
        self.val = v
        return v

    def close(self):
        w, self._watch, self.live = self._watch, None, False
        try:
            if w is not None:
                w.unsubscribe()
        except Exception:
            pass
MIN_FREE_MEM_BYTES = 2.5 * 1024 ** 3   # do not claim more work below this much free RAM


def log_safe(text):
    """`text` with anything the console cannot encode replaced, instead of an exception.

    WHY (2026-09-26). The master-refresh report lines carry a tick or a warning sign, and
    printing one to a cp1252 console raises UnicodeEncodeError. The refresh call sits inside
    a try/except, so the exception did not just lose ONE line - it threw away the whole
    report and printed "[auto-refresh] skipped: UnicodeEncodeError" after the masters had
    already been written. That is why runner.log has no refresh lines for 2026-09-14, the
    day a contract splice went into every Yahoo-fed master, and why ROLL_AUDIT.md section
    2.7 could only INFER who wrote that day's bars. A guard whose warning cannot be printed
    is not a guard, so every one of those lines goes through here now.
    """
    try:
        enc = (getattr(sys.stdout, "encoding", None) or "utf-8")
        return str(text).encode(enc, errors="replace").decode(enc, errors="replace")
    except Exception:
        return str(text).encode("ascii", errors="replace").decode("ascii")


def book_legs_missing_params(legs):
    """Names of BOOK legs that carry no params - the ones that would silently run the
    strategy FILE's defaults instead of the settings the book card names.

    A book leg is meant to be FIXED: nothing is tuned inside a book run, so the leg's
    params ARE the leg. BOOK #419/#417/#418 (2026-09-25) were queued with the params
    block missing on their first legs and nothing said so - the ENGU-Q leg booked
    2,843 trades / $420,506 where run #396's leg books 1,949 / $603,381, and the card
    still read '#396 + TTIBS'. A leg that genuinely wants the file defaults declares
    it with \"use_defaults\": true, so the intent is on the job doc either way.
    """
    out = []
    for i, leg in enumerate(legs or []):
        if not isinstance(leg, dict) or not leg.get("strategy"):
            continue
        if leg.get("params") or leg.get("use_defaults"):
            continue
        out.append("leg %d (%s)" % (i + 1, leg.get("strategy")))
    return out


_ALIVE_CACHE = {}          # tag -> (checked_at, alive): HOST PIN liveness, re-read at most every 5 min
ALIVE_CACHE_SEC = 300.0


def _pinned_host_alive(col, tag, now_fn=None):
    """Cached per tag for ALIVE_CACHE_SEC (VERIFIER must-fix 11-20): without it every runner
    re-read the whole running list on every poll for every stuck pinned job."""
    want = str(tag or "").strip().lower()
    t = (now_fn or time.time)()
    hit = _ALIVE_CACHE.get(want)
    if hit is not None and t - hit[0] < ALIVE_CACHE_SEC:
        return hit[1]
    alive = _pinned_host_alive_read(col, want)
    _ALIVE_CACHE[want] = (t, alive)
    return alive


def _pinned_host_alive_read(col, tag):
    """True when a runner tagged `tag` holds a running job whose heartbeat is fresh (the only
    liveness signal that crosses machines). One query, made only for a job already past
    DESKTOP_WAIT_ALERT_MIN. A failed read counts as alive: never raise an alarm on a guess."""
    want = str(tag or "").strip().lower()
    try:
        from google.cloud.firestore_v1.base_query import FieldFilter as _FF
        now = datetime.datetime.now(datetime.timezone.utc)
        for sn in col.where(filter=_FF("status", "==", "running")).stream():
            d = sn.to_dict() or {}
            if str(d.get("claimHostTag") or "").strip().lower() != want:
                continue
            hb = d.get("heartbeat_at")
            try:
                if hb is not None and (now - hb).total_seconds() / 60.0 < ORPHAN_HB_STALE_MIN:
                    return True
            except Exception:
                return True
        return False
    except Exception:
        return True


try:
    BOOK_STUCK_ALERT_H = float(os.environ.get("EDGELOG_BOOK_STUCK_ALERT_H") or 6.0)
except ValueError:
    BOOK_STUCK_ALERT_H = 6.0


def _wait_mark(ref, snap, job, note, alive=None, log=print, now=None):
    """Write waitNote, the word the page shows at a queued job, once the job has waited
    DESKTOP_WAIT_ALERT_MIN minutes. The wait counts from the doc's last write, so a job put back on
    the queue starts a new wait (the claim clears the note). `alive`, asked only once the job is old
    enough, keeps a job quiet while its machine is at work. With a precondition, so a job claimed in
    the meantime is not touched. Returns True if it wrote."""
    if job.get("waitNote") == note:
        return False
    try:
        ut = snap.update_time
        age_min = ((now or time.time()) - ut.timestamp()) / 60.0 if ut else None
    except Exception:
        age_min = None
    if age_min is None or age_min < DESKTOP_WAIT_ALERT_MIN or (alive is not None and alive()):
        return False
    try:
        opt = ref._client.write_option(last_update_time=ut) if hasattr(ref, "_client") else None
        ref.update({"waitNote": note, "waitNoteAt": _now_utc()}, **({"option": opt} if opt is not None else {}))
    except Exception as e:
        log(f"  wait note for {snap.id} not written: {type(e).__name__}")
        return False
    job["waitNote"] = note
    return True


def _desktop_lacks(ref, snap, job, what, log=print):
    """A desktop runner that cannot run a job (no data, no code, another build) says so at the job.
    The Razer cannot see that: while the desktop is busy with other jobs it looks healthy."""
    return _HOST_TAG == DESKTOP_TAG and _wait_mark(ref, snap, job, "the desktop lacks %s" % str(what)[:140], log=log)


def _push_waiting(waiting, last_push, log=print, now=None, push=None):
    """ONE phone line for every waiting job that has a note and was not told yet, at most one line
    per DESKTOP_WAIT_ALERT_MIN. `waiting` = [(ref, job, id)]. Primary runner only. Returns the time
    of the last push. The jobs are stamped after the push: a failed push is tried again."""
    now = now or time.time()
    if not waiting or now - (last_push or 0.0) < DESKTOP_WAIT_ALERT_MIN * 60.0:
        return last_push
    try:
        if push is None:
            from api import ntfy_push as _np
            push = _np.push
        names = ["%s %s" % (j.get("strategy") or j.get("book_name") or i, j["waitNote"]) for _r, j, i in waiting]
        push(("Backtest " if len(names) == 1 else "%d backtests wait: " % len(names)) + "; ".join(names[:3])
             + (" and %d more" % (len(names) - 3) if len(names) > 3 else ""), title="Runner")
    except Exception as e:
        log(f"  waiting-jobs push failed: {type(e).__name__}: {e}")
        return last_push
    for ref, _j, i in waiting:
        try:
            ref.update({"waitPushedAt": _now_utc()})
        except Exception as e:
            log(f"  waitPushedAt for {i} not written: {type(e).__name__}")
    return now


def _sha_any_eol(path):
    """The file's sha256 as it is, with LF and with CRLF line ends. Git may check the same build out
    with either, so a job's build is judged by content and not by its line ends."""
    import hashlib
    with open(path, "rb") as f:
        raw = f.read()
    lf = raw.replace(b"\r\n", b"\n")
    return [hashlib.sha256(x).hexdigest() for x in (lf, raw, lf.replace(b"\n", b"\r\n"))]


def _stamp_sha_for_desktop(ref, snap, job, log=print):
    """The PRIMARY names the strategy build a job was queued against BEFORE it leaves the job to
    the desktop: a desktop that has not pulled yet then waits instead of running an old build.
    With a precondition, so a job the desktop has just claimed is never relabelled."""
    if _IS_WORKER or job.get("strategy_sha") or job.get("code_sha") or not job.get("strategy") \
            or job.get("type") == "book" or (job.get("progress") or 0) > 0:
        return False
    try:
        from augur_engine.strategies import strategy_path
        sp = strategy_path(job.get("strategy"))
        if not os.path.exists(sp):
            return False
        lf, raw, crlf = _sha_any_eol(sp)
        have = raw if raw in (lf, crlf) else lf      # as on this disk: a runner on older code knows only that
        opt = ref._client.write_option(last_update_time=snap.update_time) if hasattr(ref, "_client") else None
        ref.update({"strategy_sha": have}, **({"option": opt} if opt is not None else {}))
        log(f"  [code] stamped {snap.id} with {os.path.basename(sp)} {str(have)[:12]}")
        return True
    except Exception as e:
        log(f"  [code] could not stamp {snap.id}: {type(e).__name__}: {e}")
        return False


def stamp_wf_cut(job):
    """A job that cuts walk-forward stretches and does not say how gets the cut of new runs: every stretch starts
    a trading day (auto.wf_fold_specs, 12-27). Written on the job, so the repeat check and the saved run can tell
    it from a run with the old cut. Put "wf_cut": "bar" on a job to reproduce an older run. Returns the fields to save."""
    if job.get("type") not in ("validate", "walkforward") or job.get("wf_cut"):
        return {}
    job["wf_cut"] = "session"
    return {"wf_cut": "session"}


def claim_extra_fields(leg_check_note="", job=None):
    """Extra fields written IN the claim's single precondition update (never a separate write
    before it, which would move the doc's update time and make the claim fail forever)."""
    out = {}
    if leg_check_note:
        out["legCheck"] = leg_check_note
    for k in ("waitNote", "waitPushedAt"):      # claimed: a later wait is a new one and is told again
        if (job or {}).get(k):
            out[k] = None
    return out


def _stuck_alert(ref, snap, job, lacking, log=print, now=None, push=None):
    """One phone line for a book that has sat queued BOOK_STUCK_ALERT_H hours because this box
    lacks a leg input (VERIFIER 11-20: a book no box can run used to wait forever, silently).
    Once per job across the fleet: the doc is stamped legStuckAlertAt with a precondition on
    its update time, so only one runner wins the stamp and pushes. Returns True if it pushed."""
    if job.get("legStuckAlertAt"):
        return False
    try:
        ct = snap.create_time
        age_h = ((now or time.time()) - ct.timestamp()) / 3600.0 if ct else None
    except Exception:
        age_h = None
    if age_h is None or age_h < BOOK_STUCK_ALERT_H:
        return False
    try:
        opt = ref._client.write_option(last_update_time=snap.update_time) if hasattr(ref, "_client") else None
        if opt is not None:
            ref.update({"legStuckAlertAt": _now_utc()}, option=opt)
        else:
            ref.update({"legStuckAlertAt": _now_utc()})
    except Exception:
        return False                        # another runner stamped it first (or a write failed)
    try:
        if push is None:
            from api import ntfy_push as _np
            push = _np.push
        push("Book %s queued %.0f h - no runner has every leg input: %s" % (
            job.get("book_name") or snap.id, age_h, "; ".join(lacking)[:200]), title="Runner")
        return True
    except Exception as e:
        log(f"  book stuck alert push failed: {type(e).__name__}: {e}")
        return False


def book_legs_lacking(legs, *, strategy_path=None, strategy_panels=None, find_master=None,
                      master_on_disk=None):
    """['leg N (FILE): what is missing', ...] for a book job's legs on THIS box; [] = runnable.
    Checks the strategy file, its pinned side panels and the leg's master (on disk, not just a
    registry row), with augur_engine.book's leg defaults (timeframe 5m, session rth). The
    callables are injectable for tests."""
    if strategy_path is None or strategy_panels is None:
        from augur_engine.strategies import strategy_path as _spf, strategy_panels as _spn
        strategy_path = strategy_path or _spf
        strategy_panels = strategy_panels or _spn
    if find_master is None:
        find_master = ae.find_master
    if master_on_disk is None:
        from augur_engine.data import master_on_disk
    out = []
    for i, leg in enumerate(legs or []):
        if not isinstance(leg, dict) or not leg.get("strategy"):
            continue
        tag = "leg %d (%s)" % (i + 1, leg.get("strategy"))
        sp = strategy_path(leg.get("strategy"))
        if not os.path.exists(sp):
            out.append(tag + ": strategy file not on disk")
            continue
        miss = [q for q in strategy_panels(sp) if not os.path.exists(q)]
        if miss:
            out.append(tag + ": pinned panel " + ", ".join(miss)[:160])
            continue
        if leg.get("instrument"):
            tf, sess, src = leg.get("timeframe", "5m"), leg.get("session") or "rth", leg.get("source")
            m = find_master(leg.get("instrument"), tf, sess, src)
            what = "%s %s %s%s" % (leg.get("instrument"), tf, sess, " " + str(src) if src else "")
            if not m:
                out.append(tag + ": no master " + what)
            elif not master_on_disk(m):
                out.append(tag + ": master %s registered but not on this disk" % what)
    return out


def _claimant_pid(claimed_by):
    """claimedBy is 'runner-<pid>-<rand>' (see _WORKER_ID). None when it is anything else."""
    try:
        parts = str(claimed_by or "").split("-")
        if len(parts) >= 2 and parts[0] == "runner":
            return int(parts[1])
    except Exception:
        pass
    return None


def _claimant_alive(claimed_by, claim_host=None):
    """True/False when psutil can say whether the claiming runner is still an api.runner
    process on THIS machine; None when it cannot tell (no psutil, foreign claim format, or
    a claim made on ANOTHER BOX).

    A pid is only meaningful on the machine that issued it, so a claim carrying a claimHost
    that is not this host is NOT judged here at all - None sends orphan_verdict to the
    heartbeat, which is the only liveness signal that crosses machines. A claim with NO
    claimHost is judged exactly as before: those are the Razer's own pre-2026-11-16 claims,
    and a Razer-only fleet must behave identically to today. That does mean a DESKTOP worker
    still running pre-fix code writes no host and can still be misjudged - the desktop boxes
    pull this commit before they are restarted."""
    if claim_host and _HOST and str(claim_host).strip().lower() != _HOST:
        return None
    pid = _claimant_pid(claimed_by)
    if pid is None or _psutil is None:
        return None
    try:
        if not _psutil.pid_exists(pid):
            return False
        cmd = " ".join(_psutil.Process(pid).cmdline() or [])
        return ("api.runner" in cmd) or ("runner.py" in cmd)
    except _psutil.NoSuchProcess:
        return False
    except Exception:
        return None


def is_research_beacon(job):
    """A tools/research_beacon.py record: a dial for a LOCAL research driver, never a runner job. It has no
    strategy file to run, so no runner may claim, run or requeue it (MANAGER #118, 2026-10-18: the sweep requeued
    beacons whose driver was busy > ORPHAN_HB_STALE_MIN, a runner failed them with 'strategy not found: QWEN LAB
    <id>.py', and the driver's finish() then wrote 'done' over the error)."""
    j = job or {}
    return j.get("type") == "research" or str(j.get("claimedBy") or "").startswith("research-")


def orphan_verdict(heartbeat_age_min, update_age_min, claimant_alive):
    """Pure decision for one status='running' doc. Returns (dead, reason)."""
    if heartbeat_age_min is not None:
        if claimant_alive is False:
            return True, f"claiming runner process is gone (heartbeat {heartbeat_age_min:.0f} min old)"
        if heartbeat_age_min >= ORPHAN_HB_STALE_MIN:
            return True, f"heartbeat stopped {heartbeat_age_min:.0f} min ago"
        return False, "heartbeat fresh"
    # legacy claim - no heartbeat field on the doc
    if claimant_alive is False:
        return True, "claiming runner process is gone (claim carries no heartbeat)"
    if claimant_alive is True:
        return False, "claiming runner alive (legacy claim without heartbeat)"
    if update_age_min is not None and update_age_min >= ORPHAN_LEGACY_STALE_MIN:
        return True, f"no write for {update_age_min:.0f} min"
    return False, "cannot tell yet"


def _validate_workers() -> int:
    """The walk-forward worker count run_validate will read (EDGELOG_VALIDATE_WORKERS);
    1 when unset or unreadable. Only used to label the cache line honestly."""
    try:
        return max(1, int(os.environ.get("EDGELOG_VALIDATE_WORKERS", "1") or 1))
    except Exception:
        return 1


PIN_WINDOW_TYPES = ("validate", "auto", "walkforward")


def pin_job_window(job: dict):
    """RESUME (owner 10-31): a search job queued with a BLANK end date runs to the master's last bar,
    so every daily top-up slid its window and a restart the next morning could reuse nothing
    (test 196, 11-02: NOADJ_NQ_1m_ETH topped up 19:13, Stage A replayed in full). On its FIRST
    claim the job's end date is fixed to the master's date_to as it is then; a restart reads the same
    window, so its saved stages match. Returns the date written (the caller stores it on the doc),
    or None when there is nothing to pin. Never raises."""
    if job.get("type") not in PIN_WINDOW_TYPES or job.get("date_to"):
        return None
    try:
        m = ae.find_master(job.get("instrument"), job.get("timeframe", "5m"),
                           job.get("session", "rth"), job.get("source"))
        d = str((m or {}).get("date_to") or "")[:10]
    except Exception:
        return None
    if not d:
        return None
    job["date_to"] = d
    return d


def progress_figure(done, total):
    """A job's `progress` in tenths of a percent, 0 to 100 (board 499). A whole figure stays an int, as every
    reader knew it; 0 stays 0 (> 0 means "was already running somewhere")."""
    p = max(0.0, min(100.0, round(100.0 * done / total, 1)))
    return int(p) if p == int(p) else p


def process_job(job: dict, progress_cb=None) -> dict:


    """Run one job through the engine; return a result patch to merge back.
    job['type']: 'backtest' (default, single config) or 'grid' (param sweep)."""
    # MANAGER GO 11-26: a queued job is BULK work, not the live publish, so it is billed under its
    # own caller ('runner_job') and the Firestore quota breaker may stop it at the day's reserve.
    # The publish / lease loop around this call keeps the exempt 'runner' name.
    try:
        from api import fs_usage as _fsu
        _tagged = _fsu.as_caller("runner_job")
    except Exception:
        _tagged = None
    try:
        if _tagged is None:
            return _process_job(job, progress_cb)
        with _tagged:
            return _process_job(job, progress_cb)
    finally:
        try:                                     # an idle runner keeps no hold on the trial cache file
            from augur_engine import trial_cache as _tcache
            _tcache.release()
        except Exception:
            pass


def _process_job(job: dict, progress_cb=None) -> dict:
    """The job body. process_job above only names the caller for the quota breaker."""
    jtype = job.get("type", "backtest")
    # optional date-range window (YYYY-MM-DD); blank/missing => full master.
    df_from = job.get("date_from") or None
    df_to = job.get("date_to") or None

    # ── Trial-cache per-JOB reuse accounting (PR2, docs/INCREMENTAL_BACKTEST_REUSE.md
    # #7.2). process_job is the one clean accounting point: the runner is one process,
    # one job at a time, so a reset-right-before/read-right-after around the single
    # dispatch below cleanly scopes trial_cache's in-process _STATS counters to THIS
    # job only. Every stats touch is try/except-wrapped (both here and at the bottom)
    # so a stats hiccup can NEVER fail a real backtest -- the module's own
    # fail-toward-MISS principle extended to accounting/logging. Entirely inert
    # (no-op) when the cache is off, so behavior stays byte-identical to pre-PR2.
    _grid_parallel = False   # set True below only for a grid job with workers>1
    if TC.is_enabled():
        try:
            TC.reset_stats()
        except Exception:
            pass
    try:
        # W46: failed cache writes + backtests that came back None by exception class,
        # scoped to this job the same way (counted with the cache on or off).
        TC.reset_health()
    except Exception:
        pass
    try:
        if jtype == "grid":
            # workers>1 spawns a ProcessPoolExecutor (augur_mp_worker.eval_chunk runs
            # in SEPARATE OS processes, each with its OWN trial_cache._STATS) -- those
            # workers' record_hit/record_miss calls never reach this parent process's
            # counters, so the accounting below would under-report a parallel grid
            # job's real reuse. Captured once here (rather than re-parsed again later)
            # so the dispatch call and the honesty check after it can never disagree.
            _grid_workers = int(job.get("workers", 1))
            _grid_parallel = _grid_workers > 1
            r = ae.run_grid(
                job["strategy"], instrument=job.get("instrument"),
                timeframe=job.get("timeframe", "5m"), session=job.get("session", "rth"),
                source=job.get("source"), preset=job.get("preset"), grid=job.get("grid"),
                date_from=df_from, date_to=df_to,
                cost_pts=float(job.get("cost_pts", 0) or 0),
                min_trades=int(job.get("min_trades", 30)), top_n=int(job.get("top_n", 10)),
                workers=_grid_workers, progress_cb=progress_cb,
                compute_dsr=bool(job.get("dsr", True)), mc_sims=int(job.get("mc_sims", 2000)),
                compute_regime=bool(job.get("regime", True)),
                compute_neighbors=bool(job.get("neighbors", True)),
                compute_ensemble=bool(job.get("ensemble", True)),
                ensemble_k=int(job.get("ensemble_k", 5)),
                compute_context=bool(job.get("context", True)))
        elif jtype in ("auto", "walkforward"):
            r = ae.run_auto(
                job["strategy"], instrument=job.get("instrument"),
                timeframe=job.get("timeframe", "5m"), session=job.get("session", "rth"),
                source=job.get("source"),
                method=("walkforward" if jtype == "walkforward" else "single"),
                date_from=df_from, date_to=df_to, wf_mode=job.get("wf_mode", "anchored"),
                wf_cut=job.get("wf_cut") or "session",
                oos=bool(job.get("oos", True)), wf_folds=int(job.get("wf_folds", 0) or 0),
                # DEFAULT 900 since 2026-09-11. The old 200 came from a budget study on ONE
                #   wide ORB space, and the A/B that tested it properly (runs #383 vs #384,
                #   same file, same window, same fence, only the budget differing) went the
                #   other way: 900 trials returned a LOWER overfit probability (0.603 vs
                #   0.802), twice the held-out trades (277 vs 140) and three times the
                #   sealed-year profit. It cost 45 minutes against 26 - affordable only
                #   because the hot loops are compiled now. A job may still pass its own.
                n_trials=int(job.get("n_trials", 900)),
                cost_pts=float(job.get("cost_pts", 0) or 0),
                min_trades=int(job.get("min_trades", 30)), top_n=int(job.get("top_n", 10)),
                progress_cb=progress_cb,
                compute_dsr=bool(job.get("dsr", True)), mc_sims=int(job.get("mc_sims", 2000)),
                compute_regime=bool(job.get("regime", True)),
                compute_neighbors=bool(job.get("neighbors", True)),
                compute_pills=bool(job.get("pills", False)),
                compute_context=bool(job.get("context", True)))
        elif jtype == "validate":
            # v73.214 (owner 2026-08-21: "dont pin configs on auto validate. those are full surfaces"):
            #   a _PINNED strategy file has no search space, so a validate records ONE config and
            #   the report ships without 2E-2I (runs 252-267 except 264). Refuse it loudly instead.
            try:
                import importlib.util as _ilu
                _sp = os.path.join(ROOT, "augur_strategies", str(job["strategy"]))
                # An LLM-written file (Qwen Lab) is refused before THIS import too: reviewed onto main with the
                # same LF sha and passing the static whitelist, or the job fails here with the gate's reasons
                # (augur_engine/plugin_gate.py; load_strategy() runs the same gate for every other path).
                ae.gate_plugin(_sp)
                _spec = _ilu.spec_from_file_location("_pin_chk", _sp); _mod = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_mod)
                # v73.350 (owner: "make sure an auto validate never does that again"): the _PINNED
                #   flag was not enough - ORB_3_6_C2 (run #234) and NOISE_1_1_SBS_V90 (#243) carry no
                #   such flag, they simply have min == max on every knob, so validate searched ONE
                #   config and the champion lost its whole param landscape. Refuse on the SPACE now:
                #   a file whose numeric knobs cannot produce at least two configs is not searchable.
                _space_n = None
                try:
                    _dp = ae.strategy_params(_mod) or {}
                    _open = [pn for pn, pm in _dp.items()
                             if isinstance(pm, dict) and pm.get("type", "float") in ("int", "float")
                             and pm.get("min") is not None and pm.get("max") is not None
                             and float(pm["max"]) > float(pm["min"])]
                    _space_n = len(_open)
                except Exception:
                    _space_n = None
                # NOTE: no grid escape here. run_validate() has NO grid parameter - the space always
                #   comes from the strategy file DEFAULT_PARAMS via _auto_space_from_params, so a grid
                #   attached to a validate job is silently ignored. Letting a pinned file through on the
                #   strength of a grid it cannot use is exactly the failure this guard exists to stop.
                # owner note on run 590 (2026-12-13, "lots of missing data ... everything in section 2"): ORB_LEAD_1_0 opened ONE
                #   knob (lead_min, 4 values), passed the old `== 0` test, and its report had no 2E surface, no 2F parallel
                #   coordinates and a one-row 2I. Those need at least TWO knobs that move, so a file must open two.
                if _space_n is not None and _space_n < 2:
                    raise ValueError(
                        ("ONE OPEN KNOB in %s (%s) - the 2E surface and 2F parallel coordinates need at least two knobs "
                         "that move, so the report would ship without them. Open a second knob (a range on one the parent "
                         "file searches), or run it as SINGLE or GATE VALIDATE." % (job["strategy"], ", ".join(_open)))
                        if _space_n == 1 else
                        "NO SEARCH SPACE in %s - every numeric knob has min == max, so Auto-Validate "
                        "would record ONE config and the report would ship without the config-params "
                        "parallel coordinates, the PDP finder, the 2E-2G surfaces, knob importance and "
                        "neighbour robustness. Run it as SINGLE or GATE VALIDATE, or Auto-Validate the "
                        "parent file with real ranges.%s" % (job["strategy"],
                             ((" This file declares its parent as %s." % getattr(_mod, "_AUGUR_PARENT", ""))
                              if getattr(_mod, "_AUGUR_PARENT", None) else "")))
                if getattr(_mod, "_PINNED", False):
                    raise ValueError("PINNED strategy %s - Auto-Validate needs parameter ranges (the 2E-2I surfaces come from the searched population). Run it as SINGLE or GATE VALIDATE, or Auto-Validate the parent file." % job["strategy"])
            except ValueError:
                raise
            except Exception:
                pass
            _disc = job.get("discover", "auto")
            _prov = job.get("provider", "ollama")
            _key = _anthropic_key() if (_disc == "evolve" and _prov == "anthropic") else None
            r = ae.run_validate(
                job["strategy"], instrument=job.get("instrument"),
                timeframe=job.get("timeframe", "5m"), session=job.get("session", "rth"),
                source=job.get("source"), date_from=df_from, date_to=df_to,
                cost_pts=float(job.get("cost_pts", 0) or 0),
                min_trades=int(job.get("min_trades", 30)),
                # DEFAULT 900 since 2026-09-11. The old 200 came from a budget study on ONE
                #   wide ORB space, and the A/B that tested it properly (runs #383 vs #384,
                #   same file, same window, same fence, only the budget differing) went the
                #   other way: 900 trials returned a LOWER overfit probability (0.603 vs
                #   0.802), twice the held-out trades (277 vs 140) and three times the
                #   sealed-year profit. It cost 45 minutes against 26 - affordable only
                #   because the hot loops are compiled now. A job may still pass its own.
                n_trials=int(job.get("n_trials", 900)),
                wf_folds=int(job.get("wf_folds", 0) or 0),
                lockbox_months=int(job.get("lockbox_months", 12)),
                transfer_to=job.get("transfer_to"),
                discover=_disc, provider=_prov, api_key=_key,
                ai_rounds=int(job.get("n_rounds", 4)),
                equity_points=int(job.get("equity_points", 400) or 400),
                thresholds=job.get("thresholds"),
                # diagnostic pills (adversarial/acf/tailfit/seasonality/vif/conformal/causal/
                # synthetic/feature_select/edge_sig/lead_lag) -- informational only, default ON
                # for validates (see augur_engine/validate.py run_pills call). compute_feature_select
                # is a separate off-switch for the single most expensive pill.
                compute_pills=bool(job.get("pills", True)),
                compute_feature_select=bool(job.get("pills_feature_select", True)),
                # #88 (owner-approved 2026-07-20): OOS-checked champion selection — the
                # production Auto-Validate path opts in HERE (run_validate's own
                # signature default stays 0/OFF for library neutrality / tests).
                # Motivating evidence: run #167 crowned the sharpest realism-gated
                # IN-SAMPLE config (IS $257,873) which collapsed to a $35,083 lockbox
                # (PBO gate fired, verdict WEAK), while run #165's WEAKER-IS champion
                # had DOUBLE the lockbox PnL. Re-scores the top-5 IS candidates by
                # walk-forward fold OOS PnL and crowns the steadiest one instead of
                # the raw IS-max (augur_engine/validate.py's Stage A.5).
                select_oos_topk=int(job.get("select_oos_topk", 10) or 0),   # v68.5 (owner): crown pool widened to the top-10 IS configs, still WF-ranked
                # Two opt-in blind-spot closers, both OFF unless the job doc asks for
                # them, so an ordinary Auto-Validate stays byte-identical:
                # DEFAULT-ON since 2026-09-09 (run #360). The candidate board showed the
                #   final tie-break among the ten finalists is a coin flip, and #360's first
                #   sample showed the SHORTLIST itself does beat the field (per-trade p=0.039)
                #   on one run. Leaving both on makes every validate contribute another run to
                #   that sample at ~3% wall clock and ~52 KB. Neither can move a crown: the
                #   sample is scored at Stage A.6 AFTER the champion is fixed, its rows are
                #   never `crownable`, and any failure is swallowed into oos_sample_error.
                #   Set "oos_sample_k": 0 / "save_fold_detail": false on a job to opt out.
                #   save_fold_detail -- per-fold OOS rows under each 2B candidate, so
                #     "won every fold" vs "carried by one lucky fold" is still
                #     answerable after the run (we kept only a fold COUNT and a TOTAL).
                #   oos_sample_k -- also score N configs spread across the searched
                #     cloud's in-sample score range out of sample, so the saved
                #     landscape answers "does this REGION generalise", not just "did
                #     our ten hand-picked winners". Evidence; never touches the crown.
                save_fold_detail=bool(job.get("save_fold_detail", True)),
                oos_sample_k=int(job.get("oos_sample_k", 30) or 0),
                # "auto_expand": false on the job doc makes a FENCED strategy file stay
                # inside its declared ranges. Default True = unchanged behaviour; queue it
                # false when the point of the run is to grade a neighbourhood rather than
                # to discover one (run #381 widened 13 params and crowned impossible values).
                auto_expand=bool(job.get("auto_expand", True)),
                # WARM STARTS (RESEARCH.md item 7, live 2026-09-20). Every stretch a
                # validate SCORES out of sample -- each walk-forward fold's test leg,
                # Stage A's 25% split, the lockbox -- now runs from this many trading
                # sessions BEFORE it opens, keeping only the trades that ENTER inside
                # it. It reads nothing from after a stretch's own end, so it adds no
                # look-ahead; it removes the blind opening stretch that used to cost a
                # 250-day trend filter 86% of its fold trades. Put "warm_days": 0 on a
                # job to reproduce an older run exactly.
                warm_days=int(job.get("warm_days", ae.auto.WARM_DAYS)),
                # "bar" = the cut by bar count of every run before 12-27; put it on a job to reproduce one
                wf_cut=job.get("wf_cut") or "session",
                progress_cb=progress_cb)
        elif jtype == "book":
            # BOOK (RUNBOARD item B): N strategy files traded side by side over ONE window,
            # every leg's trades pooled into a single pile and scored as ONE strategy. Fixed
            # params — nothing is tuned here — so there is no WF fold result to report; the
            # lockbox split and the house consistency count are in the result's `book` block.
            # EMPTY LEG PARAMS = A BOOK THAT IS NOT THE BOOK YOU ASKED FOR (2026-09-26).
            #   BOOK #419/#417/#418 were queued with `params` missing on their first legs, so
            #   those legs silently ran the strategy FILE's DEFAULT_PARAMS instead of the
            #   frozen settings the card claimed: ENGU-Q booked 2,843 trades / $420,506 where
            #   run #396's leg books 1,949 / $603,381. Nothing in the result said so - the run
            #   looked like a clean book of the named legs. A leg that really does want the
            #   file defaults has to say so with "use_defaults": true, which also leaves a
            #   record in the job doc of what was intended.
            _bad = book_legs_missing_params(job.get("legs") or [])
            if _bad:
                raise ValueError(
                    "BOOK leg(s) with EMPTY params: %s. A book leg runs FIXED settings, so an "
                    "empty params block silently substitutes the strategy file's defaults and "
                    "the book is not the one the card names (BOOK #419, 2026-09-25). Re-queue "
                    "with each leg's params, or set \"use_defaults\": true on the leg if the "
                    "file defaults are genuinely what you want." % ", ".join(_bad))
            r = ae.run_book(
                job.get("legs") or [],
                date_from=df_from, date_to=df_to,
                lockbox_months=int(job.get("lockbox_months", 12) or 12),
                slices=int(job.get("slices", 8) or 8),
                equity_points=int(job.get("equity_points", 400) or 400),
                name=job.get("book_name") or job.get("strategy"),
                progress_cb=progress_cb,
                # BOOK-LEVEL SIZING (2026-10-03, frontier RISK r1): absent = the book exactly as
                # before; a block it cannot read raises instead of running unsized.
                book_sizing=job.get("book_sizing"))
        elif jtype == "gate_validate":
            r = ae.run_gate_validate(
                job["strategy"], instrument=job.get("instrument"),
                timeframe=job.get("timeframe", "5m"), session=job.get("session", "rth"),
                source=job.get("source"), params=job.get("params") or {},
                cost_pts=float(job.get("cost_pts", 0) or 0),
                date_from=df_from, date_to=df_to,
                gates=job.get("gates") or ("logistic", "rf", "xgb"),
                thresholds=job.get("thresholds") or (0.50, 0.55, 0.60),
                lockbox_months=int(job.get("lockbox_months", 12) or 12),
                progress_cb=progress_cb)
        elif jtype == "ai_optimize":
            prov = job.get("provider", "ollama")
            # Anthropic key comes from LOCAL config, never the job doc (which is in
            # Firestore). Ollama / claude-cli need no key.
            key = _anthropic_key() if prov == "anthropic" else None
            r = ae.ai_optimize(
                job["strategy"], instrument=job.get("instrument"),
                timeframe=job.get("timeframe", "5m"), session=job.get("session", "rth"),
                source=job.get("source"), preset=job.get("preset"), grid=job.get("grid"),
                n_rounds=int(job.get("n_rounds", 5)), provider=prov, model=job.get("model"),
                api_key=key, cost_pts=float(job.get("cost_pts", 0) or 0),
                date_from=df_from, date_to=df_to,
                min_trades=int(job.get("min_trades", 30)), workers=int(job.get("workers", 1)),
                progress_cb=progress_cb)
        elif jtype == "ai_evolve":
            prov = job.get("provider", "ollama")
            key = _anthropic_key() if prov == "anthropic" else None
            r = ae.ai_evolve(
                job["strategy"], instrument=job.get("instrument"),
                timeframe=job.get("timeframe", "5m"), session=job.get("session", "rth"),
                source=job.get("source"), preset=job.get("preset"), grid=job.get("grid"),
                n_rounds=int(job.get("n_rounds", 4)), provider=prov, model=job.get("model"),
                api_key=key, cost_pts=float(job.get("cost_pts", 0) or 0),
                date_from=df_from, date_to=df_to,
                min_trades=int(job.get("min_trades", 30)), progress_cb=progress_cb)
        else:
            r = ae.run_backtest(
                job["strategy"], instrument=job.get("instrument"),
                timeframe=job.get("timeframe", "5m"), session=job.get("session", "rth"),
                source=job.get("source"), params=job.get("params") or {},
                cost_pts=float(job.get("cost_pts", 0) or 0),
                date_from=df_from, date_to=df_to,
                return_trades=bool(job.get("return_trades")),
                mc_sims=int(job.get("mc_sims", 0)),
                # Sizing overlay (ORB): a dict of augur_engine.sizing rule kwargs +
                # stop_frac/or_bars/mult/fee_pts → adds res["sizing"] (baseline vs sized),
                # headline unchanged. Missing/None = off. (ORB.md §4.7-4.11)
                sizing=job.get("sizing"),
                # ML trade gate (board 3A.2): 'none'/missing = ungated, as ever
                ml_filter=job.get("ml_filter"),
                ml_threshold=float(job.get("ml_threshold", 0.50) or 0.50),
                ml_min_history=int(job.get("ml_min_history", 30) or 30))
    except Exception as e:
        try:   # W46 review: a FAILED job (an out-of-memory stop included) says it too
            _hl = TC.health_stats()
            if _hl["put_failed"] or _hl["none_trials"]:
                print(f"    -> engine (job failed): put_failed {_hl['put_failed']} "
                      f"none_trials {_hl['none_trials']}")
        except Exception:
            pass
        return {"status": "error", "error": f"{type(e).__name__}: {e}",
                "finishedAt": time.time()}
    if r is None:
        return {"status": "error", "error": "no result (0 trades or invalid window)",
                "finishedAt": time.time()}
    if TC.is_enabled():
        try:
            summary = TC.job_reuse_summary()
            note = ""
            if _grid_parallel:
                # HONESTY CAVEAT: don't silently print/attach a low parent-only count
                # as if it were the complete picture -- label it explicitly instead.
                summary["note"] = "parallel-grid counts not aggregated (workers>1 -- parent-process only)"
                note = " [parent-process only; workers>1]"
            elif jtype == "validate" and _validate_workers() > 1:
                # Same caveat for a validate whose Stage B folds ran in wf_pool workers:
                # their hits/misses stay in those processes. (put_failed / none_trials
                # below DO include them - each fold hands its own counts back.)
                summary["note"] = ("walk-forward fold counts not aggregated "
                                   "(EDGELOG_VALIDATE_WORKERS>1 -- parent-process only)")
                note = " [hits/total parent-process only; validate workers>1]"
            r["cache_reuse"] = summary
            _hl = TC.health_stats()
            print(f"    -> cache: reused {summary['hits']}/{summary['total']} configs "
                  f"({summary['pct_reused']}%){note} put_failed {_hl['put_failed']} "
                  f"none_trials {_hl['none_trials']}")
        except Exception:
            pass
    else:
        try:   # cache off: still say when backtests silently came back None
            _hl = TC.health_stats()
            if _hl["none_trials"]:
                print(f"    -> engine: none_trials {_hl['none_trials']}")
        except Exception:
            pass
    return {"status": "done", "result": json_safe(r), "finishedAt": time.time()}


def _now_utc():
    """Wall-clock stamp for job claims. The UI needs to tell a job that is legitimately
    long-running from one that was orphaned by a runner restart - without a start time
    the only age available is how long the job sat in the QUEUE, which cried wolf on a
    healthy job (observed 2026-08-23)."""
    return datetime.datetime.now(datetime.timezone.utc)


# ── FIRESTORE READ-QUOTA GUARDS (2026-09-07, updated 2026-09-08) ─────────────────
# Spark plan = 50,000 reads/day, and Firestore bills ONE READ PER DOCUMENT RETURNED
# by a query, not per query call. Five runner processes (primary + 4 drain-only
# _run_worker.vbs workers) each poll independently. Two multipliers found by reading
# the actual claim/poll code (not guessed):
#   1) CommandThread (below) has no on_snapshot listener at all — every process polls
#      users/{uid}/commands on a flat timer (POLL_SEC=5s / BUSY_POLL_SEC=0.75s busy),
#      unconditionally, even on drain-only workers whose whole job is to run
#      backtests, not serve get_bars/get_blotter. With ~10 queued docs: 5 processes x
#      80 polls/min (busy) x up to 10 docs = up to 4,000 reads/min = ~240k/hour — this
#      is the source of the "poll skipped: ResourceExhausted" lines in runner.log.
#   2) The job-queue claim path (FirestoreQueue.run_once) used to run
#      dupe_guard.find_duplicate() — which reads up to 400 completed-backtest docs
#      plus up to 600 run docs, ~1,000 reads — BEFORE attempting the claim, for every
#      job every process still saw as 'queued'. With N processes racing for the same
#      job, N-1 of them pay that ~1,000-read cost for nothing (they lose the claim a
#      moment later). This was likely the single largest contributor and needed no
#      new limit, just re-ordering the guard to run AFTER a successful claim — see
#      that call site below.
#
# 2026-09-08: the fix above only slowed CommandThread's flat poll down on workers
# (POLL_SEC 5s -> WORKER_POLL_SEC 30s) and added the `[reads]` meter — it did not
# remove the poll, and the meter itself was wrong: it idled at "0 reads in the last
# 60s" on a quiet queue while real billed reads kept happening underneath it, because
# every _note_reads(...) call site was passing the raw doc COUNT, and an empty poll
# returns 0 docs even though Firestore still bills it (see the minimum-charge rule
# quoted in _note_reads's docstring below — every site now passes max(1, n)).
#   * idle baseline BEFORE this pass, invisible to the meter: primary CommandThread
#     at POLL_SEC=5s = 12 polls/min = 17,280 reads/day, plus 4 workers at
#     WORKER_POLL_SEC=30s = 2 polls/min each = 11,520 reads/day combined ->
#     ~28,800 (~29k) reads/day of pure idle floor, ~58% of the 50k/day quota, spent
#     before a single real get_bars/get_blotter click or queued job.
#   * fix, this pass: (a) every _note_reads(...) site counts max(1, n) per query so
#     the meter can never again silently under-report an idle tick; (b) a WORKER no
#     longer constructs CommandThread at all (see main()) — it never served
#     get_bars/get_blotter anyway (see CommandThread's docstring for what was
#     verified); (c) the PRIMARY's CommandThread is now on_snapshot listener-driven,
#     the same pattern as FirestoreQueue's job-queue listener (start_listeners /
#     _on_snapshot / a wake Event), with a LISTENER_BACKSTOP_SEC (600s) poll as the
#     fallback if the channel wedges silently.
#   * idle baseline AFTER this pass: no more flat per-second/per-30s polling anywhere.
#     What is left is backstop-only — primary: one cmd-listener backstop poll/600s +
#     one job-queue backstop poll/600s; workers: one job-queue backstop poll/600s
#     each (they were already listener-driven for the job queue, see FirestoreQueue;
#     they now run no cmd poll at all) — on the order of a few hundred reads/day
#     total across all 5 processes, not ~29k.
JOB_POLL_LIMIT = 50   # safety cap on the queued-docs poll (FirestoreQueue.run_once).
                       # Deliberately NOT 1: that query has no order_by (adding one
                       # needs a manual composite index — the comment at its call
                       # site explains why it was avoided), so a small `limit()`
                       # would return the SAME slice every time in Firestore's
                       # default (doc-id) order. A job the web paused-before-start
                       # sitting in that fixed slice would then block every OTHER
                       # queued job forever on every runner process, since they'd
                       # all keep re-fetching that identical slice and skipping it.
                       # 50 only guards a pathological batch-queue; the everyday
                       # ~10-job case is fixed by the dupe_guard re-ordering instead.
CMD_POLL_LIMIT = 20    # same backstop, applied to both commands-queue polls.


def _is_quota_exhausted(exc) -> bool:
    """True for a Firestore 429 (ResourceExhausted). Checked by class/message text
    only, so this needs no google.api_core import — keeps the Firestore SDK entirely
    optional at module-import time, same as the rest of this file."""
    name = type(exc).__name__
    if name == "ResourceExhausted":
        return True
    s = str(exc)
    return "ResourceExhausted" in s or "429" in s


class _Backoff:
    """Exponential backoff applied ONLY to repeated Firestore 429s, so a dead quota
    makes the poll loop slower, not faster. Before this, a 429 just logged
    'poll skipped' and retried at the normal fast cadence next tick — which is itself
    part of why a quota outage never got a chance to recover on its own (2026-09-06/07:
    hours of ResourceExhausted, one poll attempt every cadence tick, all day).
    Steps 30s -> 60s -> 120s, capped; one clean call resets it back to zero."""
    STEPS = (30.0, 60.0, 120.0)

    def __init__(self):
        self._n = 0

    def hit(self) -> float:
        s = self.STEPS[min(self._n, len(self.STEPS) - 1)]
        self._n += 1
        return s

    def ok(self):
        self._n = 0


class _ReadMeter:
    """Per-process Firestore-read counter — documents RETURNED, not calls, since
    that's what Firestore bills. Thread-safe: the main loop, CommandThread, and the
    on_snapshot listener callback (fired from the Firestore SDK's own background
    thread) all touch it. summary() drains the counts back to zero so each log line
    reports that interval only, not a running total since boot."""

    def __init__(self):
        self._lock = threading.Lock()
        self._counts = collections.Counter()

    def add(self, bucket: str, n: int):
        if not n:
            return
        try:
            with self._lock:
                self._counts[bucket] += n
        except Exception:
            pass

    def summary(self):
        with self._lock:
            out = dict(self._counts)
            self._counts.clear()
        return out


_READS = _ReadMeter()
_READ_BUCKETS = ("poll", "listener", "claim", "orphan", "cmd", "other")



def _snapshot_wants_wake(changes, readonly=None):
    """Board 294 (12-12): the chart burned ~18k Firestore reads on users/{uid}/commands in one
    evening. Every get_bars doc goes queued -> running -> done, and each move out of the
    'status == queued' watch delivered a REMOVED change that woke the loops, which then re-read
    every queued doc (up to CMD_POLL_LIMIT) - several reads per chart request, times every doc
    still waiting in a burst. A snapshot only needs a pass when a doc ENTERED the queue (ADDED /
    MODIFIED); with `readonly` given (the main loop's commands watch), only when that doc is not
    one of the read-only chart lookups the CommandThread serves. An empty or unreadable change
    list (the initial attach, a reconnect, a test) still wakes, as before."""
    try:
        if not changes:
            return True
        for ch in changes:
            t = str(getattr(getattr(ch, "type", None), "name", getattr(ch, "type", ""))).upper()
            if "REMOVED" in t:
                continue
            if readonly is None:
                return True
            try:
                action = (ch.document.to_dict() or {}).get("action")
            except Exception:
                return True
            if action not in readonly:
                return True
        return False
    except Exception:
        return True


def _note_reads(bucket: str, n) -> None:
    """Call at every site that returns documents from a Firestore .stream()/.get()/
    snapshot callback. Never raises — accounting must never break a real read.

    MINIMUM-CHARGE RULE (2026-09-08 — this is what made the `[reads]` meter lie
    about an idle queue costing 0 reads/60s). Firestore's own pricing page states:
    "There is a minimum charge of one document read for each query that you
    perform, even if the query returns no results." (verified against
    https://firebase.google.com/docs/firestore/pricing). The same page describes a
    realtime listener's reconnect as billed "as if you had issued a brand-new
    query", so an empty initial/reconnect snapshot is not free either — same rule.
    Every call site that reports the outcome of ONE query or ONE listener snapshot
    MUST therefore pass max(1, n) here, never the raw doc count: an empty
    .stream()/.get()/snapshot still cost 1 billed read that the raw count (0) would
    silently drop. (A flat per-document count, e.g. a single-document .get() passed
    as a literal 1, already satisfies this trivially.) See the call sites: the
    listener callback and poll loops below, the dupe_guard read_hook, and the
    orphan sweep's two separate status queries (each needs its OWN max(1, n) — it
    is two queries, not one)."""
    try:
        _READS.add(bucket, int(n or 0))
    except Exception:
        pass


def _read_meter_thread(stop=None, interval=60.0, log=print):
    """Logs THIS process's own Firestore read burn once a minute (own thread, daemon,
    exception-proof — see MEMORY 'the single biggest operational defect in the system
    right now', 2026-09-07). Prints even an all-zero minute so 'the meter is silent'
    is never confused with 'nothing happened'."""
    while stop is None or not stop.is_set():
        if stop is not None:
            if stop.wait(interval):
                return
        else:
            time.sleep(interval)
        try:
            s = _READS.summary()
            total = sum(s.values())
            parts = ", ".join(f"{b} {s.get(b, 0)}" for b in _READ_BUCKETS)
            log(f"[reads] firestore reads: {total} in the last {interval:g}s ({parts})")
        except Exception as e:
            print(f"[reads] meter skipped: {type(e).__name__}: {e}", flush=True)


class LocalQueue:
    """File-backed queue for testing: each job is a JSON file in augur_jobs/."""

    def __init__(self):
        os.makedirs(JOBS_DIR, exist_ok=True)

    def enqueue(self, job: dict) -> str:
        jid = job.get("id") or f"job_{int(time.time()*1000)}"
        job = {**job, "id": jid, "status": "queued"}
        with open(os.path.join(JOBS_DIR, jid + ".json"), "w", encoding="utf-8") as f:
            json.dump(job, f, indent=1)
        return jid

    def pending(self):
        for p in sorted(glob.glob(os.path.join(JOBS_DIR, "*.json"))):
            try:
                j = json.load(open(p, encoding="utf-8"))
            except Exception:
                continue
            if j.get("status") == "queued":
                yield p, j

    def complete(self, path, job, patch):
        job.update(patch)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(job, f, indent=1)

    def run_once(self, log=print) -> int:
        n = 0
        for path, job in self.pending():
            _ok, _why = host_pin_verdict(job, _HOST_TAG)      # the desktop rule holds here too
            if not _ok:
                log(f"  leave {job['id']} queued - {_why}")
                continue
            log(f"  running {job['id']}: {job.get('strategy')} "
                f"{job.get('instrument')} {job.get('timeframe')}…")
            patch = process_job(job)
            self.complete(path, job, patch)
            n += 1
            if patch["status"] == "done":
                m = patch["result"]
                if "n_combos" in m:                       # grid result
                    b = m.get("best") or {}
                    log(f"    -> done: {m['n_valid']}/{m['n_combos']} valid, "
                        f"best PF {min(b.get('profit_factor', 0), 99):.2f}")
                else:                                     # single backtest
                    log(f"    -> done: PF {min(m['profit_factor'], 99):.2f}, "
                        f"{m['num_trades']} trades, total {m['total_pnl']:.1f} pts")
            else:
                log(f"    -> error: {patch['error']}")
        return n


class FirestoreQueue:
    """Firestore-backed queue. Only runs jobs whose uid is allowlisted.

    `self.db` is an fs_heal.FirestoreHandle around firebase_admin's client: it forwards
    every attribute, and the self-heal monitor can swap a rebuilt client in under every
    holder at once (see api/fs_heal.py). Tests that build a queue with __new__ and set a
    fake `db` are unaffected - every self-heal path checks for the handle first."""

    def __init__(self, cred_path=None, collection="backtests", allow_uids=(), nt_fills=None,
                 webull_keys=None):
        try:
            import firebase_admin
            from firebase_admin import credentials, firestore
        except ImportError:
            raise SystemExit("pip install firebase-admin  (needed for --firestore)")
        if not firebase_admin._apps:
            cred = credentials.Certificate(cred_path) if cred_path else credentials.ApplicationDefault()
            firebase_admin.initialize_app(cred)
        self.db = fs_heal.FirestoreHandle(firestore.client(), factory=fs_heal.new_client)
        self.col = collection
        self.allow = set(allow_uids)
        self.quiet = None    # tools/quiet.QuietMonitor, set by main() (claim gate)
        self.nt_fills = nt_fills
        self.webull_keys = webull_keys
        # Listener conversion (item #36): `wake` is a thread-safe signal the
        # on_snapshot callbacks set from a Firestore SDK background thread — the
        # main watch loop (main() below) blocks on it instead of a fixed sleep.
        # Callbacks do ONLY that (plus stamping the watchdog time); the *actual*
        # queued-doc query + claim + execute still happens in run_once()/
        # run_commands() on the main loop thread, unchanged, so serial execution
        # and the existing claim logic (status->running writes) can never double-
        # run a doc just because a listener fired.
        self.wake = threading.Event()
        self._watches = []
        self._last_event_ts = 0.0

    def _on_snapshot(self, _col_snapshot, _changes, _read_time, wake=True):
        """Firestore background-thread callback for both the backtests and commands
        watches. Must stay cheap — no engine work, no Firestore writes here.

        Each document delivered in a snapshot (initial attach, or a later change) is
        one billed read, same as a .stream() result — counted here so the read-meter
        can tell listener traffic apart from the plain poll's."""
        self._last_event_ts = time.time()
        try:
            _n = len(_changes) if _changes is not None else len(_col_snapshot or [])
            # minimum-charge rule: see _note_reads — an empty snapshot still bills 1.
            _note_reads("listener", max(1, _n))
            fs_heal.HEALTH.note_ok()     # a snapshot only arrives from a live connection
        except Exception:
            pass
        if wake:
            self.wake.set()

    def start_listeners(self, log=print, ready_timeout=15.0):
        """Attach on_snapshot listeners on status=='queued' for every allowlisted
        uid's backtests + commands subcollections. Returns True if at least one
        listener confirmed it's alive (fired its initial snapshot) within
        ready_timeout, else False so the caller falls back to plain polling.
        Never raises — any failure here is a reason to poll, not to crash."""
        from google.cloud.firestore_v1.base_query import FieldFilter
        if not self.allow:
            return False   # collection_group mode has no per-uid path to watch
        qf = FieldFilter("status", "==", "queued")
        ready = threading.Event()

        def _cb(col_snapshot, changes, read_time):
            ready.set()
            self._on_snapshot(col_snapshot, changes, read_time)

        def _cb_cmd(col_snapshot, changes, read_time):
            # the commands watch: a chart lookup (READONLY_ACTIONS) or a doc leaving the queue is
            # the CommandThread's business - meter it, but do not wake the main loop's full poll
            ready.set()
            self._on_snapshot(col_snapshot, changes, read_time,
                              wake=_snapshot_wants_wake(changes, READONLY_ACTIONS))

        ok = 0
        for uid in self.allow:
            for coll in (self.col, "commands"):
                try:
                    ref = self.db.collection("users").document(uid).collection(coll)
                    watch = ref.where(filter=qf).on_snapshot(_cb_cmd if coll == "commands" else _cb)
                    self._watches.append(watch)
                    ok += 1
                except Exception as e:
                    log(f"  [listener] {uid}/{coll} setup failed: {type(e).__name__}: {e}")
        if not ok:
            return False
        # Firestore always fires an initial snapshot right after attach (even if
        # empty), so waiting here confirms the channel is actually live rather
        # than just "no exception was raised while attaching".
        return ready.wait(ready_timeout)

    def reattach_listeners(self, log=print):
        """After a self-heal rebuild: drop the watches on the old client and attach the same
        ones on the new client (without waiting for them). Only when listeners were up
        before - a runner on the plain-poll fallback stays on it. Never raises."""
        return _reattach_watches(self, log)

    def probe(self):
        """The self-heal monitor's one bounded read (api/fs_heal.py): a doc that never
        exists, no retry, fs_heal.PROBE_TIMEOUT_SEC deadline. Raises on failure. Made only
        while calls are already failing (or after 15 quiet minutes), so a healthy runner
        pays nothing; one billed read when it succeeds."""
        uid = sorted(self.allow)[0] if self.allow else None
        base = (self.db.collection("users").document(uid) if uid else self.db)
        base.collection("meta").document("runner_probe").get(
            retry=None, timeout=fs_heal.PROBE_TIMEOUT_SEC)
        _note_reads("other", 1)

    def _live_ref(self, ref):
        """`ref` re-derived from the CURRENT client once the self-heal has rebuilt it, so a
        job claimed on the old (stuck) connection heartbeats and saves through the new one.
        The ref itself, unchanged, before any rebuild and for anything that is not the
        runner's own handle (test doubles)."""
        try:
            if isinstance(self.db, fs_heal.FirestoreHandle) and self.db.generation > 0:
                path = getattr(ref, "path", None)
                if isinstance(path, str) and path:
                    return self.db.document(path)
        except Exception:
            pass
        return ref

    def sync_webull(self, log=print) -> int:
        """Pull Webull filled orders (official OpenAPI) into each allowlisted user's
        journal. webull_sync gates itself to ONCE PER NY DAY (free-plan Firestore
        quota rule) — calling this every loop is free on all but the first pass."""
        if not self.webull_keys:
            return 0
        from api import webull_sync
        total = 0
        for uid in (self.allow or []):
            try:
                with _fs_section("webull_sync"):
                    r = webull_sync.sync_trades(self.db, uid, self.webull_keys, log)
                total += r.get("added", 0) + r.get("updated", 0)
            except Exception as e:
                log(f"  [webull] skipped for {uid}: {type(e).__name__}: {e}")
        return total

    def sync_trades(self, log=print) -> int:
        """Pull NinjaTrader fills (written by the EdgeLogExport AddOn) into each
        allowlisted user's trade journal (users/{uid}/trades). Idempotent — re-reading
        the whole fills file never duplicates trades. Returns trades added+updated."""
        if not self.nt_fills:
            return 0
        from api import nt_sync
        total = 0
        for uid in (self.allow or []):
            try:
                with _fs_section("nt_sync"):
                    r = nt_sync.sync_trades(self.db, uid, self.nt_fills, log)
                total += r.get("added", 0) + r.get("updated", 0)
            except Exception as e:
                log(f"  [nt-sync] skipped for {uid}: {type(e).__name__}: {e}")
            # EL's own chart on every real trade (api/trade_bars.py): publish the candles
            # right after the trade lands, so the chart opens on the phone with the PC asleep.
            # Self-throttled (a few recent docs every 5 min, one full read per start).
            try:
                from api import trade_bars
                with _fs_section("trade_bars"):
                    trade_bars.sweep(self.db, uid, log)
            except Exception as e:
                log(f"  [trade-bars] skipped for {uid}: {type(e).__name__}: {e}")
        return total

    def sync_runs(self, log=print) -> int:
        """Push run history from optimizer_history.db up to users/{uid}/runs so the web
        UI can browse it. One doc per run (keyed by run id), with detail blobs parsed.
        Skips the equity/full_results blobs on any run whose doc would exceed ~900KB.
        Chunks each batch commit by BOTH doc count (Firestore's 500-write cap) AND
        estimated bytes (Firestore's 10 MiB request cap) -- a run of big docs, not just
        a run of many docs, can blow the request size (see the "[sync-runs] startup
        skipped ... 11,534,336 bytes" production failure in BACKTESTING_STACK.md)."""
        import json as _json
        total = 0
        kept = _corrected_run_ids()
        if kept is None:
            log("  [sync-runs] skipped: the store could not be read, corrected runs cannot be told apart")
            return 0
        for uid in (self.allow or []):
            col = self.db.collection("users").document(uid).collection("runs")
            batch = self.db.batch(); pending = 0; batch_bytes = 0
            for r in ae.list_runs():
                if str(r["id"]) in kept:
                    continue
                doc = ae.get_run(r["id"])
                if doc is None:
                    continue
                doc = json_safe(doc)
                if len(_json.dumps(doc, default=str)) > 900_000:
                    doc.pop("full_results", None); doc.pop("equity", None)
                # Never push a web-owned field (see _WEB_OWNED_RUN_FIELDS above) -- the
                # web is the authority for curation state, the local columns are legacy
                # leftovers from the old Streamlit app. Popping them here (rather than
                # reading Firestore's current value first) is what keeps this a
                # ZERO-extra-read sync: merge=True below already preserves any key simply
                # absent from `doc`, so dropping is the whole fix.
                for _wk in _WEB_OWNED_RUN_FIELDS:
                    doc.pop(_wk, None)
                doc_bytes = _doc_size(doc)
                if pending and (pending >= 400 or batch_bytes + doc_bytes > BATCH_BYTE_BUDGET):
                    batch.commit(); batch = self.db.batch(); pending = 0; batch_bytes = 0
                # merge=True so web-only fields that never exist in the local SQLite doc
                # (e.g. `archived`, set from the browser to hide a run from Past Runs) are
                # PRESERVED across re-sync. A plain .set() is a full-doc overwrite and would
                # silently drop them on every runner restart.
                batch.set(col.document(str(r["id"])), doc, merge=True)
                pending += 1; total += 1; batch_bytes += doc_bytes
            if pending:
                batch.commit()
            log(f"  synced {total} runs -> users/{uid}/runs")
        return total

    def sync_meta(self, log=print) -> int:
        """Push the strategy library (with each strategy's grid presets/scopes) and the
        master list to users/{uid}/meta so the web Executions tab can populate its pickers."""
        for uid in (self.allow or []):
            meta = self.db.collection("users").document(uid).collection("meta")
            strats = []
            # Per-strategy validation-roadmap state the user ticked in the Streamlit app
            # (augur_config.json -> roadmaps[file] = {step: bool}). Synced so the web
            # Library roadmap shows the same completed steps.
            try:
                _cfg0 = json.load(open(os.path.join(ROOT, "augur_config.json"), encoding="utf-8"))
                _roadmaps = _cfg0.get("roadmaps", {}) or {}
            except Exception:
                _roadmaps = {}
            for s in ae.list_strategies():
                try:
                    presets = ae.list_presets(s["file"])
                except Exception:
                    presets = []
                # numeric param spec (for the web Builder's CUSTOM scope / range editor)
                try:
                    _dp = ae.strategy_params(ae.load_strategy(s["file"])) or {}
                    pspec = [{"name": pn, "type": pm.get("type", "float"),
                              "min": pm.get("min"), "max": pm.get("max"),
                              "step": pm.get("step"), "default": pm.get("default"),
                              "label": pm.get("label", pn)}
                             for pn, pm in _dp.items()
                             if isinstance(pm, dict) and pm.get("type", "float") in ("int", "float")]
                except Exception:
                    pspec = []
                # Combo count per preset (product of grid value-counts) so the web
                # Builder can show an adaptive ETA without shipping the full grids.
                pcombos = {}
                try:
                    from augur_engine import optimize as _opt
                    _m = ae.load_strategy(s["file"])
                    for _lbl in presets:
                        try:
                            _g = _opt.grid_from_preset(_m, _lbl) or {}
                            _n = 1
                            for _vv in _g.values():
                                _n *= len(_vv) if isinstance(_vv, (list, tuple)) else 1
                            pcombos[_lbl] = _n
                        except Exception:
                            pass
                except Exception:
                    pass
                strats.append({**s, "presets": presets, "preset_combos": pcombos,
                               "params": pspec, "roadmap": _roadmaps.get(s["file"], {})})
            # eta_calib {sec_per_bt, bars} + worker count let the web estimate run time.
            meta.document("strategies").set(json_safe(
                {"list": strats, "eta_calib": _cfg0.get("eta_calib"),
                 "workers": _cfg0.get("workers")}))
            keep = ("name", "instrument", "timeframe", "session", "source",
                    "rows", "date_from", "date_to")
            _mfull = ae.list_masters()
            masters = [{k: m.get(k) for k in keep} for m in _mfull]
            # Per-master data-health card (stack 2.2): structural asserts, cached by
            # file mtime+size — only masters that changed since last sync get re-scanned.
            try:
                from augur_engine import data_quality as _dq
                # item 179: one _data_health.json load + at most one write for the whole pass
                # IN THE TRADING DAY no price file is opened (rule 15, board 417): 33 changed files kept a core
                # busy for 45 minutes after the 12-28 restart. The last answers stand, each says from when; the
                # master refresh put off by the same window ends in a sync_meta that checks them.
                try:
                    from tools.quiet import heavy_hold as _heavy
                except Exception:
                    _heavy = lambda: None
                with _dq.health_batch(cached_only=lambda: _heavy() is not None) as _hb:
                    for m, mf in zip(masters, _mfull):
                        m["health"] = _dq.health_summary(mf)
                        p = _dq.profile_master(mf)          # EDA profile (stack 1.1/2.3/2.4)
                        if p and "error" not in p:
                            m["profile"] = {k: p.get(k) for k in
                                            ("bars", "ret", "price", "vol_by_year",
                                             "hour_profile", "coverage", "outliers")}
                if _hb.put_off:
                    log(f"  [data-health] {len(_hb.put_off)} changed price file(s) not opened in the trading day - "
                        f"their last state stands until the check after the close")
            except Exception as e:
                log(f"  [data-health] skipped: {type(e).__name__}: {e}")
            # Auto-pull (auto-refresh) status, read from local augur_config.json. Tag
            # each master with whether auto-refresh is enabled for it so the web Library
            # can show a live AUTO badge + last-bar date, and Settings a sync summary.
            ar_global, ar_masters = False, {}
            try:
                cfg = json.load(open(os.path.join(ROOT, "augur_config.json"), encoding="utf-8"))
                ar = cfg.get("autorefresh", {}) or {}
                ar_global = bool(ar.get("enabled_global", False))
                ar_masters = ar.get("masters", {}) or {}
            except Exception:
                pass
            for m in masters:
                key = f"{m.get('instrument')}|{m.get('timeframe')}|{m.get('source')}"
                m["auto"] = bool(ar_global and ar_masters.get(key, False))
            status = {"synced_at": time.time(), "autorefresh": ar_global,
                      "n_auto": sum(1 for m in masters if m.get("auto")),
                      "n_masters": len(masters), "n_strategies": len(strats)}
            meta.document("masters").set(json_safe({"list": masters, "status": status}))
            log(f"  synced meta (strategies+masters) -> users/{uid}/meta "
                f"(auto-pull {'ON' if ar_global else 'OFF'}, {status['n_auto']}/{len(masters)} masters)")
        return 1

    def _next_run_id(self, uid) -> int:
        """TRANSACTIONAL sequential run id. Workers can now finish at the same moment
        (see the precondition claim in the drain loop), and the old max+1 read-then-write
        would hand both the same number. Falls back to the legacy scan if the counter is
        unavailable for any reason - a run must never fail over its id."""
        try:
            from google.cloud.firestore_v1 import Query
            from firebase_admin import firestore as _fs
            root = self.db.collection("users").document(uid)
            ctr = root.collection("meta").document("run_counter")
            runs = root.collection("runs")

            @_fs.transactional
            def _bump(t):
                snap = ctr.get(transaction=t)
                cur = (snap.to_dict() or {}).get("next") if getattr(snap, "exists", False) else None
                if not isinstance(cur, (int, float)):
                    # first use: seed past the highest id already in history
                    top = list(runs.order_by("id", direction=Query.DESCENDING).limit(1).stream())
                    seed = (top[0].to_dict() or {}).get("id") if top else 0
                    cur = (int(seed) + 1) if isinstance(seed, (int, float)) else 1
                nxt = int(cur)
                t.set(ctr, {"next": nxt + 1}, merge=True)
                return nxt

            for _att in range(8):
                try:
                    rid = _bump(self.db.transaction())
                    if isinstance(rid, int) and rid > 0:
                        return rid
                except Exception:
                    if _att == 7:
                        raise
                    # ~65 s in total: long enough to ride out a transient 429 burst,
                    # short enough that a finished job is not held hostage to it.
                    time.sleep(min(20.0, 0.4 * (2 ** _att)) + random.random() * 0.2)
        except Exception as _e:
            print(f"  (transactional run id unavailable, using legacy scan: {type(_e).__name__}: {_e})")
        return self._next_run_id_legacy(uid)

    def _next_run_id_legacy(self, uid):
        """Sequential run id = (max existing id in users/{uid}/runs) + 1. Returns None when
        that lookup fails too - it USED to return an epoch second here, which is how the
        ERW validate of 2026-09-08 was saved as run 1788836275 during a quota outage and
        sat above every real run in Past Runs. A run must never fail over its id, but it
        must not invent one either: the caller saves it PROVISIONAL and the primary's
        sweep renumbers it the moment reads recover (repair_provisional_run_ids)."""
        try:
            from google.cloud.firestore_v1 import Query
            col = self.db.collection("users").document(uid).collection("runs")
            snap = list(col.order_by("id", direction=Query.DESCENDING).limit(1).stream())
            if snap:
                top = (snap[0].to_dict() or {}).get("id")
                if isinstance(top, (int, float)):
                    return int(top) + 1
        except Exception:
            pass
        print("  !! run id unavailable (Firestore reads failing) - the run will be saved "
              "with a PROVISIONAL id and renumbered by the sweep once reads recover")
        return None

    def _family_of(self, strategy) -> str:
        """Coarse master family for a strategy (must match the web resolver + backfill), so every
        ORB / TTIBS / ENGU-Q run gets one stable per-family number (ORB-1, ORB-2, ...)."""
        # ONE FAMILY VOCABULARY (owner 2026-09-24: "family names consistent, 1-2 words max").
        #   The same list is in index.html (STRAT_FAM / _FAMRE / FAM) and CLAUDE.md. The market a
        #   run traded is a property of the run, never part of its family name (NQDIP and ETFDIP
        #   are both DIP; TTMSQZ is TTM). Renaming a family = run tools/family_rename.py.
        import re
        s0 = str(strategy or "").upper()
        if s0.startswith("BOOK") or s0.startswith("COMBINED"): return "BOOK"
        if s0.startswith("ORB") or s0.startswith("OPENING RANGE"): return "ORB"
        if s0.startswith("ENGUQ") or s0.startswith("ENGUDQ") or s0.startswith("ENGU-Q"): return "ENGU-Q"
        if s0.startswith("CBUQ") or s0.startswith("CBDQ") or s0.startswith("EBUQ"): return "CBU-Q"
        if s0.startswith("NOISE"): return "NOISE"
        if s0.startswith("TTMSQZ") or s0.startswith("TTM"): return "TTM"
        if s0.startswith("NQDIP") or s0.startswith("ETFDIP"): return "DIP"
        if s0.startswith("TTIBS") or s0.startswith("TBISS"): return "TTIBS"
        if s0.startswith("REVERT"): return "REVERT"
        if "SUPERTREND" in s0 or s0.startswith("STRICT"): return "SUPERTREND"
        if s0.startswith("VWAP"): return "VWAP"
        if s0.startswith("OVERNIGHT"): return "OVERNIGHT"
        if s0.startswith("RSIDIV"): return "RSIDIV"
        if s0.startswith("PICK6") or "EODREV" in s0: return "PICK6"   # strategy 23, MISC_EODREV_* files (owner 2026-11-14)
        # new/unknown strategy -> derive a key from the leading name token (strip version/ext)
        base = re.sub(r"\.PY$", "", s0)
        m = re.match(r"[A-Z][A-Z0-9]*", base)
        return m.group(0) if m else "MISC"

    def _assign_family(self, uid, strategy, is_book=False):
        """Next STABLE per-family number via a transaction on meta/familyCounters (concurrent-safe;
        never renumbers, deleting a run leaves a gap). Returns (famKey, famSeq) or (None, None).

        is_book: a BOOK job is BOOK whatever its title says. Found 2026-10-05 (TV, percent-read audit):
        runs #460-#470 - ten book re-runs INCLUDING the adopted reference #463 - were titled "#449 RE-RUN
        on ..." and the title resolver, which only knows "BOOK..." / "COMBINED..." prefixes, stamped them
        MISC-1..10."""
        try:
            from firebase_admin import firestore
            famkey = "BOOK" if is_book else self._family_of(strategy)
            ref = (self.db.collection("users").document(uid)
                   .collection("meta").document("familyCounters"))
            txn = self.db.transaction()

            @firestore.transactional
            def _bump(t):
                data = ref.get(transaction=t).to_dict() or {}
                counters = dict(data.get("counters") or {})
                nxt = int(counters.get(famkey, 0)) + 1
                counters[famkey] = nxt
                t.set(ref, {"counters": counters, "scheme": "stable-v1"}, merge=True)
                return nxt

            return famkey, _bump(txn)
        except Exception:
            return None, None

    def _master_of(self, job):
        try:
            return ae.find_master(job.get("instrument"), job.get("timeframe", "5m"),
                                  job.get("session", "rth"), job.get("source"))
        except Exception:
            return None

    def _run_window(self, job, result, mm):
        """(date_from, date_to, days_in_test) — the explicit job window if set, else the
        source master's full span. days = calendar days between the two."""
        df = job.get("date_from") or result.get("date_from") or ""
        dt = job.get("date_to") or result.get("date_to") or ""
        if mm:
            df = df or str(mm.get("date_from") or "")[:10]
            dt = dt or str(mm.get("date_to") or "")[:10]
        days = 0
        try:
            from datetime import date
            days = max(0, (date.fromisoformat(str(dt)[:10]) - date.fromisoformat(str(df)[:10])).days)
        except Exception:
            pass
        return df, dt, days

    @staticmethod
    def _method_as_the_run(job, asked=None):
        """A run finds its price method once (rolls.one_method): a search and an Auto-Validate with empty settings, a grid and
        an AI job with their first combination, which the result brings back as `method_params` (= `asked`). What is replayed
        from the winner afterwards - its curve, its roll stamp, its trade list - must read the same prices."""
        import contextlib
        from augur_engine import rolls as _R
        if asked is None and job.get("type") in ("validate", "auto", "walkforward"):
            asked = {}
        return contextlib.nullcontext() if asked is None else _R.one_method(asked)

    @staticmethod
    def _ran_with(job, result):
        """The settings a finished run used. Only a gate run brings none back: it ran the ones in its job."""
        return result.get("best_params") or (job.get("params") if job.get("type") == "gate_validate" else None)

    def _winner_equity(self, job, best_params, asked=None):
        """Re-run the winning config once (return_trades) and build a downsampled equity
        curve so Results shows the sparkline + curve. Fail-safe -> None on any error."""
        try:
            from augur_engine import history as _H
            cost = float(job.get("cost_pts", 0) or 0)
            with self._method_as_the_run(job, asked):
                bt = ae.run_backtest(
                    job["strategy"], instrument=job.get("instrument"),
                    timeframe=job.get("timeframe", "5m"), session=job.get("session", "rth"),
                    source=job.get("source"), params=best_params or {}, cost_pts=cost,
                    date_from=job.get("date_from") or None, date_to=job.get("date_to") or None,
                    return_trades=True)
            trades = (bt or {}).get("trades") or []
            # trades from run_backtest(cost_pts>0) are already NET of cost (engine
            # _apply_costs) — subtracting cost again here double-charged ~n·cost_pts
            # (≈197 pts on a 695-trade TTIBS run; runs #161-#168 all carried it).
            cum, c = [], 0.0
            for t in trades:
                c += (t[2] if isinstance(t, (list, tuple)) and len(t) > 2 else 0)
                cum.append(c)
            return _H._downsample_equity(cum, c) if cum else None
        except Exception:
            return None

    def _data_fp_of(self, job, mm):
        """C5 (board 38): compact fingerprint of the job's data window - master file, bar count,
        first/last bar, one hash. Metadata only: computed after the run from a fresh load, so it
        never touches a number, a trade or a trial-cache key. AUGUR_DATA_FP=0 turns it off; any
        failure returns None (a fingerprint never fails a save)."""
        try:
            from augur_engine import fold_anchor as _FA
            if not _FA.data_fp_enabled() or not mm or job.get("type") == "book":
                return None
            from augur_engine.data import load_master_arrays
            df, dt = job.get("date_from") or None, job.get("date_to") or None
            fp = _FA.data_fp(load_master_arrays(mm, date_from=df, date_to=dt), mm)
            if fp is not None:
                fp.update(date_from=df, date_to=dt)
            return fp
        except Exception:
            return None

    def _roll_stamp_of(self, job, result):
        """ENGINE ROLL GUARD (owner ask 2026-10-08, item 3): every NEW saved run carries a roll stamp -
        master type, roll source, switches in the window, trades crossing a true switch, $ of pure
        roll step, $ booked on switch sessions (augur_engine/rolls.roll_stamp). A book brings its own
        (per leg + total); anything else is stamped from one run of the saved winner over the saved
        window. Old run documents are never touched; a missing stamp reads "pre-guard run"."""
        if result.get("roll_stamp") is not None:
            return result["roll_stamp"]
        if job.get("type") == "book" or not job.get("strategy"):
            return None
        try:
            with self._method_as_the_run(job, result.get("method_params")):
                bt = ae.run_backtest(
                    job["strategy"], instrument=job.get("instrument"),
                    timeframe=job.get("timeframe", "5m"), session=job.get("session", "rth"),
                    source=job.get("source"),
                    params=self._ran_with(job, result) or {},
                    cost_pts=float(job.get("cost_pts", 0) or 0),
                    date_from=job.get("date_from") or None, date_to=job.get("date_to") or None,
                    roll_diff=True)       # TTM's raw-vs-adjusted trade diff (MANAGER #58)
            st = ((bt or {}).get("_meta") or {}).get("roll_stamp")
            return st if st is not None else {"master_type": "no contract rolls"}
        except Exception as e:
            return {"error": "%s: %s" % (type(e).__name__, str(e)[:300])}

    def _persist_run(self, uid, job, result, log=print, elapsed_s=0.0, dup=None):
        """Save a completed web grid sweep into users/{uid}/runs (Runs history),
        shaped like the app's synced runs so the Runs tab renders it identically."""
        mult = float(job.get("mult", 20) or 20)
        # A BOOK is the one result that arrives ALREADY IN DOLLARS: augur_engine/book.py
        # converts every leg's trades with that leg's own contract multiplier before pooling
        # them (a book can mix instruments, so there is no single book-wide multiplier). The
        # save layer below multiplies `best` by `mult` to turn points into dollars, which for
        # a book would multiply a second time. The web app's "RUN A BOOK" button passes
        # mult:1 for exactly this reason, but a book queued any other way (a script writing
        # the job doc straight into Firestore) fell through to the default 20 and stored a
        # headline 20x too large - runs #238/#258/#261/#262/#263 all did. Pin it here so the
        # unit is a property of the RESULT, not of whoever wrote the job doc. Every leg's own
        # multiplier is still recorded under `book.legs[].mult`.
        if result.get("book"):
            mult = 1.0
        best = result.get("best") or {}
        # gate-validate has no swept "best" config — headline off the chosen gate so the
        # Past-Runs row shows real numbers (lockbox gated if opened, else pre-lockbox).
        if not best and result.get("gate_validate"):
            _gv = result["gate_validate"]
            best = (((_gv.get("lockbox") or {}).get("gated"))
                    or ((_gv.get("chosen") or {}).get("pre")) or {})
        rid = self._next_run_id(uid)
        _provisional = rid is None
        if _provisional:
            rid = int(time.time())      # unique, obviously not a run number, flagged below
        famkey, famseq = self._assign_family(uid, job.get("strategy", ""), is_book=(job.get("type") == "book"))
        mm = self._master_of(job)
        df, dt, days = self._run_window(job, result, mm)
        equity = result.get("equity") or self._winner_equity(job, self._ran_with(job, result),
                                                              result.get("method_params"))
        pnl_usd = (best.get("total_pnl") or 0) * mult
        doc = json_safe({
            "id": rid,
            "timestamp": time.strftime("%Y-%m-%d %H:%M"),
            "strategy": job.get("strategy", ""),
            "instrument": job.get("instrument", ""),
            "timeframe": job.get("timeframe", ""),
            "scope": ({"ai_optimize": "AI optimize", "ai_evolve": "AI evolve",
                       "auto": "Auto-Optimize", "walkforward": "Walk-Forward",
                       "validate": ("🧭 Auto-Validate 2" if job.get("variant") == "validate2"
                                    else "🧭 Auto-Validate"), "gate_validate": "🚪🧭 Gate-Validate",
                       "book": "📚 Book"}
                      .get(job.get("type"), job.get("preset", "web sweep"))),
            # carry the validate report card into run history so Results/Library can show it
            "validate": result.get("validate"),
            # DUPLICATE-WORK GUARD: when this run repeated a configuration that had
            # already been computed, the link travels with the run so Past Runs and the
            # STUDIES board can say "repeat of run N" instead of leaving someone to
            # notice four identical rows by eye.
            "repeat_of_run": (dup or {}).get("run_id"),
            "repeat_of_job": (dup or {}).get("job_id"),
            "repeat_note": (dup or {}).get("note"),
            "fingerprint": (dup or {}).get("fingerprint"),
            "data_source": job.get("source", ""),
            "source_name": (mm.get("name") if mm else "") or job.get("source", "") or "",
            "roll_stamp": self._roll_stamp_of(job, result),   # engine roll guard (2026-10-08)
            "data_fp": self._data_fp_of(job, mm),               # C5 / board 38 data fingerprint
            "rounds": result.get("rounds"), "best_oos_pnl": result.get("best_oos_pnl"),
            "evolved_file": result.get("evolved_file"),
            "n_combos": result.get("n_combos"), "n_valid": result.get("n_valid"),
            "bars": result.get("bars"),
            "days_in_test": days,
            "elapsed_s": float(elapsed_s or 0),
            "best_pnl_pts": best.get("total_pnl"),
            "best_pnl_usd": pnl_usd,
            "best_pnl_per_day": (pnl_usd / days) if days else 0,
            "best_pf": best.get("profit_factor"),
            "best_win_rate": best.get("win_rate"),
            "best_trades": best.get("num_trades"),
            "best_dd_usd": (best.get("max_drawdown") or 0) * mult,
            "best_params": result.get("best_params"),
            "method_params": result.get("method_params"),   # what a grid / AI job asked its price method with
            "top10_results": result.get("top"),
            "dist": result.get("dist"),   # config-PnL spread for the distribution panel
            "points": result.get("points"),   # per-config param points for scatter / heatmap
            "equity_top": result.get("equity_top"),   # top-N equity curves (overlay)
            "equity_top_cap": result.get("equity_top_cap"),  # §7.10: {saved, tested} so 2A stays honest
            "n_evaluated": result.get("n_evaluated"),        # §7.10: true recorded-config count
            "stress": result.get("stress"),   # PnL across chronological windows
            "mae_mfe": result.get("mae_mfe"),   # per-trade adverse/favorable excursion
            "win_dist": result.get("win_dist"),   # winner's per-trade PnLs for the distribution curve
            "trade_conc": result.get("trade_conc"),   # full-list net + top-10 PnLs (exact concentration read)
            # 1G/1H scope slices + scope tag: the walk-forward and lockbox versions of the trade
            # distribution and MAE/MFE, plus which scope the base copies cover. The engine returns
            # these but they were dropped here (same bug family as wf_alt_folds) - which is why
            # the 1G scope dropdown showed WF/LB greyed out on every saved run.
            "win_dist_wf": result.get("win_dist_wf"), "win_dist_lb": result.get("win_dist_lb"),
            "win_dist_is": result.get("win_dist_is"), "mae_mfe_is": result.get("mae_mfe_is"),
            "mae_mfe_wf": result.get("mae_mfe_wf"), "mae_mfe_lb": result.get("mae_mfe_lb"),
            "champ_dist_scope": result.get("champ_dist_scope"),
            "wf_mode": job.get("wf_mode"),   # rolling | anchored (walk-forward runs)
            # where the walk-forward stretches start: "session" | "bar"; a run without it is "bar" (stamp_wf_cut)
            "wf_cut": result.get("wf_cut") or ((result.get("validate") or {}).get("windows") or {}).get("wf_cut"),
            # 1C comparison toggle: the NON-selected walk-forward scheme's folds ride along so
            # the saved run can chart BOTH schemes. The engine returns these at the result top
            # level - they were previously dropped here, which is why saved validates (e.g.
            # run #170) could never toggle their ROLLING/ANCHORED comparison side.
            "wf_alt_folds": result.get("wf_alt_folds"),
            "wf_alt_mode": result.get("wf_alt_mode"),
            "equity": equity,
            "multiplier": mult,
            # cost realism + date window so Results/roadmap can show & auto-derive them
            "commission_usd": job.get("commission_usd"),
            "slippage_pts": job.get("slippage_pts"),
            "cost_pts": job.get("cost_pts"),
            "date_from": df, "date_to": dt,
            "dsr": result.get("dsr"), "mc": result.get("mc"),
            "regime": result.get("regime"), "neighborhood": result.get("neighborhood"),
            "context": result.get("context"),   # TRADE CONTEXT (stages 1+2): feature->PnL scores
            "relationship": result.get("relationship"),   # per-param Pearson / MI / PPS (#24)
            # ── one-stop-shop report parity: carry the config-selection + gate cards + the
            #    diagnostic 'pills' into run history so the saved RUN REPORT renders the same
            #    rich view the Builder does (not just Auto-Validate runs). ──
            # BOOK runs: the pooled per-leg breakdown + lockbox split + house 8-stretch
            # count, so the RUNBOARD's BOOKS tile can render a real book row.
            "book": result.get("book"),
            "ensemble": result.get("ensemble"),        # §6 top-K blend + CCMP (grid sweeps)
            "plateau_pick": result.get("plateau_pick"),  # 3C.1 broad-high-ground vs argmax
            "surrogate": result.get("surrogate"),      # #31 P1 multi-surrogate bake-off cards (2L panel)
            "auto_expand": result.get("auto_expand"),  # #26/#30 range-widening log
            "auto_expand_summary": result.get("auto_expand_summary"),  # #30 convergence summary
            "steering": result.get("steering"),        # #36 P2 steered-search trial counts
            "ml_gate": result.get("ml_gate"),          # single-gate before/after + SHAP/calibration
            "gate_validate": result.get("gate_validate"),  # 9-candidate model×cut-off bake-off
            "selection": result.get("selection"),      # #88 OOS-checked champion selection evidence
            "power": result.get("power"),              # #94 statistical power for the lockbox verdict
            # diagnostic pills (top-level on Auto-Optimize runs; Auto-Validate keeps its own
            # copies under `validate`). Omitted keys simply don't render.
            "adversarial": result.get("adversarial"), "conformal": result.get("conformal"),
            "causal": result.get("causal"), "synthetic": result.get("synthetic"),
            "lead_lag": result.get("lead_lag"), "acf": result.get("acf"),
            "vif": result.get("vif"), "feature_select": result.get("feature_select"),
            "edge_sig": result.get("edge_sig"), "tailfit": result.get("tailfit"),
            "seasonality": result.get("seasonality"),
            "source_web": True,
        })
        if famkey is not None:
            doc["famKey"] = famkey
            doc["famSeq"] = famseq
        # LUCK TEST vs the family seat (board 334, owner 12-21): a warning line beside the DSR on AV1 / AV2.
        # Never a gate, and never the reason a run fails to save.
        if job.get("type") == "validate" and isinstance(doc.get("validate"), dict):
            try:
                from augur_engine import luck_seat
                with self._method_as_the_run(job, result.get("method_params")):
                    _ls = luck_seat.for_run(job.get("strategy"), result.get("best_params"),
                                            famkey or self._family_of(job.get("strategy", "")),
                                            job.get("instrument"), mm, job.get("cost_pts"), df, dt,
                                            own_tries=result.get("n_evaluated"))
                if _ls:
                    doc["validate"]["luck_seat"] = json_safe(_ls)
            except Exception as _e:
                log(f"    -> luck test line skipped: {type(_e).__name__}: {_e}")
        doc = shrink_to_fit(doc, log=log, label=f"run #{rid}")
        if _provisional:
            doc["id_provisional"] = True
        else:
            self._pair_av2(uid, rid, doc, log)
        self.db.collection("users").document(uid).collection("runs").document(str(rid)).set(doc)
        log(f"    -> saved to Runs history (#{rid}"
            + (f" · {famkey}-{famseq}" if famkey is not None else "") + ")")
        # best-effort: save a per-trade blotter CSV next to the run (blotters/) so every
        # Auto-Validate / grid run has a downloadable trade-by-trade record. Never fail the
        # run on this — a bad master or 0-trade config just skips it.
        try:
            from api.blotter import champion_blotter, write_csv
            _bp = result.get("best_params") or (job.get("params") or {})
            # A BOOK has no single strategy file to re-run (its "strategy" is the book NAME
            # and its params are a leg list), so there is no one champion blotter to build.
            # Skip it outright rather than logging a file-not-found every book run.
            if job.get("type") == "book":
                _bp = None
            if _bp and job.get("strategy") and job.get("instrument"):
                # pin the run's exact window AND master source — an unpinned blotter
                # covers whatever the registry's first master happens to span (run #162,
                # made on the tv master, got a db_noadj blotter this way).
                with self._method_as_the_run(job, result.get("method_params")):
                    _rows, _bm = champion_blotter(job.get("strategy"), job.get("instrument"),
                                                  job.get("timeframe", "5m"), job.get("session", "rth"),
                                                  _bp, job.get("cost_pts", 0), mult,
                                                  date_from=job.get("date_from") or None,
                                                  date_to=job.get("date_to") or None,
                                                  source=job.get("source") or None)
                # NOT under ROOT any more (2026-11-18): the repo root sits in
                # OneDrive/Desktop and a CSV per run is the same watched-folder write
                # storm that froze Explorer. blotter_dir() = C:/EdgeLog/blotters.
                from augur_engine.paths import blotter_dir
                _out = os.path.join(blotter_dir(),
                                    f"run{rid}_{job.get('instrument')}_{job.get('timeframe','5m')}.csv")
                if write_csv(_rows, _out, meta=_bm):
                    log(f"    -> saved trade blotter ({len(_rows)} trades, "
                        f"master '{_bm.get('master')}') -> {_out}")
        except Exception as _e:
            log(f"    -> blotter skipped: {type(_e).__name__}: {_e}")
        # hand the run number back so the caller can stamp it onto the job doc: that is
        # what lets the NEXT duplicate name a run number instead of a raw job id.
        return rid

    def _pair_av2(self, uid, rid, doc, log=print):
        """A finished AV2 is saved under its AV1's number (board 367, tools/run_number.py rule A). Not certain which AV1: it
        keeps its own number and MANAGER's inbox gets one line. Never the reason a run fails to save."""
        try:
            from google.cloud.firestore_v1.base_query import FieldFilter as _FF
            from tools import run_number as _rn
            if _rn.av_kind(doc) != "AV2":
                return
            q = (self.db.collection("users").document(uid).collection("runs")
                 .where(filter=_FF("strategy", "==", doc.get("strategy")))
                 .select([*_rn.REPEAT, *_rn.FIELDS, "scope", "source_name", "validate.windows", "validate.verdict"]))
            runs = [dict(s.to_dict() or {}, id=int(s.id)) for s in q.stream() if str(s.id).isdigit()]
            _note_reads("other", max(1, len(runs)))
            orig, why = _rn.auto_label(doc, runs)
            if orig:
                undo = _rn.save_undo(rid, orig)
                doc["label_id"] = orig
                log(f"    -> shown as #{orig} AV2 (undo: {undo})")
            elif why:
                log(f"    -> AV2 #{rid} keeps its own number: {why}")
                from tools import chat_inbox as _ci
                _ci.post("MANAGER", f"Run #{rid} ({doc.get('strategy')}) is an AV2 without a certain AV1: {why}. "
                                    f"It keeps its own number; set it with tools/run_number.py fill {rid} <AV1>.", "RUNNER")
        except Exception as _e:
            log(f"    -> AV2 number step skipped: {type(_e).__name__}: {_e}")

    def _save_job_doc(self, ref, patch, log=print):
        """Write the finished-job patch to its backtests doc. `patch["result"]` has
        already been through shrink_to_fit, so this should normally just work -- but
        a job must NEVER be left stuck on status='running' because a save failed (the
        g2iIT39X bug: the write raised, the exception was swallowed by the caller's
        catch-all, and the doc sat on 'running' forever). Falls back in stages if the
        write still fails: protected-fields-only, then a bare status/error doc."""
        try:
            ref.update(patch)
            return
        except Exception as e:
            log(f"  (job doc save failed even after size-guard: {type(e).__name__}: {e} "
                f"-- retrying with protected fields only)")
        try:
            result = patch.get("result")
            slim = {"status": patch.get("status", "error"),
                    "finishedAt": patch.get("finishedAt", time.time())}
            if "elapsed_s" in patch:
                slim["elapsed_s"] = patch["elapsed_s"]
            if isinstance(result, dict):
                slim["result"] = {k: v for k, v in result.items() if _is_protected_key(k)}
                slim["result"]["truncated_for_size"] = True
            ref.update(slim)
            log("  (job doc saved with protected-fields-only fallback)")
            return
        except Exception as e2:
            log(f"  (protected-fields fallback ALSO failed: {type(e2).__name__}: {e2} "
                f"-- writing bare status doc so the job doesn't stay stuck on 'running')")
        try:
            ref.update({
                "status": "error" if patch.get("status") != "cancelled" else "cancelled",
                "error": "result too large to save to Firestore (see runner.log)",
                "finishedAt": patch.get("finishedAt", time.time()),
            })
        except Exception as e3:
            log(f"  (bare status-doc save ALSO failed -- job may stay stuck on 'running': "
                f"{type(e3).__name__}: {e3})")

    def run_commands(self, log=print) -> int:
        """Poll users/{uid}/commands for queued Library file-op commands (download /
        delete / add / make_pine), execute them on THIS PC behind the uid allowlist,
        write the result back, and re-sync meta after any mutation so the web Library
        reflects the change immediately."""
        from google.cloud.firestore_v1.base_query import FieldFilter
        from api.lib_commands import process_command
        qf = FieldFilter("status", "==", "queued")
        n = 0
        for uid in (self.allow or []):
            col = self.db.collection("users").document(uid).collection("commands")
            _docs = list(col.where(filter=qf).limit(CMD_POLL_LIMIT).stream())
            fs_heal.HEALTH.note_ok()
            # minimum-charge rule: see _note_reads — one query per uid, even empty.
            _note_reads("poll", max(1, len(_docs)))
            for snap in _docs:
                ref = snap.reference
                doc = snap.to_dict() or {}
                action = doc.get("action")
                # get_bars/get_blotter are served immediately by the parallel CommandThread
                # (started alongside the watch loop, see main()) so the web doesn't wait
                # behind a running backtest for these read-only lookups. Skip them here
                # BEFORE claiming (status->running) so the main loop and the command thread
                # never race to serve the same doc.
                if action in READONLY_ACTIONS:
                    continue
                # The rest acts on THIS PC (its Webull keys, fills, NinjaTrader, strategy files),
                # and the page means the main program's PC. A worker used to claim it first and
                # answer "no --webull-keys path configured", so Sync now did nothing (12-30).
                if _IS_WORKER and action not in COMPUTE_COMMANDS:
                    continue
                ref.update({"status": "running", "startedAt": _now_utc()})
                # NinjaTrader trade refresh is a Firestore-write op (db+uid), so it's
                # handled here rather than in lib_commands (which is file-ops only).
                if action == "sync_trades":
                    if self.nt_fills:
                        from api import nt_sync
                        try:
                            with _fs_section("nt_sync"):
                                res = {"ok": True, **nt_sync.sync_trades(self.db, uid, self.nt_fills, log)}
                        except Exception as e:
                            res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                    else:
                        res = {"ok": False, "error": "runner has no --nt-fills path configured"}
                    ref.update({"status": "done" if res.get("ok") else "error",
                                "result": pack_command_result(res), "finishedAt": time.time()})
                    n += 1
                    continue
                # On-demand Webull pull (the "Sync Webull now" button) — force=True bypasses
                # the once-per-NY-day gate so the user can see today's trades immediately.
                # The weekend switch (owner 2026-08-29: "i just want a button on el to
                # turn it off dawg"). Arms or parks the scheduled task that relaunches
                # NinjaTrader and re-enables the roster. Handled here rather than in
                # lib_commands because that module is file-ops only.
                if action == "nt_watchdog":
                    from api import nt_watchdog
                    pl = doc.get("payload") or {}
                    try:
                        if "enable" in pl:
                            res = nt_watchdog.set_enabled(bool(pl.get("enable")))
                        else:
                            res = nt_watchdog.state(max_age_sec=0)
                    except Exception as e:
                        res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                    # Republish the bridge snapshot BEFORE marking the command done: the
                    # web re-reads that doc the moment it sees "done", and publishing after
                    # (as this did until 2026-09-15) handed it the pre-click state, so the
                    # switch looked like it had ignored the click.
                    try:
                        from api import nt_bridge_pub
                        nt_bridge_pub.publish(self.db, uid)
                    except Exception:
                        pass
                    ref.update({"status": "done" if res.get("ok") else "error",
                                "result": pack_command_result(res),
                                "finishedAt": time.time()})
                    log(f"  nt_watchdog -> {res.get('state')} (ok={res.get('ok')})")
                    n += 1
                    continue
                if action == "sync_webull":
                    if self.webull_keys:
                        from api import webull_sync
                        try:
                            with _fs_section("webull_sync"):
                                res = {"ok": True, **webull_sync.sync_trades(
                                    self.db, uid, self.webull_keys, log, force=True)}
                        except Exception as e:
                            res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                    else:
                        res = {"ok": False, "error": "runner has no --webull-keys path configured"}
                    ref.update({"status": "done" if res.get("ok") else "error",
                                "result": pack_command_result(res), "finishedAt": time.time()})
                    n += 1
                    continue
                # Blotter reconciliation (compute, not a file-op) — run the engine on the
                # same config+window and diff it against the pasted TV/NT export text.
                if action == "reconcile":
                    from augur_engine.reconcile import run_reconcile
                    p = doc.get("payload") or {}
                    try:
                        refused = command_refusal(action)
                        rec = refused or run_reconcile(
                            p.get("strategy"), instrument=p.get("instrument"),
                            timeframe=p.get("timeframe", "5m"), session=p.get("session", "rth"),
                            params=p.get("params") or {},
                            date_from=p.get("date_from") or None, date_to=p.get("date_to") or None,
                            cost_pts=float(p.get("cost_pts", 0) or 0),
                            tv_text=p.get("tv_csv"), nt_text=p.get("nt_csv"),
                            tol_min=float(p.get("tol_min", 10) or 10))
                        res = {"ok": True, **rec}
                    except Exception as e:
                        res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                    ref.update({"status": "done" if res.get("ok") else "error",
                                "result": pack_command_result(res), "finishedAt": time.time()})
                    n += 1
                    continue
                # get_blotter / get_bars (compute/file-read, not a Library file-op) used to
                # be handled inline here like reconcile — now served by CommandThread in
                # parallel with running jobs (see READONLY_ACTIONS skip above).
                res = process_command(action, doc.get("payload") or doc, log)
                ref.update({"status": "done" if res.get("ok") else "error",
                            "result": pack_command_result(res), "finishedAt": time.time()})
                if res.get("ok") and action in ("delete", "add", "make_pine", "write_pine"):
                    try:
                        self.sync_meta(log)
                    except Exception as _e:
                        log(f"  (post-command sync_meta failed: {_e})")
                n += 1
        return n

    def run_once(self, log=print) -> int:
        from google.cloud.firestore_v1.base_query import FieldFilter
        qf = FieldFilter("status", "==", "queued")
        n = 0
        if self.allow:
            # Query each allowlisted user's own subcollection users/{uid}/backtests
            # directly. A single-collection equality filter uses Firestore's automatic
            # single-field index, so NO manual COLLECTION_GROUP index is needed. (The
            # uid is inherently the allowed one, so this is also the auth gate.)
            for uid in self.allow:
                col = self.db.collection("users").document(uid).collection(self.col)
                # The 10-minute BACKSTOP poll only exists to catch a queued job this process's own
                # listener missed. The PC's copy of the queue is fed by a second, separate listener:
                # when that one is healthy and shows nothing queued, the two agree and the poll
                # would read nothing. A wake from this process's listener is never skipped, and
                # fs_local.coll still lets one real poll through every 30 minutes.
                if getattr(self, "poll_is_backstop", False) and self.col == "backtests":
                    try:
                        from . import fs_local as _fl
                        _lq = _fl.coll(self.db, uid, self.col, tag="queue")
                        if _lq is not None and not list(_lq.where(filter=qf).limit(1).stream()):
                            continue
                    except Exception:
                        pass
                # oldest FIRST - see the note above on why this is not an order_by.
                # JOB_POLL_LIMIT is a pathological-queue backstop, not a per-poll
                # reduction target — see its comment (near _is_quota_exhausted) for
                # why this can't safely be dropped to a tiny number.
                _queued = sorted(col.where(filter=qf).limit(JOB_POLL_LIMIT).stream(),
                                 key=lambda sn: (sn.create_time is None, sn.create_time))
                fs_heal.HEALTH.note_ok()
                # minimum-charge rule: see _note_reads — one query per uid, even empty.
                _note_reads("poll", max(1, len(_queued)))
                _waiting = []                       # waiting jobs the owner was not told about yet
                for snap in _queued:
                    ref = snap.reference
                    job = snap.to_dict() or {}
                    # A research beacon queued by older sweep code (before MANAGER #118) has no strategy to
                    # run: put it back on 'running' for its driver, marked STALLED, and never claim it.
                    if is_research_beacon(job):
                        try:
                            ref.update({"status": "running", "stalled_at": _now_utc(),
                                        "stalled_note": "a research beacon found on the queue; restored for its "
                                                        "driver, never run by a runner (MANAGER #118)"})
                            log(f"  skip {snap.id} - research beacon on the queue, restored to running (STALLED)")
                        except Exception as e:
                            log(f"  skip {snap.id} - research beacon; restore failed: {type(e).__name__}: {e}")
                        continue
                    # web STOP before the job even started -> cancel without running.
                    if job.get("control") == "stop":
                        ref.update({"status": "cancelled", "finishedAt": time.time()})
                        log(f"  cancelled {snap.id} (stopped before start)")
                        continue
                    # web PAUSE on a job that has not started -> leave it QUEUED and move
                    # on to the next one (2026-09-07). Claiming it would park a whole
                    # runner in the 1-second pause loop inside the progress callback,
                    # holding a slot open for work it is forbidden to do - with several
                    # runners draining one queue that is a third of the machine asleep.
                    # Pausing a job that is ALREADY running still parks its own runner,
                    # which is what pause means there: keep the job's place.
                    if job.get("control") == "pause":
                        log(f"  skip {snap.id} - paused before it started (resume it to run)")
                        continue
                    # QUIET MODE (OWNER 10-27, tools/quiet.py): no NEW claim while quiet. After
                    # the STOP/pause handling above on purpose - those are never gated. The job
                    # stays queued and is listed in the status doc; claiming resumes when quiet
                    # ends. Running jobs are not touched. A job with progress > 0 is an orphan being
                    # RESUMED (requeued after a restart) - it counts as running and is claimed.
                    _qm = getattr(self, "quiet", None)
                    _resumed = (job.get("progress") or 0) > 0
                    if _qm is not None and not _resumed and _qm.hold(snap.id):
                        continue
                    # BACKTESTS RUN ON THE DESKTOP + HOST PIN (see host_pin_verdict). Resumed orphans
                    # too (VERIFIER 11-20): an interrupted desktop job resumes on the desktop.
                    _leg_note = ""
                    _ok, _why = host_pin_verdict(job, _HOST_TAG)
                    if not _ok:
                        _t = time.time()
                        _seen = getattr(self, "_pin_logged", {})
                        self._pin_logged = _seen
                        if _t - _seen.get(snap.id, 0.0) >= 600:
                            _seen[snap.id] = _t
                            log(f"  leave {snap.id} queued - {_why}")
                        if not _IS_WORKER and not _stamp_sha_for_desktop(ref, snap, job, log):
                            _note = _wait_note(job)
                            if not job.get("waitNote"):
                                _wait_mark(ref, snap, job, _note,
                                           (lambda: _pinned_host_alive(col, str(job.get("host") or DESKTOP_TAG)))
                                           if _note.startswith("waits") else None, log)
                            if job.get("waitNote") and not job.get("waitPushedAt"):
                                _waiting.append((ref, job, snap.id))
                        continue
                    # DAY MODE (OWNER 11-04, tools/day_mode.py): 07:00-16:00 MST only runner
                    # slots 1..day_runners claim new work; schedule file re-read live.
                    if not _resumed:
                        try:
                            from tools import day_mode as _dm
                            if _dm.hold():
                                # SAY SO (MANAGER 11-16). This hold used to be completely
                                # silent: a desktop worker box with no runner_schedule.json
                                # falls back to the DEFAULTS (enabled, 07:00-16:00,
                                # day_runners 2), so slots 7-9 sat there claiming nothing
                                # all day and the log gave no clue why. Throttled to one
                                # line per 10 minutes so a full queue cannot flood it.
                                _t = time.time()
                                if _t - getattr(self, "_dm_logged_at", 0.0) >= 600:
                                    self._dm_logged_at = _t
                                    _cfg = _dm.load()
                                    log(f"[day] slot {_dm.slot()} does not claim new work "
                                        f"{_cfg['day_start']}-{_cfg['day_end']} MST "
                                        f"(day_runners {_cfg['day_runners']}) - leaving "
                                        f"{snap.id} queued")
                                continue
                        except Exception:
                            pass
                    # ── DUPLICATE-WORK GUARD ────────────────────────────────────────
                    # Compare this job against ALREADY-COMPLETED jobs, not just
                    # in-flight ones. Checking only 'queued'/'running' is what let four
                    # NOISE validates run twice on 2026-08-18: the originals had already
                    # finished, so they were invisible to the check.
                    #
                    # It does NOT block. The runner is the headless path - a script or a
                    # dead session queued this and nobody is here to answer a prompt, and
                    # a rerun is often exactly what was wanted (reproducibility, or the
                    # same configuration on newer data). Refusing silently would be the
                    # surprising behaviour. So it runs the job and makes the repeat
                    # impossible to miss: a loud log line, and a permanent link stamped on
                    # the job doc and carried onto the run doc, so Past Runs and the
                    # STUDIES board can say "repeat of run N" without anyone eyeballing it.
                    # The owner-facing WARNING-BEFORE-SPENDING-20-MINUTES lives in the web
                    # Builder, where there IS someone to ask.
                    # ── DATA GUARD: DO NOT CLAIM WORK THIS HOST CANNOT DO (2026-11-18) ──
                    # The claim used to happen before anything looked for the data, so a
                    # worker on a box without a job's master claimed it and then failed
                    # "no master" - exactly what the cloud box did on 2026-09-21 with two
                    # re-validate jobs off this queue (see the refusal note at the top).
                    # It matters again now that the owner's DESKTOP runs workers 6-8: the
                    # desktop has the NQ and ES masters but not the QQQ / Alpaca side
                    # files, so a QQQ job reaching it would die instead of waiting for a
                    # host that can run it.
                    #
                    # So: look first, and when the master is missing leave the doc QUEUED
                    # and untouched for a host that has it. One log line per job per 10
                    # minutes names the instrument, timeframe and source that is missing -
                    # a job nobody can run must be visible, not silent. New claims only; a
                    # resumed orphan (progress > 0) was already claimed somewhere and is
                    # not re-judged here.
                    # THE SAME GUARD FOR THE CODE, NOT JUST THE DATA (MANAGER 11-18, 09:22).
                    # The desktop workers hit the other half of this within the hour: a box that
                    # has not pulled yet does not have the strategy file a lane just pushed, so it
                    # claimed the auto-queued job and failed "strategy not found: <name>.py". It
                    # bites every time a lane pushes a new file and queues a run against it,
                    # because a box will not pull while a job is running. Claiming a job you
                    # cannot run is worse than leaving it: it takes the work away from a box that
                    # could have run it, and spends a run slot on an error.
                    #
                    # Content, not just presence: when the job carries the sha of the file it was
                    # queued against, a box holding a DIFFERENT version of that file is as unable
                    # to run it as a box holding none - it would quietly run the wrong code. No sha
                    # on the job means presence is all we can check, and that is not a reason to
                    # refuse the work.
                    if not _resumed and job.get("type") != "book" and job.get("strategy")                             and not is_research_beacon(job):
                        _lack = None
                        try:
                            from augur_engine.strategies import (strategy_path, strategy_file_sha,
                                                                 strategy_panels)
                            _sp = strategy_path(job.get("strategy"))
                            if not os.path.exists(_sp):
                                _lack = "%s (not on disk)" % os.path.basename(_sp)
                            elif [q for q in strategy_panels(_sp) if not os.path.exists(q)]:
                                # AND ITS PINNED SIDE PANEL (MANAGER 11-18). Several MISC files take
                                # what a master cannot carry - another fund's prices, prior raw
                                # closes, an event calendar - from a pinned .npz panel, and by their
                                # own design a missing panel returns None rather than guessing.
                                # Downstream that is "0 trades": the same silent non-answer the two
                                # gate_validate jobs gave on a box with no panels. Read statically,
                                # never by importing the module - this runs before the claim, on a
                                # box that may not be able to run that file at all.
                                _lack = "%s's pinned side panel %s" % (
                                    os.path.basename(_sp),
                                    ", ".join(q for q in strategy_panels(_sp)
                                              if not os.path.exists(q))[:160])
                            else:
                                _want = (job.get("strategy_sha") or job.get("code_sha") or "")
                                if _want:
                                    _have = strategy_file_sha(_sp)
                                    if _have and not any(h.startswith(str(_want)[:12])
                                                         for h in [str(_have)] + _sha_any_eol(_sp)):
                                        _lack = "%s (this box has %s, the job was queued against %s)" % (
                                            os.path.basename(_sp), str(_have)[:12], str(_want)[:12])
                                elif not _IS_WORKER:
                                    # STAMP IT ON FIRST SIGHT (MANAGER GO, 11-18). The sha can only
                                    # be taken by something holding the file, and the Builder is a
                                    # browser - no access to the PC's disk - while the lanes' queue
                                    # scripts write the doc 93 different ways with no shared
                                    # chokepoint to edit. The PRIMARY runner is the one place every
                                    # job passes through before anyone runs it, and it sits on the
                                    # box the lanes push to, so the build it holds is the build the
                                    # job was queued against. Workers never stamp: a worker that has
                                    # not pulled would brand its own stale build as the intended one.
                                    # One small write, once per job, and from then on every box can
                                    # tell "I am missing the file" from "I have the wrong build".
                                    _have = strategy_file_sha(_sp)
                                    if _have:
                                        try:
                                            ref.update({"strategy_sha": _have})
                                            job["strategy_sha"] = _have
                                            log(f"  [code] stamped {snap.id} with "
                                                f"{os.path.basename(_sp)} {str(_have)[:12]}")
                                        except Exception as _ue:
                                            # a lost race or a write failure is harmless: the job is
                                            # claimed on presence, exactly as it was before today
                                            log(f"  [code] could not stamp {snap.id}: "
                                                f"{type(_ue).__name__}: {_ue}")
                        except Exception as _se:
                            # Cannot READ the file or hash it: not evidence the code is absent.
                            log(f"  [code] strategy check skipped for {snap.id}: "
                                f"{type(_se).__name__}: {_se}")
                            _lack = None
                        if _lack:
                            _cseen = getattr(self, "_code_logged", None)
                            if _cseen is None:
                                _cseen = self._code_logged = {}
                            _ct = time.time()
                            if _ct - _cseen.get(snap.id, 0.0) >= 600:
                                _cseen[snap.id] = _ct
                                log(f"[code] {_HOST} lacks {_lack} - leaving {snap.id} queued "
                                    f"for a box that has pulled it")
                            _desktop_lacks(ref, snap, job, _lack, log)
                            continue
                    if not _resumed and job.get("type") != "book" and job.get("instrument"):
                        _miss = None
                        try:
                            from augur_engine.data import master_on_disk
                            _m = ae.find_master(job.get("instrument"),
                                                job.get("timeframe", "5m"),
                                                job.get("session", "rth"),
                                                job.get("source"))
                            _what = "%s %s %s%s" % (job.get("instrument"),
                                                    job.get("timeframe", "5m"),
                                                    job.get("session", "rth"),
                                                    " " + str(job.get("source")) if job.get("source") else "")
                            if not _m:
                                _miss = _what
                            elif not master_on_disk(_m):
                                # THE REGISTRY ROW IS NOT THE FILE (2026-11-18). find_master
                                # answers from optimizer_history.db, an untracked local file that
                                # can list masters whose CSV is not on this machine - a copied
                                # registry, a worktree, a second box. Desktop worker 7 held the GLD
                                # and TLT rows and neither CSV: this guard said yes, the engine
                                # loaded nothing, and both gate_validate runs ended "no result
                                # (0 trades or invalid window)" - which reads exactly like a
                                # strategy that did not trade. So ask the disk, not the registry.
                                _miss = "%s (registry row %s names %s, not on this disk)" % (
                                    _what, _m.get("id"), _m.get("filename"))
                        except Exception as _me:
                            # A broken registry read is not a reason to refuse work: fall
                            # through and let the job run (and fail loudly) as before.
                            log(f"  [data] master check skipped for {snap.id}: "
                                f"{type(_me).__name__}: {_me}")
                            _miss = None
                        if _miss:
                            _seen = getattr(self, "_data_logged", None)
                            if _seen is None:
                                _seen = self._data_logged = {}
                            _t = time.time()
                            if _t - _seen.get(snap.id, 0.0) >= 600:
                                _seen[snap.id] = _t
                                log(f"[data] {_HOST} has no master for {_miss} - leaving "
                                    f"{snap.id} queued for a host that does")
                            _desktop_lacks(ref, snap, job, _miss, log)
                            continue
                    # BOOK JOBS TOO (MANAGER 11-20). The two guards above skip type "book", so
                    # desktop w7 claimed a book whose S23 leg had no pinned panel on that box: a
                    # silent no-trade leg and a false book result. Every leg is checked the same
                    # way (strategy file, its pinned panel, master on disk) before the claim.
                    # Resumed books too (VERIFIER 11-20): an interrupted book must not resume on a
                    # box that cannot run every leg.
                    if job.get("type") == "book":
                        _blk = []
                        try:
                            _blk = book_legs_lacking(job.get("legs") or [])
                        except Exception as _be:
                            log(f"  [data] book leg check skipped for {snap.id}: "
                                f"{type(_be).__name__}: {_be}")
                            _blk = []
                            # on the doc, not just this box's log - but INSIDE the claim's own write
                            # (VERIFIER 11-20 must-fix): a separate update first moved the doc's
                            # update time and the claim's precondition then always failed.
                            _leg_note = "skipped on %s: %s: %s" % (_HOST, type(_be).__name__, str(_be)[:160])
                        if _blk:
                            _seen = getattr(self, "_data_logged", None)
                            if _seen is None:
                                _seen = self._data_logged = {}
                            _t = time.time()
                            if _t - _seen.get(snap.id, 0.0) >= 600:
                                _seen[snap.id] = _t
                                log(f"[data] {_HOST} lacks book leg input(s) {'; '.join(_blk)[:300]} - "
                                    f"leaving {snap.id} queued for a host that has them")
                            if not _desktop_lacks(ref, snap, job, "; ".join(_blk), log):
                                _stuck_alert(ref, snap, job, _blk, log)
                            continue
                    # ── FREE-MEMORY GUARD (2026-09-07) ─────────────────────────────
                    # Several runners now drain this queue side by side (primary + the
                    # _run_worker.vbs workers). A 1-minute validate holds ~1.2 GB, and the
                    # box also carries NinjaTrader, TradingView and Chrome, so each runner
                    # refuses to claim more work while free RAM is under the floor.
                    if _psutil is not None:
                        try:
                            _avail = _psutil.virtual_memory().available
                        except Exception:
                            _avail = None
                        if _avail is not None and _avail < MIN_FREE_MEM_BYTES:
                            log(f"[mem] {_avail / 1024 ** 3:.1f} GiB free is under the "
                                f"{MIN_FREE_MEM_BYTES / 1024 ** 3:.1f} GiB floor - leaving "
                                f"{snap.id} queued this tick")
                            break
                    # CLAIM WITH A PRECONDITION so N runner processes can share this queue: if
                    #   another worker moved this doc since we read it the write is rejected and
                    #   we skip, rather than executing the same job twice.
                    #
                    # THE DUPLICATE-WORK GUARD (below) MOVED TO AFTER THIS CLAIM (2026-09-07
                    #   quota-burn fix). dupe_guard.find_duplicate() reads up to ~1,000 docs
                    #   (400 completed backtests + 600 runs) — a real cost, but it used to run
                    #   BEFORE the claim, for every job every process still saw as 'queued'.
                    #   With N runner processes racing the same doc, N-1 of them paid that
                    #   ~1,000-read cost and then lost the claim anyway. Now only the ONE
                    #   process that actually wins the claim (and is about to run the job)
                    #   pays it — same duplicate-detection result, a fraction of the reads.
                    # SELF-HEAL JOB SLOT (api/fs_heal.py): held from just before this claim
                    # write until the job's result is saved, so the Firestore monitor can tell
                    # "idle" from "holding a job" and never restarts a runner mid-job. The
                    # monitor takes the slot itself before a self-restart, so nothing can be
                    # claimed after it has decided. try/finally: every way out releases it.
                    fs_heal.JOB_SLOT.acquire()
                    try:
                        try:
                            _opt = self.db.write_option(last_update_time=snap.update_time)
                            ref.update({"status": "running", "progress": 0,
                                        "startedAt": _now_utc(), "claimedBy": _WORKER_ID,
                                        "claimHost": _HOST, "claimHostTag": _HOST_TAG,
                                        **claim_extra_fields(_leg_note, job),
                                        "heartbeat_at": _now_utc(), "heartbeat_pid": os.getpid()},
                                       option=_opt)
                        except Exception as _ce:
                            fs_heal.HEALTH.note_fail(_ce)   # a lost precondition is not counted
                            log(f"  skip {snap.id} - claimed by another worker ({type(_ce).__name__})")
                            continue
                        if _qm is not None:
                            _qm.running.add(snap.id)
                        # ── DUPLICATE-WORK GUARD ────────────────────────────────────────
                        # Compare this job against ALREADY-COMPLETED jobs, not just
                        # in-flight ones. Checking only 'queued'/'running' is what let four
                        # NOISE validates run twice on 2026-08-18: the originals had already
                        # finished, so they were invisible to the check.
                        #
                        # It does NOT block. The runner is the headless path - a script or a
                        # dead session queued this and nobody is here to answer a prompt, and
                        # a rerun is often exactly what was wanted (reproducibility, or the
                        # same configuration on newer data). Refusing silently would be the
                        # surprising behaviour. So it runs the job and makes the repeat
                        # impossible to miss: a loud log line, and a permanent link stamped on
                        # the job doc and carried onto the run doc, so Past Runs and the
                        # STUDIES board can say "repeat of run N" without anyone eyeballing it.
                        # The owner-facing WARNING-BEFORE-SPENDING-20-MINUTES lives in the web
                        # Builder, where there IS someone to ask.
                        dup_note = None
                        dup_match = None
                        _cut_patch = stamp_wf_cut(job)
                        try:
                            _fp = dupe_guard.job_fingerprint(job)
                            _m, _rid = dupe_guard.find_duplicate(
                                self.db, uid, job, exclude_ids=(snap.id,),
                                # minimum-charge rule: see _note_reads — read_hook fires
                                # once per query dupe_guard runs (backtests, then runs).
                                read_hook=lambda _n: _note_reads("claim", max(1, _n)))
                            _dup_patch = dict(_cut_patch, fingerprint=_fp)
                            if _m:
                                dup_note = dupe_guard.describe(_m, _rid)
                                dup_match = {"run_id": _m.get("run_id") or _rid,
                                             "job_id": _m.get("job_id"),
                                             "fingerprint": _fp,
                                             "note": dup_note}
                                _dup_patch["repeat_of"] = _m["job_id"]
                                _dup_patch["repeat_of_at"] = _m["when"]
                                if _rid is not None:
                                    _dup_patch["repeat_of_run"] = _rid
                                log("  !! DUPLICATE WORK: " + dup_note)
                                log(f"     (this job {snap.id} runs anyway - reruns are "
                                    f"legitimate - and is tagged as a repeat)")
                            # stamped as a follow-up write, same as before reordering - it
                            #   doesn't touch the precondition we already won.
                            try:
                                ref.update(_dup_patch)
                            except Exception as _e:
                                log(f"  (duplicate-guard stamp skipped: {_e})")
                        except Exception as _e:
                            # A guard that can break a backtest is worse than the duplicate
                            # it prevents, so every failure here is non-fatal.
                            log(f"  (duplicate-guard skipped: {_e})")
                        log(f"  running {snap.id}: {job.get('type','backtest')} "
                            f"{job.get('strategy')} {job.get('instrument')}…")
                        last = [0.0]
                        last_pct = [-1, 0.0]          # last figure written, when
                        _jc = _JobCtrl(ref)

                        # The progress callback doubles as the STOP/PAUSE check: every
                        # CTRL_CHECK_SEC it reads the job's `control` flag. All control I/O is
                        # fail-safe -> any error falls through to normal running, so a flaky
                        # read can never break a backtest, only miss one stop/pause check.
                        # The PROGRESS write only happens when the figure moved, in tenths of a
                        # percent and at most once per PROGRESS_WRITE_SEC (board 499; 2026-09-07): with several jobs running at once, a same-value write
                        # every 1.5 s was thousands of billed web reads an hour per job for
                        # nothing the screen could show.
                        def cb(done, total, _ref=ref, _last=last, _lp=last_pct, _jc=_jc):
                            if not total or time.time() - _last[0] <= CTRL_CHECK_SEC:
                                return
                            _last[0] = time.time()
                            # SELF-HEAL (api/fs_heal.py): while Firestore is unreachable every
                            # read/write here would block the ENGINE for the client's whole retry
                            # (300 s per read on 2026-10-07). The compute does not need Firestore,
                            # so skip them; the heartbeat thread and the monitor's probes notice
                            # when it is back, and the checks resume.
                            if fs_heal.HEALTH.down():
                                return
                            _ref = self._live_ref(_ref)
                            try:
                                ctrl = _jc.read(_ref)
                                fs_heal.HEALTH.note_ok()
                            except Exception as _ge:
                                fs_heal.HEALTH.note_fail(_ge)
                                ctrl = None
                            while ctrl == "pause":
                                try:
                                    _ref.update({"status": "paused"})
                                except Exception:
                                    pass
                                time.sleep(1.0)
                                try:
                                    ctrl = _jc.read(_ref, 15.0)
                                except Exception:
                                    ctrl = None
                            if ctrl == "stop":
                                raise _JobStopped()
                            _pct = progress_figure(done, total)
                            if _pct != _lp[0] and time.time() - _lp[1] >= PROGRESS_WRITE_SEC:
                                _lp[0], _lp[1] = _pct, time.time()
                                try:
                                    _ref.update({"status": "running", "progress": _pct})
                                except Exception:
                                    pass
                        # HEARTBEAT: its own thread, so liveness never depends on how often
                        # the engine reports progress. Stops the moment the job returns.
                        _hb_stop = threading.Event()

                        # RUN PROGRESS LINE (owner 11-08): the validate's current stage rides the
                        #   heartbeat write it already makes - no extra write, no invented percent.
                        try:
                            from augur_engine import validate as _vstage
                            _vstage.CURRENT_STAGE.clear()
                        except Exception:
                            _vstage = None

                        def _hb(_ref=ref, _stop=_hb_stop):
                            while not _stop.wait(HEARTBEAT_SEC):
                                try:
                                    _hbp = {"heartbeat_at": _now_utc(), "heartbeat_pid": os.getpid()}
                                    try:
                                        _cs = dict(_vstage.CURRENT_STAGE) if _vstage is not None else {}
                                        if _cs.get("stage"):
                                            _hbp["run_stage"] = _cs
                                    except Exception:
                                        pass
                                    self._live_ref(_ref).update(_hbp)
                                    fs_heal.HEALTH.note_ok()
                                except Exception as _he:
                                    fs_heal.HEALTH.note_fail(_he)
                        threading.Thread(target=_hb, daemon=True, name=f"hb-{snap.id[:8]}").start()
                        _t0 = time.time()
                        _pin = pin_job_window(job)
                        if _pin:
                            try:
                                ref.update({"date_to": _pin, "date_to_pinned": _pin})
                                log(f"  window pinned: {snap.id} ends {_pin} (restarts reuse its saves)")
                            except Exception as _pe:
                                log(f"  window pin not saved for {snap.id}: {_pe}")
                        try:
                            patch = process_job(job, cb)
                        except _JobStopped:
                            patch = {"status": "cancelled", "finishedAt": time.time()}
                            log(f"  cancelled {snap.id} (stopped mid-run)")
                        finally:
                            _hb_stop.set()
                            _jc.close()
                        _elapsed = time.time() - _t0
                        if patch.get("status") == "done":
                            patch["elapsed_s"] = round(_elapsed, 2)
                        if isinstance(patch.get("result"), dict):
                            shrink_to_fit(patch["result"], log=log, label=f"job {snap.id}")
                        # SELF-HEAL: a job that finishes while Firestore is unreachable holds its
                        # result (bounded) for the connection to come back, instead of spending
                        # the save's three fallback stages against a dead one. Returns at once
                        # when healthy. The save then goes through the CURRENT client.
                        fs_heal.wait_until_reachable(log=log, what=f"job {snap.id}'s result")
                        self._save_job_doc(self._live_ref(ref), patch, log)
                        # A completed grid sweep also lands in the Runs history, so web
                        # sweeps appear alongside the app's runs in users/{uid}/runs.
                        if job.get("type") in ("grid", "auto", "walkforward", "ai_optimize", "ai_evolve", "validate", "gate_validate", "book") and patch.get("status") == "done":
                            try:
                                _new_rid = self._persist_run(uid, job, patch.get("result") or {},
                                                             log, elapsed_s=_elapsed,
                                                             dup=dup_match)
                                # Stamp the run number back onto the job doc. A future duplicate
                                # can then name a RUN NUMBER outright instead of falling back to
                                # matching a job against run history by window and save time.
                                if _new_rid is not None:
                                    try:
                                        self._live_ref(ref).update({"run_id": _new_rid})
                                    except Exception:
                                        pass
                            except Exception as _e:
                                log(f"  (persist-run failed: {_e})")
                        n += 1
                    finally:
                        if _qm is not None:
                            _qm.running.discard(snap.id)
                        fs_heal.JOB_SLOT.release()
                if not _IS_WORKER:
                    self._wait_push_at = _push_waiting(_waiting, getattr(self, "_wait_push_at", 0.0), log)
        else:
            # No allowlist -> scan all users via collection_group (needs a one-time
            # COLLECTION_GROUP index; Firestore prints a create-link on first run).
            for snap in self.db.collection_group(self.col).where(filter=qf).stream():
                ref = snap.reference
                _ok, _why = host_pin_verdict(snap.to_dict(), _HOST_TAG)
                if not _ok:
                    log(f"  leave {snap.id} queued - {_why}")
                    continue
                with fs_heal.JOB_SLOT:           # a job held here is never self-restarted
                    ref.update({"status": "running", "startedAt": _now_utc()})
                    ref.update(process_job(snap.to_dict() or {}))
                n += 1
        return n

    def repair_provisional_run_ids(self, log=print):
        """Give every run saved under a PROVISIONAL id (see _next_run_id_legacy) its real
        sequential number: allocate one from the counter, re-save the doc under it, delete
        the provisional doc, point the job doc's run_id at the new number, and assign the
        per-family number the outage also skipped. Oldest provisional first, so order is
        kept. Stops quietly if reads are still failing; never raises."""
        from google.cloud.firestore_v1.base_query import FieldFilter as _FF
        n = 0
        for uid in (self.allow or []):
            try:
                root = self.db.collection("users").document(uid)
                runs = root.collection("runs")
                jobs = root.collection(self.col)
                try:                 # the PC holds every run: nothing provisional there = no read
                    from . import fs_local as _fl
                    _lr = _fl.coll(self.db, uid, "runs", kind="held", tag="prov", backstop=21600.0)
                    if _lr is not None and not list(_lr.where(filter=_FF("id_provisional", "==", True)).stream()):
                        continue
                except Exception:
                    pass
                prov = sorted(runs.where(filter=_FF("id_provisional", "==", True)).stream(),
                              key=lambda sn: float((sn.to_dict() or {}).get("id") or 0))
                for snap in prov:
                    d = snap.to_dict() or {}
                    old = d.get("id")
                    rid = self._next_run_id(uid)
                    if rid is None:
                        log("[run-id] reads still failing - provisional ids stay for now")
                        return n
                    d["id"] = rid
                    d.pop("id_provisional", None)
                    d["id_was_provisional"] = old
                    if not d.get("famKey"):
                        fk, fs = self._assign_family(uid, d.get("strategy") or "",
                                                     is_book=bool((d.get("book") or {}).get("legs")))
                        if fk:
                            d["famKey"], d["famSeq"] = fk, fs
                    runs.document(str(rid)).set(d)
                    snap.reference.delete()
                    for js in jobs.where(filter=_FF("run_id", "==", old)).stream():
                        try:
                            js.reference.update({"run_id": rid})
                        except Exception:
                            pass
                    log(f"[run-id] renumbered provisional run {old} -> #{rid} ({d.get('strategy')})")
                    n += 1
            except Exception as e:
                log(f"[run-id] repair skipped: {type(e).__name__}: {e}")
        return n

    def sweep_orphans(self, log=print, tag="sweep", dry_run=False):
        """Put every DEAD claimed job back on the queue. Dead = orphan_verdict() says so
        from the doc's heartbeat, the claiming runner's liveness and, for claims made by
        older code, the doc's last write. Own claims are skipped outright. Never raises -
        a sweep that could stop the runner is worse than a stranded job.

        BOTH claimed statuses are swept (2026-09-07). 'paused' looked safe to ignore
        because a paused job has a runner parked in its pause loop - until the machine
        slept overnight and took that runner with it, leaving NOISE_1_3_WIDE at 85%
        with nothing alive to resume it and no sweep that could see it. A paused job
        whose runner is still alive has a fresh heartbeat (the heartbeat thread runs
        through the pause loop), so it reads as alive here and is left alone.

        The requeue also DELETES `control`. The web writes control='pause'/'run' for the
        runner holding the job; once that runner is gone the flag means nothing, and a
        stale 'pause' riding a requeued doc would either park or bounce the next claim
        for ever. Same night, same lesson: three requeued validates each carried a
        pause the dead worker never got to act on."""
        from google.cloud.firestore_v1.base_query import FieldFilter as _FF
        from firebase_admin import firestore
        n = 0
        now = _now_utc()

        def _age_min(ts):
            if ts is None:
                return None
            try:
                if isinstance(ts, (int, float)):
                    ts = datetime.datetime.fromtimestamp(float(ts), datetime.timezone.utc)
                if getattr(ts, "tzinfo", None) is None:
                    ts = ts.replace(tzinfo=datetime.timezone.utc)
                return (now - ts).total_seconds() / 60.0
            except Exception:
                return None
        for uid in (self.allow or []):
            col = self.db.collection("users").document(uid).collection(self.col)
            # Two SEPARATE queries (status=='running', status=='paused') — each gets
            # its own max(1, n) minimum-charge floor (see _note_reads); combining them
            # into one len() before flooring would under-count an idle sweep that
            # finds nothing as 1 read instead of the 2 Firestore actually bills.
            # The PC's own copy of the claimed jobs first (the live feed keeps running / paused job
            # docs current): a sweep that finds every claim healthy there costs no read. The moment
            # ANY claim looks dead or stalled there, the verdict is taken again from Firestore -
            # a job is never requeued on the PC copy's word alone.
            _claimed = None
            try:
                from . import fs_local as _fl
                _lc = _fl.coll(self.db, uid, self.col, tag="orphan") if self.col == "backtests" else None
                if _lc is not None:
                    _claimed = (list(_lc.where(filter=_FF("status", "==", "running")).stream())
                                + list(_lc.where(filter=_FF("status", "==", "paused")).stream()))
                    for _s in _claimed:
                        _j = _s.to_dict() or {}
                        if _j.get("claimedBy") == _WORKER_ID:
                            continue
                        _hb = _age_min(_j.get("heartbeat_at"))
                        if is_research_beacon(_j):
                            _sus = _hb is not None and _hb >= ORPHAN_HB_STALE_MIN and not _j.get("stalled_at")
                        else:
                            _sus = orphan_verdict(_hb, _age_min(_s.update_time),
                                                  _claimant_alive(_j.get("claimedBy"), _j.get("claimHost")))[0]
                        if _sus:
                            _claimed = None
                            break
            except Exception:
                _claimed = None
            if _claimed is None:
                _running = list(col.where(filter=_FF("status", "==", "running")).stream())
                _note_reads("orphan", max(1, len(_running)))
                _paused = list(col.where(filter=_FF("status", "==", "paused")).stream())
                fs_heal.HEALTH.note_ok()
                _note_reads("orphan", max(1, len(_paused)))
                _claimed = _running + _paused
            for snap in _claimed:
                j = snap.to_dict() or {}
                if j.get("claimedBy") == _WORKER_ID:
                    continue          # mine, and I am alive
                hb = _age_min(j.get("heartbeat_at"))
                upd = _age_min(getattr(snap, "update_time", None))
                if is_research_beacon(j):
                    # Never requeued: its driver owns it and finish() closes it. A stale heartbeat only
                    # marks it STALLED, once (the top-bar dial already turns amber on the heartbeat age).
                    if hb is not None and hb >= ORPHAN_HB_STALE_MIN and not j.get("stalled_at"):
                        if dry_run:
                            log(f"[orphan:{tag}] {snap.id} research beacon {j.get('strategy')!r} - "
                                f"heartbeat {hb:.0f} min old: would mark STALLED (never requeued)")
                            continue
                        try:
                            snap.reference.update({
                                "stalled_at": now,
                                "stalled_note": (f"research beacon heartbeat {hb:.0f} min old at the {tag} "
                                                 f"sweep; left for its driver (beacons are never requeued)")})
                            log(f"[orphan] {snap.id}: research beacon {j.get('strategy')!r} marked STALLED "
                                f"(heartbeat {hb:.0f} min old) - not requeued")
                        except Exception as e:
                            log(f"[orphan] STALLED mark of {snap.id} failed: {type(e).__name__}: {e}")
                    continue
                dead, why = orphan_verdict(hb, upd, _claimant_alive(j.get("claimedBy"), j.get("claimHost")))
                if dry_run:
                    log(f"[orphan:{tag}] {snap.id} {j.get('strategy')} {j.get('progress')}% "
                        f"was={j.get('status')} claimedBy={j.get('claimedBy')} "
                        f"hb={hb if hb is None else round(hb, 1)} min "
                        f"upd={upd if upd is None else round(upd, 1)} min -> "
                        f"{'DEAD' if dead else 'alive'}: {why}")
                    if dead:
                        n += 1
                    continue
                if not dead:
                    continue
                try:
                    snap.reference.update({
                        "status": "queued", "progress": 0,
                        # the dead runner's pause/run flag would trap the next claim
                        "control": firestore.DELETE_FIELD,
                        "heartbeat_at": firestore.DELETE_FIELD,
                        "orphan_requeued_at": now,
                        "orphan_note": (f"requeued by the {tag} sweep: {why}; the job was "
                                        f"{j.get('status')} at {j.get('progress')}% under "
                                        f"{j.get('claimedBy')}"
                                        + (f"; stale control={j.get('control')!r} cleared"
                                           if j.get("control") else ""))})
                    n += 1
                    log(f"[orphan] requeued {snap.id}: {j.get('type', 'backtest')} "
                        f"{j.get('strategy')} (was {j.get('status')}, {why}, "
                        f"at {j.get('progress')}%)")
                except Exception as e:
                    log(f"[orphan] requeue of {snap.id} failed: {type(e).__name__}: {e}")
        if n:
            log(f"[orphan] {tag}: {n} stranded job(s) {'would be' if dry_run else ''} put back on the queue")
        return n


class CommandThread:
    """Daemon thread that serves READONLY_ACTIONS commands (get_bars, get_blotter,
    similar_setups, config_trades) immediately, in parallel with a backtest job that
    may be running in the main watch loop for 30-90+ minutes. Without this, a web
    request for chart candles or a trade blotter sits queued behind the running job
    until it finishes.

    VERIFIED 2026-09-08 (before removing this thread from workers, per the
    quota-fix below): this class serves ONLY the four READONLY_ACTIONS above —
    _serve() below has no branch for cancel/pause/resume/requeue, and no code path
    here ever writes a job's `control` field or a backtest doc's status to anything
    but this thread's own claim. Job control lives entirely in the main loop instead:
    a queued backtest's control=='stop'/'pause' is read and acted on inside
    FirestoreQueue.run_once() (the queued-docs poll, above), and requeuing a stranded
    claim is FirestoreQueue.sweep_orphans() (also above) — both run from main()'s
    watch loop, which every WORKER still executes. So a worker that never starts this
    thread loses nothing but the four read-only chart lookups, which it was never
    supposed to be answering anyway (see the 2026-09-07 WORKER_POLL_SEC note below,
    now superseded by not constructing the thread there at all).

    2026-09-08 listener conversion: the PRIMARY's flat POLL_SEC/BUSY_POLL_SEC timer
    below is now the FALLBACK, not the normal path. start_listeners()/_on_snapshot()/
    self.wake mirror FirestoreQueue's job-queue listener exactly (same on_snapshot +
    wake-Event + backstop-poll pattern — see start_listeners there) so an idle chart
    tab costs zero Firestore reads between actual get_bars/get_blotter requests,
    instead of a poll every POLL_SEC forever. See run_forever().

    Claim mechanism: an update-with-precondition write (Firestore `write_option
    (last_update_time=...)`), keyed off the exact snapshot this thread just read. If the
    doc changed since that read (e.g. another pass already claimed it), the precondition
    write is rejected and this thread backs off instead of double-serving. This is
    Firestore's normal optimistic-concurrency primitive — not a manual transaction, but
    equally atomic for a single-document claim like this one. Paired with the main loop's
    READONLY_ACTIONS skip (in run_commands) so there's no window where both loops try to
    serve the same doc.
    """

    POLL_SEC = 5.0
    # While the owner is actually clicking around a chart, a five-second look-round is
    # dead time on EVERY request. After serving anything, drop to a fast cadence for a
    # short while; an idle runner goes straight back to the slow one, so the daily
    # Firestore read budget is untouched except during a burst of real use.
    # (2026-09-08: this busy/idle split only matters on the flat-poll FALLBACK path
    # now — see run_forever — since the listener path serves on wake, not on a timer.)
    BUSY_POLL_SEC = 0.75
    BUSY_WINDOW_SEC = 45.0
    # A drain-only WORKER (_run_worker.vbs) exists to run backtest jobs, not to answer
    # get_bars/get_blotter chart lookups — yet main() used to start one of these
    # threads on EVERY process, unconditionally (found 2026-09-07), so with a primary
    # + 4 workers FIVE separate threads independently .stream()'d the SAME
    # users/{uid}/commands query. Only one ever won a given claim; the other four
    # paid the read for nothing. The 2026-09-07 fix slowed the 4 workers down to
    # WORKER_POLL_SEC/WORKER_BUSY_POLL_SEC (~6x fewer reads); the 2026-09-08 fix goes
    # further and stops main() from constructing this thread on a worker AT ALL (see
    # the class docstring's VERIFIED note) — so WORKER_POLL_SEC/WORKER_BUSY_POLL_SEC
    # are dead in production now. Kept because tests still construct CommandThread
    # directly with _IS_WORKER patched True and pin this cadence, and as the fallback
    # cadence value should a future caller ever run one there anyway.
    WORKER_POLL_SEC = 30.0
    WORKER_BUSY_POLL_SEC = 5.0

    def __init__(self, db, allow_uids, root, log=print):
        self.db = db
        self.allow = tuple(allow_uids or ())
        self.root = root
        self.log = log
        self._stop = False
        self._backoff = _Backoff()
        self._quota_backoff = 0.0
        # role-based cadence — see the WORKER_* comment above.
        self._poll_sec = self.WORKER_POLL_SEC if _IS_WORKER else self.POLL_SEC
        self._busy_poll_sec = self.WORKER_BUSY_POLL_SEC if _IS_WORKER else self.BUSY_POLL_SEC
        # Listener conversion (2026-09-08) — same wake-event pattern as
        # FirestoreQueue.wake (see start_listeners/_on_snapshot below).
        self.wake = threading.Event()
        self._watches = []

    def _log(self, msg):
        try:
            self.log(f"  [cmd-thread] {msg}")
        except Exception:
            pass

    def _on_snapshot(self, _col_snapshot, _changes, _read_time):
        """Firestore background-thread callback for the commands watch. Must stay
        cheap — no engine work, no Firestore writes here (same contract as
        FirestoreQueue._on_snapshot). Meters the delivery under bucket 'cmd' (same
        bucket the flat poll uses) with the minimum-charge floor — see _note_reads —
        then wakes run_forever."""
        try:
            _n = len(_changes) if _changes is not None else len(_col_snapshot or [])
            _note_reads("cmd", max(1, _n))
            fs_heal.HEALTH.note_ok()     # a snapshot only arrives from a live connection
        except Exception:
            pass
        if _snapshot_wants_wake(_changes):
            self.wake.set()

    def start_listeners(self, log=print, ready_timeout=15.0):
        """Attach an on_snapshot listener on status=='queued' for every allowlisted
        uid's commands subcollection — one listener per uid, same shape as
        FirestoreQueue.start_listeners (see that method's docstring for the design).
        Returns True if at least one listener confirms it's alive (fires its initial
        snapshot) within ready_timeout, else False so run_forever falls back to the
        flat POLL_SEC/BUSY_POLL_SEC poll. Never raises."""
        from google.cloud.firestore_v1.base_query import FieldFilter
        if not self.allow:
            return False
        qf = FieldFilter("status", "==", "queued")
        ready = threading.Event()

        def _cb(col_snapshot, changes, read_time):
            ready.set()
            self._on_snapshot(col_snapshot, changes, read_time)

        ok = 0
        for uid in self.allow:
            try:
                ref = self.db.collection("users").document(uid).collection("commands")
                watch = ref.where(filter=qf).on_snapshot(_cb)
                self._watches.append(watch)
                ok += 1
            except Exception as e:
                log(f"  [cmd-listener] {uid} setup failed: {type(e).__name__}: {e}")
        if not ok:
            return False
        # Firestore always fires an initial snapshot right after attach (even if
        # empty), so waiting here confirms the channel is actually live rather than
        # just "no exception was raised while attaching" — same check as
        # FirestoreQueue.start_listeners.
        return ready.wait(ready_timeout)

    def reattach_listeners(self, log=print):
        """After a self-heal rebuild - see FirestoreQueue.reattach_listeners. `self.db` is
        the runner's shared handle, so polls already use the new client; only the watches
        were bound to the old one."""
        return _reattach_watches(self, log)

    def _claim(self, snap):
        """Try to atomically flip one queued doc to running+claimedBy='cmdthread'.
        Returns the doc dict on success, or None if it lost the race (or any error) —
        never raises, so a flaky claim just means 'skip it, try again next poll'."""
        ref = snap.reference
        try:
            option = self.db.write_option(last_update_time=snap.update_time)
            ref.update({"status": "running", "claimedBy": "cmdthread"}, option=option)
            return snap.to_dict() or {}
        except Exception as e:
            self._log(f"claim lost (already served elsewhere): {type(e).__name__}: {e}")
            return None

    def _serve(self, ref, action, doc):
        """Serve one command exactly like the main loop's inline blocks did — same
        result/status/finishedAt shape, same json_safe."""
        payload = doc.get("payload") or {}
        refused = command_refusal(action)
        if refused:
            res = refused
        elif action == "get_blotter":
            from api.blotter import load_blotter_rows
            res = load_blotter_rows(self.root, payload, self._log)
        elif action == "get_bars":
            from api.bars import load_session_bars
            res = load_session_bars(self.root, payload, self._log)
        elif action == "similar_setups":
            from api.similar import find_similar_setups
            res = find_similar_setups(self.root, payload, self._log)
        elif action == "config_trades":
            from api.configs import load_config_trades
            res = load_config_trades(self.root, payload, self._log)
        else:
            res = {"ok": False, "error": f"unsupported readonly action {action!r}"}
        ref.update({"status": "done" if res.get("ok") else "error",
                    "result": pack_command_result(res), "finishedAt": time.time()})

    def _poll_uid(self, uid) -> int:
        from google.cloud.firestore_v1.base_query import FieldFilter
        col = self.db.collection("users").document(uid).collection("commands")
        qf = FieldFilter("status", "==", "queued")
        n = 0
        _docs = list(col.where(filter=qf).limit(CMD_POLL_LIMIT).stream())
        fs_heal.HEALTH.note_ok()
        # minimum-charge rule: see _note_reads — one query per uid, even empty.
        _note_reads("cmd", max(1, len(_docs)))
        for snap in _docs:
            doc = snap.to_dict() or {}
            action = doc.get("action")
            # filtered client-side (not a second `where`) so this stays the same simple
            # single-field status=='queued' query the main loop already uses -- adding a
            # second equality/IN clause here would need a composite index.
            if action not in READONLY_ACTIONS:
                continue
            claimed = self._claim(snap)
            if claimed is None:
                continue
            ref = snap.reference
            try:
                self._serve(ref, action, claimed)
            except Exception as e:
                # A crash inside one command must never take down the thread — mark that
                # one doc as errored and move on to the next.
                try:
                    ref.update({"status": "error", "error": f"{type(e).__name__}: {e}",
                                "finishedAt": time.time()})
                except Exception:
                    pass
                self._log(f"{action} for {uid} failed: {type(e).__name__}: {e}")
            n += 1
        return n

    def poll_once(self) -> int:
        """One pass over every allowlisted uid. Never raises — a per-uid failure (bad
        query, transient Firestore error, etc.) is logged and skipped so the rest of the
        allowlist and the next poll are unaffected.

        A repeated Firestore 429 (ResourceExhausted) is treated specially: it stops
        this pass early and sets self._quota_backoff so run_forever sleeps a lot
        longer than usual instead of hammering an already-exhausted quota at the
        normal cadence (2026-09-07 — see _Backoff)."""
        n = 0
        for uid in self.allow:
            try:
                n += self._poll_uid(uid)
            except Exception as e:
                fs_heal.HEALTH.note_fail(e)
                if _is_quota_exhausted(e):
                    self._quota_backoff = self._backoff.hit()
                    self._log(f"quota exceeded (429) - backing off {self._quota_backoff:g}s")
                    return n
                self._log(f"uid {uid} poll skipped: {type(e).__name__}: {e}")
        self._backoff.ok()
        self._quota_backoff = 0.0
        return n

    def run_forever(self):
        """Thread target: serve queued READONLY_ACTIONS commands until the process
        exits (daemon thread, so it never blocks shutdown).

        2026-09-08: listener-driven, not a flat timer. Attaches start_listeners()
        first; on success this loop blocks on self.wake (set by _on_snapshot) instead
        of sleeping a fixed POLL_SEC every tick, with a LISTENER_BACKSTOP_SEC poll
        underneath in case the channel wedges silently — same belt-and-suspenders the
        job queue already uses (see main()'s queue-listener setup). Falls back to the
        old flat POLL_SEC/BUSY_POLL_SEC poll if the listener never attaches (or there
        is no allowlist to watch, e.g. the LocalQueue test path never calls this).

        A crash anywhere in poll_once is swallowed here too, belt-and-suspenders on
        top of poll_once's own per-uid guard."""
        listener_ok = False
        try:
            listener_ok = self.start_listeners(log=self._log)
        except Exception as e:
            self._log(f"listener setup failed: {type(e).__name__}: {e}")
        if listener_ok:
            self._log("cmd listener: ON (get_bars/get_blotter/similar_setups/"
                      f"config_trades served on wake; backstop poll "
                      f"{LISTENER_BACKSTOP_SEC:g}s)")
        else:
            self._log(f"cmd listener: FAILED -> polling every {self._poll_sec:g}s")
        next_backstop = time.time() + LISTENER_BACKSTOP_SEC
        last_served = 0.0
        while not self._stop:
            if listener_ok:
                if self.wake.is_set():
                    self.wake.clear()
                    reason = "listener"
                elif time.time() >= next_backstop:
                    reason = "backstop"
                else:
                    reason = None
            else:
                reason = "poll"
            served = 0
            if reason:
                try:
                    served = self.poll_once()
                except Exception as e:
                    self._log(f"loop error (continuing): {type(e).__name__}: {e}")
                if served:
                    last_served = time.time()
                    # The busy-cadence (0.75s) behaviour becomes: after serving,
                    # immediately re-check once (there may be more queued right
                    # behind it — a burst of chart clicks, or more docs than
                    # CMD_POLL_LIMIT in one pass) — then wait for the next wake.
                    if not self._quota_backoff:
                        try:
                            more = self.poll_once()
                            if more:
                                served += more
                                last_served = time.time()
                        except Exception as e:
                            self._log(f"loop error (continuing): {type(e).__name__}: {e}")
                if reason == "backstop":
                    next_backstop = time.time() + LISTENER_BACKSTOP_SEC
                    if served:
                        self._log(f"[backstop] found {served} command(s) the "
                                  f"listener missed -- channel may be stale")
            if self._quota_backoff:
                time.sleep(self._quota_backoff)
                continue
            if listener_ok:
                wait_s = max(0.05, next_backstop - time.time())
                self.wake.wait(timeout=wait_s)
            else:
                busy = (time.time() - last_served) < self.BUSY_WINDOW_SEC
                time.sleep(self._busy_poll_sec if busy else self._poll_sec)


def _reattach_watches(owner, log=print):
    """Shared by FirestoreQueue / CommandThread.reattach_listeners: unsubscribe the old
    watches on a daemon thread (a watch on a stuck channel must not stall the monitor) and
    attach new ones through owner.start_listeners(ready_timeout=0). False (and nothing
    done) when the owner had no watches - it was on the plain-poll fallback."""
    old = list(getattr(owner, "_watches", None) or [])
    if not old:
        return False
    owner._watches = []

    def _drop():
        for w in old:
            try:
                w.unsubscribe()
            except Exception:
                pass
    threading.Thread(target=_drop, daemon=True, name="fs-unwatch").start()
    try:
        owner.start_listeners(log=log, ready_timeout=0.0)
    except Exception as e:
        log(f"[fs-health] re-attaching listeners failed: {type(e).__name__}: {e}")
    return True


def _start_fs_heal(q, cmd_thread=None, refresh_busy=None, log=print, start=True):
    """Start the Firestore self-heal monitor (api/fs_heal.py) for this runner on its own
    daemon thread. Split out of main() so the wiring is unit-testable. Returns the Monitor."""
    def _reattach():
        q.reattach_listeners(log=log)
        if cmd_thread is not None:
            cmd_thread.reattach_listeners(log=log)

    def _extra_busy():
        if refresh_busy is not None and refresh_busy.is_set():
            return "a master refresh is running"
        return None
    mon = fs_heal.Monitor(q.db, probe=q.probe, on_rebuild=_reattach, extra_busy=_extra_busy,
                          is_worker=_IS_WORKER, worker_n=os.environ.get("EDGELOG_WORKER"),
                          log=log)
    if start:
        threading.Thread(target=mon.run_forever, daemon=True, name="fs-heal").start()
    log(mon.describe())
    return mon


def auto_pine(log=print, limit=25, provider=None):
    """Generate a .pine for every strategy that lacks one, via the keyless/local AI
    (module _PINE first, then claude-cli/ollama). Skips the scaffold fallback so a
    missing .pine is retried next startup if the AI was unreachable. Runs once on
    --watch start (and after auto-refresh). Once a .pine exists the strategy drops out
    of the list, so this is self-limiting."""
    from api.lib_commands import process_command
    missing = [s for s in ae.list_strategies() if not s.get("has_pine")]
    if not missing:
        log("[auto-pine] all strategies already have a .pine."); return 0
    log(f"[auto-pine] {len(missing)} strategy(ies) missing .pine — converting (keyless AI)…")
    made = 0
    for s in missing[:limit]:
        payload = {"file": s["file"], "no_scaffold": True}
        if provider:
            payload["provider"] = provider
        r = process_command("make_pine", payload, log=lambda *_: None)
        if r.get("ok"):
            made += 1; log(f"   OK {s['file']} -> {r.get('made')} (via {r.get('via')})")  # ASCII on purpose: the launcher redirects stdout to a cp1252 log and a checkmark raised UnicodeEncodeError, which skipped the whole startup step (seen 2026-09-08)
        else:
            log(f"   – {s['file']}: {r.get('error')}")
    log(f"[auto-pine] {made}/{len(missing)} converted.")
    return made


def _start_quiet(q, uids, log=print, start=True):
    """QUIET MODE monitor (OWNER 10-27, tools/quiet.py). PRIMARY: reads each uid's button doc
    users/{uid}/control/quiet once a minute (1,440 reads/day/uid), writes quiet_state.json and
    the quiet_status doc. WORKER: no Firestore reads - it follows the primary's state file (and
    computes the auto window itself when that is stale). Returns None if tools/quiet.py cannot
    load: quiet mode then never gates anything (fail-open)."""
    try:
        from tools import quiet as _qmod
    except Exception as e:
        log(f"[quiet] not available ({type(e).__name__}: {e}) - nothing is gated")
        return None
    _uids = [u.strip() for u in (uids or []) if u and u.strip()]
    mon = _qmod.QuietMonitor(db=None if _IS_WORKER else q.db, uids=_uids, log=log)
    try:
        mon.tick()
    except Exception as e:
        log(f"[quiet] first tick failed: {type(e).__name__}: {e}")
    if start:
        mon.run_thread()
    log(f"quiet mode: {'button + ' if not _IS_WORKER else 'state file + '}{_qmod.WHY_AUTO} + "
        f"local flag {_qmod.quiet_file()} - now {'QUIET (' + str(mon.state[1]) + ')' if mon.state[0] else 'off'}")
    return mon


def _start_cmd_thread_if_primary(a, q):
    """Start the CommandThread daemon (get_bars/get_blotter/similar_setups/
    config_trades) unless this process is a drain-only WORKER — split out of main()
    so the 2026-09-08 "workers don't get one at all" rule is unit-testable without
    running the full --watch loop (which never returns). See the call site in
    main() and CommandThread's docstring for why a worker doesn't need this: it only
    ever serves READONLY_ACTIONS, and job control (cancel/pause/resume/requeue)
    lives in FirestoreQueue.run_once/sweep_orphans instead, which every worker still
    runs unchanged. Returns the CommandThread instance if one was started, else
    None. No-ops (returns None) when not using Firestore at all (the LocalQueue test
    path has no commands subcollection to poll)."""
    if not a.firestore:
        return None
    if _IS_WORKER:
        print("cmd server: OFF on a WORKER (the primary answers "
              "get_bars/get_blotter/similar_setups/config_trades)")
        return None
    cmd_thread = CommandThread(q.db, a.allow_uid, ROOT, log=print)
    threading.Thread(target=cmd_thread.run_forever, daemon=True,
                     name="cmd-thread").start()
    return cmd_thread


class LoopWatchdog:
    """Says out loud when the runner's main watch loop has stopped going round, and
    (unless told not to) takes the process down so the launcher brings a fresh one up.

    WHY. The runner can be alive as a process and dead as a service: the watch loop is
    one long `while True` that calls into Firestore, the paper hooks, the orphan sweep
    and the queue. Any one of those can block forever on a socket that never times out,
    and when it does nothing in the log says so - the last line is just whatever printed
    before the hang, and the owner finds out hours later because a queued job never ran.
    Nothing was watching the watcher.

    HOW. The loop calls beat() once per completed pass. A daemon thread wakes every
    CHECK_SEC and compares the stamp against now:
      * A pass that is legitimately slow is NOT a hang. A validate runs 30-90 minutes
        inside run_once(), so the loop wraps that call in busy(): while the runner is
        working a job the watchdog is silent, however long it takes. The alarm is for an
        IDLE loop that has stopped ticking - that can only be a block.
      * First stale check SHOUTS (one line per check, with the age and the last pass's
        reason) and keeps shouting. It never exits on the first one: a one-off slow
        Firestore call should not cost the owner a restart.
      * After GRACE consecutive stale checks it calls os._exit(3). os._exit, not
        sys.exit: the point is that a thread somewhere is wedged, so an orderly shutdown
        that joins threads is exactly what will not finish. Exit code 3 reads as
        "watchdog killed it" in the launcher log.

    A restart is safe HERE and nowhere else: the watchdog only fires when no job is in
    flight, so it cannot kill a mid-flight backtest and leave its doc stuck on
    status='running' (the standing hard rule about runner restarts). Jobs that were
    already orphaned by something else are picked up by the boot orphan sweep.

    KNOBS. EDGELOG_LOOP_WATCHDOG_SEC sets the stale threshold in seconds (default 600;
    0 or a negative number turns the watchdog off entirely). EDGELOG_LOOP_WATCHDOG_EXIT=0
    keeps the shouting and never exits.
    """
    CHECK_SEC = 30.0
    GRACE = 3

    def __init__(self, stale_sec=None, allow_exit=None, log=print, exiter=None):
        if stale_sec is None:
            try:
                stale_sec = float(os.environ.get("EDGELOG_LOOP_WATCHDOG_SEC") or 600)
            except (TypeError, ValueError):
                stale_sec = 600.0
        if allow_exit is None:
            allow_exit = (os.environ.get("EDGELOG_LOOP_WATCHDOG_EXIT") or "1").strip() not in ("0", "false", "off")
        self.stale_sec = float(stale_sec)
        self.allow_exit = bool(allow_exit)
        self.log = log
        self._exit = exiter or (lambda code: os._exit(code))
        self._lock = threading.Lock()
        self._stamp = time.time()
        self._busy = False
        self._busy_what = ""
        self._note = "boot"
        self._strikes = 0
        self._thread = None

    # ── called from the loop ────────────────────────────────────────────────
    def beat(self, note=""):
        """One completed pass of the watch loop."""
        with self._lock:
            self._stamp = time.time()
            if note:
                self._note = str(note)
            self._strikes = 0

    def busy(self, what=""):
        """Context manager: the loop is doing real work, not hung. Also beats on exit,
        so a 90-minute validate is one long pass and not 180 stale checks."""
        return _Busy(self, what)

    def _set_busy(self, flag, what=""):
        with self._lock:
            self._busy = bool(flag)
            self._busy_what = str(what or "")
            if not flag:
                self._stamp = time.time()
                self._strikes = 0

    # ── the thread ──────────────────────────────────────────────────────────
    def start(self):
        if self.stale_sec <= 0:
            self.log("[watchdog] OFF (EDGELOG_LOOP_WATCHDOG_SEC=%g)" % self.stale_sec)
            return None
        self._thread = threading.Thread(target=self._run, daemon=True, name="loop-watchdog")
        self._thread.start()
        self.log("[watchdog] on: shouts when the idle watch loop stops ticking for "
                 "%.0fs%s" % (self.stale_sec,
                              ", restarts after 3 strikes" if self.allow_exit else " (shout only)"))
        return self._thread

    def check(self, now=None):
        """One watchdog check. Returns 'ok', 'busy', 'stale' or 'exit'. Separated from
        the sleep loop so a test can drive it without waiting on wall-clock time."""
        now = time.time() if now is None else now
        with self._lock:
            if self._busy:
                return "busy"
            age = now - self._stamp
            if age <= self.stale_sec:
                return "ok"
            self._strikes += 1
            strikes, note = self._strikes, self._note
        self.log("[watchdog] THE WATCH LOOP HAS STOPPED TICKING - no completed pass for "
                 "%.0fs (limit %.0fs), no job in flight, strike %d of %d. Last pass: %s"
                 % (age, self.stale_sec, strikes, self.GRACE, note))
        if strikes >= self.GRACE:
            if not self.allow_exit:
                self.log("[watchdog] NOT restarting (EDGELOG_LOOP_WATCHDOG_EXIT=0) - the "
                         "runner is wedged and needs a hand")
                return "stale"
            self.log("[watchdog] restarting the runner now (exit 3) - nothing was running, "
                     "so no job is being killed; the launcher brings a fresh one up")
            try:
                sys.stdout.flush()
            except Exception:
                pass
            self._exit(3)
            return "exit"
        return "stale"

    def _run(self):
        while True:
            time.sleep(self.CHECK_SEC)
            try:
                self.check()
            except Exception as e:                       # never let the watcher die
                try:
                    self.log("[watchdog] check skipped: %s: %s" % (type(e).__name__, e))
                except Exception:
                    pass


class _Busy:
    """`with WD.busy("run_once"):` - the loop is working, not wedged."""
    def __init__(self, wd, what=""):
        self.wd, self.what = wd, what

    def __enter__(self):
        self.wd._set_busy(True, self.what)
        return self.wd

    def __exit__(self, *exc):
        self.wd._set_busy(False)
        return False


# One per process, wired up in main() right before the watch loop. Module level so the
# hooks and the queue can beat it too if they ever need to.
WD = None


def main(argv=None):
    ap = argparse.ArgumentParser(description="EDGELOG local job runner")
    ap.add_argument("--firestore", action="store_true", help="use Firestore queue")
    ap.add_argument("--cred", help="Firebase service-account JSON path")
    ap.add_argument("--allow-uid", action="append", default=[], help="allowlisted Firebase uid (repeatable)")
    ap.add_argument("--collection", default="backtests")
    ap.add_argument("--sync-runs", action="store_true", help="push run history to Firestore (also done on --watch start)")
    ap.add_argument("--watch", action="store_true", help="keep polling instead of one pass")
    ap.add_argument("--interval", type=float, default=3.0, help="poll seconds in --watch")
    ap.add_argument("--refresh-min", type=float, default=30.0,
                    help="auto-refresh masters (Yahoo + watch-folder ingest) every N minutes "
                         "while --watch (0 disables); also runs once on start")
    ap.add_argument("--nt-fills", default=os.environ.get("EDGELOG_NT_FILLS", r"C:\EdgeLog\fills.csv"),
                    help="path to the NinjaTrader fills CSV written by the EdgeLogExport AddOn "
                         "(default C:\\EdgeLog\\fills.csv). Synced into users/{uid}/trades.")
    ap.add_argument("--trades-sec", type=float, default=20.0,
                    help="auto-sync NinjaTrader trades every N seconds while --watch "
                         "(0 disables); also runs once on start")
    ap.add_argument("--webull-keys", default=os.environ.get("EDGELOG_WEBULL_KEYS", r"C:\EdgeLog\webull_keys.json"),
                    help="path to the Webull OpenAPI keys JSON (app_key/app_secret; kept OUTSIDE "
                         "the repo). Pull is self-gated to ONCE per NY day. Empty string disables.")
    ap.add_argument("--auto-pine", dest="auto_pine", action="store_true", default=False,
                    help="on --watch start, auto-generate a .pine for every strategy missing one "
                         "(default OFF — costs AI calls; the web MAKE PINE button is the per-click path)")
    ap.add_argument("--pine-provider", default=None,
                    help="AI provider for auto-pine: ollama (free local qwen, default) | claude-cli "
                         "(uses Claude credits) | anthropic")
    a = ap.parse_args(argv)
    _refusal = _cloud_runner_refusal()
    if _refusal:
        print(_refusal, flush=True)
        sys.exit(CLOUD_REFUSAL_EXIT)

    def _refresh(tag="auto-refresh"):
        """Pull fresh Yahoo bars + ingest the TradingView watch-folder into masters
        (reusing optimizer.py's exact logic), then re-publish meta so the web Library
        shows the updated data + sync time. Network/IO errors never kill the runner."""
        try:
            from api.augur_refresh import (_et_now, run_adjusted_refresh, run_auto_refresh,
                                           run_coarse_refresh)
            # The once-a-day gates are judged on when the PULL started, not on when the rebuild
            # ended: a chain that pulled at 16:05 ET and finished at 16:20 must not use up the
            # day, or the 16:15 ET after-close refresh would skip the rebuild it exists for.
            t0 = _et_now()
            print(f"[{tag}] refreshing masters (Yahoo + watch-folder)…")
            changes = run_auto_refresh()
            # EVERY line, not the first 12 (MANAGER review 2026-09-30, finding 6). On the
            # night NOADJ_NQ_5m_ETH was truncated, the pass logged '15 master(s) updated'
            # and only 12 change lines, so the one that would have shown the row count
            # collapsing was the evidence that got cut. A refusal or a shrink must never be
            # the line that falls off the end.
            for line in changes:
                print("   " + log_safe(line))
            print(f"[{tag}] {len(changes)} master(s) updated.")
            # The 2m-60m masters are resampled from those parents, so they go after,
            # never before. Forced at startup, otherwise once an ET day past 17:25.
            # A worker never reaches here (it runs with --refresh-min 0), so only the
            # primary writes them and two processes cannot collide.
            try:
                coarse = run_coarse_refresh(force=(tag == "startup"), now=t0)
                for line in coarse[:40]:
                    print("   " + log_safe(line))
                if coarse:
                    print(f"[{tag}] coarse masters (2m-60m) refreshed.")
            except Exception as _ce:
                print(f"[{tag}] coarse refresh skipped: {type(_ce).__name__}: {_ce}")
            # LAST in the chain: the roll-corrected twins are rebuilt FROM the masters
            # the two steps above just wrote. Its own once-a-day marker, so a failed
            # coarse step cannot make it skip a day (or run twice).
            try:
                adj = run_adjusted_refresh(force=(tag == "startup"), now=t0)
                for line in adj[:24]:
                    print("   " + log_safe(line))
                if adj:
                    print(f"[{tag}] roll-corrected masters (ADJ_/FADJ_) rebuilt.")
            except Exception as _ae:
                print(f"[{tag}] adjusted rebuild skipped: {type(_ae).__name__}: {_ae}")
            if a.firestore:
                q.sync_meta()
        except Exception as e:
            print(f"[{tag}] skipped: {type(e).__name__}: {e}")

    # The master refresh is NOT quick: measured 2026-09-07 it costs ~67 s even when it
    # changes nothing, because it execs optimizer.py's 9,700-line backend to reuse that
    # app's proven refresh. On the main loop that is 67 s per pass in which no job is
    # claimed - at boot, and again every refresh-min. It owns a thread now. The flag
    # keeps two refreshes from ever overlapping, which matters more than it used to:
    # a refresh WRITES masters while five runner processes are reading them.
    _refresh_busy = threading.Event()
    _refresh_gate = threading.Lock()   # main loop and after-close thread both start refreshes
    # QUIET MODE (OWNER 10-27, tools/quiet.py). Built below once the queue exists; until then
    # (and on the LocalQueue path) nothing is gated.
    _quiet = [None]

    def _refresh_async(tag="auto-refresh"):
        # QUIET: the whole refresh chain (auto-refresh, coarse 2m-60m, build_adjusted_masters)
        # is deferred while quiet and runs ONCE when quiet ends (QuietMonitor.tick).
        # Returns True when the refresh was started (or handed to quiet mode), False when a
        # refresh was already running - the after-close slot then retries on the next pass.
        if _quiet[0] is not None and _quiet[0].defer("master refresh",
                                                     lambda: _run_deferred_refresh(
                                                         _refresh_busy, _refresh_async, tag)):
            return True
        with _refresh_gate:
            if _refresh_busy.is_set():
                if tag != "after-close":      # the slot watch retries every 20 s: no log spam
                    print(f"[{tag}] skipped: the previous refresh is still running")
                return False
            _refresh_busy.set()

        def _go():
            try:
                _refresh(tag)
            finally:
                _refresh_busy.clear()
        threading.Thread(target=_go, daemon=True, name="master-refresh").start()
        return True

    if a.firestore:
        q = FirestoreQueue(a.cred, a.collection, a.allow_uid, nt_fills=a.nt_fills,
                           webull_keys=a.webull_keys)
        print(f"EDGELOG runner v{_web_version()}: Firestore '{a.collection}', allow {a.allow_uid or 'ALL (no uid filter!)'}")
        if a.watch:
            _quiet[0] = q.quiet = _start_quiet(q, a.allow_uid, log=print)
        print(f"role: {('WORKER ' + str(os.environ.get('EDGELOG_WORKER'))) if _IS_WORKER else 'PRIMARY'} "
              f"(pid {os.getpid()}) - side duties {'OFF' if _IS_WORKER else 'ON'}, orphan sweep every "
              f"{ORPHAN_SWEEP_SEC:g}s, heartbeat every {HEARTBEAT_SEC:g}s, "
              f"free-RAM floor {MIN_FREE_MEM_BYTES / 1024 ** 3:.1f} GiB"
              f"{'' if _psutil else ' (psutil missing: timestamp rules only)'}")
        print(f"host tag: {_HOST_TAG or 'none'} (EDGELOG_HOST_TAG) - "
              + ("takes backtests" if _HOST_TAG == DESKTOP_TAG else
                 "leaves every backtest to the desktop unless the job carries ownerRazerOk"))
        # Read-quota meter (2026-09-07): this process reports its OWN Firestore read
        # burn once a minute, so the next quota exhaustion is measured, not guessed
        # at. See _read_meter_thread / _note_reads above.
        threading.Thread(target=_read_meter_thread, args=(None, 60.0, print),
                         daemon=True, name="read-meter").start()
        if a.nt_fills:
            _present = os.path.exists(a.nt_fills)
            print(f"NinjaTrader trade sync: {a.nt_fills} "
                  f"({'found' if _present else 'not present yet — install the EdgeLogExport AddOn'}), "
                  f"every {a.trades_sec:g}s" if a.trades_sec > 0 else "(auto OFF)")
        if a.webull_keys:
            from api import webull_sync as _wb
            _wb_ok = _wb.load_keys(a.webull_keys) is not None
            print(f"Webull trade sync: {a.webull_keys} "
                  f"({'keys found' if _wb_ok else 'not configured yet — paste App Key/Secret into the file'}), "
                  f"once per NY day")
        if _etfbook is not None:
            print(f"ETF dip book #332 SHADOW leg ({_etfbook.LEG_KEY}): once per trading day "
                  f"at/after {_etfbook.MIN_ET_FOR_TODAY[0]:02d}:"
                  f"{_etfbook.MIN_ET_FOR_TODAY[1]:02d} ET -- appends the day's "
                  f"{'/'.join(_etfbook.TICKERS)} bar, re-runs {len(_etfbook.BOOK_CELLS)} legs, "
                  f"writes shadow signals. NO ORDERS, ever.")
        if _qqq_paper is not None:
            print("QQQ paper (tools/qqq_paper.py): re-syncs ~every 2min during market "
                  "hours (Mon-Fri 09:28-16:05 ET) + one final post-close run, "
                  "publishes users/{uid}/meta/qqq_paper")
        if _spy_daily is not None:
            print(f"SPY benchmark (api/spy_daily.py): once per trading day at/after "
                  f"{_spy_daily.MIN_ET_FOR_TODAY[0]:02d}:{_spy_daily.MIN_ET_FOR_TODAY[1]:02d} ET, "
                  f"pulls SPY daily closes from Alpaca and writes users/{{uid}}/meta/spy_daily "
                  f"-- no-ops with one log line until an Alpaca key is configured")
        if (a.sync_runs or a.watch) and _IS_WORKER:
            # A worker drains jobs only. The run-history push (106 writes) and the
            # masters re-scan behind sync_meta (~3 CPU-minutes over 1.3 GB of CSVs, per
            # process, all at once when several workers start) belong to the PRIMARY;
            # on 2026-09-07 three fresh workers sat in this scan for minutes before
            # claiming their first job.
            print("run history + meta sync: skipped on a WORKER (the primary owns it)")
        elif a.sync_runs or a.watch:
            # BOOT CHORES DO NOT BLOCK THE FIRST CLAIM (2026-09-07). Publishing the
            # run history and the strategy/master metadata is what the web READS; it is
            # not a precondition for RUNNING anything. It used to sit in front of the
            # watch loop, and with the master refresh behind it the runner could take
            # minutes to claim its first job while a full queue waited and the machine
            # idled - worst seen was a boot that had not claimed anything 7 minutes in,
            # re-profiling masters the NinjaTrader capture had just rewritten. On the
            # thread the loop reaches 'watching' in seconds and the publish lands when
            # it lands. The one-shot `--sync-runs` path still runs inline: that process
            # exits as soon as this returns, so a thread would be killed mid-write.
            def _boot_chores():
                try:
                    with _fs_section("runs_sync"):
                        q.sync_runs(); q.sync_meta()
                except Exception as e:
                    # Don't let a transient error (e.g. Firestore 429 quota) kill the
                    # runner before it reaches the watch loop — trade sync must still
                    # come up.
                    print(f"[sync-runs] startup skipped: {type(e).__name__}: {e}")
                if a.watch and a.refresh_min > 0:
                    if _quiet[0] is not None and _quiet[0].defer(
                            "master refresh", lambda: _refresh_async("startup")):
                        return
                    # marked busy like the timer refresh, so the self-heal never restarts
                    # the primary while it is writing masters
                    _refresh_busy.set()
                    try:
                        _refresh("startup")
                    finally:
                        _refresh_busy.clear()
            if a.watch:
                print("syncing run history + meta: on a background thread "
                      "(jobs start claiming now)")
                threading.Thread(target=_boot_chores, daemon=True,
                                 name="boot-chores").start()
            else:
                print("syncing run history + meta…")
                _boot_chores()
        if a.sync_runs and not a.watch:
            return
    else:
        q = LocalQueue()
        print(f"EDGELOG runner v{_web_version()}: local queue at {JOBS_DIR}")

    # Trial-cache state on boot (docs/INCREMENTAL_BACKTEST_REUSE.md §3: "the runner
    # should log its epoch on boot"). Makes "is the cache actually on?" answerable
    # from runner.log alone rather than by guessing at the launcher's env.
    try:
        print(f"trial cache: {'ON' if TC.is_enabled() else 'OFF'} "
              f"(env AUGUR_TRIAL_CACHE={os.environ.get('AUGUR_TRIAL_CACHE','') or '(unset)'}, "
              f"epoch {ae.ENGINE_CACHE_EPOCH})")
    except Exception:
        pass

    if a.watch:
        # Parallel command server (item: "why do I wait behind a backtest?"): serves
        # get_bars/get_blotter off a separate daemon thread so those two web lookups
        # never queue behind a 30-90 min job in the main loop below. Firestore-only
        # (the LocalQueue test path has no commands subcollection to poll).
        #
        # 2026-09-08: NOT on a WORKER. Verified (see CommandThread's docstring) that
        # this thread only ever serves READONLY_ACTIONS (get_bars/get_blotter/
        # similar_setups/config_trades) -- all job control (cancel/pause/resume/
        # requeue) runs in FirestoreQueue.run_once/sweep_orphans on the main loop
        # below, which a worker still executes unchanged. A drain-only worker was
        # never supposed to answer chart lookups in the first place, so it now
        # starts zero extra listeners/threads for this instead of just polling them
        # slower (the 2026-09-07 fix) -- one less of the 5 processes touching
        # users/{uid}/commands at all when nobody asked it to. (Split into
        # _start_cmd_thread_if_primary so this rule is unit-testable.)
        _cmd_thread = _start_cmd_thread_if_primary(a, q)
        # Job-queue / command listener conversion (item #36): on_snapshot listeners
        # replace the tight poll loop below with an event-driven wake, cutting idle
        # Firestore reads (~5,800/day at --interval 30 x2 queries). A slow backstop
        # poll (LISTENER_BACKSTOP_SEC) still runs underneath in case the channel
        # wedges silently — same failure mode as the web client's cmd-channel
        # (see MEMORY "EDGELOG cmd-channel lessons").
        listener_ok = False
        if a.firestore:
            try:
                listener_ok = q.start_listeners(log=print)
            except Exception as e:
                print(f"[listener] setup failed: {type(e).__name__}: {e}")
        if a.firestore:
            if listener_ok:
                print(f"queue listener: ON (backstop poll {LISTENER_BACKSTOP_SEC:g}s)")
            else:
                print(f"queue listener: FAILED -> polling every {a.interval:g}s")
            # FIRESTORE SELF-HEAL monitor (api/fs_heal.py) - own thread, every runner.
            try:
                _start_fs_heal(q, _cmd_thread, _refresh_busy, log=print)
            except Exception as e:
                print(f"[fs-health] monitor not started: {type(e).__name__}: {e}")
        next_backstop = time.time() + LISTENER_BACKSTOP_SEC
        next_sweep = time.time() + ORPHAN_SWEEP_SEC   # periodic orphan sweep (see sweep_orphans)
        next_health = 0.0   # first pass runs immediately, then every HEALTH_SEC
        next_pc_load = 0.0  # board item 12: see api/pc_load.py
        # The last reading we actually WROTE, per uid. pc_load.publish compares against it
        # and skips a reading that has not moved, so this must hold the last PUBLISHED
        # report - not the last one taken - or the throttle would never see a slow drift.
        pc_load_last = {}
        # LOCAL STORE (owner 11-29): keep tools/fs_mirror.py current with what this process writes, and on
        # the primary host its local server + the one publisher. Every switch is OFF until
        # C:/EdgeLog/fs_mirror/config.json turns it on -- see api/fs_local.py.
        if a.firestore:
            try:
                from . import fs_local as _fs_local
                _fs_local.start(q.db, primary=not _IS_WORKER, log=print)
            except Exception as e:
                print(f"[mirror] hook error: {type(e).__name__}: {e}")
        # The NT bridge watchdog runs on its OWN thread now -- see
        # _bridge_watchdog_thread for why. Nothing in the main loop republishes it.
        if a.firestore and not _IS_WORKER:
            _bw_uids = [u.strip() for u in (a.allow_uid or []) if u and u.strip()]
            if _bw_uids:
                threading.Thread(target=_bridge_watchdog_thread,
                                 args=(q.db, _bw_uids), daemon=True,
                                 name='nt-bridge-watchdog').start()
                print(f"nt bridge watchdog: ON (own thread, every {BRIDGE_SEC:g}s)")
        # QQQ SHADOW execution adapter (api/qqq_exec.py) -- own thread, same pattern as
        # the nt-bridge watchdog above: it must keep ticking every ~5s during the market
        # session regardless of how long a backtest job is holding the main loop.
        # SHADOW ONLY -- see that module's docstring; no order is ever sent anywhere.
        if a.firestore and _qqq_exec is not None and not _IS_WORKER:
            _qe_uids = [u.strip() for u in (a.allow_uid or []) if u and u.strip()]
            if _qe_uids:
                # STANDALONE FIRST (2026-09-09). The adapter's uptime must not be a
                # property of this process: ~30 sessions restart the fleet all day to load
                # code, and on 2026-09-09 that booted the adapter EIGHT times before 14:00,
                # holding the day to ~94% coverage against a 95% readiness bar. The trial
                # was being failed by deploys. ensure_standalone() leaves a live adapter
                # completely alone and only launches one when none is serving, so a fleet
                # restart is now a no-op for the shadow book. The in-process thread stays
                # as the fallback for when the launcher is missing.
                if not _qqq_exec.ensure_standalone(log=print):
                    # the RAW first client, as before the self-heal handle existed: the
                    # adapter wraps and rebuilds its own (api/qqq_exec.py), and the runner
                    # never closes this one (fs_heal.FirestoreHandle)
                    threading.Thread(target=_qqq_exec.qqq_exec_thread,
                                     args=(getattr(q.db, "client", q.db), _qe_uids), daemon=True,
                                     name='qqq-exec').start()
                    print(f"QQQ SHADOW execution (api/qqq_exec.py): ON (own thread, every "
                         f"{_qqq_exec.TICK_SEC:g}s during 09:25-16:05 ET Mon-Fri)")

        # CLOUD SIGNAL parallel run (api/cloud_signal.py) -- own thread, primary only.
        # Runs the same three crowns on QQQ BARS while qqq_exec mirrors NinjaTrader's NQ
        # fills, so the two ledgers accumulate over identical sessions. That side-by-side
        # record is what the "drop NinjaTrader entirely" decision rests on, and it is worth
        # nothing unless it is collected every session rather than replayed after the fact.
        # SIGNALS ONLY: this module imports no broker SDK and has no order path.
        if _cloud_signal is not None and not _IS_WORKER:
            # MINOR review fix (2026-09-26): this line used to print "ON" unconditionally,
            # even on a host config.json's serving_hosts excludes -- the thread refuses at
            # its own top (see cloud_signal_thread's SERVING_HOSTS GATE), but the runner
            # log then read "ON" right next to the refusal line, which looked contradictory
            # during a go-live check. Checking the same gate here, read-only, lets the
            # printed line match what the thread is actually about to do.
            hosts_ok, hosts_reason = _cloud_signal._serving_hosts_ok(log=print)
            threading.Thread(target=_cloud_signal.cloud_signal_thread, daemon=True,
                             name='cloud-signal').start()
            if hosts_ok:
                print(f"CLOUD SIGNAL parallel run (api/cloud_signal.py): ON (own thread, every "
                     f"{_cloud_signal.THREAD_STEP_SEC:g}s during RTH; signals only, no order path)")
            else:
                print(f"CLOUD SIGNAL parallel run (api/cloud_signal.py): REFUSED -- {hosts_reason}")
        next_exec_review = 0.0  # first pass runs immediately, then every EXEC_REVIEW_SEC
        preflight_done_date = None  # last local date the 9am ET roster preflight ran
        backup_done_date = None     # last local date the nightly NT backup ran
        # Auto-refresh data on start and on a timer — hands-free, like the desktop
        # app does on open. Runs in the same loop (infrequent + bounded), so it
        # briefly pauses job polling while it pulls; that's fine at a 30-min cadence.
        # (the startup refresh itself runs on the boot-chores thread above)
        next_refresh = 0.0
        if a.refresh_min > 0:
            next_refresh = time.time() + a.refresh_min * 60
        # AFTER-CLOSE SLOTS (owner 12-17): the whole refresh chain at 16:15 ET and 17:10 ET on
        # weekdays, whatever --refresh-min says. Slots already passed at boot count as fired:
        # the startup refresh (forced coarse + adjusted) is this boot's catch-up.
        _ac_fired = set()
        if a.refresh_min > 0:
            try:
                from api.augur_refresh import after_close_slots_passed, after_close_watch
                _ac_fired = after_close_slots_passed()

                def _ac_push_back():
                    nonlocal next_refresh
                    next_refresh = time.time() + a.refresh_min * 60
                # Its own thread: the paper end-of-day pass holds the main loop for up to an hour
                # right at the close (12-18: the 16:15 ET refresh ran 52 min late).
                threading.Thread(target=after_close_watch, args=(_refresh_async, _ac_fired, _ac_push_back),
                                 daemon=True, name="after-close").start()
            except Exception as _e:
                print(f"[after-close] slot setup skipped: {type(_e).__name__}: {_e}")
        next_trades = 0.0
        if a.firestore and a.trades_sec > 0:
            try:
                q.sync_trades()
            except Exception as e:
                print(f"[nt-sync] startup skipped: {type(e).__name__}: {e}")
            try:
                q.sync_webull()
            except Exception as e:
                print(f"[webull] startup skipped: {type(e).__name__}: {e}")
            next_trades = time.time() + a.trades_sec
        if a.auto_pine and not _IS_WORKER:
            try:
                if auto_pine(provider=a.pine_provider) and a.firestore:
                    q.sync_meta()
            except Exception as e:
                print(f"[auto-pine] skipped: {type(e).__name__}: {e}")
        # ── ORPHAN SWEEP: at boot, then every ORPHAN_SWEEP_SEC in the loop below. The
        #   verdict lives in orphan_verdict() next to the LIVENESS notes at the top.
        if a.firestore:
            try:
                q.sweep_orphans(log=print, tag="boot")
            except Exception as _e:
                fs_heal.HEALTH.note_fail(_e)
                # Never let the sweep stop the runner coming up.
                print(f"[orphan] boot sweep skipped: {type(_e).__name__}: {_e}", flush=True)
            if not _IS_WORKER:
                q.repair_provisional_run_ids(log=print)
        print("watching… (Ctrl+C to stop)")
        # Exponential backoff for repeated Firestore 429s on this poll/commands tick
        # (2026-09-07 — see _Backoff). A dead quota must make this loop SLOWER, never
        # spin at the normal cadence retrying a call that cannot succeed.
        _poll_backoff = _Backoff()
        # Nothing was watching the watcher until 2026-11-18: see LoopWatchdog. It shouts
        # when an IDLE loop stops going round and restarts the runner after 3 strikes; a
        # job in flight silences it, so it can never kill a running backtest.
        global WD
        WD = LoopWatchdog(log=print)
        WD.start()
        while True:
            # Decide WHY (if at all) we should hit the queued-docs query this tick:
            # a listener wake, the backstop timer, or — no listener (LocalQueue, or
            # the Firestore listener failed to come up) — every tick, same as before.
            listener_active = a.firestore and listener_ok
            if listener_active and q.wake.is_set():
                q.wake.clear()
                poll_reason = "listener"
            elif not listener_active:
                poll_reason = "poll"
            elif time.time() >= next_backstop:
                poll_reason = "backstop"
            else:
                poll_reason = None
            done = 0
            _backoff_wait = 0.0
            if poll_reason:
                try:
                    with WD.busy("run_once (%s)" % poll_reason):
                        q.poll_is_backstop = (poll_reason == "backstop")
                        try:
                            done = q.run_once()
                        finally:
                            q.poll_is_backstop = False
                    _poll_backoff.ok()
                except Exception as _e:
                    done = 0
                    if a.firestore:
                        fs_heal.HEALTH.note_fail(_e)
                    if _is_quota_exhausted(_e):
                        _backoff_wait = _poll_backoff.hit()
                        print(f"[queue] 429 quota exceeded - backing off {_backoff_wait:g}s")
                    else:
                        print(f"[queue] skipped: {type(_e).__name__}: {_e}")
                if a.firestore:
                    try:
                        with WD.busy("run_commands"):
                            done += q.run_commands()
                        _poll_backoff.ok()
                    except Exception as _e:
                        fs_heal.HEALTH.note_fail(_e)
                        if _is_quota_exhausted(_e):
                            _backoff_wait = max(_backoff_wait, _poll_backoff.hit())
                            print(f"[commands] 429 quota exceeded - backing off {_backoff_wait:g}s")
                        else:
                            print(f"[commands] skipped: {type(_e).__name__}: {_e}")
                if poll_reason == "backstop":
                    next_backstop = time.time() + LISTENER_BACKSTOP_SEC
                    if done:
                        print(f"[backstop] found {done} job(s)/command(s) the "
                              f"listener missed -- channel may be stale")
            if a.firestore and time.time() >= next_sweep:
                try:
                    q.sweep_orphans(log=print, tag="sweep")
                except Exception as _e:
                    fs_heal.HEALTH.note_fail(_e)
                    print(f"[orphan] sweep skipped: {type(_e).__name__}: {_e}")
                if not _IS_WORKER:
                    q.repair_provisional_run_ids(log=print)
                next_sweep = time.time() + ORPHAN_SWEEP_SEC
            if a.refresh_min > 0 and time.time() >= next_refresh:
                _refresh_async(); next_refresh = time.time() + a.refresh_min * 60
            if a.firestore and a.trades_sec > 0 and time.time() >= next_trades:
                try:
                    done += q.sync_trades()
                except Exception as e:
                    print(f"[nt-sync] skipped: {type(e).__name__}: {e}")
                try:
                    # self-gated to once per NY day inside webull_sync — free otherwise
                    done += q.sync_webull()
                except Exception as e:
                    print(f"[webull] skipped: {type(e).__name__}: {e}")
                next_trades = time.time() + a.trades_sec
            if a.firestore and _paper is not None and not _IS_WORKER:
                try:
                    # item 179: the post-close paper EOD can run 30-90 min; busy = working, not a stall
                    with _fs_section("paper_sync"), WD.busy("paper EOD"):
                        _paper.maybe_run_eod(q)
                except Exception as e:
                    print(f"[paper] hook error: {type(e).__name__}: {e}")
            # ETF dip book (#332) SHADOW leg -- api/etf_book_shadow.py. The paper hook
            # directly above fires at 16:10 ET, which is BEFORE Yahoo's daily bar is
            # trusted (16:15, MIN_ET_FOR_TODAY), so that pass renders the leg from the
            # master as it stands. This call is the once-per-evening step: it pulls and
            # appends the day's GLD/TLT/IWM/QQQ bar, re-runs the seven legs, diffs the
            # position set and rewrites JUST this leg's rows and report block. Guarded to
            # once per ET trading day on disk and in-process, exception-proof, and a
            # sub-millisecond no-op the rest of the day. NOTHING here places an order.
            if a.firestore and _etfbook is not None and not _IS_WORKER:
                try:
                    with WD.busy("etfbook nightly"):
                        _etfbook.maybe_nightly_update(q)
                except Exception as e:
                    print(f"[etfbook] hook error: {type(e).__name__}: {e}")
            # QQQ paper (tools/qqq_paper.py) — re-syncs the three crowned legs on QQQ
            # shares roughly every 2 minutes during market hours, plus one final run
            # just after close, and publishes ONE Firestore doc per uid
            # (users/{uid}/meta/qqq_paper) for the QQQ PAPER web tab to read.
            # Self-throttled and market-hours-gated inside maybe_run(); this call is a
            # cheap no-op the rest of the day. See api/qqq_paper_publish.py.
            if a.firestore and _qqq_paper is not None and not _IS_WORKER:
                try:
                    with _fs_section("qqq_paper"), WD.busy("qqq_paper"):
                        _qqq_paper.maybe_run(q)
                except Exception as e:
                    print(f"[qqq_paper] hook error: {type(e).__name__}: {e}")
            # SPY benchmark data -- pulls SPY daily closes from Alpaca and writes ONE
            # Firestore doc per uid (users/{uid}/meta/spy_daily) so the web app's vs-SPY
            # comparison stops depending on the dead corsproxy.io relay. Self-throttled
            # and date-guarded inside maybe_run() to at most once per ET day; a cheap
            # no-op every other tick, and a single clean log line (no retry loop) if no
            # Alpaca key is configured yet. See api/spy_daily.py.
            if a.firestore and _spy_daily is not None and not _IS_WORKER:
                try:
                    with WD.busy("spy_daily"):
                        _spy_daily.maybe_run(q)
                except Exception as e:
                    print(f"[spy-daily] hook error: {type(e).__name__}: {e}")
            # Data-freshness watchdog. Hourly, one tiny doc per uid — the NQ 10s capture
            # died 2026-08-11 and the Yahoo top-up had been off for six weeks, and neither
            # surfaced anywhere the owner looks. See api/data_health.py.
            if a.firestore and not _IS_WORKER and time.time() >= next_health:
                try:
                    from api import data_health
                    # allow_uid is argparse action="append" -> a LIST; .split() on it
                    # threw AttributeError and this block never once published.
                    with WD.busy("data_health"):
                        for _uid in (a.allow_uid or []):
                            if _uid.strip():
                                data_health.publish(q.db, _uid.strip())
                except Exception as e:
                    print(f"[data-health] skipped: {type(e).__name__}: {e}")
                next_health = time.time() + HEALTH_SEC
            # PC LOAD on the top bar (board item 12, owner approved 2026-11-18 via MANAGER,
            # ALWAYS on rather than trading hours only). One tiny doc on a throttle, primary
            # only - a worker publishing too would just overwrite the same box's numbers.
            # Exception-proof by construction, but wrapped anyway: a load meter must never
            # be the reason the watch loop stops.
            if a.firestore and not _IS_WORKER and time.time() >= next_pc_load:
                try:
                    from api import pc_load as _pcl
                    for _uid in (a.allow_uid or []):
                        _u = _uid.strip()
                        if _u:
                            _done = _pcl.publish(q.db, _u, log=print,
                                                 last=pc_load_last.get(_u))
                            if _done:
                                pc_load_last[_u] = _done
                except Exception as e:
                    print(f"[pc-load] skipped: {type(e).__name__}: {e}")
                next_pc_load = time.time() + _PC_LOAD_SEC
            # Tier-1 execution reviewer. Notifies on every new fill (push, not Firestore --
            # no uid/db needed), separately flags fills that don't match the small static
            # per-strategy fingerprint (instrument/account/max qty). Notify-only by design;
            # see api/nt_exec_review.py's module docstring for the escalation path. Runs on
            # its own tighter cadence than BRIDGE_SEC since fills need to feel immediate.
            if not _IS_WORKER and time.time() >= next_exec_review:
                try:
                    from api import nt_exec_review
                    nt_exec_review.publish()
                except Exception as e:
                    print(f"[exec-review] skipped: {type(e).__name__}: {e}")
                # Intraday drawdown warning. Shares this tighter cadence because "how bad
                # is today" is a mid-session question -- the daily reconcile and the 9am
                # preflight both answer far too late. It only WATCHES; the bridge's own L5
                # breaker is the thing that acts, at a lower floor. See api/nt_drawdown_alert.py.
                try:
                    from api import nt_drawdown_alert
                    nt_drawdown_alert.check()
                except Exception as e:
                    print(f"[dd-alert] skipped: {type(e).__name__}: {e}")
                next_exec_review = time.time() + EXEC_REVIEW_SEC
            # 9am ET roster preflight. Tonight's re-add dialogs put two strategies on
            # the LIVE account and NT showed no warning; the bridge caught it in one
            # call. This makes that call automatic every trading morning. See
            # api/nt_preflight.py.
            if a.firestore:
                try:
                    from datetime import datetime
                    from zoneinfo import ZoneInfo
                    now_et = datetime.now(ZoneInfo(PREFLIGHT_TZ))
                    in_window = (
                        now_et.weekday() < 5
                        and (now_et.hour, now_et.minute) >= PREFLIGHT_START_HHMM
                        and (now_et.hour, now_et.minute) <= PREFLIGHT_END_HHMM)
                    if in_window and preflight_done_date != now_et.date() and not _IS_WORKER:
                        from api import nt_preflight
                        for _uid in (a.allow_uid or []):
                            if _uid and _uid.strip():
                                nt_preflight.publish(q.db, _uid.strip())
                        preflight_done_date = now_et.date()
                except Exception as e:
                    print(f"[preflight] skipped: {type(e).__name__}: {e}")
            # Nightly NT backup. Snapshots the sqlite Strategies table, workspaces, and
            # config so a future NT auto-update wipe is a five-minute restore instead
            # of a lost evening. See api/nt_backup.py.
            try:
                from datetime import datetime as _dt
                now_local = _dt.now()
                in_backup_window = (
                    (now_local.hour, now_local.minute) >= BACKUP_START_HHMM
                    and (now_local.hour, now_local.minute) <= BACKUP_END_HHMM)
                if in_backup_window and backup_done_date != now_local.date() and not _IS_WORKER:
                    from api import nt_backup
                    nt_backup.run_nightly()
                    backup_done_date = now_local.date()
            except Exception as e:
                print(f"[nt-backup] skipped: {type(e).__name__}: {e}")
            # One completed pass. Everything above this line ran, so the loop is alive;
            # the wait below is the only place it is allowed to sit still.
            WD.beat(poll_reason or "idle tick")
            if not done:
                # A 429 backoff overrides the normal wait so a dead quota is retried
                # at 30s/60s/120s, never at the tight a.interval cadence.
                _wait_s = _backoff_wait or a.interval
                if listener_active:
                    # Blocks until a listener wake, or _wait_s elapses — whichever
                    # is first — so refresh_min/trades_sec/paper stay on their
                    # existing cadence while the queued-docs query itself stays idle
                    # (no read) unless the listener actually signals a change.
                    q.wake.wait(timeout=_wait_s)
                else:
                    time.sleep(_wait_s)
    else:
        done = q.run_once()
        print(f"processed {done} job(s).")


if __name__ == "__main__":
    main()
