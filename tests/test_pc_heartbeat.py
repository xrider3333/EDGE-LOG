"""board 205: the PC heartbeat (api/pc_heartbeat.py, tools/pc_heartbeat.py) and the 3-line phone
format (api/ntfy_push.simple) of the PC-dependent alerts."""
import json
import os

from api import ntfy_push as N
from api import pc_heartbeat as PH

T0 = 1_764_600_000.0


def _stamp(home, epoch):
    p = PH.paths(home)["stamp"]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump({"epoch": epoch}, f)


def test_no_stamp_means_not_off(tmp_path):
    home = str(tmp_path)
    assert not PH.pc_off(home, T0)
    assert PH.skip("PICK6 signal", home=home, now=T0) is False
    assert PH.step(home, T0) == []


def test_fresh_stamp_is_on_stale_is_off(tmp_path):
    home = str(tmp_path)
    _stamp(home, T0 - 60)
    assert not PH.pc_off(home, T0)
    _stamp(home, T0 - 16 * 60)
    assert PH.pc_off(home, T0)


def test_off_then_back_is_one_note_each(tmp_path):
    home = str(tmp_path)
    _stamp(home, T0 - 3600)
    assert PH.step(home, T0) == []                     # off, but nothing skipped: silent
    assert PH.skip("PICK6 signal", affects="PICK6 skips today", home=home, now=T0)
    assert PH.skip("NQ upload", back_action="run the NQ upload on the PC", home=home, now=T0 + 60)
    assert PH.skip("NQ upload", home=home, now=T0 + 120)          # same job counted once
    notes = PH.step(home, T0 + 180)
    assert len(notes) == 1
    n = notes[0]
    assert n["priority"] == "low" and N.lint_simple(n) == [], N.lint_simple(n)
    lines = n["message"].split("\n")
    assert lines[0].startswith("PC is off since ") and lines[0].endswith(
        "2 jobs skipped: PICK6 signal, NQ upload")
    assert lines[1] == "Trading: AFFECTED - PICK6 skips today"
    assert lines[2] == "You: turn the PC on"
    assert PH.step(home, T0 + 240) == []               # still off: no second note
    _stamp(home, T0 + 300)                             # the PC is back
    back = PH.step(home, T0 + 310)
    assert len(back) == 1 and back[0]["title"] == "PC is back"
    assert back[0]["message"].split("\n")[1:] == ["Trading: OK", "You: run the NQ upload on the PC"]
    assert N.lint_simple(back[0]) == []
    assert PH.step(home, T0 + 400) == []


def test_local_gaps_cover_the_off_stretch_and_grace(tmp_path):
    path = str(tmp_path / "local.json")
    PH.record_local(T0, path)
    PH.record_local(T0 + 300, path)                    # 5 min: no gap
    PH.record_local(T0 + 300 + 3600, path)             # off for an hour
    assert PH.local_gaps(path) == [(T0 + 300, T0 + 3900)]
    cov = PH.covered_fn(path=path)
    assert cov(T0 + 1000) and cov(T0 + 3900 + 1800) and not cov(T0 + 3900 + PH.GRACE_SEC + 60)
    assert not cov(T0 + 100)
    assert PH.recently_back(T0 + 4000, path=path)
    assert not PH.recently_back(T0 + 3900 + PH.GRACE_SEC + 60, path=path)


def test_simple_format_and_lint():
    n = N.simple("PC is off", "PC is off - 3 jobs skipped", trading=None, you="nothing")
    assert n["message"] == "PC is off - 3 jobs skipped\nTrading: OK\nYou: nothing"
    assert n["priority"] == "low" and N.lint_simple(n) == []
    a = N.simple("X: CHECK NOW", "Something broke.", trading="no orders today.", you="restart it.")
    assert a["message"] == "Something broke\nTrading: AFFECTED - no orders today\nYou: restart it"
    assert a["priority"] == "high"
    bad = N.simple("Fills", "p50 230 ms latency today", you="nothing")
    assert any("p50" in p for p in N.lint_simple(bad))
    assert any("legs_off" in p for p in N.lint_simple(N.simple("x", "legs_off has DIP")))


def test_pick6_missing_signal_text_is_three_plain_lines():
    from api import eodrev_exec as E
    msg = E.missing_signal_msg("signal file missing at gate (signal_2026-12-01.json)")
    assert msg.split("\n") == ["PICK6 did not trade today - its signal file never arrived",
                               "Trading: AFFECTED - PICK6 skips today",
                               "You: check the PICK6 signal job on the box before tomorrow"]
    assert N.lint_simple({"title": "PICK6: no trade today", "message": msg, "priority": "high"}) == []


def test_pick6_missing_signal_pages_with_the_pc_off_but_not_on_a_holiday_or_half_day(tmp_path, monkeypatch):
    """board 418: the box builds the signal itself, so a missing file is a fault, PC on or off.
    No session (Thanksgiving) and a half day (the Friday after) end before the signal is read."""
    import datetime as dt
    import time
    from zoneinfo import ZoneInfo
    from api import eodrev_exec as E
    base = tmp_path / "edgelog" / "eodrev"
    base.mkdir(parents=True)
    _stamp(str(tmp_path / "edgelog"), time.time() - 3600)          # PC off
    assert PH.pc_off(str(tmp_path / "edgelog"))
    monkeypatch.setattr(E, "probe_ok", lambda p: True)
    for day, result, pages in ((dt.date(2026, 11, 26), "holiday", 0),
                               (dt.date(2026, 11, 27), "no trade", 0),
                               (dt.date(2026, 11, 30), "no trade", 1)):
        notes = []
        now = dt.datetime(day.year, day.month, day.day, 15, 30, tzinfo=ZoneInfo("America/New_York"))
        rec = E.run_day(E.paths(str(base)), now_fn=lambda: now, adapter=object(),
                        log=lambda *a: None, notify=lambda m, **k: notes.append(m), sleep=False)
        assert rec["result"] == result and len(notes) == pages, (day, rec, notes)
    assert "signal file never arrived" in notes[0]


def test_heartbeat_tool_writes_local_and_box_stamp(tmp_path, monkeypatch):
    from tools import pc_heartbeat as T
    monkeypatch.setenv("EDGELOG_HOME", str(tmp_path))
    calls = []

    class R:
        returncode = 0
        stdout = stderr = ""
    assert T.run(now=T0, ssh=lambda cmd, timeout: calls.append(cmd) or R()) is True
    assert os.path.exists(os.path.join(str(tmp_path), "pc_heartbeat", "local.json"))
    assert len(calls) == 1 and "stamp.json" in calls[0] and '"epoch": %s' % round(T0, 1) in calls[0]

    class Bad(R):
        returncode = 255
        stderr = "ssh: connect failed"
    assert T.run(now=T0 + 300, ssh=lambda cmd, timeout: Bad()) is False
    assert "FAIL" in open(os.path.join(str(tmp_path), "logs", "pc_heartbeat.log")).read()
