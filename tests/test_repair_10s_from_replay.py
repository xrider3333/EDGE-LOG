"""tools/repair_10s_from_replay.py - merging a Tick Replay sidecar into the 10s capture file.

Everything runs on synthetic CSVs under tmp_path; nothing under C:\\EdgeLog is read or written.
"""
import os
import random
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import repair_10s_from_replay as R  # noqa: E402

HEADER = "time,open,high,low,close,volume,delta,buy_vol,sell_vol,tick_count,rt\n"
T0 = 1_790_900_000          # a multiple of 10


def _row(i, vol=20, delta=0, buy=0, sell=0, ticks=0, rt=3, close=100.5):
    return f"{T0 + 10 * i},100,101,99,{close},{vol},{delta},{buy},{sell},{ticks},{rt}\n"


def _bar(dt_, *f):
    return str(T0 + dt_) + "," + ",".join(str(x) for x in f) + chr(10)


def _write(path, rows, header=HEADER, eol="\n"):
    data = header + "".join(rows)
    if eol != "\n":
        data = data.replace("\n", eol)
    with open(path, "wb") as fh:
        fh.write(data.encode())
    return path


def _lines(path):
    with open(path, "rb") as fh:
        return fh.read().decode().replace("\r\n", "\n").split("\n")[1:-1]


@pytest.fixture
def paths(tmp_path, monkeypatch):
    # the tool's production default must never be where a test points
    monkeypatch.setattr(R, "DEFAULT_OHLC_DIR", str(tmp_path / "ohlc"))
    # nor may a refusal reach the real inbox
    monkeypatch.setattr(R.subprocess, "run", lambda *a, **k: type("P", (), {"returncode": 0}))
    d = tmp_path / "ohlc"
    (d / "replay").mkdir(parents=True)
    monkeypatch.setattr(R, "_hook_before_final_check", None)
    monkeypatch.setattr(R, "_hook_before_replace", None)
    return d / "NQ_10s.csv", d / "replay" / "NQ_10s_replay.csv", d / "_backups"


@pytest.fixture
def every_hour_right(monkeypatch):
    """For the tests of how a row goes in: files of a handful of rows, too few to judge an hour by."""
    monkeypatch.setattr(R, "HOUR_MIN_BARS", 1)
    monkeypatch.setattr(R, "HOUR_MIN_SHARE", 0)


def _run(master, side, backups, **kw):
    s, bad = R.read_sidecar(str(side))
    return R.update_file(str(master), s, str(backups), sleep=lambda *_: None, **kw)


def _counted_twice(i, rt, vol=20, flow=40):
    return _row(i, vol=vol, delta=0, buy=flow // 2, sell=flow - flow // 2, ticks=30, rt=rt)


def test_a_row_counted_twice_gets_ninjatraders_own_count(paths, monkeypatch):
    """The recorder's backup line reports every trade twice (since 1 October 2026)."""
    monkeypatch.setattr(R, "ADDS_UP_SINCE", T0 + 10)
    master, side, backups = paths
    keep = [_counted_twice(0, 1),                               # older than the start: the owner has not said yes to the past
            _counted_twice(1, 4),                               # came from NinjaTrader's trades already
            _row(2, delta=0, buy=10, sell=10, ticks=9, rt=1),   # adds up
            _counted_twice(3, 1, vol=200, flow=203),            # within 2 %
            _counted_twice(4, 1, flow=22)]                      # off by 2; the replay is off by 9
    cut = _counted_twice(8, 1)                                  # the replay ends inside this bar: 13 of 20
    _write(master, keep + [_counted_twice(5, 1), _counted_twice(6, 2, flow=13), _counted_twice(7, 0), cut])
    good = [_row(i, delta=6, buy=13, sell=7, ticks=21, rt=4) for i in range(4)]
    _write(side, good + [_row(4, delta=3, buy=7, sell=4, ticks=5, rt=4)]
           + [_row(i, vol=999, delta=6, buy=13, sell=7, ticks=21, rt=4) for i in (5, 6, 7)]
           + [_row(8, vol=13, delta=1, buy=7, sell=6, ticks=9, rt=4)])
    st = _run(master, side, backups)
    got = _lines(master)
    assert got[:5] == [x.strip() for x in keep]
    assert got[8] == cut.strip()
    assert got[5:8] == [f"{T0 + 10 * i},100,101,99,100.5,20,6,13,7,21,4" for i in (5, 6, 7)]      # price and volume stay ours
    assert st["repaired"] == st["recounted"] == 3 and "3 of them had" in R.summarize("NQ", st, 0, False, str(side))
    assert _run(master, side, backups)["repaired"] == 0


def test_repairs_rt3_and_zero_flow_and_leaves_rt0_1_2_alone(paths):
    master, side, backups = paths
    keep0 = _row(0, delta=4, buy=12, sell=8, ticks=15, rt=0)
    keep1 = _row(1, delta=-6, buy=7, sell=13, ticks=20, rt=1)
    keep2 = _row(2, delta=2, buy=11, sell=9, ticks=18, rt=2)
    _write(master, [keep0, keep1, keep2,
                    _row(3, rt=3),                       # no ticks, live
                    _row(4, rt=0),                       # history pass with Tick Replay off: zero flow
                    _row(5, rt=1)])                      # a flagged-live row that really carries zero flow
    # the sidecar disagrees with rows 0-2 on purpose: they must not move
    _write(side, [_row(0, delta=99, buy=99, sell=0, ticks=9, rt=4), _row(1, delta=99, buy=99, sell=0, ticks=9, rt=4),
                  _row(2, delta=99, buy=99, sell=0, ticks=9, rt=4),
                  _row(3, delta=6, buy=13, sell=7, ticks=21, rt=4),
                  _row(4, delta=-2, buy=9, sell=11, ticks=14, rt=4),
                  _row(5, delta=0, buy=10, sell=10, ticks=12, rt=4)])
    st = _run(master, side, backups)
    got = _lines(master)
    assert got[:3] == [keep0.strip(), keep1.strip(), keep2.strip()]
    assert got[3] == f"{T0 + 30},100,101,99,100.5,20,6,13,7,21,4"
    assert got[4] == f"{T0 + 40},100,101,99,100.5,20,-2,9,11,14,4"
    assert got[5].endswith(",0,10,10,12,4")
    assert st["repaired"] == 3 and st["skip_has_flow"] == 3 and st["wrote"]


def test_ohlcv_replaced_only_when_master_volume_is_zero(paths):
    master, side, backups = paths
    _write(master, [_bar(0, 1, 2, 0.5, 10.5, 0, 0, 0, 0, 0, 3), _bar(10, 100, 101, 99, 100.5, 20, 0, 0, 0, 0, 3)])
    _write(side, [_bar(0, 10, 11, 9, 10.5, 8, 2, 5, 3, 6, 4), _bar(10, 100, 101.5, 98, 100.5, 25, 1, 13, 12, 9, 4)])
    _run(master, side, backups)
    got = _lines(master)
    assert got[0] == f"{T0},10,11,9,10.5,8,2,5,3,6,4"            # empty master bar: replayed bar taken whole
    assert got[1] == f"{T0 + 10},100,101,99,100.5,20,1,13,12,9,4"  # real volume: master OHLCV kept, flow replaced


def test_price_mismatch_is_skipped(paths):
    master, side, backups = paths
    _write(master, [_row(0, rt=3, close=100.5)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4, close=180.5)])      # another contract
    st = _run(master, side, backups)
    assert st["skip_price"] == 1 and st["repaired"] == 0 and not st["wrote"]
    assert _lines(master) == [_row(0, rt=3).strip()]


def test_sidecar_bar_without_ticks_repairs_nothing(paths):
    master, side, backups = paths
    _write(master, [_row(0, rt=3)])
    _write(side, [_row(0, rt=4)])
    st = _run(master, side, backups)
    assert st["skip_no_ticks"] == 1 and not st["wrote"]
    assert not backups.exists()                                    # no change -> no backup either


@pytest.mark.usefixtures("every_hour_right")
def test_inserts_missing_bars_in_time_order(paths):
    master, side, backups = paths
    a, d = _row(0, delta=1, buy=3, sell=2, ticks=4, rt=1), _row(3, delta=1, buy=3, sell=2, ticks=4, rt=1)
    _write(master, [a, d])
    _write(side, [_row(0, delta=1, buy=3, sell=2, ticks=4, rt=4),                 # a bar we have
                  _row(1, delta=2, buy=8, sell=6, ticks=9, rt=4),                 # traded, has ticks
                  _row(2, delta=0, rt=4),                                         # traded, replay saw no tick
                  f"{T0 + 25},100,101,99,100.5,0,0,0,0,0,4\n",                    # zero volume: a real zero
                  _row(4, delta=-1, buy=4, sell=5, ticks=6, rt=4)])               # after the master's last bar
    st = _run(master, side, backups)
    got = _lines(master)
    assert [int(x.split(",")[0]) for x in got] == [T0, T0 + 10, T0 + 20, T0 + 25, T0 + 30, T0 + 40]
    assert got[1].endswith(",2,8,6,9,4")
    assert got[2].endswith(",0,0,0,0,3")            # unknown flow stays flagged rt=3
    assert got[3].endswith(",0,0,0,0,4")
    assert got[0] == a.strip() and got[4] == d.strip()
    assert st["inserted"] == 4 and st["inserted_unknown_flow"] == 1


def test_never_deletes_and_keeps_malformed_lines(paths):
    master, side, backups = paths
    _write(master, [_row(0, rt=3), "garbage,line\n", _row(1, delta=1, buy=3, sell=2, ticks=4, rt=1)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4)])
    before = _lines(master)
    _run(master, side, backups)
    after = _lines(master)
    assert len(after) == len(before)
    assert "garbage,line" in after and after[2] == before[2]


@pytest.mark.usefixtures("every_hour_right")
def test_idempotent_second_run_changes_nothing(paths):
    master, side, backups = paths
    _write(master, [_row(0, rt=3), _row(2, rt=1, delta=1, buy=3, sell=2, ticks=4)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4), _row(1, delta=2, buy=8, sell=6, ticks=9, rt=4)])
    st1 = _run(master, side, backups)
    snap = master.read_bytes()
    st2 = _run(master, side, backups)
    assert st1["wrote"] and st1["repaired"] == 1 and st1["inserted"] == 1
    assert not st2["wrote"] and st2["repaired"] == 0 and st2["inserted"] == 0
    assert master.read_bytes() == snap


@pytest.mark.usefixtures("every_hour_right")
def test_dry_run_writes_nothing(paths):
    master, side, backups = paths
    _write(master, [_row(0, rt=3)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4), _row(1, delta=1, buy=2, sell=1, ticks=3, rt=4)])
    snap = master.read_bytes()
    st = _run(master, side, backups, dry_run=True)
    assert st["repaired"] == 1 and st["inserted"] == 1 and not st["wrote"]
    assert master.read_bytes() == snap and not backups.exists()
    assert not os.path.exists(str(master) + ".repair.tmp")


def test_backup_is_a_dated_copy_of_the_original(paths):
    master, side, backups = paths
    _write(master, [_row(0, rt=3)])
    orig = master.read_bytes()
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4)])
    st = _run(master, side, backups)
    assert os.path.basename(st["backup"]).startswith("NQ_10s.csv.pre-repair-")
    assert open(st["backup"], "rb").read() == orig


@pytest.mark.usefixtures("every_hour_right")
def test_crlf_master_keeps_crlf(paths):
    master, side, backups = paths
    _write(master, [_row(0, rt=3)], eol="\r\n")
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4), _row(1, delta=1, buy=2, sell=1, ticks=3, rt=4)])
    _run(master, side, backups)
    raw = master.read_bytes()
    assert raw.count(b"\r\n") == 3 and raw.count(b"\n") == 3


def test_refuses_when_the_result_would_have_fewer_rows(paths, monkeypatch):
    master, side, backups = paths
    _write(master, [_row(0, rt=3), _row(1, rt=1, delta=1, buy=3, sell=2, ticks=4)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4)])
    snap = master.read_bytes()
    real = R.merge_bytes

    def lossy(raw, *a, **k):
        new, st = real(raw, *a, **k)
        return new.rsplit(b"\n", 2)[0] + b"\n", st            # drop the last row
    monkeypatch.setattr(R, "merge_bytes", lossy)
    with pytest.raises(R.Refused):
        _run(master, side, backups)
    assert master.read_bytes() == snap
    assert not os.path.exists(str(master) + ".repair.tmp")


@pytest.mark.usefixtures("every_hour_right")
def test_refuses_unsorted_master_and_runaway_insert(paths):
    master, side, backups = paths
    _write(master, [_row(2, rt=1, delta=1, buy=3, sell=2, ticks=4), _row(1, rt=1, delta=1, buy=3, sell=2, ticks=4)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4)])
    with pytest.raises(R.Refused):
        _run(master, side, backups)
    _write(master, [_row(0, rt=1, delta=1, buy=3, sell=2, ticks=4)])
    _write(side, [_row(i, delta=6, buy=13, sell=7, ticks=21, rt=4) for i in range(6)])
    with pytest.raises(R.Refused):
        _run(master, side, backups, max_insert=3)


def test_row_appended_mid_merge_is_carried_over(paths, monkeypatch):
    master, side, backups = paths
    _write(master, [_row(0, rt=3)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4)])
    late = _row(5, delta=1, buy=3, sell=2, ticks=4, rt=1)
    fired = []

    def append_once(path):
        if not fired:
            fired.append(1)
            with open(path, "ab") as fh:
                fh.write(late.encode())
    monkeypatch.setattr(R, "_hook_before_final_check", append_once)
    st = _run(master, side, backups)
    got = _lines(master)
    assert got[0].endswith(",6,13,7,21,4") and got[-1] == late.strip() and len(got) == 2
    assert st["wrote"]


def test_row_appended_after_the_last_check_is_healed(paths, monkeypatch):
    """The residual window: an append lands between the final check and os.replace."""
    if not hasattr(os, "link"):
        pytest.skip("no hard links")
    master, side, backups = paths
    _write(master, [_row(0, rt=3)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4)])
    lost = _row(5, delta=1, buy=3, sell=2, ticks=4, rt=1)
    newer = _row(6, delta=2, buy=4, sell=2, ticks=5, rt=1)
    fired = []

    def append_late(path):
        if not fired:
            fired.append(1)
            with open(path, "ab") as fh:
                fh.write(lost.encode())
    monkeypatch.setattr(R, "_hook_before_replace", append_late)
    st = _run(master, side, backups)
    # the indicator keeps appending to the NEW file afterwards
    with open(master, "ab") as fh:
        fh.write(newer.encode())
    got = _lines(master)
    assert got[0].endswith(",6,13,7,21,4")
    assert lost.strip() in got and newer.strip() in got
    assert [int(x.split(",")[0]) for x in got] == sorted(int(x.split(",")[0]) for x in got)
    assert st["healed"] == 1 and st.get("healed_ok")
    assert not os.path.exists(str(master) + ".premerge")


def test_a_locked_replace_waits_and_retries(paths, monkeypatch):
    master, side, backups = paths
    _write(master, [_row(0, rt=3)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4)])
    real = os.replace
    calls = []

    def flaky(src, dst):
        calls.append(1)
        if len(calls) == 1:
            raise PermissionError("sharing violation")
        return real(src, dst)
    monkeypatch.setattr(R.os, "replace", flaky)
    st = _run(master, side, backups)
    assert st["wrote"] and len(calls) == 2 and _lines(master)[0].endswith(",6,13,7,21,4")
    assert len(list(backups.glob("*"))) == 1                     # retries do not pile up backups


def test_bad_sidecar_header_is_rejected(paths):
    master, side, backups = paths
    _write(master, [_row(0, rt=3)])
    side.write_text("time,open\n1,2\n")
    with pytest.raises(R.BadInput):
        R.read_sidecar(str(side))


@pytest.mark.usefixtures("every_hour_right")
def test_summary_reports_counts_reach_and_et(paths):
    master, side, backups = paths
    t_edt = 1_790_900_000                                        # inside US daylight time
    _write(master, [f"{t_edt},100,101,99,100.5,20,0,0,0,0,3\n"])
    _write(side, [f"{t_edt - 10},100,101,99,100.5,20,1,3,2,4,4\n", f"{t_edt},100,101,99,100.5,20,6,13,7,21,4\n"])
    st = _run(master, side, backups)
    text = R.summarize("NQ", st, 0, False, str(side))
    assert "bars repaired: 1" in text and "bars inserted: 1" in text
    assert "reach (oldest sidecar bar): 2026-10-01" in text and " ET" in text
    assert R._et_str(1_790_900_000).endswith("ET")


def test_main_dry_run_on_copies_exits_zero_and_defaults_never_used(paths, capsys):
    master, side, backups = paths
    _write(master, [_row(0, rt=3)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4)])
    snap = master.read_bytes()
    rc = R.main(["--sym", "NQ", "--ohlc-dir", str(master.parent), "--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0 and "DRY RUN" in out and "bars repaired: 1" in out
    assert master.read_bytes() == snap
    rc = R.main(["--sym", "ES", "--ohlc-dir", str(master.parent), "--dry-run"])      # no ES files
    assert rc == 3


def test_main_real_run_writes_and_second_run_is_a_noop(paths, capsys):
    master, side, backups = paths
    _write(master, [_row(0, rt=3)])
    _write(side, [_row(0, delta=6, buy=13, sell=7, ticks=21, rt=4)])
    assert R.main(["--sym", "NQ", "--ohlc-dir", str(master.parent)]) == 0
    assert _lines(master)[0].endswith(",6,13,7,21,4")
    capsys.readouterr()
    assert R.main(["--sym", "NQ", "--ohlc-dir", str(master.parent)]) == 0
    assert "nothing to change" in capsys.readouterr().out


# -- an answer from another hour ------------------------------------------------------------------------
def _vol(i, lo=50, hi=700):
    """The same count for the same bar on every call, and no pattern that repeats after an hour."""
    return random.Random(i).randint(lo, hi)


def _night(n=60, shift=0, **kw):
    """n bars, the answer `shift` bars late."""
    return [_row(i, vol=_vol(i + shift), delta=0, buy=0, sell=0, ticks=0, **kw) for i in range(n)]


def _answer(n=60, shift=0, first=0):
    out = []
    for i in range(first, n):
        v = _vol(i + shift)
        out.append(_row(i, vol=v, delta=0, buy=v // 2, sell=v - v // 2, ticks=v, rt=4))
    return out


def test_an_answer_one_hour_off_changes_nothing_at_all(paths, capsys):
    """22 December 2026: NinjaTrader's answer for the night of the 20th was one hour early. Every price was within the limit."""
    master, side, backups = paths
    _write(master, _night())
    _write(side, _answer(shift=40) + [_row(99, vol=70, buy=35, sell=35, ticks=70, rt=4)])
    before = master.read_bytes()
    with pytest.raises(R.OtherHour):
        _run(master, side, backups)
    assert R.main(["--master", str(master), "--sidecar", str(side)]) == 4 and "another hour" in capsys.readouterr().out
    assert master.read_bytes() == before and not backups.exists()
    _write(side, _answer())
    assert _run(master, side, backups)["repaired"] == 60                           # the right answer still goes in


def test_a_stretch_of_under_ten_bars_is_not_judged_by_its_hour(paths):
    master, side, backups = paths
    _write(master, _night(R.HOUR_MIN_BARS - 1))
    _write(side, _answer(R.HOUR_MIN_BARS - 1, shift=40))
    assert _run(master, side, backups)["repaired"] == R.HOUR_MIN_BARS - 1


def test_rows_that_still_do_not_add_up_are_counted_apart(paths, monkeypatch):
    monkeypatch.setattr(R, "ADDS_UP_SINCE", T0)
    master, side, backups = paths
    _write(master, [_counted_twice(0, 1), _row(1, buy=10, sell=10, ticks=9, rt=1)])
    _write(side, [_row(0, vol=60, buy=30, sell=30, ticks=9, rt=4), _row(1, buy=10, sell=10, ticks=9, rt=4)])
    st = _run(master, side, backups)
    assert (st["still_off"], st["skip_has_flow"], st["repaired"]) == (1, 1, 0)
    assert "still not the volume: 1 bars" in R.summarize("NQ", st, 0, False, str(side))


def test_the_first_backup_of_each_of_the_last_three_days_stays(tmp_path):
    b = tmp_path / "b"
    b.mkdir()
    for day in ("20201221", "20201222", "20201223", "20201224"):
        for h in range(9):
            (b / f"NQ_10s.csv.pre-repair-{day}-14{h:02d}00").write_text("x")
    R._backup(str(tmp_path / "NQ_10s.csv"), b"x", str(b))
    left = {p.name.split("repair-")[1] for p in b.iterdir()}
    # today's new one, the six before it, and the first of the two days before today
    assert len(left) == R.KEEP_BACKUPS + 2 and {"20201223-140000", "20201224-140000"} <= left
    assert not any(x.startswith(("20201221", "20201222")) for x in left)


@pytest.mark.parametrize("n,wrong", [(400, 0), (400, 60), (12, 2), (30, 4)])
def test_a_quiet_night_or_a_half_day_is_not_refused_by_mistake(paths, n, wrong):
    """1 to 4 contracts a bar, two bars out of three without any trade (no row), and some bars whose count differs. The worst
    right answers of 2026 had our volume on 9 of 11 and 32 of 35 bars."""
    master, side, backups = paths
    at = [i for i in range(n * 3) if i % 3 == 0][:n]
    vol = lambda i: _vol(i, 1, 4)
    odd = set(range(0, n, n // wrong)[:wrong]) if wrong else set()
    _write(master, [_row(i, vol=vol(i)) for i in at])
    _write(side, [_row(i, vol=vol(i) + (k in odd), delta=0, buy=vol(i), sell=k in odd and 1 or 0, ticks=1, rt=4)
                  for k, i in enumerate(at)])
    assert _run(master, side, backups)["repaired"] == n


def test_a_quiet_night_one_hour_off_is_refused(paths):
    """Small counts agree by chance: 1 to 4 contracts on both sides are equal on about one bar in four."""
    master, side, backups = paths
    vol = lambda i: _vol(i, 1, 4)
    _write(master, [_row(i, vol=vol(i)) for i in range(0, 900, 3)])
    _write(side, [_row(i, vol=vol(i + 361), buy=1, ticks=1, rt=4) for i in range(0, 900, 3)])
    with pytest.raises(R.OtherHour):
        _run(master, side, backups)


def test_of_an_answer_that_is_half_right_only_the_right_hours_are_taken(paths):
    """The ES chart replay of 22 December 2026: thirteen hours one hour off, twenty-six right."""
    master, side, backups = paths
    n = 1440                                                                # 20:13 to 00:13, the first 47 minutes wrong
    cut = 281                                                               # the first bar after 21:00:00
    gone = {100, 101, 700, 701}                                             # bars we do not have
    _write(master, [r for i, r in enumerate(_night(n)) if i not in gone])
    _write(side, _answer(n=cut, shift=40) + _answer(n=n, first=cut))
    st = _run(master, side, backups)
    rows = master.read_text().splitlines()[1:]
    assert st["refused"] == [T0 // 3600] and "1 of 5 hours" in st["refused_words"]
    assert len(rows) == n - 2 and st["inserted"] == 2                       # 700 and 701 came in, 100 and 101 did not
    assert not any(r.endswith(",4") for r in rows[:cut - 2]) and all(r.endswith(",4") for r in rows[cut - 2:])


def test_without_one_hour_to_judge_by_nothing_is_added(paths):
    """10 and 11 September 2026: a hole asked for on the other contract shared two bars with us, and 1,443 bars came in."""
    master, side, backups = paths
    _write(master, [_row(0), _row(300)])
    _write(side, [_row(i, buy=20, ticks=1, rt=4, close=101) for i in range(301)])
    st = _run(master, side, backups)
    assert st["inserted"] == 0 and len(master.read_text().splitlines()) == 3


def test_a_missing_night_that_came_one_hour_early_stays_out(paths):
    """Nothing of ours in the night, the hours at both edges right. The answer holds one hour twice, where it goes back."""
    master, side, backups = paths
    n, cut, ours = 2600, 1721, 2090                                         # early up to 01:00, our rows again from 02:01
    evening = [_row(i, vol=_vol(i)) for i in range(-60, 0)]
    _write(master, evening + [_row(i, vol=_vol(i)) for i in range(ours, n)])
    right = [_row(i, vol=_vol(i), buy=_vol(i), ticks=1, rt=4) for i in range(-60, n)]
    early = [_row(i, vol=_vol(i + 360), buy=_vol(i + 360), ticks=1, rt=4) for i in range(0, cut)]
    _write(side, right[:60] + early + right[60 + cut:])
    st = _run(master, side, backups)
    assert "twice" in st["refused_words"]
    assert st["inserted"] == 9 and min(st["inserted_times"]) > T0 + 10 * 2080     # the first 100 s of an hour our rows prove
    _write(side, right)                                                     # the right answer for the same night goes in whole
    st = _run(master, side, backups)
    assert not st["refused"] and st["inserted"] == ours - 9 and len(_lines(master)) == n + 60
    assert "in hours with nothing of ours to compare" in R.summarize("NQ", st, 0, False, str(side))


def test_bars_missing_between_live_rows_of_the_other_contract_stay_out(paths):
    """11 December 2026, 08:34: the recorder started on the new contract. The rows before it, rebuilt on the old one, carry the
    hour; the bars missing between the live rows after it went in at the old contract's price, 1 % away."""
    master, side, backups = paths
    start, n = 205, 260                                                     # 20:47 ... the rest of the hour is live
    missing = {50, 51, 230, 231, 232, 255}
    _write(master, [_row(i, vol=_vol(i), rt=3) if i < start else _row(i, vol=_vol(i) * 3 + 7, close=101.5, buy=1, rt=1)
                    for i in range(n) if i not in missing])
    _write(side, [_row(i, vol=_vol(i), buy=_vol(i), ticks=1, rt=4) for i in range(n)])
    st = _run(master, side, backups)
    assert not st["refused"] and st["repaired"] == start - 2                # the rebuilt rows get their split
    assert st["inserted_times"] == [T0 + 500, T0 + 510] and st["other_price"] == 4
    assert "trade at another price" in R.summarize("NQ", st, 0, False, str(side))


def test_one_bar_of_ours_with_an_odd_close_does_not_keep_its_neighbours_out(paths):
    """Our last row before a hole is often cut off in the middle, so its close differs."""
    master, side, backups = paths
    _write(master, [_row(i, vol=_vol(i), close=101.5 if i == 99 else 100.5) for i in range(260) if not 100 <= i < 150])
    _write(side, [_row(i, vol=_vol(i), buy=_vol(i), ticks=1, rt=4) for i in range(260)])
    st = _run(master, side, backups)
    assert st["inserted"] == 50 and st["other_price"] == 0


def test_an_hour_twice_does_not_matter_where_our_own_rows_prove_every_hour(paths):
    master, side, backups = paths
    lull = lambda i: 1 + i % 2
    _write(master, [_row(i, vol=lull(i)) for i in range(1000)])
    _write(side, [_row(i, vol=lull(i), buy=lull(i), ticks=1, rt=4) for i in range(1000)])
    st = _run(master, side, backups)
    assert not st["refused"] and st["repaired"] == 1000


def test_what_was_left_out_because_nothing_proves_it_is_in_the_log(paths):
    master, side, backups = paths
    _write(master, [_row(i, vol=_vol(i)) for i in range(7)])
    _write(side, _answer(264))
    st = _run(master, side, backups)
    assert st["left_out"] == 257 and "257 bars NOT added" in R.summarize("ES", st, 0, False, str(side))


def test_a_broken_list_of_refused_hours_is_read_as_far_as_it_goes(paths):
    f = paths[1].parent / R.REFUSED_FILE
    for text in ('{"told": [], "hours": {"NQ": null, "ES": ["a", 5]}}', '{"told": 1, "hours": {}}', '[]', '', '{"told": [], "hours": []}'):
        f.write_text(text)
        assert R.refused_hours(str(paths[0].parent))["hours"].get("NQ") is None
        assert R.note_refused("NQ", [7], "w", str(paths[0].parent)) and R.refused_hours(str(paths[0].parent))["hours"]["NQ"] == [7]
    before = f.stat().st_mtime_ns
    assert R.note_refused("NQ", [7], "w", str(paths[0].parent)) and f.stat().st_mtime_ns == before      # nothing new, not written


def test_a_refusal_never_goes_to_stderr(paths, capsys):
    """nt_recover.ps1 reads both streams and stops at the first line on stderr: ES was then left out."""
    master, side, backups = paths
    _write(master, _night())
    _write(side, _answer(shift=40))
    _write(master.parent / "ES_10s.csv", _night())
    _write(side.parent / "ES_10s_replay.csv", _answer())
    assert R.main(["--ohlc-dir", str(master.parent)]) == 4
    got = capsys.readouterr()
    assert got.err == "" and "NQ: REFUSED" in got.out and _lines(master.parent / "ES_10s.csv")[0].endswith(",4")


def test_a_refused_answer_is_told_once_for_each_market_and_day(paths, monkeypatch, capsys):
    """And only for the real folder: a trial on a copy tells nobody."""
    master, side, backups = paths
    _write(master, _night(400))
    _write(side, _answer(n=400, shift=40))
    sent, rc = [], [1]
    monkeypatch.setattr(R.subprocess, "run", lambda cmd, **k: sent.append(cmd) or type("P", (), {"returncode": rc[0]}))
    argv = ["--master", str(master), "--sidecar", str(side), "--backup-dir", str(backups)]
    monkeypatch.setattr(R, "DEFAULT_OHLC_DIR", str(master.parent.parent))
    assert R.main(argv) == 4 and not sent
    monkeypatch.setattr(R, "DEFAULT_OHLC_DIR", str(master.parent))
    assert R.main(argv + ["--dry-run"]) == 4 and not sent
    assert R.main(argv) == 2 and len(sent) == 1                             # the inbox did not take it: open for the next run
    rc[0] = 0
    assert R.main(argv) == 4 and R.main(argv) == 4 and len(sent) == 2       # told once
    assert R.refused_hours(str(master.parent))["hours"]["NQ"] == [T0 // 3600, T0 // 3600 + 1]
    assert sent[1][2:6] == ["post", "MANAGER", "--from", "repair_10s"]
    assert "NQ 2026-10-02" in sent[1][6] and "REFUSED" in sent[1][6] and "No action needed" in sent[1][6]


def test_a_refused_chart_reload_is_told_but_its_hours_may_still_be_asked_for(paths, monkeypatch, capsys):
    """A chart that starts on the old contract is refused; the request for the right contract is still to be sent."""
    master, side, backups = paths
    _write(master, _night(400))
    _write(side, _answer(n=400, shift=40))
    _write(side.parent / "ES_10s_replay.csv", _answer(n=400))
    sent = []
    monkeypatch.setattr(R.subprocess, "run", lambda cmd, **k: sent.append(cmd) or type("P", (), {"returncode": 0}))
    argv = ["--sym", "NQ", "--ohlc-dir", str(master.parent), "--backup-dir", str(backups)]
    assert R.main(argv) == 4 and R.main(argv) == 4 and len(sent) == 1
    assert not R.refused_hours(str(master.parent))["hours"].get("NQ")


def test_two_processes_that_repair_the_same_file_lose_nothing(paths, tmp_path):
    """Without the lock the later one wrote its own older copy over the rows of the first."""
    import subprocess
    import sys
    master, side, backups = paths
    n = 6000
    _write(master, [_row(i, vol=_vol(i)) for i in range(n)])
    root = os.path.dirname(os.path.dirname(os.path.abspath(R.__file__)))
    procs = []
    for k in range(4):                                                      # four answers for four different quarters
        s = tmp_path / f"side{k}.csv"
        _write(s, [_row(i, vol=_vol(i), buy=_vol(i), ticks=1, rt=4) for i in range(k * n // 4, (k + 1) * n // 4)])
        procs.append(subprocess.Popen([sys.executable, os.path.join(root, "tools", "repair_10s_from_replay.py"), "--master", str(master),
                                       "--sidecar", str(s), "--backup-dir", str(backups)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
    out = [p.communicate(timeout=120)[0] for p in procs]
    assert [p.returncode for p in procs] == [0] * 4, out
    rows = master.read_text().splitlines()[1:]
    assert len(rows) == n and sum(r.endswith(",4") for r in rows) == n


def test_a_repair_that_waits_too_long_leaves_the_file_for_the_next_run(paths):
    master, side, backups = paths
    _write(master, _night(20))
    with R.one_writer(str(master)):
        with pytest.raises(R.Refused, match="still running"):
            with R.one_writer(str(master), wait=0):
                pass
    with R.one_writer(str(master), wait=0):
        pass
