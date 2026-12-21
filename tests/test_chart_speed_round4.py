"""Chart speed sweep 12-20, round 4: the store keeps one row per trading day for a whole price file and answers a
daily-row (agg 'td') read from it. Every reply must be the reply the old road gives (the bars are read and built
again for the window), and anything the table cannot be sure about must take the old road."""
import datetime
import json
import os

import numpy as np
import pandas as pd
import pytest

from api import bars as B
from tools import fs_mirror_server as S


def _master(tmp_path, monkeypatch, instrument, days=150, hole=None, name="m.csv"):
    """5-minute 24-hour bars, 18:00 to 17:00 ET, Sunday evening to Friday, ending 2026-12-18."""
    rs = np.random.RandomState(len(instrument) + days)
    rows, px = [], 5000.0
    d = datetime.date(2026, 12, 18) - datetime.timedelta(days=days)
    while d <= datetime.date(2026, 12, 18):
        if d.weekday() < 5 and d != hole:
            t0 = pd.Timestamp(d.isoformat() + " 18:00", tz="US/Eastern") - pd.Timedelta(days=1)
            for k in range(276):
                o = px
                px = round(px + rs.randn() * 2, 2)
                rows.append((int((t0 + pd.Timedelta(minutes=5 * k)).timestamp()), o, max(o, px) + 0.25, min(o, px) - 0.25, px, int(rs.randint(1, 900))))
        d += datetime.timedelta(days=1)
    p = tmp_path / name
    pd.DataFrame(rows, columns=["time", "open", "high", "low", "close", "volume"]).to_csv(p, index=False)
    m = {"filename": name, "instrument": instrument, "timeframe": "5m", "session": "eth", "name": instrument + " 5m ETH test",
         "source": "test", "rows": len(rows)}
    monkeypatch.setattr(B, "_uploads", lambda: str(tmp_path))
    monkeypatch.setattr(B, "_chart_master", lambda *a, **k: m)
    monkeypatch.setattr(B, "_cached_frame", lambda m: None)
    B._TD_TAB.clear()
    B._TD_MASTERS.clear()
    return m


def _both(monkeypatch, m, day, pad):
    p = {"instrument": m["instrument"], "timeframe": "5m", "session": "eth", "entry_time": day + " 12:00", "exit_time": None,
         "pad_sessions": pad, "agg": "td"}
    used, fast = [], B._td_fast

    def spy(*a):
        r = fast(*a)
        used.append(r is not None)
        return r
    monkeypatch.setattr(B, "_td_fast", spy)
    new = B._load_session_bars(".", dict(p), lambda *a: None)
    monkeypatch.setattr(B, "_td_fast", lambda *a: None)
    old = B._load_session_bars(".", dict(p), lambda *a: None)
    monkeypatch.setattr(B, "_td_fast", fast)
    return json.dumps(new, sort_keys=True), json.dumps(old, sort_keys=True), used[0], old


@pytest.mark.parametrize("instrument", ["ES", "ZZTEST"])
def test_table_replies_equal_the_old_road(tmp_path, monkeypatch, instrument):
    m = _master(tmp_path, monkeypatch, instrument)
    assert B._td_table(m, wait=True) is not None
    answered = 0
    for day in ("2026-12-18", "2026-12-17", "2026-12-14", "2026-12-13", "2026-12-12", "2026-12-11", "2026-11-27", "2026-11-02", "2026-11-01",
                "2026-10-06", "2026-09-15", "2026-09-14", "2026-09-11", "2026-08-03", "2026-07-22", "2026-07-21", "2026-07-20", "2026-06-01"):
        for pad in (1, 2, 5, 20, 40, 150):
            new, old, used, res = _both(monkeypatch, m, day, pad)
            assert new == old, (day, pad)
            if res.get("ok") and res["meta"].get("agg") == "td":
                assert used, (day, pad)                 # the table answered every read the old road answers with daily rows
                answered += 1
    assert answered >= 60
    if instrument == "ES":
        assert B._td_table(m)["mode"] == "adj"          # the back-adjusted rows were compared too


def test_a_missing_day_inside_the_file_still_gives_the_same_reply(tmp_path, monkeypatch):
    m = _master(tmp_path, monkeypatch, "ES", hole=datetime.date(2026, 11, 26))
    assert B._td_table(m, wait=True) is not None
    for day in ("2026-11-25", "2026-11-26", "2026-11-27", "2026-11-30"):
        for pad in (1, 3, 40):
            new, old, used, res = _both(monkeypatch, m, day, pad)
            assert new == old, (day, pad)


def test_a_changed_file_is_never_answered_from_the_old_table(tmp_path, monkeypatch):
    m = _master(tmp_path, monkeypatch, "ZZTEST", days=40)
    tab = B._td_table(m, wait=True)
    assert tab is not None and B._td_table(m) is tab
    p = tmp_path / m["filename"]
    df = pd.read_csv(p)
    df.loc[len(df) - 300:, ["open", "high", "low", "close"]] += 7.0
    df.to_csv(p, index=False)
    os.utime(p, (os.path.getmtime(p) + 5, os.path.getmtime(p) + 5))
    built = []
    monkeypatch.setattr(B, "_td_table_build", lambda mm: built.append(1) or None)
    assert B._td_fast(m, "ZZTEST", datetime.date(2026, 12, 17), 5, "2026-12-07", "2026-12-27") is None    # old road
    for _ in range(200):
        if built and (str(tmp_path / m["filename"]) not in B._TD_BUSY):
            break
        import time
        time.sleep(0.02)
    assert built                                            # and the table is built again for the new file state
    new, old, used, res = _both(monkeypatch, m, "2026-12-17", 5)
    assert new == old and res["ok"] and not used and res["bars"][-1]["c"] == round(float(df["close"].iloc[-1]), 2)


def test_an_odd_file_gets_no_table(tmp_path, monkeypatch):
    m = _master(tmp_path, monkeypatch, "ZZTEST", days=20)
    p = tmp_path / m["filename"]
    df = pd.read_csv(p)
    df.loc[500, "close"] = np.nan
    df.to_csv(p, index=False)
    assert B._td_table(m, wait=True) is None
    assert B._td_fast(m, "ZZTEST", datetime.date(2026, 12, 17), 5, "2026-12-07", "2026-12-27") is None


def test_daily_row_reads_go_to_the_worker_that_keeps_the_tables(monkeypatch):
    monkeypatch.setenv("EDGELOG_CHART_WORKERS", "3")
    monkeypatch.setitem(S.CMD_WORKER, "busy", {0: 0, 1: 4, 2: 0})
    monkeypatch.setitem(S.CMD_WORKER, "ready", {1, 2})
    assert S._cmd_td_worker() == 1
    assert S._cmd_pick("get_bars", {"timeframe": "5m", "agg": "td"}) == 1
    assert S._cmd_pick("get_bars", {"timeframe": "5m"}) == 0
    monkeypatch.setitem(S.CMD_WORKER, "ready", {2})             # not up yet: any free worker (old road there)
    assert S._cmd_pick("get_bars", {"timeframe": "5m", "agg": "td"}) == 0
    monkeypatch.setenv("EDGELOG_CHART_WORKERS", "1")
    assert S._cmd_td_worker() == 0


def test_the_table_worker_builds_the_futures_tables_after_its_price_tails(monkeypatch):
    seen = []
    monkeypatch.setattr(B, "WARM_SET", [("ES", "10s", "eth"), ("ES", "5m", "eth")])
    monkeypatch.setattr(B, "TD_WARM_SET", [("ES", "5m", "eth"), ("YM", "5m", "eth")])
    monkeypatch.setattr(B, "warm", lambda log=print, masters=None: seen.append(("tail", masters[0][0], masters[0][1])))
    monkeypatch.setattr(B, "td_warm", lambda masters, log=print: seen.append(("rows", masters[0][0], masters[0][1])))
    k = 0
    while k is not None:
        k = S._cmd_warm_step(k, True, True)
    assert seen == [("tail", "ES", "5m"), ("rows", "ES", "5m"), ("rows", "YM", "5m")]
    del seen[:]
    k = 0
    while k is not None:
        k = S._cmd_warm_step(k, True, False)
    assert seen == [("tail", "ES", "5m")]
