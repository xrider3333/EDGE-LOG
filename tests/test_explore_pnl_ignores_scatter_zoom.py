"""The P&L chart under the Explore scatter draws every row the filters keep, never only the dots in the zoomed view (owner 2026-12-28)."""
import pathlib
S = (pathlib.Path(__file__).resolve().parents[1] / "index.html").read_text(encoding="utf-8")


def test_curve_gets_the_rows_from_before_the_zoom():
    assert S.count("+_reCurveBody(_ptsAll)") == 1 and "+_reCurveBody(pts)" not in S
    a = S.index("const _ptsAll=pts.slice();")
    assert a < S.index("window._reVwGeom={", a) < S.index("+_reCurveBody(_ptsAll)")


def test_held_copy_is_dropped_on_every_full_draw():
    a = S.index("const _reCurveBody=(pts)=>{")
    head = S[a:a + 900]
    assert head.index("return window._reCvHtml;") < head.index("window._reCvHtml='';")
