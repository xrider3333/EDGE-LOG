"""tools/runner_down_alert.py: one phone note per outage of the PC's main runner, silent for a restart or a PC that was off."""
import json
import os
import subprocess

from api import ntfy_push as N
from api import pc_heartbeat as PH
from tools import fleet_restart as F
from tools import pc_heartbeat as TPH
from tools import nt_incomplete_alert as A
from tools import runner_down_alert as R

T0 = 1_798_000_000.0


class Rig:
    def __init__(self, tmp_path, alive=False):
        self.home, self.sent, self.alive, self.ok, self.up = str(tmp_path), [], alive, True, 9e5
        os.makedirs(os.path.join(self.home, "pc_heartbeat"))

    def touch(self, name, at):
        p = os.path.join(self.home, name)
        with open(p, "a"):
            pass
        os.utime(p, (at, at))

    def gap(self, off, back):
        with open(os.path.join(self.home, "pc_heartbeat", "local.json"), "w") as f:
            json.dump({"epoch": back, "gaps": [{"off_since": off, "back_at": back}]}, f)

    def go(self, now, **k):
        def send(n):
            self.sent.append(n)
            return self.ok
        return R.pass_once(self.home, now, alive=lambda: self.alive, send=send, uptime=lambda: self.up, **k)


def test_running_log_is_up_and_never_lists_processes(tmp_path):
    r = Rig(tmp_path)
    r.touch("runner.log", T0 - 60)
    assert R.pass_once(r.home, T0, alive=lambda: 1 / 0, send=lambda n: 1 / 0) == "up"


def test_one_note_per_outage_then_a_new_one_for_the_next(tmp_path):
    r = Rig(tmp_path)
    r.touch("runner.log", T0)
    assert r.go(T0 + 300) == "up"
    assert r.go(T0 + 660) == "waiting"            # first sight
    assert r.go(T0 + 960) == "sent"
    assert [r.go(T0 + 960 + 300 * k) for k in range(1, 30)] == ["told"] * 29
    assert len(r.sent) == 1
    r.touch("runner.log", T0 + 20000)
    assert r.go(T0 + 20060) == "up"
    assert (r.go(T0 + 20700), r.go(T0 + 21000)) == ("waiting", "sent")
    assert len(r.sent) == 2


def test_failed_push_is_tried_again(tmp_path):
    r = Rig(tmp_path)
    r.touch("runner.log", T0)
    r.go(T0 + 660)
    r.ok = False
    assert r.go(T0 + 960) == "send failed"
    r.ok = True
    assert r.go(T0 + 1260) == "sent"
    assert r.go(T0 + 1560) == "told"


def test_nothing_is_sent_when_the_state_cannot_be_saved(tmp_path, monkeypatch):
    r = Rig(tmp_path)
    r.touch("runner.log", T0)
    r.go(T0 + 660)
    monkeypatch.setattr(PH, "_write", lambda p, d: False)
    assert [r.go(T0 + 960 + 300 * k) for k in range(5)] == ["cannot save"] * 5
    assert r.sent == []


def test_saved_before_sent_so_a_crash_while_sending_never_rings_again(tmp_path):
    r = Rig(tmp_path)
    r.touch("runner.log", T0)
    r.go(T0 + 660)
    assert R.pass_once(r.home, T0 + 960, alive=lambda: False, send=lambda n: 1 / 0, uptime=lambda: 9e5) == "error"
    assert r.go(T0 + 1260) == "told" and r.sent == []


def test_told_in_the_evening_does_not_ring_again_after_the_night(tmp_path):
    r = Rig(tmp_path)
    r.touch("runner.log", T0)
    assert (r.go(T0 + 660), r.go(T0 + 960)) == ("waiting", "sent")
    r.gap(T0 + 1000, T0 + 40000)
    assert [r.go(T0 + 40000 + 300 * k) for k in range(12)] == ["told"] * 12
    assert len(r.sent) == 1


def test_a_short_reboot_without_a_recorded_gap_waits_for_the_runner(tmp_path):
    r = Rig(tmp_path)
    r.touch("runner.log", T0)
    r.up = 60
    assert r.go(T0 + 700) == "waiting"
    r.up = 360
    assert r.go(T0 + 1000) == "waiting"
    r.up = 1300
    assert (r.go(T0 + 1940), r.go(T0 + 2240)) == ("waiting", "sent")


def test_uptime_reads_a_number_on_windows():
    assert R.uptime_sec() is None or R.uptime_sec() > 0


def test_planned_restart_is_silent(tmp_path):
    r = Rig(tmp_path)
    r.touch("runner.log", T0)
    r.touch("fleet_restart.log", T0 + 600)
    assert r.go(T0 + 660) == "waiting"
    assert r.go(T0 + 960) == "waiting"
    r.touch("runner.log", T0 + 1000)
    assert r.go(T0 + 1260) == "up"
    assert r.sent == []


def test_a_restart_that_never_comes_up_is_told(tmp_path):
    r = Rig(tmp_path)
    r.touch("runner.log", T0)
    r.touch("fleet_restart.log", T0 + 10)
    assert (r.go(T0 + 660), r.go(T0 + 960)) == ("waiting", "sent")


def test_pc_just_back_is_silent_then_told_if_the_runner_never_starts(tmp_path):
    r = Rig(tmp_path)
    r.touch("runner.log", T0)
    r.gap(T0, T0 + 40000)
    assert r.go(T0 + 40000) == "waiting"
    assert r.go(T0 + 41100) == "waiting"
    assert r.sent == []
    assert (r.go(T0 + 41400), r.go(T0 + 41700)) == ("waiting", "sent")


def test_alive_but_quiet_or_unreadable_is_not_down(tmp_path):
    r = Rig(tmp_path, alive=True)
    r.touch("runner.log", T0)
    assert (r.go(T0 + 660), r.go(T0 + 960)) == ("up", "up")
    r.alive = None
    assert (r.go(T0 + 1260), r.go(T0 + 1560)) == ("unknown", "unknown")
    assert r.sent == []


def test_dry_run_saves_and_sends_nothing(tmp_path):
    r = Rig(tmp_path)
    r.touch("runner.log", T0)
    r.go(T0 + 660)
    before = open(R._paths(r.home)["state"]).read()
    assert r.go(T0 + 960, dry_run=True) == "push"
    assert r.sent == [] and open(R._paths(r.home)["state"]).read() == before


def test_no_log_is_unknown(tmp_path):
    assert Rig(tmp_path).go(T0) == "unknown"


def test_primary_alive_reads_the_fleet_inventory(monkeypatch):
    w = [{"pid": 1, "ppid": 0, "name": "cmd.exe", "cmd": "cmd /c set EDGELOG_WORKER=2 && python -m api.runner"},
         {"pid": 2, "ppid": 1, "name": "python3.13.exe", "cmd": "python -u -m api.runner --firestore"}]
    monkeypatch.setattr(F, "live_rows", lambda timeout=None: w)
    assert R.primary_alive() is False                                     # a worker is not the main runner
    monkeypatch.setattr(F, "live_rows", lambda timeout=None: w + [{"pid": 3, "ppid": 0, "name": "python3.13.exe",
                                                      "cmd": "python -u -m api.runner --refresh-min 240"}])
    assert R.primary_alive() is True
    monkeypatch.setattr(F, "live_rows", lambda timeout=None: [])
    assert R.primary_alive() is None
    seen = []

    def slow(timeout=None):
        seen.append(timeout)
        raise subprocess.TimeoutExpired("powershell", timeout)
    monkeypatch.setattr(F, "live_rows", slow)
    assert R.primary_alive() is None and seen == [60]          # a jammed PC = cannot tell, never 'down'


def test_phone_text_passes_the_house_check():
    for n in (R.note(T0, T0 + 900), R.note(None, T0, test=True)):
        assert N.lint_simple(n) == []
    assert R.note(T0, T0 + 900)["priority"] == "high"


def test_heartbeat_task_runs_the_check_and_survives_it(monkeypatch):
    seen = []
    logged = []
    monkeypatch.setattr(TPH, "run", lambda dry_run=False: True)
    monkeypatch.setattr(TPH, "_log", logged.append)
    monkeypatch.setattr(A, "pass_once", lambda **k: seen.append(k) or "running")
    monkeypatch.setattr(R, "pass_once", lambda **k: seen.append(k) or "up")
    assert TPH.main([]) == 0 and seen == [{"dry_run": False}] * 2
    monkeypatch.setattr(R, "pass_once", lambda **k: 1 / 0)
    assert TPH.main([]) == 0 and logged == ["FAIL runner check: ZeroDivisionError"]
    assert len(seen) == 3                                      # a broken runner check does not stop the strategy check
    monkeypatch.setattr(A, "pass_once", lambda **k: 1 / 0)
    assert TPH.main([]) == 0 and logged[-1] == "FAIL strategy check: ZeroDivisionError"
