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
    assert "g.font=tf(12);g.fillStyle=tcol(d.c?c:th.text);g.textAlign='left';g.fillText(String(d.text||''),x,y);return;}" in p   # text (v97.97: the toolbar colour too)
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


def test_10s_minutes_the_master_lacks_inside_a_next_contract_stretch_are_flagged_too(monkeypatch):
    # 12-11 14:18..14:21: no 1-minute bar to compare with, so those 10-second bars were left without nc while both sides had
    # it: a false contract-switch mark at 14:18 and 14:22, and their volume read as comparable
    mins = [m for m in range(40) if m not in (18, 19, 20, 21)]
    seen = []
    ix = pd.DatetimeIndex(["2026-12-11 14:%02d" % m for m in mins] + ["2026-12-11 15:%02d" % m for m in range(30)])

    def win(m, date_from, date_to, log=print):
        seen.append((date_from, date_to))
        cl = [7096.0] * len(ix)
        return {"index": ix, "open": cl, "high": cl, "low": cl, "close": cl, "volume": [100.0] * len(ix)}
    monkeypatch.setattr(B, "find_master", lambda *a, **k: {"filename": "x.csv"})
    monkeypatch.setattr(B, "_window_arrays", win)
    bars = [_b10("2026-12-11 14:%02d:%02d" % (m, s), 7160.0, 7160.0) for m in range(40) for s in (0, 30)]      # the other contract
    bars += [_b10("2026-12-11 15:%02d:%02d" % (m, s), 7096.0, 7096.0) for m in range(30) for s in (0, 30) if m not in (5, 6)]
    bars += [_b10("2026-12-11 15:%02d:00" % m, 7096.0, 7096.0) for m in (5, 6)]
    bars.sort(key=lambda b: b["t"])
    out = B._contract_gaps("ES", bars, log=lambda *a: None)
    assert out["2026-12-11"]["from"] == "14:00"
    assert all(b.get("nc") == 1 for b in bars if b["t"] < "2026-12-11 14:40")        # 14:18..14:21 included
    assert not any(b.get("nc") for b in bars if b["t"] >= "2026-12-11 15:00")
    assert seen == [("2026-12-11", "2026-12-12")]                                      # the evening is the next trading day's


def test_contract_switch_marks_come_from_the_roll_table_on_1m_and_slower():
    # Settings > Events > Continuous contract switch / Contract switch breaks did nothing on a 1m, 5m or daily pane: only the
    # 10-second capture's own switch (nc) was marked
    i = HTML.index("const mcCcsAt=")
    fn = HTML[i:HTML.index("const mcAdj=", i)]
    assert "R=BA[mcMk(P)]||[]" in fn and "if(n<1){for(let i=1;i<B.length;i++)if(!!B[i].nc!==!!B[i-1].nc)v.push(i);}" in fn
    assert "const day=n>=1440;if(day)sw=Math.floor((sw+6*3600)/86400)*86400;" in fn
    assert "if(SS.ccs)mcCcsAt(P).forEach(i=>{mk.push({time:P.bars[i].time,position:'aboveBar',shape:'square'" in HTML
    assert "mcCcsAt(P).forEach(i=>{if(i<a||i>z)return;const x=xL(i);g.beginPath();g.moveTo(x,0);g.lineTo(x,ph);g.stroke();});" in HTML


def test_parabolic_sar_width_is_its_dot_size():
    assert "(G.dots&&G.dots[lk])?{pointMarkersRadius:0.6+(+op[lk+'W']||1)}:{}" in HTML


def test_range_preset_follows_interval_sync():
    # 1D / 5D / 1M ... pick a bar size; with Interval sync on only the clicked chart changed, the synced ones kept theirs
    i = HTML.index("const mcRng=async k=>")
    fn = HTML[i:HTML.index("const mcGoto=", i)]
    assert "if(MC.cfg.sync.tf&&mcCnt()>1)MC.P.forEach(Q=>{if(Q===P||Q.tf===r[1]||!TFMIN[r[1]]||TFMIN[r[1]]<(TFMIN[Q.src.base]||1))return;" in fn
    assert fn.index("if(MC.cfg.sync.tf&&mcCnt()>1)") < fn.index("await mcPaneTf(P,r[1]);")


def test_jump_to_trade_survives_phone_pane_switch():
    # phone (one chart on show): a trade or note whose chart is another tab was shown, then 80 ms later the tab's old view came back
    i = HTML.index("const mcLayApply=()=>")
    fn = HTML[i:HTML.index("try{mcSplits(one);}", i)]
    assert "const at=Date.now(),own=()=>(P.userAt||0)<at;" in fn
    assert "if(mcAlive()&&own()&&P.chart&&(P.bars||[]).length&&P.rT==null&&!MC.T)mcDraw(P,'latest');" in fn
    assert "if(mcAlive()&&own()&&P.chart&&(P.bars||[]).length)mcRange(P,q.from+k,q.to+k,{n:q.n,from:q.from,to:q.to});" in fn
    j = HTML.index("const cnGo=async(id,xo)=>")
    go = HTML[j:HTML.index("const cnMenu=", j)]
    assert "mcRange(P,i-w/2,i+w/2);P.userAt=Date.now();" in go      # the jump stamps the view as moved


def test_note_jump_brings_every_synced_chart_to_the_note_time():
    # MANAGER 12-20: note on a 5m chart, Time sync on: the 10s and 1m charts landed on the end of the day (they followed the right edge)
    j = HTML.index("const cnGo=async(id,xo)=>")
    go = HTML[j:HTML.index("const cnMenu=", j)]
    assert "if(MC.cfg.sync.range)mcTimeSync(P);else if(MC.cfg.sync.time){" in go
    assert "mcVis().forEach(Q=>{if(Q!==P)mcTShow(Q,ti);});" in go
    assert "if(MC.cfg.sync.time||MC.cfg.sync.range)mcTimeSync(P);};" not in go


def test_heatmap_volume_levels_on_a_full_next_contract_session():
    # owner 12-20: "heatmap isnt working for mes 10s on fri 11 Dec": all 2,340 regular-session 10s bars of 12-11 carry the next-contract
    # flag (the capture had already rolled), and flagged bars got no level and a grey volume bar
    i = HTML.index("const mcNcStray=B=>")
    fn = HTML[i:HTML.index("const mcHvCol=", i)]
    assert "if(j-i<30)for(let k=i;k<j;k++)st[k]=1;" in fn                       # only a short run is a stray
    assert "[0,1].forEach(g=>{const ix=[];B0.forEach((b,i)=>{if(!st[i]&&(b.nc?1:0)===g)ix.push(i);});" in fn   # each contract levelled on its own bars
    assert "B0.forEach((b,i)=>{if(!b.nc)ix.push(i);});if(ix.length<B0.length)" not in HTML   # the old rule: every flagged bar left out
    assert "if(ncS&&ncS[i])c=mcDark()?'rgba(150,150,150,0.28)':'rgba(120,120,120,0.28)';" in HTML
    assert "if(b.nc)c=mcDark()" not in HTML


def test_heatmap_stray_rule_in_numbers():
    # the same rule, in Python: runs of flagged bars under 30 are strays, longer runs are sessions
    def stray(flags):
        st = [0] * len(flags); i = 0
        while i < len(flags):
            if not flags[i]:
                i += 1; continue
            j = i
            while j < len(flags) and flags[j]:
                j += 1
            if j - i < 30:
                st[i:j] = [1] * (j - i)
            i = j
        return st
    f = [0] * 50 + [1] * 3 + [0] * 40 + [1] * 2340 + [0] * 10
    st = stray(f)
    assert sum(st) == 3 and st[50:53] == [1, 1, 1] and sum(st[93:93 + 2340]) == 0


def test_daily_bar_click_goes_to_the_cash_open_of_that_day():
    # owner 12-20: "when clicking on thurs 10 december in daily chart the remaining charts stay on wed 9 december" (ETH: 18:00 the evening before)
    i = HTML.index("const mcClickSync=(P,p)=>")
    fn = HTML[i:HTML.index("mcVis().forEach(Q=>{if(Q!==P&&!shows(Q))mcTShow(Q,t);});", i)]
    assert "let t=n>=1440?B[i].time+9.5*3600:B[i].time;" in fn
    assert "if(wd===6)t+=2*86400;else if(wd===0)t+=86400;" in fn             # a weekly / monthly bar that starts on a weekend
    assert "const tE=n===1440?t+6.5*3600:(i+1<B.length?B[i+1].time:t+n*60);" in fn   # a pane parked on the evening before still moves
    assert "-6*3600" not in fn
    j = HTML.index("const cnGo=async(id,xo)=>")
    assert "ti=P.bars[i].time+(n>=1440?9.5*3600:0);" in HTML[j:HTML.index("const cnMenu=", j)]


def test_daily_click_times_in_numbers():
    import datetime as dt
    def click_t(bar_day, n):
        t0 = int(dt.datetime(*bar_day, tzinfo=dt.timezone.utc).timestamp())      # chart time = New York wall clock
        t = t0 + int(9.5 * 3600)
        if n > 1440:
            wd = (dt.datetime.fromtimestamp(t0, dt.timezone.utc).weekday() + 1) % 7   # JS getUTCDay
            t += 2 * 86400 if wd == 6 else (86400 if wd == 0 else 0)
        return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%a %Y-%m-%d %H:%M")
    assert click_t((2026, 12, 10), 1440) == "Thu 2026-12-10 09:30"
    assert click_t((2026, 12, 14), 1440) == "Mon 2026-12-14 09:30"
    assert click_t((2026, 12, 7), 10080) == "Mon 2026-12-07 09:30"
    assert click_t((2026, 11, 1), 43200) == "Mon 2026-11-02 09:30"                 # November 2026 starts on a Sunday
    assert click_t((2026, 8, 1), 43200) == "Mon 2026-08-03 09:30"                  # August 2026 starts on a Saturday


def test_crosshair_follows_a_drawing_drag():
    # owner 12-20: dragging a horizontal line left the crosshair frozen at the press point (the press is taken, the chart gets no mouse moves)
    assert "const mv=ev=>{mcXhDrag(P,ev);const pt=mcPt(P,ev);" in HTML
    assert "window.removeEventListener('pointerup',up,true);mcXhDrag(P,ev,true);" in HTML
    i = HTML.index("const mcXhDrag=(P,ev,end)=>")
    fn = HTML[i:i + 1400]
    assert "P.chart.setCrosshairPosition(+v,P.bars[i].time,P.cs);" in fn
    assert "mcXhMove(P,{time:P.bars[i].time,point:{x:x,y:y}});" in fn          # lower panes, readout and synced charts
    assert "if(out){if(end){P.xhSetAt=Date.now();try{P.chart.clearCrosshairPosition();}catch(_e){}try{mcXhMove(P,null);}catch(_e){}}return;}" in fn


def test_synced_crosshair_survives_a_scroll_and_sends_no_echo():
    # owner 12-20: click the 5m candle at 10:20, Time sync on: the 10s chart scrolls, the chart library re-places its synced crosshair
    # from the old pixel (another bar, often the right edge), and that move was copied back to every chart
    assert "Q.xhS={px:px,t:Q.bars[j].time};mcXhPut(Q);" in HTML                       # 12-24: placed by one function, only while the bar is in view
    assert "const clr=()=>{Q.xhS=null;Q.xhSetAt=Date.now();" in HTML
    assert "const mcXhMove=(P,p,sub)=>{{P.xhS=null;" in HTML                              # the chart under the mouse holds no synced crosshair
    assert "if(P.xhS&&!(p&&p.sourceEvent)){mcXhKeep(P);return;}" in HTML               # only the real mouse moves it
    assert "finally{mcPfT('rg',performance.now()-tr0);}if(P.xhS)mcXhKeep(P);});};" in HTML   # put back on its time after a scroll
    i = HTML.index("const mcXhKeep=P=>")
    fn = HTML[i:HTML.index("getVisibleLogicalRange", i) + 400]
    assert "mcXhPut(P);" in fn and "P.xhSetAt=Date.now();" in fn and "P.chart.setCrosshairPosition(q.px,q.t,P.cs);" in fn and "if(P.xhK)return;" in fn


def test_left_over_redraw_frame_belongs_to_its_own_window():
    """12-27: a study click queues one chart a frame; the window opened again meanwhile has another queue, or none."""
    s = HTML
    i = s.index('const mcDrawAll=')
    f = s[i:s.index('const mcIndPut=', i)]
    assert 'MC.drQ!==L)return;MC.drT=null' in f          # the check comes before anything is written on the new window
    assert f.count('MC.drQ=null') == 2                   # an empty queue is taken away (mcWsSwap refuses unknown state)
    assert 'if(mcAlive())mcVis().forEach(Q=>mcHvFill(Q,Q.seq))' in s
    assert 'setTimeout(()=>mcVis().forEach(Q=>mcHvFill' not in s
    c = s[s.index('const mcClose='):]
    assert 'clearTimeout(MC.cnSelT)' in c[:400]


def test_saved_studies_come_back_and_undo_touches_only_its_own_step():
    """12-27: P.ip holds only settings that differ from the standard, so 'nothing saved' must mean 'standard', not 'as it is now'."""
    s = HTML
    f = s[s.index('const mcItLoad='):s.index('const mcItDel=')]
    assert 'else delete Q.ip[k];' in f and 'else delete Q.hid[k];' in f
    assert 'JSON.parse(JSON.stringify(T.ip[k]))' in f          # every chart its own copy
    assert 'hid:Object.keys(ind).filter(k=>(P.hid||{})[k])' in s[s.index('const mcItSave='):s.index('const mcItLoad=')]
    c = s[s.index('const cnSnapCfg='):s.index('const cnSnapCfg=') + 900]
    assert 'forEach(k=>{delete ip[k];});p.ip=Object.assign(ip,q.ip||{});' in c
    u = s[s.index('const mcIndPut=(js,fr)=>'):s.index('const mcIndStep=')]
    assert 'if(J(a[k])===J(c[k]))return;' in u and 'if(!!oi[k]!==!!fi[k])MC.cfg.ind[k]=!!oi[k];' in u
    assert 'if(q)mcIndPut(k<0?q.b:q.a,k<0?q.a:q.b);' in s
    assert 'oo:P.oo||[],vp:!!P.vpane' in s[s.index('const mcIndGet='):s.index('const mcHvSoon=')]


def test_remove_all_cancel_hidden_study_and_many_stars():
    s = HTML
    assert "'?'))return false;a.length=0;" in s[s.index('const mcClear='):s.index('const mcClear=') + 400]
    assert "if(a.mcdelk!=='ind'&&mcClear()===false)return;" in s
    assert 'if(Q.hid&&(!was||(Q.rm||{})[k]))delete Q.hid[k];if(Q.rm)delete Q.rm[k];' in s
    assert "d.fav=c.fav.filter(k=>typeof k==='string').slice(0,200);" in s


def test_compare_scale_data_window_details_and_menu_undo():
    s = HTML
    assert "psc:(P.cmp&&P.psCmp)||undefined" in s and "psCmp:p.psc||''" in s          # the scale of before Compare is stored and read
    assert "if(Q.cmp){o.cmp=Q.cmp;if(Q.psCmp)o.psc=Q.psCmp;}" in s
    assert "[lb.time,lb.open,lb.high,lb.low,lb.close,lb.volume].join(',')" in s[s.index('const mcRlDet=()=>'):][:900]
    assert "else if(a.mcind)mcIndStep(()=>mcInd(a.mcind," in s
    d = s[s.index('const mcRlDw='):s.index('const mcRlXhSub=')]
    assert "G.pane==='o'?((P.gsAt||{})[k]||{})[t]:os[k]" in d
    assert 'MC_GSSUB.forEach(k=>{MC_INDN[k]=MC_GS[k].sn;});' in s and 'Object.keys(MC_INDN).forEach(k=>{if(!I[k])return;h+=hd(MC_INDN[k]);' in d
