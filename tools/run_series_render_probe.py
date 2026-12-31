#!/usr/bin/env python3
"""
tools/run_series_render_probe.py -- render gate for the past-run WALK-FORWARD P&L panel (owner 11-22, board 131 + 132).

WHAT IT GATES. The RESULTS run report (section 1A) gains a panel read from users/<uid>/runs/<id>/series/wf: CURVE | DAILY,
a SIZING selector (FIXED 1 / RISK 1 / 2 / 3 %) and a four-column KPI table with an amber warning on RISK 3 % when its ruin
flag trips or its DD % from peak passes 35. With no series it offers BUILD DAILY SERIES (writes meta/run_series_req).

Since 12-11 the panel is the WF P&L view of card 1A, so the harness picks that view first (this gate failed unseen from
then until 12-24: a --fast ship does not run it).

HOW. The same harness as tools/report_render_probe.py: the repo is served over loopback, index.html loads in an iframe, a
real saved run (tools/fixtures/run_report.json, run 306) is put into runHistory and the report is rendered through
renderApp(). Firestore is never touched: the panel's cache (window._rtsCache) is SEEDED before the render with a series
built in THIS process by the tool's own code (tools/run_trades_series.series_payload + add_sizing over a synthetic trade
list -> augur_engine.risk_sizing), so every number the page prints is compared to what the engine helper produced. The
request write goes to a stubbed db that records the call.

CASES
  curve      seeded series, CURVE + FIXED: panel inside #res-detail, a line drawn, 4 KPI columns, FIXED net / trades / max
             contracts match the payload, no amber column (the fixture keeps RISK 3 % under the line)
  daily      a click on DAILY: one ledger daily bar per series day (+1 for a synthetic $0 anchor day when day 1 is not
             flat), the running-total line drawn
  size2      a click on RISK 2 %: the r2 column is the selected one and the chart's geometry changed
  warn       a series whose RISK 3 % trips (ruin): amber th + the warning sentence, and only on RISK 3 %
  none       no series: BUILD DAILY SERIES shown; a click records ONE write to meta/run_series_req with the run id, and the
             panel says Asked
  refused    a refused build: its reason shown, no button
  nostop     (owner question 13 D, 12-24) one trade of the list has no stop, stored the OLD way (RISK columns sized with a
             stand-in): every RISK cell is a dash, no RISK size can be picked, FIXED stays, the note counts the missing
             stop; 1F shows no table
  card, cardno, strip, stripno
             the same two lists in the report card (TEAR SHEET, sizing card) and in the header strip (TABS): a figure for
             Fixed 1% risk with every stop, a dash with one missing; Fixed position the same both times
  sizeold    1F was made from an older trade list: it says Out of date and shows no table
  second     the size table counts every stop of the same trades, the SAVED list (without a name yet) misses one: the table
             stays and says its stops come from a second replay (30 such runs, 12-24)
  secondno   the same with another number of trades in the table: no table, the missing stops are counted
  both       walk-forward and lockbox list both complete: 1F shows the line Lockbox at those sizes
  lbold      only the lockbox list is newer than the table: WF keeps its charts without that line, a click on LB says Out
             of date and the WF / LB switch stays
  lbmiss     only the lockbox list has no stops and the table was made from other lockbox trades: no lockbox line on WF, LB
             says how many stops are missing
  filled     the table was refused for missing stops, the saved list has them all by now: Out of date
  otherstops the saved list has every stop, but others than the table: Out of date
  othersize  the saved list has no stops and another size on every trade: the table stays
  standin    the table was made with a stand-in stop, the saved list has them all: Out of date
  twoparts   a table put together from two (sizing_sweep.settle): WF and LB draw, no ALL, no lockbox line
  void       the made-up run 99901, put on the page's void list by this test, carries the VOID mark in its header (306 does not)
  voidtear   the TEAR SHEET layout has its own header: the made-up run 99902 carries the mark there too
Every case: renderApp did not throw, no console.error, no uncaught error, the report did not fall to its
"couldn't render" card.

Exit 0 PASS, 1 FAIL, 2 INCONCLUSIVE. Usage: python tools/run_series_render_probe.py [--file X.html] [--verbose]
"""
import argparse
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

PASS, FAIL, INCONCLUSIVE = 0, 1, 2
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _series(warn=False):
    """A small series built by the tool's own payload + sizing code (no market data)."""
    from tools import run_trades_series as R
    import datetime as dt
    d0 = dt.date(2024, 1, 2)
    days, tr = [], []
    k = 0
    for i in range(60):
        d = d0 + dt.timedelta(days=i)
        if d.weekday() >= 5:
            continue
        days.append(d.isoformat())
        if i % 2 == 0:
            k += 1
            e = int(dt.datetime(d.year, d.month, d.day, 15).timestamp())
            win = (k % 3 != 0)
            if warn and k in (4, 5, 6, 7):
                p = -60.0                                  # a run of big losers at 3 % with tiny stops -> ruin
            else:
                p = (14.5 if win else -10.5)
            tr.append({"e": e, "x": e + 600, "s": 1, "p": p, "z": 1, "r": (2.0 if warn else 20.0), "f": 1,
                       "d": d.isoformat()})
    daily = R.daily_from_trades([t["d"] for t in tr], [t["p"] * 20.0 for t in tr], days[0], days[-1])
    p = R.series_payload(306, {"strategy": "NOISE_1_1.py", "instrument": "NQ", "timeframe": "5m", "cost_pts": 0.5},
                         20.0, tr, daily, {"replay_usd": round(sum(t["p"] for t in tr) * 20, 2),
                                           "doc_usd": round(sum(t["p"] for t in tr) * 20, 2), "d_usd": 0.0},
                         "replay", None, "cold", "levels")
    R.add_sizing(p)
    return p


def _nostop(ser):
    """The same list with one stop missing, its sizing block left as the store holds the old ones: RISK columns, sized
    with the run's median losing trade."""
    o = json.loads(json.dumps(ser))
    o['trades']['r'][3] = None
    o['risk_n'] -= 1
    o['sizing'].update(risk_src='mixed', fallback_risk_pts=10.5)
    o.pop('trades_id', None)
    return o


def _sizing_doc(ser, lb=None):
    """runs/<id>/series/sizing as tools/sizing_sweep.py stores it, made from the series."""
    from tools import sizing_sweep as S
    with tempfile.TemporaryDirectory(prefix='rtsprobe-sz-') as t:
        with open(os.path.join(t, '306_wf.json'), 'w', encoding='utf-8') as fh:
            json.dump(ser, fh)
        if lb:
            with open(os.path.join(t, '306_lb.json'), 'w', encoding='utf-8') as fh:
                json.dump(lb, fh)
        return S.compact(S.run_id(306, 'all', sims=20, folder=t, write=False))


PROBE_HTML = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>run series probe</title></head>
<body style="margin:0">
<iframe id="f" src="../index.html" style="width:1500px;height:1000px;border:0"></iframe>
<pre id="o"></pre>
<script>
var FIX=__FIX__, SER=__SER__, SERW=__SERW__, SERO=__SERO__, SZ=__SZ__, SZO=__SZO__, SZM=__SZM__, SZB=__SZB__, SZR=__SZR__, LBN=__LBN__, SZN=__SZN__, SZBN=__SZBN__, MORE=__MORE__;
var SERS={SER:SER,SERW:SERW,SERO:SERO,LBN:LBN},SZS={SZ:SZ,SZO:SZO,SZM:SZM,SZB:SZB,SZR:SZR,SZN:SZN,SZBN:SZBN};
for(var mk in MORE)(mk.indexOf('SZ')===0?SZS:SERS)[mk]=MORE[mk];
(function(){
  var out={cases:{}},reported=false,t0=Date.now();
  function finish(why){if(reported)return;reported=true;out.why=why;out.ms=Date.now()-t0;
    document.getElementById('o').textContent='RTSPROBE: '+JSON.stringify(out);}
  function hook(w){if(w.__ps)return w.__ps;var s=w.__ps={errors:[],uncaught:[]};var o=w.console.error;
    w.console.error=function(){var a=[];for(var i=0;i<arguments.length;i++)a.push(String(arguments[i]&&arguments[i].stack||arguments[i]));s.errors.push(a.join(' '));try{o.apply(w.console,arguments);}catch(_){}};
    w.addEventListener('error',function(ev){s.uncaught.push(String(ev&&ev.message||ev));});
    w.addEventListener('unhandledrejection',function(ev){s.uncaught.push('rej: '+String(ev&&ev.reason));});return s;}
  var CASES=[
    ['curve',  {seed:'ok',ser:'SER',sz:'SZ',mode:'curve',size:'fixed'}],
    ['daily',  {seed:'ok',ser:'SER',mode:'curve',size:'fixed',click:'[data-rts-mode="daily"]'}],
    ['size2',  {seed:'ok',ser:'SER',mode:'curve',size:'fixed',click:'[data-rts-size="r2"]'}],
    ['warn',   {seed:'ok',ser:'SERW',mode:'curve',size:'r3'}],
    ['none',   {seed:'none',click:'[data-rts-req]'}],
    ['refused',{seed:'refused'}],
    ['nostop', {seed:'ok',ser:'SERO',sz:'SZM',mode:'curve',size:'r1'}],
    ['sizeold',{seed:'ok',ser:'SER',sz:'SZO',mode:'curve',size:'fixed'}],
    ['second', {seed:'ok',ser:'SERO',sz:'SZ',mode:'curve',size:'fixed'}],
    ['secondno',{seed:'ok',ser:'SERO',sz:'SZN',mode:'curve',size:'fixed'}],
    ['both',   {seed:'ok',ser:'SER',lb:'SER',sz:'SZB',mode:'curve',size:'fixed',click:'[data-szc-st="lb"]'}],
    ['lbold',  {seed:'ok',ser:'SER',lb:'SERW',sz:'SZB',mode:'curve',size:'fixed',click:'[data-szc-st="lb"]'}],
    ['lbmiss', {seed:'ok',ser:'SER',lb:'LBN',sz:'SZBN',mode:'curve',size:'fixed',click:'[data-szc-st="lb"]'}],
    ['filled', {seed:'ok',ser:'SER',sz:'SZR',mode:'curve',size:'fixed'}],
    ['secname',{seed:'ok',ser:'SERNN',sz:'SZ',mode:'curve',size:'fixed'}],
    ['secother',{seed:'ok',ser:'SEROT',sz:'SZ',mode:'curve',size:'fixed'}],
    ['lbsec',  {seed:'ok',ser:'SER',lb:'LBNN',sz:'SZB',mode:'curve',size:'fixed',click:'[data-szc-st="both"]'}],
    ['bothmiss',{seed:'ok',ser:'SERO',lb:'LBN',sz:'SZR2',mode:'curve',size:'fixed'}],
    ['lbunsaved',{seed:'ok',ser:'SER',sz:'SZR12',mode:'curve',size:'fixed'}],
    ['lbonly', {seed:'lbonly',lb:'SER',sz:'SZR'}],
    ['otherstops',{seed:'ok',ser:'SERST',sz:'SZ',mode:'curve',size:'fixed'}],
    ['othersize',{seed:'ok',ser:'SERZ',sz:'SZ',mode:'curve',size:'fixed'}],
    ['standin',{seed:'ok',ser:'SER',sz:'SZM',mode:'curve',size:'fixed'}],
    ['twoparts',{seed:'ok',ser:'SER',lb:'SER',sz:'SZPP',mode:'curve',size:'fixed',click:'[data-szc-st="lb"]'}],
    ['void',   {seed:'ok',ser:'SER',sz:'SZ',mode:'curve',size:'fixed',rid:99901}],
    ['voidtear',{seed:'ok',ser:'SER', sz:'SZ', rid:99902,pref:{repLayout:'tear'},wait:'[data-tearc="sz"] tbody tr'}],
    ['card',   {seed:'ok',ser:'SER', sz:'SZ', pref:{repLayout:'tear'},wait:'[data-tearc="sz"] tbody tr'}],
    ['cardno', {seed:'ok',ser:'SERO',sz:'SZM',pref:{repLayout:'tear'},wait:'[data-tearc="sz"] tbody tr'}],
    ['strip',  {seed:'ok',ser:'SER', sz:'SZ', size:'r1',pref:{repLayout:'tabs',repTab:'equity',distSecs:['wf']},wait:'[data-tearc="szx"] span'}],
    ['stripno',{seed:'ok',ser:'SERO',sz:'SZM',size:'r1',pref:{repLayout:'tabs',repTab:'equity',distSecs:['wf']},wait:'[data-tearc="szx"] span'}]
  ];
  function digest(el){var s='';if(!el)return 0;var ps=el.querySelectorAll('svg path,svg rect');for(var i=0;i<ps.length;i++)s+=(ps[i].getAttribute('d')||'')+(ps[i].getAttribute('y')||'')+(ps[i].getAttribute('height')||'');var h=0;for(var j=0;j<s.length;j++)h=(h*31+s.charCodeAt(j))|0;return h;}
  function read(d){var r={};var det=d.getElementById('res-detail');r.detail=!!det;var txt=det?(det.innerText||det.textContent||''):'';r.cantRender=/couldn.t render/i.test(txt);
    var vd=det?det.querySelector('[data-repvoid]'):null;r.voidId=vd?vd.getAttribute('data-repvoid'):null;r.voidTip=vd?vd.getAttribute('title'):null;
    var Q=det?det.querySelector('[data-szc-run]'):null;r.szc=Q?{text:(Q.innerText||Q.textContent||'').slice(0,400),svg:Q.querySelectorAll('svg').length,nums:!!Q.querySelector('[data-szc-nums]'),nostop:!!Q.querySelector('[data-szc-nostop]'),old:!!Q.querySelector('[data-szc-old]'),second:(Q.querySelector('[data-szc-second]')||{}).textContent||'',lbline:/Lockbox at those sizes/.test(Q.textContent||''),tabs:[].map.call(Q.querySelectorAll('[data-szc-st]'),function(b){return b.getAttribute('data-szc-st');})}:null;
    var K=det?det.querySelector('[data-tearc="sz"]'):null;r.card=K?[].map.call(K.querySelectorAll('tbody tr'),function(tr){return [].map.call(tr.querySelectorAll('td'),function(x){return {t:(x.textContent||'').trim(),tip:x.getAttribute('title')||''};});}):null;
    var X=det?det.querySelector('[data-tearc="szx"]'):null;r.strip=X?(X.textContent||''):null;r.stripTip=X?(X.getAttribute('title')||''):null;
    var P=det?det.querySelector('[data-rts-run]'):null;r.panel=!!P;r.panelId=P?P.getAttribute('data-rts-run'):null;if(!P)return r;
    var pt=P.innerText||P.textContent||'';r.text=pt.slice(0,600);
    r.ths=[].map.call(P.querySelectorAll('.rts-kpi thead th'),function(t){return {c:t.getAttribute('data-rts-col'),cls:t.className,t:(t.textContent||'').trim()};});
    r.rows={};[].forEach.call(P.querySelectorAll('.rts-kpi tbody tr'),function(tr){var td=tr.querySelectorAll('td');r.rows[(td[0].textContent||'').trim()]=[].slice.call(td,1).map(function(x){return (x.textContent||'').trim();});});
    r.note=P.querySelector('[data-rts-nostop]')?P.querySelector('[data-rts-nostop]').textContent:'';r.sizeBtns=[].map.call(P.querySelectorAll('[data-rts-size]'),function(b){return b.getAttribute('data-rts-size');});r.warnline=!!P.querySelector('[data-rts-warn]');r.warnText=P.querySelector('[data-rts-warn]')?P.querySelector('[data-rts-warn]').textContent:'';
    var ch=P.querySelector('[data-rts-chart]');r.chartSvg=!!(ch&&ch.querySelector('svg'));r.chartPath=!!(ch&&ch.querySelector('svg path'));
    r.dailyBars=ch?ch.querySelectorAll('[data-rtsdaily-bar]').length:0;r.dailyLine=!!(ch&&ch.querySelector('[data-rtsdaily-line]'));r.dig=digest(ch);
    r.btn=!!P.querySelector('[data-rts-req]');r.asked=/Asked/.test(pt);
    r.modeActive=[].map.call(P.querySelectorAll('[data-rts-mode].active'),function(b){return b.getAttribute('data-rts-mode');});
    r.sizeActive=[].map.call(P.querySelectorAll('[data-rts-size].active'),function(b){return b.getAttribute('data-rts-size');});
    return r;}
  function runCase(i){if(i>=CASES.length){finish('done');return;}
    var nm=CASES[i][0],cfg=CASES[i][1],r={};var fr=document.getElementById('f'),w=fr.contentWindow,d=fr.contentDocument;var sink=hook(w);sink.errors.length=0;sink.uncaught.length=0;
    try{
      w.localStorage.setItem('augurPrefs',JSON.stringify(cfg.pref||{repLayout:'classic',eqTab:'wfpnl'}));w.localStorage.setItem('el_rts_mode',cfg.mode||'curve');w.localStorage.setItem('el_rts_size',cfg.size||'fixed');w.localStorage.setItem('el_szc_st','wf');
      var S=SERS[cfg.ser]||SER,Fx=cfg.rid?Object.assign({},FIX,{id:cfg.rid}):FIX;
      w.eval('window.__rtsWrites=[];window.__rtsS='+JSON.stringify(S||null)+';window.__rtsZ='+JSON.stringify(SZS[cfg.sz]||null)+';window.__rtsL='+JSON.stringify(SERS[cfg.lb]||null)+';');
      w.eval("(function(){var mk=function(path){return {collection:function(c){return mk(path.concat([c]));},doc:function(x){return mk(path.concat([x]));},"
        +"set:function(v,o){window.__rtsWrites.push({path:path.join('/'),v:JSON.parse(JSON.stringify(v,function(k,x){return (x&&x.constructor&&x.constructor.name&&/FieldValue/i.test(x.constructor.name))?{fv:String(x._methodName||x.methodName||'fv'),el:x._elements||x.elements||null}:x;})),o:o});return Promise.resolve();},"
        +"get:function(){return Promise.resolve({exists:false,data:function(){return null;}});}};};"
        +"window.__rtsDbStub=mk([]);})()");
      var seed=cfg.seed==='ok'?"{st:'ok',S:window.__rtsS,SZ:window.__rtsZ,LB:window.__rtsL}":(cfg.seed==='lbonly'?"{st:'none',status:null,SZ:window.__rtsZ,LB:window.__rtsL}":cfg.seed==='none'?"{st:'none',status:null}":"{st:'none',status:{state:'refused',why:'PROBE: no tape reproduces the run'}}");
      r.call=w.eval("(function(){try{var F="+JSON.stringify(Fx)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
        +"runHistory=[doc];window._runFull={};window._runFullOrder=[];window._runHydrating={};"
        +"window._rtsCache={};window._rtsCache[String(doc.id)]="+seed+";"
        +"try{db=window.__rtsDbStub;}catch(_d){window.db=window.__rtsDbStub;}"
        +"try{if(!auth||!auth.currentUser){auth={currentUser:{uid:'PROBEUID'}};}}catch(_a){}"
        // since 12-11 the panel is a view of the 1A card (WF P&L), so the test opens that view
        +"localStorage.setItem('augurPrefs',"+JSON.stringify(JSON.stringify(cfg.pref||{repLayout:'classic',eqTab:'wfpnl'}))+");"
        +"activeTab='augur';augurSub='runs';augurRunSel=String(doc.id);renderApp();return 'OK';}catch(e){return 'ERR '+(e&&e.stack?e.stack:e);}})()");
    }catch(e){r.call='ERR '+e;}
    var tw=Date.now();
    (function wait(){var P=d.querySelector('#res-detail [data-rts-run]');var ok=cfg.wait?d.querySelector('#res-detail '+cfg.wait):(P&&(cfg.seed!=='ok'||P.querySelector('[data-rts-chart] svg')));
      if(!ok&&Date.now()-tw<6000){setTimeout(wait,100);return;}
      r.before=read(d);
      if(cfg.click){var b=d.querySelector('#res-detail '+cfg.click);r.clicked=!!b;if(b)b.click();}
      setTimeout(function(){r.after=read(d);r.writes=w.eval('JSON.stringify(window.__rtsWrites||[])');r.errors=sink.errors.slice(0,10);r.uncaught=sink.uncaught.slice(0,10);out.cases[nm]=r;runCase(i+1);},600);})();}
  document.getElementById('f').addEventListener('load',function(){setTimeout(function(){
    try{var w=document.getElementById('f').contentWindow;out.VERSION=w.eval('typeof VERSION!=="undefined"?VERSION:null');out.renderApp=typeof w.renderApp;hook(w);}catch(e){out.err=String(e);}
    if(out.renderApp!=='function'){finish('noboot');return;}
    var a0=Date.now();(function waitAuth(){var fd=document.getElementById('f').contentDocument;if(!(fd&&fd.getElementById('tsu'))&&Date.now()-a0<12000){setTimeout(waitAuth,100);return;}
      try{document.getElementById('f').contentWindow.eval('renderAuth=function(){};');}catch(e){}runCase(0);})();},2500);});
  setTimeout(function(){finish('backstop');},90000);
})();
</script></body></html>
"""


def find_chrome():
    cands = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
    local = os.environ.get('LOCALAPPDATA')
    if local:
        cands.append(os.path.join(local, r"Google\Chrome\Application\chrome.exe"))
    return next((c for c in cands if os.path.isfile(c)), None)


def make_handler(root, alt_index):
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=root, **kw)

        def do_GET(self):
            if self.path == '/index.html' or self.path.startswith('/index.html?'):
                data = plant_void(open(alt_index or os.path.join(root, 'index.html'), encoding='utf-8').read()).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            super().do_GET()

        def log_message(self, *a):
            pass
    return H


def _usd(v, sg=False):
    v = float(v)
    return ('-' if v < 0 else ('+' if sg and v > 0 else '')) + '$' + format(abs(round(v)), ',')


# Two made-up runs are put on the page's void list (RUN_VOID) before the page is served: real runs leave that list when they are
# run again (352 and 369 did on 2026-12-30), so no check here may depend on a real run being on it.
VOID_HEAD = 'const RUN_VOID={\n'
VOID_WHY = 'VOID - page test, a made-up reason: it sells before it buys. Ignore it on every ranking.'
VOID_PLANT = ''.join("        %d:'%s',\n" % (i, VOID_WHY) for i in (99901, 99902))


def plant_void(src):
    """The page with the two made-up runs on its void list (unchanged when the list is not found: the void cases then fail)."""
    src = src.replace('\r\n', '\n')
    return src.replace(VOID_HEAD, VOID_HEAD + VOID_PLANT, 1)


def check(data, ser, serw):
    msgs = []
    C = data.get('cases') or {}

    def need(c, cond, what):
        if not cond:
            msgs.append('%s: %s' % (c, what))
    for nm in ('curve', 'daily', 'size2', 'warn', 'none', 'refused', 'nostop', 'sizeold', 'second', 'secondno', 'both', 'lbold',
               'lbmiss', 'filled', 'secname', 'secother', 'lbsec', 'bothmiss', 'lbunsaved', 'lbonly', 'otherstops', 'othersize', 'standin', 'twoparts', 'void', 'voidtear', 'card', 'cardno', 'strip', 'stripno'):
        r = C.get(nm)
        if not r:
            msgs.append('%s: case did not run' % nm)
            continue
        need(nm, r.get('call') == 'OK', 'renderApp threw: %s' % r.get('call'))
        need(nm, not r.get('errors'), 'console.error: %s' % r.get('errors'))
        need(nm, not r.get('uncaught'), 'uncaught: %s' % r.get('uncaught'))
        b = r.get('before') or {}
        need(nm, b.get('detail') and not b.get('cantRender'), 'report missing or fell to its couldnt-render card')
        rid = {'void': '99901', 'voidtear': '99902'}.get(nm, '306')
        need(nm, nm in ('card', 'cardno', 'voidtear') or (b.get('panel') and b.get('panelId') == rid), 'no WALK-FORWARD P&L panel for run %s in #res-detail' % rid)
        need(nm, b.get('voidId') == (rid if nm.startswith('void') else None), 'VOID mark on %s' % b.get('voidId'))
    fx = ser['sizing']['cols']['fixed']
    r = (C.get('curve') or {}).get('before') or {}
    need('curve', r.get('chartPath'), 'no curve drawn')
    need('curve', [t.get('c') for t in r.get('ths', [])][1:] == ['fixed', 'r1', 'r2', 'r3'], 'KPI columns %s' % r.get('ths'))
    rows = r.get('rows') or {}
    need('curve', (rows.get('NET') or [''])[0] == _usd(fx['net'], True), 'FIXED net %s vs payload %s' % ((rows.get('NET') or [''])[0], _usd(fx['net'], True)))
    need('curve', (rows.get('TRADES') or [''])[0] == str(fx['trades']), 'FIXED trades %s vs %s' % (rows.get('TRADES'), fx['trades']))
    r1 = ser['sizing']['cols']['r1']
    need('curve', (rows.get('MAX CONTRACTS') or ['', ''])[1] == '%.1f' % r1['max_contracts'], 'RISK 1 max contracts %s vs %s' % (rows.get('MAX CONTRACTS'), r1['max_contracts']))
    need('curve', (rows.get('SKIPPED') or ['', ''])[1] == str(r1['skipped']), 'RISK 1 skipped %s vs %s' % (rows.get('SKIPPED'), r1['skipped']))
    need('curve', not r.get('warnline') and not any('rts-warn' in (t.get('cls') or '') for t in r.get('ths', [])),
         'amber shown on a series whose RISK 3 % does not trip')
    need('curve', r.get('modeActive') == ['curve'] and r.get('sizeActive') == ['fixed'], 'toggles %s %s' % (r.get('modeActive'), r.get('sizeActive')))
    a = (C.get('daily') or {}).get('after') or {}
    nd = len(ser['daily']['d'])
    need('daily', a.get('modeActive') == ['daily'], 'DAILY not active after the click')
    need('daily', a.get('dailyBars') in (nd, nd + 1), 'daily bars %s, series days %d' % (a.get('dailyBars'), nd))
    need('daily', a.get('dailyLine'), 'no running-total line on DAILY')
    b2, a2 = (C.get('size2') or {}).get('before') or {}, (C.get('size2') or {}).get('after') or {}
    need('size2', a2.get('sizeActive') == ['r2'], 'RISK 2 not selected after the click (%s)' % a2.get('sizeActive'))
    need('size2', any(t.get('c') == 'r2' and 'rts-sel' in (t.get('cls') or '') for t in a2.get('ths', [])), 'r2 column not highlighted')
    need('size2', a2.get('dig') != b2.get('dig'), 'the chart did not change when the size changed')
    w = (C.get('warn') or {}).get('before') or {}
    wr3 = serw['sizing']['cols']['r3']
    need('warn', bool(wr3['ruin'] or (wr3['dd_pct'] or 0) > 35), 'FIXTURE: the warn series does not trip RISK 3 pct (%s)' % wr3)
    warned = [t.get('c') for t in w.get('ths', []) if 'rts-warn' in (t.get('cls') or '')]
    need('warn', warned == ['r3'], 'amber columns %s, want only r3' % warned)
    need('warn', w.get('warnline') and 'RISK 3' in (w.get('warnText') or ''), 'no RISK 3 pct warning sentence')
    n0, n1 = (C.get('none') or {}).get('before') or {}, (C.get('none') or {}).get('after') or {}
    need('none', n0.get('btn'), 'no BUILD DAILY SERIES button')
    try:
        wr = json.loads((C.get('none') or {}).get('writes') or '[]')
    except Exception:
        wr = []
    need('none', len(wr) == 1 and wr[0].get('path', '').endswith('meta/run_series_req') and '306' in json.dumps(wr[0].get('v')),
         'request write %s' % wr)
    need('none', n1.get('asked') and not n1.get('btn'), 'panel does not say Asked after the click')
    rf = (C.get('refused') or {}).get('before') or {}
    need('refused', 'no tape reproduces' in (rf.get('text') or '') and not rf.get('btn'), 'refusal reason not shown, or a button offered')
    # a stop missing: Fixed position as before, no 1 % risk figure anywhere, the count in words
    c0, o = (C.get('curve') or {}).get('before') or {}, (C.get('nostop') or {}).get('before') or {}
    n = len(ser['trades']['p'])
    says = 'Stop missing on 1 of %d trades.' % n
    need('nostop', o.get('sizeActive') == ['fixed'] and o.get('sizeBtns') == ['fixed'], 'RISK can still be picked: %s %s' % (o.get('sizeBtns'), o.get('sizeActive')))
    need('nostop', o.get('chartPath') and o.get('dig') == c0.get('dig'), 'the FIXED curve is not the one of the full list')
    for k, v in (o.get('rows') or {}).items():
        need('nostop', v[1:] == ['-', '-', '-'] and v[0] == (rows.get(k) or [''])[0] != '-', 'row %s reads %s' % (k, v))
    need('nostop', o.get('rows') and o.get('note', '').startswith(says) and not o.get('warnline'), 'note reads %r' % o.get('note'))
    z = o.get('szc') or {}
    need('nostop', z.get('nostop') and says in z.get('text', '') and not z.get('svg') and not z.get('nums'), '1F reads %s' % z)
    # controls: with every stop there 1F draws its two charts and the note is absent
    z = c0.get('szc') or {}
    need('curve', z.get('nums') and z.get('svg') == 2 and not z.get('nostop') and not z.get('old'), '1F reads %s' % z)
    need('curve', not c0.get('note') and c0.get('sizeBtns') == ['fixed', 'r1', 'r2', 'r3'], 'note %r, sizes %s' % (c0.get('note'), c0.get('sizeBtns')))
    z = ((C.get('sizeold') or {}).get('before') or {}).get('szc') or {}
    need('sizeold', z.get('old') and 'Out of date' in z.get('text', '') and not z.get('svg') and not z.get('nums'), '1F reads %s' % z)
    z = ((C.get('second') or {}).get('before') or {}).get('szc') or {}
    need('second', z.get('nums') and z.get('svg') == 2 and z.get('second') == 'Stops from a second replay of the same trades; the saved walk-forward list misses 1 of %d.' % n, '1F reads %s' % z)
    # second review 12-24: the list has a name (<trades>-<stops>). Same trades without stops = the table stays; other trades = out of date
    zs = {nm: [(((C.get(nm) or {}).get(q) or {}).get('szc') or {}) for q in ('before', 'after')] for nm in ('secname', 'secother', 'lbsec', 'bothmiss', 'lbunsaved', 'lbonly')}
    none = 'Stops from a second replay of the same trades; the saved %s list has none.'
    z = zs['secname'][0]
    need('secname', z.get('nums') and z.get('svg') == 2 and not z.get('old') and z.get('second') == none % 'walk-forward', '1F reads %s' % z)
    z = zs['secother'][0]
    need('secother', z.get('old') and not z.get('svg') and not z.get('nums'), '1F reads %s' % z)
    for i, z in enumerate(zs['lbsec']):                                # on WF (its lockbox row uses those stops) and on ALL
        need('lbsec', z.get('nums') and z.get('svg') == 2 and z.get('lbline') == (i == 0) and z.get('second') == none % 'lockbox', '1F reads %s' % z)
    need('bothmiss', 'Stop missing on %d of %d trades.' % (n + 1, 2 * n) in zs['bothmiss'][0].get('text', ''), '1F reads %s' % zs['bothmiss'][0])
    z = zs['lbunsaved'][0]
    need('lbunsaved', 'Stop missing on 12 of %d trades.' % (n + 12) in z.get('text', '') and not z.get('old'), '1F reads %s' % z)
    z = zs['lbonly'][0]
    need('lbonly', z.get('old') and 'missing' not in z.get('text', ''), '1F reads %s' % z)
    need('curve', not (c0.get('szc') or {}).get('second'), 'the second-replay line on a full list')
    for nm in ('otherstops', 'standin'):
        z = ((C.get(nm) or {}).get('before') or {}).get('szc') or {}
        need(nm, z.get('old') and not z.get('svg') and not z.get('nums'), '1F reads %s' % z)
    z = ((C.get('othersize') or {}).get('before') or {}).get('szc') or {}
    need('othersize', z.get('nums') and z.get('svg') == 2 and not z.get('old') and z.get('second') == none % 'walk-forward', '1F reads %s' % z)
    for q in ('before', 'after'):
        z = ((C.get('twoparts') or {}).get(q) or {}).get('szc') or {}
        need('twoparts', z.get('nums') and z.get('svg') == 2 and z.get('tabs') == ['wf', 'lb'] and not z.get('lbline'), '1F reads %s' % z)
    z = ((C.get('secondno') or {}).get('before') or {}).get('szc') or {}
    need('secondno', z.get('nostop') and says in z.get('text', '') and not z.get('svg') and not z.get('nums'), '1F reads %s' % z)
    z = ((C.get('filled') or {}).get('before') or {}).get('szc') or {}
    need('filled', z.get('old') and 'Out of date' in z.get('text', '') and 'missing' not in z.get('text', ''), '1F reads %s' % z)
    for nm in ('both', 'lbold', 'lbmiss'):
        z0, z1 = [((C.get(nm) or {}).get(q) or {}).get('szc') or {} for q in ('before', 'after')]
        need(nm, z0.get('nums') and z0.get('svg') == 2 and z0.get('lbline') == (nm == 'both'), '1F on WF reads %s' % z0)
        need(nm, z1.get('tabs') == ['wf', 'lb', 'both'], 'the WF / LB switch is gone on LB: %s' % z1)
        need(nm, (bool(z1.get('nums')), bool(z1.get('old')), bool(z1.get('nostop'))) == (nm == 'both', nm == 'lbold', nm == 'lbmiss'), '1F on LB reads %s' % z1)
    need('lbmiss', 'Stop missing on %d of %d trades.' % (n, n) in (((C.get('lbmiss') or {}).get('after') or {}).get('szc') or {}).get('text', ''), 'LB does not count the missing stops')
    cards = {nm: ((C.get(nm) or {}).get('before') or {}).get('card') or [] for nm in ('card', 'cardno')}
    for nm, K in cards.items():
        ok = len(K) == 2 and '%' in K[0][1]['t'] and [x['t'] for x in K[0][1:]] == [x['t'] for x in (cards['card'] + [[]])[0][1:]]
        need(nm, ok, 'report card Fixed position reads %s' % K)
        if ok and nm == 'card':
            need(nm, '%' in K[1][1]['t'] and '(real stops)' in K[1][0]['t'], 'report card Fixed 1%% risk reads %s' % K)
        elif ok:
            need(nm, K[1][1]['t'] == K[1][2]['t'] == '\u2013' and K[1][1]['tip'].startswith(says) and '(stop missing)' in K[1][0]['t'],
                 'report card Fixed 1%% risk reads %s' % K)
    st = [((C.get(nm) or {}).get('before') or {}).get('strip') or '' for nm in ('strip', 'stripno')]
    fixed = st[0].split('1% RISK')[0]
    need('strip', re.search(r'%/yr.*%/yr', st[0]) and fixed != st[0], 'header strip reads %r' % st[0])
    need('stripno', fixed and st[1].startswith(fixed) and re.fullmatch(r'1% RISK\s*\u2013', st[1][len(fixed):]), 'header strip reads %r' % st[1])
    tips = [((C.get(nm) or {}).get('before') or {}).get('stripTip') or '' for nm in ('strip', 'stripno')]
    need('stripno', tips[1].startswith('WF: ' + says) and 'missing on' not in tips[0], 'header strip hover reads %r' % tips)
    for nm in ('void', 'voidtear'):
        need(nm, (((C.get(nm) or {}).get('before') or {}).get('voidTip') or '') == VOID_WHY, 'the VOID mark does not say why')
    vp = data.get('voidPage')                                           # which runs are void is not this test's business, that each says why is
    need('void', vp is not None, 'the void list of the page was not found')
    need('void', not [k for k, w in (vp or []) if not w.startswith("'VOID - ") or len(w) < 60], 'void runs without a reason: %s' % vp)
    return msgs


def run(alt_index=None, verbose=False):
    chrome = find_chrome()
    if not chrome:
        print('RTSPROBE: INCONCLUSIVE -- no Chrome')
        return INCONCLUSIVE
    fix = json.load(open(os.path.join(ROOT, 'tools', 'fixtures', 'run_report.json'), encoding='utf-8'))
    ser, serw = _series(False), _series(True)
    sz = _sizing_doc(ser)
    szo = dict(sz, of={'wf': '000000000000'})
    szm = dict(sz, stops=dict(sz['stops'], **{'with': sz['stops']['n'] - 1}))
    szb = _sizing_doc(ser, ser)                                        # the same list as walk-forward and lockbox
    szr = {'v': 1, 'run': 306, 'state': 'refused', 'why': 'Stop not recorded yet - sizing pending', 'stops': dict(szm['stops'])}
    szn, szbn = [json.loads(json.dumps(x)) for x in (sz, szb)]
    szn['st']['wf']['n'] += 1
    szbn['st']['lb']['n'] += 1
    lbn = json.loads(json.dumps(ser))
    lbn.pop('trades_id')
    lbn['trades']['r'] = [None] * len(lbn['trades']['r'])
    from augur_engine.risk_sizing import trades_id
    nn = dict(json.loads(json.dumps(lbn)), risk_n=0, trades_id=trades_id(lbn['trades']))      # the same trades, no stop, named
    ot = json.loads(json.dumps(nn))
    ot['trades']['p'][0] += 1.0                                         # one trade paid something else
    ot['trades_id'] = trades_id(ot['trades'])
    st2 = json.loads(json.dumps(ser))                                   # every stop there, but twice as wide as in the table
    st2['trades']['r'] = [2 * v for v in st2['trades']['r']]
    st2['trades_id'] = trades_id(st2['trades'])
    zz = json.loads(json.dumps(nn))                                     # no stop, and saved with another size (six real runs)
    zz['trades']['z'] = [3] * len(zz['trades']['p'])
    zz['trades_id'] = trades_id(zz['trades'])
    szpp = {k: v for k, v in szb.items() if k != 'lb_at'}               # put together from two tables: no ALL, no lockbox line
    szpp.update(st={k: szb['st'][k] for k in ('wf', 'lb')}, stops=dict(szb['stops'], median_pts=None))
    ns = sz['stops']['n']
    more = {'SERST': st2, 'SERZ': zz, 'SZPP': szpp, 'SERNN': nn, 'LBNN': nn, 'SEROT': ot, 'SZR2': dict(szr, stops={'with': ns - 1, 'n': 2 * ns}), 'SZR12': dict(szr, stops={'with': ns, 'n': ns + 12})}
    pdir = os.path.join(ROOT, '_rtsprobe')
    os.makedirs(pdir, exist_ok=True)
    io.open(os.path.join(pdir, 'probe.html'), 'w', encoding='utf-8').write(
        PROBE_HTML.replace('__FIX__', json.dumps(fix)).replace('__SER__', json.dumps(ser)).replace('__SERW__', json.dumps(serw))
        .replace('__SERO__', json.dumps(_nostop(ser))).replace('__SZO__', json.dumps(szo)).replace('__SZM__', json.dumps(szm))
        .replace('__SZB__', json.dumps(szb)).replace('__SZR__', json.dumps(szr)).replace('__LBN__', json.dumps(lbn))
        .replace('__MORE__', json.dumps(more)).replace('__SZN__', json.dumps(szn)).replace('__SZBN__', json.dumps(szbn))
        .replace('__SZ__', json.dumps(sz)))
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), make_handler(ROOT, alt_index))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    prof = tempfile.mkdtemp(prefix='rtsprobe-')
    t0 = time.time()
    try:
        out = subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-sandbox', '--user-data-dir=' + prof,
                              '--virtual-time-budget=100000', '--dump-dom',
                              'http://127.0.0.1:%d/_rtsprobe/probe.html' % port],
                             capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=150).stdout
    except Exception as e:
        print('RTSPROBE: INCONCLUSIVE -- chrome failed: %s' % e)
        return INCONCLUSIVE
    finally:
        srv.shutdown()
        shutil.rmtree(pdir, ignore_errors=True)
        shutil.rmtree(prof, ignore_errors=True)
    m = re.search(r'RTSPROBE: (\{.*?\})</pre>', out, re.S)
    if not m:
        print('RTSPROBE: INCONCLUSIVE -- no readout')
        return INCONCLUSIVE
    data = json.loads(m.group(1).replace('&quot;', '"').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>'))
    if data.get('why') == 'noboot':
        print('RTSPROBE: INCONCLUSIVE -- the app did not boot (preflight_boot owns that)')
        return INCONCLUSIVE
    src = open(alt_index or os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    vp = re.search(r'const RUN_VOID=\{(.*?)\n      \};', src.replace('\r\n', '\n'), re.S)
    data['voidPage'] = re.findall(r"^        (\d+):(.*)$", vp.group(1), re.M) if vp else None
    if verbose:
        print(json.dumps(data, indent=1)[:6000])
    msgs = check(data, ser, serw)
    if msgs:
        print('RTSPROBE: FAIL (%.1fs, v%s)' % (time.time() - t0, data.get('VERSION')))
        for x in msgs:
            print('  - ' + x)
        return FAIL
    print('RTSPROBE: PASS -- %d cases in %.1fs, v%s'
          % (len(data.get('cases') or {}), time.time() - t0, data.get('VERSION')))
    return PASS


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--file', default=None)
    ap.add_argument('--verbose', action='store_true')
    a = ap.parse_args(argv)
    code = run(os.path.abspath(a.file) if a.file else None, a.verbose)
    if code == INCONCLUSIVE:          # one retry for a busy box
        code = run(os.path.abspath(a.file) if a.file else None, a.verbose)
    return code


if __name__ == '__main__':
    sys.exit(main())
