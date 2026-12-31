"""12-27 (owner's yes to question 26): the paper pages keep their first trades and say where a leg's own data ends.

  * api/paper.run_shadow must not load from "today - 150 days" once that is later than PAPER_START - 150 days: the replay
    then no longer reaches the first August trades and _prune deletes them from the store;
  * tools/book_asif_series.side_file_end reads the last day of a strategy's pinned side file (DEFROT #518 made no trade
    after 2026-06-30 while its row said the data ran to December), and an unreadable file never raises.
Synthetic only: no master, no 10 s file, no Firestore.
"""
import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
from api import paper                   # noqa: E402
import book_asif_series as b            # noqa: E402


class _Stop(Exception):
    pass


def _start(monkeypatch, today, **leg):
    seen = {}

    def load(master, date_from=None, date_to=None):
        seen["from"] = date_from
        raise _Stop()
    monkeypatch.setattr(paper, "find_master", lambda *a, **k: {"name": "fake"})
    monkeypatch.setattr(paper, "load_master_arrays", load)
    monkeypatch.setattr(paper, "_log", lambda *a, **k: None)
    paper.run_shadow(dict({"key": "T", "instrument": "NQ", "timeframe": "1m", "session": "eth"}, **leg), today)
    return seen["from"]


@pytest.mark.parametrize("today, want", [
    ("2026-08-11", "2026-03-14"),           # the first paper day: as before
    ("2026-12-28", "2026-03-14"),           # was 2026-07-31: two trades of ENGUQ_335_VC fell out
    ("2027-01-04", "2026-03-14"),           # was 2026-08-07
    ("2028-06-01", "2026-03-14"),
    ("2026-08-01", "2026-03-04"),           # a replay of a day before the start keeps its own 150 days
])
def test_the_start_stays_early_enough_for_the_first_paper_trades(monkeypatch, today, want):
    assert _start(monkeypatch, today) == want


def test_a_gated_leg_keeps_its_full_history(monkeypatch):
    assert _start(monkeypatch, "2027-01-04", history_from="2010-06-07") == "2010-06-07"


def _strategy(tmp_path, monkeypatch, panel):
    f = tmp_path / "S.py"
    f.write_text("PANEL_PATH = %r\n" % str(panel) if panel else "X = 1\n", encoding="utf-8")
    monkeypatch.setattr(b, "_strategy_path", lambda s: str(f))
    return {"strategy": "S.py"}


def test_side_file_end_reads_the_last_day(tmp_path, monkeypatch):
    p = tmp_path / "panel.npz"
    np.savez(p, dates=np.array([20260629, 20260630]))
    spec = _strategy(tmp_path, monkeypatch, p)
    assert b.side_file_end(spec) == "2026-06-30"
    assert b.side_file_end(dict(spec, panel_ext={"path": "newer.npz"})) is None     # a newer panel is in use


def test_side_file_end_never_raises(tmp_path, monkeypatch):
    bad = tmp_path / "bad.npz"
    bad.write_bytes(b"not a zip")
    for panel in (bad, tmp_path / "missing.npz", None):
        assert b.side_file_end(_strategy(tmp_path, monkeypatch, panel)) is None


def test_a_leg_whose_own_file_ended_raises_no_daily_alarm(capsys):
    own = {"stale": "x", "data_end": "2026-06-30", "own_end": "2026-06-30"}
    b.stale_alarm({"OPUS107a": own}, "2026-12-28", False)
    assert "STALE" not in capsys.readouterr().out
    b.stale_alarm({"OPUS107a": own, "ORB234": {"stale": "x", "data_end": "2026-12-20"}}, "2026-12-28", False)
    out = capsys.readouterr().out
    assert "1 leg(s)" in out and "ORB234" in out and "OPUS107a" not in out


def test_a_leg_that_lost_its_newer_panel_still_alarms(tmp_path, monkeypatch, capsys):
    p = tmp_path / "panel.npz"
    np.savez(p, dates=np.array([20260630]))
    spec = _strategy(tmp_path, monkeypatch, p)
    assert b.side_end_fields(spec, "2026-12-24") == {"data_end": "2026-06-30", "own_end": "2026-06-30"}
    assert b.side_end_fields(spec, "2026-06-30") == {}
    lost = b.side_end_fields(dict(spec, panel_ext={}), "2026-12-24")        # PICK6 / OPUS86a with the newer file gone
    assert lost == {"data_end": "2026-06-30"}
    b.stale_alarm({"PICK6": dict(lost, stale="x")}, "2026-12-28", False)
    assert "PICK6 2026-06-30" in capsys.readouterr().out


def test_every_leg_with_a_newer_panel_is_marked_as_such(monkeypatch):
    monkeypatch.setattr(b, "panel_ext_info", lambda *a, **k: {})            # the newer file is missing
    # the runs' own market and cost, so that no PC needs the run cache or a key file for this
    files = {511: "MISC_EODREV_1_2.py", 526: "MISC_AUCHABIT_1_0.py", 541: "MISC_GLDNIGHT_1_0.py",
             518: "MISC_DEFROT_1_0.py"}
    monkeypatch.setattr(b, "run_doc", lambda rid, *a, **k: {
        "strategy": files[rid], "instrument": {541: "GLD", 518: "NQ"}.get(rid, "SPY"), "timeframe": "5m",
        "source_name": "SPY 5m (Alpaca RTH)", "cost_pts": 0.533 if rid == 518 else 0.0,
        "multiplier": 20.0 if rid == 518 else 1.0, "best_params": {"notional": 100000}})
    for leg in b._PANEL_EXT:
        assert b.leg_spec(leg, {"strategy": "S.py", "params": {}}).get("panel_ext") == {}
