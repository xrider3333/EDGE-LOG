"""PC -> box hand-off of the #511 signal file, end to end: the real writer (eodrev_live signal / box),
the real pusher and the executor's own reader, with a folder standing in for the box. scp / ssh are
replaced, and PATH is emptied, so nothing can leave this machine.

The rule (2026-12-19): a SKIP that only means the PC's own price data is old or missing never
reaches the box; every other file does."""
import datetime as dt
import json
import os
import shutil
import subprocess
import types

import numpy as np
import pytest

from api import eodrev_exec as X
from api import eodrev_live as L
from api import eodrev_push as P
from api import market_calendar

DAY = dt.date(2026, 12, 16)           # a Wednesday, full session
ISO = DAY.isoformat()
NAME = "signal_%s.json" % ISO


class _DT(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 16, 15, 21, 5, tzinfo=tz)


def _panel(path, last):
    """A small synthetic live panel of 80 sessions ending on `last`."""
    days = [d for d in market_calendar.sessions_between(last - dt.timedelta(days=150), last)
            if market_calendar.session_close_et(d) == "16:00"][-80:]
    names = L.universe_for(2026)[:30] + ["SPY"]
    rng = np.random.default_rng(1)
    base = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, (len(days), len(names))), axis=0))
    f = lambda: base * (1 + rng.normal(0, 0.003, base.shape))
    mem = np.ones(base.shape, bool); mem[:, -1] = False
    np.savez(path, dates=np.array([int(d.strftime("%Y%m%d")) for d in days]), names=np.array(names),
             ps=f(), pe=f(), c10=base, dc=f(), raw=base, member=mem)


@pytest.fixture
def w(tmp_path, monkeypatch):
    """A PC folder, a box folder, and the wires between them."""
    pc, box = tmp_path / "pc", tmp_path / "box"
    pc.mkdir(); box.mkdir()
    o = types.SimpleNamespace(pc=pc, box=box, sent=[], spy=True, names=31)
    monkeypatch.setenv("EODREV_SIGNAL_DIR", str(pc))
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(L.dt, "datetime", _DT)
    thirty = L.universe_for(2026)[:30]                          # the year's list = the names of the small panel
    monkeypatch.setattr(L, "universe_for", lambda year: list(thirty))

    def run(cmd, **kw):
        if cmd[0] == "scp":
            shutil.copyfile(cmd[-2], box / cmd[-1].rsplit("/", 1)[1])
        else:
            _, _, a, b = cmd[-1].split()                       # mv -f <tmp> <name>
            os.replace(box / a.rsplit("/", 1)[1], box / b.rsplit("/", 1)[1])
            o.sent.append(b.rsplit("/", 1)[1])
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(subprocess, "run", run)

    def prices(syms, day, keys=None):
        z = np.load(o.panel)
        px = dict(zip([str(s) for s in z["names"]], (z["c10"][-1] * 1.001).tolist()))
        keep = [s for s in px if s != "SPY"][:o.names - 1] + (["SPY"] if o.spy else [])
        return {s: px[s] for s in keep}

    def spy_daily(syms, tf, start, end, **kw):                  # completed sessions start..end-1
        a, b = [dt.date.fromisoformat(x[:10]) for x in (start, end)]
        ds = market_calendar.sessions_between(a, b - dt.timedelta(days=1))
        return {"SPY": ds} if ds else {}
    monkeypatch.setattr(L, "live_prices_1520", prices)
    monkeypatch.setattr(L, "fetch_bars", spy_daily)
    monkeypatch.setattr(L, "refresh_panel", lambda p, d, today=None: _panel(p, o.box_last))

    def pc_job(last=dt.date(2026, 12, 15)):                    # what signal.cmd does
        o.panel = str(tmp_path / "pc.npz")
        _panel(o.panel, last)
        assert L.main(["signal", "--panel", o.panel, "--out-dir", str(pc), "--wait-until", ""]) == 0
        return P.main([ISO])

    def box_job(last=dt.date(2026, 12, 15)):                   # edgelog-eodrev-signal.service
        o.panel, o.box_last = str(tmp_path / "box.npz"), last
        assert L.main(["box", "--panel", o.panel, "--out-dir", str(box), "--wait-until", ""]) == 0
    o.pc_job, o.box_job = pc_job, box_job
    o.gate = lambda: X.read_signal(DAY, {"k": 3}, str(box))
    return o


STALE = dt.date(2026, 12, 11)         # the PC's real panel end on the three lost days


def test_stale_pc_panel_pushes_nothing(w, capsys):
    w.pc_job(STALE)
    assert w.sent == [] and not list(w.box.iterdir())
    out = capsys.readouterr().out
    assert "NOT HANDED OFF" in out and "stale panel: ends 20261211" in out
    kept = json.loads((w.pc / NAME.replace(".json", ".own_data_skip.json")).read_text())
    assert kept["status"] == "SKIP"                             # the record stays on the PC


def test_a_pc_panel_older_than_the_years_list_never_replaces_the_boxs_file(w, monkeypatch, capsys):
    """2027-01-04: new list on both, but the PC's panel is of 12-31 (no rebuild over the holiday)."""
    w.box_job()
    before = (w.box / NAME).read_bytes()
    old = L.universe_for(2026)
    monkeypatch.setattr(L, "universe_for", lambda year: old[:-2] + ["NEWA", "NEWB"])
    w.panel = str(w.pc / "p.npz")
    with monkeypatch.context() as m:
        m.setattr(L, "universe_for", lambda year: list(old))
        _panel(w.panel, dt.date(2026, 12, 15))
    assert L.main(["signal", "--panel", w.panel, "--out-dir", str(w.pc), "--wait-until", ""]) == 0
    assert P.main([ISO]) == 1
    assert "2 of the year's names are not in it (NEWA NEWB)" in capsys.readouterr().out
    assert (w.box / NAME).read_bytes() == before and w.gate()[0]["status"] == "OK"


def test_stale_pc_skip_never_replaces_the_boxs_good_file(w):
    """12-15, 12-16 and 12-18: box writes OK at 15:21:07, the PC's SKIP arrives at 15:21:18."""
    w.box_job()
    before = (w.box / NAME).read_bytes()
    assert w.gate()[0]["status"] == "OK"
    w.pc_job(STALE)
    assert (w.box / NAME).read_bytes() == before
    sig, why = w.gate()
    assert why is None and len(sig["long"]) == len(sig["short"]) == 3


def test_missing_pc_panel_pushes_nothing(w, tmp_path):
    with pytest.raises(FileNotFoundError):
        L.main(["signal", "--panel", str(tmp_path / "none.npz"), "--out-dir", str(w.pc), "--wait-until", ""])
    assert P.main([ISO]) == 1 and w.sent == []


def test_pc_without_prices_on_a_full_session_pushes_nothing(w):
    w.spy = False
    w.pc_job()
    assert w.sent == []


def test_panel_already_holding_today_pushes_nothing(w):
    w.pc_job(DAY)
    assert w.sent == []


def test_good_file_is_pushed(w):
    w.box_job()
    assert w.pc_job() == 0
    assert w.sent == [NAME]
    assert (w.box / NAME).read_bytes() == (w.pc / NAME).read_bytes()
    assert w.gate()[0]["status"] == "OK"


def test_too_few_names_is_a_genuine_skip_and_is_pushed(w):
    w.names = 9
    assert w.pc_job() == 0
    assert w.sent == [NAME] and w.gate()[1][0] == "skip" and "names scored" in w.gate()[1][1]


@pytest.mark.parametrize("y,m,d", [(2026, 11, 26), (2026, 11, 27)])   # Thanksgiving, half day
def test_holiday_and_half_day_skips_are_pushed(w, monkeypatch, y, m, d):
    class Day(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(y, m, d, 15, 21, 5, tzinfo=tz)
    monkeypatch.setattr(L.dt, "datetime", Day)
    monkeypatch.setitem(globals(), "ISO", "%d-%02d-%02d" % (y, m, d))
    w.spy = False
    assert w.pc_job(dt.date(2026, 11, 25)) == 0
    assert w.sent == ["signal_%s.json" % ISO]


def test_manual_skip_is_pushed_over_a_good_box_file(w):
    w.box_job()
    (w.pc / NAME).write_text(json.dumps({"date": ISO, "status": "SKIP", "reason": "manual: owner"}))
    assert P.main([ISO]) == 0
    assert w.gate()[1] == ("skip", "signal SKIP: manual: owner")


def test_pusher_itself_refuses_an_own_data_skip(w, capsys):
    """Second lock: a stale SKIP under the hand-off name (an older writer, a hand copy)."""
    w.box_job()
    (w.pc / NAME).write_text(json.dumps({"date": ISO, "status": "SKIP",
                                         "reason": "stale panel: ends 20261211, missing 2 session(s)"}))
    assert P.main([ISO]) == 3 and w.sent == []
    assert "HELD BACK" in capsys.readouterr().out
    assert w.gate()[0]["status"] == "OK"


def test_box_still_refuses_when_its_own_panel_is_stale(w):
    w.box_job(STALE)
    sig, why = w.gate()
    assert sig is None and why[0] == "skip" and "stale panel: ends 20261211" in why[1]


# ---- the box's own guard (second commit): a stale-PC SKIP that arrives anyway is ignored
PC_SKIP = {"date": ISO, "status": "SKIP", "reason": "stale panel: ends 20261211, missing 2 session(s)"}


def test_gate_uses_the_box_copy_when_a_stale_pc_skip_lands_on_top(w):
    w.box_job()
    good = json.loads((w.box / NAME).read_text())
    (w.box / NAME).write_text(json.dumps(PC_SKIP))              # an old PC pusher: mv -f
    sig, why = w.gate()
    assert why is None and sig["long"] == good["long"] and sig["short"] == good["short"]
    assert sig["box_copy_over"] == PC_SKIP["reason"]


def test_box_builds_its_own_when_a_stale_pc_skip_came_first(w):
    (w.box / NAME).write_text(json.dumps(PC_SKIP))
    w.box_job()
    assert json.loads((w.box / NAME).read_text())["status"] == "OK" and w.gate()[1] is None


def test_box_builds_its_own_when_a_stale_pc_skip_lands_during_its_refresh(w, monkeypatch):
    real = L.valid_signal_exists
    seen = []

    def check(*a, **k):                                         # lands right after the last look in cmd_box
        r = real(*a, **k)
        if not seen:
            (w.box / NAME).write_text(json.dumps(PC_SKIP))
        seen.append(r)
        return r
    monkeypatch.setattr(L, "valid_signal_exists", check)
    w.box_job()
    assert json.loads((w.box / NAME).read_text())["status"] == "OK"


def test_genuine_skip_still_beats_the_box_copy(w):
    w.box_job()
    (w.box / NAME).write_text(json.dumps({"date": ISO, "status": "SKIP", "reason": "manual: owner"}))
    assert w.gate()[1] == ("skip", "signal SKIP: manual: owner")


def test_no_usable_box_copy_means_no_trade(w):
    (w.box / NAME).write_text(json.dumps(PC_SKIP))              # the box builder never ran
    assert w.gate()[0] is None
    w.box_job(STALE)                                            # it ran, on a stale panel of its own
    (w.box / NAME).write_text(json.dumps(PC_SKIP))
    assert w.gate()[0] is None
    copy = w.box / NAME.replace(".json", ".box.json")           # a copy that is not today's
    copy.write_text(json.dumps({"date": "2026-12-15", "status": "OK"}))
    assert w.gate()[0] is None


def test_a_hung_ssh_is_retried_not_a_crash(w, monkeypatch):
    w.pc_job()
    real, n = subprocess.run, []

    def flaky(cmd, **kw):
        n.append(cmd[0])
        if len(n) == 2:
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])
        return real(cmd, **kw)
    monkeypatch.setattr(subprocess, "run", flaky)
    monkeypatch.setattr(P.time, "sleep", lambda s: None)
    w.sent.clear()
    assert P.main([ISO]) == 0 and w.sent == [NAME]
