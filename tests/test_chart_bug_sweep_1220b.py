"""Chart viewer bug sweep 12-20, second round (after back-adjust, the Notes / Trades panels and the snapshots landed)."""
import os

import pandas as pd

from api import bars as B

HTML = open(os.path.join(os.path.dirname(__file__), "..", "index.html"), encoding="utf-8").read()


def _b10(t, o, c, nc=0):
    b = {"t": t, "o": o, "h": max(o, c) + 0.25, "l": min(o, c) - 0.25, "c": c, "v": 1}
    if nc:
        b["nc"] = 1
    return b


def _shift_at(meta, i):
    for end, s in meta["runs"]:
        if i < end:
            return s
    raise AssertionError("index past the runs")


def _ref(monkeypatch, rows, seen=None):
    """A 1-minute master of (New York time, close) rows for the 10-second reference read."""
    ix = pd.DatetimeIndex([r[0] for r in rows]).tz_localize("US/Eastern")
    cl = [r[1] for r in rows]

    def win(m, date_from, date_to, log=print):
        if seen is not None:
            seen.append((date_from, date_to))
        return {"index": ix, "open": cl, "high": cl, "low": cl, "close": cl, "volume": None}
    monkeypatch.setattr(B, "find_master", lambda *a, **k: {"filename": "x.csv"})
    monkeypatch.setattr(B, "_window_arrays", win)


def test_10s_bar_with_no_minute_reference_takes_its_neighbours_contract(monkeypatch):
    # ES 2026-12-11: the 10-second capture was already on the new contract (7160), the 1-minute master still on the old
    # one (7096.25, +63.75 back-adjusted = 7160). The master has no 14:18 minute: that bar must not jump 63.75 points.
    seen = []
    _ref(monkeypatch, [("2026-12-11 14:16", 7095.75), ("2026-12-11 14:17", 7096.25), ("2026-12-11 14:20", 7096.0)], seen)
    bars = [_b10("2026-12-11 14:17:40", 7161.25, 7161.25), _b10("2026-12-11 14:17:50", 7160.75, 7160.5),
            _b10("2026-12-11 14:18:00", 7161.0, 7159.75), _b10("2026-12-11 14:18:10", 7160.0, 7160.5)]
    m = B.chart_back_adjust("ES", "10s", bars, log=lambda *a: None)
    assert [_shift_at(m, i) for i in range(4)] == [0, 0, 0, 0]
    assert m["fix"] == {}
    # the reference read runs to the day after: a calendar day's evening belongs to the next session
    assert seen == [("2026-12-11", "2026-12-12")]


def test_10s_leading_bars_with_no_reference_follow_the_first_bar_that_has_one(monkeypatch):
    _ref(monkeypatch, [("2026-12-11 14:20", 7096.0)])
    bars = [_b10("2026-12-11 14:19:40", 7160.0, 7160.25), _b10("2026-12-11 14:19:50", 7160.25, 7160.0),
            _b10("2026-12-11 14:20:00", 7160.0, 7159.75)]
    m = B.chart_back_adjust("ES", "10s", bars, log=lambda *a: None)
    assert [_shift_at(m, i) for i in range(3)] == [0, 0, 0]


def test_10s_bar_the_capture_switches_inside_keeps_its_open_on_the_old_contract(monkeypatch):
    # 12-11 08:34:00 opened 7054 on the old contract and closed 7116 on the new one: drawn back-adjusted it is a small bar
    _ref(monkeypatch, [("2026-12-11 08:33", 7054.0), ("2026-12-11 08:34", 7052.25)])
    bars = [_b10("2026-12-11 08:33:50", 7054.25, 7054.0), _b10("2026-12-11 08:34:00", 7054.0, 7116.0),
            _b10("2026-12-11 08:34:10", 7116.0, 7115.5)]
    m = B.chart_back_adjust("ES", "10s", bars, log=lambda *a: None)
    assert [_shift_at(m, i) for i in range(3)] == [63.75, 0, 0]
    assert m["fix"] == {"1": [7117.75, 7117.75, 7116.0, 7116.0]}


def test_10s_bar_at_the_masters_in_bar_switch_is_not_split_when_the_capture_did_not_switch(monkeypatch):
    # ES 2026-09-14 11:30 (in-bar on the masters, +67.75; the capture rolled that evening): every 10-second bar here is
    # still the old contract, 131.5 below the back-adjusted line. The 11:30:00 bar drew as a false 67-point candle.
    _ref(monkeypatch, [("2026-09-14 11:29", 7612.0), ("2026-09-14 11:30", 7680.75), ("2026-09-14 11:31", 7678.75)])
    bars = [_b10("2026-09-14 11:29:50", 7612.0, 7612.0), _b10("2026-09-14 11:30:00", 7612.0, 7612.75),
            _b10("2026-09-14 11:30:10", 7612.75, 7613.0)]
    m = B.chart_back_adjust("ES", "10s", bars, log=lambda *a: None)
    assert [_shift_at(m, i) for i in range(3)] == [131.5, 131.5, 131.5]
    assert m["fix"] == {}


def test_oscillator_pane_order_is_restored_for_every_oscillator():
    assert "d.panes[i].oo=p.oo.filter(k=>k==='vol'||k==='price'||MC_OSC.indexOf(k)>=0);" in HTML


def test_oscillator_pane_order_is_restored_inside_a_note_or_trade_too():
    i = HTML.index("const mcWsCfg=")
    assert "p.oo=Array.isArray(q.oo)?q.oo.filter(k=>k==='vol'||k==='price'||MC_OSC.indexOf(k)>=0):[];" in HTML[i:i + 900]
    assert "['rsi','macd','stoch','vol','price'].indexOf(k)" not in HTML


def _paint():
    i = HTML.index("const mcPaintD0=")
    return HTML[i:HTML.index("const mcPaintAllD=", i)]


def test_text_tools_draw_with_their_text_tab_settings():
    # size, bold, italic and colour of the Text tab did nothing on Text, Note, Callout, Signpost, Comment, Price label, Anchored text
    p = _paint()
    assert "const tf=n=>(d.ti?'italic ':'')+(d.tb?'bold ':'')+(d.ts||n)+'px '+th.font,tk=n=>d.ts?Math.max(1,d.ts/n):1,tcol=def=>d.tc?mcDCol(d.tc):def;" in p
    assert "g.font=tf(12);g.fillStyle=tcol(th.text);g.textAlign='left';g.fillText(String(d.text||''),x,y);return;}" in p          # text
    assert "g.font=tf(11);const txt=String(d.text||p[0].v.toFixed(2))" in p and "g.fillStyle=tcol('#fff');g.textAlign='left';g.fillText(txt,x+13,y);" in p   # price label
    assert "g.font=tf(11);const k=tk(11),bh=20*k," in p and "g.fillStyle=tcol(d.t==='note'?th.text:'#fff');" in p                # note / callout / signpost
    assert "g.font=tf(12);const k=tk(12),txt=String(d.text||'')" in p                                                           # anchored text
    assert "g.font=tf(11);const k=tk(11),bh=22*k," in p                                                                         # comment
    # no text tool keeps a fixed font
    for fixed in ("g.font='11px '+th.font;const txt", "g.font='12px '+th.font;const txt", "g.font='12px '+th.font;g.fillStyle=th.text"):
        assert fixed not in p
    # the box you click on grows with the text
    i = HTML.index("const mcHit=")
    assert "const tk=d.ts?Math.max(1,d.ts/11):1;" in HTML[i:i + 4000]


def test_line_width_takes_effect_on_every_line_tool():
    # the width picked in a drawing's settings was ignored (always 1 px) on these tools
    p = _paint()
    assert "[[0,c,d.w||1.5],[2,rgba(c0,0.6),1],[-2,rgba(c0,0.6),1]].forEach" in p            # regression trend
    assert "g.fillRect(a,t,b-a,u-t);g.lineWidth=d.w||1;" in p                                # Gann box
    assert "Array.from({length:200},(_,i)=>i);g.lineWidth=d.w||1;" in p                      # fib time zone, cyclic lines
    assert "const xe=dx>0?pw:0;g.lineWidth=d.w||1;" in p                                     # fib fan, Gann fan
    assert "const R0=Math.hypot(x2-x1,y2-y1);g.lineWidth=d.w||1;" in p                       # fib circles
    assert "g.lineWidth=d.c?(d.w||1):1;" not in p                                            # fib retracement / extension
    assert "d={t:'measure',p:p,only:d.t,w:d.w};" in p                                        # price / date ranges
    assert "g.strokeStyle=rgba(cc,0.8);g.lineWidth=d.w||1;" in p
    assert "g.strokeStyle=rgba(th.text3,0.9);g.lineWidth=d.w||1;" in p                       # long / short position
    assert "g.lineWidth=d.w||1.5;g.beginPath();g.moveTo(x,y);g.lineTo(x,y-22);g.stroke();" in p   # flag


def test_fib_extension_reverse_and_the_stats_box_stays_in_the_pane():
    assert "mv=(p[1].v-p[0].v)*(d.fr?-1:1);" in _paint()
    i = HTML.index("const mcLineD=")
    assert "xx=Math.max(2,Math.min(pw-tw-2,sp==='left'?" in HTML[i:i + 4000]


def test_pivots_daily_list_survives_closing_and_reopening_the_chart():
    # mcClose deletes every MC key; MC.dly was made once at page load, so after a close / reopen (or going into a note or trade,
    # which reopens the chart) Pivots on an intraday pane threw "Cannot read properties of undefined"
    i = HTML.index("const mcDlyNeed=")
    body = HTML[i:HTML.index("const mcPivLv=", i)] if "const mcPivLv=" in HTML[i:i + 6000] else HTML[i:i + 1500]
    assert body.startswith("const mcDlyNeed=P=>{MC.dly=MC.dly||{};")
    assert "\n  MC.dly=MC.dly||{};" not in HTML
    assert "Object.keys(MC).forEach(k=>{delete MC[k];});" in HTML
