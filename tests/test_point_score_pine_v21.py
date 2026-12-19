# -*- coding: utf-8 -*-
"""Static checks on pine/POINT_SCORE_2_1.pine (owner 2026-12-19: looks A + B). TradingView is the only Pine compiler, so
these pin the display contract and that the score / alerts / parity export are still v1.4's."""
import re

from test_point_score_pine_v2 import V1, V2, _between, _src

V21 = V2.replace("2_0", "2_1")


def _open_string(line):
    q, j = None, 0
    while j < len(line):
        c = line[j]
        if q:
            if c == "\\":
                j += 1
            elif c == q:
                q = None
        elif c in "\"'":
            q = c
        elif line[j:j + 2] == "//":
            return False
        j += 1
    return q is not None


def test_no_string_runs_over_a_line_end():
    # v2.0 had one (a raw line break inside a tooltip): TradingView refuses to compile it
    for p in (V1, V2, V21):
        assert [i for i, ln in enumerate(_src(p).split("\n"), 1) if _open_string(ln)] == []


def test_own_pane_and_chart_marks():
    s = _src(V21)
    assert 'indicator("EDGELOG Point Score 2.1", shorttitle = "POINTS", overlay = false,' in s
    assert s.count("force_overlay = true") == 7      # 2 labels, strip, 3 lines, table: all on the candles
    assert 'input.string("One line per side", "Display"' in s
    strip = _between(s, "// -- v2.1 look B", "// v2.1 look A")
    assert "force_overlay" not in strip and strip.count("plot.style_columns") == 2 and "data_window" not in strip


def test_both_sides_always_show():
    t = _between(_src(V21), 'if layout == "One line per side"', 'else if layout == "Plain words"')
    assert "f_lineRow(tb, 0, tL, true)" in t and "f_lineRow(tb, 1, tS, false)" in t and "snapLong" not in t


def test_score_alerts_and_export_unchanged():
    a, b = _src(V1), _src(V21)
    core = ("// -- Constants", "// -- Short names")
    assert _between(a, *core) == _between(b, *core)
    b_al = _between(b, "// -- Alerts", "// -- v2.0 optional chart marks")
    assert _between(a, "// -- Alerts", "// -- Table: the 1-minute bar") == b_al


def test_brackets_balance():
    s = re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', _src(V21))
    s = re.sub(r"//[^\n]*", "", s)
    for a, b in ("()", "[]"):
        assert s.count(a) == s.count(b)
