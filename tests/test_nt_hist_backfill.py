"""tools/nt_hist_backfill.py - the Python half of the EdgeLogHistFetch add-on (2026-10-08)."""
import os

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
        f.write(f"instrument=NQ 12-26\nkind=ticks10s\nsym=NQ\nout={out}\n# result=done 3 rows\n")
    calls, said = [], []
    for rc in (2, 4, 0):                               # locked file: tried again; another hour: that was the last time
        assert H.merge(ohlc_dir=str(tmp_path), log=said.append, run=lambda argv: calls.append(argv) or rc) == []
    assert len(calls) == 2 and H._already("NQ_x_20_eth") and sum("NOT merged" in s for s in said) == 1
