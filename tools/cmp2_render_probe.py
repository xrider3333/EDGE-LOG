#!/usr/bin/env python3
"""
tools/cmp2_render_probe.py -- render gate for COMPARE beta (augurSub==='cmp2').

WHY THIS EXISTS
---------------
tools/preflight_boot.py proves index.html BOOTS. It never enters the new COMPARE-beta
tab (the "COMPARE \u03b2" LEADERBOARD shipped 2026-09-08), so a crash inside that branch
of renderApp -- or inside its handler wiring -- would ship green through every existing
gate. This is the same lesson studies_render_probe.py / paper_render_probe.py /
report_render_probe.py already encode for their own views, applied to cmp2.

WHAT IT DOES
------------
Serves the repo over loopback, loads index.html in an iframe (like every other render
probe here), then -- inside the iframe's own global scope, where index.html's
top-level `let`/function bindings live -- forces the cmp2 tab and re-renders it for a
handful of states:

    activeTab='augur'; augurSub='cmp2'; renderApp();

with `runHistory`, `window._c2Open` and the `augurPrefs` localStorage doc (c2Screen /
c2Rank / c2Stage) set up per case first. Injecting a real run uses the exact
normalisation report_render_probe.py uses for the same fixture (tools/fixtures/
run_report.json, run #306) -- `_bookUnitsOnRead(_isoTs(doc))` -- so it reads to the
LEADERBOARD exactly as a live Firestore-synced run would.

WHAT IT ASSERTS, per case
--------------------------
  empty            -- no uncaught error, no console.error, body text says NO RUNS YET,
                       and the RANK ON / STAGE segmented controls still exist (4 + 3
                       [data-c2rank]/[data-c2stage] spans) even with zero runs.
  fixture-lb       -- no errors, >=1 [data-c2fam] family row, the champion's .c2-big
                       is non-empty (a number or the em dash), and .c2-note mentions
                       "1 strateg...".
  fixture-expand   -- pre-seeding window._c2Open with the family key read back from
                       fixture-lb reproduces a user's click: >=1 .c2-row.sub[data-c2run]
                       and >=1 [data-c2add] chip appear.
  stages           -- IS / WF / LB all render without throwing (values may honestly be
                       the dash -- this run fixture is thin on some stages).
  explore          -- the phase-4 EXPLORE screen. It is not a copy of the STUDIES board,
                       it IS that board: the tab hands the render to the old branch, so
                       this case checks the chart actually plotted points, the strategy
                       rail and study tables came with it, and COMPARE BETA's own screen
                       switcher sits above it. If EXPLORE ever renders without points
                       while the old tab still has them, the hand-off broke.
  runboard         -- the OLD tab's RUNBOARD (cmpMode 'board'), which no gate rendered
                       until the un-annualised MAR column was found by hand. Renders on all
                       three SAMPLE ticks and checks the lockbox MAR cell equals the
                       annualised figure computed here from the fixture's own lockbox pnl,
                       drawdown and window - so net-over-drawdown can never come back.
  t1_band          -- the EXPLORE table band (owner 2026-10-07): with remembered widths for every column but
                       ROC @ $30K DD, no column may hold an empty band at 2000 / 1559 px, no heading is cut,
                       TOTAL / DRAWDOWN / DD5 fill the freed width, KEY leaves out (and counts) what does not
                       fit, ALL scrolls inside the table box at 390 px, DD5 matches its definition.
  t2_names         -- the EXPLORE / STUDIES tables at 2000 / 1400 / 390 px (owner 2026-10-09): three strategies' runs on
                       KEY; every strategy name whole, RANK / RUN never cut, no two rows of one run and type alike
                       (the run report's configuration label), a column group on every heading, DRAWDOWN and DD5 back
                       at 1400 with CONFIG held to 200px, no pinned body cells in a table that fits; a planted FAMILY
                       squeeze must fail the name check; the DD % axis reads DD % from peak off the saved curve.
  k5_rb_dd5        -- DD5 (owner 2026-10-07): the RUNBOARD's DD5 row under DD on every stage, the
                       HORIZ table, the old tab and the WATCH view; hover / tap list the dips; a
                       planted one-crash curve carries the 1 EPISODE chip and an even one does
                       not; research rows show the lane's DD5 or a dash.
  gatewf           -- with the stage rail on WALK-FORWARD and return on capital across,
                       a GATE row must be ON the chart. Every gate row on the board was
                       off it at once because the gate row reported no walk-forward
                       figure; the engine saves one, and the two halves must still add
                       up to the pooled pre-lockbox figure.
  compare          -- the phase-3 COMPARE screen with three runs picked (the fixture, a
                       twin with its stored lockbox drawdown removed so the curve-derived
                       path runs, and the synthesised book): the overlay draws the
                       solid + dotted paths with real coordinates, one removable chip per
                       picked run, a column per run and one row per metric, a best-in-row
                       mark on each contested row, a ~ on the derived drawdown, and a CLEAR
                       control; renders on IS / WF / LB without throwing. With nothing
                       picked it shows the empty card and its own way to the leaderboard.
  book             -- a synthesised BOOK run (engine shape: validate.lockbox = pnl/pf/
                       trades/pass only, `book` block with legs, lockbox {total_pnl,
                       max_drawdown, win_rate}, lockbox_from, date_to) beside the fixture:
                       a BOOKS family row exists next to the strategy row, its LB NET is
                       $70,000 exactly (no second contract multiplier), PF 1.40, and MAR
                       is a number (drawdown + window read off the book block).

No Firebase sign-in is needed; cmp2 reads only from the global runHistory array. cmp2's
render path is synchronous string-building (no deferred chart draw / no async render
step), so unlike report_render_probe.py this probe does not need to poll for settle --
every case is rendered and sampled back to back inside one script tick.

Exit codes match preflight_boot.py: 0 PASS, 1 FAIL, 2 INCONCLUSIVE.

Usage:
  python tools/cmp2_render_probe.py                # gates this repo's index.html
  python tools/cmp2_render_probe.py --file X.html   # gates X as if it were index.html

Stdlib only, plus a subprocess call to local Chrome.
"""
import argparse
import http.server
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

PASS, FAIL, INCONCLUSIVE = 0, 1, 2
PROBE_FILENAME = '_cmp2_probe.html'
N_CASES = 178
N_BLOCKS = None   # set after PROBE_HTML: its top-level case blocks (some report more than one case)

PROBE_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>cmp2 probe</title></head>
<body style="margin:0">
<iframe id="f" src="../index.html" style="width:1400px;height:900px;border:0"></iframe>
<pre id="o"></pre>
<script>
var FIX = __FIX__;
var __Q=new URLSearchParams(location.search),__LO=+(__Q.get('lo')||0),__HI=+(__Q.get('hi')||1e9),__IX=0;
var __ON=(__Q.get('on')||'').split(',').filter(Boolean).map(Number);
function __B(i){__IX++;return __ON.length?__ON.indexOf(i)>=0:(i>=__LO&&i<__HI);}
(function(){
  var reported=false;
  function hook(w){
    if(w.__probeSink)return w.__probeSink;
    var sink=w.__probeSink={errors:[],uncaught:[]};
    var orig=w.console.error;
    w.console.error=function(){
      var parts=[];for(var i=0;i<arguments.length;i++){var a=arguments[i];
        parts.push(a&&a.stack?String(a.stack):String(a));}
      sink.errors.push(parts.join(' '));
      try{orig.apply(w.console,arguments);}catch(_){}
    };
    w.addEventListener('error',function(ev){
      sink.uncaught.push(String(ev&&ev.message||ev)+(ev&&ev.error&&ev.error.stack?' :: '+ev.error.stack:''));});
    w.addEventListener('unhandledrejection',function(ev){
      var r=ev&&ev.reason;sink.uncaught.push('unhandledrejection: '+(r&&r.stack?r.stack:String(r)));});
    return sink;
  }
  // a candidate's row in ONE TABLE says its full CONFIG name ("#306 RAW crowned") in the hover only (owner 12-25: each thing once),
  //   so a case that looks a row up by that name reads the text plus the name kept on the cell
  //   (12-29: EXPLORE has no # and no CONFIG column any more; rank, name, verdict and warnings stand in the hover of the RUN cell, one per line)
  function runTip(tr){var o=null;[].forEach.call(tr?tr.querySelectorAll('[title]'):[],function(e){var t=e.getAttribute('title')||'';if(o===null&&/^(Rank [0-9]|No rank:)/.test(t))o=t;});return o||'';}
  // the rank as it stands in that hover: ['1', line] or [dash, the reason]
  function rowRank(tr){if(!tr)return null;var l=runTip(tr).split(String.fromCharCode(10))[0],m=/^Rank ([0-9]+)/.exec(l);return [m?m[1]:String.fromCharCode(8212),l];}
  function rowName(tr){return runTip(tr).split(String.fromCharCode(10))[1]||'';}
  function rowTx(tr){var n=tr.querySelector('[data-rename]');return (tr.textContent||'')+(n?' '+n.getAttribute('data-rename'):'')+' '+rowName(tr);}
  function report(why){
    if(reported)return; reported=true;
    var out={why:why,cases:{}};
    try{
      var fr=document.getElementById('f'), w=fr.contentWindow, d=fr.contentDocument;
      var sink=hook(w);
      out.VERSION=w.eval('typeof VERSION!=="undefined"?VERSION:null');
      out.renderAppType=w.eval('typeof renderApp');
      if(out.renderAppType!=='function'){out.why='noboot';
  

      document.getElementById('o').textContent='CMP2PROBE: '+JSON.stringify(out);return;}

      function doRender(prefs, winCode, sub){
        // EVERY CASE READS A WHOLE TABLE. WINDOWED ROWS became the owner's default on 11-06, and
        //   with it on a long table holds only the rows near the viewport - so a case counting
        //   rows would be counting the window, not the board, and would start failing for a
        //   reason that has nothing to do with what it tests. Each case therefore pins the
        //   setting it means to test; the one case that tests the windowed path sets it true.
        prefs=Object.assign({resVirt:false,resCfgFam:[]},prefs||{});   // v90.83: an unset CONFIG now starts on RAW; these cases read every config tab, so they pick ALL ([]) the way the CONFIG ALL chip saves it
        sink.errors.length=0; sink.uncaught.length=0;
        var call;
        try{
          call=w.eval("(function(){try{"
            +"localStorage.setItem('augurPrefs',"+JSON.stringify(JSON.stringify(prefs))+");"
            +"window._starRuns=[];window._reAllRows=1;window._rsOneStep=1;"
            // z1 (2026-09-27 audit, EXPLORE run pills): EXPLORE's own pill pool now folds in
            //   window._rbWatch / window._rbWatchRuns the same way it already folded in
            //   window._starRuns - reset both here too, or a case that leaves either set
            //   (k1_watch_list, k2_watch_fetch) leaks into whatever renders next.
            +"window._reTipNow=1;window._rbWatch={state:'idle',runs:[],at:0};window._rbWatchRuns=[];window._rbWatchRunsState='idle';window._rbWatchRunsWant=[];"
            // n6 (RUN EXPOSURE TABLE): the exposure cache is reset for every render too - a case injects window._runExpo through winCode
            +"window._runExpo={state:'idle',runs:{},at:0};"
            // W47: the month caches are reset for every render too - a case injects
            //   window._monRuns / window._recMon through winCode, and without this reset the
            //   w47_month case would leak its lane records into all 158 cases after it (which is
            //   exactly what the z1 and n6 comments above exist to remember).
            +"window._monRuns={};window._recMon={};window._reMonKey='';"
            +winCode
            +"activeTab='augur';augurSub='"+(sub||'cmp2')+"';renderApp();return 'OK';"
            +"}catch(e){return 'ERR '+(e&&e.stack?e.stack:e);}})()");
        }catch(e){call='ERR '+(e&&e.stack?e.stack:e);}
        longHeads();
        // the page fits the table boxes to their column one frame after a draw; a case measures in the same instant, so it is done here
        try{w.eval("if(window._reSizeSplitL)window._reSizeSplitL();if(window._reSizeStackL)window._reSizeStackL();");}catch(e){}
        return call;
      }
      // EXPLORE prints short headings (SORT, DD, TRD); the full name stays in data-recol. The cases look a column up by its full name, so
      //   a heading READS as its full name here. Nothing on the page changes: no text, no width.
      function longHeads(){[].forEach.call(d.querySelectorAll('[data-rexp] th[data-recol]'),function(th){var n=th.getAttribute('data-recol');
        if(n)Object.defineProperty(th,'textContent',{configurable:true,get:function(){return n;}});});}
      function snap(name, call){
        var r={call:call,errors:sink.errors.slice(0,10),uncaught:sink.uncaught.slice(0,10)};
        out.cases[name]=r;
        return r;
      }
      var EMPTY_WIN="runHistory=[];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
      var FIX_WIN="var F="+JSON.stringify(FIX)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
        +"runHistory=[doc];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";

      // ── case t1_band runs FIRST, on a fresh document: resizing the frame after the other cases have built up their
      //    state took minutes of relayout (measured 9.5 min against 2.5 min), and the gate has a 2 minute budget.
      // ── case t1_band (owner 2026-10-07, a screenshot of a ~900px empty band: "whats up with all this blank space. show
      //    all the data that we can and get rid of the blank space"). The EXPLORE table of configuration rows on KEY, with a
      //    remembered drag width for every column EXCEPT ROC @ $30K DD - the owner's own state: his widths were saved before
      //    that column existed, and fixed layout handed it every spare pixel. At 2000 and 1559 px no visible column may hold
      //    more than BAND_MAX px of empty width beyond its widest figure or heading, the table must fill its box exactly
      //    (no sideways scroll in the box or on the page), no heading may be cut (TRADES / YR read "TRADE.."), and the
      //    freed width must carry the money columns (TOTAL, DRAWDOWN, DD5). Where columns do not fit, KEY leaves them out
      //    and the TABLES heading says how many. At 390 px KEY keeps the identifying and plotted columns and ALL shows every
      //    column, scrolling sideways inside the table box only. DD5 is checked against the definition worked out here,
      //    independently, from the fixture's own saved curve; a RAW row on all three stretches keeps its dash (no whole-run
      //    drawdown is saved) and its hover gives the exact floor instead.
      __B(0)&&(function(){
        var CID=String(FIX.id),BAND_MAX=60,calls=[],errAcc=[],res={};
        var W={'RANK':30,'FAMILY':86,'RUN':58,'MAR':34,'SHARPE':44,'SORTINO':48,'PF':34,'WIN %':38,'EV R':38,'R / YR':44,'ROC % / YR':62,'$/TRD':38,'TRADES':44,'TRADES / YR':36,'READ':112,'CONFIG':230};
        var wc=dfxWin([FIX],"window._runCfg['"+CID+"']=runHistory[0];");
        function P(cols,segs){var o={c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:[CID],c2Tbl:true,resCols:cols,resColW:W,reSortK:'run',resOrd:'res',resSplit:'stack'};
          if(segs)o.resSegs=segs;return o;}
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        // the app fits the columns in the frame after a render (before it is painted); this case reads the table straight
        //   after rendering, so it runs that same fit itself first
        function RF(p){var c=doRender(p,wc);try{w.eval('if(window._reFitCols)window._reFitCols();');}catch(e){c='ERR fit: '+e;}return c;}
        function size(px){fr.style.width=px+'px';void fr.offsetWidth;try{void d.body.offsetWidth;}catch(e){}return w.innerWidth;}
        function meas(){
          var sc=[].filter.call(d.querySelectorAll('[data-rescroll]'),function(b){return b.offsetParent!==null;})[0]||null;
          var t=sc?(sc.querySelector('table[data-retbl]')||sc.querySelector('table')):null;if(!t)return {found:false};   // any table, so an old build is judged on its geometry
          var ths=[].slice.call(t.tHead.rows[0].cells),rows=[].slice.call(t.querySelectorAll('tbody tr[data-rerow]')).slice(0,80);
          var cols=ths.map(function(th,i){var vis=w.getComputedStyle(th).display!=='none',r=th.getBoundingClientRect(),ink=0;
            if(vis)rows.forEach(function(tr){var c=tr.cells[i];if(!c)return;var rg=d.createRange();rg.selectNodeContents(c);var q=rg.getBoundingClientRect();if(q.width>ink)ink=q.width;});
            var g=th.querySelector('[data-recolgrip]'),hr=d.createRange();hr.setStart(th,0);if(g)hr.setEndBefore(g);else hr.setEnd(th,th.childNodes.length);
            var hq=hr.getBoundingClientRect(),inkC=Math.min(ink,r.width);
            return {nm:th.getAttribute('data-recol'),vis:vis,w:Math.round(r.width),ink:Math.round(inkC),hd:Math.round(hq.width),
              blank:Math.round(r.width-Math.max(inkC,hq.width)-10),cut:vis&&(hq.right>r.right-(parseFloat(w.getComputedStyle(th).paddingRight)||0)+1||hq.left<r.left-0.5)};});   // past its own padding = cut (12-28: the padding is under 4 px now)
          var note=d.querySelector('[data-refitnote]');
          return {found:true,cols:cols,box:sc.clientWidth,boxSW:sc.scrollWidth,tblW:Math.round(t.getBoundingClientRect().width),
            pageSW:d.documentElement.scrollWidth,pageW:d.documentElement.clientWidth,rows:rows.length,hidden:t.getAttribute('data-refit-hidden')||'',
            note:note?{t:(note.textContent||'').trim(),shown:note.style.display!=='none'}:null};}
        function col(m,nm){return ((m&&m.cols)||[]).filter(function(c){return c.nm===nm;})[0]||null;}
        function band(m){return ((m&&m.cols)||[]).filter(function(c){return c.vis&&c.nm!=='CONFIG'&&c.blank>BAND_MAX;}).map(function(c){return c.nm+' '+c.blank+'px';});}
        // (board 409, owner 12-28) CONFIG, the last column, takes the width that is left; every other column is as wide at every width
        function same(a,b){return a.cols.length===b.cols.length&&a.cols.every(function(c,i){var e=b.cols[i];return !c.vis||c.nm==='CONFIG'||(e.nm===c.nm&&Math.abs(e.w-c.w)<=12);});}   // up to 10 px more, so the right edge falls between two columns
        function cut(m){return ((m&&m.cols)||[]).filter(function(c){return c.cut;}).map(function(c){return c.nm;});}
        function nHid(m){return ((m&&m.cols)||[]).filter(function(c){return !c.vis;}).length;}
        function rawRow(){return [].filter.call(d.querySelectorAll('tr[data-rerow]'),function(tr){return /#[0-9]+ (AV[0-9]+ )?RAW crowned/.test(rowTx(tr));})[0]||null;}
        function cellOf(tr,nm){if(!tr)return null;var t=tr.closest('table'),ths=[].slice.call(t.tHead.rows[0].cells);
          for(var i=0;i<ths.length;i++)if(ths[i].getAttribute('data-recol')===nm){var c=tr.cells[i],sp=c?c.querySelector('[title]'):null;
            return {t:c?(c.textContent||'').trim():null,tip:sp?(sp.getAttribute('title')||''):'',dd5:(c&&c.querySelector('[data-redd5]'))?c.querySelector('[data-redd5]').getAttribute('data-redd5'):null};}
          return null;}
        // DD5 from its definition, worked out here and not by the page: 5 deepest non-overlapping peak-to-trough dips of the
        //   saved in-sample + walk-forward curve (from a flat start), the deepest pinned to the saved drawdown when deeper.
        var cand=(((FIX.selection||{}).candidates)||[]).filter(function(c){return c&&c.crowned;})[0]||null,want5=null;
        if(cand&&cand.equity&&cand.cal&&cand.cal.pre){var mu=+FIX.multiplier||20,Pk=0,inE=false,tv=0,eps=[];
          cand.equity.cum.forEach(function(v0){var v=(+v0)*mu;if(v>=Pk-1e-9){if(inE){eps.push(Pk-tv);inE=false;}Pk=v;}else if(!inE){inE=true;tv=v;}else if(v<tv)tv=v;});
          if(inE)eps.push(Pk-tv);eps.sort(function(a,b){return b-a;});eps=eps.slice(0,5);
          var top=Math.abs(+cand.cal.pre.max_drawdown)*mu;if(eps.length&&top>eps[0]+0.5)eps[0]=top;else if(!eps.length)eps=[top];
          want5=Math.round(eps.reduce(function(a,b){return a+b;},0)/eps.length);}
        var vw={};
        vw.w2000=size(2000);calls.push(RF(P('key')));chk('2000 key');res.k2000=meas();
        var tr0=rawRow();res.rawAll={dd:cellOf(tr0,'DRAWDOWN'),dd5:cellOf(tr0,'DD5'),mar:cellOf(tr0,'MAR')};
        vw.w1559=size(1559);calls.push(RF(P('key')));chk('1559 key');res.k1559=meas();
        calls.push(RF(P('key',['is','wf'])));chk('1559 key is+wf');var tr1=rawRow();res.rawPre={dd5:cellOf(tr1,'DD5'),dd:cellOf(tr1,'DRAWDOWN')};
        vw.w390=size(390);calls.push(RF(P('key')));chk('390 key');res.k390=meas();
        calls.push(RF(P('all')));chk('390 all');res.a390=meas();
        size(1400);fr.style.height='900px';void fr.offsetHeight;
        // leave nothing behind for the cases after it: the configs document and the fit measurement go
        w.eval("window._runCfg={};window._runFull={};window._reFitLast=null;window._reFitRe=null;");
        var K=res.k2000,M=res.k1559,S=res.k390,A=res.a390;
        // what KEY left out = every column ALL builds, less the ones KEY shows (hidden by the fit, or never built)
        var nAll=(A&&A.cols)?A.cols.length:0;
        var wantNote=function(m){var n=nAll-((m.cols||[]).filter(function(c){return c.vis;}).length);
          return n>0?(!!(m.note&&m.note.shown&&m.note.t.indexOf('+'+n+' COLUMN')===0)):(!m.note||!m.note.shown);};
        dfxCase('t1_band',calls,{
          'renders OK at 2000, 1559 and 390 px, KEY and ALL':calls.every(function(c){return c==='OK';}),
          'no console errors on any render':errAcc.length===0,
          'the frame really took each width':vw.w2000===2000&&vw.w1559===1559&&vw.w390===390,
          'a table was found at every width':!!(K.found&&M.found&&S.found&&A.found),
          '2000: no column holds an empty band':K.found&&band(K).length===0,
          '1559: no column holds an empty band':M.found&&band(M).length===0,
          '2000: ROC @ $30K DD is only as wide as its heading and figures':K.found&&!!col(K,'ROC @ $30K DD')&&col(K,'ROC @ $30K DD').vis&&col(K,'ROC @ $30K DD').w<=200,
          // owner 12-29: every column as wide as its content, none takes spare room; no CONFIG column on EXPLORE
          '2000: no column takes spare room, the table ends inside its box':K.found&&K.tblW<=K.box+1&&K.boxSW<=K.box+1&&!col(K,'CONFIG')&&!col(K,'RANK'),
          '1559: every column is as wide as at 2000 (10 px of play), the table ends inside its box or scrolls in it':M.found&&same(K,M)&&(M.tblW<=M.box+1||M.boxSW>M.box),
          'the page never scrolls sideways':[K,M,S,A].every(function(m){return m.found&&m.pageSW<=m.pageW+1;}),
          '2000 and 1559: no heading is cut':K.found&&M.found&&cut(K).length===0&&cut(M).length===0,
          '2000 and 1559: TRADES / YR shows, heading whole':K.found&&M.found&&!!col(K,'TRADES / YR')&&col(K,'TRADES / YR').vis&&!col(K,'TRADES / YR').cut&&!!col(M,'TRADES / YR')&&col(M,'TRADES / YR').vis&&!col(M,'TRADES / YR').cut,
          '2000: the freed width carries TOTAL, DRAWDOWN and DD5':K.found&&['TOTAL','DRAWDOWN','DD5'].every(function(n){var c=col(K,n);return !!(c&&c.vis);}),
          'KEY shows the same columns at every width':K.found&&M.found&&S.found&&nHid(K)===nHid(M)&&nHid(M)===nHid(S),
          '390 KEY: no column is squeezed, the table scrolls inside its box':S.found&&same(K,S)&&S.boxSW>S.box,
          '390 KEY: FAMILY and RUN stay':S.found&&['FAMILY','RUN'].every(function(n){var c=col(S,n);return !!(c&&c.vis);}),
          '390 ALL: every column shows, scrolling sideways inside the table box':A.found&&nHid(A)===0&&A.boxSW>A.box&&!A.note,
          'DD5 on IN-SAMPLE + WALK-FWD matches the definition worked out from the saved curve':want5!=null&&!!(res.rawPre.dd5&&res.rawPre.dd5.dd5)&&Math.abs((+res.rawPre.dd5.dd5)-want5)<=1,
          'a RAW row on all three stretches keeps the DD5 dash, with the reason':!!res.rawAll.dd5&&res.rawAll.dd5.t==='\u2014'&&res.rawAll.dd5.tip.indexOf('No worst drawdown is saved')>=0,
          'its DRAWDOWN dash hover gives the exact floor':!!res.rawAll.dd&&res.rawAll.dd.t==='\u2014'&&res.rawAll.dd.tip.indexOf('no combined drawdown')>=0&&res.rawAll.dd.tip.indexOf('at least $')>=0
        },{want5:want5,vw:vw,errAcc:errAcc.slice(0,3),
           k2000:K.found?{box:K.box,tbl:K.tblW,boxSW:K.boxSW,band:band(K),cut:cut(K),cutPx:K.cols.filter(function(c){return c.cut;}).map(function(c){return [c.nm,c.w,c.hd];}),hidden:K.hidden,note:K.note,roc30:col(K,'ROC @ $30K DD')}:K,
           k1559:M.found?{box:M.box,tbl:M.tblW,boxSW:M.boxSW,band:band(M),cut:cut(M),hidden:M.hidden,note:M.note}:M,
           k390:S.found?{box:S.box,tbl:S.tblW,boxSW:S.boxSW,hidden:S.hidden,note:S.note,page:[S.pageSW,S.pageW]}:S,
           a390:A.found?{box:A.box,tbl:A.tblW,boxSW:A.boxSW,hidden:A.hidden,page:[A.pageSW,A.pageW]}:A,
           rawPre:res.rawPre,rawAll:{dd5:res.rawAll.dd5&&res.rawAll.dd5.t,dd5tip:res.rawAll.dd5&&res.rawAll.dd5.tip.slice(0,80),ddtip:res.rawAll.dd&&res.rawAll.dd.tip.slice(-200)}});
      })();

      // ── case t2_names (owner 2026-10-09, a phone screenshot of the TABLES: "TILT ENGU..", "HYBRID ..", "KEEL DIP" - the
      //    strategy cut off - and a rank reading "10.."; four rows of one run that all read "TILT ENGU-Q #326"; and COMPARE's
      //    laptop review: CONFIG at 363px while DRAWDOWN and DD5 sat behind "+N COLUMNS"). Three runs of three strategies
      //    (ENGU-Q, DIP, NOISE) on KEY with the owner's remembered narrow widths, at 2000, 1400 and 390 px: every row's
      //    strategy name is whole and inside its cell, RANK and RUN never cut their text, no two rows of one run and
      //    configuration type read alike, every heading carries its column group (with one <col> per heading), at 1400
      //    DRAWDOWN and DD5 show with CONFIG held to 200px, and a table that fits its box pins no body cell. A planted
      //    truncation - the FAMILY column squeezed to 20px - must be caught by the same name check. The DD % axis is DD % from
      //    peak: its button says so, and a plotted row reads the from-peak figure worked out here from the row's own saved
      //    curve, not its dollar drawdown over the account.
      __B(1)&&(function(){
        var calls=[],errAcc=[],res={};
        var STRS=['ENGUQ_1_0.py','NQDIP_1_1.py','NOISE_1_0.py'];
        var docs=STRS.map(function(s,i){var x=dfxClone(FIX);x.id=String(8810001+i);x.strategy=s;x.starred=false;return x;});
        var IDS=docs.map(function(x){return String(x.id);});
        var wc=dfxWin(docs,IDS.map(function(id){return "window._runCfg['"+id+"']=window._runFull['"+id+"'];";}).join(''));
        var W={'RANK':30,'FAMILY':86,'RUN':58,'CONFIG':230};
        function P(extra){var o={c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:IDS,c2Tbl:true,resCols:'key',resColW:W,reSortK:'run',resOrd:'res',resSplit:'stack'};
          for(var k in (extra||{}))o[k]=extra[k];return o;}
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function RF(p,win){var c=doRender(p,win||wc);try{w.eval('if(window._reFitCols)window._reFitCols();');}catch(e){c='ERR fit: '+e;}return c;}
        function size(px){fr.style.width=px+'px';void fr.offsetWidth;try{void d.body.offsetWidth;}catch(e){}return w.innerWidth;}
        function visTbl(){var sc=[].filter.call(d.querySelectorAll('[data-rescroll]'),function(b){return b.offsetParent!==null;})[0]||null;
          return sc?(sc.querySelector('table[data-retbl]')||sc.querySelector('table')):null;}
        // the checks, on what is on screen
        function look(){var t=visTbl();if(!t)return {found:false};
          var ths=[].slice.call(t.tHead.rows[0].cells),rows=[].slice.call(t.querySelectorAll('tbody tr[data-rerow]'));
          var ix=function(nm){for(var i=0;i<ths.length;i++)if(ths[i].getAttribute('data-recol')===nm)return i;return -1;};
          var iR=ix('RANK'),iF=ix('FAMILY'),iN=ix('RUN');
          var o={found:true,rows:rows.length,noName:0,nameBad:[],rankCut:[],runCut:[],dup:[],grp:{},maxGrp:0};
          rows.forEach(function(tr){var f=tr.cells[iF],s=f?f.querySelector('[data-restrat]'):null;
            if(!s){o.noName++;}
            else{var fr2=f.getBoundingClientRect(),sr=s.getBoundingClientRect(),pad=parseFloat(w.getComputedStyle(f).paddingRight)||0;
              // whole: drawn at full width, inside the cell's content box, nothing of it scrolled out of view or ellipsized
              if(!(sr.width>0&&sr.left>=fr2.left-0.5&&sr.right<=fr2.right-pad+0.5&&s.scrollWidth<=s.clientWidth+1&&(s.textContent||'').trim().length>1))o.nameBad.push((s.textContent||'').trim());}
            var a=tr.cells[iR],n=tr.cells[iN];
            if(a&&a.scrollWidth>a.clientWidth)o.rankCut.push((a.textContent||'').trim());
            if(n&&n.scrollWidth>n.clientWidth)o.runCut.push((n.textContent||'').trim());
            var ty=f?f.querySelector('[data-retype]'):null,run=n?((n.textContent||'').trim().split(' ')[0].split('.')[0]):'';
            var g=run+'|'+(s?s.textContent:'')+'|'+(ty?ty.textContent:''),vis=(f?f.textContent:'')+'|'+(n?n.textContent:'');
            o.grp[g]=o.grp[g]||{};if(o.grp[g][vis])o.dup.push(vis);o.grp[g][vis]=1;});
          o.groups=Object.keys(o.grp).length;Object.keys(o.grp).forEach(function(g){var k=Object.keys(o.grp[g]).length;if(k>o.maxGrp)o.maxGrp=k;});delete o.grp;
          o.hdrNoGrp=ths.filter(function(th){return !/(^| )recg-(id|perf|risk|act)( |$)/.test(th.className||'');}).map(function(th){return th.getAttribute('data-recol');});
          o.nCol=t.querySelectorAll('colgroup>col').length;o.nTh=ths.length;
          o.colsMatch=[].slice.call(t.querySelectorAll('colgroup>col')).every(function(c,i){var th=ths[i];return !!th&&c.className===((th.className.match(/recg-[a-z]+/)||[''])[0])&&(w.getComputedStyle(c).display==='none')===(w.getComputedStyle(th).display==='none');});
          var vis2=function(nm){var i=ix(nm);return i>=0&&w.getComputedStyle(ths[i]).display!=='none';};
          o.ddVis=vis2('DRAWDOWN');o.dd5Vis=vis2('DD5');o.cfgW=(ix('CONFIG')>=0&&vis2('CONFIG'))?Math.round(ths[ix('CONFIG')].getBoundingClientRect().width):null;
          o.famW=iF>=0?Math.round(ths[iF].getBoundingClientRect().width):null;o.rankW=iR>=0?Math.round(ths[iR].getBoundingClientRect().width):null;
          o.hidden=t.getAttribute('data-refit-hidden')||'';o.left=+(t.getAttribute('data-refit-left')||0);
          o.pin=rows.length?w.getComputedStyle(rows[0].cells[0]).position:null;
          var sc=t.parentElement;o.box=sc.clientWidth;o.boxSW=sc.scrollWidth;
          o.noTip=rows.filter(function(tr){return rowName(tr).length<2;}).length;
          o.sampleRun=rows.slice(0,3).map(function(tr){return (tr.cells[iN].textContent||'').trim();});
          o.sampleFam=rows.slice(0,3).map(function(tr){return (tr.cells[iF].textContent||'').trim();});
          return o;}
        var vw={},L={};
        vw.w2000=size(2000);calls.push(RF(P()));chk('2000');L.k2000=look();
        vw.w1400=size(1400);calls.push(RF(P()));chk('1400');L.k1400=look();
        // the same board drawn again at the same width (the second draw builds the columns the first fit chose, the third
        //   draws exactly that again): the fit reuses its measurement instead of laying the board out a second time
        calls.push(RF(P()));chk('1400 again');calls.push(RF(P()));chk('1400 third');res.again=w.eval('window._reFitLast?window._reFitLast.measured:null');
        vw.w390=size(390);calls.push(RF(P()));chk('390');L.k390=look();
        // the planted truncation: the FAMILY column squeezed below its strategy names must fail the name check (the fixed
        //   table hands the room it frees back to every column, so it is planted well below any name)
        var mut=d.createElement('style');mut.id='t2mut';
        mut.textContent='table[data-retbl]>thead>tr>:nth-child(1),table[data-retbl]>tbody>tr[data-rerow]>:nth-child(1){width:20px!important;min-width:20px!important;max-width:20px!important}';
        d.head.appendChild(mut);
        // the fit writes stronger rules of its own, so the squeeze goes onto the cells themselves
        var sq=[].slice.call(d.querySelectorAll('table[data-retbl]>colgroup>col:first-child,table[data-retbl]>thead>tr>th:first-child,table[data-retbl]>tbody>tr[data-rerow]>td:first-child'));
        sq.forEach(function(x){['width','min-width','max-width'].forEach(function(k){x.style.setProperty(k,'20px','important');});});
        void d.body.offsetWidth;L.mut=look();mut.remove();sq.forEach(function(x){['width','min-width','max-width'].forEach(function(k){x.style.removeProperty(k);});});
        // DD % from peak, on one run, in-sample + walk-forward (its saved optimize-window curve), plotted across
        size(1400);
        calls.push(doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:[IDS[2]],resSegs:['is','wf'],resAxis:'evr',resXAxis:'ddp',c2Tbl:true,resCols:'key'},wc));chk('ddp');
        var btn=d.querySelector('[data-resxaxis="ddp"]');res.ddpBtn=btn?(btn.textContent||'').trim():null;
        var cand=(((FIX.selection||{}).candidates)||[]).filter(function(c){return c&&c.crowned;})[0]||null;
        var mu=+FIX.multiplier||20,S0=100000,wantP=null,oldP=null;
        if(cand&&cand.equity&&Array.isArray(cand.equity.cum)){var P0=S0,worst=0;
          cand.equity.cum.forEach(function(v){var eq=S0+(+v)*mu;if(eq>P0)P0=eq;var f=(P0-eq)/P0;if(f>worst)worst=f;});wantP=worst*100;
          if(cand.cal&&cand.cal.pre&&cand.cal.pre.max_drawdown!=null)oldP=Math.abs(+cand.cal.pre.max_drawdown)*mu/S0*100;}
        var tip=null;[].slice.call(d.querySelectorAll('[data-repoint] title')).forEach(function(t){var s=t.textContent||'';if(tip===null&&/RAW CROWNED/i.test(s)&&s.indexOf('#'+IDS[2])>=0)tip=s;});
        var m=tip&&tip.match(/dd % from peak ([0-9.]+)/i);res.ddpGot=m?parseFloat(m[1]):null;res.ddpWant=wantP;res.ddpOld=oldP;
        size(1400);
        // leave nothing behind for the cases after it - the fit's own rules included, which the next render would wear
        //   until its fit runs (a probe never gives it the frame it runs in)
        w.eval("window._runCfg={};window._runFull={};window._reFitLast=null;window._reFitRe=null;window._reFitM=null;var _fs=document.getElementById('reFitCss');if(_fs)_fs.textContent='';");
        var K=L.k2000,M=L.k1400,S=L.k390,X=L.mut,ok=function(o){return !!(o&&o.found);};
        var allOk=function(f){return [K,M,S].every(function(o){return ok(o)&&f(o);});};
        dfxCase('t2_names',calls,{
          'renders OK at 2000, 1400 and 390 px, and on the DD % axis':calls.every(function(c){return c==='OK';}),
          'no console errors on any render':errAcc.length===0,
          'the frame really took each width':vw.w2000===2000&&vw.w1400===1400&&vw.w390===390,
          'a table of all three runs at every width (165 rows)':allOk(function(o){return o.rows===165;}),
          'every row carries its strategy name':allOk(function(o){return o.noName===0;}),
          'every row shows its strategy name whole, at 2000, 1400 and 390':allOk(function(o){return o.nameBad.length===0;}),
          'no RANK cell is cut':allOk(function(o){return o.rankCut.length===0;}),
          'no RUN cell (run number and configuration label) is cut':allOk(function(o){return o.runCut.length===0;}),
          'no two rows of one run and configuration type read alike':allOk(function(o){return o.dup.length===0&&o.maxGrp>=2;}),
          'every heading carries its column group':allOk(function(o){return o.hdrNoGrp.length===0;}),
          'one <col> per heading, same group, hidden with it':allOk(function(o){return o.nCol===o.nTh&&o.colsMatch;}),
          '1400: DRAWDOWN and DD5 show':ok(M)&&M.ddVis&&M.dd5Vis,
          '1400: no CONFIG column, its name is in the hover of RUN (owner 12-29)':ok(M)&&M.cfgW==null&&M.noTip===0,
          '2000: every column shows, as before':ok(K)&&K.left===0&&K.hidden==='',
          'a table that fits its box pins no body cell (no per-cell layers to move on scroll)':allOk(function(o){return o.boxSW>o.box+1||o.pin==='static';}),
          '2000: no sideways scroll in the box':ok(K)&&K.boxSW<=K.box+1,
          'a second render of the same board reuses the measurement':res.again===false,
          'the planted FAMILY squeeze is caught by the name check':ok(X)&&X.nameBad.length>0,
          'the DD % axis button reads DD % from peak':res.ddpBtn==='DD % from peak',
          'the plotted DD % is the fall from the high, worked out here from the saved curve':res.ddpWant!=null&&res.ddpGot!=null&&Math.abs(res.ddpGot-res.ddpWant)<=0.011,
          'and not the dollar drawdown over the account':res.ddpOld!=null&&res.ddpGot!=null&&Math.abs(res.ddpGot-res.ddpOld)>0.05
        },{vw:vw,errAcc:errAcc.slice(0,3),again:res.again,ddp:{btn:res.ddpBtn,got:res.ddpGot,want:res.ddpWant,old:res.ddpOld},
           k2000:ok(K)?{rows:K.rows,bad:K.nameBad.slice(0,3),rank:K.rankCut.slice(0,3),run:K.runCut.slice(0,3),dup:K.dup.slice(0,3),famW:K.famW,rankW:K.rankW,left:K.left,hidden:K.hidden,pin:K.pin,noGrp:K.hdrNoGrp,run3:K.sampleRun,fam3:K.sampleFam}:K,
           k1400:ok(M)?{bad:M.nameBad.slice(0,3),dd:M.ddVis,dd5:M.dd5Vis,cfgW:M.cfgW,famW:M.famW,left:M.left,hidden:M.hidden,pin:M.pin,box:[M.box,M.boxSW]}:M,
           k390:ok(S)?{bad:S.nameBad.slice(0,3),famW:S.famW,rankW:S.rankW,left:S.left,hidden:S.hidden,pin:S.pin,box:[S.box,S.boxSW]}:S,
           mut:ok(X)?{bad:X.nameBad.length,famW:X.famW}:X});
      })();

      // ── case 1: empty ──────────────────────────────────────────────────────────
      __B(2)&&(function(){
        // the run list has LOADED and is empty (c385a3f2: before the first load the card says LOADING RUNS)
        try{(d.defaultView||window)._runsLoadedLimit=75;}catch(e){}
        var call=doRender({c2Screen:'lead'}, EMPTY_WIN);
        var r=snap('empty', call);
        var bodyTxt=(d.body&&(d.body.innerText||d.body.textContent))||'';
        r.hasNoRuns=bodyTxt.indexOf('NO RUNS YET')>=0;
        r.rankCount=d.querySelectorAll('[data-c2rank]').length;
        r.stageCount=d.querySelectorAll('[data-c2stage]').length;
      })();

      // ── case 2: fixture-lb ─────────────────────────────────────────────────────
      var famKey=null;
      __B(3)&&(function(){
        var call=doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'}, FIX_WIN);
        var r=snap('fixture-lb', call);
        var famRows=d.querySelectorAll('.c2-row[data-c2fam]');
        r.famRows=famRows.length;
        var champBig=famRows.length?famRows[0].querySelector('.c2-big,.c2-k.rk'):null;
        r.champBigText=champBig?(champBig.textContent||'').trim():null;
        var note=d.querySelector('.c2-note');
        r.noteText=note?(note.textContent||'').trim():null;
        if(famRows.length)famKey=decodeURIComponent(famRows[0].getAttribute('data-c2fam'));
      })();

      // ── case 3: fixture-expand ─────────────────────────────────────────────────
      __B(4)&&(function(){
        var wc=FIX_WIN+"window._c2Open=new Set(["+JSON.stringify(famKey)+"]);";
        var call=doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'}, wc);
        var r=snap('fixture-expand', call);
        r.famKey=famKey;
        r.subRows=d.querySelectorAll('.c2-row.sub[data-c2run]').length;
        r.addChips=d.querySelectorAll('[data-c2add]').length;
      })();

      // ── case 4: stages (IS / WF / LB) ─────────────────────────────────────────
      __B(5)&&(function(){
        var stages=['is','wf','lb'], values={}, anyErr=null, allErrors=[], allUncaught=[];
        stages.forEach(function(st){
          var call=doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:st}, FIX_WIN);
          var famRows=d.querySelectorAll('.c2-row[data-c2fam]');
          var big=famRows.length?famRows[0].querySelector('.c2-big,.c2-k.rk'):null;
          values[st]={call:call, big:big?(big.textContent||'').trim():null};
          if(call!=='OK'&&!anyErr)anyErr=st+': '+call;
          allErrors=allErrors.concat(sink.errors);
          allUncaught=allUncaught.concat(sink.uncaught);
        });
        var r=snap('stages', anyErr?('ERR '+anyErr):'OK');
        r.values=values;
        r.errors=allErrors.slice(0,10);
        r.uncaught=allUncaught.slice(0,10);
      })();

      // ── case 5: explore (phase 4) ────────────────────────
      __B(6)&&(function(){
        var call=doRender({c2Screen:'explore',resLvl:'sweep'}, FIX_WIN);
        var r=snap('explore', call);
        r.points=d.querySelectorAll('[data-repoint]').length;
        r.rail=d.querySelectorAll('[data-refam]').length;
        r.rows=d.querySelectorAll('tr[data-rerow]').length;
        r.screenBtns=d.querySelectorAll('[data-c2screen]').length;
        r.rowsOff=r.rows;
        r.hold=!!d.querySelector('.c2-hold');
        // phase 4b chrome: the preset bar, the three sheet buttons, and the two control
        //   groups that must never hide - the profit stage and the strategy rail. The old
        //   sidebar must be gone from this screen (it is still there on the old tab).
        r.presets=d.querySelectorAll('[data-respreset]').length;
        r.sheets=d.querySelectorAll('[data-c2sheet]').length;
        r.sidebar=d.querySelectorAll('[data-residel]').length;
        r.stage=d.querySelectorAll('[data-resstg]').length;
        r.help=d.querySelectorAll('[data-rehelptog]').length;
        // the study tables are built ON DEMAND here (measured around a dozen megabytes of
        //   markup with a full run history loaded, and were rebuilt on every click). Off by
        //   default; the button must bring them back, and the chart must be unaffected either
        //   way. F40 (audit3_report.md): the hover used to claim "about three and a half
        //   megabytes" - a re-measure on this build found the true cost close to 12 MB / ~73k
        //   elements, so the button's own hover text is checked here too, not just its count.
        r.tblBtn=d.querySelectorAll('[data-c2tbl]').length;
        r.tblBtnTitle=(d.querySelector('[data-c2tbl]')||{}).title||'';
        // the controls sheet renders as MENUS laid across, with the real buttons hidden
        //   behind them - and a menu must actually drive the button it stands for.
        doRender({c2Screen:'explore',resLvl:'sweep',c2Sheet:'filters'}, FIX_WIN);
        (function(){
          var host=d.querySelector('[data-remenus]');
          r.menuHost=!!host;
          r.menus=d.querySelectorAll('[data-rexp] .rx-dd').length;
          r.hiddenBoxes=host?[].filter.call(host.querySelectorAll('[data-regrpbtns]'),function(x){
            return x.style.display==='none';}).length:0;
          r.groups=host?host.querySelectorAll('[data-regrp]').length:0;
          // pick a menu, choose a different option, and see the preference move
          r.menuDrives=false;
          var P0=function(){return w.eval("localStorage.getItem('augurPrefs')||''");},before=P0();
          [].slice.call(d.querySelectorAll('[data-rexp] .rx-dd')).some(function(dd){
            dd.click();var o=[].filter.call(d.querySelectorAll('body>.rx-pop .rx-opt'),function(x){return !x.classList.contains('on');})[0];
            if(o)o.click();r.menuDrives=(P0()!==before);return r.menuDrives;});
        })();
        var call2=doRender({c2Screen:'explore',resLvl:'sweep',c2Tbl:true}, FIX_WIN);
        r.call2=call2;
        r.rowsOn=d.querySelectorAll('tr[data-rerow]').length;
        r.pointsOn=d.querySelectorAll('[data-repoint]').length;
        // SIDE must really put the tables beside the chart, and the tables come FIRST.
        //   Measured on the page, because a layout can read correctly and still collapse.
        doRender({c2Screen:'explore',resLvl:'sweep',c2Tbl:true,resSplit:'side'}, FIX_WIN);
        (function(){
          var L=d.querySelector('[data-resplitl]');
          var sv=[].filter.call(d.querySelectorAll('svg'),function(x){return x.querySelector('[data-repoint]');})[0];
          r.splitCol=L?Math.round(L.getBoundingClientRect().width):0;
          r.splitChart=sv?Math.round(sv.getBoundingClientRect().width):0;
          r.splitLeftFirst=(L&&sv)?(L.getBoundingClientRect().left<sv.getBoundingClientRect().left):null;
          // z1 (2026-09-27 audit): the ROC @ $30K DD axis buttons add one control's worth of
        //   height above the chart on this level (measured 244.56px before, 263.5px after - the
        //   split itself is still correctly side by side, only the fixed pixel budget was tight).
        r.splitSameRow=(L&&sv)?(Math.abs(L.getBoundingClientRect().top-sv.getBoundingClientRect().top)<300):null;
        })();
      })();

      // ── case 6: book (a BOOK run - own BOOKS row, dollars unscaled, LB dd off the book block) ─
      //    Synthesised from the fixture: the engine's book shape (augur_engine/book.py) - a
      //    validate.lockbox with ONLY pnl/pf/trades/pass and a `book` block carrying legs,
      //    lockbox {total_pnl, max_drawdown, win_rate}, lockbox_from and date_to.
      __B(7)&&(function(){
        var BK=JSON.parse(JSON.stringify(FIX));
        BK.id=String(+FIX.id+900000);BK.strategy='BOOK: '+String(FIX.strategy||'');BK.starred=false;
        BK.best_pnl_usd=250000;BK.best_dd_usd=30000;BK.multiplier=20;
        BK.book={name:'probe book',legs:[{strategy:FIX.strategy,weight:1},{strategy:'X_1_0.py',weight:1}],
          whole:{total_pnl:320000,max_drawdown:32000},pre_lockbox:{total_pnl:250000,max_drawdown:30000},
          lockbox:{total_pnl:70000,num_trades:400,win_rate:44.5,profit_factor:1.4,max_drawdown:25000},
          slices:[1,1,1,1,1,1,1,1],slices_held:8,slices_n:8,lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
        BK.validate={verdict:'PASS',lockbox:{pnl:70000,pf:1.4,trades:400,pass:true},book:true};
        var wc="var F="+JSON.stringify(FIX)+";var B="+JSON.stringify(BK)+";"
          +"var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"var bdoc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(B)):B;"
          +"runHistory=[doc,bdoc];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set(['BOOKS']);";
        var per={};
        ['mar','net','pf'].forEach(function(rk){
          var call=doRender({c2Screen:'lead',c2Rank:rk,c2Stage:'lb'}, wc);
          var rows=Array.prototype.slice.call(d.querySelectorAll('.c2-row[data-c2fam]'));
          var fams=rows.map(function(x){return decodeURIComponent(x.getAttribute('data-c2fam')||'');});
          var bi=fams.indexOf('BOOKS');
          var big=(bi>=0)?rows[bi].querySelector('.c2-big,.c2-k.rk'):null;
          var bnm=(bi>=0)?rows[bi].querySelector('.c2-nm'):null;
          per[rk]={call:call,fams:fams,bookBig:big?(big.textContent||'').trim():null,bookNm:bnm?(bnm.textContent||'').trim():null,
            errors:sink.errors.slice(0,5),uncaught:sink.uncaught.slice(0,5)};
        });
        var ok=['mar','net','pf'].every(function(k){return per[k].call==='OK';});
        var r=snap('book', ok?'OK':'ERR');
        r.per=per;
        r.subRows=d.querySelectorAll('.c2-row.sub[data-c2run]').length;
      })();

      // ── case 7: compare (phase 3) ──────────────────────────────
      //    Three runs picked: the fixture (a 400-point validate.equity with an lb_idx, so it
      //    must draw a solid path AND a dotted lockbox tail); a twin of it with the stored
      //    lockbox drawdown deleted, which is the only run that reaches _c2eqDD, so the ~
      //    marker and its sentence in the note are actually executed; and the book from case
      //    6, whose validate was replaced and whose equity was deleted, so it has NO curve
      //    and must appear in the table but not on the chart, with the note saying so.
      __B(8)&&(function(){
        var BK=JSON.parse(JSON.stringify(FIX));
        BK.id=String(+FIX.id+900000);BK.strategy='BOOK: '+String(FIX.strategy||'');BK.starred=false;
        BK.best_pnl_usd=250000;BK.best_dd_usd=30000;BK.multiplier=20;
        BK.book={name:'probe book',legs:[{strategy:FIX.strategy,weight:1},{strategy:'X_1_0.py',weight:1}],
          whole:{total_pnl:320000,max_drawdown:32000},pre_lockbox:{total_pnl:250000,max_drawdown:30000},
          lockbox:{total_pnl:70000,num_trades:400,win_rate:44.5,profit_factor:1.4,max_drawdown:25000},
          slices:[1,1,1,1,1,1,1,1],slices_held:8,slices_n:8,lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
        BK.validate={verdict:'PASS',lockbox:{pnl:70000,pf:1.4,trades:400,pass:true},book:true};
        delete BK.equity;   // a book with NO curve at all, so the disclosure line is tested
        // a third run with its stored lockbox drawdown removed: this is the only run that
        //   reaches _c2eqDD, so without it the headline of the change - the curve-derived
        //   drawdown, its ~ marker and its sentence in the note - is never executed here.
        var C=JSON.parse(JSON.stringify(FIX));
        C.id=String(+FIX.id+800000);C.starred=false;
        delete C.validate.lockbox.dd;
        // 2026-09-28: this run's whole point is the _c2eqDD curve-derived-drawdown fallback - it
        //   must not inherit FIX's own gate_validate.ungated_lockbox, or _lbWarmOf swaps in that
        //   reading (dd included) and the ~ marker this case checks is never reached.
        delete C.gate_validate;
        var wc="var F="+JSON.stringify(FIX)+";var B="+JSON.stringify(BK)+";var K="+JSON.stringify(C)+";"
          +"var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"var bdoc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(B)):B;"
          +"var kdoc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(K)):K;"
          +"runHistory=[doc,bdoc,kdoc];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var picks=[String(FIX.id),String(BK.id),String(C.id)];
        var per={};
        ['lb','is','wf','full'].forEach(function(st){
          var call=doRender({c2Screen:'cmp',c2Stage:st,cmpIds:picks}, wc);
          // scoped to the chart card, and the coordinates are read - an SVG whose d is full
          //   of NaN renders blank while still counting as a path, which is exactly the
          //   silent failure this case exists to catch.
          var ds=[].map.call(d.querySelectorAll('.c2-card svg path'),function(p){return p.getAttribute('d')||'';});
          per[st]={call:call,
            paths:ds.length,
            badD:ds.filter(function(t){return !t||/NaN|Infinity|undefined/.test(t);}).length,
            shortD:ds.filter(function(t){return (t.match(/L/g)||[]).length<1;}).length,
            // the live chart draws itself over the static one; its key rows are the proof it
            //   mounted, and the spotlight hook is what lets it reach into the table.
            host:d.querySelectorAll('#c2-ovl-host').length,
            keyRows:d.querySelectorAll('[data-ovltog]').length,
            expand:d.querySelectorAll('[data-cmpexpand]').length,
            spot:d.querySelectorAll('#rb-mtx-box [data-rbc]').length,
            apx:[].filter.call(d.querySelectorAll('.c2-card table td span'),function(e){
              return /^~/.test((e.textContent||'').trim());}).length,
            chips:d.querySelectorAll('.c2-lg').length,
            rm:d.querySelectorAll('[data-c2rm]').length,
            clr:d.querySelectorAll('[data-c2clr]').length,
            cols:d.querySelectorAll('.c2-card table th').length,
            rows:d.querySelectorAll('.c2-card table tr').length,
            best:d.querySelectorAll('[title="best of the picked runs on this row"]').length,
            // F32 (2026-09-23) added a permanent sentence to this note (the chart drawdown
            //   tag is read off thinned curves on every stage, not only walk-forward), so the
            //   cap grew from 1400 to keep the later noCurve/apx disclosures within it.
            note:((d.querySelector('.c2-note')||{}).textContent||'').slice(0,2200),
            // read named rows out of the matrix by their label, so a wrong number in a
            //   specific measure fails rather than hiding behind a row count.
            row:(function(){var o={};
              [].forEach.call(d.querySelectorAll('.c2-card table tr'),function(tr){
                var c=tr.children; if(c.length<2)return;
                var lab=(c[0].textContent||'').trim();
                if(!lab)return;
                o[lab]=[].slice.call(c,1).map(function(td){return (td.textContent||'').trim();});});
              return o;})(),
            errors:sink.errors.slice(0,5),uncaught:sink.uncaught.slice(0,5)};
        });
        var emptyCall=doRender({c2Screen:'cmp',c2Stage:'lb',cmpIds:[]}, wc);
        var _hold=d.querySelector('.c2-hold');
        var emptyHold=!!_hold, emptyGo=!!(_hold&&_hold.querySelector('[data-c2screen=\"lead\"]'));
        var ok=['lb','is','wf'].every(function(k){return per[k].call==='OK';})&&emptyCall==='OK';
        var r=snap('compare', ok?'OK':'ERR');
        r.per=per;r.emptyCall=emptyCall;r.emptyHold=emptyHold;r.emptyGo=emptyGo;
      })();

      // ── case 8: runboard (the OLD tab) ──────────────────────────
      __B(9)&&(function(){
        var per={};
        ['lb','is','full'].forEach(function(smp){
          var call=doRender({cmpMode:'board',rbSample:smp,rbRank:'mar',cmpIds:[String(FIX.id)]}, FIX_WIN, 'cmp');
          var mar=null, rows=[];
          [].forEach.call(d.querySelectorAll('tr'),function(tr){
            var c=[].map.call(tr.children,function(td){return (td.textContent||'').trim();});
            if(!c.length)return;
            rows.push(c[0]);
            if(c[0]==='MAR'&&mar===null){
              for(var i=1;i<c.length;i++){if(/^-?[0-9]/.test(c[i])){mar=c[i];break;}}}
          });
          per[smp]={call:call,mar:mar,hasMarRow:rows.indexOf('MAR')>=0,
            errors:sink.errors.slice(0,5),uncaught:sink.uncaught.slice(0,5)};
        });
        var ok=['lb','is','full'].every(function(k){return per[k].call==='OK';});
        var r=snap('runboard', ok?'OK':'ERR');
        r.per=per;
      })();

      // ── case 9: hosted views (phase 5) ───────────────────────
      //    With the old tab off the rail these are the ONLY way to reach the funnel and
      //    matrix, the picked-run tabs and saved sets, and the feature board. If one of
      //    them throws or draws nothing, a working feature has silently disappeared.
      __B(10)&&(function(){
        var per={};
        ['board','runs','feat'].forEach(function(v){
          var call=doRender({c2Screen:'cmp',c2View:v,cmpIds:[String(FIX.id)]}, FIX_WIN);
          var ap=d.getElementById('app');
          per[v]={call:call,
            len:ap?ap.innerHTML.length:-1,
            screenBtns:d.querySelectorAll('[data-c2screen]').length,
            viewBtns:d.querySelectorAll('[data-c2view]').length,
            oldPills:d.querySelectorAll('[data-cmpmode]').length,
            errors:sink.errors.slice(0,4),uncaught:sink.uncaught.slice(0,4)};
        });
        var ok=['board','runs','feat'].every(function(v){return per[v].call==='OK';});
        var r=snap('hosted', ok?'OK':'ERR');
        r.per=per;
      })();

      // ── case 10: BOOKS (the old tab BOOKS tile, now a NATIVE view) ─────────────
      //    Two row sources - every real book run in history first, then the four
      //    offline rows - read from ONE pooled block per stage. The walk-forward
      //    stage must EXPLAIN itself: a book pools its legs over one window and
      //    tunes nothing, so ten empty cells would be a lie dressed as a table.
      __B(11)&&(function(){
        var BK=JSON.parse(JSON.stringify(FIX));
        BK.id=String(+FIX.id+900000);BK.strategy='BOOK: '+String(FIX.strategy||'');BK.starred=false;
        BK.best_pnl_usd=250000;BK.best_dd_usd=30000;BK.multiplier=20;
        BK.book={name:'probe book',legs:[{strategy:FIX.strategy,weight:1},{strategy:'X_1_0.py',weight:1}],
          whole:{total_pnl:320000,max_drawdown:32000,num_trades:2000,profit_factor:1.30},
          pre_lockbox:{total_pnl:250000,max_drawdown:30000,num_trades:1600,profit_factor:1.28},
          lockbox:{total_pnl:70000,num_trades:400,win_rate:44.5,profit_factor:1.4,max_drawdown:25000},
          worst_stretch:{from:'2020-02-19',to:'2020-03-23',depth:-32000},inert_legs:['X_1_0.py'],
          slices:[1,1,1,1,1,1,1,1],slices_held:8,slices_n:8,lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
        BK.validate={verdict:'PASS',lockbox:{pnl:70000,pf:1.4,trades:400,pass:true},book:true};
        var wc="var F="+JSON.stringify(FIX)+";var B="+JSON.stringify(BK)+";"
          +"var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"var bdoc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(B)):B;"
          +"runHistory=[doc,bdoc];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var per={};
        ['lb','is','full','wf'].forEach(function(st){
          var call=doRender({c2Screen:'cmp',c2View:'books',c2Stage:st}, wc);
          var ths=d.querySelectorAll('.c2-card table th');
          var bodyRows=d.querySelectorAll('.c2-card table tbody tr');
          var liveRows=d.querySelectorAll('.c2-card table tbody tr[data-c2run]');
          var txt=(d.body&&(d.body.innerText||d.body.textContent))||'';
          per[st]={call:call,
            ths:ths.length,
            bodyRows:bodyRows.length,
            liveRows:liveRows.length,
            statRows:bodyRows.length-liveRows.length,
            liveTxt:liveRows.length?(liveRows[0].textContent||'').slice(0,200):null,
            viewBtns:d.querySelectorAll('[data-c2view]').length,
            goRunboard:d.querySelectorAll('[data-c2view=board]').length,
            booksBtn:d.querySelectorAll('[data-c2view=books]').length,
            hold:!!d.querySelector('.c2-hold'),
            noWf:txt.indexOf('NO WALK-FORWARD STAGE')>=0||txt.indexOf('NO BOOK RUN HERE STORED A WALK-FORWARD STRETCH')>=0,
            note:txt.indexOf('trades counted on exit date')>=0,
            launcher:txt.indexOf('RUN A BOOK')>=0,
            errors:sink.errors.slice(0,5),uncaught:sink.uncaught.slice(0,5)};
        });
        var ok=['lb','is','full','wf'].every(function(k){return per[k].call==='OK';});
        var r=snap('books', ok?'OK':'ERR');
        r.per=per;
      })();

      // ── TASK 1 case (RUNBOARD backlog item D, 2026-09-23): TRADES / YR,
      //    WORST MONTH and LONGEST FLAT STRETCH on the RUNBOARD 1E matrix (average $ per trade
      //    is the EV row already on the board, so it has no row of its own). The last two read
      //    the saved month-by-month P&L grid (top-level regime.monthly) via its own masked
      //    fetch (_hydrateRbMonthly), cached in window._rbMonthly - pre-seeding
      //    window._runFull lets this probe reach a resolved value with no Firebase sign-in
      //    (the fast whole-document cache path inside _hydrateRbMonthly). Every expected
      //    figure below is hand-computed from the seeded grid, so a wrong number fails here,
      //    not just a missing cell. A second run, a BOOK, proves the book-specific paths:
      //    WORST MONTH dashes (a book saves no regime block) and LONGEST FLAT STRETCH falls
      //    back to the book's own worst_stretch.trading_days, marked ~ and labelled DD span.
      __B(12)&&(function(){
        var RID=String(+FIX.id+610000), BKID=String(+FIX.id+610500);
        var R=JSON.parse(JSON.stringify(FIX));
        R.id=RID;R.strategy='ZT1MONTHLY_1_0.py';R.starred=false;R.multiplier=1;
        R.date_from='2019-01-05';R.date_to='2022-01-05';
        R.best_pnl_usd=24500;R.best_dd_usd=5000;R.best_pf=1.3;R.best_trades=240;
        R.validate={verdict:'PASS',equity:[0,100,200,300,400],lb_idx:3,
          total_dd:-5000,total_sharpe:0.8,total_sortino:1.1,
          lockbox:{pnl:12500,pf:1.3,trades:60,pass:true},total_win_rate:45,total_avg_win:600,total_avg_loss:-400,
          // lite run data carries validate.windows (it is in RUNS_LITE_FIELDS), so the IS
          //   stretch reads its length from here exactly as the IS money rows do
          windows:{optimize:['2019-01-05','2021-03-05'],lockbox:['2021-03-05','2022-01-05']}};
        // 36 months, Jan 2019 - Dec 2021 (date_to is 2022-01-05, so January 2022 itself is
        //   outside every stage's own need-list and is deliberately left out of the grid).
        //   A steady $1,000/month climb, ONE bad month (July 2020, -$5,000) and five weak
        //   months after it (a peak at $18,000 in June 2020, a new high only in May 2021).
        var rows=[{year:2019,months:[1000,1000,1000,1000,1000,1000,1000,1000,1000,1000,1000,1000]},
                  {year:2020,months:[1000,1000,1000,1000,1000,1000,-5000,200,200,200,200,200]},
                  {year:2021,months:[1000,1000,1000,1000,1000,1000,1000,1000,1000,1000,1000,1000]}];
        var FULLDOC=JSON.parse(JSON.stringify(R));
        FULLDOC.regime={monthly:{years:[2019,2020,2021],rows:rows}};
        FULLDOC.validate.windows={optimize:['2019-01-05','2021-03-05'],lockbox:['2021-03-05','2022-01-05']};
        // Review 2026-09-23: IS = the first 75% of the tuning window, 2019-01-05 to about
        //   2020-08-19, so Jan 2019 - Aug 2020: worst Jul '20, flat 2 mo (Jul, Aug). LB =
        //   Mar - Dec 2021: every month +$1k, worst Mar '21, flat 0 mo.
        // A second run whose grid STOPS at March 2021, April - December blank: the shape of a
        //   grid built over the tuning window only. Those blanks were never recorded, so they
        //   must not read as $0 months: FULL covers 27 of 36 months (~, worst Jul '20, flat
        //   ~9 mo - the first build read 18), LB covers 1 of 10 and dashes (the first build
        //   printed $0 Apr '21 and a 9 mo flat stretch).
        var PID=String(+FIX.id+610250);
        var P=JSON.parse(JSON.stringify(R));P.id=PID;P.strategy='ZT1PARTIAL_1_0.py';
        var prow=JSON.parse(JSON.stringify(rows));
        prow[2]={year:2021,months:[1000,1000,1000,null,null,null,null,null,null,null,null,null]};
        var PFULL=JSON.parse(JSON.stringify(FULLDOC));PFULL.id=PID;PFULL.strategy='ZT1PARTIAL_1_0.py';
        PFULL.regime={monthly:{years:[2019,2020,2021],rows:prow}};
        var BK=JSON.parse(JSON.stringify(FIX));
        BK.id=BKID;BK.strategy='BOOK: T1 probe';BK.starred=false;BK.multiplier=1;
        BK.date_from='2019-01-05';BK.date_to='2022-01-05';
        BK.book={name:'T1 PROBE BOOK',legs:[{strategy:'AAA_1_0.py',weight:1},{strategy:'BBB_1_0.py',weight:1}],
          whole:{total_pnl:30000,max_drawdown:6000,num_trades:300,profit_factor:1.3},
          pre_lockbox:{total_pnl:24000,max_drawdown:6000,num_trades:250},
          lockbox:{total_pnl:6000,num_trades:50,win_rate:44,profit_factor:1.2,max_drawdown:3000},
          worst_stretch:{from:'2020-06-01',to:'2020-07-15',depth:6000,trading_days:42},
          // its own lockbox stretch (review 2026-09-23): LB reads THIS one, ~0.7 mo
          worst_stretch_lockbox:{from:'2021-03-01',to:'2021-03-20',depth:3000,trading_days:14},
          lockbox_from:'2021-01-05',date_from:'2019-01-05',date_to:'2022-01-05'};
        BK.validate={verdict:'PASS',lockbox:{pnl:6000,pf:1.2,trades:50,pass:true},book:true};
        var wc="var F="+JSON.stringify(R)+";var FD="+JSON.stringify(FULLDOC)+";var B="+JSON.stringify(BK)+";"
          +"var P="+JSON.stringify(P)+";var PD="+JSON.stringify(PFULL)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"var doc=f(F),pdoc=f(P),bdoc=f(B);runHistory=[doc,pdoc,bdoc];window._runFull={};"
          +"window._runFull[String(doc.id)]=f(FD);window._runFull[String(pdoc.id)]=f(PD);"
          +"window._rbMonthly={};window._rbMonthlyBusy={};window._rbMonthlyQ=[];"
          +"window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        function rowsOf(){var o={};
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(tr){
            var c=tr.children;if(c.length<2)return;
            var lab=(c[0].textContent||'').trim();if(!lab)return;
            o[lab]=[].slice.call(c,1).map(function(td){return (td.textContent||'').trim();});});
          return o;}
        var per={};
        ['full','is','lb'].forEach(function(smp){
          var call=doRender({cmpMode:'board',rbSample:smp,rbRank:'mar',cmpIds:[RID,PID,BKID]}, wc, 'cmp');
          per[smp]={call:call,row:rowsOf(),errors:sink.errors.slice(0,5),uncaught:sink.uncaught.slice(0,5)};
        });
        // WALK-FORWARD (review 2026-09-23): only the board hosted in COMPARE reaches this stage (the
        //   stand-alone board's own sample control stops at full / is / lb), and that hosted board is
        //   the one the owner uses - so this render goes through it, picked runs, stage WF.
        (function(){
          var call=doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'wf',cmpIds:[RID,PID,BKID]}, wc);
          per.wf={call:call,row:rowsOf(),errors:sink.errors.slice(0,5),uncaught:sink.uncaught.slice(0,5)};
        })();
        var ok=['full','is','lb','wf'].every(function(k){return per[k].call==='OK';});
        var r=snap('task1rb', ok?'OK':'ERR');
        r.per=per;
        r.full=(per.full.row['WORST MONTH']||[]).concat(per.full.row['LONGEST FLAT STRETCH']||[])
          .concat(per.full.row['TRADES / YR']||[]);
      })();

      // ── F41 case (audit3_report.md, 2026-09-23): an old or hand-edited saved pick list
      //    (APREF.cmpIds) or saved set (APREF.cmpSets) in the wrong shape used to throw
      //    inside the shared render path - .map()/.filter() on a non-array truthy value -
      //    blanking RUNBOARD, PICK RUNS and FEATURES on every visit. Three malformed shapes
      //    at once: cmpIds saved as a bare object, and cmpSets holding a null entry and an
      //    entry whose own .ids is a string instead of an array. Driven through the same
      //    augurPrefs JSON channel every other case in this file uses - APREF itself lives
      //    inside the app's own closure (not reachable from this outer page), so it can only
      //    be shaped by what renderApp() reads back out of localStorage, never poked directly.
      __B(13)&&(function(){
        var per={};
        ['board','runs','feat'].forEach(function(v){
          var badPrefs={c2Screen:'cmp',c2View:v,cmpIds:{bad:1},cmpSets:[null,{name:'ok'},{name:'bad',ids:'nope'}]};
          var call=w.eval("(function(){try{"
            +"localStorage.setItem('augurPrefs',"+JSON.stringify(JSON.stringify(badPrefs))+");"
            +"runHistory=window.__runs||[];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];"
            +"activeTab='augur';augurSub='cmp2';augurRunSel=null;renderApp();return 'OK';"
            +"}catch(e){return 'ERR '+(e&&e.stack?e.stack:e);}})()");
          var ap=d.getElementById('app');
          per[v]={call:call,len:ap?ap.innerHTML.length:-1,errors:sink.errors.slice(0,4),uncaught:sink.uncaught.slice(0,4)};
        });
        var ok=['board','runs','feat'].every(function(v){return per[v].call==='OK';});
        var r=snap('f41badshape', ok?'OK':'ERR');
        r.per=per;
      })();

      // ── case 11: top runs ───────────────────────────────
      //    The leaderboard shows champions; this panel ranks individual runs. Two runs with
      //    different figures must come out in OPPOSITE order under BEST and WORST, which is
      //    the one thing a row count cannot check.
      __B(14)&&(function(){
        var A=JSON.parse(JSON.stringify(FIX));
        var B=JSON.parse(JSON.stringify(FIX));
        B.id=String(+FIX.id+700000);B.starred=false;
        // make B clearly the better run on the lockbox read
        if(B.validate&&B.validate.lockbox){B.validate.lockbox.pnl=(+FIX.validate.lockbox.pnl||0)*4+1000;
          B.validate.lockbox.pf=(+FIX.validate.lockbox.pf||1)+0.6;}
        // 2026-09-28: both must read their OWN validate.lockbox, not FIX's inherited
        //   gate_validate.ungated_lockbox (_lbWarmOf) - otherwise A and B could show the SAME
        //   swapped figure and this ordering case would never actually compare two different reads.
        delete A.gate_validate;delete B.gate_validate;
        var wc="var A="+JSON.stringify(A)+";var B="+JSON.stringify(B)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(A),f(B)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var per={};
        ['best','worst'].forEach(function(k){
          var call=doRender({c2Screen:'lead',c2Stage:'lb',c2Rank:'net',c2Top:k}, wc);
          var rows=[].slice.call(d.querySelectorAll('.c2-card .c2-row.sub[data-c2run]'));
          per[k]={call:call,tabs:d.querySelectorAll('[data-c2top]').length,
            n:rows.length,
            first:rows.length?rows[0].getAttribute('data-c2run'):null,
            errors:sink.errors.slice(0,4),uncaught:sink.uncaught.slice(0,4)};
        });
        var off=doRender({c2Screen:'lead',c2Stage:'lb',c2Rank:'net'}, wc);
        var r=snap('toprun',(per.best.call==='OK'&&per.worst.call==='OK'&&off==='OK')?'OK':'ERR');
        r.per=per;r.offCall=off;r.offRows=d.querySelectorAll('.c2-card .c2-row.sub[data-c2run]').length;
        r.betterId=String(+FIX.id+700000);
      })();


      // ── case 12: champions source ───────────────────────
      //    CHAMPIONS must name the SAME run the leaderboard names, because they now read one
      //    rule. Two runs of one strategy, one clearly better: the overlay must show exactly
      //    one chip, it must be that run, and it must match the leaderboard's champion.
      __B(15)&&(function(){
        var A=JSON.parse(JSON.stringify(FIX));
        var B=JSON.parse(JSON.stringify(FIX));
        B.id=String(+FIX.id+600000);B.starred=true;   // your crown wins first
        var wc="var A="+JSON.stringify(A)+";var B="+JSON.stringify(B)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(A),f(B)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'champ',c2Stage:'lb',cmpIds:[]}, wc);
        var r=snap('champions', call);
        r.chips=d.querySelectorAll('.c2-lg').length;
        r.rm=d.querySelectorAll('[data-c2rm]').length;
        r.clr=d.querySelectorAll('[data-c2clr]').length;
        r.srcBtns=d.querySelectorAll('[data-c2src]').length;
        r.ids=[].map.call(d.querySelectorAll('.c2-card table th'),function(x){
          var m=(x.textContent||'').match(/#([0-9]+)/);return m?m[1]:null;}).filter(Boolean);
        // and the leaderboard's champion for the same history
        doRender({c2Screen:'lead',c2Stage:'lb'}, wc);
        var sub=d.querySelector('.c2-row[data-c2fam]');
        r.leadChamp=sub?((sub.textContent||'').match(/#([0-9]+)/)||[])[1]:null;
        r.expect=String(+FIX.id+600000);
      })();


      // ── case 13: the SETS sheet on the overlay, and the BOOK launcher on BOOKS ───
      //    Both are things that MOVED off a hosted view. The sheet must open on the
      //    overlay with real tab and set controls, must be gone under CHAMPIONS (that
      //    list refills itself, so a tab of it could never be saved), and the launcher
      //    must be present AND WIRED on BOOKS. [data-booknew] is counted rather than the
      //    words RUN A BOOK, and the panel it opens is opened for real, because a dead
      //    button and a button with no handler both read as a working screen otherwise.
      __B(16)&&(function(){
        var picks=[String(FIX.id)];
        var base={c2Screen:'cmp',c2View:'ovl',c2Stage:'lb',cmpIds:picks,
                  cmpTabs:[picks,[]],cmpTabN:0,cmpSets:[{name:'probe set',ids:picks}]};
        function P(extra){var o={};for(var k in base)o[k]=base[k];for(var k2 in extra)o[k2]=extra[k2];return o;}
        var errs=[],unc=[];
        function keep(){errs=errs.concat(sink.errors);unc=unc.concat(sink.uncaught);}

        var openCall=doRender(P({c2Src:'pick',c2Sheet:'sets'}), FIX_WIN);
        var r=snap('sets', openCall); keep();
        r.openBtn=d.querySelectorAll('[data-c2sheet=sets]').length;
        r.tabs=d.querySelectorAll('[data-cmptab]').length;
        r.tabNew=d.querySelectorAll('[data-cmptabnew]').length;
        r.tabDel=d.querySelectorAll('[data-cmptabdel]').length;
        r.setChips=d.querySelectorAll('[data-cmpset]').length;
        r.setSave=d.querySelectorAll('[data-cmpsetsave]').length;
        r.setRen=d.querySelectorAll('[data-cmpsetren]').length;
        r.setDel=d.querySelectorAll('[data-cmpsetdel]').length;
        // the tab chips and the save control must be WIRED, not just drawn
        r.tabWired=(function(){var x=d.querySelector('[data-cmptab]');return !!(x&&typeof x.onclick==='function');})();
        r.saveWired=(function(){var x=d.querySelector('[data-cmpsetsave]');return !!(x&&typeof x.onclick==='function');})();

        // closed: the opener is still there, the sheet body is not
        r.shutCall=doRender(P({c2Src:'pick'}), FIX_WIN); keep();
        r.shutBtn=d.querySelectorAll('[data-c2sheet=sets]').length;
        r.shutTabs=d.querySelectorAll('[data-cmptab]').length;
        r.shutSave=d.querySelectorAll('[data-cmpsetsave]').length;

        // CHAMPIONS: nothing at all, and a line saying so
        r.champCall=doRender(P({c2Src:'champ',c2Sheet:'sets'}), FIX_WIN); keep();
        r.champBtn=d.querySelectorAll('[data-c2sheet=sets]').length;
        r.champTabs=d.querySelectorAll('[data-cmptab]').length;
        r.champSave=d.querySelectorAll('[data-cmpsetsave]').length;
        r.champSets=d.querySelectorAll('[data-cmpset]').length;
        r.champSays=((d.body&&(d.body.innerText||d.body.textContent))||'')
          .indexOf('TABS AND SETS ARE FOR PICKED RUNS ONLY')>=0;

        // nothing picked at all: this is the state you land in after CLEAR, and switching
        //   to a tab that HAS runs is the only way back, so the sheet must survive it.
        r.mtCall=doRender(P({c2Src:'pick',c2Sheet:'sets',cmpIds:[]}), FIX_WIN); keep();
        r.mtBtn=d.querySelectorAll('[data-c2sheet=sets]').length;
        r.mtTabs=d.querySelectorAll('[data-cmptab]').length;
        r.mtSave=d.querySelectorAll('[data-cmpsetsave]').length;
        r.mtSets=d.querySelectorAll('[data-cmpset]').length;
        r.mtWired=(function(){var x=d.querySelector('[data-cmptab]');return !!(x&&typeof x.onclick==='function');})();
        r.mtHold=!!d.querySelector('.c2-hold');

        // the launcher on the native BOOKS view
        r.bkCall=doRender({c2Screen:'cmp',c2View:'books',c2Stage:'lb',cmpIds:picks}, FIX_WIN); keep();
        r.bkBtn=d.querySelectorAll('[data-booknew]').length;
        r.bkWired=(function(){var b=d.querySelector('[data-booknew]');return !!(b&&typeof b.onclick==='function');})();
        r.bkOldLine=((d.body&&(d.body.innerText||d.body.textContent))||'').indexOf('lives on the RUNBOARD view')>=0;
        // open the panel for real. alert() is stubbed so an empty leg pool reports as a
        //   reading instead of hanging or silently doing nothing.
        r.bkAlert=null;r.bkModal=null;
        var oldAlert=w.alert;
        try{
          w.alert=function(m){r.bkAlert=String(m);};
          var b2=d.querySelector('[data-booknew]');
          if(b2&&b2.onclick){
            b2.onclick();
            r.bkModal={legs:d.querySelectorAll('[data-bkleg]').length,
                       from:d.querySelectorAll('[data-bkfrom]').length,
                       to:d.querySelectorAll('[data-bkto]').length,
                       lb:d.querySelectorAll('[data-bklb]').length,
                       nm:d.querySelectorAll('[data-bkname]').length,
                       win:d.querySelectorAll('[data-bkwin]').length,
                       run:d.querySelectorAll('[data-bkrun]').length,
                       cancel:d.querySelectorAll('[data-bkcancel]').length};
            var cx=d.querySelector('[data-bkcancel]');if(cx&&cx.onclick)cx.onclick();
            r.bkModalGone=d.querySelectorAll('[data-bkrun]').length===0;
          }
        }catch(e){r.bkModalErr=String(e&&e.message||e);}
        try{w.alert=oldAlert;}catch(_e){}
        keep();
        r.errors=errs.slice(0,8);r.uncaught=unc.slice(0,8);
      })();

      // -- case 14: a gate row is plottable on the WALK-FORWARD stage ---------------
      //    Every gate row on the board was off the chart at once - 600 of them, the same
      //    40 on each of 15 runs - because the gate row reported no walk-forward figure at
      //    all. No profit for the ticked stretch means no MAR and no return on capital, so
      //    nothing to plot and two dashes in the table. The engine does save the slice, so
      //    this pins it: with the stage rail on WALK-FORWARD and return on capital across,
      //    a GATE point must be ON the chart, and the two halves must still add up to the
      //    pooled pre-lockbox figure they came from.
      __B(17)&&(function(){
        var blk=function(p,dd,n){return {total_pnl:p,max_drawdown:dd,num_trades:n,
          profit_factor:1.5,win_rate:40,sharpe:1.2,sortino:2.1,avg_pnl:(p/n),avg_loss:-100};};
        var cand={model:'logistic',threshold:0.5,eligible:true,
          pre_pnl:10000,pre_rec:4,pre_pf:1.5,pre_wr:0.4,kept_pre:100,
          pre_sharpe:1.2,pre_sortino:2.1,
          is_rng:blk(1000,-300,20),wf_rng:blk(9000,-500,80),
          lockbox:blk(2000,-200,25),full:blk(12000,-600,125),wf_lb:blk(11000,-550,105)};
        var GV={span:['2010-01-04','2026-01-02'],wf_range:['2016-01-04','2025-01-02'],
          lockbox_from:'2025-01-02',candidates:[cand],chosen:{model:'logistic',threshold:0.5},
          tilts:[],hybrids:[],gates:[],windows:{}};
        // the configurations are read out of the CONFIGS-ONLY document, so seed that
        var wc=FIX_WIN+'doc.gate_validate='+JSON.stringify(GV)+';runHistory=[doc];'
          +'window._runCfg={};window._runCfg[String(doc.id)]=doc;';
        var call=doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',
                           resCfgRun:[String(FIX.id)],
                           resSegs:['wf'],resXAxis:'roc',resMarks:'dot',
                           c2Tbl:true}, wc);
        var r=snap('gatewf', call);
        // A GATE POINT, not just any point: the hover text names the family, and it is the
        //   gate rows specifically that were missing.
        var pts=[].slice.call(d.querySelectorAll('[data-repoint]'));
        r.points=pts.length;
        r.gatePoints=pts.filter(function(g){
          var t=g.querySelector('title');return !!(t&&(t.textContent||'').indexOf('GATE')>=0);}).length;
        r.skipN=w._reSkipN; r.shownN=w._reShownN;
        // and the table row must carry real figures where it used to carry two dashes
        var hdr=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').trim();});
        var iMar=-1,iRoc=-1;
        hdr.forEach(function(h,i2){if(h.indexOf('MAR')===0&&iMar<0)iMar=i2;
                                   if(h.indexOf('ROC')===0&&iRoc<0)iRoc=i2;});
        var gtr=[].slice.call(d.querySelectorAll('tr[data-rerow]')).filter(function(tr){
          return rowTx(tr).indexOf('GATE')>=0;})[0]||null;
        var cell=function(i2){return (gtr&&i2>=0&&gtr.cells[i2])?(gtr.cells[i2].textContent||'').trim():null;};
        r.gateMar=cell(iMar); r.gateRoc=cell(iRoc);
        // RUN and TRADES / YR (v73.758): both headed, every body row as wide as its heading,
        //   and TRADES / YR agreeing with R / YR - they share one count and one window.
        var ix=function(name){for(var q=0;q<hdr.length;q++){if(hdr[q].replace(/[^A-Z /%$]/g,'').trim()===name)return q;}return -1;};
        r.iRun=ix('RUN'); r.iTpy=ix('TRADES / YR');
        r.thN=gtr?gtr.closest('table').querySelectorAll('tr th').length:null;
        r.tdBad=[].slice.call(d.querySelectorAll('tr[data-rerow]')).filter(function(tr){return tr.cells.length!==r.thN;}).length;
        r.gateRun=cell(r.iRun); r.gateTpy=cell(r.iTpy);
        r.gateEvr=cell(ix('EV R')); r.gateRpy=cell(ix('R / YR'));
        r.runSortable=!!d.querySelector('th[data-resort="run"]');
        r.tpySortable=!!d.querySelector('th[data-resort="tpy"]');
        r.expectRun='#'+String(FIX.id);
        // IN-SAMPLE + LOCKBOX is the one stage pair with no saved block of its own. It used to
        //   print the whole-run count (125) over a window that still held the unticked
        //   walk-forward years (16); it must read 20+25=45 trades over 6+1=7 years = 6.4 a year.
        //   All three ticked must be unchanged: 125 over the 16-year span = 7.8.
        function stageRead(segs){
          doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:[String(FIX.id)],
                    resSegs:segs,resXAxis:'roc',resMarks:'dot',c2Tbl:true}, wc);
          var h2=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$]/g,'').trim();});
          var g2=[].slice.call(d.querySelectorAll('tr[data-rerow]')).filter(function(tr){return rowTx(tr).indexOf('GATE')>=0;})[0];
          var at=function(n){var q=h2.indexOf(n);return (g2&&q>=0&&g2.cells[q])?(g2.cells[q].textContent||'').trim():null;};
          return {trd:at('TRADES'),tpy:at('TRADES / YR'),ppt:at('$/TRD')};}
        r.isLb=stageRead(['is','lb']); r.allSeg=stageRead(['is','wf','lb']);
        r.wfOnly=stageRead(['wf']);
        // AXIS PARITY (v73.759): both pickers list the same twelve measures in one risk-to-reward
        //   order, and every pairing that is new draws the gate point rather than an empty chart.
        function axisPts(y,x){
          var c=doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:[String(FIX.id)],
                          resSegs:['wf'],resAxis:y,resXAxis:x,resMarks:'dot'}, wc);
          var n=[].slice.call(d.querySelectorAll('[data-repoint]')).filter(function(g){
            var t=g.querySelector('title');return !!(t&&(t.textContent||'').indexOf('GATE')>=0);}).length;
          return c==='OK'?n:('ERR '+c).slice(0,160);}
        r.axOrdY=[].map.call(d.querySelectorAll('[data-resaxis]'),function(b){return b.getAttribute('data-resaxis');});
        r.axOrdX=[].map.call(d.querySelectorAll('[data-resxaxis]'),function(b){return b.getAttribute('data-resxaxis');});
        // HOW MANY CONTROLS ARE ACTUALLY ON SCREEN above the first dot (owner #181: "too many
        //   buttons"; the scope's target is under 15, and MANAGER asked for the count on every
        //   push). Counted the way a reader meets them: every clickable control in the rails that
        //   is VISIBLE - a button inside a closed fold is in the page but not on screen, and does
        //   not count. The figure is reported whether or not it passes, so the number moves in
        //   plain sight from ship to ship instead of being claimed.
        r.ctlVisible=(function(){
          var host=d.querySelector('[data-rerails]')||d;
          var all=[].slice.call(host.querySelectorAll('[data-resaxis],[data-resxaxis],[data-respreset],[data-resrc],[data-remonth],[data-resscope],[data-resfail],[data-remintrd],[data-resaxmore],[data-resrecstg],[data-resrecstgall],[data-refam],[data-resview],[data-resbasis],[data-resrel],[data-rescols],[data-resord]'));
          var vis=all.filter(function(b){
            var e=b;while(e&&e!==d.body){var s=w.getComputedStyle(e);if(s.display==='none'||s.visibility==='hidden')return false;e=e.parentNode;}
            return !!(b.getBoundingClientRect().width||b.getBoundingClientRect().height);});
          var by={};vis.forEach(function(b){
            var a=[].filter.call(b.attributes,function(x){return x.name.indexOf('data-re')===0;})[0];
            var k=a?a.name.replace('data-re',''):'?';by[k]=(by[k]||0)+1;});
          return {total:vis.length,inPage:all.length,by:by};})();
        // AND THE SAME COUNT ON THE BOARD AS IT OPENS - the default pair, both folds shut. That is
        //   the number a reader actually meets, and it is the one the scope's target is about.
        r.ctlDefault=(function(){
          var c=doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:[String(FIX.id)],
                          resSegs:['wf'],resMarks:'dot'}, wc);
          if(c!=='OK')return {total:('ERR '+c).slice(0,60)};
          var all=[].slice.call(d.querySelectorAll('[data-resaxis],[data-resxaxis],[data-respreset],[data-resrc],[data-remonth],[data-resscope],[data-resfail],[data-remintrd],[data-resaxmore],[data-resrecstg],[data-resrecstgall],[data-refam],[data-resview],[data-resbasis],[data-resrel],[data-rescols],[data-resord]'));
          var vis=all.filter(function(b){
            var e=b;while(e&&e!==d.body){var s=w.getComputedStyle(e);if(s.display==='none'||s.visibility==='hidden')return false;e=e.parentNode;}
            return !!(b.getBoundingClientRect().width||b.getBoundingClientRect().height);});
          var by={};vis.forEach(function(b){
            var a=[].filter.call(b.attributes,function(x){return x.name.indexOf('data-re')===0;})[0];
            var k=a?a.name.replace('data-re',''):'?';by[k]=(by[k]||0)+1;});
          return {total:vis.length,by:by};})();
        r.axNew={ydd:axisPts('dd','so'),xraw:axisPts('evr','raw'),xmar:axisPts('evr','ratio'),xev:axisPts('evr','ppt'),ywr:axisPts('wr','so'),xwr:axisPts('evr','wr')};
        // and the ALL layout, which lost its old grey RUN column as well as gaining two
        r.allCall=doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:[String(FIX.id)],
                            resSegs:['wf'],resXAxis:'roc',resMarks:'dot',c2Tbl:true,resCols:'all'}, wc);
        (function(){var t=d.querySelector('tr[data-rerow]');var tb=t?t.closest('table'):null;
          var th=tb?tb.querySelectorAll('tr th').length:null;
          r.allTh=th; r.allBad=[].slice.call(d.querySelectorAll('tr[data-rerow]')).filter(function(x){return x.cells.length!==th;}).length;
          r.allRunHeads=tb?[].filter.call(tb.querySelectorAll('tr th'),function(h){return (h.textContent||'').replace(/[^A-Z ]/g,'').trim()==='RUN';}).length:null;})();
        r.hasGateRow=!!gtr;
        r.sums=(cand.is_rng.total_pnl+cand.wf_rng.total_pnl)===cand.pre_pnl;
      })();

      // -- case crowns: which book is champion, and which runs COMPARE is reading --------
      //    Three books. KNOB carries the most money AND the best pre-lockbox net/DD but is a
      //    labelled KNOB TEST, so it must never be champion unless starred. BEST has the best
      //    net/DD of the rest but LESS money than RICH, so a money order would pick RICH - the
      //    fault that crowned #378. Then RICH is starred and must win, saying your crown.
      __B(18)&&(function(){
        function mk(id,name,pnl,dd,best){var B=JSON.parse(JSON.stringify(FIX));
          B.id=String(id);B.strategy='BOOK '+name;B.starred=false;B.best_pnl_usd=best;B.best_dd_usd=dd;B.multiplier=1;
          B.book={name:name,legs:[{strategy:FIX.strategy,weight:1}],whole:{total_pnl:pnl+10000,max_drawdown:dd},
            pre_lockbox:{total_pnl:pnl,max_drawdown:dd},lockbox:{total_pnl:10000,num_trades:100,win_rate:40,profit_factor:1.3,max_drawdown:5000},
            lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
          B.validate={verdict:'PASS',lockbox:{pnl:10000,pf:1.3,trades:100,pass:true},book:true};return B;}
        var KNOB=mk(910001,'SQUEEZE x4 KNOB TEST',900000,10000,900000);   // 90 net/DD, most money
        var RICH=mk(910002,'RICH',600000,20000,800000);                    // 30 net/DD
        var BEST=mk(910003,'BEST',500000,10000,500000);                    // 50 net/DD
        var pre='var norm=function(o){return (typeof _bookUnitsOnRead==="function"&&typeof _isoTs==="function")?_bookUnitsOnRead(_isoTs(o)):o;};'
          +'window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();';
        function hist(star){var a=JSON.parse(JSON.stringify([FIX,KNOB,RICH,BEST]));if(star)a[2].starred=true;
          return pre+'runHistory='+JSON.stringify(a)+'.map(norm);';}
        function bookWho(){var row=[].filter.call(d.querySelectorAll('.c2-row[data-c2fam]'),function(x){return decodeURIComponent(x.getAttribute('data-c2fam')||'')==='BOOKS';})[0];
          var w2=row?row.querySelector('.c2-who'):null;return w2?(w2.textContent||'').replace(/ +/g,' ').trim():null;}
        var c1=doRender({c2Screen:'lead',c2Rank:'net',c2Stage:'lb'}, hist(false));
        var r=snap('crowns', c1);
        r.unstarred=bookWho();
        r.starCall=doRender({c2Screen:'lead',c2Rank:'net',c2Stage:'lb'}, hist(true));
        r.starred=bookWho();
        // the run window: not capped (4 runs, limit 75) says ALL; capped says NEWEST with two wired loaders
        r.allCall=doRender({c2Screen:'lead'}, hist(false));
        r.allTxt=(function(){var t=d.body.innerText||'';var m=t.match(/(ALL|NEWEST) [0-9]+ RUNS/);return m?m[0]:null;})();
        r.allBtns=d.querySelectorAll('[data-c2loadruns]').length;
        var saved=w.eval('runsLimit');
        r.capped={};
        [['lead',null],['cmp','ovl'],['cmp','board'],['explore',null]].forEach(function(v){
          var p={c2Screen:v[0]};if(v[1])p.c2View=v[1];
          var c=doRender(p, hist(false)+'runsLimit=3;');
          var bs=d.querySelectorAll('[data-c2loadruns]');
          var txt=(d.body.innerText||'').match(/NEWEST [0-9]+ RUNS/);
          r.capped[v.join('/')]={call:c,txt:txt?txt[0]:null,btns:bs.length,
            wired:[].every.call(bs,function(b){return typeof b.onclick==='function';})};});
        w.eval('runsLimit='+saved+';');
      })();
      // -- case runstages: a RUN row follows the ticked stretch -----------------------------
      __B(19)&&(function(){
        var R=JSON.parse(JSON.stringify(FIX));
        R.validate.windows=R.validate.windows||{};R.validate.windows.wf_split='2016-06-01';
        var V=R.validate,Lk=V.lockbox,fl=(R.top10_results||[]).filter(function(z){return z&&z.fold!=null;});
        var T=+V.total_trades,Wt=T*(+V.total_win_rate)/100;
        var wfT=0,wfW=0,wfGW=0,wfGL=0;fl.forEach(function(z){wfT+=(+z.oos_trades||0);wfW+=(+z.oos_wins||0);
          var pf=+z.oos_pf,p=+z.oos_pnl,g=Math.abs(p/(pf-1));wfGL+=g;wfGW+=pf*g;});
        // (2026-09-28 staged: a cold run's EXPLORE run row now reads the continuous lockbox - y1_explore_money)
        var gvLb=(R.gate_validate&&R.gate_validate.ungated_lockbox)||null;
        var lT=gvLb?+gvLb.num_trades:+Lk.trades;
        var lPfExp=gvLb?(+gvLb.profit_factor).toFixed(2):(function(){var lW0=lT*(+Lk.win_rate)/100,lGW0=(+Lk.avg_win)*lW0,lGL0=Math.abs(+Lk.avg_loss)*(lT-lW0);return (lGW0/lGL0).toFixed(2);})();
        var lWrExp=gvLb?(Math.round(+gvLb.win_rate)+'%'):(Math.round(+Lk.win_rate)+'%');
        var tGW=(+V.total_avg_win)*Wt,tGL=Math.abs(+V.total_avg_loss)*(T-Wt);
        var gvIs=(R.gate_validate&&R.gate_validate.ungated_is)||{};
        var isT=+gvIs.num_trades||0;
        var exp={wf:{pf:(wfGW/wfGL).toFixed(2),wr:Math.round(100*wfW/wfT)+'%',trd:wfT},
                 lb:{pf:lPfExp,wr:lWrExp,trd:lT},
                 is:{pf:(+gvIs.profit_factor).toFixed(2),trd:isT},
                 all:{pf:(tGW/tGL).toFixed(2),trd:T},islb:{trd:isT+lT}};
        var wc='var F='+JSON.stringify(R)+';runHistory=[F];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();';
        function read(segs){
          var c=doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:segs,resAxis:'evr',resXAxis:'so',c2Tbl:true}, wc);
          var h=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()]/g,'').trim();});
          var tr=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(x){return (x.textContent||'').indexOf('#'+FIX.id)>=0;})[0];
          var at=function(nm){var q=h.indexOf(nm);return (tr&&q>=0&&tr.cells[q])?(tr.cells[q].textContent||'').trim():null;};
          return {call:c,row:!!tr,pf:at('PF'),wr:at('WIN %'),trd:at('TRADES'),sh:at('SHARPE'),mar:at('MAR'),so:at('SORTINO'),evr:at('EV R'),rpy:at('R / YR')};}
        var r=snap('runstages','OK');
        r.exp=exp;
        r.wf=read(['wf']);r.lb=read(['lb']);r.is=read(['is']);r.all=read(['is','wf','lb']);r.islb=read(['is','lb']);r.pre=read(['is','wf']);
        // MISSING SLICE: a run whose gate study never saved its ungated in-sample slice must
        //   dash IN-SAMPLE - never fall back to a whole-run-minus-the-rest remainder. WALK-FORWARD,
        //   LOCKBOX and ALL THREE (the run's own whole-run totals, not the IS split) are unaffected.
        var good=wc;
        var Rb=JSON.parse(JSON.stringify(R));delete Rb.gate_validate.ungated_is;
        wc='var F='+JSON.stringify(Rb)+';runHistory=[F];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();';
        r.badIs=read(['is']);r.badIsWf=read(['is','wf']);r.badAll=read(['is','wf','lb']);
        wc=good;
      })();
      // -- case fixes346 -------------------------------------------------------------------
      __B(20)&&(function(){
        var r=snap('fixes346','OK');
        // (6) RUNBOARD whole-run MAR from the SAVED whole-run drawdown
        var V=FIX.validate,mult=+FIX.multiplier||20,eq=V.equity||[];
        var yrs=(Date.parse(String(FIX.date_to).slice(0,10))-Date.parse(String(FIX.date_from).slice(0,10)))/86400000/365.25;
        r.rbWant=((((+eq[eq.length-1])*mult)/yrs)/(Math.abs(+V.total_dd)*mult)).toFixed(2);
        function rbRead(win){doRender({cmpMode:'board',rbSample:'full',rbRank:'mar',cmpIds:[String(FIX.id)]}, win, 'cmp');
          var o={mar:null,dd:null,marBold:false};
          [].forEach.call(d.querySelectorAll('tr'),function(tr){var c=[].map.call(tr.children,function(td){return (td.textContent||'').trim();});
            if(c[0]==='MAR'&&o.mar===null){o.mar=c[1]||null;o.marBold=!!(tr.children[1]&&tr.children[1].querySelector('b'));}
            if(c[0]==='DD'&&o.dd===null)o.dd=c[1]||null;});return o;}
        r.rbSaved=rbRead(FIX_WIN);
        var NF=JSON.parse(JSON.stringify(FIX));delete NF.validate.total_dd;
        r.rbCurve=rbRead('var F='+JSON.stringify(NF)+';runHistory=[F];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();');
        // (3) + (4) on EXPLORE configs: a gate for the MAR axis, a hybrid for per-stretch sizing
        var blk=function(p,dd,n){return {total_pnl:p,max_drawdown:dd,num_trades:n,profit_factor:1.5,win_rate:40,sharpe:1.2,sortino:2.1,avg_pnl:(p/n),avg_loss:-10};};
        var cand={model:'logistic',threshold:0.5,eligible:true,pre_pnl:10000,pre_rec:4,pre_pf:1.5,pre_wr:0.4,kept_pre:100,pre_sharpe:1.2,pre_sortino:2.1,
          is_rng:blk(1000,-300,20),wf_rng:blk(9000,-500,80),lockbox:blk(2000,-200,25),full:blk(12000,-600,125),wf_lb:blk(11000,-550,105)};
        var H={model:'xgb',n_trades:200,is_rng:blk(500,-100,40),wf_rng:blk(1000,-200,50),lockbox:blk(1500,-300,110),full:blk(3000,-400,200),
          pre:blk(1500,-250,90),wf_lb:blk(2500,-350,160)};
        var GV={span:['2010-01-04','2026-01-02'],wf_range:['2016-01-04','2025-01-02'],lockbox_from:'2025-01-02',candidates:[cand],
          chosen:{model:'logistic',threshold:0.5},tilts:[],hybrids:[H],gates:[],windows:{},
          ungated_is:{num_trades:60,max_drawdown:-150},ungated_wf:{num_trades:100,max_drawdown:-250},
          ungated_lockbox:{num_trades:110,max_drawdown:-300},ungated_full:{num_trades:250,max_drawdown:-500},
          ungated_pre:{num_trades:160,max_drawdown:-260},ungated_wf_lb:{num_trades:210,max_drawdown:-360}};
        var wc=FIX_WIN+'doc.gate_validate='+JSON.stringify(GV)+';runHistory=[doc];window._runCfg={};window._runCfg[String(doc.id)]=doc;';
        doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:[String(FIX.id)],resSegs:['wf'],resAxis:'ratio',resXAxis:'so',resMarks:'dot',c2Tbl:true,resCols:'all'}, wc);
        var hdr=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()-]/g,'').trim();});
        var trs=[].slice.call(d.querySelectorAll('tr[data-rerow]'));
        var gate=trs.filter(function(t){return rowTx(t).indexOf('GATE')>=0;})[0];
        var iMar=hdr.indexOf('MAR');
        r.gateMarCell=(gate&&iMar>=0)?(gate.cells[iMar].textContent||'').trim():null;
        var gp=[].filter.call(d.querySelectorAll('[data-repoint]'),function(g){var t=g.querySelector('title');return t&&(t.textContent||'').indexOf('GATE')>=0;})[0];
        var tt=gp?(gp.querySelector('title').textContent||''):'';var mi=tt.indexOf(' MAR ');
        r.gateMarPoint=(mi>=0)?parseFloat(tt.slice(mi+5).replace(/[^0-9.-].*$/,'')):null;
        var rec=trs.filter(function(t){var x=rowTx(t);return x.indexOf('HYBRID ♻')>=0;})[0];
        var iWf=-1;hdr.forEach(function(h,k){if(iWf<0&&h.indexOf('WALK')===0)iWf=k;});
        var cellTitle=function(tr,i){var c=(tr&&i>=0)?tr.cells[i]:null;var sp=c?c.querySelector('[title]'):null;return sp?sp.getAttribute('title'):(c?(c.textContent||'').trim():null);};
        r.hybWf=cellTitle(rec,iWf);
        r.hybWfHdr=iWf>=0?hdr[iWf]:null;
        // combined tick: the recycled hybrid reads its WF+LB block total at the WF+LB factor (210/160)
        doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:[String(FIX.id)],resSegs:['wf','lb'],resAxis:'evr',resXAxis:'so',resMarks:'dot',c2Tbl:true,resCols:'all'}, wc);
        var hdr2=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()-]/g,'').trim();});
        var rec2=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return rowTx(t).indexOf('HYBRID ♻')>=0;})[0];
        var im2=hdr2.indexOf('MAR');var mb=(rec2&&im2>=0)?rec2.cells[im2].querySelector('b[title]'):null;
        r.hybWfLbTip=mb?mb.getAttribute('title'):null;
        var iWf2=-1;hdr2.forEach(function(h,k){if(iWf2<0&&h.indexOf('WALK')===0)iWf2=k;});
        var ilb2=-1;hdr2.forEach(function(h,k){if(ilb2<0&&h.indexOf('LOCKBOX')===0)ilb2=k;});
        r.hybWfAtCombined=cellTitle(rec2,iWf2);r.hybLbAtCombined=cellTitle(rec2,ilb2);
      })();
      // -- case lvlall: LEVEL = ALL holds the sweeps AND the runs / configurations -----------
      __B(21)&&(function(){
        var r=snap('lvlall','OK');
        var blk=function(p,dd,n){return {total_pnl:p,max_drawdown:dd,num_trades:n,profit_factor:1.5,win_rate:40,sharpe:1.2,sortino:2.1,avg_pnl:(p/n),avg_loss:-10};};
        var cand={model:'logistic',threshold:0.5,eligible:true,pre_pnl:10000,pre_rec:4,pre_pf:1.5,pre_wr:0.4,kept_pre:100,pre_sharpe:1.2,pre_sortino:2.1,
          is_rng:blk(1000,-300,20),wf_rng:blk(9000,-500,80),lockbox:blk(2000,-200,25),full:blk(12000,-600,125),wf_lb:blk(11000,-550,105)};
        var GV={span:['2010-01-04','2026-01-02'],wf_range:['2016-01-04','2025-01-02'],lockbox_from:'2025-01-02',candidates:[cand],
          chosen:{model:'logistic',threshold:0.5},tilts:[],hybrids:[],gates:[],windows:{}};
        var wc=FIX_WIN+'doc.gate_validate='+JSON.stringify(GV)+';runHistory=[doc];window._runCfg={};window._runCfg[String(doc.id)]=doc;';
        function read(extra){
          var p={c2Screen:'explore',resLvl:'all',resCfgRun:[String(FIX.id)],resAxis:'so',resXAxis:'roc',resMarks:'dot',c2Tbl:true};
          for(var k in extra)p[k]=extra[k];
          var c=doRender(p, wc);
          var hdr=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()]/g,'').trim();});
          var iRun=hdr.indexOf('RUN');
          var trs=[].slice.call(d.querySelectorAll('tr[data-rerow]'));
          var runTxt=function(t){return (iRun>=0&&t.cells[iRun])?(t.cells[iRun].textContent||'').trim():'';};
          var pts=[].slice.call(d.querySelectorAll('[data-repoint]'));
          return {call:c,rows:trs.length,
            sweeps:trs.filter(function(t){return runTxt(t).indexOf('#')!==0;}).length,
            runRows:trs.filter(function(t){return runTxt(t).indexOf('#'+FIX.id)===0;}).length,
            points:pts.length,
            gatePts:pts.filter(function(g){var t=g.querySelector('title');return !!(t&&(t.textContent||'').indexOf('GATE')>=0);}).length,
            runBtns:d.querySelectorAll('[data-recfgrun]').length+d.querySelectorAll('[data-reshow]').length};}
        // THE OLD PAIR IS GONE (2026-10-20): LEVEL x SHOW was two questions, and ALL with SHOW
        //   on CONFIGS - sweeps and configurations at once - is the one combination a single chip
        //   cannot hold. Both halves of this case survive on the two chips they are about: the
        //   configurations on ML CONFIGS, and the sweeps beside the run row on ALL.
        r.cfg=read({resSrc:'cfg',resShow:'configs',resSegs:['wf']});
        r.runs=read({resSrc:'all',resShow:'runs',resSegs:['lb'],resAxis:'evr',resXAxis:'pf'});
      })();
      // -- case rbhoriz: RUNBOARD sideways reads the same rows as the grid --------------------
      __B(22)&&(function(){
        var r=snap('rbhoriz','OK');r.per={};
        ['lb','full'].forEach(function(smp){
          var out={};
          ['v','h'].forEach(function(o){
            var c=doRender({cmpMode:'board',rbSample:smp,rbRank:'mar',rbOrient:o,cmpIds:[String(FIX.id)]}, FIX_WIN, 'cmp');
            var mar=null;
            if(o==='v'){[].forEach.call(d.querySelectorAll('tr'),function(tr){var cc=[].map.call(tr.children,function(td){return (td.textContent||'').trim();});
              if(cc[0]==='MAR'&&mar===null)mar=cc[1]||null;});}
            else{var t=d.querySelector('table[data-rbhoriz]');
              if(t){var hs=[].map.call(t.querySelectorAll('thead th'),function(x){return (x.textContent||'').trim();});
                var k=hs.indexOf('MAR');var row=t.querySelector('tbody tr');
                if(k>=0&&row&&row.children[k])mar=(row.children[k].textContent||'').trim();}}
            out[o]={call:c,mar:mar,horizTable:!!d.querySelector('table[data-rbhoriz]')};});
          r.per[smp]=out;});
      })();
      // -- case smalls: CHAMPIONS names its ranking; horizontal ticks carry their unit ------------
      __B(23)&&(function(){
        var r=snap('smalls','OK');
        r.champCall=doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'champ',c2Stage:'lb',c2Rank:'mar'}, FIX_WIN);
        var t=(d.body.innerText||'');
        r.champLabel=(t.match(/[0-9]+ OF [0-9]+ STRATEGIES[^A-Z]*TOP [0-9]+ BY [A-Z /]+ ON [A-Z]+/)||[])[0]||null;
        r.champRankBtns=d.querySelectorAll('[data-c2rank]').length;
        r.pickCall=doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'lb',cmpIds:[String(FIX.id)]}, FIX_WIN);
        r.pickRankBtns=d.querySelectorAll('[data-c2rank]').length;
        r.tickCall=doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['lb'],resAxis:'evr',resXAxis:'roc'}, FIX_WIN);
        var svg=[].filter.call(d.querySelectorAll('svg'),function(x){return x.querySelector('[data-repoint]');})[0];
        var ticks=svg?[].map.call(svg.querySelectorAll('text[text-anchor=middle]'),function(x){return (x.textContent||'').trim();}):[];
        r.pctTicks=ticks.filter(function(x){return /^-?[0-9.,]+[kM]?%$/.test(x);}).length;
      })();
      // -- case rbstage: hosted RUNBOARD follows the COMPARE tab's one STAGE --------------------
      __B(24)&&(function(){
        var r=snap('rbstage','OK');
        function marOf(){var mar=null;[].forEach.call(d.querySelectorAll('tr'),function(tr){var cc=[].map.call(tr.children,function(td){return (td.textContent||'').trim();});
          if(cc[0]==='MAR'&&mar===null)mar=cc[1]||null;});return mar;}
        // the tab STAGE is IS while the old SAMPLE says LB: hosted RUNBOARD must read IS
        r.isCall=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'is',rbSample:'lb',rbRank:'mar',cmpIds:[String(FIX.id)]}, FIX_WIN);
        r.isMar=marOf();
        r.lbCall=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'lb',rbSample:'is',rbRank:'mar',cmpIds:[String(FIX.id)]}, FIX_WIN);
        r.lbMar=marOf();
        r.wfCall=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'wf',rbSample:'lb',rbRank:'mar',cmpIds:[String(FIX.id)]}, FIX_WIN);
        r.wfHold=!!d.querySelector('[data-rbwf]');r.wfMar=marOf();
        r.wfTab=!!d.querySelector('[data-rbs=wf]');
        r.wfFunnel=!!d.querySelector('#cmp-ovl-host');r.wfRows=d.querySelectorAll('[data-rbrow]').length;
        // clicking SAMPLE FULL sets the tab STAGE
        var fb=d.querySelector('[data-rbs=full]');if(fb&&fb.onclick)fb.onclick();
        r.afterClick=w.eval("(JSON.parse(localStorage.getItem('augurPrefs')||'{}').c2Stage)||null");
        // outside the COMPARE tab RUNBOARD keeps its own SAMPLE and shows no WF tab
        r.oldCall=doRender({cmpMode:'board',rbSample:'lb',c2Stage:'is',rbRank:'mar',cmpIds:[String(FIX.id)]}, FIX_WIN, 'cmp');
        r.oldMar=marOf();r.oldWfTab=!!d.querySelector('[data-rbs=wf]');
        var ob=d.querySelector('[data-rbs=full]');if(ob&&ob.onclick)ob.onclick();
        r.oldClickStage=w.eval("(JSON.parse(localStorage.getItem('augurPrefs')||'{}').c2Stage)||null");
      })();
      // -- case a_champpf: FULL PF is the CHAMPION'S OWN reading first (item 1) --------
      //    validate.total_win_rate/total_avg_win/total_avg_loss belong to the SAME held-
      //    constant config the saved curve is drawn from, so PF built from them is not a
      //    reconstruction pooled across a different population (the walk-forward folds).
      __B(25)&&(function(){
        var wr=(+FIX.validate.total_win_rate)/100,Wv=+FIX.validate.total_avg_win,Lv=Math.abs(+FIX.validate.total_avg_loss);
        var want=(wr*Wv)/((1-wr)*Lv);
        function mtxRow(lab){var found=null;
          [].forEach.call(d.querySelectorAll('.c2-card table tr'),function(tr){
            var c=tr.children;if(c.length<2)return;
            if((c[0].textContent||'').trim()===lab)found=[].slice.call(c,1).map(function(td){return (td.textContent||'').trim();});});
          return found;}
        var lc=doRender({c2Screen:'lead',c2Stage:'full',c2Rank:'pf'}, FIX_WIN);
        var r=snap('a_champpf', lc);
        r.want=want;
        var row=d.querySelector('.c2-row[data-c2fam]');
        var big=row?row.querySelector('.c2-big,.c2-k.rk'):null;
        r.leadTxt=big?(big.textContent||'').trim():null;
        var oc=doRender({c2Screen:'cmp',c2Stage:'full',cmpIds:[String(FIX.id)]}, FIX_WIN);
        r.ovlCall=oc;
        r.ovlPf=(mtxRow('PF')||[])[0]||null;
        // twin with the whole-run averages removed: falls back to the pooled
        //   reconstruction, marked ~, on both the leaderboard and the overlay.
        var TW=JSON.parse(JSON.stringify(FIX));
        delete TW.validate.total_win_rate;delete TW.validate.total_avg_win;delete TW.validate.total_avg_loss;
        var wc2="var F="+JSON.stringify(TW)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"runHistory=[doc];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var lc2=doRender({c2Screen:'lead',c2Stage:'full',c2Rank:'pf'}, wc2);
        r.twinCall=lc2;
        var row2=d.querySelector('.c2-row[data-c2fam]');
        var big2=row2?row2.querySelector('.c2-big,.c2-k.rk'):null;
        r.twinTxt=big2?(big2.textContent||'').trim():null;
        var oc2=doRender({c2Screen:'cmp',c2Stage:'full',cmpIds:[String(FIX.id)]}, wc2);
        r.twinOvlCall=oc2;
        r.twinOvlPf=(mtxRow('PF')||[])[0]||null;
      })();

      // -- case a_champpf_ovl: on the OVERLAY matrix, EV R and R / YR on FULL follow the
      //    SAME ~ mark and best/heat exclusion as PF whenever they are built off a pfApx
      //    (rebuilt) PF -- audit round 2, item 1: mval reads S.pf for both
      //    (_evInR(S.wr,S.pf,S.tr)), so a PF the PF row itself refuses to let win must not
      //    let EV R / R per YR win on that same rebuilt number either -----------------------
      __B(26)&&(function(){
        var TW2=JSON.parse(JSON.stringify(FIX));
        delete TW2.validate.total_avg_win;delete TW2.validate.total_avg_loss;
        TW2.id=String(+FIX.id+100001);TW2.starred=false;
        var wc="var A="+JSON.stringify(FIX)+";var B="+JSON.stringify(TW2)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(A),f(B)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        function mtxRowCells(lab){var found=null;
          [].forEach.call(d.querySelectorAll('.c2-card table tr'),function(tr){
            var c=tr.children;if(c.length<2)return;
            if((c[0].textContent||'').trim()===lab)found=[].slice.call(c,1);});
          return found;}
        var oc=doRender({c2Screen:'cmp',c2Stage:'full',cmpIds:[String(FIX.id),String(TW2.id)]}, wc);
        var r=snap('a_champpf_ovl', oc);
        function bTxt(lab){var cells=mtxRowCells(lab);return cells?(cells[1].textContent||'').trim():null;}
        function bTitle(lab){var cells=mtxRowCells(lab);var sp=cells?cells[1].querySelector('span'):null;return sp?sp.getAttribute('title'):null;}
        r.pfB=bTxt('PF');r.pfBTitle=bTitle('PF');
        r.evB=bTxt('EV R');r.evBTitle=bTitle('EV R');
        r.rpyB=bTxt('R / YR');r.rpyBTitle=bTitle('R / YR');
      })();

      // -- case a_isyrs: IS years = 0.75 x the tuning window; a book's IS years run to
      //    lockbox_from, never the whole run (item 5) --------------------------------
      __B(27)&&(function(){
        var opt=(FIX.validate.windows||{}).optimize||[];
        var tuneYrs=(Date.parse(opt[1])-Date.parse(opt[0]))/(365.25*86400000);
        var wantIsYrs=tuneYrs*0.75;
        var oc=doRender({c2Screen:'cmp',c2Stage:'is',cmpIds:[String(FIX.id)]}, FIX_WIN);
        var r=snap('a_isyrs', oc);
        var yrow=null;
        [].forEach.call(d.querySelectorAll('.c2-card table tr'),function(tr){
          var c=tr.children;if(c.length<2)return;
          if((c[0].textContent||'').trim()==='YEARS')yrow=[].slice.call(c,1).map(function(td){return (td.textContent||'').trim();});});
        r.gotYrs=yrow?parseFloat(yrow[0]):null;
        r.wantYrs=Math.round(wantIsYrs*10)/10;
        var BK=JSON.parse(JSON.stringify(FIX));
        BK.id=String(+FIX.id+900500);BK.strategy='BOOK: probe isyrs';BK.starred=false;BK.multiplier=1;
        // a real book doc's best_* equal book.pre_lockbox (augur_engine/book.py sets
        //   result.best = result.book.pre_lockbox = best) - match that shape here so
        //   _c2is (which has no book branch of its own) reads the same figure this test
        //   expects, rather than an inherited fixture value from a plain run.
        BK.best_pnl_usd=250000;BK.best_dd_usd=25000;
        BK.book={name:'probe isyrs',legs:[{strategy:FIX.strategy,weight:1}],
          whole:{total_pnl:320000,max_drawdown:32000},
          pre_lockbox:{total_pnl:250000,max_drawdown:25000},
          lockbox:{total_pnl:70000,num_trades:400,win_rate:44.5,profit_factor:1.4,max_drawdown:25000},
          lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
        BK.validate={verdict:'PASS',lockbox:{pnl:70000,pf:1.4,trades:400,pass:true},book:true};
        var bookIsYrs=(Date.parse('2025-02-11')-Date.parse('2010-06-07'))/(365.25*86400000);
        var wantBookMar=(250000/bookIsYrs)/25000;
        var wc="var B="+JSON.stringify(BK)+";var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(B)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var bc=doRender({c2Screen:'lead',c2Stage:'is',c2Rank:'mar'}, wc);
        r.bookCall=bc;
        var row=d.querySelector('.c2-row[data-c2fam]');
        var big=row?row.querySelector('.c2-big,.c2-k.rk'):null;
        r.bookMarTxt=big?(big.textContent||'').trim():null;
        r.wantBookMar=Math.round(wantBookMar*100)/100;
        // A PLAIN AUTO-OPTIMIZE RUN'S SAVED scope IS AN EMOJI-PREFIXED LABEL, never the
        //   bare English words (the run_report fixture's own scope carries an emoji prefix
        //   too -- the same shape _modeNum already matches loosely) -- a strict === match
        //   never fires on real data, so this run type must still get the 75% correction.
        var AO=JSON.parse(JSON.stringify(FIX));delete AO.validate;
        AO.id=String(+FIX.id+700001);AO.strategy='ZAUTOOPT_1_0.py';AO.starred=false;AO.scope='🤖 Auto-Optimize';
        var wantAoYrs=(Date.parse(String(AO.date_to).slice(0,10))-Date.parse(String(AO.date_from).slice(0,10)))/(365.25*86400000)*0.75;
        var wcAo="var O="+JSON.stringify(AO)+";var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(O)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var aoc=doRender({c2Screen:'cmp',c2Stage:'is',cmpIds:[String(AO.id)]}, wcAo);
        r.aoCall=aoc;
        var aoRow=null;
        [].forEach.call(d.querySelectorAll('.c2-card table tr'),function(tr){
          var c=tr.children;if(c.length<2)return;
          if((c[0].textContent||'').trim()==='YEARS')aoRow=[].slice.call(c,1).map(function(td){return (td.textContent||'').trim();});});
        r.gotAoYrs=aoRow?parseFloat(aoRow[0]):null;
        r.wantAoYrs=Math.round(wantAoYrs*10)/10;
      })();

      // -- case a_wfyrs: WF R / YR on the leaderboard/overlay equals EXPLORE's own run-row
      //    reading (item 9); the WF MAR dash names the real reason -----------------------
      __B(28)&&(function(){
        var R=JSON.parse(JSON.stringify(FIX));
        R.validate.windows=R.validate.windows||{};R.validate.windows.wf_split='2016-06-01';
        var wc="var F="+JSON.stringify(R)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"runHistory=[doc];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var c1=doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['wf'],resAxis:'evr',resXAxis:'so',c2Tbl:true}, wc);
        var h=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()]/g,'').trim();});
        var tr=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(x){return (x.textContent||'').indexOf('#'+R.id)>=0;})[0];
        var iRpy=h.indexOf('R / YR');
        var expRpy=(tr&&iRpy>=0)?(tr.cells[iRpy].textContent||'').trim():null;
        var r=snap('a_wfyrs', c1);
        r.exploreRpy=expRpy;
        var c2=doRender({c2Screen:'lead',c2Stage:'wf',c2Rank:'rpy'}, wc);
        r.leadCall=c2;
        var row=d.querySelector('.c2-row[data-c2fam]');
        var big=row?row.querySelector('.c2-big,.c2-k.rk'):null;
        r.leadRpy=big?(big.textContent||'').trim():null;
        var c3=doRender({c2Screen:'lead',c2Stage:'wf',c2Rank:'mar'}, wc);
        r.marCall=c3;
        var row2=d.querySelector('.c2-row[data-c2fam]');
        var big2=row2?row2.querySelector('.c2-big,.c2-k.rk'):null;
        r.marTitle=big2?big2.getAttribute('title'):null;
      })();

      // -- case a_famlabel: an unregistered family prints its OWN name, not a tag shared
      //    with every other file whose first token happens to match (item 10) -----------
      __B(29)&&(function(){
        var A=JSON.parse(JSON.stringify(FIX));A.id=String(+FIX.id+500001);A.strategy='ZTEST_ALPHA_1_0.py';A.starred=false;
        var B=JSON.parse(JSON.stringify(FIX));B.id=String(+FIX.id+500002);B.strategy='ZTEST_BETA_1_0.py';B.starred=false;
        var wc="var A="+JSON.stringify(A)+";var B="+JSON.stringify(B)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(A),f(B)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({c2Screen:'lead',c2Stage:'lb'}, wc);
        var r=snap('a_famlabel', call);
        var rows=[].slice.call(d.querySelectorAll('.c2-row[data-c2fam]'));
        r.rowsN=rows.length;
        function labelOf(k){
          var row=rows.filter(function(x){return decodeURIComponent(x.getAttribute('data-c2fam')||'')===k;})[0];
          var nm=row?row.querySelector('.c2-nm'):null;
          return nm?(nm.textContent||'').replace(/^[0-9]+/,''):null;}
        r.labelA=labelOf('ZTEST_ALPHA_1_0');
        r.labelB=labelOf('ZTEST_BETA_1_0');
        // same bug class, a second surface (audit round 2): the OVERLAY equity-chart
        //   legend / fullscreen multi-curve explorer (window._cmpEqxSeries, the label
        //   window.expandCompareEq renders) has its OWN unguarded stratTag call --
        //   check it separately from the leaderboard family-row spans above.
        var oc=doRender({c2Screen:'cmp',c2Stage:'full',cmpIds:[String(A.id),String(B.id)]}, wc);
        r.ovlCall=oc;
        // window._cmpEqxSeries/_cmpEqxNoCurve are set on the APP iframe's own window by
        //   renderApp, not on this probe page's window - read them back through w.eval,
        //   the same way every other app-global read in this file already does.
        var eqJson=w.eval('JSON.stringify((function(){var ser=(window._cmpEqxSeries||[]).concat(window._cmpEqxNoCurve||[]);function L(id){var m=ser.filter(function(s){return String(s.id)===String(id);})[0];return m?m.label:null;}return {a:L('+JSON.stringify(A.id)+'),b:L('+JSON.stringify(B.id)+')};})())');
        var eq=JSON.parse(eqJson);
        r.eqLabelA=eq.a;
        r.eqLabelB=eq.b;
      })();

      // -- case a_starruns: a run visible ONLY via window._starRuns still heads its family
      //    (item 4), and the run-window note names it -----------------------------------
      __B(30)&&(function(){
        var S=JSON.parse(JSON.stringify(FIX));S.id=String(+FIX.id+400001);S.strategy='ZSTAR_ONE_1_0.py';S.starred=true;
        var wc="var F="+JSON.stringify(FIX)+";var S="+JSON.stringify(S)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(F)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();"
          +"window._starRuns=[f(S)];";
        var call=doRender({c2Screen:'lead',c2Stage:'lb'}, wc);
        var r=snap('a_starruns', call);
        var rows=[].slice.call(d.querySelectorAll('.c2-row[data-c2fam]'));
        var row=rows.filter(function(x){return decodeURIComponent(x.getAttribute('data-c2fam')||'')==='ZSTAR_ONE_1_0';})[0];
        r.famFound=!!row;
        var who=row?row.querySelector('.c2-who'):null;
        r.whoTxt=who?(who.textContent||'').trim():null;
        r.isCrown=r.whoTxt?/your crown/.test(r.whoTxt):false;
        var mm=(d.body.innerText||'').match(/\\+ [0-9]+ STARRED OLDER/);
        r.noteTxt=mm?mm[0]:null;
      })();

      // -- case a_lbzero: a zero-trade lockbox dashes with a true reason; a lockbox that
      //    lost every trade reads PF 0.00, not a dash (item 11a) -------------------------
      __B(31)&&(function(){
        var Z=JSON.parse(JSON.stringify(FIX));Z.id=String(+FIX.id+300001);Z.strategy='ZZERO_TR_1_0.py';Z.starred=false;
        Z.validate.lockbox=Object.assign({},Z.validate.lockbox,{trades:0,pnl:0,dd:0,pf:0,win_rate:0});
        // 2026-09-28: must not inherit FIX's own gate_validate.ungated_lockbox (_lbWarmOf) - this
        //   fixture's whole point is a lockbox that took NO trades, which the warm swap would hide.
        delete Z.gate_validate;
        var P=JSON.parse(JSON.stringify(FIX));P.id=String(+FIX.id+300002);P.strategy='ZPFZERO_1_0.py';P.starred=false;
        P.validate.lockbox=Object.assign({},P.validate.lockbox,{trades:50,pf:0});
        // same reason: P's all-loss PF 0.00 must not be swapped for FIX's inherited reading either.
        delete P.gate_validate;
        var wc="var Z="+JSON.stringify(Z)+";var P="+JSON.stringify(P)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(Z),f(P)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({c2Screen:'lead',c2Stage:'lb',c2Rank:'pf'}, wc);
        var r=snap('a_lbzero', call);
        var rows=[].slice.call(d.querySelectorAll('.c2-row[data-c2fam]'));
        function rowOf(k){return rows.filter(function(x){return decodeURIComponent(x.getAttribute('data-c2fam')||'')===k;})[0];}
        var zRow=rowOf('ZZERO_TR_1_0'),pRow=rowOf('ZPFZERO_1_0');
        var zBig=zRow?zRow.querySelector('.c2-big,.c2-k.rk'):null;
        r.zTxt=zBig?(zBig.textContent||'').trim():null;
        r.zTitle=zBig?zBig.getAttribute('title'):null;
        var zWho=zRow?zRow.querySelector('.c2-who'):null;
        r.zWhoTxt=zWho?(zWho.textContent||'').trim():null;
        var pBig=pRow?pRow.querySelector('.c2-big,.c2-k.rk'):null;
        r.pTxt=pBig?(pBig.textContent||'').trim():null;
        var oc=doRender({c2Screen:'cmp',c2Stage:'lb',cmpIds:[String(P.id)]}, wc);
        r.ovlCall=oc;
        var mrow=null;
        [].forEach.call(d.querySelectorAll('.c2-card table tr'),function(tr){
          var c=tr.children;if(c.length<2)return;
          if((c[0].textContent||'').trim()==='PF')mrow=[].slice.call(c,1).map(function(td){return (td.textContent||'').trim();});});
        r.ovlPf=mrow?mrow[0]:null;
      })();

      // -- case a_topruns: the short-window caveat on TOP RUNS is truthful (item 11b) ------
      __B(32)&&(function(){
        var A=JSON.parse(JSON.stringify(FIX));A.id=String(+FIX.id+200001);A.starred=false;
        A.date_from='2024-01-01';A.date_to='2024-06-01';
        var wc="var A="+JSON.stringify(A)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(A)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({c2Screen:'lead',c2Stage:'lb',c2Rank:'net',c2Top:'recent'}, wc);
        var r=snap('a_topruns', call);
        var warn=d.querySelector(".c2-card [title*='short sample']");
        r.title=warn?warn.getAttribute('title'):null;
      })();
      // -- case b_famBook (item 3): a BOOK named after a strategy is not a member of that
      //    strategy's family - the family matcher gives it its own BOOK key before the
      //    ENGU-Q name test ever runs. Checked on RUNBOARD's family chips (the old branch)
      //    and on the EXPLORE strategy rail, which is fixed for free by the same matcher
      //    (group C's region - no edit needed there). ------------------------------------
      __B(33)&&(function(){
        var BK=JSON.parse(JSON.stringify(FIX));
        BK.id=String(+FIX.id+500001);BK.strategy='BOOK X: ORB 1 + ENGU-Q 2';BK.starred=false;
        BK.best_pnl_usd=250000;BK.best_dd_usd=30000;BK.multiplier=1;
        BK.book={name:'BOOK X: ORB 1 + ENGU-Q 2',legs:[{strategy:'ORB_1_0.py',weight:1},{strategy:'ENGUQ_1_0.py',weight:1}],
          whole:{total_pnl:320000,max_drawdown:32000,num_trades:2000,profit_factor:1.3},
          pre_lockbox:{total_pnl:250000,max_drawdown:30000},
          lockbox:{total_pnl:70000,num_trades:400,win_rate:44.5,profit_factor:1.4,max_drawdown:25000},
          lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
        BK.validate={verdict:'PASS',lockbox:{pnl:70000,pf:1.4,trades:400,pass:true},book:true};
        var wc="var F="+JSON.stringify(FIX)+";var B="+JSON.stringify(BK)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(F),f(B)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar'}, wc, 'cmp');
        var r=snap('b_famBook',call);
        r.chips=[].map.call(d.querySelectorAll('[data-rbfam]'),function(x){return x.getAttribute('data-rbfam');});
        doRender({c2Screen:'explore',resSrc:'all'}, wc);
        r.railHasBook=!!d.querySelector('[data-refam="BOOK"],[data-refam="BOOKS"]');r.railDbg=[].map.call(d.querySelectorAll('[data-refam]'),function(b){return b.getAttribute('data-refam');}).join(',');
      })();

      // -- case b_rbBooksCol (item 3): the shared champion rule pools every book into ONE
      //    BOOKS column; a real strategy that merely shares a name keyword keeps its own.
      //    BK1 (lower net/DD) carries a HIGHER id than BK2, so the old id-descending walk
      //    hit it first - a book's score is NaN, and any comparison against NaN is false
      //    either way, so the old pool could never move off whichever book it saw first
      //    (the fault that kept a newest, unrelated book on the ENGU-Q slot). ------------
      __B(34)&&(function(){
        function bkOf(id,name,pnl,dd){var B=JSON.parse(JSON.stringify(FIX));B.id=String(id);B.strategy=name;B.starred=false;
          B.best_pnl_usd=pnl;B.best_dd_usd=dd;B.multiplier=1;
          B.book={name:name,legs:[{strategy:'ENGUQ_1_0.py',weight:1}],
            whole:{total_pnl:pnl,max_drawdown:dd},pre_lockbox:{total_pnl:pnl,max_drawdown:dd},
            lockbox:{total_pnl:10000,num_trades:100,win_rate:40,profit_factor:1.3,max_drawdown:5000},
            lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
          B.validate={verdict:'PASS',lockbox:{pnl:10000,pf:1.3,trades:100,pass:true},book:true};return B;}
        var ENGU=JSON.parse(JSON.stringify(FIX));ENGU.id='500011';ENGU.strategy='ENGUQ_1_0.py';ENGU.starred=false;
        var BK1=bkOf(500012,'BOOK ALPHA: ENGU-Q x2',600000,20000);
        var BK2=bkOf(500013,'BOOK BETA: ORB + ENGU-Q',500000,10000);
        var wc="var E="+JSON.stringify(ENGU)+";var B1="+JSON.stringify(BK1)+";var B2="+JSON.stringify(BK2)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(E),f(B1),f(B2)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar'}, wc, 'cmp');
        var r=snap('b_rbBooksCol',call);
        // data-rbc decorates every CELL in a column (header AND body), not just the header -
        //   th[data-rbc] alone gives the header row, one id per column, in column order.
        r.colIds=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');});
      })();

      // -- case b_rbReads (item 6): one set of readers feeds the RANK BY order and the
      //    matrix cells; FULL TRADES prefers the saved whole-run count over a summed
      //    approximation; TRADES / WIN % carry no best mark or heat. -------------------
      __B(35)&&(function(){
        function base(id,strat){var r=JSON.parse(JSON.stringify(FIX));r.id=String(id);r.starred=false;r.strategy=strat;
          r.validate=JSON.parse(JSON.stringify(FIX.validate||{}));delete r.validate.equity;
          delete r.validate.total_win_rate;delete r.validate.total_avg_win;delete r.validate.total_avg_loss;
          r.top10_results=[];return r;}
        var P=base(620001,'NOISE_1_0.py'),Q=base(620002,'ENGUQ_1_0.py');
        // P: a misleadingly HIGH best_pf (5.0) but a WEAK lockbox -> the true pooled FULL
        //    PF is low. It also saves a real whole-run trade count a naive sum would miss.
        P.best_pf=5.0;P.best_pnl_usd=10000;P.best_trades=300;
        P.validate.total_trades=5000;
        P.validate.lockbox={pnl:100,pf:1.01,trades:50,dd:2000};
        // Q: a misleadingly LOW best_pf (1.02) but a STRONG lockbox -> the true pooled
        //    FULL PF is high, the opposite order from best_pf. It saves NO whole-run trade
        //    count, so FULL TRADES must fall back to the summed approximation, marked ~.
        Q.best_pf=1.02;Q.best_pnl_usd=200;Q.best_trades=300;
        delete Q.validate.total_trades;
        Q.validate.lockbox={pnl:20000,pf:4.0,trades:200,dd:2000};
        var wc="var P="+JSON.stringify(P)+";var Q="+JSON.stringify(Q)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(P),f(Q)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({cmpMode:'board',rbSample:'full',rbRank:'pf',cmpIds:[]}, wc, 'cmp');
        var r=snap('b_rbReads',call);
        // data-rbc decorates every CELL in a column (header AND body), not just the header -
        //   th[data-rbc] alone gives the header row, one id per column, in column order.
        var colIds=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');});
        r.colIds=colIds;
        function rowCells(lbl){var out=null;
          [].forEach.call(d.querySelectorAll('tr'),function(tr){
            var c=tr.children;if(!c.length)return;
            if((c[0].textContent||'').trim()===lbl&&out===null)out=[].slice.call(c,1);});
          return out||[];}
        var pfCells=rowCells('PF');
        var pfNums=[].map.call(pfCells,function(td){return parseFloat((td.textContent||'').replace(/[^0-9.-]/g,''));});
        r.pfNums=pfNums;
        r.pfNonIncreasing=pfNums.length===2&&pfNums.every(function(v,i){return i===0||!(v>pfNums[i-1]+1e-9);});
        var tdCells=rowCells('TRADES');
        var byId={};colIds.forEach(function(id,i){byId[id]={pf:pfCells[i],td:tdCells[i]};});
        var pTd=byId['620001']?(byId['620001'].td.textContent||'').trim():null;
        var qTd=byId['620002']?(byId['620002'].td.textContent||'').trim():null;
        r.pTradesTxt=pTd;r.qTradesTxt=qTd;
        r.pTrades=pTd?parseInt(pTd.replace(/[^0-9]/g,''),10):null;
        r.qTrades=qTd?parseInt(qTd.replace(/[^0-9]/g,''),10):null;
        r.pTradesApx=/~/.test(pTd||'');
        r.qTradesApx=/~/.test(qTd||'');
        function bestMarks(lbl){var n=0;
          [].forEach.call(d.querySelectorAll('tr'),function(tr){
            var c=tr.children;if(!c.length)return;
            if((c[0].textContent||'').trim()===lbl){
              for(var i=1;i<c.length;i++){if(c[i].querySelector('b[style*="color:var(--green)"]'))n++;}}});
          return n;}
        r.tradesBest=bestMarks('TRADES');
        r.winBest=bestMarks('WIN %');
      })();

      // -- case b_pickStage (item 7): hosted PICK RUNS follows the tab's STAGE, not the
      //    old tab's own, separate scope pref; the old, un-hosted tab is unaffected. -----
      __B(36)&&(function(){
        var r=snap('b_pickStage','OK');
        function lbNet(){var v=null;
          [].forEach.call(d.querySelectorAll('tr'),function(tr){var c=[].map.call(tr.children,function(td){return (td.textContent||'').trim();});
            if(c[0]&&c[0].indexOf('Lockbox net')===0&&v===null)v=c[1]||null;});
          return v;}
        // hosted, c2Stage=lb, but the old cmpScope pref stuck on TOTAL: must still light
        //   LOCKBOX and print the lockbox net, not the stale TOTAL scope.
        r.call1=doRender({c2Screen:'cmp',c2View:'runs',c2Stage:'lb',cmpScope:'tot',cmpIds:[String(FIX.id)]}, FIX_WIN);
        r.lit=(function(){var b=d.querySelector('[data-cmpscope="lb"]');
          return !!(b&&(b.getAttribute('style')||'').indexOf('text4) 55%')>=0);})();
        r.net1=lbNet();
        // outside COMPARE, the old tab keeps reading its own cmpScope pref, unaffected
        r.call2=doRender({cmpMode:'runs',c2Stage:'lb',cmpScope:'tot',cmpIds:[String(FIX.id)]}, FIX_WIN, 'cmp');
        r.oldTot=(function(){var b=d.querySelector('[data-cmpscope="tot"]');
          return !!(b&&(b.getAttribute('style')||'').indexOf('text4) 55%')>=0);})();
      })();

      // -- case b_rbSmalls (item 11): RUNBOARD BOOKS tile + native BOOKS view read NET
      //    DIVIDE DD (not MAR) and SLICES (not WF); TOP 10 RECENT dashes a run with no
      //    figure instead of printing $0; live book rows follow RANK BY. ----------------
      __B(37)&&(function(){
        var r=snap('b_rbSmalls','OK');
        r.call1=doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar'}, FIX_WIN, 'cmp');
        var ths=[].map.call(d.querySelectorAll('table th'),function(x){return (x.textContent||'').trim();});
        r.hasMarHdr=ths.indexOf('MAR')>=0;
        r.hasNetDdHdr=ths.indexOf('NET ÷ DD')>=0;
        r.hasWfHdr=ths.indexOf('WF')>=0;
        r.hasSlicesHdr=ths.indexOf('SLICES')>=0;
        var bodyTxt=(d.body&&(d.body.innerText||d.body.textContent))||'';
        r.noteSaysNetDd=bodyTxt.indexOf('NET ÷ DD = net divided by')>=0;
        r.noteSaysMarEquals=bodyTxt.indexOf('MAR = net divided by')>=0;
        r.call2=doRender({c2Screen:'cmp',c2View:'books',c2Stage:'lb'}, FIX_WIN);
        var bodyTxt2=(d.body&&(d.body.innerText||d.body.textContent))||'';
        r.nativeNoteSaysNetDd=bodyTxt2.indexOf('NET ÷ DD = net divided by')>=0;
        r.nativeNoteSaysMarEquals=bodyTxt2.indexOf('MAR = net divided by')>=0;
        var ths2=[].map.call(d.querySelectorAll('.c2-card table th'),function(x){return (x.textContent||'').trim();});
        r.nativeHasWfHdr=ths2.indexOf('WF')>=0;
        r.nativeHasSlicesHdr=ths2.indexOf('SLICES')>=0;

        var NR=JSON.parse(JSON.stringify(FIX));NR.id=String(+FIX.id+300001);NR.starred=false;
        NR.validate=JSON.parse(JSON.stringify(FIX.validate||{}));delete NR.validate.equity;
        NR.best_pnl_usd=null;NR.validate.lockbox=null;
        var wc3="var F="+JSON.stringify(FIX)+";var N="+JSON.stringify(NR)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(F),f(N)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        r.call3=doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',rbSide:'recent'}, wc3, 'cmp');
        var sideRow=d.querySelector('[data-rank-run="'+NR.id+'"]');
        var sideTxt=sideRow?(sideRow.textContent||'').trim():null;
        r.sideRowTxt=sideTxt;
        r.sideRowHasZero=(sideTxt||'').indexOf('$0')>=0;
        r.sideRowHasDash=(sideTxt||'').indexOf('—')>=0;

        function bk(id,pnl,dd){var B=JSON.parse(JSON.stringify(FIX));B.id=String(id);B.starred=false;
          B.book={name:'probe '+id,legs:[{strategy:FIX.strategy,weight:1}],
            whole:{total_pnl:pnl,max_drawdown:dd},pre_lockbox:{total_pnl:pnl,max_drawdown:dd},
            lockbox:{total_pnl:pnl,num_trades:100,win_rate:40,profit_factor:1.3,max_drawdown:dd},
            lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
          B.validate={verdict:'PASS',lockbox:{pnl:pnl,pf:1.3,trades:100,pass:true},book:true};return B;}
        var OLDB=bk(400001,900000,10000);
        var NEWB=bk(400002,100000,10000);
        var wc4="var O="+JSON.stringify(OLDB)+";var N2="+JSON.stringify(NEWB)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(O),f(N2)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        r.call4=doRender({cmpMode:'board',rbSample:'lb',rbRank:'net'}, wc4, 'cmp');
        r.liveOrder=[].map.call(d.querySelectorAll('tr[data-rank-run]'),function(tr){return tr.getAttribute('data-rank-run');});
      })();

      // -- case b_famBookPast (item 3, repair round): the book-not-a-family fix proven on
      //    Past Runs / RESULTS (augurSub==='runs'), which reads a run's family via
      //    stratInfo -> _stratMatch -> _famKey, never via _canonFam(r.strategy) directly.
      //    A real library entry (ORB_1_0.py) whose family+version match a bare digit IN
      //    the book's own title ("BOOK X: ORB 1 + ENGU-Q 2" names ORB's "1") used to make
      //    _stratMatch resolve the WHOLE BOOK to that file, so this tab kept reading it as
      //    ORB even once _canonFam alone said BOOK. A second real run (NOISE) is included
      //    so the family-chip bar renders at all (it needs >1 distinct family). ------------
      __B(38)&&(function(){
        var BK=JSON.parse(JSON.stringify(FIX));
        BK.id=String(+FIX.id+500002);BK.strategy='BOOK X: ORB 1 + ENGU-Q 2';BK.starred=false;
        BK.best_pnl_usd=250000;BK.best_dd_usd=30000;BK.multiplier=1;
        BK.book={name:'BOOK X: ORB 1 + ENGU-Q 2',legs:[{strategy:'ORB_1_0.py',weight:1},{strategy:'ENGUQ_1_0.py',weight:1}],
          whole:{total_pnl:320000,max_drawdown:32000,num_trades:2000,profit_factor:1.3},
          pre_lockbox:{total_pnl:250000,max_drawdown:30000},
          lockbox:{total_pnl:70000,num_trades:400,win_rate:44.5,profit_factor:1.4,max_drawdown:25000},
          lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
        BK.validate={verdict:'PASS',lockbox:{pnl:70000,pf:1.4,trades:400,pass:true},book:true};
        var wc="var F0="+JSON.stringify(FIX)+";var B="+JSON.stringify(BK)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(F0),f(B)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();"
          +"metaStrats=[{file:'ORB_1_0.py',name:'ORB_1_0.py',params:[]},{file:'ORB_3_1.py',name:'ORB_3_1.py',params:[]}];";
        var call=doRender({}, wc, 'runs');
        var r=snap('b_famBookPast',call);
        r.chips=[].map.call(d.querySelectorAll('[data-rffam]'),function(x){return x.getAttribute('data-rffam');});
      })();

      // -- case b_pfApxExact (item 6, repair round): a run with NO walk-forward and NO
      //    lockbox never overlaps anything, so best_pf / best_trades are already the EXACT
      //    whole-run figures (see _pfOf / _trOf's own pre-existing "no wf, no lb" branch),
      //    not something pooled from stretches - FULL PF / FULL TRADES must not be marked
      //    ~ (and excluded from the best mark) for such a run just because it also saved
      //    no champion averages / no validate.total_trades. ------------------------------
      __B(39)&&(function(){
        function plain(id,strat){var r=JSON.parse(JSON.stringify(FIX));r.id=String(id);r.starred=false;r.strategy=strat;
          r.validate={};r.top10_results=[];return r;}
        var P=plain(710001,'NOISE_1_0.py');
        P.best_pf=1.55;P.best_trades=842;P.best_pnl_usd=90000;
        var wc="var P="+JSON.stringify(P)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(P)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({cmpMode:'board',rbSample:'full',rbRank:'pf'}, wc, 'cmp');
        var r=snap('b_pfApxExact',call);
        function rowCells(lbl){var out2=null;
          [].forEach.call(d.querySelectorAll('tr'),function(tr){
            var c=tr.children;if(!c.length)return;
            if((c[0].textContent||'').trim()===lbl&&out2===null)out2=[].slice.call(c,1);});
          return out2||[];}
        var pfCells=rowCells('PF'),trCells=rowCells('TRADES');
        r.pfTxt=pfCells.length?(pfCells[0].textContent||'').trim():null;
        r.trTxt=trCells.length?(trCells[0].textContent||'').trim():null;
        r.pfHasTilde=/~/.test(r.pfTxt||'');
        r.trHasTilde=/~/.test(r.trTxt||'');
      })();

      // -- case b_pickBest (item 3, call-site audit finding): PICK RUNS' own "best run of
      //    this strategy" star marker (_bestByFam/_isBest) is a SEPARATE piece of code from
      //    the RUNBOARD champion pool B2 fixes above, and had the SAME NaN-comparison trap -
      //    a book's scoreRun is NaN, so the star could never move off whichever book the
      //    list saw FIRST. WEAK carries the HIGHER id (rs sorts id-descending, so it is seen
      //    first) but the WEAKER pre-lockbox net/DD; STRONG is seen second but is the real
      //    best book. -----------------------------------------------------------------------
      __B(40)&&(function(){
        function bk(id,pnl,dd){var B=JSON.parse(JSON.stringify(FIX));B.id=String(id);B.starred=false;
          B.book={name:'probe '+id,legs:[{strategy:FIX.strategy,weight:1}],
            whole:{total_pnl:pnl,max_drawdown:dd},pre_lockbox:{total_pnl:pnl,max_drawdown:dd},
            lockbox:{total_pnl:pnl,num_trades:100,win_rate:40,profit_factor:1.3,max_drawdown:dd},
            lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
          B.validate={verdict:'PASS',lockbox:{pnl:pnl,pf:1.3,trades:100,pass:true},book:true};return B;}
        var WEAK=bk(800002,100000,20000),STRONG=bk(800001,600000,20000);
        var wc="var W="+JSON.stringify(WEAK)+";var S="+JSON.stringify(STRONG)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(W),f(S)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({cmpMode:'runs'}, wc, 'cmp');
        var r=snap('b_pickBest',call);
        function starOf(id){var row=d.querySelector('[data-cmpk="'+id+'"]');
          if(!row)return null;
          var star=row.querySelector('span[title="best run of this strategy"]');
          return !!(star&&/★/.test(star.textContent||''));}
        r.weakIsBest=starOf(WEAK.id);
        r.strongIsBest=starOf(STRONG.id);
      })();

      // -- case b_famCombinedGuard (item 3, repair round): a REAL strategy literally named
      //    COMBINED_ALPHA_1_0.py (no r.book, no 'Book' scope - _c2IsBook itself correctly
      //    leaves it alone) must not be swept into BOOK by _canonFam. The checker's own repro:
      //    this run plus one ordinary registered-family run (NOISE), rendered on RUNBOARD's
      //    family chip bar. On both base (no book test at all) and the fixed matcher, the
      //    COMBINED run's canonical family is '' (no keyword matches "combined"), so it drops
      //    out of the chip bar's Boolean filter and - with only one family (NOISE) left - the
      //    bar does not render at all (it needs >1 distinct family): chips=[]. The bug this
      //    case catches is narrower than "chips is empty": it is that 'BOOK' must never appear
      //    among them. --------------------------------------------------------------------
      __B(41)&&(function(){
        function plain(id,strat){var r=JSON.parse(JSON.stringify(FIX));r.id=String(id);r.starred=false;r.strategy=strat;
          delete r.book;delete r.scope;r.best_pnl_usd=100000;r.best_dd_usd=10000;return r;}
        var CB=plain(640001,'COMBINED_ALPHA_1_0.py');
        var NS=plain(640002,'NOISE_1_0.py');
        var wc="var C="+JSON.stringify(CB)+";var N="+JSON.stringify(NS)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(C),f(N)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar'}, wc, 'cmp');
        var r=snap('b_famCombinedGuard',call);
        r.chips=[].map.call(d.querySelectorAll('[data-rbfam]'),function(x){return x.getAttribute('data-rbfam');});
      })();
      // ── case c_pool: item 2 - a CONFIG row's PF pools from the ticked single-stretch
      //    blocks when the run never saved a joint block for the combination (IN-SAMPLE +
      //    LOCKBOX always; PRE / WF+LB / FULL on an older run), instead of falling straight
      //    through to the row's own fixed whole-window figure. DRAWDOWN, which needs a
      //    stitched curve no such combination ever saves, dashes instead. Fixture #306's
      //    crowned RAW candidate (selection.candidates[5]) saves is_rng / wf_rng / lockbox
      //    but no pre / full / wf_lb of its own.
      __B(42)&&(function(){
        var CID=String(FIX.id);
        var wc="var F="+JSON.stringify(FIX)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"runHistory=[doc];window._runFull={};window._runFull['"+CID+"']=doc;window._runFullOrder=['"+CID+"'];window._runHydrating={};window._c2Open=new Set();";
        function crownTip(){
          var titles=[].slice.call(d.querySelectorAll('[data-repoint] title'));
          for(var i=0;i<titles.length;i++){if((titles[i].textContent||'').indexOf('RAW CROWNED')>=0)return titles[i].textContent;}
          return null;
        }
        var callIsLb=doRender({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['is','lb'],resAxis:'pf',resXAxis:'wr'}, wc);
        var tipIsLb=crownTip();
        var callIs=doRender({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['is'],resAxis:'pf',resXAxis:'wr'}, wc);
        var tipIs=crownTip();
        var callLb=doRender({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['lb'],resAxis:'pf',resXAxis:'wr'}, wc);
        var tipLb=crownTip();
        var r=snap('c_pool', (callIsLb==='OK'&&callIs==='OK'&&callLb==='OK')?'OK':('ERR '+callIsLb+' / '+callIs+' / '+callLb));
        // NB: this JS text lands inside cmp2_render_probe.py's own (non-raw) PROBE_HTML
        //   Python string, so no regex backslash escapes here - a character class like
        //   [0-9] or [.] stands in for a digit or dot class - or Python's own string
        //   parser mangles them before Chrome ever sees them (a bare word-boundary escape
        //   would silently become a backspace byte).
        function num(tip){var m=tip&&tip.match(/PF ([0-9]+[.][0-9]+)/);return m?parseFloat(m[1]):null;}
        r.pfIsLb=num(tipIsLb);r.pfIs=num(tipIs);r.pfLb=num(tipLb);
        r.ddDashedIsLb=!!(tipIsLb&&tipIsLb.indexOf('Worst drawdown not measured')>=0);
        r.ddShownIs=!!(tipIs&&/Worst drawdown [$][0-9]/.test(tipIs));
        r.tipIsLb=tipIsLb;
      })();

      // ── case c_hover: item 8 - the point hover names the real vertical measure for
      //    every one of the 13 modes (not just MAR / profit) and always adds the
      //    horizontal measure's name too, in ABSOLUTE mode as well as VS CROWN.
      __B(43)&&(function(){
        var CID=String(FIX.id);
        var wc="var F="+JSON.stringify(FIX)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"runHistory=[doc];window._runFull={};window._runFull['"+CID+"']=doc;window._runFullOrder=['"+CID+"'];window._runHydrating={};window._c2Open=new Set();";
        function crownTip(){
          var titles=[].slice.call(d.querySelectorAll('[data-repoint] title'));
          for(var i=0;i<titles.length;i++){if((titles[i].textContent||'').indexOf('RAW CROWNED')>=0)return titles[i].textContent;}
          return null;
        }
        var call=doRender({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['lb'],resAxis:'wr',resXAxis:'so'}, wc);
        var tip=crownTip();
        var r=snap('c_hover', call==='OK'?'OK':('ERR '+call));
        r.tip=tip;
        r.hasWinLabel=!!(tip&&tip.indexOf('WIN %')>=0);
        r.hasSortinoLabel=!!(tip&&tip.toLowerCase().indexOf('sortino')>=0);
        r.mislabeledProfit=!!(tip&&tip.indexOf('profit 31.23')>=0);
      })();

      // ── case c_hidedot: item 4 - right-click a point on the configs scatter hides it
      //    via a chart-only redraw (window._reRedrawChart), the SHOW ALL chip appears, the
      //    table underneath is untouched, and the chip brings the point back.
      __B(44)&&(function(){
        var CID=String(FIX.id);
        var wc="var F="+JSON.stringify(FIX)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          // window._runCfg is reset here too, not just window._runFull: an earlier case
          //   (gatewf) leaves a stale, gate_validate-only doc parked under this same run id,
          //   and the config-row builder checks window._runCfg before window._runFull.
          +"runHistory=[doc];window._runFull={};window._runFull['"+CID+"']=doc;window._runFullOrder=['"+CID+"'];window._runHydrating={};window._c2Open=new Set();window._reHidePts={};window._runCfg={};";
        var call=doRender({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID]}, wc);
        var r=snap('c_hidedot', call==='OK'?'OK':('ERR '+call));
        var pts0=d.querySelectorAll('[data-repoint]');
        r.pts0=pts0.length;
        r.rows0=d.querySelectorAll('tr[data-rerow]').length;
        r.chipBefore=!!d.querySelector('[data-reunhide]');
        if(pts0.length>=2){
          var target=pts0[0];
          var hk=target.getAttribute('data-rehide');
          r.hkPresent=!!hk;
          try{target.dispatchEvent(new w.MouseEvent('contextmenu',{bubbles:true,cancelable:true}));}catch(e){r.dispatchErr=String(e);}
          r.pts1=d.querySelectorAll('[data-repoint]').length;
          var chip=d.querySelector('[data-reunhide]');
          r.chipAfter=!!chip;
          r.rows1=d.querySelectorAll('tr[data-rerow]').length;
          r.hkStillThere=[].some.call(d.querySelectorAll('[data-repoint]'),function(p){return p.getAttribute('data-rehide')===hk;});
          if(chip){
            try{chip.dispatchEvent(new w.MouseEvent('click',{bubbles:true}));}catch(e){r.unhideErr=String(e);}
          }
          r.pts2=d.querySelectorAll('[data-repoint]').length;
          r.chipAfterUnhide=!!d.querySelector('[data-reunhide]');
        }
        r.errorsAfter=sink.errors.slice(0,10);
        r.uncaughtAfter=sink.uncaught.slice(0,10);
      })();

      // ── case c_qual: item 11(a) - the QUALITY preset's click (and its lit state) match
      //    its own description: vertical EV R, horizontal Sortino.
      __B(45)&&(function(){
        var call=doRender({c2Screen:'explore',resLvl:'sweep'}, EMPTY_WIN);
        var r=snap('c_qual', call==='OK'?'OK':('ERR '+call));
        var btn=d.querySelector('[data-respreset="qual"]');
        r.btnFound=!!btn;
        if(btn&&btn.onclick)btn.onclick();
        var prefs=w.eval("JSON.parse(localStorage.getItem('augurPrefs')||'{}')");
        r.axisAfter=prefs.resAxis;r.xAxisAfter=prefs.resXAxis;
        doRender({c2Screen:'explore',resLvl:'sweep',resAxis:prefs.resAxis,resXAxis:prefs.resXAxis}, EMPTY_WIN);
        var btn2=d.querySelector('[data-respreset="qual"]');
        r.litWhenApplied=!!(btn2&&(btn2.getAttribute('style')||'').indexOf('color:var(--text)')>=0);
      })();

      // ── case c_mintrd: item 11(e) - MIN TRADES double-counted a row with no trade count.
      //    Such a row is NOTED (there is nothing to compare it against) but never turned
      //    away by the floor, so it still lands in the plotted set or the skipped set like
      //    any other row - counting it AGAIN in the chart's own 'N of M rows plotted'
      //    headline double-counted it against the table rows (live-reproduced as 1,580 vs
      //    1,531 table rows). Read straight off the real embedded research board with MIN
      //    TRADES on; no fixture needed, and the sentence is parsed rather than guessed.
      __B(46)&&(function(){
        var call=doRender({c2Screen:'explore',resLvl:'all',resAxis:'dd',resXAxis:'raw',resMinTrd:'30'}, EMPTY_WIN);
        var r=snap('c_mintrd', call==='OK'?'OK':('ERR '+call));
        // (12-28) the long hover is gone; the chart head prints plotted / all, and the page keeps the count of every cause
        function cnt(){var q=d.querySelector('.rx-cnt2'),m=q?/([0-9,]+) [/] ([0-9,]+)/.exec(q.textContent||''):null;
          var C=JSON.parse(w.eval('JSON.stringify(window._reCause||{})')),ks=['missBoth','missX','missY','missGN','older','gone','zero','rel','fail'];
          return {n:m?+m[1].replace(/,/g,''):null,all:m?+m[2].replace(/,/g,''):null,plotted:+C.plotted||0,
            off:ks.reduce(function(x,k){return x+(+C[k]||0);},0),hid:(+C.failHidden||0)-(+C.fail||0)-(+C.lackFail||0),
            pts:d.querySelectorAll('[data-repoint]').length,rows:d.querySelectorAll('tr[data-rerow]').length,held:+w.eval('window._reMinHeld||0')};}
        r.on=cnt();
        doRender({c2Screen:'explore',resLvl:'all',resAxis:'dd',resXAxis:'raw',resMinTrd:'0'}, EMPTY_WIN);
        r.off=cnt();
      })();

      // ── case c_champmsg: item 11(c), repair round - the chart's OWN "AXIS is set to
      //    CHAMPION..." note (built earlier in the render pass, beside the "N of M rows
      //    plotted" headline - a different sentence from the CHAMPION button hover and the
      //    AXIS control description fixed in the first pass) still said "the money it added
      //    and the drawdown it added" no matter what was actually on the axes. Read straight
      //    off the real embedded research board (same pattern as c_mintrd) with WIN % up the
      //    side and SORTINO across - neither is money or drawdown - and CHAMPION mode on.
      __B(47)&&(function(){
        var call=doRender({c2Screen:'explore',resLvl:'all',resAxis:'wr',resXAxis:'so',resRel:'crown'}, EMPTY_WIN);
        var r=snap('c_champmsg', call==='OK'?'OK':('ERR '+call));
        var infoIcon=[].filter.call(d.querySelectorAll('span[title]'),function(s){return /AXIS is set to CHAMPION/.test(s.getAttribute('title')||'');})[0];
        var hint=infoIcon?(infoIcon.getAttribute('title')||''):'';
        r.hint=hint.slice(0,2000);
        r.saysMoneyDrawdown=/money it added and the drawdown it added/.test(hint);
        r.saysDifference=/difference it added against it on the two measures now on the axes/.test(hint);
        r.saysUpRight=/up and to the right beats the champion on both of them/.test(hint);
      })();

      // == review-round regression cases (r_*). Each one fails on 1ec67d6 and passes once
      //    the review fixes are in. ============================================================
      // -- case r_fullPfExact (R-A1): a run with best_pf and no walk-forward and no lockbox
      //    never pooled anything - its FULL PF on the LEADERBOARD is exact, never marked ~. ----
      __B(48)&&(function(){
        var P=JSON.parse(JSON.stringify(FIX));P.id='720001';P.starred=false;P.strategy='NOISE_1_0.py';
        P.validate={};P.top10_results=[];P.best_pf=1.55;P.best_trades=842;P.best_pnl_usd=90000;
        var wc="var P="+JSON.stringify(P)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(P)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({c2Screen:'lead',c2Stage:'full',c2Rank:'pf'}, wc);
        var r=snap('r_fullPfExact',call);
        var row=d.querySelector('.c2-row[data-c2fam]');
        var big=row?row.querySelector('.c2-big,.c2-k.rk'):null;
        r.pfTxt=big?(big.textContent||'').trim():null;
      })();

      // -- case r_starApply (R-A2): a failed starred read never wipes a good list, and an
      //    older successful read never overwrites a newer one. Called directly. ---------------
      __B(49)&&(function(){
        var r=snap('r_starApply','OK');
        try{
          r.res=w.eval("(function(){if(typeof _starRunsApply!=='function')return {missing:true};"
            +"var g0=window._starRunsGen,a0=window._starRunsAt,s0=window._starRuns;"
            +"window._starRunsAt=0;window._starRuns=[];var o={};"
            +"o.ok1=_starRunsApply([{id:'g1'}],1);o.fail2=_starRunsApply(null,2);"
            +"o.afterFail=(window._starRuns||[]).map(function(x){return x.id;});"
            +"o.ok3=_starRunsApply([{id:'g3'}],3);o.late2=_starRunsApply([{id:'g2'}],2);"
            +"o.afterLate=(window._starRuns||[]).map(function(x){return x.id;});"
            +"window._starRunsGen=g0;window._starRunsAt=a0;window._starRuns=s0;return o;})()");
        }catch(e){r.call='ERR '+(e&&e.stack?e.stack:e);}
      })();

      // -- case r_lbZeroTrades (R-A3 + B1): a lockbox that took no trades, beside a normal run
      //    that LOST money in its lockbox. OVERLAY TRADES reads 0; on RUNBOARD SAMPLE=LB its
      //    TOTAL / DD dash with the reason, its TRADES read 0, and the normal run holds the best
      //    marks and the crown column (the zero run's $0 used to win both). -------------------
      __B(50)&&(function(){
        var Z=JSON.parse(JSON.stringify(FIX));Z.id=String(+FIX.id+730001);Z.strategy='ZZERO_TR_1_0.py';Z.starred=false;
        Z.validate.lockbox=Object.assign({},Z.validate.lockbox,{trades:0,pnl:0,dd:0,pf:0,win_rate:0,sharpe:0});
        // 2026-09-28: this fixture's whole point is a lockbox that took NO trades - it must
        //   not inherit FIX's own gate_validate.ungated_lockbox (334 trades), or _lbWarmOf
        //   reads that unrelated figure as a warm re-run of this cold zero and the case never
        //   gets to test the dash it exists to check.
        delete Z.gate_validate;
        var N=JSON.parse(JSON.stringify(FIX));N.id=String(+FIX.id+730002);N.strategy='ZKAPPA_1_0.py';N.starred=false;
        N.validate.lockbox=Object.assign({},N.validate.lockbox,{trades:120,pnl:-250,dd:900,pf:0.9,win_rate:30});
        // same reason: N's own 120 trades / -$5,000 loss must not be swapped for FIX's
        //   inherited 334-trade reading either.
        delete N.gate_validate;
        var wc="var Z="+JSON.stringify(Z)+";var N="+JSON.stringify(N)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(Z),f(N)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var r=snap('r_lbZeroTrades','OK');
        r.zId=Z.id;r.nId=N.id;
        r.ovlCall=doRender({c2Screen:'cmp',c2Stage:'lb',cmpIds:[String(Z.id)]}, wc);
        r.ovlTr=null;
        [].forEach.call(d.querySelectorAll('.c2-card table tr'),function(tr){
          var c=tr.children;if(c.length<2)return;
          if((c[0].textContent||'').trim()==='TRADES'&&r.ovlTr===null)r.ovlTr=(c[1].textContent||'').trim();});
        r.rbCall=doRender({cmpMode:'board',rbSample:'lb',rbRank:'net'}, wc, 'cmp');
        r.colIds=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');});
        function rowCells(lbl){var out2=null;
          [].forEach.call(d.querySelectorAll('tr'),function(tr){
            var c=tr.children;if(!c.length)return;
            if((c[0].textContent||'').trim()===lbl&&out2===null)out2=[].slice.call(c,1);});
          return out2||[];}
        function cellOf(lbl,id){var cells=rowCells(lbl),i=r.colIds.indexOf(String(id));return (i>=0&&cells[i])?cells[i]:null;}
        function best(td){return !!(td&&td.querySelector('b[style*="color:var(--green)"]'));}
        var zNet=cellOf('TOTAL',Z.id),nNet=cellOf('TOTAL',N.id),zDd=cellOf('DD',Z.id),nDd=cellOf('DD',N.id),zTr=cellOf('TRADES',Z.id);
        r.zNetTxt=zNet?(zNet.textContent||'').trim():null;
        var zt=zNet?zNet.querySelector('[title]'):null;r.zNetTitle=zt?zt.getAttribute('title'):null;
        r.zDdTxt=zDd?(zDd.textContent||'').trim():null;
        r.zTrTxt=zTr?(zTr.textContent||'').trim():null;
        r.nNetBest=best(nNet);r.zNetBest=best(zNet);r.nDdBest=best(nDd);r.zDdBest=best(zDd);
      })();

      // -- case r_trdSumAll3 (R-C1): the #306 crowned RAW candidate saves is_rng / wf_rng /
      //    lockbox but no FULL block. With all three stretches ticked its TRADES is the sum of
      //    the three, not the row's own count. ---------------------------------------------------
      __B(51)&&(function(){
        var CID=String(FIX.id);
        var cand=((FIX.selection&&FIX.selection.candidates)||[]).filter(function(c){return c&&c.crowned;})[0]||null;
        var wc="var F="+JSON.stringify(FIX)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"runHistory=[doc];window._runFull={};window._runFull['"+CID+"']=doc;window._runFullOrder=['"+CID+"'];window._runHydrating={};window._c2Open=new Set();"
          +"window._runCfg={};window._runCfg['"+CID+"']=doc;";
        var call=doRender({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['is','wf','lb'],resAxis:'pf',resXAxis:'wr'}, wc);
        var r=snap('r_trdSumAll3',call);
        r.hasFull=!!(cand&&cand.full);
        r.expect=cand?((+cand.is_rng.num_trades)+(+cand.wf_rng.num_trades)+(+cand.lockbox.num_trades)):null;
        var tip=null;
        [].slice.call(d.querySelectorAll('[data-repoint] title')).forEach(function(t){if(tip===null&&(t.textContent||'').indexOf('RAW CROWNED')>=0)tip=t.textContent;});
        r.tip=tip;
        var m=tip&&tip.match(/Trades ([0-9,]+)/);
        r.trades=m?parseInt(m[1].split(',').join(''),10):null;
      })();

      // -- case r_pfInfLeg (R-C2, tightened in repair round 3): the same row whose IN-SAMPLE stretch had
      //    NO LOSING TRADE, saved the way the engine really stores it - an infinite profit factor cannot be
      //    stored, json_safe writes null - with IN-SAMPLE + LOCKBOX ticked. The pooled PF is a number (that
      //    stretch adds its net as gross win and nothing as gross loss) and the point plots: (v1) the RAW
      //    block shape, losses 0 and no average loss; (v2) the GATE export shape, which saves no win or loss
      //    counts, only a zero drawdown. (v3) a null profit factor on a block that shows a loss (a drawdown)
      //    is NOT read as no-loss, so the point stays off the PF axis.
      __B(52)&&(function(){
        var CID=String(FIX.id);
        var cand=((FIX.selection&&FIX.selection.candidates)||[]).filter(function(c){return c&&c.crowned;})[0]||null;
        function wcMod(mod){return "var F="+JSON.stringify(FIX)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"(doc.selection.candidates||[]).forEach(function(c){if(c&&c.crowned&&c.is_rng){var b=c.is_rng;"+mod+"}});"
          +"runHistory=[doc];window._runFull={};window._runFull['"+CID+"']=doc;window._runFullOrder=['"+CID+"'];window._runHydrating={};window._c2Open=new Set();"
          +"window._runCfg={};window._runCfg['"+CID+"']=doc;";}
        var P={c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['is','lb'],resAxis:'pf',resXAxis:'wr'};
        function tipPf(){var tip=null;
          [].slice.call(d.querySelectorAll('[data-repoint] title')).forEach(function(t){if(tip===null&&(t.textContent||'').indexOf('RAW CROWNED')>=0)tip=t.textContent;});
          var m=tip&&tip.match(/PF ([0-9]+[.][0-9]+)/);return {plotted:!!tip,pf:(m?parseFloat(m[1]):null)};}
        var unc=[];
        var call=doRender(P, wcMod("b.profit_factor=null;b.losses=0;b.wins=b.num_trades;b.max_drawdown=0;b.avg_loss=null;"));
        unc=unc.concat(sink.uncaught.slice(0,5));
        var r=snap('r_pfInfLeg',call);
        var a=tipPf();r.plotted=a.plotted;r.pf=a.pf;
        r.call2=doRender(P, wcMod("b.profit_factor=null;delete b.losses;delete b.wins;delete b.avg_loss;b.max_drawdown=0;"));
        unc=unc.concat(sink.uncaught.slice(0,5));
        a=tipPf();r.plotted2=a.plotted;r.pf2=a.pf;
        r.call3=doRender(P, wcMod("b.profit_factor=null;delete b.losses;delete b.wins;delete b.avg_loss;b.max_drawdown=-500;"));
        unc=unc.concat(sink.uncaught.slice(0,5));
        a=tipPf();r.plotted3=a.plotted;r.pf3=a.pf;
        r.unc=unc;
        if(cand){var L=cand.lockbox,pf0=+L.profit_factor,tp=+L.total_pnl,gl=Math.abs(tp/(pf0-1)),gw=pf0*gl;
          r.isPnl=+cand.is_rng.total_pnl;r.expect=(gw+(+cand.is_rng.total_pnl))/gl;}
      })();

      // -- case r_champBooks (B2): Past Runs CHAMPIONS with two books, the WEAKER (lower
      //    pre-lockbox net over drawdown) listed first. A book scores NaN, so the old score sum
      //    tied them at 0 and kept whichever came first; the leaderboard rule keeps the stronger.
      __B(53)&&(function(){
        function bk(id,name,pnl,dd){var B=JSON.parse(JSON.stringify(FIX));B.id=String(id);B.strategy=name;B.starred=false;
          B.best_pnl_usd=pnl;B.best_dd_usd=dd;B.multiplier=1;
          B.book={name:name,legs:[{strategy:FIX.strategy,weight:1}],
            whole:{total_pnl:pnl,max_drawdown:dd},pre_lockbox:{total_pnl:pnl,max_drawdown:dd},
            lockbox:{total_pnl:10000,num_trades:100,win_rate:40,profit_factor:1.3,max_drawdown:5000},
            lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
          B.validate={verdict:'PASS',lockbox:{pnl:10000,pf:1.3,trades:100,pass:true},book:true};return B;}
        var WEAK=bk(740002,'BOOK: PROBE WEAK',100000,20000),STRONG=bk(740001,'BOOK: PROBE STRONG',600000,20000);
        var wc="var W="+JSON.stringify(WEAK)+";var S="+JSON.stringify(STRONG)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(W),f(S)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        var call=doRender({rfChamp:true}, wc, 'runs');
        var r=snap('r_champBooks',call);
        r.weakId=WEAK.id;r.strongId=STRONG.id;
        r.ids=[].map.call(d.querySelectorAll('tr.arow[data-run]'),function(x){return x.getAttribute('data-run');});
      })();

      // -- case r_pickStageDefault (B3, updated 2026-09-20 - owner moved the default to
      //    WALK-FORWARD, item 1): no STAGE saved yet - PICK RUNS hosted in COMPARE falls
      //    back to the tab's own default, WALK-FORWARD, like the LEADERBOARD and RUNBOARD. --
      __B(54)&&(function(){
        var call=doRender({c2Screen:'cmp',c2View:'runs',cmpIds:[String(FIX.id)]}, FIX_WIN);
        var r=snap('r_pickStageDefault',call);
        function lit(k){var b=d.querySelector('[data-cmpscope="'+k+'"]');
          return !!(b&&(b.getAttribute('style')||'').indexOf('text4) 55%')>=0);}
        r.lbLit=lit('lb');r.isLit=lit('all');r.wfLit=lit('wf');r.btns=d.querySelectorAll('[data-cmpscope]').length;
      })();
      // -- case r_zeroTrBlk (repair round): a stretch that TOOK NO TRADES. The engine still
      //    writes profit factor 0, win rate 0 and drawdown 0 on it, and EXPLORE read them as
      //    measured: PF 0.00, EV IN R -1.00, a $0 drawdown at the best end of a drawdown axis.
      //    A config row (the #306 crowned RAW candidate) and a run row, LOCKBOX ticked: the
      //    ratios and the drawdown dash with the reason, TRADES stays 0, the point leaves an
      //    EV R / drawdown axis, and IN-SAMPLE + LOCKBOX still pools to the in-sample figures.
      __B(55)&&(function(){
        var CID=String(FIX.id);
        var r=snap('r_zeroTrBlk','OK');
        r.unc=[];function rd(p,wc){var c=doRender(p,wc);r.unc=r.unc.concat(sink.uncaught.slice(0,5));return c;}
        var ZLB="c.lockbox.num_trades=0;c.lockbox.total_pnl=0;c.lockbox.profit_factor=0;c.lockbox.win_rate=0;"
          +"c.lockbox.max_drawdown=0;c.lockbox.sharpe=0;c.lockbox.sortino=0;c.lockbox.avg_loss=0;";
        var wcC="var F="+JSON.stringify(FIX)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"(doc.selection.candidates||[]).forEach(function(c){if(c&&c.crowned&&c.lockbox){"+ZLB+"}});"
          +"runHistory=[doc];window._runFull={};window._runFull['"+CID+"']=doc;window._runFullOrder=['"+CID+"'];window._runHydrating={};window._c2Open=new Set();"
          +"window._runCfg={};window._runCfg['"+CID+"']=doc;";
        function tipOf(key){var tip=null;[].slice.call(d.querySelectorAll('[data-repoint] title')).forEach(function(t){
          if(tip===null&&(t.textContent||'').indexOf(key)>=0)tip=t.textContent;});return tip;}
        function cellsOf(key){
          var hdr=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()-]/g,'').trim();});
          var tr=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return rowTx(t).indexOf(key)>=0;})[0];
          var o={found:!!tr};if(!tr)return o;
          ['DRAWDOWN','MAR','SHARPE','SORTINO','PF','WIN %','EV R','TRADES'].forEach(function(h){
            var i=hdr.indexOf(h),c=(i>=0)?tr.cells[i]:null,sp=c?c.querySelector('[title]'):null;
            o[h]=c?[(c.textContent||'').trim(),sp?sp.getAttribute('title'):null]:null;});
          return o;}
        function pfOf(tip){var m=tip&&tip.match(/PF ([0-9]+[.][0-9]+)/);return m?parseFloat(m[1]):null;}
        function trOf(tip){var m=tip&&tip.match(/Trades ([0-9,.]+)/);return m?parseFloat(m[1].split(',').join('')):null;}
        // config row, EV R over WIN %: nothing to place it with
        r.cA=rd({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['lb'],resAxis:'evr',resXAxis:'wr',c2Tbl:true,resCols:'all'}, wcC);
        r.cfgPts=d.querySelectorAll('[data-repoint]').length;
        r.cfgTipEvr=tipOf('RAW CROWNED');
        r.cfgCells=cellsOf('RAW crowned');
        // config row, money over $ per trade (review round 4): a stretch with no trades is neither plotted nor
        //   ranked on money either - the LEADERBOARD / RUNBOARD rule - and its RANK dash says why
        r.cB=rd({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['lb'],resAxis:'raw',resXAxis:'ppt',c2Tbl:true,resCols:'all'}, wcC);
        r.cfgTipMoney=tipOf('RAW CROWNED');r.cfgPtsMoney=d.querySelectorAll('[data-repoint]').length;
        (function(){var trs=[].slice.call(d.querySelectorAll('tr[data-rerow]'));
          r.cfgRankMoney=rowRank(trs.filter(function(t){return rowTx(t).indexOf('RAW crowned')>=0;})[0]);
          r.cfgRanked=trs.filter(function(t){return /^[0-9]+$/.test((rowRank(t)||[''])[0]);}).length;})();
        // IN-SAMPLE + LOCKBOX pools to exactly the in-sample PF and trade count
        r.cC=rd({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['is','lb'],resAxis:'pf',resXAxis:'wr'}, wcC);
        var tIsLb=tipOf('RAW CROWNED');r.pfIsLb=pfOf(tIsLb);r.trIsLb=trOf(tIsLb);
        r.cD=rd({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['is'],resAxis:'pf',resXAxis:'wr'}, wcC);
        var tIs=tipOf('RAW CROWNED');r.pfIs=pfOf(tIs);r.trIs=trOf(tIs);
        // run rows: a zero-trade lockbox beside a normal one, on a drawdown axis
        var Z=JSON.parse(JSON.stringify(FIX));Z.id=String(+FIX.id+750001);Z.strategy='ZZERO_TR_1_0.py';Z.starred=false;
        Z.validate.lockbox=Object.assign({},Z.validate.lockbox,{trades:0,pnl:0,dd:0,pf:0,win_rate:0,sharpe:0,sortino:0,avg_loss:0,avg_win:0});
        // (2026-09-28 staged, y1_explore_money: excluded from the new cold-lockbox read, or FIX's
        //   own inherited gate_validate.ungated_lockbox would un-zero this run's whole point)
        Z.validate.windows=Object.assign({},Z.validate.windows,{warm_days:300});
        var NN=JSON.parse(JSON.stringify(FIX));NN.id=String(+FIX.id+750002);NN.strategy='ZKAPPA_1_0.py';NN.starred=false;
        var wcR="var Z="+JSON.stringify(Z)+";var NN="+JSON.stringify(NN)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(Z),f(NN)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        r.cR=rd({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['lb'],resAxis:'raw',resXAxis:'dd',c2Tbl:true,resCols:'all'}, wcR);
        r.runTipZ=tipOf('#'+Z.id);r.runTipN=tipOf('#'+NN.id);
        r.runCellsZ=cellsOf('#'+Z.id);
        // (review round 4) the same two runs on money and on ROC over $ per trade (a whole-run measure, so only the
        //   vertical axis decides): the empty lockbox neither plots nor ranks; IN-SAMPLE + LOCKBOX still adds its $0
        function rankOf(key){return rowRank([].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return rowTx(t).indexOf(key)>=0;})[0]);}
        r.cR2=rd({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['lb'],resAxis:'raw',resXAxis:'ppt',c2Tbl:true,resCols:'all'}, wcR);
        r.moneyTipZ=tipOf('#'+Z.id);r.moneyTipN=tipOf('#'+NN.id);r.moneyRankZ=rankOf('#'+Z.id);r.moneyRankN=rankOf('#'+NN.id);
        r.cR3=rd({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['lb'],resAxis:'roc',resXAxis:'ppt',c2Tbl:true,resCols:'all'}, wcR);
        r.rocTipZ=tipOf('#'+Z.id);r.rocTipN=tipOf('#'+NN.id);r.rocRankZ=rankOf('#'+Z.id);
        r.cR4=rd({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['is','lb'],resAxis:'raw',resXAxis:'ppt'}, wcR);
        r.isLbTipZ=tipOf('#'+Z.id);
      })();
      // -- case r_rawNullStretch (repair round 3): the engine saves a RAW configuration's stretch as null,
      //    never as a zero block, when it took no trades there (validate.py), so the zero-trade rule never
      //    reached a live RAW row and TRADES fell through to the whole-window count (3,205 against an empty
      //    lockbox, with EV R 0.00R and R / YR 0.0R built on it). (a) lockbox null beside a lockbox curve
      //    with no trade on it: LOCKBOX ticked reads TRADES 0, PF / WIN % / EV R / R / YR dash, DRAWDOWN says
      //    it took no trades; IN-SAMPLE + LOCKBOX is exactly the in-sample PF and count. (b) lockbox null and
      //    no curve (never measured): TRADES dashes with its reason - never the whole-window count, never the
      //    run's - and TRADES / YR, EV R, R / YR dash with it. (c) GATE rows with no lockbox block: TRADES
      //    dashes, never the pre-lockbox count.
      __B(56)&&(function(){
        var CID=String(FIX.id);
        var cand=((FIX.selection&&FIX.selection.candidates)||[]).filter(function(c){return c&&c.crowned;})[0]||null;
        var r=snap('r_rawNullStretch','OK');
        r.unc=[];function rd(p,wc){var c=doRender(p,wc);r.unc=r.unc.concat(sink.uncaught.slice(0,5));return c;}
        function wcMod(mod){return "var F="+JSON.stringify(FIX)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +mod
          +"runHistory=[doc];window._runFull={};window._runFull['"+CID+"']=doc;window._runFullOrder=['"+CID+"'];window._runHydrating={};window._c2Open=new Set();"
          +"window._runCfg={};window._runCfg['"+CID+"']=doc;";}
        var ZERO="(doc.selection.candidates||[]).forEach(function(c){if(c&&c.crowned){var b=(c.equity&&c.equity.final!=null)?c.equity.final:0;c.lockbox=null;c.lb_equity={cum:[],t:[],final:b,base:b};}});";
        var UNK="(doc.selection.candidates||[]).forEach(function(c){if(c&&c.crowned){c.lockbox=null;delete c.lb_equity;}});";
        var NOGLB="var GVd=doc.gate_validate||doc.ml_gate;((GVd&&GVd.candidates)||[]).forEach(function(c){delete c.lockbox;});";
        var H=['FAMILY','DRAWDOWN','PF','WIN %','EV R','R / YR','TRADES','TRADES / YR'];
        function cellsTr(tr){
          var hdr=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()-]/g,'').trim();});
          var o={};H.forEach(function(h){var i=hdr.indexOf(h),c=(i>=0&&tr)?tr.cells[i]:null,sp=c?c.querySelector('[title]'):null;
            o[h]=c?[(c.textContent||'').trim(),sp?sp.getAttribute('title'):null]:null;});return o;}
        function rawRow(){return [].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return rowTx(t).indexOf('RAW crowned')>=0;})[0]||null;}
        function tipOf(key){var tip=null;[].slice.call(d.querySelectorAll('[data-repoint] title')).forEach(function(t){
          if(tip===null&&(t.textContent||'').indexOf(key)>=0)tip=t.textContent;});return tip;}
        function pfOf(tip){var m=tip&&tip.match(/PF ([0-9]+[.][0-9]+)/);return m?parseFloat(m[1]):null;}
        function trOf(tip){var m=tip&&tip.match(/Trades ([0-9,.]+)/);return m?parseFloat(m[1].split(',').join('')):null;}
        function P(segs,tbl){var o={c2Screen:'explore',resFail:'1',resLvl:'cfg',resCfgRun:[CID],resSegs:segs,resAxis:'pf',resXAxis:'wr'};
          if(tbl){o.c2Tbl=true;o.resCols='all';}return o;}
        r.wholeTrd=(cand&&cand.metrics&&cand.metrics.num_trades!=null)?+cand.metrics.num_trades:null;
        r.isTrd=(cand&&cand.is_rng)?+cand.is_rng.num_trades:null;
        // (a) the lockbox took no trades
        r.a1=rd(P(['lb'],true), wcMod(ZERO));var ra=rawRow();r.aFound=!!ra;r.aLb=cellsTr(ra);
        r.a2=rd(P(['is','lb']), wcMod(ZERO));var t2=tipOf('RAW CROWNED');r.aPfIsLb=pfOf(t2);r.aTrIsLb=trOf(t2);
        r.a3=rd(P(['is']), wcMod(ZERO));var t3=tipOf('RAW CROWNED');r.aPfIs=pfOf(t3);r.aTrIs=trOf(t3);
        // (b) the lockbox was never measured
        r.b1=rd(P(['lb'],true), wcMod(UNK));var rb=rawRow();r.bFound=!!rb;r.bLb=cellsTr(rb);
        r.b2=rd(P(['is','lb'],true), wcMod(UNK));rb=rawRow();r.bIsLb=cellsTr(rb);
        // (c) GATE rows with no lockbox block
        r.c1=rd(P(['lb'],true), wcMod(NOGLB));
        // the configuration type: its own span since FAMILY leads with the strategy name (2026-10-09), the whole cell before
        r.gates=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){var c=cellsTr(t),ty=t.querySelector('[data-retype]');return c.FAMILY&&((ty?(ty.textContent||'').trim():c.FAMILY[0])==='GATE'||/#[0-9]+ (AV[0-9]+ )?GATE /.test(rowTx(t)));})
          .map(function(t){return cellsTr(t).TRADES;});
      })();

      // -- case r_runZeroStretch (repair round 3): EXPLORE run rows saved the way the engine writes them.
      //    (Z) a lockbox that took no trades - profit factor 0, win rate 0, NO average win or loss - read as
      //    unknown grosses and blanked IN-SAMPLE, PF, WIN % and TRADES under a false 'folds overlap' reason;
      //    it must read exactly like the same run with its averages saved as 0 (Z0). (W) one walk-forward
      //    fold that took no trades (the cold-start fold) did the same. (NL) a fold whose every trade won
      //    saves its profit factor as null and must not blank them either. (B) IN-SAMPLE is read straight
      //    off the gate study's own measured slice (gate_validate.ungated_is), never derived from the fold
      //    rows or the run's own trade count - a run with no measured slice saved dashes it, with the true
      //    reason, and a fold-level quirk (a broken-even fold, P1) cannot leak into it.
      __B(57)&&(function(){
        var r=snap('r_runZeroStretch','OK');
        r.unc=[];function rd(p,wc){var c=doRender(p,wc);r.unc=r.unc.concat(sink.uncaught.slice(0,5));return c;}
        function cl(o){return JSON.parse(JSON.stringify(o));}
        function folds(x){return (x.top10_results||[]).filter(function(q){return q&&q.fold!=null;});}
        var Z=cl(FIX);Z.id=String(+FIX.id+760001);Z.strategy='ZZERO_TR_1_0.py';Z.starred=false;
        Z.validate.lockbox=Object.assign({},Z.validate.lockbox,{trades:0,pnl:0,dd:0,pf:0,win_rate:0,sharpe:null,sortino:null,avg_win:null,avg_loss:null,pass:false});
        (function(){var e=Z.validate.equity,li=Z.validate.lb_idx;for(var i=li+1;i<e.length;i++)e[i]=e[li];})();
        var Z0=cl(Z);Z0.id=String(+FIX.id+760002);Z0.strategy='ZZEROB_1_0.py';Z0.validate.lockbox.avg_win=0;Z0.validate.lockbox.avg_loss=0;
        var W=cl(FIX);W.id=String(+FIX.id+760003);W.strategy='ZFOLD0_1_0.py';W.starred=false;
        (function(){var z=folds(W)[0];W.validate.total_trades=W.validate.total_trades-z.oos_trades;
          z.oos_trades=0;z.oos_wins=0;z.oos_pnl=0;z.oos_win_rate=0;z.oos_pf=0;})();
        var NL=cl(FIX);NL.id=String(+FIX.id+760004);NL.strategy='ZFOLDWIN_1_0.py';NL.starred=false;
        (function(){var z=folds(NL).slice().sort(function(a,b){return a.oos_trades-b.oos_trades;})[0];
          z.oos_wins=z.oos_trades;z.oos_pf=null;z.oos_pnl=Math.abs(z.oos_pnl);z.oos_win_rate=100;})();
        var B=cl(FIX);B.id=String(+FIX.id+760005);B.strategy='ZOVERLAP_1_0.py';B.starred=false;
        delete B.gate_validate.ungated_is;
        // (review round 4) three more shapes the engine writes, each beside a control that differs only in a figure
        //   that can be split: (AL) a fold whose every trade lost - profit factor 0 - against PF 1e-7; (LL) a lockbox
        //   whose every trade lost - pf 0, no average win - against average win 0; (LW) a lockbox whose every trade
        //   won - pf null, no average loss - against average loss 0. (P1) a fold that broke exactly even (PF 1.00,
        //   net 0): its grosses truly cannot be split, so only PF and EV R dash, naming that fold.
        var AL=cl(FIX);AL.id=String(+FIX.id+760006);AL.strategy='ZALLLOSS_1_0.py';AL.starred=false;
        (function(){var z=folds(AL)[4];z.oos_wins=0;z.oos_pf=0;z.oos_pnl=-Math.abs(z.oos_pnl);z.oos_win_rate=0;})();
        var ALc=cl(AL);ALc.id=String(+FIX.id+760007);ALc.strategy='ZALLLOSSC_1_0.py';(function(){folds(ALc)[4].oos_pf=1e-7;})();
        var LL=cl(FIX);LL.id=String(+FIX.id+760008);LL.strategy='ZLBLOSS_1_0.py';LL.starred=false;
        LL.validate.lockbox=Object.assign({},LL.validate.lockbox,{trades:5,win_rate:0,avg_win:null,avg_loss:100,pf:0,pnl:-500,dd:500,pass:false});
        // (2026-09-28 staged, y1_explore_money: excluded from the new cold-lockbox read, so LL
        //   and its clone LLc keep reading PF 0.00 instead of FIX's inherited continuous slice)
        LL.validate.windows=Object.assign({},LL.validate.windows,{warm_days:300});
        var LLc=cl(LL);LLc.id=String(+FIX.id+760009);LLc.strategy='ZLBLOSSC_1_0.py';LLc.validate.lockbox.avg_win=0;
        var LW=cl(FIX);LW.id=String(+FIX.id+760010);LW.strategy='ZLBWIN_1_0.py';LW.starred=false;
        LW.validate.lockbox=Object.assign({},LW.validate.lockbox,{trades:5,win_rate:100,avg_win:100,avg_loss:null,pf:null,pnl:500,dd:0,pass:true});
        var LWc=cl(LW);LWc.id=String(+FIX.id+760011);LWc.strategy='ZLBWINC_1_0.py';LWc.validate.lockbox.avg_loss=0;
        var P1=cl(FIX);P1.id=String(+FIX.id+760012);P1.strategy='ZPFONE_1_0.py';P1.starred=false;
        (function(){var z=folds(P1)[1];z.oos_pnl=0;z.oos_pf=1.0;r.p1Fold=z.fold;})();
        var LIST=[Z,Z0,W,NL,B,AL,ALc,LL,LLc,LW,LWc,P1];
        r.nFolds=folds(FIX).length;
        var wc="var LST="+JSON.stringify(LIST)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=LST.map(f);window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        var H=['IN-SAMPLE','PF','WIN %','TRADES','EV R'];
        function grab(){var hdr=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()-]/g,'').trim();});
          var o={};LIST.forEach(function(x){
            var tr=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return (t.textContent||'').indexOf('#'+x.id)>=0;})[0];
            if(!tr){o[x.strategy]=null;return;}
            var c={};H.forEach(function(h){var i=hdr.indexOf(h),td=(i>=0)?tr.cells[i]:null,sp=td?td.querySelector('[title]'):null;
              c[h]=td?[(td.textContent||'').trim(),sp?sp.getAttribute('title'):null]:null;});
            o[x.strategy]=c;});
          return o;}
        function P(segs){return {c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:segs,resAxis:'pf',resXAxis:'wr',c2Tbl:true,resCols:'all'};}
        r.cIs=rd(P(['is']),wc);r.is=grab();
        r.cWf=rd(P(['wf']),wc);r.wf=grab();
        r.cPre=rd(P(['is','wf']),wc);r.pre=grab();
        r.cLb=rd(P(['lb']),wc);r.lb=grab();
      })();

      // ── case e1_colorder: item 14 (owner: "move this junk to the end of the row, move
      //    the important stuff like the kpis up front. thats what i want to see first
      //    off"). RANK / FAMILY / RUN lead every EXPLORE table, CONFIG (the long name +
      //    badges) is last, in both the KEY and ALL column modes, and every row still
      //    carries exactly one cell per heading (no cell shifted under the wrong column).
      __B(58)&&(function(){
        function readTbl(){
          var tr=d.querySelector('tr[data-rerow]');
          var tb=tr?tr.closest('table'):null;
          var hdr=tb?[].map.call(tb.querySelectorAll('tr th'),function(x){return (x.textContent||'').trim();}):[];
          var rows=tb?[].slice.call(tb.querySelectorAll('tr[data-rerow]')):[];
          var bad=rows.filter(function(x){return x.cells.length!==hdr.length;}).length;
          return {hdr:hdr,rowN:rows.length,bad:bad,
            gone:hdr.filter(function(h){return h==='RANK'||h==='CONFIG'||h==='READ';}).length,named:rows.filter(function(x){return rowName(x).length>1;}).length};
        }
        var callKey=doRender({c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',c2Tbl:true}, EMPTY_WIN);
        var r=snap('e1_colorder', callKey);
        var key=readTbl();
        r.keyHdr=key.hdr.slice(0,3);r.keyHdrLast=key.hdr[key.hdr.length-1];
        r.keyBad=key.bad;r.keyRows=key.rowN;r.keyGone=key.gone;r.keyNamed=key.named;r.keyN=key.hdr.length;
        var callAll=doRender({c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',c2Tbl:true,resCols:'all'}, EMPTY_WIN);
        r.allCall=callAll;
        var all=readTbl();
        r.allHdr=all.hdr.slice(0,3);r.allHdrLast=all.hdr[all.hdr.length-1];
        r.allBad=all.bad;r.allRows=all.rowN;r.allGone=all.gone;r.allNamed=all.named;r.allN=all.hdr.length;
      })();

      // ── case e1_scroll: item 15(a) (owner: "the table keeps snapping me back to the
      //    upper left"). A table's own scroll box keeps its scrollLeft / scrollTop across
      //    a re-render triggered by an UNRELATED pref (the vertical axis, same LEVEL /
      //    SHOW / strategy pick), and resets to the top-left once LEVEL genuinely changes
      //    the table set -- read straight off the real embedded research board, ALL
      //    columns so the table is wide enough to actually need a horizontal scrollbar.
      __B(59)&&(function(){
        function scrollSet(){
          var raw=w.eval("(function(){try{"
            +"var sc=document.querySelector('[data-rescroll]');if(!sc)return JSON.stringify({found:false});"
            +"sc.scrollLeft=37;sc.scrollTop=41;sc.dispatchEvent(new Event('scroll'));"
            +"return JSON.stringify({found:true,l:sc.scrollLeft,t:sc.scrollTop});"
            +"}catch(e){return JSON.stringify({err:String(e&&e.stack?e.stack:e)});}})()");
          try{return JSON.parse(raw);}catch(e){return {err:'parse:'+String(e)};}
        }
        function scrollRead(){
          var raw=w.eval("(function(){"
            +"var sc=document.querySelector('[data-rescroll]');"
            +"return sc?JSON.stringify({found:true,l:sc.scrollLeft,t:sc.scrollTop}):JSON.stringify({found:false});"
            +"})()");
          try{return JSON.parse(raw);}catch(e){return {err:'parse:'+String(e)};}
        }
        var call=doRender({c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',c2Tbl:true,resCols:'all'}, EMPTY_WIN);
        var r=snap('e1_scroll', call);
        var s0=scrollSet();
        r.foundBox=!!s0.found;r.setLeft=s0.l;r.setTop=s0.t;
        // unrelated pref change (vertical axis): same LEVEL / SHOW / strategy pick, so this
        //   is the SAME set of tables and must keep the scroll position.
        var call2=doRender({c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',c2Tbl:true,resCols:'all',resAxis:'so'}, EMPTY_WIN);
        r.call2=call2;
        var s1=scrollRead();
        r.afterAxisLeft=s1.l;r.afterAxisTop=s1.t;
        // LEVEL actually changes: a genuinely different set of tables, so this must NOT
        //   carry the old position forward -- a fresh table still opens top-left.
        // the page sends a box it kept back to the top one frame after the draw (board 416): collect the frames, run them, then read
        var raf0=w.requestAnimationFrame,fr=[];w.requestAnimationFrame=function(f){fr.push(f);return 0;};
        var call3;try{call3=doRender({c2Screen:'explore',resLvl:'all',resFilt:'{"fam":["ORB"]}',c2Tbl:true,resCols:'all'}, EMPTY_WIN);
          for(var k=0;k<4&&fr.length;k++){var now=fr;fr=[];d.documentElement.classList.remove('rx-fit0');now.forEach(function(f){try{f(0);}catch(e){}});}
        }finally{w.requestAnimationFrame=raf0;}
        r.call3=call3;
        var s2=scrollRead();
        r.afterLevelLeft=s2.l;r.afterLevelTop=s2.t;
      })();

      // ── case e1_split: item 15(b) (owner: "cant see the scroll to the right slider bc i
      //    have to scroll the entire page down"). In the SPLIT (side-by-side) layout the
      //    tables column is bounded to the viewport height so both of a table's own
      //    scrollbars stay on screen, and its header stays position:sticky. Every ORB
      //    study tile is forced open at once (BY STUDY, not the single pooled table) so the
      //    unbounded height this guards against is actually reached.
      __B(60)&&(function(){
        doRender({c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',resView:'study',c2Tbl:true}, EMPTY_WIN);
        var openKeys=[].map.call(d.querySelectorAll('[data-restoggle]'),function(x){
          return decodeURIComponent(x.getAttribute('data-restoggle')||'');}).filter(Boolean);
        var call=doRender({c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',resView:'study',
                           c2Tbl:true,resCols:'all',resSplit:'side',resOpen:openKeys}, EMPTY_WIN);
        var r=snap('e1_split', call);
        r.openTiles=openKeys.length;
        var raw=w.eval("(function(){try{"
          +"var sl=document.querySelector('[data-resplitl]');if(!sl)return JSON.stringify({found:false});"
          +"var rect=sl.getBoundingClientRect();"
          +"var th=document.querySelector('[data-rescroll] thead th');"
          +"var pos=th?getComputedStyle(th).position:null;"
          +"return JSON.stringify({found:true,height:Math.round(rect.height),maxHeightStyle:sl.style.maxHeight,"
          +"innerHeight:window.innerHeight,overflow:getComputedStyle(sl).overflow,thPos:pos});"
          +"}catch(e){return JSON.stringify({err:String(e&&e.stack?e.stack:e)});}})()");
        var res={};try{res=JSON.parse(raw);}catch(e){res={err:'parse:'+String(e)};}
        r.found=res.found;r.height=res.height;r.maxHeightStyle=res.maxHeightStyle;
        r.innerHeight=res.innerHeight;r.overflow=res.overflow;r.thPos=res.thPos;
        // (E1b) the bounded column is a scroller now, so it must keep its own scrollTop across an
        //   unrelated re-render (the vertical axis) like the table boxes inside it do.
        var raw2=w.eval("(function(){try{var sl=document.querySelector('[data-resplitl]');if(!sl)return JSON.stringify({found:false});"
          +"sl.scrollTop=120;sl.dispatchEvent(new Event('scroll'));return JSON.stringify({found:true,t:sl.scrollTop,room:sl.scrollHeight-sl.clientHeight});"
          +"}catch(e){return JSON.stringify({err:String(e&&e.stack?e.stack:e)});}})()");
        var s2={};try{s2=JSON.parse(raw2);}catch(e){s2={err:'parse:'+String(e)};}
        r.colSetTop=s2.t;r.colRoom=s2.room;
        r.call2=doRender({c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',resView:'study',
                           c2Tbl:true,resCols:'all',resSplit:'side',resOpen:openKeys,resAxis:'so'}, EMPTY_WIN);
        r.colAfterAxisTop=w.eval("(function(){var sl=document.querySelector('[data-resplitl]');return sl?sl.scrollTop:null;})()");
      })();

      // ── case e1_sticky (E1b): items 14/15 - the identifying columns really stay put. The table
      //    is scrolled 300px right and 200px down inside its own box; the RANK / FAMILY / RUN body
      //    cells must sit exactly under their headers at the left edge with an opaque fill (so the
      //    KPI cells scrolling beneath cannot show through), the first KPI cell must have moved
      //    under them, and EVERY heading - the sortable RUN / MAR .. TRADES / YR ones included -
      //    must still be at the top of the box.
      __B(61)&&(function(){
        var call=doRender({c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',c2Tbl:true,resCols:'all'}, EMPTY_WIN);
        var r=snap('e1_sticky', call);
        var raw=w.eval("(function(){try{"
          +"var sc=document.querySelector('[data-rescroll]');if(!sc)return JSON.stringify({found:false});"
          +"var tb=sc.querySelector('table'),tr=tb?tb.querySelector('tr[data-rerow]'):null;if(!tr)return JSON.stringify({found:false});"
          +"var ths=[].slice.call(tb.querySelectorAll('thead th'));"
          +"sc.scrollLeft=300;sc.scrollTop=200;"
          +"var s=sc.getBoundingClientRect();"
          +"var at=function(el){var q=el.getBoundingClientRect();return [Math.round(q.left-s.left),Math.round(q.top-s.top)];};"
          +"var o={found:true,sx:sc.scrollLeft,sy:sc.scrollTop,cellL:[],headL:[],cellPos:[],cellBg:[],headBg:[]};"
          +"for(var i=0;i<2;i++){o.cellL.push(at(tr.cells[i])[0]);o.headL.push(at(ths[i])[0]);"
          +"o.cellPos.push(getComputedStyle(tr.cells[i]).position);o.cellBg.push(getComputedStyle(tr.cells[i]).backgroundColor);"
          +"o.headBg.push(getComputedStyle(ths[i]).backgroundColor);}"
          +"o.kpiL=at(tr.cells[2])[0];"
          +"o.hdrTops=ths.map(function(x){return at(x)[1];});"
          +"o.offTop=ths.filter(function(x){var t=at(x)[1];return t<0||t>2;}).map(function(x){return (x.textContent||'').trim();});"
          +"return JSON.stringify(o);}catch(e){return JSON.stringify({err:String(e&&e.stack?e.stack:e)});}})()");
        var res={};try{res=JSON.parse(raw);}catch(e){res={err:'parse:'+String(e)};}
        r.res=res;
      })();
      // -- case e2_causes: item 12 - LEVEL ALL, SHOW RUNS, ORB strategy, WF stage.
      //    Part A: a synthetic FAIL run sits beside the REAL embedded ORB write-ups
      //    (LEVEL ALL reads the real registry too), so the note under the chart has
      //    to say why BOTH kinds of row are off screen: SHOW FAILED hiding the
      //    run, older-run write-ups it cannot place, and write-ups recording no
      //    walk-forward money at all. Clicking the note's own SHOW FAILED ON must
      //    plot the run, reading back the PF and ROC it actually saved. Part B:
      //    three fully controlled runs (LEVEL = AUTO VAL, so no registry rows at
      //    all) miss Sortino on purpose; the note must offer EV R with an honest
      //    count, and switching the axis to EV R must plot exactly that many.
      __B(62)&&(function(){
        function mkRun(id,verdict){
          return "{id:"+id+",strategy:'ORB_3_6_1_0.py',starred:false,multiplier:20,date_from:'2010-06-07',date_to:'2026-08-01',"
            +"top10_results:[{fold:1,oos_pnl:15000,oos_trades:200,oos_pf:1.35,oos_wins:80}],"
            +"validate:{verdict:'"+verdict+"',total_trades:2100,total_win_rate:38,total_avg_win:900,total_avg_loss:-300,total_dd:31000,"
            +"windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-29','2026-06-29']}}}";}
        function findNote(){
          var cands=[].filter.call(d.querySelectorAll('div'),function(x){
            return x.querySelector('b')&&/not on this chart/.test(x.textContent||'');});
          cands.sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;});
          return cands[0]||null;}

        // part A -----------------------------------------------------------
        var wcA="runHistory=[];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();"
          +"runHistory=["+mkRun(990325,'FAIL')+"];";
        var callA=doRender({c2Screen:'explore',resLvl:'all',resShow:'runs',resFilt:{fam:['ORB']},resSegs:['wf'],resAxis:'pf',resXAxis:'roc',c2Tbl:true}, wcA);
        var r=snap('e2_causes', callA);
        r.myPointBefore=!!d.querySelector('[data-repoint="runs:990325"]');
        var note=findNote();
        r.noteText=note?note.textContent:null;
        r.causeA=w.eval('window._reCause');
        // off, a failed run is off the chart and the table alike and counted for the line under the table (owner 12-29); on, it is drawn
        r.failHeld=+w.eval('window._reFailHeld||0');r.shownOff=+w.eval('window._reShownN');
        r.callOn=doRender({c2Screen:'explore',resLvl:'all',resShow:'runs',resFilt:{fam:['ORB']},resSegs:['wf'],resAxis:'pf',resXAxis:'roc',c2Tbl:true,resFail:'1'}, wcA);
        r.shownOn=+w.eval('window._reShownN');
        r.myPointAfter=!!d.querySelector('[data-repoint="runs:990325"]');
        var tr=d.querySelector('tr[data-rerow="runs:990325"]');
        if(tr){
          var hdr=[].map.call(tr.closest('table').querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$]/g,'').trim();});
          var iPf=hdr.indexOf('PF'),iRoc=-1;hdr.forEach(function(h,i){if(h.indexOf('ROC')===0&&iRoc<0)iRoc=i;});
          r.myPf=(tr.cells[iPf]||{}).textContent;
          r.myRoc=(tr.cells[iRoc]||{}).textContent;}

        // part B -----------------------------------------------------------
        var wcB="runHistory=[];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();"
          +"runHistory=["+mkRun(990401,'PASS')+","+mkRun(990402,'PASS')+","+mkRun(990403,'PASS')+"];";
        var callB1=doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resFilt:{fam:['ORB']},resSegs:['wf'],resAxis:'so',resXAxis:'roc',c2Tbl:true}, wcB);
        // (E2b) ||{} - on a build without item 12 there is no tally; the case must FAIL on its
        //   assertions, not throw and turn the whole probe INCONCLUSIVE (the E2 original did).
        var causeB1=w.eval('window._reCause')||{};
        r.callB1=callB1;r.causeB1=causeB1;
        r.evrOffer=(causeB1.measAltY||[]).filter(function(x){return x.m==='evr';})[0]||null;
        var callB2=doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resFilt:{fam:['ORB']},resSegs:['wf'],resAxis:'evr',resXAxis:'roc',c2Tbl:true}, wcB);
        var causeB2=w.eval('window._reCause')||{};
        r.callB2=callB2;r.plottedAfterSwitch=causeB2.plotted;
      })();

      // -- case e2_wryears: item 13 - a real write-up (registry) row that records
      //    IS + LOCKBOX but no WALK-FORWARD (row 1185, study orb6evr), citing a run
      //    that is NOT loaded here, so its own recorded window is the only one it
      //    has. LOCKBOX ticked alone must dash ROC % / YR with the new reason
      //    instead of dividing the lockbox money by the whole sixteen-year window;
      //    ticking every stretch it records must still show a number.
      __B(63)&&(function(){
        var wc="runHistory=[];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        function rocFor(segs){
          var call=doRender({c2Screen:'explore',resLvl:'all',resShow:'runs',resFilt:{fam:['ORB']},resSegs:segs,c2Tbl:true}, wc);
          var tr=d.querySelector('tr[data-rerow="orb6evr:1185"]');
          if(!tr)return {call:call,found:false};
          var hdr=[].map.call(tr.closest('table').querySelectorAll('tr th'),function(x){return (x.textContent||'').trim();});
          var iRoc=-1;hdr.forEach(function(h,i){if(h.indexOf('ROC')===0&&iRoc<0)iRoc=i;});
          var cell=tr.cells[iRoc],span=cell?cell.querySelector('span'):null;
          return {call:call,found:true,text:cell?(cell.textContent||'').trim():null,title:span?(span.getAttribute('title')||''):null};}
        var lbOnly=rocFor(['lb']);
        var allTicked=rocFor(['is','wf','lb']);
        var r=snap('e2_wryears',(lbOnly.call==='OK'&&allTicked.call==='OK')?'OK':('ERR '+lbOnly.call+' / '+allTicked.call));
        r.lbOnly=lbOnly;r.allTicked=allTicked;
      })();

      // -- case e2_zerocause (E2b): the review round's no-trades rule meets item 12. Two copies of
      //    the fixture run, one whose LOCKBOX took no trades (the engine's zero block). LOCKBOX
      //    ticked, EV R up, DRAWDOWN across: the empty run leaves the chart. The note must count it
      //    as its own cause - "took no trades in the lockbox" - not as a row that "records no EV R",
      //    and must not offer a switch for it. IN-SAMPLE ticked (it traded there): no such cause.
      __B(64)&&(function(){
        var Z=JSON.parse(JSON.stringify(FIX));Z.id=String(+FIX.id+770001);Z.strategy='ZZERO_TR_1_0.py';Z.starred=false;
        Z.validate.lockbox=Object.assign({},Z.validate.lockbox,{trades:0,pnl:0,dd:0,pf:0,win_rate:0,sharpe:0,sortino:0,avg_loss:0,avg_win:0});
        // (2026-09-28 staged, y1_explore_money: excluded from the new cold-lockbox read, or FIX's
        //   own inherited gate_validate.ungated_lockbox would un-zero this run's whole point)
        Z.validate.windows=Object.assign({},Z.validate.windows,{warm_days:300});
        var NN=JSON.parse(JSON.stringify(FIX));NN.id=String(+FIX.id+770002);NN.strategy='ZKAPPA_1_0.py';NN.starred=false;
        var wc="var Z="+JSON.stringify(Z)+";var NN="+JSON.stringify(NN)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(Z),f(NN)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        function findNote(){
          var cands=[].filter.call(d.querySelectorAll('div'),function(x){
            return x.querySelector('b')&&/not on this chart/.test(x.textContent||'');});
          cands.sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;});
          return cands[0]||null;}
        var call=doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['lb'],resAxis:'evr',resXAxis:'dd',resFail:'1',c2Tbl:true}, wc);
        var r=snap('e2_zerocause', call);
        r.cause=w.eval('window._reCause');
        var note=findNote();
        r.noteText=note?note.textContent:null;
        r.noteBtns=note?note.querySelectorAll('[data-resstagealt],[data-resaxis],[data-resxaxis],[data-reshow],[data-resloadall]').length:null;
        r.zPt=!!d.querySelector('[data-repoint$=":'+Z.id+'"]');
        r.nPt=!!d.querySelector('[data-repoint$=":'+NN.id+'"]');
        r.callIs=doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['is'],resAxis:'evr',resXAxis:'dd',resFail:'1',c2Tbl:true}, wc);
        r.causeIs=w.eval('window._reCause');
      })();
      // ---- REPAIR ROUND 4 (patch_R4.py) ------------------------------------------------------
      function r4Note(){
        var cands=[].filter.call(d.querySelectorAll('div'),function(x){
          return x.querySelector('b')&&/not on this chart/.test(x.textContent||'')&&!x.querySelector('svg');});
        cands.sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;});
        return cands[0]||null;}
      function r4Win(runs){return "runHistory="+JSON.stringify(runs)+";window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";}
      function r4Row(key){var tr=d.querySelector('tr[data-rerow="'+key+'"]');if(!tr)return null;
        var hs=[].map.call(tr.closest('table').querySelectorAll('thead th'),function(x){return (x.textContent||'').replace(/[^A-Z0-9 /%$]/g,'').trim();});
        var o={};for(var i=0;i<tr.cells.length;i++){var c=tr.cells[i],sp=c.querySelector('span[title]');
          o[hs[i]]={t:(c.textContent||'').trim(),tip:sp?(sp.getAttribute('title')||''):''};}
        return o;}
      function r4Pts(){return d.querySelectorAll('[data-repoint]').length;}

      // -- case r4_wrwhole: a write-up's trade count is whole-row, so TRADES / YR and R / YR must divide it by
      //    the row's whole window on every tick even when its cited run is loaded (it read 2,609 and 420R on
      //    LOCKBOX). Money per year keeps the run's LOCKBOX dates; IN-SAMPLE is never dated off the run.
      __B(65)&&(function(){
        var R234={id:234,strategy:'ORB_3_6_1_0.py',starred:false,multiplier:20,instrument:'NQ',date_from:'2010-06-07',date_to:'2026-08-13',timestamp:'2026-08-14T00:00:00Z',
          validate:{verdict:'PASS',total_trades:2607,total_win_rate:47.5,total_avg_win:900,total_avg_loss:-300,total_dd:1400,
            windows:{optimize:['2010-06-07','2025-08-13'],wf_split:'2016-10-12',lockbox:['2025-08-13','2026-08-13']},
            lockbox:{pnl:4400,trades:160,pf:1.3,win_rate:47,dd:600,pass:true}}};
        function read(segs,win,show){
          var call=doRender({c2Screen:'explore',resLvl:'all',resShow:show,resFilt:'{"fam":["ORB"]}',resSegs:segs,resAxis:'rpy',resXAxis:'pf',resFail:'1',resCols:'all',c2Tbl:true},win);
          var o=r4Row('orbmoney:1741')||{};
          var p=d.querySelector('[data-repoint="orbmoney:1741"] title');
          var mm=p?String(p.textContent).match(new RegExp('R / YR (-?[0-9.]+)')):null;
          return {call:call,found:!!o['TRADES'],trd:(o['TRADES']||{}).t,tpy:(o['TRADES / YR']||{}).t,tpyTip:(o['TRADES / YR']||{}).tip,
            rpy:(o['R / YR']||{}).t,roc:(o['ROC % / YR']||{}).t,rocTip:(o['ROC % / YR']||{}).tip,axis:mm?mm[1]:null};}
        var lbL=read(['lb'],r4Win([R234]),'configs');
        var allL=read(['is','wf','lb'],r4Win([R234]),'configs');
        var isL=read(['is'],r4Win([R234]),'configs');
        var lbN=read(['lb'],EMPTY_WIN,'runs');
        var ok=[lbL,allL,isL,lbN].every(function(x){return x.call==='OK';});
        var r=snap('r4_wrwhole',ok?'OK':('ERR '+[lbL.call,allL.call,isL.call,lbN.call].join(' / ')));
        r.lbL=lbL;r.allL=allL;r.isL=isL;r.lbN=lbN;
      })();

      // -- case r4_wfpool: the LEADERBOARD WF stage pools folds the way EXPLORE's run rows do. An all-loss fold
      //    (saved PF 0) used to be dropped from the pool (PF 2.00 against EXPLORE's 1.54); a fold that broke
      //    exactly even leaves the pooled PF unknown.
      __B(66)&&(function(){
        function mk(id,folds){return {id:id,strategy:'NQDIP_1_0.py',starred:true,multiplier:20,instrument:'NQ',timeframe:'5m',date_from:'2010-06-07',date_to:'2026-06-29',timestamp:'2026-08-14T00:00:00Z',
          best_pnl_usd:40000,best_dd_usd:8000,best_pf:1.6,best_trades:60,best_win_rate:50,top10_results:folds,
          validate:{verdict:'PASS',total_trades:100,total_win_rate:48,total_avg_win:60,total_avg_loss:-40,total_dd:300,equity:[0,100,200,300,400,500,600,700,800,900,1000],lb_idx:8,
            windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-29','2026-06-29']},lockbox:{pnl:200,trades:10,pf:1.5,win_rate:50,dd:100,pass:true}}};}
        var A=mk(990500,[{fold:1,oos_pnl:500,oos_trades:20,oos_pf:2.0,oos_wins:10},{fold:2,oos_pnl:-150,oos_trades:3,oos_pf:0,oos_wins:0}]);
        var B=mk(990501,[{fold:1,oos_pnl:500,oos_trades:20,oos_pf:2.0,oos_wins:10},{fold:2,oos_pnl:0,oos_trades:4,oos_pf:1.0,oos_wins:2}]);
        function big(){return [].map.call(d.querySelectorAll('.c2-big,.c2-row:not(.c2-hd) .c2-k.rk'),function(x){return (x.textContent||'').trim();});}
        var calls=[],res={};
        calls.push(doRender({c2Screen:'lead',c2Stage:'wf',c2Rank:'pf'},r4Win([A])));res.leadPfA=big();
        calls.push(doRender({c2Screen:'lead',c2Stage:'wf',c2Rank:'rpy'},r4Win([A])));res.leadRpyA=big();
        calls.push(doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['wf'],resAxis:'evr',resXAxis:'pf',resCols:'all',c2Tbl:true},r4Win([A])));
        var o=r4Row('runs:990500')||{};res.expPf=(o['PF']||{}).t;res.expRpy=(o['R / YR']||{}).t;
        calls.push(doRender({c2Screen:'lead',c2Stage:'wf',c2Rank:'pf'},r4Win([B])));res.leadPfB=big();
        var r=snap('r4_wfpool',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        Object.keys(res).forEach(function(k){r[k]=res[k];});
      })();

      // -- case r4_failnote: hidden failures are counted under SHOW FAILED only when they would be drawn.
      __B(67)&&(function(){
        function mkRun(id,verdict){
          return {id:id,strategy:'ORB_3_6_1_0.py',starred:false,multiplier:20,date_from:'2010-06-07',date_to:'2026-08-01',
            top10_results:[{fold:1,oos_pnl:15000,oos_trades:200,oos_pf:1.35,oos_wins:80}],
            validate:{verdict:verdict,total_trades:2100,total_win_rate:38,total_avg_win:900,total_avg_loss:-300,total_dd:31000,
              windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-29','2026-06-29']}}};}
        var calls=[],res={};
        // (i) the default board with failures hidden: 611 hidden failures used to raise the note on their own
        calls.push(doRender({c2Screen:'explore',resLvl:'all',resAxis:'raw',resXAxis:'dd'},EMPTY_WIN));
        var n=r4Note(),C=w.eval('window._reCause')||{};
        res.defNote=n?n.textContent.slice(0,240):null;res.defFail=C.fail;res.defHeld=+w.eval('window._reFailHeld||0');
        // (ii) a failed run with no walk-forward Sortino, Sortino up: the switch would place nothing
        // (deferred round, D14) LOAD ALL is only offered while the loaded list is capped, so this one-run list stands for a capped one
        var WR=r4Win([mkRun(990325,'FAIL')])+"runsLimit=1;";
        calls.push(doRender({c2Screen:'explore',resLvl:'all',resShow:'runs',resFilt:{fam:['ORB']},resSegs:['wf'],resAxis:'so',resXAxis:'roc',c2Tbl:true},WR));
        n=r4Note();C=w.eval('window._reCause')||{};
        res.soNote=n?n.textContent.slice(0,300):null;res.soFailBtn=n?!!n.querySelector('[data-resfail]'):null;
        calls.push(doRender({c2Screen:'explore',resLvl:'all',resShow:'runs',resFilt:{fam:['ORB']},resSegs:['wf'],resAxis:'so',resXAxis:'roc',c2Tbl:true,resFail:'1'},WR));
        res.soOlder=(w.eval('window._reCause')||{}).older;
        // (iii) the same board on PF: the failed run places, so the button carries the count and draws exactly that many
        calls.push(doRender({c2Screen:'explore',resLvl:'all',resShow:'runs',resFilt:{fam:['ORB']},resSegs:['wf'],resAxis:'pf',resXAxis:'roc',c2Tbl:true},WR));
        // off, the failed run is off the board and counted (owner 12-29); on, exactly the counted rows come back and this one places
        res.pfPlotted=r4Pts();res.pfHeld=+w.eval('window._reFailHeld||0');res.pfShown=+w.eval('window._reShownN');
        calls.push(doRender({c2Screen:'explore',resLvl:'all',resShow:'runs',resFilt:{fam:['ORB']},resSegs:['wf'],resAxis:'pf',resXAxis:'roc',c2Tbl:true,resFail:'1'},WR));
        n=r4Note();C=w.eval('window._reCause')||{};var lb=n?n.querySelector('[data-resloadall]'):null;
        res.pfOlder=C.older;res.loadTip=lb?(lb.getAttribute('title')||''):null;
        res.pfPlottedAfter=r4Pts();res.pfShownOn=+w.eval('window._reShownN');
        w.eval('runsLimit=75');
        var r=snap('r4_failnote',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        Object.keys(res).forEach(function(k){r[k]=res[k];});
      })();

      // -- case r4_relnote: CHAMPION skips are their own cause and every row the chart pass read is counted.
      __B(68)&&(function(){
        var call=doRender({c2Screen:'explore',resLvl:'all',resRel:'crown',resFail:'1',resAxis:'evr',resXAxis:'so'},EMPTY_WIN);
        var C=w.eval('window._reCause')||{},n=r4Note();
        var r=snap('r4_relnote',call);
        r.rel=C.rel;r.shownN=w.eval('window._reShownN');
        r.sum=(C.plotted||0)+(C.fail||0)+(C.older||0)+(C.gone||0)+(C.zero||0)+(C.rel||0)+(C.missBoth||0)+(C.missX||0)+(C.missY||0)+(C.missGN||0);
        r.head=(n&&n.querySelector('b'))?n.querySelector('b').textContent:null;
      })();

      // -- case r4_offers: SWEEPS, LOCKBOX, MAR up, DRAWDOWN across (394 plotted). 'IS 225' used to be offered for
      //    a switch that left 225 points in all. Every offer now names the total after the click and beats now.
      __B(69)&&(function(){
        var P={c2Screen:'explore',resLvl:'sweep',resSegs:['lb'],resAxis:'ratio',resXAxis:'dd'};
        var calls=[doRender(P,EMPTY_WIN)];
        var C=w.eval('window._reCause')||{},now=r4Pts(),offers=[];
        (C.segAlt||[]).forEach(function(a){offers.push({lbl:'tick '+a.seg.join('+'),set:{resSegs:a.seg},n:a.n});});
        (C.measAltY||[]).forEach(function(a){offers.push({lbl:'up '+a.m,set:{resAxis:a.m},n:a.n});});
        (C.measAltX||[]).forEach(function(a){offers.push({lbl:'across '+a.m,set:{resXAxis:a.m},n:a.n});});
        offers.slice(0,3).forEach(function(o){var p=JSON.parse(JSON.stringify(P));Object.keys(o.set).forEach(function(k){p[k]=o.set[k];});
          calls.push(doRender(p,EMPTY_WIN));o.after=r4Pts();});
        var r=snap('r4_offers',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        r.now=now;r.plotted=C.plotted;r.offers=offers.map(function(o){return {lbl:o.lbl,n:o.n,after:(o.after==null?null:o.after)};});
      })();

      // -- case r4_tpydash: a whole-row count over a whole-row window is not dashed by a partial stretch tick.
      __B(70)&&(function(){
        function cnt(segs){
          var call=doRender({c2Screen:'explore',resLvl:'sweep',resFail:'1',resView:'one',resSegs:segs,resCols:'all',c2Tbl:true},EMPTY_WIN);
          var tb=d.querySelector('[data-rescroll] table');if(!tb)return {call:call,found:false};
          var hdr=[].map.call(tb.querySelectorAll('thead th'),function(x){return (x.textContent||'').trim();});
          var iT=-1;hdr.forEach(function(h,i){if(iT<0&&h.indexOf('TRADES / YR')===0)iT=i;});
          var num=0,dash=0,by={};
          [].forEach.call(tb.querySelectorAll('tr[data-rerow]'),function(tr){var c=tr.cells[iT],t=c?(c.textContent||'').trim():'',no=t==='\u2014'||!t,q=c&&c.querySelector('[title]');
            if(no)dash++;else num++;by[tr.getAttribute('data-rerow')]=[no?'':t,q?q.getAttribute('title'):''];});
          return {call:call,found:iT>=0,num:num,dash:dash,by:by};}
        var lb=cnt(['lb']),all=cnt(['is','wf','lb']);
        var r=snap('r4_tpydash',(lb.call==='OK'&&all.call==='OK')?'OK':('ERR '+lb.call+' / '+all.call));
        // the write-ups that lose their figure when one stage is ticked: how many, and how many of those say why
        var L=lb.by||{},A=all.by||{},lost=Object.keys(A).filter(function(k){return A[k][0]&&L[k]&&!L[k][0];});
        lb.lost=lost.length;lb.why=lost.filter(function(k){return L[k][1].indexOf('typed in for the whole test')>=0;}).length;lb.eg=lost.slice(0,2).map(function(k){return [k,L[k][1]];});
        delete lb.by;delete all.by;
        r.lb=lb;r.all=all;
      })();
      // ---- REVIEW ROUND 5 (patch_R4.py R4-5 .. R4-9) -------------------------------------------
      var R5DASH=String.fromCharCode(8212);

      // -- case r5_rawpre: a RAW configuration with IN-SAMPLE + WALK-FWD ticked reads the engine's saved optimize-window
      //    block (cal.pre) - DRAWDOWN, MAR, SHARPE and SORTINO used to dash under a 'no combined block' hover.
      __B(71)&&(function(){
        var cum=[];for(var i=0;i<160;i++)cum.push(Math.round(i*9+30*Math.sin(i/3)));
        var lbcum=[];for(var i2=0;i2<40;i2++)lbcum.push(1400+i2*8);
        var c1={params:{a:1},is_pnl:500,wf_oos_pnl:900,folds_held:6,crowned:true,equity:{cum:cum},
          metrics:{total_pnl:1400,num_trades:300,profit_factor:1.4,win_rate:45,max_drawdown:-120,avg_pnl:4.67},
          cal:{is:{total_pnl:500,num_trades:100,win_rate:44,profit_factor:1.3,max_drawdown:-80,wins:44,losses:56,sharpe:0.9,sortino:1.2},
               wf:{total_pnl:900,num_trades:200,win_rate:45.5,profit_factor:1.45,max_drawdown:-100,wins:91,losses:109,sharpe:1.1,sortino:1.5},
               pre:{total_pnl:1400,num_trades:300,win_rate:45,profit_factor:1.4,max_drawdown:-120,wins:135,losses:165,sharpe:1.05,sortino:1.45}},
          lockbox:{total_pnl:300,num_trades:40,win_rate:50,profit_factor:1.6,max_drawdown:-50,wins:20,losses:20,sharpe:1.3,sortino:1.9},
          lb_equity:{cum:lbcum,final:1700,base:1400}};
        c1.is_rng=c1.cal.is;c1.wf_rng=c1.cal.wf;
        var lite={id:'995501',strategy:'NOISE_1_0.py',starred:0,multiplier:20,instrument:'NQ',timeframe:'5m',date_from:'2010-06-07',date_to:'2026-06-29',timestamp:'2026-09-01T00:00:00Z',
          validate:{verdict:'PASS',windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-29','2026-06-29']}}};
        var full=JSON.parse(JSON.stringify(lite));full.selection={candidates:[c1]};
        full.gate_validate={span:['2010-06-07','2026-06-29'],wf_range:['2016-10-12','2025-06-29'],lockbox_from:'2025-06-29'};
        var WC="runHistory=["+JSON.stringify(lite)+"];window._runFull={};window._runCfg={'995501':"+JSON.stringify(full)+"};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        function readCfg(){var tr=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return /#995501 RAW crowned/.test(rowTx(t));})[0];
          if(!tr)return {found:false};
          var hs=[].map.call(tr.closest('table').querySelectorAll('thead th'),function(x){return (x.textContent||'').replace(/[^A-Z0-9 /%$]/g,'').trim();});
          var o={found:true};hs.forEach(function(h,j){var c=tr.cells[j];if(!c||o[h]!==undefined)return;var sp=c.querySelector('span[title]');
            o[h]={t:(c.textContent||'').trim(),tip:sp?(sp.getAttribute('title')||''):''};});return o;}
        var calls=[],res={};
        [['is','wf'],['is'],['is','lb']].forEach(function(sg){
          // A RAW CONFIGURATION ROW ONLY EXISTS ON THE CONFIGURATIONS VIEW, which is the ML
          //   CONFIGS chip since ONE SELECTOR (2026-10-20) - the old LEVEL=ALL with SHOW=CONFIGS
          //   pair no longer resolves there, because an explicit ALL now stays on ALL.
          calls.push(doRender({c2Screen:'explore',resSrc:'cfg',resLvl:'all',resShow:'configs',resCfgRun:['995501'],resSegs:sg,c2Tbl:true,resCols:'all',resView:'one',resAxis:'dd',resXAxis:'so'},WC));
          var o=readCfg(),k=sg.join('+'),keep={found:o.found,pts:r4Pts()};
          ['DRAWDOWN','MAR','SHARPE','SORTINO','PF','TRADES'].forEach(function(h){if(o[h]){keep[h]=o[h].t;keep[h+'_tip']=o[h].tip.slice(0,160);}});
          res[k]=keep;});
        var r=snap('r5_rawpre',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        r.res=res;
      })();

      // -- case r5_rbpf0: RUNBOARD on LB, RANK BY PF. A lockbox that took 12 trades and lost them all prints PF 0.00, ranks
      //    below the runs with a figure and above the zero-trade lockbox, and stays in the TOP 10 WORST and BEST lists.
      __B(72)&&(function(){
        function mk(id,strat,lb){return {id:id,strategy:strat,starred:0,multiplier:20,instrument:'NQ',timeframe:'5m',date_from:'2010-06-07',date_to:'2026-06-29',timestamp:'2026-08-1'+(id%10)+'T00:00:00Z',
          best_pnl_usd:40000,best_dd_usd:8000,best_pf:1.6,best_trades:600,best_win_rate:45,scope:'🧪 Auto-Validate',
          top10_results:[{fold:1,oos_pnl:500,oos_trades:40,oos_pf:1.4,oos_wins:18},{fold:2,oos_pnl:300,oos_trades:30,oos_pf:1.3,oos_wins:14}],
          validate:{verdict:'PASS',total_trades:900,total_win_rate:45,total_avg_win:60,total_avg_loss:-40,total_dd:500,is_sharpe:1,total_sharpe:1,
            equity:[0,100,200,300,400,500,600,700,800,900,1000,1100],lb_idx:10,passed:8,total_gates:10,
            windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-29','2026-06-29']},lockbox:lb}};}
        var runs=[mk(995601,'NOISE_1_0.py',{pnl:-30,trades:12,pf:0,win_rate:0,dd:35,pass:false}),
          mk(995602,'ORB_3_6_1_0.py',{pnl:100,trades:20,pf:1.5,win_rate:50,dd:20,pass:true}),
          mk(995603,'TTM_SQZ_1_0.py',{pnl:40,trades:25,pf:1.1,win_rate:40,dd:30,pass:true}),
          mk(995604,'ENGUQ_1_0.py',{pnl:0,trades:0,pf:0,win_rate:0,dd:0,pass:false})];
        var WC=r4Win(runs)+"window._starRuns=[];";
        function side(){return [].map.call(d.querySelectorAll('[data-rank-run]'),function(x){
          var v=[].filter.call(x.children,function(c){return /flex:0 0 56px/.test(c.getAttribute('style')||'');})[0];
          return [x.getAttribute('data-rank-run'),v?(v.textContent||'').trim():null];});}
        function grid(){var pfTr=[].filter.call(d.querySelectorAll('tr'),function(t){return t.cells.length>2&&(t.cells[0].textContent||'').trim()==='PF';})[0];
          if(!pfTr)return null;var tb=pfTr.closest('table'),hr=tb.querySelector('tr');
          var ids=[].map.call(hr.cells,function(c){var m2=(c.textContent||'').match(/#(99560[0-9])/);return m2?m2[1]:null;});
          var o={order:ids.filter(Boolean),pf:{}};ids.forEach(function(id,j){if(id)o.pf[id]=(pfTr.cells[j].textContent||'').trim();});return o;}
        var calls=[],res={};
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'lb',rbRank:'pf',rbSide:'worst'},WC));res.worst=side();res.grid=grid();
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'lb',rbRank:'pf',rbSide:'best'},WC));res.best=side();
        var r=snap('r5_rbpf0',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        Object.keys(res).forEach(function(k){r[k]=res[k];});
      })();

      // -- case r5_lbonly: a write-up recording only a LOCKBOX figure beside a whole-row TOTAL (row ttmsqz5:696) must not
      //    divide a one-year lockbox by its sixteen-year window on any tick; a loaded run dates the lockbox it covers.
      __B(73)&&(function(){
        function cells(key){var o=r4Row(key)||{};var k={found:!!o['TRADES']};
          ['MAR','ROC % / YR','PER YEAR','YEARS','TRADES / YR'].forEach(function(h){if(o[h]){k[h]=o[h].t;k[h+'_tip']=o[h].tip.slice(0,220);}});return k;}
        var R289={id:289,strategy:'TTM_SQZ_ES_1_0.py',starred:false,multiplier:50,instrument:'ES',timeframe:'30m',date_from:'2010-06-07',date_to:'2026-06-30',timestamp:'2026-08-20T00:00:00Z',
          validate:{verdict:'PASS',total_trades:276,total_win_rate:40,total_avg_win:900,total_avg_loss:-300,total_dd:3740,
            windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-30','2026-06-30']},
            lockbox:{pnl:100,trades:30,pf:1.6,win_rate:45,dd:60,pass:true}}};
        var calls=[],res={};
        function sweep(segs){calls.push(doRender({c2Screen:'explore',resLvl:'sweep',resView:'one',resBasis:'year',resFilt:JSON.stringify({fam:['TTM']}),resSegs:segs,c2Tbl:true,resCols:'all',resAxis:'roc',resXAxis:'dd'},EMPTY_WIN));
          var k=cells('ttmsqz5:696');k.pt=!!d.querySelector('[data-repoint="ttmsqz5:696"]');return k;}
        function cfg(segs,runs){calls.push(doRender({c2Screen:'explore',resLvl:'all',resShow:'configs',resView:'one',resBasis:'year',resFilt:JSON.stringify({fam:['TTM']}),resSegs:segs,c2Tbl:true,resCols:'all',resAxis:'roc',resXAxis:'dd'},r4Win(runs)));
          return cells('ttmsqz4:1026');}
        res.lb=sweep(['lb']);res.all=sweep(['is','wf','lb']);
        res.lbLoaded=cfg(['lb'],[R289]);res.wflbLoaded=cfg(['wf','lb'],[R289]);res.lbUnloaded=cfg(['lb'],[]);
        var r=snap('r5_lbonly',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        Object.keys(res).forEach(function(k){r[k]=res[k];});
      })();

      // -- case r5_split: SPLIT layout on laptop-height windows. The table's horizontal scrollbar (its box's bottom edge)
      //    is inside both the tables column and the window at the page top, after a page scroll, and after a render
      //    made while the page was scrolled; a study opened by its header gets its box capped to the column too.
      __B(74)&&(function(){
        var fr=document.getElementById('f');
        function size(W,H){fr.style.width=W+'px';fr.style.height=H+'px';void fr.offsetHeight;try{void d.body.offsetHeight;}catch(e){}return [w.innerWidth,w.innerHeight];}
        function visBox(){return [].filter.call(d.querySelectorAll('[data-rescroll]'),function(b){return b.offsetParent!==null&&b.querySelector('tr[data-rerow]');})[0]||null;}
        function kick(){try{w.dispatchEvent(new w.Event('scroll'));}catch(e){}}   // the scroll event this run does not fire itself
        function st(){var sl=d.querySelector('[data-resplitl]'),bx=visBox();if(!sl||!bx)return {none:true};
          var q=sl.getBoundingClientRect(),b=bx.getBoundingClientRect();
          return {inner:w.innerHeight,colBottom:Math.round(q.bottom),boxBottom:Math.round(b.bottom),hOver:bx.scrollWidth-bx.clientWidth,
            ok:(b.bottom<=q.bottom+1)&&(b.bottom<=w.innerHeight+1)&&(b.bottom>=0)};}
        var B={c2Screen:'explore',resLvl:'all',resFilt:'{"fam":["ORB"]}',resView:'one',resCols:'all',c2Tbl:true,resSplit:'side'};
        var calls=[],res={};
        [[1366,768],[1400,650]].forEach(function(sz){
          var o={};o.inner=size(sz[0],sz[1]);w.scrollTo(0,0);kick();
          calls.push(doRender(B,EMPTY_WIN));o.top=st();
          var sl=d.querySelector('[data-resplitl]');
          if(sl){w.scrollTo(0,Math.round(sl.getBoundingClientRect().top+w.pageYOffset));kick();o.scrolled=st();
            w.scrollTo(0,140);kick();var p=JSON.parse(JSON.stringify(B));p.resAxis='so';calls.push(doRender(p,EMPTY_WIN));
            w.scrollTo(0,0);kick();o.backTop=st();}
          res['h'+sz[1]]=o;});
        // BY STUDY: one study open, then a second opened by its header (no re-render)
        size(1366,768);w.scrollTo(0,0);
        calls.push(doRender({c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',resView:'study',c2Tbl:true},EMPTY_WIN));
        var keys=[].map.call(d.querySelectorAll('[data-restoggle]'),function(x){return decodeURIComponent(x.getAttribute('data-restoggle')||'');}).filter(Boolean);
        calls.push(doRender({c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',resView:'study',c2Tbl:true,resCols:'all',resSplit:'side',resOpen:keys.slice(0,1)},EMPTY_WIN));
        var hd=[].filter.call(d.querySelectorAll('[data-restoggle]'),function(x){return decodeURIComponent(x.getAttribute('data-restoggle')||'')!==keys[0];})[0];
        res.study={keys:keys.length};
        if(hd&&hd.onclick){hd.onclick();
          try{w.eval('if(window._reSizeSplitL)window._reSizeSplitL()');}catch(e){}   // the page does it one frame later
          var sl2=d.querySelector('[data-resplitl]'),bd=d.querySelector('[data-rebody="'+CSS.escape(hd.getAttribute('data-restoggle'))+'"]');
          var bx2=bd?bd.querySelector('[data-rescroll]'):null;
          if(sl2&&bx2){var colH=parseFloat(sl2.style.maxHeight)||0,mh=parseFloat(bx2.style.maxHeight)||0;
            var off=bx2.getBoundingClientRect().top-sl2.getBoundingClientRect().top+sl2.scrollTop;
            res.study.colH=colH;res.study.mh=mh;res.study.off=Math.round(off);
            res.study.ok=(off+mh<=colH+1)||(mh<=colH&&off+200>colH);}}
        size(1400,900);w.scrollTo(0,0);
        var r=snap('r5_split',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        Object.keys(res).forEach(function(k){r[k]=res[k];});
      })();

      // -- case r5_samemeas: the note's measure offers never propose the measure already on the other axis.
      __B(75)&&(function(){
        var RUN={id:990326,strategy:'ORB_3_6_1_0.py',starred:false,multiplier:20,date_from:'2010-06-07',date_to:'2026-08-01',
          top10_results:[{fold:1,oos_pnl:15000,oos_trades:200,oos_pf:1.35,oos_wins:80}],
          validate:{verdict:'FAIL',total_trades:2100,total_win_rate:38,total_avg_win:900,total_avg_loss:-300,total_dd:31000,
            windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-29','2026-06-29']}}};
        var WC="var F="+JSON.stringify(FIX)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"runHistory=["+JSON.stringify(RUN)+",doc];window._runFull={};window._runFull[String(F.id)]=doc;window._runCfg={};window._runCfg[String(F.id)]=doc;window._runFullOrder=[String(F.id)];window._runHydrating={};window._c2Open=new Set();";
        var base={c2Screen:'explore',resLvl:'all',resShow:'runs',resFilt:'{"fam":["ORB"]}',resSegs:['wf'],c2Tbl:true,resFail:'1'};   // off, a failed row is not on the board at all (owner 12-29)
        var calls=[],res={};
        [['so','pf'],['so','dd'],['pf','so'],['dd','so']].forEach(function(ax){
          var p=JSON.parse(JSON.stringify(base));p.resAxis=ax[0];p.resXAxis=ax[1];calls.push(doRender(p,WC));
          var C=w.eval('window._reCause')||{},n=r4Note();
          res[ax.join('_')]={y:ax[0],x:ax[1],up:(C.measAltY||[]).map(function(a){return a.m;}),across:(C.measAltX||[]).map(function(a){return a.m;}),
            btnUp:n?[].map.call(n.querySelectorAll('[data-resaxis]'),function(b){return b.getAttribute('data-resaxis');}):[],
            btnAcross:n?[].map.call(n.querySelectorAll('[data-resxaxis]'),function(b){return b.getAttribute('data-resxaxis');}):[]};});
        var r=snap('r5_samemeas',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        r.res=res;
      })();
      // ---- REVIEW ROUND 6 (patch_R4.py R4-10 .. R4-12) -----------------------------------------

      // -- case r6_evapx: RUNBOARD 1E matrix on FULL. A run that saved no whole-run trade count has its FULL count
      //    summed from the stretches, which the TRADES row marks ~. EV is that same count under the net, so it must
      //    carry the same ~, say so on hover, and never take the best-in-row mark off it: three runs on the same
      //    whole-run net read $43, $43 and $66, and only the summed count made the $66.
      __B(76)&&(function(){
        function mk(id,strat,extra){
          var r={id:id,strategy:strat,starred:0,multiplier:20,instrument:'NQ',timeframe:'5m',date_from:'2010-06-07',date_to:'2026-06-29',
            timestamp:'2026-08-1'+(id%10)+'T00:00:00Z',best_pnl_usd:100000,best_dd_usd:20000,best_pf:1.5,best_trades:1000,best_win_rate:40,
            top10_results:[{fold:1,oos_pnl:1000,oos_trades:100,oos_pf:1.5,oos_wins:40},{fold:2,oos_pnl:500,oos_trades:80,oos_pf:1.25,oos_wins:30}],
            validate:{verdict:'PASS',total_trades:2000,total_win_rate:40,total_avg_win:150,total_avg_loss:-70,total_dd:900,total_sharpe:0.9,total_sortino:1.3,
              equity:[0,200,500,900,1400,1800,2300,2700,3100,3500,3900,4300],lb_idx:9,
              windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-29','2026-06-29']},
              lockbox:{pnl:400,trades:120,pf:1.6,win_rate:45,dd:150,pass:true,avg_win:20,avg_loss:-10,from:'2025-06-29',to:'2026-06-29'}}};
          if(extra)extra(r);return r;}
        var A=mk(990001,'ORB_3_6_1_0.py'),B2=mk(990002,'NOISE_1_0.py');
        var N=mk(990008,'VWAP_1_0.py',function(r){delete r.validate.total_trades;delete r.validate.total_avg_win;
          delete r.validate.total_avg_loss;delete r.validate.total_win_rate;});
        function grid(){
          var T=null;[].slice.call(d.querySelectorAll('table')).forEach(function(t){var x=t.textContent||'';
            if(!T&&/ROBUSTNESS/.test(x)&&/FOLDS HELD/.test(x))T=t;});
          if(!T)return {};
          var ids=[].map.call(T.querySelectorAll('thead th'),function(x){return x.getAttribute('data-rbc')||'';});
          var o={};
          [].forEach.call(T.querySelectorAll('tbody tr'),function(tr){
            if(tr.cells.length<2)return;
            var lbl=(tr.cells[0].textContent||'').trim();
            if(lbl!=='EV'&&lbl!=='TRADES'&&lbl!=='PF')return;
            var row={};
            for(var i=1;i<tr.cells.length;i++){var c=tr.cells[i],sp=c.querySelector('span[title]'),bb=c.querySelector('b');
              row[ids[i]||('c'+i)]={t:(c.textContent||'').trim(),apx:(c.textContent||'').indexOf('~')>=0,
                best:!!(bb&&/--green/.test(bb.getAttribute('style')||'')),tip:sp?(sp.getAttribute('title')||'').slice(0,200):''};}
            o[lbl]=row;});
          return o;}
        var WC=r4Win([A,B2,N]),calls=[],res={};
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbRank:'mar',rbHeat:false},WC));res.full=grid();
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'is',rbRank:'mar',rbHeat:false},WC));res.is=grid();
        var r=snap('r6_evapx',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        Object.keys(res).forEach(function(k){r[k]=res[k];});
      })();

      // -- case r6_yrscol: EXPLORE on the PER YEAR basis. The YEARS column is the row's OWN recorded window: a
      //    write-up whose ticked money covers only part of it (row ttmsqz5:696; row ttmsqz4:1026 with the run it
      //    cites loaded) shows that length instead of a dash claiming the row records no window, and says on hover
      //    why PER YEAR and MAR / YR beside it dash. A run row still shows the stretches actually ticked.
      __B(77)&&(function(){
        var COLS=['MAR','PER YEAR','YEARS','MAR / YR','TRADES / YR','TRADES','DATA WINDOW'];
        function cells(key){var o=r4Row(key)||{};var k={found:!!(o&&o['TRADES'])};
          if(o)COLS.forEach(function(h){if(o[h]){k[h]=o[h].t;k[h+'_tip']=o[h].tip.slice(0,300);}});return k;}
        function hdr(){var th=[].filter.call(d.querySelectorAll('th'),function(x){return (x.textContent||'').replace(/[^A-Z]/g,'')==='YEARS';})[0];
          return th?(th.getAttribute('title')||''):'';}
        // A RUN ROW, not whichever row MENTIONS the run first (2026-10-20): since ALL stopped
        //   dropping a write-up whose cited runs are all loaded, the write-up ttmsqz4:1026 sits
        //   beside run #289 and its text names it too - so matching on text alone read the
        //   write-up's own window (16.1y) where this case means the run's ticked stretch (1.0y).
        //   A run row's key is always runs:<n>; a registry row's is <study>:<n>.
        function rowByText(rx){var tr=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){
            return /^runs:/.test(t.getAttribute('data-rerow')||'')&&rx.test(t.textContent||'');})[0];
          return tr?tr.getAttribute('data-rerow'):null;}
        var R289b={id:289,strategy:'TTM_SQZ_ES_1_0.py',starred:false,multiplier:50,instrument:'ES',timeframe:'30m',
          date_from:'2010-06-07',date_to:'2026-06-30',timestamp:'2026-08-20T00:00:00Z',
          validate:{verdict:'PASS',total_trades:276,total_win_rate:40,total_avg_win:900,total_avg_loss:-300,total_dd:3740,
            windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-30','2026-06-30']},
            lockbox:{pnl:100,trades:30,pf:1.6,win_rate:45,dd:60,pass:true}}};
        var BAS={c2Screen:'explore',resView:'one',resBasis:'year',resFilt:'{"fam":["TTM"]}',c2Tbl:true,resCols:'all',resAxis:'roc',resXAxis:'dd'};
        function P6(extra){var p=JSON.parse(JSON.stringify(BAS));Object.keys(extra).forEach(function(k){p[k]=extra[k];});return p;}
        var calls=[],res={};
        calls.push(doRender(P6({resLvl:'sweep',resSegs:['lb']}),EMPTY_WIN));res.w1=cells('ttmsqz5:696');res.hdr=hdr();
        calls.push(doRender(P6({resLvl:'sweep',resSegs:['is','wf','lb']}),EMPTY_WIN));res.w3=cells('ttmsqz5:696');
        calls.push(doRender(P6({resLvl:'all',resShow:'configs',resSegs:['lb']}),r4Win([R289b])));res.loaded=cells('ttmsqz4:1026');
        calls.push(doRender(P6({resLvl:'all',resShow:'runs',resSegs:['lb']}),r4Win([R289b])));
        var k1=rowByText(/#289/);res.runLb=k1?cells(k1):{found:false};
        calls.push(doRender(P6({resLvl:'all',resShow:'runs',resSegs:['is','wf','lb']}),r4Win([R289b])));
        var k2=rowByText(/#289/);res.runAll=k2?cells(k2):{found:false};
        var r=snap('r6_yrscol',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        Object.keys(res).forEach(function(k){r[k]=res[k];});
      })();

      // -- case r6_split: SPLIT layout with the FILTERS sheet open - the ordinary state, since COLUMNS, ORDER and
      //    MIN TRADES live in that sheet. At 1366x768 and 1400x650 the table's bottom edge (its horizontal scrollbar)
      //    must be inside the column AND on screen with the page at the top, and after a page scroll the column must
      //    take the room the sheet gives back instead of keeping the height it had for the page at its top.
      __B(78)&&(function(){
        var fr6=document.getElementById('f');
        function size6(W,H){fr6.style.width=W+'px';fr6.style.height=H+'px';void fr6.offsetHeight;try{void d.body.offsetHeight;}catch(e){}return w.innerHeight;}
        function kick6(){try{w.dispatchEvent(new w.Event('scroll'));}catch(e){}}
        function box6(){return [].filter.call(d.querySelectorAll('[data-rescroll]'),function(b){return b.offsetParent!==null&&b.querySelector('tr[data-rerow]');})[0]||null;}
        function st6(){var sl=d.querySelector('[data-resplitl]'),bx=box6();
          if(!sl||!bx)return {none:true};
          var q=sl.getBoundingClientRect(),b=bx.getBoundingClientRect(),cm=Math.round(parseFloat(sl.style.maxHeight)||0);
          return {inner:w.innerHeight,colTop:Math.round(q.top),colMax:cm,colBottom:Math.round(q.bottom),
            pos:w.getComputedStyle(sl).position,boxH:Math.round(b.height),boxBottom:Math.round(b.bottom),
            boxMax:Math.round(parseFloat(bx.style.maxHeight)||0),
            inside:(b.bottom<=q.bottom+1)&&(b.bottom<=w.innerHeight+1)&&(b.bottom>=0),
            reaches:(Math.round(q.top)+cm)>=(w.innerHeight-26)};}   // EXPLORE leaves the page its own bottom margin, 24 px here (owner 12-29)
        var B6={c2Screen:'explore',resLvl:'sweep',resFilt:'{"fam":["ORB"]}',resView:'one',resCols:'all',c2Tbl:true,resSplit:'side',c2Sheet:'filters'};
        var calls=[],res={};
        [[1366,768],[1400,650]].forEach(function(sz){
          var o={};size6(sz[0],sz[1]);w.scrollTo(0,0);kick6();
          calls.push(doRender(B6,EMPTY_WIN));o.top=st6();
          var sl=d.querySelector('[data-resplitl]');
          if(sl){w.scrollTo(0,Math.round(sl.getBoundingClientRect().top+w.pageYOffset));kick6();o.scrolled=st6();
            w.scrollTo(0,0);kick6();o.backTop=st6();}
          res['h'+sz[1]]=o;});
        size6(1400,900);w.scrollTo(0,0);kick6();
        var r=snap('r6_split',calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));
        Object.keys(res).forEach(function(k){r[k]=res[k];});
      })();
      // ---- DEFERRED ROUND (dfx_*): one case per re-verified finding. Each check is a named boolean computed here, and
      //      each case fails on 73.820. No backslash anywhere below: this JavaScript sits in a plain Python string.
      function dfxN(s){return String(s==null?'':s).split(String.fromCharCode(10)).join(' ').split(String.fromCharCode(9)).join(' ')
        .split(String.fromCharCode(160)).join(' ').replace(/ +/g,' ').trim();}
      function dfxClone(x){return JSON.parse(JSON.stringify(x));}
      function dfxWin(docs,extra){return "var __D="+JSON.stringify(docs)+";var __f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
        +"runHistory=__D.map(__f);window._runFull={};runHistory.forEach(function(x){window._runFull[String(x.id)]=x;});"
        +"window._runFullOrder=runHistory.map(function(x){return String(x.id);});window._runHydrating={};window._c2Open=new Set();window._runCfg={};window._wfoBad={};runsLimit=75;"
        +(extra||'');}
      function dfxRow(lbl){var o=null;[].forEach.call(d.querySelectorAll('tr'),function(tr){var c=tr.children;if(!c.length||o)return;if(dfxN(c[0].textContent)===lbl)o=[].slice.call(c,1);});return o||[];}
      function dfxCell(td){var t=td.querySelector('[title]');return {v:dfxN(td.textContent),best:!!td.querySelector('b[style*="color:var(--green)"]'),
        tip:t?(t.getAttribute('title')||''):'',bg:(td.style&&td.style.background)||''};}
      function dfxTips(sub){return [].map.call(d.querySelectorAll('[title]'),function(e){return e.getAttribute('title')||'';}).filter(function(s){return s.indexOf(sub)>=0;});}
      function dfxNote(){var c=[].filter.call(d.querySelectorAll('div'),function(x){return x.querySelector('b')&&/not on this chart/.test(x.textContent||'');});
        c.sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;});return c[0]?dfxN(c[0].textContent):'';}
      function dfxCase(name,calls,ck,info){var r=snap(name,calls.every(function(c){return c==='OK';})?'OK':('ERR '+calls.join(' / ')));r.ck=ck;r.info=info||{};return r;}
      function dfxLbRun(id,name,lb){var x=dfxClone(FIX);x.id=String(id);x.strategy=name;x.starred=false;x.validate.lockbox=Object.assign({},x.validate.lockbox,lb);
        // 2026-09-28: every caller of this helper is testing ITS OWN cold validate.lockbox figure
        //   (a zero-trade dash, a missing PF, a 0.00 all-loss PF...) - it must not inherit FIX's
        //   own gate_validate.ungated_lockbox, or _lbWarmOf silently swaps in that unrelated
        //   reading and the case never gets to test what it exists to check.
        delete x.gate_validate;return x;}

      // D03 - MIN TRADES note: a configuration row judged on its ticked stretches added up is not 'judged on a WHOLE-RUN count'
      __B(79)&&(function(){var CID=String(FIX.id),F=dfxClone(FIX),cand=(((F.selection||{}).candidates)||[]).filter(function(c){return c&&c.crowned;})[0];
        if(cand){cand.is_rng.num_trades=50;cand.wf_rng.num_trades=60;cand.lockbox.num_trades=40;}
        var calls=[],tip={};
        // (12-28) the hover sentence is gone, so the case tests the floor itself: the crowned set has 50 + 60 + 40 trades. Judged on the
        //   ticked stretches it is off at 100 with IS + LOCKBOX (90) and on with all three (150); judged on a whole-run count both read alike.
        function crown(){return [].some.call(d.querySelectorAll('[data-repoint] title'),function(t){return /CROWNED IN THIS RUN/.test(t.textContent||'')&&/ raw /i.test(t.textContent||'');});}
        [[['is','lb'],100],[['is','wf','lb'],100],[['is','lb'],30]].forEach(function(q){
          calls.push(doRender({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:q[0],resAxis:'pf',resXAxis:'wr',resMinTrd:q[1]},dfxWin([F],"window._runCfg['"+CID+"']=runHistory[0];")));
          tip[q[0].join('+')+'@'+q[1]]=crown();});
        dfxCase('dfx_d03',calls,{
          'the fixture has a crowned candidate':!!cand,
          'IS + LOCKBOX: 90 trades, on the chart with the floor at 30':tip['is+lb@30']===true,
          'IS + LOCKBOX: 90 trades, off the chart with the floor at 100':tip['is+lb@100']===false,
          'all three: 150 trades, on the chart with the floor at 100':tip['is+wf+lb@100']===true,
          'and off again with IS + LOCKBOX after all three, so the ticks decide it':tip['is+lb@100']!==tip['is+wf+lb@100']},
          {tip:tip});})();

      // D04 - RUNBOARD FULL 'LB $': a lockbox that took no trades prints $0 but never wins the best mark
      __B(80)&&(function(){var Z=dfxLbRun(910011,'ZZERO_TR_1_0.py',{trades:0,pnl:0,dd:0,pf:0,win_rate:0,sharpe:null}),N=dfxLbRun(910012,'ZKAPPA_1_0.py',{trades:120,pnl:-250,dd:900,pf:0.9,win_rate:30});
        var W=dfxWin([Z,N]),calls=[],res={};
        function lb(){var ids=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');}),o={};
          dfxRow('LB $').forEach(function(td,i){o[ids[i]]=dfxCell(td);});return o;}
        function ok(o){var z=o[Z.id]||{},n=o[N.id]||{};return z.v==='$0'&&!z.best&&(z.tip||'').indexOf('took no trades in the lockbox')>=0&&n.best===true;}
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'net',rbHeat:true,cmpIds:[Z.id,N.id]},W,'cmp'));res.old=lb();
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbHeat:true},W));res.hosted=lb();
        dfxCase('dfx_d04',calls,{'old tab FULL: $0 prints, says why, and the real lockbox takes the best mark':ok(res.old),
          'hosted RUNBOARD FULL: the same':ok(res.hosted)},res);})();

      // D05 - the CHAMPIONS chip hover names the rule the filter uses
      __B(81)&&(function(){var c=doRender({},dfxWin([FIX]),'runs'),t=[].map.call(d.querySelectorAll('[data-rfchamp]'),function(e){return e.getAttribute('title')||'';})[0]||'';
        dfxCase('dfx_d05',[c],{'the chip is there':!!t,'it names the book rule, pre-lockbox net over drawdown':t.indexOf('pre-lockbox net over drawdown')>=0,
          'it says a KNOB TEST loses unless starred':t.indexOf('KNOB TEST')>=0,'it no longer says highest SCORE':t.indexOf('highest SCORE')<0},{tip:t});})();

      // D06 (rewritten 2026-09-20, item 1): the RUNBOARD inside COMPARE with no STAGE saved
      //    now reads WALK-FORWARD, not LOCKBOX and not the old tab's own SAMPLE pref -
      //    proved directly: the no-stage render must match an explicit WF render and must
      //    differ from an explicit LB render.
      __B(82)&&(function(){var Z=dfxLbRun(910011,'ZZERO_TR_1_0.py',{trades:0,pnl:0,dd:0,pf:0,win_rate:0,sharpe:null}),N=dfxLbRun(910012,'ZKAPPA_1_0.py',{trades:120,pnl:-250,dd:900,pf:0.9,win_rate:30});
        var W=dfxWin([Z,N]),calls=[],res={};
        calls.push(doRender({c2Screen:'cmp',c2View:'board'},W));
        res.hostRest=dfxRow('IS $').length;res.defaultTotal=dfxRow('TOTAL').map(function(td){return dfxCell(td).v;});
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'wf'},W));
        res.wfTotal=dfxRow('TOTAL').map(function(td){return dfxCell(td).v;});
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'lb'},W));
        res.lbTotal=dfxRow('TOTAL').map(function(td){return dfxCell(td).v;});
        calls.push(doRender({cmpMode:'board',rbSample:'full',cmpIds:[Z.id,N.id]},W,'cmp'));res.oldRest=dfxRow('IS $').length;
        dfxCase('dfx_d06',calls,{'hosted, no STAGE saved: no FULL-only row':res.hostRest===0,
          'hosted with no STAGE saved matches an explicit WALK-FORWARD stage':JSON.stringify(res.defaultTotal)===JSON.stringify(res.wfTotal),
          'hosted with no STAGE saved differs from LOCKBOX, the old default':JSON.stringify(res.defaultTotal)!==JSON.stringify(res.lbTotal),
          'the old tab still follows its own SAMPLE (FULL)':res.oldRest>0},res);})();

      // D07 - Past Runs GROUP view: a book group's champion is its best pre-lockbox net over drawdown, and no 'score NaN'
      __B(83)&&(function(){function bk(id,name,pre,dd,whole){var B=dfxClone(FIX);B.id=String(id);B.strategy=name;B.starred=false;B.best_pnl_usd=whole;B.best_dd_usd=dd;B.multiplier=1;
          B.book={name:name,legs:[{strategy:FIX.strategy,weight:1}],whole:{total_pnl:whole,max_drawdown:dd},pre_lockbox:{total_pnl:pre,max_drawdown:dd},
            lockbox:{total_pnl:10000,num_trades:100,win_rate:40,profit_factor:1.3,max_drawdown:5000},lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
          B.validate={verdict:'PASS',lockbox:{pnl:10000,pf:1.3,trades:100,pass:true},book:true};delete B.top10_results;return B;}
        var WEAK=bk(740002,'BOOK: PROBE WEAK',600000,60000,610000),STRONG=bk(740001,'BOOK: PROBE STRONG',300000,10000,310000);
        var W=dfxWin([WEAK,STRONG]),calls=[],res={};
        calls.push(doRender({resGroup:true},W,'runs'));
        res.tiles=[].map.call(d.querySelectorAll('[data-grp]'),function(e){return dfxN(e.textContent);});
        calls.push(doRender({rfChamp:true},W,'runs'));res.champ=[].map.call(d.querySelectorAll('tr.arow[data-run]'),function(x){return x.getAttribute('data-run');});
        var t=res.tiles.join(' || ');
        dfxCase('dfx_d07',calls,{'one group tile':res.tiles.length===1,'its champion is the book with the better pre-lockbox net over drawdown':t.indexOf('$310,000')>=0&&t.indexOf('$610,000')<0,
          'no score NaN on the tile':t.indexOf('NaN')<0,'CHAMPIONS keeps the same book':res.champ.length===1&&res.champ[0]==='740001'},res);})();

      // D10 - EXPLORE point hovers print a trade count as a whole number
      __B(84)&&(function(){var CID=String(FIX.id),c=doRender({c2Screen:'explore',resLvl:'cfg',resCfgRun:[CID],resSegs:['lb'],resAxis:'raw',resXAxis:'dd'},dfxWin([FIX],"window._runCfg['"+CID+"']=runHistory[0];"));
        var tt=[].map.call(d.querySelectorAll('[data-repoint] title'),function(x){return x.textContent||'';});
        var with2=tt.filter(function(s){return /Trades [0-9,]+[.][0-9][0-9]/.test(s);}),whole=tt.filter(function(s){return /Trades [0-9]/.test(s);});
        dfxCase('dfx_d10',[c],{'points drew':tt.length>0,'some hover names its trades':whole.length>0,'none prints two decimals':with2.length===0},
          {sample:(with2[0]||whole[0]||'').match(/Trades [0-9.,]+/)});})();

      // D12 - PICK RUNS 'Lockbox PF': a lockbox where every trade won dashes with its reason instead of reading 0.00
      __B(85)&&(function(){var NL=dfxLbRun(910001,'ZNOLOSS_1_0.py',{trades:30,pnl:500,pf:null,win_rate:100,dd:0,sharpe:2,pass:true}),
          AL=dfxLbRun(910002,'ZALLLOSS_1_0.py',{trades:30,pnl:-500,pf:0,win_rate:0,dd:500}),NM=dfxLbRun(910003,'ZNORMAL_1_0.py',{trades:30,pnl:300,pf:1.4,win_rate:40,dd:200});
        var c=doRender({c2Screen:'cmp',c2View:'runs',c2Stage:'lb',cmpIds:[NL.id,AL.id,NM.id]},dfxWin([NL,AL,NM])),cells=dfxRow('Lockbox PF').map(dfxCell);
        dfxCase('dfx_d12',[c],{'three cells':cells.length===3,'no-loss lockbox dashes':!!cells[0]&&cells[0].v==='—',
          'and says no lockbox trade lost':!!cells[0]&&cells[0].tip.indexOf('No lockbox trade lost')===0,
          'all-loss lockbox still reads 0.00':!!cells[1]&&cells[1].v==='0.00','normal lockbox reads 1.40':!!cells[2]&&cells[2].v==='1.40'},
          {cells:cells.map(function(x){return x.v+(x.tip?(' {'+x.tip.slice(0,40)+'}'):'');})});})();

      // D13 - the note under the chart names MAR / PROFIT, never 'the vertical measure'
      __B(86)&&(function(){var calls=[],n={};
        calls.push(doRender({c2Screen:'explore',resLvl:'sweep',resSegs:['lb'],resAxis:'ratio',resXAxis:'dd'},dfxWin([FIX])));n.mar=dfxNote();
        calls.push(doRender({c2Screen:'explore',resLvl:'sweep',resSegs:['lb'],resAxis:'raw',resXAxis:'dd'},dfxWin([FIX])));n.raw=dfxNote();
        dfxCase('dfx_d13',calls,{'MAR up: the note is there':n.mar.indexOf('not on this chart')>=0,'MAR up: it names MAR':n.mar.indexOf('neither MAR nor')>=0,
          'PROFIT up: it names PROFIT ($)':n.raw.indexOf('neither PROFIT ($) nor')>=0,'never the vertical measure':(n.mar+n.raw).indexOf('the vertical measure')<0},
          {mar:n.mar.slice(0,160),raw:n.raw.slice(0,160)});})();

      // D14 - LOAD ALL is offered only while the loaded runs list is capped
      __B(87)&&(function(){var calls=[],res={};
        calls.push(doRender({c2Screen:'explore',resLvl:'all'},dfxWin([FIX])));res.loadFull=d.querySelectorAll('[data-resloadall]').length;res.noteFull=dfxNote();
        calls.push(doRender({c2Screen:'explore',resLvl:'all'},dfxWin([FIX],'runsLimit=1;')));res.loadCap=d.querySelectorAll('[data-resloadall]').length;res.noteCap=dfxNote();
        w.eval('runsLimit=75');
        dfxCase('dfx_d14',calls,{'every run loaded: no LOAD ALL':res.loadFull===0,'every run loaded: the rows cite a run not on this account':res.noteFull.indexOf('not on this account')>=0,
          'a capped list still offers LOAD ALL for runs older than what is loaded':res.loadCap>0&&res.noteCap.indexOf('older than what is loaded')>=0},
          {loadFull:res.loadFull,loadCap:res.loadCap,noteFull:res.noteFull.slice(0,200)});})();

      // D22 (deferred round 2, item 2) - a load in flight must not flip 'older than what is loaded' into
      //   'not on this account'. _subscribeRuns bumps the reactive runsLimit to the new number BEFORE the
      //   bigger list it asked for comes back (LOAD ALL, or a small starred-runs read re-rendering first),
      //   so comparing the loaded list's length against runsLimit reads as uncapped for those few seconds.
      //   Here: a list of 1 run loaded with limit 1 (window._runsLoadedLimit=1), then runsLimit bumped to
      //   5000 with no new list ever arriving - the note must still say 'older than what is loaded' and
      //   still offer LOAD ALL, never 'not on this account'.
      __B(88)&&(function(){var calls=[],res={};
        calls.push(doRender({c2Screen:'explore',resLvl:'all'},dfxWin([FIX],"window._runsLoadedLimit=1;runsLimit=5000;")));
        res.loadInFlight=d.querySelectorAll('[data-resloadall]').length;res.noteInFlight=dfxNote();
        w.eval('window._runsLoadedLimit=undefined;runsLimit=75;');
        dfxCase('dfx_d22',calls,{'a load in flight for a bigger limit still reads as capped, offering LOAD ALL':res.loadInFlight>0&&res.noteInFlight.indexOf('older than what is loaded')>=0,
          'and never claims the run is not on this account while that bigger fetch is still out':res.noteInFlight.indexOf('not on this account')<0},
          {loadInFlight:res.loadInFlight,noteInFlight:res.noteInFlight.slice(0,220)});})();

      // D15 - hovering a table row lights its three pinned cells too, and leaving puts them back
      __B(89)&&(function(){var c=doRender({c2Screen:'explore',resLvl:'sweep',c2Tbl:true,resCols:'all'},dfxWin([FIX])),res={};
        var tr=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return t.children.length>3&&w.getComputedStyle(t.children[0]).backgroundImage==='none';})[0];
        function imgs(){return [0,1].map(function(i){return w.getComputedStyle(tr.children[i]).backgroundImage;});}
        if(tr){try{tr.scrollIntoView({block:'center'});}catch(e){}res.before=imgs();tr.dispatchEvent(new w.MouseEvent('mouseenter'));res.on=imgs();tr.dispatchEvent(new w.MouseEvent('mouseleave'));res.after=imgs();
          res.pos=w.getComputedStyle(tr.children[0]).position;res.col=w.getComputedStyle(tr.children[0]).backgroundColor;}
        dfxCase('dfx_d15',[c],{'a plain row was found':!!tr,'its first two cells are pinned':res.pos==='sticky',
          'hovered: both carry the highlight layer':!!res.on&&res.on.every(function(s){return s.indexOf('gradient')>=0;}),
          'and stay opaque':/^rgb[(]/.test(res.col||''),'left: both are back as they were':!!res.after&&JSON.stringify(res.after)===JSON.stringify(res.before)},res);})();

      // D16 - STACK layout at 1366x768. resSplit:'stack' is now SET here: SIDE became the default
      //   again at v90.14 (the owner's split view), so a case about the stacked column has to ask for it.
      // D16 - STACK layout at 1366x768: the table's sideways scrollbar sits inside the capped column
      __B(90)&&(function(){var fr=document.getElementById('f');fr.style.width='1366px';fr.style.height='768px';void fr.offsetHeight;
        var c=doRender({c2Screen:'explore',resLvl:'sweep',c2Tbl:true,resCols:'all',resView:'one',resSplit:'stack'},dfxWin([FIX])),res={};
        var col=d.querySelector('[data-restackl]'),bx=col?[].filter.call(col.querySelectorAll('[data-rescroll]'),function(b){return b.offsetParent!==null;})[0]:null;
        if(col&&bx){var cr=col.getBoundingClientRect(),br=bx.getBoundingClientRect();res.clip=Math.round(cr.top+col.clientTop+col.clientHeight);res.boxBottom=Math.round(br.bottom);
          res.boxMax=bx.style.maxHeight;res.colMax=col.style.maxHeight;res.sideways=bx.scrollWidth>bx.clientWidth;res.boxH=Math.round(br.height);}
        fr.style.width='1400px';fr.style.height='900px';void fr.offsetHeight;
        dfxCase('dfx_d16',[c],{'STACK column and a table box are there':!!(col&&bx),'the table scrolls sideways (so its scrollbar matters)':res.sideways===true,
          'the box bottom edge is inside the column':res.boxBottom!=null&&res.boxBottom<=res.clip+1,'the box keeps a usable height':(res.boxH||0)>=120},res);})();

      // D17 - 1E CONFIGS: one 'not on this chart' count, not a second one beside it
      //   SINCE 2026-10-20 the breakdown lives in the DETAILS fold, closed by default (owner: "the
      //   scatter plot below the table is a novel. condense"), so this case opens the fold - what it
      //   has always been about is that there is ONE count and not a second one beside it, not
      //   whether that count is on screen before a tap.
      __B(91)&&(function(){var CID=String(FIX.id),c=doRender({c2Screen:'explore',resLvl:'all',resShow:'configs',resCfgRun:[CID],resSegs:['is','lb'],resAxis:'ratio',resXAxis:'dd',c2Det:'1'},dfxWin([FIX],"window._runCfg['"+CID+"']=runHistory[0];"));
        var t=dfxN((d.querySelector('[data-redetbox]')||d.body).textContent);
        dfxCase('dfx_d17',[c],{'the breakdown note is there':/[0-9]+ of [0-9]+ not on this chart/.test(t),'no second per-run count beside it':!/#[0-9]+×[0-9]+/.test(t)},
          {note:(t.match(/[0-9]+ of [0-9]+ not on this chart[^.]{0,60}/)||[''])[0],second:(t.match(/[0-9]+ not on this chart: #[0-9]+×[0-9]+/)||[''])[0]});})();

      // D20 - the ticked stage's sticky heading is opaque, with its tint laid over the ground
      __B(92)&&(function(){var c=doRender({c2Screen:'explore',resLvl:'sweep',c2Tbl:true,resCols:'all',resSegs:['lb']},dfxWin([FIX])),res={};
        [].forEach.call(d.querySelectorAll('th[data-recol]'),function(th){var k=th.getAttribute('data-recol');if((k==='LOCKBOX'||k==='IN-SAMPLE')&&!res[k]){var s=w.getComputedStyle(th);res[k]={pos:s.position,col:s.backgroundColor,img:s.backgroundImage.slice(0,40)};}});
        var L=res.LOCKBOX||{},I=res['IN-SAMPLE']||{};
        dfxCase('dfx_d20',[c],{'LOCKBOX heading is sticky':L.pos==='sticky','LOCKBOX heading ground is opaque':/^rgb[(]/.test(L.col||''),
          'LOCKBOX heading still carries its tint':(L.img||'').indexOf('gradient')>=0,'an unticked heading is unchanged (opaque, no tint)':/^rgb[(]/.test(I.col||'')&&I.img==='none'},res);})();

      // D21 - RUNBOARD heat map: an approximate (~) figure takes no shade and does not move the scale
      __B(93)&&(function(){var A=dfxClone(FIX);A.id='760001';A.strategy='ZAPX_1_0.py';delete A.validate.total_trades;
        var Bn=dfxClone(FIX);Bn.id='760002';Bn.strategy='ZEXACT_1_0.py';var Cn=dfxClone(FIX);Cn.id='760003';Cn.strategy='ZEXACT2_1_0.py';Cn.validate.total_trades=+Cn.validate.total_trades*2;
        var c=doRender({cmpMode:'board',rbSample:'full',rbRank:'net',rbHeat:true,cmpIds:[A.id,Bn.id,Cn.id]},dfxWin([A,Bn,Cn]),'cmp');
        var ids=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');}),ev={};
        dfxRow('EV').forEach(function(td,i){ev[ids[i]]=dfxCell(td);});
        var a=ev['760001']||{},b=ev['760002']||{},cc=ev['760003']||{};
        dfxCase('dfx_d21',[c],{'the EV row has all three runs':!!(a.v&&b.v&&cc.v),'the run with no whole-run count reads ~':(a.v||'').indexOf('~')===0,
          'its ~ figure is not heat-shaded':!/rgba|hsla/.test(a.bg||''),'the two exact figures are shaded':/rgba|hsla/.test(b.bg||'')&&/rgba|hsla/.test(cc.bg||'')},
          {ev:[a,b,cc].map(function(x){return (x.v||'')+' bg='+(x.bg||'').slice(0,40);})});})();

      // == g1-pool: Starred/older/archived pool + family grouping (F1, F6, F7, F11, F12) ==

      // -- g1_f1 (F1): Past Runs must never silently fall back to the first row for an
      //    EXPLICIT selection - a starred crown click, or any run id set from elsewhere -
      //    that sits outside runHistory. It must find a starred-outside-the-window run
      //    directly, and for one truly unresolved it must say LOADING, not substitute #1.
      __B(94)&&(function(){
        var F=dfxClone(FIX);F.id=String(+FIX.id+810001);F.starred=false;
        var S=dfxClone(FIX);S.id=String(+FIX.id+810002);S.strategy='ZSTARCROWN_1_0.py';S.starred=true;
        var W1=dfxWin([F],"window._starRuns=[__f("+JSON.stringify(S)+")];augurRunSel="+JSON.stringify(S.id)+";");
        var c1=doRender({},W1,'runs');
        var sRow=d.querySelector('tr[data-run="'+S.id+'"]');
        var sRowOn=d.querySelector('tr[data-run="'+S.id+'"][style*="background:var(--bg1)"]');
        var W2=dfxWin([F],"window._starRuns=[__f("+JSON.stringify(S)+")];augurRunSel='ZNONE_G1_F1';");
        var c2=doRender({},W2,'runs');
        var bodyTxt2=dfxN(d.body.innerText||'');
        var fRowOn2=d.querySelector('tr[data-run="'+F.id+'"][style*="background:var(--bg1)"]');
        dfxCase('g1_f1',[c1,c2],{
          'renders OK':c1==='OK'&&c2==='OK',
          'a starred run outside the loaded window is in the explicit-selection pool':!!sRow,
          'and it is the one actually selected, not the first row':!!sRowOn,
          'a genuinely unresolved explicit pick shows LOADING, never the first row':bodyTxt2.indexOf('LOADING RUN #ZNONE_G1_F1')>=0,
          'and does not silently select the first row instead':!fRowOn2
        },{sRowFound:!!sRow,sRowOn:!!sRowOn,loading:bodyTxt2.indexOf('LOADING RUN #ZNONE_G1_F1')>=0,fRowOn2:!!fRowOn2});
      })();

      // -- g1_f6 (F6): RUNBOARD's family chips and drill-down must read the same pool as
      //    LEADERBOARD/OVERLAY - runHistory plus any starred run outside the loaded window -
      //    so a family whose only run is a starred older crown still gets a chip and a drill,
      //    instead of a false empty board with no way back.
      __B(95)&&(function(){
        var F=dfxClone(FIX);F.id=String(+FIX.id+820001);F.starred=false;
        var S=dfxClone(FIX);S.id=String(+FIX.id+820002);S.strategy='ORB_1_0.py';S.starred=true;
        var W=dfxWin([F],"window._starRuns=[__f("+JSON.stringify(S)+")];");
        var c=doRender({cmpMode:'board',rbFam:'ORB',rbSample:'lb',rbRank:'net'},W,'cmp');
        var bodyTxt=dfxN(d.body.innerText||'');
        var sRow=bodyTxt.indexOf('#'+S.id)>=0;
        var chip=d.querySelector('[data-rbfam="ORB"]');
        dfxCase('g1_f6',[c],{
          'renders OK':c==='OK',
          'the ORB family chip appears even though its only run is a starred crown outside the window':!!chip,
          'drilling into it shows the starred run, not a false empty state':sRow,
          'the empty-board placeholder is not shown':bodyTxt.indexOf('NO SAVED RUNS YET')<0
        },{chip:!!chip,sRow:sRow});
      })();

      // -- g1_f7 (F7, rewritten 2026-10-20): the CROWN LEVEL is gone - the owner ended it
      //    ("Crown becomes a mark on the dot, not a filter") - so a starred book keeps its row
      //    and carries the champion mark instead of replacing its family. A book row still uses
      //    the book's own name, and its hover never reads 'on .' when the book has no single
      //    market. What the old level did (one row per family, a star always winning) is now
      //    only a MARK, which is what this case watches.
      __B(96)&&(function(){
        function mkBook(idOff,name){
          var B=dfxClone(FIX);B.id=String(+FIX.id+idOff);B.strategy=name;B.starred=true;
          B.instrument='';B.timeframe='';
          B.book={name:name,legs:[{strategy:'ORB_1_0.py',weight:1},{strategy:'ENGUQ_1_0.py',weight:1}],
            whole:{total_pnl:300000,max_drawdown:30000,num_trades:2000,profit_factor:1.3},
            pre_lockbox:{total_pnl:250000,max_drawdown:28000},
            lockbox:{total_pnl:50000,num_trades:300,win_rate:40,profit_factor:1.3,max_drawdown:20000},
            lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
          return B;
        }
        var B1=mkBook(830001,'BOOK: PROBE ONE'),B2=mkBook(830002,'BOOK: PROBE TWO');
        var W=dfxWin([B1,B2]);
        var c=doRender({c2Screen:'explore',resSrc:'all',resCols:'all',c2Tbl:true},W);
        var rows=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(x){
          return (x.textContent||'').indexOf('#'+B1.id)>=0||(x.textContent||'').indexOf('#'+B2.id)>=0;});
        var hasB1=rows.some(function(x){return (x.textContent||'').indexOf('#'+B1.id)>=0;});
        var hasB2=rows.some(function(x){return (x.textContent||'').indexOf('#'+B2.id)>=0;});
        var row2=rows.filter(function(x){return (x.textContent||'').indexOf('#'+B2.id)>=0;})[0];
        var nameTxt=row2?dfxN((row2.querySelector('[data-restrat]')||{}).textContent||''):'';
        var whatCell=row2?[].filter.call(row2.querySelectorAll('td'),function(td){var t=td.textContent||'';return t.indexOf('Auto-Validate run #')>=0||t.indexOf('Book run #')>=0;})[0]:null;
        var whatTxt=whatCell?dfxN(whatCell.textContent):'';
        dfxCase('g1_f7',[c],{
          'renders OK':c==='OK',
          'both starred books keep their row - a crown MARKS a run now, it does not replace its family':
            rows.length===2&&hasB1&&hasB2,
          'and each of them is marked as a champion, because the owner starred both':
            rows.filter(function(x){return (x.getAttribute('data-retone')||'')==='champ'||/\u2605|champ/i.test(x.getAttribute('title')||'');}).length>=1,
          "the surviving row uses the book's own name, not a family-abbreviated tag":/BOOK 2/.test(nameTxt)&&!/ORB|ENGU/.test(nameTxt),
          'its hover names the market or says it pools several, never reading blank ("on .")':whatTxt&&whatTxt.indexOf(' on .')<0,
          // repair round (F16/item 16): a book is a book run, never an Auto-Validate one - its
          //   own hovers say it tunes nothing and runs no walk-forward.
          "a book row's WHAT IT DOES never claims it is an Auto-Validate run":whatTxt&&whatTxt.indexOf('Auto-Validate')<0,
          "a book row's WHAT IT DOES calls it a book run and says it pools several strategies and markets":whatTxt&&whatTxt.indexOf('Book run #')>=0&&whatTxt.indexOf('pooled')>=0
        },{rowsN:rows.length,nameTxt:nameTxt,whatSnippet:whatTxt.slice(0,200)});
      })();

      // -- g1_f11 (F11): archived runs are left out of the LEADERBOARD champion pick and the
      //    RUNBOARD pool, matching what Past Runs itself hides by default.
      __B(97)&&(function(){
        var A=dfxClone(FIX);A.id=String(+FIX.id+840001);A.strategy='ZARCHFAM_1_0.py';A.starred=false;A.archived=true;A.best_pnl_usd=999999;A.best_dd_usd=1;
        var B=dfxClone(FIX);B.id=String(+FIX.id+840002);B.strategy='ZARCHFAM_1_0.py';B.starred=false;B.archived=false;B.best_pnl_usd=1000;B.best_dd_usd=500;
        var W=dfxWin([A,B]);
        var c=doRender({c2Screen:'lead',c2Stage:'is',c2Rank:'net'},W);
        var row=d.querySelector('.c2-row[data-c2fam="ZARCHFAM_1_0"]');
        var big=row?row.querySelector('.c2-big,.c2-k.rk'):null;
        var bigTxt=big?dfxN(big.textContent):'';
        var c2=doRender({cmpMode:'board',rbSample:'is',rbRank:'net'},W,'cmp');
        var colIds=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');});
        dfxCase('g1_f11',[c,c2],{
          'renders OK':c==='OK'&&c2==='OK',
          "LEADERBOARD champion is the live run, not the archived one's bigger number":bigTxt.indexOf('999,999')<0,
          'RUNBOARD pool never shows the archived run as a column':colIds.indexOf(A.id)<0,
          'RUNBOARD pool still shows the live run':colIds.indexOf(B.id)>=0
        },{bigTxt:bigTxt,colIds:colIds});
      })();

      // -- g1_f12 (F12): family grouping falls back to the family-keyword table, which now
      //    matches ETFDIP, so several ETFDIP files pool into one family instead of one row
      //    per file name.
      __B(98)&&(function(){
        var A=dfxClone(FIX);A.id=String(+FIX.id+850001);A.strategy='ETFDIP_1_0.py';A.starred=false;
        var B=dfxClone(FIX);B.id=String(+FIX.id+850002);B.strategy='ETFDIP_2_3.py';B.starred=false;
        var W=dfxWin([A,B]);
        var c=doRender({c2Screen:'lead',c2Stage:'is',c2Rank:'net'},W);
        var rows=[].slice.call(d.querySelectorAll('.c2-row[data-c2fam]'));
        var famKeys=rows.map(function(x){return decodeURIComponent(x.getAttribute('data-c2fam')||'');});
        dfxCase('g1_f12',[c],{
          'renders OK':c==='OK',
          'two ETFDIP files pool into ONE family row (DIP since the v73.893 vocabulary), not two':famKeys.filter(function(k){return k==='DIP';}).length===1,
          'no leftover per-file ETFDIP_1_0 / ETFDIP_2_3 rows remain':famKeys.indexOf('ETFDIP_1_0')<0&&famKeys.indexOf('ETFDIP_2_3')<0
        },{famKeys:famKeys});
      })();

      // -- g2_f2 (F2): EXPLORE run rows, RUNBOARD FULL and PICK RUNS FULL all read the
      //    champion's own measured in-sample slice (gate_validate.ungated_is), never the
      //    whole-run-minus-walk-forward-minus-lockbox remainder, which mixed the fixed
      //    champion with the re-fitted folds - and dash with the true reason, never that
      //    remainder, when the run never saved the slice.
      __B(99)&&(function(){
        var A=dfxClone(FIX);A.id=String(+FIX.id+870001);A.strategy='ZGVIS_1_0.py';A.starred=false;
        var N=dfxClone(FIX);N.id=String(+FIX.id+870002);N.strategy='ZNOGVIS_1_0.py';N.starred=false;
        delete N.gate_validate.ungated_is;
        var gv=A.gate_validate.ungated_is;
        var wantPf=(+gv.profit_factor).toFixed(2),wantTr=(+gv.num_trades).toLocaleString();
        var W=dfxWin([A,N]);
        var c1=doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['is'],resAxis:'pf',resXAxis:'wr',c2Tbl:true},W);
        var hdr=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()]/g,'').trim();});
        function g2RowOf(id){return [].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return (t.textContent||'').indexOf('#'+id)>=0;})[0];}
        function g2CellOf(id,nm){var tr=g2RowOf(id),q=hdr.indexOf(nm);return (tr&&q>=0)?dfxN(tr.cells[q].textContent):null;}
        var expPf=g2CellOf(A.id,'PF'),expTr=g2CellOf(A.id,'TRADES');
        var c2=doRender({cmpMode:'board',rbSample:'full',cmpIds:[A.id,N.id]},W,'cmp');
        var colIds=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');});
        function g2RbCell(id,lbl){var i=colIds.indexOf(String(id)),cells=dfxRow(lbl);return (i>=0&&cells[i])?dfxCell(cells[i]):null;}
        var rbA=g2RbCell(A.id,'IS $'),rbN=g2RbCell(N.id,'IS $');
        var c3=doRender({cmpScope:'tot',cmpIds:[A.id,N.id]},W,'cmp');
        var prCells=dfxRow(String.fromCharCode(0x251c)+' in-sample $');
        var prA=prCells[0]?dfxCell(prCells[0]):null,prN=prCells[1]?dfxCell(prCells[1]):null;
        dfxCase('g2_f2',[c1,c2,c3],{
          'renders OK':c1==='OK'&&c2==='OK'&&c3==='OK',
          'EXPLORE run row IN-SAMPLE PF is the measured slice, not a remainder':expPf===wantPf,
          'EXPLORE run row IN-SAMPLE TRADES is the measured slice count':expTr===wantTr,
          'RUNBOARD FULL "IS $" reads the measured slice ($11k)':!!rbA&&rbA.v==='$11k',
          'RUNBOARD FULL "IS $" label drops the misleading REST suffix':dfxRow('IS $ '+String.fromCharCode(0xb7)+' REST').length===0,
          'RUNBOARD FULL "IS $" dashes with the true reason when the slice was never saved':!!rbN&&rbN.v===String.fromCharCode(0x2014)&&rbN.tip.indexOf('in-sample')>=0,
          'PICK RUNS FULL in-sample $ reads the same measured slice':!!prA&&prA.v.indexOf('11k')>=0,
          'PICK RUNS FULL in-sample $ dashes (never a remainder) when the slice was never saved':!!prN&&prN.v===String.fromCharCode(0x2014)
        },{expPf:expPf,expTr:expTr,rbA:rbA,rbN:rbN,prA:prA,prN:prN});
      })();

      // -- g2_f10 (F10): a Gate-Validate JOB TYPE run saves no validate block, so its curve
      //    (net) is the UNGATED whole-run backtest while best_pf/best_trades/best_dd_usd are
      //    the GATED headline pick - a different population. FULL PF/TRADES/DRAWDOWN must
      //    come from gate_validate.ungated_full (the same population as the curve), on both
      //    the LEADERBOARD and the OVERLAY table, never the gated headline beside the ungated
      //    net; IS must dash rather than annualise the gated headline over the whole run.
      __B(100)&&(function(){
        var G={id:String(+FIX.id+890001),strategy:'ZGVFULL_1_0.py',starred:false,instrument:'NQ',timeframe:'5m',
          timestamp:'2026-09-01 00:00',multiplier:20,date_from:'2010-01-01',date_to:'2026-01-01',
          scope:String.fromCharCode(0x1f6aa)+String.fromCharCode(0x1f9ed)+' Gate-Validate',
          best_pf:2.50,best_trades:34,best_pnl_usd:16000,best_dd_usd:2000,best_win_rate:50,
          equity:{cum:[0,2000,5000]},
          gate_validate:{ungated_full:{num_trades:600,total_pnl:5000,profit_factor:1.30,win_rate:32,max_drawdown:-400}}};
        var W=dfxWin([G]);
        var c1=doRender({c2Screen:'lead',c2Stage:'full',c2Rank:'pf'},W);
        var row=d.querySelector('.c2-row[data-c2fam]');
        var fullPfTxt=row?dfxN((row.querySelector('.c2-big,.c2-k.rk')||{}).textContent):null;
        var c2=doRender({c2Screen:'lead',c2Stage:'is',c2Rank:'pf'},W);
        var row2=d.querySelector('.c2-row[data-c2fam]');
        var isPfBig=row2?row2.querySelector('.c2-big,.c2-k.rk'):null;
        var isPfTxt=isPfBig?dfxN(isPfBig.textContent):null;
        var isPfTitle=isPfBig?(isPfBig.getAttribute('title')||''):'';
        var c3=doRender({c2Screen:'cmp',c2View:'ovl',c2Stage:'full',cmpIds:[G.id]},W);
        var ovlPfCells=dfxRow('PF');
        var ovlPfTxt=ovlPfCells[0]?dfxN(ovlPfCells[0].textContent):null;
        dfxCase('g2_f10',[c1,c2,c3],{
          'renders OK':c1==='OK'&&c2==='OK'&&c3==='OK',
          'LEADERBOARD FULL PF is the ungated_full reading, not the gated headline best_pf':fullPfTxt==='1.30',
          'LEADERBOARD IS dashes rather than annualise the gated headline over the whole run':isPfTxt===String.fromCharCode(0x2014),
          'LEADERBOARD IS dash names a real reason':isPfTitle.length>0,
          'the OVERLAY table FULL PF matches the LEADERBOARD, not best_pf':ovlPfTxt==='1.30'
        },{fullPfTxt:fullPfTxt,isPfTxt:isPfTxt,isPfTitle:isPfTitle,ovlPfTxt:ovlPfTxt});
      })();

      // -- g2_f3 (F3): a book's run report 1E KPI MATRIX builds IS / LB / TOTAL from the
      //    book's own pre_lockbox / lockbox / whole blocks - net, PF, trades, drawdown all
      //    measured, never a residual off a curve this run type never saves the windows for
      //    - and no WF column, since a book tunes nothing and never runs one.
      __B(101)&&(function(){
        function bkBlk(net,tr,wins,losses,wr,pf,dd){var gl=net/(pf-1),gw=pf*gl;
          return {total_pnl:net,num_trades:tr,wins:wins,losses:losses,win_rate:wr,profit_factor:pf,max_drawdown:dd,
            gross_win:gw,gross_loss:gl};}
        var pre=bkBlk(1395904,9085,3000,6085,33.02,1.49,34000);
        var lb=bkBlk(289811,622,200,422,32.15,1.56,28066);
        var whole=bkBlk(1685715,9707,3200,6507,32.97,1.50,36562);
        var B=dfxClone(FIX);B.id=String(+FIX.id+900001);B.strategy='BOOK: PROBE F3';B.starred=false;B.multiplier=1;
        B.best_pnl_usd=pre.total_pnl;B.best_pf=pre.profit_factor;B.best_trades=pre.num_trades;B.best_dd_usd=pre.max_drawdown;B.best_win_rate=pre.win_rate;
        B.book={name:'BOOK: PROBE F3',legs:[{strategy:FIX.strategy,weight:1}],whole:whole,pre_lockbox:pre,lockbox:lb,
          lockbox_from:'2025-06-30',date_from:'2010-06-07',date_to:'2026-08-13'};
        B.validate={verdict:'PASS',lockbox:{pnl:lb.total_pnl,pf:lb.profit_factor,trades:lb.num_trades,pass:true},book:true};
        delete B.top10_results;delete B.gate_validate;delete B.ml_gate;
        var W=dfxWin([B],"augurRunSel='"+B.id+"';");
        var c=doRender({},W,'runs');
        var ths=[].slice.call(d.querySelectorAll('#res-detail th[title]'));
        var bookIsTh=ths.filter(function(th){return (th.getAttribute('title')||'').indexOf('A book pools every leg over one window')>=0;})[0];
        var bookLbTh=ths.filter(function(th){return (th.getAttribute('title')||'').indexOf('the book')>=0&&(th.getAttribute('title')||'').indexOf('lockbox backtest')>=0;})[0];
        var bookTotTh=ths.filter(function(th){return (th.getAttribute('title')||'').indexOf('no walk-forward stage')>=0;})[0];
        var wfTh=ths.filter(function(th){return dfxN(th.textContent)==='WF';})[0];
        function colIndex(th){if(!th)return -1;var tr=th.closest('tr');return [].indexOf.call(tr.children,th);}
        var iIS=colIndex(bookIsTh),iLB=colIndex(bookLbTh),iTOT=colIndex(bookTotTh);
        function metricRow(lbl){var rows=[].slice.call(d.querySelectorAll('#res-detail tbody tr'));
          for(var i=0;i<rows.length;i++){var td=rows[i].children[0];if(td&&dfxN(td.textContent)===lbl)return rows[i];}
          return null;}
        function cellTitle(row,ci){if(!row||ci<0)return null;var td=row.children[ci];if(!td)return null;
          var sp=td.querySelector('[title]');return sp?sp.getAttribute('title'):null;}
        var netRow=metricRow('NET P&L'),ddRow=metricRow('DD'),pfRow=metricRow('PF'),trRow=metricRow('TRADES');
        var netIS=cellTitle(netRow,iIS),netLB=cellTitle(netRow,iLB),netTOT=cellTitle(netRow,iTOT);
        var pfTxt=function(row,ci){return (row&&row.children[ci])?dfxN(row.children[ci].textContent):null;};
        var pfIS=pfTxt(pfRow,iIS),pfTOT=pfTxt(pfRow,iTOT),trIS=pfTxt(trRow,iIS),trTOT=pfTxt(trRow,iTOT);
        dfxCase('g2_f3',[c],{
          'renders OK, #res-detail exists':c==='OK'&&!!d.getElementById('res-detail'),
          'the matrix has exactly three columns: IS, LB, TOTAL (no WF)':iIS>=0&&iLB>=0&&iTOT>=0&&!wfTh,
          'IS NET is the book\u2019s own pre_lockbox net, not a near-zero residual':netIS==='$1,395,904',
          'LB NET is the book\u2019s own lockbox net':netLB==='$289,811',
          'TOTAL NET is the book\u2019s own whole net, not the lockbox PF mislabelled':netTOT==='$1,685,715',
          'IS PF is measured (1.49), not dashed':pfIS==='1.49',
          'TOTAL PF is the whole-book PF (1.50), not the lockbox PF standing in for it':pfTOT==='1.50',
          'IS TRADES is the pre-lockbox count (9,085), not a lockbox-only count':trIS==='9,085',
          'TOTAL TRADES is the whole-book count (9,707)':trTOT==='9,707'
        },{iIS:iIS,iLB:iLB,iTOT:iTOT,hasWf:!!wfTh,netIS:netIS,netLB:netLB,netTOT:netTOT,pfIS:pfIS,pfTOT:pfTOT,trIS:trIS,trTOT:trTOT});
      })();

      // -- g2_f13 (F13): EXPLORE must not rebuild a book's Sharpe/Sortino from the thinned
      //    saved curve - the engine never measures either for a book (book.whole /
      //    book.lockbox carry neither), and the curve is thinned for storage, so an estimate
      //    off it reads nothing like a true measurement and, unmarked, took the top ranks.
      //    OVERLAY and RUNBOARD already dash a book's Sharpe/Sortino outright; EXPLORE must
      //    dash with the same reason, not estimate off the curve.
      __B(102)&&(function(){
        function bkBlk(net,tr,wins,losses,wr,pf,dd){var gl=net/(pf-1),gw=pf*gl;
          return {total_pnl:net,num_trades:tr,wins:wins,losses:losses,win_rate:wr,profit_factor:pf,max_drawdown:dd,
            gross_win:gw,gross_loss:gl};}
        var pre=bkBlk(500000,3000,1000,2000,33.33,1.45,40000);
        var lb=bkBlk(120000,700,230,470,32.86,1.40,20000);
        var whole=bkBlk(620000,3700,1230,2470,33.24,1.44,45000);
        var eq=[0,20000,15000,35000,50000,30000,60000,80000,70000,100000,120000,110000,140000,160000,150000,180000,200000,190000,220000,240000];
        var B=dfxClone(FIX);B.id=String(+FIX.id+910001);B.strategy='BOOK: PROBE F13';B.starred=false;B.multiplier=1;
        B.best_pnl_usd=pre.total_pnl;B.best_pf=pre.profit_factor;B.best_trades=pre.num_trades;B.best_dd_usd=pre.max_drawdown;B.best_win_rate=pre.win_rate;
        B.book={name:'BOOK: PROBE F13',legs:[{strategy:FIX.strategy,weight:1}],whole:whole,pre_lockbox:pre,lockbox:lb,
          lockbox_from:'2022-01-01',date_from:'2010-01-01',date_to:'2025-01-01'};
        B.validate={verdict:'PASS',equity:eq,lb_idx:15,lockbox:{pnl:lb.total_pnl,pf:lb.profit_factor,trades:lb.num_trades,pass:true},book:true};
        delete B.top10_results;delete B.gate_validate;delete B.ml_gate;
        var W=dfxWin([B]);
        function hdrOf(){return [].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()]/g,'').trim();});}
        function rowOf(id){return [].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return (t.textContent||'').indexOf('#'+id)>=0;})[0];}
        function cellTitleAt(tr,q){var td=tr&&tr.cells[q];if(!td)return null;var sp=td.querySelector('[title]');return sp?sp.getAttribute('title'):null;}
        function read(segs){
          var c=doRender({c2Screen:'explore',resSrc:'all',resSegs:segs,resCols:'all',resAxis:'pf',resXAxis:'wr',c2Tbl:true},W);
          var h=hdrOf(),tr=rowOf(B.id);
          var qSh=h.indexOf('SHARPE'),qSo=h.indexOf('SORTINO');
          return {call:c,sh:(tr&&qSh>=0)?dfxN(tr.cells[qSh].textContent):null,so:(tr&&qSo>=0)?dfxN(tr.cells[qSo].textContent):null,
            shTip:cellTitleAt(tr,qSh),soTip:cellTitleAt(tr,qSo)};}
        var isR=read(['is']),lbR=read(['lb']),allR=read(['is','wf','lb']);
        var wantReason='A book adds up the trades of several strategies; no ';
        dfxCase('g2_f13',[isR.call,lbR.call,allR.call],{
          'renders OK':isR.call==='OK'&&lbR.call==='OK'&&allR.call==='OK',
          'IN-SAMPLE SHARPE dashes rather than estimate off the thinned curve':isR.sh===String.fromCharCode(0x2014),
          'IN-SAMPLE SORTINO dashes too':isR.so===String.fromCharCode(0x2014),
          'IN-SAMPLE dash names the real reason (a book saves neither)':(isR.shTip||'').indexOf(wantReason)>=0,
          'LOCKBOX SHARPE dashes rather than estimate off the thinned curve':lbR.sh===String.fromCharCode(0x2014),
          'LOCKBOX SORTINO dashes too':lbR.so===String.fromCharCode(0x2014),
          'ALL THREE (whole run) SHARPE dashes rather than estimate off the thinned curve':allR.sh===String.fromCharCode(0x2014),
          'ALL THREE (whole run) SORTINO dashes too':allR.so===String.fromCharCode(0x2014)
        },{isR:isR,lbR:lbR,allR:allR});
      })();

      // -- g2_f18 (F18): a champion whose own window covers under two years must sink below
      //    every full-length champion on the LEADERBOARD family list and in COMPARE CHAMPIONS'
      //    own TOP 10 pick - it still shows (RUNBOARD's own rule: a short sample is a caveat,
      //    not a disqualifier here) but it must never rank above a full-length run just because
      //    a near-zero drawdown inflated its ratio, and it must carry a mark saying why.
      __B(103)&&(function(){
        var A=dfxClone(FIX);A.id=String(+FIX.id+920001);A.strategy='ZLONGYR_1_0.py';A.starred=false;
        var B=dfxClone(FIX);B.id=String(+FIX.id+920002);B.strategy='ZSHORTYR_1_0.py';B.starred=false;
        B.date_from='2026-05-10';B.date_to='2026-05-28';   // 18 days, the real #42 evidence from the audit
        delete B.validate.equity;delete B.equity;
        B.best_pnl_usd=5000000;B.validate.total_dd=-200;B.validate.total_trades=500;B.validate.total_win_rate=90;
        var W=dfxWin([A,B]);
        var c1=doRender({c2Screen:'lead',c2Stage:'full',c2Rank:'mar'},W);
        function famOrder(){return [].map.call(d.querySelectorAll('.c2-row[data-c2fam]'),function(x){return decodeURIComponent(x.getAttribute('data-c2fam')||'');});}
        var order=famOrder();
        var iA=order.indexOf('ZLONGYR_1_0'),iB=order.indexOf('ZSHORTYR_1_0');
        function pillTitleFor(fk){var row=[].filter.call(d.querySelectorAll('.c2-row[data-c2fam]'),function(x){return decodeURIComponent(x.getAttribute('data-c2fam')||'')===fk;})[0];
          if(!row)return null;var pills=[].slice.call(row.querySelectorAll('.c2-pill'));
          var p=pills.filter(function(x){return (x.textContent||'').indexOf('short window')>=0;})[0];
          return p?p.getAttribute('title'):null;}
        var bPill=pillTitleFor('ZSHORTYR_1_0'),aPill=pillTitleFor('ZLONGYR_1_0');
        var c2=doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'champ',c2Stage:'full',c2Rank:'mar'},W);
        var champOrder=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');});
        var jA=champOrder.indexOf(A.id),jB=champOrder.indexOf(B.id);
        // F18 fix (repair round): column ORDER already sank the short-window champion, but the
        //   per-row BEST mark (bold + "best of the picked runs on this row") is a SEPARATE
        //   mechanism and used to still land on it regardless of order - checked here on MAR,
        //   the row named in the audit evidence.
        function marBestCol(){var cells=dfxRow('MAR');for(var i2=0;i2<cells.length;i2++){
          var b=cells[i2].querySelector('[title="best of the picked runs on this row"]');if(b)return i2;}return -1;}
        var marBestIdx=marBestCol();
        // TOP RUNS (BEST), ranked on MAR - the LEADERBOARD's own top-runs strip.
        var c3=doRender({c2Screen:'lead',c2Stage:'full',c2Rank:'mar',c2Top:'best'},W);
        function topRunsOrder(){return [].map.call(d.querySelectorAll('[data-c2run]'),function(x){return x.getAttribute('data-c2run');});}
        var topOrder=topRunsOrder();
        dfxCase('g2_f18',[c1,c2,c3],{
          'renders OK':c1==='OK'&&c2==='OK'&&c3==='OK',
          'both strategies appear on the LEADERBOARD':iA>=0&&iB>=0,
          'the 18-day run sinks BELOW the full-length one on the LEADERBOARD despite its far larger MAR':iA<iB,
          'the 18-day run carries a short-window mark naming a real reason':!!bPill&&bPill.length>0,
          'the full-length run carries no such mark':aPill===null,
          'both champions appear in COMPARE CHAMPIONS':jA>=0&&jB>=0,
          'COMPARE CHAMPIONS ranks the 18-day champion BELOW the full-length one too':jA<jB,
          'COMPARE CHAMPIONS: the MAR best-in-row mark goes to the full-length column, not the short-window one':marBestIdx>=0&&marBestIdx===jA,
          'TOP RUNS (BEST) puts the full-length run ahead of the short-window one on MAR':topOrder.indexOf(A.id)>=0&&topOrder.indexOf(B.id)>=0&&topOrder.indexOf(A.id)<topOrder.indexOf(B.id)
        },{iA:iA,iB:iB,bPill:bPill,aPill:aPill,jA:jA,jB:jB,champOrder:champOrder,marBestIdx:marBestIdx,topOrder:topOrder});
      })();

      // == g3-books-picks: Book flags and PICK RUNS marks/tiles (F4, F8, F9, F22) ==

      // -- g3_f4 (F4): the ORB look-ahead badge (and its always-on note) must flag only the
      //    touch-entry ORB family - ORB_2_0, ORB_3_0 to ORB_3_3 and their forks, ORB_3_1_125 but
      //    not its fixed close-confirmed fork _125C - never the legal ORB_3_6 line, on both the
      //    RUNBOARD books tile and the native BOOKS view, and "CHAMPION included" must be gone.
      __B(104)&&(function(){
        function mkBook(idOff,name,legNames){
          var B=dfxClone(FIX);B.id=String(+FIX.id+idOff);B.strategy=name;B.starred=false;
          B.best_pnl_usd=250000;B.best_dd_usd=30000;B.multiplier=20;
          B.book={name:name,legs:legNames.map(function(n){return {strategy:n,weight:1};}),
            whole:{total_pnl:320000,max_drawdown:32000},pre_lockbox:{total_pnl:250000,max_drawdown:30000},
            lockbox:{total_pnl:70000,num_trades:400,win_rate:44.5,profit_factor:1.4,max_drawdown:25000},
            slices_held:8,slices_n:8,lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
          B.validate={verdict:'PASS',lockbox:{pnl:70000,pf:1.4,trades:400,pass:true},book:true};
          return B;
        }
        var LEGAL=mkBook(931001,'BOOK: G3F4 LEGAL',['ORB_3_6_C2.py','ENGUQ_1_0.py']);
        var FLAGGED=mkBook(931002,'BOOK: G3F4 FLAGGED',['ORB_3_0.py','ENGUQ_1_0.py']);
        var FIXEDFORK=mkBook(931003,'BOOK: G3F4 FIXEDFORK',['ORB_3_1_125C.py','ENGUQ_1_0.py']);
        var STILLBAD=mkBook(931004,'BOOK: G3F4 STILLBAD',['ORB_3_1_125.py','ENGUQ_1_0.py']);
        var W=dfxWin([LEGAL,FLAGGED,FIXEDFORK,STILLBAD]);
        var calls=[];
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full'},W));
        var rbTxt=dfxN(d.body.innerText||'');
        function rbBadged(id){var row=d.querySelector('tr[data-rank-run="'+id+'"]');return !!(row&&/ORB leg/.test(row.textContent||''));}
        var rb={legal:rbBadged(LEGAL.id),flagged:rbBadged(FLAGGED.id),fixedfork:rbBadged(FIXEDFORK.id),stillbad:rbBadged(STILLBAD.id)};
        var rbNoteGone=rbTxt.indexOf('CHAMPION included')<0;
        calls.push(doRender({c2Screen:'cmp',c2View:'books',c2Stage:'full'},W));
        var bkTxt=dfxN(d.body.innerText||'');
        function bkBadged(id){var row=d.querySelector('tr[data-c2run="'+id+'"]');return !!(row&&/ORB leg/.test(row.textContent||''));}
        var bk={legal:bkBadged(LEGAL.id),flagged:bkBadged(FLAGGED.id),fixedfork:bkBadged(FIXEDFORK.id),stillbad:bkBadged(STILLBAD.id)};
        var bkNoteGone=bkTxt.indexOf('CHAMPION included')<0;
        dfxCase('g3_f4',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'RUNBOARD: the legal ORB 3.6 leg carries no badge':!rb.legal,
          'RUNBOARD: a touch-entry ORB leg (3.0) carries the badge':rb.flagged,
          'RUNBOARD: the fixed close-confirmed 3.1_125C fork carries no badge':!rb.fixedfork,
          'RUNBOARD: the still-open 3.1_125 fork carries the badge':rb.stillbad,
          'RUNBOARD: the always-on CHAMPION-included note is gone':rbNoteGone,
          'BOOKS: the legal ORB 3.6 leg carries no badge':!bk.legal,
          'BOOKS: a touch-entry ORB leg (3.0) carries the badge':bk.flagged,
          'BOOKS: the fixed close-confirmed 3.1_125C fork carries no badge':!bk.fixedfork,
          'BOOKS: the still-open 3.1_125 fork carries the badge':bk.stillbad,
          'BOOKS: the always-on CHAMPION-included note is gone':bkNoteGone
        },{rb:rb,bk:bk});
      })();

      // -- g3_f8 (F8): PICK RUNS "Max DD" (IS) and "Max DD (in-sample)" (FULL) must compare the
      //    ABSOLUTE drawdown - smallest wins - and a missing drawdown must dash and never win.
      //    A book saves its drawdown positive and a single run saves it negative; before the
      //    fix the raw signed value was ranked with 'max', so any picked book always won.
      __B(105)&&(function(){
        var BK=dfxClone(FIX);BK.id=String(+FIX.id+941001);BK.strategy='BOOK: G3F8';BK.starred=false;
        BK.best_dd_usd=36562.4;
        BK.book={legs:[{strategy:FIX.strategy}],whole:{total_pnl:1,max_drawdown:1},
          pre_lockbox:{total_pnl:1,max_drawdown:1},
          lockbox:{total_pnl:1,num_trades:1,win_rate:1,profit_factor:1,max_drawdown:1},
          lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
        BK.validate={verdict:'PASS',lockbox:{pnl:1,pf:1,trades:1,pass:true},book:true};
        var SMALL=dfxClone(FIX);SMALL.id=String(+FIX.id+941002);SMALL.strategy='ZG3F8SMALL_1_0.py';SMALL.starred=false;SMALL.best_dd_usd=-14297.8;
        var BIG=dfxClone(FIX);BIG.id=String(+FIX.id+941003);BIG.strategy='ZG3F8BIG_1_0.py';BIG.starred=false;BIG.best_dd_usd=-53925;
        var NONE=dfxClone(FIX);NONE.id=String(+FIX.id+941004);NONE.strategy='ZG3F8NONE_1_0.py';NONE.starred=false;delete NONE.best_dd_usd;
        var ids=[BK.id,SMALL.id,BIG.id,NONE.id];
        var W=dfxWin([BK,SMALL,BIG,NONE]);
        function cellOf(td){return {v:dfxN(td.textContent),best:/color:var\(--green\)/.test(td.getAttribute('style')||'')};}
        var calls=[],res={};
        calls.push(doRender({c2Screen:'cmp',c2View:'runs',c2Stage:'is',cmpIds:ids},W));
        res.is=dfxRow('Max DD').map(cellOf);
        calls.push(doRender({c2Screen:'cmp',c2View:'runs',c2Stage:'full',cmpIds:ids},W));
        res.full=dfxRow('Max DD (in-sample)').map(cellOf);
        function chk(cells){
          return {n4:cells.length===4,
            bookAbs:!!cells[0]&&cells[0].v==='$37k',
            smallAbs:!!cells[1]&&cells[1].v==='$14k',
            bigAbs:!!cells[2]&&cells[2].v==='$54k',
            noneDash:!!cells[3]&&cells[3].v==='—',
            smallestWins:!!cells[1]&&cells[1].best===true,
            bookNotBest:!!cells[0]&&cells[0].best!==true,
            noneNotBest:!!cells[3]&&cells[3].best!==true};
        }
        var ci=chk(res.is),cf=chk(res.full);
        dfxCase('g3_f8',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'IS: four cells, all printed as positive dollar amounts':ci.n4&&ci.bookAbs&&ci.smallAbs&&ci.bigAbs,
          'IS: a missing drawdown dashes':ci.noneDash,
          'IS: the smallest ABSOLUTE drawdown wins, not the books positive sign':ci.smallestWins&&ci.bookNotBest,
          'IS: the missing figure never wins':ci.noneNotBest,
          'FULL: four cells, all printed as positive dollar amounts':cf.n4&&cf.bookAbs&&cf.smallAbs&&cf.bigAbs,
          'FULL: a missing drawdown dashes':cf.noneDash,
          'FULL: the smallest ABSOLUTE drawdown wins, not the books positive sign':cf.smallestWins&&cf.bookNotBest,
          'FULL: the missing figure never wins':cf.noneNotBest
        },{is:res.is.map(function(x){return x.v+(x.best?' [BEST]':'');}),full:res.full.map(function(x){return x.v+(x.best?' [BEST]':'');})});
      })();

      // -- g3_f9 (F9): the PICK RUNS NET P&L tile must follow STAGE (TOTAL/LB/WF/IS) instead of
      //    always showing the in-sample tuning-score money labelled "whole-run", and a missing
      //    figure must dash instead of printing $0.
      __B(106)&&(function(){
        var F0=dfxClone(FIX);
        var E=dfxClone(FIX);E.id=String(+FIX.id+951001);E.strategy='ZG3F9EMPTY_1_0.py';E.starred=false;
        delete E.best_pnl_usd;delete E.top10_results;delete E.validate.lockbox;
        var ids=[String(F0.id),E.id];
        var W=dfxWin([F0,E]);
        function tileInfo(){
          var lbl=[].filter.call(d.querySelectorAll('.lbl'),function(e){return (e.textContent||'').indexOf('NET P&L')===0;})[0];
          if(!lbl)return null;
          var span=lbl.querySelector('span');
          var bars=lbl.nextElementSibling;
          var rows=bars?[].slice.call(bars.children):[];
          return {label:span?dfxN(span.textContent):null,
            vals:rows.map(function(row){var sp=row.querySelectorAll('span');return sp.length?dfxN(sp[sp.length-1].textContent):null;})};
        }
        var calls=[],res={};
        ['is','wf','lb','full'].forEach(function(st){
          calls.push(doRender({c2Screen:'cmp',c2View:'runs',c2Stage:st,cmpIds:ids},W));
          res[st]=tileInfo();
        });
        dfxCase('g3_f9',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'IS labelled in-sample (tuning), not whole-run':!!res.is&&/in-sample/i.test(res.is.label||'')&&!/whole-run/i.test(res.is.label||''),
          'IS reads the tuning-score money ($65,427, the fixtures best_pnl_usd)':!!res.is&&res.is.vals[0]==='$65,427',
          'IS: a run with no tuning score dashes, not $0':!!res.is&&res.is.vals[1]==='—',
          'WF labelled walk-forward':!!res.wf&&/walk-forward/i.test(res.wf.label||''),
          'WF reads a different figure than IS (the walk-forward net, not the tuning score)':!!res.wf&&!!res.is&&res.wf.vals[0]!==res.is.vals[0]&&res.wf.vals[0]!=='—',
          'WF: a run with no saved folds dashes, not $0':!!res.wf&&res.wf.vals[1]==='—',
          'LB labelled lockbox':!!res.lb&&/lockbox/i.test(res.lb.label||''),
          'LB reads a different figure than IS (the lockbox net, not the tuning score)':!!res.lb&&!!res.is&&res.lb.vals[0]!==res.is.vals[0]&&res.lb.vals[0]!=='—',
          'LB: a run with no saved lockbox dashes, not $0':!!res.lb&&res.lb.vals[1]==='—',
          'FULL labelled whole-run':!!res.full&&/whole-run/i.test(res.full.label||''),
          'FULL reads a different figure than IS (the whole-run total, not the tuning score)':!!res.full&&!!res.is&&res.full.vals[0]!==res.is.vals[0]
        },res);
      })();

      // -- g3_f22 (F22, NaN part only): PICK RUNS Robustness must print a dash with a reason for
      //    a book (its validate block saves no per-gate pass count) instead of the literal text
      //    "NaN", and GROUP mode must order every group - book or strategy - by the CHAMPIONS
      //    book rule (crown, then robustness / pre-lockbox net over drawdown, then money)
      //    instead of a raw scoreRun difference, which is NaN-vs-NaN for two book groups.
      __B(107)&&(function(){
        var calls=[],res={};
        // -- Robustness dash-with-reason, IS and FULL --
        var BK=dfxClone(FIX);BK.id=String(+FIX.id+961001);BK.strategy='BOOK: G3F22 ROB';BK.starred=false;
        BK.book={legs:[{strategy:FIX.strategy}],whole:{total_pnl:1,max_drawdown:1},
          pre_lockbox:{total_pnl:1,max_drawdown:1},
          lockbox:{total_pnl:1,num_trades:1,win_rate:1,profit_factor:1,max_drawdown:1},
          lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
        BK.validate={verdict:'PASS',lockbox:{pnl:1,pf:1,trades:1,pass:true},book:true};
        var robIds=[String(FIX.id),BK.id];
        var Wr=dfxWin([dfxClone(FIX),BK]);
        calls.push(doRender({c2Screen:'cmp',c2View:'runs',c2Stage:'is',cmpIds:robIds},Wr));
        res.robIs=dfxRow('Robustness').map(dfxCell);
        calls.push(doRender({c2Screen:'cmp',c2View:'runs',c2Stage:'full',cmpIds:robIds},Wr));
        res.robFull=dfxRow('Robustness').map(dfxCell);
        // -- GROUP order: two book-only groups (distinct _labOf labels via distinct file-style
        //    strategy strings), inserted LOW-before-HIGH (LOW gets the larger id so the
        //    id-descending picker pool visits it first) so a stable, order-preserving sort over
        //    an always-NaN comparator would leave the WRONG book (LOW) on top. --
        function mkBook2(idOff,name,net,dd,leg){
          var B=dfxClone(FIX);B.id=String(+FIX.id+idOff);B.strategy=name;B.starred=false;
          B.book={legs:[{strategy:leg}],whole:{total_pnl:net,max_drawdown:dd},
            pre_lockbox:{total_pnl:net,max_drawdown:dd},
            lockbox:{total_pnl:1,num_trades:1,win_rate:1,profit_factor:1,max_drawdown:1},
            lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
          B.validate={verdict:'PASS',lockbox:{pnl:1,pf:1,trades:1,pass:true},book:true};
          return B;
        }
        var HIGH=mkBook2(962001,'ZBKHI_1_0.py',300000,10000,'ORB_1_0.py');   // pre-lockbox net / dd = 30 - the real champions-rule winner
        var LOW=mkBook2(962002,'ZBKLO_1_0.py',50000,10000,'ENGUQ_1_0.py');     // pre-lockbox net / dd = 5
        var Wg=dfxWin([LOW,HIGH]);   // insertion order LOW, HIGH; LOW.id > HIGH.id so the id-sorted pool visits LOW first
        calls.push(doRender({c2Screen:'cmp',c2View:'runs',cmpGroup:true,cmpIds:[LOW.id]},Wg));
        // read the actual GROUP header rows in DOM order - not raw page HTML, which also lists
        //   every strategy label in a <select> filter built off the unsorted run pool and would
        //   give a false pass/fail unrelated to gs.sort.
        var grpTxt=[].map.call(d.querySelectorAll('[data-cmpgrp]'),function(e){return e.textContent||'';});
        var jHigh=grpTxt.findIndex(function(s){return s.indexOf('BOOK ORB')>=0;});
        var jLow=grpTxt.findIndex(function(s){return s.indexOf('BOOK ENGU')>=0;});
        var highBeforeLow=(jHigh>=0&&jLow>=0&&jHigh<jLow);
        dfxCase('g3_f22',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'IS Robustness: a normal run still reads a real number':!!res.robIs[0]&&/^[0-9]+$/.test(res.robIs[0].v),
          'IS Robustness: the book reads a dash, never the text NaN':!!res.robIs[1]&&res.robIs[1].v==='—'&&res.robIs[1].v.indexOf('NaN')<0,
          'IS Robustness: the books dash carries a reason on hover':!!res.robIs[1]&&res.robIs[1].tip.length>0,
          'FULL Robustness: a normal run still reads a real number':!!res.robFull[0]&&/^[0-9]+$/.test(res.robFull[0].v),
          'FULL Robustness: the book reads a dash, never the text NaN':!!res.robFull[1]&&res.robFull[1].v==='—'&&res.robFull[1].v.indexOf('NaN')<0,
          'FULL Robustness: the books dash carries a reason on hover':!!res.robFull[1]&&res.robFull[1].tip.length>0,
          'GROUP: the book with the better pre-lockbox net over drawdown (CHAMPIONS rule) is listed first':highBeforeLow
        },{robIs:res.robIs.map(function(x){return x.v;}),robFull:res.robFull.map(function(x){return x.v;}),jHigh:jHigh,jLow:jLow,grpTxt:grpTxt});
      })();

      // ============================================================================
      // g4-charts (F5, F15, F16, F17, F19, F20, F21): chart dates, full-screen view,
      // +ADD, EXPLORE hovers. Built on top of g1/g2/g3's fixtures and helpers.
      // ============================================================================

      // -- g4_f5 (F5): RUNBOARD 1A FUNNEL on LB/IS must slice the curve to ITS OWN calendar
      //    span (the lockbox door to date_to on LB; date_from to the lockbox door on IS)
      //    instead of the whole run's [date_from,date_to], and the key's ending $ must read
      //    the table's own stage figure (_netOf), marked ~, instead of the raw endpoint of
      //    a downsampled, differently-anchored curve slice.
      //    REPAIR ROUND additions: the IS half only got half-fixed (span still ran to the
      //    lockbox door, and the key still printed best_pnl_usd, a DIFFERENT overlapping
      //    window) -- the IS span must end at the first walk-forward fold instead, and its
      //    key must read the slice's own endpoint, not a swapped-in table figure. --
      __B(108)&&(function(){
        var calls=[],res={};
        function lbSeries(){
          var raw=w.eval("JSON.stringify((window._cmpEqxSeries||[]).map(function(s){return {id:s.id,span:s.span||null,keyEnd:(s.keyEnd==null?null:s.keyEnd),keyApx:!!s.keyApx};}))");
          var arr=JSON.parse(raw);
          for(var i=0;i<arr.length;i++){if(String(arr[i].id)===String(FIX.id))return arr[i];}
          return {};
        }
        calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',cmpIds:[String(FIX.id)]}, FIX_WIN, 'cmp'));
        var sLb=lbSeries();res.lbSpan=sLb.span;res.lbKeyEnd=sLb.keyEnd;res.lbKeyApx=sLb.keyApx;
        var keyRowLb=d.querySelector('.cmpovl-key [data-ovltog="'+FIX.id+'"]');
        res.lbKeyText=keyRowLb?dfxN(keyRowLb.textContent):null;
        res.lbKeyTilde=!!(res.lbKeyText&&res.lbKeyText.indexOf('~')>=0);
        var lbYrsM=/\xb7 ([0-9.]+)y/.exec(res.lbKeyText||'');res.lbKeyYrs=lbYrsM?+lbYrsM[1]:null;
        var expBtn=d.querySelector('[data-cmpexpand]');
        res.hasExpandBtn=!!expBtn;
        if(expBtn&&expBtn.onclick)expBtn.onclick();
        try{w.dispatchEvent(new w.Event('resize'));}catch(_rf){}
        var dateLabels=[].map.call(d.querySelectorAll('#ceqx-svg text[font-size="7.5"]'),function(t){return t.textContent||'';});
        res.fsFirstLabel=dateLabels[0]||null;
        var fsYm=/\/(\d{2})$/.exec(res.fsFirstLabel||'');res.fsFirstYear=fsYm?(2000+ +fsYm[1]):null;
        var fsClose=d.querySelector('#ceqx-close');if(fsClose&&fsClose.onclick)fsClose.onclick();
        calls.push(doRender({cmpMode:'board',rbSample:'is',rbRank:'mar',cmpIds:[String(FIX.id)]}, FIX_WIN, 'cmp'));
        var sIs=lbSeries();res.isSpan=sIs.span;res.isKeyEnd=sIs.keyEnd;res.isKeyApx=sIs.keyApx;
        var keyRowIs=d.querySelector('.cmpovl-key [data-ovltog="'+FIX.id+'"]');
        res.isKeyText=keyRowIs?dfxN(keyRowIs.textContent):null;
        res.isKeyTilde=!!(res.isKeyText&&res.isKeyText.indexOf('~')>=0);
        // 2026-09-28: FIX qualifies for the warm-lockbox swap (_lbWarmOf) - its LB stage now
        //   reads gate_validate.ungated_lockbox instead of its own cold validate.lockbox, so
        //   the key's expected endpoint must follow the same reading.
        var _fixGv=(FIX.gate_validate&&FIX.gate_validate.ungated_lockbox)||null;
        var expLbNet=_fixGv?(_fixGv.total_pnl*(FIX.multiplier||20)):(FIX.validate.lockbox.pnl*(FIX.multiplier||20));
        var expIsNet=FIX.best_pnl_usd;
        var _folds=(FIX.top10_results||[]).filter(function(f){return f&&f.fold!=null&&(+f.test_bars>0);}).sort(function(a,b){return a.fold-b.fold;});
        var _tr0=+_folds[0].train_bars||0,_tbSum=_folds.reduce(function(s,f){return s+(+f.test_bars||0);},0);
        var _frac0=_tr0/(_tr0+_tbSum);
        var _dp=function(s){var m=/^([0-9]{4})-([0-9]{2})-([0-9]{2})/.exec(String(s||''));return m?+new Date(+m[1],+m[2]-1,+m[3]):Date.parse(s||'');};
        var _t0=_dp(FIX.date_from),_tLb=_dp(FIX.validate.lockbox.from);
        var _expIsEndMs=_t0+_frac0*(_tLb-_t0);
        var _p2=function(n){return n<10?('0'+n):(''+n);};
        var _expIsEndD=new Date(_expIsEndMs);
        var expIsEnd=_expIsEndD.getFullYear()+'-'+_p2(_expIsEndD.getMonth()+1)+'-'+_p2(_expIsEndD.getDate());
        var BK=dfxClone(FIX);BK.id=+FIX.id+969001;BK.strategy='BOOK G5: NOISE + ORB';BK.starred=false;BK.multiplier=1;
        delete BK.date_from;delete BK.date_to;
        BK.book={name:BK.strategy,legs:[{strategy:'NOISE_1_0.py',weight:1},{strategy:'ORB_1_0.py',weight:1}],
          whole:{total_pnl:300000,max_drawdown:20000,num_trades:2000,profit_factor:1.3},
          pre_lockbox:{total_pnl:250000,max_drawdown:18000},
          lockbox:{total_pnl:70000,num_trades:400,win_rate:44.5,profit_factor:1.4,max_drawdown:9000},
          lockbox_from:'2025-06-30',date_from:'2010-06-07',date_to:'2026-08-12'};
        BK.validate={verdict:'PASS',lockbox:{pnl:70000,pf:1.4,trades:400,pass:true},book:true,
          equity:FIX.validate.equity.slice(),lb_idx:FIX.validate.lb_idx};
        calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'net'}, dfxWin([FIX,BK]), 'cmp'));
        var rawBk=w.eval("JSON.stringify((window._cmpEqxSeries||[]).map(function(s){return {id:s.id,span:s.span||null};}))");
        var arrBk=JSON.parse(rawBk);
        function findSpan(bid){for(var i=0;i<arrBk.length;i++){if(String(arrBk[i].id)===String(bid))return arrBk[i].span;}return null;}
        res.bkSpan=findSpan(BK.id);
        res.fixSpanWithBook=findSpan(FIX.id);
        dfxCase('g4_f5',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'LB slice gets its OWN span, not the whole run (does not start at date_from)':Array.isArray(res.lbSpan)&&res.lbSpan.length===2&&res.lbSpan[0]!==FIX.date_from,
          'LB span starts at the saved lockbox door':Array.isArray(res.lbSpan)&&String(res.lbSpan[0]).slice(0,10)===FIX.validate.lockbox.from,
          'LB span ends at date_to':Array.isArray(res.lbSpan)&&String(res.lbSpan[1]).slice(0,10)===FIX.date_to,
          'LB key reads the table figure for lockbox net, not the raw curve tail':res.lbKeyEnd!=null&&Math.abs(res.lbKeyEnd-expLbNet)<1,
          'LB key is marked approximate (sourced from the table, not the drawn slice)':res.lbKeyApx===true,
          'LB key row shows the ~ mark on screen':res.lbKeyTilde,
          'LB key years read the SLICE span (about 1.5y), not the whole 16-year run':res.lbKeyYrs!=null&&res.lbKeyYrs>0.5&&res.lbKeyYrs<3,
          'IS slice gets its OWN span, not the whole run (does not run out to date_to)':Array.isArray(res.isSpan)&&res.isSpan.length===2&&res.isSpan[1]!==FIX.date_to,
          'IS span starts at date_from':Array.isArray(res.isSpan)&&String(res.isSpan[0]).slice(0,10)===FIX.date_from,
          'IS span ends at the first walk-forward fold, not the lockbox door':Array.isArray(res.isSpan)&&String(res.isSpan[1]).slice(0,10)===expIsEnd,
          'IS span end is well before the lockbox door (the fold, not the door)':Array.isArray(res.isSpan)&&String(res.isSpan[1]).slice(0,10)!==FIX.validate.lockbox.from,
          'IS key does NOT read best_pnl_usd (a different, overlapping tuning-score window)':res.isKeyEnd==null,
          'IS key is NOT marked approximate (it is the slice line own endpoint, not a swapped-in table figure)':res.isKeyApx===false,
          'IS key row shows no ~ mark on screen':!res.isKeyTilde,
          'a BOOK gets a real LB span from its own lockbox_from, not null':Array.isArray(res.bkSpan)&&res.bkSpan.length===2,
          'a BOOK LB span starts at its own book.lockbox_from':Array.isArray(res.bkSpan)&&String(res.bkSpan[0]).slice(0,10)===BK.book.lockbox_from,
          'a BOOK LB span ends at its own book.date_to':Array.isArray(res.bkSpan)&&String(res.bkSpan[1]).slice(0,10)===BK.book.date_to,
          'with a book on the board, the OTHER run keeps its own short LB span':Array.isArray(res.fixSpanWithBook)&&res.fixSpanWithBook.length===2&&res.fixSpanWithBook[0]!==FIX.date_from,
          'fullscreen: the LB slice keeps its own span (earliest x-axis date is 2025 or later)':res.fsFirstYear!=null&&res.fsFirstYear>=2025
        },res);
      })();

      // -- g4_f15 (F15): OVERLAY / PICK RUNS / RUNBOARD FULL must place the lockbox door at
      //    its own saved calendar date, not spread evenly across [date_from,date_to] as if
      //    the curve's points were dated one per day. Checked by reading each series' OWN
      //    pts[li].x AFTER cmpOvlMount has run (cmpOvlMount mutates the series objects in
      //    place, so window._cmpEqxSeries[i].pts is the real drawn geometry, not a re-derived
      //    guess). --
      __B(109)&&(function(){
        var calls=[],res={};
        function doorInfo(){
          var raw=w.eval("JSON.stringify((window._cmpEqxSeries||[]).map(function(s){return {id:s.id,li:s.li,n:(s.pts?s.pts.length:((s.eq&&s.eq.length)||0)),doorX:(s.pts&&s.li!=null&&s.pts[s.li])?s.pts[s.li].x:null};}))");
          var arr=JSON.parse(raw);
          for(var i=0;i<arr.length;i++){if(String(arr[i].id)===String(FIX.id))return arr[i];}
          return {};
        }
        var t0=new Date(2010,5,7).getTime(), t1=new Date(2026,7,12).getTime(), tLb=new Date(2025,1,11).getTime();
        var correctFrac=(tLb-t0)/(t1-t0);
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'mar',cmpIds:[String(FIX.id)]}, FIX_WIN, 'cmp'));
        var rb=doorInfo();res.rbDoorX=rb.doorX;
        var naiveFrac=(rb.li!=null&&rb.n>1)?(rb.li/(rb.n-1)):null;
        calls.push(doRender({cmpMode:'runs',cmpIds:[String(FIX.id)]}, FIX_WIN, 'cmp'));
        var pr=doorInfo();res.prDoorX=pr.doorX;
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'lb',cmpIds:[String(FIX.id)]}, FIX_WIN));
        var ov=doorInfo();res.ovDoorX=ov.doorX;
        res.naiveFrac=naiveFrac;res.correctFrac=correctFrac;
        function close(a,b,tol){return a!=null&&b!=null&&Math.abs(a-b)<tol;}
        function far(a,b,tol){return a!=null&&b!=null&&Math.abs(a-b)>tol;}
        dfxCase('g4_f15',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'the fixture is a real test: the naive trade-count fraction and the true calendar fraction differ by a measurable amount':far(naiveFrac,correctFrac,0.004),
          'RUNBOARD FULL: the lockbox door lands on its real saved date':close(res.rbDoorX,correctFrac,0.001),
          'RUNBOARD FULL: the door is NOT the naive even-by-trade-count spread':far(res.rbDoorX,naiveFrac,0.003),
          'PICK RUNS: the lockbox door lands on its real saved date':close(res.prDoorX,correctFrac,0.001),
          'PICK RUNS: the door is NOT the naive even-by-trade-count spread':far(res.prDoorX,naiveFrac,0.003),
          'OVERLAY: the lockbox door lands on its real saved date':close(res.ovDoorX,correctFrac,0.001),
          'OVERLAY: the door is NOT the naive even-by-trade-count spread':far(res.ovDoorX,naiveFrac,0.003)
        },res);
      })();

      // -- g4_f16 (F16): the fullscreen explorer must open with every picked/visible run
      //    drawn, not collapse to a single "RAW (n)" row showing only the highest-ending
      //    line -- and that group must be labelled RUNS (these are different strategies),
      //    not RAW (raw configs of one run). --
      __B(110)&&(function(){
        var calls=[],res={};
        var A=dfxClone(FIX);
        var B=dfxClone(FIX);B.id=+FIX.id+964001;B.strategy='ZG16B_1_0.py';B.starred=false;
        B.validate.equity=B.validate.equity.map(function(v){return v*0.5;});
        var C=dfxClone(FIX);C.id=+FIX.id+964002;C.strategy='ZG16C_1_0.py';C.starred=false;
        C.validate.equity=C.validate.equity.map(function(v){return v*0.25;});
        var ids=[String(A.id),String(B.id),String(C.id)];
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'full',cmpIds:ids}, dfxWin([A,B,C])));
        var btn=d.querySelector('[data-cmpexpand]');
        res.hasBtn=!!btn;
        if(btn&&btn.onclick)btn.onclick();
        // the modal's first paint is scheduled via requestAnimationFrame, which will not have
        //   fired yet in this same synchronous tick; a dispatched resize event runs render()
        //   synchronously (its own onResize handler calls render() unconditionally) without
        //   waiting on a real animation frame.
        try{w.dispatchEvent(new w.Event('resize'));}catch(_rf){}
        var legend=d.querySelector('#ceqx-legend');
        res.legendHtml=legend?legend.innerHTML:'';
        var drawnSet={};
        [].forEach.call(d.querySelectorAll('#ceqx-chart path[data-sr]'),function(p){drawnSet[p.getAttribute('data-sr')]=1;});
        res.drawnIds=Object.keys(drawnSet);
        res.allThreeDrawn=ids.every(function(id){return !!drawnSet[id];});
        var closeBtn=d.querySelector('#ceqx-close');if(closeBtn&&closeBtn.onclick)closeBtn.onclick();
        dfxCase('g4_f16',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'the expand button exists':res.hasBtn,
          'the fullscreen legend opens':!!legend,
          'every picked run is drawn, not just the highest-ending one':res.allThreeDrawn,
          'the group is labelled RUNS, not RAW (these are different strategies, not raw configs of one run)':res.legendHtml.indexOf('RUNS')>=0
        },res);
      })();

      // -- g4_f17 (F17): a run greyed or hidden in the OVERLAY chart key must stay
      //    greyed/hidden in the fullscreen view (id type mismatch: the key stores hidden
      //    ids as STRINGS, a series id off a lite read is a NUMBER). --
      __B(111)&&(function(){
        var calls=[],res={};
        var A=dfxClone(FIX);
        var B=dfxClone(FIX);B.id=+FIX.id+965001;B.strategy='ZG17B_1_0.py';B.starred=false;
        // B must end HIGHER than A: with F16 also live, expandCompareEq's default-visibility
        //   pick is "whichever line ends highest" -- with a tie (two clones) that pick alone
        //   could mask F17 (B would coincidentally not be drawn even while genuinely still
        //   counted as "visible" by the buggy id-mismatch filter). Scaling B up makes it the
        //   one line F16's own default WOULD show, so seeing it correctly excluded proves the
        //   hidden-run filter, not F16's separate default-visibility pick.
        B.validate.equity=B.validate.equity.map(function(v){return v*1.5;});
        var ids=[String(A.id),String(B.id)];
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'full',cmpIds:ids}, dfxWin([A,B])));
        var keyRow=d.querySelector('.cmpovl-key [data-ovltog="'+B.id+'"]');
        res.hasKeyRow=!!keyRow;
        if(keyRow){
          keyRow.dispatchEvent(new w.MouseEvent('click',{bubbles:true}));
          keyRow.dispatchEvent(new w.MouseEvent('click',{bubbles:true}));
        }
        res.hiddenSet=w.eval("JSON.stringify(Array.from(window._cmpOvlHide||[]))");
        var btn=d.querySelector('[data-cmpexpand]');
        if(btn&&btn.onclick)btn.onclick();
        try{w.dispatchEvent(new w.Event('resize'));}catch(_rf){}
        var drawn={};
        [].forEach.call(d.querySelectorAll('#ceqx-chart path[data-sr]'),function(p){drawn[p.getAttribute('data-sr')]=1;});
        res.aDrawn=!!drawn[String(A.id)];res.bDrawn=!!drawn[String(B.id)];
        var closeBtn=d.querySelector('#ceqx-close');if(closeBtn&&closeBtn.onclick)closeBtn.onclick();
        dfxCase('g4_f17',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'the key row exists':res.hasKeyRow,
          'the hidden set records the run as hidden, keyed by its string id':res.hiddenSet.indexOf(String(B.id))>=0,
          'run A stays drawn in the fullscreen view':res.aDrawn,
          'run B (hidden in the key) stays OUT of the fullscreen view':!res.bDrawn
        },res);
      })();

      // -- g4_f29 (F29, audit3_report.md): the fullscreen multi-run chart used to draw ONE
      //    SHARED lockbox (and walk-forward) band, positioned at whichever series happened to
      //    be first, and apply it to every run on screen -- even a run whose own lockbox door
      //    sits somewhere else on the shared calendar axis. _regionBounds' opts.noTabs branch
      //    now checks every VISIBLE series' own door and only returns a position when they all
      //    agree; disagreeing runs must draw with no band at all, never a borrowed one. Checked
      //    by mutating the already-mounted series geometry directly (the same objects
      //    expandCompareEq itself reads on every redraw -- see g4_f15's own note on why this is
      //    the real drawn geometry, not a re-derived guess) so the two doors provably disagree,
      //    then counting the lockbox band's own <rect fill="rgba(167,139,250,...)"> elements. --
      __B(112)&&(function(){
        var calls=[],res={};
        var A=dfxClone(FIX);
        var B=dfxClone(FIX);B.id=+FIX.id+929001;B.strategy='ZG29B_1_0.py';B.starred=false;
        var ids=[String(A.id),String(B.id)];
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'full',cmpIds:ids}, dfxWin([A,B])));
        function lbRectCount(){return d.querySelectorAll('#ceqx-chart rect[fill*="167,139,250"]').length;}
        function openFresh(){var b2=d.querySelector('[data-cmpexpand]');if(b2&&b2.onclick)b2.onclick();
          try{w.dispatchEvent(new w.Event('resize'));}catch(_rf){}}
        function closeIt(){var c=d.querySelector('#ceqx-close');if(c&&c.onclick)c.onclick();}
        res.hasBtn=!!d.querySelector('[data-cmpexpand]');
        // baseline: two identical clones naturally agree on their own door (same dates, same
        //   lb_idx) -- the band must draw, proving the test is not just always-off.
        openFresh();
        res.agreeCount=lbRectCount();
        closeIt();
        // force genuine disagreement on the mounted series -- each keeps its OWN pts array
        //   (real per-run calendar fractions), so two clearly different indices give two doors
        //   that are not coincidentally equal.
        var mutated=w.eval("(function(){var S=window._cmpEqxSeries||[];if(S.length<2)return 'too few: '+S.length;"
          +"var a=S[0],b=S[1];if(!a.pts||!a.pts.length||!b.pts||!b.pts.length)return 'no pts';"
          +"var ia=Math.round(a.pts.length*0.2),ib=Math.round(b.pts.length*0.8);"
          +"a.li=ia;b.li=ib;return JSON.stringify({ax:a.pts[ia].x,bx:b.pts[ib].x});})()");
        res.mutated=mutated;
        openFresh();
        res.disagreeCount=lbRectCount();
        closeIt();
        var mObj=(function(){try{return JSON.parse(mutated);}catch(_e){return null;}})();
        res.doorGap=(mObj&&mObj.ax!=null&&mObj.bx!=null)?Math.abs(mObj.ax-mObj.bx):null;
        dfxCase('g4_f29',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'the expand button exists':res.hasBtn,
          'the fixture is a real test: two agreeing runs DO draw a lockbox band':res.agreeCount>0,
          'the mutation genuinely put the two doors at different x positions':res.doorGap!=null&&res.doorGap>0.05,
          'two runs that genuinely disagree on their own lockbox door draw NO shared lockbox band':res.disagreeCount===0
        },res);
      })();

      // -- g4_f19 (F19): RUNBOARD +ADD must always get a hand-added run a column, even when
      //    10 family champions already fill the board, by re-packing the champion list
      //    around the pin rather than pushing the pin past a full slice -- and the overflow
      //    note must name the real cap and RANK BY, not a fixed "top-8 score cutoff". --
      __B(113)&&(function(){
        var calls=[],res={};
        var docs=[],baseNet=FIX.validate.equity[FIX.validate.equity.length-1];
        for(var i=0;i<13;i++){
          var r=dfxClone(FIX);
          r.id=+FIX.id+968000+i;
          r.strategy='ZG19FAM'+i+'_1_0.py';
          r.starred=false;
          r.validate.equity=FIX.validate.equity.map(function(v){return v*(1-i*0.01);});
          docs.push(r);
        }
        var lowestId=docs[10].id;    // rank 11 -- cut even with no pins at all (original case)
        var rank9Id=docs[8].id;      // rank 9  -- a column BEFORE any pin is added
        var rank10Id=docs[9].id;     // rank 10 -- a column BEFORE any pin is added
        var outA=docs[11].id;        // rank 12 -- always outside the cutoff
        var outB=docs[12].id;        // rank 13 -- always outside the cutoff
        var Wr=dfxWin(docs);
        function findNote(){
          var c=[].filter.call(d.querySelectorAll('div'),function(x){var t=x.textContent||'';return t.indexOf('more famil')>=0&&t.indexOf('cutoff')>=0;});
          c.sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;});
          return c[0]?dfxN(c[0].textContent):'';
        }
        function seriesIds(){return JSON.parse(w.eval("JSON.stringify((window._cmpEqxSeries||[]).map(function(s){return String(s.id);}))"));}
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'net'}, Wr, 'cmp'));
        var before=seriesIds();res.beforeCount=before.length;res.beforeHasLowest=before.indexOf(String(lowestId))>=0;
        // the overflow note before +ADD: with 13 families and a cap of 10, three are genuinely
        //   cut here, so this is the state that actually exercises the note's wording.
        res.noteText=findNote();
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'net',rbAdd:[String(lowestId)]}, Wr, 'cmp'));
        var after=seriesIds();res.afterCount=after.length;res.afterHasLowest=after.indexOf(String(lowestId))>=0;

        // -- F19 REGRESSION (a): two pins, BOTH already outside the top 10. The two
        //    champions they push out (rank 9 and rank 10) must land in the overflow note,
        //    not vanish -- that note exists precisely so nothing does. --
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'net',rbAdd:[String(outA),String(outB)]}, Wr, 'cmp'));
        var segA=seriesIds();
        res.aCount=segA.length;
        res.aHasOutA=segA.indexOf(String(outA))>=0;
        res.aHasOutB=segA.indexOf(String(outB))>=0;
        res.aHasRank9=segA.indexOf(String(rank9Id))>=0;
        res.aHasRank10=segA.indexOf(String(rank10Id))>=0;
        res.aNote=findNote();
        var aNoteM=/\+(\d+) more/.exec(res.aNote);res.aNoteCount=aNoteM?+aNoteM[1]:null;

        // -- F19 REGRESSION (b): a pin already sitting at column 9, together with two
        //    outside pins. All three must survive as columns -- the already-seated pin
        //    must never be the one that gets sliced away to make room for the others. --
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'net',rbAdd:[String(rank9Id),String(outA),String(outB)]}, Wr, 'cmp'));
        var segB=seriesIds();
        res.bCount=segB.length;
        res.bHasRank9=segB.indexOf(String(rank9Id))>=0;
        res.bHasOutA=segB.indexOf(String(outA))>=0;
        res.bHasOutB=segB.indexOf(String(outB))>=0;

        dfxCase('g4_f19',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'before +ADD: exactly 10 champion columns (the RUNBOARD cap)':res.beforeCount===10,
          'before +ADD: the 11th-ranked family is cut, as expected':!res.beforeHasLowest,
          'after +ADD: the hand-added run actually joins the chart and matrix':res.afterHasLowest,
          'after +ADD: still at most 10 columns (re-packed, not broken)':res.afterCount<=10,
          'the overflow note names the real cap (10), not a fixed "top-8"':res.noteText.indexOf('top-8')<0&&res.noteText.indexOf('10 column')>=0,
          'the overflow note blames RANK BY, not an unrelated "score" cutoff':res.noteText.indexOf('score cutoff')<0,
          'regression (a): both outside pins join the columns':res.aHasOutA&&res.aHasOutB,
          'regression (a): still at most 10 columns':res.aCount<=10,
          'regression (a): the two champions the pins displaced (rank 9 and 10) are pushed out, not dropped silently':!res.aHasRank9&&!res.aHasRank10,
          'regression (a): the overflow note reports all 3 families the pins pushed below the cutoff':res.aNoteCount===3,
          'regression (b): a pin already at column 9 survives when other pins are added too':res.bHasRank9,
          'regression (b): both outside pins also join alongside it':res.bHasOutA&&res.bHasOutB,
          'regression (b): at most 10 columns total':res.bCount<=10
        },res);
      })();

      // -- g4_f20 (F20): EXPLORE's "N of M rows plotted" hover must count only the failed
      //    rows SHOW FAILED would actually draw (both figures present), not every hidden
      //    failed row, and must say so about the rest instead of promising the switch draws
      //    all of them. --
      __B(114)&&(function(){
        var calls=[],res={};
        var PASS=dfxClone(FIX);PASS.id=+FIX.id+967001;PASS.strategy='ZG20PASS_1_0.py';PASS.starred=false;PASS.validate.verdict='PASS';
        var FAILPL=dfxClone(FIX);FAILPL.id=+FIX.id+967002;FAILPL.strategy='ZG20FAILPL_1_0.py';FAILPL.starred=false;FAILPL.validate.verdict='FAIL';
        var FAILNF=dfxClone(FIX);FAILNF.id=+FIX.id+967003;FAILNF.strategy='ZG20FAILNF_1_0.py';FAILNF.starred=false;FAILNF.validate.verdict='FAIL';
        delete FAILNF.validate.lockbox;
        var Wr=dfxWin([PASS,FAILPL,FAILNF]);
        calls.push(doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['lb'],resAxis:'raw',resXAxis:'dd',resFail:'0'}, Wr));
        function why(){return JSON.parse(w.eval('JSON.stringify({fail:(window._reCause||{}).fail,held:window._reFailHeld||0,min:window._reMinHeld||0,shown:window._reShownN})'));}
        var hintOff=why();res.off=hintOff;
        calls.push(doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['lb'],resAxis:'raw',resXAxis:'dd',resFail:'1'}, Wr));
        res.on=why();
        var plottedTitles=[].map.call(d.querySelectorAll('[data-repoint] title'),function(t){return t.textContent||'';});
        res.failPlDrawnOn=plottedTitles.some(function(s){return s.indexOf('#'+FAILPL.id)>=0;});
        // F20 follow-up (repair round): a failed row held under MIN TRADES has BOTH figures -
        //   it is not missing anything - so it must get its own sentence, not be folded into
        //   "no figure on these axes" (which used to be the ONLY sentence shown when every
        //   placeable failure also happened to sit under the floor).
        var FAILMIN=dfxClone(FIX);FAILMIN.id=+FIX.id+967004;FAILMIN.strategy='ZG20FAILMIN_1_0.py';FAILMIN.starred=false;FAILMIN.validate.verdict='FAIL';
        FAILMIN.validate.lockbox.trades=10;   // below the 30-trade floor; FAILPL's own 301 stays above it
        // (2026-09-28 staged, y1_explore_money: excluded from the new cold-lockbox read, or FIX's
        //   own inherited gate_validate.ungated_lockbox (334) would read above the floor)
        FAILMIN.validate.windows=Object.assign({},FAILMIN.validate.windows,{warm_days:300});
        var Wr2=dfxWin([PASS,FAILPL,FAILNF,FAILMIN]);
        calls.push(doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resSegs:['lb'],resAxis:'raw',resXAxis:'dd',resFail:'0',resMinTrd:'30'}, Wr2));
        var hintMin=why();res.min=hintMin;
        dfxCase('g4_f20',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'off, both failed rows are held out and counted, none is called missing from the chart':hintOff.held===2&&!hintOff.fail,
          'on, exactly those two are back':res.on.held===0&&res.on.shown===hintOff.shown+2,
          'turning SHOW FAILED on actually draws the placeable failed row':res.failPlDrawnOn,
          'MIN TRADES: a failed row under the floor is counted once, as failed':hintMin.held===3&&hintMin.min===0
        },res);
      })();

      // -- g4_f21 (F21): EXPLORE's PF axis-button hover must not claim PF ignores PROFIT
      //    STAGE "and says so on the axis" -- PF follows the stage on run/configuration
      //    rows, and the axis caption never made that claim. --
      __B(115)&&(function(){
        var calls=[],res={};
        calls.push(doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs'}, FIX_WIN));
        var btn=d.querySelector('[data-resaxis="pf"]');
        res.pfHover=btn?(btn.getAttribute('title')||''):'';
        dfxCase('g4_f21',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'the PF axis button exists':!!btn,
          'the hover no longer claims PF ignores STAGE':res.pfHover.indexOf('ignores STAGE')<0,
          'the hover says PF follows STAGE on run and configuration rows':res.pfHover.indexOf('follows STAGE')>=0,
          'the hover no longer points to a false "says so on the axis" claim':res.pfHover.indexOf('says so on the axis')<0
        },res);
      })();

      // -- g5_gv (repair round, item 4): a GATE-VALIDATE JOB (no `validate` block at all) must
      //    print its whole-run and in-sample money off its own ungated backtest -
      //    x.equity.cum and gate_validate.ungated_is/ungated_full - never the GATED headline
      //    pick (best_pnl_usd/best_pf/best_trades/best_dd_usd, sometimes the lockbox trades
      //    themselves), on PICK RUNS FULL, PICK RUNS IS, RUNBOARD's family drill and EXPLORE. --
      __B(116)&&(function(){
        var calls=[],res={};
        var G=dfxClone(FIX);G.id=String(+FIX.id+972001);G.strategy='ZGATEVAL_1_0.py';G.starred=false;
        delete G.validate;delete G.top10_results;
        G.scope='Gate-Validate';
        var W=dfxWin([G]);
        var gf=G.gate_validate.ungated_full,gi=G.gate_validate.ungated_is,mc=+G.multiplier||20;
        var wantFullNet=_ab$Like((+G.equity.cum[G.equity.cum.length-1]||0)*mc);
        var wantIsNet=_ab$Like((+gi.total_pnl||0)*mc);
        var wantGatedIs=_ab$Like(+G.best_pnl_usd);
        function _ab$Like(v){var a=Math.abs(v||0),sg=(v<0?'-$':'$');
          return a>=1e6?(sg+(a/1e6).toFixed(2).replace(/\.?0+$/,'')+'M'):(a>=1000?(sg+Math.round(a/1000)+'k'):(sg+Math.round(a)));}
        // PICK RUNS FULL (old tab, cmpScope 'tot')
        calls.push(doRender({cmpScope:'tot',cmpIds:[G.id]},W,'cmp'));
        var totCells=dfxRow('Total net $ (whole run)');
        var isCells=dfxRow(String.fromCharCode(0x251c)+' in-sample $');
        res.fullTotTxt=totCells[0]?dfxN(totCells[0].textContent):null;
        res.fullIsTxt=isCells[0]?dfxCell(isCells[0]).v:null;
        res.fullHasIsOnlyPill=res.fullTotTxt?(res.fullTotTxt.indexOf('IS only')>=0):null;
        // PICK RUNS IS (old tab, default scope 'all')
        calls.push(doRender({cmpScope:'all',cmpIds:[G.id]},W,'cmp'));
        var netRow=dfxRow('Net P&L'),pfRow=dfxRow('PF'),trRow=dfxRow('Trades');
        res.isNetTxt=netRow[0]?dfxN(netRow[0].textContent):null;
        res.isPfTxt=pfRow[0]?dfxN(pfRow[0].textContent):null;
        res.isTrTxt=trRow[0]?dfxN(trRow[0].textContent):null;
        // EXPLORE (LEVEL AUTO-VAL, run rows table - mirrors g2_f2's own layout)
        calls.push(doRender({c2Screen:'explore',resSrc:'el',resLvl:'valid',resShow:'runs',resSegs:['is','wf','lb'],resAxis:'raw',resXAxis:'dd',resCols:'all',c2Tbl:true},W));
        var exRow=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return (t.textContent||'').indexOf('#'+G.id)>=0;})[0];
        var whatCell=exRow?[].filter.call(exRow.querySelectorAll('td'),function(td){var t=td.textContent||'';return t.indexOf('Auto-Validate run #')>=0||t.indexOf('Gate-Validate job #')>=0;})[0]:null;
        res.exWhat=whatCell?dfxN(whatCell.textContent):null;
        res.exRowTxt=exRow?dfxN(exRow.textContent):null;
        var hdrEx=[].map.call(d.querySelectorAll('tr th'),function(x){return (x.textContent||'').replace(/[^A-Z /%$()]/g,'').trim();});
        res.exHdr=hdrEx;
        function exCellOf2(nm){var q=hdrEx.indexOf(nm);return (exRow&&q>=0)?dfxN(exRow.cells[q].textContent):null;}
        res.exTotalCell=exCellOf2('TOTAL');
        res.exDdCell=exCellOf2('DRAWDOWN');
        res.exPfCell=exCellOf2('PF');
        res.exTradesCell=exCellOf2('TRADES');
        res.exWfCell=exCellOf2('WALKFWD');
        res.exLbCell=exCellOf2('LOCKBOX');
        dfxCase('g5_gv',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'PICK RUNS FULL: Total net $ reads the ungated whole-run curve, not the gated headline':!!res.fullTotTxt&&res.fullTotTxt.indexOf(wantFullNet)>=0,
          'PICK RUNS FULL: Total net $ never shows the gated headline figure instead':!!res.fullTotTxt&&res.fullTotTxt.indexOf(wantGatedIs)<0,
          'PICK RUNS FULL: no false "IS only" pill (this run has an honest whole-run curve)':res.fullHasIsOnlyPill===false,
          'PICK RUNS FULL: in-sample $ reads the measured pre-fold slice, not the gated headline':res.fullIsTxt===wantIsNet,
          'PICK RUNS IS: Net P&L reads the measured pre-fold slice, not the gated headline':!!res.isNetTxt&&res.isNetTxt.indexOf(wantIsNet)>=0&&res.isNetTxt.indexOf(wantGatedIs)<0,
          'PICK RUNS IS: PF reads the measured slice profit factor':!!res.isPfTxt&&res.isPfTxt.indexOf((+gi.profit_factor).toFixed(2))>=0,
          'PICK RUNS IS: Trades reads the measured slice trade count':!!res.isTrTxt&&res.isTrTxt.indexOf(String(gi.num_trades))>=0,
          'EXPLORE: TOTAL reads the ungated whole-run net, not the gated headline':res.exTotalCell===wantFullNet,
          'EXPLORE: DRAWDOWN reads the ungated whole-run drawdown':res.exDdCell==='$22k',
          'EXPLORE: PF reads the ungated whole-run profit factor':!!res.exPfCell&&res.exPfCell.indexOf((+gf.profit_factor).toFixed(2))>=0,
          'EXPLORE: TRADES reads the ungated whole-run trade count':!!res.exTradesCell&&res.exTradesCell.replace(/,/g,'')===String(gf.num_trades),
          'EXPLORE: WALKFWD dashes (this job saved no walk-forward folds of its own)':res.exWfCell==='—',
          'EXPLORE: LOCKBOX dashes (this job saved no lockbox slice of its own)':res.exLbCell==='—',
          'EXPLORE: WHAT IT DOES calls it a Gate-Validate job, not an Auto-Validate run':!!res.exWhat&&res.exWhat.indexOf('Gate-Validate job #'+G.id)>=0
        },res);
      })();

      // -- g5_bookis (repair round, item 5 - F2 REGRESSION): a BOOK never saves gate_validate
      //    (it pools legs, not an ML-gate bake-off), so gvIS in _totA used to read null for
      //    every book and PICK RUNS FULL / RUNBOARD FULL dashed "in-sample $" with a false
      //    "no in-sample figures" reason even though book.pre_lockbox carries exactly that
      //    figure - the same one LEADERBOARD IS / OVERLAY IS / the run report already print,
      //    and the one that makes IS + WF + LB add back up to TOTAL. --
      __B(117)&&(function(){
        var calls=[],res={};
        var BK=dfxClone(FIX);BK.id=String(+FIX.id+973001);BK.strategy='BOOK G2: NOISE + ORB';BK.starred=false;BK.multiplier=1;
        delete BK.top10_results;delete BK.gate_validate;
        BK.book={name:BK.strategy,legs:[{strategy:'NOISE_1_0.py',weight:1},{strategy:'ORB_1_0.py',weight:1}],
          whole:{total_pnl:1685715,max_drawdown:22000,num_trades:9707,profit_factor:1.50},
          pre_lockbox:{total_pnl:1395904,max_drawdown:18000},
          lockbox:{total_pnl:289811,num_trades:622,win_rate:44.5,profit_factor:1.49,max_drawdown:9000},
          lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-08-12'};
        BK.validate={verdict:'PASS',lockbox:{pnl:289811,pf:1.49,trades:622,pass:true},book:true,
          equity:[0,500000,1000000,1685715],lb_idx:2};
        var W=dfxWin([BK]);
        // PICK RUNS FULL (old tab, cmpScope 'tot')
        calls.push(doRender({cmpScope:'tot',cmpIds:[BK.id]},W,'cmp'));
        var isCells=dfxRow(String.fromCharCode(0x251c)+' in-sample $');
        var isCell=isCells[0]?dfxCell(isCells[0]):null;
        res.prIsTxt=isCell?isCell.v:null;
        res.prIsTip=isCell?isCell.tip:null;
        var totCells=dfxRow('Total net $ (whole run)');
        res.prTotTxt=totCells[0]?dfxN(totCells[0].textContent):null;
        var wfCells=dfxRow(String.fromCharCode(0x251c)+' walk-forward $');
        res.prWfTxt=wfCells[0]?dfxN(wfCells[0].textContent):null;
        var lbCells=dfxRow(String.fromCharCode(0x2514)+' lockbox $');
        res.prLbTxt=lbCells[0]?dfxN(lbCells[0].textContent):null;
        // RUNBOARD FULL "IS $" row
        calls.push(doRender({cmpMode:'board',rbSample:'full',cmpIds:[BK.id]},W,'cmp'));
        var colIds=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');});
        function rbCellOf(lbl){var i=colIds.indexOf(String(BK.id)),cells=dfxRow(lbl);return (i>=0&&cells[i])?dfxCell(cells[i]):null;}
        var rbIs=rbCellOf('IS $');
        res.rbIsTxt=rbIs?rbIs.v:null;
        res.rbIsTip=rbIs?rbIs.tip:null;
        dfxCase('g5_bookis',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'PICK RUNS FULL: a book’s in-sample $ reads its own pre_lockbox pool, not a dash':res.prIsTxt==='$1.4M',
          'PICK RUNS FULL: the in-sample $ dash reason is gone for a book':!res.prIsTip,
          'PICK RUNS FULL: the whole-run total still reads the book’s own curve endpoint':!!res.prTotTxt&&res.prTotTxt.indexOf('$1.69M')>=0,
          'RUNBOARD FULL: "IS $" reads the book’s pre_lockbox pool too, not a bare dash':res.rbIsTxt==='$1.4M',
          'RUNBOARD FULL: "IS $" carries no empty/false reason once it has a real figure':!res.rbIsTip
        },res);
      })();

      // -- g5_archpick (repair round, item 13): a PICKED run that is ARCHIVED must read as
      //    archived, not as "older than the loaded runs" with a false LOAD ALL promise - LOAD
      //    ALL (a full-account Firestore read) can never bring an archived run back; only
      //    switching on archived runs in Past Runs can. --
      __B(118)&&(function(){
        var calls=[],res={};
        var A=dfxClone(FIX);A.id=String(+FIX.id+974001);A.strategy='ZARCHPICK_1_0.py';A.starred=false;A.archived=true;
        var N=dfxClone(FIX);N.id=String(+FIX.id+974002);N.strategy='ZARCHPICK2_1_0.py';N.starred=false;
        var W=dfxWin([A,N]);
        // PICK RUNS (old tab)
        calls.push(doRender({cmpIds:[A.id]},W,'cmp'));
        var bodyTxt=dfxN(d.body.innerText||'');
        res.prHasArchNote=bodyTxt.indexOf('is archived - switch on archived runs in Past Runs')>=0;
        res.prHasFalseOlderNote=bodyTxt.indexOf(String(A.id))>=0&&bodyTxt.indexOf('older than the loaded runs - LOAD ALL')>=0;
        // OVERLAY (cmp2, PICKED source)
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'lb',cmpIds:[A.id,N.id]},W));
        var bodyTxt2=dfxN(d.body.innerText||'');
        res.ovlHasArchNote=bodyTxt2.indexOf('archived, so')>=0&&bodyTxt2.indexOf('switch on archived runs in Past Runs')>=0;
        res.ovlHasFalseOlderNote=bodyTxt2.indexOf('older than the loaded runs, so')>=0;
        res.ovlHasWrongLoadAllPastRuns=bodyTxt2.indexOf('LOAD ALL on Past Runs')>=0;
        dfxCase('g5_archpick',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'PICK RUNS: an archived pick reads "is archived - switch on archived runs", not older-than-loaded':res.prHasArchNote&&!res.prHasFalseOlderNote,
          'OVERLAY: an archived pick reads the same true reason, not the false older-than-loaded promise':res.ovlHasArchNote&&!res.ovlHasFalseOlderNote,
          'OVERLAY: never points to the non-existent "LOAD ALL on Past Runs" button':!res.ovlHasWrongLoadAllPastRuns
        },res);
      })();

      // -- g5_wfrange (repair round, item 7): a run validated through the ML-gate bake-off (the
      //    crowns evidence) saves gate_validate.wf_range - the fold-1 boundary under a different
      //    name - but no validate.windows.wf_split. _reRunStages could then never place BOTH ends
      //    of the in-sample stretch, so IN-SAMPLE and the default all-three-stage view dashed MAR
      //    and R / YR with "This row records no date window", even though DATA WINDOW on the very
      //    same row showed real dates and OVERLAY FULL printed MAR / R-per-YR for the identical run. --
      __B(119)&&(function(){
        var calls=[],res={};
        var CR=dfxClone(FIX);CR.id=String(+FIX.id+975001);CR.strategy='ZWFRANGE_1_0.py';CR.starred=true;
        res.hasWfRange=!!(CR.gate_validate&&Array.isArray(CR.gate_validate.wf_range)&&CR.gate_validate.wf_range[0]);
        res.hasWfSplit=!!(CR.validate&&CR.validate.windows&&CR.validate.windows.wf_split);
        var W=dfxWin([CR]);
        function numTxt(t){return t!=null&&/^-?[0-9]/.test(t);}
        calls.push(doRender({c2Screen:'explore',resLvl:'all',resShow:'runs',resSegs:['is'],resCols:'all',c2Tbl:true,resAxis:'ratio',resXAxis:'dd'},W));
        var isRow=r4Row('runs:'+CR.id)||{};
        res.isMar=isRow['MAR']?isRow['MAR'].t:null;res.isMarTip=isRow['MAR']?isRow['MAR'].tip:null;
        res.isRpy=isRow['R / YR']?isRow['R / YR'].t:null;
        res.isWin=isRow['DATA WINDOW']?isRow['DATA WINDOW'].t:null;
        calls.push(doRender({c2Screen:'explore',resLvl:'all',resShow:'runs',resSegs:['is','wf','lb'],resCols:'all',c2Tbl:true,resAxis:'ratio',resXAxis:'dd'},W));
        var allRow=r4Row('runs:'+CR.id)||{};
        res.allMar=allRow['MAR']?allRow['MAR'].t:null;res.allMarTip=allRow['MAR']?allRow['MAR'].tip:null;
        res.allRpy=allRow['R / YR']?allRow['R / YR'].t:null;
        dfxCase('g5_wfrange',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'fixture actually matches the evidence: wf_range present, wf_split absent':res.hasWfRange&&!res.hasWfSplit,
          'IN-SAMPLE: MAR is a real number, not dashed for a missing date window':numTxt(res.isMar),
          'IN-SAMPLE: R / YR is a real number, not dashed':numTxt(res.isRpy),
          'IN-SAMPLE: the false "records no date window" reason is gone':!res.isMarTip||res.isMarTip.indexOf('records no date window')<0,
          'ALL THREE STAGES: MAR is a real number, not dashed':numTxt(res.allMar),
          'ALL THREE STAGES: R / YR is a real number, not dashed':numTxt(res.allRpy),
          'ALL THREE STAGES: the false "records no date window" reason is gone':!res.allMarTip||res.allMarTip.indexOf('records no date window')<0
        },res);
      })();

      // -- g6_gvisyrs (repair round): a Gate-Validate JOB TYPE run (no `validate` block at
      //    all) switched PICK RUNS' IN-SAMPLE row - Net P&L / Max DD / PF / Win % / Trades -
      //    to the measured gate_validate.ungated_is slice, but left MAR, R / YR and $/day on
      //    the OLD gated headline (best_pnl_usd / best_dd_usd / best_win_rate / best_pf /
      //    best_trades) divided by the WHOLE run's years - reviewer reproduction: MAR 0.39,
      //    R / YR 23.3, exactly $65,427 over $10,303 across the run's 16.2 years. The WHOLE-
      //    RUN tab's "Max DD (in-sample)" row, and RUNBOARD's FULL-sample "DD" row, had the
      //    matching gap: both kept printing the gated headline drawdown instead of the
      //    ungated one (live #390: "in-sample $ --" beside "Max DD (in-sample)" still the
      //    gated figure; #391 / #393: "IS $ --" beside "DD" still the gated figure). RUNBOARD's
      //    IS-sample MAR shares _isYrs with PICK RUNS through _rbYrs and read a THIRD wrong
      //    number off the SAME measured net/drawdown (0.13, since those two cells were already
      //    correct there pre-fix and only the years were wrong). --
      __B(120)&&(function(){
        var calls=[],res={};
        var G=dfxClone(FIX);G.id=String(+FIX.id+994001);G.strategy='ZGVISYR_1_0.py';G.starred=false;
        delete G.validate;delete G.top10_results;G.scope='Gate-Validate';
        var N=dfxClone(G);N.id=String(+FIX.id+994002);N.strategy='ZGVISYRB_1_0.py';
        delete N.gate_validate.ungated_is;
        var W=dfxWin([G,N]);
        // PICK RUNS IN-SAMPLE (old tab, cmpScope 'all')
        calls.push(doRender({cmpScope:'all',cmpIds:[G.id,N.id]},W,'cmp'));
        var marRow=dfxRow('MAR'),rpyRow=dfxRow('R/yr'),dayRow=dfxRow(String.fromCharCode(36)+'/day');
        res.prIsMarG=marRow[0]?dfxN(marRow[0].textContent):null;
        res.prIsMarN=marRow[1]?dfxN(marRow[1].textContent):null;
        res.prIsRpyG=rpyRow[0]?dfxN(rpyRow[0].textContent):null;
        res.prIsRpyN=rpyRow[1]?dfxN(rpyRow[1].textContent):null;
        res.prIsDayG=dayRow[0]?dfxN(dayRow[0].textContent):null;
        res.prIsDayN=dayRow[1]?dfxN(dayRow[1].textContent):null;
        // PICK RUNS WHOLE-RUN (old tab, cmpScope 'tot')
        calls.push(doRender({cmpScope:'tot',cmpIds:[G.id,N.id]},W,'cmp'));
        var ddisRow=dfxRow('Max DD (in-sample)');
        var ddisG=ddisRow[0]?dfxCell(ddisRow[0]):null,ddisN=ddisRow[1]?dfxCell(ddisRow[1]):null;
        res.prTotDdisG=ddisG?ddisG.v:null;
        res.prTotDdisN=ddisN?ddisN.v:null;res.prTotDdisNTip=ddisN?ddisN.tip:null;
        // RUNBOARD FULL sample: the "DD" and "MAR" rows
        calls.push(doRender({cmpMode:'board',rbSample:'full',cmpIds:[G.id,N.id]},W,'cmp'));
        var colIdsF=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');});
        function rbCellF(lbl,id){var i=colIdsF.indexOf(String(id)),cells=dfxRow(lbl);return (i>=0&&cells[i])?dfxCell(cells[i]):null;}
        var rbDdG=rbCellF('DD',G.id),rbMarF=rbCellF('MAR',G.id);
        res.rbFullDdG=rbDdG?rbDdG.v:null;
        res.rbFullMarG=rbMarF?rbMarF.v:null;
        // RUNBOARD IS sample: the "MAR" cell (shares _rbYrs / _isYrs with PICK RUNS)
        calls.push(doRender({cmpMode:'board',rbSample:'is',cmpIds:[G.id,N.id]},W,'cmp'));
        var colIdsI=[].map.call(d.querySelectorAll('th[data-rbc]'),function(x){return x.getAttribute('data-rbc');});
        function rbCellI(lbl,id){var i=colIdsI.indexOf(String(id)),cells=dfxRow(lbl);return (i>=0&&cells[i])?dfxCell(cells[i]):null;}
        var rbMarG=rbCellI('MAR',G.id),rbMarN=rbCellI('MAR',N.id);
        res.rbIsMarG=rbMarG?rbMarG.v:null;
        res.rbIsMarN=rbMarN?rbMarN.v:null;
        dfxCase('g6_gvisyrs',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'PICK RUNS IS: MAR reads the measured in-sample slice over its OWN in-sample years, not the gated headline over the whole run':res.prIsMarG==='0.37',
          'PICK RUNS IS: MAR dashes (never the gated headline) when the run saved no measured slice':res.prIsMarN===String.fromCharCode(0x2014),
          'PICK RUNS IS: R / YR reads the same measured slice and years':res.prIsRpyG==='19.6',
          'PICK RUNS IS: R / YR dashes when the run saved no measured slice':res.prIsRpyN===String.fromCharCode(0x2014),
          'PICK RUNS IS: $/day reads the measured slice over its own in-sample day count':res.prIsDayG==='$5',
          'PICK RUNS IS: $/day dashes when the run saved no measured slice':res.prIsDayN===String.fromCharCode(0x2014),
          'PICK RUNS WHOLE-RUN: Max DD (in-sample) reads the measured slice drawdown, not the gated headline':res.prTotDdisG==='$5k',
          'PICK RUNS WHOLE-RUN: Max DD (in-sample) dashes with the true reason when the run saved no measured slice':res.prTotDdisN===String.fromCharCode(0x2014)&&res.prTotDdisNTip.indexOf('in-sample')>=0,
          'RUNBOARD FULL: DD reads the ungated whole-run drawdown, not the gated headline':res.rbFullDdG==='$22k',
          'RUNBOARD FULL: MAR follows that corrected drawdown':res.rbFullMarG==='0.77',
          'RUNBOARD IS: MAR matches PICK RUNS IS MAR (the same shared in-sample-years helper)':res.rbIsMarG==='0.37',
          'RUNBOARD IS: MAR dashes when the run saved no measured slice':res.rbIsMarN===String.fromCharCode(0x2014)
        },res);
      })();

      // -- g6_gvexplore (repair round): EXPLORE's run-row stage builder (_reRunStages) bailed
      //    out entirely for a Gate-Validate JOB TYPE run (it saves no `validate` block at
      //    all), so its IN-SAMPLE tick and the default all-three-stretches tick both fell
      //    through to the whole-row date_from/date_to window for MAR / R per YR / ROC % per
      //    YR - reproduced MAR 0.03 on BOTH ticks (the all-three tick silently summed the
      //    in-sample money alone over the whole-run span, the in-sample tick divided the
      //    correct in-sample money by the wrong whole-run drawdown and years). --
      __B(121)&&(function(){
        var calls=[],res={};
        var G=dfxClone(FIX);G.id=String(+FIX.id+994003);G.strategy='ZGVEXPA_1_0.py';G.starred=false;
        delete G.validate;delete G.top10_results;G.scope='Gate-Validate';
        var N=dfxClone(G);N.id=String(+FIX.id+994004);N.strategy='ZGVEXPB_1_0.py';
        delete N.gate_validate.ungated_is;
        var W=dfxWin([G,N]);
        function numTxt(t){return t!=null&&/^-?[0-9]/.test(t);}
        calls.push(doRender({c2Screen:'explore',resSrc:'el',resLvl:'valid',resShow:'runs',resSegs:['is'],resCols:'all',c2Tbl:true,resAxis:'ratio',resXAxis:'dd'},W));
        var isRowG=r4Row('runs:'+G.id)||{},isRowN=r4Row('runs:'+N.id)||{};
        res.isMarG=isRowG['MAR']?isRowG['MAR'].t:null;
        res.isRpyG=isRowG['R / YR']?isRowG['R / YR'].t:null;
        res.isRocG=isRowG['ROC % / YR']?isRowG['ROC % / YR'].t:null;
        res.isMarN=isRowN['MAR']?isRowN['MAR'].t:null;
        res.isMarNTip=isRowN['MAR']?isRowN['MAR'].tip:null;
        calls.push(doRender({c2Screen:'explore',resSrc:'el',resLvl:'valid',resShow:'runs',resSegs:['is','wf','lb'],resCols:'all',c2Tbl:true,resAxis:'ratio',resXAxis:'dd'},W));
        var allRowG=r4Row('runs:'+G.id)||{};
        res.allMarG=allRowG['MAR']?allRowG['MAR'].t:null;
        res.allRpyG=allRowG['R / YR']?allRowG['R / YR'].t:null;
        res.allRocG=allRowG['ROC % / YR']?allRowG['ROC % / YR'].t:null;
        dfxCase('g6_gvexplore',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'IN-SAMPLE tick: MAR reads the measured slice over its own in-sample years, not the whole run':res.isMarG==='0.37',
          'IN-SAMPLE tick: R / YR matches the same measured slice and years':res.isRpyG==='19.6',
          'IN-SAMPLE tick: ROC % / YR matches':res.isRocG==='1.9%',
          'IN-SAMPLE tick: MAR dashes with a real reason (never the whole run) when the run saved no measured slice':!numTxt(res.isMarN)&&!!res.isMarNTip,
          'ALL-THREE-STRETCHES tick (the default view): MAR is the real whole-run figure, not the old 0.03':res.allMarG==='0.78',
          'ALL-THREE-STRETCHES tick: R / YR matches':res.allRpyG==='53.2',
          'ALL-THREE-STRETCHES tick: ROC % / YR matches':res.allRocG==='17.0%'
        },res);
      })();

      // ═══════════════════════════════════════════════════════════════════════════
      // WALK-FORWARD RANKING ROUND (2026-09-20, RESEARCH.md item 8): default stage
      // moves to WALK-FORWARD, a thin walk-forward test (under 30 trades) sinks below
      // one that cleared the floor but stays above a zero-trade test, a gap chip reads
      // the crowning score against the walk-forward test, and the lockbox stage carries
      // a veto note instead of ranking. Cases h1-h14.
      // ═══════════════════════════════════════════════════════════════════════════

      // -- h1: LEADERBOARD, no STAGE saved -> WALK-FORWARD is the lit default (item 1) --
      __B(122)&&(function(){
        var calls=[],res={};
        calls.push(doRender({c2Screen:'lead'}, FIX_WIN));
        function lit(k){var e=d.querySelector('[data-c2stage="'+k+'"]');return !!(e&&e.className==='on');}
        res.wfOn=lit('wf');res.lbOn=lit('lb');
        dfxCase('h1_defaultstage_lead',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'no saved STAGE: WALK-FORWARD is lit on the LEADERBOARD':res.wfOn,
          'LOCKBOX is not lit':!res.lbOn
        },res);
      })();

      // -- h2: an explicitly saved LOCKBOX stage still wins - only the default changed --
      __B(123)&&(function(){
        var calls=[],res={};
        calls.push(doRender({c2Screen:'lead',c2Stage:'lb'}, FIX_WIN));
        function lit(k){var e=d.querySelector('[data-c2stage="'+k+'"]');return !!(e&&e.className==='on');}
        res.wfOn=lit('wf');res.lbOn=lit('lb');
        dfxCase('h2_defaultstage_persists',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'an explicitly saved LOCKBOX stage still wins':res.lbOn,
          'WALK-FORWARD is not lit once LOCKBOX was explicitly saved':!res.wfOn
        },res);
      })();

      // -- h3: CHAMPIONS, no STAGE saved -> WALK-FORWARD is the lit default (item 1) --
      __B(124)&&(function(){
        var calls=[],res={};
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'champ'}, FIX_WIN));
        function lit(k){var e=d.querySelector('[data-c2stage="'+k+'"]');return !!(e&&e.className==='on');}
        res.wfOn=lit('wf');res.lbOn=lit('lb');
        dfxCase('h3_defaultstage_champions',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'no saved STAGE: WALK-FORWARD is lit on CHAMPIONS':res.wfOn,
          'LOCKBOX is not lit':!res.lbOn
        },res);
      })();

      // shared fixture builder for h5-h9: one walk-forward fold, a controlled trade
      // count and net so the thin-test floor (under 30 trades) can be aimed exactly.
      function hWfFold(id,name,tr,net,pf){
        var x=dfxClone(FIX);x.id=String(id);x.strategy=name;x.starred=false;
        x.top10_results=[{fold:1,oos_trades:tr,oos_pnl:net,oos_wins:Math.round(tr*0.55),oos_pf:pf,total_pnl:net}];
        x.multiplier=1;
        delete x.validate.wf_oos;
        return x;
      }
      // a proper zero-trade walk-forward TEST (not just an empty fold list) needs its own
      // consistent validate.wf_oos block, matching the g5-sink fixture shape exactly, so
      // the engine-level zero-trade check (not just an absent test) is what is compared.
      function hWfZero(id,name){
        var x=dfxClone(FIX);x.id=String(id);x.strategy=name;x.starred=false;
        x.top10_results=[{fold:1,oos_trades:0,oos_pnl:0,oos_wins:0,oos_pf:0,total_pnl:0}];
        x.multiplier=1;
        x.validate.wf_oos={v:1,trades:0,net:0,wins:0,profit_factor:null,gross_loss:0,n_folds:1,
          from:'2016-05-02',to:'2025-02-11',years:8.8,max_drawdown:0,sharpe:null,sortino:null,equity:[],
          folds:[{f:1,from:'2016-05-02',to:'2025-02-11',trades:0,net:0}],fold_idx:[]};
        return x;
      }

      // -- h5: LEADERBOARD, rank NET, WF stage - a thin test (15 trades) must sink below a
      //    run that cleared the 30-trade floor, even though the thin run's raw net is far
      //    larger. Reuses the g5 zero-trade sink pattern (item 8, RESEARCH.md).
      __B(125)&&(function(){
        var THIN=hWfFold(960001,'ZTHIN_1_0.py',15,87000,3.0);
        var CLEAR=hWfFold(960002,'ZCLEAR_1_0.py',40,9000,1.4);
        var W=dfxWin([THIN,CLEAR]),calls=[],res={};
        calls.push(doRender({c2Screen:'lead',c2Rank:'net',c2Stage:'wf'},W));
        var famRows=d.querySelectorAll('.c2-row[data-c2fam]');
        res.order=[].map.call(famRows,function(e){return decodeURIComponent(e.getAttribute('data-c2fam'));});
        var thinIdx=res.order.indexOf('ZTHIN_1_0'),clearIdx=res.order.indexOf('ZCLEAR_1_0');
        res.thinIdx=thinIdx;res.clearIdx=clearIdx;
        res.thinBodyHasBigNet=(d.body.innerText||'').indexOf('$87,000')>=0;
        dfxCase('h5_thin_sinks_below_cleared',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'both families are on the board':thinIdx>=0&&clearIdx>=0,
          'the run that cleared 30 trades ranks ahead of the 15-trade thin test on NET':clearIdx<thinIdx,
          'the thin run still prints its real (larger) net rather than a dash':res.thinBodyHasBigNet
        },res);
      })();

      // -- h6: a zero-trade walk-forward test must rank below a thin (but traded) one --
      __B(126)&&(function(){
        var THIN=hWfFold(960003,'ZTHINB_1_0.py',15,-500,0.8);
        var ZERO=hWfZero(960004,'ZZEROWFB_1_0.py');
        var W=dfxWin([THIN,ZERO]),calls=[],res={};
        calls.push(doRender({c2Screen:'lead',c2Rank:'net',c2Stage:'wf'},W));
        var famRows=d.querySelectorAll('.c2-row[data-c2fam]');
        res.order=[].map.call(famRows,function(e){return decodeURIComponent(e.getAttribute('data-c2fam'));});
        var thinIdx=res.order.indexOf('ZTHINB_1_0'),zeroIdx=res.order.indexOf('ZZEROWFB_1_0');
        res.thinIdx=thinIdx;res.zeroIdx=zeroIdx;
        dfxCase('h6_zero_sinks_below_thin',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'both families are on the board':thinIdx>=0&&zeroIdx>=0,
          'the thin (traded, net -$500) run ranks ahead of the zero-trade ($0) run on NET':thinIdx<zeroIdx
        },res);
      })();

      // -- h7: the thin run's expanded row still shows its real figures, with a small mark
      //    and a hover saying the test is too thin to rank on --
      __B(127)&&(function(){
        var THIN=hWfFold(960005,'ZTHINC_1_0.py',12,4400,2.1);
        var W=dfxWin([THIN]),calls=[],res={};
        var wc=W+"window._c2Open=new Set(['ZTHINC_1_0']);";
        calls.push(doRender({c2Screen:'lead',c2Rank:'net',c2Stage:'wf'},wc));
        res.bodyText=d.body.innerText||'';
        res.hasRealNet=res.bodyText.indexOf('$4,400')>=0;
        res.hasThinWord=res.bodyText.toLowerCase().indexOf('thin test')>=0;
        var markEl=[].filter.call(d.querySelectorAll('[title]'),function(e){
          return /took only 12 trade/i.test(e.getAttribute('title')||'');})[0];
        res.markTitle=markEl?markEl.getAttribute('title'):null;
        dfxCase('h7_thin_shows_figures_and_mark',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'the thin run still prints its real net, not a dash':res.hasRealNet,
          'a "thin test" mark is shown':res.hasThinWord,
          'the mark hover names the exact trade count and the 30-trade floor':!!res.markTitle&&res.markTitle.indexOf('30')>=0
        },res);
      })();

      // -- h8: the comparison table (PICK RUNS/CHAMPIONS) never gives a thin test the best
      //    mark, even when its raw NET is the larger of the two picked runs --
      __B(128)&&(function(){
        var THIN=hWfFold(960006,'ZTHIND_1_0.py',10,120000,4.0);
        var CLEAR=hWfFold(960007,'ZCLEARD_1_0.py',35,6000,1.3);
        var W=dfxWin([THIN,CLEAR]),calls=[],res={};
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',cmpIds:[THIN.id,CLEAR.id],c2Stage:'wf'},W));
        var bestSpans=[].map.call(d.querySelectorAll('span[title="best of the picked runs on this row"]'),
          function(s){return (s.textContent||'').trim();});
        res.bestSpans=bestSpans;
        res.thinNeverBest=bestSpans.indexOf('$120,000')<0;
        res.clearIsBestSomewhere=bestSpans.indexOf('$6,000')>=0;
        dfxCase('h8_thin_never_bestmark',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'the thin run (bigger raw NET) never takes the best mark':res.thinNeverBest,
          'the run that cleared the floor takes a best mark somewhere':res.clearIsBestSomewhere
        },res);
      })();

      // -- h9: the thin-test floor is a WALK-FORWARD-only rule - the same run on the
      //    LOCKBOX stage carries no thin mark and is not sunk --
      __B(129)&&(function(){
        var THIN=hWfFold(960008,'ZTHINE_1_0.py',10,500,1.2);
        THIN.validate.lockbox=Object.assign({},THIN.validate.lockbox,{trades:200,pnl:5000,pf:1.3,win_rate:35,pass:true});
        // 2026-09-28: must not inherit FIX's own gate_validate.ungated_lockbox (_lbWarmOf) - this
        //   case's LOCKBOX net has to be THIN's own $5,000, not a swapped, unrelated reading.
        delete THIN.gate_validate;
        var W=dfxWin([THIN]),calls=[],res={};
        calls.push(doRender({c2Screen:'lead',c2Rank:'net',c2Stage:'lb'},W));
        res.bodyText=d.body.innerText||'';
        res.hasThinWordOnLb=res.bodyText.toLowerCase().indexOf('thin test')>=0;
        res.hasLbNet=res.bodyText.indexOf('$5,000')>=0;
        dfxCase('h9_thin_floor_only_on_wf',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'on LOCKBOX the same run carries no thin-test mark':!res.hasThinWordOnLb,
          'its LOCKBOX net prints normally':res.hasLbNet
        },res);
      })();

      // shared fixture builder for h10-h12 (gap chip): a run with BOTH the crowning score
      // (gate_validate.ungated_wf) and the walk-forward test (validate.wf_oos), pooled
      // trades/net kept consistent with FIX's own 8 folds so the engine's own consistency
      // check accepts the test.
      function hGapRun(id,name,fixedPf,retunedPf,dropWfOos,dropCrown){
        var x=dfxClone(FIX);x.id=String(id);x.strategy=name;x.starred=false;
        if(dropCrown){delete x.gate_validate;delete x.ml_gate;}
        else{x.gate_validate.ungated_wf=Object.assign({},x.gate_validate.ungated_wf,{profit_factor:fixedPf,num_trades:1895,total_pnl:12169.71});}
        var folds=x.top10_results.filter(function(f){return f&&f.fold!=null;});
        var sT=folds.reduce(function(a,f){return a+(+f.oos_trades||0);},0);
        var sN=folds.reduce(function(a,f){return a+(+f.oos_pnl||0);},0);
        if(!dropWfOos){
          x.validate.wf_oos={v:1,trades:sT,net:sN,wins:300,profit_factor:retunedPf,gross_loss:1,n_folds:folds.length,
            from:'2016-05-02',to:'2025-02-11',years:8.8,max_drawdown:-500,sharpe:1.1,sortino:1.5,
            equity:folds.map(function(_,i){return (i+1)*100;}),
            folds:folds.map(function(f){return {f:f.fold,from:'2016-05-02',to:'2025-02-11',trades:f.oos_trades,net:f.oos_pnl};}),
            fold_idx:folds.map(function(_,i){return i;})};
        }else{delete x.validate.wf_oos;}
        return x;
      }

      // -- h10: the gap chip reads (fixed - retuned) / fixed as a percentage of the
      //    crowning score, on the leaderboard's expanded run row --
      __B(130)&&(function(){
        var G=hGapRun(960020,'ZGAP_1_0.py',1.50,1.20,false,false);
        var W=dfxWin([G]),calls=[],res={};
        var wc=W+"window._c2Open=new Set(['ZGAP_1_0']);";
        calls.push(doRender({c2Screen:'lead',c2Rank:'net',c2Stage:'wf'},wc));
        var chip=[].filter.call(d.querySelectorAll('.c2-pill'),function(e){return /^gap /i.test((e.textContent||'').trim());})[0];
        res.chipText=chip?(chip.textContent||'').trim():null;
        res.chipTitle=chip?chip.getAttribute('title'):null;
        dfxCase('h10_gapchip_percent',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'a gap chip is shown':!!chip,
          'the chip reads gap 20% ((1.50-1.20)/1.50)':res.chipText==='gap 20%',
          'the hover names the crowning score as 20% above the walk-forward test':!!res.chipTitle&&res.chipTitle.indexOf('20%')>=0&&res.chipTitle.indexOf('above')>=0&&res.chipTitle.indexOf('walk-forward test')>=0
        },res);
      })();

      // -- h11: a pinned run (fixed PF === re-tuned PF) shows 'same reading', never 'gap 0%' --
      __B(131)&&(function(){
        var G=hGapRun(960021,'ZGAPPIN_1_0.py',1.35,1.35,false,false);
        var W=dfxWin([G]),calls=[],res={};
        var wc=W+"window._c2Open=new Set(['ZGAPPIN_1_0']);";
        calls.push(doRender({c2Screen:'lead',c2Rank:'net',c2Stage:'wf'},wc));
        var pills=[].map.call(d.querySelectorAll('.c2-pill'),function(e){return (e.textContent||'').trim();});
        res.pills=pills;
        res.hasSame=pills.indexOf('same reading')>=0;
        res.hasZeroPct=pills.indexOf('gap 0%')>=0;
        dfxCase('h11_gapchip_pinned_equal',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'the chip says same reading, not a number':res.hasSame,
          'it never shows gap 0%':!res.hasZeroPct
        },res);
      })();

      // -- h12: only one of the two readings saved -> no gap chip at all --
      __B(132)&&(function(){
        var G=hGapRun(960022,'ZGAPMISS_1_0.py',1.50,1.20,true,false);
        var W=dfxWin([G]),calls=[],res={};
        var wc=W+"window._c2Open=new Set(['ZGAPMISS_1_0']);";
        calls.push(doRender({c2Screen:'lead',c2Rank:'net',c2Stage:'wf'},wc));
        var pills=[].map.call(d.querySelectorAll('.c2-pill'),function(e){return (e.textContent||'').trim();});
        res.pills=pills;
        res.hasGapWord=pills.some(function(t){return /^gap /i.test(t)||t==='same reading';});
        dfxCase('h12_gapchip_missing_reading',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'no gap chip shows when the walk-forward test was not saved':!res.hasGapWord
        },res);
      })();

      // -- h13: LOCKBOX is framed as a veto, not a ranking, on the LEADERBOARD and on
      //    PICK RUNS/CHAMPIONS - present on the LOCKBOX stage, absent elsewhere --
      __B(133)&&(function(){
        var calls=[],res={};
        calls.push(doRender({c2Screen:'lead',c2Stage:'lb'}, FIX_WIN));
        var noteLb=d.querySelector('.c2-note');
        res.leadLbNote=noteLb?(noteLb.textContent||''):'';
        calls.push(doRender({c2Screen:'lead',c2Stage:'wf'}, FIX_WIN));
        var noteWf=d.querySelector('.c2-note');
        res.leadWfNote=noteWf?(noteWf.textContent||''):'';
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',cmpIds:[String(FIX.id)],c2Stage:'lb'}, FIX_WIN));
        var notePick=d.querySelector('.c2-note');
        res.pickLbNote=notePick?(notePick.textContent||''):'';
        function saysVeto(t){return t.indexOf('one look')>=0&&t.indexOf('11%')>=0&&t.indexOf('half the time')>=0;}
        dfxCase('h13_lockbox_veto_note',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'LEADERBOARD, LOCKBOX stage: the veto note is there':saysVeto(res.leadLbNote),
          'LEADERBOARD, WALK-FORWARD stage: no veto note':!saysVeto(res.leadWfNote),
          'PICK RUNS, LOCKBOX stage: the veto note is there too':saysVeto(res.pickLbNote)
        },res);
      })();

      // -- h14: the RUNBOARD carries the same veto wording in its info hover on LOCKBOX --
      __B(134)&&(function(){
        var calls=[],res={};
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'lb'}, FIX_WIN));
        var pops=[].map.call(d.querySelectorAll('[data-infopop]'),function(e){
          try{return decodeURIComponent(e.getAttribute('data-infopop'));}catch(_){return '';}});
        res.lbPop=pops.filter(function(t){return t.indexOf('one look')>=0;})[0]||'';
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'wf'}, FIX_WIN));
        var popsWf=[].map.call(d.querySelectorAll('[data-infopop]'),function(e){
          try{return decodeURIComponent(e.getAttribute('data-infopop'));}catch(_){return '';}});
        res.wfHasVeto=popsWf.some(function(t){return t.indexOf('one look')>=0&&t.indexOf('pass-or-fail')>=0;});
        dfxCase('h14_lockbox_veto_runboard',calls,{
          'renders OK':calls.every(function(c){return c==='OK';}),
          'RUNBOARD info hover on LOCKBOX names the veto (one look, 11%, half the time)':res.lbPop.indexOf('11%')>=0&&res.lbPop.indexOf('half the time')>=0,
          'the same hover on WALK-FORWARD does not carry the veto wording':!res.wfHasVeto
        },res);
      })();

      // -- i1 (F25, audit3_report.md, 2026-09-24): RUNBOARD grid, WINDOW row on IS and LB now
      //    reads THIS STAGE'S OWN stretch (dates + years, the same _rbYrs the MAR / TRADES-per-
      //    YR rows beside it divide by), instead of the whole run's span next to figures measured
      //    over a fraction of it. Three run shapes, rendered through the board hosted in COMPARE
      //    (the one the owner uses): a plain run (IS = 75% of the tuning window from its own
      //    start, LB = the saved lockbox dates), a BOOK (IS = book start to its own lockbox door,
      //    LB = that door to book end - exact dates, no reconstruction), and a LEGACY run with no
      //    windows/lockbox saved at all (LB dashes honestly with a reason instead of showing the
      //    whole run under the LB caption). FULL and WF are unchanged, checked here to prove it.
      //    Every figure below is hand-computed from the seeded dates (_yrsBetween's own linear
      //    ms/365.25-day formula: 2010-06-07..2020-06-07 is 10.0y, x0.75 IS-split = 7.5y,
      //    reconstructed via the SAME t0+y*365.25*864e5 arithmetic _rbStageRange itself uses ->
      //    2017-12-06; 2025-06-30..2026-06-30 = 1.0y exactly, no reconstruction on LB;
      //    2010-06-07..2024-06-07 = 14.0y and 2024-06-07..2026-06-30 = 2.1y for the book, both
      //    exact, no reconstruction at all) and was checked against a real render before being
      //    written here, so a wrong number fails, not just a missing row.
      __B(135)&&(function(){
        var RID=String(+FIX.id+620101), BID=String(+FIX.id+620102), LID=String(+FIX.id+620103);
        var R=JSON.parse(JSON.stringify(FIX));
        R.id=RID;R.strategy='ZF25WIN_1_0.py';R.starred=false;R.multiplier=1;
        R.date_from='2010-06-07';R.date_to='2026-06-30';
        R.best_pnl_usd=50000;R.best_dd_usd=5000;R.best_pf=1.2;R.best_trades=300;
        R.validate={verdict:'PASS',total_dd:-5000,total_win_rate:45,total_avg_win:600,total_avg_loss:-400,
          lockbox:{pnl:8000,pf:1.2,trades:40,pass:true},
          windows:{optimize:['2010-06-07','2020-06-07'],lockbox:['2025-06-30','2026-06-30']}};
        var BK=JSON.parse(JSON.stringify(FIX));
        BK.id=BID;BK.strategy='BOOK: F25 PROBE';BK.starred=false;BK.multiplier=1;
        BK.date_from='2010-06-07';BK.date_to='2026-06-30';
        BK.book={name:'F25 PROBE',legs:[{strategy:'AAA_1_0.py',weight:1},{strategy:'BBB_1_0.py',weight:1}],
          whole:{total_pnl:40000,max_drawdown:6000,num_trades:400,profit_factor:1.3},
          pre_lockbox:{total_pnl:30000,max_drawdown:6000,num_trades:300},
          lockbox:{total_pnl:10000,num_trades:100,win_rate:44,profit_factor:1.25,max_drawdown:4000},
          lockbox_from:'2024-06-07',date_from:'2010-06-07',date_to:'2026-06-30'};
        BK.validate={verdict:'PASS',lockbox:{pnl:10000,pf:1.25,trades:100,pass:true},book:true};
        var L=JSON.parse(JSON.stringify(FIX));
        L.id=LID;L.strategy='ZF25LEGACY_1_0.py';L.starred=false;L.multiplier=1;
        L.date_from='2010-06-07';L.date_to='2026-06-30';
        L.best_pnl_usd=20000;L.best_dd_usd=4000;L.best_pf=1.1;L.best_trades=150;
        L.validate={verdict:'PASS',total_dd:-4000};   // no windows, no lockbox saved at all
        var wc="var R="+JSON.stringify(R)+";var B="+JSON.stringify(BK)+";var L="+JSON.stringify(L)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(R),f(B),f(L)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();";
        function rowsOf(){var o={};
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(tr){
            var c=tr.children;if(c.length<2)return;
            var lab=(c[0].textContent||'').trim();if(!lab)return;
            o[lab]=[].slice.call(c,1).map(function(td){return (td.textContent||'').trim();});});
          return o;}
        function titleFor(lab,substr){var found=null;
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(tr){
            var c=tr.children;if(c.length<2)return;
            if((c[0].textContent||'').trim()!==lab)return;
            [].forEach.call(c,function(td){if(found)return;
              var t=(td.textContent||'').trim();if(t.indexOf(substr)<0)return;
              var h=td.querySelector('[title]');found=h?h.getAttribute('title'):(td.getAttribute('title')||'');});});
          return found;}
        var calls=[],per={},titles={};
        ['is','lb','full','wf'].forEach(function(smp){
          calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:smp,cmpIds:[RID,BID,LID]}, wc));
          per[smp]=rowsOf();
          // read the dash's own hover WHILE this stage's render is still on screen - titleFor
          //   reads the live DOM, so it must run inside this loop, not after it has moved on.
          titles[smp]=titleFor('WINDOW','—');
        });
        var isTxt=(per.is['WINDOW']||[]).join(' | '), lbTxt=(per.lb['WINDOW']||[]).join(' | '),
            fullTxt=(per.full['RUN WINDOW']||[]).join(' | ');
        var lbDashCount=(per.lb['WINDOW']||[]).filter(function(t){return t==='—';}).length;
        var legacyLbTitle=titles.lb;
      // -- k1 (MANAGER WATCH LIST, 2026-09-26): a single Firestore doc (users/{uid}/meta/
      //    runboard_watch) the page only reads. A WATCH chip on the RUNBOARD family bar switches
      //    the board from one champion per family to every listed run; a LANE VERDICT row on the
      //    matrix shows each chat's verdict in every board view; a listed id missing from history
      //    is reported instead of silently dropped. No Firestore in this probe: window._rbWatch is
      //    stubbed directly before each render (the page's own loader only ever fires when its
      //    state is 'idle', so a stubbed non-idle state is never clobbered by a real fetch).
      __B(136)&&(function(){
        function mkW(off,strat,champ,dFrom,dTo){
          var o=JSON.parse(JSON.stringify(FIX));
          o.id=String(+FIX.id+off);o.strategy=strat;o.starred=false;o.multiplier=1;
          delete o.famKey;delete o.famSeq;
          o.date_from=dFrom;o.date_to=dTo;
          o.best_pnl_usd=champ?80000:20000;o.best_dd_usd=champ?8000:9000;
          o.validate={verdict:'PASS',total_dd:champ?-8000:-9000,
            n_pass:champ?5:2,n_gates:5,wfe:champ?1:0,dsr:champ?1:0,
            lockbox:{pnl:champ?9000:1000,pf:champ?1.3:1.0,trades:40,pass:!!champ}};
          return o;
        }
        var LF='2010-06-07', LT='2026-06-30';
        var WA1=mkW(680001,'ZWATCHA_1_0.py',true,LF,LT), WA2=mkW(680002,'ZWATCHA_1_0.py',false,LF,LT),
            WA3=mkW(680003,'ZWATCHA_1_0.py',false,LF,LT), WA4=mkW(680004,'ZWATCHA_1_0.py',false,LF,LT),
            WA5=mkW(680005,'ZWATCHA_1_0.py',false,LF,LT), WA6=mkW(680006,'ZWATCHA_1_0.py',false,LF,LT);
        var WB1=mkW(680011,'ZWATCHB_1_0.py',true,LF,LT), WB2=mkW(680012,'ZWATCHB_1_0.py',false,LF,LT),
            WB3=mkW(680013,'ZWATCHB_1_0.py',false,LF,LT), WB4=mkW(680014,'ZWATCHB_1_0.py',false,LF,LT),
            WB5=mkW(680015,'ZWATCHB_1_0.py',false,LF,LT);
        var WC1=mkW(680021,'ZWATCHC_1_0.py',true,'2025-01-01','2025-06-01'); // under 2 years - a short sample
        var MISS1=String(+FIX.id+680091), MISS2=String(+FIX.id+680092);
        var ALL=[WA1,WA2,WA3,WA4,WA5,WA6,WB1,WB2,WB3,WB4,WB5,WC1];
        var wc="var RS="+JSON.stringify(ALL)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=RS.map(f);window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        var DOC_RUNS=[
          {id:+WA1.id,family:'ZWATCHA',lane:'NOISE',verdict:'LIVE - Webull test leg',note:'watch note A1',added_by:'MANAGER',added_at:'2026-09-20',verdict_by:'NOISE',verdict_at:'2026-09-26'},
          {id:+WA2.id,family:'ZWATCHA',lane:'NOISE',verdict:'',added_by:'MANAGER',added_at:'2026-09-20',verdict_by:'',verdict_at:'2026-09-25'},
          {id:+WA3.id,family:'ZWATCHA',lane:'NOISE',verdict:'CANDIDATE'},
          {id:+WA4.id,family:'ZWATCHA',lane:'NOISE',verdict:'CANDIDATE'},
          {id:+WA5.id,family:'ZWATCHA',lane:'NOISE',verdict:'PARKED'},
          {id:+WA6.id,family:'ZWATCHA',lane:'NOISE',verdict:'PARKED'},
          {id:+WB2.id,family:'ZWATCHB',lane:'DIP',verdict:'CANDIDATE'},
          {id:+WB3.id,family:'ZWATCHB',lane:'DIP',verdict:'CANDIDATE'},
          {id:+WB4.id,family:'ZWATCHB',lane:'DIP',verdict:'PARKED'},
          {id:+WB5.id,family:'ZWATCHB',lane:'DIP',verdict:'PARKED'},
          {id:+WC1.id,family:'ZWATCHC',lane:'NOISE',verdict:'PARKED',verdict_at:'2026-09-24'},
          {id:MISS1,family:'GHOST',lane:'GHOST',verdict:'DEAD'},
          {id:MISS2,family:'GHOST',lane:'GHOST',verdict:'DEAD'}
        ];
        var wOk="window._rbWatch={state:'ok',runs:"+JSON.stringify(DOC_RUNS)+",at:Date.now()};";
        var wNone="window._rbWatch={state:'none',runs:[],at:Date.now()};";
        var wLoading="window._rbWatch={state:'loading',runs:[],at:Date.now()};";
        var allErrors=[],allUncaught=[];
        function acc(){allErrors=allErrors.concat(sink.errors);allUncaught=allUncaught.concat(sink.uncaught);}
        function rowLabelled(lbl){var tr=null;
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(t){
            if(tr)return;var c=t.children;if(!c.length)return;
            if((c[0].textContent||'').trim()===lbl)tr=t;});
          return tr;}
        function cellFor(lbl,id){var tr=rowLabelled(lbl);if(!tr)return null;return tr.querySelector('td[data-rbc="'+id+'"]');}
        function titleOf(cell){if(!cell)return '';var h=cell.querySelector('[title]');return h?(h.getAttribute('title')||''):(cell.getAttribute('title')||'');}

        // render 1: WATCH active, doc loaded with 13 listed runs (11 found, 2 missing)
        var c1=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbFam:'__WATCH__'}, wc+wOk); acc();
        var chip1=d.querySelector('[data-rbfam="__WATCH__"]');
        var chipText1=chip1?(chip1.textContent||'').trim():'';
        var chipTitle1=chip1?(chip1.getAttribute('title')||''):'';
        var watchCols=d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]').length;
        var thWC1=d.querySelector('#rb-mtx-box table thead th[data-rbc="'+WC1.id+'"]');
        var wc1HasWarn=thWC1?/⚠/.test(thWC1.innerHTML):false;
        var bodyTxt1=(d.body&&(d.body.innerText||d.body.textContent))||'';
        var missNoteOk=bodyTxt1.indexOf(MISS1)>=0&&bodyTxt1.indexOf(MISS2)>=0
          &&(bodyTxt1.indexOf('no longer in your history')>=0||bodyTxt1.indexOf('LOAD ALL')>=0);
        var cellA1_w=cellFor('LANE VERDICT',WA1.id), cellA2_w=cellFor('LANE VERDICT',WA2.id);
        var a1Txt=cellA1_w?(cellA1_w.textContent||'').trim():null;
        var a1Title=titleOf(cellA1_w);
        var a2Txt=cellA2_w?(cellA2_w.textContent||'').trim():null;

        // render 2: rbFam cleared -- back to one champion per family
        var c2=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full'}, wc+wOk); acc();
        var champCols=d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]').length;
        var champHasA1=!!d.querySelector('#rb-mtx-box table thead th[data-rbc="'+WA1.id+'"]');
        var champHasB1=!!d.querySelector('#rb-mtx-box table thead th[data-rbc="'+WB1.id+'"]');
        var cellA1_c=cellFor('LANE VERDICT',WA1.id), cellB1_c=cellFor('LANE VERDICT',WB1.id);
        var a1TxtChamp=cellA1_c?(cellA1_c.textContent||'').trim():null;
        var b1Txt=cellB1_c?(cellB1_c.textContent||'').trim():null;
        var b1Title=titleOf(cellB1_c);

        // render 3: doc state 'none' -- no chip
        var c3=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full'}, wc+wNone); acc();
        var chip3=d.querySelector('[data-rbfam="__WATCH__"]');

        // render 4: rbFam already on WATCH while the doc is still loading, nothing cached yet
        var c4=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbFam:'__WATCH__'}, wc+wLoading); acc();
        var bodyTxt4=(d.body&&(d.body.innerText||d.body.textContent))||'';
        var loadingShown=bodyTxt4.indexOf('loading the watch list')>=0;

        // render 5 (lead review): WATCH saved but the doc turned out missing - one champion per
        //   family, and one line saying why, never an empty board
        var c5=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbFam:'__WATCH__'}, wc+wNone); acc();
        var fbCols=d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]').length;
        var bodyTxt5=(d.body&&(d.body.innerText||d.body.textContent))||'';
        var fbNote=bodyTxt5.indexOf('could not be read right now')>=0;
        // render 6 (lead review): a refresh in flight over a list already read keeps the chip and
        //   the watch view on screen
        var wRefresh="window._rbWatch={state:'loading',runs:"+JSON.stringify(DOC_RUNS)+",at:Date.now()};";
        var c6=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbFam:'__WATCH__'}, wc+wRefresh); acc();
        var chip6=d.querySelector('[data-rbfam="__WATCH__"]');
        var refreshCols=d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]').length;

        dfxCase('k1_watch_list', [c1,c2,c3,c4,c5,c6], {
          'renders OK on every state (loaded / cleared / none / loading / fallback / refresh)': [c1,c2,c3,c4,c5,c6].every(function(c){return c==='OK';}),
          'WATCH saved but the doc missing: one champion per family (2 columns), not an empty board': fbCols===2,
          'and one line says the watch list could not be read': fbNote,
          'a refresh in flight over a list already read keeps the WATCH chip up': !!chip6,
          'and keeps the watch view on screen (11 columns)': refreshCols===11,
          'no console errors or uncaught exceptions across any render': allErrors.length===0&&allUncaught.length===0,
          'the WATCH chip shows the doc’s own count (13 listed, including the 2 not yet loaded)': chipText1.indexOf('WATCH')>=0&&chipText1.indexOf('13')>=0,
          'the chip hover names MANAGER, the weekly report and the LANE VERDICT row': chipTitle1.indexOf('MANAGER watch list')>=0&&chipTitle1.indexOf('LANE VERDICT')>=0&&chipTitle1.indexOf('Ask MANAGER')>=0,
          'the watch view shows more than 10 runs (the old champion-only cap does not apply)': watchCols===11,
          'a short-sample watched run stays on the board and keeps its warning mark': !!thWC1&&wc1HasWarn,
          'a listed id missing from history is reported under the list, by number': missNoteOk,
          'a watched run’s LANE VERDICT cell shows its verdict text': a1Txt==='LIVE - Webull test leg',
          'that cell’s hover names the lane chat, the verdict date and the note': a1Title.indexOf('NOISE chat')>=0&&a1Title.indexOf('2026-09-26')>=0&&a1Title.indexOf('watch note A1')>=0,
          'a watched run with no verdict yet reads plainly, not blank': a2Txt==='no verdict yet',
          'clearing rbFam returns the board to one champion per family (2 columns, not 11)': champCols===2,
          'the two champions are family A and family B’s real top scorers': champHasA1&&champHasB1,
          'outside watch mode the watched champion still shows its verdict': a1TxtChamp==='LIVE - Webull test leg',
          'the champion NOT on the watch list shows a dash instead of a verdict': b1Txt==='—',
          'that dash explains why in plain language': b1Title==='not on the MANAGER watch list',
          'doc state none shows no WATCH chip': !chip3,
          'rbFam already on WATCH while the doc is still loading says so instead of showing champions': loadingShown
        }, {chipText1:chipText1,watchCols:watchCols,champCols:champCols,a1Txt:a1Txt,a2Txt:a2Txt,b1Txt:b1Txt,missNoteOk:missNoteOk,loadingShown:loadingShown,fbCols:fbCols,fbNote:fbNote,chip6:!!chip6,refreshCols:refreshCols});
      })();

      // -- k2 (MANAGER WATCH LIST runs outside the loaded window, 2026-09-26 follow-up): the
      //    page only loads ~75 runs (+ starred) into runHistory / window._starRuns, so a
      //    watched run older than that window falls through both and is fetched separately by
      //    _rbWatchRunsMaybeLoad into window._rbWatchRuns - read ONLY by the watch view's own
      //    _wFind, never folded into any other pool. No Firestore in this probe: _rbWatchRuns /
      //    _rbWatchRunsState / _rbWatchRunsWant are stubbed directly, same as _rbWatch above.
      __B(137)&&(function(){
        function mkR(id,champ){
          var o=JSON.parse(JSON.stringify(FIX));
          o.id=String(id);o.strategy='ZWFETCH_1_0.py';o.starred=false;o.multiplier=1;
          delete o.famKey;delete o.famSeq;
          o.date_from='2010-06-07';o.date_to='2026-06-30';
          o.best_pnl_usd=champ?80000:20000;o.best_dd_usd=champ?8000:9000;
          o.validate={verdict:'PASS',total_dd:champ?-8000:-9000,
            n_pass:champ?5:2,n_gates:5,wfe:champ?1:0,dsr:champ?1:0,
            lockbox:{pnl:champ?9000:1000,pf:champ?1.3:1.0,trades:40,pass:!!champ}};
          return o;
        }
        var IN1=mkR(String(+FIX.id+680101),true);   // loaded normally, inside runHistory
        var OUT1=String(+FIX.id+680102);             // outside the loaded window - fetched by id
        var OUT1_ROW=mkR(OUT1,false);
        var wc="var RS="+JSON.stringify([IN1])+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=RS.map(f);window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        var DOC_RUNS=[{id:+IN1.id,family:'ZWFETCH',lane:'NOISE',verdict:'CANDIDATE'},
                      {id:OUT1,family:'ZWFETCH',lane:'NOISE',verdict:'CANDIDATE'}];
        var wOk="window._rbWatch={state:'ok',runs:"+JSON.stringify(DOC_RUNS)+",at:Date.now()};";
        var allErrors=[],allUncaught=[];
        function acc(){allErrors=allErrors.concat(sink.errors);allUncaught=allUncaught.concat(sink.uncaught);}

        // render 1: the fetch for the missing id is still in flight - the note names it as
        //   "loading", and it is not yet a column
        var wLoading="window._rbWatchRuns=[];window._rbWatchRunsState='loading';window._rbWatchRunsWant=["+JSON.stringify(OUT1)+"];";
        var c1=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbFam:'__WATCH__'}, wc+wOk+wLoading); acc();
        var bodyTxt1=(d.body&&(d.body.innerText||d.body.textContent))||'';
        var loadingNoteOk=bodyTxt1.indexOf('loading #'+OUT1)>=0;
        var out1ColLoading=!!d.querySelector('#rb-mtx-box table thead th[data-rbc="'+OUT1+'"]');

        // render 2: the fetch resolved into window._rbWatchRuns - the id now renders as a
        //   column and the loading note is gone
        var wDone="window._rbWatchRuns=[f("+JSON.stringify(OUT1_ROW)+")];window._rbWatchRunsState='ok';window._rbWatchRunsWant=[];";
        var c2=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbFam:'__WATCH__'}, wc+wOk+wDone); acc();
        var out1ColDone=!!d.querySelector('#rb-mtx-box table thead th[data-rbc="'+OUT1+'"]');
        var watchCols2=d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]').length;
        var bodyTxt2=(d.body&&(d.body.innerText||d.body.textContent))||'';
        var noLoadingLeft=bodyTxt2.indexOf('loading #'+OUT1)<0;

        // render 3: champion view (rbFam cleared) - window._rbWatchRuns must stay invisible to
        //   every other pool (LEADERBOARD / CHAMPIONS / champion-per-family)
        var c3=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full'}, wc+wOk+wDone); acc();
        var champHasOut1=!!d.querySelector('#rb-mtx-box table thead th[data-rbc="'+OUT1+'"]');
        var champCols3=d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]').length;

        dfxCase('k2_watch_fetch', [c1,c2,c3], {
          'renders OK while loading, once resolved, and in the champion view': [c1,c2,c3].every(function(c){return c==='OK';}),
          'while the fetch is in flight the note reads "loading #<id>" for the id being fetched': loadingNoteOk,
          'that id is not yet a column while its fetch is in flight': !out1ColLoading,
          'once the fetch resolves into window._rbWatchRuns, the id renders as a watch column': out1ColDone,
          'the watch view now shows both runs': watchCols2===2,
          'the loading note is gone once the run is found': noLoadingLeft,
          'the champion view (rbFam cleared) does not gain the fetched run': !champHasOut1,
          'the champion view still shows just its one real champion column': champCols3===1,
          'no console errors or uncaught exceptions across any render': allErrors.length===0&&allUncaught.length===0
        }, {out1ColLoading:out1ColLoading,out1ColDone:out1ColDone,watchCols2:watchCols2,champHasOut1:champHasOut1,champCols3:champCols3,loadingNoteOk:loadingNoteOk,noLoadingLeft:noLoadingLeft});
      })();

      // -- k4 (RESEARCH VERDICTS, MANAGER #38 2026-10-05): a watch doc may carry research rows - no engine run, a
      //    non-numeric id, their own wf / lb numbers. They must never become a board column or a "not loaded"
      //    warning, and the WATCH view draws them as HOLLOW rings on the RESEARCH VERDICTS plane next to the
      //    watched engine runs (filled dots); a row with no numbers is listed, not plotted; LB stage reads lb.
      __B(138)&&(function(){
        var R1=JSON.parse(JSON.stringify(FIX));R1.id=String(+FIX.id+690101);R1.starred=false;R1.multiplier=1;
        var wc="var RS="+JSON.stringify([R1])+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=RS.map(f);window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];"
          +"window._rbWatchRuns=[];window._rbWatchRunsState='idle';window._rbWatchRunsWant=[];";
        var RES=[{id:'R2.55',kind:'research',name:'ZDAILYFADE',family:'VWAP',lane:'TV',verdict:'DEAD at Stage A',
                  wf:{roc30:6.1,dd_usd:48604,dd_pct:48.6,roc_pct:9.88}},
                 {id:'R2.52',kind:'research',name:'ZV3',family:'BOOK',lane:'FRONTIER',verdict:'STEP 1 FAIL'},
                 {id:'R2.47',kind:'research',name:'ZRISK',family:'BOOK',lane:'SB',verdict:'FAIL',
                  wf:{roc30:90,dd_usd:40000,dd_pct:40,roc_pct:120},lb:{roc30:150,dd_usd:30000,dd_pct:30,roc_pct:150}}];
        var wOk="window._rbWatch={state:'ok',runs:"+JSON.stringify([{id:+R1.id,family:'ORB',lane:'ORB',verdict:'CANDIDATE'}])
          +",research:"+JSON.stringify(RES)+",at:Date.now()};";
        var allErrors=[],allUncaught=[];
        function acc(){allErrors=allErrors.concat(sink.errors);allUncaught=allUncaught.concat(sink.uncaught);}
        var c1=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbFam:'__WATCH__'}, wc+wOk); acc();
        var tile1=!!d.querySelector('[data-rbres-tile]');
        var rings1=d.querySelectorAll('circle[data-rbres]').length;
        var hollow1=Array.prototype.every.call(d.querySelectorAll('circle[data-rbres]'),function(c){return c.getAttribute('fill')==='none';});
        var rowsListed=d.querySelectorAll('[data-rbres-row]').length;
        var txt1=(d.body&&(d.body.innerText||d.body.textContent))||'';
        var noEngineTag=txt1.indexOf('no engine run')>=0;
        var notPlottedNote=txt1.indexOf('no ROC computed - listed, not plotted')>=0;
        var noResCol=!d.querySelector('#rb-mtx-box table thead th[data-rbc="R2.55"]');
        var noResWarn=txt1.indexOf('#R2.55')<0;
        var c2=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'lb',rbFam:'__WATCH__'}, wc+wOk); acc();
        var rings2=d.querySelectorAll('circle[data-rbres]').length;
        var lbOnly=rings2===1&&!!d.querySelector('circle[data-rbres="R2.47"]');
        var c3=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full'}, wc+wOk); acc();
        var champNoTile=!d.querySelector('[data-rbres-tile]');
        var wNone="window._rbWatch={state:'ok',runs:"+JSON.stringify([{id:+R1.id,family:'ORB',lane:'ORB',verdict:'CANDIDATE'}])+",at:Date.now()};";
        var c4=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbFam:'__WATCH__'}, wc+wNone); acc();
        var oldDocNoTile=!d.querySelector('[data-rbres-tile]');
        dfxCase('k4_watch_research', [c1,c2,c3,c4], {
          'renders OK on the WATCH view (FULL, LB), the champion view and a doc without research rows': [c1,c2,c3,c4].every(function(c){return c==='OK';}),
          'the WATCH view shows the RESEARCH VERDICTS tile': tile1,
          'the two rows with walk-forward numbers are plotted as rings (FULL stage)': rings1===2,
          'every research marker is hollow (fill none)': hollow1,
          'all three research rows are listed under the plane': rowsListed===3,
          'research rows are tagged "no engine run"': noEngineTag,
          'a row without numbers says it is listed, not plotted': notPlottedNote,
          'a research id never becomes a board column': noResCol,
          'a research id never raises a "not loaded" warning': noResWarn,
          'on the LB stage only the row with a lockbox pair is plotted': lbOnly,
          'the champion view (rbFam cleared) has no research tile': champNoTile,
          'a watch doc without research rows draws no tile': oldDocNoTile,
          'no console errors or uncaught exceptions across any render': allErrors.length===0&&allUncaught.length===0
        }, {tile1:tile1,rings1:rings1,hollow1:hollow1,rowsListed:rowsListed,rings2:rings2,champNoTile:champNoTile,oldDocNoTile:oldDocNoTile,errors:allErrors.slice(0,3)});
      })();

        dfxCase('i1_f25_window_stage', calls, {
          'renders OK on IS / LB / FULL / WF': calls.every(function(c){return c==='OK';}),
          'IS and LB use the label WINDOW (not RUN WINDOW)': !!per.is['WINDOW']&&!!per.lb['WINDOW'],
          'WF also uses the label WINDOW': !!per.wf['WINDOW'],
          'FULL keeps the label RUN WINDOW, not WINDOW': !!per.full['RUN WINDOW']&&!per.full['WINDOW'],
          'plain run, IS: starts at the tuning-window date (2010-06-07)': isTxt.indexOf('2010-06-07')>=0,
          'plain run, IS: ends at 2017-12-06 - 75% of the 2010-2020 tuning window, not the lockbox door or run end': isTxt.indexOf('2017-12-06')>=0,
          'plain run, IS: reads 7.5y, never the whole run 16.1y': isTxt.indexOf('7.5y')>=0,
          'plain run, LB: reads the saved lockbox dates 2025-06-30 to 2026-06-30, 1.0y': lbTxt.indexOf('2025-06-30')>=0&&lbTxt.indexOf('2026-06-30')>=0&&lbTxt.indexOf('1.0y')>=0,
          'book, IS: run start to its own lockbox door (2010-06-07 to 2024-06-07), 14.0y - exact': isTxt.indexOf('2024-06-07')>=0&&isTxt.indexOf('14.0y')>=0,
          'book, LB: lockbox door to run end (2024-06-07 to 2026-06-30), 2.1y': lbTxt.indexOf('2024-06-07')>=0&&lbTxt.indexOf('2026-06-30')>=0&&lbTxt.indexOf('2.1y')>=0,
          'legacy run with no saved windows: exactly one dash on LB, not the other two': lbDashCount===1,
          'that dash carries a plain-language reason on hover naming the lockbox': !!legacyLbTitle&&/lockbox window/i.test(legacyLbTitle),
          'FULL is unaffected: every run still reads its whole-run 16.1y': fullTxt.split(' | ').filter(function(t){return t.indexOf('16.1y')>=0;}).length===3
        }, {is:per.is['WINDOW'],lb:per.lb['WINDOW'],full:per.full['RUN WINDOW'],wf:per.wf['WINDOW'],legacyLbTitle:legacyLbTitle});
      })();

      // -- i2 (F30, audit3_report.md, 2026-09-24): book names read like strategy file names on
      //    OVERLAY's own no-curve label builder (never checked r.book), the RUNBOARD matrix
      //    header doubled a run's id when it carries no famKey/famSeq (the audit's own live
      //    "#19 #19"), and ETFDIP read two different abbreviations depending on which screen was
      //    reading it ("ETFDI", un-curated stratInfo fallback, vs "ETFDIP", the family-key table).
      __B(139)&&(function(){
        var BID2=String(+FIX.id+630001), EID=String(+FIX.id+630002), PID=String(+FIX.id+630003);
        var BK2=JSON.parse(JSON.stringify(FIX));
        BK2.id=BID2;BK2.strategy='BOOK: FOUR-LEG: ORB 234 + ENGU-Q 335 + TTM SS x3 + NOISE 304';BK2.starred=false;BK2.multiplier=1;
        delete BK2.equity;
        BK2.book={name:'FOUR-LEG',legs:[{strategy:'ORB_234.py',weight:1},{strategy:'ENGUQ_335.py',weight:1}],
          whole:{total_pnl:500000,max_drawdown:40000,num_trades:4000,profit_factor:1.3},
          pre_lockbox:{total_pnl:400000,max_drawdown:40000,num_trades:3600},
          lockbox:{total_pnl:100000,num_trades:400,win_rate:44,profit_factor:1.3,max_drawdown:20000},
          lockbox_from:'2025-02-11',date_from:'2010-06-07',date_to:'2026-06-30'};
        BK2.validate={verdict:'PASS',lockbox:{pnl:100000,pf:1.3,trades:400,pass:true},book:true};
        var ET=JSON.parse(JSON.stringify(FIX));
        ET.id=EID;ET.strategy='ETFDIP_2_0.py';ET.starred=false;ET.multiplier=1;
        delete ET.famKey;delete ET.famSeq;
        var PL=JSON.parse(JSON.stringify(FIX));
        PL.id=PID;PL.strategy='ZOLDRUN_1_0.py';PL.starred=true;PL.multiplier=1;
        delete PL.famKey;delete PL.famSeq;
        var wc2="var B="+JSON.stringify(BK2)+";var E="+JSON.stringify(ET)+";var P="+JSON.stringify(PL)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(B),f(E),f(P)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        var calls=[];
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'lb',cmpIds:[BID2]}, wc2));
        var noCurve=JSON.parse(w.eval("JSON.stringify((window._cmpEqxNoCurve||[]).map(function(s){return {id:String(s.id),label:s.label};}))"));
        var bookLabel=(noCurve.filter(function(s){return s.id===BID2;})[0]||{}).label||'';
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',cmpIds:[PID,EID]}, wc2));
        var headers=[].map.call(d.querySelectorAll('#rb-mtx-box table th'),function(th){return th.innerHTML;});
        var plainHeader=headers.filter(function(h){return h.indexOf('#'+PID)>=0;})[0]||'';
        var idOccurrences=(plainHeader.replace(/<[^>]*>/g,'').match(new RegExp('#'+PID,'g'))||[]).length;
        var rbFamText=[].map.call(d.querySelectorAll('[data-rbfam]'),function(e){return (e.textContent||'').trim();});
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'champ',c2Stage:'lb'}, wc2));
        var ovlAll=JSON.parse(w.eval("JSON.stringify((window._cmpEqxSeries||[]).concat(window._cmpEqxNoCurve||[]).map(function(s){return {id:String(s.id),label:s.label};}))"));
        var etfOverlayLabel=(ovlAll.filter(function(s){return s.id===EID;})[0]||{}).label||'';
        dfxCase('i2_f30_book_and_naming', calls, {
          'renders OK': calls.every(function(c){return c==='OK';}),
          'a curve-less book on OVERLAY reads as a book, its full name verbatim': bookLabel.indexOf('BOOK ORB + ENGU-Q')===0,
          'RUNBOARD matrix header: a run with no famKey/famSeq shows its id once, not twice': idOccurrences===1,
          'RUNBOARD family chip reads the family in full (DIP since the v73.893 vocabulary)': rbFamText.indexOf('DIP')>=0,
          'OVERLAY run label also reads the family in full (DIP), not truncated': /(^|[^A-Z])DIP [0-9]/.test(etfOverlayLabel)
        }, {bookLabel:bookLabel,plainHeader:plainHeader,idOccurrences:idOccurrences,rbFamText:rbFamText,etfOverlayLabel:etfOverlayLabel});
      })();

      // -- i3 (F30, audit3_report.md, 2026-09-24): a rank number (R1..Rn) belongs only on a
      //    genuinely ranked list (CHAMPIONS or RUNBOARD); a hand-picked list used to print R1..Rn
      //    in pick order as if it were one, on both the newer c2Screen 'cmp' code (OVERLAY / PICK
      //    RUNS) and the older shared _cmpMode code the old tab and the hosted RUNBOARD reuse.
      __B(140)&&(function(){
        var AID3=String(+FIX.id+630011), BID3=String(+FIX.id+630012);
        var A3=JSON.parse(JSON.stringify(FIX));A3.id=AID3;A3.strategy='ZRANKA_1_0.py';A3.starred=false;
        var B3=JSON.parse(JSON.stringify(FIX));B3.id=BID3;B3.strategy='ZRANKB_1_0.py';B3.starred=false;
        var wc3="var A="+JSON.stringify(A3)+";var B="+JSON.stringify(B3)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(A),f(B)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        var calls=[];
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'lb',cmpIds:[AID3,BID3]}, wc3));
        var ovlPickedFwd=w.eval("(window._cmpEqxSeries||[]).some(function(s){return s.rank!=null;})");
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'lb',cmpIds:[BID3,AID3]}, wc3));
        var ovlPickedRev=w.eval("(window._cmpEqxSeries||[]).some(function(s){return s.rank!=null;})");
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'champ',c2Stage:'lb'}, wc3));
        var ovlChampHasRank=w.eval("(window._cmpEqxSeries||[]).length>0&&(window._cmpEqxSeries||[]).every(function(s){return s.rank!=null;})");
        calls.push(doRender({c2Screen:'cmp',c2View:'runs',c2Src:'pick',c2Stage:'lb',cmpIds:[AID3,BID3]}, wc3));
        var runsPickedNoRank=w.eval("(window._cmpEqxSeries||[]).length>0&&(window._cmpEqxSeries||[]).every(function(s){return s.rank==null;})");
        calls.push(doRender({cmpMode:'fam'}, wc3, 'cmp'));
        var oldFamHasRank=w.eval("(window._cmpEqxSeries||[]).length>0&&(window._cmpEqxSeries||[]).every(function(s){return s.rank!=null;})");
        dfxCase('i3_f30_rank_on_picked', calls, {
          'renders OK': calls.every(function(c){return c==='OK';}),
          'OVERLAY PICKED: no run carries a rank number': !ovlPickedFwd,
          'OVERLAY PICKED, reversed pick order: still no rank number': !ovlPickedRev,
          'OVERLAY CHAMPIONS: every drawn run carries a rank number': ovlChampHasRank,
          'PICK RUNS (hosted), PICKED: no run carries a rank number': runsPickedNoRank,
          'the old tab, BY STRATEGY (its own CHAMPIONS mode): every drawn run carries a rank number': oldFamHasRank
        }, {});
      })();

      // -- i4 (F31, audit3_report.md, 2026-09-24): RUNBOARD chart key on LB, a run whose lockbox
      //    took no trades. CONFIRMED ALREADY FIXED on current origin/main (no index.html change
      //    made for this item, per the task's own "verify with a probe case either way; fix only
      //    if still wrong" instruction) - the reason is genuinely "the lockbox took no trades",
      //    not the old false "no curve saved" (the curve IS saved; only the lockbox slice of it
      //    is empty). Locked in here as a regression guard - the audit's own note says the
      //    visible caption wording ("no walk-forward curve") is a separate, already being-fixed
      //    item this task does not touch, so only the underlying reason is asserted here.
      __B(141)&&(function(){
        var EQi4=[];for(var _k=0;_k<343;_k++)EQi4.push(Math.round(_k*50));
        var ZID=String(+FIX.id+630021);
        var Z=JSON.parse(JSON.stringify(FIX));
        Z.id=ZID;Z.strategy='ZLBZERO_1_0.py';Z.starred=false;Z.multiplier=1;Z.equity=EQi4;
        Z.validate={verdict:'FAIL',equity:EQi4,lb_idx:341,total_dd:-3000,
          windows:{optimize:['2010-06-07','2024-06-07'],lockbox:['2025-06-30','2026-06-30']},
          lockbox:{pnl:0,pf:0,trades:0,pass:false}};
        var wc4="var Z="+JSON.stringify(Z)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(Z)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        var call=doRender({c2Screen:'cmp',c2View:'board',c2Stage:'lb',cmpIds:[ZID]}, wc4);
        var noCurve4=JSON.parse(w.eval("JSON.stringify((window._cmpEqxNoCurve||[]).map(function(s){return {id:String(s.id),why:s.why};}))"));
        var zWhy=(noCurve4.filter(function(s){return s.id===ZID;})[0]||{}).why||'';
        dfxCase('i4_f31_lb_zero_reason', [call], {
          'renders OK': call==='OK',
          'a zero-trade lockbox is placed in the no-curve list with a reason, not silently': !!zWhy,
          'the reason names the true cause - the lockbox took no trades': /lockbox.*took no trades/i.test(zWhy),
          'the reason does not claim the curve was never saved (it is saved; only the lockbox slice is empty)': !/no curve saved/i.test(zWhy)&&/is saved/i.test(zWhy)
        }, {zWhy:zWhy});
      })();

      // -- j1 (2026-09-26): RUNBOARD 1E MATRIX grows two rows, ROC % / YR (return band, right
      //    after TOTAL) and SORTINO (reward / risk band, right after SHARPE), reading on every
      //    SAMPLE stage. ROC % / YR is net per year over a fixed account, built from the exact
      //    net and years the TOTAL and MAR rows already read for the stage - checked here by
      //    hand from the fixture's own saved money and dates, never read back off the page.
      //    SORTINO reads the saved walk-forward test on WF, the saved lockbox / whole-run
      //    Sortino on LB / FULL, and dashes on IN-SAMPLE for any plain run (the engine measures
      //    no in-sample Sortino, only a Sharpe). A book has no Sortino on any stage and no
      //    walk-forward test at all, so both new rows dash on WF with the same book reason
      //    every other WF row already gives. A run that also saved a crowning score
      //    (gate_validate.ungated_wf) names it, with its own figure, in the WF ROC cell's own
      //    hover - RUNBOARD's WF stage reads the walk-forward TEST, never that crowned-and-
      //    held-fixed reading.
      __B(142)&&(function(){
        var PID=String(+FIX.id+640101), BID=String(+FIX.id+640102);
        var P=JSON.parse(JSON.stringify(FIX));
        P.id=PID;P.strategy='ZJ1ROC_1_0.py';P.starred=false;P.multiplier=1;delete P.scope;delete P.equity;
        P.date_from='2010-01-01';P.date_to='2030-01-01';
        P.best_pnl_usd=500000;P.best_dd_usd=50000;P.best_pf=1.3;P.best_trades=400;
        P.top10_results=[{fold:1,oos_pnl:25000,oos_trades:60,oos_wins:33},{fold:2,oos_pnl:20000,oos_trades:60,oos_wins:33}];
        P.gate_validate={wf_range:['2015-01-01','2025-01-01'],ungated_wf:{num_trades:150,total_pnl:60000,profit_factor:1.5}};
        P.validate={verdict:'PASS',total_dd:-50000,total_sortino:1.83,
          windows:{lockbox:['2028-01-01','2029-01-01']},
          lockbox:{pnl:45000,pf:1.35,trades:130,pass:true,sortino:2.05,dd:-9000},
          wf_oos:{v:1,trades:120,net:45000,wins:66,profit_factor:1.28,gross_loss:5000,n_folds:2,years:10,
            from:'2015-01-01',to:'2025-01-01',sortino:1.55,sharpe:1.22,max_drawdown:7000,equity:[0,45000]}};
        var B=JSON.parse(JSON.stringify(FIX));
        B.id=BID;B.strategy='BOOK: J1 PROBE';B.starred=false;B.multiplier=1;delete B.scope;delete B.equity;delete B.top10_results;delete B.gate_validate;
        B.date_from='2010-01-01';B.date_to='2030-01-01';
        B.book={name:'J1 PROBE',legs:[{strategy:'AAA_1_0.py',weight:1},{strategy:'BBB_1_0.py',weight:1}],
          whole:{total_pnl:800000,max_drawdown:60000,num_trades:5000,profit_factor:1.4},
          pre_lockbox:{total_pnl:700000,max_drawdown:60000,num_trades:4500},
          lockbox:{total_pnl:100000,num_trades:400,win_rate:44,profit_factor:1.3,max_drawdown:20000},
          lockbox_from:'2028-01-01',date_from:'2010-01-01',date_to:'2030-01-01'};
        B.validate={verdict:'PASS',lockbox:{pnl:100000,pf:1.3,trades:400,pass:true},book:true};
        var wc="var P="+JSON.stringify(P)+";var B="+JSON.stringify(B)+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=[f(P),f(B)];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        function yrsBetween(a,b){var t0=Date.parse(a),t1=Date.parse(b);return (t1>t0)?((t1-t0)/(365.25*86400000)):null;}
        function roc(net,yrs){return (yrs>0)?((net/yrs)/100000*100):null;}
        function numOf(v){return v==null?null:parseFloat(v);}
        function close(a,b,tol){return a!=null&&b!=null&&isFinite(a)&&isFinite(b)&&Math.abs(a-b)<tol;}
        function rbCell(lbl,id){
          var ths=[].slice.call(d.querySelectorAll('#rb-mtx-box th[data-rbc]')),col=-1;
          ths.forEach(function(th,idx){if(th.getAttribute('data-rbc')===String(id))col=idx;});
          if(col<0)return null;
          var found=null;
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(tr){
            if(found)return;var c=tr.children;if(c.length<2)return;
            // 2026-09-28: the ROC row label is now a click-to-switch toggle carrying a
            //   trailing glyph (ROC % / YR -> ROC @ $30K DD), so this looks up by prefix
            //   rather than exact text - SORTINO and every other plain label still matches
            //   exactly, since a prefix match is a superset of an exact one.
            if(dfxN(c[0].textContent).indexOf(lbl)!==0)return;
            found=c[col+1]||null;});
          if(!found)return null;
          var t=found.querySelector('[title]');
          return {v:dfxN(found.textContent),tip:t?(t.getAttribute('title')||''):(found.getAttribute('title')||'')};
        }
        var calls=[],errAcc=[],cell={};
        ['is','lb','full','wf'].forEach(function(smp){
          calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:smp,cmpIds:[PID,BID]}, wc));
          if(sink.errors.length||sink.uncaught.length)errAcc.push(smp+': '+sink.errors.concat(sink.uncaught).join(' | '));
          cell[smp]={pRoc:rbCell('ROC % / YR',PID),pSo:rbCell('SORTINO',PID),bRoc:rbCell('ROC % / YR',BID),bSo:rbCell('SORTINO',BID)};
        });
        var lbYrsP=yrsBetween('2028-01-01','2029-01-01'), lbRocP=roc(45000,lbYrsP);
        var fullYrsP=yrsBetween('2010-01-01','2030-01-01'), fullRocP=roc(500000,fullYrsP);
        var wfRocP=roc(45000,10);
        var bkLbYrs=yrsBetween('2028-01-01','2030-01-01'), bkLbRoc=roc(100000,bkLbYrs);
        var crownYrs=yrsBetween('2015-01-01','2025-01-01'), crownRoc=roc(60000,crownYrs);
        var crownMatch=(cell.wf.pRoc&&cell.wf.pRoc.tip)?cell.wf.pRoc.tip.match(/of (-?[0-9.]+)% a year/):null;
        dfxCase('j1_roc_sortino_rows', calls, {
          'renders OK on IS / LB / FULL / WF': calls.every(function(c){return c==='OK';}),
          'no console errors on any stage': errAcc.length===0,
          'FULL ROC % / YR reads the TOTAL net over the run years': close(numOf(cell.full.pRoc&&cell.full.pRoc.v),fullRocP,0.06),
          'LOCKBOX ROC % / YR reads the lockbox net over the lockbox years': close(numOf(cell.lb.pRoc&&cell.lb.pRoc.v),lbRocP,0.06),
          'LOCKBOX SORTINO is the saved lockbox Sortino, 2.05': close(numOf(cell.lb.pSo&&cell.lb.pSo.v),2.05,0.006),
          'WALK-FORWARD ROC % / YR reads the pooled fold net over the saved test years, 4.5%': close(numOf(cell.wf.pRoc&&cell.wf.pRoc.v),wfRocP,0.06),
          'WALK-FORWARD SORTINO is the saved test Sortino, 1.55': close(numOf(cell.wf.pSo&&cell.wf.pSo.v),1.55,0.006),
          'the WALK-FORWARD ROC cell also names the saved crowning score, with its own figure': !!(cell.wf.pRoc&&cell.wf.pRoc.tip&&/crowning score/i.test(cell.wf.pRoc.tip)&&/not shown here as the test/i.test(cell.wf.pRoc.tip)&&crownMatch&&close(numOf(crownMatch[1]),crownRoc,0.06)),
          'IN-SAMPLE SORTINO dashes for a plain validated run, with a reason naming Sortino and Sharpe': !!(cell.is.pSo&&cell.is.pSo.v==='—'&&/sortino/i.test(cell.is.pSo.tip)&&/sharpe/i.test(cell.is.pSo.tip)),
          "a book's WALK-FORWARD ROC dashes with the book reason": !!(cell.wf.bRoc&&cell.wf.bRoc.v==='—'&&/book/i.test(cell.wf.bRoc.tip)),
          "a book's WALK-FORWARD SORTINO dashes with the book reason": !!(cell.wf.bSo&&cell.wf.bSo.v==='—'&&/book/i.test(cell.wf.bSo.tip)),
          "a book's LOCKBOX ROC reads its own lockbox net over its own lockbox years": close(numOf(cell.lb.bRoc&&cell.lb.bRoc.v),bkLbRoc,0.06)
        }, {cell:cell,fullRocP:fullRocP,lbRocP:lbRocP,wfRocP:wfRocP,bkLbRoc:bkLbRoc,crownRoc:crownRoc,errAcc:errAcc});
      })();

      // -- k3 (2026-09-28, owner via MANAGER): RUNBOARD's LB stage now reads the SAME warm-lockbox
      //    rule EXPLORE already uses (_lbWarmOf, shared by _lbBlk) - the TOTAL row swaps a cold
      //    run's own lockbox money for the continuous replay and tags the cell LB warm, with the
      //    run's own cold figures on hover; TRADES and SORTINO follow through the same _lbBlk
      //    gate. A run that already warmed up, or whose continuous slice holds far fewer trades
      //    than its own cold reading (a different replay, not a warm-up), is untouched. Also the
      //    new ROC % / YR <-> ROC @ $30K DD toggle: dd30 is always this same stage's MAR cell x
      //    30, checked here against the MAR cell itself rather than hand-recomputed, so the two
      //    rows can never quietly drift apart - on LB (a lockbox-only fixture) and on WF (a run
      //    with real walk-forward data, the same shape j1_roc_sortino_rows builds off FIX).
      __B(143)&&(function(){
        var CID=String(+FIX.id+680401), WID=String(+FIX.id+680402), MID=String(+FIX.id+680403), FID=String(+FIX.id+680404);
        function base(id,strat){
          var r=JSON.parse(JSON.stringify(FIX));
          r.id=id;r.strategy=strat;r.starred=false;r.multiplier=20;delete r.equity;delete r.top10_results;delete r.gate_validate;
          r.date_from='2010-01-01';r.date_to='2026-06-01';
          r.validate={verdict:'PASS',total_trades:5000,total_win_rate:41,total_avg_win:150,total_avg_loss:-90,total_dd:9000,
            total_sharpe:1.1,total_sortino:1.6,
            windows:{optimize:['2010-01-01','2018-01-01'],wf_split:'2018-01-01',lockbox:['2025-06-01','2026-06-01']}};
          return r;
        }
        var COLD=base(CID,'ZK3COLD_1_0.py');
        COLD.validate.lockbox={pnl:3996.9,trades:239,pf:1.39,win_rate:44,dd:190,sortino:3.23};
        COLD.gate_validate={ungated_lockbox:{total_pnl:3453.1,num_trades:315,profit_factor:1.259,max_drawdown:-210,sortino:2.478,win_rate:41.5}};
        var WARM=base(WID,'ZK3WARM_1_0.py');
        WARM.validate.windows.warm_days=300;
        WARM.validate.lockbox={pnl:3453.1,trades:315,pf:1.259,win_rate:41.5,dd:210,sortino:2.478};
        WARM.gate_validate={ungated_lockbox:{total_pnl:3453.1,num_trades:315,profit_factor:1.259,max_drawdown:-210,sortino:2.478,win_rate:41.5}};
        var MISMATCH=base(MID,'ZK3MISMATCH_1_0.py');
        MISMATCH.validate.lockbox={pnl:1500,trades:91,pf:1.1,win_rate:30,dd:300,sortino:0.8};
        MISMATCH.gate_validate={ungated_lockbox:{total_pnl:0,num_trades:0,profit_factor:0,max_drawdown:0,sortino:0,win_rate:0}};
        // a plain walk-forward-capable run (same shape j1_roc_sortino_rows builds off FIX) so the
        //   toggle can be checked on WF too, not only on a lockbox-only fixture.
        var WFR=JSON.parse(JSON.stringify(FIX));
        WFR.id=FID;WFR.strategy='ZK3WF_1_0.py';WFR.starred=false;WFR.multiplier=20;delete WFR.scope;delete WFR.equity;
        WFR.date_from='2010-01-01';WFR.date_to='2030-01-01';
        WFR.best_pnl_usd=500000;WFR.best_dd_usd=50000;WFR.best_pf=1.3;WFR.best_trades=400;
        WFR.top10_results=[{fold:1,oos_pnl:25000,oos_trades:60,oos_wins:33},{fold:2,oos_pnl:20000,oos_trades:60,oos_wins:33}];
        WFR.gate_validate={wf_range:['2015-01-01','2025-01-01'],ungated_wf:{num_trades:150,total_pnl:60000,profit_factor:1.5,max_drawdown:-8000}};
        WFR.validate={verdict:'PASS',total_dd:-50000,
          windows:{lockbox:['2028-01-01','2029-01-01']},
          lockbox:{pnl:45000,pf:1.35,trades:130,pass:true,sortino:2.05,dd:9000},
          wf_oos:{v:1,trades:120,net:45000,wins:66,profit_factor:1.28,gross_loss:5000,n_folds:2,years:10,
            from:'2015-01-01',to:'2025-01-01',sortino:1.55,sharpe:1.22,max_drawdown:7000,equity:[0,45000]}};
        var IDS=[CID,WID,MID,FID];
        var wc="var RS="+JSON.stringify([COLD,WARM,MISMATCH,WFR])+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=RS.map(f);window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        function rowLabelled(lbl){var tr=null;
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(t){
            if(tr)return;var c=t.children;if(!c.length)return;
            if(dfxN(c[0].textContent)===lbl)tr=t;});
          return tr;}
        function rocRow(){var tr=null;
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(t){
            if(tr)return;var c=t.children;if(!c.length)return;
            if(c[0].querySelector('[data-rbroc]'))tr=t;});
          return tr;}
        function cellIn(tr,id){return tr?tr.querySelector('td[data-rbc="'+id+'"]'):null;}
        function cellFor(lbl,id){return cellIn(rowLabelled(lbl),id);}
        function numOf(v){return (v==null)?null:parseFloat(String(v).replace(/[^0-9.-]/g,''));}
        function close(a,b,tol){return a!=null&&b!=null&&isFinite(a)&&isFinite(b)&&Math.abs(a-b)<tol;}
        function lbTagInfo(cell){if(!cell)return {has:false,tip:null};
          var spans=[].slice.call(cell.querySelectorAll('span[title]'));
          var tagSpan=spans.filter(function(sp){return (sp.textContent||'').indexOf('LB warm')>=0;})[0]||null;
          return {has:!!tagSpan,tip:tagSpan?tagSpan.getAttribute('title'):null};}
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}

        // render 1: LB, default ROC mode - TOTAL / TRADES / SORTINO / tag checks live here.
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',cmpIds:IDS}, wc));chk('lb-yr');
        var totC=cellFor('TOTAL',CID), totW=cellFor('TOTAL',WID);
        var tagC=lbTagInfo(totC), tagW=lbTagInfo(totW), tagM=lbTagInfo(cellFor('TOTAL',MID));
        var trC=cellFor('TRADES',CID), soC=cellFor('SORTINO',CID), trM=cellFor('TRADES',MID);
        var rocRow1=rocRow(), rocLbl1=rocRow1?dfxN(rocRow1.children[0].textContent):null;
        var hasToggle1=!!(rocRow1&&rocRow1.children[0].querySelector('[data-rbroc]'));

        // render 2: LB, dd30 mode - every column's ROC cell should read 30x its own MAR cell.
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',cmpIds:IDS,rbRocMode:'dd30'}, wc));chk('lb-dd30');
        var rocRow2=rocRow(), rocLbl2=rocRow2?dfxN(rocRow2.children[0].textContent):null;
        var hasToggle2=!!(rocRow2&&rocRow2.children[0].querySelector('[data-rbroc]'));
        var marRow2=rowLabelled('MAR');
        var lbCheck={};
        IDS.forEach(function(id){
          var rc=cellIn(rocRow2,id), mc=cellIn(marRow2,id);
          var rv=rc?numOf(rc.textContent):null, mv=mc?numOf(mc.textContent):null;
          lbCheck[id]={rv:rv,mv:mv,ok:(rv==null&&mv==null)?true:close(rv,(mv==null?null:mv*30),0.2)};
        });

        // render 3: WF, dd30 mode - only WFR carries real walk-forward data on this stage.
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'wf',cmpIds:IDS,rbRocMode:'dd30'}, wc));chk('wf-dd30');
        var rocRow3=rocRow(), marRow3=rowLabelled('MAR');
        var rv3=numOf((cellIn(rocRow3,FID)||{}).textContent), mv3=numOf((cellIn(marRow3,FID)||{}).textContent);
        var hasToggle3=!!(rocRow3&&rocRow3.children[0].querySelector('[data-rbroc]'));

        // renders 4 + 5 - the toggle must work when CLICKED, on BOTH board hosts (hotfix 2026-09-28:
        //   the live check of v73.936 found the label rendered with no click handler on either).
        function rocLblAny(){var tr=null;[].forEach.call(d.querySelectorAll('tr'),function(t){if(tr)return;var c=t.children;
          if(c.length&&c[0].querySelector('[data-rbroc]'))tr=t;});return tr?dfxN(tr.children[0].textContent):null;}
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',cmpIds:IDS}, wc));chk('beta-click');
        var t4=d.querySelector('[data-rbroc]');if(t4)t4.click();chk('beta-click-1');
        var rocLbl4=rocLblAny();
        var t4b=d.querySelector('[data-rbroc]');if(t4b)t4b.click();chk('beta-click-2');
        var rocLbl4b=rocLblAny();
        calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',cmpIds:IDS}, wc, 'cmp'));chk('tab-click');
        var t5=d.querySelector('[data-rbroc]');if(t5)t5.click();chk('tab-click-1');
        var rocLbl5=rocLblAny();

        dfxCase('k3_rb_roc30_warm', calls, {
          'renders OK on LB (both ROC modes) and WF': calls.every(function(c){return c==='OK';}),
          'no console errors on any render': errAcc.length===0,
          "a cold run's LB TOTAL reads $69k - the continuous replay (3453.1 x 20 rounds to $69k), not its own cold $80k": close(numOf(totC&&totC.textContent),69,1),
          'that TOTAL cell carries the LB warm tag': tagC.has,
          "the tag's hover names the run's own cold reading, $79,938 on 239 trades, PF 1.39": (tagC.tip||'').indexOf('$79,938')>=0&&(tagC.tip||'').indexOf('239')>=0&&(tagC.tip||'').indexOf('1.39')>=0,
          'that same cold run reads 315 on the TRADES row, not its own cold 239': close(numOf(trC&&trC.textContent),315,0.5),
          'and 2.48 on the SORTINO row, the continuous reading': close(numOf(soC&&soC.textContent),2.48,0.01),
          'a run that already warmed up keeps its own validate.lockbox, no tag': !tagW.has,
          'a mismatched continuous slice (0 trades) is refused - the run keeps its own 91-trade lockbox, no tag': !tagM.has&&close(numOf(trM&&trM.textContent),91,0.5),
          'the default ROC row label reads ROC % / YR': !!rocLbl1&&rocLbl1.indexOf('ROC % / YR')>=0,
          'the toggle element is on the ROC row in the default mode': hasToggle1,
          'switching the pref to dd30 relabels the row ROC @ $30K DD': !!rocLbl2&&rocLbl2.indexOf('ROC @ $30K DD')>=0&&rocLbl2.indexOf('ROC % / YR')<0,
          'the toggle element is still there in dd30 mode': hasToggle2,
          'on LB every column reads 30x its own MAR cell': IDS.every(function(id){return lbCheck[id].ok;}),
          'on WF the walk-forward run also reads 30x its own MAR cell': close(rv3,(mv3==null?null:mv3*30),0.2)&&mv3!=null,
          'the toggle element is on the ROC row on WF too': hasToggle3,
          'CLICKING the toggle on the COMPARE beta board switches the row to ROC @ $30K DD': !!t4&&!!rocLbl4&&rocLbl4.indexOf('ROC @ $30K DD')>=0,
          'clicking it again switches it back to ROC % / YR': !!t4b&&!!rocLbl4b&&rocLbl4b.indexOf('ROC % / YR')>=0,
          'CLICKING the toggle on the RUNBOARD tab switches the row too': !!t5&&!!rocLbl5&&rocLbl5.indexOf('ROC @ $30K DD')>=0
        }, {rocLbl4:rocLbl4,rocLbl4b:rocLbl4b,rocLbl5:rocLbl5,tagC:tagC,tagW:tagW,tagM:tagM,rocLbl1:rocLbl1,rocLbl2:rocLbl2,lbCheck:lbCheck,rv3:rv3,mv3:mv3,errAcc:errAcc});
      })();

      // -- k5 (DD5, owner GO 2026-10-07 via MANAGER): the RUNBOARD shows DD5 - the average of the 5 worst drawdowns - in
      //    its own row right under DD, read off the saved curve of the stage in view. Hover and tap list the dips; a planted
      //    one-crash curve (worst dip $40k against four $5k dips: DD5 $12k, and 40k > 1.3 x 12k) carries the 1 EPISODE chip
      //    and an even curve does not; three dips read (n=3); a stretch under 60 saved points (the lockbox tail) shows ~ and
      //    makes no one-episode call; a walk-forward test curve with a dip still open at its end
      //    counts it; a saved drawdown deeper than the thinned curve reads pins the deepest dip (the DD the ROC figure
      //    divides by); a non-book in-sample stage and a run with no saved test dash with their reason; the DD row itself
      //    is untouched; the old RUNBOARD tab, the HORIZ table and the WATCH view all carry it; research rows show the
      //    lane's own DD5 or a dash, never a made-up one.
      __B(144)&&(function(){
        var AID=String(+FIX.id+680501), BID=String(+FIX.id+680502), CID=String(+FIX.id+680503), DID=String(+FIX.id+680504), EID=String(+FIX.id+680505);
        var ARROW=String.fromCharCode(8594);
        function curve(depths,step,open){var out=[],lvl=0,cur=0,K=20;function rise(to){var a=cur;for(var j=1;j<=K;j++)out.push(a+(to-a)*j/K);cur=to;}
          depths.forEach(function(dp){lvl+=step;rise(lvl);cur=lvl-dp;out.push(cur);});if(!open)rise(lvl+step);return out;}
        function base(id,strat,eq,dd){
          var r=JSON.parse(JSON.stringify(FIX));
          r.id=id;r.strategy=strat;r.starred=false;r.multiplier=1;
          delete r.equity;delete r.top10_results;delete r.gate_validate;delete r.famKey;delete r.famSeq;
          r.date_from='2010-01-01';r.date_to='2020-01-01';
          r.validate={verdict:'PASS',total_trades:4000,total_dd:dd,equity:eq,lb_idx:eq.length-25,   // a 25-point lockbox tail holding the last dip
            windows:{optimize:['2010-01-01','2019-01-01'],wf_split:'2015-01-01',lockbox:['2019-01-01','2020-01-01']},
            lockbox:{pnl:5000,trades:60,pf:1.3,win_rate:45,dd:3000,sortino:1.5,from:'2019-01-01',to:'2020-01-01'}};
          return r;}
        var A=base(AID,'ZK5ONECRASH_1_0.py',curve([5000,5000,40000,5000,5000],10000),40000);
        A.top10_results=[{fold:1,oos_pnl:25000,oos_trades:60,oos_wins:33},{fold:2,oos_pnl:20000,oos_trades:60,oos_wins:33}];
        A.validate.wf_oos={v:1,trades:120,net:45000,wins:66,profit_factor:1.28,gross_loss:5000,n_folds:2,years:4,
          from:'2015-01-01',to:'2019-01-01',sortino:1.5,sharpe:1.2,max_drawdown:40000,
          equity:curve([5000,5000,40000,5000,5000],10000,true),fold_idx:[0,63],
          folds:[{f:1,from:'2015-01-01',to:'2017-01-01',trades:60,net:25000},{f:2,from:'2017-01-01',to:'2019-01-01',trades:60,net:20000}]};
        var B=base(BID,'ZK5EVEN_1_0.py',curve([9000,10000,11000,10000,9500],20000),11000);
        var C=base(CID,'ZK5THREE_1_0.py',curve([5000,6000,7000],10000),7000);   // 7k is not more than 1.3 x 6k: no chip
        // D: the even curve again, but its SAVED drawdown is $16k where the thinned curve reads $11k - the deepest dip is
        //    pinned to the DD row's figure (the one ROC @ $30K DD divides by): DD5 (16+10+10+9.5+9)/5 = $10.9k, and 16k > 1.3 x 10.9k
        var D=base(DID,'ZK5PINNED_1_0.py',curve([9000,10000,11000,10000,9500],20000),16000);
        // E: the one-crash shape again on an 11-point curve - too few points to tell dips apart: ~, and no 1 EPISODE call
        var E=base(EID,'ZK5SHORT_1_0.py',[10000,5000,20000,15000,30000,-10000,40000,35000,50000,45000,60000],40000);E.validate.lb_idx=8;
        var IDS=[AID,BID,CID,DID,EID];
        var wc="var RS="+JSON.stringify([A,B,C,D,E])+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=RS.map(f);window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];"
          +"window._rbWatchRuns=[];window._rbWatchRunsState='idle';window._rbWatchRunsWant=[];";
        function rowOf(lbl,scope){var tr=null;[].forEach.call(d.querySelectorAll((scope||'#rb-mtx-box')+' table tr'),function(t){
          if(tr)return;var c=t.children;if(!c.length)return;if(dfxN(c[0].textContent)===lbl)tr=t;});return tr;}
        function cellIn(tr,id){return tr?tr.querySelector('td[data-rbc="'+id+'"]'):null;}
        function dd5In(td){if(!td)return null;
          var det=td.querySelector('details[data-rbdd5]'),sm=det?det.querySelector('summary'):null,dash=td.querySelector('span[data-rbdd5]');
          var eb=det?det.querySelector('[data-rbdd5-eps]'):null;
          return {sum:sm?dfxN(sm.textContent):null,val:det?det.getAttribute('data-rbdd5'):(dash?dash.getAttribute('data-rbdd5'):null),
            n:det?det.getAttribute('data-rbdd5-n'):(dash?dash.getAttribute('data-rbdd5-n'):null),
            tip:det?(det.getAttribute('title')||''):(dash?(dash.getAttribute('title')||''):''),
            epsLines:eb?eb.innerHTML.split('<br>').length:0,epsTxt:eb?dfxN(eb.textContent):'',one:!!td.querySelector('[data-rbdd5-one]'),
            coarse:det?det.getAttribute('data-rbdd5-coarse'):null};}
        function dd5Of(id){return dd5In(cellIn(rowOf('DD5'),id));}
        function arrows(t){return String(t||'').split(ARROW).length-1;}
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}

        // FULL - the planted curves
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',cmpIds:IDS}, wc));chk('full');
        var ddRow=rowOf('DD'),d5Row=rowOf('DD5');
        var fa=dd5Of(AID),fb=dd5Of(BID),fc=dd5Of(CID),fd=dd5Of(DID),fe=dd5Of(EID);
        var ddA=dfxN((cellIn(ddRow,AID)||{}).textContent);
        var d5Lbl=d5Row?(d5Row.children[0].querySelector('[title]')||{getAttribute:function(){return '';}}).getAttribute('title'):'';
        // WF - the saved walk-forward test curve (A); B and C saved no test
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'wf',cmpIds:IDS}, wc));chk('wf');
        var wa=dd5Of(AID),wb=dd5Of(BID);
        // IS - a non-book in-sample stage dashes; LB - the lockbox tail of the curve
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'is',cmpIds:IDS}, wc));chk('is');
        var ia=dd5Of(AID);
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',cmpIds:IDS}, wc));chk('lb');
        var la=dd5Of(AID);
        // HORIZ - the same row turned on its side
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',cmpIds:IDS,rbOrient:'h'}, wc));chk('horiz');
        var hTh=[].some.call(d.querySelectorAll('table[data-rbhoriz] th'),function(th){return dfxN(th.textContent)==='DD5';});
        var hA=!!d.querySelector('table[data-rbhoriz] td[data-rbc="'+AID+'"] details[data-rbdd5="12000"]');
        var hOne=!!d.querySelector('table[data-rbhoriz] td[data-rbc="'+AID+'"] [data-rbdd5-one]');
        // the OLD RUNBOARD tab - the same matrix code
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'mar',cmpIds:IDS}, wc, 'cmp'));chk('tab');
        var ta=dd5Of(AID),tb=dd5Of(BID);
        // the WATCH view with research rows: one carrying a one-crash DD5, one carrying none
        var RES=[{id:'R5.01',kind:'research',name:'ZK5ONECRASH',family:'BOOK',lane:'FRONTIER',verdict:'REFERENCE',
                  wf:{roc30:93.8,dd_usd:44849,dd_pct:44.85,roc_pct:140.2,dd5_usd:30000}},
                 {id:'R5.02',kind:'research',name:'ZK5NODD5',family:'VWAP',lane:'TV',verdict:'DEAD',
                  wf:{roc30:6.1,dd_usd:31200,dd_pct:31.2,roc_pct:6.34}}];
        var wOk="window._rbWatch={state:'ok',runs:"+JSON.stringify([{id:+AID,family:'ORB',lane:'ORB',verdict:'CANDIDATE'}])
          +",research:"+JSON.stringify(RES)+",at:Date.now()};";
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'full',rbFam:'__WATCH__'}, wc+wOk));chk('watch');
        var resWith=d.querySelector('[data-rbres-row="R5.01"] [data-rbres-dd5="30000"]');
        var resNone=d.querySelector('[data-rbres-row="R5.02"] [data-rbres-dd5=""]');
        var resOne=!!d.querySelector('[data-rbres-row="R5.01"] [data-rbdd5-one]');
        var resNoOne=!d.querySelector('[data-rbres-row="R5.02"] [data-rbdd5-one]');
        var resRowTxt=dfxN((d.querySelector('[data-rbres-row="R5.01"]')||{}).textContent);
        var ringT=d.querySelector('circle[data-rbres="R5.01"] title');ringT=ringT?(ringT.textContent||''):'';
        var wv=dd5Of(AID);

        dfxCase('k5_rb_dd5', calls, {
          'renders OK on FULL / WF / IS / LB, HORIZ, the old RUNBOARD tab and the WATCH view': calls.every(function(c){return c==='OK';}),
          'no console errors on any render': errAcc.length===0,
          'a DD5 row sits directly under the DD row': !!ddRow&&!!d5Row&&ddRow.nextElementSibling===d5Row,
          'the DD5 label explains itself on hover (5 worst drawdowns, 1 EPISODE, 1.3)': d5Lbl.indexOf('5 worst drawdowns')>=0&&d5Lbl.indexOf('1 EPISODE')>=0&&d5Lbl.indexOf('1.3')>=0,
          'the DD row itself is untouched - the one-crash run still reads its saved $40k': ddA==='$40k',
          'one-crash run, FULL: DD5 reads $12.0k (40k + four 5k dips, over 5)': !!fa&&fa.sum==='$12.0k'&&fa.val==='12000'&&fa.n==='5',
          'one-crash run, FULL: the 1 EPISODE chip is on': !!fa&&fa.one,
          'one-crash run, FULL: the hover lists all five dips, peak to trough': !!fa&&arrows(fa.tip)===5&&fa.tip.indexOf('$40.0k')>=0&&fa.tip.indexOf('1 EPISODE')>=0,
          'one-crash run, FULL: the hover says its deepest dip is the one the DD row shows': !!fa&&fa.tip.indexOf('$40.0k, is the one the DD row shows')>=0,
          'one-crash run, FULL: the tap list under the figure holds the same five dips': !!fa&&fa.epsLines===5&&arrows(fa.epsTxt)===5,
          'one-crash run, FULL: the dates are dated and marked approximate': !!fa&&fa.tip.indexOf('~201')>=0,
          'even run, FULL: DD5 $9.9k and NO 1 EPISODE chip': !!fb&&fb.sum==='$9.9k'&&!fb.one,
          'three-dip run, FULL: averages the three it has and says (n=3)': !!fc&&fc.n==='3'&&fc.sum==='$6.0k (n=3)'&&!fc.one,
          'saved DD deeper than the thinned curve: the deepest dip is pinned to it - DD5 $10.9k': !!fd&&fd.val==='10900'&&fd.sum==='$10.9k',
          'that pinned run carries the chip, tested on the DD the ROC figure divides by (16k > 1.3 x 10.9k)': !!fd&&fd.one,
          'its hover and tap list say the deepest dip is the saved figure and what the curve read': !!fd&&fd.tip.indexOf('saved figure, $16.0k')>=0&&fd.epsTxt.indexOf('saved figure; the curve read $11.0k')>=0,
          'WF: the walk-forward test curve reads DD5 $12.0k with the chip': !!wa&&wa.val==='12000'&&wa.one,
          'WF: a dip still open at the end of the test counts': !!wa&&wa.tip.indexOf('still open at the end')>=0,
          'WF: its dates sit inside the test window (2015-2019)': !!wa&&wa.tip.indexOf('~2015')>=0&&wa.tip.indexOf('~2018')>=0,
          'WF: a run with no saved test dashes DD5 with a reason': !!wb&&wb.val===''&&wb.tip.length>10,
          'IS: a non-book in-sample stage dashes DD5 and says why': !!ia&&ia.val===''&&ia.tip.indexOf('tuning score')>=0,
          'LB: the lockbox tail reads its one dip, (n=1), and one dip alone never flags': !!la&&la.val==='5000'&&la.n==='1'&&!la.one,
          'FULL on an 11-point curve: DD5 still reads $12.0k, marked ~, and the one-crash shape makes NO 1 EPISODE call': !!fe&&fe.val==='12000'&&fe.coarse==='11'&&fe.sum.indexOf('~')===0&&!fe.one,
          'LB: a stretch with too few saved points is marked ~ and says why': !!la&&la.coarse==='25'&&la.sum.indexOf('~')===0&&la.tip.indexOf('too few to tell its dips apart')>=0,
          'one-crash run, FULL: the hover gives the worst-to-DD5 ratio (3.33)': !!fa&&fa.tip.indexOf('3.33 times DD5')>=0&&!fa.coarse,
          'HORIZ: a DD5 column, the one-crash figure and its chip': hTh&&hA&&hOne,
          'the old RUNBOARD tab carries the same DD5 row and chip': !!ta&&ta.val==='12000'&&ta.one&&!!tb&&!tb.one,
          'WATCH view: the watched engine run carries DD5 and its chip': !!wv&&wv.val==='12000'&&wv.one,
          'research row with DD5: shows it beside its worst DD': !!resWith&&resRowTxt.indexOf('DD $44,849')>=0&&resRowTxt.indexOf('DD5 $30,000')>=0,
          'research row with DD5: 1 EPISODE chip (44,849 > 1.3 x 30,000)': resOne,
          'research row without DD5: a dash, never a made-up figure, and no chip': !!resNone&&resNoOne,
          'research ring hover names the DD5 too': ringT.indexOf('DD5 $30,000')>=0
        }, {fd:fd&&{sum:fd.sum,val:fd.val,one:fd.one},fc:fc&&{sum:fc.sum,n:fc.n,val:fc.val,one:fc.one},fa:fa&&{sum:fa.sum,val:fa.val,n:fa.n,one:fa.one,eps:fa.epsLines},fb:fb&&{sum:fb.sum,one:fb.one},wa:wa&&{val:wa.val,one:wa.one,tip:(wa.tip||'').slice(0,300)},wb:wb&&wb.tip,ia:ia&&ia.tip,
            la:la&&{val:la.val,n:la.n,one:la.one,coarse:la.coarse,sum:la.sum},ddA:ddA,hTh:hTh,hA:hA,hOne:hOne,ta:ta&&{val:ta.val,one:ta.one},resRowTxt:resRowTxt.slice(0,240),ringT:ringT.slice(0,200),errAcc:errAcc.slice(0,3)});
      })();

      // -- n1 (RUNBOARD -> PAST RUNS link, owner ask 2026-10-07 via MANAGER inbox #24: "from the compare runboard tab, need a
      //    link to the past run results view"). Every ENGINE run on the RUNBOARD carries a small link (data-rbopen) in its matrix
      //    header and in its chart-key row that opens that run's report; the report wears a BACK TO RUNBOARD bar (data-rbback) that
      //    returns to the same host. Wired ONCE on the shared spot, so BOTH hosts must work: COMPARE > RUNBOARD (augurSub cmp2) and
      //    the older RUNBOARD tab (cmp) - a control wired on one host only once shipped dead on the other. Research rows (script-only
      //    verdicts) get no link and say why on hover. Every step here CLICKS the control: a probe that only looks proves nothing.
      __B(145)&&(function(){
        function mk(k,strat){var o=dfxClone(FIX);o.id=String(+FIX.id+k);o.strategy=strat;o.starred=false;delete o.famKey;delete o.famSeq;return o;}
        var A=mk(690601,'ZN1RBA_1_0.py'),B=mk(690602,'ZN1RBB_1_0.py'),C=mk(690603,'ZN1RBC_1_0.py');
        var IDS=[A.id,B.id,C.id];
        var wc=dfxWin([A,B,C],"window._rbWatchRuns=[];window._rbWatchRunsState='idle';window._rbWatchRunsWant=[];window._rbBack=null;");
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function st(){var b=w.eval('window._rbBack');return {sub:w.eval('augurSub'),sel:w.eval('augurRunSel'),back:b?{sub:b.sub,run:b.run}:null};}
        function hdrs(){return [].slice.call(d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]'));}
        function hdrState(){var ths=hdrs();
          return {n:ths.length,ok:ths.length>0&&ths.every(function(th){var g=th.querySelector('[data-rbopen]');
            return !!g&&g.getAttribute('data-rbopen')===th.getAttribute('data-rbc');}),
            tip:ths.length>0&&ths.every(function(th){var g=th.querySelector('[data-rbopen]'),t=g?(g.getAttribute('title')||''):'';
              return t.indexOf('Past Runs')>=0&&t.indexOf('BACK TO RUNBOARD')>=0&&/#[0-9]+ AV[12]/.test(t);})};}
        // click the first header link, read the report page, click BACK, read the board page
        function roundTrip(tag){
          var first=hdrs()[0],id=first?first.getAttribute('data-rbc'):null,g=first?first.querySelector('[data-rbopen]'):null;
          if(g)g.click();chk(tag+'-open');
          var s1=st(),det=d.getElementById('res-detail'),bar=d.querySelector('[data-rbback]');
          var o={id:id,clicked:!!g,sub:s1.sub,sel:s1.sel,backSub:s1.back?s1.back.sub:null,backRun:s1.back?s1.back.run:null,
            names:!!det&&(dfxN(det.textContent).indexOf('#'+id)>=0||dfxN(det.textContent).indexOf(id)>=0),
            barIn:!!(bar&&det&&det.contains(bar)),barFirst:!!(bar&&det&&det.firstElementChild===bar),
            barH:bar?Math.round(bar.getBoundingClientRect().height):0,barTip:bar?(bar.getAttribute('title')||''):'',barTxt:bar?dfxN(bar.textContent):'',
            noBoard:!d.getElementById('rb-mtx-box')};
          if(bar)bar.click();chk(tag+'-back');
          var s2=st();o.sub2=s2.sub;o.back2=s2.back;o.roc2=!!d.querySelector('[data-rbroc]');o.box2=!!d.getElementById('rb-mtx-box');o.bar2=!!d.querySelector('[data-rbback]');
          return o;}

        // 1. COMPARE > RUNBOARD (the cmp2 host): every matrix run header carries the link; click it, land on the report, click BACK
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',cmpIds:IDS},wc));chk('cmp2-board');
        var hs2=hdrState();
        var keyTog=d.querySelectorAll('.cmpovl-key [data-ovltog]').length,keyGly=d.querySelectorAll('.cmpovl-key [data-rbopen]').length;
        var keyOk=keyTog>0&&[].slice.call(d.querySelectorAll('.cmpovl-key [data-ovltog]')).every(function(r){var g=r.querySelector('[data-rbopen]');
          return !!g&&g.getAttribute('data-rbopen')===r.getAttribute('data-ovltog');});
        var rt2=roundTrip('cmp2');

        // 2. the same round trip from the chart key: the link opens the report and NEVER cycles the row's grey / hidden state
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',cmpIds:IDS},wc));chk('key');
        var row0=d.querySelector('.cmpovl-key [data-ovltog]'),kid=row0?row0.getAttribute('data-ovltog'):null;
        if(row0)row0.click();                                        // grey the first series (the click remounts the key)
        function setsNow(){return JSON.stringify([Array.from(w._cmpOvlGrey||[]).map(String).sort(),Array.from(w._cmpOvlHide||[]).map(String).sort()]);}
        var rowG=kid?d.querySelector('.cmpovl-key [data-ovltog="'+kid+'"]'):null;
        var before=setsNow(),gKey=rowG?rowG.querySelector('[data-rbopen]'):null;
        if(gKey)gKey.click();chk('key-open');
        var after=setsNow(),sk=st();
        var barK=d.querySelector('[data-rbback]');
        if(barK)barK.click();chk('key-back');
        var skb=st();

        // 3. the older RUNBOARD tab (augurSub cmp) - the second host
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'mar',cmpIds:IDS},wc,'cmp'));chk('tab-board');
        var hsT=hdrState();
        var keyTabTog=d.querySelectorAll('.cmpovl-key [data-ovltog]').length,keyTabGly=d.querySelectorAll('.cmpovl-key [data-rbopen]').length;
        var rtT=roundTrip('tab');

        // 4. a view that is not the RUNBOARD carries no link at all (PICK RUNS on COMPARE beta, and on the older tab)
        calls.push(doRender({c2Screen:'cmp',c2View:'runs',c2Src:'pick',c2Stage:'full',cmpIds:IDS},wc));chk('pick-cmp2');
        var pickN=d.querySelectorAll('[data-rbopen]').length,pickDrawn=d.querySelectorAll('table').length>0;
        calls.push(doRender({cmpMode:'runs',cmpIds:IDS},wc,'cmp'));chk('pick-tab');
        var pickTabN=d.querySelectorAll('[data-rbopen]').length,pickTabDrawn=d.querySelectorAll('table').length>0;

        // 5. the WATCH view with research rows: engine dot clickable; research ring and row carry no link and say why
        var RES=[{id:'R6.01',kind:'research',name:'ZN1RESPLOT',family:'BOOK',lane:'FRONTIER',verdict:'REFERENCE',
                  wf:{roc30:93.8,dd_usd:44849,dd_pct:44.85,roc_pct:140.2},lb:{roc30:150,dd_usd:30000,dd_pct:30,roc_pct:150}},
                 {id:'R6.02',kind:'research',name:'ZN1RESNONUM',family:'VWAP',lane:'TV',verdict:'DEAD'}];
        var wOk="window._rbWatch={state:'ok',runs:"+JSON.stringify([{id:+A.id,family:'ORB',lane:'ORB',verdict:'CANDIDATE'}])
          +",research:"+JSON.stringify(RES)+",at:Date.now()};";
        // the plane plots an engine dot on the walk-forward figure (lockbox on LB); this fixture has a lockbox and no walk-forward test, so the WATCH view is drawn on LB
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Stage:'lb',rbFam:'__WATCH__'},wc+wOk));chk('watch');
        var ring=d.querySelector('circle[data-rbres="R6.01"]'),ringT=ring?(ring.querySelector('title')||{textContent:''}).textContent:'';
        var rowP=d.querySelector('[data-rbres-row="R6.01"]'),rowN=d.querySelector('[data-rbres-row="R6.02"]');
        var resLinks=d.querySelectorAll('circle[data-rbres][data-rbopen],[data-rbres-row][data-rbopen],[data-rbres-row] [data-rbopen]').length;
        var dot=d.querySelector('circle[data-rbres-eng]'),dotT=dot?(dot.querySelector('title')||{textContent:''}).textContent:'';
        var dotId=dot?dot.getAttribute('data-rbopen'):null,dotCur=dot?(dot.getAttribute('style')||''):'';
        if(dot)dot.dispatchEvent(new w.MouseEvent('click',{bubbles:true,cancelable:true}));chk('watch-open');
        var sw=st(),barW=d.querySelector('[data-rbback]');
        if(barW)barW.click();chk('watch-back');
        var swb=st(),tileBack=!!d.querySelector('[data-rbres-tile]');

        // 6. a stale back link never shows: a back link left set, then a render off Past Runs, then the report again
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',cmpIds:IDS},wc+"window._rbBack={sub:'cmp2',y:0,run:'1'};"));chk('stale');
        var staleCleared=(w.eval('window._rbBack')===null);
        calls.push(doRender({},wc+"augurRunSel="+JSON.stringify(A.id)+";",'runs'));chk('plain-report');
        var plainBar=d.querySelectorAll('[data-rbback]').length,plainDet=!!d.getElementById('res-detail');
        w.eval('window._rbBack=null');

        dfxCase('n1_rb_open_report',calls,{
          'renders OK on both hosts, the chart key, a non-board view, the WATCH view and a plain report':calls.every(function(c){return c==='OK';}),
          'no console errors or uncaught exceptions on any render or click':errAcc.length===0,
          'COMPARE > RUNBOARD: three run columns drawn':hs2.n===3,
          'COMPARE > RUNBOARD: every matrix run header carries a link whose value is that column’s run id':hs2.ok,
          'every header link says on hover that it opens the Past Runs report and that BACK TO RUNBOARD returns (no hash id in it, so the header shows the id once)':hs2.tip&&hsT.tip,
          'COMPARE > RUNBOARD: clicking the first link lands on Past Runs':rt2.clicked&&rt2.sub==='runs',
          'it opens exactly that run (augurRunSel is the column’s id)':rt2.sel===rt2.id,
          'the report names that run':rt2.names,
          'a BACK TO RUNBOARD bar is on the page, as the first thing in the report card':rt2.barIn&&rt2.barFirst,
          'the bar is a real tap target (at least 30px tall)':rt2.barH>=30,
          'the bar says BACK TO RUNBOARD and its hover names the run and the same tab, stage and view':rt2.barTxt.indexOf('BACK TO RUNBOARD')>=0&&rt2.barTip.indexOf(rt2.id)>=0&&rt2.barTip.indexOf('same tab, stage and view')>=0,
          'the board is gone while the report is up':rt2.noBoard,
          'the back link remembers the host it was opened from (cmp2) and the run':rt2.backSub==='cmp2'&&rt2.backRun===rt2.id,
          'clicking BACK returns to COMPARE (augurSub cmp2)':rt2.sub2==='cmp2',
          'and the RUNBOARD is drawn again (matrix box and the ROC toggle are back)':rt2.box2&&rt2.roc2,
          'and the back link is cleared, with no bar left on the page':rt2.back2===null&&!rt2.bar2,
          'the older RUNBOARD tab: every matrix run header carries a link whose value is the column’s run id':hsT.n===3&&hsT.ok,
          'the older tab: clicking the first link lands on Past Runs, on that run':rtT.sub==='runs'&&rtT.sel===rtT.id&&rtT.names,
          'the older tab: the BACK TO RUNBOARD bar is there and remembers cmp':rtT.barIn&&rtT.barH>=30&&rtT.backSub==='cmp',
          'the older tab: clicking BACK returns to the older tab (augurSub cmp), board drawn again, link cleared':rtT.sub2==='cmp'&&rtT.box2&&rtT.roc2&&rtT.back2===null&&!rtT.bar2,
          'the older tab: the chart key mounted and every row carries the link':keyTabTog===3&&keyTabGly===keyTabTog,
          'PICK RUNS on COMPARE beta draws its table and carries no link':pickDrawn&&pickN===0,
          'PICK RUNS on the older tab draws its table and carries no link':pickTabDrawn&&pickTabN===0,
          'the chart key mounted in the probe, with one row per series':keyTog===3,
          'every chart-key row carries the link, whose value is that series’ run id':keyOk&&keyGly===keyTog,
          'the key link click opens that run’s report':!!gKey&&sk.sub==='runs'&&sk.sel===kid,
          'and does NOT change the series’ grey or hidden state (the row was greyed first, so a toggle would have hidden it)':before===after&&before.indexOf(kid)>=0,
          'the key link click also leaves a way back, and BACK returns to COMPARE':!!sk.back&&sk.back.sub==='cmp2'&&skb.sub==='cmp2'&&skb.back===null,
          'WATCH view: the research ring has no link and its hover says there is no engine run behind it':!!ring&&!ring.getAttribute('data-rbopen')&&ringT.indexOf('No run report to open')>=0&&ringT.indexOf('script-only research verdict')>=0&&ringT.indexOf('no engine run behind it')>=0,
          'WATCH view: both research rows (plotted and unplotted) carry no link and a hover saying why':!!rowP&&!!rowN&&!rowP.getAttribute('data-rbopen')&&!rowN.getAttribute('data-rbopen')&&(rowP.getAttribute('title')||'').indexOf('No run report to open')>=0&&(rowN.getAttribute('title')||'').indexOf('no engine run behind it')>=0,
          'WATCH view: nothing in the research ring or rows is a link':resLinks===0,
          'WATCH view: the engine dot is a link to its own run, shows a pointer and says click to open':!!dot&&dotId===A.id&&dotCur.indexOf('cursor:pointer')>=0&&dotT.indexOf('click to open its report')>=0,
          'WATCH view: clicking the engine dot opens that run’s report, with a way back':sw.sub==='runs'&&sw.sel===A.id&&!!sw.back&&sw.back.sub==='cmp2'&&!!barW,
          'WATCH view: BACK returns to the WATCH board with the research tile still drawn':swb.sub==='cmp2'&&tileBack&&swb.back===null,
          'a back link left over from earlier is dropped by any render off Past Runs':staleCleared,
          'and a report opened the plain way (Past Runs list, no RUNBOARD link) has no BACK bar':plainDet&&plainBar===0
        },{hs2:hs2,hsT:hsT,keyTog:keyTog,keyGly:keyGly,keyTabTog:keyTabTog,keyTabGly:keyTabGly,rt2:rt2,rtT:rtT,kid:kid,before:before,after:after,sk:sk,skb:skb,pickN:pickN,pickDrawn:pickDrawn,pickTabN:pickTabN,pickTabDrawn:pickTabDrawn,
          ringT:ringT.slice(0,160),dotT:dotT.slice(0,120),dotId:dotId,sw:sw,swb:swb,tileBack:tileBack,resLinks:resLinks,staleCleared:staleCleared,plainBar:plainBar,errAcc:errAcc.slice(0,3)});
      })();

      // -- n2 (RUNBOARD honesty markers, MANAGER inbox #22 2026-10-07, from the 10-05 top-models assessment). Two small tags on the
      //    TOTAL row. LB COLD (LB stage): a run saved before v73.841 scored its lockbox cold - the strategy restarted at the lockbox
      //    door - and when _lbWarmOf could NOT swap it for the saved continuous replay (none saved, or the saved one refused as a
      //    different run) nothing said so; NOISE, which needs ~40 prior sessions for its band, drops about a quarter of the year's
      //    trades on a cold restart. A cold run whose continuous replay reads the SAME, a swapped run (LB warm), a warm run and a
      //    book get no LB cold tag. WF = IN-SAMPLE (WF stage): a pinned single-config run (n_evaluated 1, not a book) replays one fixed
      //    config over the years it was chosen on, so its walk-forward figure is in-sample - the same words EXPLORE's pin1 flag uses.
      //    The WF stage exists only inside COMPARE (the older RUNBOARD tab has no WF sample), so that tag is checked there and the
      //    older tab is checked for the LB tag and for NOT carrying the WF one.
      __B(146)&&(function(){
        var N=function(k){return String(+FIX.id+k);};
        function base(id,strat){
          var r=JSON.parse(JSON.stringify(FIX));
          r.id=id;r.strategy=strat;r.starred=false;r.multiplier=20;delete r.equity;delete r.top10_results;delete r.gate_validate;delete r.n_evaluated;
          r.date_from='2010-01-01';r.date_to='2026-06-01';
          r.validate={verdict:'PASS',total_trades:5000,total_win_rate:41,total_avg_win:150,total_avg_loss:-90,total_dd:9000,
            total_sharpe:1.1,total_sortino:1.6,
            windows:{optimize:['2010-01-01','2018-01-01'],wf_split:'2018-01-01',lockbox:['2025-06-01','2026-06-01']}};
          return r;
        }
        var COLDLB={pnl:3996.9,trades:239,pf:1.39,win_rate:44,dd:190,sortino:3.23};
        var CONT={total_pnl:3453.1,num_trades:315,profit_factor:1.259,max_drawdown:-210,sortino:2.478,win_rate:41.5};
        var NZ=base(N(690701),'ZN2NOISE_1_0.py');NZ.validate.lockbox=Object.assign({},COLDLB);              // (a) NOISE, cold, no replay saved
        var MM=base(N(690702),'ZN2MISMATCH_1_0.py');MM.validate.lockbox={pnl:1500,trades:91,pf:1.1,win_rate:30,dd:300,sortino:0.8};
        MM.gate_validate={ungated_lockbox:{total_pnl:0,num_trades:0,profit_factor:0,max_drawdown:0,sortino:0,win_rate:0}};   // (b) refused (91 against 0)
        var EQ=base(N(690703),'ZN2EQUAL_1_0.py');EQ.validate.lockbox={pnl:3453.1,trades:315,pf:1.259,win_rate:41.5,dd:210,sortino:2.478};
        EQ.gate_validate={ungated_lockbox:Object.assign({},CONT)};                                                      // (c) cold, replay reads the same
        var SW=base(N(690704),'ZN2SWAP_1_0.py');SW.validate.lockbox=Object.assign({},COLDLB);
        SW.gate_validate={ungated_lockbox:Object.assign({},CONT)};                                                      // (d) cold and swap-eligible
        var WM=base(N(690705),'ZN2WARM_1_0.py');WM.validate.windows.warm_days=300;WM.validate.lockbox={pnl:3453.1,trades:315,pf:1.259,win_rate:41.5,dd:210,sortino:2.478};
        // (e) warm run, and NO replay saved - without the warm_days guard it would read as a cold lockbox with nothing to check against
        var PL=base(N(690706),'ZN2PLAIN_1_0.py');PL.validate.lockbox=Object.assign({},COLDLB);                          // cold, not NOISE, no replay saved
        var ZT=base(N(690710),'ZN2ZERO_1_0.py');ZT.validate.lockbox={pnl:0,trades:0,pf:0,win_rate:0,dd:0,sortino:0};            // cold lockbox that took no trades
        function bkBlk(net,tr,wins,losses,wr,pf,dd){var gl=net/(pf-1),gw=pf*gl;
          return {total_pnl:net,num_trades:tr,wins:wins,losses:losses,win_rate:wr,profit_factor:pf,max_drawdown:dd,gross_win:gw,gross_loss:gl};}
        var pre=bkBlk(1395904,9085,3000,6085,33.02,1.49,34000),lbk=bkBlk(289811,622,200,422,32.15,1.56,28066),whole=bkBlk(1685715,9707,3200,6507,32.97,1.50,36562);
        var BK=dfxClone(FIX);BK.id=N(690707);BK.strategy='BOOK: PROBE N2';BK.starred=false;BK.multiplier=1;
        BK.best_pnl_usd=pre.total_pnl;BK.best_pf=pre.profit_factor;BK.best_trades=pre.num_trades;BK.best_dd_usd=pre.max_drawdown;BK.best_win_rate=pre.win_rate;
        BK.book={name:'BOOK: PROBE N2',legs:[{strategy:FIX.strategy,weight:1}],whole:whole,pre_lockbox:pre,lockbox:lbk,
          lockbox_from:'2025-06-30',date_from:'2010-06-07',date_to:'2026-08-13'};
        BK.validate={verdict:'PASS',lockbox:{pnl:lbk.total_pnl,pf:lbk.profit_factor,trades:lbk.num_trades,pass:true},book:true};
        delete BK.top10_results;delete BK.gate_validate;delete BK.ml_gate;BK.n_evaluated=1;                            // a book, cold-looking lockbox, pinned-looking
        // WF-stage fixtures: a run with real walk-forward data (the shape k3 builds), pinned and re-fitted
        function wfRun(id,strat,nev){
          var r=JSON.parse(JSON.stringify(FIX));
          r.id=id;r.strategy=strat;r.starred=false;r.multiplier=20;delete r.scope;delete r.equity;
          r.date_from='2010-01-01';r.date_to='2030-01-01';
          r.best_pnl_usd=500000;r.best_dd_usd=50000;r.best_pf=1.3;r.best_trades=400;r.n_evaluated=nev;
          r.top10_results=[{fold:1,oos_pnl:25000,oos_trades:60,oos_wins:33},{fold:2,oos_pnl:20000,oos_trades:60,oos_wins:33}];
          r.gate_validate={wf_range:['2015-01-01','2025-01-01'],ungated_wf:{num_trades:150,total_pnl:60000,profit_factor:1.5,max_drawdown:-8000}};
          r.validate={verdict:'PASS',total_dd:-50000,windows:{lockbox:['2028-01-01','2029-01-01']},
            lockbox:{pnl:45000,pf:1.35,trades:130,pass:true,sortino:2.05,dd:9000},
            wf_oos:{v:1,trades:120,net:45000,wins:66,profit_factor:1.28,gross_loss:5000,n_folds:2,years:10,
              from:'2015-01-01',to:'2025-01-01',sortino:1.55,sharpe:1.22,max_drawdown:7000,equity:[0,45000]}};
          return r;}
        var PIN=wfRun(N(690708),'ZN2PIN_1_0.py',1),REF=wfRun(N(690709),'ZN2REFIT_1_0.py',900);
        var LBIDS=[NZ.id,MM.id,EQ.id,SW.id,WM.id,PL.id,ZT.id,BK.id,PIN.id],WFIDS=[PIN.id,REF.id,BK.id];
        var wc="var RS="+JSON.stringify([NZ,MM,EQ,SW,WM,PL,ZT,BK,PIN,REF])+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=RS.map(f);window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        var EXPLORE_TIP='Pinned single-config run: its walk-forward figures hold the chosen settings fixed over the years they were picked on, so they are in-sample, not a test - the same reading the run report calls the CROWNING SCORE.';
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function rowLabelled(lbl){var tr=null;
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(t){
            if(tr)return;var c=t.children;if(!c.length)return;
            if(dfxN(c[0].textContent)===lbl)tr=t;});
          return tr;}
        function totalCell(id){var tr=rowLabelled('TOTAL');return tr?tr.querySelector('td[data-rbc="'+id+'"]'):null;}
        function tagIn(td,attr){var t=td?td.querySelector('['+attr+']'):null;
          return {has:!!t,tip:t?(t.getAttribute('title')||''):'',txt:t?dfxN(t.textContent):'',val:t?t.getAttribute(attr):null};}
        function warmIn(td){if(!td)return false;
          return [].some.call(td.querySelectorAll('span[title]'),function(sp){return dfxN(sp.textContent)==='LB warm';});}
        function readLb(){var o={};
          [['nz',NZ.id],['mm',MM.id],['eq',EQ.id],['sw',SW.id],['wm',WM.id],['pl',PL.id],['zt',ZT.id],['bk',BK.id],['pin',PIN.id]].forEach(function(p){
            var td=totalCell(p[1]);o[p[0]]={cell:!!td,cold:tagIn(td,'data-rblbcold'),warm:warmIn(td),wf:tagIn(td,'data-rbwfin').has};});
          return o;}

        // 1. COMPARE > RUNBOARD, LB stage
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',cmpIds:LBIDS},wc));chk('cmp2-lb');
        var L=readLb();
        var lbWfAnywhere=d.querySelectorAll('[data-rbwfin]').length;
        // 2. the same, drawn sideways (runs down, measures across)
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',cmpIds:LBIDS,rbOrient:'h'},wc));chk('cmp2-lb-horiz');
        var hNz=d.querySelectorAll('table[data-rbhoriz] [data-rblbcold="'+NZ.id+'"]').length,hEq=d.querySelectorAll('table[data-rbhoriz] [data-rblbcold="'+EQ.id+'"]').length;
        // 3. the older RUNBOARD tab, LB sample
        calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',cmpIds:LBIDS},wc,'cmp'));chk('tab-lb');
        var T=readLb();
        // 4. COMPARE > RUNBOARD, WF stage
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'wf',cmpIds:WFIDS},wc));chk('cmp2-wf');
        var W={};[['pin',PIN.id],['ref',REF.id],['bk',BK.id]].forEach(function(p){var td=totalCell(p[1]);W[p[0]]={cell:!!td,wf:tagIn(td,'data-rbwfin'),cold:tagIn(td,'data-rblbcold').has};});
        // 5. FULL stage: neither tag belongs there
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',cmpIds:[NZ.id,PIN.id,MM.id]},wc));chk('cmp2-full');
        var fullCold=d.querySelectorAll('[data-rblbcold]').length,fullWf=d.querySelectorAll('[data-rbwfin]').length;
        // 6. the older tab never has a WF sample: no WF tag even for the pinned run
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'mar',cmpIds:[PIN.id,NZ.id]},wc,'cmp'));chk('tab-full');
        var tabFullWf=d.querySelectorAll('[data-rbwfin]').length,tabFullCold=d.querySelectorAll('[data-rblbcold]').length;

        dfxCase('n2_rb_cold_pinned_marks',calls,{
          'renders OK on the LB stage (both hosts, both orientations), the WF stage and the FULL stage':calls.every(function(c){return c==='OK';}),
          'no console errors or uncaught exceptions on any render':errAcc.length===0,
          'every fixture run has a TOTAL cell on the LB stage':['nz','mm','eq','sw','wm','pl','zt','bk','pin'].every(function(k){return L[k].cell;}),
          'LB stage, a NOISE run saved cold with no continuous replay: the TOTAL cell says LB cold':L.nz.cold.has&&L.nz.cold.txt==='LB cold',
          'the tag carries the run id':L.nz.cold.val===NZ.id,
          'its hover says no continuous replay is saved':L.nz.cold.tip.indexOf('no continuous replay')>=0,
          'its hover says a cold restart drops about a quarter of the year’s trades':L.nz.cold.tip.indexOf('quarter')>=0&&L.nz.cold.tip.indexOf('do not rank NOISE')>=0,
          'its hover explains the cold lockbox in plain words (before warm starts, no history)':L.nz.cold.tip.indexOf('Cold lockbox:')===0&&L.nz.cold.tip.indexOf('before warm starts')>=0&&L.nz.cold.tip.indexOf('no history')>=0,
          'a NOISE run is not also tagged LB warm':!L.nz.warm,
          'LB stage, a cold run whose saved continuous replay was refused (91 trades against 0): LB cold':L.mm.cold.has,
          'its hover says the saved replay is a different run, with the trade counts':L.mm.cold.tip.indexOf('different run')>=0&&L.mm.cold.tip.indexOf('0 trades against 91')>=0&&L.mm.cold.tip.indexOf('cannot stand in')>=0,
          'a cold run that is not NOISE reads Read it as approximate, with no NOISE advice':L.mm.cold.tip.indexOf('Read it as approximate')>=0&&L.mm.cold.tip.indexOf('quarter')<0,
          'a cold, non-NOISE run with no replay saved: LB cold, no replay saved, approximate':L.pl.cold.has&&L.pl.cold.tip.indexOf('no continuous replay')>=0&&L.pl.cold.tip.indexOf('Read it as approximate')>=0,
          'a cold run whose saved continuous replay reads the same (315 against 315, same pnl): no LB tag at all':L.eq.cell&&!L.eq.cold.has&&!L.eq.warm,
          'a cold run that CAN be swapped is tagged LB warm, and not LB cold':L.sw.warm&&!L.sw.cold.has,
          'a run that warmed up (warm_days 300) carries no LB tag, though no replay is saved':L.wm.cell&&!L.wm.cold.has&&!L.wm.warm,
          'a cold lockbox that took no trades (the cell is a dash) carries no LB cold tag':L.zt.cell&&!L.zt.cold.has&&!L.zt.warm,
          'a book carries no LB cold tag, though its lockbox has no replay saved':L.bk.cell&&!L.bk.cold.has&&!L.bk.warm,
          'the LB stage carries no WF = in-sample tag, even for a pinned run':lbWfAnywhere===0&&!L.pin.wf,
          'sideways (HORIZ): the LB cold tag is on the NOISE run and not on the equal-replay run':hNz>=1&&hEq===0,
          'the older RUNBOARD tab, LB sample: the NOISE run says LB cold with the quarter hover':T.nz.cold.has&&T.nz.cold.tip.indexOf('quarter')>=0,
          'the older tab: the refused run says LB cold with the different-run hover':T.mm.cold.has&&T.mm.cold.tip.indexOf('different run')>=0,
          'the older tab: equal replay, warm and book carry no LB cold; the swappable run is LB warm only':T.eq.cell&&!T.eq.cold.has&&!T.wm.cold.has&&!T.bk.cold.has&&T.sw.warm&&!T.sw.cold.has,
          'the older tab carries no WF = in-sample tag on the LB sample':!T.pin.wf,
          'WF stage, a pinned single-config run (n_evaluated 1): the TOTAL cell says WF = in-sample':W.pin.cell&&W.pin.wf.has&&W.pin.wf.txt==='WF = in-sample',
          'the tag carries the run id':W.pin.wf.val===PIN.id,
          'its hover is EXPLORE’s hover, word for word':W.pin.wf.tip===EXPLORE_TIP,
          'a re-fitted run (n_evaluated 900) carries no WF tag':W.ref.cell&&!W.ref.wf.has,
          'a book (even with n_evaluated 1) carries no WF tag':W.bk.cell&&!W.bk.wf.has,
          'the WF stage carries no LB cold tag':!W.pin.cold&&!W.ref.cold&&!W.bk.cold,
          'FULL stage: neither tag appears, though a NOISE run and a pinned run are on the board':fullCold===0&&fullWf===0,
          'the older tab has no walk-forward sample, so a pinned run there carries no WF tag':tabFullWf===0&&tabFullCold===0
        },{L:L,T:T,W:W,hNz:hNz,hEq:hEq,fullCold:fullCold,fullWf:fullWf,tabFullWf:tabFullWf,lbWfAnywhere:lbWfAnywhere,errAcc:errAcc.slice(0,3)});
      })();

      // -- n3 (lead's real-data hunt 2026-10-07, fixes F1-F8 + the ELWA watch-row caveat). VOID: #205 / #206 (a look-ahead; until 29 December 2026 this used #428 / #455, repaired since) and #209 (the same look-ahead; until 30 December 2026 this used #369, repaired since; #206 was repeated without hindsight and is good since 30 December 2026, #207 took its place; a structural stop that
      //    booked impossible exits when the open gapped past it). A VOID run counts as MISSING on every ranking: on the RUNBOARD it is the LAST column (hand-
      //    pinned or not), never wears the crown, never takes a green best mark, carries a VOID tag whose hover is the reason and a muted header; on the
      //    LEADERBOARD it is never a family's top pick, and is listed with the tag. PRE-FIX TTM: a run (or a book with a TTMSQZ_3_0_ES30SS leg) run before the
      //    2026-09-27 21:50:59Z gap-stop fix is tagged, a later one and an ATR-engine (ES30N) one are not. The WATCH cut-off note names the watched runs past
      //    the 40-column cap by number, a VOID one marked. The research plane plots an engine dot on the walk-forward figure on FULL, like the research rows.
      //    CAVEAT: a watch-doc row's caveat shows on its column header with caveat_why verbatim. Every check CLICKS or reads the drawn page.
      __B(147)&&(function(){
        var N=function(k){return String(+FIX.id+k);};
        var CR=String.fromCharCode(55357,56401);   // the crown, U+1F451
        function slim(id,strat){var o={};Object.keys(FIX).forEach(function(k){var j=JSON.stringify(FIX[k]);if(j!==undefined&&j.length<2000)o[k]=JSON.parse(j);});
          o.id=String(id);o.strategy=strat;o.starred=false;o.multiplier=20;delete o.famKey;delete o.famSeq;delete o.n_evaluated;delete o.equity;
          o.date_from='2010-01-01';o.date_to='2026-06-01';o.timestamp='2026-09-20 09:00';return o;}
        function lbRun(id,strat,pnl,dd,champ,ts){var r=slim(id,strat);
          r.validate={verdict:'PASS',total_trades:5000,total_win_rate:41,total_avg_win:150,total_avg_loss:-90,total_dd:9000,total_sharpe:1.1,total_sortino:1.6,
            n_pass:champ?5:2,n_gates:5,wfe:champ?1:0,dsr:champ?1:0,
            windows:{optimize:['2010-01-01','2018-01-01'],wf_split:'2018-01-01',lockbox:['2025-06-01','2026-06-01']},
            lockbox:{pnl:pnl,trades:200,pf:1.5,win_rate:44,dd:dd,sortino:2,pass:!!champ}};
          if(ts)r.timestamp=ts;return r;}
        function bkBlk(net,tr,wins,losses,wr,pf,dd){var gl=net/(pf-1),gw=pf*gl;
          return {total_pnl:net,num_trades:tr,wins:wins,losses:losses,win_rate:wr,profit_factor:pf,max_drawdown:dd,gross_win:gw,gross_loss:gl};}
        function bookRun(id,leg,ts){var pre=bkBlk(1395904,9085,3000,6085,33.02,1.49,34000),lbk=bkBlk(289811,622,200,422,32.15,1.56,28066),whole=bkBlk(1685715,9707,3200,6507,32.97,1.50,36562);
          var r=slim(id,'BOOK: PROBE N3 '+id);r.multiplier=1;r.timestamp=ts;
          r.best_pnl_usd=pre.total_pnl;r.best_pf=pre.profit_factor;r.best_trades=pre.num_trades;r.best_dd_usd=pre.max_drawdown;r.best_win_rate=pre.win_rate;
          r.book={name:'BOOK: PROBE N3 '+id,legs:[{strategy:leg,weight:1}],whole:whole,pre_lockbox:pre,lockbox:lbk,lockbox_from:'2025-06-30',date_from:'2010-06-07',date_to:'2026-08-13'};
          r.validate={verdict:'PASS',lockbox:{pnl:lbk.total_pnl,pf:lbk.profit_factor,trades:lbk.num_trades,pass:true},book:true};
          return r;}
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function wcOf(docs){return dfxWin(docs,"window._rbWatchRuns=[];window._rbWatchRunsState='idle';window._rbWatchRunsWant=[];");}
        function watchOf(rows,research){return "window._rbWatch={state:'ok',runs:"+JSON.stringify(rows)+",research:"+JSON.stringify(research||[])+",at:Date.now()};";}
        function hdrIds(){return [].map.call(d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]'),function(th){return th.getAttribute('data-rbc');});}
        function hdr(id){return d.querySelector('#rb-mtx-box table thead th[data-rbc="'+id+'"]');}
        function rowLabelled(lbl){var tr=null;
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(t){if(tr)return;var c=t.children;if(!c.length)return;if(dfxN(c[0].textContent)===lbl)tr=t;});return tr;}
        function cell(lbl,id){var tr=rowLabelled(lbl);return tr?tr.querySelector('td[data-rbc="'+id+'"]'):null;}
        function greenIn(td){return !!(td&&td.querySelector('b[style*="color:var(--green)"]'));}
        function rocRow(){var tr=null;[].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(t){if(tr)return;var c=t.children;if(c.length&&c[0].querySelector('[data-rbroc]'))tr=t;});return tr;}
        function numOf(v){return (v==null)?null:parseFloat(String(v).replace(/[^0-9.-]/g,''));}

        // ---- (a) RUNBOARD, LB stage: #205 has the best MAR by far and two normal runs trail it ----
        var V205=lbRun('205','ZN3VOID205_1_0.py',9000,100,true,'2026-09-20 09:00'),NA=lbRun(N(691001),'ZN3NA_1_0.py',4000,400,true),NB=lbRun(N(691002),'ZN3NB_1_0.py',2000,400,false);
        V205.strategy='TTMSQZ_3_0_ES30SSOF2.py';   // a structural-stop TTM file run before the fix - but VOID, so it must NOT also read PRE-FIX TTM
        var wcA=wcOf([V205,NA,NB]);
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',cmpIds:[V205.id,NA.id,NB.id]},wcA));chk('a-cmp2');
        var aIds=hdrIds(),a205=hdr('205'),aNA=hdr(NA.id);
        var aMarV=cell('MAR','205'),aMarN=cell('MAR',NA.id),aTotV=cell('TOTAL','205'),aTotN=cell('TOTAL',NA.id);
        var aVoidTag=a205?a205.querySelector('[data-rbvoid="205"]'):null;
        var aMuted=!!(a205&&a205.querySelector('span[style*="opacity:.55"]'));
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',cmpIds:[V205.id,NA.id,NB.id],rbAdd:['205']},wcA));chk('a-pinned');
        var aPinIds=hdrIds(),aPinCrown=hdr(NA.id)&&(hdr(NA.id).textContent||'').indexOf(CR)>=0,aPin205Crown=hdr('205')&&(hdr('205').textContent||'').indexOf(CR)>=0;
        calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',cmpIds:[V205.id,NA.id,NB.id]},wcA,'cmp'));chk('a-tab');
        var aTabIds=hdrIds(),aTabVoid=!!(hdr('205')&&hdr('205').querySelector('[data-rbvoid="205"]')),aTabCrown=hdr(NA.id)&&(hdr(NA.id).textContent||'').indexOf(CR)>=0;
        var aTabGreen=greenIn(cell('MAR','205'));

        // ---- (b) LEADERBOARD, the TTM family: #207 (VOID) has the best score, #458 is the fixed re-run ----
        var T207=lbRun('207','TTMSQZ_3_0_ES30SSOF2.py',9000,100,true,'2026-09-20 09:00'),T458=lbRun('458','TTMSQZ_3_0_ES30SSOF2.py',4000,400,false,'2026-09-28T12:00:00.000Z');
        var V369=lbRun('209','ZN3ALLVOID_1_0.py',3000,300,false,'2026-09-20 09:00');   // a family of ONE run, and that run is VOID
        var wcB=wcOf([T207,T458,V369]);
        calls.push(doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'},wcB));chk('b-lead');
        var famRow=d.querySelector('.c2-row[data-c2fam]'),fk=famRow?decodeURIComponent(famRow.getAttribute('data-c2fam')):null;
        var famWho=famRow?dfxN((famRow.querySelector('.c2-who')||{}).textContent):'';
        var famRowVoid=!!(famRow&&famRow.querySelector('[data-rbvoid]'));
        var famRows=[].slice.call(d.querySelectorAll('.c2-row[data-c2fam]')),avRow=famRows.filter(function(r){return dfxN((r.querySelector('.c2-who')||{}).textContent).indexOf('#209')>=0;})[0];
        var avVoid=!!(avRow&&avRow.querySelector('[data-rbvoid="209"]')),avLast=!!avRow&&famRows[famRows.length-1]===avRow;
        calls.push(doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'},wcB+"window._c2Open=new Set(["+JSON.stringify(fk)+"]);"));chk('b-lead-open');
        var r207=d.querySelector('[data-c2run="207"]'),r458=d.querySelector('[data-c2run="458"]');
        var b207Void=r207?r207.querySelector('[data-rbvoid="207"]'):null,b207Pre=!!(r207&&r207.querySelector('[data-rbprefix]')),b458Void=!!(r458&&r458.querySelector('[data-rbvoid]')),b458Pre=!!(r458&&r458.querySelector('[data-rbprefix]'));
        // the RUNBOARD's default auto-populate (top run per family) skips #207 the same way
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb'},wcB));chk('b-board');
        var bBoardIds=hdrIds();

        // ---- (c) PRE-FIX TTM: a book with a structural-stop TTM leg, before / after the fix, and an ATR-engine leg ----
        var BP=bookRun(N(691101),'TTMSQZ_3_0_ES30SSOF2.py','2026-09-26 12:00'),BA=bookRun(N(691102),'TTMSQZ_3_0_ES30SSOF2.py','2026-09-28T12:00:00.000Z'),BN=bookRun(N(691103),'TTMSQZ_3_0_ES30N.py','2026-09-08 12:00');
        // MANAGER 10-08: a PRE-FIX TTM book ranks after every fixed book (only VOID lower), never crowned or best-marked - so give it the BEST figures here,
        //   and add a VOID book (#209) with bigger ones still, and the VOID RSIDIV #163 (MANAGER GO #594).
        BP.book.lockbox.total_pnl=589811;BP.validate.lockbox.pnl=589811;BP.book.pre_lockbox.total_pnl=2395904;BP.best_pnl_usd=2395904;
        var VB=bookRun('209','TTMSQZ_3_0_ES30N.py','2026-09-08 12:00');VB.book.lockbox.total_pnl=989811;VB.validate.lockbox.pnl=989811;VB.book.pre_lockbox.total_pnl=3395904;VB.best_pnl_usd=3395904;
        var R163=lbRun('163','ZN3RSI163_1_0.py',9000,100,true);
        var wcC=wcOf([BP,BA,BN,VB,R163]);
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',rbFam:'BOOKS'},wcC));chk('c-board');
        var cIds=hdrIds();function pre(id){var h=hdr(id);return h?h.querySelector('[data-rbprefix]'):null;}
        var cBP=pre(BP.id),cBA=pre(BA.id),cBN=pre(BN.id);
        var cCrownBP=!!hdr(BP.id)&&(hdr(BP.id).textContent||'').indexOf(CR)>=0,cCrown0=!!hdr(cIds[0])&&(hdr(cIds[0]).textContent||'').indexOf(CR)>=0;
        var cGreenBP=greenIn(cell('TOTAL',BP.id)),cGreenFixed=greenIn(cell('TOTAL',BA.id))||greenIn(cell('TOTAL',BN.id));
        calls.push(doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'},wcC+"window._c2Open=new Set(['BOOKS']);"));chk('c-lead');
        function lrow(id){return d.querySelector('[data-c2run="'+id+'"]');}
        var lBP=lrow(BP.id)&&lrow(BP.id).querySelector('[data-rbprefix]'),lBA=lrow(BA.id)&&lrow(BA.id).querySelector('[data-rbprefix]'),lBN=lrow(BN.id)&&lrow(BN.id).querySelector('[data-rbprefix]');
        var lBooksRow=d.querySelector('.c2-row[data-c2fam="BOOKS"]'),lBooksPre=!!(lBooksRow&&lBooksRow.querySelector('[data-rbprefix]'));
        var lBooksWho=lBooksRow?dfxN((lBooksRow.querySelector('.c2-who')||{}).textContent):'';
        var l163=d.querySelector('[data-rbvoid="163"]'),l163Tip=l163?(l163.getAttribute('title')||''):'';

        // ---- (d) WATCH with more than 40 watched runs: the cut-off note names the runs past the cap ----
        var W=[],WROWS=[];
        for(var i=0;i<45;i++){var wr=lbRun(N(692000+i),'ZN3W'+i+'_1_0.py',4000-i*50,400,true);wr.famKey='ZN3';wr.famSeq=i+1;W.push(wr);WROWS.push({id:+wr.id,family:'ZN3',lane:'X',verdict:'CANDIDATE'});}
        var V2=lbRun('205','ZN3VOID205_1_0.py',9000,100,true);V2.famKey='ZN3';V2.famSeq=99;W.push(V2);WROWS.push({id:205,family:'ZN3',lane:'X',verdict:'CANDIDATE'});
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',rbFam:'__WATCH__'},wcOf(W)+watchOf(WROWS)));chk('d-watch');
        var dIds=hdrIds(),dTxt=dfxN((d.body&&(d.body.innerText||d.body.textContent))||'');
        var dNoteEl=[].filter.call(d.querySelectorAll('div'),function(x){return /^[+][0-9]+ more watched run/.test(dfxN(x.textContent));})
          .sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;})[0];
        var dNote=dNoteEl?dfxN(dNoteEl.textContent):'';

        // ---- (e) research plane on the FULL stage: an engine dot reads the walk-forward figure, like the research rows ----
        var WFR=JSON.parse(JSON.stringify(FIX));
        WFR.id=N(693001);WFR.strategy='ZN3WF_1_0.py';WFR.starred=false;WFR.multiplier=20;delete WFR.scope;delete WFR.equity;delete WFR.famKey;delete WFR.famSeq;
        WFR.date_from='2010-01-01';WFR.date_to='2030-01-01';WFR.best_pnl_usd=500000;WFR.best_dd_usd=50000;WFR.best_pf=1.3;WFR.best_trades=400;WFR.n_evaluated=900;
        WFR.top10_results=[{fold:1,oos_pnl:25000,oos_trades:60,oos_wins:33},{fold:2,oos_pnl:20000,oos_trades:60,oos_wins:33}];
        WFR.gate_validate={wf_range:['2015-01-01','2025-01-01'],ungated_wf:{num_trades:150,total_pnl:60000,profit_factor:1.5,max_drawdown:-8000}};
        WFR.validate={verdict:'PASS',total_dd:-50000,windows:{lockbox:['2028-01-01','2029-01-01']},lockbox:{pnl:45000,pf:1.35,trades:130,pass:true,sortino:2.05,dd:9000},
          wf_oos:{v:1,trades:120,net:45000,wins:66,profit_factor:1.28,gross_loss:5000,n_folds:2,years:10,from:'2015-01-01',to:'2025-01-01',sortino:1.55,sharpe:1.22,max_drawdown:7000,equity:[0,45000]}};
        var RES=[{id:'R7.01',kind:'research',name:'ZN3RES',family:'BOOK',lane:'FRONTIER',verdict:'REFERENCE',wf:{roc30:93.8,dd_usd:44849,dd_pct:44.85,roc_pct:140.2}}];
        var wcE=wcOf([WFR]),wOkE=watchOf([{id:+WFR.id,family:'ORB',lane:'ORB',verdict:'CANDIDATE'}],RES);
        function dotY(){var dt=d.querySelector('circle[data-rbres-eng]'),t=dt?((dt.querySelector('title')||{}).textContent||''):'',m=/ROC (-?[0-9.]+) %/.exec(t);return {has:!!dt,y:m?parseFloat(m[1]):null,t:t};}
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',rbFam:'__WATCH__'},wcE+wOkE));chk('e-full');
        var eFull=dotY(),eFullRocCell=rocRow()?numOf(((rocRow().querySelector('td[data-rbc="'+WFR.id+'"]')||{}).textContent)):null;
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'is',rbFam:'__WATCH__'},wcE+wOkE));chk('e-is');
        var eIs=dotY();
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'wf',rbFam:'__WATCH__'},wcE+wOkE));chk('e-wf');
        var eWf=dotY(),eWfRocCell=rocRow()?numOf(((rocRow().querySelector('td[data-rbc="'+WFR.id+'"]')||{}).textContent)):null;
        var planText=dfxN((d.querySelector('[data-rbres-tile]')||{}).textContent||'');
        var planTips=[].map.call(d.querySelectorAll('[data-rbres-tile] [title]'),function(e){return e.getAttribute('title')||'';}).join(' | ');

        // ---- (g) the watch-row caveat on the run header, both hosts, verbatim ----
        var WHY='Lockbox scored cold (before warm starts) - do not rank on it. "quoted" & <b>bold</b>';
        var rowsG=[{id:+NA.id,family:'ORB',lane:'ORB',verdict:'CANDIDATE',caveat:'cold',caveat_why:WHY,caveat_by:'NOISE',caveat_at:'2026-10-08'},
                   {id:+NB.id,family:'ORB',lane:'ORB',verdict:'CANDIDATE'},{id:205,family:'TTM',lane:'TTM',verdict:'VOID'}];
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',rbFam:'__WATCH__'},wcA+watchOf(rowsG)));chk('g-cmp2');
        var gA=hdr(NA.id)?hdr(NA.id).querySelector('[data-rbcaveat]'):null,gB=hdr(NB.id)?hdr(NB.id).querySelector('[data-rbcaveat]'):null,g205=hdr('205')?hdr('205').querySelector('[data-rbcaveat]'):null;
        var gInject=!!(hdr(NA.id)&&hdr(NA.id).querySelector('b'));
        var gAny=d.querySelectorAll('[data-rbcaveat]').length;
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',rbFam:'__WATCH__',rbOrient:'h'},wcA+watchOf(rowsG)));chk('g-horiz');
        var gH=d.querySelectorAll('table[data-rbhoriz] [data-rbcaveat]').length;
        calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',rbFam:'__WATCH__'},wcA+watchOf(rowsG),'cmp'));chk('g-tab');
        var gT=hdr(NA.id)?hdr(NA.id).querySelector('[data-rbcaveat]'):null,gTB=hdr(NB.id)?hdr(NB.id).querySelector('[data-rbcaveat]'):null;

        dfxCase('n3_rb_void_prefix',calls,{
          'renders OK on every board, the LEADERBOARD, the WATCH views and the research plane':calls.every(function(c){return c==='OK';}),
          'no console errors or uncaught exceptions on any render':errAcc.length===0,
          'RUNBOARD (LB): #205 has by far the best MAR yet is the LAST column':aIds.length===3&&aIds[2]==='205',
          'the two normal runs lead, best MAR first':aIds[0]===NA.id&&aIds[1]===NB.id,
          '#205 carries a VOID tag, and its hover is the reason (a look-ahead)':!!aVoidTag&&aVoidTag.textContent==='VOID'&&(aVoidTag.getAttribute('title')||'').indexOf('look-ahead')>=0,
          '#205 header is muted (opacity .55)':aMuted,
          '#205 is not tagged PRE-FIX TTM as well (a VOID run is only VOID)':!!a205&&!a205.querySelector('[data-rbprefix]'),
          'the crown is on the best real run, not on #205':!!aNA&&(aNA.textContent||'').indexOf(CR)>=0&&!!a205&&(a205.textContent||'').indexOf(CR)<0,
          '#205 takes no green best mark on MAR or TOTAL, though its figures are the biggest':!!aMarV&&!greenIn(aMarV)&&!!aTotV&&!greenIn(aTotV),
          'the best real run takes the green best mark on MAR and TOTAL':greenIn(aMarN)&&greenIn(aTotN),
          'a VOID run you hand-pinned (+ADD) is still the last column and still wears no crown':aPinIds.length===3&&aPinIds[2]==='205'&&aPinCrown&&!aPin205Crown,
          'the older RUNBOARD tab: #205 last, VOID-tagged, no green best mark, crown on the best real run':aTabIds[2]==='205'&&aTabVoid&&!aTabGreen&&aTabCrown,
          'LEADERBOARD, TTM family with #207 (best score) and #458: the top pick is #458':famWho.indexOf('crown #458')>=0&&famWho.indexOf('#207')<0&&famWho.indexOf('of 2 runs')>=0,
          'the family row itself is not VOID-tagged':!famRowVoid,
          'a family whose every run is VOID shows that run with the VOID tag, and sinks to the last row':avVoid&&avLast,
          '#207 is still listed in the family, tagged VOID with the reason on hover':!!b207Void&&(b207Void.getAttribute('title')||'').indexOf('look-ahead')>=0,
          '#207 is not also PRE-FIX TTM, and #458 (a fixed re-run) carries neither tag':!b207Pre&&!b458Void&&!b458Pre,
          'the RUNBOARD default (one top run per family) shows #458 and skips #207':bBoardIds.indexOf('458')>=0&&bBoardIds.indexOf('207')<0,
          'RUNBOARD with three books: all three are columns':cIds.indexOf(BP.id)>=0&&cIds.indexOf(BA.id)>=0&&cIds.indexOf(BN.id)>=0,
          'PRE-FIX TTM sinks: the pre-fix book has the best figures yet sits after both fixed books, and only the VOID book is after it':cIds.length===4&&cIds[2]===BP.id&&cIds[3]==='209',
          'the pre-fix book wears no crown and takes no green best mark; the crown is on column 1 and a fixed book takes the mark':!cCrownBP&&cCrown0&&cIds[0]!==BP.id&&!cGreenBP&&cGreenFixed,
          'a book dated 2026-09-26 with a TTMSQZ_3_0_ES30SS leg: PRE-FIX TTM on its header':!!cBP&&cBP.textContent==='PRE-FIX TTM'&&cBP.getAttribute('data-rbprefix')===BP.id,
          'its hover names the fix date, the restated leg and the fixed re-runs':!!cBP&&(cBP.getAttribute('title')||'').indexOf('(2026-09-27)')>=0&&(cBP.getAttribute('title')||'').indexOf('$135,884 then and $71,795')>=0&&(cBP.getAttribute('title')||'').indexOf('#458, #459 and #463 onward')>=0,
          'the same book dated 2026-09-28 (after the fix): no tag':!cBA,
          'a 2026-09-08 book whose leg is the ATR-engine file TTMSQZ_3_0_ES30N: no tag':!cBN,
          'LEADERBOARD: the pre-fix book row carries PRE-FIX TTM, the 09-28 book and the ES30N book do not':!!lBP&&!lBA&&!lBN,
          'LEADERBOARD: the BOOKS top pick is a fixed book, not the pre-fix one with the best figures (the row carries no PRE-FIX tag)':!lBooksPre&&lBooksWho.indexOf('#'+BP.id)<0&&(lBooksWho.indexOf('#'+BA.id)>=0||lBooksWho.indexOf('#'+BN.id)>=0),
          'RSIDIV #163 is VOID on the LEADERBOARD, with the audited reason on hover (leveraged buy-and-hold)':!!l163&&l163.textContent==='VOID'&&l163Tip.indexOf('leveraged buy-and-hold')>=0&&l163Tip.indexOf('not a bug')>=0,
          'WATCH with 46 watched runs: the board stops at the 40-column cap, #205 not among them':dIds.length===40&&dIds.indexOf('205')<0,
          'the cut-off note says "more watched run" and names the runs by number':dNote.indexOf('+6 more watched runs past the 40-column limit:')>=0&&dNote.indexOf('#'+N(692044))>=0,
          'the note gives the family-run alias, and marks the VOID run VOID':dNote.indexOf('#205 AV1 ZN3-99 VOID')>=0&&dNote.indexOf('#'+N(692044)+' AV1 ZN3-45')>=0,
          'the note has no doubled "the" and no strategy labels':dNote.indexOf('the the')<0&&dTxt.indexOf('the the')<0&&dNote.indexOf('below the')<0&&dNote.indexOf('famil')<0,
          'research plane, FULL stage: an engine dot is drawn':eFull.has&&eFull.y!=null,
          'its ROC equals the same run on the WF stage (walk-forward figure, same stretch as the research rows)':eFull.y!=null&&eWf.y!=null&&Math.abs(eFull.y-eWf.y)<0.051&&eWfRocCell!=null&&Math.abs(eWf.y-eWfRocCell)<0.051,
          'on IS the dot reads the same walk-forward figure':eIs.y!=null&&eWf.y!=null&&Math.abs(eIs.y-eWf.y)<0.051,
          'the check is not vacuous: the FULL-stage ROC cell of that run differs from the dot':!isFinite(eFullRocCell)||Math.abs(eFullRocCell-eFull.y)>0.06,
          'the plane hovers carry no file names or command flags':planTips.indexOf('tools/')<0&&planTips.indexOf('.py')<0&&planTips.indexOf('--wf')<0&&planTips.indexOf('--lb')<0&&planTips.indexOf('written by the lane that ran it')>=0,
          'a research row with no DD5 says the lane did not supply one':planText.indexOf('DD5')>=0&&planTips.indexOf('the lane did not supply one')>=0,
          'CAVEAT: the watched run with a caveat shows CAVEAT: cold on its header':!!gA&&gA.textContent==='CAVEAT: cold'&&gA.getAttribute('data-rbcaveat')===NA.id,
          'its hover is caveat_why VERBATIM plus who and when':!!gA&&gA.getAttribute('title')===WHY+' - marked by NOISE on 2026-10-08',
          'the caveat text is escaped (no <b> element appeared in the header)':!gInject,
          'a watched run without a caveat, and the VOID one, show no CAVEAT tag':!gB&&!g205&&gAny===1,
          'the caveat shows in the sideways table too':gH>=1,
          'the older RUNBOARD tab shows the caveat on that run and not on the other':!!gT&&gT.textContent==='CAVEAT: cold'&&!gTB
        },{aIds:aIds,aPinIds:aPinIds,aTabIds:aTabIds,aMuted:aMuted,famWho:famWho,fk:fk,b207:!!b207Void,bBoardIds:bBoardIds,cIds:cIds.length,cBP:!!cBP,cBA:!!cBA,cBN:!!cBN,
          lBP:!!lBP,lBA:!!lBA,lBN:!!lBN,lBooksPre:lBooksPre,dN:dIds.length,dNote:dNote.slice(0,330),eFull:eFull.y,eIs:eIs.y,eWf:eWf.y,eWfRocCell:eWfRocCell,eFullRocCell:eFullRocCell,
          gAny:gAny,gH:gH,gTitle:gA?(gA.getAttribute('title')||'').slice(0,120):null,errAcc:errAcc.slice(0,3)});
      })();

      // -- n4 (owner ask 2026-10-08 via MANAGER #31 / #33 / #34): the ROLL tag. 22 old runs ran on a roll detector that GUESSED the contract switch days; DISC restated them on
      //    the TRUE roll table (MANAGER verified). It is a TAG and a report, never a void or a sink: ranking, crowns, best marks and verdicts stay on the SAVED figures.
      //    #424 (RUN_ROLL) is given the BEST figures here, so it must stay column 1, wear the crown and take the green best mark. ROLL tags on the RUNBOARD header (both hosts), the
      //    LEADERBOARD run and family rows; the ROLL RESTATED row sits right after DD5 on the FULL stage only (both orientations, both hosts), holds the TRUE figures with the saved
      //    ones on hover, takes no best mark and no heat; a VOID run in the table (#163) carries both VOID and ROLL. Every check reads the DRAWN page.
      __B(148)&&(function(){
        var N=function(k){return String(+FIX.id+k);};
        var CR=String.fromCharCode(55357,56401);   // the crown, U+1F451
        function mk(id,strat,net,ddRaw){var o={};Object.keys(FIX).forEach(function(k){var j=JSON.stringify(FIX[k]);if(j!==undefined&&j.length<2000)o[k]=JSON.parse(j);});
          o.id=String(id);o.strategy=strat;o.starred=false;o.multiplier=20;delete o.famKey;delete o.famSeq;delete o.n_evaluated;delete o.equity;
          o.date_from='2010-01-01';o.date_to='2026-06-01';o.timestamp='2026-09-20 09:00';o.best_pnl_usd=net;
          o.validate={verdict:'PASS',total_trades:5000,total_win_rate:41,total_avg_win:150,total_avg_loss:-90,total_dd:ddRaw,total_sharpe:1.1,total_sortino:1.6,
            n_pass:5,n_gates:5,wfe:1,dsr:1,
            windows:{optimize:['2010-01-01','2018-01-01'],wf_split:'2018-01-01',lockbox:['2025-06-01','2026-06-01']},
            lockbox:{pnl:4000,trades:200,pf:1.5,win_rate:44,dd:400,sortino:2,pass:true}};
          return o;}
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function wcOf(docs){return dfxWin(docs,"window._rbWatchRuns=[];window._rbWatchRunsState='idle';window._rbWatchRunsWant=[];");}
        function hdrIds(){return [].map.call(d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]'),function(th){return th.getAttribute('data-rbc');});}
        function hdr(id){return d.querySelector('#rb-mtx-box table thead th[data-rbc="'+id+'"]');}
        function rowLabelled(lbl){var tr=null;
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(t){if(tr)return;var c=t.children;if(!c.length)return;if(dfxN(c[0].textContent)===lbl)tr=t;});return tr;}
        function cell(lbl,id){var tr=rowLabelled(lbl);return tr?tr.querySelector('td[data-rbc="'+id+'"]'):null;}
        function greenIn(td){return !!(td&&td.querySelector('b[style*="color:var(--green)"]'));}
        function tagOf(id){var h=hdr(id);return h?h.querySelector('[data-rbroll="'+id+'"]'):null;}
        function tipOf(e){return e?(e.getAttribute('title')||''):'';}
        function txtOf(e){return e?dfxN(e.textContent):'';}
        // the sideways table: the cell of run id under the ROLL RESTATED column
        function hCell(id){var T=d.querySelector('#rb-mtx-box table[data-rbhoriz]');if(!T)return null;
          var ix=-1;[].forEach.call(T.querySelectorAll('thead th'),function(th,i){if(ix<0&&dfxN(th.textContent)==='ROLL RESTATED')ix=i;});
          if(ix<0)return null;
          var row=[].filter.call(T.querySelectorAll('tbody tr'),function(tr){var c0=tr.children[0];return !!c0&&c0.getAttribute('data-rbc')===id;})[0];
          return row?row.children[ix]:null;}
        function hdrCount(){var T=d.querySelector('#rb-mtx-box table[data-rbhoriz]');
          return T?[].filter.call(T.querySelectorAll('thead th'),function(th){return dfxN(th.textContent)==='ROLL RESTATED';}).length:-1;}

        // #424 gets the BEST figures (net 1,000,000 on a $60,000 drawdown); #423 is second; the two plain runs trail; #163 (VOID, in the table too) has bigger ones still
        var R424=mk('424','ZN4ROLL424_1_0.py',1000000,3000),R423=mk('423','ZN4ROLL423_1_0.py',600000,3000),
            PA=mk(N(694001),'ZN4PLAINA_1_0.py',300000,9000),PB=mk(N(694002),'ZN4PLAINB_1_0.py',200000,9000),R163=mk('163','ZN4RSI163_1_0.py',9000000,1000);
        var IDS=['424','423',PA.id,PB.id,'163'],wc=wcOf([R424,R423,PA,PB,R163]);
        var BASE={c2Screen:'cmp',c2View:'board',c2Src:'pick',rbRank:'mar',rbHeat:true,cmpIds:IDS};
        function P(extra){var o=JSON.parse(JSON.stringify(BASE));Object.keys(extra).forEach(function(k){o[k]=extra[k];});return o;}

        // ---- (a) COMPARE > RUNBOARD, FULL stage ----
        calls.push(doRender(P({c2Stage:'full'}),wc));chk('a-full');
        var aIds=hdrIds(),a424=hdr('424'),aRow=rowLabelled('ROLL RESTATED'),aDd5=rowLabelled('DD5');
        var aTag424=tagOf('424'),aTag423=tagOf('423'),aTagA=tagOf(PA.id),aTagB=tagOf(PB.id),aTag163=tagOf('163'),a163Void=!!(hdr('163')&&hdr('163').querySelector('[data-rbvoid="163"]'));
        var aTip=tipOf(aTag424),aTip163=tipOf(aTag163);
        var aCrown424=!!a424&&(a424.textContent||'').indexOf(CR)>=0,aCrownOther=IDS.slice(1).some(function(i){return !!hdr(i)&&(hdr(i).textContent||'').indexOf(CR)>=0;});
        var aTot424=cell('TOTAL','424'),aTotOthers=[R423.id,PA.id,PB.id].map(function(i){return cell('TOTAL',i);});
        var aC424=cell('ROLL RESTATED','424'),aC423=cell('ROLL RESTATED','423'),aCA=cell('ROLL RESTATED',PA.id),aC163=cell('ROLL RESTATED','163');
        var aRowCells=aRow?[].slice.call(aRow.querySelectorAll('td[data-rbc]')):[];
        var aTotHeat=!!(cell('TOTAL','423')&&(cell('TOTAL','423').getAttribute('style')||'').indexOf('hsla')>=0)||!!(cell('TOTAL',PA.id)&&(cell('TOTAL',PA.id).getAttribute('style')||'').indexOf('hsla')>=0);
        var aLblSpan=aRow?aRow.children[0].querySelector('[title]'):null;
        function sp(td){return td?td.querySelector('[data-rbroll-cell]'):null;}

        // ---- (b) the same, sideways ----
        calls.push(doRender(P({c2Stage:'full',rbOrient:'h'}),wc));chk('b-horiz');
        var bT=d.querySelector('#rb-mtx-box table[data-rbhoriz]'),bC424=hCell('424'),bCA=hCell(PA.id),bC163=hCell('163'),bN=hdrCount();
        var bTagH=!!(bT&&bT.querySelector('[data-rbroll="424"]'));

        // ---- (c) WF and LB stages: the tag stays on the header, the row is not there ----
        calls.push(doRender(P({c2Stage:'wf'}),wc));chk('c-wf');
        var cWfRow=rowLabelled('ROLL RESTATED'),cWfTag=!!tagOf('424'),cWfTag423=!!tagOf('423'),cWfTagA=!!tagOf(PA.id),cWfTxt=dfxN((d.getElementById('rb-mtx-box')||{}).textContent||'');
        calls.push(doRender(P({c2Stage:'lb'}),wc));chk('c-lb');
        var cLbRow=rowLabelled('ROLL RESTATED'),cLbTag=!!tagOf('424'),cLbTagA=!!tagOf(PA.id),cLbVoid163=!!(hdr('163')&&hdr('163').querySelector('[data-rbvoid="163"]')&&tagOf('163'));
        calls.push(doRender(P({c2Stage:'is'}),wc));chk('c-is');
        var cIsRow=rowLabelled('ROLL RESTATED'),cIsTag=!!tagOf('424');

        // ---- (d) the older RUNBOARD tab ----
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'mar',rbHeat:true,cmpIds:IDS},wc,'cmp'));chk('d-tab-full');
        var dIds=hdrIds(),dRow=rowLabelled('ROLL RESTATED'),dTag=!!tagOf('424'),dTagA=!!tagOf(PA.id),dC424=cell('ROLL RESTATED','424'),dCA=cell('ROLL RESTATED',PA.id);
        var dCrown=!!hdr('424')&&(hdr('424').textContent||'').indexOf(CR)>=0,dGreen=greenIn(cell('TOTAL','424'));
        var dDd5=rowLabelled('DD5');
        calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',rbHeat:true,cmpIds:IDS},wc,'cmp'));chk('d-tab-lb');
        var dLbRow=rowLabelled('ROLL RESTATED'),dLbTag=!!tagOf('424');
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'mar',rbHeat:true,rbOrient:'h',cmpIds:IDS},wc,'cmp'));chk('d-tab-horiz');
        var dhC=hCell('424'),dhN=hdrCount();

        // ---- (e) LEADERBOARD: the tag on #424's run row and on its family row (each strategy is its own family here) ----
        calls.push(doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'},wc));chk('e-lead');
        var eFams=[].slice.call(d.querySelectorAll('.c2-row[data-c2fam]')).map(function(r){return decodeURIComponent(r.getAttribute('data-c2fam'));});
        var eFam424=[].filter.call(d.querySelectorAll('.c2-row[data-c2fam]'),function(r){return decodeURIComponent(r.getAttribute('data-c2fam'))==='ZN4ROLL424_1_0';})[0];
        var eFamTag=!!(eFam424&&eFam424.querySelector('[data-rbroll="424"]'));
        var eFamPlain=[].filter.call(d.querySelectorAll('.c2-row[data-c2fam]'),function(r){return decodeURIComponent(r.getAttribute('data-c2fam'))==='ZN4PLAINA_1_0';})[0];
        var eFamPlainTag=!!(eFamPlain&&eFamPlain.querySelector('[data-rbroll]'));
        calls.push(doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'},wc+"window._c2Open=new Set("+JSON.stringify(eFams)+");"));chk('e-lead-open');
        function lrow(id){return d.querySelector('[data-c2run="'+id+'"]');}
        var e424=lrow('424'),e423=lrow('423'),eA=lrow(PA.id),e163=lrow('163');
        var eTag424=e424?e424.querySelector('[data-rbroll="424"]'):null;

        dfxCase('n4_rb_roll',calls,{
          'renders OK on the RUNBOARD (both hosts, both orientations, FULL / WF / LB / IS) and the LEADERBOARD':calls.every(function(c){return c==='OK';}),
          'no console errors or uncaught exceptions on any render':errAcc.length===0,
          'FULL: #424 (the best figures, a ROLL run) is still column 1 - the tag does not sink it':aIds.length===5&&aIds[0]==='424'&&aIds[1]==='423'&&aIds[4]==='163',
          '#424 wears the crown and no other column does':aCrown424&&!aCrownOther,
          '#424 takes the green best mark on TOTAL; no other run does':greenIn(aTot424)&&aTotOthers.every(function(t){return !greenIn(t);}),
          'the ROLL tag is on the #424 and #423 headers and on neither plain run':!!aTag424&&!!aTag423&&!aTagA&&!aTagB,
          'the tag is the word ROLL, a bordered chip carrying the run id':!!aTag424&&aTag424.textContent==='ROLL'&&aTag424.getAttribute('data-rbroll')==='424'&&(aTag424.getAttribute('style')||'').indexOf('border:1px solid')>=0,
          'its hover holds the ROC move 17.7 -> 21.1':aTip.indexOf('17.7 -> 21.1')>=0,
          'its hover holds the worst drawdown $116,916 (1 episode) -> $98,295':aTip.indexOf('$116,916 (1 episode) -> $98,295')>=0,
          'its hover holds net, DD5, the lockbox year, the verified date, the source and the not-a-re-validation sentence':aTip.indexOf('net $1,116,128 -> $1,121,941')>=0&&aTip.indexOf('DD5 $77,322 -> $79,175')>=0&&aTip.indexOf('Lockbox year (sliced from the continuous run): $75,980 -> $86,026, ROC 106.6 -> 142.5')>=0&&aTip.indexOf('verified 2026-10-08')>=0&&aTip.indexOf('roll check of 8 October 2026')>=0&&aTip.indexOf('A report, not a re-validation: the verdict and the ranking use the saved figures.')>=0&&aTip.indexOf('old roll detector')>=0,
          'a VOID run in the table (#163) is the last column and carries BOTH the VOID tag and the ROLL tag':aIds[4]==='163'&&a163Void&&!!aTag163&&aTip163.indexOf('(1 episode) -> $561,646')>=0,
          'the ROLL RESTATED row exists on FULL, right after the DD5 row':!!aRow&&!!aDd5&&aDd5.nextElementSibling===aRow,
          'its label hover says the 22 runs restated on the true roll table, a report not a ranking, with the source':!!aLblSpan&&(aLblSpan.getAttribute('title')||'')==='The 22 old roll-detector runs restated on the true roll table, whole window - a report beside the saved figures, not a ranking. Source: DISC'+String.fromCharCode(8217)+'s roll check of 8 October 2026.',
          'the #424 cell reads ROC 21.1 . net $1,121,941 . DD $98,295 . DD5 $79,175':txtOf(aC424).indexOf('ROC 21.1 · net $1,121,941 · DD $98,295 · DD5 $79,175')===0,
          'the #424 cell hover holds the SAVED figures (ROC 17.7, net $1,116,128, $116,916 (1 episode), DD5 $77,322)':tipOf(sp(aC424)).indexOf('ROC @ $30K DD 17.7')>=0&&tipOf(sp(aC424)).indexOf('net $1,116,128')>=0&&tipOf(sp(aC424)).indexOf('$116,916 (1 episode)')>=0&&tipOf(sp(aC424)).indexOf('DD5 $77,322')>=0,
          'the #423 cell reads the true figures too (ROC 27.7, $602,378)':txtOf(aC423).indexOf('ROC 27.7')===0&&txtOf(aC423).indexOf('$602,378')>0,
          'a plain run cell is a muted dash whose hover says it is not one of the 22 runs':txtOf(aCA)==='—'&&tipOf(sp(aCA))==='Not one of the 22 runs restated for the old roll detector.',
          'the 1 EPISODE word is on a cell whose true worst drawdown is one episode (#163) and not on #424':!!aC163&&txtOf(aC163).indexOf('1 EPISODE')>0&&!!aC163.querySelector('[data-rbroll-one]')&&!aC424.querySelector('[data-rbroll-one]'),
          'the row takes no best mark and no heat shade (the TOTAL row above it is heat shaded, so the check is not vacuous)':aTotHeat&&aRowCells.length===5&&aRowCells.every(function(t){return !greenIn(t)&&(t.getAttribute('style')||'').indexOf('hsla')<0;}),
          'SIDEWAYS: the ROLL RESTATED column is there once, #424 holds ROC 21.1 and $1,121,941, a plain run a dash, #163 the 1 EPISODE word':bN===1&&txtOf(bC424).indexOf('ROC 21.1')===0&&txtOf(bC424).indexOf('$1,121,941')>0&&txtOf(bCA)==='—'&&txtOf(bC163).indexOf('1 EPISODE')>0,
          'SIDEWAYS: the ROLL tag is on the header too':bTagH,
          'WF stage: no ROLL RESTATED row, the tag stays on the #424 and #423 headers and not on a plain run':!cWfRow&&cWfTxt.indexOf('ROLL RESTATED')<0&&cWfTag&&cWfTag423&&!cWfTagA,
          'LB stage: no ROLL RESTATED row, the tag stays (VOID #163 keeps both tags)':!cLbRow&&cLbTag&&!cLbTagA&&cLbVoid163,
          'IS stage: no ROLL RESTATED row, the tag stays':!cIsRow&&cIsTag,
          'the older RUNBOARD tab, FULL: #424 is column 1 with the crown and the green best mark, the tag is on the header':dIds[0]==='424'&&dCrown&&dGreen&&dTag&&!dTagA,
          'the older tab has the ROLL RESTATED row right after DD5, with #424 true figures and a dash for a plain run':!!dRow&&!!dDd5&&dDd5.nextElementSibling===dRow&&txtOf(dC424).indexOf('ROC 21.1')===0&&txtOf(dC424).indexOf('$1,121,941')>0&&txtOf(dCA)==='—',
          'the older tab, LB sample: the tag stays and the row is gone':!dLbRow&&dLbTag,
          'the older tab, sideways: one ROLL RESTATED column with the #424 figures':dhN===1&&txtOf(dhC).indexOf('ROC 21.1')===0,
          'LEADERBOARD: #424 run row (family opened) wears the ROLL tag with the same hover':!!e424&&!!eTag424&&eTag424.textContent==='ROLL'&&tipOf(eTag424).indexOf('17.7 -> 21.1')>=0&&tipOf(eTag424).indexOf('$116,916 (1 episode) -> $98,295')>=0,
          'LEADERBOARD: #423 and the VOID #163 rows wear ROLL, the plain run row does not':!!e423&&!!e423.querySelector('[data-rbroll="423"]')&&!!e163&&!!e163.querySelector('[data-rbroll="163"]')&&!!e163.querySelector('[data-rbvoid="163"]')&&!!eA&&!eA.querySelector('[data-rbroll]'),
          'LEADERBOARD: the family row of #424 (its champion) wears ROLL, a plain family row does not':eFamTag&&!eFamPlainTag
        },{aIds:aIds,dIds:dIds,aC424:txtOf(aC424),aC163:txtOf(aC163),aCA:txtOf(aCA),aTip:aTip.slice(0,100),bC424:txtOf(bC424),dC424:txtOf(dC424),eFams:eFams.length,cWf:!!cWfRow,cLb:!!cLbRow,cIs:!!cIsRow,aTotHeat:aTotHeat,errAcc:errAcc.slice(0,3)});
      })();

      // -- n5 (owner 2026-10-09 via MANAGER GO #40 / #41). THREE RUNBOARD changes, every check reads the DRAWN page.
      //    (1) nine more VOID runs: the TTIBS 1.0 close-fill look-ahead (161 164 165 167 168 169 170 174 201). They are also in RUN_ROLL, so both tags show; nothing else changes.
      //    (2) the WATCH research plane's x axis is the WORST DRAWDOWN IN DOLLARS (it used to be the drawdown as a % of the account chip): the axis reads "Worst drawdown ($)" in
      //        dollar ticks, a $40,000 ring sits twice as far from the axis origin as a $20,000 one, the account chip moves ROC % / YR (the rings go up) but never the x
      //        position of anything (the $50,000 AND the $500,000 chip - the second one is what a "dd / account x 100" x would still fail, since a plane that rescales itself
      //        hides a pure percent until its floor binds). DD % FROM PEAK is on the hovers only: an engine dot works it out off the same curve the DD5 row reads (the saved
      //        walk-forward test curve, the lockbox curve on LB) at the chip's start - checked against an independent walk of that curve here - and a dot with no curve says
      //        no percent; a ring only quotes the lane's stored dd_pct_peak, and never the old share-of-start dd_pct.
      //    (3) STACKS LOTS: a run whose champion settings allow more than one lot (validate.champion, else best_params; max_pyramid / max_lots ...) wears the tag; 1 or none does not;
      //        it ranks where its figures put it (it is given the BEST figures and stays column 1 with the crown); the WATCH cut-off note marks it like ROLL.
      __B(149)&&(function(){
        var N=function(k){return String(+FIX.id+k);};
        var CR=String.fromCharCode(55357,56401);   // the crown, U+1F451
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function wcOf(docs){return dfxWin(docs,"window._rbWatchRuns=[];window._rbWatchRunsState='idle';window._rbWatchRunsWant=[];");}
        function watchOf(rows,research){return "window._rbWatch={state:'ok',runs:"+JSON.stringify(rows)+",research:"+JSON.stringify(research||[])+",at:Date.now()};";}
        function hdrIds(){return [].map.call(d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]'),function(th){return th.getAttribute('data-rbc');});}
        function hdr(id){return d.querySelector('#rb-mtx-box table thead th[data-rbc="'+id+'"]');}
        function tipOf(e){return e?(e.getAttribute('title')||''):'';}
        function near(a,b,tol){return a!=null&&b!=null&&isFinite(a)&&isFinite(b)&&Math.abs(a-b)<tol;}

        // ================= (2) the research plane =================
        // engine runs shaped like k5's: a 25-point lockbox tail on the saved curve, and (withWf) a saved walk-forward test whose curve holds one deep dip. multiplier 1, so every curve is in dollars.
        function curve(depths,step,open){var out=[],lvl=0,cur=0,K=20;function rise(to){var a=cur;for(var j=1;j<=K;j++)out.push(a+(to-a)*j/K);cur=to;}
          depths.forEach(function(dp){lvl+=step;rise(lvl);cur=lvl-dp;out.push(cur);});if(!open)rise(lvl+step);return out;}
        function engRun(id,strat,dd,withWf){
          var eq=curve([5000,5000,dd,5000,5000],10000);
          var r=JSON.parse(JSON.stringify(FIX));
          r.id=id;r.strategy=strat;r.starred=false;r.multiplier=1;
          delete r.equity;delete r.top10_results;delete r.gate_validate;delete r.famKey;delete r.famSeq;
          r.date_from='2010-01-01';r.date_to='2020-01-01';
          r.validate={verdict:'PASS',total_trades:4000,total_dd:dd,equity:eq,lb_idx:eq.length-25,
            windows:{optimize:['2010-01-01','2019-01-01'],wf_split:'2015-01-01',lockbox:['2019-01-01','2020-01-01']},
            lockbox:{pnl:5000,trades:60,pf:1.3,win_rate:45,dd:3000,sortino:1.5,from:'2019-01-01',to:'2020-01-01'}};
          if(withWf){
            // net $12,000 over 4 years = 3.0 %/yr at a $100k account: small on purpose, so the plane's y floor (5) binds at $100k and not at $50k
            r.top10_results=[{fold:1,oos_pnl:6000,oos_trades:60,oos_wins:33},{fold:2,oos_pnl:6000,oos_trades:60,oos_wins:33}];
            r.validate.wf_oos={v:1,trades:120,net:12000,wins:66,profit_factor:1.28,gross_loss:5000,n_folds:2,years:4,
              from:'2015-01-01',to:'2019-01-01',sortino:1.5,sharpe:1.2,max_drawdown:dd,
              equity:curve([5000,5000,dd,5000,5000],10000,true),fold_idx:[0,63],
              folds:[{f:1,from:'2015-01-01',to:'2017-01-01',trades:60,net:6000},{f:2,from:'2017-01-01',to:'2019-01-01',trades:60,net:6000}]};}
          return r;}
        var E1=engRun(N(695001),'ZN5DOTA_1_0.py',30000,true),E2=engRun(N(695002),'ZN5DOTB_1_0.py',60000,true);
        var E3=engRun(N(695003),'ZN5DOTC_1_0.py',30000,false);   // a lockbox but no saved curve at all: on LB it is a dot with NO percent
        delete E3.validate.equity;delete E3.validate.lb_idx;
        var E4=engRun('169','ZN5TTIBS169_1_0.py',45000,true);    // run 169 is VOID now: its dot stays faded
        var ENG=[E1,E2,E3,E4];
        var RES=[{id:'R9.01',kind:'research',name:'ZN5TWENTY',family:'VWAP',lane:'TV',verdict:'DEAD',wf:{roc30:6,dd_usd:20000,dd_pct:20,roc_pct:30}},
                 {id:'R9.02',kind:'research',name:'ZN5FORTY',family:'BOOK',lane:'FRONTIER',verdict:'REFERENCE',wf:{roc30:3,dd_usd:40000,dd_pct:40,roc_pct:15,dd_pct_peak:12.5}}];
        var WC=wcOf(ENG),WOK=watchOf(ENG.map(function(r){return {id:+r.id,family:'ORB',lane:'ORB',verdict:'CANDIDATE'};}),RES);
        function planAt(stage,acct){
          var pr={c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:stage,rbFam:'__WATCH__'};if(acct)pr.rocAcct=acct;
          calls.push(doRender(pr,WC+WOK));chk('plane-'+stage+'-'+(acct||'default'));
          var tile=d.querySelector('[data-rbres-tile]'),svg=tile?tile.querySelector('svg'):null;
          var o={has:!!svg,ticks:[],label:'',origin:null,eng:{},ring:{},row:{},all:'',nEng:0,nRing:0};
          if(!svg)return o;
          // the x tick labels and the axis caption are the middle-anchored, unrotated texts, in that order (the caption is the last)
          var mids=[].filter.call(svg.querySelectorAll('text'),function(t){return t.getAttribute('text-anchor')==='middle'&&!t.getAttribute('transform');});
          o.label=mids.length?dfxN(mids[mids.length-1].textContent):'';
          o.ticks=mids.slice(0,-1).map(function(t){return dfxN(t.textContent);});
          var z=mids.filter(function(t){return dfxN(t.textContent)==='$0';})[0];o.origin=z?parseFloat(z.getAttribute('x')):null;
          [].forEach.call(svg.querySelectorAll('circle[data-rbres-eng]'),function(c){var t=c.querySelector('title');
            o.eng[c.getAttribute('data-rbres-eng')]={cx:parseFloat(c.getAttribute('cx')),cy:parseFloat(c.getAttribute('cy')),t:t?(t.textContent||''):'',faded:(c.getAttribute('style')||'').indexOf('opacity:.35')>=0};});
          [].forEach.call(svg.querySelectorAll('circle[data-rbres]'),function(c){var t=c.querySelector('title');
            o.ring[c.getAttribute('data-rbres')]={cx:parseFloat(c.getAttribute('cx')),cy:parseFloat(c.getAttribute('cy')),t:t?(t.textContent||''):''};});
          [].forEach.call(tile.querySelectorAll('[data-rbres-row]'),function(r){o.row[r.getAttribute('data-rbres-row')]=dfxN(r.textContent);});
          o.nEng=Object.keys(o.eng).length;o.nRing=Object.keys(o.ring).length;
          o.all=dfxN(tile.textContent)+' | '+[].map.call(tile.querySelectorAll('title,[title]'),function(e){return (e.tagName.toLowerCase()==='title')?(e.textContent||''):(e.getAttribute('title')||'');}).join(' | ');
          return o;}
        // an independent walk of a curve (cumulative dollars) from a start balance: the worst fall from the running high, in percent
        function oracle(cum,S){var P=S,worst=0,eq,f,i;for(i=0;i<cum.length;i++){eq=S+cum[i];if(eq>P)P=eq;f=(P-eq)/P;if(f>worst)worst=f;}return worst*100;}
        function pctIn(t){var m=/DD % from peak ~([0-9.]+)%/.exec(t||'');return m?parseFloat(m[1]):null;}
        function wfCum(r){return [0].concat(r.validate.wf_oos.equity);}
        function lbCum(r){var eq=r.validate.equity,li=r.validate.lb_idx,b0=eq[li];return eq.slice(li).map(function(v){return v-b0;});}
        function cxs(o){var a=[];Object.keys(o.eng).sort().forEach(function(k){a.push(o.eng[k].cx);});Object.keys(o.ring).sort().forEach(function(k){a.push(o.ring[k].cx);});return a;}
        function sameAll(a,b){return a.length>0&&a.length===b.length&&a.every(function(v,i){return near(v,b[i],0.06);});}

        var P100=planAt('wf',null),P50=planAt('wf',50000),P500=planAt('wf',500000),L100=planAt('lb',null),L50=planAt('lb',50000);
        var o20=P100.origin,r20=P100.ring['R9.01'],r40=P100.ring['R9.02'],eA=P100.eng[E1.id],eB=P100.eng[E2.id],eV=P100.eng['169'];
        var ratioRing=(r20&&r40&&o20!=null)?((r40.cx-o20)/(r20.cx-o20)):null,ratioDot=(eA&&eB&&o20!=null)?((eB.cx-o20)/(eA.cx-o20)):null;
        var perDollarRing=(r40&&o20!=null)?((r40.cx-o20)/40000):null,perDollarDot=(eB&&o20!=null)?((eB.cx-o20)/60000):null;
        var pA=eA?pctIn(eA.t):null,pB=eB?pctIn(eB.t):null;
        var e50=P50.eng[E1.id],pA50=e50?pctIn(e50.t):null;
        var lA=L100.eng[E1.id],lB=L100.eng[E2.id],lC=L100.eng[E3.id];
        var pLA=lA?pctIn(lA.t):null,pLB=lB?pctIn(lB.t):null;
        var lA50=L50.eng[E1.id],pLA50=lA50?pctIn(lA50.t):null;
        var allPlaneTxt=[P100,P50,P500,L100,L50].map(function(p){return p.all;}).join(' | ').toLowerCase();

        // ================= (1) + (3) the tags on a board =================
        function mk(id,strat,net,ddRaw){var o={};Object.keys(FIX).forEach(function(k){var j=JSON.stringify(FIX[k]);if(j!==undefined&&j.length<2000)o[k]=JSON.parse(j);});
          o.id=String(id);o.strategy=strat;o.starred=false;o.multiplier=20;delete o.famKey;delete o.famSeq;delete o.n_evaluated;delete o.equity;delete o.best_params;
          o.date_from='2010-01-01';o.date_to='2026-06-01';o.timestamp='2026-09-20 09:00';o.best_pnl_usd=net;
          o.validate={verdict:'PASS',total_trades:5000,total_win_rate:41,total_avg_win:150,total_avg_loss:-90,total_dd:ddRaw,total_sharpe:1.1,total_sortino:1.6,
            n_pass:5,n_gates:5,wfe:1,dsr:1,
            windows:{optimize:['2010-01-01','2018-01-01'],wf_split:'2018-01-01',lockbox:['2025-06-01','2026-06-01']},
            lockbox:{pnl:4000,trades:200,pf:1.5,win_rate:44,dd:400,sortino:2,pass:true}};
          return o;}
        var VIDS=['161','164','165','167','168','169','170','174','201'];
        var VR=VIDS.map(function(i,ix){return mk(i,'ZN5TTIBS'+i+'_1_0.py',200000-ix*1000,9000);});
        var STK=mk(N(695101),'ZN5STACK_1_0.py',1000000,3000);STK.best_params={max_pyramid:4,lookback:20};      // the BEST figures: it must stay column 1
        var ONE=mk(N(695102),'ZN5ONELOT_1_0.py',300000,9000);ONE.best_params={max_pyramid:1};
        var NIL=mk(N(695103),'ZN5NOKEY_1_0.py',200000,9000);
        var CHP=mk(N(695104),'ZN5CHAMP_1_0.py',250000,9000);CHP.best_params={max_pyramid:1};CHP.validate.champion={max_lots:3};   // validate.champion wins over best_params
        var ALL=VR.concat([STK,ONE,NIL,CHP]),IDS=ALL.map(function(r){return r.id;});   // IDS: every id, to look for a crown on any other column
        // a hand-picked board holds at most 5 columns, so the 13 runs go on the WATCH view (40-column cap)
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',rbFam:'__WATCH__'},wcOf(ALL)+watchOf(ALL.map(function(r){return {id:+r.id,family:'ZN5',lane:'X',verdict:'CANDIDATE'};}))));chk('tags-board');
        var bIds=hdrIds(),bLast9=bIds.slice(-9).slice().sort().join(',')===VIDS.slice().sort().join(',');
        function tagIn(id,att){var h=hdr(id);return h?h.querySelector('['+att+'="'+id+'"]'):null;}
        var voidOk=VIDS.every(function(i){var v=tagIn(i,'data-rbvoid'),rl=tagIn(i,'data-rbroll');
          return !!v&&v.textContent==='VOID'&&tipOf(v).indexOf('look-ahead')>=0&&tipOf(v).indexOf('signal bar')>=0&&tipOf(v).indexOf('close')>=0&&!!rl&&rl.textContent==='ROLL';});
        var hover169=tipOf(tagIn('169','data-rbvoid'));
        var tS=tagIn(STK.id,'data-rbstacks'),tO=tagIn(ONE.id,'data-rbstacks'),tN=tagIn(NIL.id,'data-rbstacks'),tC=tagIn(CHP.id,'data-rbstacks');
        var anyStacksOnVoid=VIDS.some(function(i){return !!tagIn(i,'data-rbstacks');});
        var crownStk=!!hdr(STK.id)&&(hdr(STK.id).textContent||'').indexOf(CR)>=0,crownOther=IDS.some(function(i){return i!==STK.id&&!!hdr(i)&&(hdr(i).textContent||'').indexOf(CR)>=0;});
        calls.push(doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'},wcOf(ALL)));chk('tags-lead');
        var lStk=[].slice.call(d.querySelectorAll('[data-rbstacks]')).map(function(e){return e.getAttribute('data-rbstacks');}).sort().join(',');
        // the WATCH cut-off note: 42 watched runs, the last (worst figures) holds more than one lot
        var CUT=[],CROWS=[];
        for(var i=0;i<42;i++){var cr=mk(N(695200+i),'ZN5CUT'+i+'_1_0.py',4000-i*50,400);cr.validate.lockbox.pnl=4000-i*50;cr.famKey='ZN5';cr.famSeq=i+1;
          if(i===41)cr.best_params={max_pyramid:4};CUT.push(cr);CROWS.push({id:+cr.id,family:'ZN5',lane:'X',verdict:'CANDIDATE'});}
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',rbFam:'__WATCH__'},wcOf(CUT)+watchOf(CROWS)));chk('cut-note');
        var noteEl=[].filter.call(d.querySelectorAll('div'),function(x){return /^[+][0-9]+ more watched run/.test(dfxN(x.textContent));})
          .sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;})[0];
        var note=noteEl?dfxN(noteEl.textContent):'';

        dfxCase('n5_rb_plane_dollars',calls,{
          'renders OK on the WATCH view (WF at three chips, LB at two), the tag boards, the LEADERBOARD and the cut-off note':calls.every(function(c){return c==='OK';}),
          'no console errors or uncaught exceptions on any render':errAcc.length===0,
          // ---- the axis ----
          'the plane is drawn with two rings and the engine dots (WF: three dots; LB: four)':P100.has&&P100.nRing===2&&P100.nEng===3&&L100.nEng===4,
          'the x axis caption reads exactly "Worst drawdown ($)"':P100.label==='Worst drawdown ($)'&&L100.label==='Worst drawdown ($)',
          'the x ticks are dollars ($0, $10k ...), none a percent':P100.ticks.length>=3&&P100.ticks[0]==='$0'&&P100.ticks.every(function(t){return t.charAt(0)==='$'&&t.indexOf('%')<0;}),
          'no text or title in the plane still says the old axis ("% of $" in any case)':allPlaneTxt.indexOf('% of $')<0&&allPlaneTxt.indexOf('worst drawdown %')<0,
          'the $40,000 ring is twice as far from the axis origin as the $20,000 ring (cx read off the drawn svg)':near(ratioRing,2,0.02),
          'the engine dots too: $60,000 is twice as far as $30,000':near(ratioDot,2,0.02),
          'rings and dots share ONE dollar scale (same pixels per dollar)':perDollarRing!=null&&perDollarDot!=null&&Math.abs(perDollarRing/perDollarDot-1)<0.01,
          // ---- the account chip moves ROC, never the drawdown axis ----
          'chip $50,000: every circle keeps its cx':sameAll(cxs(P100),cxs(P50)),
          'chip $50,000: the x tick labels are the same':P100.ticks.join('|')===P50.ticks.join('|')&&P50.label==='Worst drawdown ($)',
          'chip $500,000: every circle keeps its cx (a percent-of-account x rescales its own floor here)':sameAll(cxs(P100),cxs(P500))&&P100.ticks.join('|')===P500.ticks.join('|'),
          'chip $50,000: a research ring moves UP (ROC % / YR doubles) - its cy changes':!!P50.ring['R9.01']&&!!r20&&P50.ring['R9.01'].cy<r20.cy-1&&P50.ring['R9.02'].cy<r40.cy-1,
          // ---- the engine dot hover ----
          'an engine dot hover holds the dollars, "DD % from peak ~", "(start $100,000)", the house note and still says click to open its report':
            !!eA&&eA.t.indexOf('worst drawdown $30,000')>=0&&eA.t.indexOf('DD % from peak ~')>=0&&eA.t.indexOf('(start $100,000)')>=0&&eA.t.indexOf('rank by $ DD and ROC @ $30k')>=0&&eA.t.indexOf('click to open its report')>=0,
          'the dot percent is the worst fall from the high on its own walk-forward curve, at the chip start (checked against an independent walk)':
            near(pA,oracle(wfCum(E1),100000),0.06)&&near(pB,oracle(wfCum(E2),100000),0.06)&&pA!=null&&pB!=null&&Math.abs(pA-pB)>1,
          'at the $50,000 chip the dot quotes "(start $50,000)" and the percent for that start':!!e50&&e50.t.indexOf('(start $50,000)')>=0&&near(pA50,oracle(wfCum(E1),50000),0.06)&&Math.abs(pA50-pA)>1,
          'LB stage: the dot percent comes off the LOCKBOX curve (rebased at its door), not the walk-forward one':
            near(pLA,oracle(lbCum(E1),100000),0.06)&&near(pLB,oracle(lbCum(E2),100000),0.06)&&pLA!=null&&Math.abs(pLA-pA)>0.5,
          'LB at the $50,000 chip: the lockbox percent for that start':!!lA50&&lA50.t.indexOf('(start $50,000)')>=0&&near(pLA50,oracle(lbCum(E1),50000),0.06),
          'a dot with no saved curve says no percent at all, only its dollars (LB, run with a lockbox and no curve)':!!lC&&lC.t.indexOf('worst drawdown $3,000')>=0&&lC.t.indexOf('from peak')<0&&lC.t.indexOf('click to open its report')>=0,
          'a VOID run (169) is still a faded dot, tagged VOID in its hover':!!eV&&eV.faded&&eV.t.indexOf('VOID - ')===0,
          // ---- the research ring hover and the rows list ----
          'the ring with a stored dd_pct_peak says "DD % from peak 12.5%", the start, the lane figure and the house note':
            !!r40&&r40.t.indexOf('DD % from peak 12.5%')>=0&&r40.t.indexOf('start $100k')>=0&&r40.t.indexOf('lane')>=0&&r40.t.indexOf('rank by $ DD and ROC @ $30k')>=0&&r40.t.indexOf('worst drawdown $40,000')>=0,
          'the ring with no dd_pct_peak says nothing about "from peak" (its old dd_pct 20 is never read)':!!r20&&r20.t.indexOf('from peak')<0&&r20.t.indexOf('worst drawdown $20,000')>=0&&r20.t.indexOf('no engine run')>=0,
          'the rows list shows "$40,000" and "12.5%" on the second row':(P100.row['R9.02']||'').indexOf('$40,000')>=0&&(P100.row['R9.02']||'').indexOf('DD % from peak 12.5%')>=0,
          'the rows list never shows "(40.0%)" or "(20.0%)", and the first row has no from-peak figure':(P100.row['R9.02']||'').indexOf('(40.0%)')<0&&(P100.row['R9.01']||'').indexOf('(20.0%)')<0&&(P100.row['R9.01']||'').indexOf('from peak')<0&&(P100.row['R9.01']||'').indexOf('$20,000')>=0,
          // ---- (1) nine more VOID runs ----
          'all nine runs (161 164 165 167 168 169 170 174 201) wear VOID with the look-ahead reason on hover, AND the ROLL tag':voidOk,
          'the VOID hover names the close fill, the audit and the date':hover169.indexOf('fills at the signal bar')>=0&&hover169.indexOf('look-ahead')>=0&&hover169.indexOf('roll check of 8 October 2026')>=0&&hover169.indexOf('2026-10-08')>=0,
          'the nine VOID runs are the last nine columns':bLast9&&bIds.length===13,
          // ---- (3) STACKS LOTS ----
          'max_pyramid 4: STACKS LOTS, a bordered chip carrying the run id':!!tS&&tS.textContent==='STACKS LOTS'&&(tS.getAttribute('style')||'').indexOf('border:1px solid')>=0,
          'its hover holds "up to 4 lots", the key and the later-version sentence':!!tS&&tipOf(tS).indexOf('up to 4 lots')>=0&&tipOf(tS).indexOf('max_pyramid = 4')>=0&&tipOf(tS).indexOf('leveraged position')>=0&&tipOf(tS).indexOf('comes in a later version')>=0,
          'max_pyramid 1 and a run with no such key wear no STACKS LOTS tag':!tO&&!tN,
          'validate.champion wins over best_params: max_lots 3 tags, and the hover says 3':!!tC&&tipOf(tC).indexOf('up to 3 lots')>=0&&tipOf(tC).indexOf('max_lots = 3')>=0,
          'no VOID run picked up a STACKS LOTS tag (none holds a lot cap)':!anyStacksOnVoid,
          'STACKS LOTS still ranks on its figures: it has the best and is column 1 with the crown, no other column has it':bIds[0]===STK.id&&crownStk&&!crownOther,
          'LEADERBOARD family rows: STACKS LOTS on exactly the two runs that allow lots':lStk===[STK.id,CHP.id].sort().join(','),
          'the WATCH cut-off note marks the cut run STACKS LOTS, like ROLL':note.indexOf('#'+CUT[41].id+' AV1 ZN5-42 STACKS LOTS')>=0&&note.indexOf('#'+CUT[40].id+' AV1 ZN5-41')>=0&&note.indexOf('#'+CUT[40].id+' AV1 ZN5-41 STACKS')<0
        },{P100:{label:P100.label,ticks:P100.ticks,origin:P100.origin,ratioRing:ratioRing,ratioDot:ratioDot,nRing:P100.nRing,nEng:P100.nEng},ticks50:P50.ticks,ticks500:P500.ticks,
          cx100:cxs(P100),cx50:cxs(P50),cx500:cxs(P500),cyRing100:[r20&&r20.cy,r40&&r40.cy],cyRing50:[P50.ring['R9.01']&&P50.ring['R9.01'].cy,P50.ring['R9.02']&&P50.ring['R9.02'].cy],
          pA:pA,pB:pB,pA50:pA50,oA:oracle(wfCum(E1),100000),oB:oracle(wfCum(E2),100000),pLA:pLA,oLA:oracle(lbCum(E1),100000),pLA50:pLA50,eA:eA&&eA.t.slice(0,300),lC:lC&&lC.t.slice(0,200),
          r40:r40&&r40.t.slice(0,420),r20:r20&&r20.t.slice(0,200),row2:(P100.row['R9.02']||'').slice(0,260),hover169:hover169.slice(0,260),bIds:bIds,lStk:lStk,note:note.slice(0,260),errAcc:errAcc.slice(0,3)});
      })();

      // -- n6 (MANAGER #41 phase 2, 2026-10-09): the RUN EXPOSURE TABLE, web side - the board TAG. The page reads users/{uid}/meta/run_exposure into window._runExpo; the probe injects it the way n3
      //    injects window._rbWatch. A run that is in the market over 80% of session closes, or holds more than 1.05 lots on average when in, wears one bordered tag: "IN MARKET 96% . 3.8 LOTS"
      //    (the lots part dropped at 1.05 lots or fewer, the market part dropped at 80% or less). Its hover states the measured figures and the buy-and-hold twin in words; the closing clause
      //    "so most of its result is market exposure rather than timing" only when the run earned under 1.2x the twin. It is a TAG and a report, never a void or a sink: run A is given the BEST
      //    figures and must stay column 1 with the crown and the green best mark. A run measured intraday, a {why} entry, a run with no entry, a book and a failed read wear nothing.
      //    The LEADERBOARD rows and the WATCH cut-off note carry it like ROLL / STACKS LOTS. Every check reads the DRAWN page.
      __B(150)&&(function(){
        var N=function(k){return String(+FIX.id+k);};
        var CR=String.fromCharCode(55357,56401);   // the crown, U+1F451
        var DOT=String.fromCharCode(183);          // the middle dot in the tag
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function wcOf(docs){return dfxWin(docs,"window._rbWatchRuns=[];window._rbWatchRunsState='idle';window._rbWatchRunsWant=[];");}
        function watchOf(rows,research){return "window._rbWatch={state:'ok',runs:"+JSON.stringify(rows)+",research:"+JSON.stringify(research||[])+",at:Date.now()};";}
        function expoOf(runs){return "window._runExpo={state:'ok',runs:"+JSON.stringify(runs)+",at:Date.now()};";}
        function hdrIds(){return [].map.call(d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]'),function(th){return th.getAttribute('data-rbc');});}
        function hdr(id){return d.querySelector('#rb-mtx-box table thead th[data-rbc="'+id+'"]');}
        function rowLabelled(lbl){var tr=null;
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(t){if(tr)return;var c=t.children;if(!c.length)return;if(dfxN(c[0].textContent)===lbl)tr=t;});return tr;}
        function cell(lbl,id){var tr=rowLabelled(lbl);return tr?tr.querySelector('td[data-rbc="'+id+'"]'):null;}
        function greenIn(td){return !!(td&&td.querySelector('b[style*="color:var(--green)"]'));}
        function tipOf(e){return e?(e.getAttribute('title')||''):'';}
        function tagIn(id){var h=hdr(id);return h?h.querySelector('[data-rbexpo="'+id+'"]'):null;}
        function mk(id,strat,net,ddRaw){var o={};Object.keys(FIX).forEach(function(k){var j=JSON.stringify(FIX[k]);if(j!==undefined&&j.length<2000)o[k]=JSON.parse(j);});
          o.id=String(id);o.strategy=strat;o.starred=false;o.multiplier=20;delete o.famKey;delete o.famSeq;delete o.n_evaluated;delete o.equity;delete o.best_params;
          o.date_from='2010-01-01';o.date_to='2026-06-01';o.timestamp='2026-09-20 09:00';o.best_pnl_usd=net;
          o.validate={verdict:'PASS',total_trades:5000,total_win_rate:41,total_avg_win:150,total_avg_loss:-90,total_dd:ddRaw,total_sharpe:1.1,total_sortino:1.6,
            n_pass:5,n_gates:5,wfe:1,dsr:1,
            windows:{optimize:['2010-01-01','2018-01-01'],wf_split:'2018-01-01',lockbox:['2025-06-01','2026-06-01']},
            lockbox:{pnl:4000,trades:200,pf:1.5,win_rate:44,dd:400,sortino:2,pass:true}};
          return o;}
        function bkBlk(net,tr,wins,losses,wr,pf,dd){var gl=net/(pf-1),gw=pf*gl;
          return {total_pnl:net,num_trades:tr,wins:wins,losses:losses,win_rate:wr,profit_factor:pf,max_drawdown:dd,gross_win:gw,gross_loss:gl};}
        function bookRun(id,leg){var pre=bkBlk(1395904,9085,3000,6085,33.02,1.49,34000),lbk=bkBlk(289811,622,200,422,32.15,1.56,28066),whole=bkBlk(1685715,9707,3200,6507,32.97,1.50,36562);
          var r=mk(id,'BOOK: PROBE N6 '+id,pre.total_pnl,9000);r.multiplier=1;
          r.best_pf=pre.profit_factor;r.best_trades=pre.num_trades;r.best_dd_usd=pre.max_drawdown;r.best_win_rate=pre.win_rate;
          r.book={name:'BOOK: PROBE N6 '+id,legs:[{strategy:leg,weight:1}],whole:whole,pre_lockbox:pre,lockbox:lbk,lockbox_from:'2025-06-30',date_from:'2010-06-07',date_to:'2026-08-13'};
          r.validate={verdict:'PASS',lockbox:{pnl:lbk.total_pnl,pf:lbk.profit_factor,trades:lbk.num_trades,pass:true},book:true};
          return r;}
        // RSIDIV #163's real reading is the base entry (95.5% in the market, 3.80 lots when in, 0.96x its twin); a case changes only what it tests
        function ent(o){var e={in_mkt_pct:95.5,lots_mean_all:3.6314,lots_mean_in:3.8023,lots_max:4,hold_med_sessions:57,n_trades:259,strat_pts:83728.73,twin_pts:87077.66,ratio:0.9615,
            sessions:4000,first:'2010-06-07',last:'2026-07-16',window:['2010-06-07','2026-07-16'],master:'NQ_5m',inst:'NQ',tf:'5m',mult:20};
          Object.keys(o||{}).forEach(function(k){e[k]=o[k];});return e;}

        // A has the BEST figures of the board (it must stay column 1); B is measured intraday; C has no figures; D beats its twin; E holds lots but is mostly flat; F has no ratio and no multiplier; G has no entry
        var A=mk(N(696001),'ZN6EXPOA_1_0.py',1000000,3000),B=mk(N(696002),'ZN6INTRAB_1_0.py',300000,9000),C=mk(N(696003),'ZN6WHYC_1_0.py',250000,9000),
            D=mk(N(696004),'ZN6BEATD_1_0.py',200000,9000),E=mk(N(696005),'ZN6LOTSE_1_0.py',190000,9000),F=mk(N(696006),'ZN6NORATIOF_1_0.py',180000,9000),G=mk(N(696007),'ZN6NONEG_1_0.py',170000,9000);
        var ALL=[A,B,C,D,E,F,G],IDS=ALL.map(function(r){return r.id;});
        var RUNS={};
        RUNS[A.id]=ent();
        RUNS[B.id]=ent({in_mkt_pct:3,lots_mean_all:0.03,lots_mean_in:1,lots_max:1,hold_med_sessions:0,strat_pts:900,twin_pts:4000,ratio:0.225});
        RUNS[C.id]={why:'no saved trade list'};
        RUNS[D.id]=ent({in_mkt_pct:90,lots_mean_all:0.9,lots_mean_in:1,lots_max:1,strat_pts:117000,twin_pts:86666.67,ratio:1.35});
        RUNS[E.id]=ent({in_mkt_pct:40,lots_mean_all:1,lots_mean_in:2.5,lots_max:3,strat_pts:30000,twin_pts:60000,ratio:0.5});
        RUNS[F.id]=ent({in_mkt_pct:85,lots_mean_all:0.85,lots_mean_in:1,lots_max:1,strat_pts:5000,twin_pts:-1200,ratio:null,ratio_why:'The twin lost points over this window, so a ratio to it is not defined.',mult:null});
        var WROWS=ALL.map(function(r){return {id:+r.id,family:'ZN6',lane:'X',verdict:'CANDIDATE'};});
        var base=wcOf(ALL)+watchOf(WROWS);

        // ---- (a) the WATCH board: every tag, every non-tag ----
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',rbFam:'__WATCH__'},base+expoOf(RUNS)));chk('a-board');
        var aIds=hdrIds(),tA=tagIn(A.id),tB=tagIn(B.id),tC=tagIn(C.id),tD=tagIn(D.id),tE=tagIn(E.id),tF=tagIn(F.id),tG=tagIn(G.id);
        var aAny=[].slice.call(d.querySelectorAll('#rb-mtx-box [data-rbexpo]')).map(function(e){return e.getAttribute('data-rbexpo');}).sort().join(',');
        var crownA=!!hdr(A.id)&&(hdr(A.id).textContent||'').indexOf(CR)>=0,crownOther=IDS.some(function(i){return i!==A.id&&!!hdr(i)&&(hdr(i).textContent||'').indexOf(CR)>=0;});
        var greenA=greenIn(cell('TOTAL',A.id)),greenOther=IDS.some(function(i){return i!==A.id&&greenIn(cell('TOTAL',i));});
        var wordsA=tA?dfxN(tA.textContent):'',tipA=tipOf(tA),tipD=tipOf(tD),tipF=tipOf(tF);

        // ---- (b) a failed read draws nothing, and the loader's own failure is silent ----
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',rbFam:'__WATCH__'},base+"window._runExpo={state:'err',runs:{},at:Date.now()};"));chk('b-err');
        var bAny=d.querySelectorAll('[data-rbexpo]').length,bIds=hdrIds();
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',rbFam:'__WATCH__'},base));chk('b-idle');
        var bIdleAny=d.querySelectorAll('[data-rbexpo]').length;

        // ---- (c) the older RUNBOARD tab wears the same tag ----
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'mar',rbFam:'__WATCH__'},base+expoOf(RUNS),'cmp'));chk('c-tab');
        var cTagA=tagIn(A.id),cTagB=tagIn(B.id),cIds=hdrIds();

        // ---- (d) the LEADERBOARD: the family rows of the champions that qualify wear it ----
        calls.push(doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'},wcOf(ALL)+expoOf(RUNS)));chk('d-lead');
        var dIds=[].slice.call(d.querySelectorAll('[data-rbexpo]')).map(function(e){return e.getAttribute('data-rbexpo');}).sort().join(',');
        var dRowA=[].filter.call(d.querySelectorAll('.c2-row[data-c2fam]'),function(r){return !!r.querySelector('[data-rbexpo="'+A.id+'"]');})[0];
        var dTagA=dRowA?dRowA.querySelector('[data-rbexpo="'+A.id+'"]'):null;
        var dRowB=[].filter.call(d.querySelectorAll('.c2-row[data-c2fam]'),function(r){return decodeURIComponent(r.getAttribute('data-c2fam'))==='ZN6INTRAB_1_0';})[0];

        // ---- (e) a book never has a reading: an entry under a book's id draws nothing ----
        var K=bookRun(N(696101),'ZN6LEG_1_0.py'),KM={};KM[K.id]=ent();
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',rbFam:'BOOKS'},wcOf([K])+expoOf(KM)));chk('e-book');
        var eIds=hdrIds(),eAny=d.querySelectorAll('[data-rbexpo]').length;

        // ---- (f) the WATCH cut-off note: 42 watched runs, the last one (worst figures) is in the market ----
        var CUT=[],CROWS=[],CM={};
        for(var i=0;i<42;i++){var cr=mk(N(696200+i),'ZN6CUT'+i+'_1_0.py',4000-i*50,400);cr.validate.lockbox.pnl=4000-i*50;cr.famKey='ZN6';cr.famSeq=i+1;
          if(i===41)CM[cr.id]=ent();CUT.push(cr);CROWS.push({id:+cr.id,family:'ZN6',lane:'X',verdict:'CANDIDATE'});}
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',rbFam:'__WATCH__'},wcOf(CUT)+watchOf(CROWS)+expoOf(CM)));chk('f-cut');
        var noteEl=[].filter.call(d.querySelectorAll('div'),function(x){return /^[+][0-9]+ more watched run/.test(dfxN(x.textContent));})
          .sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;})[0];
        var note=noteEl?dfxN(noteEl.textContent):'';

        dfxCase('n6_rb_exposure',calls,{
          'renders OK on the WATCH board, the older tab, the LEADERBOARD, a book board and the cut-off note':calls.every(function(c){return c==='OK';}),
          'no console errors or uncaught exceptions on any render':errAcc.length===0,
          // ---- the tag on run A ----
          'run A (95.5% in the market, 3.80 lots when in) wears the tag "IN MARKET 96% . 3.8 LOTS", a bordered chip carrying the run id':
            !!tA&&wordsA==='IN MARKET 96% '+DOT+' 3.8 LOTS'&&tA.getAttribute('data-rbexpo')===A.id&&(tA.getAttribute('style')||'').indexOf('border:1px solid')>=0,
          'its hover gives the measured figures: 95.5% of session closes, 3.80 lots when in, 4 at most, median hold 57 sessions':
            tipA.indexOf('holds a position at 95.5% of session closes')>=0&&tipA.indexOf('3.80 lots on average when in (4 at most)')>=0&&tipA.indexOf('median hold 57 sessions')>=0,
          'its hover gives the twin: a constant 3.63-lot buy-and-hold of NQ, 87,078 points ($1,741,553), against 83,729 ($1,674,575)':
            tipA.indexOf('A constant 3.63-lot buy-and-hold of NQ')>=0&&tipA.indexOf('earned 87,078 points ($1,741,553)')>=0&&tipA.indexOf('this run earned 83,729 ($1,674,575)')>=0,
          'its hover says "0.96x" the twin and "market exposure" (it earned under 1.2x the twin)':tipA.indexOf('= 0.96x the twin')>=0&&tipA.indexOf('most of its result is market exposure rather than timing')>=0,
          'plain words: no file name, no command, no field name in the hover':tipA.indexOf('.py')<0&&tipA.indexOf('tools/')<0&&tipA.indexOf('in_mkt')<0&&tipA.indexOf('lots_mean')<0&&tipA.indexOf('ratio_why')<0,
          // ---- the runs that wear nothing ----
          'run B (measured intraday: 3% in the market, 1 lot) wears no tag':!tB,
          'run C (a {why} entry: no saved trade list) wears no tag':!tC,
          'run G (no entry at all) wears no tag':!tG,
          // ---- the two halves of the tag, and the ratio wording ----
          'run D (90% in the market, 1.0 lots): the lots part is dropped - just "IN MARKET 90%"':!!tD&&dfxN(tD.textContent)==='IN MARKET 90%',
          'its hover says "= 1.35x the twin" and does NOT say the result is market exposure (it earned over 1.2x the twin)':tipD.indexOf('= 1.35x the twin')>=0&&tipD.indexOf('market exposure')<0,
          'run E (40% in the market, 2.5 lots when in): the market part is dropped - just "2.5 LOTS"':!!tE&&dfxN(tE.textContent)==='2.5 LOTS',
          'run F (no ratio, no multiplier): "IN MARKET 85%", the hover gives the reason the runner wrote and prints points, never dollars':
            !!tF&&dfxN(tF.textContent)==='IN MARKET 85%'&&tipF.indexOf('The twin lost points over this window, so a ratio to it is not defined.')>=0&&tipF.indexOf('$')<0&&tipF.indexOf('5,000 points')>=0&&tipF.indexOf('x the twin')<0,
          'exactly A, D, E and F carry the tag on the board':aAny===[A.id,D.id,E.id,F.id].sort().join(','),
          // ---- not a sink ----
          'run A has the best figures and is still column 1, with the crown and the green best mark on TOTAL; no other run has either':
            aIds.length===7&&aIds[0]===A.id&&crownA&&!crownOther&&greenA&&!greenOther,
          'a failed read (state err) and a page that has not read yet (idle) draw no tag, and the board is the same seven columns':bAny===0&&bIdleAny===0&&bIds.length===7&&bIds[0]===A.id,
          // ---- the other hosts ----
          'the older RUNBOARD tab wears the tag on run A and not on run B':!!cTagA&&dfxN(cTagA.textContent)==='IN MARKET 96% '+DOT+' 3.8 LOTS'&&!cTagB&&cIds[0]===A.id,
          'LEADERBOARD: run A row wears the tag, the same words':!!dRowA&&!!dTagA&&dfxN(dTagA.textContent)==='IN MARKET 96% '+DOT+' 3.8 LOTS',
          'LEADERBOARD: the rows that wear it are exactly A, D, E and F (not the intraday run, the {why} run or the run with no entry)':dIds===[A.id,D.id,E.id,F.id].sort().join(','),
          'LEADERBOARD: the intraday run B has its row and no tag':!!dRowB&&!dRowB.querySelector('[data-rbexpo]'),
          'a book with an entry under its id draws no tag (a book is never measured)':eIds.indexOf(K.id)>=0&&eAny===0,
          'the WATCH cut-off note marks the cut run like ROLL / STACKS LOTS: its tag words follow its alias':note.indexOf('#'+CUT[41].id+' AV1 ZN6-42 IN MARKET 96% '+DOT+' 3.8 LOTS')>=0&&note.indexOf('#'+CUT[40].id+' AV1 ZN6-41')>=0&&note.indexOf('#'+CUT[40].id+' AV1 ZN6-41 IN MARKET')<0
        },{aIds:aIds,aAny:aAny,wordsA:wordsA,tipA:tipA.slice(0,420),tipD:tipD.slice(0,200),tipF:tipF.slice(0,300),bAny:bAny,bIdleAny:bIdleAny,dIds:dIds,eIds:eIds,eAny:eAny,note:note.slice(0,240),errAcc:errAcc.slice(0,3)});
      })();

      // -- n7 (owner bug 2026-10-09 via MANAGER #47/#48: "in COMPARE an ENGU-Q row's link opened a DIP past run"). A SWEEP of every surface that
      //    opens a run: the link on a row must open a run of the row's OWN family. Fixtures are built so a wrong key lands on a run of ANOTHER family:
      //    ENGU-Q #326 (family sequence 37, n_evaluated 1, a gate_validate of 2 tilts + 1 hybrid + a keel + 2 gate candidates) and #330 (the ENGU-Q
      //    sweep its 1-of-1 pointer must find), DIP #424 (family sequence 7, its own gate_validate) and a DIP run whose id is 37 (= #326's family
      //    sequence), an ORB and a NOISE run, and a book. Every check reads the drawn page and resolves the family of the run a link opens from the
      //    fixtures by id: EXPLORE configuration rows (name cell, RUN cell, family tag, run chip, and a click), LEADERBOARD (family blocks, TOP RUNS,
      //    a click per family), COMPARE > RUNBOARD and the older RUNBOARD tab (matrix headers, chart-key rows, BOOKS and TOP 10 rows, a click), the
      //    Past Runs list (rows, the 1-of-1 pointer on the list and in the report, clicks) and the WATCH research plane. Summary check: no offender.
      __B(151)&&(function(){
        var calls=[],errAcc=[],bad=[],seen={};
        var AU0=w.eval('augurRunSel');
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function lead(t){t=String(t||'');if(t.charAt(0)!=='#')return null;var i=1;while(i<t.length&&t.charAt(i)>='0'&&t.charAt(i)<='9')i++;return i>1?t.slice(1,i):null;}
        function endsWith(s,e){s=String(s||'');return e.length>0&&s.length>=e.length&&s.slice(s.length-e.length)===e;}
        var MID=String.fromCharCode(183);   // the middle dot
        function hit(surf){seen[surf]=(seen[surf]||0)+1;}
        function offend(surf,what){bad.push(surf+': '+what);}
        // ---- fixtures ----
        function mk(id,strat,fk,fs,ne){var r=dfxClone(FIX);r.id=String(id);r.strategy=strat;r.famKey=fk;r.famSeq=fs;r.n_evaluated=ne;r.starred=false;
          r.timestamp='2026-09-'+(10+(+id%18))+' 09:00';return r;}
        function gvOf(t,h,c,ver){var g=dfxClone(FIX.gate_validate);
          g.tilts=t.map(function(i){return g.tilts[i];});g.hybrids=h.map(function(i){return g.hybrids[i];});g.candidates=c.map(function(i){return g.candidates[i];});
          var k=dfxClone(g.tilts[0]);k.version=ver;g.keel=k;return g;}
        var E=mk(326,'ENGUQ_1M_ETH_REG5.py','ENGU-Q',37,1);E.gate_validate=gvOf([0,1],[0],[0,1],'v12');E.selection.candidates=E.selection.candidates.slice(0,3);
        var E2=mk(330,'ENGUQ_1M_ETH_REG5.py','ENGU-Q',38,900);
        var D=mk(424,'NQDIP_1_1.py','DIP',7,900);D.gate_validate=gvOf([2,3],[1],[2,3],'v11');D.selection.candidates=D.selection.candidates.slice(0,2);
        var D37=mk(37,'NQDIP_1_1.py','DIP',8,900);
        var O=mk(234,'ORB_3_0_BE.py','ORB',14,200);
        var N=mk(304,'NOISE_1_0.py','NOISE',22,116);
        // a book (engine shape, as n3): its legs are the ENGU-Q and the DIP file
        var BK=dfxClone(FIX);BK.id='463';BK.strategy='BOOK: PROBE N7';BK.starred=false;BK.multiplier=1;BK.timestamp='2026-09-28 09:00';
        ['famKey','famSeq','n_evaluated','gate_validate','selection','top10_results','equity','equity_top','points'].forEach(function(k){delete BK[k];});
        (function(){function blk(net,tr,wins,losses,wr,pf,dd){var gl=net/(pf-1),gw=pf*gl;return {total_pnl:net,num_trades:tr,wins:wins,losses:losses,win_rate:wr,profit_factor:pf,max_drawdown:dd,gross_win:gw,gross_loss:gl};}
          var pre=blk(1395904,9085,3000,6085,33.02,1.49,34000),lbk=blk(289811,622,200,422,32.15,1.56,28066),whole=blk(1685715,9707,3200,6507,32.97,1.50,36562);
          BK.best_pnl_usd=pre.total_pnl;BK.best_pf=pre.profit_factor;BK.best_trades=pre.num_trades;BK.best_dd_usd=pre.max_drawdown;BK.best_win_rate=pre.win_rate;
          BK.book={name:'BOOK: PROBE N7',legs:[{strategy:'ENGUQ_1M_ETH_REG5.py',weight:1},{strategy:'NQDIP_1_1.py',weight:1}],whole:whole,pre_lockbox:pre,lockbox:lbk,lockbox_from:'2025-06-30',date_from:'2010-06-07',date_to:'2026-08-13'};
          BK.validate={verdict:'PASS',lockbox:{pnl:lbk.total_pnl,pf:lbk.profit_factor,trades:lbk.num_trades,pass:true},book:true};})();
        var DOCS=[E,E2,D,D37,O,N,BK];
        // STRAT / LEG = the names the page must show, written out here by hand: never read from the page or worked out of the file name, so a wrong name fails.
        //   LEG = the same name in a COMPARE chart key (a name over 26 characters ends in the dots mark, a book stands without BOOK:).
        var FAM={},ALIAS={},
          STRAT={'326':'ENGU-Q 1m \u00b7 24h \u00b7 regime filter','330':'ENGU-Q 1m \u00b7 24h \u00b7 regime filter','424':'DIP 1.1','37':'DIP 1.1','234':'ORB 3.0-BE','304':'NOISE 1.0','463':'BOOK ENGU-Q + DIP'},
          LEG={'326':'ENGU-Q 1m \u00b7 24h \u00b7 regime\u2026','330':'ENGU-Q 1m \u00b7 24h \u00b7 regime\u2026','424':'DIP 1.1','37':'DIP 1.1','234':'ORB 3.0-BE','304':'NOISE 1.0','463':'BOOK ENGU-Q + DIP'};
        DOCS.forEach(function(r){FAM[r.id]=(r===BK)?'BOOKS':r.famKey;ALIAS[r.id]=r.famKey?(r.famKey+'-'+r.famSeq):'';});
        function famOf(id){return Object.prototype.hasOwnProperty.call(FAM,String(id))?FAM[String(id)]:null;}
        var FAMS=['ENGU-Q','DIP','ORB','NOISE'];
        var IDS=DOCS.map(function(r){return r.id;});
        var wc=dfxWin(DOCS,"runHistory.forEach(function(x){window._runCfg[String(x.id)]=x;});");
        function reportHead(){var det=d.getElementById('res-detail');if(!det)return null;
          var sp=[].filter.call(det.querySelectorAll('span'),function(s){return dfxN(s.textContent).indexOf('REPORT ')===0;})[0];
          if(!sp)return null;var t=dfxN(sp.textContent),id=t.slice(7);if(id.charAt(id.length-1)===':')id=id.slice(0,-1);
          var tip=sp.getAttribute('title')||'',fk=(tip.indexOf('family run id ')===0)?tip.slice(14):'';
          var j=fk.lastIndexOf('-');return {id:id,fam:(j>0)?fk.slice(0,j):''};}
        function st(){return {sub:w.eval('augurSub'),sel:String(w.eval('augurRunSel'))};}
        // click an element, then read where it landed: the Past Runs report for the run it opened
        function landed(el,tag){el.click();chk(tag);var s=st(),h=reportHead();return {sub:s.sub,sel:s.sel,head:h?h.id:null,headFam:h?h.fam:null};}
        function landsOn(L,id){return L.sub==='runs'&&L.sel===String(id)&&L.head===String(id)&&(famOf(id)==='BOOKS'||L.headFam===famOf(id));}

        // ================= 1. EXPLORE configuration rows, both runs ticked =================
        var CFGP={c2Screen:'explore',resFail:'1',resLvl:'valid',resShow:'configs',resCfgRun:['326','424'],c2Tbl:true,resCols:'all'};
        function tagFam(fm){var hits=FAMS.filter(function(x){return String(fm||'').indexOf(x)>=0;});return hits.length===1?hits[0]:null;}
        function exRows(){return [].slice.call(d.querySelectorAll('tr[data-rank-run]')).map(function(tr){
          var chip=[].filter.call(tr.querySelectorAll('span[title]'),function(s){return (s.getAttribute('title')||'').indexOf('This row is run #')===0;})[0]||null;
          return {tr:tr,rid:tr.getAttribute('data-rank-run'),nm:rowName(tr).replace(/^(#[0-9]+) AV[0-9]+ /,'$1 '),fam:tagFam(dfxN(tr.cells[0].textContent)),run:dfxN(tr.cells[1].textContent),chip:chip?dfxN(chip.textContent):null};});}
        calls.push(doRender(CFGP,wc));chk('explore');
        var R1=exRows();
        // the run pills that tick a run: label, id and hover come from one record
        var pills=[].slice.call(d.querySelectorAll('[data-recfgrun]')).map(function(b){return {id:b.getAttribute('data-recfgrun'),t:dfxN(b.textContent),tip:b.getAttribute('title')||''};});
        pills.forEach(function(p){hit('explore pills');
          if(lead(p.t)!==p.id)offend('EXPLORE pill','pill ticking run '+p.id+' reads "'+p.t+'"');
          if(p.tip.indexOf('run #'+p.id+' AV1 '+MID+' '+(STRAT[p.id]||'?')+' '+MID+' ')!==0)offend('EXPLORE pill','pill ticking run '+p.id+' says "'+p.tip.slice(0,50)+'"');});
        // the rows a run's gate_validate implies: raw candidates + gate candidates + tilts + 3 sizings of each hybrid + the keel
        function implied(doc){var g=doc.gate_validate||{};return (doc.selection.candidates||[]).length+(g.candidates||[]).length+(g.tilts||[]).length+3*(g.hybrids||[]).length+(g.keel?1:0);}
        function rowsOf(rows,id){return rows.filter(function(r){return r.rid===id;});}
        function kinds(rows,id){var nm=function(k){return rows.some(function(r){return r.rid===id&&r.nm.indexOf('#'+id+' '+k+' ')===0;});};
          var H=String.fromCharCode(9851),DN=String.fromCharCode(8595);
          return nm('RAW')&&nm('GATE')&&nm('TILT')&&nm('HYBRID')&&nm('HYBRID '+H)&&nm('HYBRID '+DN+'DD')&&nm('KEEL');}
        R1.forEach(function(r){hit('explore');var nid=lead(r.nm);
          if(nid!==r.rid)offend('EXPLORE','row "'+r.nm.slice(0,40)+'" links run '+r.rid+' but its name prints #'+nid);
          if(lead(r.run)!==r.rid)offend('EXPLORE','row "'+r.nm.slice(0,40)+'" links run '+r.rid+' but its RUN column prints '+r.run);
          if(famOf(r.rid)!==r.fam)offend('EXPLORE','row "'+r.nm.slice(0,40)+'" is a '+r.fam+' row but links run '+r.rid+' ('+famOf(r.rid)+')');});
        // the same rows in ONE TABLE view, where the RUN column names the run and the CONFIG cell does not repeat it
        calls.push(doRender(Object.assign({},CFGP,{resView:'one',resSplitRun:true}),wc));chk('explore-one');
        var R2=exRows();
        R2.forEach(function(r){hit('explore-chip');if(r.chip!=null||lead(r.run)!==r.rid)offend('EXPLORE (one table)','row "'+r.nm.slice(0,40)+'" links run '+r.rid+' but its RUN column reads '+r.run+', chip '+r.chip);});
        // CLICK a row of each kind: it opens its base run, and the report heading names that run
        var H1=String.fromCharCode(9851),DN1=String.fromCharCode(8595);
        var clickWant=[['326','#326 TILT '],['326','#326 HYBRID '+H1+' '],['326','#326 KEEL '],['424','#424 TILT '],['424','#424 HYBRID '+DN1+'DD '],['424','#424 GATE ']];
        var clickRes=[];
        clickWant.forEach(function(cw){
          calls.push(doRender(CFGP,wc));chk('explore-restore');
          var row=exRows().filter(function(r){return r.nm.indexOf(cw[1])===0;})[0];
          if(!row){clickRes.push({want:cw[0],found:false});return;}
          var L=landed(row.tr,'explore-click');L.want=cw[0];L.found=true;L.name=cw[1];clickRes.push(L);hit('explore-click');
          if(!landsOn(L,cw[0]))offend('EXPLORE click','"'+cw[1]+'" opened sub '+L.sub+' selection '+L.sel+' heading '+L.head+' ('+L.headFam+'), wanted run '+cw[0]);});

        // the STRATEGY pick owns the run pick: a DIP run ticked while the rail says ENGU-Q must not draw DIP rows (and the other way round)
        var SW=[['ENGU-Q',['424']],['DIP',['326']]],swRes=[];
        SW.forEach(function(sw){
          calls.push(doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:sw[1],resFilt:{fam:[sw[0]]},c2Tbl:true,resCols:'all'},wc));chk('explore-strategy');
          var rr=exRows();swRes.push({fam:sw[0],n:rr.length,runs:Object.keys(rr.reduce(function(o,r){o[r.rid]=1;return o;},{}))});
          rr.forEach(function(r){hit('explore strategy pick');
            if(lead(r.nm)!==r.rid)offend('EXPLORE (rail '+sw[0]+')','row "'+r.nm.slice(0,40)+'" links run '+r.rid+' but its name prints #'+lead(r.nm));
            if(famOf(r.rid)!==sw[0])offend('EXPLORE (rail '+sw[0]+')','row "'+r.nm.slice(0,40)+'" links run '+r.rid+', a '+famOf(r.rid)+' run');});});

        // ================= 2. EXPLORE at level ALL: the registry write-ups and the run rows =================
        //    Every row that carries a run prints that run in its RUN column; a row that cites one of the fixture runs names that run's family
        //    (a registry write-up whose run is loaded gives way to that run's own row, so the run rows are what carry the fixture ids here; the write-ups of runs that are not on the account keep their static link).
        calls.push(doRender({c2Screen:'explore',resLvl:'all',c2Tbl:true,resCols:'all'},wc));chk('explore-all');
        var stRows=[].slice.call(d.querySelectorAll('tr[data-rank-run]')).map(function(tr){
          return {tr:tr,rid:tr.getAttribute('data-rank-run'),key:tr.getAttribute('data-rerow')||'',nm:rowName(tr)+' '+dfxN(tr.cells[0].textContent),run:dfxN(tr.cells[1].textContent)};});
        var deadPtr=[].slice.call(d.querySelectorAll('[data-rank-run]')).filter(function(el){return el.tagName!=='TR'&&!el.onclick;}).length;
        stRows.forEach(function(r){hit('study rows');
          if(lead(r.run)!==r.rid)offend('EXPLORE study row','row '+r.key+' links run '+r.rid+' but its RUN column prints '+r.run);
          if(famOf(r.rid)!=null&&r.nm.indexOf(famOf(r.rid)==='BOOKS'?'BOOK':famOf(r.rid))<0)offend('EXPLORE study row','row '+r.key+' ("'+r.nm.slice(0,40)+'") links run '+r.rid+', a '+famOf(r.rid)+' run');
          if(r.key.indexOf('runs:')===0&&r.nm.indexOf('#'+r.rid+' ')!==0)offend('EXPLORE run row','row '+r.key+' links run '+r.rid+' but its name prints "'+r.nm.slice(0,30)+'"');});
        var stRun=stRows.filter(function(r){return r.key==='runs:326';})[0]||null;
        var stClicks=[];
        [stRun].forEach(function(r){if(!r)return;
          calls.push(doRender({c2Screen:'explore',resLvl:'all',c2Tbl:true,resCols:'all'},wc));chk('explore-all-restore');
          var tr=d.querySelector('tr[data-rerow="'+r.key+'"]');if(!tr)return;
          var L=landed(tr,'explore-all-click');L.id=r.rid;L.key=r.key;stClicks.push(L);hit('study row click');
          if(!landsOn(L,r.rid))offend('EXPLORE study row click','row '+r.key+' opened sub '+L.sub+' selection '+L.sel+' heading '+L.head);});

        // ================= 3. LEADERBOARD, every family opened =================
        var LEADP={c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'};
        calls.push(doRender(LEADP,wc+"window._c2Open=new Set("+JSON.stringify(FAMS.concat(['BOOKS']))+");"));chk('lead');
        var card=d.querySelector('.c2-card'),blockFam=null,leadRows=[];
        [].forEach.call(card?card.children:[],function(el){
          if(el.hasAttribute('data-c2fam')){blockFam=decodeURIComponent(el.getAttribute('data-c2fam'));return;}
          if(!el.hasAttribute('data-c2run'))return;
          var id=el.getAttribute('data-c2run'),nm=el.querySelector('.c2-nm'),t=dfxN(nm?nm.textContent:'');
          leadRows.push({el:el,id:id,block:blockFam,nm:t,all:dfxN(el.textContent)});});
        leadRows.forEach(function(r){hit('leaderboard');
          if(famOf(r.id)!==r.block)offend('LEADERBOARD','run row #'+r.id+' sits in the '+r.block+' block but opens a '+famOf(r.id)+' run');
          if(r.nm.indexOf('#'+r.id+' ')!==0)offend('LEADERBOARD','run row opening '+r.id+' prints "'+r.nm.slice(0,30)+'"');
          if(famOf(r.id)!=='BOOKS'&&r.all.indexOf(ALIAS[r.id])<0)offend('LEADERBOARD','run row opening '+r.id+' prints no '+ALIAS[r.id]);});
        // TOP RUNS rows (NEWEST lists every run): the id and strategy printed are the run's own
        calls.push(doRender(Object.assign({},LEADP,{c2Top:'recent'}),wc));chk('lead-top');
        var topRows=[].slice.call(d.querySelectorAll('.c2-row.sub[data-c2run]')).map(function(el){var nm=el.querySelector('.c2-nm');return {id:el.getAttribute('data-c2run'),nm:dfxN(nm?nm.textContent:'')};});
        topRows.forEach(function(r){hit('top-runs');if(r.nm.indexOf('#'+r.id+' AV1 '+(STRAT[r.id]||'?'))!==0)offend('TOP RUNS','row opening '+r.id+' prints "'+r.nm.slice(0,40)+'"');});
        // a click per family block
        var leadClicks=[];
        ['326','37','234','304'].forEach(function(id){
          calls.push(doRender(LEADP,wc+"window._c2Open=new Set("+JSON.stringify(FAMS)+");"));chk('lead-restore');
          var el=d.querySelector('[data-c2run="'+id+'"]');
          if(!el){leadClicks.push({id:id,found:false});return;}
          var L=landed(el,'lead-click');L.id=id;L.found=true;leadClicks.push(L);hit('leaderboard-click');
          if(!landsOn(L,id))offend('LEADERBOARD click','run row '+id+' opened sub '+L.sub+' selection '+L.sel+' heading '+L.head);});

        // ================= 4. RUNBOARD: COMPARE > RUNBOARD and the older tab =================
        function boardRead(){
          var hs=[].slice.call(d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]')).map(function(th){var g=th.querySelector('[data-rbopen]');
            return {id:th.getAttribute('data-rbc'),glyph:g?g.getAttribute('data-rbopen'):null,t:dfxN(th.textContent)};});
          var ks=[].slice.call(d.querySelectorAll('.cmpovl-key [data-ovltog]')).map(function(r){var g=r.querySelector('[data-rbopen]');
            return {id:r.getAttribute('data-ovltog'),glyph:g?g.getAttribute('data-rbopen'):null,t:dfxN(r.textContent)};});
          return {hs:hs,ks:ks};}
        function boardJudge(surf,B){
          B.hs.forEach(function(h){hit(surf+' header');
            if(h.glyph!==h.id)offend(surf,'header of run '+h.id+' carries a link to '+h.glyph);
            if(h.t.indexOf('#'+h.id)<0)offend(surf,'header of run '+h.id+' prints "'+h.t.slice(0,30)+'"');
            if(famOf(h.id)!=='BOOKS'&&!endsWith(h.t,ALIAS[h.id]))offend(surf,'header linking run '+h.id+' prints "'+h.t.slice(-14)+'", not '+ALIAS[h.id]);});
          B.ks.forEach(function(k){hit(surf+' key');
            if(k.glyph!==k.id)offend(surf,'key row of run '+k.id+' carries a link to '+k.glyph);
            if(k.t.indexOf('#'+k.id)<0)offend(surf,'key row of run '+k.id+' prints "'+k.t.slice(0,30)+'"');
            if(famOf(k.id)!=='BOOKS'&&k.t.indexOf(famOf(k.id))<0)offend(surf,'key row linking run '+k.id+' prints "'+k.t.slice(0,50)+'", not a '+famOf(k.id)+' run');});}
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',cmpIds:IDS,rbAdd:IDS},wc));chk('board-cmp2');
        var BC=boardRead();boardJudge('COMPARE > RUNBOARD',BC);
        var bcGlyph=function(id){var th=d.querySelector('#rb-mtx-box table thead th[data-rbc="'+id+'"]');return th?th.querySelector('[data-rbopen]'):null;};
        var boardClicks=[];
        ['326','37'].forEach(function(id){
          calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',cmpIds:IDS,rbAdd:IDS},wc));chk('board-restore');
          var g=bcGlyph(id);if(!g){boardClicks.push({id:id,found:false});return;}
          var L=landed(g,'board-click');L.id=id;L.found=true;boardClicks.push(L);hit('runboard-click');
          if(!landsOn(L,id))offend('RUNBOARD click','header link of run '+id+' opened sub '+L.sub+' selection '+L.sel+' heading '+L.head);});
        calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',cmpIds:IDS,rbAdd:IDS,rbSide:'best'},wc,'cmp'));chk('board-tab');
        var BT=boardRead();boardJudge('older RUNBOARD tab',BT);
        var tabRank=[].slice.call(d.querySelectorAll('[data-rank-run]')).map(function(el){return {id:el.getAttribute('data-rank-run'),t:dfxN(el.textContent),tag:el.tagName};});
        tabRank.forEach(function(r){hit('tab rank rows');
          if(r.t.indexOf('#'+r.id)<0)offend('older RUNBOARD tab','row opening '+r.id+' prints "'+r.t.slice(0,50)+'"');
          if(famOf(r.id)!=='BOOKS'&&r.tag!=='TR'&&r.t.indexOf(STRAT[r.id])<0)offend('older RUNBOARD tab','TOP 10 row opening '+r.id+' prints "'+r.t.slice(0,60)+'", not '+STRAT[r.id]);});
        var deadTop=[].slice.call(d.querySelectorAll('[data-rank-run]')).filter(function(el){return el.tagName!=='TR'&&!el.onclick;}).length;
        var tabClick=null;
        (function(){var g=d.querySelector('#rb-mtx-box table thead th[data-rbc="326"] [data-rbopen]');
          if(g){tabClick=landed(g,'tab-click');tabClick.id='326';hit('runboard-click');if(!landsOn(tabClick,'326'))offend('older RUNBOARD tab click','header link of run 326 opened sub '+tabClick.sub+' selection '+tabClick.sel+' heading '+tabClick.head);}})();
        var bookClick=null;
        (function(){calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',cmpIds:IDS,rbAdd:IDS},wc,'cmp'));chk('board-tab-books');
          var tr=d.querySelector('tr[data-rank-run="463"]');
          if(tr){bookClick=landed(tr,'books-click');bookClick.id='463';hit('books-click');
            if(!(bookClick.sub==='runs'&&bookClick.sel==='463'&&bookClick.head==='463'))offend('BOOKS row click','opened sub '+bookClick.sub+' selection '+bookClick.sel+' heading '+bookClick.head);}})();

        // ================= 4a. COMPARE legends: the chips that name a picked / champion run =================
        function legendRead(){return [].slice.call(d.querySelectorAll('.c2-lg [data-c2run]')).map(function(el){return {el:el,id:el.getAttribute('data-c2run'),t:dfxN(el.textContent)};});}
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'lb',cmpIds:['326','424','37','330']},wc));chk('ovl');
        var LG1=legendRead();
        calls.push(doRender({c2Screen:'cmp',c2View:'fam',c2Stage:'lb'},wc));chk('fam');
        var LG2=legendRead();
        LG1.concat(LG2).forEach(function(r){hit('compare legend');
          if(r.t.indexOf('#'+r.id+' AV1 '+(LEG[r.id]||'?'))!==0)offend('COMPARE legend','chip opening run '+r.id+' prints "'+r.t.slice(0,40)+'"');});
        var lgClick=null;
        calls.push(doRender({c2Screen:'cmp',c2View:'ovl',c2Src:'pick',c2Stage:'lb',cmpIds:['326','424','37','330']},wc));chk('ovl-again');
        (function(){var el=d.querySelector('.c2-lg [data-c2run="326"]');
          if(el){lgClick=landed(el,'legend-click');lgClick.id='326';hit('compare legend click');if(!landsOn(lgClick,'326'))offend('COMPARE legend click','chip of run 326 opened sub '+lgClick.sub+' selection '+lgClick.sel+' heading '+lgClick.head);}})();

        // ================= 4b. the WATCH research plane: the engine dots =================
        var WROWS=DOCS.filter(function(r){return r!==BK;}).map(function(r){return {id:+r.id,family:r.famKey,lane:'X',verdict:'CANDIDATE'};});
        var RESR=[{id:'R7.01',kind:'research',name:'ZN7RES',family:'BOOK',lane:'FRONTIER',verdict:'REFERENCE',wf:{roc30:93.8,dd_usd:44849,dd_pct:44.85,roc_pct:140.2}}];
        var wOk="window._rbWatch={state:'ok',runs:"+JSON.stringify(WROWS)+",research:"+JSON.stringify(RESR)+",at:Date.now()};";
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',rbFam:'__WATCH__'},wc+wOk));chk('watch');
        var dots=[].slice.call(d.querySelectorAll('circle[data-rbres-eng]')).map(function(c){var tt=c.querySelector('title');return {id:c.getAttribute('data-rbres-eng'),glyph:c.getAttribute('data-rbopen'),fill:c.getAttribute('fill'),t:dfxN(tt?tt.textContent:'')};});
        dots.forEach(function(x){hit('watch plane');if(x.glyph!==x.id)offend('WATCH plane','dot of run '+x.id+' carries a link to '+x.glyph);
          if(x.t.indexOf('#'+x.id+' ')!==0)offend('WATCH plane','dot of run '+x.id+' says "'+x.t.slice(0,40)+'"');});

        // ================= 5. Past Runs: list rows, the 1-of-1 pointer, clicks =================
        calls.push(doRender({},wc+"augurRunSel='330';",'runs'));chk('runs');
        var pr=[].slice.call(d.querySelectorAll('tr[data-run]')).map(function(tr){return {tr:tr,id:tr.getAttribute('data-run'),idc:dfxN(tr.cells[1].textContent)};});
        pr.forEach(function(r){hit('past runs');
          var want=r.id+' AV1'+(ALIAS[r.id]||'');
          if(r.idc!==want)offend('Past Runs','row linking run '+r.id+' prints "'+r.idc+'", wanted "'+want+'"');});
        var sibList=[].slice.call(d.querySelectorAll('[data-sibrun]')).map(function(s){var tr=s.closest('tr[data-run]');return {sib:s.getAttribute('data-sibrun'),host:tr?tr.getAttribute('data-run'):null,t:dfxN(s.textContent),el:s};});
        sibList.forEach(function(s){hit('1-of-1 pointer');
          if(s.host==null||famOf(s.sib)!==famOf(s.host))offend('1-OF-1 pointer','the row of run '+s.host+' ('+famOf(s.host)+') points at run '+s.sib+' ('+famOf(s.sib)+')');
          if(s.t.indexOf('#'+s.sib)<0)offend('1-OF-1 pointer','pointer to run '+s.sib+' prints "'+s.t+'"');});
        var sibClick=null;
        if(sibList.length){sibClick=landed(sibList[0].el,'sib-click');sibClick.sib=sibList[0].sib;hit('1-of-1 click');
          if(!landsOn(sibClick,sibList[0].sib))offend('1-OF-1 click','opened sub '+sibClick.sub+' selection '+sibClick.sel+' heading '+sibClick.head);}
        // the same pointer inside the report of the one-config run (LANDSCAPE chip)
        calls.push(doRender({},wc+"augurRunSel='326';",'runs'));chk('report-326');
        var landChips=[].slice.call(d.querySelectorAll('#res-detail [data-sibrun]')).map(function(s){return {sib:s.getAttribute('data-sibrun'),t:dfxN(s.textContent)};});
        landChips.forEach(function(s){hit('landscape chip');if(famOf(s.sib)!=='ENGU-Q')offend('LANDSCAPE chip','the report of ENGU-Q run 326 points at run '+s.sib+' ('+famOf(s.sib)+')');
          if(s.t.indexOf('#'+s.sib)<0)offend('LANDSCAPE chip','pointer to run '+s.sib+' prints "'+s.t+'"');});
        var prClicks=[];
        ['326','37','424'].forEach(function(id){
          calls.push(doRender({},wc+"augurRunSel='330';",'runs'));chk('runs-restore');
          var tr=d.querySelector('tr[data-run="'+id+'"]');if(!tr){prClicks.push({id:id,found:false});return;}
          var L=landed(tr,'runs-click');L.id=id;L.found=true;prClicks.push(L);hit('past runs click');
          if(!landsOn(L,id))offend('Past Runs click','row '+id+' opened sub '+L.sub+' selection '+L.sel+' heading '+L.head+' ('+L.headFam+')');});

        // ================= 6. Past Runs keeps the run you opened (owner #47, 2026-10-09) =================
        //    The links were right (a #326 TILT row opens REPORT 326), but Past Runs kept a saved family filter (DIP) and #326 is older than the loaded
        //    runs, so the screen showed a list of DIP runs with no row for the run it had opened. The opened run is pinned as the first row with an OPENED
        //    mark and a one-line note; the filter is only cleared by show all, and then only the filters that hide the run. #326 is held OUT of the loaded
        //    runs the way a real old run is: it reaches EXPLORE through the MANAGER watch list, and reaches Past Runs as a stub until its document is fetched.
        var fr7=document.getElementById('f');
        var wcOld=dfxWin(DOCS,"var __e=runHistory.filter(function(x){return String(x.id)==='326';})[0];runHistory=runHistory.filter(function(x){return String(x.id)!=='326';});"
          +"delete window._runFull['326'];window._runFullOrder=window._runFullOrder.filter(function(x){return x!=='326';});window.__n7E=__e;"
          +"window._runCfg['326']=__e;window._rbWatchRuns=[__e];window._rbWatchRunsState='ok';window._rbWatchRunsWant=['326'];"
          +"window._rbWatch={state:'ok',runs:[{id:326,family:'ENGU-Q',lane:'X',verdict:'CANDIDATE'}],research:[],at:Date.now()};");
        var HYDRATED="window._runFull['326']=window.__n7E;";
        function prefsNow(){try{return JSON.parse(w.eval("localStorage.getItem('augurPrefs')")||'{}');}catch(e){return {};}}
        function pastRows(){return [].slice.call(d.querySelectorAll('#res-listscroll tbody tr[data-run]')).map(function(tr){
          return {id:tr.getAttribute('data-run'),pin:tr.hasAttribute('data-rfpin'),hi:(tr.getAttribute('style')||'').indexOf('background:var(--bg1)')>=0,opened:!!tr.querySelector('[data-rfopened]'),t:dfxN(tr.textContent)};});}
        function noteTxt(){var n=d.querySelector('[data-rfpinnote]');return n?dfxN(n.textContent):null;}
        function hiCount(rows){return rows.filter(function(r){return r.hi;}).length;}
        function otherFams(rows){var o={};rows.forEach(function(r){if(!r.pin&&famOf(r.id))o[famOf(r.id)]=1;});return Object.keys(o);}
        function has(t,sub){return t!=null&&t.indexOf(sub)>=0;}
        var PA={rfFam:'DIP',rfTf:'5m'};
        // (a) saved family filter DIP, #326 not in the loaded runs: click the #326 TILT row in EXPLORE
        calls.push(doRender(Object.assign({},CFGP,{resCfgRun:['326']},PA),wcOld));chk('pin-explore');
        var pTilt=exRows().filter(function(r){return r.nm.indexOf('#326 TILT ')===0;})[0]||null;
        var PS={found:!!pTilt};
        if(pTilt){pTilt.tr.click();chk('pin-click');
          var rs1=pastRows(),det1=d.getElementById('res-detail');
          PS.state=st();PS.rows=rs1.length;PS.first=rs1[0]||null;PS.hi=hiCount(rs1);PS.others=rs1.slice(1).map(function(r){return famOf(r.id);});PS.note=noteTxt();
          PS.loading=!!det1&&dfxN(det1.textContent).indexOf('LOADING RUN #326')>=0;PS.showAll=!!d.querySelector('[data-rfshowall]');}
        // the document arrives (the fetch _hydrateRun makes on the account): the same screen again, now with the family known
        w.eval(HYDRATED+"renderApp();");chk('pin-hydrate');
        var rs2=pastRows(),HD1=reportHead(),PH={rows:rs2.length,first:rs2[0]||null,hi:hiCount(rs2),others:rs2.slice(1).map(function(r){return famOf(r.id);}),note:noteTxt(),
          head:HD1,prefs:prefsNow(),state:st(),mark:(rs2[0]&&rs2[0].t.indexOf('OPENED')>=0)};
        // (b) show all: clears the family filter only (the timeframe filter does not hide #326, so it stays), the list then holds more than one family
        var PB={};
        (function(){var sa=d.querySelector('[data-rfshowall]');PB.had=!!sa;PB.keys=sa?sa.getAttribute('data-rfshowall'):null;
          if(sa){sa.click();chk('pin-showall');var rs3=pastRows();PB.prefs=prefsNow();PB.fams=otherFams(rs3);PB.first=rs3[0]||null;PB.hi=hiCount(rs3);PB.note=noteTxt();PB.showAll=!!d.querySelector('[data-rfshowall]');}})();
        // (c) #326 IN the loaded runs, no filter: no pin, no note, the normal highlight
        calls.push(doRender({},wc+"augurRunSel='326';",'runs'));chk('pin-c');
        var rs4=pastRows(),PC={rows:rs4.length,pins:d.querySelectorAll('[data-rfpin]').length,opened:d.querySelectorAll('[data-rfopened]').length,note:noteTxt(),
          hi:hiCount(rs4),hiId:(rs4.filter(function(r){return r.hi;})[0]||{}).id,has326:rs4.some(function(r){return r.id==='326';})};
        // (e) #326 IN the loaded runs but the DIP filter hides it: pinned, and the note does not say older
        calls.push(doRender({rfFam:'DIP'},wc+"augurRunSel='326';",'runs'));chk('pin-e');
        var rs5=pastRows(),PE={first:rs5[0]||null,hi:hiCount(rs5),note:noteTxt(),others:rs5.slice(1).map(function(r){return famOf(r.id);}),keys:(d.querySelector('[data-rfshowall]')||{getAttribute:function(){return null;}}).getAttribute('data-rfshowall')};
        (function(){var sa=d.querySelector('[data-rfshowall]');
          if(sa){sa.click();chk('pin-e-showall');var rs6=pastRows();PE.prefs=prefsNow();PE.pins=d.querySelectorAll('[data-rfpin]').length;PE.note2=noteTxt();PE.hi2=hiCount(rs6);PE.hiId2=(rs6.filter(function(r){return r.hi;})[0]||{}).id;PE.fams=otherFams(rs6);}})();
        // group view: the pin sits above the groups
        calls.push(doRender(Object.assign({resGroup:true},PA),wcOld+HYDRATED+"augurRunSel='326';",'runs'));chk('pin-group');
        var gPin=d.querySelector('[data-rfpin]'),gGrp=d.querySelector('[data-grp]');
        var PG={pin:!!gPin,grp:!!gGrp,above:!!(gPin&&gGrp&&(gPin.compareDocumentPosition(gGrp)&4)),opened:!!(gPin&&gPin.querySelector('[data-rfopened]')),note:noteTxt(),
          pinId:gPin?gPin.getAttribute('data-run'):null};
        // 390 px: the note and the pinned row cause no sideways page scroll (the same screen with no pin is measured beside it)
        function m390(){var de=d.documentElement,n=d.querySelector('[data-rfpinnote]'),nr=n?n.getBoundingClientRect():null,pr=d.querySelector('[data-rfpin]'),
            sc=d.getElementById('res-listscroll'),sr=sc?sc.getBoundingClientRect():null,prr=pr?pr.getBoundingClientRect():null,sa=d.querySelector('[data-rfshowall]'),sar=sa?sa.getBoundingClientRect():null;
          return {vw:w.innerWidth,pageSW:de.scrollWidth,pageW:de.clientWidth,noteL:nr?Math.round(nr.left):null,noteR:nr?Math.round(nr.right):null,noteH:nr?Math.round(nr.height):null,
            showR:sar?Math.round(sar.right):null,pinTop:(prr&&sr)?Math.round(prr.top-sr.top):null,pinIn:(prr&&sr)?(prr.top>=sr.top-1&&prr.bottom<=sr.bottom+1):null};}
        var M={};
        fr7.style.width='390px';void fr7.offsetWidth;
        calls.push(doRender({rfFam:'DIP',rfTf:'5m'},wcOld+HYDRATED+"augurRunSel='326';",'runs'));chk('pin-390');M.flat=m390();
        calls.push(doRender({resGroup:true,rfFam:'DIP',rfTf:'5m'},wcOld+HYDRATED+"augurRunSel='326';",'runs'));chk('pin-390-group');M.group=m390();
        calls.push(doRender({resView:'stack',rfFam:'DIP',rfTf:'5m'},wcOld+HYDRATED+"augurRunSel='326';",'runs'));chk('pin-390-stack');M.stack=m390();
        calls.push(doRender({},wc+"augurRunSel='330';",'runs'));chk('pin-390-base');M.base=m390();
        calls.push(doRender({resView:'stack'},wc+"augurRunSel='330';",'runs'));chk('pin-390-base-stack');M.baseStack=m390();
        fr7.style.width='1400px';fr7.style.height='900px';void fr7.offsetWidth;

        // ================= 7. the dead [data-rank-run] clicks: TOP 10 rows and the paper pointers open their run =================
        calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',cmpIds:IDS,rbAdd:IDS,rbSide:'best'},wc,'cmp'));chk('top10');
        var t10n=d.querySelectorAll('div[data-rank-run]').length,t10dead=[].slice.call(d.querySelectorAll('[data-rank-run]')).filter(function(el){return !el.onclick;}).length;
        var t10nest=d.querySelectorAll('[data-rank-run] [data-rank-run]').length,t10Clicks=[];
        [0,t10n-1].forEach(function(k){
          calls.push(doRender({cmpMode:'board',rbSample:'lb',rbRank:'mar',cmpIds:IDS,rbAdd:IDS,rbSide:'best'},wc,'cmp'));chk('top10-restore');
          var el=d.querySelectorAll('div[data-rank-run]')[k];if(!el){t10Clicks.push({found:false});return;}
          var id=el.getAttribute('data-rank-run'),L=landed(el,'top10-click');L.id=id;L.found=true;t10Clicks.push(L);hit('top10 click');
          if(!landsOn(L,id))offend('TOP 10 click','row of run '+id+' opened sub '+L.sub+' selection '+L.sel+' heading '+L.head);});
        calls.push(doRender({c2Screen:'explore',resLvl:'all',c2Tbl:true,resCols:'all'},wc));chk('pointers');
        var ptrEls=[].slice.call(d.querySelectorAll('span[data-rank-run]')),ptrIds=ptrEls.map(function(e){return e.getAttribute('data-rank-run');});
        // WHERE THE NOTES SIT CHANGED ON 11-07, so this reads both homes. ONE FLAT TABLE became the
        //   default for every strategy pick, and the study folds it replaces are where each study's
        //   notes - and the paper pointers printed under them - used to live. They are now printed
        //   under the pooled table, each named by its study, in [data-restnotes]; in BY STUDY they
        //   are still inside [data-rebody]. Either is correct; being inside a ROW never is.
        var ptrHost=ptrEls.length?{body:(function(){var h=ptrEls[0].closest('[data-rebody]')||ptrEls[0].closest('[data-restnotes]');
            return h?(h.getAttribute('data-rebody')||h.getAttribute('data-restnotes')):null;})(),
          inRow:ptrEls.some(function(e){return !!e.closest('tr');})}:null;
        var ptrDead=[].slice.call(d.querySelectorAll('[data-rank-run]')).filter(function(el){return !el.onclick;}).length,ptrNest=d.querySelectorAll('[data-rank-run] [data-rank-run]').length,ptrClicks=[];
        [0,ptrEls.length-1].forEach(function(k){
          calls.push(doRender({c2Screen:'explore',resLvl:'all',c2Tbl:true,resCols:'all'},wc));chk('pointers-restore');
          var el=d.querySelectorAll('span[data-rank-run]')[k];if(!el){ptrClicks.push({found:false});return;}
          var id=el.getAttribute('data-rank-run');el.click();chk('pointer-click');var L={found:true,id:id,sub:w.eval('augurSub'),sel:String(w.eval('augurRunSel'))};ptrClicks.push(L);hit('pointer click');
          if(!(L.sub==='runs'&&L.sel===id))offend('paper pointer click','pointer to run '+id+' opened sub '+L.sub+' selection '+L.sel);});

        // leave nothing behind for the cases after it
        w.eval("augurRunSel="+JSON.stringify(AU0==null?null:AU0)+";window._rbBack=null;window._runCfg={};window._runFull={};window._runFullOrder=[];window._c2Open=new Set();window._rbWatch={state:'idle',runs:[],at:0};");
        function allIn(a,fn){return a.length>0&&a.every(fn);}
        var K1=rowsOf(R1,'326'),K2=rowsOf(R1,'424');
        dfxCase('n7_links_family',calls,{
          'renders OK on every surface':calls.every(function(c){return c==='OK';}),
          'no console errors on any render or click':errAcc.length===0,
          'EXPLORE: both runs drew all the configuration rows their gate_validate implies':K1.length>=implied(E)&&K2.length>=implied(D)&&K1.length+K2.length===R1.length,
          'EXPLORE: each run has a RAW, GATE, TILT, HYBRID, HYBRID recycle, HYBRID lower-DD and KEEL row':kinds(R1,'326')&&kinds(R1,'424'),
          'EXPLORE: every row links the run its own name prints, and its RUN column prints the same':allIn(R1,function(r){return lead(r.nm)===r.rid&&lead(r.run)===r.rid;}),
          'EXPLORE: every row links a run of the family its own tag names (no ENGU-Q row links a DIP run)':allIn(R1,function(r){return r.fam!=null&&famOf(r.rid)===r.fam;}),
          'EXPLORE: in ONE TABLE the RUN column alone names the run of each row, no chip repeats it':allIn(R2,function(r){return lead(r.run)===r.rid&&r.chip==null;}),
          'EXPLORE: clicking a TILT / HYBRID / KEEL / GATE row opens its base run: the report heading names it, never #424, #37 or its family sequence':clickRes.length===clickWant.length&&allIn(clickRes,function(L){return L.found&&landsOn(L,L.want);}),
          'EXPLORE at level ALL: every registry write-up and run row prints in its RUN column the run it links; a row citing a fixture run names its family; a click opens it':stRows.length>=100&&allIn(stRows,function(r){return lead(r.run)===r.rid&&(famOf(r.rid)==null||r.nm.indexOf(famOf(r.rid)==='BOOKS'?'BOOK':famOf(r.rid))>=0)&&(r.key.indexOf('runs:')!==0||r.nm.indexOf('#'+r.rid+' ')===0);})&&!!stRun&&stClicks.length===1&&allIn(stClicks,function(L){return landsOn(L,L.id);}),
          'EXPLORE: the run pills each name the run they tick (label, id and hover agree)':pills.length>=6&&allIn(pills,function(p){return lead(p.t)===p.id&&p.tip.indexOf('run #'+p.id+' AV1 '+MID+' '+STRAT[p.id]+' '+MID+' ')===0;}),
          'EXPLORE: with the rail on ENGU-Q and only a DIP run ticked, every row is an ENGU-Q run (and the other way round)':swRes.length===2&&allIn(swRes,function(x){return x.n>0&&x.runs.length>=1&&x.runs.every(function(id){return famOf(id)===x.fam;});}),
          'LEADERBOARD: every run row opens a run of the family block it sits in, and prints that run':leadRows.length>=7&&allIn(leadRows,function(r){return famOf(r.id)===r.block&&r.nm.indexOf('#'+r.id+' ')===0;}),
          'LEADERBOARD: TOP RUNS rows print the id and strategy of the run they open':topRows.length>=7&&allIn(topRows,function(r){return r.nm.indexOf('#'+r.id+' AV1 '+STRAT[r.id])===0;}),
          'LEADERBOARD: a click on a run row in each family opens that run':leadClicks.length===4&&allIn(leadClicks,function(L){return L.found&&landsOn(L,L.id);}),
          'COMPARE legends (OVERLAY and BY STRATEGY): every chip prints the run it opens, and a click on one opens it':LG1.length>=4&&LG2.length>=4&&allIn(LG1.concat(LG2),function(r){return r.t.indexOf('#'+r.id+' AV1 '+(LEG[r.id]||'?'))===0;})&&!!lgClick&&landsOn(lgClick,'326'),
          'COMPARE > RUNBOARD: every header and chart-key link opens the run printed beside it, of the family printed':BC.hs.length>=6&&BC.ks.length>=4&&allIn(BC.hs,function(h){return h.glyph===h.id&&h.t.indexOf('#'+h.id)>=0&&(famOf(h.id)==='BOOKS'||endsWith(h.t,ALIAS[h.id]));})&&allIn(BC.ks,function(k){return k.glyph===k.id&&k.t.indexOf('#'+k.id)>=0&&(famOf(k.id)==='BOOKS'||k.t.indexOf(famOf(k.id))>=0);}),
          'COMPARE > RUNBOARD: clicking the header link of #326 and of #37 opens that run':boardClicks.length===2&&allIn(boardClicks,function(L){return L.found&&landsOn(L,L.id);}),
          'older RUNBOARD tab: every header and chart-key link opens the run printed beside it, of the family printed':BT.hs.length>=6&&BT.ks.length>=4&&allIn(BT.hs,function(h){return h.glyph===h.id&&h.t.indexOf('#'+h.id)>=0&&(famOf(h.id)==='BOOKS'||endsWith(h.t,ALIAS[h.id]));})&&allIn(BT.ks,function(k){return k.glyph===k.id&&k.t.indexOf('#'+k.id)>=0&&(famOf(k.id)==='BOOKS'||k.t.indexOf(famOf(k.id))>=0);}),
          'older RUNBOARD tab: the BOOKS row and the TOP 10 rows print the run they open; a click on the header link of #326 and on the BOOKS row opens it':tabRank.length>=2&&allIn(tabRank,function(r){return r.t.indexOf('#'+r.id)>=0;})&&!!tabClick&&landsOn(tabClick,'326')&&!!bookClick&&bookClick.sub==='runs'&&bookClick.sel==='463'&&bookClick.head==='463',
          'WATCH research plane: every engine dot opens the run it is plotted for, and its hover names that run':dots.length>=3&&allIn(dots,function(x){return x.glyph===x.id&&x.t.indexOf('#'+x.id+' ')===0;}),
          'Past Runs: every list row prints the id and family alias of the run it opens':pr.length===7&&allIn(pr,function(r){return r.idc===r.id+' AV1'+(ALIAS[r.id]||'');}),
          'Past Runs: the 1-OF-1 pointer on the ENGU-Q one-config run points at the ENGU-Q sweep (#330), never a DIP run, and a click opens it':sibList.length===1&&sibList[0].host==='326'&&sibList[0].sib==='330'&&!!sibClick&&landsOn(sibClick,'330'),
          'Past Runs: a LANDSCAPE chip in the report of #326, where the layout draws one, points at the same ENGU-Q sweep':allIn(landChips.concat([{sib:'330'}]),function(s){return s.sib==='330';}),
          'Past Runs: clicking the list rows of #326, #37 and #424 opens those runs':prClicks.length===3&&allIn(prClicks,function(L){return L.found&&landsOn(L,L.id);}),
          'PAST RUNS PIN, stub (saved DIP filter, #326 older than the loaded runs, row clicked in EXPLORE): the first list row is run 326, loading, marked OPENED, the only highlighted row, the rest DIP; the note says older than the runs loaded and names DIP but not the family':PS.found&&PS.state.sub==='runs'&&PS.state.sel==='326'&&PS.loading&&!!PS.first&&PS.first.id==='326'&&PS.first.pin&&PS.first.opened&&PS.first.hi&&PS.hi===1&&PS.others.length>=2&&PS.others.every(function(f){return f==='DIP';})&&has(PS.note,'Run #326 is open.')&&has(PS.note,'DIP')&&has(PS.note,'older than the runs loaded')&&!has(PS.note,'ENGU-Q')&&PS.showAll,
          'PAST RUNS PIN, hydrated: the first row is run 326 with OPENED, the only highlighted row, every other row DIP; the note names ENGU-Q-37, DIP, older than the runs loaded and the pin; the report heading names 326; the saved filters are untouched':!!PH.first&&PH.first.id==='326'&&PH.first.pin&&PH.first.opened&&PH.first.hi&&PH.hi===1&&PH.others.length>=2&&PH.others.every(function(f){return f==='DIP';})&&has(PH.note,'Run #326 AV1 '+MID+' ENGU-Q-37 is open.')&&has(PH.note,'filtered to DIP')&&has(PH.note,'older than the runs loaded')&&has(PH.note,'pinned at the top')&&!!PH.head&&PH.head.id==='326'&&PH.head.fam==='ENGU-Q'&&PH.prefs.rfFam==='DIP'&&PH.prefs.rfTf==='5m',
          'PAST RUNS PIN, show all: clears only the family filter (the timeframe filter that hides nothing stays), the list holds more than one family, the run stays pinned (still older than the loaded runs) and the note no longer names DIP':PB.had&&PB.keys==='rfFam'&&PB.prefs.rfFam===''&&PB.prefs.rfTf==='5m'&&PB.fams.length>=2&&!!PB.first&&PB.first.id==='326'&&PB.first.opened&&PB.hi===1&&has(PB.note,'older than the runs loaded')&&!has(PB.note,'DIP')&&!PB.showAll,
          'PAST RUNS PIN, run in the loaded list and no filter: no pin, no note, no OPENED mark, and the normal highlight on that one row':PC.has326&&PC.pins===0&&PC.opened===0&&PC.note===null&&PC.hi===1&&PC.hiId==='326',
          'PAST RUNS PIN, run in the loaded list but hidden by the DIP filter: pinned first with OPENED and a note that names DIP and does not say older; show all brings it into the list, unpinned, with more than one family':!!PE.first&&PE.first.id==='326'&&PE.first.pin&&PE.first.opened&&PE.hi===1&&PE.others.every(function(f){return f==='DIP';})&&has(PE.note,'filtered to DIP')&&!has(PE.note,'older')&&PE.keys==='rfFam'&&PE.prefs.rfFam===''&&PE.pins===0&&PE.note2===null&&PE.hi2===1&&PE.hiId2==='326'&&PE.fams.length>=2,
          'PAST RUNS PIN, group view: the pinned run sits above the groups with OPENED, and the note is there':PG.pin&&PG.grp&&PG.above&&PG.opened&&PG.pinId==='326'&&has(PG.note,'filtered to DIP'),
          'PAST RUNS PIN at 390 px (flat, grouped and stacked): the note and the pinned row add no sideways page scroll (each layout is measured against the same screen with no pin), the note stays inside the screen and the show all control is reachable; the pinned row is the first one in the list box':M.flat.vw===390&&M.flat.pageSW<=M.base.pageSW&&M.group.pageSW<=M.base.pageSW&&M.stack.pageSW<=M.baseStack.pageSW&&[M.flat,M.group,M.stack].every(function(m){return m.noteL!=null&&m.noteL>=0&&m.noteR<=m.vw+1&&m.showR!=null&&m.showR<=m.vw+1;})&&M.flat.pinIn===true&&M.flat.pinTop<=60&&M.stack.pinIn===true,
          'TOP 10 rows (older RUNBOARD tab): none is a dead click, and a click on the first and on the last opens the run it names':t10n>=2&&t10dead===0&&t10Clicks.length===2&&allIn(t10Clicks,function(L){return L.found&&landsOn(L,L.id);}),
          'EXPLORE paper pointers: they sit under the paperlegs study notes - under the pooled table on the flat default, inside the fold in BY STUDY - never inside a row, none is a dead click, and a click on the first and on the last opens the run it names':ptrEls.length>=2&&!!ptrHost&&ptrHost.body==='paperlegs'&&!ptrHost.inRow&&ptrDead===0&&ptrClicks.length===2&&allIn(ptrClicks,function(L){return L.found&&L.sub==='runs'&&L.sel===L.id;}),
          'no [data-rank-run] sits inside another (so the innermost-wins stopPropagation has no nested pair to decide here)':t10nest===0&&ptrNest===0,
          'SUMMARY: no link on any surface opens a run whose family differs from its row (offenders listed in the detail)':bad.length===0
        },{offenders:bad.slice(0,24),audited:seen,studyRows:stRows.length,deadTop10Rows:deadTop,pin:{stub:PS,hydrated:PH,showAll:PB,inList:PC,hiddenInList:PE,group:PG,m390:M},top10:{n:t10n,dead:t10dead,nest:t10nest,clicks:t10Clicks},pointers:{n:ptrEls.length,ids:ptrIds.slice(0,12),host:ptrHost,dead:ptrDead,nest:ptrNest,clicks:ptrClicks},deadPaperPointers:deadPtr,stClicks:stClicks,rows326:K1.length,rows424:K2.length,implied326:implied(E),implied424:implied(D),
           sample:R1.slice(0,2).concat(R1.slice(11,13)).map(function(r){return [r.rid,r.nm.slice(0,40),r.fam,r.run];}),
           clicks:{explore:clickRes,lead:leadClicks,board:boardClicks,tab:tabClick,book:bookClick,sib:sibClick,runs:prClicks},
           boardHdr:BC.hs.map(function(h){return h.id+':'+h.t.slice(-12);}),tabRank:tabRank.map(function(r){return r.id+':'+r.tag;}),
           dots:dots.map(function(x){return x.id+' '+x.t.slice(0,50);}),swRes:swRes,pills:pills.length,lg:[LG1.length,LG2.length],lgClick:lgClick,landChips:landChips,errAcc:errAcc.slice(0,3)});
      })();

      // -- n8 (owner ask 2026-10-08 via MANAGER #31 part b: "the roll defect must not recur"). ROLL CHECK on NEW runs. The PC runner saves a roll_stamp with every new run; the Past Runs list reads
      //    only ten small subfields of it (master_type, roll_source, calendar, warning, guard, registry, error, usd_roll_step, trades_crossing, legs_stamped), so every board run here carries
      //    ONLY those - the shape the list read really gives. The tag shows ONLY when the run does not follow the true roll table: a warning (B), a registry that says "unregistered tape" (C),
      //    an error stamp (F), a guard in report mode + roll dates not from the table + a pure roll step (H), a book with a pure roll step 512.5. A clean true-table stamp (A, and A2 on an adjusted
      //    master), no stamp at all (D, a run saved before the guard), a market with no contract rolls (E) and a book with a combined clean stamp draw nothing. A TAG and a report, never a void
      //    and never a sink: B is given the BEST figures and must stay column 1 with the crown and the green best mark, and the same board with every stamp removed has the same column order.
      //    The tag also rides the sideways board, the older RUNBOARD tab, the LEADERBOARD (family rows and opened run rows, singles and books), the BOOKS board and the WATCH cut-off note.
      //    Follow-up (coordinator review): NOT EVERY WARNING IS A SOURCE PROBLEM. The saved warning is the engine's own text; it is classified by substring. Warnings about the price SOURCE (no
      //    instrument, no roll table, a wrong label, a stale adjusted file, a level-reading file on an adjusted file, three registry mismatches, and a note the list does not know) wear the tag with
      //    their own plain sentence; METHOD-only warnings (opt-out, declared raw, failed its own test, saw no trades, level-dependent, dollars from a percentage file) wear NO tag. No hover carries
      //    the engine wording (ROLL_SIGNAL, roll_treatment, load_master_arrays, a file name).
      //    Every check reads the DRAWN page.
      __B(152)&&(function(){
        var N=function(k){return String(+FIX.id+k);};
        var CR=String.fromCharCode(55357,56401);   // the crown, U+1F451
        var AP=String.fromCharCode(8217);          // the apostrophe the hover prints
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function wcOf(docs){return dfxWin(docs,"window._rbWatchRuns=[];window._rbWatchRunsState='idle';window._rbWatchRunsWant=[];");}
        function watchOf(rows,research){return "window._rbWatch={state:'ok',runs:"+JSON.stringify(rows)+",research:"+JSON.stringify(research||[])+",at:Date.now()};";}
        function hdrIds(){return [].map.call(d.querySelectorAll('#rb-mtx-box table thead th[data-rbc]'),function(th){return th.getAttribute('data-rbc');});}
        function hdr(id){return d.querySelector('#rb-mtx-box table thead th[data-rbc="'+id+'"]');}
        function rowLabelled(lbl){var tr=null;
          [].forEach.call(d.querySelectorAll('#rb-mtx-box table tr'),function(t){if(tr)return;var c=t.children;if(!c.length)return;if(dfxN(c[0].textContent)===lbl)tr=t;});return tr;}
        function cell(lbl,id){var tr=rowLabelled(lbl);return tr?tr.querySelector('td[data-rbc="'+id+'"]'):null;}
        function greenIn(td){return !!(td&&td.querySelector('b[style*="color:var(--green)"]'));}
        function tipOf(e){return e?(e.getAttribute('title')||''):'';}
        function tagIn(id){var h=hdr(id);return h?h.querySelector('[data-rbstamp="'+id+'"]'):null;}
        function anyTags(root){return [].slice.call(d.querySelectorAll(root+' [data-rbstamp]')).map(function(e){return e.getAttribute('data-rbstamp');}).sort().join(',');}
        function famRow(strat){return [].filter.call(d.querySelectorAll('.c2-row[data-c2fam]'),function(r){return decodeURIComponent(r.getAttribute('data-c2fam'))===strat;})[0];}
        function lrow(id){return d.querySelector('[data-c2run="'+id+'"]');}
        function mk(id,strat,net,ddRaw){var o={};Object.keys(FIX).forEach(function(k){var j=JSON.stringify(FIX[k]);if(j!==undefined&&j.length<2000)o[k]=JSON.parse(j);});
          o.id=String(id);o.strategy=strat;o.starred=false;o.multiplier=20;delete o.famKey;delete o.famSeq;delete o.n_evaluated;delete o.equity;delete o.best_params;
          o.date_from='2010-01-01';o.date_to='2026-06-01';o.timestamp='2026-09-20 09:00';o.best_pnl_usd=net;
          o.validate={verdict:'PASS',total_trades:5000,total_win_rate:41,total_avg_win:150,total_avg_loss:-90,total_dd:ddRaw,total_sharpe:1.1,total_sortino:1.6,
            n_pass:5,n_gates:5,wfe:1,dsr:1,
            windows:{optimize:['2010-01-01','2018-01-01'],wf_split:'2018-01-01',lockbox:['2025-06-01','2026-06-01']},
            lockbox:{pnl:4000,trades:200,pf:1.5,win_rate:44,dd:400,sortino:2,pass:true}};
          return o;}
        function bkBlk(net,tr,wins,losses,wr,pf,dd){var gl=net/(pf-1),gw=pf*gl;
          return {total_pnl:net,num_trades:tr,wins:wins,losses:losses,win_rate:wr,profit_factor:pf,max_drawdown:dd,gross_win:gw,gross_loss:gl};}
        function bookRun(id,leg,netPre){var pre=bkBlk(netPre,9085,3000,6085,33.02,1.49,34000),lbk=bkBlk(289811,622,200,422,32.15,1.56,28066),whole=bkBlk(1685715,9707,3200,6507,32.97,1.50,36562);
          var r=mk(id,'BOOK: PROBE N8 '+id,pre.total_pnl,9000);r.multiplier=1;
          r.best_pf=pre.profit_factor;r.best_trades=pre.num_trades;r.best_dd_usd=pre.max_drawdown;r.best_win_rate=pre.win_rate;
          r.book={name:'BOOK: PROBE N8 '+id,legs:[{strategy:leg,weight:1}],whole:whole,pre_lockbox:pre,lockbox:lbk,lockbox_from:'2025-06-30',date_from:'2010-06-07',date_to:'2026-08-13'};
          r.validate={verdict:'PASS',lockbox:{pnl:lbk.total_pnl,pf:lbk.profit_factor,trades:lbk.num_trades,pass:true},book:true};
          return r;}
        // the ten subfields the list read asks for; a board run carries only these (what the projected read gives)
        var LITE=['master_type','roll_source','calendar','warning','guard','registry','error','usd_roll_step','trades_crossing','legs_stamped'];
        function lite(st){var o={};LITE.forEach(function(k){if(Object.prototype.hasOwnProperty.call(st,k))o[k]=st[k];});return o;}
        // a full clean true-table futures stamp as the runner writes it (the heavy fields are dropped by lite())
        function clean(extra){var st={master_type:'unadjusted',source:'db_noadj_rth',roll_source:'rolls_NQ.csv 3fa9c1d2e7b4',calendar:'difference-adjusted signals',switches_in_window:62,switches_estimated:3,
            trades_crossing:4,usd_crossing_trades:18250,usd_roll_step:0,usd_switch_sessions:4125.5,signal_method:'difference',method_source:'declared',method_tests:{trades:40,shift:1,scale:null},no_fill_bars:null,
            warning:null,label_check:{eligible:40,raw_like:39,adjusted_like:1,verdict:'agrees with the label'},registry:'master id 12 (NQ_5m_noadj.csv)',guard:'refuse',
            raw_vs_adjusted:{trades_raw:125,trades_adjusted:125,same:125,verdict:'identical'}};
          Object.keys(extra||{}).forEach(function(k){st[k]=extra[k];});return st;}

        // ---- the runs: B has the BEST figures ----
        var A=mk(N(698001),'ZN8CLEANA_1_0.py',300000,9000),A2=mk(N(698002),'ZN8ADJUSTEDA2_1_0.py',280000,9000),B=mk(N(698003),'ZN8WARNB_1_0.py',1000000,3000),
            C=mk(N(698004),'ZN8UNREGC_1_0.py',260000,9000),D=mk(N(698005),'ZN8NOSTAMPD_1_0.py',240000,9000),E=mk(N(698006),'ZN8NOROLLSE_1_0.py',220000,9000),
            F=mk(N(698007),'ZN8ERRORF_1_0.py',200000,9000),H=mk(N(698008),'ZN8WAIVEDH_1_0.py',180000,9000);
        A.roll_stamp=lite(clean());
        A2.roll_stamp=lite(clean({master_type:'adjusted',roll_source:'adjusted master built from rolls_NQ.csv (table now 3fa9c1d2e7b4)',calendar:'adjusted master'}));
        B.roll_stamp=lite(clean({warning:'level-reading file on an adjusted master'}));
        C.roll_stamp=lite(clean({registry:'unregistered tape'}));
        E.roll_stamp=lite({master_type:'no contract rolls',source:'db_stock_rth',roll_source:'',calendar:'not used',trades_crossing:0,usd_roll_step:0});
        F.roll_stamp=lite({error:'RuntimeError: roll table missing for this window'});
        H.roll_stamp=lite(clean({guard:'report mode: refusals waived, not a research result',roll_source:'yfinance guess',usd_roll_step:-8605.4}));
        // the engine's own warning texts (augur_engine/rolls.py plan["warn"] and registry_check) and the plain sentence each must turn into
        var WS=[
          ['ZN8NOINSTS1_1_0.py',"arrays carry no instrument in meta, so this run was not roll-checked; load them with load_master_arrays (or set meta['instrument'/'source'])",
            'its prices do not say which market they are, so it was not checked for contract rolls'],
          ['ZN8NOTABLES2_1_0.py',"CL is a futures market with no roll table (tools/data/rolls_CL.csv), so a run on it cannot be checked for contract switches. Build the table with tools/build_roll_table.py or run on an adjusted master.",
            'it ran on a futures market that has no roll table, so its contract switches could not be checked'],
          ['ZN8LABELS3_1_0.py',"these prices are labelled adjusted (source 'db_adj_rth') but at 9 of 10 contract switches in the window they carry the roll step, so the label is wrong. Load the master the label names.",
            'its price file is labelled adjusted or unadjusted, but at the contract switches the prices behave the other way'],
          ['ZN8STALES4_1_0.py',"the adjusted master NQ_5m_adj.csv was built before the NQ contract switch of 2026-09-18 13:00 UTC, so its bars after that switch are NOT adjusted. Rebuild the adjusted masters (tools/build_adjusted_masters.py) or end the run before that date.",
            'its adjusted price file was built before a later contract switch, so the bars after that switch are not adjusted'],
          ['ZN8SHIFTS5_1_0.py',"this file's trades move when every price shifts by a constant (it reads levels or %: 12% of them moved), and this master is difference-adjusted, so its signals read shifted levels. Run it on the unadjusted master: the engine then picks its signal method and prices fills raw.",
            'it reads price levels or percentages but ran on an adjusted price file, so its signals read shifted levels'],
          ['ZN8REGR1_1_0.py',"these prices name registry master id '12' / file 'x.csv', which the registry does not have",
            'its price file names a registered master that the registry does not have'],
          ['ZN8REGR2_1_0.py',"these prices name registry id '12' but file 'y.csv', which belong to different masters",
            'its price file names an id and a file that belong to different registered masters'],
          ['ZN8REGR3_1_0.py',"these prices say source 'db_adj_rth', instrument 'NQ', but they come from registry master id 12 (NQ_5m_noadj.csv): source 'db_noadj_rth', instrument 'NQ'. Load the master you mean with load_master_arrays.",
            'its price file does not match the registered master (the source or market it claims differs from the registry)']];
        var MS=[
          ['ZN8METH1_1_0.py',"roll_treatment=raw: signals read raw prices across contract switches"],
          ['ZN8METH2_1_0.py',"ROLL_SIGNAL = 'raw': signals read raw prices; a trade across a switch is refused"],
          ['ZN8METH3_1_0.py',"the declared ROLL_SIGNAL failed its own test"],
          ['ZN8METH4_1_0.py',"the signal-method test saw no trades, so the file runs on raw prices; declare ROLL_SIGNAL to choose"],
          ['ZN8METH5_1_0.py',"this file's trades move under both a constant shift (3%) and a constant scale (5%), so it runs on raw prices; its indicators still read the roll step near switches - declare ROLL_SIGNAL, or a roll-aware version of the file is the exact fix"],
          ['ZN8METH6_1_0.py',"a ratio-logic file that reports P&L in dollars cannot have its fills re-priced, so it runs on raw prices"]];
        var WSRUNS=WS.map(function(x,i){var r=mk(N(698011+i),x[0],170000-i*1000,9000);r.roll_stamp=lite(clean({warning:x[1]}));return r;});
        var MSRUNS=MS.map(function(x,i){var r=mk(N(698031+i),x[0],150000-i*1000,9000);r.roll_stamp=lite(clean({warning:x[1]}));return r;});
        // a method-only warning saved in report mode: the guard flags it, the note itself is not a source problem
        var MG=mk(N(698041),'ZN8METHGUARD_1_0.py',140000,9000);MG.roll_stamp=lite(clean({warning:MS[2][1],guard:'report mode: refusals waived, not a research result'}));
        function TIPFOR(sent){return 'Roll check: this run'+AP+'s saved stamp says its prices may not follow the true contract roll table - '+sent+'. A report, not a void: ranking and verdict use the saved figures. Open the run report for the full roll stamp.';}
        var ALL=[A,A2,B,C,D,E,F,H].concat(WSRUNS,MSRUNS,[MG]),IDS=ALL.map(function(r){return r.id;});
        var WROWS=ALL.map(function(r){return {id:+r.id,family:'ZN8',lane:'X',verdict:'CANDIDATE'};});
        var base=wcOf(ALL)+watchOf(WROWS);
        var BOARD={c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'full',rbFam:'__WATCH__'};
        var WANT=[B.id,C.id,F.id,H.id,MG.id].concat(WSRUNS.map(function(r){return r.id;})).sort().join(',');

        // ---- (a) the WATCH board: every tag, every non-tag ----
        calls.push(doRender(BOARD,base));chk('a-board');
        var aIds=hdrIds(),tA=tagIn(A.id),tA2=tagIn(A2.id),tB=tagIn(B.id),tC=tagIn(C.id),tD=tagIn(D.id),tE=tagIn(E.id),tF=tagIn(F.id),tH=tagIn(H.id);
        var aAny=anyTags('#rb-mtx-box');
        var crownB=!!hdr(B.id)&&(hdr(B.id).textContent||'').indexOf(CR)>=0,crownOther=IDS.some(function(i){return i!==B.id&&!!hdr(i)&&(hdr(i).textContent||'').indexOf(CR)>=0;});
        var greenB=greenIn(cell('TOTAL',B.id)),greenOther=IDS.some(function(i){return i!==B.id&&greenIn(cell('TOTAL',i));});
        var tipB=tipOf(tB),tipC=tipOf(tC),tipF=tipOf(tF),tipH=tipOf(tH);
        var boardHtml=((d.getElementById('rb-mtx-box')||{innerHTML:''}).innerHTML||'').toLowerCase();
        var aTips=ALL.map(function(r){return tipOf(tagIn(r.id));}).filter(function(t){return t.length>0;});
        var wsTags=WSRUNS.map(function(r){return tagIn(r.id);}),wsTips=wsTags.map(function(t){return tipOf(t);}),wsTxt=wsTags.map(function(t){return t?t.textContent:'';});
        var msHdr=MSRUNS.map(function(r){return !!hdr(r.id);}),msTag=MSRUNS.map(function(r){return !!tagIn(r.id);});
        var mgHdr=!!hdr(MG.id),mgTip=tipOf(tagIn(MG.id));

        // ---- (a2) the same board with every stamp removed: the same column order, no tag ----
        var BARE=ALL.map(function(r){var c=dfxClone(r);delete c.roll_stamp;return c;});
        calls.push(doRender(BOARD,wcOf(BARE)+watchOf(WROWS)));chk('a-bare');
        var bareIds=hdrIds(),bareTags=d.querySelectorAll('[data-rbstamp]').length;

        // ---- (b) the same, sideways ----
        calls.push(doRender(Object.assign({},BOARD,{rbOrient:'h'}),base));chk('b-horiz');
        var hT=d.querySelector('#rb-mtx-box table[data-rbhoriz]'),hTagB=!!(hT&&hT.querySelector('[data-rbstamp="'+B.id+'"]')),hTagA=!!(hT&&hT.querySelector('[data-rbstamp="'+A.id+'"]')),hAny=anyTags('#rb-mtx-box');

        // ---- (c) the older RUNBOARD tab ----
        calls.push(doRender({cmpMode:'board',rbSample:'full',rbRank:'mar',rbFam:'__WATCH__'},base,'cmp'));chk('c-tab');
        var cIds=hdrIds(),cTagB=tagIn(B.id),cTagA=tagIn(A.id),cAny=anyTags('#rb-mtx-box');

        // ---- (d) the LEADERBOARD, singles: the family rows, then the run rows with every family opened ----
        calls.push(doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'},wcOf(ALL)));chk('d-lead');
        var dAny=anyTags('body'),dFamB=famRow('ZN8WARNB_1_0'),dFamA=famRow('ZN8CLEANA_1_0');
        var dFamTagB=!!(dFamB&&dFamB.querySelector('[data-rbstamp="'+B.id+'"]')),dFamTagA=!!(dFamA&&dFamA.querySelector('[data-rbstamp]'));
        var dFams=[].slice.call(d.querySelectorAll('.c2-row[data-c2fam]')).map(function(r){return decodeURIComponent(r.getAttribute('data-c2fam'));});
        calls.push(doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'},wcOf(ALL)+"window._c2Open=new Set("+JSON.stringify(dFams)+");"));chk('d-lead-open');
        var dRunB=lrow(B.id),dRunA=lrow(A.id),dRunTagB=dRunB?dRunB.querySelector('[data-rbstamp="'+B.id+'"]'):null,dRunTagA=dRunA?dRunA.querySelector('[data-rbstamp]'):null;

        // ---- (e) the BOOKS board: a combined clean stamp (a no-contract-rolls leg and a table leg) and one with a pure roll step 512.5 ----
        var G1=bookRun(N(698101),'ZN8LEG_1_0.py',1395904),G2=bookRun(N(698102),'ZN8LEG_1_0.py',2395904);
        G1.roll_stamp=lite({legs_stamped:2,master_type:['no contract rolls','unadjusted'],roll_source:['','rolls_NQ.csv 3fa9c1d2e7b4'],calendar:['not used','difference-adjusted signals'],trades_crossing:0,usd_roll_step:0});
        G2.roll_stamp=lite({legs_stamped:2,master_type:['no contract rolls','unadjusted'],roll_source:['','rolls_NQ.csv 3fa9c1d2e7b4'],calendar:['not used','difference-adjusted signals'],trades_crossing:2,usd_roll_step:512.5});
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',rbFam:'BOOKS'},wcOf([G1,G2])));chk('e-books');
        var eIds=hdrIds(),eTagG1=tagIn(G1.id),eTagG2=tagIn(G2.id),eAny=anyTags('#rb-mtx-box'),tipG2=tipOf(eTagG2);

        // ---- (f) the LEADERBOARD, books: the BOOKS family row (its champion is the stepped book) and the run rows ----
        calls.push(doRender({c2Screen:'lead',c2Rank:'rpy',c2Stage:'lb'},wcOf([G1,G2])+"window._c2Open=new Set(['BOOKS']);"));chk('f-lead-books');
        var fFam=famRow('BOOKS'),fFamTag=!!(fFam&&fFam.querySelector('[data-rbstamp="'+G2.id+'"]'));
        var fRunG1=lrow(G1.id),fRunG2=lrow(G2.id),fRunTagG2=!!(fRunG2&&fRunG2.querySelector('[data-rbstamp="'+G2.id+'"]')),fRunTagG1=!!(fRunG1&&fRunG1.querySelector('[data-rbstamp]'));

        // ---- (g) the WATCH cut-off note: 42 watched runs, the last one (worst figures) carries a warning stamp ----
        var CUT=[],CROWS=[];
        for(var i=0;i<42;i++){var cr=mk(N(698200+i),'ZN8CUT'+i+'_1_0.py',4000-i*50,400);cr.validate.lockbox.pnl=4000-i*50;cr.famKey='ZN8';cr.famSeq=i+1;
          if(i===41)cr.roll_stamp=lite(clean({warning:'level-reading file on an adjusted master'}));
          else if(i===40)cr.roll_stamp=lite(clean());
          CUT.push(cr);CROWS.push({id:+cr.id,family:'ZN8',lane:'X',verdict:'CANDIDATE'});}
        calls.push(doRender({c2Screen:'cmp',c2View:'board',c2Src:'pick',c2Stage:'lb',rbFam:'__WATCH__'},wcOf(CUT)+watchOf(CROWS)));chk('g-cut');
        var noteEl=[].filter.call(d.querySelectorAll('div'),function(x){return /^[+][0-9]+ more watched run/.test(dfxN(x.textContent));})
          .sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;})[0];
        var note=noteEl?dfxN(noteEl.textContent):'';

        // ---- (h) the list read ----
        var LF=w.eval('RUNS_LITE_FIELDS'),stampLF=LF.filter(function(x){return String(x).indexOf('roll_stamp')===0;});
        var plain=function(t){var lt=t.toLowerCase();return ['.py','tools/','.csv','roll_stamp','usd_roll_step','roll_source','master_type','runtimeerror','rollguarderror','roll_signal','roll_treatment','load_master_arrays'].every(function(x){return lt.indexOf(x)<0;});};
        var HOVERS=aTips.concat([tipG2]);

        dfxCase('n8_rb_rollstamp',calls,{
          'renders OK on the WATCH board (both ways round), the older tab, the LEADERBOARD (singles and books), the BOOKS board and the cut-off note':calls.every(function(c){return c==='OK';}),
          'no console errors or uncaught exceptions on any render':errAcc.length===0,
          'the Past Runs list read asks for exactly the ten small stamp subfields as dotted paths - never the whole stamp, the method tests, the label check or the raw-versus-adjusted check':
            Array.isArray(LF)&&stampLF.length===LITE.length&&LITE.every(function(k){return LF.indexOf('roll_stamp.'+k)>=0;})&&LF.indexOf('roll_stamp')<0,
          // ---- the runs that wear the tag ----
          'B (warning "level-reading file on an adjusted master") wears the tag ROLL CHECK, a bordered chip carrying the run id':
            !!tB&&tB.textContent==='ROLL CHECK'&&tB.getAttribute('data-rbstamp')===B.id&&(tB.getAttribute('style')||'').indexOf('border:1px solid')>=0,
          'its hover is the whole sentence: Roll check, the saved stamp says its prices may not follow the true contract roll table, the cautious note for a warning the list does not know (the roll guard left a note, its wording kept in the saved stamp - never the engine wording), then the not-a-void sentence and the pointer to the run report':
            tipB===TIPFOR('the roll guard left a note on this run (its wording is kept in the saved stamp)')&&tipB.indexOf('level-reading')<0,
          'C (registry "unregistered tape") wears the tag; its hover says the price file is not a registered master':!!tC&&tC.textContent==='ROLL CHECK'&&tipC.indexOf('the price file is not a registered master')>=0,
          'F (the runner could not make a stamp) wears the tag; its hover says the stamp could not be made, in plain words - neither the runner message nor its code name':
            !!tF&&tF.textContent==='ROLL CHECK'&&tipF.indexOf('the roll stamp could not be made when the run was saved')>=0&&tipF.indexOf('roll table missing')<0&&tipF.indexOf('RuntimeError')<0,
          'H (guard in report mode, roll dates not from the table, pure roll step -$8,605) wears ONE tag that lists all three in plain words':
            !!tH&&tipH.indexOf('it was saved with the guard'+AP+'s refusals waived - not a research result; its roll dates do not come from the true roll table; it booked -$8,605 of pure roll step - a contract switch counted as profit or loss')>=0,
          'plain words: no file name, folder, field name or code name in any ROLL CHECK hover':HOVERS.every(function(t){return t.length>0&&plain(t);}),
          // ---- the runs that wear nothing ----
          'A (a clean true-table futures stamp, warning null) wears no tag':!tA,
          'A2 (a clean adjusted-master stamp whose roll source is built from the roll table) wears no tag':!tA2,
          'D (no stamp at all: a run saved before the roll guard) wears no tag':!tD,
          'E (a market with no contract rolls) wears no tag':!tE,
          'exactly the runs whose prices do not follow the true roll table carry the tag on the WATCH board (B, C, F, H, the five source warnings, the three registry mismatches, and the method-only note saved in report mode)':aAny===WANT,
          'every warning about the PRICE SOURCE wears the tag with its own plain sentence - no instrument, no roll table, a wrong label, a STALE adjusted file, a level-reading file on an adjusted file, three registry mismatches - and never the engine wording':
            WSRUNS.length===8&&wsTags.every(function(t,i){return !!t&&wsTxt[i]==='ROLL CHECK'&&wsTips[i]===TIPFOR(WS[i][2])&&wsTips[i].toLowerCase().indexOf(WS[i][1].slice(0,16).toLowerCase())<0;}),
          'the stale-master warning (an adjusted price file built before a later contract switch) wears the tag':!!wsTags[3]&&wsTips[3].indexOf('its adjusted price file was built before a later contract switch, so the bars after that switch are not adjusted')>=0,
          'a METHOD-only warning - the file declares raw prices (ROLL_SIGNAL = raw: signals read raw prices; a trade across a switch is refused) - wears NO tag, and its run stays on the board':msHdr[1]&&!msTag[1],
          'all six method-only warnings (opt-out, declared raw, failed its own test, saw no trades, level-dependent file, dollars from a percentage file) wear no tag':MSRUNS.length===6&&msHdr.every(function(x){return x;})&&!msTag.some(function(x){return x;}),
          'a method-only note saved in report mode still wears the tag for the guard, in the guard words only (the note is not a source problem)':mgHdr&&mgTip===TIPFOR('it was saved with the guard'+AP+'s refusals waived - not a research result'),
          'no hover or title on the board carries the engine wording: ROLL_SIGNAL, roll_treatment, load_master_arrays':boardHtml.length>0&&boardHtml.indexOf('roll_signal')<0&&boardHtml.indexOf('roll_treatment')<0&&boardHtml.indexOf('load_master_arrays')<0,
          // ---- not a sink ----
          'B has the BEST figures and is still column 1, with the crown and the green best mark on TOTAL; no other run has either':aIds.length===ALL.length&&aIds[0]===B.id&&crownB&&!crownOther&&greenB&&!greenOther,
          'the tag changes no ranking: the same board with every stamp removed has the same column order and no tag':bareIds.length===ALL.length&&bareIds.join(',')===aIds.join(',')&&bareTags===0,
          // ---- the other hosts ----
          'SIDEWAYS: the tag is on the B header, not on A, and the same four runs wear it':hTagB&&!hTagA&&hAny===WANT,
          'the older RUNBOARD tab wears the tag on the same four runs, not on A, and B is still column 1':cIds.length===ALL.length&&cIds[0]===B.id&&!!cTagB&&!cTagA&&cAny===WANT,
          'LEADERBOARD: the B family row wears the tag, the clean A family row does not, and exactly B, C, F and H wear it':dFamTagB&&!dFamTagA&&dAny===WANT,
          'LEADERBOARD: with the families opened the B run row wears the tag with the same hover and the clean A run row does not':
            !!dRunB&&!!dRunTagB&&tipOf(dRunTagB)===tipB&&!!dRunA&&!dRunTagA,
          // ---- books ----
          'BOOKS board: the book with a combined clean stamp (a no-contract-rolls leg and a table leg, blank entry in the list) wears nothing':eIds.indexOf(G1.id)>=0&&!eTagG1,
          'BOOKS board: the book with a pure roll step of 512.5 wears the tag; its hover holds "$513" and says it was a contract switch counted as profit or loss':
            eIds.indexOf(G2.id)>=0&&!!eTagG2&&eTagG2.textContent==='ROLL CHECK'&&(tipG2.indexOf('$513')>=0||tipG2.indexOf('$512')>=0)&&tipG2.indexOf('a contract switch counted as profit or loss')>=0&&eAny===G2.id,
          'LEADERBOARD: the BOOKS family row and the stepped book run row wear the tag; the clean book run row does not':fFamTag&&fRunTagG2&&!fRunTagG1,
          // ---- the WATCH cut-off note ----
          'the WATCH cut-off note marks the cut run with ROLL CHECK after its alias, and not its clean neighbour':
            note.indexOf('#'+CUT[41].id+' AV1 ZN8-42 ROLL CHECK')>=0&&note.indexOf('#'+CUT[40].id+' AV1 ZN8-41')>=0&&note.indexOf('#'+CUT[40].id+' AV1 ZN8-41 ROLL')<0
        },{aIds:aIds,bareIds:bareIds,aAny:aAny,hAny:hAny,cAny:cAny,dAny:dAny,eAny:eAny,eIds:eIds,tipB:tipB.slice(0,330),tipC:tipC.slice(0,200),tipF:tipF.slice(0,260),tipH:tipH.slice(0,330),tipG2:tipG2.slice(0,260),
           fFamTag:fFamTag,fRunTagG2:fRunTagG2,fRunTagG1:fRunTagG1,ncols:aIds.length,methodTagged:msTag.filter(function(x){return x;}).length,tipS4:(wsTips[3]||'').slice(0,330),note:note.slice(0,240),stampLF:stampLF,errAcc:errAcc.slice(0,3)});
      })();

      // -- case y1_explore_money: MANAGER audit 2026-09-27 (ml_edge_orb_leak_answer_2026-09-27.md
      //    1.3b/1.4a/3.1e/3.3b, verify_redflags_2026-09-27.md M1/H2). Two EXPLORE fixes.
      //    (A) HYBRID recycle (redeploy) and HYBRID equal-drawdown rows: whenever the ticked
      //    stretch includes the lockbox, size at the WALK-FORWARD factor - the size known before
      //    the lockbox opened - not the lockbox's own hindsight factor; the row's hover still
      //    states the hindsight reading. A walk-forward-only tick is untouched, and MAR (size-
      //    free) reads the same hand ratio either way.
      //    (B) a level-2 AUTO-VALIDATE RUNS row for a run saved cold (validate.windows.warm_days
      //    absent/0) reads its LOCKBOX money and trades off the continuous
      //    gate_validate.ungated_lockbox slice instead of its own cold reading, tagged LB warm; a
      //    warm run (300+ sessions) is untouched even when it also carries a decoy continuous
      //    slice.
      __B(153)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function dayGap(a,b){return Math.round((Date.parse(b+'T00:00:00Z')-Date.parse(a+'T00:00:00Z'))/86400000);}
        function yrsBetween(a,b){var g=dayGap(a,b);return (g>0)?(g/365.25):null;}
        function roc(net,yrs){return (yrs>0)?((net/yrs)/100000*100):null;}
        function numOf(v){return (v==null)?null:parseFloat(String(v).replace(/[^0-9.\-]/g,''));}
        function close(a,b,tol){return a!=null&&b!=null&&isFinite(a)&&isFinite(b)&&Math.abs(a-b)<tol;}
        function hdrsOf(tr){return [].map.call(tr.closest('table').querySelectorAll('thead th'),function(x){return (x.textContent||'').replace(/[^A-Z0-9 /%$]/g,'').trim();});}
        function rowCells(tr){if(!tr)return {};var hs=hdrsOf(tr),o={};
          for(var i=0;i<tr.cells.length;i++){var c=tr.cells[i],sp=c.querySelector('span[title]');
            o[hs[i]]={t:(c.textContent||'').trim(),tip:sp?(sp.getAttribute('title')||''):'',cellTip:c.getAttribute('title')||''};}
          return o;}
        function findRowBy(sub){return [].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return rowTx(t).indexOf(sub)>=0;})[0]||null;}

        // ---- (A) HYBRID sizing: lockbox hindsight vs. the walk-forward size ---------------------
        var blk=function(p,dd,n){return {total_pnl:p,max_drawdown:dd,num_trades:n,profit_factor:1.5,win_rate:40,sharpe:1.2,sortino:2.1,avg_pnl:(p/n),avg_loss:-10};};
        var RID_A=8801001;
        var HD=blk(3000,-150,90);
        var H2={model:'rf',n_trades:260,is_rng:blk(500,-100,40),wf_rng:blk(2000,-400,60),lockbox:HD,
          full:blk(6000,-650,220),pre:blk(2500,-500,100),wf_lb:blk(5000,-550,150)};
        var A=JSON.parse(JSON.stringify(FIX));
        A.id=RID_A;A.strategy='ORB_9_9_1_0.py';A.starred=false;A.multiplier=20;delete A.equity;delete A.top10_results;
        A.date_from='2010-01-01';A.date_to='2026-01-01';
        A.validate={verdict:'PASS',total_trades:1000,total_win_rate:40,total_avg_win:900,total_avg_loss:-300,total_dd:9000,
          windows:{optimize:['2010-01-01','2016-01-01'],wf_split:'2016-01-01',lockbox:['2025-01-01','2026-01-01']},
          lockbox:{pnl:3000,trades:90,pf:1.5,win_rate:40,dd:-150,pass:true}};
        A.gate_validate={span:['2010-01-01','2026-01-01'],wf_range:['2016-01-01','2025-01-01'],lockbox_from:'2025-01-01',
          candidates:[],chosen:{model:'rf',threshold:0.5},tilts:[],hybrids:[H2],gates:[],windows:{},
          ungated_is:{num_trades:80,max_drawdown:-150},ungated_wf:{num_trades:120,max_drawdown:-800},
          ungated_lockbox:{num_trades:180,max_drawdown:-450},ungated_full:{num_trades:380,max_drawdown:-1300},
          ungated_pre:{num_trades:200,max_drawdown:-950},ungated_wf_lb:{num_trades:300,max_drawdown:-1150}};
        var wcA="var F="+JSON.stringify(A)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"runHistory=[doc];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._runCfg={};window._runCfg[String(doc.id)]=doc;";
        function readEqDD(segs){
          calls.push(doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:[String(RID_A)],resSegs:segs,resAxis:'ratio',resXAxis:'so',c2Tbl:true,resCols:'all'},wcA));
          chk('eqdd:'+segs.join('+'));
          var tr=findRowBy('HYBRID \u2193DD');
          return {row:rowCells(tr),foundTr:!!tr};
        }
        var lbTick=readEqDD(['lb']);
        var wfTick=readEqDD(['wf']);

        var lbYrs=yrsBetween('2025-01-01','2026-01-01');
        var fWf=800/400, fHind=450/150;
        var wantLbNet=HD.total_pnl*A.multiplier*fWf;
        var wantLbDd=Math.abs(HD.max_drawdown)*A.multiplier*fWf;
        var wantHindNet=HD.total_pnl*A.multiplier*fHind;
        var wantHindRoc=roc(wantHindNet,lbYrs);
        var wfWantNet=H2.wf_rng.total_pnl*A.multiplier*fWf;
        var lbNet=numOf((lbTick.row['LOCKBOX']||{}).tip);
        var lbDd=numOf((lbTick.row['DRAWDOWN']||{}).tip);
        var lbMar=numOf((lbTick.row['MAR']||{}).t);
        var wantMar=(HD.total_pnl/lbYrs)/Math.abs(HD.max_drawdown);
        var totHov=(lbTick.row['TOTAL']||{}).cellTip||'';
        var hindMatch=totHov.match(/lockbox hindsight \(x([0-9.]+)\)[^%]*read (-?[0-9.]+)%\/yr/);
        var wfWfVal=numOf((wfTick.row['WALKFWD']||{}).tip);
        var wfTotHov=(wfTick.row['TOTAL']||{}).cellTip||'';

        // ---- (B) warm lockbox for a cold run, level 2 AUTO-VALIDATE RUNS ------------------------
        var RID_C=8801101, RID_W=8801102;
        function mkRun(id,warmDays){
          var r=JSON.parse(JSON.stringify(FIX));
          r.id=id;r.strategy='NOISE_9_9_1_0.py';r.starred=false;r.multiplier=20;delete r.equity;delete r.top10_results;delete r.gate_validate;
          r.date_from='2010-01-01';r.date_to='2026-06-01';
          r.validate={verdict:'PASS',total_trades:5000,total_win_rate:41,total_avg_win:150,total_avg_loss:-90,total_dd:9000,total_sharpe:1.1,total_sortino:1.6,
            windows:{optimize:['2010-01-01','2018-01-01'],wf_split:'2018-01-01',lockbox:['2025-06-01','2026-06-01']},
            lockbox:{pnl:3996.9,trades:239,pf:1.39,win_rate:44,dd:-190,sortino:3.23}};
          if(warmDays)r.validate.windows.warm_days=warmDays;
          r.gate_validate={ungated_lockbox:{total_pnl:3453.1,num_trades:315,profit_factor:1.259,max_drawdown:210,sortino:2.478,win_rate:41.5}};
          return r;
        }
        var COLD=mkRun(RID_C,0), WARM=mkRun(RID_W,300);
        WARM.validate.lockbox={pnl:3453.1,trades:315,pf:1.259,win_rate:41.5,dd:-210,sortino:2.478};
        calls.push(doRender({c2Screen:'explore',resLvl:'all',resShow:'runs',resSegs:['lb'],resAxis:'roc',resXAxis:'dd',c2Tbl:true,resCols:'all'},r4Win([COLD,WARM])));
        chk('coldwarm');
        var trC=findRowBy('#'+RID_C), trW=findRowBy('#'+RID_W);
        var rowC=rowCells(trC), rowW=rowCells(trW);
        function lbTagInfo(tr){if(!tr)return {has:false,tip:null};
          var hs=hdrsOf(tr),idx=hs.indexOf('LOCKBOX');if(idx<0)return {has:false,tip:null};
          var c=tr.cells[idx],has=(c.textContent||'').indexOf('LB warm')>=0;
          var spans=[].slice.call(c.querySelectorAll('span[title]'));
          var tagSpan=spans.filter(function(sp){return (sp.textContent||'').indexOf('LB warm')>=0;})[0]||null;
          return {has:has,tip:tagSpan?tagSpan.getAttribute('title'):null};}
        var tagC=lbTagInfo(trC), tagW=lbTagInfo(trW);
        var warmNet=3453.1*20;

        dfxCase('y1_explore_money', calls, {
          'renders OK on every call': calls.every(function(c){return c==='OK';}),
          'no console errors on any call': errAcc.length===0,
          'A: the equal-drawdown row is found on both ticks': lbTick.foundTr&&wfTick.foundTr,
          'A: on the LOCKBOX tick, LOCKBOX $ sizes at the walk-forward factor (x2.00), not the lockbox hindsight factor (x3.00)': close(lbNet,wantLbNet,1),
          'A: DRAWDOWN on that tick scales with the same factor': close(lbDd,wantLbDd,1),
          'A: MAR is size-free - the same hand ratio holds whichever factor actually sizes the row': close(lbMar,wantMar,0.05),
          "A: the row's hover names the walk-forward size and states the lockbox-hindsight reading": !!hindMatch&&close(numOf(hindMatch[1]),fHind,0.02)&&close(numOf(hindMatch[2]),wantHindRoc,0.6),
          'A: on a walk-forward-only tick the row is unchanged from today (same factor, no hindsight note)': close(wfWfVal,wfWantNet,1)&&!/lockbox hindsight/.test(wfTotHov),
          'B: both the cold and the warm run rows are found': !!trC&&!!trW,
          'B: the cold run carries the LB warm tag on LOCKBOX': tagC.has,
          "B: the cold run's LOCKBOX money is the continuous reading, $69,062, not its own cold $79,938": close(numOf((rowC['LOCKBOX']||{}).tip),warmNet,1),
          "B: the cold run's TRADES read the continuous count, 315, not its cold 239": close(numOf((rowC['TRADES']||{}).t),315,0.5),
          "B: the tag's hover states the run's own cold reading, $79,938 on 239 trades, PF 1.39": /\$79,938/.test(tagC.tip||'')&&/239/.test(tagC.tip||'')&&/1\.39/.test(tagC.tip||''),
          'B: the warm run carries no LB warm tag': !tagW.has,
          "B: the warm run's LOCKBOX money is untouched by its own decoy continuous slice": close(numOf((rowW['LOCKBOX']||{}).tip),warmNet,1)
        }, {lbTick:lbTick.row,wfTick:wfTick.row,totHov:totHov,wantHindRoc:wantHindRoc,rowC:rowC,rowW:rowW,tagC:tagC,tagW:tagW,errAcc:errAcc});
      })();

      // -- case x1_explore_flags: MANAGER audit 2026-09-27 (ml_edge_orb_leak_answer_2026-09-27.md,
      //    1.5 / 2.3b / 3.1a / 3.3) - EXPLORE owed three honest cautions it never gave: a lockbox
      //    too thin to trust (under 50 trades), a run carrying the volume-filter look-ahead (VOID:
      //    ORB #206 / #209), and a pinned single-config run whose walk-forward figures are the
      //    CROWNING SCORE, not a test. _reFlagsOf tags and greys only - the owner rule says EXPLORE
      //    never hides or drops a row, so the row count must stay the same on every tick.
      __B(154)&&(function(){
        function flagRun(id,strat,lbTrades,extra){
          var r={id:id,strategy:strat,starred:false,multiplier:20,instrument:'NQ',timeframe:'5m',
            date_from:'2010-06-07',date_to:'2026-06-30',timestamp:'2026-08-20T00:00:00Z',
            validate:{verdict:'PASS',total_trades:2000,total_win_rate:38,total_avg_win:900,total_avg_loss:-300,total_dd:31000,
              windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-29','2026-06-29']},
              lockbox:{pnl:lbTrades*160,trades:lbTrades,pf:1.4,win_rate:42,dd:9000,pass:true}}};
          if(extra)Object.keys(extra).forEach(function(k){r[k]=extra[k];});
          return r;}
        var RFnorm=flagRun(990810,'ZFLAGZ_NORM_1_0.py',180,null),
            RFthin=flagRun(990811,'ZFLAGZ_THIN_1_0.py',12,null),
            RFvoid=flagRun(209,'ZFLAGZ_VOID_1_0.py',180,null),
            RFpin=flagRun(990812,'ZFLAGZ_PIN_1_0.py',180,{n_evaluated:1}),
            // 2026-09-28 real-data fixes: a BOOK (n_evaluated 1, no walk-forward of its own) takes
            //   no WF = in-sample tag, and a cold run whose continuous lockbox holds 180 trades is
            //   not called thin off its own cold 12.
            RFbook=flagRun(990813,'ZFLAGZ_BOOK_1_0.py',180,{n_evaluated:1,scope:'Book'}),
            RFwarm=flagRun(990814,'ZFLAGZ_WARM_1_0.py',12,{gate_validate:{ungated_lockbox:{total_pnl:28800,num_trades:180,profit_factor:1.4,max_drawdown:450,sortino:2,win_rate:42}}}),
            // and a cold run whose continuous slice holds far FEWER trades (ENGU-Q #310: 91 cold,
            //   0 continuous) is another replay, not a warm reading - it keeps its own lockbox.
            RFmis=flagRun(990815,'ZFLAGZ_MISMATCH_1_0.py',91,{gate_validate:{ungated_lockbox:{total_pnl:0,num_trades:0,profit_factor:0,max_drawdown:0,win_rate:0}}});
        var WIN=dfxWin([RFnorm,RFthin,RFvoid,RFpin,RFbook,RFwarm,RFmis]);
        var BASE={c2Screen:'explore',resSrc:'all',resView:'one',c2Tbl:true,resCols:'all',   // a book is listed under SOURCE all or books
          resAxis:'raw',resXAxis:'dd',resFilt:{},resScope:'all',resMinTrd:'0',resSplitRun:false};
        var WARN=String.fromCharCode(9888);
        function rowInfo(id){
          var tr=d.querySelector('tr[data-rerow="runs:'+id+'"]');
          if(!tr)return {found:false,tags:[],tips:[],grey:false};
          var style=tr.getAttribute('style')||'';
          var spans=runTip(tr).split(String.fromCharCode(10)).filter(function(s){return s.indexOf(WARN)===0;});   // the warnings stand in the hover of RUN
          return {found:true,grey:style.indexOf('opacity:0.5')>=0,
            tags:spans.map(dfxN),tips:spans};}
        function pointTip(id){var g=d.querySelector('[data-repoint="runs:'+id+'"]'),t=g?g.querySelector('title'):null;
          return t?t.textContent:null;}
        var errAcc=[];
        function keepErr(){errAcc=errAcc.concat(sink.errors).concat(sink.uncaught);}
        var calls=[],res={};
        var MINE=[RFnorm,RFthin,RFvoid,RFpin,RFbook,RFwarm,RFmis];
        function mine(){return MINE.filter(function(x){return !!d.querySelector('tr[data-rerow="runs:'+x.id+'"]');}).length;}
        calls.push(doRender(Object.assign({},BASE,{resSegs:['wf']}),WIN));keepErr();
        res.rowCountWf=mine();
        res.normWf=rowInfo(RFnorm.id);res.thinWf=rowInfo(RFthin.id);res.voidWf=rowInfo(RFvoid.id);res.pinWf=rowInfo(RFpin.id);
        res.bookWf=rowInfo(RFbook.id);
        res.voidPtWf=pointTip(RFvoid.id);
        calls.push(doRender(Object.assign({},BASE,{resSegs:['lb']}),WIN));keepErr();
        res.rowCountLb=mine();
        res.normLb=rowInfo(RFnorm.id);res.thinLb=rowInfo(RFthin.id);res.voidLb=rowInfo(RFvoid.id);res.pinLb=rowInfo(RFpin.id);
        res.warmLb=rowInfo(RFwarm.id);
        (function(){var tr=d.querySelector('tr[data-rerow="runs:'+RFwarm.id+'"]');res.warmLbTag=!!tr&&(tr.textContent||'').indexOf('LB warm')>=0;})();
        res.misLb=rowInfo(RFmis.id);
        (function(){var tr=d.querySelector('tr[data-rerow="runs:'+RFmis.id+'"]');res.misLbTag=!!tr&&(tr.textContent||'').indexOf('LB warm')>=0;})();
        res.errAcc=errAcc.slice(0,10);
        dfxCase('x1_explore_flags',calls,{
          'renders OK on the WF tick and the LOCKBOX tick':calls.every(function(c){return c==='OK';}),
          'all seven fixture rows render on the WF tick':res.rowCountWf===7,
          'all seven fixture rows still render on the LOCKBOX tick - nothing hidden':res.rowCountLb===7,
          'a cold run whose continuous slice holds far fewer trades (0 vs 91 cold) keeps its own lockbox - no LB warm tag':res.misLb.found&&!res.misLbTag,
          'and it is not called thin, since it keeps its own 91 trades':res.misLb.found&&!res.misLb.tags.some(function(t){return /LB \d+ tr/.test(t);}),
          'a BOOK row (n_evaluated 1, no walk-forward of its own) carries no WF = in-sample tag':res.bookWf.found&&!res.bookWf.tags.some(function(t){return t.indexOf('WF = in-sample')>=0;}),
          'a cold run reading its continuous lockbox (180 trades) shows the LB warm tag':res.warmLb.found&&res.warmLbTag,
          'that run is not called thin off its own cold 12 trades':res.warmLb.found&&!res.warmLb.tags.some(function(t){return /LB \d+ tr/.test(t);}),
          'thin lockbox (12 trades) is tagged LB 12 tr on the WF-only tick':res.thinWf.found&&res.thinWf.tags.some(function(t){return t.indexOf('LB 12 tr')>=0;}),
          'thin lockbox is NOT greyed on the WF-only tick, since lockbox is not ticked':res.thinWf.found&&!res.thinWf.grey,
          'no flagged row is dimmed on EXPLORE (12-11): thin on the LOCKBOX tick':res.thinLb.found&&!res.thinLb.grey,
          'thin lockbox keeps its LB 12 tr tag on the LOCKBOX tick too':res.thinLb.found&&res.thinLb.tags.some(function(t){return t.indexOf('LB 12 tr')>=0;}),
          'run #209 is tagged VOID':res.voidWf.found&&res.voidWf.tags.some(function(t){return t.indexOf('VOID')>=0;}),
          'nor the VOID run #209 on the WF-only tick - its tag says it':res.voidWf.found&&!res.voidWf.grey,
          'nor #209 on the LOCKBOX tick':res.voidLb.found&&!res.voidLb.grey,
          'run #209 VOID hover names the look-ahead':res.voidWf.tips.some(function(t){return /volume|look-ahead/i.test(t);}),
          'run #209 is still present on both ticks - the count never drops':res.voidWf.found&&res.voidLb.found,
          'the pinned run (n_evaluated=1) carries the WF = in-sample tag':res.pinWf.found&&res.pinWf.tags.some(function(t){return t.indexOf('WF = in-sample')>=0;}),
          'the pinned tag never greys the row by itself':res.pinWf.found&&!res.pinWf.grey&&res.pinLb.found&&!res.pinLb.grey,
          'the pinned tag names the CROWNING SCORE reading':res.pinWf.tips.some(function(t){return /crowning score/i.test(t);}),
          'an unflagged row carries no caution tag':res.normWf.found&&res.normWf.tags.length===0&&res.normLb.found&&res.normLb.tags.length===0,
          'an unflagged row is never greyed':res.normWf.found&&!res.normWf.grey&&res.normLb.found&&!res.normLb.grey,
          'the VOID point, if the chart draws it, lists the reason on hover too':(res.voidPtWf==null)||/VOID|volume|look-ahead/i.test(res.voidPtWf),
          'no console errors across either tick':res.errAcc.length===0
        }, res);
      })();

      // -- case z1_explore_pills_r30 (owner audit 2026-09-27, sections 1.4a / 1.5 / 3.3e): EXPLORE's
      //    per-run pick pills now pull in starred runs and the MANAGER watch list so a crown older
      //    than the loaded window still offers a pill, order watch-listed first then PASS/WEAK
      //    newest-first then FAIL last (greyed, marked, still clickable), and default to the newest
      //    NON-FAIL run. A new ROC @ $30K DD measure (30 x MAR on the $100k default account) is
      //    added beside MAR on both scatter axes and right after ROC % / YR in the table, reading
      //    the exact net / years / drawdown MAR reads and dashing with MAR's own reason.
      __B(155)&&(function(){
        var allErrors=[],allUncaught=[];
        function acc(){allErrors=allErrors.concat(sink.errors);allUncaught=allUncaught.concat(sink.uncaught);}
        function numOf(v){if(v==null)return null;var f=parseFloat(String(v).replace(/[%,]/g,''));return isFinite(f)?f:null;}
        function close(a,b,tol){return a!=null&&b!=null&&isFinite(a)&&isFinite(b)&&Math.abs(a-b)<tol;}
        function yrsBetween(a,b){var t0=Date.parse(a),t1=Date.parse(b);return (t1>t0)?((t1-t0)/(365.25*86400000)):null;}
        function pillList(){return [].slice.call(d.querySelectorAll('[data-recfgrun]')).map(function(b){
          return {id:b.getAttribute('data-recfgrun'),title:b.getAttribute('title')||'',
            txt:(b.textContent||'').replace(/\s+/g,' ').trim(),
            fail:!!b.closest('[data-refail]'),on:(b.getAttribute('style')||'').indexOf('color:var(--text);')>=0};});}

        // ---- PART A: run pills (1.4a) -------------------------------------------------------
        function mkRun(id,verdict){
          return {id:id,strategy:'ORB_3_6_1_0.py',starred:false,multiplier:20,date_from:'2010-06-07',date_to:'2026-08-01',
            top10_results:[{fold:1,oos_pnl:15000,oos_trades:200,oos_pf:1.35,oos_wins:80}],
            validate:{verdict:verdict,total_trades:2100,total_win_rate:38,total_avg_win:900,total_avg_loss:-300,total_dd:31000,
              windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-29','2026-06-29']}}};}
        var R1=mkRun('991601','PASS'),R2=mkRun('991602','PASS'),R3=mkRun('991603','FAIL'),R4=mkRun('991604','FAIL');
        var STAR=mkRun('991500','PASS');STAR.starred=true;
        var WATCHONLY=mkRun('991400','PASS');
        var wcA="runHistory=["+JSON.stringify(R1)+","+JSON.stringify(R2)+","+JSON.stringify(R3)+","+JSON.stringify(R4)+"];"
          +"window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();"
          +"window._starRuns=["+JSON.stringify(STAR)+"];"
          +"window._rbWatch={state:'ok',runs:[{id:'991400',family:'ORB',lane:'NOISE',verdict:'CANDIDATE'}],at:Date.now()};"
          +"window._rbWatchRuns=["+JSON.stringify(WATCHONLY)+"];window._rbWatchRunsState='ok';window._rbWatchRunsWant=[];";
        var callA1=doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resFilt:{fam:['ORB']},c2Tbl:true},wcA);acc();
        var pills=pillList();
        var pillIds=pills.map(function(p){return p.id;});
        var byId={};pills.forEach(function(p){byId[p.id]=p;});
        // ONE ORDER, NEWEST RUN FIRST (owner 2026-11-09: '#425 #424 #432 #433 #434 #452 #451 ...').
        //   The rail used to sort watch-listed runs first, then the rest by number, then FAIL - three
        //   orders in one row with nothing on screen saying so. The order is now strictly descending
        //   run number, and what the groups used to carry is carried by MARKS instead, which is what
        //   the next two checks are for: the watched run keeps a star and the FAIL run keeps its word
        //   and its grey. Without those two, flattening the row would have been a loss of information.
        var expectOrder=pillIds.slice().sort(function(a,b){return (+b)-(+a);});
        var orderOk=expectOrder.length===pillIds.length&&expectOrder.every(function(id,i){return pillIds[i]===id;})
                    &&pillIds.length===6;
        var watchPill=byId['991400']||{};
        var starKept=/☆/.test(watchPill.txt||'')&&/watch list/i.test(watchPill.title||'');
        var failPill=pills.filter(function(p){return p.fail;})[0]||null;
        var failKept=!!failPill&&/FAIL|VOID/.test(failPill.txt||'');

        var callA2=doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resFilt:{fam:['ORB']},resCfgRun:['991400'],c2Tbl:true},wcA);acc();
        var bodyA2=(d.body&&(d.body.innerText||d.body.textContent))||'';
        var watchPickAlive=bodyA2.indexOf('991400')>=0&&(bodyA2.indexOf('LOADING')>=0||bodyA2.indexOf('runs in')>=0);

        // ---- PART A3: every run loaded (LOAD ALL) - 82 newer NOISE runs ahead of a watched and a
        //      starred ORB run, both IN runHistory, so neither side-pool holds them (real-data
        //      check 2026-09-28: ORB then offered only #421, #404 and #403).
        var many=[];
        for(var mi=0;mi<82;mi++){var mr=mkRun(String(992000+mi),'PASS');mr.strategy='NOISE_1_8_1_0.py';mr.timestamp='2026-09-20T00:00:00Z';many.push(mr);}
        var OLDW=mkRun('991450','PASS');OLDW.timestamp='2026-01-01T00:00:00Z';
        var OLDS=mkRun('991460','PASS');OLDS.starred=true;OLDS.timestamp='2026-01-01T00:00:00Z';
        var OLDV=mkRun('207','PASS');OLDV.timestamp='2025-08-11T00:00:00Z';
        var wcA3="runHistory="+JSON.stringify(many.concat([OLDW,OLDS,OLDV]))+";"
          +"window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();"
          +"window._starRuns=[];"
          +"window._rbWatch={state:'ok',runs:[{id:'207',family:'ORB',lane:'ORB',verdict:'VOID'},{id:'991450',family:'ORB',lane:'ORB',verdict:'CROWN'}],at:Date.now()};"
          +"window._rbWatchRuns=[];window._rbWatchRunsState='ok';window._rbWatchRunsWant=[];";
        var callA3=doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resFilt:{fam:['ORB']},c2Tbl:true},wcA3);acc();
        var pillIdsA3=pillList().map(function(p){return p.id;});
        var voidPill=d.querySelector('[data-revoid] [data-recfgrun="207"]');
        var voidPillTxt=voidPill?(voidPill.textContent||''):'';
        var voidPillTip=voidPill?(voidPill.getAttribute('title')||''):'';
        var pickedA3=pillList().filter(function(p){return p.on;}).map(function(p){return p.id;});

        // ---- PART B: ROC @ $30K DD (1.5) -----------------------------------------------------
        var B30={id:'991700',strategy:'ORB_3_6_1_0.py',starred:false,multiplier:1,date_from:'2010-01-01',date_to:'2026-01-01',
          validate:{verdict:'PASS',total_trades:500,total_win_rate:40,total_avg_win:900,total_avg_loss:-300,
            windows:{lockbox:['2025-01-01','2026-01-01']},
            lockbox:{pnl:30000,pf:1.3,trades:50,win_rate:50,dd:9000,pass:true}}};
        var B30D={id:'991701',strategy:'ORB_3_6_1_0.py',starred:false,multiplier:1,date_from:'2010-01-01',date_to:'2026-01-01',
          validate:{verdict:'PASS',total_trades:500,total_win_rate:40,total_avg_win:900,total_avg_loss:-300,
            windows:{lockbox:['2025-01-01','2026-01-01']}}};
        var wcB="runHistory=["+JSON.stringify(B30)+","+JSON.stringify(B30D)+"];window._runFull={};window._runFullOrder=[];"
          +"window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        var callB=doRender({c2Screen:'explore',resLvl:'valid',resShow:'runs',resFilt:{fam:['ORB']},resSegs:['lb'],resAxis:'roc30',resXAxis:'dd',c2Tbl:true},wcB);acc();

        var ROC30_HDR='ROC @ $30K DD'.replace(/[^A-Z0-9 /%$]/g,'');
        function rowCells(key){var o=r4Row(key)||{};return {mar:o['MAR'],roc30:o[ROC30_HDR],found:!!o['MAR']};}
        var rowGood=rowCells('runs:991700'),rowDash=rowCells('runs:991701');

        var yrs30=yrsBetween('2025-01-01','2026-01-01');
        var mar30=(30000/yrs30)/9000;
        var roc30Expected=mar30*30;

        var yBtn=d.querySelector('[data-resaxis="roc30"]'),xBtn=d.querySelector('[data-resxaxis="roc30"]');
        var yBtnOn=yBtn?((yBtn.getAttribute('style')||'').indexOf('color:var(--text);')>=0):false;
        var ptTitleEl=d.querySelector('[data-repoint="runs:991700"] title');
        var ptTitle=ptTitleEl?(ptTitleEl.textContent||''):'';
        var axM=ptTitle.match(/ROC @ \$30K DD (-?[0-9.]+)/);
        var axisVal=axM?parseFloat(axM[1]):null;
        var dashPtEl=d.querySelector('[data-repoint="runs:991701"]');

        dfxCase('z1_explore_pills_r30', [callA1,callA2,callA3,callB], {
          'renders OK (pill default/order, pill pick, ROC30 axis+column)': [callA1,callA2,callA3,callB].every(function(c){return c==='OK';}),
          'PILLS (all loaded, past the newest 80): a watch-list run already in runHistory still gets a pill': pillIdsA3.indexOf('991450')>=0,
          'PILLS (all loaded, past the newest 80): a starred run already in runHistory still gets a pill': pillIdsA3.indexOf('991460')>=0,
          'PILLS: a watched VOID run (#207) is still offered, marked VOID, greyed, with the reason on hover': !!voidPill&&/VOID/.test(voidPillTxt)&&/look-ahead|volume/i.test(voidPillTip),
          'PILLS: the VOID pill sorts after every usable run, even though it is watch-listed first': pillIdsA3.indexOf('207')===pillIdsA3.length-1,
          'PILLS: the default pick is never the VOID run': pickedA3.indexOf('207')<0&&pickedA3.length>0,
          'no console errors or uncaught exceptions across any render': allErrors.length===0&&allUncaught.length===0,
          'PILLS: all six runs are offered (in-window PASS/FAIL, starred, watch-only)': pillIds.length===6,
          'PILLS: a watch-list run outside runHistory and starRuns appears as a pill': pillIds.indexOf('991400')>=0,
          'PILLS: a starred run outside the loaded window appears as a pill': pillIds.indexOf('991500')>=0,
          'PILLS: ONE order, strictly newest run number first - no groups (owner 2026-11-09)': orderOk,
          'and a WATCHED run keeps its star and says so, instead of being told apart by its position': starKept,
          'and a FAIL run keeps its own word, instead of being told apart by sitting last': failKept,
          'PILLS: the two FAIL runs carry the FAIL mark and sort after every PASS/WEAK run': !!(byId['991603']&&byId['991603'].fail&&byId['991604']&&byId['991604'].fail),
          'PILLS: every pill hover names its own verdict': !!(byId['991602']&&byId['991602'].title.indexOf('verdict: PASS')>=0&&byId['991603']&&byId['991603'].title.indexOf('verdict: FAIL')>=0&&byId['991400']&&byId['991400'].title.indexOf('verdict: PASS')>=0),
          'PILLS: the default pick (nothing ticked) is the newest NON-FAIL run, skipping the newer FAIL runs': !!(byId['991602']&&byId['991602'].on)&&!(byId['991604']&&byId['991604'].on)&&!(byId['991603']&&byId['991603'].on),
          'PILLS: picking a run found only via the watch list is kept (not silently dropped) and its full document is fetched': watchPickAlive,
          'ROC30: the table column sits right after ROC % / YR and reads for a known row': rowGood.found&&!!rowGood.roc30,
          'ROC30: the column prints 30 x MAR on the $100k account (hand-computed)': close(numOf(rowGood.roc30&&rowGood.roc30.t), roc30Expected, 0.15),
          'ROC30: the MAR column itself matches the same hand computation': close(numOf(rowGood.mar&&rowGood.mar.t), mar30, 0.01),
          'ROC30: the Y-axis button exists, is labelled ROC @ $30K DD and is selected': !!yBtn&&(yBtn.textContent||'').trim().indexOf('ROC @ $30K DD')>=0&&yBtnOn,
          'ROC30: the X-axis button also exists': !!xBtn,
          'ROC30: the scatter point for the same row plots 30 x MAR too (hand-computed, read off its hover)': close(axisVal, roc30Expected, 0.05),
          'ROC30: a row with no lockbox reading dashes both MAR and ROC30': !!(rowDash.mar&&rowDash.mar.t==='\u2014'&&rowDash.roc30&&rowDash.roc30.t==='\u2014'),
          'ROC30: the dash reason is exactly the same one MAR gives, and names the missing lockbox': !!(rowDash.mar&&rowDash.roc30&&rowDash.roc30.tip===rowDash.mar.tip&&/lockbox/i.test(rowDash.mar.tip)),
          'ROC30: the row with no lockbox reading is correctly left off the chart (both axes null for it)': !dashPtEl
        }, {pillIds:pillIds,expectOrder:expectOrder,watchTxt:watchPill.txt,failTxt:(failPill||{}).txt,rowGood:rowGood,rowDash:rowDash,roc30Expected:roc30Expected,mar30:mar30,axisVal:axisVal,watchPickAlive:watchPickAlive,bodyA2Has991400:bodyA2.indexOf('991400')>=0});
      })();

      // -- case l1_explore_leverage (owner ask via MANAGER, 2026-09-28, inbox #12): the LEVERAGE
      //    LINE view on COMPARE > EXPLORE - ROC % / YR against worst drawdown % of the account, a
      //    line from zero through each run's plain twin (its ungated reading), and every GATE /
      //    TILT / HYBRID / KEEL row of that run marked ABOVE / ON / BELOW it. One run, three ML
      //    rows built to land exactly ABOVE (2x net at the same drawdown), ON (1.5x net AND 1.5x
      //    drawdown) and BELOW (same net at 2x drawdown) on the WF+LB tick.
      __B(156)&&(function(){
        var errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function findRowBy(sub){return [].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return rowTx(t).indexOf(sub)>=0;})[0]||null;}
        // EXPLORE has no CONFIG column: the class is a line in the hover of RUN
        function levChipOf(tr){var l=tr?runTip(tr).split(String.fromCharCode(10)).filter(function(t){return / the leverage line[.] /.test(t);})[0]:null;
          return l?{textContent:l.split(' the leverage line. ')[0],getAttribute:function(){return l;}}:null;}
        function pointTitleFor(sub){
          var ts=[].map.call(d.querySelectorAll('[data-repoint]'),function(g){var t=g.querySelector('title');return t?(t.textContent||''):'';});
          return ts.filter(function(t){return t.indexOf(sub)>=0;})[0]||null;}
        function allSvgHtml(){return [].map.call(d.querySelectorAll('svg'),function(el){return el.outerHTML;}).join('');}

        var RID=8802001, MULT=20;
        var A={id:RID,strategy:'ORB_9_9_1_0.py',starred:false,multiplier:MULT,instrument:'NQ',timeframe:'5m',
          date_from:'2020-01-01',date_to:'2026-01-01',
          validate:{verdict:'PASS',total_trades:400,total_win_rate:42,total_avg_win:900,total_avg_loss:-300,total_dd:9000,
            windows:{optimize:['2020-01-01','2024-01-01'],wf_split:'2024-01-01',lockbox:['2025-01-01','2026-01-01']},
            lockbox:{pnl:10000,trades:50,pf:1.4,win_rate:42,dd:-2000,pass:true}},
          selection:{candidates:[{
            crowned:true,
            cal:{is:{total_pnl:100},wf:{total_pnl:500}},
            lb_equity:{final:1100},
            is_rng:{total_pnl:100,max_drawdown:-30,num_trades:20,profit_factor:1.4,win_rate:44},
            wf_rng:{total_pnl:500,max_drawdown:-80,num_trades:60,profit_factor:1.4,win_rate:44},
            lockbox:{total_pnl:500,max_drawdown:-60,num_trades:50,profit_factor:1.4,win_rate:44},
            wf_lb:{max_drawdown:-100,num_trades:110,profit_factor:1.4,win_rate:44},
            full:{total_pnl:1100,max_drawdown:-100,num_trades:130},
            metrics:{max_drawdown:-100}
          }],robust:[]},
          gate_validate:{
            span:['2020-01-01','2026-01-01'],wf_range:['2024-01-01','2025-01-01'],lockbox_from:'2025-01-01',
            candidates:[{
              model:'gm1',threshold:0.5,
              is_rng:{total_pnl:200,max_drawdown:-40,num_trades:30,profit_factor:1.4,win_rate:44},
              wf_rng:{total_pnl:1000,max_drawdown:-160,num_trades:80,profit_factor:1.4,win_rate:44},
              lockbox:{total_pnl:1000,max_drawdown:-120,num_trades:70,profit_factor:1.4,win_rate:44},
              wf_lb:{max_drawdown:-100,num_trades:150,profit_factor:1.4,win_rate:44},
              full:{total_pnl:2200,max_drawdown:-160,num_trades:180},
              pre:{total_pnl:1200,max_drawdown:-150,num_trades:110,profit_factor:1.4,win_rate:44},
              pre_pnl:1200,pre_rec:150,kept_pre:110,pre_pf:1.4,pre_wr:44
            }],
            tilts:[{
              model:'tm1',scheme:'linear',n_trades:140,
              is_rng:{total_pnl:150,max_drawdown:-30,num_trades:20,profit_factor:1.4,win_rate:44},
              wf_rng:{total_pnl:750,max_drawdown:-120,num_trades:70,profit_factor:1.4,win_rate:44},
              lockbox:{total_pnl:750,max_drawdown:-90,num_trades:70,profit_factor:1.4,win_rate:44},
              wf_lb:{max_drawdown:-150,num_trades:140,profit_factor:1.4,win_rate:44},
              full:{total_pnl:1500,max_drawdown:-150,num_trades:140},
              pre:{total_pnl:1500,max_drawdown:-150,num_trades:140,profit_factor:1.4,win_rate:44}
            }],
            hybrids:[{
              model:'hm1',n_trades:100,
              is_rng:{total_pnl:100,max_drawdown:-40,num_trades:20,profit_factor:1.3,win_rate:40},
              wf_rng:{total_pnl:500,max_drawdown:-160,num_trades:50,profit_factor:1.3,win_rate:40},
              lockbox:{total_pnl:500,max_drawdown:-120,num_trades:50,profit_factor:1.3,win_rate:40},
              wf_lb:{max_drawdown:-200,num_trades:100,profit_factor:1.3,win_rate:40},
              full:{total_pnl:1000,max_drawdown:-200,num_trades:100},
              pre:{total_pnl:1000,max_drawdown:-200,num_trades:100,profit_factor:1.3,win_rate:40}
            }],
            ungated_wf:{total_pnl:500,max_drawdown:-80},
            ungated_lockbox:{total_pnl:500,max_drawdown:-60},
            ungated_wf_lb:{total_pnl:1000,max_drawdown:-100}
          }};
        var wc="var F="+JSON.stringify(A)+";var doc=(typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(F)):F;"
          +"runHistory=[doc];window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._runCfg={};window._runCfg[String(doc.id)]=doc;";

        var PREFS_ON={c2Screen:'explore',resLvl:'valid',resShow:'configs',resSegs:['wf','lb'],resAxis:'roc',resXAxis:'ddp',resLev:true,c2Tbl:true,resCols:'all',resCfgRun:[String(RID)]};
        var callOn=doRender(PREFS_ON, wc); chk('on');

        var rowCount=d.querySelectorAll('tr[data-rerow]').length;
        var presetBtn=d.querySelector('[data-respreset="lev"]');
        var presetOn=presetBtn?((presetBtn.getAttribute('style')||'').indexOf('color:var(--text);')>=0):false;

        var trGate=findRowBy('#'+RID+' GATE gm1'), trTilt=findRowBy('#'+RID+' TILT tm1'), trHyb=findRowBy('#'+RID+' HYBRID hm1');
        var chipGate=levChipOf(trGate), chipTilt=levChipOf(trTilt), chipHyb=levChipOf(trHyb);
        // the redeploy and equal-drawdown sizings of the same hybrid are ML / sized rows too - each
        //   must carry a class chip (lead review 2026-09-28: the equal-DD tab name was misspelt in
        //   the classifier, so those rows were silently never graded).
        var chipHybR=levChipOf(findRowBy('#'+RID+' HYBRID \u267b hm1')), chipHybD=levChipOf(findRowBy('#'+RID+' HYBRID \u2193DD hm1'));

        var ptGate=pointTitleFor('#'+RID+' GATE GM1'), ptTilt=pointTitleFor('#'+RID+' TILT TM1'), ptHyb=pointTitleFor('#'+RID+' HYBRID HM1');
        var twinLabelCount=(allSvgHtml().match(new RegExp('plain #'+RID,'g'))||[]).length;

        var PREFS_OFF=Object.assign({},PREFS_ON,{resLev:false});
        var callOff=doRender(PREFS_OFF, wc); chk('off');
        var chipGateOff=levChipOf(findRowBy('#'+RID+' GATE gm1'));
        var chipTiltOff=levChipOf(findRowBy('#'+RID+' TILT tm1'));
        var twinLabelCountOff=(allSvgHtml().match(new RegExp('plain #'+RID,'g'))||[]).length;

        dfxCase('l1_explore_leverage',[callOn,callOff],{
          'renders OK on the LEVERAGE LINE tick and on the plain tick':callOn==='OK'&&callOff==='OK',
          'no console errors on either render':errAcc.length===0,
          'the LEVERAGE LINE preset reads on':!!presetBtn&&presetOn,
          'every fixture row is still in the table - six rows, nothing hidden':rowCount===6,
          'the chart draws exactly one plain-twin line for this run':twinLabelCount===1,
          'the GATE row (2x net, same drawdown) carries the ABOVE chip':!!trGate&&!!chipGate&&/ABOVE/.test(chipGate.textContent||''),
          'the TILT row (1.5x net, 1.5x drawdown) carries the ON chip':!!trTilt&&!!chipTilt&&(chipTilt.textContent||'').trim()==='= ON',
          'the HYBRID row (same net, 2x drawdown) carries the BELOW chip':!!trHyb&&!!chipHyb&&/BELOW/.test(chipHyb.textContent||''),
          'the HYBRID redeploy row carries a class chip too':!!chipHybR,
          'the HYBRID equal-drawdown row carries a class chip too':!!chipHybD,
          'the GATE point hover also reads ABOVE its plain twin':!!ptGate&&/ABOVE its plain twin/.test(ptGate),
          'the TILT point hover also reads ON THE LINE its plain twin':!!ptTilt&&/ON THE LINE its plain twin/.test(ptTilt),
          'the HYBRID point hover also reads BELOW its plain twin':!!ptHyb&&/BELOW its plain twin/.test(ptHyb),
          'the ON row (TILT) hover states about 50% more ROC for 50% more drawdown':!!chipTilt&&/50% more ROC for 50% more drawdown/.test(chipTilt.getAttribute('title')||''),
          'with the preset off, the GATE row carries no leverage chip':!chipGateOff,
          'with the preset off, the TILT row carries no leverage chip':!chipTiltOff,
          'with the preset off, the chart draws no plain-twin line':twinLabelCountOff===0
        },{rowCount:rowCount,presetOn:presetOn,chipGate:chipGate&&chipGate.textContent,chipTilt:chipTilt&&chipTilt.textContent,chipHyb:chipHyb&&chipHyb.textContent,chipTiltTitle:chipTilt&&chipTilt.getAttribute('title'),ptGate:ptGate,ptTilt:ptTilt,ptHyb:ptHyb,twinLabelCount:twinLabelCount,twinLabelCountOff:twinLabelCountOff,errAcc:errAcc});
      })();

      // -- m1 (2026-09-28, owner via MANAGER): the LEADERBOARD / COMPARE-beta LB stage and the
      //    older COMPARE tab's "Lockbox net $" row now read the SAME warm-lockbox rule RUNBOARD
      //    and EXPLORE already use (_lbWarmOf) - a cold run's money and trade count swap for the
      //    continuous replay, tagged LB warm with its own cold reading on hover. A run that
      //    already warmed up, or whose continuous slice is a clear mismatch (far fewer trades),
      //    is untouched. The whole-run split (the older tab's TOTAL scope, in-sample = total -
      //    walk-forward - lockbox) must still use the run's own COLD lockbox, because the saved
      //    whole-run curve is the cold one. Fixture mirrors k3_rb_roc30_warm's COLD / WARM /
      //    MISMATCH shape exactly, so the two cases can never quietly disagree on which runs
      //    qualify for the swap.
      __B(157)&&(function(){
        var CID=String(+FIX.id+680501), WID=String(+FIX.id+680502), MID=String(+FIX.id+680503);
        function base(id,strat){
          var r=JSON.parse(JSON.stringify(FIX));
          r.id=id;r.strategy=strat;r.starred=false;r.multiplier=20;delete r.equity;delete r.top10_results;delete r.gate_validate;
          r.date_from='2010-01-01';r.date_to='2026-06-01';
          r.validate={verdict:'PASS',total_trades:5000,total_win_rate:41,total_avg_win:150,total_avg_loss:-90,total_dd:9000,
            total_sharpe:1.1,total_sortino:1.6,
            windows:{optimize:['2010-01-01','2018-01-01'],wf_split:'2018-01-01',lockbox:['2025-06-01','2026-06-01']}};
          return r;
        }
        var COLD=base(CID,'ZM1COLD_1_0.py');
        COLD.validate.lockbox={pnl:3996.9,trades:239,pf:1.39,win_rate:44,dd:190,sortino:3.23};
        COLD.gate_validate={ungated_lockbox:{total_pnl:3453.1,num_trades:315,profit_factor:1.259,max_drawdown:-210,sortino:2.478,win_rate:41.5}};
        var WARM=base(WID,'ZM1WARM_1_0.py');
        WARM.validate.windows.warm_days=300;
        WARM.validate.lockbox={pnl:3453.1,trades:315,pf:1.259,win_rate:41.5,dd:210,sortino:2.478};
        WARM.gate_validate={ungated_lockbox:{total_pnl:3453.1,num_trades:315,profit_factor:1.259,max_drawdown:-210,sortino:2.478,win_rate:41.5}};
        var MISMATCH=base(MID,'ZM1MISMATCH_1_0.py');
        MISMATCH.validate.lockbox={pnl:1500,trades:91,pf:1.1,win_rate:30,dd:300,sortino:0.8};
        MISMATCH.gate_validate={ungated_lockbox:{total_pnl:0,num_trades:0,profit_factor:0,max_drawdown:0,sortino:0,win_rate:0}};
        var IDS=[CID,WID,MID];
        var wc="var RS="+JSON.stringify([COLD,WARM,MISMATCH])+";"
          +"var f=function(x){return (typeof _bookUnitsOnRead==='function'&&typeof _isoTs==='function')?_bookUnitsOnRead(_isoTs(x)):x;};"
          +"runHistory=RS.map(f);window._runFull={};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";
        function lbTagInfo(el){if(!el)return {has:false,tip:null};
          var spans=[].slice.call(el.querySelectorAll('span[title]'));
          var tagSpan=spans.filter(function(sp){return (sp.textContent||'').indexOf('LB warm')>=0;})[0]||null;
          return {has:!!tagSpan,tip:tagSpan?tagSpan.getAttribute('title'):null};}
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}

        // render 1: LEADERBOARD, LB stage - the family row's "... LB $" text carries the swap + tag.
        calls.push(doRender({c2Screen:'lead',c2Stage:'lb',c2Rank:'net'}, wc));chk('lead-lb');
        function famWho(strat){var rows=[].slice.call(d.querySelectorAll('.c2-row[data-c2fam]'));
          var row=rows.filter(function(x){return decodeURIComponent(x.getAttribute('data-c2fam')||'')===strat;})[0]||null;
          return row?row.querySelector('.c2-who'):null;}
        var whoC=famWho('ZM1COLD_1_0'), whoW=famWho('ZM1WARM_1_0'), whoM=famWho('ZM1MISMATCH_1_0');
        var whoTxtC=whoC?dfxN(whoC.textContent):'', whoTxtW=whoW?dfxN(whoW.textContent):'', whoTxtM=whoM?dfxN(whoM.textContent):'';
        var tagLeadC=lbTagInfo(whoC), tagLeadW=lbTagInfo(whoW), tagLeadM=lbTagInfo(whoM);

        // render 2: the older COMPARE tab, LOCKBOX scope - the "Lockbox net $" row.
        calls.push(doRender({c2Screen:'cmp',c2View:'runs',c2Stage:'lb',cmpIds:IDS}, wc));chk('cmp-lb');
        var netCells=dfxRow('Lockbox net $').map(dfxCell);
        var netC=netCells[0]||{v:null,tip:''}, netW=netCells[1]||{v:null,tip:''}, netM=netCells[2]||{v:null,tip:''};

        // render 3: the same older COMPARE tab, TOTAL scope - the whole-run split's own
        //   "lockbox $" sub-row shows the SAME continuous figure as the Lockbox rows (one
        //   lockbox figure per run, lead decision 2026-09-28); its hover names the cold
        //   reading the saved whole-run total holds and says the lines no longer add up.
        calls.push(doRender({c2Screen:'cmp',c2View:'runs',c2Stage:'full',cmpIds:[CID]}, wc));chk('cmp-full');
        var totLbCells=dfxRow('└ lockbox $').map(dfxCell);
        var totLbC=totLbCells[0]||{v:null,tip:''};

        dfxCase('m1_lb_warm_everywhere', calls, {
          'renders OK on LEADERBOARD LB, the old COMPARE tab LB, and its TOTAL scope':calls.every(function(c){return c==='OK';}),
          'no console errors on any render':errAcc.length===0,
          "LEADERBOARD: the cold run's family row reads the continuous replay, $69,062":whoTxtC.indexOf('$69,062')>=0,
          'LEADERBOARD: that row carries the LB warm tag':tagLeadC.has,
          "LEADERBOARD: the tag names the run's own cold reading, $79,938 on 239 trades, PF 1.39":(tagLeadC.tip||'').indexOf('79,938')>=0&&(tagLeadC.tip||'').indexOf('239')>=0&&(tagLeadC.tip||'').indexOf('1.39')>=0,
          'LEADERBOARD: a run that already warmed up reads its own $69,062, no tag':!tagLeadW.has&&whoTxtW.indexOf('$69,062')>=0,
          'LEADERBOARD: a mismatched continuous slice (0 trades) is refused - its own $30,000, no tag':!tagLeadM.has&&whoTxtM.indexOf('$30,000')>=0,
          "old COMPARE tab 'Lockbox net $': the cold run reads the continuous $69k (abbreviated), tagged":(netC.v||'').indexOf('$69k')>=0&&(netC.tip||'').length>0,
          'that tag also names $79,938 on 239 trades, PF 1.39':(netC.tip||'').indexOf('79,938')>=0&&(netC.tip||'').indexOf('239')>=0&&(netC.tip||'').indexOf('1.39')>=0,
          'old COMPARE tab: the warm run reads its own $69k, no tag':(netW.v||'').indexOf('$69k')>=0&&(netW.tip||'').length===0,
          'old COMPARE tab: the mismatched run reads its own $30k, no tag':(netM.v||'').indexOf('$30k')>=0&&(netM.tip||'').length===0,
          "the whole-run split's lockbox sub-row reads the same continuous $69k":(totLbC.v||'').indexOf('$69k')>=0,
          "its hover names the cold $79,938 the saved whole-run total holds":(totLbC.tip||'').indexOf('79,938')>=0&&(totLbC.tip||'').indexOf('saved curve')>=0
        }, {whoTxtC:whoTxtC,whoTxtW:whoTxtW,whoTxtM:whoTxtM,tagLeadC:tagLeadC,tagLeadW:tagLeadW,tagLeadM:tagLeadM,
            netC:netC,netW:netW,netM:netM,totLbC:totLbC,errAcc:errAcc});
      })();

      // ── w47_month (W47, owner 2026-10-18: "i want everything that has been ran in the past month
      //    to be visable on the compare runboard scatterplot, irreguardless of where it was ran.
      //    make a month seletcor for it"). Three records, one per place a run can happen, with the
      //    four numbers their own lanes measured. The axes are the pair the owner will open.
      __B(158)&&(function(){
        var calls=[],errAcc=[],info={};
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        var now=new Date(),mk=now.getFullYear()+'-'+(now.getMonth()<9?'0':'')+(now.getMonth()+1);
        var day=mk+'-'+(now.getDate()<10?'0':'')+now.getDate();
        // SAME window and SAME drawdown on all three, so only the RECORDED percent can separate
        //   them on the horizontal axis, and only the recorded money on the vertical one.
        function rec(o){return Object.assign({timestamp:day+' 10:00',lane:'LANE-UNDER-TEST',
          host:'TESTBOX',strategy:'w47probe',family:'NOISE',instrument:'NQ',timeframe:'2m',
          trades:400,gross_pt:1.5,cost_pt:0.783,one_episode:false,ledger_row:'9.99',
          sha:'deadbee',note:'a record written by the W47 probe case',start_usd:100000,
          win_start:'2021-01-01',win_end:'2024-01-01',years:3.0,max_dd_usd:30000,dd5:12000},o);}
        var RECS=[rec({id:'a1',where:'lane',stage:'WF',net_usd:120000,ddpct:9,sortino:2.5,roc30k:40}),
                  rec({id:'a2',where:'lab',stage:'LB',net_usd:60000,ddpct:4.5,sortino:1.8,roc30k:20}),
                  rec({id:'a3',where:'box',stage:'forward',net_usd:20000,ddpct:2.25,sortino:1.1,roc30k:6.7}),
                  // THE WHOLE RUN AS ONE STRETCH: a name two lanes were already writing (58 FULL lines on
                  //   2026-10-19) that this board has no column for. It must draw, and its money must NOT
                  //   land in the walk-forward column, where a whole-run total reads as the house yardstick.
                  rec({id:'a4',where:'runner',stage:'full',net_usd:90000,ddpct:6.75,sortino:2.0,roc30k:30}),
                  // THE LAB SHAPE: one_episode null is the lab's own NOT TESTABLE, not a no.
                  rec({id:'a5',where:'lab',stage:'preWF',net_usd:30000,ddpct:3.0,sortino:1.2,roc30k:10,
                       one_episode:null,dd5:9000,
                       // WHEN IT REACHED THE BOARD. Nothing uploads a lane's line by itself, so a
                       //   month can be read whole and still be behind what the lanes have written.
                       //   Stamped in 2024 on purpose: the line has to call that out as stale.
                       sync_at:'2024-01-02T03:04:05+00:00'})];
        var WIN=dfxWin([FIX],"window._recMon["+JSON.stringify(mk)+"]={state:'ok',rows:"+JSON.stringify(RECS)+",at:Date.now()};"
          +"window._monRuns["+JSON.stringify(mk)+"]={state:'ok',rows:[],at:Date.now()};");
        var ERRWIN=dfxWin([FIX],"window._recMon["+JSON.stringify(mk)+"]={state:'err',rows:[],at:Date.now(),why:'research_runs month REST 403'};"
          +"window._monRuns["+JSON.stringify(mk)+"]={state:'ok',rows:[],at:Date.now()};");
        // ROC @ $30K DD against DD % FROM PEAK - the pair MANAGER asked for as the default read
        // ONE SELECTOR (2026-10-20): a lane record is never Auto-Validated - it is a stretch a
        //   chat measured for itself - so these records draw on ALL, which is also the chip a
        //   reader lands on. resLvl is left in place: it is the OLD pref, and the board translates
        //   it, so this case keeps proving that an untouched board still reads.
        function P(extra){return Object.assign({c2Screen:'explore',resSrc:'all',resLvl:'valid',resAxis:'roc30',
          resXAxis:'ddp',resMore:true,c2Month:mk},extra||{});}
        function dots(){return [].map.call(d.querySelectorAll('[data-repoint]'),function(g){
          var t=g.querySelector('title'),h=g.querySelector('circle.rehl');
          return {k:String(g.getAttribute('data-repoint')||''),tip:t?(t.textContent||''):'',
            html:g.innerHTML,cx:h?+h.getAttribute('cx'):null,cy:h?+h.getAttribute('cy'):null};});}
        function recDots(){return dots().filter(function(o){return o.k.indexOf('recs:')===0;});}
        function pageTxt(){return dfxN(d.body.textContent||'');}
        // SINCE 2026-10-20 the text under the chart is TWO LINES plus a DETAILS fold, so the case
        //   reads both: the summary the owner sees first, and the folded block that still has to
        //   carry every word it used to print.
        function sumLine(){var q=d.querySelector('[data-renote] .rx-inf');if(q)return dfxN(q.textContent);var c=[].filter.call(d.querySelectorAll('div'),function(x){
            return /on this chart/.test(x.textContent||'')&&/DETAILS/.test(x.textContent||'');});
          c.sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;});
          return c[0]?dfxN(c[0].textContent):'';}
        function detBox(){return d.querySelector('[data-redetbox]');}
        function detText(){var b=detBox();return b?dfxN(b.textContent):'';}
        function monLine(){var c=[].filter.call(d.querySelectorAll('div'),function(x){
            // the month line ALWAYS carries the stretch sentence, even before either read
            //   lands - a month with no cache injected (the other-month and 30-day renders)
            //   has no counts to print, and matching only the counts read back as silence.
            return /the figures on screen are|lane or lab record|run document|MONTH ONLY is on|read failed|nothing has been read/.test(x.textContent||'')
              &&!x.querySelector('[data-remonth]');});
          c.sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;});
          return c[0]?dfxN(c[0].textContent):'';}

        calls.push(doRender(P(),WIN));chk('month on');
        var D1=recDots(),T1=pageTxt(),L1=detText(),S1=sumLine();
        // WHEN is one list now (12-12): all time, the last N days, or one month
        var chips=[].map.call(d.querySelectorAll('[data-rewhen]'),function(b){
          return {v:(b.getAttribute('data-rewhen')||'').replace('m:','').replace('s:30','30d'),on:/color-mix/.test(b.getAttribute('style')||''),t:dfxN(b.textContent)};});
        // BY ROW KEY, never by a word in the hover: the records are pushed in the order they were
        //   injected and numbered 1, 2, 3 within their own study, while 'WF' also appears in the
        //   WALK-FWD column of every hover - matching on the text read the same dot twice.
        function dotKey(n){return D1.filter(function(o){return o.k==='recs:'+n;})[0]||null;}
        var dWF=dotKey(1),dLB=dotKey(2),dFW=dotKey(3),dAll=dotKey(4);
        // A MONTH CHIP NARROWS BY ITSELF since 2026-10-20 (MONTH ONLY was dropped), so the same
        //   render has to both draw the month's records and say what it left off the board.
        calls.push(doRender(P(),WIN));chk('month narrows');
        var L2=detText(),D2=recDots();
        // a failed read must name itself rather than leave a thinner chart looking complete
        calls.push(doRender(P(),ERRWIN));chk('read failed');
        var L3=detText(),D3=recDots();
        // ALL TIME reads nothing extra: the records must be gone, and the board must still draw
        calls.push(doRender(P({c2Month:'all'}),WIN));chk('all time');
        var D4=recDots(),T4=pageTxt();
        // WHOSE MONEY IS WHOSE. PROFIT ($) up the side with only WALK-FORWARD ticked asks each row for its
        //   walk-forward money: the walk-forward record has it, and the whole-run record must NOT - its total
        //   covers the whole run, and the page used to drop exactly these rows into the walk-forward column.
        calls.push(doRender(P({resAxis:'raw',resSegs:['wf']}),WIN));chk('wf money');
        var D7=recDots(),k7=D7.map(function(o){return o.k;});
        // THE FOUR NUMBERS INCLUDE DD5, and a record carries its own. The cell renders from the
        //   lane's figure (data-redd5-rec) instead of dashing with a curve reason it cannot have.
        // ONE EPISODE IS A TRI-STATE: the lab writes null for NOT TESTABLE, and a05 is that shape.
        calls.push(doRender(P(),WIN));chk('one episode');
        var epTips=recDots().map(function(o){return o.tip;}).join(' @@ ');
        // A CHIP THAT DRAWS NO RECORD must say so rather than count rows that are not on the
        //   chart. This drove SWEEPS until 2026-10-20; CHAT SWEEPS is now the chip where a lane
        //   record BELONGS, so the chip that reads them and draws none is AUTO-VALIDATED - a
        //   record is a stretch a chat measured for itself, never an Auto-Validate job.
        calls.push(doRender(P({resSrc:'valid'}),WIN));chk('auto-validated draws no record');
        var L8=detText(),D8=recDots();
        // A DIFFERENT MONTH IS A DIFFERENT READ. The records are stamped THIS month, so asking for
        //   another one must come back without them - that is the range doing its job, and it is
        //   the check that a chip cannot quietly show the wrong month.
        var other=(now.getMonth()===0)?((now.getFullYear()-1)+'-12')
          :(now.getFullYear()+'-'+((now.getMonth()<10?'0':'')+now.getMonth()));
        calls.push(doRender(P({c2Month:other}),WIN));chk('another month');
        var L5=detText(),D5=recDots();
        calls.push(doRender(P({c2Month:'30d'}),WIN));chk('30 days');
        var L6=detText();

        var xs=D1.map(function(o){return o.cx;}),ys=D1.map(function(o){return o.cy;});
        info={S1:S1.slice(0,170),detHidden:/display:none/.test((detBox()&&detBox().getAttribute('style'))||''),epT:(epTips.indexOf('one episode not tested')>=0),L8n:D8.length,L5:(L5||'(empty)').slice(0,110),L6:(L6||'(empty)').slice(0,90),other:other,chips:chips.length,allDots:dots().length,scopeChips:d.querySelectorAll('[data-resscope]').length,
          miss:dfxNote().slice(0,200),shownN:w.eval('window._reShownN||0'),skipN:w.eval('window._reSkipN||0'),
          keys:dots().slice(0,8).map(function(o){return o.k;}),lit:chips.filter(function(c){return c.on;}).map(function(c){return c.v;}),
          n1:D1.length,n2:D2.length,n3:D3.length,n4:D4.length,
          xWF:dWF?dWF.cx:null,xLB:dLB?dLB.cx:null,xFW:dFW?dFW.cx:null,
          yWF:dWF?dWF.cy:null,yLB:dLB?dLB.cy:null,yFW:dFW?dFW.cy:null,
          L1:L1.slice(0,200),L2:L2.slice(0,120),L3:L3.slice(0,140),L5:(L5||'').slice(0,120),L6:(L6||'').slice(0,90),
          other:other,n5:D5.length,k7:k7,L8:(L8||'').slice(0,210),n8:D8.length,
          xAll:dAll?dAll.cx:null,yAll:dAll?dAll.cy:null,htmlAll:dAll?dAll.html.slice(0,120):null,
          tipWF:dWF?dWF.tip.slice(0,160):null,errs:errAcc.slice(0,3)};
        dfxCase('w47_month',calls,{
          'the month rail is on the visible controls, with the last six months, 30 DAYS and ALL TIME':chips.length>=8
            &&chips.some(function(c){return c.v==='30d';})&&chips.some(function(c){return c.v==='all';}),
          'the month picked is the month lit':chips.filter(function(c){return c.on&&c.v===mk;}).length===1,
          'the month the board reads is the month the pref names':/OCTOBER|NOVEMBER|DECEMBER|JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER/.test(L1)
            &&L1.indexOf(String(now.getFullYear()))>=0,
          'a different month reads that month and not this one':/2026|2027/.test(L5)&&L5.indexOf('lane or lab record')<0,
          'the 30 DAYS chip reads a rolling window, not a calendar month':/last 30 days/i.test(L6),
          'all five lane and lab records are on the chart, on ROC at $30k against DD % from peak':D1.length===5,
          'the lane record is green, the lab record is purple and the box record is amber':
            !!dWF&&dWF.html.indexOf('#4ade80')>=0&&!!dLB&&dLB.html.indexOf('#c084fc')>=0&&!!dFW&&dFW.html.indexOf('#f0b429')>=0,
          'walk-forward draws as a triangle, a lockbox as a circle and a forward line as a cross':
            !!dWF&&dWF.html.indexOf('<polygon')>=0&&!!dLB&&/<circle[^>]*fill="#c084fc"/.test(dLB.html)&&!!dFW&&dFW.html.indexOf('<path')>=0,
          'the chart places them by the percent each lane recorded, in that order':
            !!dWF&&!!dLB&&!!dFW&&dWF.cx>dLB.cx&&dLB.cx>dFW.cx,
          'and by the money each lane recorded, in that order':
            !!dWF&&!!dLB&&!!dFW&&dWF.cy<dLB.cy&&dLB.cy<dFW.cy,
          'the hover names the lane, where it ran and which stretch':
            !!dWF&&dWF.tip.indexOf('LANE-UNDER-TEST')>=0&&/lane/i.test(dWF.tip)&&dWF.tip.indexOf('WF')>=0,
          // every row of this fixture IS plotted, so there is no second line to assert here - the
          //   'N not on it' clause has its own cases (e2_causes, r4_failnote), which now read it
          //   through the fold and still pass, and that is the proof it is still reachable.
          'the first line says what is drawn and what the month read':
            /5 of 5 /.test(S1)&&/5 chat records/.test(S1),
          'and everything that used to be printed is folded one tap below, not deleted':
            /display:none/.test((detBox()&&detBox().getAttribute('style'))||'')&&/5 lane or lab records/.test(L1),
          'the folded block counts the records it read':/5 lane or lab records/.test(L1),
          'and says what the colours and the shapes mean':/where it ran/.test(L1)&&/lockbox/.test(L1),
          'a month chip shows that month and names what it left off':
            /showing .* only:/.test(L2)&&/not on screen/.test(L2)&&/ALL TIME shows everything/.test(L2)&&D2.length===5,
          'a failed month read names itself and its reason':/read failed/.test(L3)&&/403/.test(L3)&&D3.length===0,
          'ALL TIME reads no month at all, and the board still draws':D4.length===0&&T4.length>400,
          'the whole-run stretch draws as its own hollow square, not as a walk-forward triangle':
            !!dAll&&/<rect[^>]*fill="none"/.test(dAll.html)&&dAll.html.indexOf('<polygon')<0,
          'and its money is never read as walk-forward money':
            k7.indexOf('recs:1')>=0&&k7.indexOf('recs:4')<0&&/whole-run stretch/.test(dAll?dAll.tip:''),
          'the line says when the records last reached the board, and says so when that is old':
            /last synced /.test(L1)&&/NOT on this board/.test(L1),
          'a lane that never tested the one-episode question says so, rather than reading as a clean run':
            /one episode not tested/.test(epTips)&&!/a1[^@]*one episode not tested/.test(epTips),
          'a level that builds no record rows says the records were read and not drawn':
            /READ BUT NOT DRAWN ON THIS SELECTION/.test(L8)&&D8.length===0,
          'no console errors on any of the renders':errAcc.length===0
        },info);
      })();
      // ── w50_source (W50, owner 2026-10-20: "the level selector ... and show ... is confusing. I
      //    just want one selector. the ones i was asking about that you ran locally in chats, what
      //    was ran through on EL, and what was auto validated"). Five chips, each one driven here
      //    on the NEW pref - the old cases all drive resLvl, which is the legacy path.
      __B(159)&&(function(){
        var calls=[],errAcc=[],info={};
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        // TWO RUNS: one Auto-Validate (it carries a validate block) and one that is not (it does
        //   not). That block is the only thing on a run document that says Auto-Validate - there is
        //   no job-type field - so it is the whole basis of the two run chips.
        var AV=JSON.parse(JSON.stringify(FIX));AV.id=910001;
        //   The EDGE LOG run loses its validate block and keeps a gate_validate one: that is a real
        //   gate bake-off - the shape that separates the two run chips, and the shape that was filed
        //   as Auto-Validate before this ship. A run with NEITHER block has no readable total, so it
        //   builds no row at all, which is why the fixture has to be a job that really ran.
        var EL=JSON.parse(JSON.stringify(FIX));EL.id=910002;delete EL.validate;
        EL.scope='Gate-Validate bake-off';EL.type='gate_validate';
        if(!EL.gate_validate)EL.gate_validate={chosen:{model:'none',threshold:0.5}};
        var now=new Date(),day=now.getFullYear()+'-'+(now.getMonth()<9?'0':'')+(now.getMonth()+1)
          +'-'+(now.getDate()<10?'0':'')+now.getDate();
        function rec(o){return Object.assign({timestamp:day+' 10:00',lane:'LANE-UNDER-TEST',host:'TESTBOX',
          strategy:'w50probe',family:'NOISE',instrument:'NQ',timeframe:'2m',trades:200,
          roc30k:25,ddpct:5,sortino:1.5,dd5:8000,one_episode:false,start_usd:100000,
          win_start:'2021-01-01',win_end:'2024-01-01',years:3.0,max_dd_usd:20000},o);}
        // one record per place a run can happen, read on ALL TIME (no month picked) - which is
        //   where CHAT SWEEPS has to work, and where it was empty before this ship.
        var RECS=[rec({id:'r1',where:'lane',stage:'WF'}),rec({id:'r2',where:'lab',stage:'preWF'}),
                  rec({id:'r3',where:'runner',stage:'IS'}),rec({id:'r4',where:'box',stage:'forward'})];
        var WIN=dfxWin([AV,EL],"window._recMon['all']={state:'ok',rows:"+JSON.stringify(RECS)+",at:Date.now()};"
          +"window._reMonKey='all';");
        function P(src){return {c2Screen:'explore',resAxis:'roc30',resXAxis:'ddp',c2Month:'all',resSrc:src};}
        function dots(){return [].map.call(d.querySelectorAll('[data-repoint]'),function(g){
          var t=g.querySelector('title');
          return {k:String(g.getAttribute('data-repoint')||''),tip:t?(t.textContent||''):''};});}
        function recN(){return dots().filter(function(o){return o.k.indexOf('recs:')===0;}).length;}
        function runKeys(){return dots().filter(function(o){return o.k.indexOf('runs:')===0;})
          .map(function(o){return o.k;});}
        // SOURCE is four ticks and ALL (v100.47): a ticked one carries data-srcon; all four ticked = ALL
        function chips(){return [].map.call(d.querySelectorAll('[data-resrct]'),function(b){
          return {v:b.getAttribute('data-resrct'),on:b.hasAttribute('data-srcon')};});}
        function litOf(c){var on=c.filter(function(x){return x.on;}).map(function(x){return x.v;});return on.length===4?'all':on.join('+');}
        function txt(){return dfxN(d.body.textContent||'');}
        // EVERY SETTING is a choice of VIEW, no longer a SOURCE (board 409)
        function vw(){var b=d.querySelector('[data-resview="cfg"]');return !!b&&/color-mix/.test(b.getAttribute('style')||'');}

        calls.push(doRender(P('all'),WIN));chk('all');var vAll=vw();
        var cAll=chips(),rAll=recN(),kAll=runKeys(),tAll=txt();
        calls.push(doRender(P('chat'),WIN));chk('chat');
        var rChat=recN(),kChat=runKeys(),tChat=txt();
        calls.push(doRender(P('el'),WIN));chk('el');
        var rEl=recN(),kEl=runKeys();
        calls.push(doRender(P('valid'),WIN));chk('valid');
        var rVal=recN(),kVal=runKeys();
        calls.push(doRender(P('cfg'),WIN));chk('cfg');
        var cCfg=chips(),tCfg=txt(),vCfg=vw();
        // AND AN OLD BOARD IS TRANSLATED, not rendered in a second meaning. The first draft of
        //   this ship kept the old LEVEL meaning alive until its reader clicked a chip; a review
        //   killed that, because the chip row lit CHAT SWEEPS over a board holding no chat record,
        //   clicking the ALREADY-LIT chip changed what was drawn, and CROWN went on FILTERING to
        //   one champion per family - the behaviour the owner ended. Each old pref maps to a chip
        //   now, and the chip it maps to is the one lit.
        function mig(pref){var p={c2Screen:'explore',resAxis:'roc30',resXAxis:'ddp',c2Month:'all'};
          for(var k in pref)p[k]=pref[k];
          calls.push(doRender(p,WIN));chk('mig '+JSON.stringify(pref));
          return {lit:litOf(chips()),runs:runKeys(),recs:recN(),every:vw()};}
        var mValid=mig({resLvl:'valid'}),mSweep=mig({resLvl:'sweep'}),
            mCrown=mig({resLvl:'crown'}),mCfg=mig({resShow:'configs'});

        info={chips:cAll.length,lit:litOf(cAll),
          rAll:rAll,kAll:kAll,rChat:rChat,kChat:kChat.length,rEl:rEl,kEl:kEl,rVal:rVal,kVal:kVal,
          mig:{valid:mValid,sweep:mSweep,crown:mCrown,cfg:mCfg},
          cfgLit:litOf(cCfg),errs:errAcc.slice(0,3)};
        dfxCase('w50_source',calls,{
          'one SOURCE selector with five choices, the one picked is lit, and EVERY SETTING is lit under VIEW':
            cAll.length===5&&info.lit==='all'&&!vAll&&info.cfgLit==='valid'&&vCfg,
          'ALL draws the chat records and the runs together':rAll===4&&kAll.length>=1,
          'CHAT SWEEPS draws what a chat ran for itself and no run rows at all':
            rChat===2&&kChat.length===0,
          'EDGE LOG RUNS takes the run with no validate block, and the records stamped runner or box':
            kEl.length===1&&kEl[0]==='runs:910002'&&rEl===2,
          'AUTO-VALIDATED takes the run that carries one, and no chat record is ever here':
            kVal.length===1&&kVal[0]==='runs:910001'&&rVal===0,
          'an old AUTO VAL board is translated: AUTO-VALIDATED lit, and the run that saved a validate block drawn':
            mValid.lit==='valid'&&mValid.runs.length===1&&mValid.runs[0]==='runs:910001',
          'an old SWEEPS board is translated: CHAT SWEEPS lit, its chat records drawn, no run rows':
            mSweep.lit==='chat'&&mSweep.recs===2&&mSweep.runs.length===0,
          'an old CROWN board is translated to the runs, because a crown is a MARK now and not a filter':
            mCrown.lit==='valid'&&mCrown.runs.length===1,
          'an old SHOW=CONFIGS board opens on EVERY SETTING':
            mCfg.lit==='valid'&&mCfg.every&&!mValid.every,
          'the chat records are read on ALL TIME, with no month picked':rAll===4&&rChat===2,
          'no console errors on any of the six renders':errAcc.length===0
        },info);
      })();
      // -- case i50_rail_offer (board 50, owner 2026-10-20: "the oct chat sweeps strategy selector
      //    doesnt have an all selection option. nor does the scatter plot show anything (i have
      //    sortino and r/yr selected)"). Measured on his own board with the real 886 October
      //    records: 22 rail buttons and no ALL, and SORTINO x R / YR placed 0 dots of 858 while
      //    610 of those rows printed a Sortino in the table below. Nothing tested either.
      __B(160)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function rail(){var o={all:null,fams:0,sum:0,lit:null,btn:null};
          [].forEach.call(d.querySelectorAll('[data-refam]'),function(b){
            var v=b.getAttribute('data-refam')||'';
            var m=(b.textContent||'').match(/([0-9][0-9,]*)\s*$/);
            var k=m?+(m[1].split(',').join('')):null;
            if(v===''){o.all=k;o.lit=/color-mix/.test(b.getAttribute('style')||'');o.btn=b;}
            else{o.fams++;o.sum+=(k||0);}});
          return o;}
        // the CONDENSED line ("N not on it:"), which is what the board shows by default - r4Note()
        //   reads the folded breakdown ("N of M not on this chart") and always had the split
        function cnote(){var q=d.querySelector('[data-renote] .rx-inf');if(q)return q;var c=[].filter.call(d.querySelectorAll('div'),function(x){
            return /not on it:/.test(x.textContent||'');});
          c.sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;});
          return c[0]||null;}
        // THE RAIL, on the board the rail is busiest on
        var P={c2Screen:'explore',resLvl:'sweep',resAxis:'so',resXAxis:'rpy',c2Tbl:true};
        calls.push(doRender(P,EMPTY_WIN));chk('rail');
        var A=rail();
        // A STRATEGY TICKED, plus a second filter that must survive the click
        var P3=JSON.parse(JSON.stringify(P));P3.resFilt={fam:['NOISE'],tone:['champ']};
        calls.push(doRender(P3,EMPTY_WIN));chk('ticked');
        var B=rail();
        var cleared=null;
        if(B.btn&&B.btn.onclick){B.btn.onclick();
          // READ THE STORE, NOT THE RENDER SCOPE: APREF is a const inside the render closure, so
          //   w.eval('APREF...') throws and a test that swallowed that read would pass on nothing.
          //   The app saves this pref as a JSON string; doRender hands it over as an object.
          var f={};try{var _ap=JSON.parse(w.eval("localStorage.getItem('augurPrefs')||'{}'"))||{};
            var _rf=_ap.resFilt;
            f=(_rf&&typeof _rf==='object'&&!Array.isArray(_rf))?_rf:(JSON.parse(_rf||'{}')||{});}catch(e){f={};}
          cleared={fam:(f.fam||null),tone:((f.tone||[])[0]||null),lit:rail().lit,read:(Object.keys(f).length>0)};}
        // THE OWNER'S OWN BOARD: lane records on CHAT SWEEPS, Sortino up, R / YR across. A record is
        //   written with the four numbers and nothing a PF comes out of, so R / YR - expectancy in R
        //   x trades / years - cannot be built for any of them, while the Sortino is right there.
        //   Field shape measured over the real 886 October records: all 886 carry roc30k, 623 carry
        //   a Sortino, 435 a DD %, and only 18 the drawdown dollars.
        function i50rec(o){return Object.assign({timestamp:'2026-10-02 10:00',lane:'LANE-UNDER-TEST',
          host:'TESTBOX',strategy:'i50probe',family:'ZREC',instrument:'NQ',timeframe:'2m',
          trades:200,roc30k:25,sortino:1.5,dd5:8000,one_episode:false,start_usd:100000,
          win_start:'2021-01-01',win_end:'2024-01-01',years:3.0,where:'lane',stage:'WF'},o);}
        var RECS=[i50rec({id:'q1',roc30k:25,sortino:1.5}),i50rec({id:'q2',roc30k:31,sortino:2.2}),
                  i50rec({id:'q3',roc30k:12,sortino:0.9}),i50rec({id:'q4',roc30k:44,sortino:3.1})];
        var RW=dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify(RECS)+",at:Date.now()};"
          +"window._reMonKey='all';");
        var PR={c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',resXAxis:'rpy',
                resFilt:{fam:['ZREC']},c2Tbl:true};
        calls.push(doRender(PR,RW));chk('records');
        var C=w.eval('window._reCause')||{},now=r4Pts();
        var nd=cnote(),ndTx=nd?dfxN(nd.textContent):'';
        var offs=(C.measAltX||[]).map(function(a){return {m:a.m,n:a.n,x:1};})
          .concat((C.measAltY||[]).map(function(a){return {m:a.m,n:a.n,x:0};}));
        var top=null;offs.forEach(function(o){if(!top||o.n>top.n)top=o;});
        var sw=nd?nd.querySelector('[data-resxaxis],[data-resaxis]'):null;
        var swTx=sw?dfxN(sw.textContent):'';
        // FOLLOW THE SWITCH: an offer that names a count has to land that count
        var after=null;
        if(top){var P2=JSON.parse(JSON.stringify(PR));
          if(top.x)P2.resXAxis=top.m;else P2.resAxis=top.m;
          calls.push(doRender(P2,RW));chk('switched');after=r4Pts();}
        dfxCase('i50_rail_offer',calls,{
          'the STRATEGY rail carries an ALL button':A.all!=null&&A.fams>0,
          'it is lit when no strategy is ticked':A.lit===true,
          'its count is exactly what the strategy buttons beside it add up to':A.all===A.sum,
          'a strategy ticked puts ALL out':B.lit===false,
          'clicking ALL drops the strategy pick':!!cleared&&!cleared.fam&&cleared.read===true,
          'and leaves every other filter alone':!!cleared&&cleared.tone==='champ',
          'and the rail then reads as ALL again':!!cleared&&cleared.lit===true,
          'a record carries a Sortino and no R / YR, so only one side is missing':
            (+C.missX||0)===RECS.length&&(+C.missY||0)===0&&(+C.missBoth||0)===0,
          'and the blank chart names the measure that is missing':/record no R *\/ *YR/.test(ndTx),
          'and does NOT name the measure these rows do carry':
            !/record (neither|nothing for)/.test(ndTx)&&!/record no SORTINO/i.test(ndTx),
          'the switch list offers the four numbers, not only a run document own measures':
            offs.some(function(o){return o.m==='roc30';}),
          'the blank chart carries the best switch, with its count':
            !!sw&&!!top&&swTx.indexOf(String(top.n)+' plotted')>=0,
          'and following it lands exactly the rows it promised':top?(after===top.n):false,
          'no console errors':errAcc.length===0
        },{railAll:A.all,railSum:A.sum,railFams:A.fams,plotted:now,
           missBoth:C.missBoth,missX:C.missX,missY:C.missY,
           offs:offs.map(function(o){return (o.x?'x:':'y:')+o.m+'='+o.n;}),
           sw:swTx,after:after,note:ndTx.slice(0,200),cleared:cleared});
      })();
      // -- case i51_ddp_stored (item 51, owner 2026-10-20: "DD from peak doesnt work on the compare
      //    scatter plot" / "the WF / LB are just periods of time ... DD% should have the same").
      //    The engine now measures the percent per stretch on a valued daily series and writes it
      //    in two places (augur_engine/stretch_dd.py, landed 2026-10-25): inside each per-stretch
      //    block, and under validate.dd_pct for the backfill of older runs. Without reading both,
      //    440 backfilled runs would carry a figure this page never shows.
      __B(161)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        // RUNS SHAPED LIKE THE REAL ONES: a validate block with its lockbox door index, a whole-run
        //   curve and a walk-forward test curve - the only curves a run saves. No lockbox-only and
        //   no walk-forward+lockbox curve, because no real run document has either.
        var cum=[0];for(var i=1;i<=200;i++)cum.push(cum[i-1]+((i%9)?260:-900)+i);
        function base(id){var A=dfxClone(FIX);A.id=id;A.strategy='DDPFAM_1_0.py';A.starred=false;
          A.equity={cum:cum.slice(),final:cum[cum.length-1],n:cum.length};
          A.validate=A.validate||{};
          A.validate.equity=cum.slice();
          A.validate.lb_idx=150;
          A.validate.wf_oos={equity:{cum:cum.slice(60,150)},from:'2016-01-04',to:'2025-01-02',trades:400};
          return A;}
        function gv(extra){var o={span:['2010-01-04','2026-01-02'],wf_range:['2016-01-04','2025-01-02'],
          lockbox_from:'2025-01-02',chosen:{},candidates:[],tilts:[],hybrids:[],gates:[],windows:{}};
          Object.keys(extra||{}).forEach(function(k){o[k]=extra[k];});return o;}
        function blk(x){var b={num_trades:400,total_pnl:40000,max_drawdown:-9000,profit_factor:1.4,
          win_rate:44,sharpe:1.1,sortino:1.6,avg_pnl:100,avg_loss:-300};
          Object.keys(x||{}).forEach(function(k){b[k]=x[k];});return b;}
        // A: nothing stored - the curve path alone, which is where the matrix comes from
        var A=base(951001);
        // B: the per-stretch block carries the engine's own percent on the tick with no curve
        var B=base(951002);B.gate_validate=gv({ungated_wf_lb:blk({dd_pct_peak:12.5,dd_usd:-9000,dd_marked:true}),
          ungated_full:blk({total_pnl:52000,dd_pct_peak:31.25,dd_usd:-9000,dd_marked:true})});
        // C: nothing in the block, the figure under validate.dd_pct - the BACKFILL path for the 440
        //    older runs. Keyed is / wf / lb / wf_lb / full, and "marked" here, not "dd_marked".
        var C=base(951003);C.gate_validate=gv({ungated_wf_lb:blk({})});
        C.validate.dd_pct={is:null,wf:null,lb:null,
          wf_lb:{dd_pct_peak:18.75,dd_usd:-9000,marked:true},
          full:{dd_pct_peak:26.21,dd_usd:-11000,marked:true}};
        C.validate.dd_pct_src={start_usd:100000,day_rule:'session close',repro:'exact'};
        // D: the engine says this stretch could NOT be valued to market - a figure that must be refused
        var D=base(951004);D.gate_validate=gv({ungated_wf_lb:blk({dd_pct_peak:99.9,dd_usd:-9000,dd_marked:false})});
        D.validate.dd_pct={wf_lb:{dd_pct_peak:88.8,dd_usd:-9000,marked:false}};
        var W=dfxWin([A,B,C,D]);
        // RAW PROFIT ACROSS, because a dot needs BOTH axes and money is the one measure that POOLS:
        //   the pooled walk-forward+lockbox block has a total_pnl, while its Sortino is read off a
        //   curve cut at the walk-forward door - a door this app deliberately does not save (the
        //   v73.771 withdrawal), so SORTINO is null on that tick for every run row and no dot could
        //   appear whatever DD % said. Measured: with SORTINO across, all four runs dashed there. The
        //   EXPLORE table has no DD % column at all - measured: its 26 headers run RANK ... DRAWDOWN,
        //   DD5, TRADES, the one of the four numbers it never shows - so the dot's own hover is the
        //   only place this figure can be read, which is what the DD % axis case at 355 reads too.
        function P(segs){return {c2Screen:'explore',resSrc:'all',resAxis:'ddp',resXAxis:'raw',
          resSegs:segs,resMarks:'dot',c2Tbl:true,resCols:'all',c2Month:'all'};}
        function cellOfRun(id){
          var g=[].filter.call(d.querySelectorAll('[data-repoint]'),function(x){
            return String(x.getAttribute('data-repoint')||'')==='runs:'+id;})[0];
          if(!g)return {row:false,v:null,tip:''};
          var t=g.querySelector('title'),tip=dfxN(t?(t.textContent||''):'');
          var m=tip.match(/dd % from peak ([0-9.]+)/i);
          // THE WHOLE TIP: a dot's hover is long (family, run, flags, the four numbers), and the DD %
          //   provenance clause is appended near its end - a 300-character slice cut it off and the
          //   case read an absence that was not there.
          return {row:true,v:(m?m[1]:null),tip:tip};}
        function foldedNote(){var n=r4Note();return n?dfxN(n.textContent):'';}
        var per={},noteWfLb='';
        [['full',['is','wf','lb']],['lb',['lb']],['pre',['is','wf']],['wf',['wf']],
         ['wf_lb',['wf','lb']],['is_lb',['is','lb']],['is',['is']]].forEach(function(p){
          calls.push(doRender(P(p[1]),W));chk(p[0]);
          per[p[0]]={a:cellOfRun(951001),b:cellOfRun(951002),c:cellOfRun(951003),dd:cellOfRun(951004)};
          if(p[0]==='wf_lb')noteWfLb=foldedNote();});
        var num=function(x){return !!(x&&x.v&&/[0-9]/.test(x.v)&&x.v.indexOf('\u2014')<0);};
        var has=function(x,re){return !!(x&&x.tip&&re.test(x.tip));};
        dfxCase('i51_ddp_stored',calls,{
          'the whole-run tick draws all four runs, so the fixture itself is plottable':
            per.full.a.row&&per.full.b.row&&per.full.c.row&&per.full.dd.row,
          'THE BLOCK PATH: a per-stretch dd_pct_peak is read on walk-forward + lockbox, where no row has a curve':
            num(per.wf_lb.b)&&/12\.5/.test(per.wf_lb.b.v),
          'THE BACKFILL PATH: validate.dd_pct is read on that same tick':
            num(per.wf_lb.c)&&/18\.7|18\.8/.test(per.wf_lb.c.v),
          'and both say the engine measured it, not a curve on this page':
            has(per.wf_lb.b,/engine measured/i)&&has(per.wf_lb.c,/engine/i),
          'a stretch the engine could not value to market is refused, not drawn':!num(per.wf_lb.dd),
          'the run with nothing stored still dashes there - this change invents no figure':!num(per.wf_lb.a),
          'and the breakdown names DD % there instead of claiming no drawdown is recorded':
            /no DD % from peak for/.test(noteWfLb)&&noteWfLb.indexOf('no drawdown recorded')<0,
          'on a tick that HAS a curve the engine own figure is preferred to the page curve read':
            num(per.full.a)&&num(per.full.b)&&/31\.2/.test(per.full.b.v)&&per.full.b.v!==per.full.a.v,
          'and the unvalued run falls back to the curve rather than showing its refused figure':
            num(per.full.dd)&&per.full.dd.v===per.full.a.v,
          'no console errors on any of the seven ticks':errAcc.length===0
        },{ticks:Object.keys(per).map(function(k){
             return k+' A='+(num(per[k].a)?per[k].a.v:'dash')
                     +' B='+(num(per[k].b)?per[k].b.v:'dash')
                     +' C='+(num(per[k].c)?per[k].c.v:'dash')
                     +' D='+(num(per[k].dd)?per[k].dd.v:'dash');}),
           noteWfLb:noteWfLb.slice(0,320),
           wfLbTipA:(per.wf_lb.a.tip||'').slice(0,200),
           wfLbTipB:(per.wf_lb.b.tip||'').slice(-220),
           errs:errAcc.slice(0,2)});
      })();
      // -- case d1_rail_all (owner 2026-10-27: "STRATEGY selector: add untag-all/none button").
      //    Every ticking rail on this board, not just the one he happened to name.
      __B(162)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function rails(){var o={};
          [].forEach.call(d.querySelectorAll('[data-refiltall]'),function(b){
            o[b.getAttribute('data-refiltall')]={lit:/color-mix/.test(b.getAttribute('style')||''),
              txt:dfxN(b.textContent),btn:b};});
          return o;}
        function pref(){try{var ap=JSON.parse(w.eval("localStorage.getItem('augurPrefs')||'{}'"))||{};
            var rf=ap.resFilt;
            return (rf&&typeof rf==='object'&&!Array.isArray(rf))?rf:(JSON.parse(rf||'{}')||{});}
          catch(e){return {};}}
        // THE FILTERS SHEET: on EXPLORE these rails live inside it (measured - the default board
        //   renders no [data-refilt] at all), which is the other half of the owner's complaint: the
        //   only way back from a tick was a control two panels deep.
        var P={c2Screen:'explore',resLvl:'sweep',resAxis:'roc30',resXAxis:'ddp',c2Tbl:true,c2Sheet:'filters'};
        // (i) nothing ticked anywhere: every rail carries ALL, and ALL is lit
        calls.push(doRender(P,EMPTY_WIN));chk('open');
        var A=rails();
        var keys=Object.keys(A);
        // (ii) a value ticked on one rail AND a strategy picked: ALL goes dark on that rail only
        var P2=JSON.parse(JSON.stringify(P));
        P2.resFilt={tone:['champ'],run:['rf'],fam:['NOISE']};
        calls.push(doRender(P2,EMPTY_WIN));chk('ticked');
        var B=rails();
        // (iii) clicking ALL on the tone rail drops tone and NOTHING else
        var cleared=null;
        if(B.tone&&B.tone.btn&&B.tone.btn.onclick){B.tone.btn.onclick();
          var f=pref();
          cleared={tone:(f.tone||null),run:((f.run||[])[0]||null),fam:((f.fam||[])[0]||null),
                   lit:((rails().tone||{}).lit)};}
        dfxCase('d1_rail_all',calls,{
          'every ticking rail on this board carries an ALL button':
            keys.length>=2&&keys.indexOf('tone')>=0&&keys.indexOf('run')>=0,
          'each one reads ALL':keys.every(function(k){return /ALL/.test(A[k].txt);}),
          'and is lit while its own rail holds nothing':keys.every(function(k){return A[k].lit===true;}),
          'a value ticked puts that rail ALL out':B.tone&&B.tone.lit===false,
          'a value ticked on the other rail puts its ALL out too':!!B.run&&B.run.lit===false,
          'clicking ALL empties its own rail':!!cleared&&!cleared.tone,
          'and leaves the other rail and the strategy pick untouched':
            !!cleared&&cleared.run==='rf'&&cleared.fam==='NOISE',
          'and that rail then reads as ALL again':!!cleared&&cleared.lit===true,
          'no console errors':errAcc.length===0
        },{rails:keys,A:keys.map(function(k){return k+(A[k].lit?':lit':':dark');}),
           B:Object.keys(B).map(function(k){return k+(B[k].lit?':lit':':dark');}),
           cleared:cleared,errs:errAcc.slice(0,2)});
      })();
      // -- case e1_axis_outlier (owner 2026-10-27: "SCATTER broken: Sortino vs ROC%/yr all dots
      //    squashed in a corner, x axis to 10,104%"). The fit had no outlier handling at all, and
      //    VALUE ZOOM - the one control that ever trimmed it - was deleted 2026-08-19.
      __B(163)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        // LANE RECORDS, because they are the rows the owner's own board is mostly made of and the
        //   two figures this case needs - a Sortino and a ROC - are the ones a record always saves.
        //   ROC @ $30K DD is read straight off the record, so no derivation is in the way.
        function rec(i,roc,so){return {id:'e1r'+i,timestamp:'2026-10-02 10:00',lane:'LANE-UNDER-TEST',
          host:'TESTBOX',strategy:'e1probe',family:'ZAXIS',instrument:'NQ',timeframe:'2m',
          trades:200,roc30k:roc,sortino:so,dd5:8000,one_episode:false,start_usd:100000,
          win_start:'2021-01-01',win_end:'2024-01-01',years:3.0,where:'lane',stage:'WF'};}
        var BODY=[];for(var i=0;i<10;i++)BODY.push(rec(i,10+i*2,1+i*0.1));
        var FAR=rec(99,9440,2.6);              // his own board's shape: one row three orders out
        function win(rows){return dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify(rows)+",at:Date.now()};"
          +"window._reMonKey='all';");}
        function P(zoom){var o={c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',
          resXAxis:'roc30',resFilt:{fam:['ZAXIS']},resMarks:'dot',c2Tbl:true,resCols:'all'};
          if(zoom)o.resZoom=zoom;return o;}
        function read(){
          var gs=[].filter.call(d.querySelectorAll('[data-repoint]'),function(g){return true;});
          var xs=[],far=null;
          gs.forEach(function(g){
            var c=g.querySelector('circle[r]');
            var cx=c?+(c.getAttribute('cx')||0):null;
            var t=g.querySelector('title'),tip=dfxN(t?(t.textContent||''):'');
            if(cx!=null)xs.push(cx);
            if(/9,?440/.test(tip))far={cx:cx,tip:tip,
              ring:!!g.querySelector('circle[stroke-dasharray="2.4,2"]')};});
          // the x tick labels, left to right
          var tk=[].map.call(d.querySelectorAll('text[text-anchor="middle"]'),function(x){
            return (x.textContent||'').trim();}).filter(function(s){return /[0-9]/.test(s);});
          var pinTip=(function(){var q=d.querySelector('[data-renote] .rx-inf');if(q)return /off the scale/.test(q.textContent)?dfxN(q.textContent):'';var s=[].filter.call(d.querySelectorAll('span[title]'),function(x){
              return /off the scale/.test(x.textContent||'');})[0];
            return s?dfxN(s.getAttribute('title')||''):'';})();
          var note=(function(){var q=d.querySelector('[data-renote] .rx-inf');if(q)return dfxN(q.textContent);var c=[].filter.call(d.querySelectorAll('div'),function(x){
              return /rows? on this chart/.test(x.textContent||'');});
            c.sort(function(a,b){return (a.textContent||'').length-(b.textContent||'').length;});
            return c.length?dfxN(c[0].textContent):'';})();
          xs.sort(function(a,b){return a-b;});
          var chip=(function(){var b=d.querySelector('[data-rezoom]');
            var o=d.querySelector('[data-reoffn]');   // the switch stands on the strip, the count with the key (12-25)
            return b?{to:b.getAttribute('data-rezoom'),on:b.getAttribute('aria-checked')==='true',tx:dfxN(b.textContent||'')+' '+(o?dfxN(o.textContent||''):''),tip:dfxN(b.getAttribute('title')||'').slice(0,500)}:null;})();
          return {n:gs.length,far:far,chip:chip,ticks:tk.slice(0,14),note:note.slice(0,420),pinTip:pinTip.slice(0,400),
                  spread:(xs.length>1)?(xs[xs.length-1]-xs[0]):0,
                  bodySpread:(xs.length>2)?(xs[xs.length-2]-xs[0]):0,
                  pin:w.eval('JSON.stringify(window._rePin||null)')};}
        // (i) ELEVEN ROWS, DEFAULT: the axis covers every dot, so nothing is on an edge.
        calls.push(doRender(P(),win(BODY.concat([FAR]))));chk('eleven default');
        var D=read();
        // (ii) THE SAME ELEVEN WITH THE TRIM ON: yesterday's behaviour, now opt-in.
        calls.push(doRender(P('mid'),win(BODY.concat([FAR]))));chk('eleven zoomed');
        var A=read();
        // (iii) FIVE ROWS, one of them far, trim on: too thin to trim, so the plain fit stands
        calls.push(doRender(P('mid'),win(BODY.slice(0,4).concat([FAR]))));chk('five');
        var B=read();
        // (iii) AN ORDINARY BOARD, no far row at all: nothing may be trimmed, pinned or marked.
        //   Re-scaling a board nobody complained about would be a worse fault than the one being
        //   fixed, and at a three-times disparity this rule DID fire on an ordinary board.
        calls.push(doRender(P('mid'),win(BODY)));chk('plain');
        var C=read();
        var maxTick=function(t){var m=0;t.forEach(function(s){var v=parseFloat(String(s).replace(/[^0-9.\-]/g,''));
          if(isFinite(v)&&Math.abs(v)>Math.abs(m))m=v;});return m;};
        dfxCase('e1_axis_outlier',calls,{
          // THE TRIM IS THE DEFAULT AGAIN (default 11-06, opt-in 11-07 morning, default 11-07
          //   afternoon - and each move had a reason in the data). It came out when the one
          //   extreme row was deleted; it goes back because the owner's whole-board view carries
          //   362 records whose DD % from peak runs 100% to 690% - correct readings of strategies
          //   that lost more than the account began with, unbounded by nature, and enough of them
          //   to flatten every other dot. So the DEFAULT block pins the trimmed state, and what
          //   neither state may ever do is drop a row.
          'BY DEFAULT: all eleven rows are drawn and the axis does NOT stretch out to the far one':
            D.n===11&&!!D.far&&Math.abs(maxTick(D.ticks))<2000,
          'by default the far row is pinned at the edge and ringed, so its place is visibly not its figure':
            !!D.far&&D.far.ring===true&&D.far.cx>=930&&String(D.pin||'').indexOf('"x":[]')<0,
          'and the chip counts the ROWS off the scale, not the dots on the chart':
            !!D.chip&&/1 OFF SCALE/.test(D.chip.tx),
          'and the chip offers the full range back, so no row is ever only reachable by guessing':
            !!D.chip&&D.chip.to==='all'&&D.chip.on&&/ZOOM TO MIDDLE/i.test(D.chip.tx),
          'the chip also says why there is no log scale, rather than leaving it a silent omission':
            !!D.chip&&/negative/.test(D.chip.tip),
          'WITH THE TRIM ON: all eleven rows are still drawn - the far one is never dropped':A.n===11&&!!A.far,
          'and the axis then does NOT reach out to the far row':Math.abs(maxTick(A.ticks))<2000,
          'and the chip offers the full range back':
            !!A.chip&&A.chip.to==='all'&&A.chip.on&&/ZOOM TO MIDDLE/i.test(A.chip.tx),
          'and it counts the ROWS off the scale, not the dots on the chart (it printed the dot count until 11-06)':
            !!A.chip&&/1 OFF SCALE/.test(A.chip.tx),
          'and the ten rows that belong together spread across the plot instead of one corner':
            A.bodySpread>300,
          'the far row is drawn at the right-hand edge':!!A.far&&A.far.cx>=930,
          'it wears the dashed ring that says its position is not its figure':!!A.far&&A.far.ring===true,
          'its hover says it is off the scale and gives the real figure':
            !!A.far&&/OFF THE SCALE/.test(A.far.tip)&&/9,?440/.test(A.far.tip),
          'the line by the chart counts it, and its hover names it with the real figure':
            /1 off the scale across/.test(A.note)
            &&/9,?440/.test(A.pinTip||''),
          'and the page records which rows were pinned':/9440|9,440/.test(String(A.pin||'')),
          'FIVE ROWS: the plain fit stands, nothing is pinned, nothing is marked':
            B.n===5&&!!B.far&&B.far.ring===false&&Math.abs(maxTick(B.ticks))>2000,
          'AN ORDINARY BOARD IS LEFT ALONE EVEN WITH THE TRIM ON: nothing trimmed, nothing pinned, nothing marked':
            C.n===10&&String(C.pin||'').indexOf('"x":[]')>=0&&String(C.pin||'').indexOf('"y":[]')>=0
            &&C.note.indexOf('off the scale')<0&&!C.pinTip,
          'no console errors':errAcc.length===0
        },{n:A.n,dflt:{n:D.n,ring:(D.far?D.far.ring:null),ticks:D.ticks.slice(0,6),chip:(D.chip?D.chip.tx:null),pin:String(D.pin||'').slice(0,60)},plain:{n:C.n,pin:String(C.pin||'').slice(0,80),ticks:C.ticks.slice(0,6)},ticks:A.ticks,bodySpread:Math.round(A.bodySpread),spread:Math.round(A.spread),
           farCx:(A.far?Math.round(A.far.cx):null),farRing:(A.far?A.far.ring:null),
           note:A.note.slice(0,240),pinTip:(A.pinTip||'').slice(0,200),pin:String(A.pin||'').slice(0,200),
           five:{n:B.n,ticks:B.ticks.slice(0,8),farRing:(B.far?B.far.ring:null)},
           errs:errAcc.slice(0,2)});
      })();
      // -- case c1_rec_gaps (owner 2026-10-27: "COMPARE/EXPLORE TABLE: many '-' gaps in MAR/ROC
      //    cols - find why"). Mostly by construction, and three real faults underneath it.
      __B(164)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function rec(o){var r={id:'c1'+(o.id||''),timestamp:'2026-10-02 10:00',lane:'LANE-UNDER-TEST',
          host:'TESTBOX',strategy:'c1probe',family:'ZGAP',instrument:'NQ',timeframe:'2m',
          where:'lane',stage:'WF',start_usd:100000};
          Object.keys(o).forEach(function(k){r[k]=o[k];});return r;}
        // A: the common shape - the four numbers and nothing else
        var A=rec({id:'a',roc30k:25,sortino:1.5,dd5:8000,ddpct:12,one_episode:false});
        // B: the rare shape - net, a dollar drawdown and a window, and NO roc30k of its own
        var B=rec({id:'b',sortino:1.4,dd5:9000,net_usd:60000,max_dd_usd:20000,
                   win_start:'2021-01-01',win_end:'2024-01-01',years:3.0,trades:300});
        // C: a whole-run record - its net belongs to no single stretch column
        var C=rec({id:'c',stage:'full',roc30k:31,sortino:2.0,dd5:7000,net_usd:90000,
                   max_dd_usd:30000,win_start:'2020-01-01',win_end:'2026-01-01',years:6.0,trades:400});
        var W=dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify([A,B,C])+",at:Date.now()};"
          +"window._reMonKey='all';");
        function P(segs){return {c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',
          resXAxis:'roc30',resSegs:segs,resFilt:{fam:['ZGAP']},resMarks:'dot',c2Tbl:true,resCols:'all'};}
        function cells(idTail){
          var tr=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){
            return (t.textContent||'').indexOf('c1probe')>=0
              &&(t.getAttribute('data-rerow')||'').indexOf('recs:')===0;});
          // the three rows come out in the order they were given, so pick by index
          tr=tr[idTail];
          if(!tr)return null;
          var tb=tr.closest('table');
          var hd=[].map.call(tb.querySelectorAll('thead th'),function(x){return (x.textContent||'').trim();});
          var out={};
          ['MAR','ROC % / YR','ROC @ $30K DD','TOTAL','DRAWDOWN','DD5','SORTINO','TRADES'].forEach(function(nm){
            var ix=-1;hd.forEach(function(h,n){if(h===nm&&ix<0)ix=n;});
            if(ix<0){out[nm]='NO COLUMN';return;}
            var c=tr.cells[ix],sp=c?c.querySelector('span[title]'):null;
            out[nm]={v:c?dfxN(c.textContent):null,
                     tip:(sp?dfxN(sp.getAttribute('title')||''):(c?dfxN(c.getAttribute('title')||''):'')).slice(0,900)};});
          return out;}
        var dash=function(o){return !!(o&&o.v&&o.v.indexOf('\u2014')>=0);};
        var num=function(o){return !!(o&&o.v&&/[0-9]/.test(o.v)&&o.v.indexOf('\u2014')<0);};
        calls.push(doRender(P(['wf']),W));chk('wf');
        var cA=cells(0),cB=cells(1);
        calls.push(doRender(P(['is','wf','lb']),W));chk('all three');
        var cA3=cells(0),cC3=cells(2);
        dfxCase('c1_rec_gaps',calls,{
          'all three records build rows':!!cA&&!!cB&&!!cC3,
          'THE COMMON RECORD: ROC @ $30K DD is there - it is the one figure every record carries':
            num(cA['ROC @ $30K DD']),
          'and MAR is a dash, which is correct: a record states no net, no worst drawdown and no window':
            dash(cA['MAR']),
          'and that dash now says so in the record own terms, not "never measured for this row"':
            /lane record carries the four numbers/.test(cA['MAR'].tip)
            &&cA['MAR'].tip.indexOf('never measured for this row')<0,
          'ROC % / YR dashes with the record reason too, naming the measure a record does carry':
            dash(cA['ROC % / YR'])&&/different measure/.test(cA['ROC % / YR'].tip)
            &&/ROC at a \$30k drawdown/.test(cA['ROC % / YR'].tip),
          'THE RARE RECORD with a net, a drawdown and a window is PLACED on ROC @ $30K DD, not dashed':
            num(cB['ROC @ $30K DD']),
          'and its MAR is placed too, from the same three figures':num(cB['MAR']),
          'A WHOLE-RUN RECORD prints its net in TOTAL when all three stretches are ticked':
            num(cC3['TOTAL']),
          'and a one-stretch record still shows its own money there':num(cA3['TOTAL'])||dash(cA3['TOTAL']),
          'no console errors':errAcc.length===0
        },{A:{mar:cA['MAR'],roc:cA['ROC % / YR'],roc30:cA['ROC @ $30K DD'],tot:cA['TOTAL']},
           B:{roc30:cB['ROC @ $30K DD'],mar:cB['MAR']},
           C3:{tot:cC3['TOTAL'],roc30:cC3['ROC @ $30K DD']},
           errs:errAcc.slice(0,2)});
      })();
      // -- case i54_pnl_overlay (board 54: one P&L chart under the scatter with every dot's curve
      //    overlaid). Drawn as cv[i]-cv[0] because the saved curves do NOT start at zero.
      __B(165)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function box(){
          var b=d.querySelector('[data-recurvebox]');
          if(!b)return null;
          var sv=b.querySelector('svg[data-recurvesvg]');
          var ps=sv?[].slice.call(sv.querySelectorAll('path[data-recurve]')):[];
          var zl=null;
          if(sv)[].forEach.call(sv.querySelectorAll('line'),function(l){
            if((l.getAttribute('stroke-width')||'')==='1.3')zl=+l.getAttribute('y1');});
          return {box:b,svg:sv,paths:ps,zero:zl,txt:dfxN(b.textContent||''),
            tip:dfxN(((b.querySelector('span[title]')||{}).getAttribute?b.querySelector('span[title]').getAttribute('title'):'')||'')};}
        function firstY(p){var m=/^M\s*([-\d.]+)\s+([-\d.]+)/.exec(p.getAttribute('d')||'');return m?+m[2]:null;}
        // RUNS SHAPED LIKE THE REAL ONES, and each curve STARTS AT A DIFFERENT HEIGHT (+0, +85900,
        //   +800, -1500 - the real starting values measured on his board), which is what makes the
        //   zero-start assertion below mean something: drawn raw, these four would sit miles apart.
        var cum=[0];for(var i=1;i<=200;i++)cum.push(cum[i-1]+((i%9)?260:-900)+i);
        function base(id,off,so){var A=dfxClone(FIX);A.id=id;A.strategy='PNLFAM_1_0.py';A.starred=false;
          var c=cum.map(function(v){return v+off;});
          A.equity={cum:c.slice(),final:c[c.length-1],n:c.length};
          A.validate=A.validate||{};A.validate.equity=c.slice();A.validate.lb_idx=150;
          A.validate.sortino=so;
          return A;}
        var W1=dfxWin([base(954001,0,1.6),base(954002,85900,1.9),
                       base(954003,800,1.2),base(954004,-1500,0.9)]);
        var P={c2Screen:'explore',resAxis:'so',resXAxis:'dd',resSegs:['is','wf','lb'],c2Tbl:true};
        calls.push(doRender(P,W1));chk('open');
        var A=box();
        // the chart must sit BELOW the drag handle, which still belongs to the scatter it resizes
        var order=null;
        if(A&&A.box){var hh=d.querySelector('[data-rechh="board"]');
          if(hh)order=(hh.compareDocumentPosition(A.box)&Node.DOCUMENT_POSITION_FOLLOWING)?'after':'before';}
        var zeroStart=(A&&A.paths.length&&A.zero!=null)
          ?A.paths.every(function(p){var y=firstY(p);return y!=null&&Math.abs(y-A.zero)<0.6;}):null;
        // the highlight is an ATTRIBUTE change, so read the attribute back
        var hl=null;
        if(A&&A.paths.length){var k=A.paths[0].getAttribute('data-recurve');
          var rest=A.paths[0].getAttribute('stroke-opacity');
          w.eval("window._reSetHL("+JSON.stringify(k)+",true)");
          var lit=d.querySelector('path[data-recurve="'+k.replace(/"/g,'\\"')+'"]');
          var on={o:lit?lit.getAttribute('stroke-opacity'):null,w:lit?lit.getAttribute('stroke-width'):null};
          w.eval("window._reSetHL("+JSON.stringify(k)+",false)");
          lit=d.querySelector('path[data-recurve="'+k.replace(/"/g,'\\"')+'"]');
          hl={rest:rest,on:on,back:lit?lit.getAttribute('stroke-opacity'):null};}
        // a LANE-RECORD board: records save no curve at all, so the chart must say so by count
        var W=dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify([
          {id:'p54a',timestamp:'2026-10-02 10:00',lane:'LANE-UNDER-TEST',host:'TESTBOX',strategy:'p54',
           family:'ZPNL',instrument:'NQ',timeframe:'2m',where:'lane',stage:'WF',start_usd:100000,
           roc30k:25,sortino:1.5,dd5:8000,ddpct:12},
          {id:'p54b',timestamp:'2026-10-02 11:00',lane:'LANE-UNDER-TEST',host:'TESTBOX',strategy:'p54',
           family:'ZPNL',instrument:'NQ',timeframe:'2m',where:'lane',stage:'WF',start_usd:100000,
           roc30k:19,sortino:1.1,dd5:9000,ddpct:15}])+",at:Date.now()};window._reMonKey='all';");
        calls.push(doRender({c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',resXAxis:'roc30',
          resSegs:['wf'],resFilt:{fam:['ZPNL']},resMarks:'dot',c2Tbl:true},W));chk('records');
        var Rb=box();
        dfxCase('i54_pnl_overlay',calls,{
          'a P&L chart is drawn under the scatter':!!A&&!!A.svg,
          'and it sits BELOW the chart-height drag handle, which still belongs to the scatter':order==='after',
          'EVERY curve starts on the zero line - the saved curves do not start at zero, so each one is drawn minus its own first point':
            zeroStart===true,
          'more than one curve is overlaid':!!A&&A.paths.length>=2,
          'each curve is tagged with its own row, so a hover can find it':
            !!A&&A.paths.every(function(p){return /.+:.+/.test(p.getAttribute('data-recurve')||'');}),
          'the header counts the dots it drew out of the dots on the chart':!!A&&/\d+ of \d+/.test(A.txt),
          'and names the account the dollars are read at, not a fixed $100k':
            !!A&&/at \$\d+k?/.test(A.tip)&&A.tip.indexOf('fixed')<0,
          'hovering a row raises ITS curve by attribute and putting it back restores the resting value':
            !!hl&&hl.on.o==='1'&&+hl.on.w>+(hl.rest||0)&&hl.back===hl.rest,
          'A RECORD-ONLY BOARD: records save no curve, and the chart says so with a count and a reason':
            !!Rb&&/0 of 2/.test(Rb.txt)&&/2 have no line for the walk-forward/.test(Rb.tip),
          'and it draws no curves there rather than inventing any':!!Rb&&Rb.paths.length===0,
          'no console errors':errAcc.length===0
        },{paths:A?A.paths.length:null,zero:A?A.zero:null,
           firstYs:A?A.paths.slice(0,4).map(firstY):null,order:order,hl:hl,
           txt:A?A.txt.slice(0,260):null,recTip:Rb?Rb.tip.slice(0,300):null,rec:Rb?Rb.txt.slice(0,260):null,errs:errAcc.slice(0,2)});
      })();
      // -- case a5_record_stage (owner #179 via MANAGER, 2026-11-06: "PROFIT STAGE pill hides
      //    preWF / preLB / FULL / forward lane records. Default ALL STAGES, every stage
      //    selectable, never drop a row for stage"). PROFIT STAGE had three buttons for the seven
      //    stamps on this board, so four of them - the biggest included - had no button at all.
      __B(166)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function rec(id,stg){return {id:id,timestamp:'2026-10-02 10:00',lane:'LANE-UNDER-TEST',
          host:'TESTBOX',strategy:'a5probe'+id,family:'ZSTG',instrument:'NQ',timeframe:'5m',
          roc30k:40,sortino:2.2,dd5:9000,ddpct:11,where:'lane',stage:stg,start_usd:100000,
          years:3,trades:300,net_usd:90000};}
        var ROWS=[rec('s1','IS'),rec('s2','preWF'),rec('s3','WF'),rec('s4','preLB'),
                  rec('s5','LB'),rec('s6','FULL'),rec('s7','forward'),rec('s8','ZNEWSTAMP')];
        var W=dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify(ROWS)+",at:Date.now()};window._reMonKey='all';");
        function look(){
          var btns=[].map.call(d.querySelectorAll('[data-resstg]'),function(b){
            // NO BACKSLASH IN THIS FILE'S JS: the probe page is a Python string, so a regex
            //   written here as backslash-s arrives in the browser as something else entirely.
            return {k:b.getAttribute('data-resstg'),tx:dfxN(b.textContent||'')};});
          var names=[].map.call(d.querySelectorAll('[data-repoint]'),function(g){
            var t=g.querySelector('title');return dfxN(t?(t.textContent||''):'');});
          // THE NOTE HAS ITS OWN BOX. body.textContent on this page includes the inline script,
          //   so a regex over it finds the SOURCE of the line rather than the line - which is what
          //   this case reported on its first run. Every other case reads [data-redetbox].
          var box=d.querySelector('[data-redetbox]'),note=box?dfxN(box.textContent||''):'';
          var ctl=!!d.querySelector('[data-regrp="STAGE"]');
          // a record's hover upper-cases its stage, so the search is upper-cased too
          var up=names.map(function(n){return String(n).toUpperCase();});
          return {keys:btns.map(function(b){return b.k;}),labels:btns.map(function(b){return b.tx;}),
                  nDots:names.length,names:names,
                  has:function(s){var S=String(s).toUpperCase();
                    return up.filter(function(n){return n.indexOf(S)>=0;}).length;},
                  held:(note.match(/STAGE is holding back [^.;]*/)||[''])[0],
                  hasCtl:ctl};}
        var base={c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',resXAxis:'roc30',
                  resFilt:{fam:['ZSTG']},resMarks:'dot',c2Tbl:true};
        calls.push(doRender(base,W));chk('default');
        var A=look();
        // ONE STAGE SELECTOR (board 409, owner 12-28): IS / WF / LB / FORWARD set the money columns and pick the chat tests
        function pick(st){calls.push(doRender(Object.assign({},base,{resStg:st}),W));chk(st.join('+'));return look();}
        var B=pick(['is','wf']),L=pick(['lb']),F=pick(['fwd']);
        dfxCase('a5_record_stage',calls,{
          'one STAGE selector, and no RECORD STAGE or PROFIT STAGE beside it':A.hasCtl&&!d.querySelector('[data-regrp="RECORD STAGE"],[data-regrp="PROFIT STAGE"]'),
          'it offers IS, WF, LB and FORWARD':A.keys.join()==='is,wf,lb,fwd',
          'BY DEFAULT every stage is shown - all eight records are on the chart':A.nDots===8,
          'by default nothing is held back, so no line claims otherwise':A.held==='',
          'IS + WF: IS, preWF, WF and preLB, nothing else':B.nDots===4&&B.has(' PREWF ')===1&&B.has(' PRELB ')===1&&B.has(' FULL ')===0&&B.has('ZNEWSTAMP')===0,
          'and the note counts the four held back':/holding back 4 chat tests/.test(B.held),
          'LB: the lockbox record alone, seven counted':L.nDots===1&&/holding back 7 chat tests/.test(L.held),
          'FORWARD: the forward record alone, seven counted':F.nDots===1&&F.has(' FORWARD ')===1&&/holding back 7 chat tests/.test(F.held),
          'no console errors':errAcc.length===0
        },{keys:A.keys,labels:A.labels,nA:A.nDots,nB:B.nDots,held:B.held.slice(0,200),
           aHeld:A.held.slice(0,120),errs:errAcc.slice(0,2)});
      })();
      // -- case a6_record_details (owner #190.2 via MANAGER, 2026-11-07: lane/lab rows "have no
      //    run number; clicking does nothing"). A run row opens its report; a record row was the
      //    end of the road. Plus #190.3: the owner read ROC % / YR 113-136 beside a stored roc30k
      //    of 70-78 and took one for the other, so the card must name both and the difference -
      //    LABELLED, never equalised, because they answer different questions.
      __B(167)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        var ROWS=[{id:'a6rec1',timestamp:'2026-11-03 14:22:07',lane:'CUSTOM-ML',host:'TESTBOX',
          strategy:'runner_target_r1 NOISE382 RUNNER_H',family:'ZDET',instrument:'NQ',timeframe:'5m',
          roc30k:43.4,sortino:1.874,dd5:12345,ddpct:17.5,where:'lane',stage:'preWF',
          start_usd:100000,years:9.741,trades:1480,net_usd:1203020,max_dd_usd:88000,
          win_start:'2016-01-04',win_end:'2025-10-31',one_episode:false,gross_pt:3.41,cost_pt:1.02,
          ledger_row:'LEDGER 2026-11-03 custom-ml runner targets r1',sha:'abc123def4567890',
          run_id:'',note:'A lab screen of runner targets on the NOISE 382 legs.'}];
        var W=dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify(ROWS)+",at:Date.now()};window._reMonKey='all';");
        calls.push(doRender({c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',
          resXAxis:'roc30',resFilt:{fam:['ZDET']},resMarks:'dot',c2Tbl:true},W));
        chk('default');
        var row=d.querySelector('[data-rerecopen]');
        var card=d.querySelector('[data-rerecdet]');
        var shut=!card;
        var ptr=row?/pointer/.test(String(row.getAttribute('style')||'')):false;
        if(row&&row.onclick)row.onclick({stopPropagation:function(){}});
        chk('click');
        card=d.querySelector('[data-rerecdet]');
        var openNow=card?(card.style.display==='table-row'):null;
        var tx=card?dfxN(card.textContent||''):'';
        if(row&&row.onclick)row.onclick({stopPropagation:function(){}});
        var shutAgain=!d.querySelector('[data-rerecdet]');
        var has=function(s){return tx.indexOf(s)>=0;};
        dfxCase('a6_record_details',calls,{
          'THE ROW IS CLICKABLE AT ALL - a lane record row had no handler, which was the whole report':
            !!row&&!!row.onclick&&ptr,
          'the card is CLOSED until it is asked for, so nothing on the board grows by itself':
            shut===true,
          'ONE CLICK OPENS IT and a second click shuts it again':
            openNow===true&&shutAgain===true,
          'it says in the owner own words that there is no run behind this row':
            has('LAB SCREEN - never auto-validated, no past run'),
          'it names WHAT RAN, and the lane and the machine that measured it':
            has('runner target r1')&&has('CUSTOM-ML')&&has('TESTBOX'),
          'it names the STRETCH in the record own word and in plain English':
            has('preWF')&&has('pre-walk-forward'),
          'it gives the window and its length, so a per-year figure can be judged':
            has('2016-01-04')&&has('2025-10-31')&&has('9.74'),
          'THE FOUR NUMBERS ARE PRINTED AS STORED, not re-derived':
            has('43.40')&&has('1.874')&&has('17.50')&&has('12,345'),
          'DD % FROM PEAK says it is not capped at 100, which is the premise this board had to correct':
            new RegExp('NOT capped at 100').test(String((function(){
              var e=[].filter.call(card.querySelectorAll('[title]'),function(x){
                return /NOT capped at 100/.test(String(x.getAttribute('title')||''));});
              return e.length?e[0].getAttribute('title'):'';})())),
          'BOTH ROC MEASURES ARE SHOWN TOGETHER - the 190.3 ask is a label, not a change to either':
            has('ROC % / YR')&&has('ROC @ $30K DD')&&has('DIFFERENT measures'),
          'and neither figure is bent to match the other - the stored 43.4 is still 43.40':
            has('43.40')&&!has('43.4%  ROC % / YR'),
          'it offers the provenance a record really has - ledger row and commit':
            has('LEDGER 2026-11-03')&&has('abc123def456'),
          'and it PROMISES NO PATH IT DOES NOT HAVE, because no record stores one':
            has('stores no prereg or results PATH'),
          'no console errors':errAcc.length===0
        },{ptr:ptr,shut:shut,openNow:openNow,shutAgain:shutAgain,len:tx.length,
           head:tx.slice(0,110),errs:errAcc.slice(0,2)});
      })();
      // -- case b4_table_cut (owner #200 via MANAGER, 2026-11-08: the COMPARE table "gets
      //    truncated arbitrarily vertically"; owner_compare_scatter_raw_missing_1108.webp stops at
      //    row 11 of 24 with nothing under it). No row was ever dropped - the box scrolls - but a
      //    cut edge and the end of the data looked the same, so the list read as complete. The box
      //    now says what is below the edge, and keeps saying it as you scroll until you are there.
      //    The third assertion is the one that keeps this honest: a table whose rows all FIT says
      //    nothing at all, so the line appearing is itself the signal that there is more.
      __B(168)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function rec(i){return {id:'b4cut'+i,timestamp:'2026-11-03 10:00',lane:'LANE-UNDER-TEST',
          host:'TESTBOX',strategy:'b4probe_'+i,family:'ZCUT',instrument:'NQ',timeframe:'5m',
          roc30k:20+i,sortino:1.5,dd5:9000,ddpct:11,where:'lane',stage:'full',start_usd:100000,
          years:3.0,trades:200,win_start:'2023-01-03',win_end:'2026-01-03'};}
        function draw(n){
          var rows=[];for(var i=0;i<n;i++)rows.push(rec(i));
          return dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify(rows)+",at:Date.now()};window._reMonKey='all';");}
        function boxes(){
          return [].filter.call(d.querySelectorAll('[data-rescroll]'),function(b){return b.offsetParent!==null;});}
        function noteOf(b){
          var k=b.getAttribute('data-rescroll')||'';
          var el=b.parentNode?b.parentNode.querySelector('[data-recut=\"'+k+'\"]'):null;
          return el?{shown:el.style.display!=='none',tx:dfxN(el.textContent||'')}:null;}
        // MANY rows: the box must overflow, and the line must name the total and what is below.
        calls.push(doRender({c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',
          resXAxis:'roc30',resFilt:{fam:['ZCUT']},resMarks:'dot',c2Tbl:true},draw(140)));
        chk('many');
        var bs=boxes(),B=bs.length?bs[0]:null;
        var over=B?(B.scrollHeight-B.clientHeight):0;
        if(B&&typeof w._reCutNote==='function')w._reCutNote(B);   // the page writes the line one frame after the draw
        var nMany=B?noteOf(B):null;
        // scroll it to the bottom and ask again: the line has to turn into 'at the end'.
        var atEnd=null;
        if(B&&over>2){B.scrollTop=B.scrollHeight;
          if(typeof w._reCutNote==='function')w._reCutNote(B);
          atEnd=noteOf(B);}
        // FEW rows: nothing is cut, so the line must not be drawn at all.
        calls.push(doRender({c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',
          resXAxis:'roc30',resFilt:{fam:['ZCUT']},resMarks:'dot',c2Tbl:true},draw(2)));
        chk('few');
        var bs2=boxes(),B2=bs2.length?bs2[0]:null;
        if(B2&&typeof w._reCutNote==='function')w._reCutNote(B2);
        var nFew=B2?noteOf(B2):null;
        dfxCase('b4_table_cut',calls,{
          'THE BOX ACTUALLY OVERFLOWS with 140 rows, so this case is testing the cut and not nothing':
            over>2,
          'and it SAYS SO under the table, naming the total and how many are below the edge':
            !!nMany&&nMany.shown&&/^(\d+) rows /.test(nMany.tx)&&(+(/^(\d+) rows /.exec(nMany.tx)[1])>=140)&&/\d+ more below/.test(nMany.tx),
          'scrolled to the bottom it says you are AT THE END, so the line is never stale':
            !!atEnd&&/at the end of the table/.test(atEnd.tx),
          'A TABLE WHOSE ROWS ALL FIT SAYS NOTHING - the line appearing is itself the signal':
            !!nFew&&nFew.shown===false,
          'no console errors':errAcc.length===0
        },{over:over,many:nMany?nMany.tx:'',end:atEnd?atEnd.tx:'',few:nFew?nFew.tx:'(none)',
           nBoxes:bs.length,errs:errAcc.slice(0,2)});
      })();
      // -- case b5_paper_row (owner #206 via MANAGER, 2026-11-09: the CONFIG column "never shows
      //    the config id the Webull row uses", so he has to guess which row is trading his money).
      //    The join is printed only where it is real - see _rePaperLeg in index.html - and the
      //    fourth and fifth assertions are the ones that matter: a run whose paper leg is a GRID
      //    cell gets a sentence saying none of these rows is it, and NO fabricated '#314.n'.
      __B(169)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        var cum=[];for(var i=0;i<160;i++)cum.push(Math.round(i*9+30*Math.sin(i/3)));
        function mk(id,strat){
          var c1={params:{a:1},is_pnl:500,wf_oos_pnl:900,folds_held:6,crowned:true,equity:{cum:cum},
            metrics:{total_pnl:1400,num_trades:300,profit_factor:1.4,win_rate:45,max_drawdown:-120,avg_pnl:4.67},
            cal:{is:{total_pnl:500,num_trades:100,win_rate:44,profit_factor:1.3,max_drawdown:-80,wins:44,losses:56,sharpe:0.9,sortino:1.2},
                 wf:{total_pnl:900,num_trades:200,win_rate:45.5,profit_factor:1.45,max_drawdown:-100,wins:91,losses:109,sharpe:1.1,sortino:1.5},
                 pre:{total_pnl:1400,num_trades:300,win_rate:45,profit_factor:1.4,max_drawdown:-120,wins:135,losses:165,sharpe:1.05,sortino:1.45}}};
          c1.is_rng=c1.cal.is;c1.wf_rng=c1.cal.wf;
          var lite={id:String(id),strategy:strat,starred:0,multiplier:20,instrument:'NQ',timeframe:'5m',
            date_from:'2010-06-07',date_to:'2026-06-29',timestamp:'2026-09-01T00:00:00Z',
            validate:{verdict:'PASS',windows:{optimize:['2010-06-07','2025-06-29'],wf_split:'2016-10-12',lockbox:['2025-06-29','2026-06-29']}}};
          var full=JSON.parse(JSON.stringify(lite));full.selection={candidates:[c1]};
          full.gate_validate={span:['2010-06-07','2026-06-29'],wf_range:['2016-10-12','2025-06-29'],lockbox_from:'2025-06-29'};
          return "runHistory=["+JSON.stringify(lite)+"];window._runFull={};window._runCfg={'"+id+"':"+JSON.stringify(full)
            +"};window._runFullOrder=[];window._runHydrating={};window._c2Open=new Set();window._starRuns=[];";}
        function readRow(id){
          var tr=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){
            return new RegExp('#'+id+' RAW crowned').test(rowTx(t));})[0];
          if(!tr)return {found:false};
          var pid=tr.querySelector('[data-repaperid]'),live=tr.querySelector('[data-repaperlive]'),
              none=tr.querySelector('[data-repapernone]');
          // the row's text WITHOUT its RUN-cell label: since v92.23 every row is numbered (owner rule; #RUN.SET = its R rank
          //   when the ledger rule cannot place it), so that number names the row, it is not a claimed paper set
          var cl=tr.cloneNode(true);[].forEach.call(cl.querySelectorAll('[data-relbl]'),function(e){e.remove();});
          return {found:true,txt:dfxN(tr.textContent||''),txtNoRun:dfxN(cl.textContent||''),
            pid:pid?dfxN(pid.textContent||''):'',pidTip:pid?(pid.getAttribute('title')||''):'',
            live:live?dfxN(live.textContent||''):'',
            none:none?dfxN(none.textContent||''):'',noneTip:none?(none.getAttribute('title')||''):''};}
        function show(id,strat){
          calls.push(doRender({c2Screen:'explore',resSrc:'cfg',resLvl:'all',resShow:'configs',
            resCfgRun:[String(id)],resSegs:['is','wf'],c2Tbl:true,resCols:'all',resView:'one',
            resAxis:'so',resXAxis:'roc30'},mk(id,strat)));
          chk('#'+id);return readRow(id);}
        var A=show(424,'NQDIP_1_0.py');
        var B=show(314,'ORB_3_6_1_0.py');
        dfxCase('b5_paper_row',calls,{
          'the crowned row of run #424 was found at all, so this case is testing something':
            A.found===true,
          'it prints the WEBULL PAPER row text itself, character for character - "#424.1 raw"':
            A.pid==='#424.1 raw',
          'and wears a PAPER mark, so the row trading money is findable without reading a hover':
            A.live==='PAPER',
          'run #314 trades a GRID cell no candidate here is, and the row SAYS SO rather than going quiet':
            B.found===true&&/PAPER SET NOT ON THIS BOARD/.test(B.none)&&/SET 22 of its 382-row/.test(B.noneTip),
          'AND IT INVENTS NO PAPER NUMBER: the paper cell is blank and nothing outside the RUN label reads "#314.<n>"':
            B.found===true&&B.pid===''&&!/#314[.]\d/.test(B.txtNoRun),
          'the hover on #424 says the join is the champion match, not a guess by name':
            /champion/i.test(A.pidTip)&&/150/.test(A.pidTip),
          'no console errors':errAcc.length===0
        },{a:{pid:A.pid,live:A.live,tip:A.pidTip.slice(0,120)},
           b:{none:B.none,tip:B.noneTip.slice(0,140),pid:B.pid},errs:errAcc.slice(0,2)});
      })();
      // -- case a4_short_window (owner 2026-11-06: "idk what that cross is in the upper right.
      //    must be a mistake or outlier"). It was an ORB forward record covering 42 days and six
      //    trades, whose per-year figures are those six weeks multiplied by about nine. The row
      //    stays on the chart and says so.
      __B(170)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function rec(id,fam,yrs){return {id:id,timestamp:'2026-10-02 10:00',lane:'LANE-UNDER-TEST',
          host:'TESTBOX',strategy:'a4probe'+fam,family:fam,instrument:'NQ',timeframe:'5m',
          roc30k:40,sortino:2.2,dd5:9000,ddpct:11,where:'lane',stage:'forward',start_usd:100000,
          years:yrs,trades:(yrs>=1?120:6),win_start:'2026-08-14',win_end:'2026-09-25'};}   // long record >=30 trades: not caught by the thin-trade dimming (652461b0)
        var W=dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify([
          rec('a4short','ZSHORT',0.115),rec('a4long','ZLONG',3.0)])+",at:Date.now()};window._reMonKey='all';");
        calls.push(doRender({c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',
          resXAxis:'ddp',resFilt:{fam:['ZSHORT','ZLONG']},resMarks:'dot',c2Tbl:true,resCols:'all'},W));   // (owner 12-29) under a year no figure per year is made, so an axis that needs none
        function cellTip(fam,nm){var tr=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return dfxN(t.textContent||'').indexOf(fam)>=0;})[0];if(!tr)return null;
          var hs=[].slice.call(tr.closest('table').tHead.rows[0].cells),i=hs.map(function(h){return h.getAttribute('data-recol');}).indexOf(nm),c=tr.cells[i],q=c&&c.querySelector('[title]');
          return c?[dfxN(c.textContent||''),q?q.getAttribute('title'):'']:null;}
        chk('short window');
        var R=(function(){
          var txt=dfxN(d.body.textContent||'');
          // the flag stands in the hover of RUN
          var flags=[].filter.call(d.querySelectorAll('tr[data-rerow]'),function(t){return /SHORT WINDOW/.test(runTip(t));}).map(function(t){return {tip:runTip(t)};});
          var dots=[].map.call(d.querySelectorAll('[data-repoint]'),function(g){
            // A RECORD'S MARK IS NOT A CIRCLE - _reRecMark draws the stretch as its own glyph, and
            //   a forward record is a cross with no fill at all. Take the opacity off whichever
            //   child carries one, fill or stroke.
            var t=g.querySelector('title');
            var c=[].filter.call(g.querySelectorAll('*'),function(e){
              return e.hasAttribute('fill-opacity')||e.hasAttribute('stroke-opacity');})[0];
            return {tip:dfxN(t?(t.textContent||''):''),
                    op:c?String(c.getAttribute('fill-opacity')||c.getAttribute('stroke-opacity')||''):''};});
          return {nFlags:flags.length,tip:flags.length?flags[0].tip:'',
                  nDots:dots.length,
                  // the opacity of each row's own dot. Records are drawn softer than runs to begin
                  //   with, so the test is SHORTER than the other record, not 'under 1'.
                  shortOp:(dots.filter(function(o){return /ZSHORT/.test(o.tip);})[0]||{}).op,
                  longOp:(dots.filter(function(o){return /ZLONG/.test(o.tip);})[0]||{}).op,
                  hasWord:txt.indexOf('SHORT WINDOW')>=0};})();
        dfxCase('a4_short_window',calls,{
          'BOTH rows are on the chart - a window too short to annualise is never a reason to drop a row':
            R.nDots===2,
          'the six-week row is flagged SHORT WINDOW and the three-year row is not':R.nFlags===1,
          'its figures per year dash and say how many days it covers':['ROC % / YR','ROC @ $30K DD'].every(function(n){var c=cellTip('ZSHORT',n);return !!c&&c[0]==='\u2014'&&/^Only 42 days of data, too short/.test(c[1]);}),
          'the three-year row keeps its figure':/^40/.test((cellTip('ZLONG','ROC @ $30K DD')||[''])[0]),
          'the short row is drawn fainter than the other record, so the eye discounts it too':
            R.shortOp!=null&&R.longOp!=null&&+R.shortOp<+R.longOp,
          'no console errors':errAcc.length===0
        },{cells:[cellTip('ZSHORT','ROC % / YR'),cellTip('ZSHORT','ROC @ $30K DD'),cellTip('ZLONG','ROC @ $30K DD')],nFlags:R.nFlags,nDots:R.nDots,shortOp:R.shortOp,longOp:R.longOp,
           tip:R.tip.slice(0,220),errs:errAcc.slice(0,2)});
      })();
      // -- case d1_windowed_default (owner 2026-11-06: "why still laggy"). WINDOWED ROWS is now
      //    ON unless turned off. Every other case pins it off to read whole tables, so this is the
      //    only place the owner's actual default is exercised.
      __B(171)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function chip(){var s=[].filter.call(d.querySelectorAll('[data-revirt]'),function(x){
            return /WINDOWED ROWS/.test(x.textContent||'');})[0];
          return s?dfxN(s.textContent)+' '+(s.getAttribute('aria-checked')==='true'?'ON':'OFF'):null;}
        function rows(){return d.querySelectorAll('tr[data-rerow]').length;}
        // no resVirt in the prefs at all: this is what his browser does on a first visit
        var P0={c2Screen:'explore',resLvl:'all',c2Tbl:true};
        calls.push(doRender(Object.assign({resVirt:undefined},P0)));chk('default');
        var onChip=chip(),onRows=rows();
        // the same board with the switch off, for the row count the window is measured against
        calls.push(doRender(Object.assign({},P0,{resVirt:false})));chk('off');
        var offChip=chip(),offRows=rows();
        // and a row the window left out comes back when asked for by key
        var revealed=null,key=null;
        if(offRows>onRows){
          key=(function(){var ks=[].map.call(d.querySelectorAll('tr[data-rerow]'),function(t){
              return t.getAttribute('data-rerow');});return ks[ks.length-1]||null;})();
          calls.push(doRender(Object.assign({resVirt:undefined},P0)));chk('reveal');
          revealed=w.eval("(function(){try{var k="+JSON.stringify(key)+";"
            +"if(!window._reVReveal)return 'no helper';"
            +"window._reVReveal(k);"
            +"var sel='tr[data-rerow='+JSON.stringify(k)+']';"
            +"return document.querySelector(sel)?'in':'missing';}"
            +"catch(e){return 'ERR '+e;}})()");}
        dfxCase('d1_windowed_default',calls,{
          'with nothing saved, WINDOWED ROWS is ON - the owner stops paying for the whole table':
            // NO BACKSLASH IN THIS FILE'S JS: the probe page is a Python string, so a regex
            //   written here as backslash-b arrives in the browser as a backspace character
            //   and matches nothing - which is what both of these did on their first run.
            String(onChip||'').indexOf('ON')>=0,
          'and turning it off is still offered and still works':
            String(offChip||'').indexOf('OFF')>=0,
          'the windowed table really does hold fewer rows than the board has':
            offRows>0&&onRows>0&&onRows<offRows,
          'and a row outside the window can still be brought back by its key, so a click on a dot finds it':
            revealed===null||revealed==='in',
          'no console errors':errAcc.length===0
        },{onChip:onChip,offChip:offChip,onRows:onRows,offRows:offRows,key:key,
           revealed:revealed,errs:errAcc.slice(0,2)});
      })();
      // -- case e3_label_pile (owner 2026-11-06, from his own screenshot: ORB 121, 131 and 133
      //    written over each other beside the dots). Twelve records are placed closer together
      //    than a label is tall; no two names may share a pixel, and the DOTS must still sit
      //    exactly where their figures put them - only a name is allowed to move.
      __B(172)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        // roc30k barely moves and sortino barely moves, so every dot lands in one small cluster -
        //   the shape of the owner's ORB pile, which the coincident-point stack never caught
        //   because the dots are NEAR each other rather than ON each other.
        function rec(i,fam){return {id:'e3r'+i,timestamp:'2026-10-02 10:00',lane:'LANE-UNDER-TEST',
          host:'TESTBOX',strategy:'e3probe'+fam,family:fam,instrument:'NQ',timeframe:'2m',
          roc30k:30+i*0.12,sortino:2+i*0.012,dd5:8000,ddpct:12,where:'lane',stage:'WF',
          start_usd:100000};}
        var ROWS=[];for(var i=0;i<12;i++)ROWS.push(rec(i,(i%2)?'ZPILEA':'ZPILEB'));
        var W=dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify(ROWS)
          +",at:Date.now()};window._reMonKey='all';");
        calls.push(doRender({c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',
          resXAxis:'roc30',resFilt:{fam:['ZPILEA','ZPILEB']},resMarks:'dot',c2Tbl:true},W));
        chk('pile');
        var R=(function(){
          var pts=d.querySelectorAll('[data-repoint]');
          var svg=pts.length?pts[0].ownerSVGElement:null;
          var txt=svg?[].filter.call(svg.querySelectorAll('text'),function(t){
            return /^ZPILE[AB] \d+$/.test((t.textContent||'').trim());}):[];
          var box=txt.map(function(t){var b=t.getBBox();
            return {x:b.x,y:b.y,w:b.width,h:b.height,t:(t.textContent||'').trim()};});
          var ov=[];
          for(var a=0;a<box.length;a++)for(var b=a+1;b<box.length;b++){var p=box[a],q=box[b];
            if(!(p.x+p.w<q.x||q.x+q.w<p.x||p.y+p.h<q.y||q.y+q.h<p.y))ov.push(p.t+' over '+q.t);}
          // the dots themselves, rounded - they must be spread over a real range, not stacked
          var cys={};[].forEach.call(pts,function(g){
            var c=g.querySelector('circle');if(c)cys[Math.round(+c.getAttribute('cy'))]=1;});
          return {nPts:pts.length,nLbl:box.length,ov:ov,nDotRows:Object.keys(cys).length,
                  ys:box.map(function(b){return Math.round(b.y);}).sort(function(a,b){return a-b;})};})();
        dfxCase('e3_label_pile',calls,{
          'every record is on the chart':R.nPts===12,
          'and every one of them is named, so the nudge drops nothing':R.nLbl===12,
          'NO TWO NAMES OVERLAP - the pile in the owner screenshot cannot come back':R.ov.length===0,
          'and the names really were moved apart rather than all landing on one line':
            R.ys.length>1&&R.ys[R.ys.length-1]-R.ys[0]>=12,
          'the DOTS are still where their figures put them - only the names moved':
            R.nDotRows>=6,
          'no console errors':errAcc.length===0
        },{pts:R.nPts,labels:R.nLbl,overlaps:R.ov.slice(0,4),dotRows:R.nDotRows,
           ys:R.ys.slice(0,12),errs:errAcc.slice(0,2)});
      })();
      // -- case e2_dot_colour (owner 2026-10-28: "SCATTER: family names/colours no longer
      //    delineated after the revamp - restore per-family colour + legend").
      __B(173)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function rec(i,fam,where){return {id:'e2r'+i,timestamp:'2026-10-02 10:00',lane:'LANE-UNDER-TEST',
          host:'TESTBOX',strategy:'e2probe'+fam,family:fam,instrument:'NQ',timeframe:'2m',
          roc30k:20+i,sortino:1.2+i*0.1,dd5:8000,ddpct:12,where:where,stage:'WF',start_usd:100000};}
        function read(){
          // every dot's own fill, as a SET: a records board's dots carry no family in their hover,
          //   so what is checked is that the colours really differ and really change on the chip.
          var fills={};
          [].forEach.call(d.querySelectorAll('[data-repoint]'),function(g){
            // a record's mark is not always a circle - _reRecMark draws the stretch as its own
            //   glyph - so take the first child of ANY kind that actually carries a colour.
            var c=[].filter.call(g.querySelectorAll('[fill]'),function(e){
              var v=e.getAttribute('fill');return v&&v!=='none'&&v!=='transparent';})[0];
            var f=c?c.getAttribute('fill'):null;
            if(f)fills[f]=(fills[f]||0)+1;});
          var cols={};
          [].forEach.call(d.querySelectorAll('[data-repoint]'),function(g){
            var c=g.querySelector('circle[fill]:not([fill="transparent"]):not([fill="none"])');
            var t=g.querySelector('title'),tip=dfxN(t?(t.textContent||''):'');
            var f=/ZCOLA/.test(tip)?'ZCOLA':(/ZCOLB/.test(tip)?'ZCOLB':null);
            if(f&&c)cols[f]=cols[f]||c.getAttribute('fill');});
          // the legend, read off the WHOLE strip the COLOUR = line sits in
          var leg='',legBox='';
          (function(){var s=[].filter.call(d.querySelectorAll('span'),function(x){
              return /^COLOUR = /.test((x.textContent||'').trim());})[0];
            if(!s)return;leg=dfxN(s.textContent);
            legBox=dfxN((s.parentNode||s).textContent||'');})();
          var chip=[].map.call(d.querySelectorAll('[data-redotcol]'),function(b){
            return b.getAttribute('data-redotcol')+':'+dfxN(b.textContent||'');});
          // the family chips, with the count each one claims
          var famChips=[].map.call(d.querySelectorAll('span[title]'),function(x){
              return {tip:dfxN(x.getAttribute('title')||''),tx:dfxN(x.textContent||'')};})
            .filter(function(o){return /dots? on this chart/.test(o.tip);})
            .map(function(o){return {tip:o.tip,tx:o.tx,n:parseInt(o.tip,10)||0};});
          var _k=d.querySelector('.rx-key1');if(_k&&!legBox)legBox=dfxN(_k.textContent||'');
          return {key:_k?dfxN(_k.textContent||''):'',cols:cols,fills:Object.keys(fills),leg:leg,legBox:legBox,chip:chip,famChips:famChips};}
        // (i) RUN ROWS, two families: the colour is free to carry the family
        var RA=dfxClone(FIX);RA.id=920001;RA.strategy='ZCOLA_1_0.py';
        var RB=dfxClone(FIX);RB.id=920002;RB.strategy='ZCOLB_1_0.py';
        calls.push(doRender({c2Screen:'explore',resAxis:'so',resXAxis:'dd',resSegs:['is','wf','lb'],
          c2Tbl:true},dfxWin([RA,RB])));chk('runs');
        var R=read();
        // (ii) LANE RECORDS: WHERE IT RAN stays, and the legend finally says so
        var W=dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify([
          rec(1,'ZCOLA','lane'),rec(2,'ZCOLB','lab')])+",at:Date.now()};window._reMonKey='all';");
        function PR(dc){var o={c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',
          resXAxis:'roc30',resFilt:{fam:['ZCOLA','ZCOLB']},resMarks:'dot',c2Tbl:true};
          if(dc)o.resDotCol=dc;return o;}
        calls.push(doRender(PR(),W));chk('records');
        var M=read();
        // (iii) and WHERE IT RAN on the chip really does recolour that same board back
        calls.push(doRender(PR('where'),W));chk('records where');
        var F=read();
        // (iv) ONE family of records: the colour has no family to separate, so WHERE IT RAN stays
        var W1=dfxWin([],"window._recMon['all']={state:'ok',rows:"+JSON.stringify([
          rec(1,'ZCOLA','lane'),rec(2,'ZCOLA','lab')])+",at:Date.now()};window._reMonKey='all';");
        var P1={c2Screen:'explore',resSrc:'chat',c2Month:'all',resAxis:'so',
          resXAxis:'roc30',resFilt:{fam:['ZCOLA']},resMarks:'dot',c2Tbl:true};
        calls.push(doRender(P1,W1));chk('records one family');
        var S=read();
        dfxCase('e2_dot_colour',calls,{
          'RUN ROWS: the two families are drawn in DIFFERENT colours':
            !!R.cols.ZCOLA&&!!R.cols.ZCOLB&&R.cols.ZCOLA!==R.cols.ZCOLB,
          'and the legend says the colour IS the family':/COLOUR/.test(R.leg||R.legBox)||R.famChips.length>=2,
          'and it names both families, so a dot can be read without guessing':
            /ZCOLA/.test(R.legBox)&&/ZCOLB/.test(R.legBox),
          'and it still says the verdict is the shape, so nothing is coded twice':
            /held up/.test((d.querySelector('.rx-infkey')||{}).textContent||'')||/SHAPE = VERDICT/.test(R.legBox),
          'and every family it names carries its own dot count, so none is listed with nothing on the chart':
            R.famChips.length>=2&&R.famChips.every(function(c){return /\d+ dots? on this chart/.test(c.tip);}),
          'and the family with the most dots is named first':
            R.famChips.length<2||R.famChips[0].n>=R.famChips[R.famChips.length-1].n,
          // CHANGED 11-06 on the owner's own screenshot: a records board with TWO families used
          //   to paint both of them lane-green, because WHERE IT RAN owned the colour there. The
          //   family now wins wherever there is more than one, records or not, so this case pins
          //   the new default - and the last line pins that WHERE IT RAN survives where it is the
          //   only question left, a board holding one family.
          'RECORDS, TWO FAMILIES: the colour is the FAMILY, not where it ran':
            /COLOUR = FAMILY/.test(M.leg||M.legBox)||(/ZCOLA/.test(M.key)&&/ZCOLB/.test(M.key)),
          'and the two records differ in colour because they are different families':
            M.fills.length>=2,
          'the chip still offers WHERE IT RAN rather than dropping it':
            M.chip.join(' ').indexOf('where:WHERE IT RAN')>=0,
          'and picking WHERE IT RAN recolours that same board by where it ran':
            (/COLOUR = WHERE IT RAN/.test(F.leg||F.legBox)||/LANE/.test(F.key))&&F.fills.length>=2
            &&F.fills.sort().join(',')!==M.fills.slice().sort().join(','),
          'ONE FAMILY of records: WHERE IT RAN keeps the board, nothing to tell apart':
            /COLOUR = WHERE IT RAN/.test(S.leg||S.legBox)||/LANE/.test(S.key),
          'no console errors':errAcc.length===0
        },{runs:R.cols,fams:R.famChips.map(function(c){return c.tx+'='+c.n;}).slice(0,6),
           runLeg:(R.legBox||'').slice(0,200),recFills:M.fills,
           recLeg:(M.legBox||'').slice(0,200),whereFills:F.fills,
           oneFamLeg:(S.legBox||'').slice(0,120),chip:M.chip,errs:errAcc.slice(0,2)});
      })();
      // -- case c163_cfg_labels (owner 11-22, board 163: "#555 v12 K", "#545 R9" - which config inside the run is it?).
      //    Every configuration row's RUN cell reads the ledger's #RUN.CFG MODE . detail (ML rows #RUN.CFG.N, v92.20), the .CFG worked out HERE from the
      //    fixture's own saved grid (points sorted by in-sample net, the crowned candidate's row); the overlays (gate / tilt /
      //    hybrid) carry the champion's set; no two rows of the run read alike; the scatter hover leads with the label, the
      //    READ, both axes by name and the four numbers + trades a year.
      __B(174)&&(function(){
        var calls=[],errAcc=[],CID=String(FIX.id),DOT=String.fromCharCode(183);
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        var NOTP={total_pnl:1,num_trades:1,win_rate:1,profit_factor:1,wins:1,losses:1,avg_pnl:1,max_drawdown:1,pnl:1,dd:1,trades:1,pf:1,wr:1,sharpe:1,sortino:1,n:1};
        // (12-08) the number is the rank of the row among ALL rows of the run by return at a $30k drawdown, ties to the higher net - ranked here, not read
        var rk=((FIX.config_ids||{}).rows||[]).slice().sort(function(a,b){return ((+b.roc30)-(+a.roc30))||((+b.net)-(+a.net));});
        var cs=((FIX.selection||{}).candidates)||[],ci=-1,want=null;cs.forEach(function(x,i){if(x&&x.crowned)ci=i;});
        rk.forEach(function(x,i){if(x.kind==='raw'&&x.i===ci)want=i+1;});
        var kindAt={};rk.forEach(function(x,i){kindAt[i+1]=x.kind;});
        calls.push(doRender({c2Screen:'explore',resLvl:'valid',resShow:'configs',resCfgRun:[CID],c2Tbl:true,resCols:'key',
          reSortK:'run',resOrd:'res',resSplit:'stack',resAxis:'so',resXAxis:'roc30',resSegs:['is','wf']},
          dfxWin([FIX],"window._runCfg['"+CID+"']=runHistory[0];")));chk('explore');
        try{w.eval('if(window._reFitCols)window._reFitCols();');}catch(e){errAcc.push('fit: '+e);}
        var L=[].map.call(d.querySelectorAll('[data-relbl]'),function(s){var tr=s.closest('tr');
          return {full:s.getAttribute('data-relbl')||'',short:dfxN(s.textContent||''),tip:s.getAttribute('title')||'',row:tr?dfxN(rowTx(tr)):'',
            cut:(function(){var td=s.closest('td');return !!td&&td.scrollWidth>td.clientWidth+1;})()};});
        var shortRe=new RegExp('^#'+CID+'[.][0-9]+([.][0-9]+)? AV[12] (raw|gate|tilt|hybrid|keel)( |$)');
        // (12-29) the cell leaves the word raw out and writes GATE / TILT / HYBRID / KEEL in capitals; the hover and the dot keep the full label
        var cellRe=new RegExp('^#'+CID+'[.][0-9]+([.][0-9]+)? AV[12]( (GATE|TILT|HYBRID|KEEL)( |$).*)?$');
        var crow=L.filter(function(o){return new RegExp('#'+CID+'( AV[12])? RAW crowned').test(o.row);})[0]||null;
        var ovl=L.filter(function(o){return / (GATE|TILT|HYBRID) /.test(o.short);});
        var seen={},dup=[];L.forEach(function(o){if(seen[o.full])dup.push(o.full);seen[o.full]=1;});
        var tips=[].map.call(d.querySelectorAll('[data-repoint] title'),function(t){return t.textContent||'';});
        var tip=tips.filter(function(t){return t.indexOf('NOISE #'+CID+'.')===0;})[0]||'';
        var line1=tip.split(String.fromCharCode(10))[0]||'';
        w.eval("window._runCfg={};window._runFull={};window._reFitLast=null;window._reFitRe=null;window._reFitM=null;var _fs=document.getElementById('reFitCss');if(_fs)_fs.textContent='';");
        dfxCase('c163_cfg_labels',calls,{
          'the fixture has ranked rows and a crowned candidate, so this case tests something':rk.length>10&&want!=null,
          'every configuration row carries the one label (raw + gate + tilt + hybrid rows)':L.length>=30,
          'every RUN cell reads #RUN.CFG AV1 (raw) or #RUN.CFG AV1 MODE (ML), e.g. "#306.6 AV1", "#306.53 AV1 GATE"':L.length>0&&L.every(function(o){return cellRe.test(o.short);}),
          'every full label (the hover) leads with the family: "NOISE #306.N ..."':L.length>0&&L.every(function(o){return o.full.indexOf('NOISE #'+CID+'.')===0;}),
          'the crowned row carries the rank worked out here':!!crow&&crow.short==='#'+CID+'.'+want+' AV1'&&/R1/.test(crow.full),
          'the overlays (gate / tilt / hybrid) carry their own rank, of a row of their own kind, and a model detail':ovl.length>=20&&ovl.every(function(o){var m=new RegExp('^#'+CID+'[.]([0-9]+) AV1 (GATE|TILT|HYBRID) ').exec(o.short),kd=m?kindAt[+m[1]]:'';return !!m&&(m[2]==='HYBRID'?/^(hybrid|hr|hd)$/.test(kd):kd===m[2].toLowerCase())&&o.short.indexOf(' '+DOT+' ')>0;}),
          'no two configurations of the run read alike':dup.length===0,
          'no RUN cell is cut (long labels end in an ellipsis inside the cell)':L.every(function(o){return !o.cut;}),
          'the hover of a label says what the set number means':!!crow&&crow.tip.indexOf('number '+want+' of '+rk.length+' rows of run #'+CID)>=0,
          'a scatter dot hover LEADS with the label':!!tip&&shortRe.test(line1.replace(/^NOISE /,'')),
          'and carries the READ, both axes by name, ROC @ $30K DD, DD5, DD %, SORTINO and TRADES / YR':
            /READ: /.test(tip)&&/ROC @ [$]30K DD/.test(tip)&&/DD5 /.test(tip)&&/DD % /.test(tip)&&/SORTINO /.test(tip)&&/TRADES [/] YR/.test(tip),
          'no console errors':errAcc.length===0
        },{want:want,n:L.length,sample:L.slice(0,4).map(function(o){return o.short;}),crowned:crow?crow.short:null,
           ovl:ovl.slice(0,3).map(function(o){return o.short;}),dup:dup.slice(0,3),tip:tip.slice(0,300),errs:errAcc.slice(0,2)});
      })();
      // -- case c164_key_runs (owner 11-22, board 164: "no TTM" in EXPLORE - its runs are older than the newest 75). An older
      //    run a book leg is built on, fetched once by id into window._keyRuns, is offered like any run: its strategy is on
      //    the STRATEGY rail, its chip is on the RUNS rail, and the rail says "+ N older book/live runs".
      __B(175)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        var old={id:'369',strategy:'TTMSQZ_3_0_ES30SSOF2.py',starred:false,multiplier:20,instrument:'NQ',timeframe:'5m',scope:'validate',
          date_from:'2010-06-07',date_to:'2025-06-29',timestamp:'2025-02-01T00:00:00Z',
          validate:{verdict:'PASS',windows:{optimize:['2010-06-07','2024-06-29'],wf_split:'2016-10-12',lockbox:['2024-06-29','2025-06-29']}}};
        var wc=dfxWin([FIX],"window._keyRuns=[(function(x){x=__f(x);x._keyRun=true;return x;})("+JSON.stringify(old)+")];window._keyRunsState='ok';");
        calls.push(doRender({c2Screen:'explore',resSrc:'cfg',resLvl:'all',resShow:'configs',c2Month:'all',c2Tbl:true,resCols:'key'},wc));chk('explore');
        var fam=[].map.call(d.querySelectorAll('[data-refam]'),function(b){return b.getAttribute('data-refam');});
        var pill=d.querySelector('[data-recfgrun="369"]'),note=d.querySelector('[data-rekeyruns]');
        var res={fam:fam,pill:!!pill,note:note?dfxN(note.textContent||''):null};
        // sweep 6 #2: sign-out drops the old account's book / live runs and re-arms the one-a-session read
        var td=null;try{td=w.eval("window._keyRuns=[{id:'1'}];window._keyRunsState='ok';var _g0=window._keyRunsGen||0;window._elTeardownListeners();"
          +"JSON.stringify({n:window._keyRuns.length,st:window._keyRunsState,gen:(window._keyRunsGen||0)>_g0})");td=JSON.parse(td);}catch(e){errAcc.push('teardown: '+e);}
        // sweep 6 #5: the configs-only read no longer pulls the saved grid; a grid already in hand is folded on, never re-fetched
        var pt=null;try{pt=w.eval("window._runCfg['9x9']={id:'9x9'};window._runFull['9x9']={id:'9x9',points:[{pnl:1},{pnl:2}]};_hydrateCfgPts('9x9');"
          +"var _o=JSON.stringify({noPts:RUN_CFG_FIELDS.indexOf('points')<0,fold:(window._runCfg['9x9'].points||[]).length,cache:(window._runCfgPts['9x9']||[]).length,busy:Object.keys(window._runCfgPtsBusy).length});"
          +"delete window._runCfg['9x9'];delete window._runFull['9x9'];delete window._runCfgPts['9x9'];_o");pt=JSON.parse(pt);}catch(e){errAcc.push('points: '+e);}
        w.eval("window._keyRuns=[];window._keyRunsState='idle';");
        dfxCase('c164_key_runs',calls,{
          'TTM is on the STRATEGY rail although its run is older than the loaded ones':fam.indexOf('TTM')>=0,
          'its run #369 is a chip on the RUNS rail':res.pill,
          'the rail says "+ 1 older book/live run"':res.note==='+ 1 older book/live run',
          'sign-out empties the older book / live runs and re-arms their read (sweep 6 #2)':!!td&&td.n===0&&td.st==='idle'&&td.gen,
          'the configs-only read skips the saved grid; one in hand is folded on with no fetch (sweep 6 #5)':!!pt&&pt.noPts&&pt.fold===2&&pt.cache===2&&pt.busy===0,
          'no console errors':errAcc.length===0
        },{res:res,td:td,pt:pt,errs:errAcc.slice(0,2)});
      })();
      // -- case s7_fam_runall (sweep 7, board 167 + 163): dropping a strategy from ALL carries runs ALL over to the new pick
      //    (#2); the strategy chip hover says what the click does (#3); shift-click = just this one on both rows (#5);
      //    a saved grid attached during a render schedules one redraw (#4).
      __B(176)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function prefs(){try{return JSON.parse(w.eval("localStorage.getItem('augurPrefs')||'{}'"))||{};}catch(e){return {};}}
        function famOf(ap){var rf=ap.resFilt;try{rf=(rf&&typeof rf==='object')?rf:(JSON.parse(rf||'{}')||{});}catch(e){rf={};}return rf.fam||[];}
        var old={id:'369',strategy:'TTMSQZ_3_0_ES30SSOF2.py',starred:false,multiplier:20,instrument:'NQ',timeframe:'5m',scope:'validate',
          date_from:'2010-06-07',date_to:'2025-06-29',timestamp:'2025-02-01T00:00:00Z',
          validate:{verdict:'PASS',windows:{optimize:['2010-06-07','2024-06-29'],wf_split:'2016-10-12',lockbox:['2024-06-29','2025-06-29']}}};
        var wc=dfxWin([FIX],"window._keyRuns=[(function(x){x=__f(x);x._keyRun=true;return x;})("+JSON.stringify(old)+")];window._keyRunsState='ok';");
        var P={c2Screen:'explore',resSrc:'cfg',resLvl:'all',resShow:'configs',c2Month:'all',c2Tbl:true,resCols:'key',resCfgRunAll:'1|'};
        calls.push(doRender(P,wc));chk('all');
        var chips=[].filter.call(d.querySelectorAll('[data-refam]'),function(b){return b.getAttribute('data-refam');});
        var ttm=d.querySelector('[data-refam="TTM"]'),tipAll=ttm?(ttm.getAttribute('title')||''):'';
        var r={chips:chips.map(function(b){return b.getAttribute('data-refam');}),tipAll:tipAll.slice(0,80)};
        // #2: ALL then TTM = everything but TTM, and runs ALL follows the new pick
        if(ttm&&ttm.onclick){ttm.onclick({shiftKey:false});var ap=prefs();r.famDrop=famOf(ap);r.runAll=ap.resCfgRunAll;}
        // #3: on the narrowed pick the TTM chip is unticked -> 'add', a ticked one -> 'drop'
        calls.push(doRender(Object.assign({},P,{resFilt:{fam:r.famDrop||[]},resCfgRunAll:r.runAll}),wc));chk('narrowed');
        var t2=d.querySelector('[data-refam="TTM"]');r.tipAdd=t2?(t2.getAttribute('title')||'').slice(0,40):'';
        var pick=(r.famDrop||[])[0],t3=pick?d.querySelector('[data-refam="'+pick+'"]'):null;r.tipDrop=t3?(t3.getAttribute('title')||'').slice(0,60):'';
        r.runsLit=[].filter.call(d.querySelectorAll('[data-recfgrun]'),function(b){return /color-mix/.test(b.getAttribute('style')||'');}).length;
        r.runsN=d.querySelectorAll('[data-recfgrun]').length;
        // #5: shift-click a strategy chip from ALL = just that one
        calls.push(doRender(P,wc));chk('all2');
        var t4=d.querySelector('[data-refam="TTM"]');if(t4&&t4.onclick){t4.onclick({shiftKey:true});r.famOnly=famOf(prefs());}
        // #5: shift-click a run chip = just that run
        calls.push(doRender(P,wc));chk('all3');
        var pill=d.querySelector('[data-recfgrun="369"]');if(pill&&pill.onclick){pill.onclick({shiftKey:true});var ap2=prefs();r.runOnly=ap2.resCfgRun;r.runAllAfter=ap2.resCfgRunAll;}
        // #4: a grid attached during a render schedules ONE redraw
        var at=null;try{at=w.eval("window._runCfgPtsRedrawQ=0;window._runCfg['9z9']={id:'9z9'};window._runFull['9z9']={id:'9z9',points:[{pnl:1}]};_hydrateCfgPts('9z9');"
          +"var _q=window._runCfgPtsRedrawQ;_hydrateCfgPts('9z9');var _o=JSON.stringify({q:_q,fold:(window._runCfg['9z9'].points||[]).length});"
          +"delete window._runCfg['9z9'];delete window._runFull['9z9'];delete window._runCfgPts['9z9'];_o");at=JSON.parse(at);}catch(e){errAcc.push('attach: '+e);}
        w.eval("window._keyRuns=[];window._keyRunsState='idle';");
        var restKey=(r.famDrop||[]).slice().sort().join('|');
        dfxCase('s7_fam_runall',calls,{
          'two strategies on the rail (TTM + the fixture)':r.chips.length>=2&&r.chips.indexOf('TTM')>=0,
          'from ALL the TTM hover says the click DROPS it (#3)':/^drop TTM [(]keep the rest[)]/.test(tipAll)&&/Shift-click: just TTM/.test(tipAll),
          'ALL then TTM leaves every other strategy picked (#2)':!!r.famDrop&&r.famDrop.length===r.chips.length-1&&r.famDrop.indexOf('TTM')<0,
          'runs ALL carries over to the new pick (#2)':!!restKey&&r.runAll==='1|'+restKey,
          'on the new pick every offered run is still ticked (#2)':r.runsN>0&&r.runsLit===r.runsN,
          'an unticked chip says add, a ticked one says drop (#3)':/^add TTM/.test(r.tipAdd)&&/^drop /.test(r.tipDrop),
          'shift-click a strategy = just that one (#5)':!!r.famOnly&&r.famOnly.length===1&&r.famOnly[0]==='TTM',
          'shift-click a run = just that run, runs ALL off (#5)':Array.isArray(r.runOnly)&&r.runOnly.length===1&&r.runOnly[0]==='369'&&r.runAllAfter==null,
          'a grid attached during a render queues one redraw (#4)':!!at&&at.q===1&&at.fold===1,
          'no console errors':errAcc.length===0
        },{r:r,at:at,errs:errAcc.slice(0,2)});
      })();
      // -- case a1_all_toggle (owner 11-23: "toggle ALL doesn't remove all the strategies selected. should be toggleable").
      //    ALL with every chip lit turns them ALL OFF (an empty board with a hint, never a broken chart); ALL from anything
      //    less turns every chip back on. Same on STRATEGY, RUNS and CONFIG. Click = add / drop one; hovers say what a click does.
      __B(177)&&(function(){
        var calls=[],errAcc=[];
        function chk(tag){if(sink.errors.length||sink.uncaught.length)errAcc.push(tag+': '+sink.errors.concat(sink.uncaught).join(' | '));}
        function prefs(){try{return JSON.parse(w.eval("localStorage.getItem('augurPrefs')||'{}'"))||{};}catch(e){return {};}}
        function famOf(ap){var rf=ap.resFilt;try{rf=(rf&&typeof rf==='object')?rf:(JSON.parse(rf||'{}')||{});}catch(e){rf={};}return rf.fam||[];}
        function lit(sel){return [].filter.call(d.querySelectorAll(sel),function(b){return /color-mix/.test(b.getAttribute('style')||'');}).length;}
        var old={id:'369',strategy:'TTMSQZ_3_0_ES30SSOF2.py',starred:false,multiplier:20,instrument:'NQ',timeframe:'5m',scope:'validate',
          date_from:'2010-06-07',date_to:'2025-06-29',timestamp:'2025-02-01T00:00:00Z',
          validate:{verdict:'PASS',windows:{optimize:['2010-06-07','2024-06-29'],wf_split:'2016-10-12',lockbox:['2024-06-29','2025-06-29']}}};
        var wc=dfxWin([FIX],"window._keyRuns=[(function(x){x=__f(x);x._keyRun=true;return x;})("+JSON.stringify(old)+")];window._keyRunsState='ok';");
        var P={c2Screen:'explore',resSrc:'cfg',resLvl:'all',resShow:'configs',c2Month:'all',c2Tbl:true,resCols:'key',resCfgRunAll:'1|',resCfgFam:[]};
        var r={};
        // STRATEGY: every chip lit -> ALL turns them all off
        calls.push(doRender(P,wc));chk('all');
        var all=d.querySelector('[data-refam=""]');r.allTipOn=all?(all.getAttribute('title')||'').slice(0,60):'';
        r.famLit0=lit('[data-refam]:not([data-refam=""])');r.famN=d.querySelectorAll('[data-refam]:not([data-refam=""])').length;
        if(all&&all.onclick){all.onclick({shiftKey:false});r.famOff=famOf(prefs());}
        calls.push(doRender(Object.assign({},P,{resFilt:{fam:r.famOff||[]}}),wc));chk('none');
        r.famLit1=lit('[data-refam]');var nb=d.querySelector('[data-renone]');r.noneTx=nb?dfxN(nb.textContent||''):'';
        var all2=d.querySelector('[data-refam=""]');r.allTipOff=all2?(all2.getAttribute('title')||'').slice(0,40):'';
        var ttm=d.querySelector('[data-refam="TTM"]');r.ttmTip=ttm?(ttm.getAttribute('title')||'').slice(0,20):'';
        if(ttm&&ttm.onclick){ttm.onclick({shiftKey:false});r.famAdd=famOf(prefs());}
        if(all2&&all2.onclick){all2.onclick({shiftKey:false});r.famBack=famOf(prefs());}
        // RUNS: every run ticked -> ALL unticks them all; ALL again ticks them
        calls.push(doRender(P,wc));chk('runs');
        var ra=d.querySelector('[data-recfgall]');r.runAllOn=!!ra&&ra.hasAttribute('data-reallon');r.runTip=ra?(ra.getAttribute('title')||'').slice(0,40):'';
        if(ra&&ra.onclick){ra.onclick();var ap=prefs();r.runNone=ap.resCfgRunNone;r.runList=ap.resCfgRun;}
        calls.push(doRender(Object.assign({},P,{resCfgRunAll:null,resCfgRunNone:r.runNone,resCfgRun:[],resCfgAuto:''}),wc));chk('runsnone');
        r.runLit=lit('[data-recfgrun]');var nb2=d.querySelector('[data-renone]');r.runNoneTx=nb2?dfxN(nb2.textContent||''):'';
        var ra2=d.querySelector('[data-recfgall]');if(ra2&&ra2.onclick){ra2.onclick();var ap2=prefs();r.runBack=ap2.resCfgRunAll;r.runNone2=ap2.resCfgRunNone;}
        // CONFIG: every stage on -> ALL turns them off; a chip click from there adds just that one
        calls.push(doRender(P,wc));chk('cfg');
        var ca=d.querySelector('[data-recfgfamall]');if(ca&&ca.onclick){ca.onclick();r.cfgOff=prefs().resCfgFam;}
        calls.push(doRender(Object.assign({},P,{resCfgFam:r.cfgOff}),wc));chk('cfgnone');
        r.cfgLit=lit('[data-recfgfam]');var nb3=d.querySelector('[data-renone]');r.cfgNoneTx=nb3?dfxN(nb3.textContent||''):'';
        var raw=d.querySelector('[data-recfgfam="RAW"]');if(raw&&raw.onclick){raw.onclick({shiftKey:false});r.cfgAdd=prefs().resCfgFam;}
        w.eval("window._keyRuns=[];window._keyRunsState='idle';");
        dfxCase('a1_all_toggle',calls,{
          'from ALL every strategy chip is lit and the ALL hover says a click turns them ALL OFF':r.famN>=2&&r.famLit0===r.famN&&/ALL OFF/.test(r.allTipOn),
          'ALL with every strategy on = nothing picked':JSON.stringify(r.famOff)==='["__none__"]',
          'nothing picked: no chip lit and the board says pick a strategy':r.famLit1===0&&/pick a strategy/.test(r.noneTx),
          'from nothing picked the ALL hover says it turns every strategy on, a chip says add':/EVERY strategy on/.test(r.allTipOff)&&/^add TTM/.test(r.ttmTip),
          'a chip click from nothing picked adds just that one':JSON.stringify(r.famAdd)==='["TTM"]',
          'ALL from less than all turns every strategy back on':Array.isArray(r.famBack)&&r.famBack.length===0,
          'RUNS: ALL is lit with every run ticked and its hover says UNTICK':r.runAllOn&&/UNTICK/.test(r.runTip),
          'RUNS: ALL then = no run ticked, an empty board with a hint':r.runNone==='1|'&&Array.isArray(r.runList)&&r.runList.length===0&&r.runLit===0&&/pick a run/.test(r.runNoneTx),
          'RUNS: ALL from nothing ticks every run again':r.runBack==='1|'&&r.runNone2==null,
          'CONFIG: ALL with every stage on = nothing, chip click adds one':JSON.stringify(r.cfgOff)==='["__none__"]'&&r.cfgLit===0&&/CONFIG/.test(r.cfgNoneTx)&&JSON.stringify(r.cfgAdd)==='["RAW"]',
          'no console errors':errAcc.length===0
        },{r:r,errs:errAcc.slice(0,2)});
      })();
    }catch(e){out.err=String(e&&e.stack?e.stack:e);}
    out.nBlocks=__IX;
    document.getElementById('o').textContent='CMP2PROBE: '+JSON.stringify(out);
  }
  document.getElementById('f').addEventListener('load',function(){setTimeout(function(){report('load');},3000);});
  setTimeout(function(){report('backstop');},30000);
})();
</script>
</body></html>
"""


def _blocks():
    """[case names of block 0, of block 1, ...] read off PROBE_HTML itself, so a part knows which cases it owes."""
    at = [m.start() for m in re.finditer(r'__B\(\d+\)&&\(function\(\)\{', PROBE_HTML)] + [len(PROBE_HTML)]
    pat = re.compile(r"(?:snap|dfxCase)\('([A-Za-z0-9_-]+)'|out\.cases\.([A-Za-z0-9_]+)\s*=|out\.cases\['([^']+)'\]\s*=")
    return [list(dict.fromkeys(a or b or c for a, b, c in pat.findall(PROBE_HTML[lo:hi]))) for lo, hi in zip(at, at[1:])]


BLOCKS = _blocks()
N_BLOCKS = len(BLOCKS)


def part_range(part, bsize):
    """'2/3' -> (first block, end block). Whole batches only: a case may lean on what an earlier one of its batch left."""
    k, n = (int(x) for x in str(part).split('/'))
    nb = (N_BLOCKS + bsize - 1) // bsize
    if not 1 <= k <= n <= nb:
        raise ValueError('--part %s: want K/N with 1 <= K <= N <= %d' % (part, nb))
    return nb * (k - 1) // n * bsize, min(N_BLOCKS, nb * k // n * bsize)


# a case judged against another case's reading: a part that holds the first must run the second too
LEANS_ON = {'rbstage': 'runboard'}


def leaned_blocks(owed):
    """The blocks to run besides the `owed` cases' own, because one of them is judged against a reading that is not among them."""
    want = set(LEANS_ON[c] for c in owed if c in LEANS_ON) - set(owed)
    return [i for i, b in enumerate(BLOCKS) if want & set(b)]


def find_chrome():
    cands = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"]
    local = os.environ.get('LOCALAPPDATA')
    if local:
        cands.append(os.path.join(local, r"Google\Chrome\Application\chrome.exe"))
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def make_handler(root, alt_index):
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=root, **kw)

        def do_GET(self):
            if alt_index and (self.path == '/index.html' or self.path.startswith('/index.html?')):
                try:
                    with open(alt_index, 'rb') as f:
                        data = f.read()
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.send_header('Content-Length', str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError as e:
                    self.send_error(500, str(e))
                return
            super().do_GET()

        def log_message(self, *a):
            pass
    return H


def clean(ppath, pdir):
    try:
        os.remove(ppath)
        os.rmdir(pdir)
    except OSError:
        pass


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--file', default=None,
                    help='gate this file as if it were index.html (self-test / diff use)')
    ap.add_argument('--fixture', default=None, help='override the run fixture path')
    ap.add_argument('--part', default='1/1', help='K/N: only the K-th of N shares of the cases')
    ap.add_argument('--only', default='', help='case names, comma separated: just the blocks that report them (by hand, never a gate)')
    args = ap.parse_args(argv)
    bsize = max(1, int(os.environ.get('CMP2_BATCH') or 20))
    b_lo, b_hi = part_range(args.part, bsize)
    owed = [c for b in BLOCKS[b_lo:b_hi] for c in b]
    spans = ['?lo=%d&hi=%d' % (lo, min(lo + bsize, b_hi)) for lo in range(b_lo, b_hi, bsize)]
    if args.only:
        want = set(args.only.split(','))
        on = [i for i, b in enumerate(BLOCKS) if want & set(b)]
        owed = [c for i in on for c in BLOCKS[i]]
        if not want <= set(owed):
            ap.error('no such case: ' + ', '.join(sorted(want - set(owed))))
        args.part, spans = 'by hand', ['?on=' + ','.join(str(i) for i in on)]
    lean = leaned_blocks(owed)
    if lean:
        spans.append('?on=' + ','.join(str(i) for i in lean))
        owed += [c for i in lean for c in BLOCKS[i]]

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    alt_index = os.path.abspath(args.file) if args.file else None
    if alt_index and not os.path.isfile(alt_index):
        print('CMP2 PROBE: INCONCLUSIVE (--file not found: %s)' % alt_index)
        return INCONCLUSIVE

    fix_path = args.fixture or os.path.join(root, 'tools', 'fixtures', 'run_report.json')
    if not os.path.isfile(fix_path):
        print('CMP2 PROBE: INCONCLUSIVE (fixture missing: %s)' % fix_path)
        return INCONCLUSIVE
    try:
        fixture = json.load(io.open(fix_path, encoding='utf-8'))
    except Exception as e:
        print('CMP2 PROBE: INCONCLUSIVE (fixture unreadable: %s)' % e)
        return INCONCLUSIVE

    chrome = find_chrome()
    if not chrome:
        print('CMP2 PROBE: INCONCLUSIVE (no chrome found)')
        return INCONCLUSIVE

    pdir = os.path.join(root, '_probe')
    os.makedirs(pdir, exist_ok=True)
    fname = PROBE_FILENAME.replace('.html', '_%d.html' % os.getpid())   # parts run side by side in one tree
    ppath = os.path.join(pdir, fname)
    html = PROBE_HTML.replace('__FIX__', json.dumps(fixture))
    with open(ppath, 'w', encoding='utf-8') as f:
        f.write(html)

    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), make_handler(root, alt_index))
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/_probe/%s' % (port, fname)
    try:
        # BATCHED (2026-11-14, MANAGER): all 174 cases in one page piled up state until a single
        #   headless renderer held 9 GB and the PC sat at 0.5 GB free. Each batch of CMP2_BATCH
        #   top-level case blocks (default 20) now runs in its own fresh Chrome, which exits
        #   and frees its memory before the next starts; the readings are merged below.
        budget = int(os.environ.get('CMP2_PROBE_TIMEOUT') or 900)
        t_chrome = time.time()
        outs = []
        for span in spans:
            left = budget - (time.time() - t_chrome)
            if left <= 0:
                print('CMP2 PROBE: INCONCLUSIVE (chrome timed out after %d s; raise CMP2_PROBE_TIMEOUT)' % budget)
                return INCONCLUSIVE
            with tempfile.TemporaryDirectory() as ud:
                cargs = [chrome, '--headless=new', '--disable-gpu', '--no-sandbox',
                         '--hide-scrollbars', '--virtual-time-budget=30000',
                         '--user-data-dir=' + ud, '--dump-dom', url + span]
                try:
                    outs.append(subprocess.run(cargs, capture_output=True, text=True, encoding='utf-8',
                                               errors='replace', timeout=left).stdout or '')
                except subprocess.TimeoutExpired:
                    print('CMP2 PROBE: INCONCLUSIVE (chrome timed out after %d s; raise CMP2_PROBE_TIMEOUT)' % budget)
                    return INCONCLUSIVE
        print('  chrome: %.0f s of a %d s budget, %d batches of %d' % (time.time() - t_chrome, budget, len(outs), bsize))
    finally:
        httpd.shutdown()
        clean(ppath, pdir)

    data = None
    for out in outs:
        m = re.search(r'CMP2PROBE: (\{.*?\})\s*</pre>', out, re.S)
        if not m:
            print('CMP2 PROBE: INCONCLUSIVE (probe produced no reading)')
            return INCONCLUSIVE
        try:
            part = json.loads(m.group(1).replace('&quot;', '"').replace('&amp;', '&')
                              .replace('&lt;', '<').replace('&gt;', '>'))
        except Exception as e:
            print('CMP2 PROBE: INCONCLUSIVE (unreadable readout: %s)' % e)
            return INCONCLUSIVE
        if data is None:
            data = part
        else:
            for k in ('why', 'err'):
                if part.get(k) and (k == 'err' or part[k] == 'noboot'):
                    data[k] = part[k]
            data.setdefault('cases', {}).update(part.get('cases') or {})

    if data.get('why') == 'noboot':
        print('CMP2 PROBE: INCONCLUSIVE (app did not boot; see preflight_boot)')
        return INCONCLUSIVE
    if data.get('err'):
        print('CMP2 PROBE: INCONCLUSIVE (probe threw: %s)' % data['err'])
        return INCONCLUSIVE

    cases = data.get('cases') or {}
    if os.environ.get('CMP2_DUMP'): json.dump(cases, io.open(os.environ['CMP2_DUMP'], 'w', encoding='utf-8'))
    if sum(len(b) for b in BLOCKS) != N_CASES or set(cases) != set(owed):
        print('  missing cases: %s' % ', '.join(sorted(set(owed) - set(cases)))[:600])
        print('CMP2 PROBE: INCONCLUSIVE (%d of %d owed cases reported, %d cases in the file, want %d, why=%s)'
              % (len(cases), len(owed), sum(len(b) for b in BLOCKS), N_CASES, data.get('why')))
        return INCONCLUSIVE

    print('  part %s, version %s, %d of %d cases' % (args.part, data.get('VERSION'), len(cases), N_CASES))
    # WHOSE LINE IS IT: a few lines have a name of their own and read another case's data (axes, columns, stage-counts,
    #   control-count, a_famlabel_ovl). A part must not judge a case it did not run, so every line and every failure is
    #   filed under the case that was read last before it.
    class _Cases(dict):
        last = None

        def get(self, k, *a):
            self.last = k
            return dict.get(self, k, *a)
    cases = _Cases(cases)
    bad = []

    def fail(msg):
        head = re.split(r'[: ]', msg, maxsplit=1)[0]
        bad.append((head if head in _every else cases.last, msg))
    _every = set(c for b in BLOCKS for c in b)

    # LINES PRINT AT THE END, labelled by what the verdict counted (2026-11-14, FRONTIER/MANAGER: the
    #   standalone probe printed explore/hosted FAIL above a PASS verdict). A case whose strict summary
    #   flag is off but none of whose counted checks failed reads WARN, never FAIL, so no FAIL line can
    #   ever sit above a PASS.
    _lines = []

    def line(name, ok, detail):
        _lines.append((name if name in _every else cases.last, name, ok, detail))

    # case 1: empty
    r = cases.get('empty', {})
    ok = (r.get('call') == 'OK' and not r.get('errors') and not r.get('uncaught')
          and r.get('hasNoRuns') and r.get('rankCount') == 4 and r.get('stageCount') == 4)
    line('empty', ok, 'call=%s NO_RUNS_YET=%s rank=%s stage=%s errors=%s uncaught=%s'
         % (r.get('call'), r.get('hasNoRuns'), r.get('rankCount'), r.get('stageCount'),
            r.get('errors'), r.get('uncaught')))
    if not ok:
        if r.get('call') != 'OK':
            fail('empty: renderApp threw -- %s' % str(r.get('call'))[:300])
        if r.get('errors'):
            fail('empty: console.error -- %s' % r['errors'][0][:200])
        if r.get('uncaught'):
            fail('empty: uncaught -- %s' % r['uncaught'][0][:200])
        if not r.get('hasNoRuns'):
            fail('empty: body text does not contain NO RUNS YET')
        if r.get('rankCount') != 4:
            fail('empty: expected 4 [data-c2rank] spans, got %s' % r.get('rankCount'))
        if r.get('stageCount') != 4:
            fail('empty: expected 4 [data-c2stage] spans (IS, WF, LB, FULL), got %s' % r.get('stageCount'))

    # case 2: fixture-lb
    r = cases.get('fixture-lb', {})
    note_ok = bool(r.get('noteText')) and ('1 strateg' in r['noteText'])
    ok = (r.get('call') == 'OK' and not r.get('errors') and not r.get('uncaught')
          and (r.get('famRows') or 0) >= 1 and r.get('champBigText') and note_ok)
    line('fixture-lb', ok, 'call=%s famRows=%s champBig=%r note=%r errors=%s uncaught=%s'
         % (r.get('call'), r.get('famRows'), r.get('champBigText'), r.get('noteText'),
            r.get('errors'), r.get('uncaught')))
    if not ok:
        if r.get('call') != 'OK':
            fail('fixture-lb: renderApp threw -- %s' % str(r.get('call'))[:300])
        if r.get('errors'):
            fail('fixture-lb: console.error -- %s' % r['errors'][0][:200])
        if r.get('uncaught'):
            fail('fixture-lb: uncaught -- %s' % r['uncaught'][0][:200])
        if (r.get('famRows') or 0) < 1:
            fail('fixture-lb: no [data-c2fam] family rows rendered')
        if not r.get('champBigText'):
            fail('fixture-lb: champion .c2-big is empty')
        if not note_ok:
            fail('fixture-lb: .c2-note does not mention "1 strateg..." (got %r)' % r.get('noteText'))

    # case 3: fixture-expand
    r = cases.get('fixture-expand', {})
    ok = (r.get('call') == 'OK' and not r.get('errors') and not r.get('uncaught')
          and (r.get('subRows') or 0) >= 1 and (r.get('addChips') or 0) >= 1)
    line('fixture-expand', ok, 'call=%s famKey=%r subRows=%s addChips=%s errors=%s uncaught=%s'
         % (r.get('call'), r.get('famKey'), r.get('subRows'), r.get('addChips'),
            r.get('errors'), r.get('uncaught')))
    if not ok:
        if r.get('call') != 'OK':
            fail('fixture-expand: renderApp threw -- %s' % str(r.get('call'))[:300])
        if r.get('errors'):
            fail('fixture-expand: console.error -- %s' % r['errors'][0][:200])
        if r.get('uncaught'):
            fail('fixture-expand: uncaught -- %s' % r['uncaught'][0][:200])
        if not r.get('famKey'):
            fail('fixture-expand: no family key was available from fixture-lb')
        if (r.get('subRows') or 0) < 1:
            fail('fixture-expand: no .c2-row.sub[data-c2run] rendered when the family was pre-opened')
        if (r.get('addChips') or 0) < 1:
            fail('fixture-expand: no [data-c2add] chip rendered')

    # case 4: stages
    r = cases.get('stages', {})
    values = r.get('values') or {}
    stage_ok = (r.get('call') == 'OK' and not r.get('errors') and not r.get('uncaught')
                and all((values.get(s) or {}).get('call') == 'OK' for s in ('is', 'wf', 'lb')))
    line('stages', stage_ok, 'call=%s IS=%r WF=%r LB=%r errors=%s uncaught=%s'
         % (r.get('call'),
            (values.get('is') or {}).get('big'), (values.get('wf') or {}).get('big'),
            (values.get('lb') or {}).get('big'), r.get('errors'), r.get('uncaught')))
    if not stage_ok:
        if r.get('call') != 'OK':
            fail('stages: %s' % r.get('call'))
        if r.get('errors'):
            fail('stages: console.error -- %s' % r['errors'][0][:200])
        if r.get('uncaught'):
            fail('stages: uncaught -- %s' % r['uncaught'][0][:200])
        for s in ('is', 'wf', 'lb'):
            v = values.get(s) or {}
            if v.get('call') != 'OK':
                fail('stages: %s stage threw -- %s' % (s, str(v.get('call'))[:300]))

    # case 5: explore -- the board itself, hosted by the new tab
    r = cases.get('explore', {})
    ex_ok = (r.get('call') == 'OK' and not r.get('errors') and not r.get('uncaught')
             and (r.get('points') or 0) >= 1
             and (r.get('rail') or 0) >= 1
             # w127 (owner 2026-11-13): the TABLES button is GONE and the tables are
             #   ALWAYS ON, so a board that still offers the button is the failure now.
             and r.get('tblBtn') == 0
             and r.get('menuHost') is True
             and (r.get('groups') or 0) >= 5
             and (r.get('menus') or 0) >= 3      # single-choice groups became menus
             and (r.get('hiddenBoxes') or 0) >= 3
             and r.get('menuDrives') is True     # and a menu really drives its buttons
             and (r.get('rowsOff') or 0) >= 1   # w127: built with no button pressed
             and r.get('call2') == 'OK'
             and (r.get('rowsOn') or 0) >= 1    # switching them on builds them
             and (r.get('pointsOn') or 0) >= 1  # and the chart still draws either way
             and (r.get('splitCol') or 0) > 100      # the tables column has real width
             and (r.get('splitChart') or 0) > 100    # and so does the chart
             and r.get('splitLeftFirst') is True     # tables on the left, chart to their right
             and r.get('splitSameRow') is True
             and r.get('screenBtns') == 1
             and (r.get('presets') or 0) >= 4   # the board's own COMPARE FOR bar
             and r.get('sheets') == 1           # only FILTERS is left (w127)
             and r.get('sidebar') == 0          # the old control sidebar is gone here
             and (r.get('stage') or 0) >= 1     # the profit stage stays in view
             and (r.get('help') or 0) >= 1      # HOW TO READ is reachable from this screen
             and not r.get('hold'))
    line('explore', ex_ok, 'call=%s points=%s rail=%s rows=%s screenBtns=%s presets=%s '
         'sheets=%s sidebar=%s stage=%s help=%s tblBtn=%s rowsOff=%s rowsOn=%s split=(t%s c%s L%s R%s) hold=%s'
         % (r.get('call'), r.get('points'), r.get('rail'), r.get('rows'),
            r.get('screenBtns'), r.get('presets'), r.get('sheets'), r.get('sidebar'),
            r.get('stage'), r.get('help'), r.get('tblBtn'), r.get('rowsOff'),
            r.get('rowsOn'), r.get('splitCol'), r.get('splitChart'),
            r.get('splitLeftFirst'), r.get('splitSameRow'), r.get('hold')))
    if not ex_ok:
        if r.get('call') != 'OK':
            fail('explore: renderApp threw -- %s' % str(r.get('call'))[:300])
        if r.get('errors'):
            fail('explore: console.error -- %s' % r['errors'][0][:200])
        if r.get('uncaught'):
            fail('explore: uncaught -- %s' % r['uncaught'][0][:200])
        if not (r.get('points') or 0) >= 1:
            fail('explore: the chart plotted no points - the hand-off to the studies '
                 'branch did not happen, or it drew an empty frame')
        if not (r.get('rail') or 0) >= 1:
            fail('explore: no strategy rail rendered')
        if r.get('menuHost') is not True or (r.get('groups') or 0) < 5:
            fail('explore: the controls sheet did not render its groups (host=%s groups=%s)'
                 % (r.get('menuHost'), r.get('groups')))
        if (r.get('menus') or 0) < 3 or (r.get('hiddenBoxes') or 0) < 3:
            fail('explore: the controls did not become menus (%s menus, %s button rows hidden)'
                 % (r.get('menus'), r.get('hiddenBoxes')))
        if r.get('menuDrives') is not True:
            fail('explore: choosing from a menu changed no setting - the menu is not driving '
                 'the button behind it')
        if r.get('tblBtn') != 0:
            fail('explore: the TABLES button is back - w127 made the study tables always on')
        if (r.get('rowsOff') or 0) < 1:
            fail('explore: no table rows built with nothing pressed - the tables must be on '
                 'from the moment the board opens (w127)')
        if r.get('call2') != 'OK':
            fail('explore: turning the tables on threw -- %s' % str(r.get('call2'))[:300])
        if (r.get('rowsOn') or 0) < 1:
            fail('explore: turning the tables on produced no rows')
        if (r.get('pointsOn') or 0) < 1:
            fail('explore: the chart stopped drawing when the tables were turned on')
        if (r.get('splitCol') or 0) <= 100 or (r.get('splitChart') or 0) <= 100:
            fail('explore: the side-by-side split collapsed a column (tables %spx, chart %spx)'
                 % (r.get('splitCol'), r.get('splitChart')))
        if r.get('splitLeftFirst') is not True:
            fail('explore: the chart is to the LEFT of the tables - this board puts the tables '
                 'first')
        if r.get('splitSameRow') is not True:
            fail('explore: on SIDE the two are stacked, not beside each other')
        if r.get('screenBtns') != 1:
            fail('explore: %s screen-switcher buttons, expected 1 (LEADERBOARD; the others are view buttons)' % r.get('screenBtns'))
        if not (r.get('presets') or 0) >= 4:
            fail('explore: the COMPARE FOR preset bar is missing (%s buttons)' % r.get('presets'))
        if not (r.get('help') or 0) >= 1:
            fail('explore: the HOW TO READ toggle is unreachable on this screen')
        if r.get('sheets') != 1:
            fail('explore: %s sheet buttons, expected 1 - only FILTERS is left, VIEWS moved '
                 'onto the chart tile and READ was removed (w127)' % r.get('sheets'))
        if r.get('sidebar'):
            fail('explore: the old control sidebar is still on this screen')
        if not (r.get('stage') or 0) >= 1:
            fail('explore: the profit stage picker is not in view - it must never be hidden')
        if r.get('hold'):
            fail('explore: still showing a placeholder card')

    # case 6: book
    r = cases.get('book', {})
    per = r.get('per') or {}
    mar, net, pf = (per.get('mar') or {}), (per.get('net') or {}), (per.get('pf') or {})
    fams = mar.get('fams') or []
    def _num(t):
        t = (t or '').strip().replace(',', '')
        neg = t.startswith('-')
        t = t.lstrip('-').lstrip('$')
        try:
            return -float(t) if neg else float(t)
        except Exception:
            return None
    book_ok = (r.get('call') == 'OK'
               and not any((per.get(k) or {}).get('errors') or (per.get(k) or {}).get('uncaught') for k in ('mar', 'net', 'pf'))
               and 'BOOKS' in fams and len(fams) >= 2
               and _num(mar.get('bookBig')) is not None            # MAR off book.lockbox.max_drawdown + lockbox_from
               and _num(net.get('bookBig')) == 70000.0             # dollars, NOT x20
               and _num(pf.get('bookBig')) == 1.4
               and 'BOOK' in (mar.get('bookNm') or '')                # the row says BOOKS, not the first leg tag
               and (r.get('subRows') or 0) >= 1)
    line('book', book_ok, 'call=%s fams=%s MAR=%r NET=%r PF=%r subRows=%s'
         % (r.get('call'), fams, mar.get('bookBig'), net.get('bookBig'), pf.get('bookBig'), r.get('subRows')))
    if not book_ok:
        if r.get('call') != 'OK':
            fail('book: renderApp threw -- %s' % str(r.get('call'))[:300])
        for k in ('mar', 'net', 'pf'):
            p = per.get(k) or {}
            if p.get('errors'):
                fail('book: %s console.error -- %s' % (k, p['errors'][0][:200]))
            if p.get('uncaught'):
                fail('book: %s uncaught -- %s' % (k, p['uncaught'][0][:200]))
        if 'BOOKS' not in fams:
            fail('book: no BOOKS family row (fams=%s)' % fams)
        if len(fams) < 2:
            fail('book: the book swallowed the strategy row (fams=%s)' % fams)
        if _num(mar.get('bookBig')) is None:
            fail('book: MAR on LB is a dash for the book (got %r) - book.lockbox.max_drawdown / lockbox_from fallback broken' % mar.get('bookBig'))
        if _num(net.get('bookBig')) != 70000.0:
            fail('book: NET on LB is %r, expected $70,000 (a book must not take a second contract multiplier)' % net.get('bookBig'))
        if 'BOOKS' not in (mar.get('bookNm') or ''):
            fail('book: BOOKS row label is %r, expected it to say BOOKS' % mar.get('bookNm'))
        if _num(pf.get('bookBig')) != 1.4:
            fail('book: PF on LB is %r, expected 1.40' % pf.get('bookBig'))
        if (r.get('subRows') or 0) < 1:
            fail('book: BOOKS row pre-opened but no sub-row rendered')

    # case 7: compare (phase 3)
    r = cases.get('compare', {})
    per = r.get('per') or {}
    lb = per.get('lb') or {}
    stages_ok = all((per.get(k) or {}).get('call') == 'OK' for k in ('lb', 'is', 'wf', 'full'))
    errs_ok = not any((per.get(k) or {}).get('errors') or (per.get(k) or {}).get('uncaught')
                      for k in ('lb', 'is', 'wf', 'full'))
    # three picked runs: the fixture and its no-stored-drawdown twin each draw a solid
    # tuning stretch plus a dotted lockbox tail; the book draws nothing at all.
    cmp_ok = (r.get('call') == 'OK' and stages_ok and errs_ok
              and (lb.get('paths') or 0) >= 2
              and lb.get('host') == 1
              and (lb.get('keyRows') or 0) >= 1   # the live chart mounted
              and (lb.get('spot') or 0) >= 1      # and can reach the table columns
              and lb.get('expand') == 1           # the fullscreen explorer button exists
              and lb.get('badD') == 0               # no NaN / Infinity in any coordinate
              and lb.get('shortD') == 0             # every path actually draws a line
              and lb.get('chips') == 3              # one removable chip per picked run
              and lb.get('rm') == 3 and lb.get('clr') == 1
              and (lb.get('cols') or 0) >= 4        # blank corner + one column per run
              and (lb.get('rows') or 0) >= 15       # header + band captions + one row per measure
              and (lb.get('best') or 0) >= 5        # one per contested row that has a winner
              and (lb.get('apx') or 0) >= 1         # the curve-derived drawdown path ran at all
              and 'no equity curve' in (lb.get('note') or '')
              and 'under-state' in (lb.get('note') or '')
              # F32 (audit3_report.md): the chart's dashed drawdown line is read off the
              # thinned, saved curve on EVERY stage, not only when a walk-forward test curve
              # is drawn - the disclosure sentence must say so on IS / LB / FULL as well,
              # not just WF, where it used to be the only stage that ever showed it.
              and all('thinned for storage on every' in ((per.get(k) or {}).get('note') or '')
                      for k in ('is', 'lb', 'full'))
              # the walk-forward fold count must actually render - it was dead on arrival
              # once because the stage reader did not carry the counts at all
              and any('/' in c for c in ((lb.get('row') or {}).get('FOLDS HELD') or []))
              # a book's whole-run column must be its POOLED whole-run block, not its
              # pre-lockbox figure with the sealed year silently missing
              and '$320,000' in (((per.get('full') or {}).get('row') or {}).get('NET') or [])
              and r.get('emptyCall') == 'OK' and r.get('emptyHold') and r.get('emptyGo'))
    line('compare', cmp_ok,
         'call=%s paths=%s badD=%s shortD=%s chips=%s cols=%s rows=%s best=%s apx=%s rm=%s clr=%s '
         'empty=(%s,hold=%s,go=%s) stages=%s'
         % (r.get('call'), lb.get('paths'), lb.get('badD'), lb.get('shortD'), lb.get('chips'),
            lb.get('cols'), lb.get('rows'), lb.get('best'), lb.get('apx'), lb.get('rm'), lb.get('clr'),
            r.get('emptyCall'), r.get('emptyHold'),
            r.get('emptyGo'), {k: (per.get(k) or {}).get('call') for k in ('lb', 'is', 'wf', 'full')}))
    if not cmp_ok:
        for k in ('lb', 'is', 'wf', 'full'):
            p = per.get(k) or {}
            if p.get('call') != 'OK':
                fail('compare: %s stage threw -- %s' % (k, str(p.get('call'))[:300]))
            if p.get('errors'):
                fail('compare: %s console.error -- %s' % (k, p['errors'][0][:200]))
            if p.get('uncaught'):
                fail('compare: %s uncaught -- %s' % (k, p['uncaught'][0][:200]))
        if (lb.get('paths') or 0) < 2:
            fail('compare: the chart drew %s paths' % lb.get('paths'))
        if lb.get('host') != 1:
            fail('compare: the chart host is missing, so the live chart has nowhere to mount')
        if (lb.get('keyRows') or 0) < 1:
            fail('compare: the live chart did not mount - no key rows. The static fallback '
                 'may still be drawn, which is why the path count alone cannot catch this')
        if (lb.get('spot') or 0) < 1:
            fail('compare: the chart cannot reach the table - the spotlight looks inside one '
                 'named box and the table is not in it, so hovering a curve would lift the '
                 'curve and leave the columns alone')
        if lb.get('expand') != 1:
            fail('compare: the fullscreen explorer button is missing - and the chart '
                 'double-click looks for it, so its absence also breaks reset-zoom')
        if lb.get('badD'):
            fail('compare: %s overlay path(s) contain NaN / Infinity / undefined coordinates '
                 '- the chart would render blank' % lb.get('badD'))
        if lb.get('shortD'):
            fail('compare: %s overlay path(s) have no line segment at all' % lb.get('shortD'))
        if lb.get('chips') != 3:
            fail('compare: %s legend chips for 3 picked runs' % lb.get('chips'))
        if lb.get('rm') != 3 or lb.get('clr') != 1:
            fail('compare: remove/clear controls are rm=%s clr=%s, expected 3 and 1'
                 % (lb.get('rm'), lb.get('clr')))
        if (lb.get('cols') or 0) < 4:
            fail('compare: metric table has %s header cells, expected 4 (corner + 3 runs)'
                 % lb.get('cols'))
        if (lb.get('rows') or 0) < 15:
            fail('compare: metric table has %s rows, expected at least 15 (header, band captions, measures)'
                 % lb.get('rows'))
        if (lb.get('best') or 0) < 5:
            fail('compare: %s best-in-row marks, expected at least 5 (net, MAR, PF, EV R, R/YR, '
                 'drawdown - win rate, trades and years are not contests)' % lb.get('best'))
        if not (lb.get('apx') or 0) >= 1:
            fail('compare: no cell marked ~ - the run with no stored lockbox drawdown should '
                 'derive one from its saved curve and say so')
        if 'no equity curve' not in (lb.get('note') or ''):
            fail('compare: the note does not disclose the run with no curve (note=%r)'
                 % (lb.get('note') or '')[:180])
        if 'under-state' not in (lb.get('note') or ''):
            fail('compare: the note does not disclose that a derived drawdown under-states '
                 '(note=%r)' % (lb.get('note') or '')[:180])
        for _k in ('is', 'lb', 'full'):
            _note = (per.get(_k) or {}).get('note') or ''
            if 'thinned for storage on every' not in _note:
                fail('compare: F32 -- the %s stage note does not disclose that the chart '
                     'drawdown tag is read off a thinned curve on every stage, not only '
                     'walk-forward (note=%r)' % (_k, _note[-260:]))
        if not any('/' in c for c in ((lb.get('row') or {}).get('FOLDS HELD') or [])):
            fail('compare: FOLDS HELD renders no fold count on any run (%r) - the '
                 'walk-forward reader is not carrying held/n'
                 % ((lb.get('row') or {}).get('FOLDS HELD')))
        _fn = ((per.get('full') or {}).get('row') or {}).get('NET') or []
        if '$320,000' not in _fn:
            fail("compare: the book's whole-run NET is %r, expected $320,000 - falling back "
                 'to best_pnl_usd gives its PRE-LOCKBOX net under a column labelled end to '
                 'end' % _fn)
        if not (r.get('emptyCall') == 'OK' and r.get('emptyHold') and r.get('emptyGo')):
            fail('compare: empty state call=%s hold=%s leaderboard-link=%s'
                 % (r.get('emptyCall'), r.get('emptyHold'), r.get('emptyGo')))

    # case 8: runboard -- MAR must be ANNUALISED, i.e. (net / years) / drawdown.
    # The expectation is computed here from the fixture's own saved lockbox block, so it
    # tracks the fixture instead of being a number typed into the gate.
    r = cases.get('runboard', {})
    per = r.get('per') or {}
    lbc = per.get('lb') or {}
    want = None
    def _lb_warm_of(fx):
        # mirrors index.html's _lbWarmOf (2026-09-28): a cold lockbox (no validate.windows.
        # warm_days) whose gate_validate.ungated_lockbox plausibly reproduces a warm re-run
        # (a trade count no more than 5%-of-cold below the cold count) is read from that
        # continuous replay instead of the run's own cold validate.lockbox figure.
        V = fx.get('validate') or {}
        lb0 = V.get('lockbox') or {}
        if not lb0 or (V.get('windows') or {}).get('warm_days'):
            return lb0
        g = (fx.get('gate_validate') or {}).get('ungated_lockbox') or {}
        wT, wN = g.get('num_trades'), g.get('total_pnl')
        if wT is None or wN is None:
            return lb0
        cT, cN = lb0.get('trades'), lb0.get('pnl')
        differs = (cN is None) or (cT is not None and wT != cT) or (cN is not None and abs(wN - cN) > 1e-6)
        same = (cT is None) or (wT >= cT - max(2, round(cT * 0.05)))
        if not differs or not same:
            return lb0
        return {'pnl': wN, 'dd': abs(g.get('max_drawdown') or 0), 'trades': wT,
                'from': lb0.get('from'), 'to': lb0.get('to')}
    try:
        V = (fixture.get('validate') or {})
        lb = V.get('lockbox') or {}
        eff = _lb_warm_of(fixture)
        mult = float(fixture.get('multiplier') or 20)
        net = float(eff['pnl']) * mult
        ddv = abs(float(eff['dd'])) * mult
        d0 = datetime.datetime.strptime(str(lb['from'])[:10], '%Y-%m-%d')
        d1 = datetime.datetime.strptime(str(lb['to'])[:10], '%Y-%m-%d')
        yrs = (d1 - d0).days / 365.25
        want = '%.2f' % ((net / yrs) / ddv)
        naive = '%.2f' % (net / ddv)
    except Exception as e:
        want, naive = None, None
        print('  (runboard: could not derive the expected MAR from the fixture: %s)' % e)
    rb_ok = (r.get('call') == 'OK'
             and all((per.get(k) or {}).get('call') == 'OK' for k in ('lb', 'is', 'full'))
             and not any((per.get(k) or {}).get('uncaught') for k in ('lb', 'is', 'full'))
             and lbc.get('hasMarRow')
             and (want is None or lbc.get('mar') == want))
    line('runboard', rb_ok, 'lb MAR=%s (annualised=%s, net/dd would be %s) is=%s full=%s'
         % (lbc.get('mar'), want, naive,
            (per.get('is') or {}).get('mar'), (per.get('full') or {}).get('mar')))
    if not rb_ok:
        for k in ('lb', 'is', 'full'):
            p = per.get(k) or {}
            if p.get('call') != 'OK':
                fail('runboard: %s sample threw -- %s' % (k, str(p.get('call'))[:300]))
            if p.get('uncaught'):
                fail('runboard: %s uncaught -- %s' % (k, p['uncaught'][0][:200]))
        if not lbc.get('hasMarRow'):
            fail('runboard: no MAR row rendered on the lockbox sample')
        elif want is not None and lbc.get('mar') != want:
            fail('runboard: lockbox MAR reads %s, expected the ANNUALISED %s. %s is net over '
                 'drawdown with no years in it -- the whole point of this case.'
                 % (lbc.get('mar'), want,
                    ('That is exactly ' + str(naive) + ', which') if lbc.get('mar') == naive
                     else 'The app-wide definition since v73.460'))

    # case 9: hosted views
    r = cases.get('hosted', {})
    per = r.get('per') or {}
    hosted_ok = (r.get('call') == 'OK'
                 and all((per.get(v) or {}).get('call') == 'OK' for v in ('board', 'runs', 'feat'))
                 and all(not (per.get(v) or {}).get('errors') and not (per.get(v) or {}).get('uncaught')
                         for v in ('board', 'runs', 'feat'))
                 and all(((per.get(v) or {}).get('len') or 0) > 2000 for v in ('board', 'runs', 'feat'))
                 and all((per.get(v) or {}).get('screenBtns') == 1 for v in ('board', 'runs', 'feat'))
                 and all((per.get(v) or {}).get('viewBtns') == 6 for v in ('board', 'runs', 'feat'))
                 and all(not (per.get(v) or {}).get('oldPills') for v in ('board', 'runs', 'feat')))
    line('hosted', hosted_ok, ' '.join('%s=(call=%s len=%s scr=%s view=%s pills=%s)'
         % (v, (per.get(v) or {}).get('call'), (per.get(v) or {}).get('len'),
            (per.get(v) or {}).get('screenBtns'), (per.get(v) or {}).get('viewBtns'),
            (per.get(v) or {}).get('oldPills')) for v in ('board', 'runs', 'feat')))
    if not hosted_ok:
        for v in ('board', 'runs', 'feat'):
            p = per.get(v) or {}
            if p.get('call') != 'OK':
                fail('hosted: the %s view threw -- %s' % (v, str(p.get('call'))[:300]))
            if p.get('errors'):
                fail('hosted: %s console.error -- %s' % (v, p['errors'][0][:200]))
            if p.get('uncaught'):
                fail('hosted: %s uncaught -- %s' % (v, p['uncaught'][0][:200]))
            if (p.get('len') or 0) <= 2000:
                fail('hosted: the %s view rendered almost nothing (%s chars) - a feature that '
                     'is now only reachable here has gone missing' % (v, p.get('len')))
            if p.get('screenBtns') != 2 or p.get('viewBtns') != 6:
                fail('hosted: %s lost its navigation (screen=%s view=%s, want 2 and 6) - there '
                     'would be no way back out of it' % (v, p.get('screenBtns'), p.get('viewBtns')))
            if p.get('oldPills'):
                fail('hosted: %s still shows the old VIEW pills, which jump to a tab that is no '
                     'longer on the rail' % v)


    # case 10: books -- the old tab BOOKS tile, drawn natively on the new tab
    r = cases.get('books', {})
    per = r.get('per') or {}
    lbb, wfb = (per.get('lb') or {}), (per.get('wf') or {})
    books_ok = (r.get('call') == 'OK'
                and all((per.get(k) or {}).get('call') == 'OK' for k in ('lb', 'is', 'full', 'wf'))
                and not any((per.get(k) or {}).get('errors') or (per.get(k) or {}).get('uncaught')
                            for k in ('lb', 'is', 'full', 'wf'))
                and lbb.get('ths') == 10
                and (lbb.get('liveRows') or 0) >= 1
                and (lbb.get('statRows') or 0) >= 4
                and lbb.get('note') and lbb.get('launcher')
                and (lbb.get('viewBtns') or 0) >= 5 and (lbb.get('booksBtn') or 0) >= 1
                and (wfb.get('ths') or 0) == 0
                and wfb.get('noWf') and wfb.get('hold')
                and (wfb.get('bodyRows') or 0) == 0)
    line('books', books_ok, 'lb=(call=%s th=%s live=%s static=%s note=%s launcher=%s go=%s view=%s) '
         'wf=(call=%s th=%s rows=%s explains=%s) is=%s full=%s'
         % (lbb.get('call'), lbb.get('ths'), lbb.get('liveRows'), lbb.get('statRows'),
            lbb.get('note'), lbb.get('launcher'), lbb.get('goRunboard'),
            str(lbb.get('viewBtns')) + '/books=' + str(lbb.get('booksBtn')),
            wfb.get('call'), wfb.get('ths'), wfb.get('bodyRows'), wfb.get('noWf'),
            (per.get('is') or {}).get('bodyRows'), (per.get('full') or {}).get('bodyRows')))
    if not books_ok:
        for k in ('lb', 'is', 'full', 'wf'):
            p = per.get(k) or {}
            if p.get('call') != 'OK':
                fail('books: the %s stage threw -- %s' % (k, str(p.get('call'))[:300]))
            if p.get('errors'):
                fail('books: %s console.error -- %s' % (k, p['errors'][0][:200]))
            if p.get('uncaught'):
                fail('books: %s uncaught -- %s' % (k, p['uncaught'][0][:200]))
        if lbb.get('ths') != 10:
            fail('books: the table has %s header cells, expected 10 (#, STRATEGY, VERSION, '
                 'NET, PF, MAX DD, MAR, TRADES, WF, VERDICT)' % lbb.get('ths'))
        if (lbb.get('liveRows') or 0) < 1:
            fail('books: no live book row rendered for a run that carries a book block - the '
                 'row source that matters most is dead')
        if (lbb.get('statRows') or 0) < 4:
            fail('books: %s offline rows rendered, expected the 4 hard-coded ones'
                 % lbb.get('statRows'))
        if not lbb.get('note'):
            fail('books: the provenance note under the table is missing')
        if not lbb.get('launcher'):
            fail('books: the RUN A BOOK launcher is missing - it lives on this view now, and '
                 'nothing else points at where it used to be')
        if (lbb.get('viewBtns') or 0) < 5 or (lbb.get('booksBtn') or 0) < 1:
            fail('books: the view strip reads %s buttons with %s BOOKS pill - the strip is '
                 'incomplete or BOOKS is not on it'
                 % (lbb.get('viewBtns'), lbb.get('booksBtn')))
        if (wfb.get('ths') or 0) != 0 or (wfb.get('bodyRows') or 0) != 0:
            fail('books: the walk-forward stage still draws a table (th=%s rows=%s). A book '
                 'pools its legs over one window and tunes nothing, so every cell would be '
                 'blank or invented' % (wfb.get('ths'), wfb.get('bodyRows')))
        if not (wfb.get('noWf') and wfb.get('hold')):
            fail('books: the walk-forward stage does not explain why there is nothing to show')

    # TASK 1 (RUNBOARD backlog item D): TRADES / YR, WORST MONTH, LONGEST FLAT STRETCH.
    # Expected figures hand-computed from the seeded regime.monthly grids -- see the JS case
    # comment for the full derivation (review 2026-09-23: IS stretch + partial-grid run).
    r = cases.get('task1rb', {})
    per = r.get('per') or {}

    def _row(stage, label):
        return (((per.get(stage) or {}).get('row') or {}).get(label) or [])
    t1_ok = (r.get('call') == 'OK'
             and all((per.get(k) or {}).get('call') == 'OK' for k in ('full', 'is', 'lb', 'wf'))
             # the full-grid run
             and any(v == '-$5k Jul ’20' for v in _row('full', 'WORST MONTH'))
             and any(v == '10 mo' for v in _row('full', 'LONGEST FLAT STRETCH'))
             and any(v == '-$5k Jul ’20' for v in _row('is', 'WORST MONTH'))
             and any(v == '2 mo' for v in _row('is', 'LONGEST FLAT STRETCH'))
             and any(v == '$1k Mar ’21' for v in _row('lb', 'WORST MONTH'))
             and any(v == '0 mo' for v in _row('lb', 'LONGEST FLAT STRETCH'))
             # the grid that stops at March 2021: partial on FULL, a dash on LB
             and any(v == '~-$5k Jul ’20' for v in _row('full', 'WORST MONTH'))
             and any(v == '~9 mo' for v in _row('full', 'LONGEST FLAT STRETCH'))
             and _row('lb', 'WORST MONTH').count('—') == 2
             and _row('lb', 'LONGEST FLAT STRETCH').count('—') == 1
             # the book: its own stretch for each stage - whole run on FULL and (it ended
             #   before the lockbox) IS, its lockbox stretch on LB, nothing on WF
             and _row('full', 'WORST MONTH').count('—') == 1
             and any(('~2.0 mo' in v and 'DD span' in v) for v in _row('full', 'LONGEST FLAT STRETCH'))
             and any(('~2.0 mo' in v and 'DD span' in v) for v in _row('is', 'LONGEST FLAT STRETCH'))
             and any(('~0.7 mo' in v and 'DD span' in v) for v in _row('lb', 'LONGEST FLAT STRETCH'))
             and not any('~2.0 mo' in v for v in _row('lb', 'LONGEST FLAT STRETCH'))
             # walk-forward: no month can be read, for runs or the book
             and len(_row('wf', 'WORST MONTH')) == 3 and _row('wf', 'WORST MONTH').count('—') == 3
             and len(_row('wf', 'LONGEST FLAT STRETCH')) == 3 and _row('wf', 'LONGEST FLAT STRETCH').count('—') == 3
             and len(_row('full', 'TRADES / YR')) == 3 and not _row('full', 'AVG $ / TRADE'))
    line('task1rb', t1_ok, 'full worst=%s flat=%s | is worst=%s flat=%s | lb worst=%s flat=%s | wf worst=%s flat=%s | tradesPerYr=%s'
         % (_row('full', 'WORST MONTH'), _row('full', 'LONGEST FLAT STRETCH'),
            _row('is', 'WORST MONTH'), _row('is', 'LONGEST FLAT STRETCH'),
            _row('lb', 'WORST MONTH'), _row('lb', 'LONGEST FLAT STRETCH'),
            _row('wf', 'WORST MONTH'), _row('wf', 'LONGEST FLAT STRETCH'),
            _row('full', 'TRADES / YR')))
    if not t1_ok:
        for k in ('full', 'is', 'lb', 'wf'):
            p = per.get(k) or {}
            if p.get('call') != 'OK':
                fail('task1rb: %s stage threw -- %s' % (k, str(p.get('call'))[:300]))
            if p.get('errors'):
                fail('task1rb: %s console.error -- %s' % (k, p['errors'][0][:200]))
            if p.get('uncaught'):
                fail('task1rb: %s uncaught -- %s' % (k, p['uncaught'][0][:200]))
        if not (_row('full', 'TRADES / YR')
                and _row('full', 'WORST MONTH') and _row('full', 'LONGEST FLAT STRETCH')):
            fail('task1rb: one or more of the three new rows never rendered at all')
        else:
            fail('task1rb: a new row read a figure that does not match the hand-computed grid '
                 '(see the JS case comment for the derivation) -- '
                 'full=%s/%s is=%s/%s lb=%s/%s' % (_row('full', 'WORST MONTH'), _row('full', 'LONGEST FLAT STRETCH'),
                                                    _row('is', 'WORST MONTH'), _row('is', 'LONGEST FLAT STRETCH'),
                                                    _row('lb', 'WORST MONTH'), _row('lb', 'LONGEST FLAT STRETCH')))

    # F41 (audit3_report.md): a malformed saved cmpIds / cmpSets shape must not blank
    # RUNBOARD, PICK RUNS or FEATURES.
    r = cases.get('f41badshape', {})
    per = r.get('per') or {}
    f41_ok = (r.get('call') == 'OK'
              and all((per.get(v) or {}).get('call') == 'OK' for v in ('board', 'runs', 'feat'))
              and all((per.get(v) or {}).get('len', -1) > 200 for v in ('board', 'runs', 'feat'))
              and not any((per.get(v) or {}).get('errors') or (per.get(v) or {}).get('uncaught')
                          for v in ('board', 'runs', 'feat')))
    line('f41badshape', f41_ok, 'board=(call=%s len=%s) runs=(call=%s len=%s) feat=(call=%s len=%s)'
         % (tuple(x for v in ('board', 'runs', 'feat') for x in ((per.get(v) or {}).get('call'), (per.get(v) or {}).get('len')))))
    if not f41_ok:
        for v in ('board', 'runs', 'feat'):
            p = per.get(v) or {}
            if p.get('call') != 'OK':
                fail('f41badshape: %s view threw on a malformed cmpIds/cmpSets shape -- %s' % (v, str(p.get('call'))[:400]))
            if p.get('errors'):
                fail('f41badshape: %s console.error -- %s' % (v, p['errors'][0][:200]))
            if p.get('uncaught'):
                fail('f41badshape: %s uncaught -- %s' % (v, p['uncaught'][0][:200]))
            if p.get('call') == 'OK' and p.get('len', -1) <= 200:
                fail('f41badshape: %s rendered almost nothing (%s chars) - a swallowed error blanked the screen instead of throwing where we can see it' % (v, p.get('len')))

    # case 11: top runs
    r = cases.get('toprun', {})
    per = r.get('per') or {}
    b, w = (per.get('best') or {}), (per.get('worst') or {})
    top_ok = (r.get('call') == 'OK'
              and not b.get('errors') and not b.get('uncaught')
              and b.get('tabs') == 3 and w.get('tabs') == 3
              and (b.get('n') or 0) >= 2 and (w.get('n') or 0) >= 2
              and b.get('first') == r.get('betterId')      # the better run leads BEST
              and w.get('first') != b.get('first'))        # and does not lead WORST
    line('toprun', top_ok, 'best=(call=%s tabs=%s n=%s first=%s) worst=(first=%s) better=%s off=(%s rows=%s)'
         % (b.get('call'), b.get('tabs'), b.get('n'), b.get('first'), w.get('first'),
            r.get('betterId'), r.get('offCall'), r.get('offRows')))
    if not top_ok:
        for k in ('best', 'worst'):
            p = per.get(k) or {}
            if p.get('call') != 'OK':
                fail('toprun: %s threw -- %s' % (k, str(p.get('call'))[:300]))
            if p.get('errors'):
                fail('toprun: %s console.error -- %s' % (k, p['errors'][0][:200]))
        if b.get('tabs') != 3:
            fail('toprun: %s tabs, expected BEST / WORST / NEWEST' % b.get('tabs'))
        if (b.get('n') or 0) < 2:
            fail('toprun: only %s rows listed for two runs' % b.get('n'))
        if b.get('first') != r.get('betterId'):
            fail('toprun: BEST leads with run %s, but %s is the better run on this read'
                 % (b.get('first'), r.get('betterId')))
        if w.get('first') == b.get('first'):
            fail('toprun: BEST and WORST lead with the same run, so the ordering is not '
                 'reversing')

    # case 12: champions source
    r = cases.get('champions', {})
    ch_ok = (r.get('call') == 'OK' and not r.get('errors') and not r.get('uncaught')
             and r.get('srcBtns') == 2
             and r.get('chips') == 1                      # one family, one champion
             and (r.get('ids') or []) == [r.get('expect')]
             and r.get('rm') == 0 and r.get('clr') == 0    # nothing to remove; it fills itself
             and r.get('leadChamp') == r.get('expect'))    # and the leaderboard agrees
    line('champions', ch_ok, 'call=%s src=%s chips=%s ids=%s expect=%s rm=%s clr=%s lead=%s'
         % (r.get('call'), r.get('srcBtns'), r.get('chips'), r.get('ids'), r.get('expect'),
            r.get('rm'), r.get('clr'), r.get('leadChamp')))
    if not ch_ok:
        if r.get('call') != 'OK':
            fail('champions: renderApp threw -- %s' % str(r.get('call'))[:300])
        if r.get('srcBtns') != 2:
            fail('champions: %s source buttons, expected PICKED and CHAMPIONS' % r.get('srcBtns'))
        if r.get('chips') != 1:
            fail('champions: %s chips for one family - it should show one champion each'
                 % r.get('chips'))
        if (r.get('ids') or []) != [r.get('expect')]:
            fail('champions: the overlay shows %s, expected the crowned run %s'
                 % (r.get('ids'), r.get('expect')))
        if r.get('rm') or r.get('clr'):
            fail('champions: remove/clear controls are showing (rm=%s clr=%s) on a list that '
                 'fills itself' % (r.get('rm'), r.get('clr')))
        if r.get('leadChamp') != r.get('expect'):
            fail('champions: the leaderboard names %s as champion but the overlay shows %s - '
                 'the two screens are not reading one rule'
                 % (r.get('leadChamp'), r.get('expect')))

    # case 13: the SETS sheet on the overlay + the BOOK launcher on BOOKS
    r = cases.get('sets', {})
    bm = r.get('bkModal') or {}
    sets_ok = (r.get('call') == 'OK' and r.get('shutCall') == 'OK'
               and r.get('champCall') == 'OK' and r.get('bkCall') == 'OK'
               and r.get('mtCall') == 'OK'
               and not r.get('errors') and not r.get('uncaught')
               # open on PICKED: opener, both tabs, the +, a close on each, the saved set
               # with its rename/delete, and the save-current control -- all wired
               and r.get('openBtn') == 1 and (r.get('tabs') or 0) >= 2
               and r.get('tabNew') == 1 and (r.get('tabDel') or 0) >= 2
               and (r.get('setChips') or 0) >= 1 and r.get('setSave') == 1
               and (r.get('setRen') or 0) >= 1 and (r.get('setDel') or 0) >= 1
               and r.get('tabWired') and r.get('saveWired')
               # closed: opener only
               and r.get('shutBtn') == 1 and r.get('shutTabs') == 0 and r.get('shutSave') == 0
               # nothing picked: the sheet is still there, and still wired
               and r.get('mtHold') and r.get('mtBtn') == 1 and (r.get('mtTabs') or 0) >= 2
               and r.get('mtSave') == 1 and (r.get('mtSets') or 0) >= 1 and r.get('mtWired')
               # champions: nothing, and it says why
               and r.get('champBtn') == 0 and r.get('champTabs') == 0
               and r.get('champSave') == 0 and r.get('champSets') == 0
               and r.get('champSays')
               # the launcher, on BOOKS, wired, opening the real panel
               and r.get('bkBtn') == 1 and r.get('bkWired') and not r.get('bkOldLine')
               and bm.get('run') == 1 and bm.get('cancel') == 1 and (bm.get('legs') or 0) >= 1
               and bm.get('from') == 1 and bm.get('to') == 1 and bm.get('lb') == 1
               and bm.get('nm') == 1 and bm.get('win') == 1
               and r.get('bkModalGone')
               and not r.get('bkAlert') and not r.get('bkModalErr'))
    line('sets', sets_ok,
         'open=(btn=%s tabs=%s new=%s del=%s sets=%s save=%s ren=%s sdel=%s wired=%s/%s) '
         'shut=(btn=%s tabs=%s save=%s) empty=(hold=%s btn=%s tabs=%s save=%s sets=%s wired=%s) '
         'champ=(btn=%s tabs=%s sets=%s says=%s) '
         'books=(btn=%s wired=%s oldline=%s modal=%s alert=%r)'
         % (r.get('openBtn'), r.get('tabs'), r.get('tabNew'), r.get('tabDel'),
            r.get('setChips'), r.get('setSave'), r.get('setRen'), r.get('setDel'),
            r.get('tabWired'), r.get('saveWired'),
            r.get('shutBtn'), r.get('shutTabs'), r.get('shutSave'),
            r.get('mtHold'), r.get('mtBtn'), r.get('mtTabs'), r.get('mtSave'),
            r.get('mtSets'), r.get('mtWired'),
            r.get('champBtn'), r.get('champTabs'), r.get('champSets'), r.get('champSays'),
            r.get('bkBtn'), r.get('bkWired'), r.get('bkOldLine'), bm, r.get('bkAlert')))
    if not sets_ok:
        for k, lbl in (('call', 'overlay/open'), ('shutCall', 'overlay/closed'),
                       ('champCall', 'overlay/champions'), ('mtCall', 'overlay/nothing-picked'),
                       ('bkCall', 'books')):
            if r.get(k) != 'OK':
                fail('sets: the %s render threw -- %s' % (lbl, str(r.get(k))[:300]))
        if r.get('errors'):
            fail('sets: console.error -- %s' % r['errors'][0][:200])
        if r.get('uncaught'):
            fail('sets: uncaught -- %s' % r['uncaught'][0][:200])
        if r.get('openBtn') != 1:
            fail('sets: %s TABS + SETS openers on the overlay, expected exactly 1'
                 % r.get('openBtn'))
        if (r.get('tabs') or 0) < 2 or r.get('tabNew') != 1 or (r.get('tabDel') or 0) < 2:
            fail('sets: the sheet drew %s tab chips, %s add controls and %s close controls '
                 '-- two saved tabs should give two chips, one +, and a close on each'
                 % (r.get('tabs'), r.get('tabNew'), r.get('tabDel')))
        if (r.get('setChips') or 0) < 1 or r.get('setSave') != 1:
            fail('sets: %s saved-set chips and %s save-current controls, expected the one '
                 'saved set and exactly one save control' % (r.get('setChips'), r.get('setSave')))
        if (r.get('setRen') or 0) < 1 or (r.get('setDel') or 0) < 1:
            fail('sets: the saved set has no rename (%s) or no delete (%s) control'
                 % (r.get('setRen'), r.get('setDel')))
        if not (r.get('tabWired') and r.get('saveWired')):
            fail('sets: the sheet controls are drawn but dead (tab wired=%s, save wired=%s) '
                 '-- which looks exactly like a working screen'
                 % (r.get('tabWired'), r.get('saveWired')))
        if r.get('shutBtn') != 1 or r.get('shutTabs') or r.get('shutSave'):
            fail('sets: with the sheet closed the overlay still shows %s tab chips and %s '
                 'save controls (opener=%s)'
                 % (r.get('shutTabs'), r.get('shutSave'), r.get('shutBtn')))
        if not (r.get('mtHold') and r.get('mtBtn') == 1 and (r.get('mtTabs') or 0) >= 2
                and r.get('mtSave') == 1 and (r.get('mtSets') or 0) >= 1 and r.get('mtWired')):
            fail('sets: with nothing picked the overlay shows hold=%s opener=%s tabs=%s '
                 'save=%s sets=%s wired=%s -- after CLEAR, switching to a tab that has runs '
                 'in it is the only way back, so the sheet has to survive an empty comparison'
                 % (r.get('mtHold'), r.get('mtBtn'), r.get('mtTabs'), r.get('mtSave'),
                    r.get('mtSets'), r.get('mtWired')))
        if (r.get('champBtn') or r.get('champTabs') or r.get('champSave')
                or r.get('champSets')):
            fail('sets: CHAMPIONS still shows sheet controls (opener=%s tabs=%s save=%s '
                 'sets=%s) -- that list refills itself, so they would be dead'
                 % (r.get('champBtn'), r.get('champTabs'), r.get('champSave'),
                    r.get('champSets')))
        if not r.get('champSays'):
            fail('sets: CHAMPIONS hides the sheet without saying why')
        if r.get('bkBtn') != 1:
            fail('sets: %s [data-booknew] buttons on the BOOKS view, expected exactly 1'
                 % r.get('bkBtn'))
        if not r.get('bkWired'):
            fail('sets: the RUN A BOOK button on BOOKS has no handler')
        if r.get('bkOldLine'):
            fail('sets: the BOOKS view still says the launcher lives on the RUNBOARD view')
        if r.get('bkModalErr'):
            fail('sets: opening the book panel threw -- %s' % r['bkModalErr'])
        if r.get('bkAlert'):
            fail('sets: the book launcher refused to open -- %s' % r['bkAlert'])
        if not (bm.get('run') == 1 and bm.get('cancel') == 1 and (bm.get('legs') or 0) >= 1
                and bm.get('from') == 1 and bm.get('to') == 1 and bm.get('lb') == 1
                and bm.get('nm') == 1 and bm.get('win') == 1):
            fail('sets: the book panel is not the launcher -- %s (want >=1 leg checkbox and '
                 'one each of FROM, TO, LOCKBOX MONTHS, NAME, the window readout, QUEUE BOOK '
                 'and CANCEL)' % bm)
        if not r.get('bkModalGone'):
            fail('sets: CANCEL did not close the book panel')


    # case 14: a gate row is plottable on the WALK-FORWARD stage
    #   600 gate rows - every one on the board, the same 40 on each of 15 runs - were off
    #   the chart because the gate row reported no walk-forward figure at all. Other rows
    #   on this board legitimately record nothing for a walk-forward stretch (a sweep row
    #   from the studies registry has no such slice), so this asserts the GATE point, not
    #   an empty skip list.
    r = cases.get('gatewf', {})
    dash = '—'
    def _f(x):
        try:
            return float(str(x).replace('R', '').replace(',', '').strip())
        except (TypeError, ValueError):
            return None
    _e, _t, _y = _f(r.get('gateEvr')), _f(r.get('gateTpy')), _f(r.get('gateRpy'))
    tpy_agrees = (_e is not None and _t is not None and _y is not None and _y != 0
                  and abs(_e * _t - _y) / abs(_y) < 0.05)
    _il, _as = (r.get('isLb') or {}), (r.get('allSeg') or {})
    # $/TRD is whole-run money over whole-run trades on EVERY stage tick: tot 12,000 x 20 / 125 trades = $1,920
    _wo = (r.get('wfOnly') or {})
    _ppts = [_wo.get('ppt'), _il.get('ppt'), _as.get('ppt')]
    stages_ok = (all(p == _ppts[2] for p in _ppts) and _ppts[2] not in (None, '', '—')
                 and str(_il.get('trd')).startswith('45') and _il.get('tpy') == '6.4'
                 and str(_as.get('trd')).startswith('125') and _as.get('tpy') == '7.8')
    line('stage-counts', stages_ok, 'IS+LB trades=%r per yr=%r (want 45 / 6.4) | all three trades=%r per yr=%r (want 125 / 7.8) | $/TRD wf/is+lb/all=%r (all equal)'
         % (_il.get('trd'), _il.get('tpy'), _as.get('trd'), _as.get('tpy'), _ppts))
    if not stages_ok:
        fail('stage-counts: IN-SAMPLE + LOCKBOX is not reading the ticked stretches (or all three moved) -- see the stage-counts line')
    # DD5 JOINED THE AXES on 2026-11-08 (owner #181): it is one of the four numbers this project
    #   ranks on and was the only one of them with no axis button, so 'plot the four numbers' was
    #   not something the board could do. It is appended, so the order of the other fourteen - which
    #   this check exists to pin - is unchanged.
    #   The order itself is now deliberate rather than historical: the FOUR NUMBERS come first, in
    #   the order they are always quoted (ROC @ $30k, DD5, DD %, Sortino), and the other eleven
    #   follow in the order they have always been in - they are the ones behind the MORE fold, which
    #   hides them on screen but keeps every one of them in the page.
    _ORDER = ['roc30', 'dd5', 'ddp', 'so', 'sh', 'ddr', 'dd', 'ratio', 'pf', 'wr', 'evr', 'ppt', 'rpy', 'roc', 'raw']
    _ax = r.get('axNew') or {}
    axes_ok = (r.get('axOrdY') == _ORDER and r.get('axOrdX') == _ORDER
               and all(isinstance(v, int) and v >= 1 for v in _ax.values()) and len(_ax) == 6)
    line('axes', axes_ok, 'vertical=%s horizontal=%s gate points on new pairings=%s'
         % (r.get('axOrdY'), r.get('axOrdX'), _ax))
    # THE CONTROL COUNT, REPORTED ON EVERY RUN (owner #181, target under 15 on screen). It is a
    #   reported figure, not yet a hard limit: the scope's own ship order still has the month pills,
    #   the strategy rail and the two tables to come, so pinning a ceiling now would fail the gate
    #   for work that has not been done yet. The number is printed so it cannot be claimed without
    #   being measured, and the ceiling goes in with the last of those pushes.
    _cv = r.get('ctlVisible') or {}
    _cd = r.get('ctlDefault') or {}
    line('control-count', True, 'AS THE BOARD OPENS: %s visible above the first dot %s | with a folded measure ticked: %s visible (%s in the page) %s'
         % (_cd.get('total'), _cd.get('by'), _cv.get('total'), _cv.get('inPage'), _cv.get('by')))
    if not axes_ok:
        fail('axes: the two axis pickers differ from the agreed order, or a new pairing drew no gate point -- see the axes line')
    cols_ok = (r.get('allCall') == 'OK' and r.get('allBad') == 0 and r.get('allRunHeads') == 1
               and r.get('iRun', -1) >= 0 and r.get('iTpy', -1) >= 0 and r.get('tdBad') == 0
               and r.get('runSortable') and r.get('tpySortable')
               and str(r.get('gateRun') or '').startswith(str(r.get('expectRun'))) and tpy_agrees)
    gw_ok = (cols_ok and r.get('call') == 'OK' and not r.get('errors') and not r.get('uncaught')
             and r.get('hasGateRow') and r.get('sums')
             and (r.get('gatePoints') or 0) >= 1
             and r.get('gateMar') not in (None, '', dash)
             and r.get('gateRoc') not in (None, '', dash))
    line('gatewf', gw_ok, 'call=%s gateRow=%s gatePts=%s of %s pts (skip %s of %s) MAR=%r '
         'ROC=%r sums=%s'
         % (r.get('call'), r.get('hasGateRow'), r.get('gatePoints'), r.get('points'),
            r.get('skipN'), r.get('shownN'), r.get('gateMar'), r.get('gateRoc'),
            r.get('sums')))
    line('columns', cols_ok, 'RUN at %s (%r, want %s, sorts=%s) TRADES/YR at %s (%r, sorts=%s) misaligned rows=%s EVR*TPY=%s vs R/YR=%s | ALL: th=%s misaligned=%s RUN headings=%s'
         % (r.get('iRun'), r.get('gateRun'), r.get('expectRun'), r.get('runSortable'), r.get('iTpy'),
            r.get('gateTpy'), r.get('tpySortable'), r.get('tdBad'),
            (None if (_e is None or _t is None) else round(_e * _t, 1)), _y,
            r.get('allTh'), r.get('allBad'), r.get('allRunHeads')))
    if not cols_ok:
        fail('columns: RUN / TRADES-YR columns wrong -- see the columns line above (a misaligned row means a cell was added without its heading, or the reverse)')
    if not gw_ok:
        if r.get('call') != 'OK':
            fail('gatewf: renderApp threw -- %s' % str(r.get('call'))[:300])
        if not r.get('hasGateRow'):
            fail('gatewf: no GATE row rendered at all, so the case proves nothing')
        if not r.get('sums'):
            fail('gatewf: the probe fixture is wrong - in-sample plus walk-forward must add '
                 'up to the pooled pre-lockbox figure, or the split would double-count')
        if (r.get('gatePoints') or 0) < 1:
            fail('gatewf: the GATE row is not on the chart on the walk-forward stage - it is '
                 'reporting no walk-forward figure again (%s points drawn, %s of %s rows off)'
                 % (r.get('points'), r.get('skipN'), r.get('shownN')))
        if r.get('gateMar') in (None, '', dash) or r.get('gateRoc') in (None, '', dash):
            fail('gatewf: the GATE row shows MAR=%r and ROC=%r on the walk-forward stage - a '
                 'dash there means the stage profit is missing again'
                 % (r.get('gateMar'), r.get('gateRoc')))

    # case crowns: knob test never champion, books on pre-lockbox net/DD, star wins; run window
    r = cases.get('crowns', {})
    un, st = str(r.get('unstarred') or ''), str(r.get('starred') or '')
    cap = r.get('capped') or {}
    cap_ok = (len(cap) == 4 and all(v.get('call') == 'OK' and (v.get('txt') == 'NEWEST 4 RUNS' or (v.get('txt') is None and not k.startswith('cmp/')))
                                    and v.get('btns') == 2 and v.get('wired') for k, v in cap.items()))
    cr_ok = (r.get('call') == 'OK' and r.get('starCall') == 'OK' and not r.get('errors')
             and 'top pick' in un and '#910003' in un and '#910001' not in un
             and 'your crown' in st and '#910002' in st
             and r.get('allTxt') in (None, 'ALL 4 RUNS') and r.get('allBtns') == 0 and cap_ok)
    line('crowns', cr_ok, 'unstarred=%r | starred=%r | uncapped=%r btns=%s | capped=%s'
         % (un[:60], st[:60], r.get('allTxt'), r.get('allBtns'), cap))
    if not cr_ok:
        fail('crowns: champion or run-window note wrong -- see the crowns line (want BEST #910003 as top pick with the KNOB TEST passed over, RICH #910002 as your crown once starred, no loaders uncapped, two wired loaders on every screen when capped, with NEWEST 4 RUNS on COMPARE)')
    # case runstages: a RUN row follows the ticked stretch
    r = cases.get('runstages', {})
    ex = r.get('exp') or {}
    def _n(v):
        try:
            return int(str(v).replace(',', '').strip())
        except (TypeError, ValueError):
            return None
    dash = chr(0x2014)
    rs_checks = {
        'wf pf': (r.get('wf') or {}).get('pf') == (ex.get('wf') or {}).get('pf'),
        'wf win': (r.get('wf') or {}).get('wr') == (ex.get('wf') or {}).get('wr'),
        'wf trades': _n((r.get('wf') or {}).get('trd')) == (ex.get('wf') or {}).get('trd'),
        'wf sharpe dashes (no saved boundary)': (r.get('wf') or {}).get('sh') == dash,
        'wf MAR dashes (no saved boundary)': (r.get('wf') or {}).get('mar') == dash,
        'is MAR is a number now that its own measured drawdown is known': (r.get('is') or {}).get('mar') not in (None, '', dash),
        'is+wf MAR from the lockbox boundary, marked ~': str((r.get('pre') or {}).get('mar') or '').startswith('~'),
        'lb pf': (r.get('lb') or {}).get('pf') == (ex.get('lb') or {}).get('pf'),
        'lb trades': _n((r.get('lb') or {}).get('trd')) == (ex.get('lb') or {}).get('trd'),
        'lb MAR not ~ (saved drawdown)': not str((r.get('lb') or {}).get('mar') or '').startswith('~'),
        'is pf': (r.get('is') or {}).get('pf') == (ex.get('is') or {}).get('pf'),
        'is trades': _n((r.get('is') or {}).get('trd')) == (ex.get('is') or {}).get('trd'),
        'all pf': (r.get('all') or {}).get('pf') == (ex.get('all') or {}).get('pf'),
        'all trades': _n((r.get('all') or {}).get('trd')) == (ex.get('all') or {}).get('trd'),
        'is+lb pf dashes': (r.get('islb') or {}).get('pf') == dash,
        'is+lb trades add': _n((r.get('islb') or {}).get('trd')) == (ex.get('islb') or {}).get('trd'),
        'no measured slice: IS dashes EV R': (r.get('badIs') or {}).get('evr') == dash,
        'no measured slice: IS dashes PF': (r.get('badIs') or {}).get('pf') == dash,
        'no measured slice: IS+WF dashes EV R and R/YR': (r.get('badIsWf') or {}).get('evr') == dash and (r.get('badIsWf') or {}).get('rpy') == dash,
        'no measured slice: ALL THREE = the clean run': (r.get('badAll') or {}).get('evr') == (r.get('all') or {}).get('evr') not in (None, '', dash),
    }
    rs_ok = all(rs_checks.values()) and all((r.get(k) or {}).get('call') == 'OK' and (r.get(k) or {}).get('row') for k in ('wf', 'lb', 'is', 'all', 'islb', 'pre', 'badIs', 'badIsWf', 'badAll'))
    line('runstages', rs_ok, 'failed=%s | wf=%s lb=%s is=%s all=%s is+lb=%s | expected=%s'
         % ([k for k, v in rs_checks.items() if not v], r.get('wf'), r.get('lb'), r.get('is'), r.get('all'), r.get('islb'), ex))
    if not rs_ok:
        fail('runstages: a run row is not reading the ticked stretch -- see the runstages line')
    # case fixes346
    r = cases.get('fixes346', {})
    sv, cv = (r.get('rbSaved') or {}), (r.get('rbCurve') or {})
    def _fl(x):
        try:
            return float(str(x).replace('~', '').replace(',', '').strip())
        except (TypeError, ValueError):
            return None
    chk = {
        '6 RUNBOARD full MAR from saved dd': sv.get('mar') == r.get('rbWant'),
        '6 saved dd not marked ~': '~' not in str(sv.get('mar') or '') and '~' not in str(sv.get('dd') or ''),
        '6 curve fallback marked ~': str(cv.get('mar') or '').startswith('~') and str(cv.get('dd') or '').startswith('~'),
        '6 curve fallback never best': not cv.get('marBold'),
        '3 chart MAR = table MAR (per year)': (_fl(r.get('gateMarCell')) is not None and r.get('gateMarPoint') is not None
                                               and abs(_fl(r.get('gateMarCell')) - float(r.get('gateMarPoint'))) < 0.011),
        '4 WF pick sizes on the WF twin': r.get('hybWf') == '$40,000',
        '4 combined tick reads the combined block at its own factor': 'profit of $65,625' in str(r.get('hybWfLbTip') or ''),
        '4 option A: one size for the WF+LB pick, rows add up': (r.get('hybWfAtCombined') == '$26,250' and r.get('hybLbAtCombined') == '$39,375'),
    }
    f346_ok = all(chk.values())
    line('fixes346', f346_ok, 'failed=%s | rb saved=%s curve=%s want=%s | gate MAR cell=%r point=%r | hybrid WF(%s)=%r'
         % ([k for k, v in chk.items() if not v], sv, cv, r.get('rbWant'), r.get('gateMarCell'), r.get('gateMarPoint'), r.get('hybWfHdr'), r.get('hybWf')))
    if not f346_ok:
        fail('fixes346: see the fixes346 line')
    # case lvlall: LEVEL = ALL holds the sweeps AND the runs / configurations
    r = cases.get('lvlall', {})
    c, u = (r.get('cfg') or {}), (r.get('runs') or {})
    la_chk = {
        'configs view: call ok': c.get('call') == 'OK',
        # THE CONFIGURATIONS VIEW HOLDS CONFIGURATIONS. This check used to demand the opposite
        #   and passed on a defect: with LEVEL folded into one chip, ML CONFIGS derived the ALL
        #   level for one build and drew the whole registry - 1,722 rows against the 6 this
        #   fixture holds. The sweeps belong on ALL, asserted in the runs view below.
        'configs view: the registry sweeps are NOT dragged onto it': (c.get('sweeps') or 0) == 0,
        'configs view: config points on Sortino x ROC (WF)': (c.get('gatePts') or 0) >= 1,
        'runs view: call ok': u.get('call') == 'OK',
        'runs view: the run itself listed': (u.get('runRows') or 0) >= 1,
        'runs view: sweeps listed': (u.get('sweeps') or 0) >= 1,
        'runs view: something plotted': (u.get('points') or 0) >= 1,
    }
    la_ok = all(la_chk.values())
    line('lvlall', la_ok, 'failed=%s | configs=%s | runs=%s' % ([k for k, v in la_chk.items() if not v], c, u))
    if not la_ok:
        fail('lvlall: LEVEL = ALL is not showing sweeps together with runs / configurations -- see the lvlall line')
    # case rbhoriz: RUNBOARD sideways reads the same rows as the grid
    r = cases.get('rbhoriz', {})
    per = r.get('per') or {}
    rbh_ok = all(((per.get(sm) or {}).get('v') or {}).get('mar') not in (None, '')
                 and ((per.get(sm) or {}).get('h') or {}).get('mar') == ((per.get(sm) or {}).get('v') or {}).get('mar')
                 and ((per.get(sm) or {}).get('h') or {}).get('horizTable')
                 for sm in ('lb', 'full'))
    line('rbhoriz', rbh_ok, 'lb=%s full=%s' % (per.get('lb'), per.get('full')))
    if not rbh_ok:
        fail('rbhoriz: RUNBOARD sideways does not show the grid rows (MAR differs from the vertical grid) -- see the rbhoriz line')
    # case smalls: CHAMPIONS names its ranking; ticks carry their unit; no garbled lockbox tooltip
    r = cases.get('smalls', {})
    sm_chk = {
        'all three renders OK': all(r.get(k) == 'OK' for k in ('champCall', 'pickCall', 'tickCall')),
        'champions label names the ranking': bool(r.get('champLabel')) and ' BY MAR ON LB' in str(r.get('champLabel')),
        'RANK ON on CHAMPIONS': (r.get('champRankBtns') or 0) == 4,
        'no RANK ON on PICKED': (r.get('pickRankBtns') or 0) == 0,
        'ROC ticks carry %': (r.get('pctTicks') or 0) >= 2,
    }
    sm_ok = all(sm_chk.values())
    line('smalls', sm_ok, 'failed=%s | %s' % ([k for k, v in sm_chk.items() if not v], {k: r.get(k) for k in ('champLabel', 'champRankBtns', 'pickRankBtns', 'pctTicks')}))
    if not sm_ok:
        fail('smalls: see the smalls line')
    # case rbstage: hosted RUNBOARD follows the COMPARE tab's one STAGE
    r = cases.get('rbstage', {})
    rbw = (cases.get('runboard') or {}).get('per') or {}
    want_is, want_lb = (rbw.get('is') or {}).get('mar'), (rbw.get('lb') or {}).get('mar')
    rs_chk = {
        'renders OK': all(r.get(k) == 'OK' for k in ('isCall', 'lbCall', 'wfCall', 'oldCall')),
        'hosted IS reads the tab stage (not SAMPLE LB)': r.get('isMar') == want_is and want_is is not None,
        'hosted LB reads the tab stage (not SAMPLE IS)': r.get('lbMar') == want_lb and want_lb is not None,
        # v73.817: the board reads the saved walk-forward test, so the WF sample is a real
        # sample. Only the BOOKS table is held (its walk-forward entry is a held count, not
        # figures). A run with no saved test dashes; it no longer takes the whole view down.
        'hosted WF keeps its panels and holds only BOOKS': (bool(r.get('wfHold')) and bool(r.get('wfTab'))
                                                           and bool(r.get('wfFunnel')) and (r.get('wfRows') or 0) == 1),
        'hosted WF dashes a run that saved no walk-forward test': r.get('wfMar') in ('\u2014', None),
        'old tab SAMPLE click leaves the COMPARE stage alone': r.get('oldClickStage') == 'is',
        'SAMPLE click sets the tab stage': r.get('afterClick') == 'full',
        'outside COMPARE keeps its own SAMPLE': r.get('oldMar') == want_lb and not r.get('oldWfTab'),
    }
    rs2_ok = all(rs_chk.values())
    line('rbstage', rs2_ok, 'failed=%s | %s | want is=%s lb=%s' % ([k for k, v in rs_chk.items() if not v], {k: r.get(k) for k in ('isMar', 'lbMar', 'wfHold', 'wfMar', 'wfTab', 'wfFunnel', 'wfRows', 'afterClick', 'oldMar', 'oldWfTab', 'oldClickStage')}, want_is, want_lb))
    if not rs2_ok:
        fail('rbstage: see the rbstage line')
    # case a_champpf: FULL PF is the champion's own reading (item 1)
    r = cases.get('a_champpf', {})
    def _f(v):
        m = re.match(r'~?(-?[0-9.]+)', str(v))
        return float(m.group(1)) if m else None
    ac_lead = _f(r.get('leadTxt'))
    ac_ovl = _f(r.get('ovlPf'))
    ac_want = r.get('want')
    ac_ok = (r.get('call') == 'OK' and r.get('ovlCall') == 'OK' and r.get('twinCall') == 'OK'
             and r.get('twinOvlCall') == 'OK'
             and ac_lead is not None and ac_want is not None and abs(ac_lead - ac_want) < 0.02
             and not str(r.get('leadTxt') or '').startswith('~')
             and ac_ovl is not None and abs(ac_ovl - ac_want) < 0.02
             and str(r.get('twinTxt') or '').startswith('~')
             and str(r.get('twinOvlPf') or '').startswith('~'))
    line('a_champpf', ac_ok, 'want=%.3f lead=%s ovl=%s twin=%s twinOvl=%s'
         % (ac_want or -1, r.get('leadTxt'), r.get('ovlPf'), r.get('twinTxt'), r.get('twinOvlPf')))
    if not ac_ok:
        fail('a_champpf: FULL PF is not the champion own whole-run reading (item 1) -- see the a_champpf line')

    # case a_champpf_ovl: EV R / R per YR on the OVERLAY matrix carry the SAME ~ mark as
    # PF whenever they are built off a pfApx (rebuilt) PF -- audit round 2, item 1
    r = cases.get('a_champpf_ovl', {})
    aco_ok = (r.get('call') == 'OK'
             and str(r.get('pfB') or '').startswith('~')
             and str(r.get('evB') or '').startswith('~')
             and str(r.get('rpyB') or '').startswith('~')
             and 'rebuilt' in str(r.get('evBTitle') or '')
             and 'rebuilt' in str(r.get('rpyBTitle') or ''))
    line('a_champpf_ovl', aco_ok, 'pfB=%r evB=%r evBTitle=%r rpyB=%r rpyBTitle=%r'
         % (r.get('pfB'), r.get('evB'), r.get('evBTitle'), r.get('rpyB'), r.get('rpyBTitle')))
    if not aco_ok:
        fail('a_champpf_ovl: EV R / R per YR on the OVERLAY FULL matrix do not carry the ~ mark (and best/heat exclusion) when built off a pfApx PF (item 1, round 2)')

    # case a_isyrs: IS years = 0.75 x the tuning window; a book runs date_from -> lockbox_from
    r = cases.get('a_isyrs', {})
    ai_ok = (r.get('call') == 'OK' and r.get('bookCall') == 'OK'
             and r.get('gotYrs') is not None and r.get('wantYrs') is not None
             and abs(r['gotYrs'] - r['wantYrs']) < 0.15
             and _f(r.get('bookMarTxt')) is not None and r.get('wantBookMar') is not None
             and abs(_f(r.get('bookMarTxt')) - r['wantBookMar']) < 0.03
             and r.get('aoCall') == 'OK'
             and r.get('gotAoYrs') is not None and r.get('wantAoYrs') is not None
             and abs(r['gotAoYrs'] - r['wantAoYrs']) < 0.15)
    line('a_isyrs', ai_ok, 'gotYrs=%s wantYrs=%s bookMar=%s wantBookMar=%s gotAoYrs=%s wantAoYrs=%s'
         % (r.get('gotYrs'), r.get('wantYrs'), r.get('bookMarTxt'), r.get('wantBookMar'), r.get('gotAoYrs'), r.get('wantAoYrs')))
    if not ai_ok:
        fail('a_isyrs: IS years is not 0.75 of the tuning window, or a book IS MAR does not run date_from -> lockbox_from, or a plain Auto-Optimize run with an emoji-prefixed scope is not corrected (item 5)')

    # case a_wfyrs: WF R / YR on the leaderboard/overlay equals EXPLORE's own run-row reading
    r = cases.get('a_wfyrs', {})
    aw_lead = _f(r.get('leadRpy'))
    aw_exp = _f(r.get('exploreRpy'))
    aw_ok = (r.get('call') == 'OK' and r.get('leadCall') == 'OK' and r.get('marCall') == 'OK'
             and aw_lead is not None and aw_exp is not None and abs(aw_lead - aw_exp) <= max(0.3, 0.03 * abs(aw_exp))
             # v73.817: the reason is the saved test's own. run_report.json has none, so it
             # reads 'saved before walk-forward detail was recorded' rather than claiming a
             # curve cut was attempted.
             and 'saved before walk-forward detail was recorded' in str(r.get('marTitle') or ''))
    line('a_wfyrs', aw_ok, 'lead=%s explore=%s marTitle=%r'
         % (r.get('leadRpy'), r.get('exploreRpy'), r.get('marTitle')))
    if not aw_ok:
        fail('a_wfyrs: leaderboard WF R / YR does not match EXPLORE own run-row reading, or the WF MAR dash reason still claims a cut was attempted (item 9)')

    # case a_famlabel: two unregistered strategies sharing a tag render two distinct names
    r = cases.get('a_famlabel', {})
    af_ok = (r.get('call') == 'OK' and (r.get('rowsN') or 0) >= 2
             and r.get('labelA') and r.get('labelB') and r.get('labelA') != r.get('labelB'))
    line('a_famlabel', af_ok, 'rowsN=%s labelA=%r labelB=%r' % (r.get('rowsN'), r.get('labelA'), r.get('labelB')))
    if not af_ok:
        fail('a_famlabel: two unregistered strategies still render the same shared tag as their family name (item 10)')
    # same case, second surface: the OVERLAY equity-chart legend / fullscreen multi-curve
    # explorer label (window._cmpEqxSeries) must not collapse the same two files either
    af2_ok = (r.get('ovlCall') == 'OK'
             and r.get('eqLabelA') and r.get('eqLabelB') and r.get('eqLabelA') != r.get('eqLabelB'))
    line('a_famlabel_ovl', af2_ok, 'eqLabelA=%r eqLabelB=%r' % (r.get('eqLabelA'), r.get('eqLabelB')))
    if not af2_ok:
        fail('a_famlabel_ovl: the OVERLAY equity-chart legend / fullscreen explorer still renders the same shared tag for two unregistered strategies (item 10, window._cmpEqxSeries label)')

    # case a_starruns: a run visible only via window._starRuns still heads its family
    r = cases.get('a_starruns', {})
    as_ok = (r.get('call') == 'OK' and r.get('famFound') and r.get('isCrown') and r.get('noteTxt'))
    line('a_starruns', as_ok, 'famFound=%s whoTxt=%r noteTxt=%r' % (r.get('famFound'), r.get('whoTxt'), r.get('noteTxt')))
    if not as_ok:
        fail('a_starruns: a run known only via window._starRuns does not head its family, or the run-window note does not name it (item 4)')

    # case a_lbzero: zero-trade lockbox dashes with the true reason; PF exactly 0 (with
    # trades) reads 0.00, not a dash
    r = cases.get('a_lbzero', {})
    az_ok = (r.get('call') == 'OK' and r.get('ovlCall') == 'OK'
             and r.get('zTxt') == u'\u2014'
             and 'took no trades in the lockbox' in str(r.get('zTitle') or '')
             and 'no LB trades' in str(r.get('zWhoTxt') or '').replace(u'\u00b7', '.')
             and '$0' not in str(r.get('zWhoTxt') or '')
             and r.get('pTxt') == '0.00'
             and r.get('ovlPf') == '0.00')
    line('a_lbzero', az_ok, 'zTxt=%r zTitle=%r zWho=%r pTxt=%r ovlPf=%r'
         % (r.get('zTxt'), r.get('zTitle'), r.get('zWhoTxt'), r.get('pTxt'), r.get('ovlPf')))
    if not az_ok:
        fail('a_lbzero: a zero-trade lockbox still reads a $0/0.00 figure instead of a dashed reason, or a lockbox that lost every trade still dashes PF instead of reading 0.00 (item 11a)')

    # case a_topruns: the short-window caveat on TOP RUNS is truthful
    r = cases.get('a_topruns', {})
    at_ok = (r.get('call') == 'OK' and r.get('title')
             and 'leaves runs like this out' not in r['title'])
    line('a_topruns', at_ok, 'title=%r' % r.get('title'))
    if not at_ok:
        fail('a_topruns: the short-window hover still claims the champion list leaves the run out, which is false for the leaderboard (item 11b)')
    # case b_famBook (item 3): a book named after a strategy is not a member of that family
    r = cases.get('b_famBook', {})
    fb_chk = {
        'renders OK': r.get('call') == 'OK',
        # TASK 2 (2026-09-23): the RUNBOARD chip list and its drill-down now key on
        # _c2FamOf (the structural r.book.legs test every book run always satisfies),
        # not _canonFam's own "does the label start with BOOK" guess - so every real
        # book groups the same way here as it already does in the champion pool just
        # above it (_c2FamsOf), under the same 'BOOKS' string. _canonFam keeps its own
        # 'BOOK' singular for the EXPLORE rail below, untouched by this change.
        'RUNBOARD family chips show BOOKS': 'BOOKS' in (r.get('chips') or []),
        'the book does not fold into an ENGU-Q chip': 'ENGU-Q' not in (r.get('chips') or []),
        'EXPLORE strategy rail shows BOOK (fixed for free by the same matcher)': bool(r.get('railHasBook')),
    }
    fb_ok = all(fb_chk.values())
    line('b_famBook', fb_ok, 'failed=%s | chips=%s railHasBook=%s' % ([k for k, v in fb_chk.items() if not v], r.get('chips'), r.get('railHasBook')))
    if not fb_ok:
        fail('b_famBook: see the b_famBook line')

    # case b_rbBooksCol (item 3): the shared champion rule pools books into ONE BOOKS column
    r = cases.get('b_rbBooksCol', {})
    ids = r.get('colIds') or []
    rb2_chk = {
        'renders OK': r.get('call') == 'OK',
        'exactly two columns (the ENGU-Q run + one BOOKS champion)': len(ids) == 2,
        'the real ENGU-Q run keeps its own column': '500011' in ids,
        'the higher net/DD book (BETA) is the BOOKS champion': '500013' in ids,
        'the lower net/DD book (ALPHA) does not get a second column': '500012' not in ids,
    }
    rb2_ok = all(rb2_chk.values())
    line('b_rbBooksCol', rb2_ok, 'failed=%s | colIds=%s' % ([k for k, v in rb2_chk.items() if not v], ids))
    if not rb2_ok:
        fail('b_rbBooksCol: see the b_rbBooksCol line')

    # case b_rbReads (item 6): one set of readers feeds RANK BY and the matrix cells
    r = cases.get('b_rbReads', {})
    rr_chk = {
        'renders OK': r.get('call') == 'OK',
        'exactly two columns': len(r.get('colIds') or []) == 2,
        'FULL PF row is sorted (non-increasing)': bool(r.get('pfNonIncreasing')),
        "P keeps its saved whole-run trade count (5000)": r.get('pTrades') == 5000,
        'P is not marked ~ (it saved a real count)': not r.get('pTradesApx'),
        'Q falls back to the summed count (500) marked ~': r.get('qTrades') == 500 and bool(r.get('qTradesApx')),
        'no best mark on TRADES': (r.get('tradesBest') or 0) == 0,
        'no best mark on WIN %': (r.get('winBest') or 0) == 0,
    }
    rr_ok = all(rr_chk.values())
    line('b_rbReads', rr_ok, 'failed=%s | colIds=%s pfNums=%s pTrades=%s(~%s) qTrades=%s(~%s)' % (
        [k for k, v in rr_chk.items() if not v], r.get('colIds'), r.get('pfNums'),
        r.get('pTrades'), r.get('pTradesApx'), r.get('qTrades'), r.get('qTradesApx')))
    if not rr_ok:
        fail('b_rbReads: see the b_rbReads line')

    # case b_pickStage (item 7): hosted PICK RUNS follows the tab's STAGE
    r = cases.get('b_pickStage', {})
    ps_chk = {
        'renders OK': r.get('call1') == 'OK' and r.get('call2') == 'OK',
        'hosted PICK RUNS lights LOCKBOX (not the stale TOTAL cmpScope)': bool(r.get('lit')),
        'hosted PICK RUNS prints the lockbox net': bool(r.get('net1')) and r.get('net1') not in (None, '', '—'),
        "the old, un-hosted tab keeps reading its own cmpScope (TOTAL) unaffected": bool(r.get('oldTot')),
    }
    ps_ok = all(ps_chk.values())
    line('b_pickStage', ps_ok, 'failed=%s | %s' % ([k for k, v in ps_chk.items() if not v], r))
    if not ps_ok:
        fail('b_pickStage: see the b_pickStage line')

    # case b_rbSmalls (item 11): small RUNBOARD / BOOKS label and read fixes
    r = cases.get('b_rbSmalls', {})
    sm2_chk = {
        'renders OK': all(r.get(k) == 'OK' for k in ('call1', 'call2', 'call3', 'call4')),
        'RUNBOARD tile header reads NET DIVIDE DD, not MAR': bool(r.get('hasNetDdHdr')) and not r.get('hasMarHdr'),
        'RUNBOARD tile header reads SLICES, not WF': bool(r.get('hasSlicesHdr')) and not r.get('hasWfHdr'),
        'RUNBOARD tile note reads NET DIVIDE DD = net divided by...': bool(r.get('noteSaysNetDd')) and not r.get('noteSaysMarEquals'),
        'native BOOKS view header reads SLICES, not WF': bool(r.get('nativeHasSlicesHdr')) and not r.get('nativeHasWfHdr'),
        'native BOOKS view note reads NET DIVIDE DD = net divided by...': bool(r.get('nativeNoteSaysNetDd')) and not r.get('nativeNoteSaysMarEquals'),
        'TOP 10 RECENT dashes a run with no figure (not $0)': bool(r.get('sideRowHasDash')) and not r.get('sideRowHasZero'),
        'live book rows rank by RANK BY (best net/DD first, not newest id first)': r.get('liveOrder') == ['400001', '400002'],
    }
    sm2_ok = all(sm2_chk.values())
    line('b_rbSmalls', sm2_ok, 'failed=%s | %s' % ([k for k, v in sm2_chk.items() if not v], r))
    if not sm2_ok:
        fail('b_rbSmalls: see the b_rbSmalls line')

    # case b_famBookPast (item 3, repair round): Past Runs / RESULTS family chips read BOOK
    # too, via _famKey (not just _canonFam) - _stratMatch's fuzzy version-matching used to
    # resolve a book's own leg-version digit to a real library file and read THAT file's family.
    r = cases.get('b_famBookPast', {})
    fbp_chk = {
        'renders OK': r.get('call') == 'OK',
        'Past Runs family chips show BOOK': 'BOOK' in (r.get('chips') or []),
        'the book does not resolve to ORB via a real library file matching its leg-version digit': 'ORB' not in (r.get('chips') or []),
    }
    fbp_ok = all(fbp_chk.values())
    line('b_famBookPast', fbp_ok, 'failed=%s | chips=%s' % ([k for k, v in fbp_chk.items() if not v], r.get('chips')))
    if not fbp_ok:
        fail('b_famBookPast: see the b_famBookPast line')

    # case b_pfApxExact (item 6, repair round): a run with no walk-forward and no lockbox
    # shows its exact best_pf / best_trades on FULL, never marked ~.
    r = cases.get('b_pfApxExact', {})
    pae_chk = {
        'renders OK': r.get('call') == 'OK',
        'FULL PF shows the exact best_pf (1.55), not marked ~': r.get('pfTxt') == '1.55' and not r.get('pfHasTilde'),
        'FULL TRADES shows the exact best_trades (842), not marked ~': r.get('trTxt') == '842' and not r.get('trHasTilde'),
    }
    pae_ok = all(pae_chk.values())
    line('b_pfApxExact', pae_ok, 'failed=%s | pfTxt=%s trTxt=%s' % ([k for k, v in pae_chk.items() if not v], r.get('pfTxt'), r.get('trTxt')))
    if not pae_ok:
        fail('b_pfApxExact: see the b_pfApxExact line')

    # case b_pickBest (item 3, call-site audit finding): PICK RUNS' own star marker is not
    # trapped by a book's NaN scoreRun the way it used to be.
    r = cases.get('b_pickBest', {})
    pb_chk = {
        'renders OK': r.get('call') == 'OK',
        'the STRONGER book (by pre-lockbox net over drawdown) is starred as best': bool(r.get('strongIsBest')),
        'the WEAKER book (seen first in the id-descending walk) is not starred': not r.get('weakIsBest'),
    }
    pb_ok = all(pb_chk.values())
    line('b_pickBest', pb_ok, 'failed=%s | weakIsBest=%s strongIsBest=%s' % (
        [k for k, v in pb_chk.items() if not v], r.get('weakIsBest'), r.get('strongIsBest')))
    if not pb_ok:
        fail('b_pickBest: see the b_pickBest line')

    # case b_famCombinedGuard (item 3, repair round): a real strategy literally named
    # COMBINED_ALPHA_1_0.py (never a book) must not be swept into BOOK by _canonFam. The book-
    # name test must run on the raw string, before normalisation turns its underscore into a
    # space and manufactures a word boundary the raw name never has.
    r = cases.get('b_famCombinedGuard', {})
    cg_chk = {
        'renders OK': r.get('call') == 'OK',
        "a real strategy literally named COMBINED_... is not folded into BOOK": 'BOOK' not in (r.get('chips') or []),
    }
    cg_ok = all(cg_chk.values())
    line('b_famCombinedGuard', cg_ok, 'failed=%s | chips=%s' % ([k for k, v in cg_chk.items() if not v], r.get('chips')))
    if not cg_ok:
        fail('b_famCombinedGuard: see the b_famCombinedGuard line')
    # case c_pool: item 2 - CONFIG row PF pools across ticked stretches; DRAWDOWN dashes
    r = cases.get('c_pool', {})
    pf_is_lb, pf_is, pf_lb = r.get('pfIsLb'), r.get('pfIs'), r.get('pfLb')
    c_pool_chk = {
        'renders OK': r.get('call') == 'OK',
        'IS+LB PF sits strictly between the IS and LB figures': (
            pf_is_lb is not None and pf_lb is not None and pf_is is not None
            and min(pf_lb, pf_is) < pf_is_lb < max(pf_lb, pf_is)),
        'IS+LB DRAWDOWN dashes': bool(r.get('ddDashedIsLb')),
        'IS alone is unchanged (still has its own drawdown)': bool(r.get('ddShownIs')),
    }
    c_pool_ok = all(c_pool_chk.values())
    line('c_pool', c_pool_ok, 'failed=%s | pfIsLb=%s pfIs=%s pfLb=%s | tip=%r'
         % ([k for k, v in c_pool_chk.items() if not v], pf_is_lb, pf_is, pf_lb, r.get('tipIsLb')))
    if not c_pool_ok:
        fail('c_pool: a CONFIG row under IS+LB should pool PF between its IS and LB figures and dash DRAWDOWN -- see the c_pool line')
    # case c_hover: item 8 - the point hover names both measures, not just MAR / profit
    r = cases.get('c_hover', {})
    c_hover_chk = {
        'renders OK': r.get('call') == 'OK',
        'names WIN % on the vertical value': bool(r.get('hasWinLabel')),
        'names Sortino on the horizontal value': bool(r.get('hasSortinoLabel')),
        'WIN % is not mislabeled profit': not r.get('mislabeledProfit'),
    }
    c_hover_ok = all(c_hover_chk.values())
    line('c_hover', c_hover_ok, 'failed=%s | tip=%r' % ([k for k, v in c_hover_chk.items() if not v], r.get('tip')))
    if not c_hover_ok:
        fail('c_hover: the point hover should name WIN % and SORTINO, not label WIN % as profit -- see the c_hover line')
    # case c_hidedot: item 4 - right-click hides a point via a chart-only redraw; SHOW ALL
    #   restores it; the table row count never moves
    r = cases.get('c_hidedot', {})
    pts0, pts1, pts2 = r.get('pts0'), r.get('pts1'), r.get('pts2')
    c_hidedot_chk = {
        'renders OK': r.get('call') == 'OK',
        'fixture has at least 2 points': (pts0 or 0) >= 2,
        'no SHOW ALL chip before any hide': not r.get('chipBefore'),
        'the hidden point carried a data-rehide key': bool(r.get('hkPresent')),
        'point count drops by exactly one after the hide': (None not in (pts0, pts1)) and (pts1 == pts0 - 1),
        'SHOW ALL chip appears after the hide': bool(r.get('chipAfter')),
        'table row count is unchanged by a chart-only hide': r.get('rows1') == r.get('rows0'),
        "the hidden point's own key is gone from the chart": not r.get('hkStillThere'),
        'point count is restored after clicking SHOW ALL': (None not in (pts0, pts2)) and (pts2 == pts0),
        'the chip clears itself once nothing is hidden': not r.get('chipAfterUnhide'),
        'no console errors': not r.get('errorsAfter'),
        'no uncaught exceptions': not r.get('uncaughtAfter'),
    }
    c_hidedot_ok = all(c_hidedot_chk.values())
    line('c_hidedot', c_hidedot_ok, 'failed=%s | pts0=%s pts1=%s pts2=%s rows0=%s rows1=%s'
         % ([k for k, v in c_hidedot_chk.items() if not v], pts0, pts1, pts2, r.get('rows0'), r.get('rows1')))
    if not c_hidedot_ok:
        fail('c_hidedot: right-click-to-hide should drop the point count by one, show the SHOW ALL chip, '
             'leave the table row count unchanged, and restore the point on click -- see the c_hidedot line')
    # case c_qual: item 11(a) - QUALITY preset matches its own description
    r = cases.get('c_qual', {})
    c_qual_chk = {
        'preset button exists': bool(r.get('btnFound')),
        'click sets vertical EV R': r.get('axisAfter') == 'evr',
        'click sets horizontal Sortino': r.get('xAxisAfter') == 'so',
        'button lights when its own axes are applied': bool(r.get('litWhenApplied')),
    }
    c_qual_ok = all(c_qual_chk.values())
    line('c_qual', c_qual_ok, 'failed=%s | axis=%s xAxis=%s' % ([k for k, v in c_qual_chk.items() if not v], r.get('axisAfter'), r.get('xAxisAfter')))
    if not c_qual_ok:
        fail('c_qual: the QUALITY preset should set vertical EV R / horizontal Sortino to match its own description -- see the c_qual line')
    # case c_mintrd: item 11(e) - MIN TRADES no longer double-counts a no-trade-count row
    r = cases.get('c_mintrd', {})
    _on, _of = (r.get('on') or {}), (r.get('off') or {})
    c_mintrd_chk = {
        'renders OK': r.get('call') == 'OK',
        'floor on: the count in the chart head = plotted + every cause': _on.get('n') is not None and _on['n'] == _on.get('plotted') and _on.get('all') == _on['plotted'] + _on.get('off', 0),
        'floor off: the same sum holds': _of.get('n') is not None and _of['n'] == _of.get('plotted') and _of.get('all') == _of['plotted'] + _of.get('off', 0),
        'the count never exceeds the rows in the table (no row counted twice)': 0 < (_on.get('all') or 0) <= (_on.get('rows') or 0) and 0 < (_of.get('all') or 0) <= (_of.get('rows') or 0),
        'the floor takes rows out of the chart and the table alike (board 439), never adds any': (_on.get('all') or 0) < (_of.get('all') or 0) and (_on.get('rows') or 0) == (_of.get('rows') or 0) - (_on.get('held') or 0),
        'and counts them': (_on.get('held') or 0) > 0 and _of.get('held') == 0,
        'the dots drawn are the rows counted as plotted': _on.get('pts') == _on.get('plotted') and _of.get('pts') == _of.get('plotted'),
    }
    c_mintrd_ok = all(c_mintrd_chk.values())
    line('c_mintrd', c_mintrd_ok, 'failed=%s | on=%s off=%s' % ([k for k, v in c_mintrd_chk.items() if not v], _on, _of))
    if not c_mintrd_ok:
        fail('c_mintrd: MIN TRADES should not double-count a no-trade-count row in the "rows plotted" headline -- see the c_mintrd line')
    # case c_champmsg: the draw itself still counts (a saved 'crown' setting must not break the board), the note must stay gone
    r = cases.get('c_champmsg', {})
    cm_ok = r.get('call') == 'OK' and not r.get('errors') and not r.get('uncaught') and not r.get('hint')
    line('c_champmsg', cm_ok, 'call=%s hint=%r errors=%s' % (r.get('call'), (r.get('hint') or '')[:80], (r.get('errors') or r.get('uncaught') or [])[:1]))
    if not cm_ok:
        fail('c_champmsg: a saved crown-relative setting breaks the EXPLORE draw, or the retired AXIS note is back')
    # case c_champmsg was RETIRED on 2026-11-13 (board w127): the AXIS control that put the
    #   chart into CHAMPION mode came off the screen, so there is no such note to check.
    # == review-round regression cases (r_*) ==
    # case r_fullPfExact (R-A1): FULL PF of a run with no walk-forward and no lockbox is exact
    r = cases.get('r_fullPfExact', {})
    ck = {
        'renders OK': r.get('call') == 'OK' and not r.get('uncaught'),
        'LEADERBOARD FULL PF prints 1.55 without ~': r.get('pfTxt') == '1.55',
    }
    ok = all(ck.values())
    line('r_fullPfExact', ok, 'failed=%s | pfTxt=%r' % ([k for k, v in ck.items() if not v], r.get('pfTxt')))
    if not ok:
        fail('r_fullPfExact: see the r_fullPfExact line')

    # case r_starApply (R-A2): starred-runs reads cannot wipe or roll back a good list
    r = cases.get('r_starApply', {})
    res = r.get('res') or {}
    ck = {
        'the starred-list apply step exists': r.get('call') == 'OK' and not res.get('missing') and bool(res),
        'a failed read after a good one keeps the good list': res.get('afterFail') == ['g1'] and res.get('fail2') is False,
        'a late older read does not overwrite a newer one': res.get('afterLate') == ['g3'] and res.get('late2') is False,
    }
    ok = all(ck.values())
    line('r_starApply', ok, 'failed=%s | res=%s call=%s' % ([k for k, v in ck.items() if not v], res, str(r.get('call'))[:200]))
    if not ok:
        fail('r_starApply: see the r_starApply line')

    # case r_lbZeroTrades (R-A3 + B1): zero-trade lockbox on OVERLAY and RUNBOARD LB
    r = cases.get('r_lbZeroTrades', {})
    ids = r.get('colIds') or []
    ck = {
        'renders OK': r.get('ovlCall') == 'OK' and r.get('rbCall') == 'OK',
        'OVERLAY TRADES reads 0 for the zero-trade lockbox': r.get('ovlTr') == '0',
        'RUNBOARD shows both runs': len(ids) == 2 and r.get('zId') in ids and r.get('nId') in ids,
        'the normal run heads the board (crown column)': bool(ids) and ids[0] == r.get('nId'),
        'the zero-trade TOTAL is a dash': r.get('zNetTxt') == u'\u2014',
        'the dash says why': 'took no trades in the lockbox' in str(r.get('zNetTitle') or ''),
        'the zero-trade DD is a dash, not $0': r.get('zDdTxt') == u'\u2014',
        'the zero-trade TRADES reads 0': r.get('zTrTxt') == '0',
        'the normal run holds the TOTAL and DD best marks': bool(r.get('nNetBest')) and bool(r.get('nDdBest'))
            and not r.get('zNetBest') and not r.get('zDdBest'),
    }
    ok = all(ck.values())
    line('r_lbZeroTrades', ok, 'failed=%s | %s' % ([k for k, v in ck.items() if not v], r))
    if not ok:
        fail('r_lbZeroTrades: see the r_lbZeroTrades line')

    # case r_trdSumAll3 (R-C1): all three stretches ticked, no FULL block -> TRADES is the sum
    r = cases.get('r_trdSumAll3', {})
    ck = {
        'renders OK': r.get('call') == 'OK',
        'the fixture row really has no FULL block': r.get('hasFull') is False and r.get('expect') is not None,
        'the crowned point plotted': bool(r.get('tip')),
        'TRADES is in-sample + walk-forward + lockbox': r.get('trades') is not None and r.get('trades') == r.get('expect'),
    }
    ok = all(ck.values())
    line('r_trdSumAll3', ok, 'failed=%s | trades=%s expect=%s' % ([k for k, v in ck.items() if not v], r.get('trades'), r.get('expect')))
    if not ok:
        fail('r_trdSumAll3: see the r_trdSumAll3 line')

    # case r_pfInfLeg (R-C2, repair round 3): a no-loss stretch STORED as the engine stores it (PF null) pools
    r = cases.get('r_pfInfLeg', {})
    exp = r.get('expect')
    def _near(v):
        return v is not None and exp is not None and abs(v - exp) < 0.006
    ck = {
        'renders OK': all(r.get(k) == 'OK' for k in ('call', 'call2', 'call3')) and not r.get('unc'),
        'the fixture in-sample stretch made money (a no-loss stretch cannot lose)': r.get('isPnl') is not None and r.get('isPnl') >= 0,
        'RAW shape (PF null, no losing trade): the crowned point plotted': bool(r.get('plotted')),
        'RAW shape: the pooled PF matches gross win over gross loss': _near(r.get('pf')),
        'GATE export shape (PF null, zero drawdown, no counts): plotted with the same PF': bool(r.get('plotted2')) and _near(r.get('pf2')),
        'a null PF on a block that shows a drawdown is not read as no-loss (off the PF axis)': r.get('plotted3') is False,
    }
    ok = all(ck.values())
    line('r_pfInfLeg', ok, 'failed=%s | pf=%s pf2=%s plotted3=%s expect=%s unc=%s' % (
        [k for k, v in ck.items() if not v], r.get('pf'), r.get('pf2'), r.get('plotted3'), exp, (r.get('unc') or [])[:3]))
    if not ok:
        fail('r_pfInfLeg: see the r_pfInfLeg line')

    # case r_champBooks (B2): Past Runs CHAMPIONS keeps the stronger book
    r = cases.get('r_champBooks', {})
    ids = r.get('ids') or []
    ck = {
        'renders OK': r.get('call') == 'OK',
        'the stronger book (pre-lockbox net over drawdown) is the champion': r.get('strongId') in ids,
        'the weaker book listed first is not': r.get('weakId') not in ids,
    }
    ok = all(ck.values())
    line('r_champBooks', ok, 'failed=%s | ids=%s' % ([k for k, v in ck.items() if not v], ids))
    if not ok:
        fail('r_champBooks: see the r_champBooks line')

    # case r_pickStageDefault (B3, updated 2026-09-20): hosted PICK RUNS with no STAGE
    # saved now reads WALK-FORWARD (item 1) - LOCKBOX is no longer the default.
    r = cases.get('r_pickStageDefault', {})
    ck = {
        'renders OK': r.get('call') == 'OK',
        'WALK-FORWARD is lit': bool(r.get('wfLit')),
        'LOCKBOX is not lit': not r.get('lbLit'),
        'IN-SAMPLE is not lit': not r.get('isLit'),
    }
    ok = all(ck.values())
    line('r_pickStageDefault', ok, 'failed=%s | lb=%s is=%s btns=%s' % ([k for k, v in ck.items() if not v], r.get('lbLit'), r.get('isLit'), r.get('btns')))
    if not ok:
        fail('r_pickStageDefault: see the r_pickStageDefault line')
    # case r_zeroTrBlk (repair round): a stretch that took no trades states no ratio and no drawdown
    r = cases.get('r_zeroTrBlk', {})
    dash = u'\u2014'
    cc = r.get('cfgCells') or {}
    rz = r.get('runCellsZ') or {}
    def _cell(o, h):
        v = o.get(h)
        return (v or [None, None])
    def _dashed(o, h):
        return _cell(o, h)[0] == dash
    def _why(o, h):
        return 'took no trades in the lockbox' in str(_cell(o, h)[1] or '')
    tm = str(r.get('cfgTipMoney') or '')
    ck = {
        'renders OK': all(r.get(k) == 'OK' for k in ('cA', 'cB', 'cC', 'cD', 'cR')) and not r.get('unc'),
        'config row: other points still plot on EV R x WIN %': (r.get('cfgPts') or 0) > 0,
        'config row: no EV R / WIN % point (was EV IN R -1.00, win % 0.00)': r.get('cfgTipEvr') is None,
        'config row: the table row is there': bool(cc.get('found')),
        'config row: PF, WIN %, EV R, DRAWDOWN, MAR, SHARPE, SORTINO all dash':
            all(_dashed(cc, h) for h in ('PF', 'WIN %', 'EV R', 'DRAWDOWN', 'MAR', 'SHARPE', 'SORTINO')),
        'config row: DRAWDOWN / SHARPE / SORTINO dashes say it took no trades':
            _why(cc, 'DRAWDOWN') and _why(cc, 'SHARPE') and _why(cc, 'SORTINO'),
        'config row: TRADES reads 0': _cell(cc, 'TRADES')[0] == '0',
        'config row: LOCKBOX on money is not plotted at $0 (review round 4)': r.get('cfgTipMoney') is None and (r.get('cfgPtsMoney') or 0) > 0,
        'config row: LOCKBOX on money - its RANK dashes and says it took no trades, the other rows still rank':
            (r.get('cfgRankMoney') or [None])[0] == dash and 'took no trades in the lockbox' in str((r.get('cfgRankMoney') or [None, None])[1] or '')
            and (r.get('cfgRanked') or 0) > 0,
        'IN-SAMPLE + LOCKBOX pools to the in-sample PF':
            r.get('pfIsLb') is not None and r.get('pfIs') is not None and abs(r.get('pfIsLb') - r.get('pfIs')) < 0.006,
        'IN-SAMPLE + LOCKBOX trades equal the in-sample trades':
            r.get('trIsLb') is not None and r.get('trIsLb') == r.get('trIs'),
        'run rows: the normal run plots on the drawdown axis': r.get('runTipN') is not None,
        'run rows: the zero-trade run does not sit at $0 drawdown': r.get('runTipZ') is None,
        'run rows: its DRAWDOWN and SHARPE dash with the reason, TRADES reads 0':
            bool(rz.get('found')) and _dashed(rz, 'DRAWDOWN') and _why(rz, 'DRAWDOWN') and _dashed(rz, 'SHARPE')
            and _why(rz, 'SHARPE') and _cell(rz, 'TRADES')[0] == '0',
        'run rows, LOCKBOX on money: the empty lockbox is not plotted, the normal run is (review round 4)':
            all(r.get(k) == 'OK' for k in ('cR2', 'cR3', 'cR4')) and r.get('moneyTipZ') is None and r.get('moneyTipN') is not None,
        'run rows, LOCKBOX on money: the empty lockbox RANK dashes with the reason, the normal run ranks 1':
            (r.get('moneyRankZ') or [None])[0] == dash and 'took no trades in the lockbox' in str((r.get('moneyRankZ') or [None, None])[1] or '')
            and (r.get('moneyRankN') or [None])[0] == '1' and 'RANK 1 of 1' in str(r.get('moneyTipN') or ''),
        'run rows, LOCKBOX on ROC: the empty lockbox is neither plotted nor ranked':
            r.get('rocTipZ') is None and r.get('rocTipN') is not None and (r.get('rocRankZ') or [None])[0] == dash,
        'run rows, IN-SAMPLE + LOCKBOX on money: the lockbox $0 still adds, so it plots': r.get('isLbTipZ') is not None,
    }
    ok = all(ck.values())
    line('r_zeroTrBlk', ok, 'failed=%s | unc=%s cfgTipEvr=%r cfgCells=%s pf=%s/%s tr=%s/%s runTipZ=%r runCellsZ=%s' % (
        [k for k, v in ck.items() if not v], (r.get('unc') or [])[:3], (r.get('cfgTipEvr') or '')[:160], {k: (v[0] if isinstance(v, list) else v) for k, v in cc.items()},
        r.get('pfIsLb'), r.get('pfIs'), r.get('trIsLb'), r.get('trIs'), (r.get('runTipZ') or '')[:160],
        {k: (v[0] if isinstance(v, list) else v) for k, v in rz.items()}))
    if not ok:
        fail('r_zeroTrBlk: see the r_zeroTrBlk line')
    # case r_rawNullStretch (repair round 3): a RAW stretch saved as null (took no trades / never measured)
    r = cases.get('r_rawNullStretch', {})
    dash = u'—'
    def _c(o, h):
        return ((o or {}).get(h) or [None, None])
    aL, bL, bB = r.get('aLb') or {}, r.get('bLb') or {}, r.get('bIsLb') or {}
    gates = r.get('gates') or []
    ck = {
        'renders OK': all(r.get(k) == 'OK' for k in ('a1', 'a2', 'a3', 'b1', 'b2', 'c1')) and not r.get('unc'),
        'the fixture row counts its whole window apart from its in-sample':
            r.get('wholeTrd') is not None and r.get('isTrd') is not None and r.get('wholeTrd') != r.get('isTrd'),
        '(a) empty lockbox: the row is on the table': bool(r.get('aFound')),
        '(a) LOCKBOX ticked: TRADES reads 0': _c(aL, 'TRADES')[0] == '0',
        '(a) LOCKBOX ticked: PF, WIN %, EV R, R / YR dash': all(_c(aL, h)[0] == dash for h in ('PF', 'WIN %', 'EV R', 'R / YR')),
        '(a) LOCKBOX ticked: DRAWDOWN dashes because it took no trades in the lockbox':
            _c(aL, 'DRAWDOWN')[0] == dash and 'took no trades in the lockbox' in str(_c(aL, 'DRAWDOWN')[1] or ''),
        '(a) IN-SAMPLE + LOCKBOX pools to the in-sample PF':
            r.get('aPfIsLb') is not None and r.get('aPfIs') is not None and abs(r.get('aPfIsLb') - r.get('aPfIs')) < 0.006,
        '(a) IN-SAMPLE + LOCKBOX counts the in-sample trades':
            r.get('aTrIsLb') is not None and r.get('aTrIsLb') == r.get('aTrIs') == r.get('isTrd'),
        '(b) never-measured lockbox: the row is on the table': bool(r.get('bFound')),
        '(b) LOCKBOX ticked: TRADES dashes and says the lockbox count was not saved':
            _c(bL, 'TRADES')[0] == dash and 'saved no trade count for its lockbox' in str(_c(bL, 'TRADES')[1] or ''),
        '(b) LOCKBOX ticked: TRADES / YR, EV R, R / YR dash': all(_c(bL, h)[0] == dash for h in ('TRADES / YR', 'EV R', 'R / YR')),
        '(b) IN-SAMPLE + LOCKBOX: TRADES, TRADES / YR, EV R, R / YR dash':
            all(_c(bB, h)[0] == dash for h in ('TRADES', 'TRADES / YR', 'EV R', 'R / YR')),
        '(c) GATE rows with no lockbox block are on the table': len(gates) > 0,
        '(c) every one dashes TRADES (never its pre-lockbox count)': len(gates) > 0 and all((g or [None])[0] == dash for g in gates),
    }
    ok = all(ck.values())
    line('r_rawNullStretch', ok, 'failed=%s | unc=%s whole=%s is=%s aLb=%s pf=%s/%s tr=%s/%s bLb=%s bIsLb=%s gates=%s' % (
        [k for k, v in ck.items() if not v], (r.get('unc') or [])[:3], r.get('wholeTrd'), r.get('isTrd'),
        {k: (v[0] if isinstance(v, list) else v) for k, v in aL.items()}, r.get('aPfIsLb'), r.get('aPfIs'), r.get('aTrIsLb'), r.get('aTrIs'),
        {k: (v[0] if isinstance(v, list) else v) for k, v in bL.items()}, {k: (v[0] if isinstance(v, list) else v) for k, v in bB.items()},
        [(g or [None])[0] for g in gates][:6]))
    if not ok:
        fail('r_rawNullStretch: see the r_rawNullStretch line')

    # case r_runZeroStretch (repair round 3): run rows - an empty lockbox or fold, or a no-loss fold, keeps IN-SAMPLE
    r = cases.get('r_runZeroStretch', {})
    ri, rwf = r.get('is') or {}, r.get('wf') or {}
    def _v(o, s, h):
        return (((o or {}).get(s) or {}).get(h) or [None, None])
    def _fig(o, s, h):
        return _v(o, s, h)[0] not in (None, dash, '')
    Zs, Z0s, Ws, NLs, Bs = 'ZZERO_TR_1_0.py', 'ZZEROB_1_0.py', 'ZFOLD0_1_0.py', 'ZFOLDWIN_1_0.py', 'ZOVERLAP_1_0.py'
    H4 = ('IN-SAMPLE', 'PF', 'WIN %', 'TRADES')
    ck = {
        'renders OK': r.get('cIs') == 'OK' and r.get('cWf') == 'OK' and not r.get('unc'),
        'the fixture has walk-forward folds': (r.get('nFolds') or 0) > 1,
        'all five run rows are on the table': all(ri.get(s) for s in (Zs, Z0s, Ws, NLs, Bs)),
        '(Z) empty lockbox, no averages saved: IN-SAMPLE, PF, WIN %, TRADES are figures': all(_fig(ri, Zs, h) for h in H4),
        '(Z) reads exactly like the same run with its averages saved as 0': all(_v(ri, Zs, h)[0] == _v(ri, Z0s, h)[0] for h in H4),
        '(W) one fold with no trades: IN-SAMPLE, PF, WIN %, TRADES are figures': all(_fig(ri, Ws, h) for h in H4),
        '(W) WALK-FWD ticked: its PF is a figure': _fig(rwf, Ws, 'PF'),
        '(NL) a fold whose every trade won: IN-SAMPLE, PF, WIN %, TRADES are figures': all(_fig(ri, NLs, h) for h in H4),
        '(NL) WALK-FWD ticked: its PF is a figure': _fig(rwf, NLs, 'PF'),
        '(B) a run with no measured in-sample slice dashes IN-SAMPLE': _v(ri, Bs, 'IN-SAMPLE')[0] == dash,
        '(B) its TRADES dash names the true reason, not the old overlap or studies-registry ones':
            _v(ri, Bs, 'TRADES')[0] == dash and 'measured' in str(_v(ri, Bs, 'TRADES')[1] or '')
            and 'overlap' not in str(_v(ri, Bs, 'TRADES')[1] or '')
            and 'studies registry' not in str(_v(ri, Bs, 'TRADES')[1] or ''),
    }
    # review round 4: an all-loss fold, an all-loss lockbox and an all-win lockbox read exactly like controls whose
    #   grosses can be split; a fold that broke exactly even dashes only PF and EV R, and names the fold
    rpre, rlb = r.get('pre') or {}, r.get('lb') or {}
    H5 = H4 + ('EV R',)
    PAIRS = (('ZALLLOSS_1_0.py', 'ZALLLOSSC_1_0.py'), ('ZLBLOSS_1_0.py', 'ZLBLOSSC_1_0.py'), ('ZLBWIN_1_0.py', 'ZLBWINC_1_0.py'))
    P1s = 'ZPFONE_1_0.py'
    p1f = r.get('p1Fold')
    def _p1why(o, h):
        t = str(_v(o, P1s, h)[1] or '')
        return ('fold %s ' % p1f) in t and 'broke exactly even' in t and 'overlap' not in t
    ck.update({
        'renders OK (IN-SAMPLE + WALK-FWD, LOCKBOX)': r.get('cPre') == 'OK' and r.get('cLb') == 'OK',
        'the new run rows are on the table': all(ri.get(s) for p in PAIRS for s in p) and bool(ri.get(P1s)),
        '(AL/LL/LW) IN-SAMPLE ticked: IN-SAMPLE, PF, WIN %, TRADES, EV R are figures':
            all(_fig(ri, s, h) for s, _c0 in PAIRS for h in H5),
        '(AL/LL/LW) IN-SAMPLE ticked: each reads exactly like its control':
            all(_v(ri, s, h)[0] == _v(ri, c0, h)[0] for s, c0 in PAIRS for h in H5),
        '(AL/LL/LW) IN-SAMPLE + WALK-FWD ticked: each reads exactly like its control, with figures':
            all(_fig(rpre, s, h) and _v(rpre, s, h)[0] == _v(rpre, c0, h)[0] for s, c0 in PAIRS for h in H5),
        '(AL) WALK-FWD ticked: PF and EV R are figures, equal to the control':
            all(_fig(rwf, 'ZALLLOSS_1_0.py', h) and _v(rwf, 'ZALLLOSS_1_0.py', h)[0] == _v(rwf, 'ZALLLOSSC_1_0.py', h)[0] for h in ('PF', 'EV R')),
        '(LL) LOCKBOX ticked: an all-loss lockbox reads PF 0.00 like its control':
            _v(rlb, 'ZLBLOSS_1_0.py', 'PF')[0] == '0.00' and _v(rlb, 'ZLBLOSSC_1_0.py', 'PF')[0] == '0.00',
        '(P1) the fixture fold number is known': p1f is not None,
        '(P1) IN-SAMPLE ticked: IN-SAMPLE, WIN %, TRADES are figures': all(_fig(ri, P1s, h) for h in ('IN-SAMPLE', 'WIN %', 'TRADES')),
        '(P1) IN-SAMPLE ticked: PF and EV R are figures too - a walk-forward fold breaking even cannot leak into a slice that never reads the fold rows':
            all(_fig(ri, P1s, h) for h in ('PF', 'EV R')),
        '(P1) WALK-FWD ticked: WIN % and TRADES are figures, PF and EV R dash naming the fold':
            all(_fig(rwf, P1s, h) for h in ('WIN %', 'TRADES')) and all(_v(rwf, P1s, h)[0] == dash and _p1why(rwf, h) for h in ('PF', 'EV R')),
        '(P1) IN-SAMPLE + WALK-FWD ticked: TRADES a figure, PF dashes naming the fold':
            _fig(rpre, P1s, 'TRADES') and _v(rpre, P1s, 'PF')[0] == dash and _p1why(rpre, 'PF'),
    })
    ok = all(ck.values())
    line('r_runZeroStretch', ok, 'failed=%s | unc=%s is=%s wfPF=%s p1=%s' % (
        [k for k, v in ck.items() if not v], (r.get('unc') or [])[:3],
        {s: {h: _v(ri, s, h)[0] for h in H5} for s in (Zs, Z0s, Ws, NLs, Bs) + tuple(s for p in PAIRS for s in p) + (P1s,)},
        {s: _v(rwf, s, 'PF')[0] for s in (Ws, NLs, 'ZALLLOSS_1_0.py', 'ZALLLOSSC_1_0.py')},
        {h: (_v(ri, P1s, h)[1] or '')[:90] for h in ('PF', 'EV R')}))
    if not ok:
        fail('r_runZeroStretch: see the r_runZeroStretch line')
    # case e1_colorder: item 14 -- FAMILY / RUN lead, both column modes; rank, name and READ stand in the hover of RUN (owner 12-29)
    r = cases.get('e1_colorder', {})
    e1c_chk = {
        'KEY renders OK': r.get('call') == 'OK',
        'ALL renders OK': r.get('allCall') == 'OK',
        'KEY header starts FAMILY, RUN': (r.get('keyHdr') or [])[:2] == ['FAMILY', 'RUN'],
        'ALL header starts FAMILY, RUN': (r.get('allHdr') or [])[:2] == ['FAMILY', 'RUN'],
        'KEY has no # and no CONFIG column (owner 12-29)': r.get('keyGone') == 0,
        'ALL has no # and no CONFIG column (owner 12-29)': r.get('allGone') == 0,
        'KEY: the name of every row stands in the hover of RUN': r.get('keyNamed') == r.get('keyRows'),
        'ALL: the name of every row stands in the hover of RUN': r.get('allNamed') == r.get('allRows'),
        'KEY has rows to check': (r.get('keyRows') or 0) > 0,
        'ALL has rows to check': (r.get('allRows') or 0) > 0,
        'KEY cells align with headers (no misaligned rows)': r.get('keyBad') == 0,
        'ALL cells align with headers (no misaligned rows)': r.get('allBad') == 0,
    }
    e1c_ok = all(e1c_chk.values())
    line('e1_colorder', e1c_ok, 'KEY hdr=%s..%s (rows=%s bad=%s) | ALL hdr=%s..%s (n=%s rows=%s bad=%s)'
         % (r.get('keyHdr'), r.get('keyHdrLast'), r.get('keyRows'), r.get('keyBad'),
            r.get('allHdr'), r.get('allHdrLast'), r.get('allN'), r.get('allRows'), r.get('allBad')))
    if not e1c_ok:
        fail('e1_colorder: item 14 column order broke -- failed %s -- see the e1_colorder line'
             % [k for k, v in e1c_chk.items() if not v])
    # case e1_scroll: item 15(a) -- scroll position survives an unrelated re-render, resets on LEVEL
    r = cases.get('e1_scroll', {})
    e1s_chk = {
        'first render OK': r.get('call') == 'OK',
        'axis re-render OK': r.get('call2') == 'OK',
        'level re-render OK': r.get('call3') == 'OK',
        'a scroll box was found': bool(r.get('foundBox')),
        'the test setup could actually scroll it': (r.get('setLeft') or 0) > 0 and (r.get('setTop') or 0) > 0,
        'an unrelated pref change (axis) keeps scrollLeft': r.get('afterAxisLeft') == r.get('setLeft'),
        'an unrelated pref change (axis) keeps scrollTop': r.get('afterAxisTop') == r.get('setTop'),
        'a LEVEL change resets scrollLeft to 0': r.get('afterLevelLeft') == 0,
        'a LEVEL change resets scrollTop to 0': r.get('afterLevelTop') == 0,
    }
    e1s_ok = all(e1s_chk.values())
    line('e1_scroll', e1s_ok, 'set=(%s,%s) afterAxis=(%s,%s) afterLevel=(%s,%s)'
         % (r.get('setLeft'), r.get('setTop'), r.get('afterAxisLeft'), r.get('afterAxisTop'),
            r.get('afterLevelLeft'), r.get('afterLevelTop')))
    if not e1s_ok:
        fail('e1_scroll: item 15(a) scroll memory broke -- failed %s -- see the e1_scroll line'
             % [k for k, v in e1s_chk.items() if not v])
    # case e1_split: item 15(b) -- SPLIT tables column bounded to the viewport, header sticky
    r = cases.get('e1_split', {})
    e1sp_chk = {
        'renders OK': r.get('call') == 'OK',
        'more than one study tile is open (the scenario the bug needs)': (r.get('openTiles') or 0) > 1,
        'the split tables column was found': bool(r.get('found')),
        "its rendered height fits inside the viewport": (r.get('height') if r.get('height') is not None else 999999) <= (r.get('innerHeight') or 0),
        'it actually sets a max-height (not left unbounded)': bool(r.get('maxHeightStyle')),
        'its own overflow is scrollable': r.get('overflow') in ('auto', 'scroll'),
        'the table header stays sticky while the table scrolls': r.get('thPos') == 'sticky',
        '(E1b) the column could be scrolled for the test': (r.get('colRoom') or 0) > 120 and r.get('colSetTop') == 120,
        '(E1b) the column keeps its scrollTop across an unrelated re-render': r.get('call2') == 'OK' and r.get('colAfterAxisTop') == r.get('colSetTop'),
    }
    e1sp_ok = all(e1sp_chk.values())
    line('e1_split', e1sp_ok, 'openTiles=%s height=%s innerHeight=%s maxHeightStyle=%r overflow=%r thPos=%r colRoom=%s colSetTop=%s colAfterAxisTop=%s'
         % (r.get('openTiles'), r.get('height'), r.get('innerHeight'), r.get('maxHeightStyle'), r.get('overflow'), r.get('thPos'),
            r.get('colRoom'), r.get('colSetTop'), r.get('colAfterAxisTop')))
    if not e1sp_ok:
        fail('e1_split: item 15(b) SPLIT layout height bound broke -- failed %s -- see the e1_split line'
             % [k for k, v in e1sp_chk.items() if not v])
    # case e1_sticky (E1b): RANK / FAMILY / RUN body cells pinned under their headers, opaque, whole header row on top
    r = cases.get('e1_sticky', {})
    rs = r.get('res') or {}
    cl, hl = rs.get('cellL') or [], rs.get('headL') or []
    clear = 'rgba(0, 0, 0, 0)'
    e1k_chk = {
        'renders OK': r.get('call') == 'OK',
        'a table box was found and scrolled both ways': bool(rs.get('found')) and (rs.get('sx') or 0) > 0 and (rs.get('sy') or 0) > 0,
        'FAMILY / RUN body cells are position:sticky': rs.get('cellPos') == ['sticky', 'sticky'],
        'FAMILY body cell is pinned at the left edge': len(cl) == 2 and 0 <= cl[0] <= 1,
        'each pinned body cell sits under its own pinned header': len(cl) == 2 and cl == hl,
        'the pinned cells keep their order (no overlap)': len(cl) == 2 and cl[0] < cl[1],
        'the first KPI cell scrolled under them': len(cl) == 2 and rs.get('kpiL') is not None and rs.get('kpiL') < cl[1],
        'pinned body cells have an opaque fill': len(rs.get('cellBg') or []) == 2 and clear not in rs.get('cellBg'),
        'pinned headers have an opaque fill': len(rs.get('headBg') or []) == 2 and clear not in rs.get('headBg'),
        'every heading stays at the top of the box': (rs.get('offTop') == []) and bool(rs.get('hdrTops')),
    }
    e1k_ok = all(e1k_chk.values())
    line('e1_sticky', e1k_ok, 'scroll=(%s,%s) cellL=%s headL=%s kpiL=%s pos=%s cellBg=%s headBg=%s offTop=%s'
         % (rs.get('sx'), rs.get('sy'), cl, hl, rs.get('kpiL'), rs.get('cellPos'), rs.get('cellBg'), rs.get('headBg'), rs.get('offTop')))
    if not e1k_ok:
        fail('e1_sticky: the identifying columns or the header row do not stay put -- failed %s -- see the e1_sticky line'
             % [k for k, v in e1k_chk.items() if not v])
    # case e2_causes: item 12 - the note breaks off-chart rows down by cause with
    # counts, offers a working SHOW FAILED ON button, and an offered
    # alternative's count matches the plotted count after actually switching to it.
    r = cases.get('e2_causes', {})
    causeA = r.get('causeA') or {}
    causeB1 = r.get('causeB1') or {}
    evr_offer = r.get('evrOffer') or {}
    e2c_chk = {
        'renders OK': r.get('call') == 'OK',
        'note found (mentions "not on this chart")': 'not on this chart' in (r.get('noteText') or ''),
        'a failed row is held out of chart and table, and counted': (r.get('failHeld') or 0) >= 1 and (causeA.get('fail') or 0) == 0,
        'SHOW FAILED on shows exactly the counted rows more': r.get('callOn') == 'OK' and r.get('shownOn') == (r.get('shownOff') or 0) + (r.get('failHeld') or 0),
        'at least one row is missing a figure on this stage': ((causeA.get('missBoth') or 0) + (causeA.get('missX') or 0) + (causeA.get('missY') or 0)) >= 1,
        'the missing-figure cause names the real reason (no WF money)': 'no WF money recorded' in (r.get('noteText') or ''),
        'the run is not plotted while SHOW FAILED is off': r.get('myPointBefore') is False,
        'SHOW FAILED on plots the run': r.get('myPointAfter') is True,
        "the plotted run's own PF and ROC read back what it saved": r.get('myPf') == '1.35' and str(r.get('myRoc') or '').startswith('34.4'),
        'part B renders OK': r.get('callB1') == 'OK' and r.get('callB2') == 'OK',
        'the controlled fixture starts fully off the chart, missing Sortino': causeB1.get('plotted') == 0 and causeB1.get('missY') == 3,
        'EV R is offered as an alternative with an honest count': evr_offer.get('m') == 'evr' and evr_offer.get('n') == 3,
        "the offered alternative's count equals the plotted count after switching": evr_offer.get('n') is not None and r.get('plottedAfterSwitch') == evr_offer.get('n'),
    }
    e2c_ok = all(e2c_chk.values())
    line('e2_causes', e2c_ok, 'failed=%s | causeA=%s | myBefore=%s myAfter=%s myPf=%s myRoc=%s | causeB1=%s evrOffer=%s plottedAfterSwitch=%s'
         % ([k for k, v in e2c_chk.items() if not v], causeA, r.get('myPointBefore'), r.get('myPointAfter'),
            r.get('myPf'), r.get('myRoc'), causeB1, evr_offer, r.get('plottedAfterSwitch')))
    if not e2c_ok:
        fail('e2_causes: the not-on-chart note should break off-chart rows down by cause with the failed rows held and counted and honestly-counted alternatives -- see the e2_causes line')

    # case e2_wryears: item 13 - a write-up under a partial tick dashes its
    # per-year figures with the real reason instead of dividing a stretch's
    # money by the row's whole window; ticking every recorded stretch still works.
    r = cases.get('e2_wryears', {})
    lb = r.get('lbOnly') or {}
    allt = r.get('allTicked') or {}
    dash = chr(0x2014)
    e2y_chk = {
        'renders OK': r.get('call') == 'OK',
        'the row was found both times': bool(lb.get('found')) and bool(allt.get('found')),
        'LOCKBOX alone dashes ROC % / YR': lb.get('text') == dash,
        'the dash names the real reason': 'records one window for the whole row' in (lb.get('title') or ''),
        'all three stretches ticked shows a number': bool(re.match(r'^-?[0-9.]+%$', str(allt.get('text') or ''))),
    }
    e2y_ok = all(e2y_chk.values())
    line('e2_wryears', e2y_ok, 'failed=%s | lbOnly=%s | allTicked=%s'
         % ([k for k, v in e2y_chk.items() if not v], lb, allt))
    if not e2y_ok:
        fail('e2_wryears: a write-up under a partial tick should dash ROC % / YR with the real reason, not divide a stretch by the whole row -- see the e2_wryears line')

    # case e2_zerocause (E2b): an empty ticked stretch is its own cause in the note, never
    # "records no <measure>", and offers no switch.
    r = cases.get('e2_zerocause', {})
    zc = r.get('cause') or {}
    zci = r.get('causeIs') or {}
    zt = r.get('noteText') or ''
    e2z_chk = {
        'renders OK': r.get('call') == 'OK' and r.get('callIs') == 'OK',
        'the empty-lockbox run is off the chart, the other run is on it': r.get('zPt') is False and r.get('nPt') is True,
        'the tally counts exactly one row as took-no-trades': zc.get('zero') == 1,
        'that row is not also counted as missing a figure': (zc.get('missBoth') or 0) + (zc.get('missX') or 0) + (zc.get('missY') or 0) == 0,
        'the note names the cause in plain words': 'took no trades in the lockbox' in zt,
        'the note does not call it a missing measure': ('record neither' not in zt) and ('record no ' not in zt),
        'no switch is offered for it': r.get('noteBtns') == 0,
        'IN-SAMPLE ticked (it traded there): no such cause': (zci.get('zero') or 0) == 0,
    }
    e2z_ok = all(e2z_chk.values())
    line('e2_zerocause', e2z_ok, 'failed=%s | cause=%s | note=%r btns=%s zPt=%s nPt=%s | causeIs.zero=%s'
         % ([k for k, v in e2z_chk.items() if not v], zc, zt[:220], r.get('noteBtns'), r.get('zPt'), r.get('nPt'), zci.get('zero')))
    if not e2z_ok:
        fail('e2_zerocause: the note under the chart should name a ticked stretch with no trades as its own cause -- see the e2_zerocause line')

    # ---- REPAIR ROUND 4 (patch_R4.py) ----------------------------------------------------------
    dash = chr(0x2014)

    # case r4_wrwhole
    r = cases.get('r4_wrwhole', {})
    lbL, allL, isL, lbN = (r.get('lbL') or {}), (r.get('allL') or {}), (r.get('isL') or {}), (r.get('lbN') or {})
    r4w_chk = {
        'renders OK': r.get('call') == 'OK',
        'row 1741 found on every render': all(x.get('found') for x in (lbL, allL, isL, lbN)),
        'TRADES / YR is a number, not the whole-run count': bool(re.match(r'^[0-9][0-9,.]*$', str(allL.get('tpy') or ''))) and allL.get('tpy') != allL.get('trd'),
        # board 422: with ONE stage ticked a typed-in row never shows a whole-test figure as if it were that stage's
        'TRADES, TRADES / YR and R / YR dash with one stage ticked, run loaded or not': all(x.get(k) == dash for x in (lbL, isL, lbN) for k in ('trd', 'tpy', 'rpy')),
        'and the dash says the row was typed in for the whole test': all('typed in for the whole test' in (x.get('tpyTip') or '') for x in (lbL, isL, lbN)),
        'no write-up partial-tick reason on TRADES / YR': 'records one window' not in (lbN.get('tpyTip') or ''),
        'R / YR is on the table and the chart with all three stages': bool(allL.get('rpy')) and allL.get('rpy') != dash and allL.get('axis') is not None,
        'and off the chart on LOCKBOX alone': lbL.get('axis') is None,
        'LOCKBOX ROC % / YR is still dated off the loaded run': bool(re.match(r'^-?[0-9.]+%$', str(lbL.get('roc') or ''))),
        'IN-SAMPLE ROC % / YR is never dated off the run (dash)': isL.get('roc') == dash,
        'that dash names the write-up reason': 'records one window for the whole row' in (isL.get('rocTip') or ''),
    }
    r4w_ok = all(r4w_chk.values())
    line('r4_wrwhole', r4w_ok, 'failed=%s | lbLoaded=%s | allLoaded=%s | isLoaded=%s | lbNotLoaded=%s'
         % ([k for k, v in r4w_chk.items() if not v],
            {k: lbL.get(k) for k in ('trd', 'tpy', 'rpy', 'roc', 'axis')}, {k: allL.get(k) for k in ('trd', 'tpy', 'rpy', 'roc', 'axis')},
            {k: isL.get(k) for k in ('tpy', 'rpy', 'roc')}, {k: lbN.get(k) for k in ('tpy', 'rpy', 'roc')}))
    if not r4w_ok:
        fail('r4_wrwhole: a write-up citing a loaded run must dash whole-test TRADES / YR and R / YR on a single tick, with the reason -- see the r4_wrwhole line')

    # case r4_wfpool
    r = cases.get('r4_wfpool', {})
    r4p_chk = {
        'renders OK': r.get('call') == 'OK',
        'LEADERBOARD WF PF pools the all-loss fold (1.54)': (r.get('leadPfA') or [None])[0] == '1.54',
        'EXPLORE WF PF agrees': r.get('expPf') == '1.54',
        'LEADERBOARD WF R / YR equals EXPLORE': (r.get('leadRpyA') or [None])[0] == '0.8' and r.get('expRpy') == '0.8',
        'a fold that broke exactly even leaves LEADERBOARD WF PF unknown': not re.match(r'^[0-9]', str((r.get('leadPfB') or [''])[0])),
    }
    r4p_ok = all(r4p_chk.values())
    line('r4_wfpool', r4p_ok, 'failed=%s | leadPfA=%s leadRpyA=%s expPf=%s expRpy=%s leadPfB=%s'
         % ([k for k, v in r4p_chk.items() if not v], r.get('leadPfA'), r.get('leadRpyA'), r.get('expPf'), r.get('expRpy'), r.get('leadPfB')))
    if not r4p_ok:
        fail('r4_wfpool: the LEADERBOARD walk-forward PF must pool folds the way EXPLORE does -- see the r4_wfpool line')

    # case r4_failnote
    r = cases.get('r4_failnote', {})
    r4f_chk = {
        'renders OK': r.get('call') == 'OK',
        'default board, failures hidden: no note (only rows lacking a figure raise it)': r.get('defNote') is None,
        'the held failures are counted there, none is counted as missing from the chart': (r.get('defHeld') or 0) > 0 and not r.get('defFail'),
        'failed run with no WF Sortino: no SHOW FAILED ON offer': r.get('soFailBtn') is False,
        'SHOW FAILED on shows exactly the held rows more': (r.get('pfHeld') or 0) >= 1 and r.get('pfShownOn') == (r.get('pfShown') or 0) + (r.get('pfHeld') or 0),
        'and the failed run that places is drawn': (r.get('pfPlottedAfter') or 0) > (r.get('pfPlotted') or 0),
        'LOAD ALL counts fewer rows when no run records a WF Sortino': r.get('soOlder') is not None and r.get('pfOlder') is not None and r.get('soOlder') < r.get('pfOlder'),
        'LOAD ALL hover says the write-ups give way to run rows on this level': 'replaced by each run' in (r.get('loadTip') or ''),
    }
    r4f_ok = all(r4f_chk.values())
    line('r4_failnote', r4f_ok, 'failed=%s | defNote=%r defFail=%s held=%s | soFailBtn=%s soOlder=%s | pfHeld=%s shown %s->%s pts %s->%s pfOlder=%s'
         % ([k for k, v in r4f_chk.items() if not v], r.get('defNote'), r.get('defFail'), r.get('defHeld'),
            r.get('soFailBtn'), r.get('soOlder'), r.get('pfHeld'), r.get('pfShown'), r.get('pfShownOn'), r.get('pfPlotted'), r.get('pfPlottedAfter'), r.get('pfOlder')))
    if not r4f_ok:
        fail('r4_failnote: SHOW FAILED ON and LOAD ALL must only claim rows they can place -- see the r4_failnote line')

    # case r4_relnote: the AXIS / CHAMPION control came off on 2026-11-13 (board w127). A saved 'crown' setting must still draw, skip no row for
    #   it any more, and every row the chart pass read must be counted once, by its own cause
    r = cases.get('r4_relnote', {})
    r4n_chk = {'renders OK': r.get('call') == 'OK' and not r.get('errors') and not r.get('uncaught'),
               'no row skipped for the retired CHAMPION axis': not r.get('rel'),
               'every row read is counted once': (r.get('shownN') or 0) > 0 and r.get('sum') == r.get('shownN')}
    r4n_ok = all(r4n_chk.values())
    line('r4_relnote', r4n_ok, 'failed=%s | rel=%r sum=%r shown=%r head=%r'
         % ([k for k, v in r4n_chk.items() if not v], r.get('rel'), r.get('sum'), r.get('shownN'), r.get('head')))
    if not r4n_ok:
        fail('r4_relnote: a saved crown-relative setting must draw, skip nothing for it, and count every row read -- see the r4_relnote line')
    # case r4_relnote was RETIRED on 2026-11-13 (board w127) with the AXIS / CHAMPION control.

    # case r4_offers
    r = cases.get('r4_offers', {})
    _offs = r.get('offers') or []
    _chk = [o for o in _offs if o.get('after') is not None]
    r4o_chk = {
        'renders OK': r.get('call') == 'OK',
        'something is offered': len(_offs) > 0 and len(_chk) > 0,
        'every offer beats what is plotted now': all((o.get('n') or 0) > (r.get('now') or 0) for o in _offs),
        'every checked offer holds exactly its number after the click': all(o.get('after') == o.get('n') for o in _chk),
    }
    r4o_ok = all(r4o_chk.values())
    line('r4_offers', r4o_ok, 'failed=%s | now=%s offers=%s' % ([k for k, v in r4o_chk.items() if not v], r.get('now'), _offs))
    if not r4o_ok:
        fail('r4_offers: each offer must name the rows on the chart after the switch -- see the r4_offers line')

    # case r4_tpydash
    r = cases.get('r4_tpydash', {})
    _lb, _all = (r.get('lb') or {}), (r.get('all') or {})
    r4t_chk = {
        'renders OK': r.get('call') == 'OK' and _lb.get('found') and _all.get('found'),
        'TRADES / YR shows numbers': (_all.get('num') or 0) > 0,
        # board 422: one stage ticked = no whole-test figure
        'LOCKBOX alone shows fewer numbers than all three stretches': (_lb.get('num') or 0) < (_all.get('num') or 0),
        'and every row that loses its number says why': (_lb.get('lost') or 0) > 0 and _lb.get('why') == _lb.get('lost'),
    }
    r4t_ok = all(r4t_chk.values())
    line('r4_tpydash', r4t_ok, 'failed=%s | lb=%s | all=%s' % ([k for k, v in r4t_chk.items() if not v], _lb, _all))
    if not r4t_ok:
        fail('r4_tpydash: TRADES / YR must dash a whole-test count under a single stage, with its reason -- see the r4_tpydash line')

    # ---- REVIEW ROUND 5 (patch_R4.py R4-5 .. R4-9) --------------------------------------------
    dash5 = chr(0x2014)

    # case r5_rawpre
    r = cases.get('r5_rawpre', {})
    _rp = r.get('res') or {}
    _iw, _is, _il = (_rp.get('is+wf') or {}), (_rp.get('is') or {}), (_rp.get('is+lb') or {})
    r5r_chk = {
        'renders OK': r.get('call') == 'OK',
        'the RAW row was found on every tick': all(x.get('found') for x in (_iw, _is, _il)),
        'IS + WF DRAWDOWN reads the saved block ($2.4k)': _iw.get('DRAWDOWN') == '$2.4k',
        'IS + WF MAR is annualised on that drawdown (0.77)': _iw.get('MAR') == '0.77',
        'IS + WF SHARPE is the block own (1.05)': _iw.get('SHARPE') == '1.05',
        'IS + WF SORTINO is the block own (1.45)': _iw.get('SORTINO') == '1.45',
        'IS + WF PF and TRADES are the block own (1.40, 300)': _iw.get('PF') == '1.40' and _iw.get('TRADES') == '300',
        'no false no-combined-block hover on IS + WF': 'no combined drawdown' not in (_iw.get('DRAWDOWN_tip') or ''),
        'the row stays on the DRAWDOWN / SORTINO chart on IS + WF as on IS': _iw.get('pts') is not None and _iw.get('pts') == _is.get('pts'),
        'IS + LB still dashes DRAWDOWN with the no-combined-block reason': _il.get('DRAWDOWN') == dash5 and 'no combined drawdown' in (_il.get('DRAWDOWN_tip') or ''),
    }
    r5r_ok = all(r5r_chk.values())
    line('r5_rawpre', r5r_ok, 'failed=%s | is+wf=%s | is=%s | is+lb=%s'
         % ([k for k, v in r5r_chk.items() if not v],
            {k: _iw.get(k) for k in ('DRAWDOWN', 'MAR', 'SHARPE', 'SORTINO', 'PF', 'TRADES', 'pts')},
            {k: _is.get(k) for k in ('DRAWDOWN', 'MAR', 'SORTINO', 'pts')}, {k: _il.get(k) for k in ('DRAWDOWN', 'MAR')}))
    if not r5r_ok:
        fail('r5_rawpre: a RAW configuration must read its saved in-sample + walk-forward block -- see the r5_rawpre line')

    # case r5_rbpf0
    r = cases.get('r5_rbpf0', {})
    _wo, _be, _gr = (r.get('worst') or []), (r.get('best') or []), (r.get('grid') or {})
    _ord = _gr.get('order') or []
    r5b_chk = {
        'renders OK': r.get('call') == 'OK',
        'WORST lists the all-loss lockbox first at 0.00': _wo[:1] == [['995601', '0.00']],
        'WORST then lists the runs with a figure': [x[0] for x in _wo] == ['995601', '995603', '995602'],
        'BEST keeps the all-loss lockbox, last': [x[0] for x in _be] == ['995602', '995603', '995601'],
        'the zero-trade lockbox is in neither list': all(x[0] != '995604' for x in _wo + _be),
        'grid PF prints 0.00 for the all-loss lockbox': (_gr.get('pf') or {}).get('995601') == '0.00',
        'grid PF dashes the zero-trade lockbox': (_gr.get('pf') or {}).get('995604') == dash5,
        'RANK BY PF puts the all-loss run above the zero-trade run': '995601' in _ord and '995604' in _ord and _ord.index('995601') < _ord.index('995604'),
    }
    r5b_ok = all(r5b_chk.values())
    line('r5_rbpf0', r5b_ok, 'failed=%s | worst=%s best=%s grid=%s' % ([k for k, v in r5b_chk.items() if not v], _wo, _be, _gr))
    if not r5b_ok:
        fail('r5_rbpf0: RUNBOARD must keep a real profit factor of 0 on a stretch that traded -- see the r5_rbpf0 line')

    # Study row ttmsqz4:1026 (run #289) is rewritten when its run is repeated (31 December 2026: lockbox $5,073 -> $10,919),
    #   so r5_lbonly and r6_yrscol work out its figures from the row in the page under test, never from a typed number.
    #   The injected run dates the lockbox 2025-06-30 to 2026-06-30: 365 days.
    _pg = io.open(alt_index or os.path.join(root, 'index.html'), encoding='utf-8').read()
    _rows1026 = [x for x in _pg.splitlines() if x.lstrip().startswith('{n:1026,') and 'runs:[289]' in x]
    _py1026 = _mar1026 = None
    if len(_rows1026) == 1:
        _f1026 = [re.search(r',%s:([0-9.]+)' % k, _rows1026[0].split('runs:[289]')[1]) for k in ('lb', 'dd')]
        if all(_f1026):
            _v1026 = float(_f1026[0].group(1)) / (365 / 365.25)
            _py1026 = '$%.*fk' % (1 if _v1026 < 10000 else 0, _v1026 / 1000)
            _mar1026 = '%.2f' % (_v1026 / float(_f1026[1].group(1)))
    if _py1026 is None:
        fail('study row 1026 (run #289) is not in the page once with its lockbox and drawdown -- r5_lbonly and r6_yrscol read it')

    # case r5_lbonly
    r = cases.get('r5_lbonly', {})
    _lb, _al = (r.get('lb') or {}), (r.get('all') or {})
    _ll, _wl, _lu = (r.get('lbLoaded') or {}), (r.get('wflbLoaded') or {}), (r.get('lbUnloaded') or {})
    _noIs = 'money only for its lockbox'
    _one = 'typed in for the whole test'   # board 422: MAR and TRADES / YR rest on whole-test figures, one stage ticked shows none
    r5l_chk = {
        'renders OK': r.get('call') == 'OK',
        'rows found on every render': all(x.get('found') for x in (_lb, _al, _ll, _wl, _lu)),
        'LOCKBOX: MAR, ROC % / YR and PER YEAR dash on row 696': all(_lb.get(k) == dash5 for k in ('MAR', 'ROC % / YR', 'PER YEAR')),
        'LOCKBOX: each dash says the row records no in-sample money': all(_noIs in (_lb.get(k + '_tip') or '') for k in ('ROC % / YR', 'PER YEAR')) and _one in (_lb.get('MAR_tip') or ''),
        'all three stretches: the whole-row total over the whole window ($33,468 over 16.06 years)':
            _al.get('PER YEAR') == '$2.1k' and '$33,468 spread over the 16.06 years' in (_al.get('PER YEAR_tip') or '') and _al.get('ROC % / YR') == '2.1%',
        'row 696 is off the ROC chart on LOCKBOX': _lb.get('pt') is False,
        # (owner 2026-10-07) TRADES / YR prints one decimal under 10 and a whole number from 10 up, so 36.6 a year reads 37
        'TRADES / YR is the whole-row figure on all three (36.6, shown 37), a dash with its reason on LOCKBOX': _al.get('TRADES / YR') == '37' and _lb.get('TRADES / YR') == dash5 and _one in (_lb.get('TRADES / YR_tip') or ''),
        'loaded run: PER YEAR on LOCKBOX is still placed on the year the run dates (hover says 1.00 years), MAR from the row on WF + LB only':
            _mar1026 is not None and _wl.get('MAR') == _mar1026 and _ll.get('PER YEAR') == _py1026 and _ll.get('MAR') == dash5 and '1.00 years the run this row cites dates' in (_ll.get('PER YEAR_tip') or ''),
        'loaded run: WALK-FORWARD + LOCKBOX dates only the lockbox it covers':
            _wl.get('PER YEAR') == _ll.get('PER YEAR') and '1.00 years the run this row cites dates' in (_wl.get('PER YEAR_tip') or ''),
        'loaded run: YEARS shows the whole window the row records, not the dated stretch (round 6)':
            _ll.get('YEARS') == '16.1' and _wl.get('YEARS') == '16.1',
        'run not loaded: MAR dashes with its reason, PER YEAR names the lockbox-only one': _lu.get('MAR') == dash5 and _one in (_lu.get('MAR_tip') or '') and _noIs in (_lu.get('PER YEAR_tip') or ''),
    }
    r5l_ok = all(r5l_chk.values())
    line('r5_lbonly', r5l_ok, 'failed=%s | lb=%s | all=%s | lbLoaded=%s | wflbLoaded=%s | lbUnloaded=%s'
         % ([k for k, v in r5l_chk.items() if not v],
            {k: _lb.get(k) for k in ('MAR', 'ROC % / YR', 'PER YEAR', 'YEARS', 'TRADES / YR', 'pt')},
            {k: _al.get(k) for k in ('MAR', 'ROC % / YR', 'PER YEAR', 'TRADES / YR')},
            {k: _ll.get(k) for k in ('MAR', 'PER YEAR', 'YEARS')}, {k: _wl.get(k) for k in ('MAR', 'PER YEAR', 'YEARS')},
            {k: _lu.get(k) for k in ('MAR', 'YEARS')}))
    if not r5l_ok:
        fail('r5_lbonly: a lockbox-only write-up must not divide its lockbox by the whole window -- see the r5_lbonly line')

    # case r5_split
    r = cases.get('r5_split', {})
    _h7, _h6, _sd = (r.get('h768') or {}), (r.get('h650') or {}), (r.get('study') or {})
    def _okb(o):
        return bool(o) and not o.get('none') and bool(o.get('ok'))
    r5s_chk = {
        'renders OK': r.get('call') == 'OK',
        'the iframe really was laptop-sized': (_h7.get('inner') or [0, 0])[1] == 768 and (_h6.get('inner') or [0, 0])[1] == 650,
        'the table really scrolls sideways (a scrollbar to lose)': ((_h7.get('top') or {}).get('hOver') or 0) > 0,
        '768 high, page top: scrollbar inside column and window': _okb(_h7.get('top')),
        '768 high, after a page scroll: still inside': _okb(_h7.get('scrolled')),
        '768 high, render while scrolled then back to top: still inside': _okb(_h7.get('backTop')),
        '650 high, page top: scrollbar inside column and window': _okb(_h6.get('top')),
        '650 high, after a page scroll: still inside': _okb(_h6.get('scrolled')),
        '650 high, render while scrolled then back to top: still inside': _okb(_h6.get('backTop')),
        'a study opened by its header gets its box capped to the column': (_sd.get('keys') or 0) > 1 and _sd.get('ok') is True,
    }
    r5s_ok = all(r5s_chk.values())
    line('r5_split', r5s_ok, 'failed=%s | h768=%s | h650=%s | study=%s' % ([k for k, v in r5s_chk.items() if not v], _h7, _h6, _sd))
    if not r5s_ok:
        fail('r5_split: the SPLIT table scrollbars must stay on screen at laptop heights -- see the r5_split line')

    # case r5_samemeas
    r = cases.get('r5_samemeas', {})
    _sm = r.get('res') or {}
    _combos = [v for v in _sm.values() if isinstance(v, dict)]
    r5m_chk = {
        'renders OK': r.get('call') == 'OK' and len(_combos) == 4,
        'offers were made at all (the check is not vacuous)': any(v.get('up') or v.get('across') for v in _combos),
        'no offer up the side repeats the measure across': all(v.get('x') not in (v.get('up') or []) and v.get('x') not in (v.get('btnUp') or []) for v in _combos),
        'no offer across repeats the measure up the side': all(v.get('y') not in (v.get('across') or []) and v.get('y') not in (v.get('btnAcross') or []) for v in _combos),
    }
    r5m_ok = all(r5m_chk.values())
    line('r5_samemeas', r5m_ok, 'failed=%s | %s' % ([k for k, v in r5m_chk.items() if not v], _sm))
    if not r5m_ok:
        fail('r5_samemeas: the note must never offer the measure already on the other axis -- see the r5_samemeas line')

    # ---- REVIEW ROUND 6 (patch_R4.py R4-10 .. R4-12) -------------------------------------------

    # case r6_evapx
    r = cases.get('r6_evapx', {})
    _f6, _i6 = (r.get('full') or {}), (r.get('is') or {})
    _fev, _ftr = (_f6.get('EV') or {}), (_f6.get('TRADES') or {})
    _bestEv = [k for k, v in _fev.items() if (v or {}).get('best')]
    _n8 = _fev.get('990008') or {}
    r6e_chk = {
        'renders OK on FULL and on IS': r.get('call') == 'OK' and bool(_fev) and bool(_i6.get('EV')),
        'the run that saved no whole-run count marks its FULL trade count ~': (_ftr.get('990008') or {}).get('apx') is True,
        'its EV carries the same ~': _n8.get('apx') is True,
        'and says on hover that the count is the summed fallback': 'summed tuning-window, walk-forward and lockbox counts' in (_n8.get('tip') or ''),
        'that EV is not given the best-in-row mark': _n8.get('best') is False,
        'the best EV mark sits on one run whose count is exact': (len(_bestEv) == 1 and _bestEv[0] != '990008'
                                                                 and (_fev.get(_bestEv[0]) or {}).get('apx') is False),
        'on IS no EV cell is approximate (the tuning count is saved)': all(not (v or {}).get('apx') for v in (_i6.get('EV') or {}).values()),
    }
    r6e_ok = all(r6e_chk.values())
    line('r6_evapx', r6e_ok, 'failed=%s | EV=%s | TRADES=%s' % ([k for k, v in r6e_chk.items() if not v],
         {k: (v.get('t'), v.get('best'), v.get('apx')) for k, v in _fev.items()},
         {k: (v.get('t'), v.get('apx')) for k, v in _ftr.items()}))
    if not r6e_ok:
        fail('r6_evapx: the FULL EV row must not win its row on a trade count the TRADES row marks ~ -- see the r6_evapx line')

    # case r6_yrscol
    r = cases.get('r6_yrscol', {})
    _w1, _w3, _ld = (r.get('w1') or {}), (r.get('w3') or {}), (r.get('loaded') or {})
    _rl, _ra, _hd6 = (r.get('runLb') or {}), (r.get('runAll') or {}), (r.get('hdr') or '')
    _yt = _w1.get('YEARS_tip') or ''
    r6y_chk = {
        'renders OK': r.get('call') == 'OK',
        'every row was found': all(x.get('found') for x in (_w1, _w3, _ld, _rl, _ra)),
        'lockbox-only write-up: YEARS is its own window (16.1) on LOCKBOX and on all three': _w1.get('YEARS') == '16.1' and _w3.get('YEARS') == '16.1',
        'and DATA WINDOW on the same row says the same window': '2010-06-07' in (_w1.get('DATA WINDOW') or '') and '2026-06-30' in (_w1.get('DATA WINDOW') or ''),
        'the YEARS hover says why PER YEAR and MAR / YR dash, not that the row records no window':
            'PER YEAR and MAR / YR beside it dash' in _yt and 'records no data window' not in _yt,
        'PER YEAR and MAR / YR on that row still dash': _w1.get('PER YEAR') == dash5 and _w1.get('MAR / YR') == dash5,
        'the YEARS heading says what the column holds for each kind of row':
            'stretches now ticked added up' in _hd6 and 'whole window it records' in _hd6,
        'loaded run: YEARS is the whole window while PER YEAR stays on the dated stretch':
            _ld.get('YEARS') == '16.1' and _py1026 is not None and _ld.get('PER YEAR') == _py1026 and '1.00 years the run this row cites dates' in (_ld.get('PER YEAR_tip') or ''),
        'a run row keeps the ticked stretch length (LOCKBOX 1.0, all three 16.1)': _rl.get('YEARS') == '1.0' and _ra.get('YEARS') == '16.1',
    }
    r6y_ok = all(r6y_chk.values())
    line('r6_yrscol', r6y_ok, 'failed=%s | 696 lb=%s | 696 all=%s | loaded=%s | run lb/all=%s/%s'
         % ([k for k, v in r6y_chk.items() if not v],
            {k: _w1.get(k) for k in ('YEARS', 'PER YEAR', 'MAR / YR', 'TRADES / YR', 'DATA WINDOW')},
            {k: _w3.get(k) for k in ('YEARS', 'PER YEAR')},
            {k: _ld.get(k) for k in ('YEARS', 'PER YEAR', 'MAR')}, _rl.get('YEARS'), _ra.get('YEARS')))
    if not r6y_ok:
        fail('r6_yrscol: the YEARS column must never contradict DATA WINDOW -- see the r6_yrscol line')

    # case r6_split
    r = cases.get('r6_split', {})
    _s7, _s6 = (r.get('h768') or {}), (r.get('h650') or {})
    _t7, _c7, _b7 = (_s7.get('top') or {}), (_s7.get('scrolled') or {}), (_s7.get('backTop') or {})
    _t6, _c6, _b6 = (_s6.get('top') or {}), (_s6.get('scrolled') or {}), (_s6.get('backTop') or {})
    _all6 = (_t7, _c7, _b7, _t6, _c6, _b6)
    r6s_chk = {
        'renders OK with the FILTERS sheet open, at both heights': r.get('call') == 'OK' and all(bool(x) and not x.get('none') for x in _all6),
        'the column is pinned to the top of the screen': _c7.get('pos') == 'sticky' and _c6.get('pos') == 'sticky',
        '768 high, page top: the table bottom edge is inside the column and on screen': _t7.get('inside') is True,
        '768 high, page top: the column reaches the bottom of the window': _t7.get('reaches') is True,
        '768 high, scrolled to the tables: it still reaches the bottom of the window': _c7.get('reaches') is True,
        '768 high: the table fills its column from the start (all but 60px) and stays inside once scrolled':
            _c7.get('inside') is True and (_t7.get('boxH') or 0) >= (_t7.get('colMax') or 9999) - 60,
        '768 high, back at the top: the table bottom edge is inside again': _b7.get('inside') is True,
        '650 high, page top: inside, and reaching the bottom of the window': _t6.get('inside') is True and _t6.get('reaches') is True,
        '650 high: fills its column from the start (all but 60px), reaches the bottom and stays inside once scrolled':
            _c6.get('reaches') is True and _c6.get('inside') is True and (_t6.get('boxH') or 0) >= (_t6.get('colMax') or 9999) - 60,
        '650 high, back at the top: inside again': _b6.get('inside') is True,
        'no table box is ever taller than its column': all((x.get('boxMax') or 9999) <= (x.get('colMax') or 0) for x in _all6),
    }
    r6s_ok = all(r6s_chk.values())
    line('r6_split', r6s_ok, 'failed=%s | h768=%s | h650=%s' % ([k for k, v in r6s_chk.items() if not v], _s7, _s6))
    if not r6s_ok:
        fail('r6_split: with the FILTERS sheet open the SPLIT tables must keep their scrollbar on screen and take the room a page scroll gives back -- see the r6_split line')

    # == DEFERRED ROUND (dfx_*): each case carries its own named checks (r['ck']); all must hold ==
    DFX = ['dfx_d03', 'dfx_d04', 'dfx_d05', 'dfx_d06', 'dfx_d07', 'dfx_d10', 'dfx_d12', 'dfx_d13', 'dfx_d14', 'dfx_d15',
           'dfx_d16', 'dfx_d17', 'dfx_d20', 'dfx_d21', 'dfx_d22',
           # g1-pool (Starred/older/archived pool + family grouping): F1, F6, F7, F11, F12
           'g1_f1', 'g1_f6', 'g1_f7', 'g1_f11', 'g1_f12',
           # g2-stage (Stage math and book reports): F2, F3, F10, F13, F18
           'g2_f2', 'g2_f3', 'g2_f10', 'g2_f13', 'g2_f18',
           # g3-books-picks (Book flags and PICK RUNS marks/tiles): F4, F8, F9, F22
           'g3_f4', 'g3_f8', 'g3_f9', 'g3_f22',
           # g4-charts (Chart dates, full-screen view, +ADD, EXPLORE hovers): F5, F15, F16, F17, F19, F20, F21, F29
           'g4_f5', 'g4_f15', 'g4_f16', 'g4_f17', 'g4_f19', 'g4_f20', 'g4_f21', 'g4_f29',
           # g5 (repair round): F4 Gate-Validate job headline money
           'g5_gv', 'g5_bookis', 'g5_archpick', 'g5_wfrange',
           # g6 (repair round): Gate-Validate job in-sample years for MAR / R per YR / ROC % per YR
           'g6_gvisyrs', 'g6_gvexplore',
           # h1-h14 (2026-09-20): WALK-FORWARD default stage, thin-test floor, gap chip,
           # and the lockbox veto note (RESEARCH.md item 8)
           'h1_defaultstage_lead', 'h2_defaultstage_persists', 'h3_defaultstage_champions',
           'h5_thin_sinks_below_cleared', 'h6_zero_sinks_below_thin', 'h7_thin_shows_figures_and_mark',
           'h8_thin_never_bestmark', 'h9_thin_floor_only_on_wf',
           'h10_gapchip_percent', 'h11_gapchip_pinned_equal', 'h12_gapchip_missing_reading',
           'h13_lockbox_veto_note', 'h14_lockbox_veto_runboard',
           # i1-i4 (audit3_report.md round, 2026-09-24): F25 WINDOW row stage stretch,
           # F30 book-name labels + rank-on-picked + side issues, F31 LB zero-trade reason.
           'i1_f25_window_stage', 'i2_f30_book_and_naming', 'i3_f30_rank_on_picked',
           'i4_f31_lb_zero_reason',
           'j1_roc_sortino_rows']
    DFX += ['k1_watch_list']
    DFX += ['k2_watch_fetch']
    DFX += ['k4_watch_research']
    DFX += ['z1_explore_pills_r30']
    DFX += ['x1_explore_flags']
    DFX += ['y1_explore_money']
    DFX += ['k3_rb_roc30_warm']
    DFX += ['l1_explore_leverage']
    DFX += ['m1_lb_warm_everywhere']
    DFX += ['k5_rb_dd5']
    DFX += ['n1_rb_open_report']
    DFX += ['n2_rb_cold_pinned_marks']
    DFX += ['n3_rb_void_prefix']
    DFX += ['n4_rb_roll']
    DFX += ['t1_band']
    DFX += ['t2_names']
    DFX += ['n5_rb_plane_dollars']
    DFX += ['n6_rb_exposure']
    DFX += ['n7_links_family']
    DFX += ['n8_rb_rollstamp']
    DFX += ['w47_month']
    DFX += ['w50_source']
    DFX += ['i50_rail_offer']
    DFX += ['e2_dot_colour']
    DFX += ['e3_label_pile']
    DFX += ['d1_windowed_default']
    DFX += ['a4_short_window']
    DFX += ['a5_record_stage', 'a6_record_details', 'b4_table_cut', 'b5_paper_row']
    DFX += ['i54_pnl_overlay']
    DFX += ['c1_rec_gaps']
    DFX += ['e1_axis_outlier']
    DFX += ['d1_rail_all']
    DFX += ['i51_ddp_stored']
    DFX += ['c163_cfg_labels', 'c164_key_runs', 's7_fam_runall', 'a1_all_toggle']
    for name in DFX:
        r = cases.get(name) or {}
        ck = r.get('ck') or {}
        ok = r.get('call') == 'OK' and not r.get('uncaught') and bool(ck) and all(ck.values())
        line(name, ok, 'failed=%s | call=%s | %s' % ([k for k, v in ck.items() if not v], str(r.get('call'))[:80],
                                                     json.dumps(r.get('info'), ensure_ascii=False)[:2400]))
        if not ok:
            fail(name + ': see the ' + name + ' line')

    # a part judges the cases it ran
    other = _every - set(owed)
    _lines = [x for x in _lines if x[0] not in other]
    bad = [m for own, m in bad if own not in other]
    unseen = set(owed) - set(x[0] for x in _lines)
    if unseen:
        fail_note = 'case(s) that ran but are judged nowhere: ' + ', '.join(sorted(unseen))
        bad.append(fail_note)
    nwarn = 0
    for _own, name, ok, detail in _lines:
        counted = any(x.startswith(name + ':') or x.startswith(name + ' ') for x in bad)
        lab = 'OK' if ok else ('FAIL' if counted else 'WARN')
        if lab == 'WARN':
            nwarn += 1
            detail = detail + '  [strict summary off; every counted check passed - not part of the verdict]'
        print('  %-16s %-4s %s' % (name, lab, detail))

    if bad:
        print('CMP2 PROBE: FAIL')
        for b in bad:
            print('  - ' + b)
        return FAIL
    print('CMP2 PROBE: PASS (VERSION=%s, part %s, %d cases%s)' % (data.get('VERSION'), args.part, len(cases),
          (', %d WARN' % nwarn) if nwarn else ''))
    return PASS


if __name__ == '__main__':
    try:   # any Chrome this run starts dies with it, however the run ends (tools/kill_on_exit.py)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import kill_on_exit
        kill_on_exit.install()
    except Exception:
        pass
    sys.exit(main())
