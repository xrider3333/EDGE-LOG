import datetime as dt
from api import paper as P


class _Snap:
    def __init__(self, e): self.exists = e


class _Doc:
    def __init__(self, have, k): self.have, self.k = have, k
    def get(self): return _Snap(self.k in self.have)


class _Col:
    def __init__(self, have): self.have = have
    def document(self, k): return _Doc(self.have, k)




class DB:
    def __init__(self, have): self.have = have
    def collection(self, name):
        return _Col(self.have) if name == "paper_reports" else self
    def document(self, name): return self


def test_missing_days_are_weekdays_without_a_report(monkeypatch):
    monkeypatch.setattr(P, "PAPER_START", "2026-09-01")
    have = {"2026-11-18", "2026-11-24", "2026-11-25"}
    got = P._missing_report_days(DB(have), "u", dt.date(2026, 11, 26), days=10)
    assert [d.isoformat() for d in got] == ["2026-11-16", "2026-11-17", "2026-11-19", "2026-11-20", "2026-11-23"]


# ── board 417: a missed pass waits for the close on weekdays, the missed day first ─────────────
import pandas as pd  # noqa: E402
import pytest  # noqa: E402


@pytest.mark.parametrize("now,target,want", [
    ("2026-12-29 05:59", "2026-12-28", False),   # 03:59 Arizona: ends before the working day
    ("2026-12-29 06:00", "2026-12-28", True), ("2026-12-29 08:15", "2026-12-28", True),
    ("2026-12-29 16:09", "2026-12-28", True), ("2026-12-29 16:10", "2026-12-29", False),
    ("2026-12-27 11:00", "2026-12-25", False),   # Sunday
    ("2026-07-07 07:00", "2026-07-06", True), ("2026-07-07 06:59", "2026-07-06", False)])
def test_when_a_missed_pass_waits(now, target, want):
    assert P.missed_pass_waits(pd.Timestamp(now, tz="America/New_York"), dt.date.fromisoformat(target)) is want


def test_the_missed_day_runs_first_after_the_close(monkeypatch):
    clock, ran, state = {}, [], {"last_run_date": "2026-12-25"}
    have = {"2026-12-%02d" % d for d in range(1, 28)}
    monkeypatch.setattr(P, "_et_now", lambda: pd.Timestamp(clock["t"], tz="America/New_York"))
    monkeypatch.setattr(P, "_get_state", lambda db, uid: dict(state))
    monkeypatch.setattr(P, "_set_state", lambda db, uid, patch: state.update(patch))
    monkeypatch.setattr(P, "_pc_doc", lambda db, uid, name, day, col=None, kind="live": (_Snap(day in have), True))
    monkeypatch.setattr(P, "_run_one_uid", lambda q, uid, d, dry_run=False, as_of=False: (
        ran.append(d.isoformat() + (" cut" if as_of else "")), have.add(d.isoformat())))
    monkeypatch.setattr(P, "_gap_checked", {})
    monkeypatch.setattr(P, "_hold_said", set())
    logs = []
    monkeypatch.setattr(P, "_log", logs.append)

    class Q:
        allow, db = ["u"], DB(have)
    for t in ("08:15", "09:30", "12:00", "16:09"):
        clock["t"] = "2026-12-29 " + t
        P._run_eod_check(Q())
    assert ran == [] and sum("was missed" in s for s in logs) == 1
    for t in ("16:10", "18:30"):
        clock["t"] = "2026-12-29 " + t
        P._run_eod_check(Q())
    assert ran == ["2026-12-28 cut", "2026-12-29"] and state["last_run_date"] == "2026-12-29"


def test_a_finished_pass_is_not_called_missed(monkeypatch):
    monkeypatch.setattr(P, "_et_now", lambda: pd.Timestamp("2026-12-29 08:15", tz="America/New_York"))
    monkeypatch.setattr(P, "_get_state", lambda db, uid: {"last_run_date": "2026-12-28"})
    monkeypatch.setattr(P, "_hold_said", set())
    logs = []
    monkeypatch.setattr(P, "_log", logs.append)

    class Q:
        allow, db = ["u"], None
    assert P._run_eod_check(Q()) is None and logs == []


def test_a_day_made_up_later_sees_no_bar_after_its_own_end(monkeypatch):
    import numpy as np
    seen = {}
    idx = pd.date_range("2026-12-21 09:30", "2026-12-23 15:55", freq="5min", tz="US/Eastern")
    px = np.arange(len(idx), dtype=float)
    arrays = {"index": idx, "open": px, "high": px, "low": px, "close": px, "volume": px, "day_id": np.zeros(len(idx), int),
              "meta": {"filename": "x"}, "fingerprint": "abc", "bar_checks": {}}
    t = pd.date_range("2026-12-22 16:00", "2026-12-23 16:10", freq="10s", tz="US/Eastern")
    ticks = pd.DataFrame({"time": (t.tz_convert("UTC") - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(seconds=1),
                          "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0})
    monkeypatch.setattr(P, "find_master", lambda *a, **k: {"filename": "x"})
    monkeypatch.setattr(P, "load_master_arrays", lambda *a, **k: dict(arrays))
    monkeypatch.setattr(P, "_load_fresh_ticks", lambda inst="NQ": (ticks, "t"))
    monkeypatch.setattr(P, "_capture_tail_contract_check", lambda *a: (True, ""))
    monkeypatch.setattr(P, "run_backtest", lambda strat, arrays=None, **k: seen.update(a=arrays) or {"trades": []})
    leg = {"key": "K", "strategy": "ORB_3_0.py", "instrument": "NQ", "timeframe": "5m", "session": "eth", "params": {}, "mult": 20.0}
    r = P.run_shadow(leg, dt.date(2026, 12, 22), as_of=True)
    end = pd.Timestamp("2026-12-22 17:00", tz="US/Eastern")
    assert r["ran_ok"], r["warnings"]
    assert seen["a"]["index"][-1] <= end and r["data_fresh_thru"] == int(end.timestamp())
    assert {len(seen["a"][k]) for k in ("open", "close", "day_id", "index")} == {len(seen["a"]["index"])}
    assert seen["a"]["fingerprint"] != "abc"
    P.run_shadow(leg, dt.date(2026, 12, 22))
    assert seen["a"]["index"][-1] > end and len(arrays["open"]) == len(idx)
