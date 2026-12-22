"""Chart viewer, owner asks of 12-21: one colour box, fills set on their own, labels clear of their line, drawings moved in bars,
the floating favourites bar. Page logic is checked in a real page by tools/chart_sweep (matrix.js); these pin the code paths."""
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), "..")
HTML = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()


def _mc():
    i = HTML.index("const MC_SETDEF=")
    return HTML[i - 60000:i + 400000]


def test_no_native_colour_input_is_left_on_the_charts_but_the_one_behind_the_plus():
    mc = _mc()
    assert mc.count('type="color"') == 1
    assert 'data-mccpnat' in mc and 'data-mccphex' in mc and 'data-mccpadd' in mc


def test_the_palette_is_tradingviews_ten_greys_and_ten_by_seven_colours():
    i = HTML.index("const MC_PAL=[")
    rows = re.findall(r"\[((?:'#[0-9A-F]{6}',?){10})\]", HTML[i:i + 1400])
    assert len(rows) == 8
    assert rows[0].split(",")[0] == "'#FFFFFF'" and "'#4A4A4A','#2E2E2E','#0F0F0F','#000000'" in rows[0]
    assert rows[1].startswith("'#F23645','#FF9800','#FFEB3B','#4CAF50','#089981','#00BCD4','#2962FF'")
    assert rows[7].endswith("'#311B92','#4A148C','#880E4F'")


def test_one_colour_box_serves_settings_studies_toolbar_and_dialog():
    for use in ("mcCPOpen('set:'+k", "mcCPOpen('ind:'+k2", "mcCPOpen('dd:'+k", "if(MC.dpop==='col')pop=mcCPHtml(",
                "else if(MC.dpop==='bg')pop=mcCPHtml("):
        assert use in HTML, use
    # opacity under 100 is stored as rgba(), full opacity as hex: the stored formats did not change
    assert "return (isFinite(a)&&a<100)?mcMix(h,Math.max(0,a)/100):h;" in HTML
    # Esc closes the box only, not the dialog under it
    assert "e.stopImmediatePropagation();mcCPClose();" in HTML


def test_every_filled_tool_has_its_own_background():
    i = HTML.index("const MC_DFILL={")
    fill = HTML[i:HTML.index("};", i)]
    for t in ("rect", "circle", "ell", "tri2", "channel", "pf", "regr", "gbox", "xabcd", "cypher", "hs", "tripat", "rrect", "arc",
              "spf", "ipf", "flat", "disj", "proj", "frvp", "gsq", "bpat"):
        assert re.search(r"\b%s:0\.\d+" % t, fill), t
    assert "(G.F||[]).forEach(f=>{g.fillStyle=mcFill(d,c0,G.fa||0.08);" in HTML      # pattern / channel fills follow d.fc, d.fo, d.bg
    assert "rgba(c0,G.fa||0.08)" not in HTML
    assert 'data-mcdpop="bg" title="Background colour"' in HTML                        # the bucket on the drawing toolbar
    assert "if(fin){L.forEach(x=>{delete x.bg;});mcDSet('fc',c);}" in HTML


def test_a_middle_label_breaks_its_line():
    assert "const mcDTxtBox=(g,d,xa,ya,xb,yb,th)=>" in HTML and "g.clip('evenodd');fn();g.restore();" in HTML
    for call in ("mcDCut(g,d,x1,y1,x2,y2,th,()=>{g.beginPath();g.moveTo(ax,ay);", "mcDCut(g,d,0,y,xe,y,th,", "mcDCut(g,d,xs,y,tr,y,th,",
                 "mcDCut(g,d,x,ph-20,x,20,th,"):
        assert call in HTML, call
    assert "const gp=3+Math.max(1,d.w||1.5)/2,off=vt==='top'?-gp:(vt==='bottom'?gp:0);" in HTML   # a thick line keeps a gap


def test_drawings_move_and_paste_in_bars():
    assert "const mcDT2L=(P,t)=>" in HTML and "const mcDL2T=(P,l)=>" in HTML
    assert "db=(l0==null||l1==null)?0:Math.round(l1-l0),dv=pt.v-st.v,sh=q=>({t:mcTShiftB(P,q.t,db)" in HTML
    assert "q.t=mcTShiftB(P,q.t,3*k);" in HTML
    assert "Math.round(q.t+dt)" not in _mc()
    # the magnet does not pull a point in the empty stretch right of the last bar back onto the last bar
    assert "&&!(i===B.length-1&&t-so>=B[i].time+(TFMIN[P.tf]||1)*60)" in HTML


def _t2l(bars, n, t):
    """mcDT2L in numbers: bar number (with a fraction) of a time; right of the last bar one bar = n seconds."""
    if t < bars[0]:
        return (t - bars[0]) / n
    i = max(k for k, b in enumerate(bars) if b <= t)
    if i == len(bars) - 1:
        return i + (t - bars[i]) / n
    return i + min(1, (t - bars[i]) / max(1, bars[i + 1] - bars[i]))


def _l2t(bars, n, l):
    last = len(bars) - 1
    if l <= 0:
        return round(bars[0] + l * n)
    if l >= last:
        return round(bars[last] + (l - last) * n)
    i = int(l)
    return round(bars[i] + (l - i) * (bars[i + 1] - bars[i]))


def test_a_move_keeps_the_length_in_bars_across_a_weekend_and_into_the_future():
    n = 1800
    fri = [1000000 + k * n for k in range(10)]                      # ten 30-minute bars, then a two-day hole, then ten more
    mon = [fri[-1] + 2 * 86400 + k * n for k in range(10)]
    bars = fri + mon
    a, b = bars[6], bars[9]                                         # a line 3 bars long, wholly before the hole
    for db in (2, 5, 9, 14, -4):                                    # across the hole, onto Monday, past the last bar, back
        a2, b2 = _l2t(bars, n, _t2l(bars, n, a) + db), _l2t(bars, n, _t2l(bars, n, b) + db)
        assert round(_t2l(bars, n, b2) - _t2l(bars, n, a2), 6) == 3, db
    # the old way (the same number of seconds for both ends) changed the length at the hole
    dt = 5 * n
    assert round(_t2l(bars, n, b + dt) - _t2l(bars, n, a + dt), 3) != 3


def test_favourites_are_the_persons_choice_not_a_layouts():
    i = HTML.index("const MC_LAYKEEP=[")
    keep = HTML[i:HTML.index("];", i)]
    for k in ("fav", "fbar", "dtpl", "ddef", "drec", "ial", "dmag"):
        assert "'%s'" % k in keep, k
    assert "MC_LAYKEEP.forEach(k=>{if(cur[k]!==undefined)c[k]=cur[k];else delete c[k];});" in HTML
    i = HTML.index("MC_WSPREF=[")
    assert "'fav','fbar'" in HTML[i:i + 200]
    assert "const mcPrefSave=()=>{mcSave();if(MC.ws)mcWsPref();};" in HTML
    assert "mcPrefSave();mcFav();" in HTML


def test_the_favourites_bar_floats_drags_and_can_be_hidden():
    for s in ('data-mcfbar role="toolbar"', "data-mcfbh", "data-mcfbx", "data-mcfbtog", "const mcFbDown=e=>", "const mcFbPlace=()=>",
              "fbar:MC.cfg.fbar||null", "ov.addEventListener('pointerdown',e=>{if(e.button===0)mcFbDown(e);},true);"):
        assert s in HTML, s
    # it stays inside the chart area while it is dragged
    assert "x=Math.max(4,Math.min(W-bw-4,ev.clientX-a.left-dx)),y=Math.max(4,Math.min(H-bh-4,ev.clientY-a.top-dy))" in HTML


def test_text_tool_takes_the_toolbar_colour():
    assert "g.fillStyle=tcol(d.c?c:th.text);g.textAlign='left';g.fillText(String(d.text||''),x,y);return;}" in HTML


def test_the_sweep_matrix_is_in_the_repo():
    d = os.path.join(ROOT, "tools", "chart_sweep")
    for f in ("README.md", "srv.py", "stub.js", "matrix.js", "sweep.js", "draw.js", "set.js", "ind.js"):
        assert os.path.exists(os.path.join(d, f)), f
    m = open(os.path.join(d, "matrix.js"), encoding="utf-8").read()
    assert "T.matrix=async function" in m and "T.cap=function" in m


def test_drawing_dialog_reads_the_chart_you_are_on():
    # several charts on one market: the Coordinates tab took its bar numbers from the FIRST chart with that market, so on a 15m
    # chart beside a 10s one the bar field was empty and typing a bar number threw the point days away
    assert "PA=MC.P[MC.act],P=(PA&&mcMk(PA)===m)?PA:(mcVis().find(Q=>mcMk(Q)===m)||PA);" in HTML


def test_a_trade_with_no_bar_size_keeps_the_charts_bar_size():
    # owner 12-21: NinjaTrader rows hold a dash in the timeframe field; a click on such a row in the Trades panel flipped the chart to 1m
    assert "let own=false;try{own=(typeof tfList==='function'?tfList(r._psT&&r._psT.timeframe):[]).length>0;}catch(_e){}" in HTML
    assert "const tf=(own&&r._tf&&TFMIN[r._tf]&&TFMIN[r._tf]<1440)?r._tf:((Q&&(TFMIN[Q.tf]||1)<1440)?Q.tf:'1m');" in HTML
    nt = open(os.path.join(ROOT, 'tools', 'chart_sweep', 'nt.js'), encoding='utf-8').read()
    assert 'T.newestStep=async function' in nt        # the sweep: the newest trade of a market lists, jumps and draws


def test_previous_day_close_fetches_the_day_before():
    # sweep 12-21: a 10s chart opens on one day, so "Previous day close" drew nothing until 18:00 (no earlier close loaded).
    # The page now fetches the day before once per first loaded day; the line shows when it lands.
    assert "if(pd==null&&n<1440&&S.pdc&&S.pdc!=='hidden'&&!P.endLo&&!P.busy&&!P.pend&&P.src&&P.src.more){const d0=Object.keys(P.days||{}).sort()[0];if(d0&&P.pdcD!==P.seq+':'+d0){P.pdcD=P.seq+':'+d0;mcMore(P);}}" in HTML
    d = os.path.join(ROOT, 'tools', 'chart_sweep')
    assert 'no previous close line on this chart' in open(os.path.join(d, 'cond.js'), encoding='utf-8').read()
    # every control let go as "needs the right bars on screen" is checked on its own on bars where it must show
    assert 'T.flagInd=async function' in open(os.path.join(d, 'flag.js'), encoding='utf-8').read()
    assert 'NOT SHOWN ANYWHERE' in open(os.path.join(d, 'sweep.js'), encoding='utf-8').read()
