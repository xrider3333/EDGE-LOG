"""The trial cache keeps one connection per thread (2027-01-02): same file, same rows, no open and close per trial."""
import os
import sqlite3
import subprocess
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from augur_engine import trial_cache as TC

KW = dict(strategy_file_sha="s", master_id="m", engine_epoch=1)


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    TC.release()
    monkeypatch.setenv("AUGUR_TRIAL_CACHE_DB", str(tmp_path / "t.db"))
    monkeypatch.delenv("AUGUR_CACHE_HOLD", raising=False)
    yield
    TC.release()


def _count_opens(monkeypatch):
    n, real = [], TC._conn
    monkeypatch.setattr(TC, "_conn", lambda: (n.append(1), real())[1])
    return n


def test_one_open_for_many_trials_and_every_row_is_there(monkeypatch):
    n = _count_opens(monkeypatch)
    for i in range(50):
        assert TC.get("k%d" % i) is None
        TC.put("k%d" % i, {"total_pnl": i * 1.1, "n": i}, **KW)
    assert len(n) == 1
    con = sqlite3.connect(os.environ["AUGUR_TRIAL_CACHE_DB"])        # another reader sees them at once
    assert con.execute("SELECT COUNT(*) FROM trial_cache").fetchone()[0] == 50
    con.close()
    assert TC.get("k7") == {"total_pnl": 7 * 1.1, "n": 7}


def test_the_way_back_opens_per_call_and_reads_the_same_rows(monkeypatch):
    TC.put("a", {"x": 1.25}, **KW)
    TC.release()
    monkeypatch.setenv("AUGUR_CACHE_HOLD", "0")
    n = _count_opens(monkeypatch)
    assert TC.get("a") == {"x": 1.25}
    TC.put("b", {"x": 2.5}, **KW)
    assert len(n) == 2
    monkeypatch.delenv("AUGUR_CACHE_HOLD")
    assert TC.get("b") == {"x": 2.5}


def test_a_new_path_and_a_release_let_go_of_the_old_file(tmp_path, monkeypatch):
    old = os.environ["AUGUR_TRIAL_CACHE_DB"]
    TC.put("a", {"x": 1}, **KW)
    monkeypatch.setenv("AUGUR_TRIAL_CACHE_DB", str(tmp_path / "u.db"))
    assert TC.get("a") is None
    os.remove(old)                                                    # Windows refuses this while it is open
    TC.release()
    os.remove(str(tmp_path / "u.db"))


def test_an_error_drops_the_connection_and_the_next_call_works():
    TC.put("a", {"x": 1}, **KW)
    TC._HELD.h[2].close()                                             # broken under us
    assert TC.get("a") is None                                        # a miss, never an error
    assert TC.get("a") == {"x": 1}


def test_threads_and_processes_write_side_by_side():
    def work(t):
        for i in range(40):
            TC.put("t%d_%d" % (t, i), {"v": i}, **KW)
        TC.release()
    T = [threading.Thread(target=work, args=(t,)) for t in range(3)]
    code = ("import sys;sys.path.insert(0,%r)\nfrom augur_engine import trial_cache as T\n"
            "for i in range(40):T.put('p%%d'%%i,{'v':i},strategy_file_sha='s',master_id='m',engine_epoch=1)"
            % os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    p = subprocess.Popen([sys.executable, "-c", code])
    [t.start() for t in T]
    [t.join() for t in T]
    assert p.wait(60) == 0
    con = sqlite3.connect(os.environ["AUGUR_TRIAL_CACHE_DB"])
    assert con.execute("SELECT COUNT(*) FROM trial_cache").fetchone()[0] == 160
    con.close()
