"""A run that was repeated with corrected prices or rules is never played again from its saved settings (board 414, 30 Dec):
its stored trade list is served as it is, and without one the answer says so. Same for the look-alike scan and the gate views."""
import csv
import json
import os
import sqlite3

import pytest

import api.blotter as B
import api.configs as CF
import api.similar as S

PAY = {"instrument": "NQ", "timeframe": "5m", "strategy": "SIZED.py", "params": {"a": 1}, "cost_pts": 1.0}


@pytest.fixture
def box(monkeypatch, tmp_path):
    db = tmp_path / "mirror.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE docs(path TEXT PRIMARY KEY, data TEXT)")
    for i, d in ((1, {"repaired": {"on": "2026-12-30"}}), (2, {"corrected_1227": {"on": "2026-12-27"}}),
                 (3, {"corrected_1230": {"on": "2026-12-30"}}), (4, {"repaired": {}}), (5, {})):
        con.execute("INSERT INTO docs VALUES(?,?)", ("runs/%d" % i, json.dumps(d)))
    con.commit()
    con.close()
    root = tmp_path / "repo"
    (root / "augur_strategies").mkdir(parents=True)
    (root / "augur_strategies" / "SIZED.py").write_text('out["trade_sizes"] = sizes\n', encoding="utf-8")
    monkeypatch.setattr(B, "_store_db", lambda: str(db))
    monkeypatch.setattr(B, "blotter_dir", lambda: str(tmp_path / "blotters"))
    played = []
    row = dict.fromkeys(B.FIELDS, 1)
    monkeypatch.setattr(B, "champion_blotter", lambda *a, **k: (played.append(1), ([row], {"master": "m"}))[1])
    return str(root), tmp_path, played


def ask(root, rid, **kw):
    return B.load_blotter_rows(root, dict(PAY, run_id=rid, **kw), log=lambda *a: None)


@pytest.mark.parametrize("rid", [1, "2", 3])
def test_no_stored_list_is_said_and_nothing_is_played_or_saved(box, rid):
    root, tmp, played = box
    out = ask(root, rid)
    assert out == {"ok": False, "error": B.REPEATED_LIST}
    assert not played and not os.path.exists(tmp / "blotters")


@pytest.mark.parametrize("rid", [4, 5, 6])
def test_every_other_run_is_built_as_before(box, rid):
    root, _, played = box
    assert ask(root, rid)["ok"] and played


def test_an_old_stored_list_is_served_as_it_is(box):
    root, tmp, played = box
    os.makedirs(tmp / "blotters")
    for rid in (1, 5):
        with open(tmp / "blotters" / ("run%d_NQ_5m.csv" % rid), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["trade_no", "pnl_usd"])      # no size, stop or exit-line column
            w.writeheader()
            w.writerow({"trade_no": 1, "pnl_usd": 7})
    out = ask(root, 1)
    assert out["ok"] and not out.get("regenerated") and out["rows"][0]["pnl_usd"] == "7" and not played
    assert ask(root, 5).get("regenerated") and played                     # the same old list of a normal run is rebuilt


def test_a_store_that_cannot_be_read_plays_nothing(box, monkeypatch, tmp_path):
    root, _, played = box
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database" * 100)
    monkeypatch.setattr(B, "_store_db", lambda: str(bad))
    assert ask(root, 5)["error"] == B.REPEATED_LIST and not played


def test_no_store_on_this_machine_changes_nothing(box, monkeypatch):
    root, _, played = box
    monkeypatch.setattr(B, "_store_db", lambda: None)
    assert ask(root, 1)["ok"] and played


def test_look_alike_and_gate_views_refuse_too(box):
    root, _, _ = box
    want = {"ok": False, "error": B.REPEATED_PLAY}
    assert S.find_similar_setups(root, dict(PAY, run_id=1), log=lambda *a: None) == want
    assert CF.load_config_trades(root, dict(PAY, run_id=1, config="gate"), log=lambda *a: None) == want
