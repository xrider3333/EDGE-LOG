"""tools/nt_hist_backfill.py - the Python half of the EdgeLogHistFetch add-on (2026-10-08)."""
import os

import pytest

from tools import nt_hist_backfill as H

HDR = "time,open,high,low,close,volume,delta,buy_vol,sell_vol,tick_count,rt\n"


def _row(t, vol, flow, rt):
    b = flow / 2
    return f"{t},1,1,1,1,{vol},0,{b},{b},{1 if flow else 0},{rt}\n"


def _capture(tmp_path, rows):
    d = tmp_path / "ohlc"
    d.mkdir(exist_ok=True)
    (d / "NQ_10s.csv").write_text(HDR + "".join(rows))
    (d / "ES_10s.csv").write_text(HDR)
    return d


def test_holes_groups_no_split_rows_into_runs(tmp_path):
    base = 1_790_000_000
    rows = [_row(base + 10 * i, 5, 10, 1) for i in range(5)]
    rows += [_row(base + 100 + 10 * i, 5, 0, 3) for i in range(30)]          # one hole of 30 rows
    rows += [_row(base + 400 + 10 * i, 5, 10, 1) for i in range(5)]
    rows += [_row(base + 450 + 10 * i, 0, 0, 3) for i in range(30)]         # no volume: not a hole
    d = _capture(tmp_path, rows)
    got = H.holes(str(d / "NQ_10s.csv"), base + 6000)
    assert got == [(base + 100, base + 390, 30)]


def test_rows_that_do_not_add_up_are_asked_for_only_when_told_to(tmp_path, monkeypatch):
    from tools import repair_10s_from_replay as RP
    base = RP.ADDS_UP_SINCE + 86400 - 100
    monkeypatch.setattr(H, "EL", str(tmp_path))
    rows = [_row(RP.ADDS_UP_SINCE - 1000 + 10 * i, 5, 10, 1) for i in range(20)]       # the past waits for the owner
    rows += [_row(base + 10 * i, 5, 10, 1) for i in range(30)]                         # counted twice
    rows += [_row(base + 300 + 10 * i, 5, 5, 1) for i in range(30)]                    # right
    rows += [_row(base + 600 + 10 * i, 5, 3, 4) for i in range(30)]                    # NinjaTrader's own count: nothing better
    d = _capture(tmp_path, rows)
    p, now = str(d / "NQ_10s.csv"), base + 900
    assert (base, base + 290, 30) not in H.holes(p, now)
    assert [h for h in H.holes(p, now, adds_up=True) if h[2] < 1000] == [(base, base + 290, 30)]
    H.queue(now_ts=now, ohlc_dir=str(d), log=lambda m: None)
    assert not [n for n in os.listdir(H.qdir()) if "_30_eth" in n]                     # the sweep, while the strategies trade
    made = H.queue(now_ts=now, ohlc_dir=str(d), log=lambda m: None, adds_up=True)
    assert len(made) == 1 and made[0].endswith("_30_eth")
    assert len(H.queue(now_ts=now + 4 * 86400, ohlc_dir=str(d), log=lambda m: None, adds_up=True)) == 0


def test_queue_is_idempotent_and_names_the_front_contract(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "EL", str(tmp_path))
    base = int(1_791_400_000)                                                  # 2026-10-07
    d = _capture(tmp_path, [_row(base + 10 * i, 5, 0, 3) for i in range(20)])
    made = H.queue(now_ts=base + 3600, ohlc_dir=str(d), log=lambda m: None)
    assert len(made) == 1
    req = H._read_req(os.path.join(H.qdir(), made[0] + ".req"))
    assert req["instrument"] == "NQ 12-26" and req["kind"] == "ticks10s" and req["sym"] == "NQ"
    # NQ's NinjaTrader default hours are RTH-only: without the ETH template every overnight NQ back-fill was empty
    assert req["hours"] == "CME US Index Futures ETH" and made[0].endswith("_eth")
    assert H.queue(now_ts=base + 3600, ohlc_dir=str(d), log=lambda m: None) == []


def test_merge_runs_each_done_request_once(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "EL", str(tmp_path))
    os.makedirs(H.qdir())
    out = tmp_path / "side.csv"
    out.write_text(HDR)
    with open(os.path.join(H.qdir(), "NQ_x_20.done"), "w") as f:
        f.write(f"instrument=NQ 12-26\nkind=ticks10s\nsym=NQ\nout={out}\n# result=done 3 rows\n")
    calls = []
    run = lambda argv: calls.append(argv) or 0
    assert H.merge(ohlc_dir=str(tmp_path), log=lambda m: None, run=run) == ["NQ_x_20"]
    assert calls[0][:2] == ["--master", os.path.join(str(tmp_path), "NQ_10s.csv")]
    assert H.merge(ohlc_dir=str(tmp_path), log=lambda m: None, run=run) == []
    assert len(calls) == 1


def test_holes_finds_a_span_with_no_rows_inside_cme_hours(tmp_path):
    # 2026-10-08 15:20:20 ET -> 2026-10-09 06:00 ET: night mode, no rows at all (halt 17-18 ET excluded)
    a = 1_791_487_220
    b = a + int(14.66 * 3600)
    rows = [_row(a - 10, 5, 10, 1), _row(a, 5, 10, 1), _row(b, 5, 10, 1), _row(b + 10, 5, 10, 1)]
    d = _capture(tmp_path, rows)
    got = H.holes(str(d / "NQ_10s.csv"), b + 3600)
    assert len(got) == 1 and got[0][:2] == (a, b)
    assert 13 * 360 < got[0][2] < 14 * 360         # about 13.7 h of session minutes, the halt hour left out


def test_a_finished_request_is_not_queued_again(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "EL", str(tmp_path))
    base = int(1_791_400_000)
    d = _capture(tmp_path, [_row(base + 10 * i, 5, 0, 3) for i in range(20)])
    made = H.queue(now_ts=base + 3600, ohlc_dir=str(d), log=lambda m: None)
    req = os.path.join(H.qdir(), made[0] + ".req")
    os.replace(req, req + ".done")                     # what the add-on leaves behind (rows appended)
    assert H.queue(now_ts=base + 3600, ohlc_dir=str(d), log=lambda m: None) == []


# ---- deep: the one-off fill of OLDER holes (owner 12-13, PAPER-NT8 #622) ----------------------------------------
def _old_runs(base, n_runs, rows=40):
    """n_runs separate no-split runs, one per day, oldest first."""
    out = []
    for k in range(n_runs):
        t0 = base + k * 86400
        out += [_row(t0 + 10 * i, 5, 10, 1) for i in range(3)]
        out += [_row(t0 + 100 + 10 * i, 5, 0, 3) for i in range(rows)]
        out += [_row(t0 + 100 + 10 * rows + 10 * i, 5, 10, 1) for i in range(3)]
    return out


def test_deep_queues_old_holes_newest_first_and_caps_what_waits(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "EL", str(tmp_path))
    base = 1_790_000_000                                                       # 2026-09-21
    d = _capture(tmp_path, _old_runs(base, 5))
    now = base + 30 * 86400
    made = H.deep(now_ts=now, ohlc_dir=str(d), since="2026-09-01", max_new=2, log=lambda m: None)
    assert len(made) == 2 and all(m.endswith("_deep") for m in made)
    assert made[0] > made[1]                                                   # newest first (names carry the time)
    # nothing finished yet: the two still waiting fill the cap, so a pass while NinjaTrader is off adds nothing
    assert H.deep(now_ts=now, ohlc_dir=str(d), since="2026-09-01", max_new=2, log=lambda m: None) == []


def test_deep_leaves_recent_holes_to_queue(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "EL", str(tmp_path))
    base = 1_790_000_000
    d = _capture(tmp_path, _old_runs(base, 1))
    assert H.deep(now_ts=base + 3600, ohlc_dir=str(d), since="2026-09-01", log=lambda m: None) == []


def _finish(name, rows):
    p = os.path.join(H.qdir(), name + ".req")
    with open(p, "a") as f:
        f.write(f"# result=done {rows} rows -> x\n")
    os.replace(p, p + ".done")


def test_two_empty_answers_set_the_tick_history_floor(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "EL", str(tmp_path))
    base = 1_790_000_000
    d = _capture(tmp_path, _old_runs(base, 5, rows=400))
    now = base + 30 * 86400
    kw = dict(now_ts=now, ohlc_dir=str(d), since="2026-09-01", max_new=2, log=lambda m: None)
    a = H.deep(**kw)
    _finish(a[0], 0)                                       # one empty answer alone is not a floor
    _finish(a[1], 401)
    assert H.tick_floor()[0] is None
    b = H.deep(**kw)
    assert len(b) == 2
    _finish(b[0], 0)                                       # second empty answer -> floor at the older of the two
    _finish(b[1], 0)
    floor, filled = H.tick_floor()
    assert floor is not None and filled is not None
    assert H.deep(**kw) == []                              # day 1 is older than the floor: never asked for


def test_an_empty_gap_request_is_not_a_floor(tmp_path, monkeypatch):
    """A span with NO rows may be a holiday: an empty answer to it must not stop the fill."""
    monkeypatch.setattr(H, "EL", str(tmp_path))
    os.makedirs(H.qdir())
    for nm in ("NQ_20261126T1759_1434_gap_deep", "NQ_20261127T1814_1344_gap_deep"):
        with open(os.path.join(H.qdir(), nm + ".req.done"), "w") as f:
            f.write("from=2026-11-26T17:59:50Z\n# result=done 0 rows -> x\n")
    assert H.tick_floor() == (None, None)


def test_an_answer_from_another_hour_is_neither_merged_nor_asked_again(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "EL", str(tmp_path))
    os.makedirs(H.qdir())
    out = tmp_path / "side.csv"
    out.write_text(HDR)
    p = os.path.join(H.qdir(), "NQ_x_20_eth.req")
    with open(p + ".done", "w") as f:
        f.write(f"instrument=NQ 12-26\nkind=ticks10s\nsym=NQ\nfrom=2026-12-20T23:00:00Z\nout={out}\n# result=done 3 rows\n")
    calls = []
    go = lambda rc, **k: H.merge(ohlc_dir=str(tmp_path), log=lambda m: None, run=lambda argv: calls.append(argv) or rc, **k)
    assert go(0, stop=lambda: True) == [] and not calls            # no time left this evening
    assert go(2) == [] and go(4) == [] and go(0) == [] and len(calls) == 2      # locked file: again; another hour: final
    assert H._already("NQ_x_20_eth")


def test_a_gap_is_asked_for_with_ten_minutes_of_our_bars_on_both_sides(tmp_path, monkeypatch):
    """A night without any row of ours gives the merge nothing to compare the hour with. The name stays: no gap is asked twice."""
    monkeypatch.setattr(H, "EL", str(tmp_path))
    a = 1_791_487_220                                  # 2026-10-08 15:20:20 ET, next row 06:00 ET
    b = a + int(14.66 * 3600)
    d = _capture(tmp_path, [_row(a - 10, 5, 10, 1), _row(a, 5, 10, 1), _row(b, 5, 10, 1), _row(b + 10, 5, 10, 1)])
    assert H.queue(now_ts=b + 599, ohlc_dir=str(d), log=lambda m: None) == []              # not ten minutes after it yet
    name, = H.queue(now_ts=b + 605, ohlc_dir=str(d), log=lambda m: None)
    req = H._read_req(os.path.join(H.qdir(), name + ".req"))
    assert req["from"] == H._iso(a - 10 - 600) and req["to"] == H._iso(b + 600) and req["instrument"] == "NQ 12-26"
    assert name.startswith("NQ_" + H._iso(a - 10)[:16].replace("-", "").replace(":", ""))


def _ny(s):
    import datetime as dt
    return int(dt.datetime.fromisoformat(s).replace(tzinfo=H.ET).timestamp())


def test_the_switch_day_is_asked_for_on_the_contract_the_recorder_had(tmp_path, monkeypatch):
    """11 March 2027: the calendar says 06-27 from the morning on, the recorder takes it after that day's close."""
    one = lambda *a: [x[3] for x in H.pieces("NQ", *a)]
    assert one(_ny("2027-03-11T09:51:00"), _ny("2027-03-11T16:10:00"), "run", _ny("2027-03-11T16:16:00")) == ["NQ 03-27"]
    assert one(_ny("2027-03-11T18:05:00"), _ny("2027-03-11T23:00:00"), "run", _ny("2027-03-12T06:00:00")) == ["NQ 06-27"]
    assert one(_ny("2027-03-14T18:05:00"), _ny("2027-03-15T09:00:00"), "run", _ny("2027-03-15T16:16:00")) == ["NQ 06-27"]
    assert one(_ny("2027-03-05T16:00:00"), _ny("2027-03-08T09:00:00"), "gap", _ny("2027-03-08T16:16:00")) == ["NQ 03-27"]
    night = H.pieces("ES", _ny("2027-03-11T16:18:00"), _ny("2027-03-12T08:01:00"), "gap", _ny("2027-03-12T09:00:00"))
    assert night == [(_ny("2027-03-11T16:18:00") - 10, _ny("2027-03-11T16:08:00") - 10, _ny("2027-03-11T17:00:00"), "ES 03-27"),
                     (_ny("2027-03-11T18:00:00"), _ny("2027-03-11T18:00:00"), _ny("2027-03-12T08:11:00"), "ES 06-27")]
    long = H.pieces("ES", _ny("2027-03-09T16:18:00"), _ny("2027-03-15T08:01:00"), "gap", _ny("2027-03-15T09:00:00"))
    assert [(x[3], x[2]) for x in long][0] == ("ES 03-27", _ny("2027-03-11T17:00:00")) and long[1][0] == _ny("2027-03-11T18:00:00")


def test_a_short_stretch_is_asked_for_with_ten_minutes_on_both_sides(tmp_path, monkeypatch):
    """Nine rows without them share too few bars with us: 1,157 NQ rows took the split of a wrong hour (night of 20 December)."""
    a, now = _ny("2026-12-22T09:51:10"), _ny("2026-12-22T16:16:07")
    assert H.pieces("NQ", a, a + 80, "run", now) == [(a - 10, a - 610, a + 680, "NQ 03-27")]
    assert H.pieces("NQ", a, now - 67, "run", now)[0][2] == now - 7                    # never past now, and at the end of a bar


def test_one_answer_that_breaks_the_merge_does_not_hold_up_the_others(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "EL", str(tmp_path))
    for n in "abc":
        (tmp_path / f"{n}.csv").write_text("x")
        H.write_req(f"NQ_{n}", {"kind": "ticks10s", "sym": "NQ", "out": str(tmp_path / f"{n}.csv")})
        os.replace(os.path.join(H.qdir(), f"NQ_{n}.req"), os.path.join(H.qdir(), f"NQ_{n}.req.done"))
    seen = []

    def run(argv):
        seen.append(argv[-1][-5])
        if seen[-1] == "a":
            raise TypeError("broken answer")
        if seen[-1] == "c" and seen.count("c") == 1:
            raise KeyboardInterrupt                                    # the task's time limit
        return 0
    with pytest.raises(KeyboardInterrupt):
        H.merge(ohlc_dir=str(tmp_path), log=lambda m: None, run=run)
    assert H.merge(ohlc_dir=str(tmp_path), log=lambda m: None, run=run) == ["NQ_c.req"]
    assert seen == ["a", "b", "c", "a", "c"]                           # b was kept at once, a is tried again


def test_a_request_ninjatrader_was_closed_over_goes_back_in_the_queue(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "EL", str(tmp_path))
    now = _ny("2026-12-28T16:30:00")
    for name, day in (("NQ_new_9_eth", "2026-12-28T15:00:00Z"), ("NQ_old_9_eth", "2026-11-16T15:00:00Z")):
        H.write_req(name, {"kind": "ticks10s", "from": day})
        os.replace(os.path.join(H.qdir(), name + ".req"), os.path.join(H.qdir(), name + ".req.running"))
    assert H.requeue_stuck(now_ts=now, log=lambda m: None) == ["NQ_new_9_eth"]
    assert sorted(os.listdir(H.qdir())) == ["NQ_new_9_eth.back", "NQ_new_9_eth.req", "NQ_old_9_eth.req.running"]
    os.replace(os.path.join(H.qdir(), "NQ_new_9_eth.req"), os.path.join(H.qdir(), "NQ_new_9_eth.req.running"))
    assert H.requeue_stuck(now_ts=now, log=lambda m: None) == []            # it never ends: the others are not held up again


def test_the_scan_does_not_grow_the_search_path(tmp_path):
    import sys
    H._miscounted({"rt": "1"}, H._tool("repair_10s_from_replay").ADDS_UP_SINCE + 10, 5.0, 10.0)
    before = len(sys.path)
    assert all(H._miscounted({"rt": "1"}, H._tool("repair_10s_from_replay").ADDS_UP_SINCE + 10, 5.0, 10.0) for _ in range(50))
    assert len(sys.path) == before


def test_hours_that_were_refused_are_not_asked_for_again_under_a_new_name(tmp_path, monkeypatch):
    """The 3-day window cuts the night shorter at every pass, and each piece had a new name."""
    monkeypatch.setattr(H, "EL", str(tmp_path))
    a = _ny("2026-12-20T18:00:10")
    d = _capture(tmp_path, [_row(a + 10 * i, 5, 0, 3) for i in range(3 * 360 + 60)])           # 18:00 to 21:10, no split
    R = H._tool("repair_10s_from_replay")
    monkeypatch.setattr(R.subprocess, "run", lambda *a, **k: type("P", (), {"returncode": 0}))
    (d / "replay").mkdir()
    ask = lambda now: H.queue(now_ts=now, ohlc_dir=str(d), dry_run=True, log=lambda m: None)
    first = ask(a + 86400)
    assert len(first) == 1
    R.note_refused("NQ", [a // 3600 + k for k in range(3)], "words", str(d))
    assert len(ask(a + 86400)) == 1                                        # 21:00 to 21:10 was not refused
    R.note_refused("NQ", [a // 3600 + 3], "words", str(d))
    assert ask(a + 86400) == [] and ask(a + 3 * 86400 + 1800) == []
    assert H.deep(now_ts=a + 9 * 86400, ohlc_dir=str(d), dry_run=True, log=lambda m: None) == []
