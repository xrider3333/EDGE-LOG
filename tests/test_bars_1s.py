"""1-second bars (board 336, owner OK 12-23): the raw capture is guarded, never a master, and read one day at a time."""
import json
import sqlite3

import numpy as np
import pandas as pd

from api import bars as B
from augur_engine import false_bar as F
from tools import import_nt_ohlc as I

COLS = "time,open,high,low,close,volume,delta,buy_vol,sell_vol,tick_count,rt".split(",")
T0 = 1797345000 // 60 * 60                                   # 2026-12-15 ET


def sec_frame(n=600, t0=T0, skip=()):
    rows = []
    for i in range(n):
        if i in skip:
            continue                                         # a second with no trade writes no row
        o = 7075 + (i % 4) * 0.25
        rows.append([t0 + i + 1, o, o + 0.5, o - 0.5, o + 0.25, 20, 0, 10, 10, 15, 1])
    return pd.DataFrame(rows, columns=COLS).astype({c: float for c in ("open", "high", "low", "close")})


def minutes(d):
    g = d.groupby((d["time"] - 1) // 60 * 60)
    return pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                         "close": g["close"].last(), "volume": g["volume"].sum()}).reset_index()


def spoil(d, i):
    d.loc[i, ["high", "low", "volume"]] = [7126.0, 7038.75, 726079]
    return d


def test_false_1s_bar_is_found_and_rebuilt_from_the_minute_with_missing_seconds():
    good = sec_frame(skip={303, 317})
    i = good.index[good["time"] == T0 + 301][0]
    assert not F.flag(good, "ES", period=1).any()
    bad = spoil(good.copy(), i)
    assert list(np.flatnonzero(F.flag(bad, period=1))) == [i]
    fixed, log = F.rebuild(bad, "ES", minutes(good), period=1)
    assert fixed.loc[i, "volume"] == 20 and log[0]["source"] == "1m less the other 1 s bars"
    assert fixed.loc[i, "high"] <= 7076.25 and fixed.loc[i, "low"] >= 7074.5


def test_ten_second_rule_is_unchanged_by_the_period_default():
    d = sec_frame()
    assert F.flag(d).tolist() == F.flag(d, period=10).tolist()


def test_importer_guards_the_1s_file_and_never_registers_it(tmp_path, monkeypatch):
    src, addon, up = tmp_path / "ohlc", tmp_path / "addon", tmp_path / "up"
    for p in (src, addon, up):
        p.mkdir()
    db = tmp_path / "db.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE csv_files (id INTEGER PRIMARY KEY, name, filename, instrument, timeframe, rows, date_from,"
                " date_to, created_at, is_master, source, provenance, session)")
    con.commit(); con.close()
    monkeypatch.setattr(I, "SRC_DIR", str(src)); monkeypatch.setattr(I, "RAW_1S_DIRS", [str(addon)])
    monkeypatch.setattr(I, "UP", str(up)); monkeypatch.setattr(I, "DB", str(db))
    monkeypatch.setattr(I, "log", lambda m: None); monkeypatch.setattr(I, "_health_check", lambda f: None)
    good = sec_frame()
    minutes(good).to_csv(up / "NOADJ_ES_1m_ETH.csv", index=False)
    spoil(good.copy(), 300).to_csv(addon / "ES_1s.csv", index=False)
    spoil(good.copy(), 300).to_csv(src / "NQ_1s.csv", index=False)
    I.main()
    assert sqlite3.connect(db).execute("SELECT count(*) FROM csv_files").fetchone()[0] == 0
    out = pd.read_csv(addon / "ES_1s.csv")
    assert out["volume"].max() == 20 and len(out) == len(good)
    assert json.loads((addon / "_false_bars.jsonl").read_text())["file"] == "ES_1s.csv"


def test_tail_rows_drops_a_half_written_last_row(tmp_path):
    p = tmp_path / "NQ_1s.csv"
    sec_frame(50).to_csv(p, index=False)
    with open(p, "ab") as fh:
        fh.write(b"1797345999,7075,7")
    assert len(I._tail_rows(str(p), nbytes=10 ** 6)) == 50
    assert 0 < len(I._tail_rows(str(p), nbytes=300)) < 50


def test_chart_reads_one_day_of_the_raw_file(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "RAW_1S_DIR", str(tmp_path))
    assert B.raw_1s_master("NQ") is None and B._chart_master("NQ", "1s", "eth") is None
    day = int(pd.Timestamp("2026-12-15 00:00", tz="US/Eastern").timestamp())
    parts = [sec_frame(120, day - 3600), sec_frame(120, day + 36000), sec_frame(120, day + 86400 + 600)]
    pd.concat(parts).to_csv(tmp_path / "NQ_1s.csv", index=False)
    m = B._chart_master("MNQ", "1s", "eth")
    assert m["instrument"] == "NQ" and m["source"] == "nt_capture_1s"
    r = B.load_session_bars(".", {"instrument": "MNQ", "timeframe": "1s", "session": "eth",
                                  "entry_time": "2026-12-15 12:00", "exit_time": None, "pad_sessions": 3},
                            log=lambda *a: None)
    assert r["ok"] and len(r["bars"]) == 120
    assert {b["t"][:10] for b in r["bars"]} == {"2026-12-15"} and r["bars"][0]["t"] == "2026-12-15 10:00:00"


def test_archive_moves_old_months_to_drive_and_keeps_90_days(tmp_path):
    from datetime import datetime, timezone
    from tools import archive_1s as A
    src, to = tmp_path / "addon", tmp_path / "drive"
    src.mkdir()
    sep = int(datetime(2026, 8, 15, tzinfo=timezone.utc).timestamp())
    dec = int(datetime(2026, 12, 20, tzinfo=timezone.utc).timestamp())
    pd.concat([sec_frame(30, sep), sec_frame(30, dec)]).to_csv(src / "NQ_1s.csv", index=False)
    today = datetime(2026, 12, 23, tzinfo=timezone.utc)
    dry = A.archive(str(src), str(to), 90, apply=False, today=today)
    assert dry["files"]["NQ_1s.csv"] == {"months": {"2026-08": 30}, "kept": 30} and not to.exists()
    rep = A.archive(str(src), str(to), 90, apply=True, today=today, check_nt=False, log=lambda m: None)
    assert rep["ok"] and len(pd.read_csv(src / "NQ_1s.csv")) == 30
    assert len(pd.read_csv(to / "NQ_1s_2026-08.csv")) == 30
    again = A.archive(str(src), str(to), 90, apply=True, today=today, check_nt=False, log=lambda m: None)
    assert again["files"]["NQ_1s.csv"]["months"] == {} and len(pd.read_csv(to / "NQ_1s_2026-08.csv")) == 30
