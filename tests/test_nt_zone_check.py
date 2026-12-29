"""tools/nt_recover.ps1: the time zone check (2026-12-21: NinjaTrader was started on Pacific time, NOISE traded an hour off).

Whole passes of the real script against a stand-in: every C:\\EdgeLog path, the bridge port, the login script and the
command line tools are swapped for files in a temp folder, and Get-Process / Get-WinEvent / the zone in the registry
answer from the test. Nothing here can reach NinjaTrader, an inbox or a phone."""
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PS1 = os.path.join(ROOT, "tools", "nt_recover.ps1")
AZ, PAC, DEN = "US Mountain Standard Time", "Pacific Standard Time", "Mountain Standard Time"
pytestmark = pytest.mark.skipif(os.name != "nt" or not shutil.which("powershell"), reason="Windows PowerShell only")

STUBS = r'''
$script:zi = 0
function T-State { Get-Content '@T@\state.json' -Raw | ConvertFrom-Json }
function Get-ItemProperty { [CmdletBinding()] param([Parameter(ValueFromRemainingArguments)]$rest)
  $z = @((T-State).zones); $v = $z[[math]::Min($script:zi, $z.Count - 1)]; $script:zi++
  if ($v -eq 'UNREADABLE') { throw 'access denied' }
  [pscustomobject]@{ TimeZoneKeyName = $v + "`0`0junk" } }
function Get-Process { [CmdletBinding()] param($Name, [Parameter(ValueFromRemainingArguments)]$rest)
  $t = (T-State).nt_started
  if ($t) { [pscustomobject]@{ Id = 4; WorkingSet64 = 3GB; StartTime = [DateTimeOffset]::FromUnixTimeMilliseconds([long]($t * 1000)).LocalDateTime } } }
function Stop-Process { [CmdletBinding()] param($Id, [switch]$Force) Add-Content '@T@\calls.txt' 'KILL' }
function Get-WinEvent { [CmdletBinding()] param($FilterHashtable)
  $e = (T-State).events
  if ($e -eq 'UNREADABLE') { throw 'denied' }
  $s = ([DateTimeOffset]$FilterHashtable.StartTime).ToUnixTimeSeconds()
  $hit = @(@($e) | Where-Object { $_ -and $_ -ge $s })
  if ($hit.Count -eq 0) { Write-Error -Message 'none' -ErrorId 'NoMatchingEventsFound' -ErrorAction Stop }
  $hit }
function Start-Sleep { [CmdletBinding()] param([Parameter(ValueFromRemainingArguments)]$rest) }
function Start-Process { [CmdletBinding()] param([Parameter(ValueFromRemainingArguments)]$rest) }
function Resolve-DnsName { [CmdletBinding()] param([Parameter(ValueFromRemainingArguments)]$rest) $true }
'''
# one stand-in for every python tool: writes its command line down; "enable" makes the strategy run
TOOL = r'''
import json, os, sys
T = r"@T@"
def edit(**kw):
    p = os.path.join(T, "state.json"); d = json.load(open(p, encoding="utf-8")); d.update(kw)
    json.dump(d, open(p, "w", encoding="utf-8")); return d
open(os.path.join(T, "calls.txt"), "a", encoding="utf-8").write("%s %s\n" % (os.path.basename(__file__), " ".join(sys.argv[1:])))
if "enable" in sys.argv:
    d = edit(); edit(running=d["running"] + [sys.argv[sys.argv.index("--name") + 1]])
if os.path.basename(__file__) == "chat_inbox.py" and edit().get("inbox_down"):
    print("REFUSED", file=sys.stderr); sys.exit(2)
'''
LOGIN = r'''
$s = Get-Content '@T@\state.json' -Raw | ConvertFrom-Json
Add-Content '@T@\calls.txt' 'LOGIN'
$s.up = $true; $s.nt_started = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0
[IO.File]::WriteAllText('@T@\state.json', ($s | ConvertTo-Json))
'''


class Box:
    def __init__(self, tmp):
        self.t = str(tmp)
        repo = os.path.join(self.t, "repo", "tools")
        os.makedirs(repo)
        for n in ("nt_bridge.py", "chat_inbox.py", "repair_10s_from_replay.py", "nt_open_tab.py"):
            self._w(os.path.join(repo, n), TOOL)
        self._w(os.path.join(self.t, "nt_login.ps1"), LOGIN)
        self._w(os.path.join(self.t, "nt_roster.txt"), "EdgeLogNOISE\nEdgeLogENGUQ1m\n")    # see test_nt_roster.py
        self.state(zones=[AZ], up=False, nt_started=None, events=[], running=[], positions=[], orders=[])
        me = self

        class H(http.server.BaseHTTPRequestHandler):
            def _go(self):
                s = me.state()
                if not s["up"] or self.path.split("?")[0] in s.get("mute", []):
                    self.send_response(503); self.end_headers(); return
                p = self.path.split("?")[0]
                doc = {"/strategies": {"strategies": [{"name": n, "state": "Realtime" if n in s["running"] else "Terminated",
                                                       "position": "Flat 0", "account": "Sim101", "instrument": "NQ 03-27"}
                                                      for n in ("EdgeLogNOISE", "EdgeLogENGUQ1m")]},
                       "/positions": {"positions": s["positions"]}, "/orders": s.get("orders_answer") or {"orders": s["orders"]},
                       "/connections": {"connections": [{"name": n, "status": "Connected"} for n in ("Live", "Simulation")]},
                       "/strategy/params": {"base_settings": [{"name": k, "value": v} for k, v in (
                           ("StartBehavior", "AdoptAccountPosition"), ("ConnectionLossHandling", "KeepRunning"),
                           ("DisconnectDelaySeconds", "30"))]}}.get(p, {"ok": True})
                b = json.dumps(doc).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            do_GET = do_POST = _go

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        s = open(PS1, encoding="utf-8-sig").read()
        s = s.replace("C:\\Users\\xride\\OneDrive\\Desktop\\EDGE-LOG", os.path.join(self.t, "repo")).replace("C:\\EdgeLog\\", self.t + "\\")
        s = re.sub(r"(?m)^\$py       = '.*'$", lambda m: "$py = '%s'" % sys.executable, s)
        s = s.replace("127.0.0.1:8391", "127.0.0.1:%d" % self.srv.server_port).replace("Global\\EdgeLogNtRecover", "ZoneTest%d" % self.srv.server_port)
        s = s.replace("$ErrorActionPreference = 'Stop'\n", "$ErrorActionPreference = 'Stop'\n" + STUBS.replace("@T@", self.t), 1)
        s = s.replace("$deadline4 = (Get-Date).AddMinutes(4)", "$deadline4 = (Get-Date).AddSeconds(6)")      # a red test ends soon
        assert "AddSeconds(6)" in s
        # nothing of the real PC may be left in the copy
        # (this Python itself may live there: the desktop's is C:\EdgeLog\venv, 32 cases failed on that on 2026-12-29)
        assert "C:\\EdgeLog" not in s.split("param([switch]$WhatIf)")[1].replace(sys.executable, "").replace("C:\\EdgeLog`", "") and "8391" not in s.split("param(")[1]
        self.ps1 = os.path.join(self.t, "pass.ps1")
        with open(self.ps1, "w", encoding="utf-8-sig") as f:
            f.write(s)

    def _w(self, p, text):
        with open(p, "w", encoding="utf-8") as f:
            f.write(text.replace("@T@", self.t))

    def state(self, **kw):
        p = os.path.join(self.t, "state.json")
        for _ in range(50):
            try:
                d = json.load(open(p, encoding="utf-8-sig")) if os.path.exists(p) else {}
                break
            except (ValueError, OSError):
                time.sleep(0.02)
        if kw:
            d.update(kw)
            json.dump(d, open(p, "w", encoding="utf-8"))
        return d

    def switch(self, text):
        self._w(os.path.join(self.t, "nt_zone_check.txt"), text)

    def note(self, zone, started):
        self._w(os.path.join(self.t, "nt_start_zone.json"), json.dumps({"started": started, "zone": zone}))

    def run(self):
        """-> (exit code, log lines of this pass, what was called in it)"""
        calls, log = os.path.join(self.t, "calls.txt"), os.path.join(self.t, "nt_recover.log")
        for p in (calls, log):
            if os.path.exists(p):
                os.remove(p)
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", self.ps1],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        read = lambda p: open(p, encoding="utf-8-sig").read() if os.path.exists(p) else ""
        return r.returncode, read(log) + r.stderr, read(calls)


@pytest.fixture
def box(tmp_path):
    b = Box(tmp_path)
    yield b
    b.srv.shutdown()


def _ages(b, sec):
    """The first sighting was `sec` seconds ago: the next pass."""
    p = os.path.join(b.t, "nt_zone_alert.json")
    m = json.load(open(p, encoding="utf-8-sig"))
    m["first"] -= sec
    m["last"] -= sec
    json.dump(m, open(p, "w", encoding="utf-8"))


def test_right_zone_starts_and_notes_the_zone(box):
    box.switch("HOLD")
    rc, log, calls = box.run()
    assert rc == 0 and "RECOVERED" in log and "TIME ZONE" not in log and "chat_inbox" not in calls
    assert calls.count("LOGIN") == 1 and "enable --name EdgeLogNOISE" in calls and "enable --name EdgeLogENGUQ1m" in calls
    n = json.load(open(os.path.join(box.t, "nt_start_zone.json"), encoding="utf-8-sig"))
    assert n["zone"] == AZ and abs(n["started"] - box.state()["nt_started"]) < 1.5


def test_off_means_one_line_a_note_and_everything_as_ever(box):
    """Without the switch file: 21 December goes on as it did, and MANAGER is told at once what it would have held back."""
    box.state(zones=[PAC])
    rc, log, calls = box.run()
    assert rc == 0 and "RECOVERED" in log and calls.count("LOGIN") == 1 and calls.count("strategy enable") == 2
    assert "TIME ZONE (noted only, the check is off): the PC is on 'Pacific Standard Time'" in log
    assert calls.count("chat_inbox.py post --from NT-CONNPOLL MANAGER") == 1 and "Noted only" in calls
    assert "THEN close NinjaTrader once" in calls                            # the clock alone does not cure the running one
    box.switch("NO HOLD please")                                             # only the first word counts
    box.state(up=False, running=[])
    assert box.run()[0] == 0
    box.switch("HOLD")                                                       # held from now on: the last word must not be "started as ever"
    box.state(up=False, running=[], nt_started=None)
    rc, log, calls = box.run()
    _ages(box, 180)
    assert rc == 9 and "NOT started" in calls + box.run()[2]


def test_hold_with_a_hung_nt_does_not_say_closed_or_without_a_stop(box):
    """It runs but does not answer: left alone, and nobody says its stop is gone."""
    box.switch("HOLD")
    assert box.run()[0] == 0
    trade = [{"account": "Sim101", "instrument": "MNQ 03-27", "side": "Long", "qty": 1, "avg_price": 28000}]
    box._w(os.path.join(box.t, "nt_last_positions.json"), json.dumps({"saved": 1766300000, "positions": trade}))
    box.state(up=False, zones=[PAC])
    rc, log, calls = box.run()
    _ages(box, 180)
    calls += box.run()[2]
    assert rc == 9 and "runs but does not answer" in calls and "NOT started" not in calls
    assert "orders cannot be read" in calls and "WITHOUT A STOP" not in calls and "KILL" not in calls


@pytest.mark.parametrize("zone", [PAC, DEN, "UNREADABLE"])
def test_wrong_zone_starts_nothing_and_tells_once(box, zone):
    box.switch("HOLD\n")
    box.state(zones=[zone])
    rc, log, calls = box.run()
    assert rc == 9 and "not starting NinjaTrader" in log and calls == ""      # Windows may be in the middle of a change: no note yet
    _ages(box, 180)
    rc, log, calls = box.run()
    assert rc == 9 and "LOGIN" not in calls and calls.count("chat_inbox.py post") == 1 and "NOT started" in calls
    _ages(box, 180)
    assert box.run()[2] == ""                                                # told: once a day
    if zone == PAC:                                                          # right again: the pass after it starts as always
        box.state(zones=[AZ])
        rc, log, calls = box.run()
        assert rc == 0 and "RECOVERED" in log and calls.count("strategy enable") == 2


def test_an_open_trade_without_a_stop_is_told_at_once(box):
    box.switch("HOLD")
    box.state(zones=[PAC])
    pos = [{"account": "Sim101", "instrument": "NQ 03-27", "side": "Long", "qty": 1, "avg_price": 27950.25},
           {"account": "1810769", "instrument": "NQ 03-27", "side": "Long", "qty": 7, "avg_price": 1.0}]
    box._w(os.path.join(box.t, "nt_last_positions.json"), json.dumps({"saved": 1.0, "positions": pos}))
    rc, log, calls = box.run()
    assert rc == 9 and "OPEN TRADE: Long 1 NQ 03-27 @ 27950.25 (last seen" in calls and "WITHOUT A STOP" in calls and "Long 7" not in calls
    assert "LOGIN" not in calls and "ntfy" not in calls                       # no phone before the owner's yes
    box.state(inbox_down=True)
    os.remove(os.path.join(box.t, "nt_zone_alert.json"))
    assert "did not go out" in box.run()[1]
    box.state(inbox_down=False)
    assert "WITHOUT A STOP" in box.run()[2]                        # refused once, tried again


def test_21_december_zone_right_again_but_ninjatrader_started_wrong(box):
    """13:37 Pacific, 13:38 started, 14:41 Arizona again: the PC looks right, NinjaTrader is not."""
    t = time.time() - 4000
    box.switch("HOLD")
    box.state(up=True, nt_started=t, events=[t - 55, t + 3800])
    rc, log, calls = box.run()                                              # nobody noted that start: the Windows log says it
    assert rc == 9 and "changed after NinjaTrader's start" in log and "strategy enable" not in calls and "KILL" not in calls
    box.note(PAC, t)
    _ages(box, 180)
    rc, log, calls = box.run()
    assert rc == 9 and "was started in the zone 'Pacific Standard Time'" in log and "close NinjaTrader once" in calls and "nobody else does it" in calls
    box.state(zones=[PAC])                                                  # another problem the same day: told too, and at once
    assert "set the PC to Arizona time" in box.run()[2]
    box.state(zones=[AZ])
    assert box.run()[2].count("chat_inbox") == 0                            # both told: quiet
    box.note(AZ, t)                                                         # noted as right: a change after it does not matter
    rc, log, calls = box.run()
    assert rc == 0 and calls.count("strategy enable") == 2


def test_a_start_nobody_noted(box):
    t = time.time() - 4000
    box.switch("HOLD")
    box.note(PAC, t - 90000)                                                # yesterday's start says nothing about today's
    box.state(up=True, nt_started=t, events=[t - 90000])
    assert box.run()[0] == 0
    box.state(running=[], events="UNREADABLE")
    rc, log, calls = box.run()
    assert rc == 9 and "Windows log cannot be read" in log and "strategy enable" not in calls


def test_the_zone_goes_over_during_the_pass(box):
    """12-21: six seconds after the PC woke. Right at the first look, wrong right before the start."""
    box.switch("HOLD")
    box.state(zones=[AZ, PAC])
    rc, log, calls = box.run()
    assert rc == 9 and "LOGIN" not in calls
    box.state(zones=[AZ, AZ, AZ, PAC])                                      # wrong when the login is through: not known which one it took
    rc, log, calls = box.run()
    assert rc == 9 and calls.count("LOGIN") == 1 and "strategy enable" not in calls
    assert "changed during the start" in open(os.path.join(box.t, "nt_start_zone.json"), encoding="utf-8-sig").read()


def test_running_strategies_are_left_alone_and_not_restarted_into_a_wrong_zone(box):
    box.switch("HOLD")
    box.state(up=True, nt_started=time.time() - 4000, running=["EdgeLogNOISE", "EdgeLogENGUQ1m"], zones=[PAC])
    rc, log, calls = box.run()                                              # 3 GB and flat: any other day it is recycled
    assert rc == 0 and "healthy" in log and "left running" in log and "KILL" not in calls and "chat_inbox" not in calls
    box.state(zones=[AZ])
    rc, log, calls = box.run()
    assert "recycled" in log and "KILL" in calls


def test_an_order_list_marked_partial_is_no_proof_and_does_not_use_up_the_real_note(box):
    """HOLD, NinjaTrader up on the right zone, the PC goes over: first nobody can judge the stop, then it is really gone."""
    box.switch("HOLD")
    assert box.run()[0] == 0
    trade = [{"account": "Sim101", "instrument": "MNQ 03-27", "side": "Long", "qty": 1, "avg_price": 28000}]
    box.state(zones=[PAC], running=[], positions=trade, orders_answer={"orders": [], "partial": True, "errors": 1})
    calls = box.run()[2]
    assert "orders cannot be read" in calls and "WITHOUT A STOP" not in calls and "THEN close" not in calls
    box.state(orders_answer=None)
    assert "WITHOUT A STOP" in box.run()[2]
    assert "chat_inbox" not in box.run()[2]                                  # and then it is told


def test_off_and_only_the_pc_went_over_does_not_send_anyone_to_close_nt(box):
    assert box.run()[0] == 0                                                 # started on Arizona time
    box.state(zones=[PAC], running=[])
    calls = box.run()[2]
    assert "Noted only" in calls and "started in the right zone, leave it open" in calls and "THEN close" not in calls
