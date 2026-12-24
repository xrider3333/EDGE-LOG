"""tools/nt_daily_splice.py: NinjaTrader's NQ day-session prices into the six NQ RTH no-adjust masters.

Synthetic files in a temp registry. Pins: only open / high / low / close of the day's own bars change; the SAME day must
agree (a contract switch inside the day is refused); half days, late days, missing or short files, a file held open, a
Yahoo refresh that saves over the day, one phone note per bad stretch, nothing before FIRST_DAY.
"""
import importlib.util
import io
import os
import sqlite3
import sys
import types

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("_nt_daily", os.path.join(ROOT, "tools", "nt_daily_splice.py"))
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)
S = D.S

COLS = ["id", "name", "filename", "instrument", "timeframe", "source", "rows", "date_from", "date_to", "is_master", "provenance"]
DAYS = ["2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29"]        # Wed, half day, Mon, Tue
P = ["open", "high", "low", "close"]


def at(day, hhmm):
    return int(pd.Timestamp(f"{day} {hhmm}", tz="US/Eastern").timestamp())


def minutes(days, seed=3):
    """NinjaTrader's truth, start-stamped: 09:30 to 16:00, a half day to 13:15 (the futures' own end)."""
    rows, rng, px = [], np.random.default_rng(seed), 25000.0
    for d in days:
        for t in range(at(d, "09:30"), at(d, "13:15" if d in ("2026-12-24", "2026-11-27") else "16:00"), 60):
            o = px
            px = o + int(rng.integers(-6, 7)) * 0.25
            rows.append((t, o, max(o, px) + 0.5, min(o, px) - 0.5, px, int(rng.integers(200, 2000))))
    return pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "volume"])


def yahooish(m):
    """Highs and lows right, every second close and the next open on the other side of the minute mark, other volume."""
    y = m.copy()
    y.loc[y.index[::2], "close"] = np.minimum(y["high"], y["close"] + 0.5)[::2]
    y.loc[y.index[1::2], "open"] = np.maximum(y["low"], y["open"] - 0.5)[1::2]
    y["volume"] += 3
    return y


@pytest.fixture
def world(tmp_path, monkeypatch):
    truth = minutes(DAYS)
    up, nt = tmp_path / "up", tmp_path / "nt"
    up.mkdir()
    nt.mkdir()
    db = str(tmp_path / "reg.db")
    for k, v in (("NT_OUT", str(nt)), ("LOG", str(tmp_path / "log")), ("STATE", str(tmp_path / "state.json"))):
        monkeypatch.setattr(D, k, v)
    y = yahooish(truth)
    y = y[(y["time"] < at("2026-12-24", "13:00")) | (y["time"] >= at("2026-12-28", "09:30"))]         # the masters stop at 13:00
    con = sqlite3.connect(db)
    con.execute(f"create table csv_files ({', '.join(COLS)})")
    for i, tf in enumerate(D.TFS, start=1):
        m = pd.concat([S.derive(y, tf, "rth", d) for d in DAYS], ignore_index=True)
        if tf == 60:
            m = m[m["time"] != at("2026-12-24", "12:30")]              # the live 60m file leaves the half bucket out
        m["source"] = ["existing" if t < at("2026-12-28", "00:00") else np.nan for t in m["time"]]
        fn = f"NOADJ_NQ_{tf}m_RTH.csv"
        m.to_csv(up / fn, index=False)
        con.execute(f"insert into csv_files values ({','.join('?' * len(COLS))})",
                    (i, fn, fn, "NQ", f"{tf}m", "db_noadj_rth", len(m), DAYS[0], DAYS[-1], 1, "{}"))
    con.execute(f"insert into csv_files values ({','.join('?' * len(COLS))})",
                (99, "tv", "tv.csv", "NQ", "5m", "tv", 1, DAYS[0], DAYS[-1], 1, "{}"))
    con.commit()
    con.close()
    for d in DAYS:
        put(nt, d, truth)
    w = types.SimpleNamespace(up=up, nt=nt, db=db, truth=truth)
    w.run = lambda days, commit=True, **k: D.run(days, commit, db=db, uploads=str(up), log=lambda *_: None, **{"wait": False, **k})
    w.read = lambda tf: pd.read_csv(up / f"NOADJ_NQ_{tf}m_RTH.csv")
    w.bytes = lambda: {f: (up / f).read_bytes() for f in os.listdir(up)}
    return w


def put(folder, day, truth, shift=0.0):
    """NQ_daily_<day>.csv: the session before and the day itself, stamped at the bar END."""
    a = at(DAYS[max(0, DAYS.index(day) - 1)], "09:30")
    x = truth[(truth["time"] >= a) & (truth["time"] < at(day, "16:00"))].copy()
    x["time"] += 60
    x[P] += shift
    x.to_csv(folder / f"NQ_daily_{day.replace('-', '')}.csv", index=False)


@pytest.mark.parametrize("day", ["2026-12-28", "2026-12-29"])
def test_only_the_prices_of_the_day_change(world, day):
    before = {tf: world.read(tf) for tf in D.TFS}
    written, bad, ids = world.run([day])
    assert (written, bad, ids) == ([day], {}, {1, 2, 3, 4, 5, 6})
    for tf in D.TFS:
        a, b = before[tf], world.read(tf)
        d = ((a["time"] >= at(day, "09:30")) & (a["time"] < at(day, "16:00"))).values
        assert a["time"].equals(b["time"]) and a["volume"].equals(b["volume"])
        pd.testing.assert_frame_equal(a[~d], b[~d])                    # every other day: untouched, tag included
        want = S.derive(world.truth, tf, "rth", day)
        assert np.allclose(b.loc[d, P].values, want[P].values) and (b.loc[d, "source"] == "nt_hist_splice").all()
        assert not np.allclose(a.loc[d, P].values, b.loc[d, P].values)
    con = sqlite3.connect(world.db)
    assert '"prices_only": true' in con.execute("select provenance from csv_files where id=3").fetchone()[0]
    con.close()


def test_the_day_after_a_half_day_and_the_half_day_itself(world, monkeypatch):
    monkeypatch.setattr(D, "FIRST_DAY", "2026-12-23")
    assert world.run(["2026-12-24", "2026-12-28"])[:2] == (["2026-12-24", "2026-12-28"], {})
    x = world.read(60)
    assert len(D.day_rows(x, "2026-12-24")) == 3 and D.is_nt(D.day_rows(x, "2026-12-24"))


def test_a_second_run_changes_nothing(world):
    world.run(["2026-12-28"])
    b = world.bytes()
    assert world.run(["2026-12-28"]) == ([], {}, set()) and world.bytes() == b


def test_a_dry_run_writes_nothing(world):
    b = world.bytes()
    assert world.run(["2026-12-28"], commit=False) == (["2026-12-28"], {}, set()) and world.bytes() == b


def test_a_contract_switch_inside_the_day_is_refused(world):
    """2026-12-14: our files on December to 11:31, NinjaTrader on March from the open. The day before agreed."""
    f = world.nt / "NQ_daily_20261228.csv"
    x = pd.read_csv(f)
    x.loc[(x["time"] > at("2026-12-28", "09:30")) & (x["time"] <= at("2026-12-28", "11:31")), P] += 278.75
    x.to_csv(f, index=False)
    b = world.bytes()
    written, bad, _ = world.run(["2026-12-28", "2026-12-29"])
    assert written == ["2026-12-29"] and "another contract" in bad["2026-12-28"]
    assert D.day_rows(world.read(1), "2026-12-28").equals(D.day_rows(pd.read_csv(io.BytesIO(b["NOADJ_NQ_1m_RTH.csv"])), "2026-12-28"))


def test_a_few_minutes_of_another_contract_are_enough_to_refuse(world):
    f = world.nt / "NQ_daily_20261228.csv"
    x = pd.read_csv(f)
    x.loc[x["time"].between(at("2026-12-28", "15:55"), at("2026-12-28", "16:00")), P] += 278.75
    x.to_csv(f, index=False)
    assert "278.75 points apart" in world.run(["2026-12-28"])[1]["2026-12-28"]


@pytest.mark.parametrize("cut", ["hole", "early", "gone", "empty"])
def test_a_missing_or_short_file_writes_nothing(world, cut):
    f = world.nt / "NQ_daily_20261228.csv"
    x = pd.read_csv(f)
    if cut == "gone":
        f.unlink()
    elif cut == "empty":
        f.write_text("")
    else:
        lo, hi = ("15:10", "15:12") if cut == "hole" else ("15:20", "16:00")
        x[~x["time"].between(at("2026-12-28", lo), at("2026-12-28", hi))].to_csv(f, index=False)
    b = world.bytes()
    written, bad, ids = world.run(["2026-12-28"])
    assert written == [] and list(bad) == ["2026-12-28"] and not ids and world.bytes() == b


@pytest.mark.parametrize("tf", [1, 5, 60])
def test_our_own_file_without_the_whole_day_waits(world, tf):
    p = world.up / f"NOADJ_NQ_{tf}m_RTH.csv"
    x = pd.read_csv(p)
    x[x["time"] < at("2026-12-29", "14:00")].to_csv(p, index=False)
    b = world.bytes()
    written, bad, _ = world.run(["2026-12-29"])
    assert written == [] and f"our {tf}-minute file holds" in bad["2026-12-29"] and world.bytes() == b


def test_not_six_files_writes_nothing(world):
    con = sqlite3.connect(world.db)
    con.execute("update csv_files set is_master=0 where id=6")
    con.commit()
    con.close()
    b = world.bytes()
    written, bad, _ = world.run(["2026-12-28"])
    assert written == [] and "one file each" in bad["2026-12-28"] and world.bytes() == b


def test_a_file_held_open_is_tried_again(world, monkeypatch):
    real, n = S.write_master_csv, []

    def held(df, path, **k):
        n.append(path)
        if "15m" in path and len([p for p in n if "15m" in p]) == 1:
            raise PermissionError("[WinError 5] Access is denied")
        return real(df, path, **k)
    monkeypatch.setattr(S, "write_master_csv", held)
    assert world.run(["2026-12-28"])[:2] == (["2026-12-28"], {})
    assert len(n) == 7                                                 # six files, one of them twice


def test_a_file_that_stays_held_is_named_and_the_written_ones_are_rebuilt(world, monkeypatch):
    real = S.write_master_csv
    monkeypatch.setattr(S, "write_master_csv", lambda df, path, **k: (_ for _ in ()).throw(PermissionError("held")) if "15m" in path else real(df, path, **k))
    written, bad, ids = world.run(["2026-12-28"])
    assert written == [] and "only part of the files" in bad["2026-12-28"] and "15m (PermissionError" in bad["2026-12-28"]
    assert ids == {1, 2, 3, 5, 6}


def test_a_yahoo_refresh_that_saves_over_the_day_is_found_and_written_again(world, monkeypatch):
    monkeypatch.setattr(D, "_wait_still", lambda *a, **k: None)
    old = (world.up / "NOADJ_NQ_1m_RTH.csv").read_bytes()              # the refresher read the file before us ...
    naps = []

    def sleep(s):
        naps.append(s)
        if len(naps) == 1:
            (world.up / "NOADJ_NQ_1m_RTH.csv").write_bytes(old)        # ... and saves after us
    written, bad, _ = world.run(["2026-12-28"], wait=True, sleep=sleep)
    assert written == ["2026-12-28"] and bad == {} and D.is_nt(D.day_rows(world.read(1), "2026-12-28"))


def test_it_waits_until_the_files_are_still(tmp_path):
    p = tmp_path / "a"
    p.write_text("x")
    t = {"now": os.path.getmtime(p) + 10}
    D._wait_still([str(p)], clock=lambda: t["now"], sleep=lambda s: t.__setitem__("now", t["now"] + s))
    assert D.STILL_S <= t["now"] - os.path.getmtime(p) < D.STILL_S + 60


def test_open_days():
    now = lambda s: pd.Timestamp(s, tz="US/Eastern")
    assert D.open_days(now("2026-12-28 17:05")) == ["2026-12-28"]                          # nothing before Monday, ever
    assert D.open_days(now("2026-12-28 15:00")) == []                                      # the session is not over
    assert D.open_days(now("2027-01-04 17:05")) == ["2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-04"]
    assert D.open_days(now("2026-12-28 17:05"), "2026-12-24") == []
    assert D.open_days(now("2027-01-19 17:05"))[-2:] == ["2027-01-15", "2027-01-19"]       # 18 January: stock holiday


@pytest.fixture
def notes(monkeypatch, world):
    sent = []
    monkeypatch.setattr(D.subprocess, "run", lambda *a, **k: sent.append("inbox") or types.SimpleNamespace(returncode=0))
    monkeypatch.setitem(sys.modules, "ntfy_push", types.SimpleNamespace(send=lambda m: sent.append(m), plain=lambda *a, **k: k["problem"]))
    return sent


def test_one_note_per_bad_stretch(notes, monkeypatch):
    out = {"r": ([], {"2026-12-28": "no NinjaTrader file"}, set())}
    monkeypatch.setattr(D, "open_days", lambda *a: ["2026-12-28"])
    monkeypatch.setattr(D, "run", lambda days, commit: out["r"])
    assert D.main(["--commit"]) == 1 and D.main(["--commit"]) == 1
    assert notes == ["inbox", "2026-12-28: no NinjaTrader file"]
    out["r"] = (["2026-12-28"], {}, set())
    assert D.main(["--commit"]) == 0
    out["r"] = ([], {"2026-12-28": "again"}, set())
    D.main(["--commit"])
    assert notes[-1] == "2026-12-28: again" and len(notes) == 4


def test_a_dry_run_and_a_day_without_a_session_send_nothing(notes, monkeypatch):
    monkeypatch.setattr(D, "open_days", lambda *a: ["2026-12-28"])
    monkeypatch.setattr(D, "run", lambda days, commit: ([], {"2026-12-28": "x"}, set()))
    D.main([])
    monkeypatch.setattr(D, "open_days", lambda *a: [])
    assert D.main(["--commit"]) == 0 and notes == []


def test_a_crash_is_not_silent(notes, monkeypatch):
    monkeypatch.setattr(D, "open_days", lambda *a: ["2026-12-28"])
    monkeypatch.setattr(D, "run", lambda *a: (_ for _ in ()).throw(MemoryError()))
    assert D.main(["--commit"]) == 1 and "MemoryError" in notes[-1]
