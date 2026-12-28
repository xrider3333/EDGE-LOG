"""Board 417: a busy price-file registry costs a short wait or one named row, never the rest of the pass."""
import os
import sqlite3
import sys
import threading

import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from augur_engine import registry_write as W  # noqa: E402
import refresh_resampled_masters as R  # noqa: E402


@pytest.fixture
def reg(tmp_path, monkeypatch):
    p = str(tmp_path / "reg.db")
    con = sqlite3.connect(p)
    con.execute("create table csv_files (id, filename, rows, date_to)")
    con.executemany("insert into csv_files values (?,?,?,?)", [(1, "A.csv", 2, "2026-01-01"), (2, "B.csv", 2, "2026-01-01")])
    con.commit()
    monkeypatch.setattr(W, "running_programs", lambda: "other.py (pid 7)")
    lock = sqlite3.connect(p, isolation_level=None, check_same_thread=False)
    yield con, lock
    lock.close()
    con.close()


def upd(c):
    c.execute("update csv_files set rows=9 where id=1")


def test_it_waits_and_names_what_is_running(reg):
    con, lock = reg
    lock.execute("begin immediate")
    t = threading.Timer(0.6, lambda: lock.execute("rollback"))
    t.start()
    said = []
    assert W.registry_write(con, upd, "A.csv", log=said.append, tries=10, wait_s=0.3) is True
    t.join()
    assert con.execute("select rows from csv_files where id=1").fetchone()[0] == 9
    assert "other.py (pid 7)" in said[0] and "written after" in said[-1]


def test_still_locked_is_said_and_returned(reg):
    con, lock = reg
    lock.execute("begin immediate")
    said = []
    assert W.registry_write(con, upd, "A.csv", log=said.append, tries=2, wait_s=0.1) is False
    lock.execute("rollback")
    assert "FAILED A.csv" in said[-1] and not con.in_transaction
    assert con.execute("pragma busy_timeout").fetchone()[0] == 5000


def test_another_error_is_not_hidden(reg):
    with pytest.raises(sqlite3.OperationalError):
        W.registry_write(reg[0], lambda c: c.execute("update nothing set x=1"), "A.csv", tries=2, wait_s=0.1)


def _run(monkeypatch, tmp_path, new, rows=2):
    base = pd.DataFrame({"time": [1767366000, 1767366060], "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1})
    add = base.assign(time=base["time"] + 120)
    done = []

    def one(_up, master, _p, _m):
        path = str(tmp_path / master["filename"])
        full = base if new else pd.concat([base, add], ignore_index=True)
        full.to_csv(path, index=False)
        done.append(master["filename"])
        return ({"filename": master["filename"], "mpath": path, "master_id": master["id"]}, base,
                add if new else add.iloc[0:0])
    monkeypatch.setattr(R, "find_masters", lambda c: [({"id": i, "filename": f, "rows": rows}, {}, "grid")
                                                      for i, f in ((1, "A.csv"), (2, "B.csv"))])
    monkeypatch.setattr(R, "process_one", one)
    monkeypatch.setattr(R, "print_report", lambda *a: None)
    return done, R.main(["--db", str(tmp_path / "reg.db"), "--uploads", str(tmp_path), "--apply"])


def test_a_locked_row_does_not_stop_the_files_after_it(reg, tmp_path, monkeypatch, capsys):
    con, lock = reg
    monkeypatch.setattr(W, "TRIES", 1)
    monkeypatch.setattr(W, "WAIT_S", 0.1)
    lock.execute("begin immediate")
    done, rc = _run(monkeypatch, tmp_path, new=True)
    lock.execute("rollback")
    assert done == ["A.csv", "B.csv"] and rc == 1
    assert len(pd.read_csv(tmp_path / "B.csv")) == 4 and "A.csv, B.csv" in capsys.readouterr().out


def test_the_next_pass_sets_a_missed_row_right(reg, tmp_path, monkeypatch):
    con, _lock = reg
    _done, rc = _run(monkeypatch, tmp_path, new=False)
    assert not rc and con.execute("select rows, date_to from csv_files order by id").fetchall() == [(4, "2026-01-02")] * 2


def test_a_file_shorter_than_its_record_is_not_blessed(reg, tmp_path, monkeypatch):
    con, _lock = reg
    _run(monkeypatch, tmp_path, new=False, rows=100)
    assert con.execute("select rows from csv_files").fetchall() == [(2,), (2,)]


def test_the_adjusted_build_carries_on_after_a_locked_row(reg, tmp_path, monkeypatch, capsys):
    import build_adjusted_masters as B
    _con, lock = reg
    monkeypatch.setattr(W, "TRIES", 1)
    monkeypatch.setattr(W, "WAIT_S", 0.1)
    st = dict(rows=1, switches=0, estimated=0, synthetic=0, method="back", shift_oldest=0.0, shift_newest=0.0,
              first_et="a", last_et="b")
    monkeypatch.setattr(B, "noadj_masters", lambda c, roots: [
        {"filename": f, "instrument": "NQ", "timeframe": "5m"} for f in ("X.csv", "Y.csv")])
    monkeypatch.setattr(B, "build_one", lambda *a: (None, st))
    wrote = []
    monkeypatch.setattr(B, "write_atomic", lambda p, f: wrote.append(os.path.basename(p)))
    monkeypatch.setattr(B, "register", lambda c, fn, *a: (c.execute("update csv_files set rows=5"), ("updated", 1))[1])
    for f in ("X.csv", "Y.csv"):
        (tmp_path / f).write_text("x")
    argv = ["b", "--apply", "--no-refresh", "--db", str(tmp_path / "reg.db"), "--uploads", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", argv)
    lock.execute("begin immediate")
    try:
        rc = B.main()
    except TypeError:
        rc = B.main(argv[1:])
    lock.execute("rollback")
    assert len(wrote) == 2 and rc == 1 and "NOT updated" in capsys.readouterr().out
    assert B.main() == 0 and _con.execute("select rows from csv_files").fetchall() == [(5,), (5,)]
