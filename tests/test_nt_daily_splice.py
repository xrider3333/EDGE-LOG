"""tools/nt_daily_splice.py: NinjaTrader's NQ day session into the six NQ RTH no-adjust masters.

Synthetic files in a temp registry, in the state they really have in the evening: 1m and 5m whole, 2-60m only the
morning. Pins: only the day itself changes; the SAME day must agree (a contract switch inside the day is refused); the
coarse files follow the 1m file; half days, late days, missing or short files, a file held open, a Yahoo refresh that
saves over the day; one note per day and reason; nothing before FIRST_DAY, nothing while the market is open.
"""
import importlib.util
import io
import os
import re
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

COLS = ["id", "name", "filename", "instrument", "timeframe", "session", "source", "rows", "date_from", "date_to", "is_master",
        "provenance"]
DAYS = ["2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29"]        # Wed, half day, Mon, Tue
MON, TUE = DAYS[2:]
P = ["open", "high", "low", "close"]
TFS = (1, 2, 5, 15, 30, 60)


def at(day, hhmm):
    return int(pd.Timestamp(f"{day} {hhmm}", tz="US/Eastern").timestamp())


def minutes(days, seed=3):
    """NinjaTrader's truth, start-stamped: 09:30 to 16:00, a half day to 13:15 (the futures' own end)."""
    rows, rng, px = [], np.random.default_rng(seed), 25000.0
    for d in days:
        for t in range(at(d, "09:30"), at(d, "13:15" if d == "2026-12-24" else "16:00"), 60):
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
    y = y[(y["time"] < at("2026-12-24", "13:00")) | (y["time"] >= at(MON, "09:30"))]                  # the masters stop at 13:00
    con = sqlite3.connect(db)
    con.execute(f"create table csv_files ({', '.join(COLS)})")
    for i, tf in enumerate(TFS, start=1):
        m = pd.concat([S.derive(y, tf, "rth", d) for d in DAYS], ignore_index=True)
        if tf == 60:
            m = m[m["time"] != at("2026-12-24", "12:30")]              # the live 60m file leaves the half bucket out
        if tf in D.COARSE:
            m = m[m["time"] + tf * 60 <= at(TUE, "10:50")]             # the evening pass built them before the afternoon came
        else:
            m["source"] = ["existing" if t < at(MON, "00:00") else np.nan for t in m["time"]]
        fn = f"NOADJ_NQ_{tf}m_RTH.csv"
        m.to_csv(up / fn, index=False)
        con.execute(f"insert into csv_files values ({','.join('?' * len(COLS))})",
                    (i, fn, fn, "NQ", f"{tf}m", "rth", "db_noadj_rth", len(m), DAYS[0], DAYS[-1], 1, "{}"))
    con.execute(f"insert into csv_files values ({','.join('?' * len(COLS))})",
                (99, "tv", "tv.csv", "NQ", "5m", "rth", "tv", 1, DAYS[0], DAYS[-1], 1, "{}"))
    con.commit()
    con.close()
    for d in DAYS:
        put(nt, d, truth)
    w = types.SimpleNamespace(up=up, nt=nt, db=db, truth=truth)
    w.run = lambda days, commit=True, **k: D.run(days, commit, db=db, uploads=str(up), log=lambda *_: None, **{"wait": False, **k})
    w.read = lambda tf: pd.read_csv(up / f"NOADJ_NQ_{tf}m_RTH.csv")
    w.bytes = lambda: {f: (up / f).read_bytes() for f in os.listdir(up) if f.endswith(".csv")}
    return w


def put(folder, day, truth, shift=0.0):
    """NQ_daily_<day>.csv: the session before and the day itself, stamped at the bar END."""
    a = at(DAYS[max(0, DAYS.index(day) - 1)], "09:30")
    x = truth[(truth["time"] >= a) & (truth["time"] < at(day, "16:00"))].copy()
    x["time"] += 60
    x[P] += shift
    x.to_csv(folder / f"NQ_daily_{day.replace('-', '')}.csv", index=False)


def is_truth(world, day, tf):
    want, have = S.derive(world.truth, tf, "rth", day), D.day_rows(world.read(tf), day)
    return list(have["time"]) == list(want["time"]) and np.allclose(have[D.BAR].values, want[D.BAR].values)


@pytest.mark.parametrize("day", [MON, TUE])
def test_the_day_is_whole_in_all_six_files_and_no_other_day_moves(world, day):
    before = {tf: world.read(tf) for tf in TFS}
    assert world.run([day]) == ([day], {}, {1, 2, 3, 4, 5, 6})
    for tf in TFS:
        assert is_truth(world, day, tf), tf
    for tf in D.PARENTS:
        a, b = before[tf], world.read(tf)
        d = ((a["time"] >= at(day, "09:30")) & (a["time"] < at(day, "16:00"))).values
        assert a["time"].equals(b["time"])
        pd.testing.assert_frame_equal(a[~d], b[~d])                    # every other day: untouched, tag included
        assert (b.loc[d, "source"] == "nt_hist_splice").all() and not np.allclose(a.loc[d, P].values, b.loc[d, P].values)
    for tf in D.COARSE:                                                # the other days still follow our 1-minute file
        m1 = world.read(1)
        for other in set(DAYS) - {day}:
            assert D.follows(D.day_rows(world.read(tf), other), D.day_rows(m1, other), tf, other), (tf, other)


def test_the_half_day_itself(world):
    assert world.run(["2026-12-24", MON])[:2] == (["2026-12-24", MON], {})
    x = D.day_rows(world.read(1), "2026-12-24")
    assert len(x) == 210 and D.is_nt(x) and is_truth_to(world, "2026-12-24", "13:00")


def is_truth_to(world, day, end):
    t = world.truth
    want = t[(t["time"] >= at(day, "09:30")) & (t["time"] < at(day, end))]
    return np.allclose(D.day_rows(world.read(1), day)[D.BAR].values, want[D.BAR].values)


def test_a_second_run_changes_nothing(world):
    world.run([MON, TUE])
    b = world.bytes()
    assert world.run([MON, TUE]) == ([], {}, set()) and world.bytes() == b


def test_a_dry_run_writes_nothing(world):
    b = world.bytes()
    assert world.run([MON], commit=False) == ([MON], {}, set()) and world.bytes() == b


def test_a_contract_switch_inside_the_day_is_refused(world):
    """2026-12-14: our files on December to 11:31, NinjaTrader on March from the open. The day before agreed."""
    for f, end in (("NQ_daily_20261228.csv", "11:31"), ("NQ_daily_20261229.csv", "11:31")):
        x = pd.read_csv(world.nt / f)
        x.loc[x["time"].between(at(MON, "09:31"), at(MON, end)), P] += 278.75
        x.to_csv(world.nt / f, index=False)
    b = D.day_rows(world.read(1), MON)
    written, bad, _ = world.run([MON, TUE])
    assert written == [TUE] and "another contract" in bad[MON]
    pd.testing.assert_frame_equal(D.day_rows(world.read(1), MON), b)


def test_one_wild_high_in_our_file_is_no_other_contract(world):
    """2026-11-19 12:37: Yahoo's bar after a hole, its high 62 points off, its low right."""
    p = world.up / "NOADJ_NQ_1m_RTH.csv"
    x = pd.read_csv(p)
    x.loc[x["time"] == at(MON, "12:37"), "high"] += 62
    x.to_csv(p, index=False)
    assert world.run([MON])[:2] == ([MON], {}) and all(is_truth(world, MON, tf) for tf in TFS)


def test_a_few_minutes_of_another_contract_are_enough_to_refuse(world):
    x = pd.read_csv(world.nt / "NQ_daily_20261228.csv")
    x.loc[x["time"].between(at(MON, "15:56"), at(MON, "16:00")), P] += 278.75
    x.to_csv(world.nt / "NQ_daily_20261228.csv", index=False)
    b = world.bytes()
    assert "278.75 points apart" in world.run([MON])[1][MON] and world.bytes() == b


@pytest.mark.parametrize("cut", ["hole", "early", "gone", "empty"])
def test_a_missing_or_short_file_writes_nothing(world, cut):
    f = world.nt / "NQ_daily_20261229.csv"                             # the newest: no later file holds the day
    x = pd.read_csv(f)
    if cut == "gone":
        f.unlink()
    elif cut == "empty":
        f.write_text("")
    else:
        lo, hi = ("15:10", "15:12") if cut == "hole" else ("15:20", "16:00")
        x[~x["time"].between(at(TUE, lo), at(TUE, hi))].to_csv(f, index=False)
    b = world.bytes()
    written, bad, ids = world.run([TUE])
    assert written == [] and list(bad) == [TUE] and not ids and world.bytes() == b


def test_a_day_without_its_own_file_comes_from_the_next_sessions_file(world):
    (world.nt / "NQ_daily_20261228.csv").unlink()
    assert world.run([MON])[:2] == ([MON], {}) and is_truth(world, MON, 1)


def test_minutes_yahoo_left_out_are_added(world):
    """2026-11-19: 12:29, 12:30, 12:33, 12:36 missing in our file, for good."""
    p = world.up / "NOADJ_NQ_1m_RTH.csv"
    x = pd.read_csv(p)
    x[~x["time"].isin([at(TUE, h) for h in ("12:29", "12:30", "12:33", "12:36")])].to_csv(p, index=False)
    con = sqlite3.connect(world.db)
    con.execute("update csv_files set rows=? where id=1", (len(x) - 4,))
    con.commit()
    assert world.run([TUE])[:2] == ([TUE], {}) and all(is_truth(world, TUE, tf) for tf in TFS)
    got = world.read(1)
    assert len(got) == len(x) and got["time"].is_monotonic_increasing
    assert con.execute("select rows from csv_files where id=1").fetchone()[0] == len(x)
    con.close()


@pytest.mark.parametrize("tf", [1, 5])
def test_our_own_file_without_the_end_of_the_day_waits(world, tf):
    p = world.up / f"NOADJ_NQ_{tf}m_RTH.csv"
    x = pd.read_csv(p)
    x[x["time"] < at(TUE, "15:50")].to_csv(p, index=False)
    b = world.bytes()
    written, bad, _ = world.run([TUE])
    assert written == [] and f"our {tf}-minute file holds" in bad[TUE] and world.bytes() == b


def test_not_six_files_writes_nothing(world):
    con = sqlite3.connect(world.db)
    con.execute("update csv_files set is_master=0 where id=6")
    con.commit()
    con.close()
    b = world.bytes()
    written, bad, _ = world.run([MON])
    assert written == [] and "one file each" in bad[MON] and world.bytes() == b


@pytest.mark.parametrize("err", [PermissionError("[WinError 5] Access is denied"), "shrank"])
def test_a_file_held_open_or_a_refused_write_is_tried_again(world, monkeypatch, err):
    real, n = S.write_master_csv, []
    if err == "shrank":
        import augur_engine.master_write as mw
        err = mw.MasterShrank("another program added a bar")

    def held(df, path, **k):
        n.append(os.path.basename(path))
        if n.count("NOADJ_NQ_5m_RTH.csv") == 1 and "_5m_" in path:
            raise err
        return real(df, path, **k)
    monkeypatch.setattr(S, "write_master_csv", held)
    assert world.run([MON])[:2] == ([MON], {})
    assert n == ["NOADJ_NQ_1m_RTH.csv", "NOADJ_NQ_5m_RTH.csv", "NOADJ_NQ_5m_RTH.csv"]


def test_a_file_that_stays_held_is_named_and_healed_by_the_next_run(world, monkeypatch):
    real = D.R.write_master_csv
    monkeypatch.setattr(D.R, "write_master_csv", lambda df, path, **k: (_ for _ in ()).throw(PermissionError("held")) if "15m" in path else real(df, path, **k))
    written, bad, ids = world.run([MON, TUE])
    assert written == [] and "15m" in bad[MON]                         # Monday's 15m bars were whole, but still Yahoo's
    assert "only part of the files" in bad[TUE] and "15m (PermissionError" in bad[TUE] and ids == {1, 2, 3, 4, 5, 6}
    monkeypatch.setattr(D.R, "write_master_csv", real)
    parents = {f: b for f, b in world.bytes().items() if "_1m_" in f or "_5m_" in f}
    written, bad, _ = world.run([MON, TUE])
    assert written == [MON, TUE] and bad == {} and all(is_truth(world, d, tf) for d in (MON, TUE) for tf in TFS)
    assert all(world.bytes()[f] == b for f, b in parents.items())      # the finished 1m and 5m are not written again


def test_a_yahoo_refresh_that_saves_over_the_day_is_found_and_written_again(world, monkeypatch):
    monkeypatch.setattr(D, "_wait_still", lambda *a, **k: None)
    old = (world.up / "NOADJ_NQ_1m_RTH.csv").read_bytes()              # the refresher read the file before us ...
    naps = []

    def sleep(s):
        naps.append(s)
        if len(naps) == 1:
            (world.up / "NOADJ_NQ_1m_RTH.csv").write_bytes(old)        # ... and saves after us
    assert world.run([MON], wait=True, sleep=sleep, clock=lambda: now("2026-12-28 17:05"))[:2] == ([MON], {})
    assert naps == [D.VERIFY_AFTER_S] * 2 and all(is_truth(world, MON, tf) for tf in TFS)


def test_it_waits_until_the_files_are_still(tmp_path):
    p = tmp_path / "a"
    p.write_text("x")
    t = {"now": os.path.getmtime(p) + 10}
    D._wait_still([str(p)], clock=lambda: t["now"], sleep=lambda s: t.__setitem__("now", t["now"] + s))
    assert D.STILL_S <= t["now"] - os.path.getmtime(p) < D.STILL_S + 60


def now(s):
    return pd.Timestamp(s, tz="US/Eastern")


def test_nothing_is_written_when_the_wait_runs_into_the_morning(world, monkeypatch):
    monkeypatch.setattr(D, "_wait_still", lambda *a, **k: None)
    before = world.bytes()
    with pytest.raises(D.TooLate):
        world.run([MON], wait=True, clock=lambda: now("2026-12-29 08:50"))
    assert world.bytes() == before
    assert not D.market_open(now("2026-12-29 08:44")) and D.market_open(now("2026-12-29 16:09"))
    assert not D.market_open(now("2026-12-29 16:10")) and not D.market_open(now("2026-12-26 11:00"))


@pytest.mark.parametrize("col, by", [("high", 500.0), ("low", -40.0)])
def test_a_wild_price_in_ninjatraders_file_is_refused(world, col, by):
    t = world.truth.copy()
    t.loc[t["time"] == at(MON, "12:37"), col] += by
    put(world.nt, MON, t)
    put(world.nt, TUE, t)
    before = world.bytes()
    written, bad, ids = world.run([MON])
    assert written == [] and ids == set() and "12:35 reaches" in bad[MON] and "wild price" in bad[MON]
    assert world.bytes() == before


def swing(world, by):
    """NinjaTrader's 12:36 goes `by` points up and back; Yahoo has no 12:36, and its 5m bar of 12:35 does not show it either."""
    t = world.truth
    t.loc[t["time"] == at(MON, "12:36"), "high"] += by
    put(world.nt, MON, t)
    put(world.nt, TUE, t)
    p = world.up / "NOADJ_NQ_1m_RTH.csv"
    m = pd.read_csv(p)
    m[m["time"] != at(MON, "12:36")].to_csv(p, index=False)


def test_a_move_in_minutes_yahoo_left_out_is_not_a_wild_price(world):
    """12-11 14:20: our 5m bar 38 points short, 11-19 12:30: 58."""
    swing(world, 58.0)
    assert world.run([MON])[:2] == ([MON], {}) and is_truth(world, MON, 1) and is_truth(world, MON, 5)


@pytest.mark.parametrize("no_5m_bar", [False, True])
def test_a_wild_price_in_a_minute_yahoo_left_out_is_refused(world, no_5m_bar):
    swing(world, 500.0)
    if no_5m_bar:
        p = world.up / "NOADJ_NQ_5m_RTH.csv"
        m = pd.read_csv(p)
        m[m["time"] != at(MON, "12:35")].to_csv(p, index=False)
    assert "12:35 reaches" in world.run([MON])[1][MON]


@pytest.mark.parametrize("vol", [0, -5, 5_000_000])
def test_a_wild_volume_is_refused(world, vol):
    t = world.truth
    t.loc[t["time"] >= at(MON, "09:30") if vol == 0 else t["time"] == at(MON, "12:36"), "volume"] = vol
    put(world.nt, MON, t)
    put(world.nt, TUE, t)
    assert "volume" in world.run([MON])[1][MON]


def test_due_days():
    assert D.due_days(now("2026-12-28 17:05")) == [MON]                                    # nothing before Monday, ever
    assert D.due_days(now("2026-12-28 15:00")) == []                                       # the session is not over
    assert D.due_days(now("2027-01-04 17:05")) == [MON, TUE, "2026-12-30", "2026-12-31", "2027-01-04"]
    assert D.due_days(now("2026-12-28 17:05"), "2026-12-24") == []
    assert D.due_days(now("2027-01-19 17:05"))[-2:] == ["2027-01-15", "2027-01-19"]        # 18 January: stock holiday
    assert D.CATCH_UP_DAYS < D.R.UNSETTLED_DAYS                        # the house tool only rebuilds the last ten days


@pytest.fixture
def notes(monkeypatch, world):
    """MANAGER's inbox answers `code` (an exception is raised). The phone must never be used."""
    from api import ntfy_push
    sent = types.SimpleNamespace(lines=[], code=0, yahoo=[])
    monkeypatch.setattr(D, "still_yahoo", lambda first: [d for d in sent.yahoo if d < first])

    def post(cmd, **k):
        assert cmd[2:6] == ["post", "MANAGER", "--from", "nt_daily_splice"] and len(cmd) == 7
        sent.lines.append(cmd[6])
        if isinstance(sent.code, Exception):
            raise sent.code
        return types.SimpleNamespace(returncode=sent.code)
    monkeypatch.setattr(D.subprocess, "run", post)
    monkeypatch.setattr(ntfy_push, "push_result", lambda *a, **k: pytest.fail("the owner has not allowed a phone note here"))
    return sent


def test_one_note_per_day_and_reason(notes):
    assert D.tell({MON: "our file holds 380 of 390 bars"}) and not D.tell({MON: "our file holds 385 of 390 bars"})
    assert D.tell({MON: "our file holds 385 of 390 bars", TUE: "no NinjaTrader file"})      # a second trouble is not hidden by the first
    assert D.tell({MON: "another contract", TUE: "no NinjaTrader file"})
    assert [re.search(r"2026-\d\d-\d\d", n).group() for n in notes.lines] == [MON, TUE, MON]
    D.tell({}, [TUE])                                                  # one day by hand: Monday stays told
    assert not D.tell({MON: "another contract"})
    D.tell({}, [MON])
    assert D.tell({MON: "another contract"})                           # it had worked in between


@pytest.mark.parametrize("code", [2, OSError("locked")])
def test_a_line_that_did_not_reach_the_inbox_is_sent_by_the_next_run(notes, code):
    notes.code = code
    D.tell({MON: "x"})
    notes.code = 0
    D.tell({MON: "x"})
    D.tell({MON: "x"})
    assert len(notes.lines) == 2


def test_days_older_than_a_week_that_stayed_yahoos_are_named_once(notes, monkeypatch):
    monkeypatch.setattr(D, "run", lambda days, commit: ([], {}, set()))
    notes.yahoo = [MON, TUE, "2026-12-30", "2027-01-12"]               # the task was off for two weeks
    notes.code = 1
    D.main(["--commit"], now("2027-01-12 17:05"))
    notes.code = 0
    D.main(["--commit", "--date", "2027-01-13"], now("2027-01-13 17:05"))                  # one day by hand: no such note
    assert len(notes.lines) == 1
    D.main(["--commit"], now("2027-01-13 17:05"))                      # it had not gone out
    D.main(["--commit"], now("2027-01-14 17:05"))
    assert len(notes.lines) == 2 and "3 session(s)" in notes.lines[1] and f"{MON} to 2026-12-30" in notes.lines[1]
    D.tell({"2027-01-12": "another contract"})
    D.main(["--commit"], now("2027-01-25 17:05"))                      # told while it was open: the log says it, no second note
    assert len(notes.lines) == 3 and "2027-01-12" in open(D.LOG, encoding="utf-8").read().splitlines()[-1]


def test_which_days_stayed_yahoos_is_read_from_the_file_itself(world, monkeypatch):
    first = "2027-01-04"
    assert D.still_yahoo(first, world.db, str(world.up)) == [MON, TUE, "2026-12-30", "2026-12-31"]
    world.run([MON])
    assert D.still_yahoo(first, world.db, str(world.up))[0] == TUE and D.still_yahoo(MON, world.db, str(world.up)) == []


def test_a_wait_into_the_morning_changes_nothing_that_was_told(notes, monkeypatch):
    D.tell({MON: "another contract"})
    monkeypatch.setattr(D, "run", lambda days, commit: (_ for _ in ()).throw(D.TooLate()))
    assert D.main(["--commit"], now("2026-12-29 08:20")) == 0 and D._told() and len(notes.lines) == 1


def test_main(notes, monkeypatch):
    calls = []
    monkeypatch.setattr(D, "rebuild_adjusted", lambda ids: calls.append(ids) or True)
    monkeypatch.setattr(D, "run", lambda days, commit: calls.append(days) or ([MON], {}, {1}))
    assert D.main(["--commit"], now("2026-12-28 11:00")) == 0 and calls == []              # market open: nothing
    assert D.main(["--commit"], now("2026-12-26 11:00")) == 0 and calls == []              # Saturday, nothing due
    assert D.main(["--commit"], now("2026-12-28 17:05")) == 0 and calls == [[MON], {1}] and notes.lines == []
    monkeypatch.setattr(D, "rebuild_adjusted", lambda ids: False)
    assert D.main(["--commit"], now("2026-12-28 17:05")) == 1 and "adjusted copies" in notes.lines[-1]
    monkeypatch.setattr(D, "run", lambda *a: (_ for _ in ()).throw(MemoryError()))
    assert D.main([], now("2026-12-28 17:05")) == 1 and len(notes.lines) == 1              # a dry run sends nothing
    assert D.main(["--commit"], now("2026-12-28 17:05")) == 1 and "MemoryError" in notes.lines[-1]


def test_adjusted_copies_that_failed_are_built_the_next_evening(notes, monkeypatch):
    """The six files are right by then, so nothing is written and nothing would have asked for the copies again."""
    calls, ok = [], [False]
    monkeypatch.setattr(D, "rebuild_adjusted", lambda ids: calls.append(set(ids)) or ok[0])
    monkeypatch.setattr(D, "run", lambda days, commit: ([MON], {}, {1, 5}))
    assert D.main(["--commit"], now("2026-12-28 17:05")) == 1 and "not finished" in notes.lines[-1]
    monkeypatch.setattr(D, "run", lambda days, commit: ([], {}, set()))
    assert D.main([], now("2026-12-29 17:05")) == 0 and len(calls) == 1                    # a dry run builds nothing
    ok[0] = True
    assert D.main(["--commit"], now("2026-12-29 17:05")) == 0 and calls[1:] == [{1, 5}]
    assert D.main(["--commit"], now("2026-12-30 17:05")) == 0 and len(calls) == 2          # done: not again
    monkeypatch.setattr(D, "run", lambda *a: (_ for _ in ()).throw(MemoryError()))
    assert D.main(["--commit"], now("2026-12-30 17:06")) == 1
    monkeypatch.setattr(D, "run", lambda days, commit: ([], {}, set()))
    assert D.main(["--commit"], now("2026-12-30 17:07")) == 0 and calls[-1] == {"all"}


def test_patch_keeps_every_other_byte(world):
    a = world.read(1)
    b = io.StringIO()
    D.patch(a, S.derive(world.truth, 1, "rth", MON)[["time"] + D.BAR]).to_csv(b, index=False)
    old, new = a.to_csv(index=False).splitlines(), b.getvalue().splitlines()
    off = [i for i, (x, y) in enumerate(zip(old, new)) if x != y]
    assert len(old) == len(new) and len(off) == 390 and off[-1] - off[0] == 389
