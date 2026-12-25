"""Chart back-adjust (owner 12-20, TradingView B-ADJ) and the chart sidebar extras shipped with it: Notes / Trades
panels, numbered notes with a snapshot, the trade connector line, and the studies fold remembered per chart."""
import os

import pytest

from api import bars as B

HTML = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()


def _bars_1m(day, hhmm_list, px):
    return [{"t": "%s %s" % (day, hm), "o": p, "h": p + 1, "l": p - 1, "c": p, "v": 1} for hm, p in zip(hhmm_list, px)]


def _shift_at(meta, i):
    for end, s in meta["runs"]:
        if i < end:
            return s
    raise AssertionError("index past the runs")


def test_es_1214_switch_takes_the_gap_out_of_1m():
    # ES rolled 2026-12-14 05:31 ET (offset 63.75, tools/data/rolls_ES.csv): before it the bars get +63.75, from it 0.
    hm = ["05:29", "05:30", "05:31", "05:32"]
    bars = _bars_1m("2026-12-14", hm, [7075.25, 7078.75, 7147.0, 7144.5])
    m = B.chart_back_adjust("ES", "1m", bars, log=lambda *a: None)
    assert m and m["root"] == "ES"
    assert _shift_at(m, 0) == 63.75 and _shift_at(m, 1) == 63.75
    assert _shift_at(m, 2) == 0 and _shift_at(m, 3) == 0
    assert bars[1]["c"] + _shift_at(m, 1) == 7142.5          # the 05:30 close, next to the 05:31 open 7147.0
    assert m["fix"] == {}
    assert any(r[0] == "2026-12-14 05:31" and r[1] == 63.75 for r in m["rolls"])
    assert bars[1]["c"] == 7078.75                             # the bars themselves stay the real traded prices


def test_bar_a_switch_falls_inside_is_rebuilt(monkeypatch):
    bars = [{"t": "2026-12-14 05:25", "o": 7085.75, "h": 7090.25, "l": 7073.75, "c": 7075.25, "v": 1},
            {"t": "2026-12-14 05:30", "o": 7075.75, "h": 7147.25, "l": 7075.5, "c": 7142.75, "v": 1},
            {"t": "2026-12-14 05:35", "o": 7142.75, "h": 7145.5, "l": 7141.25, "c": 7142.75, "v": 1}]
    seen = []
    monkeypatch.setattr(B, "_rebuild_from_1m", lambda root, inst, t0, tf, log: seen.append((root, tf)) or [7139.5, 7147.25, 7139.25, 7142.75])
    m = B.chart_back_adjust("ES", "5m", bars, log=lambda *a: None)
    assert seen == [("ES", 300)]
    assert m["fix"] == {"1": [7139.5, 7147.25, 7139.25, 7142.75]}
    assert _shift_at(m, 0) == 63.75 and _shift_at(m, 2) == 0
    # no 1-minute bars: the body on each side of the switch, no wick
    monkeypatch.setattr(B, "_rebuild_from_1m", lambda *a: None)
    m2 = B.chart_back_adjust("ES", "5m", bars, log=lambda *a: None)
    assert m2["fix"]["1"] == [7139.5, 7142.75, 7139.5, 7142.75]


def test_10s_bar_already_on_the_new_contract_is_not_shifted(monkeypatch):
    # no 1-minute reference: the nc flag (the capture already on the new contract) undoes the switch for that bar
    monkeypatch.setattr(B, "find_master", lambda *a, **k: None)
    bars = [{"t": "2026-12-14 05:20:00", "o": 7157, "h": 7157.5, "l": 7157, "c": 7157, "v": 1, "nc": 1},
            {"t": "2026-12-14 05:20:10", "o": 7092, "h": 7093, "l": 7091, "c": 7092, "v": 1}]
    m = B.chart_back_adjust("ES", "10s", bars, log=lambda *a: None)
    assert _shift_at(m, 0) == 0 and _shift_at(m, 1) == 63.75


def test_not_a_future_or_bad_timeframe_gives_none():
    bars = _bars_1m("2026-12-14", ["05:30"], [500.0])
    assert B.chart_back_adjust("QQQ", "1m", bars, log=lambda *a: None) is None
    assert B.chart_back_adjust("ES", "zz", bars, log=lambda *a: None) is None
    assert B.chart_back_adjust("ES", "1m", [], log=lambda *a: None) is None


def test_finish_passes_the_timeframe():
    assert B._finish.__code__.co_varnames.count("timeframe") == 1
    src = open(B.__file__, encoding="utf-8").read()
    assert src.count('meta["badj"]') == 2                   # intraday bars and the ready-made days (agg td)
    assert "(r.meta&&r.meta.agg==='td')?baBars(r):baTd(r)" in HTML


def test_adj_toggle_is_on_by_default_and_remembered():
    assert "const baOn=()=>!(MC.cfg&&MC.cfg.adj===false)" in HTML
    assert "if(c.adj===false)d.adj=false;" in HTML
    assert "adj:MC.cfg.adj!==false" in HTML
    assert "data-mcadj" in HTML and "mcAdj();" in HTML
    assert "MC.cfg.adj=!baOn();mcSave();" in HTML


def test_notes_and_trades_panels_in_the_right_sidebar():
    assert "['wl','al','ot','nt','tr'].map(" in HTML
    assert "if(['','wl','al','ot','nt','tr'].indexOf(o.p)>=0)R.p=o.p;" in HTML
    assert "cur==='nt'?cnPanelHtml():(cur==='tr'?mcTrHtml():mcRlOtHtml())" in HTML
    i = HTML.index("const mcTrHtml=()=>")
    body = HTML[i:HTML.index("const mcTrGo=", i)]
    assert "data-mctrgo" in body and "data-mctrall" in body and "esc(sy)" in body
    # read-only, no new read: the LEDGER's own trades list
    i = HTML.index("const mcTrAll=()=>")
    assert "window._hmCandleRow" in HTML[i:i + 600] and ".get(" not in HTML[i:i + 600]


def test_notes_are_numbered_and_snapshotted():
    assert "const cnNumsOf=N=>" in HTML
    assert "seq:cnHw()" in HTML
    assert "x.snap=cnSnapOf(P)" in HTML                            # the snapshot: what the note's own workspace starts from
    assert "data-mcnlsnap" not in HTML and "MC.snapV" not in HTML  # "as saved" + Back became the item workspace (test_chart_item_workspace)
    # the note box saves the real traded price
    assert "v[k]=s===''?null:baR2(+s-sA);" in HTML


def test_trade_connector_follows_the_adjustment():
    i = HTML.index("const mcTConn=(P,g,xOf,pw,ph)=>")
    body = HTML[i:HTML.index("window._mcConn=", i)]
    assert "baFit(P,B[i],x._et,x._ep)" in body and "setLineDash([5,4])" in body
    assert "win?th.green:" in body


def test_studies_fold_is_saved_per_chart():
    assert "legC:typeof P.legCs==='boolean'?P.legCs:" in HTML
    assert "if(p&&typeof p.legC==='boolean')d.panes[i].legC=p.legC" in HTML
    i = HTML.index("if(P.legC==null)P.legC=")
    assert "(P.el.clientHeight||0)<300" in HTML[i:i + 80]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))


def test_notes_and_trades_panels_toggle_their_marks():
    assert "L=mcRlCur()==='nt'?cnFor(P):[]" in HTML
    assert "if(!trOn)mk=[]" in HTML
    assert "const L=trOn?mcTrds(P).slice():[];" in HTML
    assert "MC.trNum=num0" in HTML and "r._tf&&TFMIN[r._tf]" in HTML
    assert "mcVis().forEach(P=>{try{mcMkDraw(P);P.dirty=true;}catch(_e){}});};" in HTML   # the marks only, not a full redraw (speed sweep round 2)
