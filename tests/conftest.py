import os as _os_ntacct
# A push hook hands its GIT_DIR to whatever it starts. A test's "git init" / "git commit" in a temp folder then
# hits the REAL repository: core.bare turned true for every chat and the commit landed in the lane (12-29).
for _k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX", "GIT_COMMON_DIR"):
    _os_ntacct.environ.pop(_k, None)
_os_ntacct.environ.setdefault("EDGELOG_NT_ACCOUNT", "DEMO7240108")   # NT fixtures predate the 11-11 Sim101 switch
_os_ntacct.environ["EDGELOG_HOST_TAG"] = "desktop"   # queue tests act as a desktop runner: only that one claims (12-27)
"""Guard rails between the test suite and the owner's LIVE trading setup.

THE LEAK (2026-09-14). Since ae9842d, api/qqq_exec.py's tick() calls
_run_broker_housekeeping() -> _get_broker_adapter() on every tick, and that module singleton is
built from api/webull_orders.py's DEFAULT_* paths -- on the owner's PC the LIVE
C:\\EdgeLog\\webull_orders\\config.json and state.json. So a test that ticked without stubbing the
adapter loaded the live order-adapter state, reset its daily_pnl and saved it back over the live
file, racing the live adapter's own saves (the pre-push engine gate did it at 16:18 ET, another
session's run at 14:04 ET). Once the live config was in PAPER mode, the same test also built a
real Webull client from the owner's paper keys and called the paper account from inside pytest.
tools/qqq_exec_smoke.py was isolated the same way in 550055c; this does it for every test.

1. _isolate_broker_adapter (autouse) starts every test with that singleton already set to an
   OFF-mode OrderAdapter whose state / kill / arm / key / token paths are in a private temp dir,
   and with qqq_exec.BROKER_ORDERS_CSV pointed there too. A test that monkeypatches
   _get_broker_adapter itself bypasses the singleton, exactly as before. webull_orders.DEFAULT_*
   are deliberately left alone: tests/test_qqq_exec_edgelog_home.py asserts them.
2. live_system_guard (autouse) + an audit hook BLOCK any write-type file operation under the real
   EDGELOG_HOME and any connection to a Webull host, and fail the test that attempted one -- even
   when the code under test swallows the error, as OrderAdapter._save_state and reconcile() do.
   The home is resolved once, at import, before any test can touch the environment. A blocked
   attempt outside any test (collection, module-scoped teardown) fails the session. Not covered:
   subprocesses a test spawns, and I/O done in C (sqlite, compiled extensions).
3. On Windows the same hook blocks os.kill(pid, 0). That is POSIX's "is this pid alive?" probe, but
   on Windows signal 0 is CTRL_C_EVENT: a Ctrl+C to EVERY process on the console. A test that
   faked os.name = "posix" in front of api/qqq_exec.py's _pid_alive sent one (2026-09-14): pytest
   died of KeyboardInterrupt a few dozen tests later, and the PowerShell that launched it died too.
   Run from Git Bash, as the pre-push gate runs it, pytest survives that, which is why nothing
   noticed. Blocked, it fails the test that tried, in every shell.
4. _isolate_qqq_stream (autouse, 2026-09-23) covers the SAME class of leak for
   api/qqq_exec.py's live Webull price stream (item 3, "LIVE POSITIONS + ACCOUNT
   EQUITY"): qqq_exec_thread can start api.webull_stream.WebullBarStreamer -- a real
   MQTT session against the owner's Webull key -- on a background thread once it holds
   the serving lease (_start_qqq_stream). An un-isolated test that drives
   qqq_exec_thread for real (tests/test_qqq_exec_lease.py does, more than once) would
   build that streamer from the owner's real webull_keys.json and dial out exactly
   like the ORDER adapter leak above. Swapped for an inert stub (_InertStreamer) that
   records start()/stop() calls and touches neither a thread nor the network; a test
   that wants the real wiring logic (guarded-thread, exception-containment, standby-
   never-streams) overrides qqq_exec._webull_stream_factory with its OWN fake via
   monkeypatch, never the genuine class. Belt-and-suspenders alongside guard #2 above,
   which independently blocks any socket connect to a "webull"-named host regardless.
5. _isolate_inflight_send (autouse, 2026-09-26, "alerts in book" review) resets
   qqq_exec._inflight_send / ._send_stall_logged before and after every test.
   _place_stock_order_with_timeout tracks its shared single worker's current future at
   MODULE level (major review findings #1/#2 -- see that function and
   _run_broker_housekeeping) so a still-running send is visible across the whole
   process, not just within one call; a test that exercises a real hang (a fake
   place_stock_order that blocks) and does not itself resolve the future before
   returning would otherwise leave every LATER test believing a send is still in
   flight, silently turning their own sends into instant BLOCKED-not-sent records.
6. _isolate_alpaca_keys (autouse, 2026-10-02) starts every test with NO Alpaca key
   reachable. The owner's key now lives in the Windows user environment, so
   augur_engine/alpaca_keys.py reads HKCU\\Environment when os.environ lacks it -- which
   means a test that asserts "with nothing configured the lookup finds nothing" would
   find the real key on this machine, FAIL, and print the key into the pytest output as
   the failing comparison's value. Env vars deleted, the JSON locations pointed at a
   temp dir, and a stub winreg installed, so a test that wants the registry path builds
   its own fake over the stub.
7. _isolate_runner_fs_heal (autouse, 2026-10-07) gives every test a fresh api.fs_heal HEALTH
   count and JOB_SLOT and no self-restart marker in the environment - the job runner's
   Firestore self-heal state lives at module level.
8. _isolate_night_mode (autouse, 2026-10-07) points api.nt_night_mode's state / skip / log / answer
   files at a fresh temp dir, so the owner's live night-mode window never leaks into a test.
9. _isolate_next_entry (autouse, 2026-10-20, item 53) points api.qqq_exec's read of the engine's
   next-entry sidecar at a temp path that never exists (and empties its memo), so a test that
   calls _build_doc on the PC never reads the live C:\\EdgeLog\\cloud_signal\\next_entry.json into
   its doc. A test that wants a sidecar points qqq_exec._next_entry_path at its own file.
"""
import errno
import itertools
import os
import sys

import pytest


# ── 2. the live-system guard ──────────────────────────────────────────────────────────────
def _default_edgelog_home():
    # the same rule as api/qqq_exec.py and api/webull_orders.py
    return r"C:\EdgeLog" if os.name == "nt" else "/var/lib/edgelog"


def _norm(path):
    return os.path.normcase(os.path.abspath(path))


REAL_EDGELOG_HOME = _norm(os.environ.get("EDGELOG_HOME") or _default_edgelog_home())
_PROTECTED = sorted({REAL_EDGELOG_HOME, os.path.normcase(os.path.realpath(REAL_EDGELOG_HOME))})

# "open" is raised by builtins.open / io.open AND os.open; its flags argument says whether the
# file is opened for writing either way (the mode argument is None for os.open).
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
# every other audit event that changes the file system -> positions of its path arguments
# (os.replace raises os.rename; for link/symlink only the new link's path is written)
_PATH_EVENTS = {"os.rename": (0, 1), "os.link": (1,), "os.symlink": (1,), "os.remove": (0,),
                "os.rmdir": (0,), "os.mkdir": (0,), "os.truncate": (0,), "os.utime": (0,),
                "os.chmod": (0,), "shutil.rmtree": (0,)}

_BLOCKED = []            # {"test": nodeid or None, "event", "target", "claimed"}
_current_test = [None]


def _is_live(path):
    if path is None or isinstance(path, int):
        return False
    try:
        p = _norm(os.fsdecode(path))
    except (TypeError, ValueError):
        return False
    return any(p == root or p.startswith(root.rstrip("\\/") + os.sep) for root in _PROTECTED)


def _live_target(event, args):
    """(target, what it would do) when this audit event reaches the live setup, else None."""
    if event == "open":
        if len(args) < 3 or not isinstance(args[2], int) or not args[2] & _WRITE_FLAGS:
            return None
        paths = (args[0],)
    elif event in _PATH_EVENTS:
        paths = [args[i] for i in _PATH_EVENTS[event] if i < len(args)]
    elif event in ("socket.getaddrinfo", "socket.connect"):
        host = args[0] if event == "socket.getaddrinfo" else args[1]
        if isinstance(host, tuple):
            host = host[0] if host else None
        if isinstance(host, bytes):
            host = host.decode("ascii", "replace")
        if isinstance(host, str) and "webull" in host.lower():
            return host, "connect to Webull"
        return None
    elif event == "os.kill":
        # 3. above -- sys.platform, unlike os.name, is not something a test fakes
        if sys.platform == "win32" and len(args) > 1 and args[1] == 0:
            return (f"pid {args[0]}, signal 0 = CTRL_C_EVENT, a Ctrl+C to every process on "
                    "this console", "send a console-wide Ctrl+C (os.kill(pid, 0) on Windows)")
        return None
    else:
        return None
    for path in paths:
        # os.makedirs(..., exist_ok=True) on a directory that already exists changes nothing
        if _is_live(path) and not (event == "os.mkdir" and os.path.isdir(path)):
            return os.fsdecode(path), f"write under the real EDGELOG_HOME ({REAL_EDGELOG_HOME})"
    return None


def _audit_live_system(event, args):
    try:
        hit = _live_target(event, args)
    except Exception:   # an event shape this does not expect must never break the call itself
        return
    if hit:
        target, what = hit
        _BLOCKED.append({"test": _current_test[0], "event": event, "target": target,
                         "claimed": False})
        raise PermissionError(errno.EACCES, f"tests must never {what}: blocked {event}", target)


sys.addaudithook(_audit_live_system)


class _LiveSystemGuard:
    """What a test gets when it requests `live_system_guard` by name."""
    real_home = REAL_EDGELOG_HOME
    is_live = staticmethod(_is_live)

    def __init__(self, nodeid):
        self._nodeid = nodeid

    def take(self):
        """Claim and return this test's blocked attempts -- for a test that triggers one on
        purpose, so that its own teardown does not fail it."""
        mine = [b for b in _BLOCKED if b["test"] == self._nodeid and not b["claimed"]]
        for b in mine:
            b["claimed"] = True
        return mine


@pytest.fixture(autouse=True)
def live_system_guard(request):
    _current_test[0] = request.node.nodeid
    guard = _LiveSystemGuard(request.node.nodeid)
    yield guard
    _current_test[0] = None
    blocked = guard.take()
    if blocked:
        pytest.fail("this test reached for the owner's live setup and was blocked -- use temp "
                    f"paths and fakes (real EDGELOG_HOME: {REAL_EDGELOG_HOME}):\n"
                    + "\n".join(f"  {b['event']}: {b['target']}" for b in blocked), pytrace=False)


def pytest_sessionfinish(session, exitstatus):
    if (any(not b["claimed"] for b in _BLOCKED)
            and session.exitstatus in (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED)):
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter):
    stray = [b for b in _BLOCKED if not b["claimed"]]
    if stray:
        terminalreporter.section("blocked reaches for the live setup outside any test", red=True)
        for b in stray:
            terminalreporter.line(f"{b['event']}: {b['target']}")


# ── 0. the box monitor's disk reading ─────────────────────────────────────────────────────
# tools/webull_freshness.collect() reads shutil.disk_usage(home). In a test home is a temp dir on
# the PC, so it read the PC's own C: drive: at 96 % full (10-28) every freshness test that expects
# no 'Cloud box: needs a fix' push failed. Pin a healthy 50 % for every test (only it and master_backup read disk usage; master_backup's own tests keep the real call); a test that
# checks the disk alarm patches wf.shutil.disk_usage itself (that runs after this, so it wins).
@pytest.fixture(autouse=True)
def _isolate_freshness_disk(request, monkeypatch):
    if request.module.__name__.rsplit(".", 1)[-1] == "test_master_backup":   # free-space checks of its own
        yield
        return
    import shutil
    monkeypatch.setattr(shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(100, 50, 50))
    yield


# ── 1. the QQQ shadow's broker order adapter ─────────────────────────────────────────────
@pytest.fixture(scope="session")
def _broker_isolation_root(tmp_path_factory):
    return tmp_path_factory.mktemp("broker_isolation")


_broker_dirs = itertools.count()


@pytest.fixture(autouse=True)
def _isolate_broker_adapter(live_system_guard, monkeypatch, _broker_isolation_root):
    try:
        from api import qqq_exec as qe
        from api import webull_orders as wo
    except ImportError:   # then nothing in this run can reach the singleton either
        yield
        return
    d = _broker_isolation_root / str(next(_broker_dirs))
    d.mkdir()
    cfg = wo.load_config(str(d / "config.json"))   # no such file -> defaults, mode OFF
    cfg.update(mode=wo.MODE_OFF, state_path=str(d / "state.json"), kill_file=str(d / "KILL"),
               arm_live_file=str(d / "ARM_LIVE"), paper_keys_path=str(d / "paper_keys.json"),
               live_keys_path=str(d / "live_keys.json"), paper_token_dir=str(d / "paper_token"),
               live_token_dir=str(d / "live_token"))
    monkeypatch.setattr(qe, "_ORDER_ADAPTER", wo.OrderAdapter(config=cfg, log=lambda *a, **k: None))
    monkeypatch.setattr(qe, "BROKER_ORDERS_CSV", str(d / "broker_orders.csv"))
    yield


# ── 1c. the engine's next-entry sidecar (item 53) ────────────────────────────────────────
@pytest.fixture(autouse=True)
def _isolate_next_entry(monkeypatch, _broker_isolation_root):
    """No test reads the PC's real C:\\EdgeLog\\cloud_signal\\next_entry.json through _build_doc."""
    try:
        from api import qqq_exec as qe
    except ImportError:
        yield
        return
    p = str(_broker_isolation_root / "next_entry_never_written.json")
    monkeypatch.setattr(qe, "_next_entry_path", lambda: p)
    monkeypatch.setattr(qe, "_NEXT_ENTRY_READ", {"key": None, "doc": {}})
    yield


# ── 1b. the SERVING_HOSTS GATE's config.json (major review fix, 2026-09-26) ──────────────
@pytest.fixture(autouse=True)
def _isolate_serving_hosts_config(live_system_guard, monkeypatch, _broker_isolation_root):
    """api.qqq_exec._serving_hosts_ok and api.cloud_signal._serving_hosts_ok both read
    config.json's optional "serving_hosts" allow-list BEFORE a test can reach anything
    else it wants to exercise (the host slot, the lease, a ledger upgrade, a heartbeat
    write...), and neither call touches Firestore or the broker, so nothing else in this
    file isolates it. Without this, two things went wrong (major review finding): on a
    fresh EDGELOG_HOME (CI, a new box) the gate's read used to be load_config(), which
    WRITES a default config.json the live-system guard then blocked, failing tests that
    never cared about config at all; and on a host that HAS the owner's recommended
    serving_hosts key in its real config.json, the gate genuinely refused that host,
    silently changing the behaviour of unrelated tests that assume "every host may
    serve" (today's behaviour). Point both modules at ONE private, per-test config path
    with no serving_hosts key -- so a real C:\\EdgeLog\\qqq_exec\\config.json, present on
    the PC and on any host once the owner adds this key, can never reach a test that did
    not ask for it. A test that wants the gate itself writes its own config to this same
    path (or overrides these same attributes), exactly like every other fixture here.

    Only CONFIG_PATH is repointed, never OUT_DIR: OUT_DIR (and everything else derived
    from it -- STATE_PATH, ORDERS_CSV, SERVING_LOCK...) is a module-level constant other
    tests assert the exact literal value of (tests/test_qqq_exec_edgelog_home.py), and
    only CONFIG_PATH is what load_config/_read_config_for_gate actually read.
    api.cloud_signal._qqq_exec_config_path is monkeypatched directly rather than via the
    EDGELOG_QQQ_EXEC_DIR env var: that env var is real process environment, which leaks
    into every subprocess a test spawns (tests/test_qqq_exec_edgelog_home.py's own
    EDGELOG_HOME-override tests run qqq_exec in a fresh subprocess specifically to prove
    what an UNPATCHED environment does) -- an attribute monkeypatch never crosses that
    boundary. A test that wants _qqq_exec_config_path's own path-building logic keeps its
    own reference to the real function, captured at collection time before this fixture
    ever runs (see tests/test_cloud_signal_serving_hosts.py)."""
    try:
        from api import qqq_exec as qe
    except ImportError:   # then nothing in this run can reach either gate
        yield
        return
    d = _broker_isolation_root / f"servinghosts_{next(_broker_dirs)}"
    d.mkdir()
    cfg_path = str(d / "config.json")
    monkeypatch.setattr(qe, "CONFIG_PATH", cfg_path)
    try:
        from api import cloud_signal as cs
        monkeypatch.setattr(cs, "_qqq_exec_config_path", lambda: cfg_path)
    except ImportError:
        pass
    yield


# ── 4. the QQQ shadow's live Webull price stream ─────────────────────────────────────────
class _InertStreamer:
    """Stand-in for api.webull_stream.WebullBarStreamer: records start()/stop() calls,
    starts no thread, opens no socket. The default every test gets from
    qqq_exec._webull_stream_factory() (see _isolate_qqq_stream) -- a test that wants to
    exercise the REAL wiring (guarded-thread, exception containment, standby-never-
    streams) installs its own fake via monkeypatch instead, never this one and never
    the genuine class."""
    instances = []

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.started = False
        self.stopped = False
        _InertStreamer.instances.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def last_trade(self):
        return None

    def is_fresh(self):
        return False

    def health(self):
        return {"connected": False, "fresh": False, "last_message_age_s": None,
                "messages_per_min": 0.0, "reconnects": 0, "subscribed_symbols": [],
                "trading_session_counts": {}}


@pytest.fixture(autouse=True)
def _isolate_qqq_stream(live_system_guard, monkeypatch):
    try:
        from api import qqq_exec as qe
    except ImportError:
        yield
        return
    _InertStreamer.instances = []
    monkeypatch.setattr(qe, "_webull_stream_factory", lambda: _InertStreamer)
    # A stray streamer left running by a test that bypassed _start_qqq_stream (or by
    # this fixture's own prior run, belt-and-suspenders) must never survive into the
    # next test.
    monkeypatch.setattr(qe, "_qqq_stream_state",
                        {"streamer": None, "starting": False, "stop_requested": False})
    yield


# ── 5. the QQQ shadow's in-flight broker-send tracker ────────────────────────────────────
@pytest.fixture(autouse=True)
def _isolate_inflight_send(live_system_guard, monkeypatch):
    try:
        from api import qqq_exec as qe
    except ImportError:
        yield
        return
    # fresh before AND after: a test that deliberately drives a real hang through
    # _place_stock_order_with_timeout must not have some earlier test's leftover
    # "in flight" belief make its own first send instantly BLOCKED, and must not leave
    # its own belief behind for the next test either.
    monkeypatch.setattr(qe, "_inflight_send", {"future": None, "leg": None, "intent": None})
    monkeypatch.setattr(qe, "_send_stall_logged", {"active": False})
    # same for the order-lookup tracker (a timed-out lookup future is remembered so the
    # next lookup is skipped while it still runs) -- never leaks between tests
    monkeypatch.setattr(qe, "_order_lookup_inflight", {"future": None}, raising=False)
    yield
    monkeypatch.setattr(qe, "_inflight_send", {"future": None, "leg": None, "intent": None})
    monkeypatch.setattr(qe, "_send_stall_logged", {"active": False})
    monkeypatch.setattr(qe, "_order_lookup_inflight", {"future": None}, raising=False)


@pytest.fixture(autouse=True)
def _isolate_firestore_health(monkeypatch):
    """api.qqq_exec counts Firestore connection failures (_FS_HEALTH) and remembers a
    lease read still stuck on a dead connection (_lease_read_inflight) at MODULE level
    (FIRESTORE WEDGE RECOVERY, 2026-10-05). Fresh for every test, so one test's wedge can
    never trip another test's rebuild or make its first lease read "still running"."""
    try:
        from api import qqq_exec as qe
    except ImportError:
        yield
        return
    if hasattr(qe, "_FsHealth"):
        monkeypatch.setattr(qe, "_FS_HEALTH", qe._FsHealth())
        monkeypatch.setattr(qe, "_lease_read_inflight", {"future": None})
    yield


@pytest.fixture(autouse=True)
def _isolate_runner_fs_heal(monkeypatch):
    """api.fs_heal (the job runner's FIRESTORE SELF-HEAL, 2026-10-07) keeps the process's
    connection-failure count (HEALTH) and its job slot (JOB_SLOT) at MODULE level, and
    api/runner.py reports into them from every Firestore call site. Fresh for every test, so
    one test's fake outage can never make another test's job skip its control reads, wait
    to save, or see a held slot."""
    try:
        import threading
        from api import fs_heal as _fh
    except ImportError:
        yield
        return
    monkeypatch.setattr(_fh, "HEALTH", _fh.FsHealth())
    monkeypatch.setattr(_fh, "JOB_SLOT", threading.Lock())
    monkeypatch.delenv(_fh.RELAUNCH_ENV, raising=False)
    yield


@pytest.fixture(autouse=True)
def _isolate_night_mode(monkeypatch, tmp_path_factory):
    """api.nt_night_mode (NinjaTrader NIGHT MODE, 2026-10-07) is read by the readiness check, the
    sweep, the order-flow alarm, the heartbeat and the cloud watchdog. Its state, skip, log and
    switch-answer files are pointed into a fresh empty temp dir for every test, so the owner's REAL
    C:\\EdgeLog\\nt_night_mode.json (a live window tonight) can never change what another test sees,
    and a night-mode test can write its own world there."""
    try:
        from api import nt_night_mode as _nm
    except ImportError:
        yield
        return
    d = tmp_path_factory.mktemp("night_mode")
    for name, fn in (("STATE_PATH", "nt_night_mode.json"), ("SKIP_PATH", "nt_night_mode.SKIP"),
                     ("LOG_PATH", "nt_night_mode.log"), ("LAST_PATH", "nt_night_mode_last.txt")):
        monkeypatch.setattr(_nm, name, str(d / fn))
    yield


@pytest.fixture(autouse=True)
def _no_shell_ntfy_topic(monkeypatch):
    """No test may reach ntfy through the shell's own NTFY_TOPIC. api.qqq_exec._notify (and
    the other senders) skip the POST with no topic, so a test that never set one -- e.g. a
    loop test whose fake Firestore trips the FIRESTORE WEDGE RECOVERY alert -- can never send
    a real high push. A test that checks the sender sets its own topic and fakes urlopen."""
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    yield


_ntfy_outbox_dirs = itertools.count()


@pytest.fixture(autouse=True)
def _isolate_ntfy_outbox(monkeypatch, _broker_isolation_root):
    """api.qqq_exec keeps undelivered HIGH/URGENT pushes in a persisted outbox beside its
    state.json and retries them on a background thread (finding 16, 2026-10-05). Every test
    gets its own empty outbox file under the session temp dir -- never the live
    C:\\EdgeLog\\qqq_exec -- and no retry thread (a test drives flush() itself). The engine's
    own outbox (api.cloud_signal, beside each test's own state dir) gets no thread either."""
    try:
        from api import qqq_exec as qe
    except ImportError:
        yield
        return
    if hasattr(qe, "NTFY_OUTBOX_PATH"):
        d = _broker_isolation_root / f"ntfy_{next(_ntfy_outbox_dirs)}"
        monkeypatch.setattr(qe, "NTFY_OUTBOX_PATH", str(d / "ntfy_outbox.json"))
        monkeypatch.setattr(qe, "NTFY_OUTBOX_BACKGROUND", False)
        monkeypatch.setattr(qe, "_NTFY_OUTBOX", {"box": None})
    if hasattr(qe, "_PHONE_PROCESS_STORE"):
        # WEBULL PUSH PLAN 10-07: _say() with no state (start-up, the Firestore alert with no
        # state) dedupes in process memory -- every test starts with it empty
        monkeypatch.setattr(qe, "_PHONE_PROCESS_STORE", {})
    if hasattr(qe, "TICK_CRASH_MARKER"):
        # 10-08 review: the tick crash marker beside state.json -- never the live qqq_exec dir
        d = _broker_isolation_root / f"tickcrash_{next(_ntfy_outbox_dirs)}"
        monkeypatch.setattr(qe, "TICK_CRASH_MARKER", str(d / "tick_crash.json"))
        monkeypatch.setattr(qe, "_TICK_CRASH_MARKER_SWEPT", {"done": False})
    cs = sys.modules.get("api.cloud_signal")
    if cs is not None and hasattr(cs, "ENGINE_OUTBOX_BACKGROUND"):
        monkeypatch.setattr(cs, "ENGINE_OUTBOX_BACKGROUND", False)
        monkeypatch.setattr(cs, "_ENGINE_OUTBOXES", {})
        if hasattr(cs, "FEED_PUSH_BACKGROUND"):
            # FEED HEALTH pushes go to a daemon thread live; a test records them in line
            monkeypatch.setattr(cs, "FEED_PUSH_BACKGROUND", False)
    yield


@pytest.fixture(autouse=True)
def _no_keel_stale_push(monkeypatch):
    """tools/keel_live_state.py pushes (once a stale trading day) when its NQ master is older than the last completed
    trading day (NQ FRESHNESS ALERT, 2026-10-05) -- and every synthetic master a test builds is.
    A test run must never reach ntfy (NTFY_TOPIC may be set in this shell), so the default
    sender is a no-op here; a test that checks the push passes its own `push`."""
    import sys
    kls = sys.modules.get("tools.keel_live_state")
    if kls is not None and hasattr(kls, "_default_stale_push"):
        monkeypatch.setattr(kls, "_default_stale_push", lambda msg, title, log=print: None)
    yield


@pytest.fixture(autouse=True)
def _no_order_path_waits(monkeypatch):
    """api.webull_orders spaces its order lookups (an unclear send, a split's part 1)
    over a few seconds through its one _sleep seam -- never really wait in a test."""
    try:
        from api import webull_orders as wo
    except ImportError:
        return
    monkeypatch.setattr(wo, "_sleep", lambda sec: None)


@pytest.fixture(autouse=True)
def _reset_order_lookup_cooldown():
    """api.qqq_exec skips order lookups for a few seconds after one timed out
    (_order_lookup_timeout_at). Reset it around every test so one test's timeout can
    never turn another test's lookup into 'unverifiable'."""
    import sys
    qe = sys.modules.get("api.qqq_exec")
    if qe is not None and hasattr(qe, "_order_lookup_timeout_at"):
        qe._order_lookup_timeout_at["t"] = 0.0
    yield
    qe = sys.modules.get("api.qqq_exec")
    if qe is not None and hasattr(qe, "_order_lookup_timeout_at"):
        qe._order_lookup_timeout_at["t"] = 0.0


@pytest.fixture(autouse=True)
def _reset_fill_parity_caches():
    """api.qqq_exec caches the engine's backtest prices (_ENGINE_PX_CACHE) and the
    breaker's fill shortfall (_BREAKER_ADJ_CACHE) at MODULE level, keyed on file
    stats. A test that monkeypatches a reader while the files stay the same would
    otherwise get an earlier test's cached value and never run its own path. Cleared
    before and after every test (review 2026-09-28)."""
    import sys

    def _clear():
        qe = sys.modules.get("api.qqq_exec")
        for name, empty in (("_ENGINE_PX_CACHE", {}), ("_BREAKER_ADJ_CACHE", 0.0)):
            c = getattr(qe, name, None) if qe is not None else None
            if isinstance(c, dict):
                c["key"] = None
                c["val"] = empty
    _clear()
    yield
    _clear()


# ── 6. the Alpaca key: never the owner's real one ────────────────────────────────────────
class _EmptyWinreg:
    """A winreg that holds nothing. augur_engine.alpaca_keys does `import winreg` INSIDE its
    lookup, so putting this in sys.modules is enough to make the registry source empty for
    every test. A test exercising the registry path replaces it with its own fake."""
    HKEY_CURRENT_USER = object()
    KEY_READ = 0x20019
    REG_SZ = 1

    @staticmethod
    def OpenKey(root, path, reserved=0, access=0):
        raise OSError(2, "stubbed out in tests")

    @staticmethod
    def QueryValueEx(handle, name):
        raise OSError(2, "stubbed out in tests")


@pytest.fixture(autouse=True)
def _isolate_alpaca_keys(monkeypatch, tmp_path):
    try:
        from augur_engine import alpaca_keys as ak
    except ImportError:
        yield
        return
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    monkeypatch.delenv("ALPACA_SECRET_KEY", raising=False)
    nowhere = tmp_path / "no_alpaca_keys_here"
    monkeypatch.setattr(ak, "JSON_SOURCES", (
        (str(nowhere / "secrets.json"), "key", "secret"),
        (str(nowhere / "augur_config.json"), "alpaca_key", "alpaca_secret"),
        (str(nowhere / "tools_keys.json"), "key", "secret"),
    ))
    monkeypatch.setitem(sys.modules, "winreg", _EmptyWinreg)
    yield


@pytest.fixture(autouse=True)
def _isolate_pull_provenance(monkeypatch, tmp_path):
    """augur_engine/pull_provenance.py files a receipt for every Alpaca pull - when it happened
    and a hash of exactly what came back - from inside fetch_bars, so that the research harnesses
    that never reach upsert_master are covered too. The consequence for tests is the same one
    _isolate_alpaca_rate has: the manifest must not be the real file under EDGELOG_HOME. Guard #2
    blocks that write and fails the test, which is how this was found - four existing fetch_bars
    tests went red the moment the hook landed. A private path keeps the real code running;
    tests/test_pull_provenance.py drives it with its own EDGELOG_HOME."""
    try:
        from augur_engine import pull_provenance as pp
    except ImportError:
        yield
        return
    monkeypatch.setattr(pp, "manifest_path",
                        lambda: str(tmp_path / "pull_provenance" / "alpaca_pulls.jsonl"))
    yield


@pytest.fixture(autouse=True)
def _isolate_alpaca_rate(monkeypatch, tmp_path):
    """augur_engine/alpaca_rate.py paces every Alpaca request through one small file so the
    five lanes sharing the account stay under its 200/min cap. Two consequences for tests:
    the state file must not be the real one under EDGELOG_HOME (guard #2 blocks that write and
    fails the test, which is how this was found), and no test may actually sit out a pace. A
    private path plus an effectively infinite cap gives both, while still running the real
    code - tests/test_alpaca_rate.py drives the limiting itself, with its own path and cap."""
    try:
        from augur_engine import alpaca_rate as ar
    except ImportError:
        yield
        return
    monkeypatch.setattr(ar, "state_path",
                        lambda: str(tmp_path / "alpaca_rate" / "state.json"))
    monkeypatch.setenv("ALPACA_RATE_PER_MIN", "1000000")
    yield


@pytest.fixture(autouse=True)
def _isolate_quiet_mode(monkeypatch, tmp_path):
    """QUIET MODE (tools/quiet.py, OWNER 10-27): no test reads the real C:/EdgeLog/QUIET flag or
    quiet_state.json, and a ship test never waits on the real auto window.
    tests/test_quiet.py sets its own values."""
    monkeypatch.setenv("EDGELOG_QUIET_FILE", str(tmp_path / "quiet" / "QUIET"))
    monkeypatch.setenv("EDGELOG_QUIET_STATE", str(tmp_path / "quiet" / "quiet_state.json"))
    monkeypatch.setenv("EDGELOG_SHIP_IGNORE_QUIET", "1")
    # RESUME saves (augur_engine/resume_ckpt): off in tests and never the real folder, so one
    # test's run_auto can never hand another a saved result. tests/test_resume_ckpt.py opts in.
    monkeypatch.setenv("AUGUR_RESUME", "0")
    monkeypatch.setenv("EDGELOG_RESUME_DIR", str(tmp_path / "resume_ckpt"))
    yield


# The box monitor (tools/webull_freshness.py) measures shutil.disk_usage of its home, which in these
# tests is a tmp folder on THIS PC's C: drive - so a nearly full PC disk (96% on 10-28) raised the
# "box disk filling up" alarm and failed ~76 tests in every lane's pre-lock. Give those modules a
# half-full fake disk; a test that checks the disk alarm sets its own reading (monkeypatch wins).
_BOX_MONITOR_TEST_MODULES = {
    "test_keel_live_drift", "test_keel_stale_never_sizes", "test_webull_freshness",
    "test_webull_freshness_keel_diffs", "test_webull_freshness_pc", "test_webull_push_plan_phone",
}


@pytest.fixture(autouse=True)
def _box_monitor_fake_disk(request):
    # Patched by hand, not with monkeypatch: some of these tests call monkeypatch.undo() midway,
    # which would put the real (full) disk back.
    if request.module.__name__.rsplit(".", 1)[-1] not in _BOX_MONITOR_TEST_MODULES:
        yield
        return
    import collections
    import shutil as _shutil
    _du = collections.namedtuple("usage", "total used free")
    real = _shutil.disk_usage
    fake = lambda p: _du(100 * 2**30, 50 * 2**30, 50 * 2**30)  # noqa: E731
    _shutil.disk_usage = fake
    try:
        yield
    finally:
        _shutil.disk_usage = real

@pytest.fixture(autouse=True)
def _isolate_qwen_router_last(tmp_path, monkeypatch):
    """2026-10-30 MANAGER #225: qwen_runner.cline_busy reads the router's last_request.json - never the real one."""
    monkeypatch.setenv("QWEN_ROUTER_LAST", str(tmp_path / "no_router_last.json"))
    monkeypatch.setenv("QWEN_VSCODE_RUNNING", "0")


@pytest.fixture(autouse=True)
def _isolate_repeated_run_store(monkeypatch):
    """2026-12-30: api.blotter.repeated_run looks a run up in the local store; a made-up run id must never meet a real run."""
    b = sys.modules.get("api.blotter")
    if b is not None and hasattr(b, "_store_db"):
        monkeypatch.setattr(b, "_store_db", lambda: None)
