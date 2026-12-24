"""Box signal builder (api/eodrev_live.py `box`, edgelog-eodrev-signal.timer): a valid file for
today = no work; a stale panel is refreshed first; a broken file is replaced."""
import argparse
import datetime as dt
import json
import os

import numpy as np
import pytest

from api import eodrev_live as L

TODAY = dt.date(2026, 12, 2)   # a Wednesday


class _DT(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return dt.datetime(2026, 12, 2, 15, 6, tzinfo=tz)


def _ok(day):
    leg = lambda s: {"sym": s, "px": 100.0, "score": 1.0, "exch": "NASDAQ"}
    return {"date": day, "status": "OK", "k": 3, "long": [leg("A"), leg("B"), leg("C")],
            "short": [leg("D"), leg("E"), leg("F")]}


def _args(tmp_path, **kw):
    a = argparse.Namespace(panel=str(tmp_path / "p.npz"), out_dir=str(tmp_path), days_back=420,
                           day=None, wait_until="", skip_stale_check=False, replay=False)
    a.__dict__.update(kw)
    return a


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(L.dt, "datetime", _DT)
    monkeypatch.setattr(L, "refresh_panel", lambda p, d, today=None: seen.append(("refresh", p, today)))
    monkeypatch.setattr(L, "cmd_signal", lambda a: seen.append(("signal", a.force)) or 0)
    return seen


def _put(tmp_path, obj):
    (tmp_path / "signal_2026-12-02.json").write_text(obj if isinstance(obj, str) else json.dumps(obj))


def test_valid_ok_or_skip_counts_as_valid(tmp_path):
    _put(tmp_path, _ok("2026-12-02"))
    assert L.valid_signal_exists(str(tmp_path), "2026-12-02")
    _put(tmp_path, {"date": "2026-12-02", "status": "SKIP", "reason": "half day"})
    assert L.valid_signal_exists(str(tmp_path), "2026-12-02")


@pytest.mark.parametrize("bad", ["{not json", json.dumps(_ok("2026-12-01")),
                                 json.dumps({"date": "2026-12-02", "status": "OK", "long": [], "short": []})])
def test_broken_or_wrong_date_is_not_valid(tmp_path, bad):
    _put(tmp_path, bad)
    assert not L.valid_signal_exists(str(tmp_path), "2026-12-02")


def test_missing_is_not_valid(tmp_path):
    assert not L.valid_signal_exists(str(tmp_path), "2026-12-02")


def test_existing_valid_file_means_no_work(tmp_path, calls):
    _put(tmp_path, _ok("2026-12-02"))
    assert L.cmd_box(_args(tmp_path)) == 0
    assert calls == []


def test_stale_panel_is_refreshed_then_signal_written(tmp_path, calls):
    assert L.cmd_box(_args(tmp_path)) == 0
    assert calls == [("refresh", str(tmp_path / "p.npz"), dt.date(2026, 12, 1)), ("signal", False)]


def _panel_of_today(p, names):
    np.savez(p, names=np.array(names))
    t = dt.datetime(2026, 12, 2, 8, 0, tzinfo=L._ny()).timestamp()
    os.utime(p, (t, t))


def test_panel_built_today_is_not_refreshed(tmp_path, calls):
    _panel_of_today(tmp_path / "p.npz", L.universe_for(2026) + ["SPY"])
    assert L.cmd_box(_args(tmp_path)) == 0
    assert calls == [("signal", False)]


@pytest.mark.parametrize("damaged", [False, True])
def test_todays_panel_is_rebuilt_when_it_lacks_a_name_or_is_damaged(tmp_path, calls, damaged):
    p = tmp_path / "p.npz"
    _panel_of_today(p, L.universe_for(2026)[1:] + ["SPY"])
    if damaged:
        t = os.path.getmtime(p); p.write_bytes(b"x"); os.utime(p, (t, t))
    assert L.cmd_box(_args(tmp_path)) == 0
    assert calls == [("refresh", str(p), dt.date(2026, 12, 1)), ("signal", False)]


def test_broken_file_is_replaced(tmp_path, calls):
    _put(tmp_path, "{oops")
    assert L.cmd_box(_args(tmp_path)) == 0
    assert calls[-1] == ("signal", True)


def test_weekend_does_nothing(tmp_path, calls, monkeypatch):
    class Sat(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime(2026, 12, 5, 15, 6, tzinfo=tz)
    monkeypatch.setattr(L.dt, "datetime", Sat)
    assert L.cmd_box(_args(tmp_path)) == 0 and calls == []
