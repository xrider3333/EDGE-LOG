"""Board 334: the family-seat luck line. Synthetic data only."""
import json
import math
import sqlite3

import numpy as np
import pytest

from augur_engine import luck_seat as LS

TAB = {"built": "2026-12-21", "data_to": "2025-06-30", "method": "m",
       "seats": {"ORB": {"instruments": ["NQ", "ES"], "weeks": 786, "tries": 33431, "sampled": 1310,
                         "r_min": 133.0, "n95": 312.38}}}


def _day(s):
    return int(np.datetime64(s, "D").astype(int))


def test_z_needed_matches_the_published_figures():
    # article, 252 days = one year: 6.0 / 9.8 / 50 tries need 2.63 / 2.79 / 3.28
    assert [round(LS.z_needed(n), 2) for n in (6.0, 9.8, 50)] == [2.63, 2.79, 3.28]
    assert LS.z_needed(33431) == pytest.approx(4.81, abs=0.01)


def test_seat_lookup_prints_nothing_without_a_row():
    assert LS.seat_of(TAB, "ORB", "NQ")
    assert LS.seat_of(TAB, "ORB", "GC") is None
    assert LS.seat_of(TAB, "VWAP", "NQ") is None
    assert LS.seat_of(TAB, None, None) is None


@pytest.mark.parametrize("sharpe,word,mid", [(1.30, "passes", True), (0.99, "depends", True),
                                             (0.93, "depends", False), (0.86, "fails", False), (-2.0, "fails", False)])
def test_reading_words(sharpe, word, mid):
    r = LS.reading(TAB, "ORB", TAB["seats"]["ORB"], sharpe, 786)
    assert (r["reading"], r["mid_ok"]) == (word, mid)
    assert (round(r["need_low"], 2), round(r["need_mid"], 2), round(r["need_high"], 2)) == (0.91, 0.97, 1.24)
    assert r["warning_only"] is True and r["tries_from"] == "table"


def test_new_runs_raise_the_count_and_a_short_store_never_lowers_it():
    row = TAB["seats"]["ORB"]
    up, low = LS.reading(TAB, "ORB", row, 1.0, 786, 40000), LS.reading(TAB, "ORB", row, 1.0, 786, 12)
    assert (up["tries"], up["tries_from"]) == (40000, "store")
    assert (low["tries"], low["tries_from"]) == (33431, "table")
    assert up["need_high"] > low["need_high"] and up["need_low"] == low["need_low"]


def test_weekly_sharpe_counts_flat_weeks_and_drops_part_weeks():
    first, last = _day("2010-06-07"), _day("2025-06-30")
    g = np.random.default_rng(1)
    w = g.normal(1, 5, 786)
    w[::3] = 0.0
    days = first + 7 * np.arange(786) + 2
    s, n = LS.weekly_sharpe(np.r_[days, last, first - 1], np.r_[w, 999.0, 999.0], first, last)
    assert n == 786
    assert s == pytest.approx(w.mean() / w.std(ddof=1) * math.sqrt(365.25 / 7))
    assert LS.weekly_sharpe(days, w, _day("2016-01-04"), last)[1] == 495
    assert LS.weekly_sharpe(days, w, last - 100, last) is None


def test_store_count(tmp_path):
    db = tmp_path / "m.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE docs(coll TEXT, id TEXT, data TEXT)")
    for i, (f, m, n) in enumerate([("ORB", "NQ", 10), ("ORB", "ES", 5), ("ORB", "GC", 99), ("TTM", "ES", 7), ("ORB", "NQ", None)]):
        con.execute("INSERT INTO docs VALUES('runs',?,?)", (str(i), json.dumps({"famKey": f, "instrument": m, "n_evaluated": n})))
    con.commit()
    con.close()
    assert LS.tries_in_store("ORB", ["NQ", "ES"], str(db)) == 15
    assert LS.tries_in_store("DISC", ["NQ"], str(db)) is None
    assert LS.tries_in_store("ORB", ["NQ"], str(tmp_path / "none.db")) is None


def test_shipped_table_is_whole():
    t = LS.load_table()
    assert set(t["seats"]) == {"NOISE", "ORB", "ENGU-Q", "TTM", "DISC", "PICK6"}
    for r in t["seats"].values():
        assert 1 <= r["r_min"] <= r["n95"] <= r["tries"] and r["instruments"]


def test_no_gate_reads_it():
    import inspect
    from augur_engine import validate
    assert "luck_seat" not in inspect.getsource(validate)
