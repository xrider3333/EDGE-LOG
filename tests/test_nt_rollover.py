"""tools/nt_rollover.py -- the quarterly futures roll for the NinjaTrader paper strategies.

WHY IT EXISTS (2026-09-15). NinjaTrader's own roll dialog moved NOISE's chart to MNQ 12-26
but left ENGU-Q on NQ 09-26 three days before that contract expired, and nothing noticed.
These tests pin the parts that decide WHETHER and WHAT to roll -- the contract calendar,
the market-shut window, and the text edits -- because a wrong answer there either trades a
dead contract or restarts NinjaTrader in the middle of a session.
"""
import datetime as dt
import importlib.util
import os
import sys

import pytest

_P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "nt_rollover.py")
_spec = importlib.util.spec_from_file_location("nt_rollover", _P)
ro = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ro)

ET = ro.ET


def test_third_friday_and_roll_date():
    assert ro.third_friday(2026, 9) == dt.date(2026, 9, 18)
    assert ro.roll_date(2026, 9) == dt.date(2026, 9, 10)
    assert ro.third_friday(2026, 12) == dt.date(2026, 12, 18)
    assert ro.third_friday(2027, 3) == dt.date(2027, 3, 19)


@pytest.mark.parametrize("day,front", [
    (dt.date(2026, 9, 9), (2026, 9)),      # the day before the roll date: still September
    (dt.date(2026, 9, 10), (2026, 12)),    # roll date: December is the front month
    (dt.date(2026, 9, 15), (2026, 12)),
    (dt.date(2026, 12, 10), (2027, 3)),    # year boundary
    (dt.date(2027, 1, 5), (2027, 3)),
])
def test_front_month(day, front):
    assert ro.front_month(day) == front


def test_stale_contracts_never_roll_backward_or_touch_non_quarterly():
    txt = "NQ 09-26 (1 Minute) MNQ 12-26 ES 03-27 NQ 10-26 CL 09-26 MES 06-26"
    assert ro.stale_contracts(txt, (2026, 12)) == ["MES 06-26", "NQ 09-26"]


def test_roll_text_tags_only_inside_instrument_and_label():
    s = ("<Label>NQ 09-26</Label><Instrument>MNQ 09-26</Instrument>"
         "<Note>NQ 09-26 stays</Note><Instrument>NQ 12-26</Instrument>")
    out, n = ro.roll_text_tags(s, (2026, 12))
    assert n == 2
    assert out == ("<Label>NQ 12-26</Label><Instrument>MNQ 12-26</Instrument>"
                   "<Note>NQ 09-26 stays</Note><Instrument>NQ 12-26</Instrument>")


def test_roll_userdata_keeps_the_series_suffix():
    ud = "x&lt;InstrumentOrInstrumentList&gt;NQ 09-26 (1 Minute)&lt;/InstrumentOrInstrumentList&gt;y"
    out, n = ro.roll_userdata(ud, (2026, 12))
    assert n == 1
    assert "&lt;InstrumentOrInstrumentList&gt;NQ 12-26 (1 Minute)&lt;/" in out
    again, n2 = ro.roll_userdata(out, (2026, 12))
    assert n2 == 0 and again == out, "rolling twice must be a no-op"


@pytest.mark.parametrize("when,shut", [
    (dt.datetime(2026, 9, 15, 16, 30, tzinfo=ET), False),   # after the cash close: ETH still trades
    (dt.datetime(2026, 9, 15, 17, 10, tzinfo=ET), True),    # Tuesday daily halt
    (dt.datetime(2026, 9, 15, 17, 50, tzinfo=ET), False),   # too close to the 18:00 reopen
    (dt.datetime(2026, 9, 18, 20, 0, tzinfo=ET), True),     # Friday evening
    (dt.datetime(2026, 9, 19, 12, 0, tzinfo=ET), True),     # Saturday
    (dt.datetime(2026, 9, 20, 17, 45, tzinfo=ET), False),   # Sunday, near the open
    (dt.datetime(2026, 9, 16, 10, 0, tzinfo=ET), False),    # Wednesday session
])
def test_market_shut(when, shut):
    assert ro.market_shut(when) is shut


# -- NIGHT MODE (2026-10-07): a roll inside a clean, flat night is made offline ------------------------------
def _night(how="clean", flat=True, position=None, closed="2026-10-07T13:22:00-07:00"):
    from api import nt_night_mode as nm
    now = nm.now_local()
    st = nm.enter({}, now - dt.timedelta(hours=2), now + dt.timedelta(hours=10), "end of day", "eod",
                  how=how, flat=flat, position=position)
    st["active"]["closed_at"] = closed
    return st


def test_offline_roll_only_after_a_clean_flat_close_with_ninjatrader_still_closed():
    ok, why = ro.night_flat_offline(_night(), running=False, heartbeat_utc="2026-10-07 20:21:00")
    assert ok and "closed flat" in why
    ok, why = ro.night_flat_offline(_night(how="killed-with-position", flat=False, position=["ENGU-Q's NQ trade"]),
                                    running=False, heartbeat_utc=None)
    assert not ok and "ENGU-Q's NQ trade open" in why
    assert ro.night_flat_offline(_night(how="already-closed", flat=None), running=False)[0] is False
    assert ro.night_flat_offline(_night(), running=True)[0] is False
    # the add-on heartbeat says NinjaTrader ran after the close (the owner opened it by hand)
    ok, why = ro.night_flat_offline(_night(), running=False, heartbeat_utc="2026-10-07 23:00:00")
    assert not ok and "ran after the night-mode close" in why
    assert ro.night_flat_offline({}, running=False) == (False, "night mode is not on")


# -- rows added in the Strategies tab: their contract is only in Strategy2Instrument (2026-12-10: "ROLLED OFFLINE", nothing moved) --
def _ticks(ym):
    return int((dt.datetime(ym[0], ym[1], 1) - ro.TICKS_EPOCH).total_seconds()) * 10_000_000


@pytest.fixture
def nt_home(tmp_path, monkeypatch):
    import sqlite3
    ws, db = tmp_path / "workspaces", tmp_path / "NinjaTrader.sqlite"
    ws.mkdir()
    (ws / "_Workspaces.xml").write_text("<A><OpenWorkspace>Untitled 4</OpenWorkspace><ActiveWorkspace>Untitled</ActiveWorkspace></A>")
    (ws / "Untitled.xml").write_text("<Instrument>NQ 12-26</Instrument>")
    con = sqlite3.connect(db)
    con.executescript("CREATE TABLE MasterInstruments(Id, Name); CREATE TABLE Instruments(Id, MasterInstrument, Expiry);"
                      "CREATE TABLE Strategies(Id, Name, Userdata, IsTerminal, Workspace); CREATE TABLE Strategy2Instrument(Strategy, Instrument);")
    con.executemany("INSERT INTO MasterInstruments VALUES(?,?)", [(1, "NQ"), (2, "MNQ"), (3, "MNQ"), (4, "CL")])
    con.executemany("INSERT INTO Instruments VALUES(?,?,?)", [(10, 1, _ticks((2026, 12))), (11, 1, _ticks((2027, 3))), (20, 3, _ticks((2026, 12))),
                                                              (21, 3, _ticks((2027, 3))), (40, 4, _ticks((2026, 12)))])
    grid, chart = "<x/>", "&lt;InstrumentOrInstrumentList&gt;MNQ 12-26 (5 Minute)&lt;/InstrumentOrInstrumentList&gt;"
    rows = [(1, "EdgeLogENGUQ1m", grid, 0, "Untitled", 10), (2, "EdgeLogNOISE", grid, 0, "Untitled", 20), (3, "OnChart", chart, 0, "Untitled", 20),
            (4, "EdgeLogNOISE", grid, 0, "Untitled 4", 20), (5, "Finished", grid, 1, "Untitled", 20), (6, "Oil", grid, 0, "Untitled", 40)]
    for sid, name, ud, term, w, inst in rows:
        con.execute("INSERT INTO Strategies VALUES(?,?,?,?,?)", (sid, name, ud.encode("utf-16-le"), term, w))
        con.execute("INSERT INTO Strategy2Instrument VALUES(?,?)", (sid, inst))
    con.commit()
    con.close()
    for k, v in (("WORKSPACES", str(ws)), ("NT_DB", str(db)), ("LOG_PATH", str(tmp_path / "log"))):
        monkeypatch.setattr(ro, k, v)
    monkeypatch.setattr(ro, "bridge_up", lambda: False)
    (tmp_path / "bak").mkdir()

    def index():
        c = sqlite3.connect(db)
        try:
            return dict(c.execute("SELECT Strategy, Instrument FROM Strategy2Instrument"))
        finally:
            c.close()
    return tmp_path, index


def test_rows_of_the_strategies_tab_are_seen_rolled_and_read_back(nt_home):
    tmp, index = nt_home
    assert ro.survey((2027, 3))["rows"] == {"EdgeLogENGUQ1m": ["NQ 12-26"], "EdgeLogNOISE": ["MNQ 12-26"], "OnChart": ["MNQ 12-26"]}
    assert ro.apply_edits((2027, 3), str(tmp / "bak")) == ["OnChart", "EdgeLogENGUQ1m", "EdgeLogNOISE"]
    assert index() == {1: 11, 2: 21, 3: 21, 4: 21, 5: 20, 6: 40}      # every workspace; finished and other markets stay
    assert not any(ro.survey((2027, 3), all_rows=True).values())
    ro.apply_edits((2027, 3), str(tmp / "bak"))
    assert index()[1] == 11, "rolling twice must be a no-op"


def test_leftover_rows_of_a_closed_workspace_never_start_a_roll(nt_home):
    import sqlite3
    tmp, _ = nt_home
    ro.apply_edits((2027, 3), str(tmp / "bak"))
    con = sqlite3.connect(tmp / "NinjaTrader.sqlite")                 # row 4, workspace "Untitled 4", is back on December
    con.execute("UPDATE Strategy2Instrument SET Instrument=20 WHERE Strategy=4")
    con.commit()
    con.close()
    assert not any(ro.survey((2027, 3)).values())
    assert ro.survey((2027, 3), all_rows=True)["rows"] == {"EdgeLogNOISE": ["MNQ 12-26"]}
    (tmp / "workspaces" / "_Workspaces.xml").unlink()                 # unreadable or half written: no row counts
    assert not any(ro.survey((2027, 3)).values())


def test_a_workspace_name_with_an_ampersand(nt_home):
    tmp, _ = nt_home
    (tmp / "workspaces" / "_Workspaces.xml").write_text("<ActiveWorkspace>A &amp; B</ActiveWorkspace>")
    assert ro.active_workspace() == "A & B"


def test_a_missing_new_contract_changes_no_row(nt_home):
    tmp, index = nt_home
    before = index()
    with pytest.raises(SystemExit):
        ro.apply_edits((2027, 6), str(tmp / "bak"))
    assert index() == before


@pytest.fixture
def online(nt_home, monkeypatch):
    """main() with NinjaTrader open and flat; nothing real is stopped, started or sent."""
    tmp, index = nt_home
    notes = []
    for k, v in (("PAUSE_FILE", str(tmp / "pause")), ("BACKUP_ROOT", str(tmp / "backups"))):
        monkeypatch.setattr(ro, k, v)
    for k, v in (("open_exposure", lambda: []), ("stop_nt_cleanly", lambda: None), ("market_shut", lambda now: True),
                 ("page", lambda t, b, *a, **k: notes.append((t, b))), ("front_month", lambda *a, **k: (2027, 3))):
        monkeypatch.setattr(ro, k, v)
    monkeypatch.setattr(sys, "argv", ["nt_rollover.py", "--apply"])
    return tmp, index, notes


def test_a_bridge_that_hangs_after_the_restart_still_sends_the_note(online, monkeypatch):
    _, index, notes = online

    def hang(target):
        monkeypatch.setattr(ro, "bridge_up", lambda: True)
        monkeypatch.setattr(ro, "bridge", lambda p, **k: (_ for _ in ()).throw(TimeoutError()))
        return ["no strategies reported by the bridge"], []
    monkeypatch.setattr(ro, "relaunch_and_verify", hang)
    assert ro.main() == 1
    assert index()[1] == 11 and [t for t, _ in notes] == ["NT roll needs attention"]
    assert "could not read the contracts back (TimeoutError)" in notes[0][1]


def test_a_restart_or_a_bridge_that_hangs_never_ends_a_due_roll_without_a_note(online, monkeypatch):
    import subprocess
    _, index, notes = online

    def slow(target):
        raise subprocess.TimeoutExpired("nt_recover.ps1", 900)
    monkeypatch.setattr(ro, "relaunch_and_verify", slow)
    with pytest.raises(subprocess.TimeoutExpired):
        ro.main()
    assert index()[1] == 11 and [t for t, _ in notes] == ["NT roll needs attention"] and "TimeoutExpired" in notes[0][1]


def test_an_edit_that_fails_sends_one_note(online, monkeypatch):
    _, _, notes = online
    monkeypatch.setattr(ro, "apply_edits", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        ro.main()
    assert len(notes) == 1 and "half way" in notes[0][1]


def test_a_missing_contract_of_a_closed_workspace_stops_the_roll_before_the_charts(online):
    import sqlite3
    tmp, index, notes = online
    con = sqlite3.connect(tmp / "NinjaTrader.sqlite")                 # an ES row in a workspace nobody has open, no ES 03-27
    con.executescript("INSERT INTO MasterInstruments VALUES(5,'ES');")
    con.execute("INSERT INTO Instruments VALUES(50,5,?)", (_ticks((2026, 12)),))
    con.execute("INSERT INTO Strategies VALUES(7,'OldES',?,0,'Untitled 4')", ("<x/>".encode("utf-16-le"),))
    con.execute("INSERT INTO Strategy2Instrument VALUES(7,50)")
    con.commit()
    con.close()
    before = index()
    assert ro.main() == 4
    assert index() == before and "NQ 12-26" in (tmp / "workspaces" / "Untitled.xml").read_text()
    assert notes[0][0] == "NT roll blocked" and "ES 03-27" in notes[0][1]
