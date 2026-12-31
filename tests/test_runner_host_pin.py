"""BACKTESTS RUN ON THE DESKTOP (owner 12-27) + HOST PIN (owner 11-20): EDGELOG_HOST_TAG, no fall-back."""
import argparse
import datetime
import time

from api import runner as R
from tools.job_host import add_host_args, apply_host


def test_only_a_desktop_runner_claims_a_backtest():
    for host in (None, "", "desktop", "Desktop"):
        j = {"strategy": "X", "host": host}
        assert R.host_pin_verdict(j, "desktop") == (True, "")
        for tag in (None, "", "razer"):
            ok, why = R.host_pin_verdict(j, tag)
            assert ok is False and "desktop" in why


def test_the_rule_does_not_look_at_the_kind_of_job():
    for kind in ("backtest", "grid", "auto", "walkforward", "validate", "book", "gate_validate",
                 "ai_optimize", "ai_evolve", "a kind added next year", None):
        assert R.host_pin_verdict({"type": kind}, None)[0] is False
    assert R.host_pin_verdict({}, None)[0] is False and R.host_pin_verdict(None, None)[0] is False


def test_the_owners_permission_must_be_exactly_true():
    assert R.host_pin_verdict({"ownerRazerOk": True}, None) == (True, "")
    for v in (False, None, 0, 1, "true", "yes", {"ok": True}):
        assert R.host_pin_verdict({"ownerRazerOk": v}, None)[0] is False, v
    # a job pinned to another machine stays there: the permission does not undo the pin
    assert R.host_pin_verdict({"ownerRazerOk": True, "host": "desktop"}, None)[0] is False
    assert R.host_pin_verdict({"host": "lab"}, "desktop")[0] is False


def test_nothing_sets_the_permission_by_itself():
    """Only the runner reads the field; no script and no page code may write it."""
    import pathlib
    root = pathlib.Path(R.__file__).resolve().parents[1]
    hits = [p.relative_to(root).as_posix() for d in ("api", "tools", "augur_engine", "functions")
            if (root / d).is_dir() for p in (root / d).rglob("*.py")
            if "ownerRazerOk" in p.read_text(encoding="utf-8", errors="replace")]
    assert sorted(hits) == ["api/runner.py", "tools/job_host.py"]
    assert "ownerRazerOk" not in (root / "index.html").read_text(encoding="utf-8")
    src = (root / "api" / "runner.py").read_text(encoding="utf-8")
    assert '"ownerRazerOk":' not in src and "['ownerRazerOk']" not in src and '["ownerRazerOk"]' not in src


class _Snap:
    def __init__(self, d):
        self._d = d

    def to_dict(self):
        return self._d


class _Col:
    def __init__(self, docs, boom=False):
        self.docs, self.boom = docs, boom

    def where(self, filter=None):
        return self

    def stream(self):
        if self.boom:
            raise RuntimeError("quota")
        return [_Snap(d) for d in self.docs]


def test_liveness_reads_a_fresh_heartbeat_of_that_tag_only():
    now = datetime.datetime.now(datetime.timezone.utc)
    fresh, stale = now - datetime.timedelta(minutes=1), now - datetime.timedelta(minutes=30)
    assert R._pinned_host_alive_read(_Col([{"claimHostTag": "desktop", "heartbeat_at": fresh}]), "desktop")
    assert not R._pinned_host_alive_read(_Col([{"claimHostTag": "desktop", "heartbeat_at": stale}]), "desktop")
    assert not R._pinned_host_alive_read(_Col([{"claimHostTag": None, "heartbeat_at": fresh}]), "desktop")
    assert not R._pinned_host_alive_read(_Col([]), "desktop")


def test_a_failed_liveness_read_counts_as_alive():
    assert R._pinned_host_alive_read(_Col([], boom=True), "desktop") is True


def test_queue_helper_flags():
    ap = add_host_args(argparse.ArgumentParser())
    assert apply_host({"n_trials": 900}, ap.parse_args([])) == {"n_trials": 900}
    j = apply_host({}, ap.parse_args(["--on-desktop"]))
    assert j["host"] == "desktop" and abs(j["host_pinned_at"] - time.time()) < 60
    assert apply_host({}, ap.parse_args(["--host", "Lab"]))["host"] == "lab"
    assert apply_host({}, host="desktop")["host"] == "desktop"


def test_liveness_is_cached_per_tag_for_five_minutes():
    R._ALIVE_CACHE.clear()
    calls = []

    class _Counting(_Col):
        def stream(self):
            calls.append(1)
            return []
    col, t = _Counting([]), [1000.0]
    for _ in range(50):                                   # 50 polls inside 5 min = ONE read
        assert R._pinned_host_alive(col, "desktop", now_fn=lambda: t[0]) is False
        t[0] += 5
    assert len(calls) == 1
    t[0] += R.ALIVE_CACHE_SEC
    R._pinned_host_alive(col, "desktop", now_fn=lambda: t[0])
    assert len(calls) == 2
    R._pinned_host_alive(col, "lab", now_fn=lambda: t[0])  # another tag has its own entry
    assert len(calls) == 3
    R._ALIVE_CACHE.clear()


# ── book jobs through the pre-claim data/code guard (MANAGER 11-20) ──
def _fake(tmp_path, have_panel=True, have_master=True, on_disk=True):
    f = tmp_path / "S23.py"
    f.write_text("x")
    panel = tmp_path / "panel.npz"
    if have_panel:
        panel.write_text("p")
    return dict(
        strategy_path=lambda name: str(tmp_path / name),
        strategy_panels=lambda sp: [str(panel)] if sp.endswith("S23.py") else [],
        find_master=lambda *a: ({"id": 1, "filename": "m.csv"} if have_master else None),
        master_on_disk=lambda m: on_disk)


def test_book_all_legs_present_is_runnable(tmp_path):
    legs = [{"strategy": "S23.py", "instrument": "QQQ"}, {"strategy": "S23.py", "instrument": "NQ"}]
    assert R.book_legs_lacking(legs, **_fake(tmp_path)) == []


def test_book_leg_without_its_panel_is_named(tmp_path):
    out = R.book_legs_lacking([{"strategy": "S23.py", "instrument": "QQQ"}], **_fake(tmp_path, have_panel=False))
    assert len(out) == 1 and "leg 1 (S23.py)" in out[0] and "panel" in out[0]


def test_book_leg_missing_file_or_master(tmp_path):
    kw = _fake(tmp_path)
    assert "not on disk" in R.book_legs_lacking([{"strategy": "NOPE.py"}], **kw)[0]
    assert "no master" in R.book_legs_lacking([{"strategy": "S23.py", "instrument": "RTY"}],
                                              **_fake(tmp_path, have_master=False))[0]
    assert "not on this disk" in R.book_legs_lacking([{"strategy": "S23.py", "instrument": "RTY"}],
                                                     **_fake(tmp_path, on_disk=False))[0]


class _Ref:
    def __init__(self):
        self.updates = []

    def update(self, d, option=None):
        self.updates.append(d)


class _QSnap:
    def __init__(self, age_h):
        self.create_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=age_h)
        self.update_time = None
        self.id = "B1"


def test_stuck_book_alert_once_after_the_age():
    pushed = []
    ref = _Ref()
    assert not R._stuck_alert(ref, _QSnap(1), {}, ["leg 1 (S23.py): panel"], push=lambda m, **k: pushed.append(m))
    assert R._stuck_alert(ref, _QSnap(7), {}, ["leg 1 (S23.py): panel"], push=lambda m, **k: pushed.append(m))
    assert len(pushed) == 1 and "legStuckAlertAt" in ref.updates[0]
    assert not R._stuck_alert(ref, _QSnap(9), {"legStuckAlertAt": "x"}, ["l"], push=lambda m, **k: pushed.append(m))
    assert len(pushed) == 1


def test_leg_check_note_rides_in_the_claim_write_only():
    assert R.claim_extra_fields() == {}
    assert R.claim_extra_fields("skipped on x: E: y") == {"legCheck": "skipped on x: E: y"}
    # no other write of legCheck anywhere in the runner (a pre-claim write breaks the precondition)
    import inspect
    src = inspect.getsource(R)
    assert src.count('"legCheck"') == 1 and "ref.update({\"legCheck\"" not in src


# ── the wait for the desktop: one phone line, one field for the page ──
class _WSnap:
    def __init__(self, minutes, sid="J1"):
        now = datetime.datetime.now(datetime.timezone.utc)
        self.update_time = None if minutes is None else now - datetime.timedelta(minutes=minutes)
        self.create_time = now - datetime.timedelta(days=3)      # an old doc put back on the queue
        self.id = sid


def _mark(minutes, job=None, alive=False, ref=None):
    asked, ref, job = [], ref or _Ref(), dict(job or {"strategy": "ORB_3_0.py"})
    got = R._wait_mark(ref, _WSnap(minutes), job, R._wait_note(job),
                       lambda: (asked.append(1), alive)[1], log=lambda *_: None)
    return got, asked, ref


def test_the_note_comes_after_thirty_minutes():
    got, asked, ref = _mark(29)
    assert (got, asked, ref.updates) == (False, [], []), "too young: not even a read"
    assert _mark(None)[0] is False
    got, _, ref = _mark(31)
    assert got and list(ref.updates[0]) == ["waitNote", "waitNoteAt"], "the job itself is not touched"
    assert ref.updates[0]["waitNote"] == "waits for the desktop"
    assert _mark(500, {"waitNote": "waits for the desktop"})[0] is False
    assert _mark(500, alive=True)[0] is False, "the desktop works: the job is just in line"


def test_no_note_when_the_write_is_lost():
    class _Lost(_Ref):
        def update(self, d, option=None):
            raise RuntimeError("precondition")
    assert _mark(500, ref=_Lost())[0] is False


def test_a_job_pinned_to_the_razer_asks_for_the_owners_yes():
    """No machine takes it: the Razer needs the permission, the desktop respects the pin."""
    j = {"strategy": "ORB_LEAD_1_1.py", "host": "razer"}
    assert R.host_pin_verdict(j, "razer")[0] is False and R.host_pin_verdict(j, "desktop")[0] is False
    assert R._wait_note(j) == "pinned to razer, needs your OK"
    assert R.host_pin_verdict({**j, "ownerRazerOk": True}, "razer") == (True, "")


def test_many_waiting_jobs_are_one_phone_line_and_not_more_than_one_per_half_hour():
    pushed = []
    w = [(_Ref(), {"strategy": "S%d.py" % i, "waitNote": "waits for the desktop"}, "j%d" % i) for i in range(12)]
    at = R._push_waiting(w, 0.0, now=10000.0, push=lambda m, **k: pushed.append(m))
    assert at == 10000.0 and len(pushed) == 1 and "12 backtests" in pushed[0] and "9 more" in pushed[0]
    assert all(list(r.updates[0]) == ["waitPushedAt"] for r, _, _ in w)
    assert R._push_waiting(w[:1], at, now=at + 1700, push=lambda m, **k: pushed.append(m)) == at
    assert len(pushed) == 1
    R._push_waiting(w[:1], at, now=at + 1801, push=lambda m, **k: pushed.append(m))
    assert pushed[1] == "Backtest S0.py waits for the desktop"


def test_a_failed_push_is_tried_again():
    def boom(m, **k):
        raise RuntimeError("no net")
    r = _Ref()
    assert R._push_waiting([(r, {"waitNote": "n"}, "j")], 0.0, now=9e3, push=boom, log=lambda *_: None) == 0.0
    assert r.updates == []


def test_a_claim_clears_the_note_so_a_later_wait_is_told_again():
    assert R.claim_extra_fields("", {"waitNote": "x", "waitPushedAt": 1}) == {"waitNote": None, "waitPushedAt": None}
    assert R.claim_extra_fields("", {"strategy": "x"}) == {}


def test_a_build_is_the_same_with_other_line_ends(tmp_path):
    a, b, c, d = (tmp_path / n for n in "abcd")
    a.write_bytes(b"x = 1\ny = 2\n")
    b.write_bytes(b"x = 1\r\ny = 2\r\n")
    c.write_bytes(b"x = 1\r\ny = 2\n")
    d.write_bytes(b"x = 1\ny = 3\n")
    want = R._sha_any_eol(str(b))[0]
    assert all(want in R._sha_any_eol(str(f)) for f in (a, b, c)) and want not in R._sha_any_eol(str(d))


# ── the whole poll, on a runner that is not the desktop ──
def _poll(monkeypatch, docs, tag=None, worker=False, minutes=45, alive=False):
    import pytest
    pytest.importorskip("google.cloud.firestore_v1.base_query")
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from test_quiet import _queue, _Snap as _QS
    monkeypatch.setattr(R, "_psutil", None)
    monkeypatch.setattr(R, "_HOST_TAG", tag)
    monkeypatch.setattr(R, "_IS_WORKER", worker)
    monkeypatch.setattr(R, "_pinned_host_alive", lambda col, t: alive)
    from api import ntfy_push
    pushed, ran = [], []
    monkeypatch.setattr(ntfy_push, "push", lambda m, **k: pushed.append(m))
    monkeypatch.setattr(R, "process_job", lambda job, cb=None: (ran.append(job), {"status": "error", "error": "x"})[1])
    snaps = []
    for i, d in enumerate(docs):
        s = _QS({"status": "queued", **d}, "job%d" % i)
        s.update_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutes)
        snaps.append(s)
    q = _queue(R, snaps, None)
    monkeypatch.setattr(q, "_save_job_doc", lambda r, patch, log=print: None)
    q.run_once(log=lambda *_: None)
    return ran, pushed, snaps


def test_the_razer_poll_runs_nothing_without_permission(monkeypatch):
    docs = [{"type": "backtest"}, {"type": "validate", "host": "desktop"}, {"type": "book"},
            {"type": "backtest", "progress": 40}]            # the last one: an interrupted job put back
    ran, pushed, snaps = _poll(monkeypatch, docs)
    assert ran == [] and len(pushed) == 1 and "4 backtests" in pushed[0]
    assert all([list(u) for u in s.reference.updates] == [["waitNote", "waitNoteAt"], ["waitPushedAt"]] for s in snaps)
    ran, pushed, snaps = _poll(monkeypatch, docs, worker=True)
    assert ran == [] and pushed == [] and not any(s.reference.updates for s in snaps), "workers stay silent"


def test_the_razer_poll_runs_a_job_with_permission_and_goes_on_past_a_waiting_one(monkeypatch):
    ran, _, snaps = _poll(monkeypatch, [{"type": "backtest"}, {"type": "backtest", "ownerRazerOk": True}],
                          minutes=1)
    assert len(ran) == 1 and ran[0]["ownerRazerOk"] is True
    assert snaps[0].reference.updates == [] and snaps[1].reference.updates[0]["status"] == "running"


def test_the_desktop_poll_takes_a_job_without_a_host_field(monkeypatch):
    ran, pushed, snaps = _poll(monkeypatch, [{"type": "backtest"}], tag="desktop", worker=True)
    assert len(ran) == 1 and pushed == [] and snaps[0].reference.updates[0]["claimHostTag"] == "desktop"


def test_the_build_is_named_before_the_job_is_left_to_the_desktop(monkeypatch, tmp_path):
    import augur_engine.strategies as S
    f = tmp_path / "ORB_3_0.py"
    f.write_text("STRATEGY_NAME='x'\n", encoding="utf-8")
    monkeypatch.setattr(S, "_resolve", lambda n: str(f))
    ran, pushed, snaps = _poll(monkeypatch, [{"type": "backtest", "strategy": "ORB_3_0.py"}])
    assert ran == [] and snaps[0].reference.updates == [{"strategy_sha": S.strategy_file_sha(str(f))}]
    ran, pushed, snaps = _poll(monkeypatch, [{"type": "backtest", "strategy": "ORB_3_0.py"}], worker=True)
    assert snaps[0].reference.updates == [], "a worker that has not pulled must not name its own build"


def test_the_file_queue_follows_the_rule_too(monkeypatch):
    q = R.LocalQueue.__new__(R.LocalQueue)
    jobs, ran = [("p1", {"id": "a", "status": "queued"}), ("p2", {"id": "b", "ownerRazerOk": True})], []
    monkeypatch.setattr(q, "pending", lambda: iter(jobs))
    monkeypatch.setattr(q, "complete", lambda p, j, patch: None)
    monkeypatch.setattr(R, "process_job", lambda j: (ran.append(j["id"]), {"status": "error", "error": "x"})[1])
    monkeypatch.setattr(R, "_HOST_TAG", None)
    assert q.run_once(log=lambda *_: None) == 1 and ran == ["b"]


def test_the_page_says_it_at_the_waiting_job():
    import pathlib
    html = (pathlib.Path(R.__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")
    row = html[html.index("Up next</div>'+BQ.waiting.map"):][:2500]
    assert "b.waitNote?" in row and "E(b.waitNote)" in row


# ── the site commands that compute one strategy: one line switches a name off ──
def test_the_command_list_names_every_command_that_computes():
    assert R.RAZER_COMPUTE_OK <= R.COMPUTE_COMMANDS
    assert R.COMPUTE_COMMANDS - {"reconcile"} == R.READONLY_ACTIONS - {"get_bars"}


def test_a_name_taken_out_is_answered_without_computing(monkeypatch):
    from api import blotter
    ran = []
    monkeypatch.setattr(blotter, "load_blotter_rows", lambda *a: (ran.append(1), {"ok": True, "rows": []})[1])
    monkeypatch.setattr(R, "_HOST_TAG", "razer")
    th = R.CommandThread.__new__(R.CommandThread)
    th.root, th._log = ".", lambda *_: None
    ref = _Ref()
    th._serve(ref, "get_blotter", {})
    assert ran == [1] and ref.updates[0]["status"] == "done", "on the list: served as before"
    monkeypatch.setattr(R, "RAZER_COMPUTE_OK", R.RAZER_COMPUTE_OK - {"get_blotter"})
    ref = _Ref()
    th._serve(ref, "get_blotter", {})
    assert ran == [1] and ref.updates[0]["status"] == "error", "off: answered at once, nothing computed"
    assert R.command_refusal("get_bars") is None and R.command_refusal("config_trades") is None
    monkeypatch.setattr(R, "_HOST_TAG", "desktop")
    assert R.command_refusal("get_blotter") is None


def test_reconcile_asks_the_switch_too():
    import inspect
    src = inspect.getsource(R.FirestoreQueue.run_commands)
    i = src.index("command_refusal(action)")
    assert i < src.index("refused or run_reconcile(")


def test_a_busy_desktop_says_what_it_lacks_and_the_razer_tells_the_owner(monkeypatch, tmp_path):
    """The desktop looks healthy from here while it works on other jobs, so it writes the note itself."""
    import augur_engine.strategies as S
    monkeypatch.setattr(S, "_resolve", lambda n: str(tmp_path / n))
    ran, pushed, snaps = _poll(monkeypatch, [{"type": "backtest", "strategy": "NEW_1_0.py"}], tag="desktop", worker=True)
    note = snaps[0].reference.updates[0]["waitNote"]
    assert ran == [] and pushed == [] and note.startswith("the desktop lacks NEW_1_0.py")
    ran, pushed, snaps = _poll(monkeypatch, [{"type": "backtest", "strategy": "NEW_1_0.py", "waitNote": note}], alive=True)
    assert ran == [] and len(pushed) == 1 and "lacks" in pushed[0]


def test_a_job_named_on_the_razer_runs_on_a_desktop_with_other_line_ends(monkeypatch, tmp_path):
    import augur_engine.strategies as S
    raz, desk = tmp_path / "r.py", tmp_path / "d.py"
    raz.write_bytes(b"A = 1\r\nB = 2\r\n")
    desk.write_bytes(b"A = 1\nB = 2\n")
    monkeypatch.setattr(S, "_resolve", lambda n: str(desk))
    for sha in (R._sha_any_eol(str(raz))[0], S.strategy_file_sha(str(raz))):      # ours, and a queue script's
        ran, _, _ = _poll(monkeypatch, [{"type": "backtest", "strategy": "X.py", "strategy_sha": sha}],
                          tag="desktop", worker=True)
        assert len(ran) == 1
    ran, _, _ = _poll(monkeypatch, [{"type": "backtest", "strategy": "X.py", "strategy_sha": "0" * 64}],
                      tag="desktop", worker=True)
    assert ran == [], "another build is still refused"


def test_a_worker_leaves_the_commands_of_the_main_pc_alone(monkeypatch):
    """12-30: the desktop's worker claimed 'Sync now' and answered that it has no Webull keys."""
    import types
    from api import webull_sync, nt_watchdog
    pulls, switched = [], []
    monkeypatch.setattr(webull_sync, "sync_trades", lambda *a, **k: (pulls.append(k), {"added": 0})[1])
    monkeypatch.setattr(nt_watchdog, "set_enabled", lambda on: (switched.append(on), {"ok": True, "state": "x"})[1])
    monkeypatch.setattr(nt_watchdog, "state", lambda **k: {"ok": True, "state": "x"})

    def poll(docs, worker, keys):
        snaps = [types.SimpleNamespace(reference=_Ref(), to_dict=lambda d=d: dict(d)) for d in docs]

        class Col:
            def collection(self, *_): return self
            document = where = limit = lambda self, *a, **k: self
            def stream(self): return iter(snaps)
        q = R.FirestoreQueue.__new__(R.FirestoreQueue)
        q.db, q.allow, q.webull_keys, q.nt_fills = Col(), ["u"], keys, None
        monkeypatch.setattr(R, "_IS_WORKER", worker)
        q.run_commands(log=lambda *_: None)
        return [s.reference.updates for s in snaps]

    cmds = [{"action": a} for a in ("sync_webull", "sync_trades", "nt_watchdog", "delete", "relabel_run")]
    assert poll(cmds, True, "") == [[]] * 5, "a worker neither claims nor answers"
    assert pulls == [] and switched == []
    got = poll(cmds[:1], False, "keys.json")[0]
    assert pulls == [{"force": True}] and got[-1]["status"] == "done", "the main program serves it"
