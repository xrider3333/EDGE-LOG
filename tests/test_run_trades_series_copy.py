"""run_trades_series reads the run records from the copy EDGELOG_FS_MIRROR_DB names, never from the live store (board 408)."""
import json
import sqlite3

import pytest

from tools import run_trades_series as T


@pytest.fixture
def copy(tmp_path, monkeypatch):
    p = tmp_path / "copy.db"
    con = sqlite3.connect(str(p))
    con.execute("create table docs(path text, coll text, id text, data text)")
    con.execute("insert into docs values('runs/7','runs','7',?)", (json.dumps({"strategy": "X.py", "note": "from the copy"}),))
    con.execute("insert into docs values('meta/run_series_req','meta','run_series_req',?)", (json.dumps({"runs": ["7"]}),))
    con.commit()
    con.close()
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(p))
    return p


def test_the_record_comes_from_the_copy(copy):
    snap = T._run_ref(T._records_db(), 7).get()
    assert snap.exists and snap.to_dict()["note"] == "from the copy"
    assert T.requested_runs(T._records_db()) == [7]


def test_a_run_the_copy_lacks_is_no_doc(copy):
    assert T.build_one(T._records_db(), 8, log=lambda *_: None)[0] == "nodoc"


def test_a_copy_is_never_written(copy):
    with pytest.raises(SystemExit):
        T.publish_refusal(T._records_db(), 7, "x")
    with pytest.raises(SystemExit):
        T.main(["7", "--write"])


def test_a_wrong_path_does_not_fall_back_to_the_live_store(monkeypatch, tmp_path):
    monkeypatch.setenv("EDGELOG_FS_MIRROR_DB", str(tmp_path / "none.db"))
    with pytest.raises(SystemExit):
        T._records_db()


def test_the_writer_of_other_tools_stays_the_live_store(copy, monkeypatch):
    """sizing_backfill --snapshot sets the variable and then stores its result through T._db()."""
    import firebase_admin
    from firebase_admin import credentials, firestore
    monkeypatch.setattr(T.os.path, "isfile", lambda p: True)
    monkeypatch.setattr(firebase_admin, "_apps", {"x": 1})
    monkeypatch.setattr(firestore, "client", lambda: "live")
    assert T._db() == "live"
