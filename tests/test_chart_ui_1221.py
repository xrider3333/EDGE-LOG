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
    assert "if(pd==null&&n<1440&&((S.pdc&&S.pdc!=='hidden')||S.dayChg)&&!P.endLo&&!P.busy&&!P.pend&&P.src&&P.src.more){const d0=Object.keys(P.days||{}).sort()[0];if(d0&&P.pdcD!==P.seq+':'+d0){P.pdcD=P.seq+':'+d0;mcMore(P);}}" in HTML
    d = os.path.join(ROOT, 'tools', 'chart_sweep')
    assert 'no previous close line on this chart' in open(os.path.join(d, 'cond.js'), encoding='utf-8').read()
    # every control let go as "needs the right bars on screen" is checked on its own on bars where it must show
    assert 'T.flagInd=async function' in open(os.path.join(d, 'flag.js'), encoding='utf-8').read()
    assert 'NOT SHOWN ANYWHERE' in open(os.path.join(d, 'sweep.js'), encoding='utf-8').read()


def test_controls_that_draw_nothing_are_not_offered():
    # sweep 12-21, the standing list re-checked row by row: 44 dialog rows changed nothing anywhere (width / style on marks with no
    # line, an arrow end on the side of a ray / extended line that runs off the chart, the bar of a long / short stop, the
    # coordinates of a screen-anchored text). They are no longer shown, in the box and on the floating bar.
    assert "const MC_DNW={aup:1,adn:1,text:1,plabel:1,comment:1,bpat:1,ghost:1},MC_DNLS={aup:1,adn:1,text:1,plabel:1,comment:1,fcst:1},MC_DNC={long:1,short:1,prange:1,drange:1,dprange:1},mcDNoC=t=>!!MC_DNC[t]||String(t).indexOf('ic:')===0,mcDNoW=t=>!!MC_DNW[t]||String(t).indexOf('ic:')===0,mcDNoLs=t=>!!MC_DNLS[t]||String(t).indexOf('ic:')===0;" in HTML
    assert "+(mcDNoW(d.t)?'':sel('w'," in HTML and "+(mcDNoLs(d.t)?'':sel('ls'," in HTML
    assert "+(mcDNoW(d.t)?'':'<button type=\"button\" data-mcdpop=\"w\"" in HTML
    assert "+(mcDNoLs(d.t)?'':'<button type=\"button\" data-mcdpop=\"ls\"" in HTML
    assert "if(ln)body+=(d.t==='xline'?'':row('Line ends',sel('la'," in HTML and "+(d.t==='ray'?'':sel('ra'," in HTML
    assert ".concat(d.t==='atext'?[]:[['coord','Coordinates']])" in HTML
    assert "+((d.t==='hline'||((d.t==='long'||d.t==='short')&&i===2))?'':'<input type=\"number\" step=\"1\" data-mcdcb=" in HTML
    # the paint code these rest on: an extended side draws no arrow end, the stop of a long / short has no bar of its own
    assert "if(la&&!xl)mcArrowH(g,x2,y2,x1,y1,w);if(ra&&!xr)mcArrowH(g,x1,y1,x2,y2,w);" in HTML
    d = os.path.join(ROOT, 'tools', 'chart_sweep')
    fl = open(os.path.join(d, 'flag.js'), encoding='utf-8').read()
    assert 'T.flagDraw=async function' in fl and 'T.flagPre=function' in fl
    sw = open(os.path.join(d, 'sweep.js'), encoding='utf-8').read()
    assert "T.flagDraw(pi,q)" in sw and 'aup|adn|text|plabel|comment' not in sw      # no standing list of dead rows any more
    # long / short and the three range tools draw in fixed green / red: no line colour control
    assert "MC_DNC={long:1,short:1,prange:1,drange:1,dprange:1}," in HTML and "row('Line',(mcDNoC(d.t)?'':sw('c',mcDCol(d.c)))" in HTML
    assert "+(mcDNoC(d.t)?'':'<button type=\"button\" data-mcdpop=\"col\"" in HTML
    assert "if(d.t==='dprange'||d.t==='prange'||d.t==='drange'){d={t:'measure',p:p,only:d.t,w:d.w};}" in HTML


# -- bug sweep 12-23 (v98.13 added the 1s size): jumps between bar sizes, the 1m stand-in, the empty 1s chart ------------------

def test_a_jump_to_an_item_drops_the_keep_my_place_step_of_the_size_change():
    # mcSetTf keeps a parked chart on its place after the new size has loaded; cnGo (note / trade jump) must win over it
    assert "const kt=P.kpTok=(P.kpTok||0)+1;const keep=()=>{if(P.kpTok!==kt)return;P.kpAt=Date.now();" in HTML
    assert "if(P.tf!==x.tf){mcSetTf(x.tf);P.kpTok=(P.kpTok||0)+1;}" in HTML


def test_a_size_picked_by_hand_ends_the_1m_stand_in():
    # P.tfWas (the size a 1m stand-in day stands for) stayed set when a size was picked: tf === tfWas, and the next day the
    # capture does not hold gave a red line, not 1m bars
    assert "if(TFMIN[tf]>=b){P.tfAsk=null;P.tfWas=null;}if(TFMIN[tf]<b||P.tf===tf)return;" in HTML


def test_a_1s_chart_with_no_capture_is_a_plain_empty_state(tmp_path, monkeypatch):
    plain = ("if(P.tf==='1s'&&/^no master|has no bars in the padded window/.test(em))"
             "{P.busy=false;P.loaded=true;P.err='';mcMsg(P);mcInfo();return;}")
    assert plain in HTML and HTML.index(plain) < HTML.index("if(rn<3&&!mcNotHeld(em)){")      # before the retries
    assert "(P.tf==='1s'?'no '+esc(P.sym)+' 1s bars yet':'no '+esc(P.sym)+' bars came back from your PC')+rt" in HTML
    # the reader's two answers the page keys on
    from api import bars as B
    monkeypatch.setattr(B, "RAW_1S_DIR", str(tmp_path))
    pay = {"instrument": "NQ", "timeframe": "1s", "session": "eth", "entry_time": "2026-12-22 12:00", "pad_sessions": 0}
    r = B.load_session_bars(ROOT, dict(pay), lambda *a, **k: None)
    assert r["ok"] is False and r["error"].startswith("no master")
    rows = ["time,open,high,low,close,volume,delta,buy_vol,sell_vol,tick_count,rt"]
    t0 = 1797345000 // 60 * 60                                  # 2026-12-15 ET (tests/test_bars_1s.py)
    rows += ["%d,7075,7075.5,7074.5,7075.25,20,0,10,10,15,1" % (t0 + i + 1) for i in range(600)]
    (tmp_path / "NQ_1s.csv").write_text("\n".join(rows) + "\n")
    r = B.load_session_bars(ROOT, dict(pay), lambda *a, **k: None)
    assert r["ok"] is False and "has no bars in the padded window" in r["error"]


def test_the_sweep_has_a_1s_step():
    d = os.path.join(ROOT, 'tools', 'chart_sweep')
    one = open(os.path.join(d, 'ones.js'), encoding='utf-8').read()
    assert 'T.oneS=async function' in one and "/cmd/sweep_1s" in one and "max 3600" in one
    sw = open(os.path.join(d, 'sweep.js'), encoding='utf-8').read()
    assert "await step('oneS'" in sw and "'10s','1s','W'" in sw


def test_the_first_read_of_a_market_stays_on_the_market_it_began_with():
    # browseSrc.load: the newest-day walk used M() (the market NOW) for every step; a market picked mid-walk poisoned brAnchor
    i = HTML.index("load:async(x,say)=>{const R=req(),inst=M()[0],key=inst+'|'+R.tf+'|'+R.sess,t0=Date.now();")
    blk = HTML[i:HTML.index("finally{clearInterval(tk);}},", i)]
    assert "const pay=(day,R)=>({instrument:inst,timeframe:R.tf,session:R.sess,entry_time:day+' 12:00',exit_time:null,pad_sessions:R.pad});" in blk
    assert "M()[0]" not in blk.split("t0=Date.now();", 1)[1]
    # same key order as the source's own pay(): the two must hit the same page-memory entry
    assert "const pay=(day,R)=>({instrument:M()[0],timeframe:R.tf,session:R.sess,entry_time:day+' 12:00',exit_time:null,pad_sessions:R.pad});" in HTML
    assert "catch(e){if(!brNotIn(e))throw e;delete brAnchor[key];}}" in blk
    sw = open(os.path.join(ROOT, 'tools', 'chart_sweep', 'sweep.js'), encoding='utf-8').read()
    assert "1m after the market flurry" in sw and sw.index("await step('oneS'") < sw.index("await step('fast'")


def test_the_countdown_and_the_early_close_note_use_the_real_end_of_a_bar():
    # it was bar start + bar size: a daily bar counted to midnight, a weekly one to Sunday night, a 1h half-day bar "ended" 13:30
    assert "rem=nw==null?null:mcBarEnd(P,lb.time)-nw;" in HTML and "lb.time+n*60-nw" not in HTML
    assert "const end=Math.round((mcBarEnd(P,B[li].time)-" in HTML
    i = HTML.index("const mcSessEnd=(d,fut,eth)=>")
    blk = HTML[i:HTML.index("const mcExtL=", i)]
    assert "qbCloseMins(d)===780?(fut?795:780):(fut&&eth?1020:960)" in blk and "return t<c" not in blk and "t<c&&raw>c?c:raw" in blk


def test_the_sweep_shows_every_setting_somewhere():
    d = os.path.join(ROOT, 'tools', 'chart_sweep')
    live = open(os.path.join(d, 'live.js'), encoding='utf-8').read()
    assert 'T.liveSet=async function' in live and 'mcBarEnd' in live and 'alVol' in live
    sw = open(os.path.join(d, 'sweep.js'), encoding='utf-8').read()
    assert "await step('live'" in sw and 'no step showed it: ' in sw


def test_newer_days_coming_in_keep_the_view():
    # mcFwd appends newer days with keep 'shift' and k === 0: no range was set, the library cut its offset at the old bar count
    assert "if(k>0||(k===0&&P.bars.length>nBars)){mcRange(P,lr.from+k,lr.to+k,{n:nBars,from:lr.from,to:lr.to});if(onLat)P.latAt=P.rangeAt;}}" in HTML
    i = HTML.index("const mcDraw0=(P,keep)=>")
    blk = HTML[i:i + 3000]
    assert blk.index("nBars=(P.bars||[]).length") < blk.index("P.bars=P.all")
    d = os.path.join(ROOT, 'tools', 'chart_sweep')
    slow = open(os.path.join(d, 'slow.js'), encoding='utf-8').read()
    assert 'T.fwdHold=async function' in slow and 'T.slowJumps=async function' in slow
    sw = open(os.path.join(d, 'sweep.js'), encoding='utf-8').read()
    assert "await step('fwd'" in sw and "await step('slow'" in sw


def test_the_flag_check_needs_a_still_picture_and_the_way_back():
    fl = open(os.path.join(ROOT, 'tools', 'chart_sweep', 'flag.js'), encoding='utf-8').read()
    assert 'T.still=async function' in fl and 'T.proof=async function' in fl
    assert 'pictureChanged:pr===true' in fl and 'p0=T.probe(pi);' not in fl.split('T.flagDraw=async', 1)[1]


def test_every_study_input_is_read_by_some_code():
    # a box in a study's settings whose key no chart code reads does nothing (the value area % of the session profile, until 12-24)
    mc = HTML[HTML.index('const mcTrGo=no=>'):HTML.index('const mcOpen=async opt=>')]
    tab = mc[:mc.index('const MC_GSSN=')]
    keys = {m.group(1) for m in re.finditer(r"\['(?:int|num|chk|col)','(\w+)'", tab)}
    assert 'va' in keys and len(keys) > 20
    dead = {k for k in keys if len(re.findall(r"\.%s\b|'%s'" % (k, k), mc)) < 2}
    assert not dead, dead


def _value_area(tot, va=None):
    """hand copy of the value area walk in gsVpRows: from the fullest row outwards, the fuller neighbour first"""
    share = (70 if va is None else max(1, min(100, va))) / 100
    poc = tot.index(max(tot))
    lo = hi = poc
    acc = tot[poc]
    while acc < sum(tot) * share and (lo > 0 or hi < len(tot) - 1):
        a = tot[lo - 1] if lo > 0 else -1
        b = tot[hi + 1] if hi < len(tot) - 1 else -1
        if b >= a:
            hi += 1
            acc += tot[hi]
        else:
            lo -= 1
            acc += tot[lo]
    return lo, hi


def test_the_session_profile_value_area_follows_its_setting():
    i = HTML.index('const gsVpRows=(B,i1,i2,rows,va)=>{')
    fn = HTML[i:HTML.index('const gsLin=', i)]
    assert "isFinite(+va)?70:+va))/100;" in fn and 'while(acc<all*vs&&' in fn and 'all*0.7' not in fn
    p = HTML[HTML.index('const mcGsPaint='):HTML.index('const mcStudies4=')]
    assert 'gsVpRows(B,s[0],s[1],V.p.rows,V.p.va)' in p                      # the setting reaches the painter
    assert 'g.globalAlpha=j>=R.vlo&&j<=R.vhi?1:0.45;' in p and 'g.globalAlpha=1;' in p
    assert '[R.vah,R.val].forEach(' in p
    assert "['int','va','Value Area Volume (%)',70]" in HTML                 # default as in TradingView
    # the fixed range drawing has no such box: it keeps 70 %
    assert 'const R=gsVpRows(B,i1,i2,d.rows||24);' in HTML
    tot = [5, 10, 20, 40, 15, 6, 4]
    assert _value_area(tot) == (2, 4) and _value_area(tot, 30) == (3, 3) and _value_area(tot, 100) == (0, 6)


def test_a_loading_chart_drops_the_old_study_lines():
    i = HTML.index('const mcWipe=P=>{')
    w = HTML[i:HTML.index('const mcLoadPane0=async', i)]
    for k in ('P.ma1', 'P.ma2', 'P.stl', 'P.bbu', 'P.cm', 'P.lsrR', 'P.cmpS', 'P.mad', 'P.vwb', 'P.gsS', 'P.sub'):
        assert k in w, k
    ld = HTML[HTML.index('const mcLoadPane0=async P=>{'):]
    assert ld.index('mcWipe(P);') < ld.index("'<b style")                      # before the word "loading" is drawn
    # hidden, not emptied (1.5 s for 40 lines of 30,000 bars), and shown again by the next draw before it sets any data
    assert 'x.applyOptions({visible:false})' in w and 'mcSD(' not in w and 'P.wipeL=L.filter(' in w
    d = HTML[HTML.index('const mcDraw0=(P,keep)=>{'):]
    assert d.index('if(P.wipeL)mcUnwipe(P);') < d.index('mcSD(')


def test_the_1s_size_looks_for_its_newest_day_from_today():
    assert "const brNewest=t=>one()?t:(grp==='1'&&new Date(t+'T12:00:00Z').getUTCDay()===1?addDay(t,-1):brBack(t,1));" in HTML
    assert "const base=brNewest(etToday());let last=null;" in HTML and "grp==='O'?{tf:'1s'" in HTML
    # the place found holds for the day it was looked for, the next day is searched again
    assert "if(one()&&brAncT[key]!==etToday())delete brAnchor[key];" in HTML


def test_seconds_charts_read_sunday_evening_and_every_day_after_a_missing_one():
    assert "let last=null,d=day;for(let k=0;k<5;k++){d=addDay(d,-1);if(isSat(d))d=addDay(d,-1);" in HTML
    f = HTML[HTML.index('const mcFwd=async P=>{'):HTML.index('window._mcFwd=')]
    assert "if(one?!isSat(tg):isWd(tg))k++;" in f and "skip=one?skip+1:(skip?skip*2:2)" in f
    assert "r=await P.src.loadAt(tg,one)" in f and "if(one&&mcNotHeld(e&&e.message||e)){r=null;break;}" in f


def test_todays_bars_are_read_again_on_return_and_never_from_zoom_or_pan():
    f = HTML[HTML.index('const mcFreshen=async(P,seq,ld)=>{'):HTML.index('const mcFreshAll=')]
    assert "MC.T||MC.R.on||P.rT!=null" in f and "P.seq!==seq" in f
    assert "P.pend=true" in f and "mcDraw(" not in f and "P.busy" not in f and "setData" not in f   # behind the bars on screen, drawn by the frame watcher
    # asked at the end of a load or a jump, on a size change that needs no load (5m / 15m share a read), on Reset view and when the tab comes back
    assert HTML.count("mcFreshen(Q,Q.seq)") == 1 and HTML.count("mcFreshAll()") == 1
    assert "else{mcDraw(P,'latest');mcFreshen(P,P.seq,true);}};" in HTML and "else keep();const q=P.seq;mcFreshen(P,q,true);" in HTML
    z = HTML[HTML.index('const mcRgMove=(P,lr)=>{'):]
    z = z[:z.index('\n  const ')]
    assert 'mcMore(P)' in z and 'mcFresh' not in z   # zoom and pan read older bars only
    assert "const fin=()=>{mcDraw(P,'latest');mcFreshen(P,seq,true);" in HTML
    assert "if(!document.hidden&&mcAlive()){cnPull(false);mcFreshAll();}" in HTML
    n = HTML[HTML.index('const brNew=(p,td)=>{'):HTML.index('const brNotIn=')]
    assert n.index("throw new Error(") < n.index("brMemo.delete(k)")   # a failed read leaves the kept answer in place
    # the refresh goes on to the newest bar only while nothing (hand, note, trade, sync, range button) has moved the view since the load drew it
    assert "mcDraw(P,pk&&P.latAt===P.rangeAt&&(P.userAt||0)<pk?'latest':'shift');" in HTML


def test_every_chart_goes_through_the_library_guard():
    assert HTML.count('LW.createChart(') == HTML.count('lwGuard(LW.createChart(') == 3
    g = HTML[HTML.index('const lwGuard=C=>{'):HTML.index('const splitDays=')]
    assert "N.size===1" in g and g.index("set([]);set(d);") < g.index("setVisibleLogicalRange(v)")


def test_a_one_day_read_with_nothing_to_draw_brings_the_day_before():
    assert "for(;k<5&&num()<150;k++)" in HTML
    assert "else if((TFMIN[P.tf]||1)<1&&(P.bars||[]).length<150&&!P.jumped&&!MC.T)mcLoadPane(P);" in HTML


def test_watchlist_last_is_the_newest_bar_on_file():
    z = HTML[HTML.index("const mcWlQ=async(k,fr)=>{"):HTML.index("  const mcWl=async()=>{")]
    assert "td=fut&&minOf(nw.t)>=1080?addDay(d,1):d" in z and "filter(x=>x<td)" in z   # 18:00 ET starts the next futures day
    assert "kv('Last bar',mcWlT(q.t))" in HTML and "'Last session'" not in HTML
    y = HTML[HTML.index('const mcRgMove=(P,lr)=>{'):]
    assert 'mcWl' not in y[:y.index('\n  const ')]   # nothing asked on zoom / pan


def test_synced_crosshair_only_where_its_bar_is_in_view():
    z = HTML[HTML.index("const mcXhPut=P=>{"):]
    z = z[:z.index('\n')]
    assert "j>=r.from-0.5&&j<=r.to+0.5" in z and "clearCrosshairPosition()" in z
    assert HTML.count("mcXhPut(") == 2   # the mouse on another chart, and the put-back after a scroll


def test_the_real_mouse_is_never_taken_for_an_echo():
    assert "if(p&&p.sourceEvent){mcXhOwn=k;return false;}return mcXhOwn!==k&&Date.now()-(at||0)<90;" in HTML
    assert HTML.count("mcXhSkip(P,p,P.xhSetAt)") == 2 and HTML.count("mcXhSkip(sb,p,sb.xh)") == 1   # chart, Data tab, lower panes


def test_replay_closes_a_day_row_at_the_end_of_its_day():
    z = HTML[HTML.index("const shut=t=>{"):]
    assert "mcSessEnd(dayOf(d0),fu,true)" in z[:400]                  # half days end at 13:15 / 13:00
    assert "return rs>=86400?shut(t):t+rs<=T;" in HTML
    assert "MC.R.T=mcREnd(B[k].time,n);" in HTML and "R.T=mcREnd(L.all[j].time,n);" in HTML   # a month has its own length


def test_alerts_look_at_every_new_bar_not_only_the_last():
    i = HTML.index("const mcAlerts=P=>{")
    fn = HTML[i:HTML.index("// one drawing on the overlay (g: the 2d context", i)]
    assert "while(i0>0&&B[i0].time>was.t)i0--;" in fn and "for(let i=i0;i<n&&!q;i++)" in fn
    assert "try{mcIAlChk(P,i0);}catch(_e){}" in fn and "while(i>=i0&&!mcIAlTest(P,q,i))i--;if(i<i0)return;" in HTML   # study alerts: one note for a batch
    assert "if(P.jumped&&!P.hiEnd&&P.rT==null&&dayOf(b.time)<etToday()){P.alSig=null;return;}" in fn   # a past day read on is not news
    assert "if(td&&(old?td.w>=was.w:x.time<td.e))continue;" in fn                          # told once, whatever the bar size
    assert "was.k!==k||b.time<was.t" in fn                                  # another chart or a step back tells nothing
    assert "mcRlFire(P,d,v,up,q);" in fn and "mcDt(P,q.time)" in fn          # with the time of the bar that crossed


def test_synced_crosshair_never_lands_on_an_older_day():
    i = HTML.index("const mcXhBar=(Q,t,t0,nP)=>{")
    fn = HTML[i:i + 900]
    assert "if(j!=null&&mcHolds(Q,j,t))return j;if(n>nP)return null;" in fn
    assert "(nP>=1440?day(B[j].time)===day(t):t-mcBarEnd(Q,B[j].time)<=900)" in fn
    assert "b.time<t0||b.time>=mcREnd(t0,nP)" in fn
    assert "const j=mcXhBar(Q,t,+p.time,nP);if(j==null){clr();return;}" in HTML


def test_go_to_a_day_outside_the_file_says_so():
    assert "if(/has no bars in the padded window|not found in master/.test(String(e&&e.message||e))){mcNote(Q," in HTML


def test_a_trade_only_looked_at_is_not_kept_as_changed():
    i = HTML.index("const mcWsSnap=()=>{")
    assert "if(typeof Q.legCs!=='boolean')delete p.lc;" in HTML[i:i + 500]


def test_a_week_told_on_monday_does_not_silence_tuesday():
    assert "e:z?Math.min(e,bucket(z.t,1/60)+(P.rowSec||60)):e};" in HTML
    assert "(MC.P||[]).forEach(Q=>{Q.alSig=null;});};" in HTML            # a step back in replay starts every chart afresh


def test_compare_line_ends_at_the_replay_time_and_covers_old_days():
    i = HTML.index("const mcCmpDraw=P=>{")
    fn = HTML[i:HTML.index("const mcCmpSig=", i)]
    assert "mcCmpAt(P,Z,P.rT):P.cmpB" in fn and "P.cmpZ.key===key?P.cmpZ:null" in fn   # only what had closed; never the market picked before
    assert "F.slice(0,j).concat(agg(mcRtCut(P.cmp,M.slice(a),Z.rs,T),Z.n))" in HTML
    assert "const mcCmpPut=(P,Z)=>{baSet(Z.D,baOn());" in HTML and "mcCmpPut(P,P.cmpZ);P.dirty=true;" in HTML   # one price basis, ADJ button included
    assert "mcCmpFill(P,key)" in fn                                   # days the chart shows and the line does not
    assert "M=mcRtCut(P.sym,P.M,P.rowSec,P.rT);P.bars=agg(M,n);" in HTML   # the chart itself uses the same rule
    j = HTML.index("const mcCmpFill=async(P,key)=>{")
    fill = HTML[j:HTML.index("const mcCmpLoad=", j)]
    assert "if(!D[d])Z.no[d]=1;" in fill and "if(nx)Z.lo=f;" in fill   # a day the market does not have is asked once
    assert "Date.now()-Z.err<30000" in fill                           # a failed read is not asked again at once


def test_day_change_reads_the_day_before():
    assert "((S.pdc&&S.pdc!=='hidden')||S.dayChg)&&!P.endLo" in HTML


def test_replay_knows_a_trade_only_as_far_as_its_clock():
    i = HTML.index("const mcRtTr=(P,x)=>{")
    fn = HTML[i:HTML.index("const mcTrds=", i)]
    assert "if(!x||!P||P.rT==null)return x;" in fn and "if(e!=null&&e>=T)return null;" in fn   # not entered yet = not there
    assert "_xt2:null,_xtS:null,_xp:null,_why:'',_usd:null" in fn                              # not closed yet = no exit, no result
    j = HTML.index("const mcMkDraw=P=>{")
    mk = HTML[j:j + 3200]
    assert "mcTrds(P).filter(" in mk and "P.src.trades()" not in mk
    for name in ("const mcExtL=P=>{", "const mcTConn=(P,g,xOf,pw,ph)=>{"):
        k = HTML.index(name)
        assert "mcTrds(P)" in HTML[k:k + 900] and "P.src.trades()" not in HTML[k:k + 900]
    assert "{x:mcRtTr(P,MC.T.x)}" in HTML                                                      # the focused trade's lines
    assert "if(P.rT!=null&&q.t>=P.rT)return;" in HTML                                          # notes


def test_replay_hides_later_stop_moves_and_the_result():
    i = HTML.index("const mcRtMk=(P,m)=>{")
    fn = HTML[i:HTML.index("const mcTrds=", i)]
    assert "if(!i)return true;" in fn and "return t==null||t<P.rT;" in fn        # the first rung is known at the entry
    assert "{target_px:t[0].px}" in fn                                            # target_px is where it ended up, not where it began
    assert "mcRtMk(P,T.src0.marks(MC.T.x,P.days))" in HTML                        # the day marks are kept per trade object, not per copy
    assert "excursion(xs,P.rT==null?M:mcRtCut(P.sym,M,M===P.M?P.rowSec:60,P.rT),null,n)" in HTML
    j = HTML.index("const mcTBar=()=>{")
    bar = HTML[j:HTML.index("const mcTStep=", j)]
    assert "x=mcRtTr({rT:rT},T.x)" in bar and "not entered yet" in bar
    assert "if(MC.T)mcTBar();" in HTML[HTML.index("const mcRBar=()=>{"):][:120]   # redrawn at every replay step


def _sent():
    i = HTML.index("const mcSent=(L,keep)=>{")
    return HTML[i:HTML.index("\n", i)]


def test_newest_wins_over_a_day_still_being_read():
    i = HTML.index("const mcNav=(P,k)=>{")
    assert "if(k==='x'){const L=MC.cfg.sync.time?mcVis():[P];mcSent(L);" in HTML[i:i + 700]
    fn = _sent()
    assert "if(Q.jumpD&&Q.rT==null){Q.jumpTok=(Q.jumpTok||0)+1;Q.jumpD=null;mcMsg(Q);}" in fn
    assert "if(!keep)MC.cnGoN=(MC.cnGoN||0)+1;" in fn                             # and over a trade or note click still waiting for its bars
    assert "Q.kpTok=(Q.kpTok||0)+1;" in fn                                        # and over a view an interval change wanted to keep


def test_the_last_place_the_chart_was_sent_to_wins():
    # a range button, Go to, a trade click, the replay date: the newest click ends what an older one is still reading
    for start in ("const mcRng=async k=>{", "const mcGoto=async d=>{"):
        i = HTML.index(start)
        fn = HTML[i:i + 4200]
        assert "mcSent((MC.cfg.sync.time||MC.cfg.sync.range)?mcVis():[P]),mine=()=>mcAlive()&&MC.navN===tk;" in fn
    assert "await mcBack(P,from,8,mine);if(!mine())return;" in HTML
    assert "await mcBack(Q,t,12,mine);if(mine())fin();" in HTML
    assert "&&mine()&&(P.busy||!(P.bars||[]).length)&&!P.err;k++)await mcIdleWait(25);if(!mine())return;" in HTML   # Go to pressed while the chart loads waits for the bars
    assert "await mcBack(P,t,12,mine);go();" in HTML                              # replay from a date
    assert "mcSent(null);const tok=MC.cnGoN,live=" in HTML                        # a trade / note click
    assert "if(MC.P[MC.act]&&MC.P[MC.act].tf!==tf)mcSent(null,true);" in HTML     # an interval ends a range still reading, not a trade click (it sets the interval itself)


def test_a_held_view_keeps_its_empty_room():
    i = HTML.index("const mcRange=(P,f,t,room)=>{")
    fn = HTML[i:i + 1100]
    assert "fw=!!room&&n<room.n&&n-1>=f+(t-f)/3&&n-1<=t" in fn and "hold=!!room&&room.n>0&&(n>=room.n||fw)" in fn   # fewer bars (replay): held while the last one is in view
    assert "if(t-f>=n+10&&!hold)" in fn and "if(t>n+mR)" in fn and "if(f<-mL)" in fn
    j = HTML.index("const mcDraw0=(P,keep)=>{")
    dr = HTML[j:j + 14000]
    assert "mcRange(P,lr.from+k,lr.to+k,{n:nBars,from:lr.from,to:lr.to})" in dr
    assert "if(keep==='stay'&&lr){const k=first==null?0:Math.max(0,P.bars.findIndex(b=>b.time>=first));mcRange(P,lr.from+k,lr.to+k,{n:nBars" in dr


def test_a_hidden_chart_does_not_ring_for_a_crossing_older_than_the_alert():
    i = HTML.index("const mcAlHid=m=>{")
    fn = HTML[i:HTML.index("\n", i)]
    assert "Q.el.style.display==='none'&&mcMk(Q)===m)Q.alSig=null;" in fn
    assert "const mcDSave=(m,noHist)=>{mcAlHid(m);" in HTML                       # a line made, moved or switched on again
    assert HTML.count("mcAlHid(mcMk(P));mcSave();") == 2                          # a study alert made or switched on again


def test_a_swapped_full_size_chart_keeps_its_empty_room():
    assert "mcRange(P,q.from+k,q.to+k,{n:q.n,from:q.from,to:q.to});},80);" in HTML


def test_best_and_worst_price_of_a_trade_come_from_minute_bars_on_every_size():
    """12-27: a chart of 5 minutes and up holds 5-minute rows; they missed the start of the trade and counted prices after the exit."""
    i = HTML.index("const mcTMin=P=>")
    f = HTML[i:HTML.index("const mcTPrep=P=>", i)]
    assert "(P.rowSec||60)>60" in f and "browseSrc(P.sym,'1m')" in f
    assert "baSet(z.D,baOn())" in f                  # ADJ on / off like the candles
    assert "mcRows({days:z.D,eth:true})" in f and "return mcTAll(P);" in f   # 12-30: an RTH chart hides the night bars, the trade still went through them
    assert "return P.M;}if(z.fail)P.exNo=" in f and "if(!z.D)return null;" in f   # no minute bars at all: its rows, named; a failed read: a line that says so and no figure
    assert "z.no=true" in f and "else z.fail=Date.now();" in f and "R.every(r=>r))z.D=D;else z.no=true" not in f
    assert "near(x._et)" in f and "brNotIn(e)?{days:{}}" in f       # an answer without the days of the trade is a failure too
    assert "else if(q.exNo)label(q.exNo," in HTML
    assert "const M=mcTMin(P);" in HTML
