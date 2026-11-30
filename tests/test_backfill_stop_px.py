"""tools/backfill_stop_px.py (board 202): exact-match only, never guesses."""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sp = importlib.util.spec_from_file_location("_bfs", os.path.join(ROOT, "tools", "backfill_stop_px.py"))
B = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(B)

TR = [{"side": "long", "entry_time": "2026-10-01T10:45:00-04:00", "levels": {"stop_px": 590.12}},
      {"side": "short", "entry_time": "2026-10-01T13:00:00-04:00", "levels": None}]


def test_exact_time_and_side_match():
    assert B.match_stop(TR, "2026-10-01T10:45:00-04:00", "long") == 590.12


def test_wrong_side_or_time_is_blank():
    assert B.match_stop(TR, "2026-10-01T10:45:00-04:00", "short") is None
    assert B.match_stop(TR, "2026-10-01T10:50:00-04:00", "long") is None


def test_no_levels_is_blank():
    assert B.match_stop(TR, "2026-10-01T13:00:00-04:00", "short") is None


def test_missing_rows_picks_only_blank_entries(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text("leg,event,stop_px,trade_id\nNOISE_382,ENTRY,,a\nNOISE_382,ENTRY,600.1,b\n"
                 "NOISE_382,EXIT,,a\nORB_R6,ENTRY,,c\n")
    assert [r["trade_id"] for r in B.missing_rows(str(p), "NOISE_382")] == ["a"]


def test_write_json_merges_exact_only(tmp_path):
    import json
    p = tmp_path / "sb.json"
    p.write_text(json.dumps({"old": {"stop_px": 1.0, "risk_ps": 2.0}}))
    B.write_json(str(p), [{"trade_id": "a", "match": "exact", "stop_px": 600.5, "risk_ps": 7.25},
                          {"trade_id": "b", "match": "none", "stop_px": "", "risk_ps": ""}])
    d = json.loads(p.read_text())
    assert d == {"old": {"stop_px": 1.0, "risk_ps": 2.0}, "a": {"stop_px": 600.5, "risk_ps": 7.25}}


def test_qqq_exec_stop_backfill_reader(tmp_path):
    import json
    import api.qqq_exec as qe
    p = tmp_path / "sb.json"
    assert qe._stop_backfill(str(p), log=lambda *_: None) == {}
    p.write_text(json.dumps({"t1": {"stop_px": 600.5, "risk_ps": 7.25}, "t2": {"stop_px": ""}, "t3": 5}))
    assert qe._stop_backfill(str(p), log=lambda *_: None) == {"t1": {"stop_px": 600.5, "risk_ps": 7.25}}
    p.write_text("{bad")
    assert qe._stop_backfill(str(p), log=lambda *_: None) == {}
