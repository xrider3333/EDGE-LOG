"""The list of what the watchdog may switch on (C:\\EdgeLog\\nt_roster.txt) and the tab NinjaTrader opens on (tools/nt_open_tab.py).
Board 347: the Strategies tab may stand open with every row off until the morning check is done, and ENGU-Q stays off."""
import os

import pytest

from test_nt_zone_check import Box, box, pytestmark  # noqa: F401 - the stand-in PC
from tools import nt_open_tab as T


@pytest.fixture(autouse=True)
def small_nt(request):
    """The stand-in PC says 3 GB, enough for the watchdog's recycling: here NinjaTrader is small."""
    if "box" in request.fixturenames:
        b = request.getfixturevalue("box")
        s = open(b.ps1, encoding="utf-8-sig").read()
        assert s.count("WorkingSet64 = 3GB") == 1
        with open(b.ps1, "w", encoding="utf-8-sig") as f:
            s = s.replace("WorkingSet64 = 3GB", "WorkingSet64 = 1GB")
            f.write(s.replace("function NtWindowTitles {", "function NtWindowTitles { return @((T-State).titles)", 1))


def _list(b, text):
    p = os.path.join(b.t, "nt_roster.txt")
    if text is None:
        os.remove(p)
    else:
        b._w(p, text)


OFF = "NOT on the list, left alone: EdgeLogNOISE, EdgeLogENGUQ1m"
NQ_LONG = [{"account": "Sim101", "instrument": "NQ 03-27", "side": "Long", "qty": 1, "avg_price": 28000}]


@pytest.mark.parametrize("text", ["", "# EdgeLogNOISE\n\n", "EdgeLogNOISEX\n", "EdgeLogNO"])
def test_nothing_on_the_list_starts_nt_and_switches_nothing_on(box, text):  # noqa: F811
    _list(box, text)
    rc, log, calls = box.run()
    assert rc == 0 and calls.count("LOGIN") == 1 and "strategy enable" not in calls and OFF in log
    assert ("is no strategy this script knows" in log) == text.startswith("Edge")
    rc, log, calls = box.run()                                   # the passes after it, NinjaTrader is up
    assert rc == 0 and "healthy" in log and "strategy enable" not in calls and "LOGIN" not in calls


def test_a_lost_list_switches_nothing_on_and_is_not_called_healthy(box):  # noqa: F811
    """The phone note listens to INCOMPLETE; 'healthy' or 'RECOVERED' would keep it quiet all day."""
    _list(box, None)
    for start in (1, 0):
        rc, log, calls = box.run()
        assert rc == 1 and "INCOMPLETE: still not Realtime -> EdgeLogNOISE, EdgeLogENGUQ1m" in log
        assert "healthy" not in log and "RECOVERED" not in log and calls.count("LOGIN") == start and "strategy enable" not in calls
    box.state(running=["EdgeLogNOISE", "EdgeLogENGUQ1m"])        # both run: nothing is down, nothing is touched
    rc, log, calls = box.run()
    assert rc == 0 and "healthy" in log and "KILL" not in calls and "disable" not in calls


def test_a_name_taken_off_the_list_during_the_pass_is_not_switched_on(box):  # noqa: F811
    p = open(box.ps1, encoding="utf-8-sig").read()               # the list is emptied between the start of the pass and the loop
    a = "# ── 4. enable whatever is not already Realtime"
    assert p.count(a) == 1
    with open(box.ps1, "w", encoding="utf-8-sig") as f:
        f.write(p.replace(a, "Set-Content '%s' 'EdgeLogENGUQ1m'\n%s" % (os.path.join(box.t, "nt_roster.txt"), a)))
    rc, log, calls = box.run()
    assert "enable --name EdgeLogNOISE" not in calls and "enable --name EdgeLogENGUQ1m" in calls
    assert "EdgeLogNOISE was taken off the list during this pass" in log and rc == 1 and "RECOVERED" not in log


def test_a_warning_window_is_cleared_with_an_empty_list_too(box):  # noqa: F811
    _list(box, "")
    box.state(titles=["Control Center", "Error"])
    rc, log, calls = box.run()
    assert rc == 5 and "window: Error" in log and calls.count("KILL") == 1
    box.state(running=["EdgeLogNOISE"])                          # something runs: its NinjaTrader is not restarted for a window
    rc, log, calls = box.run()
    assert rc == 0 and "KILL" not in calls


@pytest.mark.parametrize("mute", ["/strategies", "/positions"])
def test_no_answer_is_neither_nothing_runs_nor_flat(box, mute):  # noqa: F811
    _list(box, "")
    box.state(up=True, nt_started=1766300000, running=["EdgeLogNOISE"] if mute == "/strategies" else [], titles=["Warning"], mute=[mute])
    rc, log, calls = box.run()
    assert rc == 5 and "needs a person" in log and "Warning" in log and "healthy" not in log and "RECOVERED" not in log
    assert "KILL" not in calls and "LOGIN" not in calls


def test_enguqs_own_saved_trade_is_taken_back_only_when_it_is_on_the_list(box):  # noqa: F811
    """Found by the blind reader: without the saved trade on disk no test noticed a watchdog that adopts it off the list."""
    import json
    box._w(os.path.join(box.t, "enguq_state.json"),
           json.dumps({"inPos": True, "instrument": "NQ 03-27", "qty": 1, "ep": 28000, "risk": 100, "sl": 27900}))
    box.state(up=True, nt_started=1766300000, positions=NQ_LONG)
    _list(box, "EdgeLogNOISE\n")
    log, calls = box.run()[1:]
    assert "own saved trade" not in log and "enable --name EdgeLogENGUQ1m" not in calls
    box.state(up=True, nt_started=1766300000, positions=NQ_LONG, running=[])
    _list(box, "EdgeLogENGUQ1m\n")
    log, calls = box.run()[1:]
    assert "own saved trade" in log and "enable --name EdgeLogENGUQ1m" in calls


@pytest.mark.parametrize("text", ["", "EdgeLogNOISE\n"])
@pytest.mark.parametrize("mute", [["/positions"], ["/strategies", "/positions"]])
def test_no_answer_is_never_called_healthy_and_keeps_the_banner(box, mute, text):  # noqa: F811
    """Found by the blind reader: an empty list has nothing missing, so silence read as 'healthy' and took the banner away."""
    from api import nt_held_back as H
    from tools import nt_incomplete_alert as A
    _list(box, text)
    box.state(up=True, nt_started=1766300000, positions=NQ_LONG)
    said = box.run()[1].splitlines()
    assert H.build(said, NQ_LONG)
    box.state(running=["EdgeLogNOISE"] if text else [], mute=mute)
    rc, log, calls = box.run()
    assert rc in (1, 8) and "healthy" not in log and "RECOVERED" not in log and "KILL" not in calls and "LOGIN" not in calls
    assert H.build(said + log.splitlines(), None)
    if not text:
        assert rc == 1 and any(ln[21:].startswith(A._NT) for ln in log.splitlines())


def test_no_restart_for_upkeep_while_a_row_off_the_list_runs(box):  # noqa: F811
    """It would not come back: the list may not switch a running strategy off, not even like that."""
    p = open(box.ps1, encoding="utf-8-sig").read()
    with open(box.ps1, "w", encoding="utf-8-sig") as f:
        f.write(p.replace("WorkingSet64 = 1GB", "WorkingSet64 = 3GB"))
    _list(box, "")
    box.state(up=True, nt_started=1766300000, running=["EdgeLogNOISE"])
    rc, log, calls = box.run()
    assert rc == 0 and "no restart for upkeep: EdgeLogNOISE" in log and "healthy" in log and "KILL" not in calls
    _list(box, "EdgeLogNOISE\n")                                  # on the list: it comes back, so the upkeep goes on
    rc, log, calls = box.run()
    assert "recycling it before it seizes" in log and calls.count("KILL") == 1


def test_a_running_row_with_a_trade_is_left_alone_when_off_the_list(box):  # noqa: F811
    _list(box, "")
    box.state(up=True, nt_started=1766300000, running=["EdgeLogNOISE"], titles=["Error"],
              positions=[{"account": "Sim101", "instrument": "NQ 03-27", "side": "Short", "qty": 1, "avg_price": 28000}])
    calls = box.run()[2]
    assert not any(w in calls for w in ("KILL", "LOGIN", "enable", "disable", "flatten"))


def test_noise_on_the_list_starts_noise_alone_at_the_next_pass(box):  # noqa: F811
    _list(box, "")
    box.run()
    _list(box, "EdgeLogNOISE   # SAFE, MANAGER 07:02\r\n")
    rc, log, calls = box.run()
    assert rc == 0 and "RECOVERED: EdgeLogNOISE are Realtime; NOT on the list, left alone: EdgeLogENGUQ1m" in log
    assert calls.count("strategy enable") == 1 and "enable --name EdgeLogNOISE" in calls and "LOGIN" not in calls
    rc, log, calls = box.run()
    assert rc == 0 and "healthy" in log and "strategy enable" not in calls


@pytest.mark.parametrize("text", ["", "EdgeLogNOISE\n"])
def test_the_open_trade_of_a_name_off_the_list_is_said_and_not_adopted(box, text):  # noqa: F811
    """'enabling with adopt so ENGU-Q resumes' or RECOVERED would take the board's banner away (api/nt_held_back.py)."""
    from api import nt_held_back as H
    _list(box, text)
    box.state(up=True, nt_started=1766300000, positions=NQ_LONG)
    for _ in range(2):
        rc, log, calls = box.run()
        assert rc in (3, 8) and any(w in log for w in H._HOLD) and "own saved trade" not in log
        said = H.build(log.splitlines(), NQ_LONG)                # the board's banner, in the second pass too
        assert len(said) == 1 and "ENGU-Q" in said[0]["strategy"] and said[0]["qty"] == 1
        assert "enable --name EdgeLogENGUQ1m" not in calls and "KILL" not in calls


def test_the_tab_is_set_before_the_start_and_only_then(box):  # noqa: F811
    calls = box.run()[2]
    assert calls.index("nt_open_tab.py --commit") < calls.index("LOGIN")
    assert "nt_open_tab" not in box.run()[2]


GRID = "<Tab-%s>\r\n<NTGridCustomization><PropertyType>NinjaTrader.Gui.%s</PropertyType></NTGridCustomization></Tab-%s>\r\n"


def _ws(sel=0, active="Untitled", kinds=("AccountGridProperties", "OrderGridProperties", "ExecutionGridProperties", "StrategyGridProperties", "LogGridProperties")):
    return ("\ufeff<?xml version=\"1.0\"?>\r\n<NinjaTrader><ActiveWorkspace>%s</ActiveWorkspace><X><SelectedIndex>0</SelectedIndex></X>"
            "<ControlCenter><TabControl>\r\n<SelectedIndex>%d</SelectedIndex>\r\n%s</TabControl></ControlCenter></NinjaTrader>"
            % (active, sel, "".join(GRID % ("a%d" % i, k, "a%d" % i) for i, k in enumerate(kinds)))).encode("utf-8")


def test_only_the_one_number_changes():
    old = _ws()
    new, say = T.plan(old)
    i = old.index(b"<ControlCenter>")
    assert new[:i] == old[:i] and new[i:] == old[i:].replace(b"<SelectedIndex>0<", b"<SelectedIndex>3<") and "0 -> 3" in say
    assert T.plan(new)[0] is None and "already" in T.plan(new)[1]


@pytest.mark.parametrize("data", [_ws(active="Untitled 4"), _ws(kinds=("AccountGridProperties",)), b"", b"<NinjaTrader/>",
                                  _ws(kinds=("StrategyGridProperties", "StrategyGridProperties"))])
def test_anything_unusual_is_left_alone(data):
    assert T.plan(data)[0] is None


def test_writes_only_with_commit_and_nt_closed(tmp_path, monkeypatch):
    p = str(tmp_path / "_Workspaces.xml")
    open(p, "wb").write(_ws())
    running = [True]
    monkeypatch.setattr(T, "nt_running", lambda: running[0])
    assert "dry run" in T.main([], p, str(tmp_path)) and "is running" in T.main(["--commit"], p, str(tmp_path))
    assert open(p, "rb").read() == _ws()
    running[0] = False
    assert "written" in T.main(["--commit"], p, str(tmp_path)) and open(p, "rb").read() == T.plan(_ws())[0]
    keep = os.listdir(tmp_path / "nt_restore")
    assert len(keep) == 1 and open(tmp_path / "nt_restore" / keep[0], "rb").read() == _ws()
    assert sorted(os.listdir(tmp_path)) == ["_Workspaces.xml", "nt_restore"]
