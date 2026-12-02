"""board 205: the parity check skips NO_FILL for legs switched off on the box (qqq_exec/config.json
legs_off) and reports each withdrawn-but-ordered (VOID_ORDERED) row once, not every night."""
import datetime as dt
import json
import os

from api import ntfy_push
from tools import live_parity_check as LP


def test_legs_off_reads_the_box_config(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"legs_off": ["DIP", "noise545"]}))
    assert LP.legs_off(str(tmp_path)) == ["DIP", "NOISE545"]
    assert LP.legs_off(str(tmp_path / "missing")) == []


def test_off_matches_family_and_engine_key():
    off = ["DIP", "NOISE545"]
    assert LP.is_off("DIP_424", off)
    assert LP.is_off("DIP_424", off, exec_leg="DIP_424_3")
    assert LP.is_off("NOISE_545", off)
    assert not LP.is_off("NOISE_382", off)
    assert not LP.is_off("ORB_R6", off)
    assert not LP.is_off("DIP_424", [])


def _void(tid):
    return LP._finding("VOID_ORDERED", "ENGUQ_335", "VOID_ENTRY", "long", None,
                       dt.datetime(2026, 9, 15, 10, 0), "x", trade_id=tid)


def test_void_ordered_is_reported_once(tmp_path):
    out = str(tmp_path)
    other = LP._finding("UNREADABLE", None, None, None, None, None, "y")
    d1, d2 = dt.date(2026, 11, 30), dt.date(2026, 12, 1)
    first = LP.void_first_seen([_void("a"), other], out, d1)
    assert [f["kind"] for f in first] == ["VOID_ORDERED", "UNREADABLE"]
    # a same-day re-run still sees it (the once-a-day push compares the same ids)
    assert len(LP.void_first_seen([_void("a")], out, d1)) == 1
    # the next night it is gone; a NEW void row is still reported
    nxt = LP.void_first_seen([_void("a"), _void("b")], out, d2)
    assert [f["trade_id"] for f in nxt] == ["b"]
    assert os.path.exists(os.path.join(out, "void_reported.json"))


def test_parity_push_is_three_plain_lines():
    f = LP._finding("NO_FILL", "ORB_R6", "ENTRY", "long", None, dt.datetime(2026, 12, 1, 9, 40), "z")
    note = LP.build_push([f])
    assert ntfy_push.lint_simple(note) == [], ntfy_push.lint_simple(note)
    lines = note["message"].split("\n")
    assert lines[1].startswith("Trading: AFFECTED - ") and lines[2].startswith("You: ")
