"""tools/fleet_restart.py - keep-aware runner-set restart, pure parts only (no processes)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest  # noqa: E402

import tools.fleet_restart as fr  # noqa: E402

PY = "python3.13.exe"
RUNNER = "python.exe -u -m api.runner --firestore --cred serviceAccount.json --watch"


def _rows():
    """A realistic snapshot: the bat's cmd -> primary python; four `cmd /c "set
    EDGELOG_WORKER=N && ..."` wrappers -> worker pythons; plus a bash shell whose own
    command line mentions api.runner (must never count as a runner)."""
    rows = [
        {"pid": 100, "ppid": 1, "name": "cmd.exe", "cmd": 'cmd /c ""C:\\EdgeLog\\_restart_runner.bat""'},
        {"pid": 101, "ppid": 100, "name": PY, "cmd": RUNNER + " --refresh-min 240 --interval 30"},
        {"pid": 900, "ppid": 1, "name": "bash.exe", "cmd": "bash -c 'grep api.runner runner.log'"},
    ]
    for n in (2, 3, 4, 5):
        rows.append({"pid": 200 + n, "ppid": 1, "name": "cmd.exe",
                     "cmd": 'cmd /c "set EDGELOG_WORKER=%d && set AUGUR_TRIAL_CACHE=1 && '
                            'python -u -m api.runner --firestore >> C:\\EdgeLog\\runner_worker%d.log 2>&1"'
                            % (n, n)})
        rows.append({"pid": 300 + n, "ppid": 200 + n, "name": PY,
                     "cmd": RUNNER + " --interval 12 --refresh-min 0 --trades-sec 0"})
    return rows


@pytest.fixture(autouse=True)
def _own_start_note(tmp_path, monkeypatch):
    """Never the real C:/EdgeLog/fleet_start.txt."""
    monkeypatch.setattr(fr, "START_NOTE", str(tmp_path / "fleet_start.txt"))
    monkeypatch.delenv(fr.NOW_ENV, raising=False)


def test_classify_roles_come_from_the_parent_wrapper():
    inv = fr.classify(_rows())
    roles = {r["pid"]: r["role"] for r in inv}
    assert roles == {101: "primary", 302: "worker 2", 303: "worker 3", 304: "worker 4",
                     305: "worker 5"}
    # the bash shell that merely mentions api.runner is not a runner
    assert 900 not in roles
    # primary sorts first
    assert inv[0]["role"] == "primary"


def test_parse_keep():
    assert fr.parse_keep(None) == set()
    assert fr.parse_keep("") == set()
    assert fr.parse_keep("2") == {"2"}
    assert fr.parse_keep("2, 3,primary") == {"2", "3", "primary"}
    assert fr.parse_keep("Primary 4") == {"primary", "4"}
    with pytest.raises(SystemExit):
        fr.parse_keep("worker2")


def test_plan_full_restart_kills_all_and_launches_all_workers():
    p = fr.plan(fr.classify(_rows()), set(), 4)
    assert sorted(p["kill"]) == [101, 302, 303, 304, 305]
    assert p["launch"] == [2, 3, 4, 5]
    assert p["keep_primary"] is False


def test_plan_keep_worker_2_spares_its_pid_and_slot():
    p = fr.plan(fr.classify(_rows()), {"2"}, 4)
    assert sorted(p["kill"]) == [101, 303, 304, 305]
    assert p["launch"] == [3, 4, 5]
    assert p["keep_primary"] is False


def test_plan_keep_primary_signals_the_bat():
    p = fr.plan(fr.classify(_rows()), {"primary", "5"}, 4)
    assert sorted(p["kill"]) == [302, 303, 304]
    assert p["launch"] == [2, 3, 4]
    assert p["keep_primary"] is True


def test_plan_kept_number_with_no_live_worker_is_launched():
    rows = [r for r in _rows() if r["pid"] not in (202, 302)]   # worker 2 is dead
    p = fr.plan(fr.classify(rows), {"2"}, 4)
    assert 2 in p["launch"]                    # keep protects a live process only
    assert sorted(p["kill"]) == [101, 303, 304, 305]


def test_plan_keep_primary_with_no_primary_alive_launches_normally():
    rows = [r for r in _rows() if r["pid"] not in (100, 101)]
    p = fr.plan(fr.classify(rows), {"primary"}, 4)
    assert p["keep_primary"] is False          # nothing alive to keep -> bat launches one


def test_run_helper_uses_plan_and_returns_3_when_primary_kept(monkeypatch):
    killed, launched = [], []
    monkeypatch.setattr(fr, "live_rows", _rows)
    monkeypatch.setattr(fr, "kill_pid", lambda pid: killed.append(pid) or True)
    monkeypatch.setattr(fr, "launch_worker", lambda n: launched.append(n))
    monkeypatch.setattr(fr.time, "sleep", lambda s: None)
    monkeypatch.setattr(fr, "LOG_PATH", os.devnull)
    rc = fr.run_helper({"primary", "2"}, 4)
    assert rc == 3
    assert sorted(killed) == [303, 304, 305]
    assert launched == [3, 4, 5]


def test_run_helper_full_restart_returns_0(monkeypatch):
    killed, launched = [], []
    monkeypatch.setattr(fr, "live_rows", _rows)
    monkeypatch.setattr(fr, "kill_pid", lambda pid: killed.append(pid) or True)
    monkeypatch.setattr(fr, "launch_worker", lambda n: launched.append(n))
    monkeypatch.setattr(fr.time, "sleep", lambda s: None)
    monkeypatch.setattr(fr, "LOG_PATH", os.devnull)
    assert fr.run_helper(set(), 4) == 0
    assert sorted(killed) == [101, 302, 303, 304, 305]
    assert launched == [2, 3, 4, 5]


def test_main_helper_reads_env(monkeypatch):
    seen = {}
    monkeypatch.setenv("EDGELOG_KEEP", "2,primary")
    monkeypatch.setenv("EDGELOG_WORKERS", "4")
    monkeypatch.setattr(fr, "run_helper", lambda keep, n: seen.update(keep=keep, n=n) or 0)
    assert fr.main(["--helper"]) == 0
    assert seen == {"keep": {"2", "primary"}, "n": 4}


# -- board 417: the premarket task and the sign-in entry each start the runner, 96 s apart ----------------
def _start(monkeypatch, rows, ago, keep=(), now=False):
    """One start through the bat, `ago` seconds after the last one (None = no note). Returns (exit, killed)."""
    killed = []
    monkeypatch.setattr(fr, "live_rows", lambda: rows)
    monkeypatch.setattr(fr, "kill_pid", lambda pid: killed.append(pid) or True)
    monkeypatch.setattr(fr, "launch_worker", lambda n: None)
    monkeypatch.setattr(fr.time, "sleep", lambda s: None)
    monkeypatch.setattr(fr, "LOG_PATH", os.devnull)
    monkeypatch.delenv(fr.NOW_ENV, raising=False)
    if now:
        monkeypatch.setenv(fr.NOW_ENV, "1")
    if ago is None:
        if os.path.exists(fr.START_NOTE):
            os.remove(fr.START_NOTE)
    else:
        with open(fr.START_NOTE, "w", encoding="utf-8") as f:
            f.write(str(fr.time.time() - ago))
    return fr.run_helper(set(keep), 0), killed


def test_a_second_start_within_five_minutes_leaves_the_first_alone(monkeypatch):
    assert _start(monkeypatch, _rows(), 96) == (3, [])
    assert fr.recent_start() > 4                             # held back: the first start's time stays


@pytest.mark.parametrize("comes_up", [True, False])
def test_a_first_start_still_coming_up_is_waited_for_and_a_failed_one_replaced(monkeypatch, comes_up):
    clock, looks = [1000.0], []
    monkeypatch.setattr(fr.time, "time", lambda: clock[0])
    monkeypatch.setattr(fr, "LOG_PATH", os.devnull)
    monkeypatch.setattr(fr, "kill_pid", lambda pid: pytest.fail("nothing to end"))

    def rows():
        looks.append(clock[0])
        return [r for r in _rows() if r["pid"] < 200] if comes_up and clock[0] >= 1012 else []
    monkeypatch.setattr(fr, "live_rows", rows)
    monkeypatch.setattr(fr.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    with open(fr.START_NOTE, "w", encoding="utf-8") as f:
        f.write("995")
    assert fr.run_helper(set(), 0) == (3 if comes_up else 0)
    assert clock[0] == (1012 if comes_up else 1027)          # up: at once; not up 30 s after the first start: its own


def test_a_start_that_is_needed_is_never_held_back(monkeypatch):
    for rows, ago, kw in ((_rows(), None, {}), (_rows(), 301, {}), (_rows(), -50, {}),
                          ([], 96, {}),                      # the first one died
                          (_rows(), 96, {"now": True}),      # asked for (tools/fleet_restart.py --keep)
                          (_rows(), 96, {"keep": {"2"}})):   # api/fs_heal.py replaces a hung primary
        rc, killed = _start(monkeypatch, rows, ago, **kw)
        assert rc == 0 and (101 in killed) == bool(rows), (ago, kw)
        assert fr.recent_start() < 5                         # and it is the new first start


def test_the_note_is_never_in_the_future(monkeypatch):
    for t in (1000.0, 1000.5, 1000.999):
        monkeypatch.setattr(fr.time, "time", lambda: t)
        fr.note_start()
        assert 0 <= fr.recent_start() < 1


def test_a_restart_on_purpose_says_so(monkeypatch):
    seen = {}
    monkeypatch.setattr(fr, "LOG_PATH", os.devnull)
    monkeypatch.setattr(fr.subprocess, "Popen", lambda *a, **k: seen.update(k["env"]))
    fr.run_keep(set())
    assert seen[fr.NOW_ENV] == "1"
