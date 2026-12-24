"""Reuse optimizer.py's PROVEN auto-refresh (Yahoo pull + TradingView watch-folder
ingest) from the streamlit-free runner — without re-porting hundreds of lines.

optimizer.py is the Streamlit desktop app; it `import streamlit as st` and calls
`st.set_page_config(...)` at module load, so it can't be imported directly outside a
Streamlit runtime. But the data-refresh helpers (auto_refresh_masters and friends) only
touch streamlit through `@st.cache_data` decorators — no runtime st.* calls. So we install
a tiny no-op `streamlit` shim, exec ONLY the backend half of the file (everything before
the `#  AUGUR v4.0  —  UI Layer` marker), and call its auto_refresh_masters() unchanged.

This keeps the refresh logic SINGLE-SOURCED in optimizer.py (the app and the runner share
the exact same Yahoo/ingest/master-save code), so they can never drift.
"""
import datetime
import json
import os
import sys
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPT = os.path.join(ROOT, "optimizer.py")
_UI_MARKER = "UI Layer"   # the unique '#  AUGUR v4.0  —  UI Layer' banner line

_backend = None   # cached exec'd namespace


def _install_streamlit_shim():
    """Put a permissive no-op `streamlit` into sys.modules so the backend half imports.

    Covers the only two streamlit usages in the backend half: module-level
    set_page_config (no-op) and @st.cache_data / @st.cache_resource decorators
    (identity). Any other st.* access returns a callable/usable no-op so nothing
    crashes even if a refresh path touches one.
    """
    class _Noop:
        def __init__(self, *a, **k):
            pass

        def __call__(self, *a, **k):
            # @st.cache_data  -> used directly as a decorator: a == (fn,)
            if len(a) == 1 and callable(a[0]) and not k:
                return a[0]
            # @st.cache_data(ttl=...) -> returns a decorator
            def _deco(fn):
                return fn
            return _deco

        def __getattr__(self, name):
            return _Noop()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def __getitem__(self, k):
            return _Noop()

        def __setitem__(self, k, v):
            pass

        def __bool__(self):
            return False

    st = types.ModuleType("streamlit")
    # explicit names the backend references at import time
    st.set_page_config = lambda *a, **k: None
    st.cache_data = _Noop()
    st.cache_resource = _Noop()
    st.session_state = _Noop()
    st.secrets = _Noop()
    # catch-all for anything else (st.error, st.warning, st.spinner, …)
    st.__getattr__ = lambda name: _Noop()
    sys.modules["streamlit"] = st


def _load_backend():
    """Exec the backend half of optimizer.py once; return its namespace."""
    global _backend
    if _backend is not None:
        return _backend
    if not os.path.exists(OPT):
        raise FileNotFoundError(f"optimizer.py not found at {OPT}")
    _install_streamlit_shim()
    src = open(OPT, encoding="utf-8").read()
    mk = src.index(_UI_MARKER)
    cut = src.rfind("\n", 0, mk)            # start of the marker's line
    cut = src.rfind("\n", 0, cut) + 1       # include the box-rule line above it
    backend_src = src[:cut]
    ns = {"__name__": "augur_opt_backend", "__file__": OPT, "__builtins__": __builtins__}
    # Suppress the legacy optimizer.py startup banner during exec — it prints its OWN engine
    # version (5.8.103), confusing now that EDGELOG reports a single website version. We only
    # want optimizer's data-refresh helpers, not its console noise.
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(backend_src, OPT, "exec"), ns)
    _backend = ns
    return ns


def run_auto_refresh(progress_cb=None):
    """Run optimizer.py's auto_refresh_masters() (Yahoo + watch-folder ingest).
    Returns the list of human-readable change strings (empty if nothing changed)."""
    ns = _load_backend()
    fn = ns.get("auto_refresh_masters")
    if not callable(fn):
        raise RuntimeError("auto_refresh_masters not found in optimizer backend")
    try:
        return fn(progress_cb=progress_cb) or []
    except TypeError:
        return fn() or []


# ---------------------------------------------------------------- the coarse masters
#
# WHY THIS IS SEPARATE (2026-09-30, owner GO via MANAGER). auto_refresh_masters() only knows
# how to pull 1m and 5m from Yahoo. The masters resampled ON TOP of those -- 2m, 15m, 30m and
# 60m, both roots -- were a one-time build and nothing ever topped them up, so they drifted
# months behind their own parents without anything noticing. They are now refreshed here.
#
# ONCE AN EVENING, NOT EVERY PASS. Nothing reads a 30m or 60m bar intraday: the paper legs
# and the backtests want them after the close. Rebuilding them on every 30-minute pass would
# rewrite millions of rows for no reader, so this self-gates to one run per ET day, after
# the 16:15 ET after-close refresh -- plus one at runner start, so a fresh fleet is never
# serving a stale coarse master.
COARSE_AFTER_ET = (16, 15)        # 12-17 owner: full session in every master at the close
                                  # (was 17:25 ET; with the primary on --refresh-min 240 and the
                                  # PC off most evenings the day's run often never came)

# AFTER-CLOSE SLOTS (owner 12-17: "at the min they should run the candle updates at least COB NYT
# time bc markets closed and im not seeing the full day"). The primary's timed refresh runs every
# --refresh-min (240), so the evening refresh used to land whenever that timer happened to fire -
# often after the PC was off. The runner now also fires the whole chain at fixed ET times on
# weekdays: 16:15 ET (14:15 MST, the regular session is complete -> 1m/5m + 2m-60m + ADJ_/FADJ_)
# and 17:10 ET (the CME day closed at 17:00 -> the 24-hour 1m/5m masters get their last hour).
AFTER_CLOSE_SLOTS_ET = ((16, 15), (17, 10))


def after_close_slot_due(now=None, fired=()):
    """The (ET date, slot) key of the latest after-close slot that has passed today and is not in
    `fired`, else None. Weekdays only. The runner fires a refresh for it and records the key."""
    now = now or _et_now()
    if now.weekday() >= 5:
        return None
    for hm in reversed(AFTER_CLOSE_SLOTS_ET):
        if (now.hour, now.minute) >= hm:
            key = (str(now.date()), hm)
            return None if key in fired else key
    return None


def after_close_slots_passed(now=None):
    """Every slot key already passed today - a runner that boots after them marks them fired,
    because its startup refresh (forced coarse + adjusted) already covers them."""
    now = now or _et_now()
    if now.weekday() >= 5:
        return set()
    return {(str(now.date()), hm) for hm in AFTER_CLOSE_SLOTS_ET if (now.hour, now.minute) >= hm}


def after_close_watch(start, fired, on_fired=None, log=print, sleep=None, every=20.0, passes=None):
    """Fire the after-close slots from a thread of their own.

    12-18: the check sat on the runner's main loop, and the paper end-of-day pass (ML sizing
    training) held that loop from 14:08 to about 15:07 MST, so the 14:15 MST refresh came 52
    minutes late. `start(tag)` is the runner's _refresh_async: False = a refresh is already
    running, so the slot stays open and is tried again on the next pass. One bad pass never
    ends the watch. `passes` bounds the loop for tests."""
    import time as _time
    sleep = sleep or _time.sleep
    n = 0
    while passes is None or n < passes:
        n += 1
        try:
            key = after_close_slot_due(fired=fired)
            if key and start("after-close"):
                fired.add(key)
                log(f"[after-close] {key[0]} {key[1][0]:02d}:{key[1][1]:02d} ET slot: "
                    f"refreshing every master to the close")
                if on_fired:
                    on_fired()
        except Exception as e:
            log(f"[after-close] skipped: {type(e).__name__}: {e}")
        sleep(every)


COARSE_STATE = os.path.join(os.environ.get("EDGELOG_STATE_DIR", r"C:\EdgeLog"),
                            "coarse_refresh_state.json")


def _et_now():
    import pandas as pd
    return pd.Timestamp.now(tz="US/Eastern")


def coarse_refresh_due(now=None, state_path=None):
    """True when the coarse masters have not been refreshed yet on this ET day and the
    evening cutoff has passed. Reading the state must never raise: an unreadable state file
    means 'not run today', which costs one extra refresh and loses nothing."""
    now = now or _et_now()
    if (now.hour, now.minute) < COARSE_AFTER_ET:
        return False
    try:
        with open(state_path or COARSE_STATE, encoding="utf-8") as fh:
            return json.load(fh).get("last_et_date") != str(now.date())
    except Exception:
        return True


def _trouble(out, name="the refresh tool"):
    """Lines a caller must see when the child process did not come back clean.

    MANAGER review 2026-09-30, finding 1: this used to keep only a few matching STDOUT lines
    and throw stderr away entirely, so a tool that died on its second master still produced a
    list that read like success - and the runner then logged 'rebuilt'. An exit code and the
    tail of stderr are the only things that distinguish a partial build from a whole one.
    """
    if getattr(out, "returncode", 0) == 0:
        return []
    tail = [ln.strip() for ln in (getattr(out, "stderr", "") or "").splitlines() if ln.strip()]
    msg = ["FAILED: %s exited with code %s - this run is INCOMPLETE and the day "
           "is NOT marked done, so the next pass will try again" % (name, out.returncode)]
    return msg + ["  " + ln for ln in tail[-6:]]


def _mark_done_if_it_counts(returncode, now=None, state_path=None):
    """Write the once-a-day marker only when the run both SUCCEEDED and was late enough to be
    the day's real refresh.

    Two separate ways the old rule lost a refresh:
      - it marked the day done even when the tool had failed (finding 1), so a broken build
        blocked the retry until the next evening;
      - a FORCED run at startup marked the day done whatever the time (finding 2), so a restart
        at 15:08 ET consumed the evening slot and every coarse and roll-corrected master then
        missed the last hour of the session until the following night.
    A forced run before the cutoff is still useful - it stops a fresh fleet serving stale data -
    it just is not the day's refresh, so it leaves the marker alone.
    """
    if returncode != 0:
        return False
    n = now or _et_now()
    if (n.hour, n.minute) < COARSE_AFTER_ET:
        return False
    _mark_coarse_done(n, state_path)
    return True


def _mark_coarse_done(now=None, state_path=None):
    now = now or _et_now()
    try:
        path = state_path or COARSE_STATE
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"last_et_date": str(now.date()), "at": now.isoformat()}, fh)
    except Exception:
        pass          # a state file we cannot write means we retry; that is the safe way round


_TOPPED_UP = [0.0]         # when the 1m / 5m top-up last came back clean in this process (time.time())


def _top_up_parents():
    """The Yahoo top-up of the 1m / 5m no-adjust masters. Returns (exit code, trouble lines)."""
    import subprocess
    _TOPPED_UP[0] = 0.0
    try:
        top = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "refresh_noadj_yahoo.py")], cwd=ROOT,
                             capture_output=True, text=True, timeout=900)
    except Exception as e:                # no network, a hang: build from the parents as they stand, try again next pass
        return 1, ["FAILED: the 1m / 5m top-up before the coarse masters - %s" % type(e).__name__]
    if top.returncode == 0:
        _TOPPED_UP[0] = time.time()
        return 0, []
    said = (top.stdout or "").splitlines()     # which file and why: its own list, printed after the last file
    at = [i for i, ln in enumerate(said) if "were NOT written" in ln]
    return top.returncode, _trouble(top, "the 1m / 5m top-up") + ["  " + ln.strip() for ln in (said[at[-1] + 1:] if at else [])
                                                                  if " - " in ln][:8]


def _coarse_is_old(now, state_path):
    """True when the 2m-60m masters were last finished more than two days ago, or that is not known.

    Their tool rebuilds the last ten days before the parents' newest bar and wants everything older to match exactly.
    A parent bar that changed after the last build (Yahoo restates up to three days back, tools/nt_daily_splice.py goes
    seven back) has to be taken over BEFORE the top-up moves the newest bar on: after days off it would count as
    settled, not match, and the file would be refused for good."""
    at = _marker_at(state_path or COARSE_STATE)
    try:
        return at is None or not datetime.timedelta(0) <= (now or _et_now()) - at <= datetime.timedelta(days=2)
    except TypeError:
        return True


def run_coarse_refresh(force=False, now=None, state_path=None):
    """Top up the resampled masters. Returns the report lines, empty when not due.

    It reuses tools/refresh_resampled_masters.py unchanged, so the runner and a human at a
    prompt get byte-identical behaviour -- including its strict reproduction check, which
    refuses to append to a master it cannot rebuild from its own parent.
    """
    if not force and not coarse_refresh_due(now, state_path):
        return []
    import subprocess
    # PARENTS FIRST (2026-12-24). The Yahoo top-up of the 1m / 5m no-adjust masters sat only inside the adjusted
    # rebuild, which runs AFTER this step: on 12-21 and 12-22 the 2m-60m masters were built at 16:15 ET from parents
    # that ended in the morning (40 of 195 2m bars), marked done, and stayed like that until the next runner start.
    build = [sys.executable, os.path.join(ROOT, "tools", "refresh_resampled_masters.py"), "--apply"]
    if _coarse_is_old(now, state_path):
        subprocess.run(build, cwd=ROOT, capture_output=True, text=True, timeout=1800)
    top_rc, lines = _top_up_parents()
    out = subprocess.run(build, cwd=ROOT, capture_output=True, text=True, timeout=1800)
    lines += [ln.strip() for ln in (out.stdout or "").splitlines()
             if ln.strip().startswith(("NOADJ_", "REPAIRED", "WARNING", "STOPPING",
                                       "NOT WRITTEN", "FAILED"))
             or ": backed up ->" in ln]
    lines += _trouble(out, "the 2m-60m build")
    _mark_done_if_it_counts(out.returncode or top_rc, now, state_path)
    return lines


# ------------------------------------------------ the roll-corrected (ADJ_/FADJ_) masters
#
# WHY THIS IS HERE TOO (2026-09-30). The 19 ADJ_/FADJ_ masters are rebuilt from the no-adjust
# ones, and NOTHING scheduled that rebuild - it had been run by hand exactly once, on 09-28, so
# by 09-30 anything pinned to them was reading two-day-old bars while the no-adjust masters
# were current. Frontier's vol-target shadow signal and any ES book run past 09-14 were both
# affected. No guard refused them; nobody ran the tool.
#
# THEY GO LAST. The chain is Yahoo (1m/5m) -> coarse resample (2m..60m) -> adjusted rebuild,
# because each step reads what the step before it wrote. Rebuilding the adjusted twins first
# would bake yesterday's tail into today's corrected bars.
#
# The rebuild is a FULL rewrite of all 19 files rather than an append, which is why it shares
# the coarse masters' once-an-evening gate instead of running every pass.
ADJUSTED_STATE = os.path.join(os.environ.get("EDGELOG_STATE_DIR", r"C:\EdgeLog"),
                              "adjusted_refresh_state.json")


def _marker_at(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return datetime.datetime.fromisoformat(json.load(fh)["at"])
    except Exception:
        return None


def adjusted_refresh_due(now=None, state_path=None, coarse_state_path=None):
    """Once per ET day after the evening cutoff, like the coarse masters - and AGAIN when the
    coarse masters were finished by a LATER pass than the one that built the adjusted twins.
    12-18: the first pass stopped at NQ 2m ("database is locked"), the twins were built from the
    old NQ 2m / 30m / 60m parents and marked done, and the retry that fixed the parents never
    reached the twins."""
    now = now or _et_now()
    adj = state_path or ADJUSTED_STATE
    if coarse_refresh_due(now, adj):
        return True
    if (now.hour, now.minute) < COARSE_AFTER_ET:
        return False
    # a custom adjusted marker never gets compared with the fleet's real coarse marker
    cp = coarse_state_path or (COARSE_STATE if state_path in (None, ADJUSTED_STATE) else None)
    c, d = (_marker_at(cp) if cp else None), _marker_at(adj)
    try:
        return bool(c and d and c > d)
    except TypeError:
        return False


def run_adjusted_refresh(force=False, now=None, state_path=None, coarse_state_path=None):
    """Rebuild the ADJ_/FADJ_ masters from the current no-adjust parents.

    Reuses tools/build_adjusted_masters.py --apply unchanged, so a human at a prompt and the
    runner get identical results - including the write guard, which refuses a rebuild that
    would leave any adjusted master with fewer rows than it already has.
    """
    state_path = state_path or ADJUSTED_STATE
    if not force and not adjusted_refresh_due(now, state_path, coarse_state_path):
        return []
    import subprocess
    tool = os.path.join(ROOT, "tools", "build_adjusted_masters.py")
    # The build tops the parents up itself. Not twice in one pass: the coarse step a moment ago has just done it.
    cmd = [sys.executable, tool, "--apply"] + (["--no-refresh"] if time.time() - _TOPPED_UP[0] < 1800 else [])
    out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=3600)
    lines = [ln.strip() for ln in (out.stdout or "").splitlines()
             if "-> ADJ_" in ln or "-> FADJ_" in ln or "refusing" in ln.lower()
             or ln.strip().startswith(("NOTE:", "ERROR", "FAILED"))
             or "were NOT written" in ln]
    lines += _trouble(out, "the ADJ / FADJ rebuild")
    _mark_done_if_it_counts(out.returncode, now, state_path)
    return lines


if __name__ == "__main__":
    print("running auto-refresh (Yahoo + watch-folder ingest)…")
    for line in run_auto_refresh(progress_cb=lambda m: print("  ·", m)):
        print("   ", line)
    print("coarse masters (2m-60m):")
    for line in run_coarse_refresh(force="--coarse-force" in sys.argv) or ["  not due yet"]:
        print("   ", line)
    print("roll-corrected masters (ADJ_/FADJ_):")
    for line in run_adjusted_refresh(force="--coarse-force" in sys.argv) or ["  not due yet"]:
        print("   ", line)
    print("done.")
