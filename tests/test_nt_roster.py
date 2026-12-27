"""The list of what the watchdog may switch on (C:\\EdgeLog\\nt_roster.txt) and the tab NinjaTrader opens on (tools/nt_open_tab.py).
Board 347: the Strategies tab may stand open with every row off until the morning check is done, and ENGU-Q stays off."""
import os

import pytest

from tests.test_nt_zone_check import Box, box, pytestmark  # noqa: F401 - the stand-in PC
from tools import nt_open_tab as T


def _list(b, text):
    p = os.path.join(b.t, "nt_roster.txt")
    if text is None:
        os.remove(p)
    else:
        b._w(p, text)


@pytest.mark.parametrize("text", ["", "# EdgeLogNOISE\n\n", "EdgeLogNOISEX\n", None])
def test_nothing_on_the_list_starts_nt_and_switches_nothing_on(box, text):  # noqa: F811
    _list(box, text)
    rc, log, calls = box.run()
    assert rc == 0 and calls.count("LOGIN") == 1 and "strategy enable" not in calls
    assert "NOT on the list, left alone: EdgeLogNOISE, EdgeLogENGUQ1m" in log and ("cannot be read" in log) == (text is None)
    rc, log, calls = box.run()                                   # the passes after it, NinjaTrader is up
    assert rc == 0 and "healthy" in log and "strategy enable" not in calls and "LOGIN" not in calls


def test_noise_on_the_list_starts_noise_alone_at_the_next_pass(box):  # noqa: F811
    _list(box, "")
    box.run()
    _list(box, "EdgeLogNOISE   # SAFE, MANAGER 07:02\r\n")
    rc, log, calls = box.run()
    assert rc == 0 and "RECOVERED: EdgeLogNOISE are Realtime; NOT on the list, left alone: EdgeLogENGUQ1m" in log
    assert calls.count("strategy enable") == 1 and "enable --name EdgeLogNOISE" in calls and "LOGIN" not in calls
    rc, log, calls = box.run()
    assert rc == 0 and "healthy" in log and "strategy enable" not in calls


def test_an_open_trade_with_an_empty_list_switches_nothing_on(box):  # noqa: F811
    _list(box, "")
    box.state(up=True, nt_started=1766300000, positions=[{"account": "Sim101", "instrument": "NQ 03-27", "side": "Long", "qty": 1, "avg_price": 28000}])
    for _ in range(2):
        rc, log, calls = box.run()
        assert rc != 0 and "strategy enable" not in calls and "KILL" not in calls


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
